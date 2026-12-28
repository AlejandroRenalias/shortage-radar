"""Daily validation of the ledger, run by the archive job right after the ledger step and before anything is published.

Ten checks read the day's ledger rows (and the month file, the register and the snapshot they came from). A check is FAIL, WARN or
PASS; SKIP means it could not be judged (see check 1 and 5). A failed check never deletes or changes data: this script only reads,
prints one line for each check (`::error::` for FAIL, `::warning::` for WARN) and exits 1 when a check failed. The archive job then opens or
updates the `data-validation` entry of the data-pipeline issue (scripts/pipeline_alert.py) and closes it when the checks pass again.
A WARN is written to the run log and does not open the issue.

1. Every ledger VNR joins to the register (VNR or old VNR). Every VNR that does not, and every  FAIL
   row recorded as `unknown`, is named.
2. `alternatives` is the same for all packages of a group; null exactly when the group is empty or `impact` is unknown. FAIL
3. No duplicate (date, vnr) in the month file.                                               FAIL
4. The row count is within 10% of the previous recorded day.                                 WARN
5. `alternatives` never exceeds the number of other packages of the group in the register.   FAIL
6. `register_date` of the day's rows equals the ledger `date`, or is at most STALE_DAYS old. WARN when older.
7. The ledger VNR set equals the snapshot's VNR set and `shortages_sha256` is the snapshot's hash. FAIL
8. `impact` is one of the allowed values (`critical` only in rows of days up to LAST_CRITICAL_DAY). FAIL
9. The day's counts file (scripts/counts.py) exists, its group `alternatives` equal the ledger's for every group, and its licence holder fields
   (`holders_on_market`, `holders_not_in_shortage`, when the file has them) are consistent with the group's packages. FAIL
10. The pack-size fields (scripts/pack_size.py): every human package has one of the four values and a veterinary one has none; the    FAIL
    counts fit the value, the impact level and `alternatives`; `other_size_only` only when every alternative has a code; without a
    Kanta release every value is `unknown`. SKIP for a day whose rows were all written before the fields existed. A Kanta release that
    cannot be used is not a failure here: it gives `unknown`, and scripts/pack_size.py reports it.

The register changes about once a day. A later run of the same day may have downloaded a newer register than the one the ledger rows
were made with (their `register_sha256`); checks 1 and 5 compare with the register, so they are SKIP then (`--force-register` runs them anyway).
"""
import argparse
import json
import os
import sys
from collections import Counter, namedtuple
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import counts as daily_counts
from build import ROOT, group_key, read_snapshot, register
from ledger import LEDGER, read_rows, run_day, sha256, snapshot_candidates
from pack_size import FIELDS, NONE, OTHER_SIZE_ONLY, SAME_SIZE, VALUES
from source_age import STALE_DAYS, iso_day
from triage import LEVELS, UNKNOWN

ROW_CHANGE_LIMIT = 0.10
# The last day whose ledger rows carry the old level name `critical` (the rename to `no_alternative` first shows on 25 Nov 2026).
LAST_CRITICAL_DAY = '2026-11-24'
ALLOWED_IMPACT = {*LEVELS, UNKNOWN}
EXAMPLES = 5

Result = namedtuple('Result', 'number name status message')


def examples(items):
    items = sorted(items, key=str)
    return ', '.join(map(str, items[:EXAMPLES])) + (f' and {len(items) - EXAMPLES} more' if len(items) > EXAMPLES else '')


def verdict(number, name, bad, fail_status, ok='ok', problem=''):
    """PASS when `bad` is empty; else `fail_status` ('FAIL' or 'WARN') with the first examples."""
    if not bad:
        return Result(number, name, 'PASS', ok)
    return Result(number, name, fail_status, f'{problem} {len(bad)}: {examples(bad)}'.strip())


def unresolved(r):
    """Whether the row was recorded without a register match or a substitution group. With a group, `unknown` says that the only other packages found
    have register records that disagree (build.register): the row itself did join."""
    return r['impact'] == UNKNOWN and not r['group']


