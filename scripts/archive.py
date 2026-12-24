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
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from snapshots import ROOT, read_snapshot

URL = 'https://data.pilvi.fimea.fi/avoin-data/Shortages.txt'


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


# How long after the previous snapshot a passed end date still explains a missing row. Two weeks cover a holiday without a new snapshot.
END_DATE_DAYS = 14


def past_end(row, day):
    """Whether the estimated end date of the row was before `day`. Fimea takes such a notice off its list by itself, so its absence is no sign of
    a damaged file: no capture up to 21 Dec 2026 lists one. Many estimates share a date (113 of 769 rows on that day ended on 31 Dec)."""
    return row['EndingDate'] < day


def main(day=None, allow_large_drop=False, now=None):
    """Download the shortage file and save it as the snapshot of `day` when the content changed.

    The job runs four times a day. A later run of the same day that finds changed content does not fail: the day's snapshot
    becomes the newer content (the list the site shows must be the latest), and the content it replaces is kept in
    data/snapshots/superseded/<day>T<HHMMSS>Z-<sha256 prefix>.txt, named by the UTC time of the run that found the change and a hash of the replaced bytes. The daily ledger
    keeps the rows of the first run, and the SHA-256 in them matches the superseded file.
    The source's Last-Modified goes to data/source/metadata.json whenever it differs from the stored one, also when the content is the same.
    A stored time is kept only while the bytes are the same; changed bytes without the header store null (unknown).

    A file with fewer than 85% of the rows of the previous snapshot is refused. Rows whose estimated end date has passed are left out of both counts
    (`past_end`), so they neither make a good file look short nor fill up a cut one. The dates that count end END_DATE_DAYS after the previous
    snapshot: while files are refused, that snapshot stays the last one, and its rows must not run out until a cut file fits."""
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
            earlier = read_snapshot(previous[-1])
            limit = min(day, (date.fromisoformat(previous[-1].stem) + timedelta(days=END_DATE_DAYS)).isoformat())
            expected, found = (sum(not past_end(row, limit) for row in x) for x in (earlier, rows))
            if not allow_large_drop and found * 100 < expected * 85:
                raise ValueError(f'Unexpected drop from {len(earlier)} to {len(rows)} rows (from {expected} to {found} without those that had an end date before {limit}); refusing snapshot')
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


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--allow-large-drop', action='store_true')
    main(allow_large_drop=parser.parse_args().allow_large_drop)
