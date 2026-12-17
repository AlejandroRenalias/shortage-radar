"""Whether the published site carries the data that main holds: the one alert that sees a failed Cloudflare Pages build.

Cloudflare Pages builds https://shortage-radar.pages.dev/ (scripts/site_url.py) from the repository on every push to main, outside GitHub
Actions, so no workflow run fails when its build fails: the site keeps the old data and a visitor sees the old-data banner only after
STALE_DAYS. The archive job runs this first, on its checkout of main, before the run changes anything. It reads the site's source.json
and compares it with what a build of that checkout writes there: `snapshot_date`, the newest capture (build.snapshot_paths), and
`last_checked`, the stored check date (check_date.read; Cloudflare Pages reads that file).

`current`: neither date of the site is older than the checkout's. `behind`: one is, or the site has no check date while the checkout has
one. `down`: source.json cannot be fetched or read after ATTEMPTS tries, or has no readable snapshot_date. `unknown`: main changed less than
MIN_AGE_MINUTES ago, so Cloudflare Pages may still be building it; nothing is fetched. The workflow opens the `live-site` entry of the
pipeline issue on `behind` and `down`, closes it on `current` and leaves it as it is on `unknown` (scripts/pipeline_alert.py).
It only reads and always exits 0 when it could decide; the status is the result.
"""
import argparse
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import build
import check_date
from site_url import SITE_URL

ROOT = Path(__file__).resolve().parents[1]
MIN_AGE_MINUTES = 60
ATTEMPTS = 3
PAUSE = 10  # seconds between tries
TIMEOUT = 20  # seconds for one try


def expected(root=ROOT):
    """{'snapshot_date', 'last_checked'} that a build of the checkout at `root` writes into source.json; last_checked is None when not known."""
    days, _ = build.snapshot_paths(root)
    return {'snapshot_date': max(days) if days else None, 'last_checked': check_date.read(root)}


def judge(live, want):
    """(status, reasons) for the parsed source.json of the site against `want` (expected)."""
    if not isinstance(live, dict) or not check_date.parse(live.get('snapshot_date')):
        return 'down', ['source.json has no readable snapshot_date']
    reasons = []
    if want['snapshot_date'] and live['snapshot_date'] < want['snapshot_date']:
        reasons.append(f"snapshot_date {live['snapshot_date']} is older than {want['snapshot_date']} on main")
    if want['last_checked']:
        seen = live.get('last_checked')
        if not check_date.parse(seen):
            reasons.append(f"last_checked is unknown on the site and {want['last_checked']} on main")
        elif seen < want['last_checked']:
            reasons.append(f"last_checked {seen} is older than {want['last_checked']} on main")
    return ('behind' if reasons else 'current'), reasons


def fetch(url, attempts=None, timeout=None):
    """The parsed JSON at `url`; after `attempts` failed tries the last error is raised (OSError for the network and HTTP, ValueError for the content)."""
    attempts, timeout = attempts or ATTEMPTS, timeout or TIMEOUT
    request = urllib.request.Request(url, headers={'Cache-Control': 'no-cache', 'User-Agent': 'shortage-radar-live-check'})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode('utf-8'))
        except (OSError, ValueError) as error:
            last = error
            if attempt + 1 < attempts:
                time.sleep(PAUSE)
    raise last


def head_age_minutes(root=ROOT, now=None):
    """Whole minutes since the commit at HEAD of `root` was made, or None when git cannot tell."""
    try:
        made = int(subprocess.run(['git', '-C', str(root), 'log', '-1', '--format=%ct'], capture_output=True, text=True, check=True).stdout.strip())
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None
    return int(((now or time.time()) - made) // 60)


def check(url, root=ROOT):
    """(status, lines for the log)."""
    age = head_age_minutes(root)
    if age is not None and age < MIN_AGE_MINUTES:
        return 'unknown', [f'main changed {age} minutes ago, under {MIN_AGE_MINUTES}: Cloudflare Pages may still be building it, so {url} was not checked.']
    want = expected(root)
    try:
        live = fetch(url)
    except (OSError, ValueError) as error:
        return 'down', [f'{url} could not be read: {type(error).__name__}: {ascii(str(error))}']
    result, reasons = judge(live, want)
    if result == 'current':
        return result, [f"{url} carries the data of main: snapshot_date {live['snapshot_date']}, last_checked {live.get('last_checked')}."]
    return result, [f'{url}: {r}' for r in reasons]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--url', default=SITE_URL + 'source.json', help='source.json of the published site')
    args = parser.parse_args(argv)
    result, lines = check(args.url)
    for line in lines:
        print(f'::warning::{line}' if result in ('behind', 'down') else line)
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write(f'status={result}\n')
    print(f'status={result}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