def check_join(rows, joined):
    """1. Every ledger VNR is a VNR or old VNR of a register package. `joined` is the set of the VNRs that did. This is the coverage alert, so it
    names every VNR, not only the first examples; an `unresolved` row is one of them whatever the register on disk says now."""
    missing = sorted(({r['vnr'] for r in rows} - set(joined)) | {r['vnr'] for r in rows if unresolved(r)})
    if missing:
        return Result(1, 'ledger VNRs join to the register', 'FAIL', f'register match or substitution group unresolved: {len(missing)}: {", ".join(missing)}')
    return Result(1, 'ledger VNRs join to the register', 'PASS', f'{len(rows)} rows join')


def check_alternatives_per_group(rows):
    """2. All packages of a group have the same `alternatives`, and `alternatives` is null exactly when `group` is empty or `impact` is unknown."""
    by_group, bad = {}, []
    for r in rows:
        if r['alternatives'] is not None and (not isinstance(r['alternatives'], int) or r['alternatives'] < 0):
            bad.append(f"{r['vnr']} (alternatives {r['alternatives']!r} is not a count)")
        if (bool(r['group']) and r['impact'] != UNKNOWN) != (r['alternatives'] is not None):
            bad.append(f"{r['vnr']} (group {r['group']!r}, impact {r['impact']}, alternatives {r['alternatives']!r})")
        if r['group']:
            by_group.setdefault(r['group'], set()).add(r['alternatives'])
    bad += [f'group {g} has {sorted(v, key=str)}' for g, v in by_group.items() if len(v) > 1]
    return verdict(2, '`alternatives` equal inside a group, null without a group', bad, 'FAIL', f'{len(by_group)} groups consistent', 'inconsistent:')


def check_duplicates(month_rows):
    """3. No (date, vnr) twice in the month file."""
    seen, dup = set(), set()
    for r in month_rows:
        key = (r['date'], r['vnr'])
        (dup if key in seen else seen).add(key)
    return verdict(3, 'no duplicate (date, vnr)', [f'{d} {v}' for d, v in dup], 'FAIL', f'{len(month_rows)} rows, no duplicate', 'duplicates:')


def check_row_count(rows, previous_count, previous_day=None):
    """4. The row count is within ROW_CHANGE_LIMIT of the previous recorded day (WARN otherwise; nothing to compare with is a PASS)."""
    if not previous_count:
        return Result(4, 'row count near the previous day', 'PASS', f'{len(rows)} rows, no earlier recorded day to compare with')
    change = (len(rows) - previous_count) / previous_count
    text = f'{len(rows)} rows against {previous_count} on {previous_day} ({change:+.1%})'
    return Result(4, 'row count near the previous day', 'PASS' if abs(change) <= ROW_CHANGE_LIMIT else 'WARN', text)


def check_other_packages(rows, others):
    """5. `alternatives` is at most the number of other packages of the group in the register. `others` is {vnr: that number}."""
    bad = [f"{r['vnr']} (alternatives {r['alternatives']}, other packages {others.get(r['vnr'], 0)})" for r in rows
           if r['group'] and r['impact'] != UNKNOWN and (r['alternatives'] is None or r['alternatives'] < 0 or r['alternatives'] > others.get(r['vnr'], 0))]
    return verdict(5, '`alternatives` at most the other packages of the group', bad, 'FAIL', 'ok', 'too many:')


def check_register_date(rows, day, limit=STALE_DAYS):
    """6. The rows' `register_date` equals the ledger `date`, or is at most `limit` days older (WARN when older or unreadable)."""
    dates = {r['register_date'] for r in rows}
    ledger_day = date.fromisoformat(day)
    old, future = [], []
    for d in sorted(dates):
        parsed = iso_day(d)
        if parsed and parsed > ledger_day:
            future.append(d)
        elif not parsed or (ledger_day - parsed).days > limit:
            old.append(d or 'none')
    if future:
        return Result(6, 'register date current', 'WARN', f'register_date {examples(future)} is after the ledger date {day}')
    if old:
        return Result(6, 'register date current', 'WARN', f'register_date {examples(old)} is older than {limit} days or unreadable for the ledger date {day}')
    lag = max((ledger_day - iso_day(d)).days for d in dates) if dates else 0
    return Result(6, 'register date current', 'PASS', f'register_date {examples(dates)}' + (f' ({lag} day older than the ledger date, within the limit of {limit})' if lag else ''))


