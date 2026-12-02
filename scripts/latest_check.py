"""Find the latest successful source check: the check step of a successful archive job, including runs whose deployment failed.

The date is the Helsinki day on which that step started, never the day the job finished (a job can end after midnight)."""
import json
import os
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

# The name of the step in .github/workflows/archive.yml that checks the source (freshness.yml uses it too).
CHECK_STEP = 'Check and archive source'


def api(path):
    return json.loads(subprocess.check_output(['gh', 'api', path], text=True))


def main():
    repo = os.environ['GITHUB_REPOSITORY']
    runs = api(f'repos/{repo}/actions/workflows/archive.yml/runs?branch=main&per_page=100')['workflow_runs']
    for run in runs:
        jobs = api(f"repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100")['jobs']
        for job in jobs:
            if job['name'] != 'archive' or job['conclusion'] != 'success':
                continue
            for step in job.get('steps') or []:
                if step.get('name') == CHECK_STEP and step.get('conclusion') == 'success' and step.get('started_at'):
                    checked = datetime.fromisoformat(step['started_at'].replace('Z', '+00:00'))
                    print(checked.astimezone(ZoneInfo('Europe/Helsinki')).date().isoformat())
                    return


if __name__ == '__main__':
    main()
