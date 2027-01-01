"""Every action of another repository is named by the commit it was checked at. A tag such as v7 can be moved to other code, and the daily job has the key that can push to main."""
import re
from pathlib import Path

WORKFLOWS = sorted((Path(__file__).resolve().parents[1] / '.github/workflows').glob('*.yml'))


def test_every_action_is_named_by_its_commit_and_says_its_version():
    used = [(path.name, line.strip()) for path in WORKFLOWS for line in path.read_text(encoding='utf-8').splitlines() if re.match(r'\s*(- )?uses:', line)]
    assert len(used) > 20
    assert [x for x in used if not re.search(r'uses: (\./\S+|[\w.-]+/[\w./-]+@[0-9a-f]{40}  # v\d[\w.]*)$', x[1])] == []
