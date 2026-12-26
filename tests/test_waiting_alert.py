import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import waiting_alert

ROWS = [['bipolar', 'N05AX12', 'Newprazol 5 mg'], ['psychosis', 'N05AX12', 'Newprazol 5 mg'], ['fever', 'M01AE01', 'Ibunew 400 mg']]
WAITING = {'count': 3, 'rows': ROWS}


@pytest.fixture
def run(monkeypatch):
    """Run the script with some waiting products and the open issues, and return what it wrote to GitHub."""
    def call(waiting, *issues):
        written = []

        def fake(*args, data=None):
            if '--method' not in args:
                return list(issues)
            written.append((args[args.index('--method') + 1], args[args.index('--method') + 2], data))
        monkeypatch.setattr(waiting_alert, 'gh', fake)
        monkeypatch.setattr(waiting_alert.subprocess, 'run', lambda *a, **k: None)
        monkeypatch.setenv('GITHUB_REPOSITORY', 'o/r')
        monkeypatch.setenv('WAITING', json.dumps(waiting))
        waiting_alert.main()
        return written
    return call


def issue(waiting, **more):
    return dict({'number': 7, 'title': waiting_alert.TITLE, 'body': waiting_alert.body_of(waiting)}, **more)


def test_an_issue_is_opened_with_a_row_for_each_product(run):
    [(method, address, data)] = run(WAITING)
    assert (method, address, data['labels']) == ('POST', 'repos/o/r/issues', ['word-groups'])
    assert '| `Ibunew 400 mg` | M01AE01 | fever |\n| `Newprazol 5 mg` | N05AX12 | bipolar, psychosis |\n' in data['body']


def test_nothing_is_written_when_nothing_waits_or_nothing_changed(run):
    empty = {'count': 0, 'rows': []}
    assert run(empty) == [] and run(WAITING, issue(WAITING)) == []
    assert run(WAITING, issue(WAITING, body=waiting_alert.body_of(WAITING).replace('\n', '\r\n'))) == []


def test_a_new_product_is_also_named_in_a_comment(run):
    before = {'count': 1, 'rows': ROWS[2:]}
    changed, comment = run(WAITING, issue(before))
    assert changed[:2] == ('PATCH', 'repos/o/r/issues/7') and changed[2] == {'body': waiting_alert.body_of(WAITING)}
    assert comment == ('POST', 'repos/o/r/issues/7/comments', {'body': 'New on the list: `Newprazol 5 mg`'})
    # A product that is checked only leaves the list.
    assert [x[0] for x in run(before, issue(WAITING))] == ['PATCH']


def test_the_issue_closes_when_none_waits(run):
    assert run({'count': 0, 'rows': []}, issue(WAITING)) == [('PATCH', 'repos/o/r/issues/7', {'state': 'closed'})]


def test_another_issue_and_a_pull_request_are_left_alone(run):
    assert [x[:2] for x in run(WAITING, issue(WAITING, title='Other'), issue(WAITING, pull_request={}))] == [('POST', 'repos/o/r/issues')]


def test_a_long_list_says_how_many_are_not_shown_and_a_name_cannot_break_the_text():
    body = waiting_alert.body_of({'count': 5, 'rows': [['fever', 'M01AE01', 'A | `b` @someone --> 5 mg']]})
    assert "| `A / 'b' @someone --> 5 mg` | M01AE01 | fever |" in body and 'And 4 more' in body
    assert body.count('-->') == 2 and body.endswith(' -->')


def test_the_daily_run_passes_the_list_on():
    text = (ROOT / '.github/workflows/pages.yml').read_text(encoding='utf-8')
    assert 'python scripts/word_groups.py --json' in text and 'WAITING: ${{ needs.build.outputs.waiting }}' in text and 'run: python scripts/waiting_alert.py' in text
