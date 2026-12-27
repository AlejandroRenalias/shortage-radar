"""Findings of the checks, and the list of known faults (checks/known-faults.json).

A check reports findings. One that is not in the list fails. The list holds the faults that were there when a check was added, each with how
often it occurs, so a second one like it fails too. It has no line numbers: moving code changes nothing.

The list can only get shorter:
- An entry whose fault is gone fails the check until it is removed: `--forget-fixed` removes it. (A check that reads the data of the day knows only with
  the code of the base whether a fault is fixed or not there today: `report_data`.)
- `--add-known` adds entries, for a new check or a new version of a tool. `python checks/known.py --base COMMIT`, which CI runs, fails when an
  entry was added by a change that also touches the checked code.
"""
import argparse
import json
import re
import subprocess
import sys
import zlib
from collections import Counter
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
FILE = Path(__file__).resolve().parent / 'known-faults.json'
# A change of these files cannot add a fault to the site, the build or the tests. The workflows have a check of their own.
NOT_CHECKED = re.compile(r'(checks|docs|\.github|\.claude)/|tests/test_checks_|.*\.md$|\.gitignore$|LICENSE$')


class Finding(NamedTuple):
    check: str      # the check that reports it, for example 'types'
    file: str       # the file or page that has the fault
    rule: str
    message: str    # without line numbers, and without names of medicines, which change with the data
    where: str = ''  # for the reader only: a line number or an example

    @property
    def key(self):
        """What the list keeps. Some tools write another line into the message ("already defined on line 12"): that is taken out."""
        return (*self[:3], re.sub(r'\bon line \d+|\bline:\d+,\s*col:\d+|(?<=:)\d+:\d+(?=:)', '*', self.message))


def load(text=None):
    if text is None:
        text = FILE.read_text(encoding='utf-8') if FILE.exists() else '[]'
    return Counter({(e['check'], e['file'], e['rule'], e['message']): e['count'] for e in json.loads(text)})


def dump(known):
    rows = [json.dumps(dict(zip(('check', 'file', 'rule', 'message', 'count'), (*key, count))), ensure_ascii=False) for key, count in sorted(known.items()) if count > 0]
    return '[\n' + ',\n'.join(rows) + '\n]\n' if rows else '[]\n'


def compare(findings, known, checks):
    """(new findings, known entries that no longer occur as often), for the checks that ran. A key that occurs more often than the list allows
    shows all its findings: the list cannot tell which of them is the new one."""
    seen = Counter(f.key for f in findings)
    new = [f for f in findings if seen[f.key] > known[f.key]]
    gone = {key: count - seen[key] for key, count in known.items() if key[0] in checks and seen[key] < count}
    return new, gone


def add_options(parser):
    parser.add_argument('--forget-fixed', action='store_true', help='take faults that are fixed off checks/known-faults.json')
    parser.add_argument('--add-known', action='store_true', help='add what is found now: only for a new check or a new version of a tool')


def report(findings, checks, forget_fixed=False, add_known=False, file=FILE):
    """Print what is new and what is gone. Returns the exit code."""
    known = load(file.read_text(encoding='utf-8') if file.exists() else '[]')
    new, gone = compare(findings, known, checks)
    if add_known and new:
        file.write_text(dump(known | Counter(f.key for f in new)), encoding='utf-8')
        print(f'{len(new)} faults added to {file.name}. CI accepts them only in a change of the checks alone.')
        return report(findings, checks, forget_fixed, file=file)
    for f in new:
        allowed = known[f.key]
        line, more = (f':{f.where}', '') if f.where.isdigit() else ('', f'\n       {f.where}' if f.where else '')
        print(f'NEW  {f.check}: {f.file}{line}  {f.rule}  {f.message}' + (f'  ({allowed} known, now more)' if allowed else '') + more)
    if forget_fixed and gone:
        known -= Counter(gone)
        file.write_text(dump(known), encoding='utf-8')
        print(f'{sum(gone.values())} fixed faults taken off {file.name}')
        gone = {}
    for (check, name, rule, message), count in gone.items():
        print(f'GONE {check}: {name}  {rule}  {message}  ({count} fewer than in {file.name})')
    if gone:
        print('These faults are fixed: run the same command with --forget-fixed and commit the shorter list.')
    held = sum(count for key, count in known.items() if key[0] in checks) - sum(gone.values())
    print(f'{", ".join(checks)}: {len(new)} new, {held} known')
    return 1 if new or gone else 0


class Unreadable(Exception):
    """The check cannot read what it should: it would find nothing, for ever. That stops it."""


def add_part(parser):
    parser.add_argument('--part', default='1/1', help='one of some equal parts, which CI runs side by side: 1/3, 2/3, 3/3')


