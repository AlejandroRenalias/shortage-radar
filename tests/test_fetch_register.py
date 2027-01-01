"""The basic register source and the change to a new register file, simulated with small fake register files."""
import hashlib
import json
import lzma
import re
import shutil
import subprocess
import sys
import urllib.error
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_groups
import build
import counts
import fetch_register
import ledger
import record_triage
import register_check
import source_age
import validate_daily
from test_counts import find_bash, git

TODAY = date(2026, 12, 4)
JANUARY = date(2027, 1, 8)
OLD, NEW = 'Perusrekisteri2026.xml', 'Perusrekisteri2027.xml'
PACKAGES = 40
SNAPSHOT = ('NordicArticleNumber;Valid;UnavailableFrom;EndingDate;DateOfTheNotification;Updated;Company\n'
            + ''.join(f'{100000 + i};K;2026-11-01;2027-03-01;2026-10-20;2026-11-01;Yritys\n' for i in range(0, 8)))


def register(run_date='2026-12-04', first=100000, number=PACKAGES, kept=PACKAGES):
    """A small register with every field the code reads. Packages come in pairs that share a substitution group."""
    packages, products = [], []
    for i in range(number):
        packages.append(
            f'<Pakkaus Laakevalmiste-ref="REL{i}"><VNR-numero>{first + i if i < kept else 500000 + i}</VNR-numero><VanhaVNR>{900000 + i}</VanhaVNR>'
            '<Pakkauskokoteksti>30</Pakkauskokoteksti><Pakkauskokoyksikko id="kpl" value="kpl"/>'
            '<SaatavuushairioTiedot><Saatavuushairio>0</Saatavuushairio></SaatavuushairioTiedot>'
            '<Kaupanolo><Kaupan>1</Kaupan><Kauppaantulopaiva>2020-01-01</Kauppaantulopaiva><Kaupastapoistumispaiva>2019-01-01</Kaupastapoistumispaiva></Kaupanolo>'
            '<Pakkaus_Laakeaine Laakeaine-ref="RES1"/></Pakkaus>')
        products.append(
            f'<Laakevalmiste id="REL{i}"><Kauppanimi>Valmiste {i}</Kauppanimi><Vahvuus>5 mg</Vahvuus><ATC-koodi id="C09AA02" value="enalapriili"/>'
            f'<Laakemuoto id="1" value="tabletti"/><Substituutioryhma value="{i // 2:04d}"/><Antoreitti id="1" value="suun kautta"/>'
            '<Myyntilupa><Haltija>Yritys</Haltija></Myyntilupa><EUKriittinenValmiste>0</EUKriittinenValmiste></Laakevalmiste>')
    return (f'<Perusrekisteri><Versiotiedot><Ajopvm>{run_date}</Ajopvm></Versiotiedot>{"".join(packages)}{"".join(products)}'
            '<Laakeaine id="RES1"><VaikuttavaAine><Aine value="Enalapril"/></VaikuttavaAine></Laakeaine></Perusrekisteri>').encode()


@pytest.fixture
def folder(tmp_path, monkeypatch):
    (tmp_path / 'data/source').mkdir(parents=True)
    (tmp_path / 'data/snapshots').mkdir()
    (tmp_path / 'data/snapshots/2026-12-04.txt').write_text(SNAPSHOT, encoding='utf-8')
    approve(tmp_path, OLD)
    for module in (fetch_register, build, ledger, counts, validate_daily):
        monkeypatch.setattr(module, 'ROOT', tmp_path)
    monkeypatch.setattr(fetch_register, 'MIN_BYTES', 10)
    monkeypatch.setattr(register_check, 'MIN_VNRS', 20)
    monkeypatch.setattr(register_check, 'MAX_VNRS', 60)
    monkeypatch.delenv('GITHUB_OUTPUT', raising=False)
    monkeypatch.delenv('LEDGER_DAY', raising=False)
    commit_copy(register('2026-12-01'))
    return tmp_path


def commit_copy(data, name=OLD):
    """The checked copy the repository keeps."""
    facts = register_check.read(data)[0]
    fetch_register.save_baseline(data, {'register_last_modified': f'modified {name}', 'register_date': facts.run_date, 'register_file': name,
                                        'sha256': hashlib.sha256(data).hexdigest(), 'vnr_count': len(facts.vnrs)})


