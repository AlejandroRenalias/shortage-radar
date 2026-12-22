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
from source_age import register_date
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
    assert all(ET.fromstring(x) is not None for x in lines[3:-2]) and lines[-2:] == ['</Perusrekisteri>', '']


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
    records = history.text('2026-11-26', week[0]).split('\n', 3)[3]
    assert facts == {'register_file': metadata['register_file'], 'register_last_modified': metadata['register_last_modified'], 'register_sha256': ledger.sha256(source),
                     'records_sha256': history.sha256(records)}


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


@pytest.mark.parametrize('day', ['2026-11-26', '2026-11-25', '2026-11-23', '2026-10-01'])
def test_a_register_that_is_not_later_than_the_last_day_adds_and_changes_nothing(week, tmp_path, day):
    before = {p.name: p.read_bytes() for p in week[0].iterdir()}
    assert add(tmp_path, day, ('One', 'Another name')) is None
    assert {p.name: p.read_bytes() for p in week[0].iterdir()} == before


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


DAMAGE = [cut_short, edited, wrong_base, Path.unlink, folder_instead, *(lambda p, content=content: p.write_bytes(content) for content in (
    b'', b'[]\n', b'{}\n', b'\xff\n', b'[' * 100_000 + b'\n'))]


@pytest.fixture
def run(tmp_path, monkeypatch):
    """The script as the archive job runs it, with the register of a day."""
    real_record, real_damaged = history.record, history.damaged

    def go(day, change=('', '')):
        monkeypatch.setattr(history, 'record', lambda: real_record(tmp_path / 'history', *register(tmp_path, day, change)))
        monkeypatch.setattr(history, 'damaged', lambda: real_damaged(tmp_path / 'history'))
        return history.main([])
    return go


@pytest.mark.parametrize('damage', DAMAGE)
def test_damage_in_the_chain_is_an_error_and_the_next_day_is_a_whole_copy(week, tmp_path, run, capsys, damage):
    folder, expected = week
    damage(folder / '2026-11-24.jsonl')
    with pytest.raises(ValueError):
        history.text('2026-11-26', folder)
    assert history.text('2026-11-23', folder) == expected['2026-11-23']  # the days before it can still be read
    assert history.main(['--check', str(folder / '2026-11-26.jsonl')]) == 1 and '2026-11-26.jsonl cannot be used' in capsys.readouterr().out
    # The new day does not depend on the damaged one.
    assert run('2026-11-27') == 1 and '2026-11-26.jsonl cannot be rebuilt' in capsys.readouterr().out
    assert (folder / '2026-11-27.xml.xz').exists() and history.text('2026-11-27', folder) == history.copy_of(*register(tmp_path, '2026-11-27'))


def test_damage_is_reported_until_the_file_is_restored(week, run):
    path = week[0] / '2026-11-26.jsonl'
    whole = path.read_bytes()
    assert run('2026-11-26') == 0
    cut_short(path)
    # A run with nothing to add, the run that records the next day, a second run of that day, and the days after it.
    assert [run(day) for day in ('2026-11-26', '2026-11-27', '2026-11-27', '2026-11-28')] == [1, 1, 1, 1]
    assert (week[0] / '2026-11-28.jsonl').exists()  # an ordinary day again
    path.write_bytes(whole)
    assert run('2026-11-28') == 0
    cut_short(path)
    assert [run('2026-12-27'), run('2026-12-28')] == [1, 0]  # after a month it is no longer said in every run


@pytest.mark.parametrize('damage', DAMAGE)
def test_a_damaged_last_day_does_not_stop_a_new_month(week, run, damage):
    damage(week[0] / '2026-11-26.jsonl')
    assert run('2026-12-01') in (0, 1) and history.text('2026-12-01', week[0])


@pytest.mark.parametrize('change', [lambda copy: copy + copy, lambda copy: copy.replace('Alfa Pharma', 'Beta Pharma', 1), lambda copy: copy[:-1], lambda copy: copy.replace('2026-11-26', '2026-11-25')])
def test_a_whole_copy_with_other_content_is_refused(week, change):
    path = week[0] / '2026-11-26.xml.xz'
    copy = history.text('2026-11-26', week[0])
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


def test_an_interrupted_write_leaves_no_day_and_a_later_run_records_it(tmp_path, monkeypatch):
    real = os.replace
    monkeypatch.setattr(history.os, 'replace', lambda *_: (_ for _ in ()).throw(OSError('killed')))
    with pytest.raises(OSError):
        add(tmp_path, '2026-11-24')
    assert list((tmp_path / 'history').iterdir()) == []
    monkeypatch.setattr(history.os, 'replace', real)
    (tmp_path / 'history/.tmp-2026-11-24.xml.xz').write_bytes(b'half')
    assert add(tmp_path, '2026-11-24').name == '2026-11-24.xml.xz' and list(history.files(tmp_path / 'history')) == ['2026-11-24']


def test_rebuild_writes_a_register_file(week, tmp_path, monkeypatch):
    monkeypatch.setattr(history, 'text', lambda day, text=history.text: text(day, week[0]))
    assert history.main(['--rebuild', '2026-11-24', str(tmp_path / 'out.xml')]) == 0
    assert (tmp_path / 'out.xml').read_text(encoding='utf-8') == week[1]['2026-11-24']


# The committed record.
def test_the_last_committed_day_can_be_rebuilt():
    days = list(history.files())
    assert days[0] == '2026-12-04'  # the first whole register that was kept; no earlier day is filled in
    assert history.text(days[-1])


@pytest.mark.parametrize('day,ledger_day', [('2026-12-04', '2026-12-04'), ('2026-12-11', '2026-12-11'), ('2026-12-18', '2026-12-19')])
def test_a_rebuilt_day_gives_the_ledger_and_the_counts_that_were_written_from_the_same_register(tmp_path, day, ledger_day):
    copy = history.text(day)
    written = [r for r in ledger.read_rows() if r['date'] == ledger_day]
    assert {r['register_sha256'] for r in written} == {history.facts_of(copy)['register_sha256']}
    path = tmp_path / 'register.xml'
    path.write_text(copy, encoding='utf-8')
    listed = {r['shortages_sha256'] for r in written}
    snapshot = next(p for p in ledger.snapshot_candidates(ledger_day, ROOT / 'data/snapshots') if ledger.sha256(p) in listed)
    rows, fields = build.read_snapshot(snapshot), ('vnr', 'group', 'impact', 'alternatives', 'register_date')
    assert [[r[f] for f in fields] for r in ledger.rows_for(ledger_day, rows, path, snapshot)] == [[r[f] for f in fields] for r in written]
    # The counts look at every package of a holder, also at those that no shortage notice can name.
    saved = [json.loads(x) for x in (ROOT / f'data/ledger/counts/{ledger_day}.jsonl').read_text(encoding='utf-8').splitlines()]
    # A row that was saved before a field was added does not have it.
    again = counts.rows_for(ledger_day, rows, path, written)
    assert len(again) == len(saved) and [{k: new.get(k) for k in old} for new, old in zip(again, saved)] == saved
