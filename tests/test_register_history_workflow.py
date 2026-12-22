"""The daily register copy in the archive workflow: the step, the guard in the commit step, the job output and the alert entry."""
import json
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_register
from pipeline_alert import MEANING
from test_check_date import clone, commit_step, remote  # noqa: F401 (fixture)
from test_counts import git
from test_fetch_register import OLD, damage, folder, outputs, register, run, serve  # noqa: F401 (fixture)
from test_kanta import job
from test_pipeline_integrity import need_bash, run_block, workflow

STEP = 'Record the daily register copy'
HISTORY = 'data/register-history'
SHELLS = [['-e'], ['-eo', 'pipefail']]


def step(name):
    return job('archive').split(f'- name: {name}\n', 1)[1].split('\n      - name:', 1)[0]


def condition(status):
    """The answer of the step's `if` when the register step reported `status` ('' when it reported nothing)."""
    text = re.search(r'^ +if: (.+)$', step(STEP), re.M)[1]
    return eval(text.replace('steps.register.outputs.register_status', repr(status)).replace('||', 'or'), {})


def test_the_step_follows_the_counts_and_cannot_stop_the_job():
    names = re.findall(r'^      - name: (.+)$', job('archive'), re.M)
    assert names[names.index('Record daily counts') + 1] == STEP
    assert names.index(STEP) < names.index('Validate the daily ledger') < names.index('Commit changes')
    lines = [line.strip() for line in step(STEP).splitlines()]
    for line in ('id: register_history', 'continue-on-error: true', 'timeout-minutes: 5', 'TZ: Europe/Helsinki', 'run: python scripts/register_history.py'):
        assert line in lines
    # Only the job output reads the result of the step.
    assert [line.strip() for line in workflow('archive.yml').splitlines() if 'steps.register_history' in line] == ['register_history: ${{ steps.register_history.outcome }}']


@pytest.mark.parametrize('case, status', [('downloaded', 'ok'), ('committed copy', 'fallback'), ('none', 'failed')])
def test_the_step_runs_exactly_when_the_run_has_a_register(folder, monkeypatch, case, status):  # noqa: F811
    serve(monkeypatch, {OLD: register()} if case == 'downloaded' else {})
    if case == 'none':
        damage(folder, 'missing')
        with pytest.raises(fetch_register.RegisterSourceError):
            run(folder, monkeypatch)
    else:
        run(folder, monkeypatch)
    assert outputs(folder)['register_status'] == status
    on_disk = [(folder / 'data/source' / name).exists() for name in ('register.xml', 'register-metadata.json')]
    assert on_disk == [condition(status)] * 2


def test_the_condition_does_not_read_the_outcome_of_the_register_step():
    # The triage counts run after the fetch in the same step: their failure fails the step although the register is good.
    block = run_block(workflow('archive.yml'), 'Record impact triage counts')
    assert block.index('fetch_register.py') < block.index('record_triage.py')
    assert 'outcome' not in re.search(r'^ +if: (.+)$', step(STEP), re.M)[1]
    assert condition('') is False  # the fetch was cut before it reported anything


def add_day(work, day):
    """Record a register with this run date as the workflow does, with the real script. Returns the new file."""
    before = set((work / HISTORY).glob('*'))
    (work / 'data/source').mkdir(parents=True, exist_ok=True)
    (work / 'data/source/register.xml').write_bytes(register(day))
    (work / 'data/source/register-metadata.json').write_text(json.dumps({'register_last_modified': 'x', 'register_date': day, 'register_file': OLD}), encoding='utf-8')
    subprocess.run([sys.executable, 'scripts/register_history.py'], cwd=work, check=True, capture_output=True)
    added = set((work / HISTORY).glob('*')) - before
    assert len(added) == 1
    return added.pop()


def copy_scripts(work):
    shutil.copytree(ROOT / 'scripts', work / 'scripts', ignore=shutil.ignore_patterns('__pycache__'), dirs_exist_ok=True)


