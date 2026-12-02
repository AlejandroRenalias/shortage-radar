"""Data integrity of the daily job: atomic ledger writes, one ledger day for a run, ASCII VNRs, a failed date look-up and the date of the check."""
import functools
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive
import build
import counts
import latest_check
import ledger
import validate_daily
from test_archive import content, repository  # noqa: F401 (fixture)
from test_counts import find_bash, git
from test_ledger import REGISTER, SNAPSHOT

DAY, NEXT = '2026-11-23', '2026-11-24'


def setup(tmp_path, monkeypatch):
    (tmp_path / 'data/snapshots').mkdir(parents=True)
    (tmp_path / 'data/snapshots/2026-11-22.txt').write_text(SNAPSHOT, encoding='utf-8')
    register = tmp_path / 'register.xml'
    register.write_text(REGISTER, encoding='utf-8')
    for module in (build, ledger, counts, validate_daily):
        monkeypatch.setattr(module, 'ROOT', tmp_path)
    monkeypatch.delenv('LEDGER_DAY', raising=False)
    folder = tmp_path / 'data/ledger'
    monkeypatch.setattr(validate_daily, 'LEDGER', folder)
    return register, folder


def workflow(name):
    return (ROOT / '.github/workflows' / name).read_text(encoding='utf-8')


def run_block(text, step):
    """The `run: |` script of the step named `step`."""
    lines = text[text.index(f'name: {step}\n'):].splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == 'run: |') + 1
    indent = len(lines[start]) - len(lines[start].lstrip())
    body = []
    for line in lines[start:]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        body.append(line[indent:])
    return '\n'.join(body) + '\n'


def need_bash():
    bash = find_bash()
    if not bash or not shutil.which('git'):
        pytest.skip('needs a working bash and git')
    return bash


class Interrupted(OSError):
    pass


def cut_writes(monkeypatch):
    """Every write to a file under data/ledger stops after one row and ten bytes, as a full disk or a killed process would."""
    real = Path.open

    class Short:
        def __init__(self, stream):
            self.stream = stream

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.stream.close()

        def __getattr__(self, name):
            return getattr(self.stream, name)

        def write(self, data):
            newline = '\n' if isinstance(data, str) else b'\n'
            self.stream.write(data[:data.index(newline) + 11])
            self.stream.flush()
            raise Interrupted('cut')

    def opened(path, mode='r', *args, **kwargs):
        stream = real(path, mode, *args, **kwargs)
        return Short(stream) if path.parent.name == 'ledger' and set(mode) & set('wa') else stream
    monkeypatch.setattr(Path, 'open', opened)


# B1
@pytest.mark.parametrize('day', [NEXT, '2026-12-01'])
def test_an_interrupted_ledger_write_leaves_the_month_file_whole_and_the_retry_writes_the_day(tmp_path, monkeypatch, day):
    register, folder = setup(tmp_path, monkeypatch)
    ledger.record(DAY, folder, register)
    month = folder / f'{day[:7]}.jsonl'
    before = month.read_bytes() if month.exists() else None
    with monkeypatch.context() as patch:
        cut_writes(patch)
        with pytest.raises(Interrupted):
            ledger.record(day, folder, register)
    assert (month.read_bytes() if month.exists() else None) == before
    assert not list(folder.glob('.tmp-*'))
    assert ledger.record(day, folder, register) == 2
    assert before is None or month.read_bytes().startswith(before)


def test_a_damaged_ledger_gives_status_error_in_the_validator(tmp_path, monkeypatch, capsys):
    register, folder = setup(tmp_path, monkeypatch)
    folder.mkdir(parents=True)
    (folder / '2026-11.jsonl').write_bytes(b'{"alternat')
    out = tmp_path / 'out'
    monkeypatch.setenv('GITHUB_OUTPUT', str(out))
    assert validate_daily.main(['--register', str(register)]) == 1
    assert out.read_text(encoding='utf-8').splitlines()[-1] == 'status=error'


