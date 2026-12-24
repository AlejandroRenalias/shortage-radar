"""A saved copy of Fimea's shortage file (data/snapshots/<day>.txt), read and checked.

The download of the day needs this and nothing of the site: archive.py and fetch_register.py import no module that makes pages, so a fault there never stops the archive."""
import csv
import re
from datetime import date
from pathlib import Path

from periods import notice_key

ROOT = Path(__file__).resolve().parents[1]
HEADER = ['NordicArticleNumber', 'Valid', 'UnavailableFrom', 'EndingDate', 'DateOfTheNotification', 'Updated', 'Company']


def read_snapshot(path):
    if not path.read_bytes().endswith(b'\n'):
        raise ValueError(f'{path}: missing final newline')
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f, delimiter=';', strict=True)
        if reader.fieldnames != HEADER:
            raise ValueError(f'{path}: unexpected header')
        rows = list(reader)
    if not rows:
        raise ValueError(f'{path}: no rows')
    seen = set()
    for row in rows:
        if None in row or any(row[k] is None for k in HEADER) or not re.fullmatch(r'[0-9]{6}', row['NordicArticleNumber']):
            raise ValueError(f'{path}: malformed row {row}')
        if any(not row[k].strip() for k in HEADER):
            raise ValueError(f'{path}: empty required field')
        # Fimea reports ongoing notices as K and notices that have not started as E.
        if row['Valid'] not in ('K', 'E'):
            raise ValueError(f"{path}: unsupported shortage status {row['Valid']!r} for VNR {row['NordicArticleNumber']}")
        key = notice_key(row)
        if key in seen:
            raise ValueError(f'{path}: duplicate event identity {key}')
        seen.add(key)
        for k in ('UnavailableFrom', 'EndingDate', 'DateOfTheNotification', 'Updated'):
            if row[k]:
                date.fromisoformat(row[k])
    return rows
