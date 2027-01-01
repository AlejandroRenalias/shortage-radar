import json
import lzma
import os
import re
import sys
import time
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import build
import counts
import ledger
import pack_size
import register_check
import register_history as history
import validate_daily
from source_age import register_date
from triage import is_available_alternative
from test_counts import REGISTER

ROOT = Path(__file__).resolve().parents[1]
ODD = 'Näyte & Co <\n "x"'
# A package with odd values, one with an old VNR only (the first of the two fields is empty), three without any number (off the market, on the market, and
# without a market flag) and the substances.
EXTRA = '''  <Pakkaus Laakevalmiste-ref="p5"><VNR-numero> 012370</VNR-numero><Pakkauskokoteksti> 2 x\n10 kpl </Pakkauskokoteksti><Pakkauskokoyksikko listname="u" id="kpl" value="a&#10;b"/>
    <SaatavuushairioTiedot><Saatavuushairio> 1</Saatavuushairio><SaatavuushairioLisatietojenAntaja>Contact Person</SaatavuushairioLisatietojenAntaja></SaatavuushairioTiedot>
    <Kaupanolo><Kaupan>1</Kaupan><Kaupastapoistumispaiva></Kaupastapoistumispaiva></Kaupanolo><Pakkaus_Laakeaine Laakeaine-ref="s1"/><Pakkaus_Laakeaine Laakeaine-ref="gone"/></Pakkaus>
  <Pakkaus Laakevalmiste-ref="p5"><VNR-numero></VNR-numero><VanhaVNR/><VanhaVNR>099998</VanhaVNR><VanhaVNR>099997</VanhaVNR><Kaupanolo><Kaupan>0</Kaupan></Kaupanolo></Pakkaus>
  <Pakkaus Laakevalmiste-ref="p6"><Kaupanolo><Kaupan> 0</Kaupan></Kaupanolo></Pakkaus>
  <Pakkaus Laakevalmiste-ref="p7"><Pakkaustunnus>4</Pakkaustunnus><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo></Pakkaus>
  <Pakkaus Laakevalmiste-ref="p7"><Pakkaustunnus>5</Pakkaustunnus></Pakkaus>
  <Laakevalmiste id="p5"><Kauppanimi>Näyte &amp; Co &lt;\n "x"</Kauppanimi><ATC-koodi listname="ATC Code" id="A01" value="x"/><Antoreitti id="1" value="a"/><Antoreitti id="2" value="b"/><Myyntilupa><Haltija>Delta</Haltija></Myyntilupa></Laakevalmiste>
  <Laakevalmiste id="p6"><Kauppanimi>Off the market</Kauppanimi></Laakevalmiste>
  <Laakevalmiste id="p7"><Kauppanimi>No number</Kauppanimi><ATC-koodi id="N02" value="x"/><Myyntilupa><Haltija>Alfa Oy</Haltija></Myyntilupa><Substituutioryhma id="0042" value="0042"/></Laakevalmiste>
  <Laakeaine id="s1"><VaikuttavaAine><Aine listname="Substance" id="7" value="Barium sulfate"/><Maara>1.0</Maara><CASnumero>7727-43-7</CASnumero></VaikuttavaAine></Laakeaine>
  <Laakeaine id="s2"><VaikuttavaAine><Aine id="8" value="Not used"/></VaikuttavaAine></Laakeaine>
'''
# Packages that never change, so that a change of a few records is a small share of the file, as in a real register.
EXTRA += ''.join(f'  <Pakkaus Laakevalmiste-ref="p2"><VNR-numero>{n}</VNR-numero><Kaupanolo><Kaupan>0</Kaupan></Kaupanolo></Pakkaus>\n' for n in range(200000, 200080))


def register(tmp_path, day, change=('', '')):
    """A register file of a run date and its metadata."""
    path = tmp_path / f'{day}.xml'
    head, end = REGISTER.replace('2026-11-23', day).split('</Perusrekisteri>')
    path.write_text((head + EXTRA + '</Perusrekisteri>' + end).replace(*change), encoding='utf-8')
    return path, {'register_file': 'Perusrekisteri2026.xml', 'register_last_modified': 'Mon, 23 Nov 2026 00:31:00 GMT', 'register_date': day}


