"""The basic register source and the change to a new register file, simulated with small fake register files."""
import json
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
import build
import counts
import fetch_register
import ledger
import register_check
import source_age
import validate_daily
from test_counts import find_bash

TODAY = date(2026, 12, 4)
JANUARY = date(2027, 1, 8)
OLD, NEW = 'Perusrekisteri2026.xml', 'Perusrekisteri2027.xml'
PACKAGES = 40
SNAPSHOT = ('NordicArticleNumber;Valid;UnavailableFrom;EndingDate;DateOfTheNotification;Updated;Company\n'
            + ''.join(f'{100000 + i};K;2026-11-01;2027-03-01;2026-10-20;2026-11-01;Yritys\n' for i in range(0, 8)))


def register(run_date='2026-12-04', first=100000, number=PACKAGES):
    """A small register with every field the code reads. Packages come in pairs that share a substitution group."""
    packages, products = [], []
    for i in range(number):
        packages.append(
            f'<Pakkaus Laakevalmiste-ref="REL{i}"><VNR-numero>{first + i}</VNR-numero><VanhaVNR>{900000 + i}</VanhaVNR>'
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
    return tmp_path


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


def run(folder, monkeypatch, today=TODAY, look_for_next=True):
    """The fetch as the archive job runs it; returns its step outputs."""
    output = folder / 'github-output'
    output.write_text('', encoding='utf-8')
    monkeypatch.setenv('GITHUB_OUTPUT', str(output))
    try:
        fetch_register.main(today, look_for_next=look_for_next)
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
def test_an_unusable_approved_file_falls_back_to_the_earlier_copy(folder, monkeypatch, capsys, replacement):
    serve(monkeypatch, {OLD: register('2026-12-31')})
    run(folder, monkeypatch, date(2026, 12, 31))
    serve(monkeypatch, {NEW: register('2027-01-08'), **({OLD: replacement} if replacement else {})})
    assert run(folder, monkeypatch, JANUARY) == {'register_status': 'fallback', 'next_register': 'ready'}
    assert in_use(folder) == register('2026-12-31')
    assert metadata(folder) == {'register_last_modified': f'modified {OLD}', 'register_date': '2026-12-31', 'register_file': OLD}
    assert 'REGISTER_FALLBACK' in capsys.readouterr().out
    rows, checks = ledger_and_counts(folder, '2027-01-08')
    assert {r['register_date'] for r in rows} == {'2026-12-31'} and checks[6] == 'WARN' and 'FAIL' not in checks.values()


def test_a_wrongly_approved_file_is_not_used(folder, monkeypatch):
    """The approval is checked again at every fetch: a file with other VNRs does not replace the copy in use."""
    serve(monkeypatch, {OLD: register()})
    run(folder, monkeypatch)
    approve(folder, NEW)
    serve(monkeypatch, {OLD: register(), NEW: register(first=200000)})
    assert run(folder, monkeypatch)['register_status'] == 'fallback'
    assert in_use(folder) == register() and metadata(folder)['register_file'] == OLD


@pytest.mark.parametrize('left', [None, b'previous'], ids=['no copy', 'damaged copy'])
def test_without_a_good_copy_nothing_unchecked_stays_on_disk(folder, monkeypatch, left):
    if left:
        (folder / 'data/source/register.xml').write_bytes(left)
        (folder / 'data/source/register-metadata.json').write_text('{"register_file": "x"}', encoding='utf-8')
    serve(monkeypatch, {NEW: register()})
    with pytest.raises(fetch_register.RegisterSourceError, match='UNUSABLE.*2026'):
        run(folder, monkeypatch)
    assert outputs(folder) == {'register_status': 'failed', 'next_register': 'ready'}
    assert not (folder / 'data/source/register.xml').exists() and not (folder / 'data/source/register-metadata.json').exists()


def test_a_file_that_does_not_join_the_shortage_list_is_refused(folder, monkeypatch):
    serve(monkeypatch, {OLD: register(first=200000)})
    with pytest.raises(fetch_register.RegisterSourceError, match='shortage rows join'):
        run(folder, monkeypatch)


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


def test_the_workflows_keep_and_restore_the_last_good_register():
    archive, pages = ((ROOT / '.github/workflows' / name).read_text(encoding='utf-8') for name in ('archive.yml', 'pages.yml'))
    order = [archive.index(text) for text in ('name: Check and archive source', 'actions/cache/restore@', 'fetch_register.py --check-next', 'actions/cache/save@')]
    assert order == sorted(order)
    assert "if: steps.register.outputs.register_status == 'ok'" in archive
    assert "needs.archive.outputs.register_status == 'fallback'" in archive
    assert pages.index('actions/cache/restore@') < pages.index('python scripts/fetch_register.py')
