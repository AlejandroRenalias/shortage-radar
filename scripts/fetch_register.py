"""Download the approved basic register and check it before it replaces the local copy.

The file to use is named in data/source/register-file.json. It never changes by itself: a person approves a new file by
changing that name (docs/internals.md, "Basic register"). The calendar is not used to pick it.

- The repository keeps one checked copy: data/register/baseline.xml.xz with its facts in data/register/baseline.json.
  Every build gets it with the checkout, so all publishers use the same copy.
- Every download gets the full check (scripts/register_check.py), which includes the overlap with that copy. When the file
  cannot be downloaded or fails, the copy is used, with its own run date. With no usable copy nothing is accepted: the
  run stops and no register is left on disk.
- The copy is used only when every VNR of the latest shortage snapshot is in it (register_check.require_join). Otherwise the
  run stops the same way: the archive job still saves the snapshot and records nothing derived from a register, and a site
  build stops, so the last published site stays.
- With `--check-next` (the archive job) the run also looks for a file named for a later year, checks it the same way and
  reports the result. That file is never used.
- With `--update-baseline` (the archive job) a checked download replaces the committed copy when `refresh_due` says so.

The register's run date and file name go to data/source/register-metadata.json for the site's stale banner and for source_age.py.
"""
import argparse
import hashlib
import json
import lzma
import os
import re
import shutil
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

from archive import ROOT, download
from register_check import RegisterInvalid, RegisterJoinError, check, require_join
from snapshots import read_snapshot
from source_age import STALE_DAYS, iso_day

MIN_BYTES = 1_000_000
BASE = 'https://data.pilvi.fimea.fi/avoin-data/'
APPROVED = 'data/source/register-file.json'
NAME = re.compile(r'Perusrekisteri([0-9]{4})?\.xml')
BASELINE = 'data/register/baseline.xml.xz'
BASELINE_FACTS = 'data/register/baseline.json'
# The committed copy is replaced when its run date is this many days older: each version adds about 4 MB to the repository.
REFRESH_DAYS = 7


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


def load_baseline(today):
    """(Facts, info) of the committed copy. Raises when it is missing, is not the bytes baseline.json describes, or fails the structure check."""
    info = json.loads((ROOT / BASELINE_FACTS).read_text(encoding='utf-8'))
    digest = hashlib.sha256()
    with lzma.open(ROOT / BASELINE) as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            digest.update(block)
    if digest.hexdigest() != info['sha256']:
        raise RegisterSourceError(f'{BASELINE} is not the file that {BASELINE_FACTS} describes')
    with lzma.open(ROOT / BASELINE) as f:
        facts = check(f, today)
    if (len(facts.vnrs), facts.run_date) != (info['vnr_count'], info['register_date']) or not info['register_file']:
        raise RegisterSourceError(f'{BASELINE_FACTS} does not match its register')
    return facts, info


def save_baseline(data, info):
    """Replace the committed copy and its facts, each through a temporary file. A run cut between the two leaves a pair that
    load_baseline refuses; the archive job checks the pair (`--check-baseline`) before it commits it."""
    for path, content in ((ROOT / BASELINE, lzma.compress(data, preset=3)), (ROOT / BASELINE_FACTS, (json.dumps(info, indent=2) + '\n').encode('utf-8'))):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.parent / f'.tmp-{path.name}'
        try:
            temporary.write_bytes(content)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def refresh_due(info, name, facts, today):
    """Whether a checked download replaces the committed copy: after an approved change of file; when it is REFRESH_DAYS newer;
    or when Fimea has stopped updating the file, so that its last version is the one kept. Never with an older run date of the same file."""
    if info['register_file'] != name:
        return True
    new, old = iso_day(facts.run_date), iso_day(info['register_date'])
    return new > old and ((new - old).days >= REFRESH_DAYS or (today - new).days > STALE_DAYS)


