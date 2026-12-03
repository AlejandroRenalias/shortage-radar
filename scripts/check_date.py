"""The Helsinki date of the last successful Fimea check, kept in the repository (data/source/last-check.json).

The archive job writes it (`python scripts/check_date.py` with CHECK_DAY) only when the check succeeded and the daily validation
passed, and commits it. A build that gets no LAST_CHECKED from its caller (Cloudflare Pages) reads it. A file that is missing,
damaged or dated in the future gives no date: the site then says that the date of the last check is unknown.
"""
import json
import os
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
PATH = Path('data/source/last-check.json')


def parse(value):
    """The date of a YYYY-MM-DD text, or None."""
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def read(root=ROOT, today=None):
    """The stored date as YYYY-MM-DD, or None when it is not known."""
    try:
        value = json.loads((root / PATH).read_text(encoding='utf-8'))['last_checked']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    day = parse(value)
    today = today or datetime.now(ZoneInfo('Europe/Helsinki')).date()
    return value if day and day <= today else None


def record(day, root=ROOT):
    """Store `day`; the stored date never moves back. Return True when the file was written."""
    if not parse(day):
        raise ValueError(f'Not a check date: {day!r}')
    stored = read(root)
    if stored and stored >= day:
        return False
    path = root / PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    try:
        temporary.write_text(json.dumps({'last_checked': day}) + '\n', encoding='utf-8', newline='\n')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return True


if __name__ == '__main__':
    day = os.environ['CHECK_DAY']
    print(f'Last successful check: {day}' if record(day) else f'The stored check date is already {day} or later')
