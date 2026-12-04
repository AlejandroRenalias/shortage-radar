"""Download the approved basic register and check it before it replaces the local copy.

The file to use is named in data/source/register-file.json. It never changes by itself: a person approves a new file by
changing that name (docs/internals.md, "Basic register"). The calendar is not used to pick it.

- The download is checked (scripts/register_check.py). When it cannot be downloaded or fails the check, the last good copy
  that is already on disk (the workflows restore it from the Actions cache) stays in use, with its own run date. With no
  good copy the run stops and no register is left on disk.
- With `--check-next` (the archive job) the run also looks for a file named for a later year, checks it and reports the
  result. That file is never used.

The register's run date and file name go to data/source/register-metadata.json for the site's stale banner and for source_age.py.
"""
import argparse
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

from archive import ROOT, download
from build import read_snapshot
from register_check import RegisterInvalid, check
from source_age import STALE_DAYS, iso_day

MIN_BYTES = 1_000_000
BASE = 'https://data.pilvi.fimea.fi/avoin-data/'
APPROVED = 'data/source/register-file.json'
NAME = re.compile(r'Perusrekisteri([0-9]{4})?\.xml')


class RegisterSourceError(ValueError):
    pass


def name_for(year):
    return f'Perusrekisteri{year}.xml'


def approved_file():
    name = json.loads((ROOT / APPROVED).read_text(encoding='utf-8'))['file']
    if not NAME.fullmatch(name):
        raise RegisterSourceError(f'{APPROVED} does not name a register file: {name!r}')
    return name


def exists(url):
    """True or False when Fimea answers 200 or 404; None when the answer is unclear (a network error or another status)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method='HEAD', headers={'User-Agent': 'shortage-radar/1.0'}), timeout=30):
            return True
    except urllib.error.HTTPError as error:
        return False if error.code == 404 else None
    except OSError:
        return None


def latest_shortage_vnrs():
    paths = sorted((ROOT / 'data/snapshots').glob('????-??-??.txt'))
    return [r['NordicArticleNumber'] for r in read_snapshot(paths[-1])] if paths else []


def fetch(name, today, in_use, shortages):
    """(bytes, Last-Modified, Facts) of a file at Fimea that passed the check."""
    data, modified = download(BASE + name)
    if len(data) < MIN_BYTES:
        raise RegisterInvalid(f'{name} is unexpectedly small ({len(data)} bytes)')
    return data, modified, check(data, today, in_use, shortages)


def kept_copy(target, metadata_path, today):
    """(Facts, metadata) of the good copy already on disk, or None."""
    try:
        metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
        facts = check(target, today)
        return facts, dict(metadata, register_date=facts.run_date, register_file=metadata['register_file'])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def check_next(name, today, in_use, shortages):
    """Look for a file named for a later year than the approved one. Returns 'none', 'ready' (it passed the checks and is up to date:
    a person may approve it), 'invalid' (do not approve it) or 'unknown' (Fimea gave no clear answer). The file is never used."""
    year = int(NAME.fullmatch(name)[1] or today.year - 1)
    answers = {name_for(y): exists(BASE + name_for(y)) for y in range(year + 1, max(year + 1, today.year + 1) + 1)}
    found = [n for n, answer in answers.items() if answer]
    if not found:
        return 'unknown' if None in answers.values() else 'none'
    following = found[-1]
    try:
        facts = fetch(following, today, in_use, shortages)[2]
        if (today - iso_day(facts.run_date)).days > STALE_DAYS:
            raise RegisterInvalid(f'its run date {facts.run_date} is more than {STALE_DAYS} days old')
    except RegisterInvalid as error:
        print(f'::warning::NEXT_REGISTER_INVALID: Fimea has {following}; do not approve it. {error}')
        return 'invalid'
    except Exception as error:  # a download that failed says nothing about the file
        print(f'::warning::Fimea has {following}, but it could not be checked: {type(error).__name__}: {error}')
        return 'unknown'
    compared = f'{len(in_use.vnrs & facts.known)} of {len(in_use.vnrs)} VNRs of the file in use' if in_use else 'no file in use to compare with'
    print(f'::warning::NEXT_REGISTER_READY: Fimea has {following} (run date {facts.run_date}, {len(facts.vnrs)} VNRs, {compared}). '
          f'{name} stays in use until a person writes the new name in {APPROVED}.')
    return 'ready'


def report(**outputs):
    for key, value in outputs.items():
        print(f'{key}={value}')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write(''.join(f'{key}={value}\n' for key, value in outputs.items()))


def main(today=None, look_for_next=False):
    today = today or datetime.now(ZoneInfo('Europe/Helsinki')).date()
    name = approved_file()
    target = ROOT / 'data/source/register.xml'
    metadata_path = ROOT / 'data/source/register-metadata.json'
    shortages = latest_shortage_vnrs()
    kept = kept_copy(target, metadata_path, today)
    in_use, error = kept[0] if kept else None, None
    try:
        data, modified, facts = fetch(name, today, in_use, shortages)
    except Exception as failure:
        error = failure
    if error is None:
        temporary = target.with_suffix('.xml.tmp')
        try:
            temporary.write_bytes(data)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        metadata_path.write_text(json.dumps({'register_last_modified': modified, 'register_date': facts.run_date, 'register_file': name}), encoding='utf-8')
        in_use, status = facts, 'ok'
        print(f'{name}: run date {facts.run_date}, file modified {modified}')
    elif kept:
        metadata_path.write_text(json.dumps(kept[1]), encoding='utf-8')
        status = 'fallback'
        print(f"::warning::REGISTER_FALLBACK: {name} cannot be used ({type(error).__name__}: {error}). The earlier copy of {kept[1]['register_file']} "
              f"with run date {in_use.run_date} stays in use.")
    else:
        # Nothing that failed the check may be left for the next steps to read.
        target.unlink(missing_ok=True)
        metadata_path.unlink(missing_ok=True)
        status = 'failed'
    report(register_status=status)
    if look_for_next:
        report(next_register=check_next(name, today, in_use, shortages))
    if status == 'failed':
        raise RegisterSourceError(f'UNUSABLE: {name} cannot be used and there is no earlier good copy: {type(error).__name__}: {error}') from error


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-next', action='store_true', help='also look for and check the register file of a later year')
    main(look_for_next=parser.parse_args().check_next)
