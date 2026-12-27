"""Puts past faults back into a copy of the checkout, one at a time, and shows which check finds them: `python checks/replay/replay.py [ID...]`.

faults.json has the faults of the history of this repository. undo.json has, for the ones that a machine can decide, the edits that bring the fault back into the code of today and
the check that should notice. A fault counts as caught only when a general check finds more in the copy than in the checkout itself: a check that stops is not enough. The test that was written for the fault does
not count, and is not run. A fault that was never fixed cannot be put back: for it undo.json names the rule (`still_there`) that reports it in checks/known-faults.json. For a fault that
no check can find it has the reason (`missed`): it counts as not caught.

This is how the checks themselves are tried, after a change of a check: CI does not run it, because all faults together take more than an hour. The code moves on, so an edit can stop
to fit: `--list` tells which ones. Then write the edit again, or take it out when the code that had the fault is gone.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE.parent), str(ROOT / 'scripts')]
import agreeing
import altered
import check_pages
import daily
import loading
import rendered
import searching

# {check: its findings for a checkout}. `site` is the built site of the checkout without the fault: the copy is opened at the same addresses and searched for the same words.
BUILT = {
    'agreeing': lambda root, only, site: agreeing.findings(root, rendered.finnish_words(site())),
    'altered': lambda root, only, site: altered.findings(root, [altered.plain, *(a for a in altered.ALTERATIONS if a is not altered.plain and a.__name__ in only)]),
    'daily': lambda root, only, site: daily.findings(root, only),
    'loading': lambda root, only, site: loading.findings(root, some=lambda kinds: [k for k in kinds if not only or k in only], words=loading.everyday_words(site())),
    'rendered': lambda root, only, site: rendered.findings(root, some=lambda kinds: [k for k in kinds if not only or k in only], like=site()),
    'searching': lambda root, only, site: searching.findings(root),
}
# A line that names a fault: of checks/, of pytest and of node --test, and, when there is none, of scripts/check_pages.py, which only indents it. The lines of a Python program that
# breaks are indented too, and name no fault; pytest writes its own ones (`E  `) only below a test that failed, or for a file that it cannot read.
SAYS, INDENTED, BROKEN = re.compile(r'NEW |FAILED |\s*not ok |✖'), re.compile(r'  \S'), re.compile(r'Traceback \(most recent call last\)|ERROR ')


def read(name):
    return json.loads((HERE / name).read_text(encoding='utf-8'))


def edited(text, now, before):
    """The text with the fault, or None when the edit does not fit any more. `re:` starts a regular expression."""
    new = re.sub(now[3:], before, text) if now.startswith('re:') else text.replace(now, before)
    return new if new != text else None


def misfits(undo, root=ROOT):
    """[the files whose edit does not fit the code of today]"""
    texts, out = {}, []
    for file, now, before in undo['edits']:
        text = edited(texts.get(file) or (root / file).read_text(encoding='utf-8'), now, before) if (root / file).exists() else None
        if text is None:
            out.append(file)
        else:
            texts[file] = text
    return out


def copy_with(undo, folder):
    for name in check_pages.files_of(ROOT):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, folder / name)
    for file, now, before in undo['edits']:
        (folder / file).write_text(edited((folder / file).read_text(encoding='utf-8'), now, before), encoding='utf-8')
    if (ROOT / 'checks/node_modules').exists():
        (folder / 'checks/node_modules').symlink_to(ROOT / 'checks/node_modules')
    subprocess.run('git init -q && git add -A', shell=True, cwd=folder, check=True, capture_output=True)
    return folder


class Stopped(Exception):
    """The check does not come to an end. CI would be red, but nobody would read what is wrong: this does not count as caught."""


class Replay:
    def __init__(self):
        self.healthy, self.locks, self.lock, self.folder = {}, {}, threading.Lock(), tempfile.TemporaryDirectory(prefix='replay-', ignore_cleanup_errors=True)

    def once(self, key, make):
        """What `make` gives, made once for each key, also when several faults ask at the same time."""
        with self.lock:
            own = self.locks.setdefault(key, threading.Lock())
        with own:
            if key not in self.healthy:
                self.healthy[key] = make()
            return self.healthy[key]

    def site(self):
        return self.once('site', lambda: rendered.built(ROOT, Path(self.folder.name) / 'site'))

    def of_healthy(self, kind, only):
        """What the check finds in the checkout as it is."""
        return self.once((kind, *only), lambda: Counter(f.key for f in BUILT[kind](ROOT, only, self.site)))

    def lines(self, undo, folder):
        """The lines with a fault that the command of `undo` writes in a checkout."""
        command = [part.replace('{root}', str(ROOT)) for part in undo['command']]
        command = [sys.executable if part == 'python' else part for part in command]
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True, encoding='utf-8', check=False)
        lines = (done.stdout + done.stderr).splitlines()
        said = [line.strip() for line in lines if SAYS.match(line)] or [line.strip() for line in lines if INDENTED.match(line) and not any(map(BROKEN.match, lines))]
        if done.returncode and not said:
            raise Stopped(f'{" ".join(undo["command"])}: {(lines or ["no output"])[-1][:200]}')
        return said if done.returncode else []

    def lines_of_healthy(self, undo):
        def make():
            with tempfile.TemporaryDirectory(prefix='replay-', ignore_cleanup_errors=True) as name:
                return self.lines(undo, copy_with({'edits': []}, Path(name) / 'checkout'))
        return self.once(tuple(undo['command']), make)

    def run(self, undo):
        """[what the check finds in the copy with the fault and not, or less often, in the checkout]"""
        with tempfile.TemporaryDirectory(prefix='replay-', ignore_cleanup_errors=True) as name:
            folder = copy_with(undo, Path(name) / 'checkout')
            if 'command' in undo:
                if healthy := self.lines_of_healthy(undo):
                    raise Stopped(f'{" ".join(undo["command"])} fails without the fault too: {healthy[0][:200]}')
                return [f'{" ".join(undo["command"])}: {line}' for line in self.lines(undo, folder)]
            only = undo.get('only', [])
            try:
                found = BUILT[undo['check']](folder, only, self.site)
            except (Exception, SystemExit) as error:
                raise Stopped(f'{undo["check"]}: {type(error).__name__}: {str(error)[:200]}') from error
            seen, healthy, example = Counter(f.key for f in found), self.of_healthy(undo['check'], only), {f.key: f.where for f in found}
            return [f'{check}: {file} {rule}: {message} ({n} times, {healthy[key]} without the fault) {example[key]}' for key, n in seen.items() if n > healthy[key] for check, file, rule, message in [key]]


def reported(where):
    """Whether checks/known-faults.json has this fault: the check, the file, the rule and the message."""
    return any(all(entry[k] == v for k, v in where.items()) for entry in json.loads((HERE.parent / 'known-faults.json').read_text(encoding='utf-8')))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('ids', nargs='*', help='the faults to put back; all of them when none is given')
    parser.add_argument('--list', action='store_true', help='only tell which edits still fit the code, and run nothing')
    parser.add_argument('--jobs', type=int, default=2, help='faults that are tried at the same time')
    args = parser.parse_args()
    faults, undo = {f['id']: f for f in read('faults.json')}, {u['id']: u for u in read('undo.json')}
    if wrong := set(args.ids) - undo.keys():
        raise SystemExit(f'undo.json has no {", ".join(sorted(wrong))}')
    chosen = {name: u for name, u in undo.items() if u.get('edits') and (not args.ids or name in args.ids)}
    stale = {name: files for name, u in chosen.items() if (files := misfits(u))}
    for name, files in stale.items():
        print(f'CHANGED {name}: the code of {", ".join(files)} is another one now')
    if args.list:
        print(f'{len(chosen) - len(stale)} of {len(chosen)} edits fit')
        return 1 if stale else 0
    replay, there = Replay(), {name: u['still_there'] for name, u in undo.items() if u.get('still_there') and (not args.ids or name in args.ids)}
    caught, unseen = 0, {name: u['missed'] for name, u in undo.items() if u.get('missed') and (not args.ids or name in args.ids)}
    for name, reason in unseen.items():
        print(f'MISSED {name}: {faults[name]["fault"]}\n         {reason}')
    for name, where in there.items():
        caught += (found := reported(where))
        print(f'{"CAUGHT" if found else "MISSED"} {name}: {faults[name]["fault"]}\n         {" ".join(where.values())}' + ('' if found else ' is not in known-faults.json: take `still_there` out when the fault is fixed'))
    with ThreadPoolExecutor(args.jobs) as pool:
        jobs = {name: pool.submit(replay.run, u) for name, u in chosen.items() if name not in stale}
        for name, job in jobs.items():
            try:
                found = job.result()
            except Stopped as reason:
                print(f'STOPPED {name}: {faults[name]["fault"]}\n         {reason}', flush=True)
                continue
            caught += bool(found)
            print(f'{"CAUGHT" if found else "MISSED"} {name}: {faults[name]["fault"]}' + ''.join(f'\n         {line[:300]}' for line in found[:3]), flush=True)
    print(f'{caught} of {len(chosen) + len(there) + len(unseen)} caught. {len(unseen)} are known to be missed, and {len(stale)} were not tried.')
    return 1 if caught < len(chosen) + len(there) else 0


if __name__ == '__main__':
    sys.exit(main())