def check_snapshot(rows, snapshot_vnrs, snapshot_sha, label='the snapshot'):
    """7. The ledger VNR set equals the snapshot's VNR set, and `shortages_sha256` is the snapshot file's hash."""
    ledger_vnrs, shas = {r['vnr'] for r in rows}, {r['shortages_sha256'] for r in rows}
    bad = []
    if ledger_vnrs != set(snapshot_vnrs):
        bad.append(f'VNR sets differ: only in the ledger {examples(ledger_vnrs - set(snapshot_vnrs)) or "none"}; only in {label} {examples(set(snapshot_vnrs) - ledger_vnrs) or "none"}')
    if shas != {snapshot_sha}:
        bad.append(f'shortages_sha256 {examples(shas)} is not {snapshot_sha}')
    return verdict(7, 'ledger matches the snapshot', bad, 'FAIL', f'same {len(ledger_vnrs)} VNRs and hash as {label}', 'mismatch:')


def check_impact_values(month_rows):
    """8. `impact` is one of the levels; the old `critical` only in rows dated up to LAST_CRITICAL_DAY."""
    bad = [f"{r['date']} {r['vnr']} {r['impact']!r}" for r in month_rows if r['impact'] not in ALLOWED_IMPACT and not (r['impact'] == 'critical' and r['date'] <= LAST_CRITICAL_DAY)]
    return verdict(8, 'impact values allowed', bad, 'FAIL', 'ok', 'not allowed:')


def holder_problems(counts_rows):
    """The licence holder fields of the group rows that carry them (a day file written before they existed has none, and is not judged on them):
    `holders_on_market` is at least 1 when the group has marketed packages, `holders_not_in_shortage` is at least 1 when it has alternatives and null when their number is,
    and `holders_not_in_shortage` never exceeds `holders_on_market`, because its packages are a part of the marketed ones."""
    bad = []
    for r in counts_rows:
        if r.get('type') != 'group' or 'holders_on_market' not in r:
            continue
        g, on, alt, h, n = r['group'], r['on_market'], r['alternatives'], r['holders_on_market'], r['holders_not_in_shortage']
        if on >= 1 and h < 1:
            bad.append(f'group {g}: {on} marketed packages but {h} licence holders')
        if alt is None or n is None:
            if alt is not n:
                bad.append(f'group {g}: {alt} alternatives but {n} licence holders not in shortage')
            continue
        if alt >= 1 and n < 1:
            bad.append(f'group {g}: {alt} alternatives but {n} licence holders not in shortage')
        if n > h:
            bad.append(f'group {g}: {n} licence holders not in shortage, more than the {h} on the market')
    return bad


def check_counts(rows, counts_rows):
    """9. The counts of the day give the same `alternatives` for every group as the ledger rows, and their licence holder fields make sense
    (`counts_rows` is None when the day has no counts file)."""
    name = 'counts agree with the ledger and licence holder counts are consistent'
    if counts_rows is None:
        return Result(9, name, 'FAIL', 'the day has no counts file (the counts step did not write it)')
    ledger_values = {r['group']: r['alternatives'] for r in rows if r['group']}
    groups = [r['group'] for r in counts_rows if r.get('type') == 'group']
    counts_values = {r['group']: r['alternatives'] for r in counts_rows if r.get('type') == 'group'}
    bad = [f'group {g} has {groups.count(g)} counts rows' for g in sorted(set(groups)) if groups.count(g) > 1]
    bad += [f'group {g}: ledger {ledger_values.get(g)}, counts {counts_values.get(g)}' for g in sorted(set(ledger_values) | set(counts_values)) if ledger_values.get(g, 'none') != counts_values.get(g, 'none')]
    bad += holder_problems(counts_rows)
    return verdict(9, name, bad, 'FAIL', f'{len(counts_values)} groups equal', 'different:')