def copy_in_repository(folder):
    return lzma.decompress((folder / fetch_register.BASELINE).read_bytes()), json.loads((folder / fetch_register.BASELINE_FACTS).read_text(encoding='utf-8'))


def approve(folder, name):
    (folder / fetch_register.APPROVED).write_text(json.dumps({'file': name}), encoding='utf-8')


def serve(monkeypatch, files):
    """`files` maps a file name to its bytes; any other name is a 404. Returns the names downloaded."""
    asked = []

    def download(url):
        name = url.rsplit('/', 1)[1]
        asked.append(name)
        if name not in files:
            raise urllib.error.HTTPError(url, 404, 'Not Found', {}, None)
        return files[name], f'modified {name}'

    monkeypatch.setattr(fetch_register, 'download', download)
    monkeypatch.setattr(fetch_register, 'exists', lambda url: url.rsplit('/', 1)[1] in files)
    return asked


def run(folder, monkeypatch, today=TODAY, look_for_next=True, update_baseline=False):
    """The fetch as the archive job runs it (a publisher: both flags off); returns its step outputs."""
    output = folder / 'github-output'
    output.write_text('', encoding='utf-8')
    monkeypatch.setenv('GITHUB_OUTPUT', str(output))
    try:
        fetch_register.main(today, look_for_next=look_for_next, update_baseline=update_baseline)
    finally:
        monkeypatch.delenv('GITHUB_OUTPUT')
    return outputs(folder)


def outputs(folder):
    return dict(line.split('=', 1) for line in (folder / 'github-output').read_text(encoding='utf-8').splitlines())


def in_use(folder):
    return (folder / 'data/source/register.xml').read_bytes()


def metadata(folder):
    return json.loads((folder / 'data/source/register-metadata.json').read_text(encoding='utf-8'))


def ledger_and_counts(folder, day):
    """The daily ledger, the counts and the validation on the register in use: (rows, {check number: status})."""
    book, path = folder / 'data/ledger', folder / 'data/source/register.xml'
    assert ledger.record(day, folder=book, register_path=path) == 8
    assert counts.record(day, folder=book, register_path=path, snapshot_folder=folder / 'data/snapshots') > 0
    results = validate_daily.run(day, ledger_folder=book, register_path=path, snapshot_folder=folder / 'data/snapshots')
    return ledger.read_rows(book), {r.number: r.status for r in results}


def test_only_the_current_file(folder, monkeypatch):
    asked = serve(monkeypatch, {OLD: register()})
    assert run(folder, monkeypatch) == {'register_status': 'ok', 'next_register': 'none'}
    assert asked == [OLD] and in_use(folder) == register()
    assert metadata(folder) == {'register_last_modified': f'modified {OLD}', 'register_date': '2026-12-04', 'register_file': OLD}
    rows, checks = ledger_and_counts(folder, '2026-12-04')
    assert {r['register_date'] for r in rows} == {'2026-12-04'} and 'FAIL' not in checks.values()


def test_next_file_exists_and_the_current_one_is_fresh(folder, monkeypatch, capsys):
    serve(monkeypatch, {OLD: register(), NEW: register(number=PACKAGES + 1)})
    assert run(folder, monkeypatch) == {'register_status': 'ok', 'next_register': 'ready'}
    assert in_use(folder) == register() and metadata(folder)['register_file'] == OLD
    assert f'NEXT_REGISTER_READY: Fimea has {NEW}' in capsys.readouterr().out
    _, checks = ledger_and_counts(folder, '2026-12-04')
    assert 'FAIL' not in checks.values()


def test_current_file_stale_and_next_present(folder, monkeypatch):
    """January: the old file stops updating before the new one is approved. It stays in use, and nothing calls it current."""
    serve(monkeypatch, {OLD: register('2026-12-31'), NEW: register('2027-01-08')})
    assert run(folder, monkeypatch, JANUARY) == {'register_status': 'ok', 'next_register': 'ready'}
    assert metadata(folder)['register_date'] == '2026-12-31' and metadata(folder)['register_file'] == OLD
    assert {'file': 'register', 'date': '2026-12-31', 'days': 8} in source_age.stale_reasons(metadata(folder), JANUARY)
    rows, checks = ledger_and_counts(folder, '2027-01-08')
    assert {r['register_date'] for r in rows} == {'2026-12-31'}
    assert checks[6] == 'WARN' and 'FAIL' not in checks.values()


