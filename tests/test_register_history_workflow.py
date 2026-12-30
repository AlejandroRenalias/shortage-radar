"""The daily register copy in the archive workflow: the step after the archive is pushed, the job output and the alert entry."""
import json
import os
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


def step(name):
    return job('archive').split(f'- name: {name}\n', 1)[1].split('\n      - name:', 1)[0]


def condition(status):
    """The answer of the step's `if` when the register step reported `status` ('' when it reported nothing)."""
    text = re.search(r'^ +if: (.+)$', step(STEP), re.M)[1]
    return eval(text.replace('steps.register.outputs.register_status', repr(status)).replace('||', 'or'), {})


def test_the_step_is_the_last_one_and_cannot_stop_the_job():
    names = re.findall(r'^      - name: (.+)$', job('archive'), re.M)
    assert names[-1] == STEP and names.index('Commit changes') < names.index(STEP)
    lines = [line.strip() for line in step(STEP).splitlines()]
    for line in ('id: register_history', 'continue-on-error: true', 'timeout-minutes: 5', 'TZ: Europe/Helsinki'):
        assert line in lines
    # The archive keeps its 20 minutes: the 5 of this step come on top.
    assert int(re.search(r'^    timeout-minutes: (\d+)$', job('archive'), re.M)[1]) >= 25
    # No other step of the job knows of the copy.
    assert 'register-history' not in job('archive').split(f'- name: {STEP}\n')[0] and 'register_history.py' not in job('archive').split(f'- name: {STEP}\n')[0]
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


def use(work, day, name='Alfa'):
    """Put the register of a run date in place, as the register step does."""
    (work / 'data/source').mkdir(parents=True, exist_ok=True)
    (work / 'data/source/register.xml').write_bytes(register(day).replace(b'</Perusrekisteri>', f'<!-- {name} --></Perusrekisteri>'.encode()))
    (work / 'data/source/register-metadata.json').write_text(json.dumps({'register_last_modified': 'x', 'register_date': day, 'register_file': OLD}), encoding='utf-8')


@pytest.fixture
def work(remote):  # noqa: F811
    """The checkout of the job, with the scripts, and a remote that has a README and two recorded days."""
    need_bash()
    seed = clone(remote, 'days')
    shutil.copytree(ROOT / 'scripts', seed / 'scripts', ignore=shutil.ignore_patterns('__pycache__'), dirs_exist_ok=True)
    (seed / '.gitignore').write_text('data/source/register*\n__pycache__/\n', encoding='utf-8')
    (seed / HISTORY).mkdir()
    (seed / HISTORY / 'README.md').write_text('What the files are.\n', encoding='utf-8')
    for day in ('2026-12-01', '2026-12-02'):
        use(seed, day)
        subprocess.run([sys.executable, 'scripts/register_history.py'], cwd=seed, check=True, capture_output=True)
    git(seed, 'add', '-A')
    git(seed, 'commit', '-q', '-m', 'days')
    git(seed, 'push', '-q', 'origin', 'HEAD:main')
    folder = clone(remote, 'job')
    use(folder, '2026-12-03')
    return folder


def record_step(work, before=''):
    """Run the step as the workflow does. `before` is shell code that goes first."""
    python = f'python() {{ "{Path(sys.executable).as_posix()}" "$@"; }}\n'
    script = work.parent / 'record.sh'
    script.write_bytes((python + before + '\n' + run_block(workflow('archive.yml'), STEP)).encode('utf-8'))
    shutil.rmtree(work.parent / 'temp', ignore_errors=True)
    (work.parent / 'temp').mkdir()
    git(work, 'worktree', 'prune')
    env = dict(os.environ, RUNNER_TEMP=(work.parent / 'temp').as_posix(), GITHUB_REF_NAME='main')
    return subprocess.run([need_bash(), '--noprofile', '--norc', '-e', script.as_posix()], cwd=work, env=env, capture_output=True, text=True)