def part_of(names, args, steady=False):
    """The names that belong to `--part`. Every name is in one part, also one that is new. `steady`: a name is in the same part whatever the others are. The pages need that: with
    one page more than the base has, the two would else be compared on different pages."""
    if not (m := re.fullmatch(r'([1-9]\d*)/([1-9]\d*)', args.part)) or int(m[1]) > int(m[2]):
        raise SystemExit(f'--part {args.part}: write 1/3 for the first of three parts')
    whole(args)
    if steady:
        return [n for n in names if zlib.crc32(n.encode()) % int(m[2]) == int(m[1]) - 1]
    return list(names)[int(m[1]) - 1::int(m[2])]


def whole(args):
    """The list of known faults can only be changed by a check that has seen everything. Asked before the long work starts."""
    if (args.add_known or args.forget_fixed) and (given := [name for name in ('only', 'part') if getattr(args, name, None) not in (None, '', '1/1')]):
        raise SystemExit(f'The list of known faults needs the whole check: leave --{" and --".join(given)} out.')


def some_of(all_, args, always=()):
    """The parts of a check that `--only` names, in order. A name that does not exist is an error: the check would pass without having checked anything."""
    names = [n.strip() for n in (args.only or '').split(',') if n.strip()]
    if wrong := [n for n in names if n not in all_]:
        raise SystemExit(f'no such part: {", ".join(wrong)}. There are: {", ".join(all_)}')
    whole(args)
    return [part for name, part in all_.items() if not names or name in names or name in always]


def report_data(findings, checks, of_base=None, add_known=False, forget_fixed=False, file=FILE):
    """The same for a check that reads the data of the day, which changes every night: how often a fault occurs changes with it, and one can be there on some days only.

    So the numbers of the list say little. With `of_base`, which gives the findings of the code of the base on the same data, that code decides: what it has less often is
    new, and a known fault that it has and that is gone here is fixed and must leave the list. Without it, each fault that is not in the list is new."""
    known, seen = load(file.read_text(encoding='utf-8') if file.exists() else '[]'), Counter(f.key for f in findings)
    if add_known or forget_fixed:
        mine = Counter({key: n for key, n in known.items() if key[0] in checks})
        file.write_text(dump(known - mine + (mine | seen if add_known else mine & seen)), encoding='utf-8')
        print(f'{file.name} is written.')
        return 0
    example, gone = {f.key: f.where for f in reversed(findings)}, []
    if of_base:
        there = Counter(f.key for f in of_base())
        new = {key: f'{n} times, {there[key]} in the base' for key, n in seen.items() if n > there[key]}
        gone = [key for key in there if key in known and key not in seen]
        for key in seen.keys() - new.keys() - known.keys():
            print(f'NOTE {key[0]}: {key[1]}  {key[2]}  {key[3]}  (the base has it too on the data of today; it is not in {file.name})')
    else:
        new = {key: f'{n} times' for key, n in seen.items() if key not in known}
    for key, times in new.items():
        print(f'NEW  {key[0]}: {key[1]}  {key[2]}  {key[3]}  ({times})\n       {example[key][:600]}')
    for key in gone:
        print(f'GONE {key[0]}: {key[1]}  {key[2]}  {key[3]}')
    if gone:
        print(f'These faults are fixed: take them out of {file.name}.')
    if new and not of_base:
        print('With --base DIRECTORY, a checkout of the base, a fault that the base has too is left out.')
    print(f'{", ".join(checks)}: {len(new)} new, {len(seen.keys() - new.keys())} known')
    return 1 if new or gone else 0


def added(base, head):
    """Entries that `head` has and `base` does not. The file does not count: a function that moves to another file takes its entry along."""
    def without_file(known):
        total = Counter()
        for (check, _, rule, message), count in known.items():
            total[check, rule, message] += count
        return total
    return without_file(head) - without_file(base)


def main():
    parser = argparse.ArgumentParser(description='Compare the list of known faults with the one of the base commit.')
    parser.add_argument('--base', required=True)
    base = parser.parse_args().base
    git = lambda *args: subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    name = FILE.relative_to(ROOT).as_posix()
    if not git('ls-tree', '--name-only', base, '--', name).strip():
        print(f'{base} has no {name}: nothing to compare')
        return 0
    more = added(load(git('show', f'{base}:{name}')), load())
    if not more:
        print('No known fault was added.')
        return 0
    workflows = any(check == 'workflows' for check, _, _ in more)
    # Without renames: a file that moves shows its old path too.
    changed = [p for p in git('diff', '--name-only', '--no-renames', base, 'HEAD').splitlines()
               if not NOT_CHECKED.match(p) or (workflows and p.startswith('.github/workflows/'))]
    for (check, rule, message), count in more.items():
        print(f'ADDED {check}  {rule}  {message}  ({count})')
    if changed:
        print(f'Fix these faults in place of adding them to {name}. Entries can be added only by a change of the checks alone; this one also changes {", ".join(changed[:5])}.')
        return 1
    print('Only the checks changed, so the entries come from a new check or a new version of a tool.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
