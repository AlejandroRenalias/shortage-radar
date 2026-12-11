"""Saving the Kanta releases (scripts/kanta.py). The fixture is a small zip in the layout of the real file; no test uses the network."""
import csv
import hashlib
import io
import json
import shutil
import subprocess
import sys
import urllib.error
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kanta
from test_counts import git
from test_pipeline_integrity import need_bash, run_block, workflow


def package(vnr, kind='1', group='0241', code='0002410001', price='653', reference='780', classes=('PK', 'AEK'), leaving='0'):
    swap = ''
    if group:
        swap = (f'<Laakevaihto><Substituutioryhma>{group}</Substituutioryhma>'
                + (f'<Substituutiokoodi>{code}</Substituutiokoodi>' if code is not None else '')
                + '<Laakevaihto>1</Laakevaihto>' + (f'<Viitehinta>{reference}</Viitehinta>' if reference else '')
                + '<Hintaputki ylinHinta="900" /></Laakevaihto>')
    return (f'<Laakepakkaus><Yksilointitiedot><TunnuksenTyyppi>{kind}</TunnuksenTyyppi><Yksilointitunnus>{vnr}</Yksilointitunnus></Yksilointitiedot>'
            f'<Hintatiedot><VerollinenMyyntihinta>{price}</VerollinenMyyntihinta></Hintatiedot>{swap}'
            f'<MuutTiedot><Poistumassa>{leaving}</Poistumassa></MuutTiedot>'
            + ''.join(f'<Korvausluokka koodi="{item}" />' for item in classes) + '</Laakepakkaus>')


PACKAGES = (package('159979'), package('008641', group='', price='2372', classes=('EK',), leaving='1'),
            package('384561', code=None, reference=''), package('123', kind='0'))


def release(version, start='2026-12-01', end='2026-12-14', packages=PACKAGES):
    body = ('<?xml version="1.0" encoding="utf-8"?><Laaketietokanta xmlns="http://www.kanta.fi/skeemat/laaketietokanta/2022">'
            f'<Voimassaoloaika><Alkupvm>{start}</Alkupvm><Loppupvm>{end}</Loppupvm></Voimassaoloaika><Versionumero>{version}</Versionumero>'
            + ''.join(packages) + '</Laaketietokanta>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr(f'2022_kanta_laaketietokanta_{version.replace(".", "_")}.xml', body.encode('utf-8'))
    return data.getvalue()


def serve(monkeypatch, releases, hashes=None):
    """Stand in for the Kanta interface; `releases` maps a version to its zip. Returns the list of URLs asked for."""
    asked = []

    def fetch(url, limit=kanta.MAX_ZIP_BYTES):
        asked.append(url)
        path = url.removeprefix(kanta.BASE)
        if path == 'files':
            return json.dumps([{'year': int(v[:4]), 'ver': int(v[5:])} for v in sorted(releases, reverse=True)]).encode()
        endpoint, query = path.split('?')
        year, number = (int(part.split('=')[1]) for part in query.split('&'))
        version = f'{year}.{number:03d}'
        if endpoint == 'download/version-hash':
            return (hashes or {}).get(version, hashlib.sha512(releases[version]).hexdigest()).encode()
        assert endpoint == 'download/version'
        return releases[version][:limit + 1]
    monkeypatch.setattr(kanta, 'fetch', fetch)
    return asked


def saved(folder):
    return json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))


def extract(folder, version):
    with (folder / f'extract/{version}.csv').open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def test_a_release_is_saved_as_the_original_zip_with_a_manifest_entry_and_an_extract(tmp_path, monkeypatch):
    data = release('2026.024')
    serve(monkeypatch, {'2026.024': data})
    kanta.main(tmp_path)
    (entry,) = saved(tmp_path)
    assert (tmp_path / entry['file']).read_bytes() == data
    assert entry['file'] == 'releases/laaketietokanta2022-export-2026.024.zip'
    assert (entry['version'], entry['valid_from'], entry['valid_to']) == ('2026.024', '2026-12-01', '2026-12-14')
    assert entry['sha256'] == hashlib.sha256(data).hexdigest() and entry['sha512'] == hashlib.sha512(data).hexdigest()
    assert entry['size_bytes'] == len(data) and entry['packages'] == 3
    assert entry['source_url'] == kanta.BASE + 'download/version?year=2026&ver=24'
    assert entry['downloaded_at'].endswith('Z') and entry['status'] == 'ok' and 'reason' not in entry


