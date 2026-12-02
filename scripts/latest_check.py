"""Read the time of the last successful source check, including runs whose deployment failed.

scripts/archive.py reads the clock once for a successful check; that instant picks the ledger day and is kept as the name of the run
artifact `source-checked-<UTC time>`. The Pages build (date) and freshness.yml (date and the 30-hour test) read that same value here.

A run without the artifact (made before it existed, or its upload failed) has an unknown check time and publishes no date. Its job still
bounds the time: the check was after the job started and before it ended. The 30-hour test uses only what those bounds make certain."""
import argparse
import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from archive import STAMP

ARTIFACT = re.compile(r'source-checked-([0-9]{8}T[0-9]{6}Z)')
LIMIT = timedelta(hours=30)


def api(path):
    return json.loads(subprocess.check_output(['gh', 'api', path], text=True))


def api_time(text):
    return datetime.fromisoformat(text.replace('Z', '+00:00')) if text else None


def last_check(now):
    """(time of the last successful check or None, 'success' | 'failure' | None). None as the second value: the age cannot be known,
    so the freshness alert is left as it is."""
    repo = os.environ['GITHUB_REPOSITORY']
    runs = api(f'repos/{repo}/actions/workflows/archive.yml/runs?branch=main&per_page=100')['workflow_runs']
    # A re-run keeps its place in the list but is updated later.
    for run in sorted(runs, key=lambda r: r.get('updated_at') or '', reverse=True):
        jobs = api(f"repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100")['jobs']
        job = next((j for j in jobs if j['name'] == 'archive' and j['conclusion'] == 'success'), None)
        if not job:
            continue
        artifacts = api(f"repos/{repo}/actions/runs/{run['id']}/artifacts?per_page=100")['artifacts']
        stamps = [m[1] for m in (ARTIFACT.fullmatch(a['name']) for a in artifacts) if m]
        if stamps:
            checked = datetime.strptime(max(stamps), STAMP).replace(tzinfo=timezone.utc)
            return checked, 'success' if now - checked <= LIMIT else 'failure'
        started, completed = api_time(job.get('started_at')), api_time(job.get('completed_at'))
        if completed and now - completed > LIMIT:
            return None, 'failure'
        if started and now - started <= LIMIT:
            return None, 'success'
        return None, None
    return None, 'failure'


def main(argv=None, now=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--freshness', action='store_true', help='write last_checked and result to GITHUB_OUTPUT')
    args = parser.parse_args(argv)
    checked, result = last_check(now or datetime.now(timezone.utc))
    day = checked.astimezone(ZoneInfo('Europe/Helsinki')).date().isoformat() if checked else ''
    if not args.freshness:
        if day:
            print(day)
        return
    lines = ([f'last_checked={day}'] if day else []) + ([f'result={result}'] if result else [])
    print('\n'.join(lines) or 'The time of the last successful source check is unknown')
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
        f.write(''.join(line + '\n' for line in lines))


if __name__ == '__main__':
    main()