@pytest.fixture
def work(tmp_path):
    """A repository with the scripts and one commit."""
    need_bash()
    git(tmp_path, 'init', '-q')
    for key, value in (('user.email', 'a@b.c'), ('user.name', 'a'), ('core.autocrlf', 'false')):
        git(tmp_path, 'config', key, value)
    copy_scripts(tmp_path)
    (tmp_path / 'data').mkdir()
    (tmp_path / 'data/triage-counts.json').write_text('[]\n', encoding='utf-8')
    git(tmp_path, 'add', 'data')
    git(tmp_path, 'commit', '-q', '-m', 'base')
    return tmp_path


@pytest.fixture
def recorded(work):
    """The same repository with a README and three committed days: two whole copies and a change file."""
    days = [add_day(work, day).name for day in ('2026-11-30', '2026-12-01', '2026-12-02')]
    assert days == ['2026-11-30.xml.xz', '2026-12-01.xml.xz', '2026-12-02.jsonl']
    (work / HISTORY / 'README.md').write_text('What the files are.\n', encoding='utf-8')
    git(work, 'add', HISTORY)
    git(work, 'commit', '-q', '-m', 'days')
    return work


def contents(work):
    return {p.name: p.read_bytes() for p in (work / HISTORY).iterdir()}


def guard(work, shell, python=None):
    """Run the guard of the commit step. `python` is the body of a shell function that stands for the check; without it the real script runs."""
    block = run_block(workflow('archive.yml'), 'Commit changes')
    block = block[block.index('# register history guard start'):block.index('# register history guard end')]
    python = python or f'"{Path(sys.executable).as_posix()}" "$@"'
    return subprocess.run([need_bash(), '--noprofile', '--norc', *shell, '-c', f'python() {{ {python}; }}\n{block}\necho "guard done"\n'], cwd=work, capture_output=True, text=True)


def staged(work):
    return dict(line.split('\t')[::-1] for line in git(work, 'diff', '--cached', '--name-status').splitlines())


@pytest.mark.parametrize('shell', SHELLS)
def test_the_guard_stages_only_a_new_day_that_can_be_rebuilt(recorded, shell):
    days, before = recorded / HISTORY, contents(recorded)
    good = add_day(recorded, '2026-12-03')
    before[good.name] = good.read_bytes()
    # Two new files that were cut, a temporary file, a committed day that was cut (the new day is built on it), one with a line more and one deleted.
    (days / '2026-12-04.jsonl').write_bytes(good.read_bytes().replace(b'2026-12-03', b'2026-12-04')[:-20])
    (days / '2026-12-05.xml.xz').write_bytes(before['2026-12-01.xml.xz'][:100])
    (days / '.tmp-2026-12-06.jsonl').write_bytes(b'x')
    (days / '2026-12-01.xml.xz').write_bytes(b'cut')
    (days / '2026-12-02.jsonl').write_bytes(before['2026-12-02.jsonl'] + b'[0,1,[]]\n')
    (days / '2026-11-30.xml.xz').unlink()
    done = guard(recorded, shell)
    assert done.returncode == 0 and done.stdout.endswith('guard done\n'), done.stdout + done.stderr
    assert staged(recorded) == {f'{HISTORY}/{good.name}': 'A'}
    assert contents(recorded) == before  # the README too
    refused = re.findall(r'^::error::(\S+) is not a usable register day and is not committed$', done.stdout, re.M)
    assert refused == [f'{HISTORY}/2026-12-04.jsonl', f'{HISTORY}/2026-12-05.xml.xz']


@pytest.mark.parametrize('shell', SHELLS)
def test_the_guard_checks_new_files_only(recorded, shell):
    done = guard(recorded, shell, 'echo "check $*"')
    assert done.returncode == 0 and done.stdout == 'guard done\n' and staged(recorded) == {}
    add_day(recorded, '2026-12-03')
    done = guard(recorded, shell, 'echo "check $*"')
    assert done.stdout == f'check scripts/register_history.py --check {HISTORY}/2026-12-03.jsonl\nguard done\n'


