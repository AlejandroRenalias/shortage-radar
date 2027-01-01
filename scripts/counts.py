"""Daily denominators, saved next to the ledger from the day they were first recorded.

The basic register describes only today, so the number of packages a company or a substitution group had on an earlier day cannot be
rebuilt later. `data/ledger/counts/YYYY-MM-DD.jsonl` keeps them, one file for each day, written whole and never changed. The first run of a
day writes that day; later runs on the same day add nothing, the same rule as the ledger. A day with no file was not recorded.
The rows of a day are made from the shortage file and the register that the ledger rows of that day were made from (their SHA-256), never from
newer files. The day is written to a temporary file and renamed, so a file with a day's name is always a whole day.

A day has rows of `type` "company" and `type` "group", in this order: companies by name, then groups by code. Last, only on a day that has
them, one row of `type` "unknown" (`vnr`, `register_date`) for each listed package whose impact is unknown. When the register does not have the
package, it is in no company and no group row. When the register's records disagree (on its group, or for every other package of the group), the
company row counts it too, and in the second case the group row as well.

- company: one row for each register holder (`Myyntilupa/Haltija`) with at least one package on the shortage list:
  `listed` (packages on the shortage list, one for each VNR), `on_market` (packages on the market by triage.marketed_records), each also split in
  `_human` and `_vet` (veterinary: ATC starting with Q, as in triage.level), and `register_date`.
- group: one row for each substitution group with at least one listed package: `on_market` (packages of the group on the market by
  the same rule), `listed`, `alternatives` (the value the ledger writes for the group, read from the ledger rows of the day),
  `holders_on_market` (distinct licence holders, `Myyntilupa/Haltija`, of the packages counted in `on_market`), `holders_not_in_shortage`
  (distinct licence holders of the packages counted in `alternatives`: on the market, not in the shortage file, as triage.is_available_alternative
  says, and with register records that agree; null when `alternatives` is null) and `register_date`. The two holder fields are new from the day they were first written; a day file without them was written before
  that, and its rows are not changed. A licence holder is the marketing-authorisation holder, not a factory or an ingredient supplier.

No second definition is made here: the market and alternative rules are the ones in scripts/triage.py.
"""
import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from build import ROOT, group_key, helsinki_today, old_number_records, read_snapshot, register
from ledger import LEDGER, read_rows, run_day, sha256, snapshot_candidates
from source_age import register_date
from triage import UNKNOWN, holder_count, holder_name, is_available_alternative, market_state, marketed_records, register_flag


def holder_pass(path, wanted, day=None, marketed=None):
    """One pass over the register: ({holder: Counter(on_market, on_market_vet)} over every package on the market on `day` (triage.marketed_records),
    {wanted VNR: (holder, is_vet)}). A VNR is found by its own number first, then by an old VNR, as in build.register. An old VNR that several
    packages claim has no holder (build.old_number_records). When `marketed` is a set, it is filled with the numbers of the packages on the market."""
    day = day or helsinki_today()
    records, owners, listed, claims = {}, {}, {}, {}
    for _, el in ET.iterparse(path, events=('end',)):
        if el.tag == 'Pakkaus':
            ref, vnr = el.get('Laakevalmiste-ref'), el.findtext('VNR-numero')
            record = {'ref': ref, 'market': register_flag(el, 'Kaupanolo/Kaupan'), 'entry': el.findtext('Kaupanolo/Kauppaantulopaiva'), 'exit': el.findtext('Kaupanolo/Kaupastapoistumispaiva')}
            records.setdefault(vnr or f'#{len(records)}', []).append(record)  # without a number each record is a package of its own, as in build.register
            if vnr in wanted:
                listed[vnr] = ref
            for old in (x.text for x in el.findall('VanhaVNR')):
                if old in wanted:
                    claims.setdefault(old, []).append(((ref, vnr or ''), record))
            el.clear()
        elif el.tag == 'Laakevalmiste':
            atc = el.find('ATC-koodi')
            owners[el.get('id')] = (holder_name(el.findtext('Myyntilupa/Haltija', '')), (atc.get('id', '') if atc is not None else '').startswith('Q'))
            el.clear()
    # A VNR written twice in the register counts once, as in the ledger, which counts packages by VNR.
    on_market = {number: found[0]['ref'] for number, rows in records.items() if (found := marketed_records(rows, day))}
    if marketed is not None:
        marketed.update(on_market)
    market, on_market_by_holder = Counter(on_market.values()), {}
    for ref, n in market.items():
        holder, vet = owners.get(ref, ('', False))
        c = on_market_by_holder.setdefault(holder, Counter())
        c['on_market'] += n
        c['on_market_vet'] += n if vet else 0
    found = {}
    for old, rows in claims.items():
        meant, shared = old_number_records(rows, day, lambda package: package[1])
        named = {owners.get(ref, ('', False)) for (ref, _), _ in meant}
        found[old] = named.pop() if len(named) == 1 and not shared else ('', False)
    return on_market_by_holder, {**found, **{v: owners.get(ref, ('', False)) for v, ref in listed.items()}}


