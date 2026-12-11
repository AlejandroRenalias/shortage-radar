"""Pack-size classes of the alternatives (scripts/pack_size.py), with small register and Kanta fixtures. No network."""
import csv
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import ledger
import pack_size as ps
import validate_daily as v
from medicine_pages import NOT_FOR_MEDICINE_PAGE

DAY = '2026-12-04'
GROUP = '0042'
SMALL, LARGE = '0000420030', '0000420100'
# vnr: (product, listed, Kaupan, Saatavuushairio). Listed in the shortage file: 100001 (group 0042), 200001 (group 0050, nothing else
# in it), 300001 (no group), 400001 (veterinary).
REGISTER = {
    '100001': ('a', True, '1', '0'),
    '100002': ('a', False, '1', '0'),   # holder Alfa
    '100003': ('b', False, '1', '0'),   # holder Beta
    '100004': ('b', False, '1', '0'),
    '100005': ('c', False, '0', '0'),   # not on the market: never counted
    '100006': ('c', False, '1', '1'),   # flagged short in the register: never counted
    '200001': ('d', True, '1', '0'),
    '300001': ('e', True, '1', '0'),
    '400001': ('f', True, '1', '0'),
}
PRODUCTS = {'a': (GROUP, 'N02', 'Alfa Oy'), 'b': (GROUP, 'N02', 'Beta Oy'), 'c': (GROUP, 'N02', 'Gamma Oy'),
            'd': ('0050', 'N02', 'Alfa Oy'), 'e': ('', 'N02', 'Alfa Oy'), 'f': ('', 'QN02', 'Alfa Oy')}
LISTED = {vnr for vnr, (_, listed, _, _) in REGISTER.items() if listed}
# vnr: (Kanta group, code)
CODES = {'100001': (GROUP, SMALL), '100002': (GROUP, SMALL), '100003': (GROUP, SMALL), '100004': (GROUP, LARGE),
         '100005': (GROUP, SMALL), '100006': (GROUP, SMALL), '200001': ('0050', '0000500030'), '300001': ('', '')}


def register_xml():
    packs = ''.join(f'<Pakkaus Laakevalmiste-ref="{product}"><VNR-numero>{vnr}</VNR-numero><Kaupanolo><Kaupan>{market}</Kaupan></Kaupanolo>'
                    f'<SaatavuushairioTiedot><Saatavuushairio>{short}</Saatavuushairio></SaatavuushairioTiedot></Pakkaus>'
                    for vnr, (product, _, market, short) in REGISTER.items())
    products = ''.join(f'<Laakevalmiste id="{key}"><Kauppanimi>Name {key}</Kauppanimi><ATC-koodi id="{atc}" value="x"/>'
                       f'<Substituutioryhma id="{group}" value="{group}"/><Myyntilupa><Haltija>{holder}</Haltija></Myyntilupa></Laakevalmiste>'
                       for key, (group, atc, holder) in PRODUCTS.items())
    return f'<Perusrekisteri><Ajopvm>{DAY}</Ajopvm>{packs}{products}</Perusrekisteri>'


