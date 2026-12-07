import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from docs_only import docs_only, is_docs_path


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


def test_only_docs_changed_is_docs_only():
    assert docs_only(['docs/internals.md', 'README.md'])


def test_one_other_file_makes_it_not_docs_only():
    assert not docs_only(['docs/internals.md', 'site/lib.js'])
    assert not docs_only(['README.md', '.github/workflows/test.yml'])


def test_no_changed_files_is_not_docs_only():
    assert not docs_only([])
    assert not docs_only(['', '  '])


def test_windows_separators_are_accepted():
    assert is_docs_path('docs\\internals.md')