def rows_for(day, rows, register_path, ledger_rows):
    """The count rows of `day` for the shortage rows `rows`, from the register file `register_path`. `alternatives` of a group is not calculated here:
    it is the value in the recorded ledger rows `ledger_rows` of the day."""
    vnrs = {r['NordicArticleNumber'] for r in rows}
    members = {}
    register(register_path, vnrs, vnrs, members=members, day=day)
    ran = register_date(register_path)
    numbers_on_market = set()
    on_market_by_holder, owner = holder_pass(register_path, vnrs, day, numbers_on_market)
    # Listed packages: one for each VNR of the file; the company is the register holder of the package.
    listed = {}
    for v in sorted(vnrs):
        holder, vet = owner.get(v, ('', False))
        if not holder:
            continue  # a VNR the register does not know (ledger check 1 reports it) has no holder to count
        c = listed.setdefault(holder, Counter())
        c['listed'] += 1
        c['listed_vet'] += vet
    out = []
    for holder in sorted(listed):
        c, m = listed[holder], on_market_by_holder.get(holder, Counter())
        out.append({'date': day, 'type': 'company', 'company': holder, 'listed': c['listed'], 'listed_human': c['listed'] - c['listed_vet'], 'listed_vet': c['listed_vet'],
                    'on_market': m['on_market'], 'on_market_human': m['on_market'] - m['on_market_vet'], 'on_market_vet': m['on_market_vet'], 'register_date': ran})
    shortage_vnrs = set(vnrs)
    # `alternatives` of a group is read from the recorded ledger rows (all rows of a group hold the same value; ledger check 2). It is never calculated
    # again: the ledger took it with the clock of its own run, and only the recorded value is the ledger's.
    group_alternatives = {}
    for r in sorted(ledger_rows, key=lambda r: r['vnr']):
        key = group_key({'substitution_group': r['group']}) if r['group'] else None
        if key:
            group_alternatives.setdefault(key, r['alternatives'])
    for group in sorted(group_alternatives):
        packs = members.get(group, [])
        listed_vnrs = {p['vnr'] for p in packs if ({p['vnr']} | p['old']) & shortage_vnrs}
        marketed = [p for p in packs if p['vnr'] in numbers_on_market and market_state([p], day) == 'yes']
        # The same packages as `alternatives`: the rule of triage.is_available_alternative, with the register's flags as the ledger reads them,
        # without those whose register records disagree (`disputed`, build.register).
        not_in_shortage = [p for p in packs if is_available_alternative(p, shortage_vnrs, day, True) and not p.get('disputed')]
        out.append({'date': day, 'type': 'group', 'group': group, 'on_market': len({p['vnr'] for p in marketed}), 'listed': len(listed_vnrs),
                    'alternatives': group_alternatives[group], 'holders_on_market': holder_count(marketed),
                    # Not known for the packages, so not known for their holders either: null, never 0.
                    'holders_not_in_shortage': None if group_alternatives[group] is None else holder_count(not_in_shortage),
                    'register_date': ran})
    out += [{'date': day, 'type': 'unknown', 'vnr': r['vnr'], 'register_date': ran} for r in sorted(ledger_rows, key=lambda r: r['vnr']) if r['impact'] == UNKNOWN]
    return out


class CountsInputError(ValueError):
    """The counts of a day cannot be made from the same inputs as the ledger rows of that day."""


DAY_FILE = re.compile(r'\d{4}-\d{2}-\d{2}\.jsonl')
TEMP_PREFIX = '.tmp-'


def counts_folder(folder=LEDGER):
    return folder / 'counts'