def check_next(name, today, baseline, shortages):
    """Look for a file named for a later year than the approved one. Returns 'none', 'ready' (it passed the checks and is up to date:
    a person may approve it), 'invalid' (do not approve it) or 'unknown' (Fimea gave no clear answer). The file is never used."""
    year = int(NAME.fullmatch(name)[1] or today.year - 1)
    answers = {name_for(y): exists(BASE + name_for(y)) for y in range(year + 1, max(year + 1, today.year + 1) + 1)}
    found = [n for n, answer in answers.items() if answer]
    if not found:
        return 'unknown' if None in answers.values() else 'none'
    following = found[-1]
    try:
        facts = fetch(following, today, baseline, shortages)[2]
        if (today - iso_day(facts.run_date)).days > STALE_DAYS:
            raise RegisterInvalid(f'its run date {facts.run_date} is more than {STALE_DAYS} days old')
    except RegisterInvalid as error:
        print(f'::warning::NEXT_REGISTER_INVALID: Fimea has {following}; do not approve it. {error}')
        return 'invalid'
    except Exception as error:  # a download that failed says nothing about the file
        print(f'::warning::Fimea has {following}, but it could not be checked: {type(error).__name__}: {error}')
        return 'unknown'
    compared = f'{len(baseline.vnrs & facts.known)} of {len(baseline.vnrs)} VNRs of the committed copy'
    print(f'::warning::NEXT_REGISTER_READY: Fimea has {following} (run date {facts.run_date}, {len(facts.vnrs)} VNRs, {compared}). '
          f'{name} stays in use until a person writes the new name in {APPROVED}.')
    return 'ready'


def report(**outputs):
    for key, value in outputs.items():
        print(f'{key}={value}')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write(''.join(f'{key}={value}\n' for key, value in outputs.items()))


def main(today=None, look_for_next=False, update_baseline=False):
    today = today or datetime.now(ZoneInfo('Europe/Helsinki')).date()
    name = approved_file()
    target = ROOT / 'data/source/register.xml'
    metadata_path = ROOT / 'data/source/register-metadata.json'
    shortages = latest_shortage_vnrs()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.xml.tmp')
    baseline = info = error = None
    try:
        try:
            baseline, info = load_baseline(today)
        except Exception as failure:  # without the baseline the full check cannot be made, so no file is accepted
            raise RegisterSourceError(f'the committed copy cannot be used ({type(failure).__name__}: {failure})') from failure
        data, modified, facts = fetch(name, today, baseline, shortages)
        temporary.write_bytes(data)
        temporary.replace(target)
        metadata = {'register_last_modified': modified, 'register_date': facts.run_date, 'register_file': name}
        status = 'ok'
        print(f'{name}: run date {facts.run_date}, file modified {modified}')
    except Exception as failure:
        error = failure
        usable = bool(baseline)
        if usable:
            try:
                require_join(shortages, baseline.known)
            except RegisterJoinError as refused:
                usable = False
                error = RegisterSourceError(f'{type(failure).__name__}: {failure}; the committed copy cannot be used for this shortage list: {refused}')
        if usable:
            with lzma.open(ROOT / BASELINE) as source, temporary.open('wb') as copy:
                shutil.copyfileobj(source, copy)
            temporary.replace(target)
            metadata = {k: info[k] for k in ('register_last_modified', 'register_date', 'register_file')}
            status = 'fallback'
            print(f"::warning::REGISTER_FALLBACK: {name} cannot be used ({type(error).__name__}: {error}). The committed copy of {info['register_file']} "
                  f"with run date {info['register_date']} is used.")
        else:
            # Nothing that failed the check may be left for the next steps to read.
            target.unlink(missing_ok=True)
            metadata = None
            status = 'failed'
    finally:
        temporary.unlink(missing_ok=True)
    if metadata:
        metadata_path.write_text(json.dumps(metadata), encoding='utf-8')
    else:
        metadata_path.unlink(missing_ok=True)
    if status == 'ok' and update_baseline and refresh_due(info, name, facts, today):
        save_baseline(data, dict(metadata, sha256=hashlib.sha256(data).hexdigest(), vnr_count=len(facts.vnrs)))
        print(f'The committed copy is now {name} with run date {facts.run_date}.')
    report(register_status=status)
    if look_for_next:
        # The same baseline as for the approved file, so that "ready" means every publisher will accept it.
        report(next_register=check_next(name, today, baseline, shortages) if baseline else 'unknown')
    if status == 'failed':
        raise RegisterSourceError(f'UNUSABLE: {name} cannot be used and there is no usable committed copy: {error}') from error


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-next', action='store_true', help='also look for and check the register file of a later year')
    parser.add_argument('--update-baseline', action='store_true', help='keep a checked download as the committed copy when it is due')
    parser.add_argument('--check-baseline', action='store_true', help='only check that the committed copy can be used')
    args = parser.parse_args()
    if args.check_baseline:
        load_baseline(datetime.now(ZoneInfo('Europe/Helsinki')).date())
    else:
        main(look_for_next=args.check_next, update_baseline=args.update_baseline)