def add(tmp_path, day, change=('', '')):
    return history.record(tmp_path / 'history', *register(tmp_path, day, change))


SHORT = ('<VNR-numero>012346</VNR-numero><Kaupanolo><Kaupan>1</Kaupan>', '<VNR-numero>012346</VNR-numero><Kaupanolo><Kaupan>0</Kaupan>')
RENAMED = ('Alfa Oy', 'Alfa Pharma Oy')


@pytest.fixture
def week(tmp_path):
    """Three recorded days: a whole copy and two change files. The expected copy of each day is made straight from its register."""
    expected = {}
    for day, change in (('2026-11-23', ('', '')), ('2026-11-24', SHORT), ('2026-11-26', RENAMED)):
        assert add(tmp_path, day, change).name.startswith(day)
        expected[day] = history.copy_of(*register(tmp_path, day, change))
    return tmp_path / 'history', expected


def test_every_recorded_day_is_rebuilt_exactly_from_one_whole_copy_and_the_changes(week):
    folder, expected = week
    assert sorted(p.name for p in folder.iterdir()) == ['2026-11-23.xml.xz', '2026-11-24.jsonl', '2026-11-26.jsonl']
    assert {day: history.text(day, folder) for day in history.files(folder)} == expected
    assert len(set(expected.values())) == 3
    # A change file holds what changed, not the register.
    assert (folder / '2026-11-24.jsonl').read_text(encoding='utf-8').count('<Pakkaus ') == 1


def test_a_day_that_was_not_recorded_is_not_filled_in(week):
    with pytest.raises(KeyError):
        history.text('2026-11-25', week[0])


def test_the_readers_of_the_register_give_the_same_answer_for_a_rebuilt_day(tmp_path, week):
    source, _ = register(tmp_path, '2026-11-24', SHORT)
    copy = tmp_path / 'copy.xml'
    copy.write_text(history.text('2026-11-24', week[0]), encoding='utf-8')
    assert register_date(copy) == '2026-11-24'
    wanted = {'012345', '012346', '012347', '012350', ' 012370', '099999', '099998', '099997'}

    def read(path):
        members, details, packs = {}, {}, {}
        return build.register(path, wanted, {'012345'}, members=members, details=details, day='2026-11-24', packs=packs), members, details, {k: v for k, v in packs.items() if k[0] != '#'}

    assert read(copy) == read(source)
    assert set(read(copy)[0]) == wanted


def test_the_values_are_kept_as_the_register_writes_them(tmp_path):
    source, metadata = register(tmp_path, '2026-11-24')
    copy = history.copy_of(source, metadata)
    root = ET.fromstring(copy.encode('utf-8'))
    package = next(p for p in root.iter('Pakkaus') if p.findtext('VNR-numero') == ' 012370')
    assert package.findtext('Pakkauskokoteksti') == ' 2 x\n10 kpl ' and package.find('Pakkauskokoyksikko').attrib == {'id': 'kpl', 'value': 'a\nb'}
    assert package.findtext('SaatavuushairioTiedot/Saatavuushairio') == ' 1'
    assert package.findtext('Kaupanolo/Kaupastapoistumispaiva') == '' and package.findtext('Kaupanolo/Kauppaantulopaiva') is None  # empty, and not there
    assert [x.get('Laakeaine-ref') for x in package.findall('Pakkaus_Laakeaine')] == ['s1', 'gone']
    product = next(p for p in root.iter('Laakevalmiste') if p.get('id') == 'p5')
    assert product.findtext('Kauppanimi') == ODD and [x.get('id') for x in product.findall('Antoreitti')] == ['1', '2']
    # One record on each line, whatever its values hold.
    lines = copy.split('\n')
    assert all(ET.fromstring(x) is not None for x in lines[4:-2]) and lines[-2:] == ['</Perusrekisteri>', '']


def test_what_is_left_out(tmp_path):
    copy = history.copy_of(*register(tmp_path, '2026-11-24'))
    assert 'Contact Person' not in copy and 'LisatietojenAntaja' not in copy
    assert '099998' in copy  # a package with an old VNR only can be the one a shortage notice names
    for unused in ('Off the market', 'Not used', 'CASnumero', 'listname'):
        assert unused not in copy


