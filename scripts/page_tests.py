"""Whether a pull request can change the result of the tests of the page check (tests/test_check_pages.py).

Those tests are the slow part of the design job. They run when the pull request touches a file they read or run: the page check scripts and
every script that they or the test import, the test file and tests/conftest.py, design-checks/, the workflow, Python dependency and pytest
configuration files, every script and style file of the site, and the fonts that the test copies into its pages. Otherwise the step is skipped.
tests/test_page_tests.py fails when an imported script is missing from SCRIPTS.

The skip is only for a known set of changes: a rename or a copy counts by its old path and its new path, and an empty change set runs the tests.
The workflow runs the tests unless this script succeeded and printed page_tests=false.
"""
import fnmatch
import os
import sys

from docs_only import changed_files

# The checkers, what they and the test import (also imports inside a function), and the two classifiers.
SCRIPTS = ('assets', 'changes', 'check_elements', 'check_layout', 'check_pages', 'critical', 'critical_charts', 'critical_copy',
           'critical_copy_methods', 'critical_pages', 'docs_only', 'end_date', 'gaps', 'packs', 'page_tests', 'pages', 'periods',
           'pilot_list', 'site_url', 'triage')

# `*` also matches `/`: site/*.js is every script file under site/.
PATTERNS = (*(f'scripts/{name}.py' for name in SCRIPTS), 'tests/test_check_pages.py', 'tests/conftest.py', 'design-checks/*',
            '.github/workflows/test.yml', 'site/*.js', 'site/*.css', 'site/fonts/*',
            'requirements*.txt', 'pyproject.toml', 'setup.cfg', 'tox.ini', 'pytest.ini', 'conftest.py',
            # pytest reads the first of these in the root and in tests/ (its rootdir and test-path search).
            '.pytest.ini', 'pytest.toml', '.pytest.toml', 'tests/pytest.ini', 'tests/.pytest.ini', 'tests/pytest.toml',
            'tests/.pytest.toml', 'tests/pyproject.toml', 'tests/tox.ini', 'tests/setup.cfg')


def is_relevant(path):
    path = path.replace('\\', '/')
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in PATTERNS)


def needs_page_tests(changes):
    """`changes` are (status, path, ...) of `git diff --name-status`; every path counts, so a rename out of a relevant path runs the tests."""
    paths = [path for _, *both in changes for path in both]
    return not paths or any(is_relevant(path) for path in paths)


if __name__ == '__main__':
    result = 'true' if needs_page_tests(changed_files(sys.argv[1], sys.argv[2])) else 'false'
    print(f'page_tests={result}')
    output = os.environ.get('GITHUB_OUTPUT')
    if output:
        with open(output, 'a', encoding='utf-8') as f:
            f.write(f'page_tests={result}\n')