@pytest.mark.parametrize('broken, problem', [
    (lambda x: x.replace(b'VNR-numero', b'Tuotenumero'), 'VNRs'),
    (lambda x: x.replace(b'<Kaupan>1</Kaupan>', b'<Kaupan>true</Kaupan>'), 'not 0 or 1'),
    (lambda x: x.replace(b'<Substituutioryhma value=', b'<Substituutioryhma koodi='), 'Substituutioryhma@value'),
    (lambda x: x.replace(b'<Myyntilupa><Haltija>Yritys</Haltija></Myyntilupa>', b''), 'Myyntilupa/Haltija'),
    (lambda x: x.replace(b'<EUKriittinenValmiste>0</EUKriittinenValmiste>', b''), 'EUKriittinenValmiste'),
    (lambda x: x.replace(b'Laakevalmiste id="REL', b'Laakevalmiste id="P'), 'references'),
    (lambda x: register(first=200000), 'VNRs of the register in use'),
    (lambda x: register(number=10), 'expected 20 to 60'),
    (lambda x: x[:len(x) // 2], 'not readable XML'),
    (lambda x: x.replace(b'</Pakkaus><Laakevalmiste', b'</Pakkaus><Pakkaus Laakevalmiste-ref="REL0"><VanhaVNR>700000</VanhaVNR><Pakkaus_Laakeaine Laakeaine-ref="RES2"/></Pakkaus><Laakevalmiste', 1), 'for 1 package numbers (700000 RES2)'),  # only an old number
    (lambda x: x.replace(b'</VaikuttavaAine></Laakeaine>', b'</VaikuttavaAine><VaikuttavaAine><Maara>5</Maara></VaikuttavaAine></Laakeaine>'), 'an active substance cannot be read'),
    (lambda x: x.replace(b'</VaikuttavaAine></Laakeaine>', b'</VaikuttavaAine><VaikuttavaAine><Aine value=" "/></VaikuttavaAine></Laakeaine>'), 'an active substance cannot be read'),
    (lambda x: x.replace(b'<Pakkaus_Laakeaine Laakeaine-ref="RES1"/>', b'<Pakkaus_Laakeaine Laakeaine-ref="RES1"/><Pakkaus_Laakeaine Laakeaine-ref="RES2"/>', 1), 'for 2 package numbers (100000 RES2, 900000 RES2)'),
    (lambda x: x.replace(b'2026-12-04', b'2027-12-04'), 'in the future'),
    (lambda x: x.replace(b'2026-12-04', b'yesterday'), 'run date'),
    (lambda x: x.replace(b'2026-12-04', b'2026-11-01'), 'days old'),
])
def test_next_file_with_a_broken_structure(folder, monkeypatch, capsys, broken, problem):
    serve(monkeypatch, {OLD: register(), NEW: broken(register())})
    assert run(folder, monkeypatch) == {'register_status': 'ok', 'next_register': 'invalid'}
    assert in_use(folder) == register() and metadata(folder)['register_file'] == OLD
    log = capsys.readouterr().out
    assert 'NEXT_REGISTER_INVALID' in log and problem in log
    _, checks = ledger_and_counts(folder, '2026-12-04')
    assert 'FAIL' not in checks.values()


def test_after_the_approved_switch(folder, monkeypatch):
    files = {OLD: register('2026-12-31'), NEW: register('2027-01-08', number=PACKAGES + 1)}
    serve(monkeypatch, files)
    run(folder, monkeypatch, JANUARY)
    approve(folder, NEW)
    asked = serve(monkeypatch, files)
    assert run(folder, monkeypatch, JANUARY) == {'register_status': 'ok', 'next_register': 'none'}
    assert asked == [NEW] and in_use(folder) == files[NEW]
    assert metadata(folder)['register_file'] == NEW and metadata(folder)['register_date'] == '2027-01-08'
    _, checks = ledger_and_counts(folder, '2027-01-08')
    assert checks[6] == 'PASS' and 'FAIL' not in checks.values()


@pytest.mark.parametrize('replacement', [None, register('2027-01-08').replace(b'VNR-numero', b'Tuotenumero'), b'<Perusrekisteri>cut'],
                         ids=['removed', 'changed structure', 'cut'])
def test_an_unusable_approved_file_falls_back_to_the_committed_copy(folder, monkeypatch, capsys, replacement):
    """A clean machine: nothing is on disk but the checkout."""
    commit_copy(register('2026-12-31'))
    assert not (folder / 'data/source/register.xml').exists()
    serve(monkeypatch, {NEW: register('2027-01-08'), **({OLD: replacement} if replacement else {})})
    assert run(folder, monkeypatch, JANUARY) == {'register_status': 'fallback', 'next_register': 'ready'}
    assert in_use(folder) == register('2026-12-31')
    assert metadata(folder) == {'register_last_modified': f'modified {OLD}', 'register_date': '2026-12-31', 'register_file': OLD}
    assert 'REGISTER_FALLBACK' in capsys.readouterr().out
    rows, checks = ledger_and_counts(folder, '2027-01-08')
    assert {r['register_date'] for r in rows} == {'2026-12-31'} and checks[6] == 'WARN' and 'FAIL' not in checks.values()


@pytest.mark.parametrize('archive_job', [True, False], ids=['archive job', 'clean publisher build'])
def test_every_build_applies_the_overlap_check_against_the_committed_copy(folder, monkeypatch, capsys, archive_job):
    """34 of the 40 VNRs are kept and every shortage row still joins: refused everywhere, not only where an earlier download is on disk."""
    changed = register(kept=34)
    register_check.check(changed, TODAY, None, [str(100000 + i) for i in range(8)])  # only the overlap is wrong
    serve(monkeypatch, {OLD: changed, NEW: changed})
    found = run(folder, monkeypatch, look_for_next=archive_job, update_baseline=archive_job)
    assert found == dict({'register_status': 'fallback'}, **({'next_register': 'invalid'} if archive_job else {}))
    assert 'only 34 of the 40 VNRs' in capsys.readouterr().out
    assert in_use(folder) == register('2026-12-01') == copy_in_repository(folder)[0]


def test_a_wrongly_approved_file_is_not_used(folder, monkeypatch):
    """The approval is checked again at every fetch: a file with other VNRs does not replace the committed copy."""
    approve(folder, NEW)
    serve(monkeypatch, {OLD: register(), NEW: register(first=200000)})
    assert run(folder, monkeypatch, update_baseline=True)['register_status'] == 'fallback'
    assert in_use(folder) == register('2026-12-01') and metadata(folder)['register_file'] == OLD
    assert copy_in_repository(folder)[1]['register_file'] == OLD


def damage(folder, how):
    if how == 'missing':
        (folder / fetch_register.BASELINE).unlink()
    elif how == 'other bytes':
        (folder / fetch_register.BASELINE).write_bytes(lzma.compress(register('2026-12-02')))
    else:
        (folder / fetch_register.BASELINE).write_bytes((folder / fetch_register.BASELINE).read_bytes()[:50])


@pytest.mark.parametrize('how', ['missing', 'other bytes', 'cut'])
def test_without_a_usable_committed_copy_no_file_is_accepted(folder, monkeypatch, how):
    """The full check cannot be made, so even a good download is refused, and nothing unchecked stays on disk."""
    (folder / 'data/source/register.xml').write_bytes(b'previous')
    damage(folder, how)
    serve(monkeypatch, {OLD: register(), NEW: register()})
    with pytest.raises(fetch_register.RegisterSourceError, match='UNUSABLE.*committed copy cannot be used'):
        run(folder, monkeypatch, update_baseline=True)
    assert outputs(folder) == {'register_status': 'failed', 'next_register': 'unknown'}
    assert not (folder / 'data/source/register.xml').exists() and not (folder / 'data/source/register-metadata.json').exists()


@pytest.mark.parametrize('run_date, today, replaced', [
    ('2026-12-07', date(2026, 12, 7), False),   # 6 days newer
    ('2026-12-08', date(2026, 12, 8), True),    # 7 days newer
    ('2026-12-03', date(2026, 12, 8), True),    # Fimea stopped updating the file: its last version is kept
    ('2026-11-20', date(2026, 12, 4), False),   # never an older one
])
def test_when_the_committed_copy_is_replaced(folder, monkeypatch, run_date, today, replaced):
    serve(monkeypatch, {OLD: register(run_date)})
    run(folder, monkeypatch, today, update_baseline=True)
    data, info = copy_in_repository(folder)
    assert data == register(run_date if replaced else '2026-12-01')
    assert info['register_date'] == (run_date if replaced else '2026-12-01') and info['vnr_count'] == PACKAGES
    assert info['sha256'] == hashlib.sha256(data).hexdigest()


def test_only_the_archive_job_replaces_the_committed_copy(folder, monkeypatch):
    serve(monkeypatch, {OLD: register('2026-12-20')})
    run(folder, monkeypatch, date(2026, 12, 20), look_for_next=False)
    assert copy_in_repository(folder)[0] == register('2026-12-01')


def test_flags_with_white_space_are_read_like_plain_flags(folder, tmp_path):
    """XML allows white space around the value. The check and every reader use triage.register_flag."""
    plain = register()
    padded = plain.replace(b'<Kaupan>1</Kaupan>', b'<Kaupan>\n  1 </Kaupan>').replace(b'<Saatavuushairio>0<', b'<Saatavuushairio> 0 <')
    assert padded != plain
    register_check.check(padded, TODAY, register_check.read(plain)[0])
    wanted = {str(100000 + i) for i in range(8)}
    seen = []
    for name, data in (('plain.xml', plain), ('padded.xml', padded)):
        path = tmp_path / name
        path.write_bytes(data)
        members, audit_members = {}, audit_groups.read_register(path)
        products = build.register(path, wanted, wanted, members=members, day='2026-12-04')
        seen.append((products, members, counts.holder_pass(path, wanted), ledger.rows_for('2026-12-04', build.read_snapshot(folder / 'data/snapshots/2026-12-04.txt'), path, folder / 'data/snapshots/2026-12-04.txt'),
                     [(p['market'], p['shortage_flag']) for p in audit_members]))
    (products, members, holders, rows, audit), padded_seen = seen
    assert padded_seen[:3] == (products, members, holders) and padded_seen[4] == audit
    assert holders[0]['Yritys']['on_market'] == PACKAGES and audit[0] == ('1', '0')
    strip_hash = lambda out: [{k: v for k, v in r.items() if k != 'register_sha256'} for r in out]
    assert strip_hash(padded_seen[3]) == strip_hash(rows)


@pytest.mark.parametrize('change', [
    lambda x: x.replace(b'</Perusrekisteri>', b''.join(b'<Laakeaine id="RES%d"><VaikuttavaAine><Aine value="Enalapril"/></VaikuttavaAine></Laakeaine>' % i for i in range(20, 60))
                        + b'<Laakeaine id="RES9"><VaikuttavaAine/></Laakeaine></Perusrekisteri>'),  # no package uses RES9
    lambda x: x.replace(b'</VaikuttavaAine></Laakeaine>', b'</VaikuttavaAine><VaikuttavaAine><Aine value="Valsartan"/></VaikuttavaAine></Laakeaine>'),
])
def test_a_register_with_every_used_ingredient_named_is_accepted(folder, change):
    register_check.check(change(register()), TODAY)


def test_the_repository_has_a_usable_committed_copy():
    facts, info = fetch_register.load_baseline(date.today())
    assert fetch_register.NAME.fullmatch(info['register_file']) and len(facts.vnrs) == info['vnr_count']


def test_a_file_that_does_not_join_the_shortage_list_is_refused(folder, monkeypatch):
    rows = ''.join(SNAPSHOT.splitlines(keepends=True)[1:]).replace('\n1000', '\n2000').replace('100000;', '200000;', 1)
    (folder / 'data/snapshots/2026-12-05.txt').write_text(SNAPSHOT.splitlines(keepends=True)[0] + rows, encoding='utf-8')
    serve(monkeypatch, {OLD: register()})
    with pytest.raises(fetch_register.RegisterSourceError, match='only 0 of 8 shortage rows join.*committed copy cannot be used.*8 of the 8 VNRs'):
        run(folder, monkeypatch)
    assert not (folder / 'data/source/register.xml').exists()


def shortage_list_with_a_new_package(folder):
    """40 rows of today: 39 VNRs the committed copy has and one, 100040, that only a register of today has."""
    header, row = SNAPSHOT.splitlines(keepends=True)[:2]
    rows = ''.join(row.replace('100000;', f'{v};', 1) for v in [*range(100000, 100039), 100040])
    (folder / 'data/snapshots/2026-12-04.txt').write_text(header + rows, encoding='utf-8')


def history_writers(folder):
    """The three steps of the archive job that keep register-derived history, as it calls them."""
    book, path = folder / 'data/ledger', folder / 'data/source/register.xml'
    return {'triage': lambda: record_triage.record(folder / 'data/triage-counts.json', path),
            'ledger': lambda: ledger.record('2026-12-04', book, path),
            'counts': lambda: counts.record('2026-12-04', book, path, folder / 'data/snapshots')}


def nothing_recorded(folder):
    return not (folder / 'data/triage-counts.json').exists() and not [p for p in (folder / 'data/ledger').rglob('*') if p.is_file()]


def assert_the_day_is_recorded(folder, monkeypatch):
    monkeypatch.setattr(record_triage, 'ROOT', folder)
    steps = history_writers(folder)
    assert steps['triage']()['total'] == 40 and steps['ledger']() == 40 and steps['counts']() > 0
    results = validate_daily.run('2026-12-04', ledger_folder=folder / 'data/ledger', register_path=folder / 'data/source/register.xml',
                                 snapshot_folder=folder / 'data/snapshots')
    assert 'FAIL' not in {r.status for r in results}
    assert all(r['group'] for r in ledger.read_rows(folder / 'data/ledger'))


def test_one_vnr_missing_from_the_committed_copy_records_nothing_and_a_later_run_does(folder, monkeypatch):
    shortage_list_with_a_new_package(folder)
    snapshot = (folder / 'data/snapshots/2026-12-04.txt').read_bytes()
    serve(monkeypatch, {})  # outage
    with pytest.raises(fetch_register.RegisterSourceError, match=r'UNUSABLE.*1 of the 40 VNRs of the shortage snapshot are not in the register \(100040\)'):
        run(folder, monkeypatch)
    assert outputs(folder)['register_status'] == 'failed' and not (folder / 'data/source/register.xml').exists()
    for step in history_writers(folder).values():
        with pytest.raises((OSError, ValueError)):
            step()
    assert nothing_recorded(folder) and (folder / 'data/snapshots/2026-12-04.txt').read_bytes() == snapshot
    checks = validate_daily.run('2026-12-04', ledger_folder=folder / 'data/ledger', register_path=folder / 'data/source/register.xml',
                                snapshot_folder=folder / 'data/snapshots')
    assert [(r.number, r.status) for r in checks] == [(0, 'FAIL')]  # the data-validation alert
    # Later the same day Fimea answers again.
    serve(monkeypatch, {OLD: register(number=PACKAGES + 1, kept=PACKAGES + 1)})
    assert run(folder, monkeypatch)['register_status'] == 'ok'
    assert_the_day_is_recorded(folder, monkeypatch)


def test_a_download_missing_one_vnr_writes_the_day_with_that_package_unknown(folder, monkeypatch):
    """A checked download needs the 95% join only: 39 of 40 packages are recorded as usual, the other as `unknown`, never as a real category."""
    shortage_list_with_a_new_package(folder)
    serve(monkeypatch, {OLD: register()})
    assert run(folder, monkeypatch)['register_status'] == 'ok'
    monkeypatch.setattr(record_triage, 'ROOT', folder)
    steps = history_writers(folder)
    triage_entry = steps['triage']()
    assert (triage_entry['total'], triage_entry['unknown'], triage_entry['nogroup']) == (40, 1, 0)
    assert sum(triage_entry[k] for k in ('substitute', 'no_alternative', 'nogroup', 'vet', 'unknown')) == 40
    assert steps['ledger']() == 40
    rows = {r['vnr']: r for r in ledger.read_rows(folder / 'data/ledger')}
    assert [rows['100040'][k] for k in ('impact', 'group', 'alternatives')] == ['unknown', None, None]
    assert all(r['group'] and r['impact'] != 'unknown' for v, r in rows.items() if v != '100040')
    assert steps['counts']() > 0
    day_file = folder / 'data/ledger/counts/2026-12-04.jsonl'
    counts.check_file(day_file)
    written = counts.read_days(folder / 'data/ledger')['2026-12-04']
    assert [r for r in written if r['type'] == 'unknown'] == [{'date': '2026-12-04', 'type': 'unknown', 'vnr': '100040', 'register_date': '2026-12-04'}]
    assert sum(r['listed'] for r in written if r['type'] == 'company') == 39
    # The coverage alert names the package, also after a later download of the day replaced the register file.
    for replaced in (False, True):
        if replaced:
            serve(monkeypatch, {OLD: register(number=PACKAGES + 1, kept=PACKAGES + 1)})
            run(folder, monkeypatch)
        results = validate_daily.run('2026-12-04', ledger_folder=folder / 'data/ledger', register_path=folder / 'data/source/register.xml',
                                     snapshot_folder=folder / 'data/snapshots')
        failed = [r for r in results if r.status == 'FAIL']
        assert [r.number for r in failed] == [1] and failed[0].message == 'register match or substitution group unresolved: 1: 100040'
        assert [r.number for r in results].count(1) == 1


def test_a_download_below_the_95_percent_join_is_not_used(folder, monkeypatch):
    header, row = SNAPSHOT.splitlines(keepends=True)[:2]
    rows = ''.join(row.replace('100000;', f'{v};', 1) for v in [*range(100000, 100037), 100040, 100041, 100042])
    (folder / 'data/snapshots/2026-12-04.txt').write_text(header + rows, encoding='utf-8')
    serve(monkeypatch, {OLD: register()})
    with pytest.raises(fetch_register.RegisterSourceError, match='only 37 of 40 shortage rows join.*3 of the 40 VNRs'):
        run(folder, monkeypatch)
    assert not (folder / 'data/source/register.xml').exists()


def test_a_site_build_stops_when_the_committed_copy_misses_one_vnr(folder, monkeypatch):
    """GitHub Pages and Cloudflare: the fetch fails and leaves no register, so nothing is built and the published site stays."""
    shortage_list_with_a_new_package(folder)
    serve(monkeypatch, {})
    with pytest.raises(fetch_register.RegisterSourceError, match='1 of the 40 VNRs'):
        run(folder, monkeypatch, look_for_next=False)
    with pytest.raises(FileNotFoundError):
        build.build()
    assert not (folder / 'site').exists()
    pages = (ROOT / '.github/workflows/pages.yml').read_text(encoding='utf-8')
    assert re.search(r'- run: python scripts/fetch_register.py\n\s+- run: python scripts/build.py\n', pages)


def test_the_calendar_does_not_choose_the_file(folder, monkeypatch):
    """The approved file stays in use two years on, and every later year up to the next one is looked for."""
    asked = serve(monkeypatch, {OLD: register('2028-02-01')})
    probed = []
    monkeypatch.setattr(fetch_register, 'exists', lambda url: probed.append(url.rsplit('/', 1)[1]) or False)
    run(folder, monkeypatch, date(2028, 2, 1))
    assert asked == [OLD] and probed == ['Perusrekisteri2027.xml', 'Perusrekisteri2028.xml', 'Perusrekisteri2029.xml']


def test_other_runs_do_not_look_for_a_new_file(folder, monkeypatch):
    asked = serve(monkeypatch, {OLD: register(), NEW: register()})
    monkeypatch.setattr(fetch_register, 'exists', lambda url: pytest.fail('not asked'))
    assert run(folder, monkeypatch, look_for_next=False) == {'register_status': 'ok'}
    assert asked == [OLD]


def test_an_unclear_answer_about_a_new_file_does_not_stop_the_run(folder, monkeypatch):
    serve(monkeypatch, {OLD: register()})
    monkeypatch.setattr(fetch_register, 'exists', lambda url: None)
    assert run(folder, monkeypatch) == {'register_status': 'ok', 'next_register': 'unknown'}

    serve(monkeypatch, {OLD: register()})
    monkeypatch.setattr(fetch_register, 'exists', lambda url: True)  # it is there, but the download fails
    assert run(folder, monkeypatch) == {'register_status': 'ok', 'next_register': 'unknown'}


def test_an_old_register_is_used_and_its_date_recorded_for_the_stale_banner(folder, monkeypatch):
    serve(monkeypatch, {OLD: register('2026-11-18')})
    run(folder, monkeypatch)
    assert metadata(folder)['register_date'] == '2026-11-18'


def test_the_approved_file_in_the_repository_is_a_register_name():
    assert fetch_register.NAME.fullmatch(json.loads((ROOT / fetch_register.APPROVED).read_text(encoding='utf-8'))['file'])


def test_exists_reads_the_http_status(monkeypatch):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): pass
    for outcome, expected in [(Response(), True), (urllib.error.HTTPError('u', 404, 'x', {}, None), False), (urllib.error.HTTPError('u', 500, 'x', {}, None), None), (OSError('offline'), None)]:
        def urlopen(*a, outcome=outcome, **k):
            if isinstance(outcome, Exception): raise outcome
            return outcome
        monkeypatch.setattr(fetch_register.urllib.request, 'urlopen', urlopen)
        assert fetch_register.exists('https://example.com/x') is expected


@pytest.mark.parametrize('found, expected', [
    ('ready', ['register-new-ready failure', 'register-new-invalid success']),
    ('invalid', ['register-new-invalid failure', 'register-new-ready success']),
    ('none', ['register-new-ready success', 'register-new-invalid success']),
    ('unknown', []),
    ('', []),
])
def test_the_alert_step_opens_and_closes_the_new_file_entries(found, expected):
    bash = find_bash()
    if not bash:
        pytest.skip('needs a working bash')
    workflow = (ROOT / '.github/workflows/archive.yml').read_text(encoding='utf-8')
    block = re.search(r"^( +)case '\$\{\{ needs\.archive\.outputs\.next_register \}\}' in\n.*?\n\1esac\n", workflow, re.M | re.S)[0]
    script = 'python() { echo "$PIPELINE $RESULT"; }\n' + block.replace('${{ needs.archive.outputs.next_register }}', found)
    result = subprocess.run([bash, '-e', '-c', script], capture_output=True, text=True, check=True)
    assert result.stdout.splitlines() == expected


def test_the_workflows_use_the_committed_copy():
    archive, pages = ((ROOT / '.github/workflows' / name).read_text(encoding='utf-8') for name in ('archive.yml', 'pages.yml'))
    assert 'fetch_register.py --check-next --update-baseline' in archive
    assert 'actions/cache' not in archive + pages
    assert archive.index('--check-baseline') < archive.index('git add data/register')
    assert "needs.archive.outputs.register_status == 'fallback'" in archive


@pytest.mark.parametrize('whole', [True, False])
def test_the_commit_step_stages_only_a_whole_register_copy(tmp_path, whole):
    bash = find_bash()
    if not bash or not shutil.which('git'):
        pytest.skip('needs a working bash and git')
    workflow = (ROOT / '.github/workflows/archive.yml').read_text(encoding='utf-8')
    block = workflow[workflow.index('# register copy guard start'):workflow.index('# register copy guard end')]
    git(tmp_path, 'init', '-q')
    git(tmp_path, 'config', 'core.autocrlf', 'false')
    (tmp_path / 'data/register').mkdir(parents=True)
    (tmp_path / 'data/register/baseline.json').write_text('old', encoding='utf-8')
    git(tmp_path, 'add', 'data')
    git(tmp_path, '-c', 'user.name=test', '-c', 'user.email=test@example.invalid', 'commit', '-q', '-m', 'base')
    (tmp_path / 'data/register/baseline.json').write_text('new', encoding='utf-8')
    # `python` stands for the --check-baseline call and answers as it would.
    script = f'python() {{ return {0 if whole else 1}; }}\n' + '\n'.join(line.strip() for line in block.splitlines())
    subprocess.run([bash, '-e', '-c', script], cwd=tmp_path, check=True, capture_output=True)
    assert git(tmp_path, 'diff', '--cached', '--name-only').split() == (['data/register/baseline.json'] if whole else [])
    assert (tmp_path / 'data/register/baseline.json').read_text(encoding='utf-8') == ('new' if whole else 'old')