def test_a_package_without_a_number_is_kept_unless_the_register_says_it_is_off_the_market(tmp_path, monkeypatch):
    source, metadata = register(tmp_path, '2026-11-24')
    copy = tmp_path / 'copy.xml'
    copy.write_text(history.copy_of(source, metadata), encoding='utf-8')
    unnumbered = [p for p in ET.parse(copy).getroot().iter('Pakkaus') if not p.findtext('VNR-numero') and p.find('VanhaVNR') is None]
    assert [(p.findtext('Pakkaustunnus'), p.findtext('Kaupanolo/Kaupan')) for p in unnumbered] == [('4', '1'), ('5', None)]
    # The packages of a holder on the market, and the groups that such a package can belong to.
    assert counts.holder_pass(copy, {'012345'}) == counts.holder_pass(source, {'012345'})
    assert counts.holder_pass(copy, set())[0]['Alfa Oy']['on_market'] == 5

    def possible(path):
        members, packs = {}, {}
        products = build.register(path, {'012345'}, {'012345'}, members=members, day='2026-11-24', packs=packs)
        return pack_size.possible_packages(types.SimpleNamespace(packages={}), {'012345'}, products, members, packs)
    assert possible(copy) == possible(source) and possible(copy)['0042'].count('') == 2


def test_every_field_that_the_register_check_needs_is_kept():
    def kept(record, field):
        path, _, attribute = field.partition('@')
        if not path:
            return attribute in history.RECORD_ATTRIBUTES
        node = history.KEEP[record]
        for part in path.split('/'):
            node = node[part]
        return isinstance(node, tuple) and (not attribute or attribute in node)
    assert set(history.KEEP) == set(register_check.REQUIRED)
    for record, fields in register_check.REQUIRED.items():
        assert [f for f in fields if not kept(record, f)] == []


def test_every_field_that_a_script_reads_from_the_register_is_kept():
    names = set()

    def collect(fields):
        for name, below in fields.items():
            names.add(name)
            if isinstance(below, dict):
                collect(below)
    collect(history.KEEP)
    call = re.compile(r"""(?:\.(?:find|findtext|findall|iter)\(|register_flag\(\w+, )['"]([^'"]+)['"]""")
    readers = {p.stem: p.read_text(encoding='utf-8') for p in (ROOT / 'scripts').glob('*.py') if p.stem != 'register_history' and 'ET.iterparse' in p.read_text(encoding='utf-8')}
    assert {'build', 'counts', 'audit_groups', 'pilot_pages', 'page_candidates'} <= set(readers)
    read = {(name, part) for name, source in readers.items() for path in call.findall(source) for part in path.replace('./', '').split('/')}
    assert len(read) > 40
    assert sorted(x for x in read if x[1] not in names) == []


def test_the_facts_name_the_file_a_copy_was_made_from(week, tmp_path):
    facts = history.facts_of(history.text('2026-11-26', week[0]))
    source, metadata = register(tmp_path, '2026-11-26', RENAMED)
    assert facts == {'register_file': metadata['register_file'], 'register_last_modified': metadata['register_last_modified'], 'register_sha256': ledger.sha256(source)}


def test_metadata_of_another_register_is_refused(tmp_path):
    source, metadata = register(tmp_path, '2026-11-24')
    with pytest.raises(ValueError, match='run date'):
        history.record(tmp_path / 'history', source, dict(metadata, register_date='2026-11-23'))
    assert not (tmp_path / 'history').exists()


@pytest.mark.parametrize('day', ['20261124', '2026-W48-2', '24.11.2026', ''])
def test_a_run_date_that_is_not_written_as_a_date_is_refused(tmp_path, day):
    # A file named after it would be found by no reader.
    with pytest.raises(ValueError, match='run date'):
        add(tmp_path, day)
    assert not (tmp_path / 'history').exists()