def test_the_extract_keeps_values_as_written_and_a_missing_code_stays_empty(tmp_path, monkeypatch):
    serve(monkeypatch, {'2026.024': release('2026.024')})
    kanta.main(tmp_path)
    rows = extract(tmp_path, '2026.024')
    assert [row['vnr'] for row in rows] == ['008641', '159979', '384561']  # no record without a VNR; leading zeros kept
    no_group, full, no_code = rows
    assert full == {'vnr': '159979', 'substitution_group': '0241', 'substitution_code': '0002410001', 'retail_price_incl_vat_cents': '653',
                    'reference_price_cents': '780', 'reimbursement_class': 'PK;AEK', 'leaving_market': '0'}
    assert (no_code['substitution_group'], no_code['substitution_code'], no_code['reference_price_cents']) == ('0241', '', '')
    assert (no_group['substitution_group'], no_group['substitution_code'], no_group['leaving_market']) == ('', '', '1')


def test_only_versions_not_yet_saved_are_downloaded_and_the_next_period_keeps_its_own_dates(tmp_path, monkeypatch):
    releases = {'2026.023': release('2026.023', '2026-11-15', '2026-11-30')}
    serve(monkeypatch, releases)
    kanta.main(tmp_path)
    first = saved(tmp_path)[0]
    releases['2027.001'] = release('2027.001', '2027-01-01', '2027-01-14')  # listed before its period starts
    asked = serve(monkeypatch, releases)
    kanta.main(tmp_path)
    assert [url.removeprefix(kanta.BASE) for url in asked] == ['files', 'download/version-hash?year=2027&ver=1', 'download/version?year=2027&ver=1']
    assert saved(tmp_path)[0] == first
    assert [(e['version'], e['valid_from'], e['valid_to']) for e in saved(tmp_path)] == [
        ('2026.023', '2026-11-15', '2026-11-30'), ('2027.001', '2027-01-01', '2027-01-14')]
    # A release that Kanta no longer lists stays.
    del releases['2026.023']
    kanta.main(tmp_path)
    assert len(saved(tmp_path)) == 2 and (tmp_path / first['file']).is_file()


def test_a_version_with_a_lost_file_is_saved_again(tmp_path, monkeypatch):
    serve(monkeypatch, {'2026.024': release('2026.024')})
    kanta.main(tmp_path)
    (tmp_path / 'extract/2026.024.csv').unlink()
    kanta.main(tmp_path)
    assert len(extract(tmp_path, '2026.024')) == 3 and len(saved(tmp_path)) == 1


def files(folder):
    return sorted(path.name for path in folder.rglob('*') if path.is_file())


# The download itself cannot be trusted: nothing of it is kept.
UNVERIFIED = {
    'not the published hash': ('0' * 128, 'SHA-512'),
    'no hash': ('<html>error</html>', 'not a SHA-512'),
}


@pytest.mark.parametrize('case', UNVERIFIED)
def test_an_unverified_download_is_not_saved_and_the_others_still_are(tmp_path, monkeypatch, capsys, case):
    published, message = UNVERIFIED[case]
    serve(monkeypatch, {'2026.023': release('2026.023'), '2026.024': release('2026.024')}, {'2026.024': published})
    with pytest.raises(SystemExit, match='2026.024'):
        kanta.main(tmp_path)
    assert message in capsys.readouterr().out
    assert [entry['version'] for entry in saved(tmp_path)] == ['2026.023']
    assert files(tmp_path) == ['2026.023.csv', 'laaketietokanta2022-export-2026.023.zip', 'manifest.json']


# The download matches its hash, the content does not pass: the original is kept.
BAD = {
    'another version inside': (release('2026.023'), 'says version'),
    'dates reversed': (release('2026.024', '2026-12-14', '2026-12-01'), 'ends before'),
    'no dates': (release('2026.024', '', ''), 'isoformat'),
    'not a zip': (b'{"status": 500}', 'zip'),
    'repeated VNR': (release('2026.024', packages=(package('159979'), package('159979'))), 'VNR'),
    'short VNR': (release('2026.024', packages=(package('15997'),)), 'VNR'),
    'a field gone everywhere': (release('2026.024', packages=(package('159979', code=None),)), 'substitution_code'),
}


