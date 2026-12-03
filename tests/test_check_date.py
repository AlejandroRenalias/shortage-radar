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
    git(tmp_path, 'clone', '-q', 'remote.git', name)
    work = tmp_path / name
    for key, value in (('user.email', 'a@b.c'), ('user.name', 'a'), ('core.autocrlf', 'false')):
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
    git(work, 'checkout', '-q', '-B', 'main')
    git(work, 'add', '-A')
    git(work, 'commit', '-q', '-m', 'base')
    git(work, 'push', '-q', 'origin', 'main')
    return tmp_path


def commit_step(work):
    """Run the whole 'Commit changes' step; return the lines it wrote to GITHUB_OUTPUT and the run."""
    # The two `git config` lines of the step would only repeat the test's own identity.
    (work.parent / 'step.sh').write_bytes(run_block(workflow('archive.yml'), 'Commit changes').encode('utf-8'))
    output = work.parent / 'output'
    output.write_text('', encoding='utf-8')
    env = dict(os.environ, GITHUB_OUTPUT=output.as_posix(), GITHUB_REF_NAME='main')
    run = subprocess.run([need_bash(), '--noprofile', '--norc', '-e', (work.parent / 'step.sh').as_posix()], cwd=work, env=env, capture_output=True, text=True)
    return output.read_text(encoding='utf-8').split(), run


def test_a_day_without_data_changes_still_reaches_main_and_asks_for_no_pages_deployment(remote):
    work = clone(remote, 'job')
    check_date.record('2026-11-02', work)
    output, run = commit_step(work)
    assert run.returncode == 0, run.stderr
    assert output == []  # `changed` stays unset
    log = git(remote / 'remote.git', 'log', '-1', '--format=%B', '--name-only', 'main')
    assert log.split() == ['Record', 'Fimea', 'check', 'date', FILE]
    # Markers that make Cloudflare Pages or GitHub skip a build.
    assert not any(marker in log.lower() for marker in ('skip', 'no ci'))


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


def test_a_conflicting_push_fails_the_step_and_leaves_main_as_it_is(remote):
    work, other = clone(remote, 'job'), clone(remote, 'other')
    check_date.record('2026-11-03', other)
    git(other, 'commit', '-q', '-am', 'newer')
    git(other, 'push', '-q', 'origin', 'main')
    check_date.record('2026-11-02', work)
    output, run = commit_step(work)
    assert run.returncode != 0 and output == []
    assert git(remote / 'remote.git', 'show', 'main:' + FILE) == '{"last_checked": "2026-11-03"}\n'