def on_main(work):
    """{name: content} of the recorded days on the remote."""
    bare = work.parent / 'remote.git'
    return {name.rsplit('/', 1)[1]: subprocess.run(['git', 'show', f'main:{name}'], cwd=bare, capture_output=True, check=True).stdout
            for name in git(bare, 'ls-tree', '-r', '--name-only', 'main', HISTORY).split()}


def head(work):
    return git(work.parent / 'remote.git', 'rev-parse', 'main')


DAYS = ['2026-12-01.xml.xz', '2026-12-02.jsonl', 'README.md']


def test_the_new_day_is_pushed_in_a_commit_of_its_own_and_the_checkout_stays_as_it_was(work):
    before, tree = on_main(work), (git(work, 'rev-parse', 'HEAD'), git(work, 'status', '--porcelain'))
    done = record_step(work)
    assert done.returncode == 0, done.stdout + done.stderr
    after = on_main(work)
    assert sorted(after) == sorted([*DAYS, '2026-12-03.jsonl']) and {k: after[k] for k in before} == before
    log = git(work.parent / 'remote.git', 'log', '-1', '--format=%B', '--name-only', 'main')
    assert log.split('\n')[0] == 'Record the basic register of 2026-12-03' and log.split()[-1] == f'{HISTORY}/2026-12-03.jsonl'
    assert len(git(work.parent / 'remote.git', 'log', '-1', '--format=', '--name-only', 'main').split()) == 1
    # The one marker stops the workflows of GitHub alone. Any other could stop the Cloudflare build (tests/test_data_push.py).
    assert log.split('\n')[1:3] == ['', '[skip actions]'] and log.lower().count('skip') == 1 and 'no ci' not in log.lower()
    assert (git(work, 'rev-parse', 'HEAD'), git(work, 'status', '--porcelain')) == tree
    # A later run of the day adds no commit.
    tip = head(work)
    assert record_step(work).returncode == 0 and head(work) == tip


def test_a_push_that_comes_too_late_starts_again_from_the_newer_commit(work):
    other = clone(work.parent, 'other')
    (other / 'note.txt').write_text('x\n', encoding='utf-8')
    git(other, 'add', 'note.txt')
    git(other, 'commit', '-q', '-m', 'other')
    # The other commit lands between the first fetch and the first push.
    race = f'git() {{ if [ "$1" = push ] && [ ! -e ../raced ]; then touch ../raced; command git -C "{other.as_posix()}" push -q origin HEAD:main; fi; command git "$@"; }}'
    done = record_step(work, race)
    assert done.returncode == 0, done.stdout + done.stderr
    assert '2026-12-03.jsonl' in on_main(work)
    assert git(work.parent / 'remote.git', 'log', '-2', '--format=%s', 'main').split('\n')[:2] == ['Record the basic register of 2026-12-03', 'other']


@pytest.mark.parametrize('suffix', ['jsonl', 'xml.xz'])
@pytest.mark.parametrize('same', [True, False])
def test_a_day_that_another_run_recorded_first_never_gets_a_second_file(work, suffix, same):
    """An add/add conflict, or two files of one day, in a rebase. Here there is none: the attempt starts again and finds the day."""
    other = clone(work.parent, 'other')
    use(other, '2026-12-03')
    if not same:
        path = other / 'data/source/register.xml'
        path.write_bytes(re.sub(rb'<Kaupan>1', b'<Kaupan>0', path.read_bytes(), count=1))
    if suffix == 'xml.xz':
        (other / HISTORY / '2026-12-02.jsonl').unlink()
        (other / HISTORY / '2026-12-01.xml.xz').unlink()
    subprocess.run([sys.executable, 'scripts/register_history.py'], cwd=other, capture_output=True)
    git(other, 'add', f'{HISTORY}/2026-12-03.{suffix}')
    git(other, 'commit', '-q', '-m', 'other')
    race = f'git() {{ if [ "$1" = push ] && [ ! -e ../raced ]; then touch ../raced; command git -C "{other.as_posix()}" push -q origin HEAD:main; fi; command git "$@"; }}'
    done = record_step(work, race)
    assert sorted(on_main(work)) == sorted([*DAYS, f'2026-12-03.{suffix}'])
    assert git(work.parent / 'remote.git', 'log', '-1', '--format=%s', 'main') == 'other\n'
    assert (done.returncode == 0) is same, done.stdout + done.stderr
    assert ('recorded with other records' in done.stdout) is not same