@pytest.mark.parametrize('case', BAD)
def test_a_failed_content_check_saves_the_original_with_a_failed_status_and_no_extract(tmp_path, monkeypatch, capsys, case):
    data, message = BAD[case]
    serve(monkeypatch, {'2026.023': release('2026.023'), '2026.024': data})
    with pytest.raises(SystemExit, match='2026.024'):
        kanta.main(tmp_path)
    assert message in capsys.readouterr().out
    good, bad = saved(tmp_path)
    assert good['status'] == 'ok'
    assert bad['status'] == 'validation_failed' and message in bad['reason']
    assert (bad['valid_from'], bad['valid_to'], bad['extract'], bad['packages']) == (None, None, None, None)
    assert (tmp_path / bad['file']).read_bytes() == data
    assert bad['sha256'] == hashlib.sha256(data).hexdigest() and bad['sha512'] == hashlib.sha512(data).hexdigest()
    assert files(tmp_path) == ['2026.023.csv', 'laaketietokanta2022-export-2026.023.zip', 'laaketietokanta2022-export-2026.024.zip', 'manifest.json']


def test_delisting_does_not_clear_the_failure_and_nothing_is_downloaded_again(tmp_path, monkeypatch, capsys):
    releases = {'2026.024': BAD['a field gone everywhere'][0]}
    serve(monkeypatch, releases)
    with pytest.raises(SystemExit):
        kanta.main(tmp_path)
    first = (tmp_path / 'manifest.json').read_bytes()
    asked = serve(monkeypatch, releases)  # still listed
    with pytest.raises(SystemExit, match='2026.024'):
        kanta.main(tmp_path)
    assert asked == [kanta.BASE + 'files']
    del releases['2026.024']
    releases['2026.025'] = release('2026.025')
    capsys.readouterr()
    for _ in range(2):
        serve(monkeypatch, releases)
        with pytest.raises(SystemExit, match='2026.024'):
            kanta.main(tmp_path)
    assert '2026.024: the original is saved' in capsys.readouterr().out
    assert [(e['version'], e['status']) for e in saved(tmp_path)] == [('2026.024', 'validation_failed'), ('2026.025', 'ok')]
    assert saved(tmp_path)[0] == json.loads(first)[0]


def test_after_a_fix_in_the_code_a_delisted_original_gets_its_extract(tmp_path, monkeypatch):
    data = release('2026.024')
    releases = {'2026.024': data}
    serve(monkeypatch, releases)

    def broken(root):
        raise ValueError('an optional column is absent')
    with monkeypatch.context() as patch:
        patch.setattr(kanta, 'rows', broken)
        with pytest.raises(SystemExit):
            kanta.main(tmp_path)
    (failed,) = saved(tmp_path)
    assert failed['status'] == 'validation_failed' and not (tmp_path / 'extract').exists()
    del releases['2026.024']
    releases['2026.025'] = release('2026.025')
    asked = serve(monkeypatch, releases)
    kanta.main(tmp_path)  # succeeds, so the alert closes
    assert not any(url.endswith('ver=24') for url in asked)
    entry = saved(tmp_path)[0]
    assert (entry['status'], entry['valid_from'], entry['valid_to'], entry['packages']) == ('ok', '2026-12-01', '2026-12-14', 3)
    assert 'reason' not in entry and entry['downloaded_at'] == failed['downloaded_at'] and entry['sha256'] == failed['sha256']
    assert len(extract(tmp_path, '2026.024')) == 3 and (tmp_path / entry['file']).read_bytes() == data


@pytest.mark.parametrize('damage', ['changed', 'lost'])
def test_a_failed_original_that_is_damaged_after_delisting_stays_unresolved(tmp_path, monkeypatch, damage):
    releases = {'2026.024': BAD['a field gone everywhere'][0]}
    serve(monkeypatch, releases)
    with pytest.raises(SystemExit):
        kanta.main(tmp_path)
    path = tmp_path / saved(tmp_path)[0]['file']
    if damage == 'changed':
        path.write_bytes(release('2026.024'))  # would pass, but it is not the file that was verified
    else:
        path.unlink()
    del releases['2026.024']
    releases['2026.025'] = release('2026.025')
    serve(monkeypatch, releases)
    with pytest.raises(SystemExit, match='2026.024'):
        kanta.main(tmp_path)
    assert saved(tmp_path)[0]['status'] == 'validation_failed' and not (tmp_path / 'extract/2026.024.csv').exists()


