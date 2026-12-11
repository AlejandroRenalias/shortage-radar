import ast
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from docs_only import changed_files
from page_tests import SCRIPTS, needs_page_tests

SCRIPT = ROOT / 'scripts/page_tests.py'
WORKFLOW = ROOT / '.github/workflows/test.yml'


@pytest.mark.parametrize('change, run', [
    (('M', 'scripts/check_pages.py'), True),                                  # a checker script
    (('M', 'scripts/critical_charts.py'), True),                              # imported through pages.py
    (('M', 'scripts/page_tests.py'), True),
    (('M', 'tests/test_check_pages.py'), True),                               # the test file
    (('M', 'tests/conftest.py'), True),
    (('M', 'site/style.css'), True),                                          # site CSS
    (('A', 'site/new/deep.css'), True),
    (('M', 'site/research.js'), True),                                        # site JS
    (('D', 'site/lib.js'), True),
    (('M', 'site/fonts/figtree-latin.woff2'), True),
    (('M', 'design-checks/removed-allowed.json'), True),                      # design-checks
    (('M', '.github/workflows/test.yml'), True),                              # the workflow
    (('A', 'requirements.txt'), True),
    (('A', 'pyproject.toml'), True),
    (('M', 'pytest.ini'), True),                                              # pytest configuration at the root
    (('A', '.pytest.ini'), True),
    (('A', 'pytest.toml'), True),
    (('A', '.pytest.toml'), True),
    (('M', 'tests/pytest.ini'), True),                                        # and under tests/
    (('A', 'tests/.pytest.ini'), True),
    (('A', 'tests/pytest.toml'), True),
    (('A', 'tests/.pytest.toml'), True),
    (('A', 'tests/pyproject.toml'), True),
    (('A', 'tests/tox.ini'), True),
    (('A', 'tests/setup.cfg'), True),
    (('M', 'scripts/build.py'), False),                                       # a data-pipeline script only
    (('M', 'docs/pytest.md'), False),                                         # a nearby file that pytest does not read
    (('M', 'tests/notes.md'), False),
    (('M', 'scripts/fetch_register.py'), False),
    (('M', 'data/source/last-check.json'), False),
    (('M', 'tests/test_build.py'), False),
    (('M', 'docs/internals.md'), False),
    (('R100', 'site/research.js', 'docs/research.txt'), True),                # a rename out of a relevant path
    (('R090', 'scripts/pages.py', 'scripts/old_pages.py'), True),
    (('R100', 'docs/a.txt', 'design-checks/a.txt'), True),                    # and into one
    (('R100', 'docs/a.md', 'docs/b.md'), False),
])
def test_which_changes_run_the_page_check_tests(change, run):
    assert needs_page_tests([change]) is run


def test_one_relevant_file_among_others_runs_the_tests():
    assert needs_page_tests([('M', 'scripts/build.py'), ('M', 'site/style.css')])
    assert not needs_page_tests([('M', 'scripts/build.py'), ('M', 'README.md')])


def test_no_changed_files_runs_the_tests():
    assert needs_page_tests([])


def imports(path):
    """The names of every script that `path` imports, also inside a function."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return {name for name in names if (ROOT / f'scripts/{name}.py').is_file()}


def test_every_script_that_the_checkers_or_the_test_import_is_listed():
    todo = [ROOT / 'tests/test_check_pages.py', ROOT / 'tests/conftest.py', SCRIPT,
            *(ROOT / f'scripts/{name}.py' for name in ('check_pages', 'check_layout', 'check_elements'))]
    seen = set()
    while todo:
        for name in imports(todo.pop()) - seen:
            seen.add(name)
            todo.append(ROOT / f'scripts/{name}.py')
    assert seen - set(SCRIPTS) == set()
    assert all((ROOT / f'scripts/{name}.py').is_file() for name in SCRIPTS)


# ---- On a real repository, as the workflow runs it
def git(folder, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'commit.gpgsign=false', *args],
                          cwd=folder, check=True, capture_output=True, text=True).stdout.strip()


def test_a_real_rename_out_of_the_site_runs_the_tests(tmp_path):
    git(tmp_path, 'init', '-q')
    (tmp_path / 'site').mkdir()
    (tmp_path / 'site/lib.js').write_text('const a = 1;\n' * 20, encoding='utf-8')
    git(tmp_path, 'add', '-A')
    git(tmp_path, 'commit', '-q', '-m', 'base')
    git(tmp_path, 'mv', 'site/lib.js', 'lib.txt')
    git(tmp_path, 'commit', '-q', '-m', 'move')
    changes = changed_files('HEAD^1', 'HEAD', tmp_path)
    assert [c[0] for c in changes] == ['R100'] and needs_page_tests(changes)


def test_the_classifier_fails_on_an_unknown_base():
    done = subprocess.run([sys.executable, '-B', str(SCRIPT), 'missing^1', 'HEAD'], capture_output=True, text=True)
    assert done.returncode != 0 and 'page_tests=' not in done.stdout


# ---- The step of the workflow: skipped only when the classifier job succeeded and printed page_tests=false.
def step_runs(result, output):
    """Whether the step runs, by the workflow's own condition (only the operators and names the condition uses are known)."""
    lines = WORKFLOW.read_text(encoding='utf-8').splitlines()
    start = lines.index('      - name: python -m pytest -q tests/test_check_pages.py')
    condition = lines[start + 1].strip()
    assert condition.startswith('if: ${{ ') and 'tests/test_check_pages.py --shard' in lines[start + 2]
    expression = condition.removeprefix('if: ${{').removesuffix('}}').strip().replace('||', ' or ').replace('&&', ' and ')

    class Dotted(dict):
        __getattr__ = dict.__getitem__
    needs = Dotted(changes=Dotted(result=result, outputs=Dotted(page_tests=output)))
    return bool(eval(expression, {'__builtins__': {}}, {'needs': needs}))


@pytest.mark.parametrize('result, output, run', [
    ('success', 'false', False),
    ('success', 'true', True),
    ('success', '', True),             # no output
    ('failure', '', True),             # the classifier failed
    ('failure', 'false', True),
    ('skipped', '', True),             # an event without the classifier job
    ('cancelled', 'false', True),
])
def test_the_step_is_skipped_only_for_a_classifier_that_succeeded_with_false(result, output, run):
    assert step_runs(result, output) is run


def test_the_page_check_itself_has_no_condition():
    text = WORKFLOW.read_text(encoding='utf-8')
    assert '      - run: python scripts/check_pages.py --build --base ../base --shard ${{ matrix.shard }}/4' in text.splitlines()