def test_the_commit_step_never_stages_an_incomplete_ledger_month_or_a_temporary_file(tmp_path, monkeypatch):
    bash = need_bash()
    register, folder = setup(tmp_path, monkeypatch)
    ledger.record(DAY, folder, register)
    ledger.record('2026-12-01', folder, register)
    (tmp_path / 'data/source').mkdir()
    (tmp_path / 'data/source/metadata.json').write_text('{}\n', encoding='utf-8')
    (tmp_path / 'data/triage-counts.json').write_text('[]\n', encoding='utf-8')
    shutil.copytree(ROOT / 'scripts', tmp_path / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
    git(tmp_path, 'init', '-q')
    git(tmp_path, 'config', 'user.email', 'a@b.c')
    git(tmp_path, 'config', 'user.name', 'a')
    git(tmp_path, 'config', 'core.autocrlf', 'false')
    git(tmp_path, 'add', 'data')
    git(tmp_path, 'commit', '-q', '-m', 'base')
    good = (folder / '2026-11.jsonl').read_bytes()
    (folder / '2026-11.jsonl').write_bytes(good + b'{"alternat')        # a committed month with a cut line
    (folder / '2027-01.jsonl').write_bytes(b'{"alternat')               # a new month that is not complete
    (folder / '.tmp-2026-12').write_bytes(b'x')
    script = run_block(workflow('archive.yml'), 'Commit changes').split("git config user.name")[1]
    script = script[script.index('git add data/snapshots'):script.index('if ! git diff --cached --quiet')]
    script = f'python() {{ "{Path(sys.executable).as_posix()}" "$@"; }}\n' + script
    run = subprocess.run([bash, '-e', '-c', script], cwd=tmp_path, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    staged = git(tmp_path, 'diff', '--cached', '--name-only').split()
    assert [name for name in staged if name.startswith('data/ledger')] == []
    assert (folder / '2026-11.jsonl').read_bytes() == good
    assert not (folder / '2027-01.jsonl').exists() and not (folder / '.tmp-2026-12').exists()


def test_every_committed_ledger_month_passes_the_check():
    months = sorted((ROOT / 'data/ledger').glob('????-??.jsonl'))
    assert months
    for path in months:
        ledger.check_month(path)


# B2
def test_a_day_the_ledger_step_did_not_write_fails_validation_and_gets_no_counts(tmp_path, monkeypatch, capsys):
    register, folder = setup(tmp_path, monkeypatch)
    ledger.record(DAY, folder, register)
    counts.record(DAY, folder, register)
    monkeypatch.setenv('LEDGER_DAY', NEXT)  # the day of this run; its ledger step wrote nothing
    assert validate_daily.main(['--register', str(register)]) == 1
    assert f'no ledger rows dated {NEXT}' in capsys.readouterr().out
    monkeypatch.setattr(counts, 'record', functools.partial(counts.record, folder=folder, register_path=register, snapshot_folder=tmp_path / 'data/snapshots'))
    assert counts.main([]) == 1 and f'no ledger rows dated {NEXT}' in capsys.readouterr().out
    # An empty value (the check step gave no date) is an error, never another day.
    monkeypatch.setenv('LEDGER_DAY', '')
    assert validate_daily.main(['--register', str(register)]) == 1 and 'status=error' in capsys.readouterr().out


def test_the_ledger_script_writes_the_day_of_the_run_not_the_clock(tmp_path, monkeypatch):
    register, folder = setup(tmp_path, monkeypatch)
    seen = []
    monkeypatch.setattr(ledger, 'record', lambda day=None, *a, **k: seen.append(day) or 0)
    monkeypatch.setenv('LEDGER_DAY', NEXT)
    assert ledger.main([]) == 0 and seen == [NEXT]
    monkeypatch.setenv('LEDGER_DAY', '')
    with pytest.raises(ValueError):
        ledger.main([])
    assert seen == [NEXT]


def test_the_workflow_hands_the_day_of_the_check_to_the_ledger_the_counts_and_the_validator():
    text = workflow('archive.yml')
    for script in ('ledger', 'counts', 'validate_daily'):
        step = text[:text.index(f'run: python scripts/{script}.py\n')].rsplit('- name:', 1)[1]
        assert 'LEDGER_DAY: ${{ steps.check.outputs.date }}' in step


# B4
@pytest.mark.parametrize('vnr', ['10483６', '١٠٤٨٣٦', '10483²', '10483', '1048360'])
def test_a_vnr_that_is_not_six_ascii_digits_is_rejected_and_nothing_is_saved(repository, monkeypatch, vnr):
    root, metadata = repository
    bad = content(751).replace(b'\n000007;', f'\n{vnr};'.encode())
    rejected = root / 'rejected.txt'
    monkeypatch.setenv('REJECTED_DOWNLOAD', str(rejected))
    monkeypatch.setattr(archive, 'download', lambda _: (bad, 'header'))
    with pytest.raises(ValueError, match='malformed row'):
        archive.main('2026-11-02')
    assert [p.name for p in (root / 'data/snapshots').iterdir()] == ['2026-11-01.txt']
    assert metadata.read_text(encoding='utf-8') == '{"original": true}\n' and rejected.read_bytes() == bad


def test_the_whole_committed_archive_still_passes():
    paths = sorted((ROOT / 'data/snapshots').rglob('*.txt'))
    assert len(paths) > 20
    for path in paths:
        build.read_snapshot(path)


# B6
@pytest.mark.parametrize('failing', [True, False])
def test_a_failed_date_look_up_warns_and_leaves_the_date_unknown(tmp_path, failing):
    bash = need_bash()
    script = run_block(workflow('pages.yml'), 'Determine last successful archive check')
    stub = 'python() { echo "gh: HTTP 503" >&2; return 1; }\n' if failing else 'python() { echo 2026-11-23; }\n'
    (tmp_path / 'step.sh').write_bytes((stub + script).encode('utf-8'))
    env = dict(os.environ, CHECKED='', GITHUB_OUTPUT='output')
    run = subprocess.run([bash, '--noprofile', '--norc', '-eo', 'pipefail', 'step.sh'], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert (tmp_path / 'output').read_text().splitlines() == ['date=' if failing else 'date=2026-11-23']
    assert ('::warning::' in run.stdout) is failing


# B7
def runs(job_started, job_completed, stamp=None):
    """The Actions API for one successful archive run; `stamp` is the artifact its check left."""
    def api(path):
        if '/workflows/' in path:
            return {'workflow_runs': [{'id': 7}]}
        if '/artifacts' in path:
            return {'artifacts': [{'name': f'source-checked-{stamp}'}] if stamp else []}
        return {'jobs': [{'name': 'archive', 'conclusion': 'success', 'started_at': job_started, 'completed_at': job_completed}]}
    return api


def utc(*parts):
    return datetime(*parts, tzinfo=timezone.utc)


def freshness(tmp_path, monkeypatch, api, now):
    """What the step in freshness.yml writes."""
    monkeypatch.setenv('GITHUB_REPOSITORY', 'owner/repo')
    out = tmp_path / 'freshness-output'
    out.unlink(missing_ok=True)
    out.write_text('')
    monkeypatch.setenv('GITHUB_OUTPUT', str(out))
    monkeypatch.setattr(latest_check, 'api', api)
    latest_check.main(['--freshness'], now=now)
    return dict(line.split('=') for line in out.read_text().splitlines())


def pages_date(monkeypatch, capsys, api, now):
    monkeypatch.setenv('GITHUB_REPOSITORY', 'owner/repo')
    monkeypatch.setattr(latest_check, 'api', api)
    capsys.readouterr()
    latest_check.main([], now=now)
    return capsys.readouterr().out.strip()


def test_a_check_step_that_crosses_midnight_gives_one_date_to_every_path(repository, tmp_path, monkeypatch, capsys):
    root, _ = repository
    monkeypatch.setattr(archive, 'download', lambda _: (content(752), 'header'))
    # The step starts at 23:59:58 Helsinki (21:59:58Z); the source arrives at 00:00:02.
    checked = archive.main(now=utc(2026, 12, 1, 22, 0, 2))
    monkeypatch.setenv('GITHUB_OUTPUT', str(root / 'check-output'))
    monkeypatch.setenv('CHECKED_FILE', str(root / 'source-checked.txt'))
    archive.record_check(checked)
    written = dict(line.split('=') for line in (root / 'check-output').read_text().splitlines())
    assert written == {'date': '2026-12-02', 'checked_at': '20261201T220002Z'}  # the archive deploy path and the ledger day
    assert (root / 'source-checked.txt').read_text() == '20261201T220002Z\n' and (root / 'data/snapshots/2026-12-02.txt').exists()
    api = runs('2026-12-01T21:59:50Z', '2026-12-01T22:04:00Z', written['checked_at'])
    assert pages_date(monkeypatch, capsys, api, utc(2026, 12, 2, 5)) == written['date']
    # 29 h 59 min 59 s after the check: not stale. One second over 30 h: stale.
    assert freshness(tmp_path, monkeypatch, api, utc(2026, 12, 3, 4, 0, 1)) == {'last_checked': written['date'], 'result': 'success'}
    assert freshness(tmp_path, monkeypatch, api, utc(2026, 12, 3, 4, 0, 3)) == {'last_checked': written['date'], 'result': 'failure'}


@pytest.mark.parametrize('now, expected', [
    (utc(2026, 12, 2, 5), {'result': 'success'}),      # certainly under 30 h: the job started 7 h before
    (utc(2026, 12, 3, 4, 0), {}),                      # the job's own times do not decide: the alert is left as it is
    (utc(2026, 12, 3, 5), {'result': 'failure'}),      # certainly over 30 h: the job ended 31 h before
])
def test_a_run_without_a_recorded_time_publishes_no_date_and_alerts_only_when_certain(tmp_path, monkeypatch, capsys, now, expected):
    api = runs('2026-12-01T21:59:50Z', '2026-12-01T22:04:00Z')
    assert pages_date(monkeypatch, capsys, api, now) == ''
    assert freshness(tmp_path, monkeypatch, api, now) == expected


def test_no_successful_run_at_all_is_stale(tmp_path, monkeypatch):
    assert freshness(tmp_path, monkeypatch, lambda path: {'workflow_runs': []}, utc(2026, 12, 2)) == {'result': 'failure'}


def test_the_archive_check_returns_the_time_it_read_after_the_download(repository, monkeypatch):
    monkeypatch.setattr(archive, 'download', lambda _: (content(751), 'header'))
    assert archive.main(now=utc(2026, 12, 1, 22, 0)) == utc(2026, 12, 1, 22, 0)
    assert 'date=$(date' not in workflow('archive.yml')  # no second clock reading after the check


def test_the_workflows_keep_and_read_the_one_check_time():
    text = workflow('archive.yml')
    assert 'name: source-checked-${{ steps.check.outputs.checked_at }}' in text and 'CHECKED_FILE: ${{ runner.temp }}/source-checked.txt' in text
    assert 'checked: ${{ steps.check.outputs.date }}' in text
    fresh = workflow('freshness.yml')
    assert 'run: python scripts/latest_check.py --freshness' in fresh and "if: steps.freshness.outputs.result != ''" in fresh
    assert 'completed_at' not in fresh and 'started_at' not in fresh  # no second reader