def pack_size_problem(r):
    """What is wrong with the pack-size fields of one ledger row, or None. `r` has them all."""
    value, counts = r['alternative_pack_size'], [r[name] for name in FIELDS[1:]]
    if r['impact'] == 'vet':
        return None if value is None and counts == [None] * 3 else 'a veterinary package with a pack-size value'
    if value not in VALUES:
        return f'value {value!r}'
    if value == UNKNOWN:
        return None if counts == [None] * 3 else 'unknown with counts'
    if not r.get('kanta_sha256'):
        return f'{value} without a Kanta release'
    # The holder count of same_size is null when not every same-size alternative names its holder.
    named = counts[:2] if value == SAME_SIZE and counts[2] is None else counts
    if not all(type(n) is int and n >= 0 for n in named):
        return f'{value} with counts {counts}'
    same, other, holders = counts
    if value == NONE:
        ok = r['impact'] == 'no_alternative' and r['alternatives'] == 0 and counts == [0, 0, 0]
    else:
        ok = r['impact'] == 'substitute' and isinstance(r['alternatives'], int)
        if value == SAME_SIZE:
            ok = ok and same >= 1 and same + other <= r['alternatives'] and (holders is None or 1 <= holders <= same)
        elif value == OTHER_SIZE_ONLY:
            # Every alternative has a code and none is the package's own: a missing code never gives this value.
            ok = ok and same == 0 and holders == 0 and 1 <= other == r['alternatives']
    return None if ok else f"{value} with impact {r['impact']}, alternatives {r['alternatives']}, counts {counts}"


def check_pack_size(rows):
    """10. The pack-size fields of the day's rows (see the module text)."""
    name = 'pack-size fields consistent'
    if not any('alternative_pack_size' in r for r in rows):
        return Result(10, name, 'SKIP', 'the rows of the day were written before the pack-size fields')
    bad = []
    for r in rows:
        problem = pack_size_problem(r) if all(field in r for field in FIELDS) else 'fields missing'
        if problem:
            bad.append(f"{r['vnr']} ({problem})")
    found = Counter(r.get('alternative_pack_size') for r in rows if r['impact'] != 'vet')
    return verdict(10, name, bad, 'FAIL', ', '.join(f'{value} {found[value]}' for value in VALUES), 'inconsistent:')


def helsinki_today():
    return datetime.now(ZoneInfo('Europe/Helsinki')).date().isoformat()


def snapshot_for(rows, day, folder):
    """(VNR set, SHA-256, label) of the file the rows were made from: the first of ledger.snapshot_candidates whose hash is the one in the rows
    (the day's snapshot, a file a same-day refetch replaced, or the capture of an earlier day that the first run of the day used). When none matches,
    the day's snapshot is returned, so check 7 reports the difference. None when there is no snapshot at all."""
    candidates = snapshot_candidates(day, folder)
    if not candidates:
        return None
    shas = {r['shortages_sha256'] for r in rows}
    for path in candidates:
        digest = sha256(path)
        if digest in shas:
            return {r['NordicArticleNumber'] for r in read_snapshot(path)}, digest, f'the file {path.name}'
    return {r['NordicArticleNumber'] for r in read_snapshot(candidates[0])}, sha256(candidates[0]), f'the snapshot {candidates[0].name}'


def register_facts(rows, register_path, day):
    """(set of the ledger VNRs that join to the register, {vnr: number of other packages in its group}), read from the register."""
    vnrs = {r['vnr'] for r in rows}
    members = {}
    products = register(register_path, vnrs, vnrs, members=members, day=day)
    others = {}
    for v, product in products.items():
        key = group_key(product)
        others[v] = len([p for p in members.get(key, []) if p['vnr'] != product['current_vnr']]) if key else 0
    return set(products), others


