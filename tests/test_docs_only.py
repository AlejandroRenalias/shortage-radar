import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from docs_only import changed_files, docs_only, is_docs_path


def test_documentation_paths_are_docs():
    assert is_docs_path('docs/internals.md')
    assert is_docs_path('docs/DESIGN.md')
    assert is_docs_path('README.md')
    assert is_docs_path('data/kanta/README.md')
    assert is_docs_path('scripts/NOTES.md')
    assert is_docs_path('LICENSE')
    assert is_docs_path('LICENSE.txt')
    assert is_docs_path('.github/ISSUE_TEMPLATE/bug.yml')


def test_other_paths_are_not_docs():
    assert not is_docs_path('site/lib.js')
    assert not is_docs_path('site/index.html')
    assert not is_docs_path('scripts/build.py')
    assert not is_docs_path('data/source/register-file.json')
    assert not is_docs_path('tests/test_docs_only.py')
    assert not is_docs_path('.github/workflows/test.yml')
    assert not is_docs_path('.github/workflows/test.yml.md.bak')
    assert not is_docs_path('LICENSE/extra.py')
    assert not is_docs_path('docs-old.txt')
    assert not is_docs_path('site/docs/notes.txt')


@pytest.mark.parametrize('path', ['site/README.md', 'site/assets/README.md', 'site/assets/notes/README.md', 'site/m/NOTES.md', 'site/research.js.md'])
def test_markdown_in_a_folder_that_the_build_reads_is_not_docs(path):
    assert not is_docs_path(path)


def test_only_docs_changed_is_docs_only():
    assert docs_only(['docs/internals.md', 'README.md'])
    assert docs_only([('M', 'docs/internals.md'), ('A', 'README.md'), ('R100', 'docs/a.md', 'docs/b.md')])


def test_one_other_file_makes_it_not_docs_only():
    assert not docs_only(['docs/internals.md', 'site/lib.js'])
    assert not docs_only(['README.md', '.github/workflows/test.yml'])


def test_no_changed_files_is_not_docs_only():
    assert not docs_only([])
    assert not docs_only(['', '  '])


def test_windows_separators_are_accepted():
    assert is_docs_path('docs\\internals.md')


@pytest.mark.parametrize('change', [('R100', 'site/research.js', 'docs/research.js'), ('R100', 'site/research.js', 'site/research.js.md'),
                                    ('R100', 'data/register/baseline.xml.xz', 'data/register/baseline.xml.xz.md'),
                                    ('R090', 'scripts/build.py', 'docs/build.md'), ('C100', 'tests/test_x.py', 'docs/test_x.md'),
                                    ('R100', 'docs/a.md', 'site/a.md')])
def test_a_rename_or_copy_counts_by_both_paths(change):
    assert not docs_only([change])


def test_a_deleted_file_a_type_change_and_other_names_keep_the_full_checks():
    assert not docs_only([('D', 'docs/old.md')])
    assert not docs_only([('T', 'docs/link.md')])
    assert not docs_only([('A', 'docs/tähti.md')])
    assert not docs_only([('A', 'docs/a\nb.md')])
    assert not docs_only([('A', 'docs/a.md'), ('D', 'docs/b.md')])


# ---- On real repositories, with the changes that git reports

def git(folder, *args):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'commit.gpgsign=false', *args], cwd=folder, check=True, capture_output=True)


def commit(folder, files=None, move=(), remove=()):
    for name, text in (files or {}).items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding='utf-8')
    for old, new in move:
        (folder / new).parent.mkdir(parents=True, exist_ok=True)
        git(folder, 'mv', old, new)
    for name in remove:
        git(folder, 'rm', '-q', name)
    git(folder, 'add', '-A')
    git(folder, 'commit', '-q', '-m', 'change')
    return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()


BODY = ''.join(f'line {i} of a source file\n' for i in range(30))


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, 'init', '-q', '-b', 'main')
    commit(tmp_path, {'site/research.js': BODY, 'data/register/baseline.xml.xz': BODY, 'docs/note.md': BODY, 'README.md': 'readme\n', 'site/assets/keep.js': BODY})
    return tmp_path


def verdict(repo, base, head):
    return docs_only(changed_files(base, head, repo))


def test_a_real_docs_change_is_docs_only(repo):
    base = commit(repo, {'docs/new.md': 'new\n', 'LICENSE': 'MIT\n', '.github/ISSUE_TEMPLATE/bug.yml': 'name: bug\n', 'tools/NOTES.md': 'notes\n'})
    head = commit(repo, {'docs/note.md': BODY + 'more\n', 'README.md': 'readme 2\n', 'tools/NOTES.md': 'notes 2\n', 'docs/new2.md': 'x\n'})
    assert verdict(repo, base, head)


@pytest.mark.parametrize('old, new', [('site/research.js', 'docs/research.js'), ('site/research.js', 'site/research.js.md'),
                                      ('data/register/baseline.xml.xz', 'data/register/baseline.xml.xz.md'),
                                      ('data/register/baseline.xml.xz', 'docs/baseline.md')])
def test_a_pure_rename_out_of_a_built_folder_is_not_docs_only(repo, old, new):
    base = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    head = commit(repo, move=[(old, new)])
    assert [c[0] for c in changed_files(base, head, repo)] == ['R100']
    assert not verdict(repo, base, head)


def test_a_copy_of_a_built_file_into_docs_is_not_docs_only(repo):
    base = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    head = commit(repo, {'docs/copy.md': BODY})
    assert not verdict(repo, base, head)


def test_a_readme_under_the_assets_folder_is_not_docs_only(repo):
    base = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    head = commit(repo, {'site/assets/notes/README.md': 'notes\n'})
    assert not verdict(repo, base, head)


