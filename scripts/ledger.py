"""Daily ledger: what the archive saw each day, one row per package in the shortage file, appended and never rewritten.

`data/ledger/YYYY-MM.jsonl` holds one JSON object per line. Each row has the check `date`, the package `vnr`, its substitution
`group` (empty when none), its `impact` level, the number of `alternatives` (other packages in the group on the market and not
short; null when there is no group), the `register_date` of the basic register used, and the SHA-256 of the two source files
(`shortages_sha256`, `register_sha256`) so a row can be tied to the files it came from.

Rows also hold the pack-size fields of scripts/pack_size.py (`alternative_pack_size`, `same_size_alternatives`, `other_size_alternatives`,
`same_size_holders`) and the Kanta release they were read from (`kanta_version`, `kanta_sha256`; null when Kanta was not used). Rows written
before these columns do not have them: read a missing column as not recorded, not as `unknown`.

A VNR with several notices in the file gets one row: the notice with the latest notification date (then the latest start date, then the company).
The job can run several times a day. The first run of a day that can write its rows does; later runs on that day add nothing, so a day is
never listed twice. A VNR that the register does not have is written with `impact` `unknown`, `group` null and `alternatives` null. The month file is never written in place: the earlier rows and the whole new day go to a temporary file, which is
flushed to disk, checked and renamed over the month file. A day is never changed afterwards, so rows written before `critical` was renamed `no_alternative`
keep the old name in `impact`; the two names are one level. The ledger describes only what the files said on the day; a gap in the
dates means the job did not record those days.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from build import ROOT, group_key, load_snapshots, register
from pack_size import FIELDS as PACK_SIZE_FIELDS, assess as assess_pack_sizes
from record_triage import register_date
from triage import UNKNOWN, canonical_impact, level

LEDGER = ROOT / 'data/ledger'
MONTH_FILE = re.compile(r'\d{4}-\d{2}\.jsonl')
TEMP_PREFIX = '.tmp-'
ROW_KEYS = {'date', 'vnr', 'group', 'impact', 'alternatives', 'register_date', 'shortages_sha256', 'register_sha256'}


def run_day():
    """The ledger day the workflow run chose (`LEDGER_DAY`), or None when the variable is not set (a run by hand). A set but empty or
    malformed value raises ValueError: it must never fall back to another day."""
    value = os.environ.get('LEDGER_DAY')
    if value is None:
        return None
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        raise ValueError(f'LEDGER_DAY is not a date: {value!r}')
    return date.fromisoformat(value).isoformat()


def check_month(path, month=None):
    """Raises ValueError when `path` is not a complete ledger month: UTF-8, ends with a newline, and every line is a ledger row dated in `month`
    (default: the file's name). The archive job runs this before it stages a month file."""
    month = month or path.stem
    try:
        text = path.read_bytes().decode('utf-8')
    except UnicodeDecodeError as error:
        raise ValueError(f'not UTF-8: {error}') from None
    if not text or not text.endswith('\n'):
        raise ValueError('the last line is not complete')
    for number, line in enumerate(text.split('\n')[:-1], 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            ok = ROW_KEYS <= set(row) and row['date'][:7] == month
        except (ValueError, KeyError, TypeError):
            ok = False
        if not ok:
            raise ValueError(f'line {number} is not a ledger row of {month}')


def committed(path):
    """The bytes of the file in the last commit; b'' when the commit does not have it. Any other failure of git is an error: it must not read as a new file."""
    def git(*args):
        return subprocess.run(['git', *args], cwd=path.resolve().parent, check=True, capture_output=True).stdout
    return git('show', f'HEAD:./{path.name}') if git('ls-tree', 'HEAD', '--', path.name) else b''


def check_added(path, before, day=None):
    """Raises ValueError unless the month file is `before` (its committed bytes), unchanged, or followed by the rows of one later day, `day` when it is given."""
    content = path.read_bytes()
    if not content.startswith(before):
        raise ValueError('the rows that were committed before are changed or missing')
    days = [{json.loads(line)['date'] for line in part.decode('utf-8').splitlines() if line.strip()} for part in (before, content[len(before):])]
    if len(days[1]) > 1 or day and days[1] - {day}:
        raise ValueError(f'rows are added for {", ".join(sorted(days[1]))}, not only for {day or "one day"}')
    if days[0] and days[1] and min(days[1]) <= max(days[0]):
        raise ValueError(f'rows are added for {min(days[1])}, but the file already has rows up to {max(days[0])}')


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def has_day(path, day):
    """Whether the month file already has rows for `day`."""
    if not path.exists():
        return False
    lines = path.read_text(encoding='utf-8').splitlines()
    return any(json.loads(line)['date'] == day for line in lines)


def read_rows(folder=LEDGER, canonical=True):
    """Every ledger row of the month files `YYYY-MM.jsonl`, oldest first (other files in the folder, such as the counts files, are not read).
    With `canonical` (the default) `impact` is passed through triage.canonical_impact, so rows written before the rename of `critical`
    read as `no_alternative`; every history query uses this default. Validation reads the written value (`canonical=False`)."""
    out = []
    for path in sorted(folder.glob('????-??.jsonl')):
        if not MONTH_FILE.fullmatch(path.name):
            continue
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                row = json.loads(line)
                out.append(dict(row, impact=canonical_impact(row['impact'])) if canonical else row)
    return out


def snapshot_candidates(day, folder):
    """The files a ledger row of `day` can come from, most likely first: the latest capture dated on or before `day` (own files before imported ones,
    as build.load_snapshots), the files a same-day refetch replaced (data/snapshots/superseded/<day>T<time>Z-<hash>.txt), and the latest capture dated
    before `day`. The last one is what the first run of the day used when the file had not changed since an earlier day and a later run of the day
    saved the day's own capture (archive.py moves nothing to superseded then)."""
    own = {p.stem: p for p in folder.glob('????-??-??.txt')}
    earlier = {p.stem: p for p in (folder / 'imported').glob('????-??-??.txt') if p.stem not in own}
    paths = {**earlier, **own}
    found = []
    on_or_before = [d for d in paths if d <= day]
    if on_or_before:
        found.append(paths[max(on_or_before)])
    found += sorted((folder / 'superseded').glob(f'{day}T*.txt'))
    before = [d for d in paths if d < day]
    if before and paths[max(before)] not in found:
        found.append(paths[max(before)])
    return found


def rows_for(day, rows, register_path, shortage_path):
    vnrs = {r['NordicArticleNumber'] for r in rows}
    members, packs = {}, {}
    products = register(register_path, vnrs, vnrs, members=members, day=day, packs=packs)
    pack_sizes, release = assess_pack_sizes(day, vnrs, products, members, group_key, packs, ROOT / 'data/kanta')
    if not release.ok:
        print(f'::warning::Kanta not used, alternative_pack_size is unknown: {ascii(release.reason)}', file=sys.stderr)
    kanta_source = {'kanta_version': release.version if release.ok else None, 'kanta_sha256': release.sha256}
    hashes = {'shortages_sha256': sha256(shortage_path), 'register_sha256': sha256(register_path)}
    # One row for each VNR: when a VNR has several notices, the one with the latest notification date wins, then the latest
    # start date, then the company name, so the same file always gives the same row.
    chosen = {}
    for r in rows:
        key = (r['DateOfTheNotification'], r['UnavailableFrom'], r['Company'])
        if r['NordicArticleNumber'] not in chosen or key > chosen[r['NordicArticleNumber']][0]:
            chosen[r['NordicArticleNumber']] = (key, r)
    out = []
    for _, r in chosen.values():
        product = dict({'other_packages_count': 0}, **products.get(r['NordicArticleNumber'], {}), **r)
        known = r['NordicArticleNumber'] in products
        # Null is an unknown group. An empty string means the register gives no group.
        group = product.get('substitution_group', '') if known else None
        out.append(dict({'date': day, 'vnr': r['NordicArticleNumber'], 'group': group, 'impact': level(product) if known else UNKNOWN,
                         'alternatives': product['other_packages_count'] if group else None, 'register_date': register_date(register_path)}, **hashes, **{k: pack_sizes[r['NordicArticleNumber']][k] for k in PACK_SIZE_FIELDS}, **kanta_source))
    return sorted(out, key=lambda x: x['vnr'])


def record(day=None, folder=LEDGER, register_path=ROOT / 'data/source/register.xml'):
    """Append the rows of `day` (default: today in Helsinki, as the archive dates its snapshots) from the latest snapshot.
    Returns the number of rows written; 0 when the day is already in the ledger."""
    day = day or datetime.now(ZoneInfo('Europe/Helsinki')).date().isoformat()
    path = folder / f'{day[:7]}.jsonl'
    if has_day(path, day):
        return 0
    snapshots, imported = load_snapshots()
    latest, rows = snapshots[-1]
    shortage_path = ROOT / 'data/snapshots' / ('imported' if latest in imported else '') / f'{latest}.txt'
    new = rows_for(day, rows, register_path, shortage_path)
    folder.mkdir(parents=True, exist_ok=True)
    replace_month(path, ''.join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n' for r in new).encode('utf-8'))
    return len(new)


def replace_month(path, added):
    """Replace the month file with its earlier bytes, unchanged, followed by `added`. The whole file is written to a temporary file in the same
    folder, flushed to disk, checked and renamed, so the month file is either the old one or the complete new one."""
    for leftover in path.parent.glob(TEMP_PREFIX + '*'):
        leftover.unlink()
    before = b''
    if path.exists():
        check_month(path)  # never build on a damaged file
        before = path.read_bytes()
    temporary = path.parent / f'{TEMP_PREFIX}{path.stem}'
    try:
        with temporary.open('wb') as f:
            f.write(before + added)
            f.flush()
            os.fsync(f.fileno())
        check_month(temporary, path.stem)
        if temporary.read_bytes() != before + added:
            raise ValueError(f'{temporary.name} does not hold the bytes that were written')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', nargs='+', metavar='FILE', help='exit 1 when a ledger month file is not complete, or is not the committed file with at most the rows of one later day (LEDGER_DAY) added')
    args = parser.parse_args(argv)
    if args.check:
        bad = 0
        for name in args.check:
            try:
                check_month(Path(name))
                check_added(Path(name), committed(Path(name)), run_day())
            except (ValueError, subprocess.CalledProcessError) as error:
                print(f'::error::{name} is not a complete ledger month that only grew: {error}')
                bad = 1
        return bad
    print(record(run_day()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
