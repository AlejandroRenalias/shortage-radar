"""The check date that the repository carries for builds without GitHub Actions data (Cloudflare Pages)."""
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import build
import check_date
from test_counts import git
from test_pipeline_integrity import need_bash, run_block, workflow

ROOT = Path(__file__).resolve().parents[1]
FILE = 'data/source/last-check.json'
TODAY = date(2026, 12, 10)


def store(root, text):
    (root / 'data/source').mkdir(parents=True, exist_ok=True)
    (root / FILE).write_text(text, encoding='utf-8')


def test_a_recorded_date_is_read_back_and_never_moves_back(tmp_path):
    assert check_date.record('2026-11-02', tmp_path) is True
    assert (tmp_path / FILE).read_bytes() == b'{"last_checked": "2026-11-02"}\n'
    assert check_date.record('2026-11-02', tmp_path) is False
    assert check_date.record('2026-11-01', tmp_path) is False
    assert check_date.read(tmp_path, TODAY) == '2026-11-02'
    assert check_date.record('2026-11-03', tmp_path) is True and check_date.read(tmp_path, TODAY) == '2026-11-03'


@pytest.mark.parametrize('text', ['', '{', '[]', '"2026-11-02"', '{}', '{"last_checked": null}', '{"last_checked": 20261102}',
                                  '{"last_checked": "2026-13-01"}', '{"last_checked": "20261102"}', '{"last_checked": "2026-11-02T10:00:00"}',
                                  '{"last_checked": "2026-12-11"}'])
def test_a_damaged_or_future_date_is_unknown(tmp_path, text):
    store(tmp_path, text)
    assert check_date.read(tmp_path, TODAY) is None


def test_a_missing_file_is_unknown_and_a_bad_day_is_never_stored(tmp_path):
    assert check_date.read(tmp_path, TODAY) is None
    for day in ('', 'today', '2026-02-30'):
        with pytest.raises(ValueError):
            check_date.record(day, tmp_path)
    assert not (tmp_path / FILE).exists()


def test_the_build_uses_the_stored_date_only_when_the_caller_gives_none(tmp_path, monkeypatch):
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.delenv('LAST_CHECKED', raising=False)
    assert build.last_checked() is None
    store(tmp_path, '{"last_checked": "2026-11-02"}')
    assert build.last_checked() == '2026-11-02'
    # The GitHub Pages workflow decides for itself: its value, and unknown when its look-up failed.
    monkeypatch.setenv('LAST_CHECKED', '2026-11-05')
    assert build.last_checked() == '2026-11-05'
    monkeypatch.setenv('LAST_CHECKED', '')
    assert build.last_checked() is None


def test_the_committed_date_is_readable():
    assert check_date.read()


def test_the_date_is_recorded_only_after_a_successful_check_and_a_passed_validation():
    text = workflow('archive.yml')
    assert text.index('python scripts/validate_daily.py') < text.index('python scripts/check_date.py') < text.index('name: Commit changes')
    step = text.split('name: Record the date of the successful check\n')[1].split('- name:')[0]
    # No `always()` or `failure()`: a failed check step stops the job before this step.
    assert "if: steps.validate.outputs.status == 'pass'\n" in step
    assert 'CHECK_DAY: ${{ steps.check.outputs.date }}' in step
    check = text.split('name: Check and archive source\n')[1].split('- name:')[0]
    assert 'continue-on-error' not in check
    assert 'PIPELINE=check-date RESULT=failure' in text and 'PIPELINE=check-date RESULT=success' in text


def test_the_script_writes_the_day_of_the_check(tmp_path):
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts/check_date.py').write_bytes((ROOT / 'scripts/check_date.py').read_bytes())
    run = subprocess.run([sys.executable, 'scripts/check_date.py'], cwd=tmp_path, env=dict(os.environ, CHECK_DAY='2026-11-02'))
    assert run.returncode == 0 and json.loads((tmp_path / FILE).read_text(encoding='utf-8')) == {'last_checked': '2026-11-02'}


# The commit step, run as the workflow runs it, against a real remote.
def clone(tmp_path, name):
    git(tmp_path, 'clone', '-q', '-c', 'core.autocrlf=false', 'remote.git', name)
    work = tmp_path / name
    for key, value in (('user.email', 'a@b.c'), ('user.name', 'a')):
        git(work, 'config', key, value)
    return work


