import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import build
import ledger
import pytest

REGISTER = '''<Perusrekisteri><Ajopvm>2026-11-23</Ajopvm>
  <Pakkaus Laakevalmiste-ref="p1"><VNR-numero>012345</VNR-numero><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo><SaatavuushairioTiedot><Saatavuushairio>1</Saatavuushairio></SaatavuushairioTiedot></Pakkaus>
  <Pakkaus Laakevalmiste-ref="p1"><VNR-numero>012346</VNR-numero><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo><SaatavuushairioTiedot><Saatavuushairio>0</Saatavuushairio></SaatavuushairioTiedot></Pakkaus>
  <Pakkaus Laakevalmiste-ref="p2"><VNR-numero>012347</VNR-numero></Pakkaus>
  <Laakevalmiste id="p1"><Kauppanimi>Example</Kauppanimi><Substituutioryhma id="0042" value="0042"/></Laakevalmiste>
  <Laakevalmiste id="p2"><Kauppanimi>Alone</Kauppanimi><Substituutioryhma/></Laakevalmiste>
</Perusrekisteri>'''
SNAPSHOT = 'NordicArticleNumber;Valid;UnavailableFrom;EndingDate;DateOfTheNotification;Updated;Company\n' + ''.join(
    f'{v};K;2026-11-01;2026-12-01;2026-10-01;2026-11-01;Company\n' for v in ('012345', '012347'))


def setup(tmp_path, monkeypatch):
    (tmp_path / 'data/snapshots').mkdir(parents=True)
    (tmp_path / 'data/snapshots/2026-11-22.txt').write_text(SNAPSHOT, encoding='utf-8')
    register = tmp_path / 'register.xml'
    register.write_text(REGISTER, encoding='utf-8')
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.setattr(ledger, 'ROOT', tmp_path)
    return register, tmp_path / 'ledger'


def read(folder, name):
    return [json.loads(line) for line in (folder / name).read_text(encoding='utf-8').splitlines()]


def test_rows_carry_group_impact_alternatives_register_date_and_hashes(tmp_path, monkeypatch):
    register, folder = setup(tmp_path, monkeypatch)
    assert ledger.record('2026-11-23', folder, register) == 2
    first, second = read(folder, '2026-11.jsonl')
    assert first == {'date': '2026-11-23', 'vnr': '012345', 'group': '0042', 'impact': 'substitute', 'alternatives': 1, 'register_date': '2026-11-23',
                     'shortages_sha256': ledger.sha256(tmp_path / 'data/snapshots/2026-11-22.txt'), 'register_sha256': ledger.sha256(register),
                     # No saved Kanta release here: the pack-size fields say so, and the rest of the row is as before.
                     'alternative_pack_size': 'unknown', 'same_size_alternatives': None, 'other_size_alternatives': None, 'same_size_holders': None,
                     'kanta_version': None, 'kanta_sha256': None}
    assert (second['vnr'], second['group'], second['impact'], second['alternatives']) == ('012347', '', 'nogroup', None)


def test_second_run_on_the_same_day_adds_no_rows(tmp_path, monkeypatch):
    register, folder = setup(tmp_path, monkeypatch)
    ledger.record('2026-11-23', folder, register)
    before = (folder / '2026-11.jsonl').read_bytes()
    assert ledger.record('2026-11-23', folder, register) == 0
    assert (folder / '2026-11.jsonl').read_bytes() == before
    # Even if the source changed between the runs, the day keeps the rows of its first run.
    register.write_text(REGISTER.replace('Example', 'Changed'), encoding='utf-8')
    assert ledger.record('2026-11-23', folder, register) == 0
    assert (folder / '2026-11.jsonl').read_bytes() == before


def test_a_new_day_appends_and_a_new_month_starts_a_new_file(tmp_path, monkeypatch):
    register, folder = setup(tmp_path, monkeypatch)
    ledger.record('2026-11-23', folder, register)
    before = (folder / '2026-11.jsonl').read_bytes()
    ledger.record('2026-11-24', folder, register)
    after = (folder / '2026-11.jsonl').read_bytes()
    assert after.startswith(before) and len(read(folder, '2026-11.jsonl')) == 4
    ledger.record('2026-12-01', folder, register)
    assert sorted(p.name for p in folder.iterdir()) == ['2026-11.jsonl', '2026-12.jsonl']


def test_a_vnr_with_two_notices_gets_one_row_with_a_fixed_rule(tmp_path, monkeypatch):
    register, folder = setup(tmp_path, monkeypatch)
    extra = '012345;K;2026-11-01;2026-12-01;2026-10-15;2026-11-01;Company\n'
    (tmp_path / 'data/snapshots/2026-11-22.txt').write_text(SNAPSHOT + extra, encoding='utf-8')
    assert ledger.record('2026-11-23', folder, register) == 2
    rows = read(folder, '2026-11.jsonl')
    assert [r['vnr'] for r in rows] == ['012345', '012347']
    assert ledger.record('2026-11-23', folder, register) == 0
    assert len(read(folder, '2026-11.jsonl')) == 2
    # The rule does not depend on the order of the rows in the file.
    snapshot = SNAPSHOT.splitlines(True)
    (tmp_path / 'data/snapshots/2026-11-22.txt').write_text(snapshot[0] + extra + ''.join(snapshot[1:]), encoding='utf-8')
    reversed_rows = ledger.rows_for('2026-11-23', build.read_snapshot(tmp_path / 'data/snapshots/2026-11-22.txt'), register, tmp_path / 'data/snapshots/2026-11-22.txt')
    assert [(r['vnr'], r['impact']) for r in reversed_rows] == [(r['vnr'], r['impact']) for r in rows]