def check_file(path):
    """Raises ValueError when a counts file is not a complete day: it must be UTF-8, end with a newline, hold only JSON rows of the kind
    `company`, `group` or `unknown`, and every row must carry the date in the file's name. The archive job runs this before it stages a new file."""
    try:
        text = path.read_bytes().decode('utf-8')
    except UnicodeDecodeError as error:
        raise ValueError(f'not UTF-8: {error}') from None
    if not text or not text.endswith('\n'):
        raise ValueError('the last line is not complete')
    for number, line in enumerate(text.splitlines(), 1):
        try:
            row = json.loads(line)
            ok = row['type'] in ('company', 'group', 'unknown') and row['date'] == path.stem
        except (ValueError, KeyError, TypeError):
            ok = False
        if not ok:
            raise ValueError(f'line {number} is not a counts row of {path.stem}')


def inputs_of_the_ledger(day, folder, register_path, snapshot_folder, digest=sha256):
    """(The shortage rows of `day` as the ledger rows of that day saw them, those ledger rows); CountsInputError when the register on disk or the shortage file are
    not the ones named by the SHA-256 in those rows. Counts and ledger rows of one day always come from the same two files. For a day rebuilt from
    data/register-history, `digest` is register_history.source_sha256: it checks the whole file and gives the SHA-256 of the Fimea file behind it."""
    rows = [r for r in read_rows(folder, canonical=False) if r['date'] == day]
    if not rows:
        raise CountsInputError(f'no ledger rows dated {day}: the counts of a day are made only from the inputs of its ledger rows')
    shortage_hashes, register_hashes = {r['shortages_sha256'] for r in rows}, {r['register_sha256'] for r in rows}
    dates = ', '.join(sorted({r['register_date'] for r in rows}))
    if not register_path.exists() or register_hashes != {digest(register_path)}:
        raise CountsInputError(f'the register on disk is not the one the ledger rows of {day} were made with (register_date {dates}, SHA-256 {", ".join(sorted(register_hashes))})')
    for path in snapshot_candidates(day, snapshot_folder):
        if {sha256(path)} == shortage_hashes:
            return read_snapshot(path), rows
    raise CountsInputError(f'no shortage file has the SHA-256 {", ".join(sorted(shortage_hashes))} of the ledger rows of {day}')


def newest_ledger_day(folder):
    """The date of the newest ledger rows: the day the ledger step of this run just wrote. Counts do not read the clock, so a run that crosses midnight
    between the two steps still counts the day the ledger recorded."""
    days = {r['date'] for r in read_rows(folder, canonical=False)}
    if not days:
        raise CountsInputError('the ledger has no rows; the counts of a day are made only from the inputs of its ledger rows')
    return max(days)


def record(day=None, folder=LEDGER, register_path=ROOT / 'data/source/register.xml', snapshot_folder=None):
    """Write the count rows of `day` (default: the newest ledger day, see newest_ledger_day) to `<folder>/counts/<day>.jsonl`, once. The rows are made from the
    shortage file and the register that the ledger rows of that day were made from. The whole day is written to a temporary file in the same folder,
    flushed to disk and renamed, so a file with the day's name is always a complete day or does not exist. An existing day file is never touched.
    Returns the number of rows written; 0 when the day already has its file. Raises CountsInputError when the inputs are not on disk."""
    day = day or newest_ledger_day(folder)
    target_folder = counts_folder(folder)
    target_folder.mkdir(parents=True, exist_ok=True)
    for leftover in target_folder.glob(TEMP_PREFIX + '*'):
        leftover.unlink()  # what an interrupted run left behind; it was never a day file
    target = target_folder / f'{day}.jsonl'
    if target.exists():
        return 0
    rows, ledger_rows = inputs_of_the_ledger(day, folder, register_path, snapshot_folder or ROOT / 'data/snapshots')
    new = rows_for(day, rows, register_path, ledger_rows)
    temporary = target_folder / f'{TEMP_PREFIX}{day}'
    with temporary.open('w', encoding='utf-8', newline='\n') as f:
        f.write(''.join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n' for r in new))
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, target)
    return len(new)


def read_days(folder=LEDGER):
    """{day: rows} of every day file `YYYY-MM-DD.jsonl` in the counts folder; temporary and other files are ignored."""
    out = {}
    for path in sorted(counts_folder(folder).glob('*.jsonl')):
        if DAY_FILE.fullmatch(path.name):
            out[path.stem] = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', nargs='+', metavar='FILE', help='exit 1 when a counts day file is not complete')
    args = parser.parse_args(argv)
    if args.check:
        bad = 0
        for name in args.check:
            try:
                check_file(Path(name))
            except ValueError as error:
                print(f'::error::{name} is not a complete counts day: {error}')
                bad = 1
        return bad
    try:
        print(record(run_day()))
    except CountsInputError as error:
        print(f'::error::Daily counts not written: {error}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