@pytest.fixture
def remote(tmp_path):
    git(tmp_path, 'init', '-q', '--bare', '-b', 'main', 'remote.git')
    work = clone(tmp_path, 'seed')
    (work / 'data/snapshots').mkdir(parents=True)
    (work / 'data/source').mkdir()
    (work / 'data/snapshots/2026-11-01.txt').write_text('x\n', encoding='utf-8')
    (work / 'data/source/metadata.json').write_text('{}\n', encoding='utf-8')
    (work / 'data/triage-counts.json').write_text('[]\n', encoding='utf-8')
    store(work, '{"last_checked": "2026-11-01"}\n')
    (work / 'scripts').mkdir()
    for name in ('check_date.py', 'ledger_guard.sh'):
        (work / 'scripts' / name).write_bytes((ROOT / 'scripts' / name).read_bytes())
    git(work, 'checkout', '-q', '-B', 'main')
    git(work, 'add', '-A')
    git(work, 'commit', '-q', '-m', 'base')
    git(work, 'push', '-q', 'origin', 'main')
    return tmp_path


def commit_step(work, name='Commit changes'):
    """Run the whole step `name`; return the lines it wrote to GITHUB_OUTPUT and the run."""
    # The two `git config` lines of the step would only repeat the test's own identity.
    python = f'python() {{ "{Path(sys.executable).as_posix()}" "$@"; }}\n'
    (work.parent / 'step.sh').write_bytes((python + run_block(workflow('archive.yml'), name)).encode('utf-8'))
    output = work.parent / 'output'
    output.write_text('', encoding='utf-8')
    env = dict(os.environ, GITHUB_OUTPUT=output.as_posix(), GITHUB_REF_NAME='main', RUNNER_TEMP=(work.parent / 'runner').as_posix())
    run = subprocess.run([need_bash(), '--noprofile', '--norc', '-e', (work.parent / 'step.sh').as_posix()], cwd=work, env=env, capture_output=True, text=True)
    return output.read_text(encoding='utf-8').split(), run


def test_a_day_without_data_changes_still_reaches_main_and_asks_for_no_pages_deployment(remote):
    work = clone(remote, 'job')
    check_date.record('2026-11-02', work)
    output, run = commit_step(work)
    assert run.returncode == 0, run.stderr
    assert output == []  # `changed` stays unset
    log = git(remote / 'remote.git', 'log', '-1', '--format=%B', '--name-only', 'main')
    # The one marker stops the workflows of GitHub alone. Any other could stop the Cloudflare build (tests/test_data_push.py).
    assert log.split() == ['Record', 'Fimea', 'check', 'date', '[skip', 'actions]', FILE]


def test_changed_data_is_committed_with_the_date_and_asks_for_a_deployment(remote):
    work = clone(remote, 'job')
    (work / 'data/snapshots/2026-11-02.txt').write_text('y\n', encoding='utf-8')
    check_date.record('2026-11-02', work)
    output, run = commit_step(work)
    assert run.returncode == 0, run.stderr
    assert output == ['changed=true']
    assert git(remote / 'remote.git', 'log', '-1', '--format=%s', '--name-only', 'main').split()[-2:] == ['data/snapshots/2026-11-02.txt', FILE]


def test_a_second_run_of_the_day_commits_nothing(remote):
    work = clone(remote, 'job')
    assert check_date.record('2026-11-01', work) is False
    output, run = commit_step(work)
    assert run.returncode == 0 and output == []
    assert git(remote / 'remote.git', 'rev-list', '--count', 'main').strip() == '1'


def test_another_push_during_the_run_is_kept(remote):
    work, other = clone(remote, 'job'), clone(remote, 'other')
    (other / 'readme').write_text('merged meanwhile\n', encoding='utf-8')
    git(other, 'add', 'readme')
    git(other, 'commit', '-q', '-m', 'merge')
    git(other, 'push', '-q', 'origin', 'main')
    check_date.record('2026-11-02', work)
    _, run = commit_step(work)
    assert run.returncode == 0, run.stderr
    assert git(remote / 'remote.git', 'log', '--format=%s', 'main').splitlines() == ['Record Fimea check date', 'merge', 'base']


def push_from(work, day, snapshot=None):
    """A whole run in its own checkout: the date (and a new snapshot) recorded and committed by the commit step."""
    if snapshot:
        (work / f'data/snapshots/{day}.txt').write_text(snapshot, encoding='utf-8')
    check_date.record(day, work)
    return commit_step(work)


@pytest.mark.parametrize('first, second, kept', [('2026-11-02', '2026-11-03', '2026-11-03'), ('2026-11-03', '2026-11-02', '2026-11-03')])
def test_a_run_on_an_older_checkout_keeps_its_data_and_the_later_date(remote, first, second, kept):
    # Both checkouts are made before either run pushes: a rerun, or a scheduled and a manual run across two dates.
    newer, older = clone(remote, 'first'), clone(remote, 'older')
    assert push_from(newer, first)[1].returncode == 0
    output, run = push_from(older, second, snapshot='accepted\n')
    assert run.returncode == 0, run.stdout + run.stderr
    assert output == ['changed=true']
    bare = remote / 'remote.git'
    assert git(bare, 'show', f'main:data/snapshots/{second}.txt') == 'accepted\n'
    assert git(bare, 'show', 'main:' + FILE) == f'{{"last_checked": "{kept}"}}\n'
    assert git(bare, 'rev-list', '--count', 'main').strip() == '3'