def run(day, ledger_folder=LEDGER, register_path=ROOT / 'data/source/register.xml', snapshot_folder=ROOT / 'data/snapshots', force_register=False, digest=sha256):
    """The results of the checks for the ledger rows of `day`. Reads only; changes nothing. `digest` as in counts.inputs_of_the_ledger."""
    month_rows = read_rows(ledger_folder, canonical=False)
    rows = [r for r in month_rows if r['date'] == day]
    if not rows:
        return [Result(0, 'ledger has rows for the day', 'FAIL', f'no ledger rows dated {day}: the ledger step did not write them')]
    month = [r for r in month_rows if r['date'][:7] == day[:7]]
    earlier = sorted({r['date'] for r in month_rows if r['date'] < day})
    previous = earlier[-1] if earlier else None
    results = [check_alternatives_per_group(rows), check_duplicates(month)]
    results.append(check_row_count(rows, sum(1 for r in month_rows if r['date'] == previous), previous))
    results.append(check_register_date(rows, day))
    snap = snapshot_for(rows, day, snapshot_folder)
    results.append(check_snapshot(rows, *snap) if snap else Result(7, 'ledger matches the snapshot', 'FAIL', f'no snapshot dated on or before {day}'))
    results.append(check_impact_values(month))
    results.append(check_pack_size(rows))
    counts_path = daily_counts.counts_folder(ledger_folder) / f'{day}.jsonl'
    results.append(check_counts(rows, [json.loads(line) for line in counts_path.read_text(encoding='utf-8').splitlines()] if counts_path.exists() else None))
    hashes = {r['register_sha256'] for r in rows}
    # Rows recorded without a register match or a group are reported even when check 1 cannot be judged against the register on disk.
    unjudged = not register_path.exists() or (hashes != {digest(register_path)} and not force_register)
    if unjudged and any(unresolved(r) for r in rows):
        results.append(check_join(rows, {r['vnr'] for r in rows}))
    if not register_path.exists():
        for n, name in ((1, 'ledger VNRs join to the register'), (5, '`alternatives` at most the other packages of the group')):
            if not any(r.number == n for r in results):
                results.append(Result(n, name, 'SKIP', 'no register file'))
    elif unjudged:
        for n, name in ((1, 'ledger VNRs join to the register'), (5, '`alternatives` at most the other packages of the group')):
            if not any(r.number == n for r in results):
                results.append(Result(n, name, 'SKIP', 'the register file is not the one the ledger rows were made with (a later run of the day downloaded a newer one)'))
    else:
        joined, others = register_facts(rows, register_path, day)
        results += [check_join(rows, joined), check_other_packages(rows, others)]
    return sorted(results)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--day', default=None, help='ledger date to check (default: LEDGER_DAY, else the newest ledger day)')
    parser.add_argument('--register', default=str(ROOT / 'data/source/register.xml'))
    parser.add_argument('--force-register', action='store_true', help='run checks 1 and 5 even when the register is not the one the rows were made with')
    parser.add_argument('--rebuilt', action='store_true', help='the register is a day rebuilt by scripts/register_history.py: it is compared with that record, and its source with the rows')
    args = parser.parse_args(argv)
    day, digest = args.day, sha256
    try:
        if args.rebuilt:
            from register_history import source_sha256 as digest  # only here: the daily run does not depend on the register history
        # The workflow passes the day of this run (LEDGER_DAY), so a day the ledger step did not write fails check 0. Without it (a run by hand)
        # the day is the newest ledger day. This is inside the error handling: a damaged ledger is reported as status=error.
        day = day or run_day() or max((r['date'] for r in read_rows(LEDGER, canonical=False)), default=helsinki_today())
        results = run(day, ledger_folder=LEDGER, register_path=Path(args.register), snapshot_folder=ROOT / 'data/snapshots', force_register=args.force_register, digest=digest)
    except Exception as error:  # a validation that cannot run is reported, not hidden
        print(f'::error::Daily validation could not run: {error!r}')
        status = 'error'
        results = []
    else:
        for r in results:
            line = f'check {r.number} {r.status}: {r.name}: {r.message}'
            print({'FAIL': '::error::', 'WARN': '::warning::'}.get(r.status, '') + line)
        failed = [r for r in results if r.status == 'FAIL']
        status = 'fail' if failed else 'pass'
        print(f'Daily validation for {day}: {len(failed)} failed, {sum(r.status == "WARN" for r in results)} warned, {sum(r.status == "SKIP" for r in results)} skipped, {sum(r.status == "PASS" for r in results)} passed. Data was not changed.')
    # The workflow opens the data-validation alert on fail or error and closes it on pass.
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write(f'status={status}\n')
    print(f'status={status}')
    return 0 if status == 'pass' else 1


if __name__ == '__main__':
    sys.exit(main())
