"""Run a command on another day: `python checks/clock.py DAY COMMAND...`. A test that passes only today fails here first.

DAY is one of the names below or a UTC time such as 2027-03-31T21:30. The named days are always ahead of today, so they do not go out of date.
Works for Python, Node and the programs that they start, on Linux with a C compiler. Not for browsers, which measure waits with the wall clock.
"""
import os
import subprocess
import sys
import tempfile
from calendar import isleap
from datetime import datetime, timedelta, timezone
from pathlib import Path


def moment(name, now):
    """The UTC time of a named day after `now`."""
    utc = lambda *parts: datetime(*parts, tzinfo=timezone.utc)
    years = range(now.year, now.year + 9)
    if name == 'later':  # past the end of anything that a test wrote down as "soon"
        return now + timedelta(days=45)
    if name == 'new-year':  # 00:30 on 1 January in Helsinki, when it is still the old year in UTC
        return next(day for day in (utc(y, 12, 31, 22, 30) for y in years) if day > now)
    if name == 'leap-day':  # 29 February, 23:30 in Helsinki
        return next(day for day in (utc(y, 2, 29, 21, 30) for y in years if isleap(y)) if day > now)
    return datetime.fromisoformat(name).replace(tzinfo=timezone.utc)


def environment(day, folder, now=None):
    """The environment variables that move the clock of a program to `day`. The library is compiled into `folder`."""
    now = now or datetime.now(timezone.utc)
    already = int(os.environ.get('CLOCK_SHIFT') or 0)  # this program can run on another day itself; the library counts from the real time
    library = Path(folder) / 'clock.so'
    if not library.exists():
        subprocess.run(['cc', '-shared', '-fPIC', '-O1', '-o', library, Path(__file__).with_name('clock.c'), '-ldl'], check=True)
    return {'LD_PRELOAD': str(library), 'CLOCK_SHIFT': str(already + round((moment(day, now) - now).total_seconds()))}


def main():
    if len(sys.argv) < 3 or sys.argv[1] in ('-h', '--help'):
        raise SystemExit(__doc__)
    day, *command = sys.argv[1:]
    with tempfile.TemporaryDirectory() as folder:
        env = os.environ | environment(day, folder)
        shown = subprocess.run([sys.executable, '-c', 'import datetime; print(datetime.datetime.now(datetime.timezone.utc))'], env=env, capture_output=True, text=True, check=True)
        print(f'The clock of this run: {shown.stdout.strip()[:16]} UTC', flush=True)
        return subprocess.run(command, env=env, check=False).returncode


if __name__ == '__main__':
    sys.exit(main())