@pytest.mark.parametrize('first, second', [('2026-11-02', '2026-11-03'), ('2026-11-03', '2026-11-02')])
def test_two_date_only_commits_end_with_the_later_date(remote, first, second):
    newer, older = clone(remote, 'first'), clone(remote, 'older')
    assert push_from(newer, first)[1].returncode == 0
    output, run = push_from(older, second)
    assert run.returncode == 0 and output == [], run.stdout + run.stderr
    assert git(remote / 'remote.git', 'show', 'main:' + FILE) == '{"last_checked": "2026-11-03"}\n'


@pytest.mark.parametrize('date_conflicts', [True, False])
def test_any_other_conflict_fails_the_step_and_leaves_main_as_it_is(remote, date_conflicts):
    newer, older = clone(remote, 'first'), clone(remote, 'older')
    (newer / 'data/source/metadata.json').write_text('{"a": 1}\n', encoding='utf-8')
    if date_conflicts:
        check_date.record('2026-11-02', newer)
    assert commit_step(newer)[1].returncode == 0
    head = git(remote / 'remote.git', 'rev-parse', 'main')
    (older / 'data/source/metadata.json').write_text('{"a": 2}\n', encoding='utf-8')
    output, run = push_from(older, '2026-11-03')
    assert run.returncode != 0 and output == []
    assert git(remote / 'remote.git', 'rev-parse', 'main') == head


def test_a_list_that_could_not_be_pushed_is_uploaded_whole(remote):
    work, other = clone(remote, 'job'), clone(remote, 'other')
    (remote / 'runner').mkdir()
    (work / 'data/snapshots/superseded').mkdir()
    saved = {'data/snapshots/2026-11-01.txt': 'second list of the day\n', 'data/snapshots/superseded/2026-11-01T101500Z-0a1b2c3d.txt': 'x\n', 'data/source/metadata.json': '{"a": 2}\n'}
    for name, text in saved.items():
        (work / name).write_text(text, encoding='utf-8')
    (work / 'data/triage-counts.json').write_text('[1]\n', encoding='utf-8')
    assert commit_step(work, 'Copy the accepted list')[1].returncode == 0
    # Another push changed the same files: the rebase stops, and the checkout no longer has the files of this run.
    (other / 'data/source/metadata.json').write_text('{"a": 1}\n', encoding='utf-8')
    (other / 'data/snapshots/2026-11-01.txt').write_text('another list\n', encoding='utf-8')
    assert commit_step(other)[1].returncode == 0
    assert commit_step(work)[1].returncode != 0
    assert (work / 'data/source/metadata.json').read_text(encoding='utf-8') != saved['data/source/metadata.json']
    copy = remote / 'runner/accepted-shortages'
    assert {p.relative_to(copy).as_posix(): p.read_text(encoding='utf-8') for p in copy.rglob('*') if p.is_file()} == saved


def test_a_push_that_is_refused_three_times_fails_the_step(remote):
    work = clone(remote, 'job')
    hook = remote / 'remote.git/hooks/pre-receive'
    hook.write_bytes(b'#!/bin/sh\nexit 1\n')
    hook.chmod(0o755)
    (work / 'data/snapshots/2026-11-02.txt').write_text('y\n', encoding='utf-8')
    output, run = commit_step(work)
    assert run.returncode != 0 and output == []
    assert '2026-11-02.txt' not in git(remote / 'remote.git', 'ls-tree', '-r', '--name-only', 'main')


def test_the_accepted_list_is_copied_before_the_commit_and_uploaded_only_when_the_commit_failed():
    steps = workflow('archive.yml').split('      - name: ')
    at = {step.split('\n')[0]: i for i, step in enumerate(steps)}
    assert at['Copy the accepted list'] < at['Commit changes'] < at['Preserve the accepted list']
    assert 'continue-on-error: true\n' in steps[at['Copy the accepted list']]      # a failed copy does not stop the commit
    upload = steps[at['Preserve the accepted list']]
    assert "        if: failure() && steps.commit.outcome == 'failure'\n" in upload and 'uses: actions/upload-artifact@v7\n' in upload
    assert 'path: ${{ runner.temp }}/accepted-shortages\n' in upload


def test_the_archive_job_checks_out_the_tip_of_the_branch():
    job = workflow('archive.yml').split('\n  archive:\n', 1)[1].split('\n  deploy:\n', 1)[0]
    checkout = job.split('uses: actions/checkout@')[1].split('- uses:')[0]
    assert 'ref: ${{ github.ref_name }}\n' in checkout