def contents(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


@pytest.mark.parametrize('day,change', [('2026-11-26', RENAMED), ('2026-11-24', SHORT), ('2026-11-23', ('', ''))])
def test_a_second_run_with_the_register_of_a_recorded_day_adds_and_changes_nothing(week, tmp_path, monkeypatch, day, change):
    before = contents(week[0])
    monkeypatch.setattr(history, 'copy_of', None)  # the SHA-256 of the file is enough
    assert add(tmp_path, day, change) is None and contents(week[0]) == before


def test_another_file_with_the_same_kept_records_is_not_a_conflict(week, tmp_path):
    before = contents(week[0])
    source, metadata = register(tmp_path, '2026-11-24', SHORT)
    source.write_text(source.read_text(encoding='utf-8').replace('Contact Person', 'Another Person'), encoding='utf-8')
    assert history.record(week[0], source, metadata) is None and contents(week[0]) == before


def test_other_records_with_a_recorded_run_date_are_an_error_and_the_first_copy_stays(week, run, tmp_path, capsys):
    before = contents(week[0])
    source, metadata = register(tmp_path, '2026-11-26')  # RENAMED was recorded for this day
    with pytest.raises(history.DifferentRegister, match='Perusrekisteri2027.xml.*2026-11-26'):
        history.record(week[0], source, dict(metadata, register_file='Perusrekisteri2027.xml'))
    assert run('2026-11-26') == 1 and 'recorded with other records' in capsys.readouterr().out
    assert run('2026-11-26', RENAMED) == 0
    assert contents(week[0]) == before


def test_an_earlier_day_that_is_not_recorded_is_added_beside_the_later_ones(week, tmp_path):
    before = contents(week[0])
    assert add(tmp_path, '2026-11-25').name == '2026-11-25.jsonl' and add(tmp_path, '2026-10-01').name == '2026-10-01.xml.xz'
    assert history.text('2026-11-25', week[0]) == history.copy_of(*register(tmp_path, '2026-11-25'))
    assert json.loads((week[0] / '2026-11-25.jsonl').read_text(encoding='utf-8').split('\n')[0]) == {'date': '2026-11-25', 'previous': '2026-11-24'}
    assert {k: v for k, v in contents(week[0]).items() if k in before} == before and history.damaged(week[0]) == {}


@pytest.mark.parametrize('name', ['2099-01-01.xml.xz', '2099-01-01.jsonl', '2026-11-27.xml.xz'])
def test_a_bad_file_with_a_later_date_stops_no_day_and_stays_reported(week, run, capsys, name):
    (week[0] / name).write_bytes(b'not a copy')
    for day in ('2026-11-30', '2026-12-01', '2026-12-02', '2026-12-02'):
        assert run(day) == 1 and f'day {name[:10]} cannot be used' in capsys.readouterr().out
        assert history.text(day, week[0])
    # An older damaged day is still inside its month: the bad date does not move it.
    cut_short(week[0] / '2026-11-24.jsonl')
    assert run('2026-12-03') == 1 and 'day 2026-11-24 cannot be used' in capsys.readouterr().out


def test_two_files_for_one_day_are_damage_and_neither_is_chosen(week, tmp_path, run, capsys):
    """A second file, whole and valid by itself, must not replace what was recorded."""
    folder, expected = week
    other = tmp_path / 'other'
    source, metadata = register(tmp_path, '2026-11-24', ('Alfa Oy', 'Omega Oy'))
    second = folder / history.record(other, source, metadata).name
    second.write_bytes((other / second.name).read_bytes())
    for day in ('2026-11-24', '2026-11-26'):  # and the day that is built on it
        with pytest.raises(ValueError, match='2026-11-24 has 2026-11-24.jsonl and 2026-11-24.xml.xz'):
            history.text(day, folder)
    assert history.main(['--check', str(second)]) == history.main(['--check', str(folder / '2026-11-24.jsonl')]) == 1
    assert run('2026-11-24', SHORT) == 1 and capsys.readouterr().out.count('2026-11-24 has 2026-11-24.jsonl and') == 4
    second.unlink()
    assert {day: history.text(day, folder) for day in history.files(folder)} == expected


def test_a_new_month_starts_with_a_whole_copy(week, tmp_path):
    assert add(tmp_path, '2026-12-01').name == '2026-12-01.xml.xz' and add(tmp_path, '2026-12-02').name == '2026-12-02.jsonl'
    assert history.text('2026-12-02', week[0]) == history.copy_of(*register(tmp_path, '2026-12-02'))


def test_a_register_that_is_mostly_different_is_kept_as_a_whole_copy(week, tmp_path):
    assert add(tmp_path, '2026-11-27', ('<Kaupanolo>', '<Pakkauskoko>1</Pakkauskoko><Kaupanolo>')).name == '2026-11-27.xml.xz'


def test_records_in_another_order_are_kept_as_a_whole_copy(week, tmp_path):
    a, b = ('<Pakkaus Laakevalmiste-ref="p2"><VNR-numero>' + n for n in ('200010', '200050'))
    source, metadata = register(tmp_path, '2026-11-27')
    source.write_text(source.read_text(encoding='utf-8').replace(a, 'X').replace(b, a).replace('X', b), encoding='utf-8')
    assert history.record(tmp_path / 'history', source, metadata).name == '2026-11-27.xml.xz'
    assert history.text('2026-11-27', week[0]) == history.copy_of(source, metadata)


@pytest.mark.parametrize('b', [[f'{i}{"x" * (i % 2)}' for i in range(60_000)], [str(i ^ 1) for i in range(60_000)], [str(i) for i in range(60_000)][::-1],
                               [f'{i}{"x" * (i % 11 == 0)}' for i in range(60_000)], [], ['new', *(str(i) for i in range(1, 60_000)), 'new', 'last']])
def test_the_comparison_is_quick_whatever_changed(b):
    a, start = [str(i) for i in range(60_000)], time.perf_counter()
    blocks = history.blocks_between(a, b)
    assert time.perf_counter() - start < 5
    if blocks is not None:
        out, at = [], 0
        for i, removed, added in blocks:
            out += a[at:i] + added
            at = i + removed
        assert out + a[at:] == b


def cut_short(path):
    path.write_bytes(path.read_bytes()[:-20])


def edited(path):
    path.write_text(path.read_text(encoding='utf-8').replace('<Kaupan>0', '<Kaupan>1'), encoding='utf-8')


def wrong_base(path):
    head, *rest = path.read_text(encoding='utf-8').split('\n')
    path.write_text('\n'.join([json.dumps(dict(json.loads(head), previous=path.name[:10])), *rest]), encoding='utf-8')


def folder_instead(path):
    path.unlink()
    path.mkdir()


DAMAGE = [cut_short, wrong_base, Path.unlink, folder_instead, *(lambda p, content=content: p.write_bytes(content) for content in (
    b'', b'[]\n', b'{}\n', b'\xff\n', b'[' * 100_000 + b'\n'))]


@pytest.fixture
def run(tmp_path, monkeypatch):
    """The script as the archive job runs it, with the register of a day."""
    real_record, real_date = history.record, history.register_date

    def go(day, change=('', '')):
        monkeypatch.setattr(history, 'record', lambda folder: real_record(folder, *register(tmp_path, day, change)))
        monkeypatch.setattr(history, 'register_date', lambda path: day if path == ROOT / 'data/source/register.xml' else real_date(path))
        return history.main(['--folder', str(tmp_path / 'history')])
    return go


@pytest.mark.parametrize('damage', DAMAGE)
def test_damage_in_the_chain_is_an_error_and_the_next_day_does_not_need_it(week, tmp_path, run, capsys, damage):
    folder, expected = week
    damage(folder / '2026-11-24.jsonl')
    with pytest.raises(ValueError):
        history.text('2026-11-26', folder)
    assert history.text('2026-11-23', folder) == expected['2026-11-23']  # the days before it can still be read
    assert set(history.damaged(folder)) == {'2026-11-26', *(['2026-11-24'] if (folder / '2026-11-24.jsonl').exists() else [])}
    assert history.main(['--check', str(folder / '2026-11-26.jsonl')]) == 1 and '2026-11-26.jsonl cannot be used' in capsys.readouterr().out
    # The new day is built on the last day that is whole.
    assert run('2026-11-27') == 1 and 'day 2026-11-26 cannot be used' in capsys.readouterr().out
    assert '"previous":"2026-11-23"' in (folder / '2026-11-27.jsonl').read_text(encoding='utf-8')
    assert history.text('2026-11-27', folder) == history.copy_of(*register(tmp_path, '2026-11-27'))


def test_damage_is_reported_until_the_file_is_restored(week, run):
    path = week[0] / '2026-11-26.jsonl'
    whole = path.read_bytes()
    assert run('2026-11-26', RENAMED) == 0
    cut_short(path)
    # A run with nothing to add, the run that records the next day, a second run of that day, and the days after it.
    assert [run(day) for day in ('2026-11-26', '2026-11-27', '2026-11-27', '2026-11-28')] == [1, 1, 1, 1]
    assert (week[0] / '2026-11-28.jsonl').exists()  # an ordinary day again
    path.write_bytes(whole)
    assert run('2026-11-28') == 0
    cut_short(path)
    assert [run('2026-12-27'), run('2026-12-28')] == [1, 0]  # after a month it is no longer said in every run


def test_every_day_is_verified_also_when_a_later_day_hides_the_damage(week, tmp_path):
    """The records that a later file replaces, and the facts of the source, are damage of the days that have them."""
    folder, expected = week
    base = folder / '2026-11-23.xml.xz'
    whole, copy = base.read_bytes(), expected['2026-11-23']
    sha = history.facts_of(copy)['register_sha256']
    for changed in (copy.replace(sha, '0' * 64), copy.replace(copy.split('\n')[1], copy.split('\n')[1].replace('1', '2')), copy.replace('<Ajopvm>2026-11-23', '<Ajopvm>2026-11-22')):
        assert changed != copy
        base.write_bytes(lzma.compress(changed.encode('utf-8')))
        assert set(history.damaged(folder)) == {'2026-11-23'}
        assert history.main(['--check', str(base)]) == 1
        assert history.text('2026-11-26', folder) == expected['2026-11-26']  # whole by its own SHA-256
        # A day that is built now does not rest on the damaged one.
        assert add(tmp_path, '2026-11-25').name == '2026-11-25.jsonl' and '"previous":"2026-11-24"' in (folder / '2026-11-25.jsonl').read_text(encoding='utf-8')
        (folder / '2026-11-25.jsonl').unlink()
    base.write_bytes(whole)
    assert history.damaged(folder) == {}
    edited(folder / '2026-11-24.jsonl')  # the next day has the record as it was before
    assert set(history.damaged(folder)) == {'2026-11-24'} and history.text('2026-11-26', folder) == expected['2026-11-26']


@pytest.mark.parametrize('damage', DAMAGE)
def test_a_damaged_last_day_does_not_stop_a_new_month(week, run, damage):
    damage(week[0] / '2026-11-26.jsonl')
    assert run('2026-12-01') in (0, 1) and history.text('2026-12-01', week[0])


@pytest.mark.parametrize('change', [lambda copy: copy + copy, lambda copy: copy.replace('Alfa Pharma', 'Beta Pharma', 1), lambda copy: copy[:-1], lambda copy: copy.replace('2026-11-26', '2026-11-25')])
def test_a_whole_copy_with_other_content_is_refused(week, change):
    path = week[0] / '2026-11-26.xml.xz'
    copy = history.text('2026-11-26', week[0])
    (week[0] / '2026-11-26.jsonl').unlink()
    path.write_bytes(lzma.compress(copy.encode('utf-8')))
    assert history.text('2026-11-26', week[0]) == copy
    path.write_bytes(lzma.compress(change(copy).encode('utf-8')))
    with pytest.raises(ValueError):
        history.text('2026-11-26', week[0])


def test_check_accepts_whole_files_and_refuses_the_rest(week, capsys):
    folder, _ = week
    good = [str(p) for p in folder.iterdir()]
    assert history.main(['--check', *good]) == 0
    (folder / 'notes.jsonl').write_text('{}\n', encoding='utf-8')
    (folder / '2026-11-29.xml.xz').write_bytes(lzma.compress(history.text('2026-11-26', folder).encode('utf-8')))  # the copy of another day
    capsys.readouterr()
    assert history.main(['--check', *good, str(folder / 'notes.jsonl'), str(folder / '2026-11-29.xml.xz')]) == 1
    assert capsys.readouterr().out.count('::error::') == 2


def test_check_refuses_a_path_that_is_not_the_recorded_file_of_its_day(week, capsys):
    folder, _ = week
    for path in folder.iterdir():
        other = path.with_name(path.name.split('.')[0] + ('.xml.xz' if path.suffix == '.jsonl' else '.jsonl'))
        assert history.main(['--check', str(path)]) == 0 and capsys.readouterr().out == ''
        assert history.main(['--check', str(other)]) == 1
        assert f'{other} cannot be used: the recorded file of {path.name[:10]} is {path.name}' in capsys.readouterr().out
    assert history.main(['--check', str(folder / '2020-01-01.jsonl')]) == history.main(['--check', str(folder / 'none/2026-11-24.jsonl')]) == 1


def test_an_interrupted_write_leaves_no_day_and_a_later_run_records_it(tmp_path, monkeypatch):
    real = os.replace
    monkeypatch.setattr(history.os, 'replace', lambda *_: (_ for _ in ()).throw(OSError('killed')))
    with pytest.raises(OSError):
        add(tmp_path, '2026-11-24')
    assert list((tmp_path / 'history').iterdir()) == []
    monkeypatch.setattr(history.os, 'replace', real)
    (tmp_path / 'history/.tmp-2026-11-24.xml.xz').write_bytes(b'half')
    assert add(tmp_path, '2026-11-24').name == '2026-11-24.xml.xz' and list(history.files(tmp_path / 'history')) == ['2026-11-24']


def test_rebuild_writes_a_register_file(week, tmp_path):
    assert history.main(['--folder', str(week[0]), '--rebuild', '2026-11-24', str(tmp_path / 'out.xml')]) == 0
    assert (tmp_path / 'out.xml').read_text(encoding='utf-8') == week[1]['2026-11-24']


def test_a_rebuilt_day_is_bound_to_the_fimea_file_it_was_made_from(week, tmp_path):
    source, _ = register(tmp_path, '2026-11-24', SHORT)
    copy = tmp_path / 'copy.xml'
    copy.write_bytes(week[1]['2026-11-24'].encode('utf-8'))
    assert history.source_sha256(copy, week[0]) == ledger.sha256(source)
    for other in (source.read_bytes(), copy.read_bytes().replace(b'Alfa Oy', b'Beta Oy'), copy.read_bytes() + b'\n'):
        copy.write_bytes(other)
        with pytest.raises(ValueError, match='not the recorded copy'):
            history.source_sha256(copy, week[0])
    copy.write_bytes(history.copy_of(*register(tmp_path, '2026-11-25')).encode('utf-8'))
    with pytest.raises(KeyError):
        history.source_sha256(copy, week[0])


# The committed record.
def test_every_committed_day_can_be_rebuilt():
    assert list(history.files())[0] == '2026-12-04'  # the first whole register that was kept; no earlier day is filled in
    assert history.damaged() == {}


def test_every_kept_field_has_a_value_in_the_committed_copy():
    """A field that is kept without its attributes, or under a wrong name, would be empty in every record."""
    used = set()

    def collect(element, path):
        for child in element:
            if (child.text or '').strip() or child.attrib:
                used.add(f'{path}/{child.tag}')
            collect(child, f'{path}/{child.tag}')
    for x in history.text('2026-12-22').split('\n')[5:-2]:
        record = ET.fromstring(x)
        collect(record, record.tag)

    def leaves(fields, path):
        return {leaf for name, below in fields.items() for leaf in (leaves(below, f'{path}/{name}') if isinstance(below, dict) else [f'{path}/{name}'])}
    # A field that was added to KEEP after that day is not in its copy: it is looked for in the whole register of the repository.
    added = {'/Laakevalmiste/Jakouurre'}
    assert not added & {f'/{x}' for x in used}
    assert sorted(leaves(history.KEEP, '')) == sorted({f'/{x}' for x in used} | added)
    with lzma.open(ROOT / 'data/register/baseline.xml.xz') as f:
        for _, element in ET.iterparse(f, events=('end',)):
            if element.tag == 'Laakevalmiste':
                field = history.cut(element, history.KEEP[element.tag], history.RECORD_ATTRIBUTES).find('Jakouurre')
                if field is not None and field.get('id') and field.get('value'):
                    break
                element.clear()
        else:
            pytest.fail('no product has a value')


def test_the_obligations_to_keep_a_reserve_and_the_biosimilars_of_a_past_day_can_be_counted():
    packages, products = {}, {}
    for x in history.text('2026-12-22').split('\n')[4:-2]:
        if x.startswith('<Pakkaus '):
            package = ET.fromstring(x)
            if package.findtext('Kaupanolo/Kaupan') == '1':
                packages.setdefault(package.get('Laakevalmiste-ref'), set()).add(package.findtext('VNR-numero'))
        elif x.startswith('<Laakevalmiste '):
            product = ET.fromstring(x)
            products[product.get('id')] = product
    marketed = {ref: products[ref] for ref in packages}
    # Counted from the whole register of the day: products with a package on the market.
    unit_only = [ref for ref, p in marketed.items() if (p.findtext('Velvoitevarastointi'), p.findtext('VelvoitevarastointiTerveydenhuollonToimintayksikossa')) == ('0', '1')]
    assert len(unit_only) == 257 and any('378501' in packages[ref] for ref in unit_only)
    assert sum(p.findtext('Biosimilaari') == '1' for p in marketed.values()) == 206


@pytest.mark.parametrize('day,ledger_day', [('2026-12-04', '2026-12-04'), ('2026-12-11', '2026-12-11'), ('2026-12-18', '2026-12-19')])
def test_a_rebuilt_day_gives_the_ledger_and_the_counts_that_were_written_from_the_same_register(tmp_path, day, ledger_day):
    path = tmp_path / 'register.xml'
    assert history.main(['--rebuild', day, str(path)]) == 0
    snapshots = ROOT / 'data/snapshots'
    # A copy is not Fimea's file: without the check against the record it is refused, as every other file is.
    with pytest.raises(counts.CountsInputError):
        counts.inputs_of_the_ledger(ledger_day, ledger.LEDGER, path, snapshots)
    rows, written = counts.inputs_of_the_ledger(ledger_day, ledger.LEDGER, path, snapshots, history.source_sha256)
    snapshot = next(p for p in ledger.snapshot_candidates(ledger_day, snapshots) if ledger.sha256(p) == written[0]['shortages_sha256'])
    fields = ('vnr', 'group', 'impact', 'alternatives', 'register_date')
    written = [dict(r, impact=ledger.canonical_impact(r['impact'])) for r in written]
    # These days were written when a package whose register records disagree was still counted as an alternative. That is the only difference: with the disputed
    # packages of the group added, every row is the written one. On these days it is one package of one group.
    vnrs, members = {r['NordicArticleNumber'] for r in rows}, {}
    build.register(path, vnrs, vnrs, members=members, day=ledger_day)
    free = {group: [p for p in packs if is_available_alternative(p, vnrs, ledger_day, True)] for group, packs in members.items() if group in {r['group'] for r in written}}
    disputed = {group: {p['vnr'] for p in packs if p['disputed']} for group, packs in free.items()}
    assert {group: found for group, found in disputed.items() if found} == {'2108': {'080877'}}
    again = [dict(r, alternatives=(r['alternatives'] or 0) + len(disputed[r['group']])) if disputed.get(r['group']) else r for r in ledger.rows_for(ledger_day, rows, path, snapshot)]
    assert [[r[f] for f in fields] for r in again] == [[r[f] for f in fields] for r in written]
    # The counts look at every package of a holder, also at those that no shortage notice can name.
    saved = [json.loads(x) for x in (ROOT / f'data/ledger/counts/{ledger_day}.jsonl').read_text(encoding='utf-8').splitlines()]
    # A row that was saved before a field was added does not have it.
    again = [dict(r, holders_not_in_shortage=counts.holder_count(free[r['group']])) if disputed.get(r.get('group')) else r for r in counts.rows_for(ledger_day, rows, path, written)]
    # These days were also written when a company counted by the market flag alone and a group by the market dates alone. Two packages tell the two apart from the one rule
    # of today (triage.marketed_records): the records of 080877 (Avansor, group 2108) disagree on the flag, and one of group 2406 has the flag 0 after its date of entry.
    one_less = {('group', '2108'): ('on_market', 'holders_on_market'), **({('group', '2406'): ('on_market',)} if day != '2026-12-18' else {('company', 'Avansor Pharma Oy'): ('on_market', 'on_market_human')})}
    for row in again:
        for field in one_less.get((row['type'], row.get('group') or row.get('company')), ()):
            row[field] += 1
    assert len(again) == len(saved) and [{k: new.get(k) for k in old} for new, old in zip(again, saved)] == saved
    # The daily checks that need the register run on the copy, and only when it is compared with the record.
    status = {r.number: r.status for r in validate_daily.run(ledger_day, register_path=path, digest=history.source_sha256)}
    assert status[1] == status[5] == 'PASS'
    assert {r.number for r in validate_daily.run(ledger_day, register_path=path) if r.status == 'SKIP'} >= {1, 5}