@pytest.mark.parametrize('shell', SHELLS)
def test_a_deleted_folder_comes_back(recorded, shell):
    before = contents(recorded)
    shutil.rmtree(recorded / HISTORY)
    assert guard(recorded, shell).returncode == 0
    assert staged(recorded) == {} and contents(recorded) == before


@pytest.mark.parametrize('shell', SHELLS)
@pytest.mark.parametrize('exists', [False, True])
def test_the_guard_does_nothing_without_a_folder_or_with_an_empty_one(work, shell, exists):
    if exists:
        (work / HISTORY).mkdir()
    done = guard(work, shell, 'echo "check $*"')
    assert done.returncode == 0 and done.stdout == 'guard done\n', done.stderr
    assert staged(work) == {} and (work / HISTORY).exists() is exists


@pytest.mark.parametrize('shell', SHELLS)
@pytest.mark.parametrize('crash', ['return 137', f'"{Path(sys.executable).as_posix()}" -c "raise MemoryError"'])
def test_a_crash_of_the_check_removes_the_new_day_and_goes_on(recorded, shell, crash):
    before = contents(recorded)
    add_day(recorded, '2026-12-03')
    done = guard(recorded, shell, crash)
    assert done.returncode == 0 and done.stdout.endswith('guard done\n') and '::error::' in done.stdout
    assert staged(recorded) == {} and contents(recorded) == before


@pytest.mark.parametrize('check_works', [True, False])
def test_the_shortage_data_is_pushed_whatever_the_check_says(remote, check_works):  # noqa: F811
    """The whole commit step against a real remote. Without the script the check cannot even start."""
    job_folder = clone(remote, 'job')
    copy_scripts(job_folder)
    day = add_day(job_folder, '2026-11-02').relative_to(job_folder).as_posix()
    (job_folder / 'data/snapshots/2026-11-02.txt').write_text('y\n', encoding='utf-8')
    if not check_works:
        (job_folder / 'scripts/register_history.py').unlink()
    output, done = commit_step(job_folder)
    assert done.returncode == 0, done.stdout + done.stderr
    assert output == ['changed=true']
    pushed = git(remote / 'remote.git', 'ls-tree', '-r', '--name-only', 'main', 'data').split()
    assert 'data/snapshots/2026-11-02.txt' in pushed and (day in pushed) is check_works
    assert (f'::error::{day} is not a usable register day' in done.stdout) is not check_works


def test_the_guard_runs_before_the_test_for_changed_data():
    block = run_block(workflow('archive.yml'), 'Commit changes')
    assert block.index('# register history guard end') < block.index('data_changed=false')
    assert block.count(HISTORY) == block[block.index('# register history guard start'):block.index('# register history guard end')].count(HISTORY)


@pytest.mark.parametrize('archive, outcome, expected', [
    ('success', 'failure', ['register-history failure']),
    ('success', 'success', ['register-history success']),
    ('success', 'skipped', []),
    ('success', 'cancelled', []),
    ('success', '', []),
    ('failure', 'failure', []),  # nothing was committed: the archive entry tells it
])
def test_the_alert_job_opens_and_closes_the_entry(archive, outcome, expected):
    script = textwrap.dedent(job('alert').split('run: |\n', 1)[1])
    script = script.replace('${{ needs.archive.outputs.register_history }}', outcome).replace('${{ needs.archive.result }}', archive)
    script = 'python() { echo "$PIPELINE $RESULT"; }\nPIPELINE=archive\n' + re.sub(r'\$\{\{.*?\}\}', '', script)
    done = subprocess.run([need_bash(), '-e', '-c', script], capture_output=True, text=True, check=True)
    assert [line for line in done.stdout.splitlines() if line.startswith('register-history')] == expected


def test_the_entry_says_that_a_day_that_is_not_recorded_is_lost():
    assert 'Fimea replaces the file, so a day that is not recorded is lost unless one of the later runs of the same day records it' in MEANING['register-history']