def row(day, vnr='012345'):
    return json.dumps({k: None for k in ledger.ROW_KEYS} | {'date': day, 'vnr': vnr}) + '\n'


MONTH = row('2026-11-23') + row('2026-11-23', '012347') + row('2026-11-24')


@pytest.mark.parametrize('content, day, problem', [
    (MONTH, '2026-11-25', None),
    (MONTH, '2026-11-24', None),
    (MONTH + row('2026-11-25') + row('2026-11-25', '012347'), '2026-11-25', None),
    (MONTH + row('2026-11-25'), None, None),
    (''.join(MONTH.splitlines(keepends=True)[1:]), '2026-11-25', 'changed or missing'),
    (''.join(MONTH.splitlines(keepends=True)[1:]) + row('2026-11-25'), '2026-11-25', 'changed or missing'),
    (MONTH.replace('012347', '012348'), '2026-11-25', 'changed or missing'),
    (MONTH + row('2026-11-25') + row('2026-11-26'), None, 'not only for one day'),
    (MONTH + row('2026-11-26'), '2026-11-25', 'not only for 2026-11-25'),
    (MONTH + row('2026-11-24', '012348'), '2026-11-24', 'already has rows up to 2026-11-24'),
])
def test_a_month_only_grows_by_the_rows_of_one_later_day(tmp_path, content, day, problem):
    path = tmp_path / '2026-11.jsonl'
    path.write_bytes(content.encode())
    if problem is None:
        ledger.check_added(path, MONTH.encode(), day)
    else:
        with pytest.raises(ValueError, match=problem):
            ledger.check_added(path, MONTH.encode(), day)


def test_the_workflow_commits_no_month_that_lost_a_row(tmp_path):
    """scripts/ledger_guard.sh, which the daily job runs."""
    root = Path(__file__).resolve().parents[1]
    bash = shutil.which('bash')
    if sys.platform == 'win32' or not bash:
        pytest.skip('needs bash')
    block = (root / 'scripts/ledger_guard.sh').read_text(encoding='utf-8').replace('python scripts/ledger.py', f'"{sys.executable}" "{root / 'scripts/ledger.py'}"')
    def git(*args):
        return subprocess.run(['git', '-c', 'user.name=a', '-c', 'user.email=a@b.c', *args], cwd=tmp_path, check=True, capture_output=True, text=True).stdout
    folder = tmp_path / 'data/ledger'
    folder.mkdir(parents=True)
    old = {'2026-09.jsonl': row('2026-09-30'), '2026-10.jsonl': row('2026-10-30') + row('2026-10-31'), '2026-11.jsonl': MONTH}
    for name, content in old.items():
        (folder / name).write_bytes(content.encode())
    git('init', '-q'); git('add', '-A'); git('commit', '-q', '-m', 'base')
    (folder / '2026-09.jsonl').unlink()
    (folder / '2026-10.jsonl').write_bytes(row('2026-10-31').encode())
    (folder / '2026-11.jsonl').write_bytes((MONTH + row('2026-11-25')).encode())
    (folder / '2026-12.jsonl').write_bytes(row('2026-12-01').encode())  # not the day of the run
    run = subprocess.run([bash, '-e', '-c', block + '\ngit add data/ledger'], cwd=tmp_path, capture_output=True, text=True, env={**os.environ, 'LEDGER_DAY': '2026-11-25'})
    assert run.returncode == 0, run.stderr
    assert git('diff', '--cached', '--name-status').split() == ['M', 'data/ledger/2026-11.jsonl']
    assert {p.name: p.read_bytes().decode() for p in folder.iterdir()} == {**old, '2026-11.jsonl': MONTH + row('2026-11-25')}


def test_the_guard_runs_before_the_steps_that_read_the_rows_and_before_the_commit():
    text = (Path(__file__).resolve().parents[1] / '.github/workflows/archive.yml').read_text(encoding='utf-8')
    steps = text.split('      - name: ')
    guards = [i for i, step in enumerate(steps) if 'bash scripts/ledger_guard.sh' in step]
    place = {name: next(i for i, step in enumerate(steps) if step.startswith(name)) for name in ('Record daily ledger', 'Record daily counts', 'Validate the daily ledger', 'Commit changes')}
    assert guards == [place['Record daily ledger'] + 1, place['Commit changes']] and guards[0] < place['Record daily counts'] < place['Validate the daily ledger']
    assert all('LEDGER_DAY: ${{ steps.check.outputs.date }}' in steps[i] for i in guards)