@pytest.mark.parametrize('trouble', ['the push is refused', 'the recording crashes', 'the new file is cut', 'the check crashes', 'the fetch fails'])
def test_a_failure_pushes_nothing_and_fails_the_step(work, trouble):
    """The step is the alert: nothing that went wrong may read as a success."""
    tip, real = head(work), Path(sys.executable).as_posix()
    before = {
        'the push is refused': 'git() { if [ "$1" = push ]; then return 1; fi; command git "$@"; }',
        'the recording crashes': 'python() { return 137; }',
        'the new file is cut': f'python() {{ "{real}" "$@" || return; for f in "$copy"/{HISTORY}/2026-12-03.*; do head -c 8 "$f" > ../cut; cp ../cut "$f"; done; }}',
        'the check crashes': f'python() {{ if [ "$2" = --check ]; then return 137; fi; "{real}" "$@"; }}',
        'the fetch fails': 'git() { if [ "$1" = fetch ]; then return 1; fi; command git "$@"; }'}[trouble]
    done = record_step(work, before)
    assert done.returncode != 0, done.stdout + done.stderr
    assert head(work) == tip and git(work, 'status', '--porcelain') == ''


def test_a_damaged_recorded_day_fails_the_step_and_the_new_day_is_still_pushed(work):
    other = clone(work.parent, 'other')
    (other / HISTORY / '2026-12-02.jsonl').write_bytes(b'cut')
    (other / HISTORY / '2099-01-01.xml.xz').write_bytes(b'bad')
    git(other, 'add', '-A')
    git(other, 'commit', '-q', '-m', 'damage')
    git(other, 'push', '-q', 'origin', 'HEAD:main')
    done = record_step(work)
    assert done.returncode == 1 and 'day 2026-12-02 cannot be used' in done.stdout and 'day 2099-01-01 cannot be used' in done.stdout
    assert '2026-12-03.jsonl' in on_main(work)


def test_the_archive_is_pushed_and_asks_for_its_deployment_without_the_register_copy(work):
    """The commit step has nothing of the copy, not even when the folder of the checkout was changed."""
    (work / 'data/snapshots/2026-12-03.txt').write_text('y\n', encoding='utf-8')
    (work / HISTORY / '2026-12-03.jsonl').write_text('left over\n', encoding='utf-8')
    output, done = commit_step(work)
    assert done.returncode == 0 and output == ['changed=true'], done.stdout + done.stderr
    assert sorted(on_main(work)) == DAYS
    assert HISTORY not in run_block(workflow('archive.yml'), 'Commit changes')


@pytest.mark.parametrize('archive, outcome, expected', [
    ('success', 'failure', ['register-history failure']),
    ('success', 'success', ['register-history success']),
    ('success', 'skipped', []),
    ('success', 'cancelled', []),
    ('success', '', []),
    ('failure', 'failure', []),  # the archive entry tells it
])
def test_the_alert_job_opens_and_closes_the_entry(archive, outcome, expected):
    script = textwrap.dedent(job('alert').split('run: |\n', 1)[1])
    script = script.replace('${{ needs.archive.outputs.register_history }}', outcome).replace('${{ needs.archive.result }}', archive)
    script = 'python() { echo "$PIPELINE $RESULT"; }\nPIPELINE=archive\n' + re.sub(r'\$\{\{.*?\}\}', '', script)
    done = subprocess.run([need_bash(), '-e', '-c', script], capture_output=True, text=True, check=True)
    assert [line for line in done.stdout.splitlines() if line.startswith('register-history')] == expected


def test_the_entry_says_that_a_day_that_is_not_recorded_is_lost():
    assert 'Fimea replaces the file, so a day that is not recorded is lost unless one of the later runs of the same day records it' in MEANING['register-history']