def test_a_docs_edit_that_git_carries_into_a_renamed_site_file_is_not_docs_only(repo):
    """The base moved docs/note.md to site/note.md; the pull request edits docs/note.md. Its own diff touches docs/ only, the merge touches site/."""
    git(repo, 'checkout', '-q', '-b', 'topic')
    head = commit(repo, {'docs/note.md': BODY + 'an edit\n'})
    git(repo, 'checkout', '-q', 'main')
    base = commit(repo, move=[('docs/note.md', 'site/note.md')])
    assert docs_only(changed_files(base, head, repo)) is False  # the base's own move is in this diff too: not what is built
    git(repo, 'checkout', '-q', '-b', 'merge', base)
    git(repo, 'merge', '-q', '--no-edit', 'topic')
    merge = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    assert (repo / 'site/note.md').read_text(encoding='utf-8').endswith('an edit\n')
    assert not verdict(repo, base, merge)


def test_an_empty_change_and_a_deleted_file_keep_the_full_checks(repo):
    base = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    assert changed_files(base, base, repo) == [] and not verdict(repo, base, base)
    assert not verdict(repo, base, commit(repo, remove=['docs/note.md']))


def test_a_mixed_change_and_a_unicode_name_keep_the_full_checks(repo):
    base = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    assert not verdict(repo, base, commit(repo, {'docs/new.md': 'x\n', 'site/research.js': BODY + 'x\n'}))
    base = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    assert not verdict(repo, base, commit(repo, {'docs/lääke.md': 'x\n'}))


# ---- The heavy jobs of the workflow: they are skipped only when the classifier succeeded and printed docs_only=true.
WORKFLOW = Path(__file__).resolve().parents[1] / '.github/workflows/test.yml'


def job_condition(name):
    """The `if:` expression of job `name` in the workflow, as text."""
    lines = WORKFLOW.read_text(encoding='utf-8').splitlines()
    start = lines.index(f'  {name}:')
    for line in lines[start + 1:]:
        if line.startswith('  ') and not line.startswith('   '):
            break
        if line.startswith('    if: '):
            return line[len('    if: '):].strip()
    raise AssertionError(f'job {name} has no if:')


def runs(name, event='pull_request', result='success', docs_only='', cancelled=False, test='success'):
    """Whether job `name` runs, by the workflow's own condition (only the operators and names the workflow uses are known)."""
    expression = job_condition(name)
    expression = expression.removeprefix('${{').removesuffix('}}').strip()
    expression = expression.replace('&&', ' and ').replace('||', ' or ')
    expression = re.sub(r'!(?!=)', ' not ', expression)
    names = {'github': {'event_name': event}, 'needs': {'test': {'result': test}, 'changes': {'result': result, 'outputs': {'docs_only': docs_only}}}}

    class Dotted(dict):
        __getattr__ = dict.__getitem__
    wrap = lambda v: Dotted({k: wrap(x) for k, x in v.items()}) if isinstance(v, dict) else v
    return bool(eval(expression, {'__builtins__': {}}, {**{k: wrap(v) for k, v in names.items()}, 'cancelled': lambda: cancelled}))


@pytest.mark.parametrize('job', ['pages-build', 'design'])
def test_a_heavy_job_is_skipped_only_for_a_classifier_that_succeeded_with_docs_only_true(job):
    assert not runs(job, result='success', docs_only='true')
    assert runs(job, result='success', docs_only='false')
    assert runs(job, result='success', docs_only='')


@pytest.mark.parametrize('job', ['pages-build', 'design'])
@pytest.mark.parametrize('result', ['failure', 'skipped', 'cancelled'])
def test_a_heavy_job_runs_when_the_classifier_did_not_succeed(job, result):
    # A failed classifier (an unknown base, a git error) has no output; an old output must not be read as a skip either.
    assert runs(job, result=result, docs_only='')
    assert runs(job, result=result, docs_only='true')


@pytest.mark.parametrize('job', ['pages-build', 'design'])
@pytest.mark.parametrize('test', ['failure', 'skipped', 'cancelled'])
@pytest.mark.parametrize('docs_only', ['', 'false', 'true'])
def test_a_heavy_job_does_not_run_when_the_quick_test_job_did_not_succeed(job, test, docs_only):
    assert not runs(job, test=test, docs_only=docs_only)
    assert not runs(job, test=test, result='failure', docs_only=docs_only)


@pytest.mark.parametrize('job', ['pages-build', 'design'])
def test_a_heavy_job_waits_for_the_quick_test_job_and_the_classifier(job):
    lines = WORKFLOW.read_text(encoding='utf-8').splitlines()
    start = lines.index(f'  {job}:')
    assert '    needs: [test, changes]' in lines[start + 1:start + 3]


@pytest.mark.parametrize('job', ['pages-build', 'design'])
def test_a_heavy_job_does_not_run_outside_pull_requests_or_when_the_run_is_cancelled(job):
    assert not runs(job, event='push')
    assert not runs(job, result='failure', cancelled=True)


def test_the_classifier_fails_on_an_unknown_base():
    done = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve().parents[1] / 'scripts/docs_only.py'), 'missing^1', 'HEAD'], capture_output=True, text=True)
    assert done.returncode != 0 and 'docs_only=' not in done.stdout


def test_a_pull_request_branch_runs_once_per_commit_and_a_newer_commit_cancels_the_older_run():
    text = WORKFLOW.read_text(encoding='utf-8')
    assert re.search(r'^on:\n  push:\n    branches: \[main\]\n  pull_request:\n', text, re.M)
    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in text
    # A push to main has a group of its own (the run id), so no run on main is cancelled or dropped from a queue.
    assert "group: tests-${{ github.event_name == 'pull_request' && github.head_ref || github.run_id }}" in text
