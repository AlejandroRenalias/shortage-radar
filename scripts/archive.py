"""Download, validate and capture changed Fimea data."""
import argparse
import base64
import hashlib
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from build import ROOT, read_snapshot

URL = 'https://data.pilvi.fimea.fi/avoin-data/Shortages.txt'
STAMP = '%Y%m%dT%H%M%SZ'


def save_rejected(content):
    path = os.environ.get('REJECTED_DOWNLOAD')
    if path:
        Path(path).write_bytes(content)


def download(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'shortage-radar/1.0'}), timeout=90) as response:
                try:
                    content = response.read()
                except http.client.IncompleteRead as error:
                    save_rejected(error.partial)
                    raise
                length = response.headers.get('Content-Length')
                if length is not None and len(content) != int(length):
                    save_rejected(content)
                    raise ValueError('Content-Length mismatch')
                digest = response.headers.get('Content-MD5')
                if digest and base64.b64encode(hashlib.md5(content).digest()).decode('ascii') != digest.strip():
                    save_rejected(content)
                    raise ValueError('Content-MD5 mismatch')
                return content, response.headers.get('Last-Modified')
        except Exception as error:
            # A missing file (404) and other client errors do not change on a second try.
            if attempt == 2 or (isinstance(error, urllib.error.HTTPError) and error.code < 500):
                raise
            time.sleep(2 ** attempt)


def main(day=None, allow_large_drop=False, now=None):
    """Download the shortage file and save it as the snapshot of `day` when the content changed. Returns `now`, the time of this successful
    check (read once, after the download). Its Helsinki date is the default `day`; see record_check for how the workflow keeps it.

    The job runs four times a day. A later run of the same day that finds changed content does not fail: the day's snapshot
    becomes the newer content (the list the site shows must be the latest), and the content it replaces is kept in
    data/snapshots/superseded/<day>T<HHMMSS>Z-<sha256 prefix>.txt, named by the UTC time of the run that found the change and a hash of the replaced bytes. The daily ledger
    keeps the rows of the first run, and the SHA-256 in them matches the superseded file.
    The source's Last-Modified goes to data/source/metadata.json whenever it differs from the stored one, also when the content is the same.
    A stored time is kept only while the bytes are the same; changed bytes without the header store null (unknown)."""
    content, modified = download(URL)
    now = now or datetime.now(ZoneInfo('UTC'))
    day = day or now.astimezone(ZoneInfo('Europe/Helsinki')).date().isoformat()
    folder = ROOT / 'data/snapshots'
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder / '.candidate'
    temporary.write_bytes(content)
    try:
        rows = read_snapshot(temporary)
        if len(rows) < 100:
            raise ValueError(f'Unexpectedly small shortage file: {len(rows)} rows')
        previous = sorted(folder.glob('????-??-??.txt'))
        if previous:
            previous_count = len(read_snapshot(previous[-1]))
            if not allow_large_drop and len(rows) * 100 < previous_count * 85:
                raise ValueError(f'Unexpected drop from {previous_count} to {len(rows)} rows; refusing snapshot')
        target = folder / f'{day}.txt'
        changed = not previous or previous[-1].read_bytes() != content
        if changed and target.exists():
            old = target.read_bytes()
            # The name has the time of the run and a hash of the replaced bytes, so two versions saved in the same second or minute never share a file.
            saved = folder / 'superseded' / f"{day}T{now.astimezone(ZoneInfo('UTC')):%H%M%S}Z-{hashlib.sha256(old).hexdigest()[:12]}.txt"
            saved.parent.mkdir(exist_ok=True)
            saved.write_bytes(old)
            print(f'Same-day refetch: the file changed since the earlier run of {day}; the earlier content is kept in {saved.relative_to(ROOT)}')
        if changed:
            temporary.replace(target)
        path = ROOT / 'data/source/metadata.json'
        stored = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        # A stored time describes the bytes it was read with. New bytes without a Last-Modified header have an unknown time (null), never the old file's time.
        known = modified or (None if changed else stored.get('shortages_last_modified'))
        if changed or known != stored.get('shortages_last_modified'):
            metadata = {'shortages_last_modified': known, 'snapshot_date': day if changed else stored.get('snapshot_date', day)}
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
    except Exception:
        save_rejected(content)
        raise
    finally:
        temporary.unlink(missing_ok=True)
    return now


def record_check(checked):
    """Hand the one time of a successful check to the workflow: `date` (its Helsinki day: the ledger day and the date the run publishes) and
    `checked_at` (the same instant in UTC). The workflow stores `checked_at` as the name of a run artifact, where scripts/latest_check.py reads it."""
    stamp = checked.astimezone(ZoneInfo('UTC')).strftime(STAMP)
    if os.environ.get('CHECKED_FILE'):
        Path(os.environ['CHECKED_FILE']).write_text(stamp + '\n', encoding='utf-8')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write(f"date={checked.astimezone(ZoneInfo('Europe/Helsinki')).date().isoformat()}\nchecked_at={stamp}\n")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--allow-large-drop', action='store_true')
    record_check(main(allow_large_drop=parser.parse_args().allow_large_drop))