def release_zip(version, start, end, codes):
    def element(vnr, group, code):
        substitution = f'<Laakevaihto><Substituutioryhma>{group}</Substituutioryhma><Substituutiokoodi>{code}</Substituutiokoodi><Viitehinta>100</Viitehinta></Laakevaihto>'
        return (f'<Laakepakkaus><Yksilointitiedot><Yksilointitunnus>{vnr}</Yksilointitunnus><TunnuksenTyyppi>1</TunnuksenTyyppi></Yksilointitiedot>{substitution}'
                '<Hintatiedot><VerollinenMyyntihinta>200</VerollinenMyyntihinta></Hintatiedot><Korvausluokka koodi="P"/><MuutTiedot><Poistumassa>0</Poistumassa></MuutTiedot></Laakepakkaus>')
    # The save step wants a value in every column somewhere: one package outside the fixture register gives it.
    packages = ''.join(element(vnr, *pair) for vnr, pair in {**codes, '999999': ('0999', '0009990001')}.items())
    xml = (f'<Laaketietokanta xmlns="http://www.kanta.fi/skeemat/laaketietokanta/2022"><Versionumero>{version}</Versionumero>'
           f'<Voimassaoloaika><Alkupvm>{start}</Alkupvm><Loppupvm>{end}</Loppupvm></Voimassaoloaika>{packages}</Laaketietokanta>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr('export.xml', xml)
    return data.getvalue()


def save_releases(folder, *releases):
    """Each release: (version, valid_from, valid_to, codes, status)."""
    entries = []
    (folder / 'releases').mkdir(parents=True, exist_ok=True)
    for version, start, end, codes, status in releases:
        data = release_zip(version, start, end, codes)
        name = f'releases/{version}.zip'
        (folder / name).write_bytes(data)
        entries.append({'version': version, 'status': status, 'valid_from': start, 'valid_to': end, 'file': name,
                        'sha256': hashlib.sha256(data).hexdigest(), 'sha512': hashlib.sha512(data).hexdigest()})
    (folder / 'manifest.json').write_text(json.dumps(entries), encoding='utf-8')
    return folder


def current(codes=CODES, status='ok'):
    return ('2026.024', '2026-12-01', '2026-12-14', codes, status)


@pytest.fixture
def data(tmp_path):
    path = tmp_path / 'register.xml'
    path.write_text(register_xml(), encoding='utf-8')
    members, packs = {}, {}
    products = build.register(path, set(REGISTER), LISTED, members=members, day=DAY, packs=packs)
    return tmp_path, products, members, packs


def assess(data, codes=CODES, releases=None, day=DAY, listed=LISTED):
    tmp_path, products, members, packs = data
    folder = save_releases(tmp_path / 'kanta', *(releases or [current(codes)]))
    return ps.assess(day, listed, products, members, build.group_key, packs, folder)


def fields(value, same=None, other=None, holders=None):
    return {'alternative_pack_size': value, 'same_size_alternatives': same, 'other_size_alternatives': other, 'same_size_holders': holders}


def test_each_value_and_the_counts(data):
    found, release = assess(data)
    assert release.ok and release.version == '2026.024'
    # 100002, 100003 (same class), 100004 (other class); the one off the market and the one flagged short are not counted.
    assert found['100001'] == fields('same_size', 2, 1, 2)
    assert data[1]['100001']['other_packages_count'] == 3
    assert found['200001'] == fields('none', 0, 0, 0)
    assert found['300001'] == fields('unknown')  # no group, so no code
    assert found['400001'] == fields(None)  # veterinary


def test_other_size_only_needs_a_code_on_every_alternative(data):
    other = dict(CODES, **{'100002': (GROUP, LARGE), '100003': (GROUP, LARGE)})
    assert assess(data, other)[0]['100001'] == fields('other_size_only', 0, 3, 0)


@pytest.mark.parametrize('broken', [
    {'100003': (GROUP, '')},            # the alternative has no code
    {'100003': None},                   # the alternative is not in Kanta
    {'100003': ('0099', LARGE)},        # Kanta puts the alternative in another group: its code is not used
    {'100001': (GROUP, '')},            # the package itself has no code
])
def test_a_missing_code_is_unknown_never_another_size(data, broken):
    codes = dict(CODES, **{'100002': (GROUP, LARGE), '100003': (GROUP, LARGE)})
    codes.update(broken)
    codes = {k: val for k, val in codes.items() if val is not None}
    found, release = assess(data, codes)
    assert release.ok and found['100001'] == fields('unknown')


def test_a_same_size_alternative_counts_although_another_has_no_code(data):
    found, _ = assess(data, dict(CODES, **{'100003': (GROUP, '')}))
    # Only confirmed packages are counted: 3 alternatives, 1 same size, 1 other size, 1 without a code.
    assert found['100001'] == fields('same_size', 1, 1, 1)


def test_the_release_that_covers_the_day_is_used_never_the_latest(data):
    other = dict(CODES, **{'100002': (GROUP, LARGE), '100003': (GROUP, LARGE)})
    releases = [current(), ('2026.025', '2026-12-15', '2026-12-31', other, 'ok')]
    assert assess(data, releases=releases)[1].version == '2026.024'
    assert assess(data, releases=releases, day='2026-12-14')[1].version == '2026.024'  # both ends of the period count
    assert assess(data, releases=releases, day='2026-12-15')[1].version == '2026.025'
    # A correction of the same period has a higher version; one that failed its checks is not used.
    corrected = ('2026.026', '2026-12-01', '2026-12-14', other, 'ok')
    assert assess(data, releases=[current(), corrected])[0]['100001']['alternative_pack_size'] == 'other_size_only'
    failed = ('2026.026', '2026-12-01', '2026-12-14', other, 'validation_failed')
    assert assess(data, releases=[current(), failed])[1].version == '2026.024'


@pytest.mark.parametrize('bad', [
    {k: val for k, val in CODES.items() if k != '200001'},   # too few listed packages found
    dict(CODES, **{'200001': ('0051', '0000510030')}),       # another group than the register's
])
def test_a_release_that_fails_the_checks_leaves_the_last_valid_one_of_the_day(data, capsys, bad):
    corrected = ('2026.026', '2026-12-01', '2026-12-14', bad, 'ok')
    found, release = assess(data, releases=[current(), corrected])
    assert release.ok and release.version == '2026.024' and found == assess(data)[0]
    assert '::warning::Kanta 2026.026 is not used, 2026.024 is used instead' in capsys.readouterr().out
    # An older release that does not cover the day is never the fallback.
    expired = ('2026.023', '2026-11-15', '2026-11-30', CODES, 'ok')
    found, release = assess(data, releases=[expired, corrected])
    assert not release.ok and release.version == '2026.026'
    unknown_for_every_human_package(found)


def unknown_for_every_human_package(found):
    assert found['400001'] == fields(None)
    assert all(found[vnr] == fields('unknown') for vnr in LISTED - {'400001'})


@pytest.mark.parametrize('releases, reason', [
    ([('2026.023', '2026-11-15', '2026-11-30', CODES, 'ok')], 'covers'),                      # out of date
    ([current(status='validation_failed')], 'covers'),
    ([current({k: val for k, val in CODES.items() if k != '200001'})], 'only 2 of 3'),        # too few listed packages found
    ([current(dict(CODES, **{'200001': ('0051', '0000510030')}))], 'group differs'),          # another group than the register's
    ([current(dict(CODES, **{'200001': ('', '')}))], 'group differs'),
    ([current(dict(CODES, **{'300001': ('0042', SMALL)}))], 'group differs'),
])
def test_a_failed_check_gives_unknown(data, releases, reason):
    found, release = assess(data, releases=releases)
    assert not release.ok and reason in release.reason
    unknown_for_every_human_package(found)


def test_a_changed_file_a_damaged_manifest_or_no_data_gives_unknown(data):
    tmp_path, products, members, packs = data
    folder = save_releases(tmp_path / 'kanta', current())
    (folder / 'releases/2026.024.zip').write_bytes(release_zip('2026.024', '2026-12-01', '2026-12-14', dict(CODES, **{'100004': (GROUP, SMALL)})))
    for target in (folder, tmp_path / 'nothing'):
        found, release = ps.assess(DAY, LISTED, products, members, build.group_key, packs, target)
        assert not release.ok
        unknown_for_every_human_package(found)
    assert 'hash' in ps.load(DAY, folder).reason
    (folder / 'manifest.json').write_text('[{', encoding='utf-8')
    assert not ps.load(DAY, folder).ok


def test_the_validity_dates_of_the_file_must_be_those_of_the_manifest(data):
    folder = save_releases(data[0] / 'kanta', current())
    entries = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    entries[0]['valid_to'] = '2026-12-31'
    (folder / 'manifest.json').write_text(json.dumps(entries), encoding='utf-8')
    release = ps.load('2026-12-20', folder)
    assert not release.ok and 'manifest says' in release.reason


SNAPSHOT = 'NordicArticleNumber;Valid;UnavailableFrom;EndingDate;DateOfTheNotification;Updated;Company\n' + ''.join(
    f'{vnr};K;2026-11-01;2026-12-31;2026-10-01;2026-11-01;Company\n' for vnr in sorted(LISTED))


def repository(tmp_path, monkeypatch, releases=(current(),)):
    (tmp_path / 'data/snapshots').mkdir(parents=True)
    (tmp_path / 'data/snapshots/2026-12-04.txt').write_text(SNAPSHOT, encoding='utf-8')
    register = tmp_path / 'data/source/register.xml'
    register.parent.mkdir()
    register.write_text(register_xml(), encoding='utf-8')
    save_releases(tmp_path / 'data/kanta', *releases)
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.setattr(ledger, 'ROOT', tmp_path)
    return register


def test_the_ledger_writes_the_fields_and_the_release_and_the_daily_check_passes(tmp_path, monkeypatch):
    register = repository(tmp_path, monkeypatch)
    ledger.record(DAY, tmp_path / 'ledger', register)
    rows = {r['vnr']: r for r in ledger.read_rows(tmp_path / 'ledger')}
    assert {k: rows['100001'][k] for k in ps.FIELDS} == fields('same_size', 2, 1, 2)
    assert rows['100001']['kanta_version'] == '2026.024' and len(rows['100001']['kanta_sha256']) == 64
    result = v.check_pack_size(list(rows.values()))
    assert result.status == 'PASS' and result.message == 'same_size 1, other_size_only 0, none 1, unknown 1'


def test_the_build_writes_the_fields_to_the_json_and_csv_with_the_kela_credit(tmp_path, monkeypatch):
    repository(tmp_path, monkeypatch)
    (tmp_path / 'site').mkdir()
    monkeypatch.setattr(build, 'read_rss_counts', lambda: [])
    monkeypatch.setattr(build, 'helsinki_today', lambda: DAY)
    build.build()
    events = {e['NordicArticleNumber']: e for e in json.loads((tmp_path / 'site/current.json').read_text(encoding='utf-8'))['events']}
    assert {k: events['100001'][k] for k in ps.FIELDS} == fields('same_size', 2, 1, 2)
    assert {k: events['400001'][k] for k in ps.FIELDS} == fields(None)
    records = {r['VNR']: r for r in csv.DictReader((tmp_path / 'site/shortages.csv').read_text(encoding='utf-8-sig').splitlines())}
    assert [records['100001'][k] for k in ('alternative pack size', 'same size alternatives', 'other size alternatives', 'same size holders')] == ['same_size', '2', '1', '2']
    assert records['200001']['same size alternatives'] == '0' and records['400001']['alternative pack size'] == '' and records['300001']['same size holders'] == ''
    metadata = json.loads((tmp_path / 'site/current.json').read_text(encoding='utf-8'))['source_metadata']
    assert metadata['kanta'] == {'used': True, 'version': '2026.024', 'valid_from': '2026-12-01', 'valid_to': '2026-12-14'}
    for credit in (metadata['source_credit'], records['100001']['source credit']):
        assert 'Kela' in credit and 'CC BY 4.0' in credit and 'changed the data' in credit and 'release 2026.024' in credit
    # Without a usable release the build goes on, says unknown and credits no Kela data.
    monkeypatch.setattr(build, 'helsinki_today', lambda: '2026-12-20')
    build.build()
    data = json.loads((tmp_path / 'site/current.json').read_text(encoding='utf-8'))
    events = {e['NordicArticleNumber']: e for e in data['events']}
    assert events['100001']['alternative_pack_size'] == 'unknown' and events['100001']['impact'] == 'substitute'
    assert data['source_metadata']['kanta']['used'] is False and 'Kela' not in data['source_metadata']['source_credit']


def test_medicine_pages_do_not_get_the_fields():
    assert set(ps.FIELDS) <= set(NOT_FOR_MEDICINE_PAGE)


@pytest.mark.parametrize(('case', 'reverse'), [
    ('historical', False), ('historical', True),
    ('overlap', False), ('overlap', True),
    ('name_conflict', False), ('name_conflict', True),
    ('exit_on_build_day', True), ('single', False),
])
def test_topimax_exact_register_rows_in_package_page(tmp_path, monkeypatch, case, reverse):
    vnr = '018486'
    day = '2026-12-06'
    codes = {**CODES, vnr: ('1484', '0014840060'), '018487': ('1484', '0014840060')}
    register = repository(tmp_path, monkeypatch, releases=(current(codes),))
    snapshot = tmp_path / 'data/snapshots/2026-12-04.txt'
    notice = f'{vnr};K;2026-11-01;2026-12-31;2026-10-01;2026-11-01;Paranova'
    snapshot.write_text(SNAPSHOT + notice + '\n', encoding='utf-8')

    def pack(number, ref, market, entry, exit_='', short='0'):
        return (f'<Pakkaus Laakevalmiste-ref="{ref}"><VNR-numero>{number}</VNR-numero>'
                '<Pakkauskokoteksti>60</Pakkauskokoteksti><Kaupanolo>'
                f'<Kaupan>{market}</Kaupan><Kauppaantulopaiva>{entry}</Kauppaantulopaiva>'
                f'<Kaupastapoistumispaiva>{exit_}</Kaupastapoistumispaiva></Kaupanolo>'
                f'<SaatavuushairioTiedot><Saatavuushairio>{short}</Saatavuushairio></SaatavuushairioTiedot></Pakkaus>')

    ambiguous = case in ('overlap', 'name_conflict')
    exit_ = '2026-12-07' if ambiguous else day if case == 'exit_on_build_day' else '2005-10-30'
    old = pack(vnr, 'REL17080', '0', '2004-04-15', exit_)
    marketed = pack(vnr, 'REL47768', '1', '2016-07-01', short='1')
    rows = [marketed] if case == 'single' else [old, marketed]
    if reverse:
        rows.reverse()
    old_name = 'AuditFormerBrand' if case == 'name_conflict' else 'Topimax'
    products = ''.join(
        f'<Laakevalmiste id="{ref}"><Kauppanimi>{name}</Kauppanimi><Vahvuus>100 mg</Vahvuus>'
        f'<ATC-koodi id="N03"/><Substituutioryhma value="{group}"/></Laakevalmiste>'
        for ref, group, name in [('REL17080', '', old_name), ('REL47768', '1484', 'Topimax')]
    )
    xml = register_xml().replace('</Perusrekisteri>', ''.join(rows) + pack('018487', 'REL47768', '1', '2016-07-01')
                                 + products + '</Perusrekisteri>')
    register.write_text(xml, encoding='utf-8')
    (tmp_path / 'site').mkdir()
    monkeypatch.setattr(build, 'read_rss_counts', lambda: [])
    monkeypatch.setattr(build, 'helsinki_today', lambda: day)
    build.build()

    shard = json.loads((tmp_path / 'site/p/86.json').read_text(encoding='utf-8'))
    event, = shard['events']
    source, = [row for row in build.read_snapshot(snapshot) if row['NordicArticleNumber'] == vnr]
    assert {key: event[key] for key in source} == source
    assert event['current_vnr'] == vnr
    data = json.loads((tmp_path / 'site/current.json').read_text(encoding='utf-8'))
    search_event = next(e for e in data['events'] if e['NordicArticleNumber'] == vnr)
    assert 'unresolved_search' not in event
    if case == 'name_conflict':
        assert 'name' not in event and 'name' not in search_event
        assert search_event['unresolved_search'] == [
            {'name': name, 'strength': '100 mg', 'substances': '', 'substance_fi': ''}
            for name in ('AuditFormerBrand', 'Topimax')
        ]
    else:
        assert event['name'] == 'Topimax'
        assert 'unresolved_search' not in search_event
    if ambiguous:
        assert event['substitution_group'] is None
        assert event['impact'] == 'unknown'
        assert event['other_packages_count'] is None
        assert vnr not in shard['market'] and vnr not in shard['pack_sizes']
        assert shard['groups'] == {}
        assert event['alternative_pack_size'] == 'unknown'
    else:
        assert event['substitution_group'] == '1484'
        assert shard['market'][vnr] == 'yes'
        assert event['impact'] == 'substitute'
        assert [p['vnr'] for p in shard['groups']['1484']['available']] == ['018487']
        assert shard['pack_sizes'][vnr] == {'018487': 'same'}
        assert event['alternative_pack_size'] == 'same_size'
    assert shard['source_metadata']['kanta']['used']


def ledger_row(value, same=None, other=None, holders=None, impact='substitute', alternatives=3, sha='k'):
    return dict(fields(value, same, other, holders), vnr='100001', impact=impact, alternatives=alternatives, kanta_sha256=sha)


@pytest.mark.parametrize('row', [
    ledger_row('same_size', 2, 1, 2),
    ledger_row('other_size_only', 0, 3, 0),
    ledger_row('none', 0, 0, 0, impact='no_alternative', alternatives=0),
    ledger_row('unknown'),
    ledger_row('unknown', impact='nogroup', alternatives=None, sha=None),
    ledger_row(None, impact='vet', alternatives=None),
])
def test_check_10_accepts(row):
    assert v.check_pack_size([row]).status == 'PASS'


@pytest.mark.parametrize('row', [
    ledger_row(None),                                    # a human package without a value
    ledger_row('maybe'),
    ledger_row('unknown', 0, 0, 0),
    ledger_row('other_size_only', 0, 2, 0),              # one alternative has no code: it cannot be other_size_only
    ledger_row('other_size_only', 1, 2, 1),
    ledger_row('same_size', 0, 1, 0),
    ledger_row('same_size', 3, 1, 1),                    # more than the alternatives
    ledger_row('same_size', 1, 0, 2),                    # more holders than packages
    ledger_row('same_size', 2, 1, 2, sha=None),          # a value without a release
    ledger_row('none', 0, 0, 0),                         # the group has alternatives
    ledger_row('same_size', 1, 0, 1, impact='nogroup', alternatives=None),
    ledger_row('unknown', impact='vet', alternatives=None),
])
def test_check_10_fails(row):
    assert v.check_pack_size([row]).status == 'FAIL'


def test_check_10_and_rows_from_before_the_fields():
    old = {'vnr': '1', 'impact': 'substitute', 'alternatives': 1}
    assert v.check_pack_size([old, old]).status == 'SKIP'
    assert v.check_pack_size([old, ledger_row('unknown')]).status == 'FAIL'  # a day is written by one run: all rows or none


def test_the_daily_kanta_check_reports_pass_or_fail(tmp_path, monkeypatch, capsys):
    repository(tmp_path, monkeypatch)
    out = tmp_path / 'out'
    monkeypatch.setenv('GITHUB_OUTPUT', str(out))
    monkeypatch.setenv('LEDGER_DAY', DAY)
    assert ps.main() == 0 and out.read_text(encoding='utf-8').splitlines()[-1] == 'status=pass'
    monkeypatch.setenv('LEDGER_DAY', '2026-12-20')
    assert ps.main() == 1 and out.read_text(encoding='utf-8').splitlines()[-1] == 'status=fail'
    (tmp_path / 'data/source/register.xml').unlink()  # a check that cannot run is reported too
    assert ps.main() == 1 and 'could not run' in capsys.readouterr().out


def test_the_workflow_runs_the_kanta_check_and_opens_its_own_alert():
    text = (Path(__file__).resolve().parents[1] / '.github/workflows/archive.yml').read_text(encoding='utf-8')
    assert text.index('python scripts/ledger.py') < text.index('python scripts/pack_size.py') < text.index('name: Commit changes')
    step = text.split('id: kanta_check', 1)[1].split('- name:', 1)[0]
    assert 'continue-on-error: true' in step  # never stops the archive
    assert 'PIPELINE=kanta-pack-size RESULT=failure' in text and 'PIPELINE=kanta-pack-size RESULT=success' in text
    from pipeline_alert import MEANING
    assert 'kanta-pack-size' in MEANING
