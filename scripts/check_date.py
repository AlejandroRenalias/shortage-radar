"""The Helsinki date of the last successful Fimea check, kept in the repository (data/source/last-check.json).

The archive job writes it (`python scripts/check_date.py` with CHECK_DAY) only when the check succeeded and the daily validation
passed, and commits it. When its push meets another stored date, `--resolve` keeps the later one. A build that gets no LAST_CHECKED from its caller (Cloudflare Pages) reads it. A file that is missing,
damaged or dated in the future gives no date: the site then says that the date of the last check is unknown.
"""
import json
import os
import re
import subprocess
import sys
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


def from_text(text, today=None):
    """The date in the text of the file as YYYY-MM-DD, or None when it is damaged or in the future."""
    try:
        value = json.loads(text)['last_checked']
    except (ValueError, KeyError, TypeError):
        return None
    day = parse(value)
    today = today or datetime.now(ZoneInfo('Europe/Helsinki')).date()
    return value if day and day <= today else None


def read(root=ROOT, today=None):
    """The stored date as YYYY-MM-DD, or None when it is not known."""
    try:
        text = (root / PATH).read_text(encoding='utf-8')
    except (OSError, ValueError):
        return None
    return from_text(text, today)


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


def resolve(root=ROOT):
    """Settle a rebase that stopped only because both sides changed the check date: store the later valid date and stage it.
    Return False, and change nothing, when any other file conflicts or neither side has a valid date."""
    def git(*args):
        return subprocess.run(['git', *args], cwd=root, capture_output=True, text=True)
    name = PATH.as_posix()
    if git('diff', '--name-only', '--diff-filter=U').stdout.splitlines() != [name]:
        return False
    # Stages 2 and 3 are the two sides of the conflict.
    days = [day for day in (from_text(git('show', f':{stage}:{name}').stdout) for stage in (2, 3)) if day]
    if not days:
        return False
    record(max(days), root)  # the file holds conflict markers now, so it reads as unknown and is written
    git('add', name).check_returncode()
    return True


if __name__ == '__main__':
    if sys.argv[1:] == ['--resolve']:
        if not resolve():
            raise SystemExit('::error::The push conflicts in more than the check date; nothing was pushed')
        print('Both sides changed the check date; the later date is kept')
        raise SystemExit
    day = os.environ['CHECK_DAY']
    print(f'Last successful check: {day}' if record(day) else f'The stored check date is already {day} or later')
