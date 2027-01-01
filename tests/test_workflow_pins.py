"""Every action of another repository is named by the commit it was checked at. A tag such as v7 can be moved to other code, and the daily job has the key that can push to main."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# GitHub reads both endings, and an action of this repository can use others.
FILES = sorted(p for folder in ('.github/workflows', '.github/actions') for p in (ROOT / folder).rglob('*') if p.suffix in ('.yml', '.yaml'))
NAMED = re.compile(r'(- )?uses: (\./\S+|[\w.-]+/[\w./-]+@[0-9a-f]{40}  # v\d[\w.]*)')


def unpinned(text):
    """The lines with a `uses` key, in any way that YAML can write it, that are not one plain line with a commit and its version, or a file of this repository."""
    lines = [line.strip() for line in text.splitlines() if not line.lstrip().startswith('#')]
    return [line for line in lines if re.search(r'''(^|[\s{,'"?-])uses['"]?\s*(:|$)''', line) and not NAMED.fullmatch(line)]


def test_every_action_is_named_by_its_commit_and_says_its_version():
    assert sum(path.read_text(encoding='utf-8').count('uses: ') for path in FILES) > 20
    assert [(path.name, line) for path in FILES for line in unpinned(path.read_text(encoding='utf-8'))] == []


@pytest.mark.parametrize('line', ['- uses: actions/checkout@v7', '  uses: actions/checkout@main', '- {uses: actions/checkout@v7}', '- {name: x, uses: actions/checkout@v7}', '- "uses": actions/checkout@v7',
                                  '- uses : actions/checkout@v7', "- uses: 'actions/checkout@v7'", '- uses:', '- uses: actions/checkout@' + 'a' * 40, '- uses: docker://alpine:3'])
def test_an_action_without_a_commit_is_found(line):
    assert unpinned(f'steps:\n  {line}\n') == [line.strip()]


def test_a_commit_with_its_version_and_a_file_of_this_repository_are_right():
    assert unpinned('- uses: actions/checkout@' + 'a' * 40 + '  # v7\n  uses: ./.github/workflows/pages.yml\n# - uses: actions/checkout@v7\n') == []