def test_a_much_larger_release_is_not_saved(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(kanta, 'MAX_ZIP_BYTES', 100)
    serve(monkeypatch, {'2026.024': release('2026.024')})
    with pytest.raises(SystemExit):
        kanta.main(tmp_path)
    assert 'larger than 100 bytes' in capsys.readouterr().out and not list(tmp_path.iterdir())


def test_an_unreachable_service_or_an_empty_list_fails_and_writes_nothing(tmp_path, monkeypatch):
    def down(url, limit=0):
        raise urllib.error.URLError('down')
    monkeypatch.setattr(kanta, 'fetch', down)
    with pytest.raises(urllib.error.URLError):
        kanta.main(tmp_path)
    serve(monkeypatch, {})
    with pytest.raises(ValueError, match='empty'):
        kanta.main(tmp_path)
    assert not list(tmp_path.iterdir())


def test_a_damaged_manifest_is_not_replaced(tmp_path, monkeypatch):
    serve(monkeypatch, {'2026.024': release('2026.024')})
    (tmp_path / 'manifest.json').write_text('[{', encoding='utf-8')
    with pytest.raises(ValueError):
        kanta.main(tmp_path)
    assert (tmp_path / 'manifest.json').read_text(encoding='utf-8') == '[{'


def job(name):
    """The text of one job of the archive workflow."""
    lines = workflow('archive.yml').split(f'\n  {name}:\n', 1)[1].splitlines()
    end = next((i for i, line in enumerate(lines) if line.startswith('  ') and not line.startswith('   ')), len(lines))
    return '\n'.join(lines[:end])


def test_kanta_is_a_job_of_its_own_that_nothing_else_depends_on_except_the_alert():
    assert 'python scripts/kanta.py' in job('kanta') and 'needs: archive\n' in job('kanta') and 'if: always() && !cancelled()' in job('kanta')
    # The archive job only reads the saved releases (scripts/pack_size.py): it never downloads or commits them and does not wait for them.
    assert 'scripts/kanta.py' not in job('archive') and 'data/kanta' not in job('archive') and 'needs.kanta' not in job('archive')
    assert 'kanta' not in job('deploy') and 'kanta' not in workflow('pages.yml')
    alert = job('alert')
    assert 'needs: [archive, deploy, kanta]' in alert and 'PIPELINE=kanta' in alert
    # The archive result and its entry do not depend on the Kanta job.
    assert 'needs.kanta' not in next(line for line in alert.splitlines() if line.strip().startswith('RESULT:'))


def test_a_failed_save_passes_the_job_and_still_opens_the_alert():
    kanta_job = job('kanta')
    save_step = kanta_job.split('name: Save new Kanta releases\n', 1)[1].split('      - name:', 1)[0]
    assert 'id: save' in save_step and 'continue-on-error: true' in save_step
    assert 'saved: ${{ steps.save.outcome }}' in kanta_job
    line = next(line for line in job('alert').splitlines() if 'PIPELINE=kanta RESULT=' in line)
    assert "needs.kanta.result == 'success' && needs.kanta.outputs.saved == 'success' && 'success' || 'failure'" in line


def test_the_commit_step_pushes_the_saved_releases_and_no_temporary_file(tmp_path, monkeypatch):
    bash = need_bash()
    origin, work = tmp_path / 'origin.git', tmp_path / 'work'
    work.mkdir()
    git(tmp_path, 'init', '-q', '--bare', '-b', 'main', str(origin))
    git(work, 'init', '-q', '-b', 'main')
    for key, value in (('user.email', 'a@b.c'), ('user.name', 'a'), ('core.autocrlf', 'false')):
        git(work, 'config', key, value)
    shutil.copy(ROOT / '.gitattributes', work)
    git(work, 'add', '.gitattributes')
    git(work, 'commit', '-q', '-m', 'base')
    git(work, 'remote', 'add', 'origin', str(origin))
    git(work, 'push', '-q', 'origin', 'main')
    script = run_block(workflow('archive.yml'), 'Commit Kanta releases')

    def run():
        done = subprocess.run([bash, '-e', '-c', script], cwd=work, capture_output=True, text=True,
                              env=dict(__import__('os').environ, GITHUB_REF_NAME='main'))
        assert done.returncode == 0, done.stderr
    run()  # nothing saved yet: no commit
    serve(monkeypatch, {'2026.024': release('2026.024')})
    kanta.main(work / 'data/kanta')
    (work / 'data/kanta/releases/.tmp-x.zip').write_bytes(b'cut')
    run()
    run()  # a second run has nothing to commit
    assert git(origin, 'log', '--format=%s', 'main').splitlines() == ['Save Kanta Pharmaceutical Database releases', 'base']
    assert git(origin, 'ls-tree', '-r', '--name-only', 'main', 'data').split() == [
        'data/kanta/extract/2026.024.csv', 'data/kanta/manifest.json', 'data/kanta/releases/laaketietokanta2022-export-2026.024.zip']
