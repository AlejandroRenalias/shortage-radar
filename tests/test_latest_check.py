import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import latest_check


def test_stops_after_newest_successful_archive(monkeypatch, capsys):
    monkeypatch.setenv('GITHUB_REPOSITORY', 'owner/repo')
    calls = []
    def api(path):
        calls.append(path)
        if '/workflows/' in path:
            return {'workflow_runs': [{'id': 3}, {'id': 2}, {'id': 1}]}
        if '/3/' in path:
            return {'jobs': [{'name': 'archive', 'conclusion': 'failure', 'completed_at': None}]}
        if path.endswith('/2/jobs?per_page=100'):
            return {'jobs': [{'name': 'archive', 'conclusion': 'success', 'started_at': '2026-11-21T22:59:00Z', 'completed_at': '2026-11-21T23:00:00Z'}]}
        if path.endswith('/2/artifacts?per_page=100'):
            return {'artifacts': [{'name': 'rejected-shortages'}, {'name': 'source-checked-20261121T225930Z'}]}
        raise AssertionError('Older run should not be queried')
    monkeypatch.setattr(latest_check, 'api', api)
    latest_check.main([], now=datetime(2026, 11, 22, tzinfo=timezone.utc))
    assert capsys.readouterr().out.strip() == '2026-11-22'
    assert len(calls) == 4
