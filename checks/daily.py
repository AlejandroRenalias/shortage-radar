"""Runs the daily job as .github/workflows/archive.yml writes it, on days to come and with sources that fail: `python checks/daily.py`.

The steps of the `archive` and `kanta` jobs run in a copy of the repository, with a clock of their own (checks/clock.py), a local copy of what Fimea and Kanta serve,
and a local repository to push to. Nothing leaves the machine. Then the site is built as each host builds it.

- On an ordinary day, on a second run of the day, after the end of a month and in a new year no step fails, and the list of the day is pushed as it was served.
- A run that goes past midnight stores the same as one that does not.
- A list that is cut, doubled or has a value that the site does not know is refused, and nothing is pushed.
- A register or a Kanta release that does not come, or is damaged, never stops the list.
- A step that is stopped while it writes leaves each file as it was or whole.
- A fault in a module that makes pages does not stop the list, and a text file in a folder that counts as documentation does not change the site.
- On both hosts every link leads to a file, the addresses name one host, and a check date that is not known is not replaced by another.
"""
import argparse
import hashlib
import itertools
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic
from urllib.parse import unquote, urljoin, urlsplit
from zoneinfo import ZoneInfo

import yaml

import altered
import clock
import known

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_pages
import register_check

HELSINKI = ZoneInfo('Europe/Helsinki')
FIMEA, KANTA = 'data.pilvi.fimea.fi/avoin-data/', 'www.kanta.fi/kantafi-rest/kantafi-laaketietokanta/'
HEADER = '"NordicArticleNumber";"Valid";"UnavailableFrom";"EndingDate";"DateOfTheNotification";"Updated";"Company"'

# Loaded by every Python program of the job: its downloads go to the local server, it does not sleep between two tries, and it can be stopped in the middle of a write.
INJECTED = '''
import builtins, io, os, time, urllib.request
web, stop = os.environ['FAKE_WEB'], int(os.environ.get('STOP_WRITE') or 0)
real = urllib.request.OpenerDirector.open
def opened(self, request, *args, **kwargs):
    request = urllib.request.Request(request) if isinstance(request, str) else request
    if not request.full_url.startswith(web):
        request.full_url = web + request.full_url.split('://', 1)[1]
    return real(self, request, *args, **kwargs)
urllib.request.OpenerDirector.open = opened
time.sleep = lambda seconds: None
if stop:
    count, plain = [0], io.open
    def stopping(file, mode='r', *args, **kwargs):
        f = plain(file, mode, *args, **kwargs)
        if any(c in mode for c in 'wax+') and not isinstance(file, int) and os.sep + 'data' + os.sep in os.path.abspath(file):
            count[0] += 1
            if count[0] == stop:
                write = f.write
                def half(data):
                    write(data[:len(data) // 2]); f.flush(); os.write(2, b'STOPPED in a write'); os._exit(9)
                class Half:
                    def __getattr__(self, name): return half if name == 'write' else getattr(f, name)
                    def __enter__(self): return self
                    def __exit__(self, *a): return f.__exit__(*a)
                    def writelines(self, lines): half((b'' if 'b' in mode else '').join(lines))
                return Half()
        return f
    builtins.open = io.open = stopping
'''


class Web(BaseHTTPRequestHandler):
    """Answers /WORLD/host/path from `answers`: {WORLD: {'host/path': (status, headers, body)}}. A body that is shorter than its Content-Length is a connection that broke."""
    answers = {}

    def log_message(self, *args):
        pass

    def do_GET(self):
        world, _, address = unquote(self.path[1:]).partition('/')
        status, headers, body = self.answers.get(world, {}).get(address, (404, {}, b'not found'))
        self.send_response(status)
        for name, value in {'Content-Length': str(len(body)), **headers}.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(body)
        self.close_connection = True

    do_HEAD = do_GET


# ---- The workflow
def expression(text, context):
    """The value of a GitHub expression, with the names, operators and functions that these workflows use."""
    parts = re.split(r"('[^']*')", text)
    parts[::2] = [re.sub(r'!(?!=)', ' not ', part).replace('&&', ' and ').replace('||', ' or ') for part in parts[::2]]
    parts[::2] = [re.sub(r'\b(?:github|steps|needs|inputs|env|runner|job)(?:\.[\w-]+)+', lambda m: f'get({m[0]!r})', part) for part in parts[::2]]
    def get(name):
        value = context
        for key in name.split('.'):
            value = value.get(key) if isinstance(value, dict) else None
        return '' if value is None else value
    failed = context['job']['failed']
    return eval(''.join(parts).strip(), {'__builtins__': {}}, {'get': get, 'failure': lambda: failed, 'success': lambda: not failed, 'always': lambda: True, 'cancelled': lambda: False, 'true': True, 'false': False})


def filled(text, context):
    def of(m):
        value = expression(m[1], context)
        return {True: 'true', False: 'false'}.get(value, str(value)) if isinstance(value, bool) else str(value)
    return re.sub(r'\$\{\{(.*?)\}\}', of, str(text))


class World:
    """A repository on a server of its own, the internet that its job sees, and a clock."""
    def __init__(self, folder, origin, port, shared):
        self.folder, self.shared, self.runs = folder, shared, 0
        folder.mkdir(parents=True)
        self.origin, self.name, self.temp = folder / 'origin.git', folder.name, folder
        git('clone', '-q', '--bare', origin, self.origin)
        self.web = f'http://127.0.0.1:{port}/{self.name}/'

    def serve(self, **answers):
        """What the job can load: the register and the Kanta releases of the repository, and what is given: {'list': bytes, address: answer or None}."""
        # In one step: the worlds run side by side, and the server reads while they write.
        Web.answers[self.name] = {address: answer if isinstance(answer, tuple) else (200, {}, answer) for address, answer in {**self.shared.web, **answers}.items() if answer is not None}

    def run(self, workflow, job, at, late=None, until=None, stop=None, inputs=None, before=None):
        """Runs a job at the time `at`; from its second script on at `late`. `until` is the name of the last step, `stop` = (step, number of the write to stop in);
        `before(name, folder)` is called before each step."""
        self.runs += 1
        work, home, self.temp = self.folder / f'run{self.runs}', self.folder / 'home', self.folder / f'temp{self.runs}'  # GitHub gives each run an empty RUNNER_TEMP
        home.mkdir(exist_ok=True)
        self.temp.mkdir()
        git('clone', '-q', self.origin, work)
        git('remote', 'set-url', 'origin', self.origin, cwd=work)
        steps = yaml.safe_load((work / '.github/workflows' / workflow).read_text(encoding='utf-8'))['jobs'][job]['steps']
        context = {'job': {'failed': False}, 'steps': {}, 'runner': {'temp': str(self.temp)}, 'inputs': inputs or {},
                   'github': {'event_name': 'schedule', 'ref_name': 'main', 'ref': 'refs/heads/main', 'token': 'none', 'repository': 'owner/repository', 'workspace': str(work)}}
        done, log = {}, {}
        for number, step in enumerate(s for s in steps if 'run' in s):
            name = step.get('name') or step['run'].splitlines()[0]
            if before:
                before(name, work)
            condition = str(step.get('if', 'success()'))
            condition = condition.strip().removeprefix('${{').removesuffix('}}')
            if context['job']['failed'] and not re.search(r'\b(always|failure|cancelled)\(', condition) or not expression(condition, context):
                outcome, outputs = 'skipped', {}
            else:
                outcome, outputs, log[name] = self.script(step, work, home, late if number and late else at, context, stop[1] if stop and stop[0] == name else None)
            done[name] = outcome
            context['steps'][step.get('id', name)] = {'outcome': outcome, 'conclusion': 'success' if step.get('continue-on-error') else outcome, 'outputs': outputs}
            context['job']['failed'] |= outcome == 'failure' and not step.get('continue-on-error')
            if name == until:
                break
        return Run(work, done, log, not context['job']['failed'], context['steps'])

    def script(self, step, work, home, at, context, stop):
        output = home / 'output'
        output.write_text('', encoding='utf-8')
        env = {'PATH': f'{self.shared.bin}:/usr/local/bin:/usr/bin:/bin', 'HOME': str(home), 'LANG': 'C.UTF-8', 'PYTHONPATH': str(self.shared.inject), 'PYTHONDONTWRITEBYTECODE': '1', 'FAKE_WEB': self.web,
               'GITHUB_OUTPUT': str(output), 'GITHUB_REF_NAME': 'main', 'GITHUB_REPOSITORY': 'owner/repository', 'RUNNER_TEMP': str(self.temp), 'CI': 'true',
               **clock.environment(at.strftime('%Y-%m-%dT%H:%M:%S'), self.shared.folder), **{k: filled(v, context) for k, v in step.get('env', {}).items()}, **({'STOP_WRITE': str(stop)} if stop else {})}
        done = subprocess.run(['bash', '--noprofile', '--norc', '-e', '-c', filled(step['run'], context)], cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', check=False)
        outputs = dict(line.split('=', 1) for line in output.read_text(encoding='utf-8').splitlines() if '=' in line)
        return 'failure' if done.returncode else 'success', outputs, done.stdout

    def files(self):
        """{path: blob} of data/ on the server."""
        return {line.split('\t')[1]: line.split()[2] for line in git('ls-tree', '-r', 'main', 'data/', cwd=self.origin).splitlines()}

    def blob(self, path):
        return subprocess.run(['git', 'show', f'main:{path}'], cwd=self.origin, capture_output=True, check=True).stdout


class Run:
    def __init__(self, work, outcomes, log, succeeded, steps):
        self.work, self.outcomes, self.log, self.succeeded, self.steps = work, outcomes, log, succeeded, steps

    def failed(self):
        return [name for name, outcome in self.outcomes.items() if outcome == 'failure']

    def tail(self, name):
        return ' / '.join(line for line in self.log.get(name, '').strip().splitlines()[-3:])[-500:]


def git(*args, cwd=None):
    env = {'PATH': os.environ['PATH'], 'HOME': '/nonexistent', 'GIT_CONFIG_GLOBAL': '/dev/null', **{f'GIT_{who}_{what}': value for who in ('AUTHOR', 'COMMITTER') for what, value in (('NAME', 'a'), ('EMAIL', 'a@example.org'))}}
    done = subprocess.run(['git', *map(str, args)], cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', check=False)
    if done.returncode:
        raise SystemExit(f'git {" ".join(map(str, args[:3]))}: {done.stderr[-800:]}')
    return done.stdout


# ---- What the sources serve
def rows_of(content):
    return [re.findall(r'"([^"]*)"', line) for line in content.decode('utf-8-sig').splitlines()[1:]]


def as_list(rows):
    return ('\r\n'.join([HEADER, *(';'.join(f'"{v}"' for v in row) for row in rows)]) + '\r\n').encode('utf-8')


def small_register(seed):
    """The register with the packages that were ever on a list or are sold, and as many others as the check of a download asks for. It replaces the committed copy
    in `seed`. Every step reads the register, and most of its 225 MB is about packages that nobody can buy."""
    with lzma.open(seed / 'data/register/baseline.xml.xz', 'rt', encoding='utf-8') as f:
        register = altered.Register(f.read())
    listed = {row[0] for path in (seed / 'data/snapshots').rglob('????-??-??.txt') for row in rows_of(path.read_bytes())}
    numbered = [(r, number) for r in register.packages if (number := altered.value(r, 'VNR-numero'))]
    wanted = {id(r) for r, number in numbered if altered.value(r, 'Kaupan') == '1' or number in listed or not listed.isdisjoint(re.findall(r'<VanhaVNR>(\d+)<', r))}
    others = [r for r, _ in numbered if id(r) not in wanted]
    wanted |= {id(r) for r in others[:max(0, register_check.MIN_VNRS + 500 - len({n for r, n in numbered if id(r) in wanted}))]}
    register.packages = [r for r, _ in numbered if id(r) in wanted]
    text = ''.join(register.packages)
    for kind, tag in (('products', 'Laakevalmiste'), ('substances', 'Laakeaine')):
        used = set(re.findall(f'{tag}-ref="([^"]+)"', text))
        setattr(register, kind, [r for r in getattr(register, kind) if re.search(r'id="([^"]+)"', r)[1] in used])
    data, facts = register.text().encode('utf-8'), seed / 'data/register/baseline.json'
    (seed / 'data/register/baseline.xml.xz').write_bytes(lzma.compress(data, preset=0))
    info = json.loads(facts.read_text(encoding='utf-8')) | {'sha256': hashlib.sha256(data).hexdigest(), 'vnr_count': len({altered.value(r, 'VNR-numero') for r in register.packages})}
    facts.write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
    return data


def release_of(data, year, number, start, end, change=lambda xml: xml):
    """A Kanta release with the content of another one, and its own number and days."""
    def renamed(xml):
        for tag, text in (('Versionumero', f'{year}.{number:03d}'), ('Alkupvm', start), ('Loppupvm', end)):
            xml, n = re.subn(f'<{tag}>[^<]*<'.encode(), f'<{tag}>{text}<'.encode(), xml, count=1)
            if not n:
                raise ValueError(f'the Kanta release has no {tag}')
        return change(xml)
    return altered.repacked(data, renamed)


class Shared:
    """What all worlds have in common: the first repository, the programs beside the job and the answers of the sources on a good day."""
    def __init__(self, source, folder):
        self.folder, self.bin, self.inject = folder, folder / 'bin', folder / 'inject'
        self.programs()
        seed = check_pages.stage(source, ROOT, folder / 'seed')
        self.register = small_register(seed)
        git('init', '-q', '-b', 'main', cwd=seed)
        git('add', '-A', cwd=seed)
        git('commit', '-qm', 'a', cwd=seed)
        self.origin = folder / 'first.git'
        git('clone', '-q', '--bare', seed, self.origin)
        self.newest = max((seed / 'data/snapshots').glob('????-??-??.txt'), key=lambda p: p.stem)
        self.day, self.rows = date.fromisoformat(self.newest.stem), rows_of(self.newest.read_bytes())
        self.seed = seed
        self.web, self.made, self.lock = {}, [], threading.Lock()
        self.releases(self.day + timedelta(1))

    def programs(self):
        """The programs that every step finds first: this Python, a `gh` without a network, and what is loaded into each Python program."""
        self.bin.mkdir()
        self.inject.mkdir()
        (self.inject / 'sitecustomize.py').write_text(INJECTED, encoding='utf-8')
        for name, script in (('python', f'exec {sys.executable} "$@"'), ('gh', 'echo "no network" >&2; exit 1')):
            (self.bin / name).write_text(f'#!/bin/sh\n{script}\n', encoding='utf-8')
            (self.bin / name).chmod(0o755)

    def register_of(self, day):
        """The register as Fimea makes it on `day`."""
        return re.sub(rb'(<Ajopvm>)\d{4}-\d\d-\d\d', rb'\g<1>' + day.isoformat().encode(), self.register, count=1)

    def good_day(self, day, rows, register=None):
        """The answers of a day on which all is well."""
        modified = {'Last-Modified': f'{day - timedelta(1):%a, %d %b %Y} 23:20:00 GMT'}
        name = json.loads((self.seed / 'data/source/register-file.json').read_text(encoding='utf-8'))['file']
        return {FIMEA + 'Shortages.txt': (200, modified, as_list(rows)), FIMEA + name: (200, modified, register or self.register_of(day)), **self.kanta(day)}

    def releases(self, day):
        """[(year, number, first day, last day, the file)]: the releases that are saved, and those that Kela will have published by `day`: two in a month, the next one
        ten days before it starts. A later one has the content of the last one that is saved."""
        with self.lock:  # the scenarios run side by side
            for e in json.loads((self.seed / 'data/kanta/manifest.json').read_text(encoding='utf-8')) if not self.made else ():
                self.made.append((*map(int, e['version'].split('.')), e['valid_from'], e['valid_to'], (self.seed / 'data/kanta' / e['file']).read_bytes()))
            while self.made[-1][3] < (day + timedelta(10)).isoformat():
                year, number, _, end, data = self.made[-1]
                first = date.fromisoformat(end) + timedelta(1)
                last = first.replace(day=14) if first.day < 15 else (first.replace(day=1) + timedelta(32)).replace(day=1) - timedelta(1)
                about = (first.year, number + 1 if first.year == year else 1, first.isoformat(), last.isoformat())
                self.made.append((*about, release_of(data, *about)))
            return list(self.made)

    def kanta(self, day, *more):
        """The releases as Kanta lists them, and `more`: (year, number, bytes)."""
        listed = [(y, n, data) for y, n, start, _, data in self.releases(day) if start <= (day + timedelta(10)).isoformat()][-5:] + list(more)
        out = {KANTA + 'files': json.dumps([{'year': y, 'ver': n} for y, n, _ in listed]).encode()}
        for y, n, data in listed:
            query = f'?year={y}&ver={n}'
            out[KANTA + 'download/version' + query] = data
            out[KANTA + 'download/version-hash' + query] = hashlib.sha512(data).hexdigest().encode()
        return out

    def next_rows(self, rows, day):
        """The list of the next day: what has reached its estimated end is gone, a few packages leave and a few come back."""
        kept = [r for r in rows if r[3] >= day.isoformat()]
        kept = [r for i, r in enumerate(kept) if i % 190 != 7]
        there = {r[0] for r in kept}
        older = sorted((self.seed / 'data/snapshots').glob('????-??-??.txt'))[-8].read_bytes()
        back = [r for r in rows_of(older) if r[0] not in there and r[3] >= (day + timedelta(20)).isoformat()][:4]
        return [[r[0], 'K', (day - timedelta(1)).isoformat(), r[3], day.isoformat(), day.isoformat(), r[6]] for r in back] + kept


# ---- The scenarios. Each yields (rule, message, example).
def at(day, clock_time='04:35'):
    return datetime.fromisoformat(f'{day}T{clock_time}').replace(tzinfo=timezone.utc)


def good_run(world, run, day, served, scenario):
    """What must be true of every run in which the list is good."""
    for name in run.failed():
        yield 'no-step-fails', f'{scenario}: the step "{name}" fails', run.tail(name)
    yield from list_is_kept(world, run, served, scenario, day)


def day_before(shared, world, day, rows):
    """The last job of the day before, which saves the new releases of Kela."""
    world.serve(**shared.good_day(day - timedelta(1), rows))
    run = world.run('archive.yml', 'kanta', at(day - timedelta(1), '21:25'))
    for name in run.failed():
        yield 'no-step-fails', f'the job for Kanta: the step "{name}" fails', run.tail(name)


def list_is_kept(world, run, served, scenario, day):
    if not run.succeeded:
        yield 'the-list-is-kept', f'{scenario}: the job fails', '; '.join(f'{n}: {run.tail(n)}' for n in run.failed())
    newest = max(f for f in world.files() if re.fullmatch(r'data/snapshots/\d{4}-\d\d-\d\d\.txt', f))
    if world.blob(newest) != served:
        yield 'the-list-is-kept', f'{scenario}: the list of the day is not in the repository as it was served', newest
    if json.loads(world.blob('data/source/last-check.json'))['last_checked'] != day.isoformat():
        yield 'the-list-is-kept', f'{scenario}: the date of the check is not stored', str(run.outcomes)


def run_of(shared, world, scenario, day, rows, time_of_day='04:35', **more):
    if time_of_day == '04:35':
        yield from day_before(shared, world, day, rows)
    world.serve(**{**shared.good_day(day, rows), **more})
    yield from good_run(world, world.run('archive.yml', 'archive', at(day, time_of_day)), day, as_list(rows), scenario)


def coming_days(shared, world):
    """Three runs on the next day, and a month that ends for a third of the list."""
    day = shared.day + timedelta(1)
    rows = shared.next_rows(shared.rows, day)
    yield from run_of(shared, world, 'an ordinary day', day, rows)
    yield from run_of(shared, world, 'a second run of the day with a changed list', day, rows[3:], '10:05')
    yield from run_of(shared, world, 'a third run of the day without a change', day, rows[3:], '15:35')
    last = (day.replace(day=1) + timedelta(32)).replace(day=1) - timedelta(1)
    if last <= day + timedelta(1):
        last = (last + timedelta(32)).replace(day=1) - timedelta(1)
    rows = [[*r[:3], last.isoformat(), *r[4:]] if i % 3 == 0 and r[2] <= last.isoformat() else r for i, r in enumerate(rows[3:]) if r[3] >= last.isoformat()]
    yield from run_of(shared, world, 'the last day of a month', last, rows)
    yield from run_of(shared, world, 'the day after a month in which a third of the estimates end', last + timedelta(1), [r for r in rows if r[3] != last.isoformat()])


def new_year(shared, world):
    """The first days of a year: the register of the old year goes on for some days, then there is a new file."""
    day = date(shared.day.year + 1, 1, 2)
    # An end that has passed is late information: Fimea takes such a notice off the list.
    rows = [[*r[:3], max(r[3], (day + timedelta(30 + i % 90)).isoformat()), *r[4:]] for i, r in enumerate(shared.rows)]
    yield from run_of(shared, world, 'the first days of a year, with no register of that year yet', day, rows)
    day += timedelta(1)
    yield from run_of(shared, world, 'the first register of a new year is there', day, rows[2:], **{f'{FIMEA}Perusrekisteri{day.year}.xml': shared.register_of(day)})
    yield from run_of(shared, world, 'the day after the first register of a new year', day + timedelta(1), rows[3:], **{f'{FIMEA}Perusrekisteri{day.year}.xml': shared.register_of(day + timedelta(1))})


def midnight(shared, world):
    """The same run twice: the second one goes past midnight after its first step."""
    day = shared.day + timedelta(1)
    rows = shared.next_rows(shared.rows, day)
    world.serve(**shared.good_day(day, rows))
    before, trees = world.files(), []
    first = git('rev-parse', 'main', cwd=world.origin).strip()
    # 21:50 and 22:10 UTC are two days in Finland, also in summer time (20:50 and 21:10 are, then).
    summer = at(day, '12:00').astimezone(HELSINKI).utcoffset() == timedelta(hours=3)
    start, late = (('20:50', '21:10') if summer else ('21:50', '22:10'))
    for after in (at(day, start) + timedelta(minutes=5), at(day, late)):
        git('update-ref', 'refs/heads/main', first, cwd=world.origin)
        run = world.run('archive.yml', 'archive', at(day, start), late=after)
        trees.append((run, world.files(), {f: world.blob(f) for f in world.files() if f not in before or world.files()[f] != before[f]}))
    (_, plain, _), (run, crossed, _) = trees
    for name in sorted(plain.keys() | crossed.keys()):
        if plain.get(name) != crossed.get(name) and 'superseded' not in name:
            yield 'one-day-for-a-run', f'a run past midnight stores something else in {re.sub(r"[0-9]{4}-[0-9]{2}(-[0-9]{2})?", "DAY", name)}', f'{name}: {plain.get(name)} and {crossed.get(name)}; failed steps: {run.failed()}'


def bad_lists(shared, world):
    """Lists that must be refused: the first step fails and nothing is pushed."""
    day = shared.day + timedelta(1)
    rows = shared.next_rows(shared.rows, day)
    good, lines = as_list(rows), as_list(rows).split(b'\r\n')
    change = lambda column, value: as_list([[*rows[0][:column], value, *rows[0][column + 1:]], *rows[1:]])
    modified = {'Last-Modified': f'{day - timedelta(1):%a, %d %b %Y} 23:20:00 GMT'}
    cases = {
        'the connection breaks halfway': (200, {**modified, 'Content-Length': str(len(good))}, good[:len(good) // 2]),
        'it is cut in the middle of a line': good[:len(good) // 2 + 7],
        'it is cut at the end of a line': b'\r\n'.join(lines[:len(lines) // 2]) + b'\r\n',
        'its last packages are missing': b'\r\n'.join(lines[:-31]) + b'\r\n',
        'one package in ten is missing': as_list([r for i, r in enumerate(rows) if i % 10 != 5]),
        'it is older than the saved list': (200, {'Last-Modified': f'{day - timedelta(9):%a, %d %b %Y} 23:20:00 GMT'}, good),
        'it is there twice': good + b'\r\n'.join(lines[1:]),
        'a row is there twice': b'\r\n'.join([*lines[:-1], lines[1]]) + b'\r\n',
        'it is an error page': b'<!doctype html><html><body>Service unavailable</body></html>\n' * 300,
        'it is empty': b'', 'it has only a header': lines[0] + b'\r\n',
        'a column is gone': b'\r\n'.join(line.rsplit(b';', 1)[0] for line in lines[:-1]) + b'\r\n',
        'a column is new': b'\r\n'.join(line + b';"x"' for line in lines[:-1]) + b'\r\n',
        'the server fails': (503, {}, b'busy'), 'the address is gone': (404, {}, b'gone'),
        **{f'a package number is {what}': change(0, value) for what, value in {'empty': '', 'too short': '12345', 'too long': '1234567', 'with a letter': '12345a', 'in other digits': '１２３４５６', 'with a space': '123 456'}.items()},
        **{f'a status is {value or "empty"}': change(1, value) for value in ('', 'X', 'k', 'P')},
        **{f'the column {name} has {value or "nothing"}': change(column, value) for column, name in ((2, 'UnavailableFrom'), (3, 'EndingDate'), (4, 'DateOfTheNotification')) for value in ('', '2026-02-30', '31.12.2026')},
    }
    before = world.files()
    for what, answer in cases.items():
        world.serve(**{**shared.good_day(day, rows), FIMEA + 'Shortages.txt': answer})
        run = world.run('archive.yml', 'archive', at(day), until='Check and archive source')
        if run.succeeded or git('status', '--porcelain', '--', 'data', cwd=run.work).strip():
            yield 'bad-list-refused', f'a list is taken although {what}', str(run.outcomes)
        shutil.rmtree(run.work)
    if world.files() != before:
        yield 'bad-list-refused', 'something is pushed from a list that was refused', ''


def failing_sources(shared, world, name, answers):
    """Every other source fails in one way: the list is kept all the same."""
    day = shared.day + timedelta(1)
    rows = shared.next_rows(shared.rows, day)
    world.serve(**{**shared.good_day(day, rows), **answers(shared, day)})
    run = world.run('archive.yml', 'archive', at(day))
    yield from list_is_kept(world, run, as_list(rows), name, day)
    after = world.run('archive.yml', 'kanta', at(day, '04:55'))
    if not after.succeeded:
        yield 'the-list-is-kept', f'{name}: the job for Kanta fails', '; '.join(f'{n}: {after.tail(n)}' for n in after.failed())
    # The next run of the day has what this one saved, also a release that cannot be used.
    again = world.run('archive.yml', 'archive', at(day, '10:05'))
    yield from list_is_kept(world, again, as_list(rows), f'{name}, the next run', day)
    if (status := again.steps.get('kanta_check', {}).get('outputs', {}).get('status')) != 'pass':
        yield 'an-older-release-is-used', f'{name}: the release that covers the day is not used', f'{status}: {again.tail("Check the Kanta release for pack sizes")}'


REGISTER = FIMEA + 'Perusrekisteri{}.xml'


def register_answers(answer):
    def of(shared, day):
        good = shared.good_day(day, [])
        address = next(a for a in good if a.startswith(FIMEA) and a.endswith('.xml'))
        return {address: answer(good[address])}
    return of


def new_release(shared, day, change=lambda data: data, content=lambda xml: xml):
    """A release that says it is valid on `day`, with a number after all the others. The older one that covers the day must be used when this one cannot be."""
    released = shared.releases(day)
    start, end, data = next(r[2:] for r in released if r[2] <= day.isoformat() <= r[3])
    year, number = released[-1][0], released[-1][1] + 1
    return shared.kanta(day, (year, number, change(release_of(data, year, number, start, end, content))))


def half(tag):
    """A file that can be read well and has every second record only."""
    def cut(xml):
        count = itertools.count()
        return re.sub(rf'<{tag}\b.*?</{tag}>\s*'.encode(), lambda m: m[0] if next(count) % 2 else b'', xml, flags=re.S)
    return cut


SOURCES = {
    'the register does not answer': register_answers(lambda good: (503, {}, b'busy')),
    'the register is cut': register_answers(lambda good: (200, {}, good[2][:len(good[2]) // 2])),
    'the register is an error page': register_answers(lambda good: (200, {}, b'<!doctype html><html><body>busy</body></html>' * 40000)),
    'the register has half of its packages': register_answers(lambda good: (200, {}, half('Pakkaus')(good[2]))),
    'Kanta does not answer': lambda shared, day: {a: (503, {}, b'busy') for a in shared.kanta(day)},
    'a new Kanta release is not a zip file': lambda shared, day: new_release(shared, day, change=lambda data: b'<html>' + data[:5000]),
    'a new Kanta release has lost a field': lambda shared, day: new_release(shared, day, content=lambda xml: xml.replace(b'Substituutiokoodi', b'Koodi')),
    'a new Kanta release has half of its packages': lambda shared, day: new_release(shared, day, content=half('Laakepakkaus')),
}


def stopped_writes(shared, world):
    """Each step that takes a short time is stopped in the middle of each of its writes. The files of data/ are then as before or as after a whole run."""
    day = shared.day + timedelta(1)
    rows = shared.next_rows(shared.rows, day)
    world.serve(**shared.good_day(day, rows))
    start = git('rev-parse', 'main', cwd=world.origin).strip()
    def state(folder):
        return {p.relative_to(folder).as_posix(): p.read_bytes() for p in (folder / 'data').rglob('*') if p.is_file() and not p.name.startswith('.') and p.suffix != '.tmp' and p.name != 'register.xml' and 'source/register' not in p.as_posix()}
    steps = {'Check and archive source': 'python scripts/archive.py', 'Record daily ledger': 'python scripts/ledger.py', 'Record daily counts': 'python scripts/counts.py', 'Record the date of the successful check': 'python scripts/check_date.py'}
    # What each step finds: the folder of a whole run just before the step.
    whole = world.run('archive.yml', 'archive', at(day), until='Check age of the source files', before=lambda name, work: name in steps and shutil.copytree(work, world.folder / 'before' / name))
    after = state(whole.work)
    for name in steps:
        if name not in whole.outcomes:
            yield 'whole-files', f'the step "{name}" is not in the workflow any more: name another one in checks/daily.py', str(list(whole.outcomes))
            continue
        for number in range(1, 9):
            folder = world.folder / 'stopped'
            shutil.rmtree(folder, ignore_errors=True)
            shutil.copytree(world.folder / 'before' / name, folder)
            before = state(folder)
            step = {'run': steps[name], 'env': {'TZ': 'Europe/Helsinki', 'LEDGER_DAY': day.isoformat(), 'CHECK_DAY': day.isoformat()}}
            outcome, _, log = world.script(step, folder, world.folder / 'home', at(day), {'job': {'failed': False}}, number)
            for path, data in state(folder).items():
                if data not in (before.get(path), after.get(path)):
                    yield 'whole-files', f'"{name}", when it is stopped, leaves a part of {re.sub(r"[0-9]{4}-[0-9]{2}(-[0-9]{2})?", "DAY", path)}', f'write {number}: {len(data)} bytes of {path}'
            if 'STOPPED in a write' not in log:
                if outcome != 'success' or number == 1:
                    yield 'whole-files', f'"{name}" fails without being stopped, or writes nothing: this check does not see its writes', log.strip()[-300:]
                break
    assert git('rev-parse', 'main', cwd=world.origin).strip() == start


def broken_page_module(shared, world):
    """Every module that makes pages fails when it is loaded: the list and the register of the day are saved all the same."""
    work = world.folder / 'broken'
    git('clone', '-q', world.origin, work)
    pages = [p for p in sorted((work / 'scripts').glob('*.py')) if re.search(r"</[a-z]|['\"/]site['\"/]", p.read_text(encoding='utf-8'))]
    if len(pages) < 5:
        yield 'pages-stop-nothing', 'the modules that make pages are not found any more: correct the rule in checks/daily.py', str([p.name for p in pages])
    for path in pages:
        path.write_text('raise RuntimeError("a fault in a page module")\n', encoding='utf-8')
    git('commit', '-qam', 'b', cwd=work)
    git('push', '-q', 'origin', 'HEAD:main', cwd=work)
    day = shared.day + timedelta(1)
    rows = shared.next_rows(shared.rows, day)
    world.serve(**shared.good_day(day, rows))
    run = world.run('archive.yml', 'archive', at(day))
    if f'data/snapshots/{day}.txt' not in world.files():
        yield 'pages-stop-nothing', 'a fault in a module that makes pages stops the list of the day', '; '.join(f'{n}: {run.tail(n)}' for n in run.failed())
    if run.steps['register']['outputs'].get('register_status') != 'ok':
        yield 'pages-stop-nothing', 'a fault in a module that makes pages stops the register of the day', run.tail('Record impact triage counts')


# ---- The hosts
class Page(HTMLParser):
    """The links of a page, and what it says about its own address."""
    def __init__(self, text):
        super().__init__()
        self.links, self.own, self.base = [], [], None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'base':
            self.base = a.get('href')
        elif tag == 'link' and a.get('rel') == 'canonical':
            self.own.append(a['href'])
        elif tag == 'meta' and a.get('property') in ('og:url', 'og:image'):
            self.own.append(a['content'])
        else:
            self.links += [a[k] for k in ('href', 'src') if a.get(k)]


def is_file(site, path):
    """Whether a host has something at the path: a file, a page without its .html, or a folder with an index."""
    path = unquote(path)
    return any((site / x).is_file() for x in ([path] if path and not path.endswith('/') else []) + [f'{path}index.html', f'{path}.html'])


def judge_host(site, folder, name, stored, may_be_unknown):
    """`folder` is where the host serves the site from, `stored` the date of the last check that the repository has."""
    root = f'https://host.example{folder}'
    hosts = {}
    for path in sorted(site.rglob('*.html')):
        relative = path.relative_to(site).as_posix()
        page = Page(path.read_text(encoding='utf-8'))
        for address in page.own:
            hosts.setdefault(urlsplit(address).netloc, relative)
            if not is_file(site, urlsplit(address).path.lstrip('/')):
                yield 'links-lead-somewhere', f'{name}: a page gives an address of its own that is not there', f'{relative}: {address}'
        # The page for a missing address is shown at any depth.
        for seen_at in ([root + relative] if relative != '404.html' else [root + '404', root + 'a/b/c']):
            for link in page.links:
                if link.startswith('#'):
                    continue  # a place on the page itself
                target = urlsplit(urljoin(urljoin(seen_at, page.base or ''), link))
                if target.scheme in ('http', 'https') and target.netloc == 'host.example' and not (target.path.startswith(folder) and is_file(site, target.path[len(folder):])):
                    kind = 'the page for a missing address has' if relative == '404.html' else 'a page has'
                    yield 'links-lead-somewhere', f'{name}: {kind} a link to a file that is not there', f'{relative} seen at {seen_at}: {link}'
    for path in (p for p in site.rglob('*') if p.suffix == '.xml' or p.name in ('robots.txt', 'critical-feed.json')):
        text = path.read_text(encoding='utf-8')
        # The id of an entry in a feed is a name that never changes, not an address.
        for address in re.findall(r'https://[\w.-]+\.(?:pages\.dev|github\.io)[^\s"<]*', re.sub(r'<(id|guid)\b.*?</\1>|"id": *"[^"]*"', '', text)):
            hosts.setdefault(urlsplit(address).netloc, path.name)
            if not is_file(site, urlsplit(address).path.lstrip('/')):
                yield 'links-lead-somewhere', f'{name}: {path.name} has an address that is not there', address
    if len(hosts) > 1:
        yield 'one-host', f'{name}: the pages, feeds and the sitemap name more than one host', str(hosts)
    dates = {}
    for path in site.rglob('*.json'):
        for m in re.finditer(r'"last_checked": *(null|"[^"]*")', path.read_text(encoding='utf-8')):
            dates.setdefault(m[1].strip('"'), path.relative_to(site).as_posix())
    allowed = {stored, 'null'} if may_be_unknown else {stored}
    if not dates or dates.keys() - allowed:
        yield 'check-date', f'{name}: the date of the last check is not the stored one' + (' and not unknown' if may_be_unknown else ''), f'stored: {stored}, shown: {dates}'


def both_hosts(shared, world):
    """The site as each host builds it, four days after the last check. The look-up of the check date fails on GitHub, and Cloudflare has only the repository."""
    day, stored = shared.day + timedelta(1), (shared.day - timedelta(3)).isoformat()
    work = world.folder / 'seed'
    git('clone', '-q', world.origin, work)
    (work / 'data/source/last-check.json').write_text(json.dumps({'last_checked': stored}, indent=2) + '\n', encoding='utf-8')
    # The programs of the checkout itself say what counts as documentation.
    code = 'import sys; sys.path.insert(0, "scripts"); import docs_only; print("\\n".join(p for p in sys.stdin.read().splitlines() if docs_only.is_docs_path(p)))'
    folders = {p.parent.relative_to(work).as_posix() for p in work.rglob('*') if p.is_file() and '.git' not in p.parts}
    asked = '\n'.join(sorted((f'{f}/' if f != '.' else '') + 'NOTES.md' for f in folders))
    done = subprocess.run([sys.executable, '-c', code], cwd=work, input=asked, capture_output=True, text=True, check=True)
    git('add', '-A', cwd=work)
    git('commit', '-qm', 'c', cwd=work)
    git('push', '-q', 'origin', 'HEAD:main', cwd=work)
    world.serve(**shared.good_day(day, shared.rows))

    def github():
        run = world.run('pages.yml', 'build', at(day, '04:55'))
        return run.work / 'site', '; '.join(f'{n}: {run.tail(n)}' for n in run.failed())

    def cloudflare():
        for name in done.stdout.splitlines():
            (work / name).write_text('# Notes\n', encoding='utf-8')
        step = {'run': 'python scripts/fetch_register.py && python scripts/build.py'}
        outcome, _, log = world.script(step, work, world.folder / 'home', at(day, '04:55'), {'job': {'failed': False}}, None)
        return work / 'site', '' if outcome == 'success' else log.strip()[-400:]

    with ThreadPoolExecutor() as pool:
        built = [x.result() for x in [pool.submit(github), pool.submit(cloudflare)]]
    for (site, error), folder, name in zip(built, ('/shortage-radar/', '/'), ('GitHub Pages', 'Cloudflare Pages')):
        if error:
            yield 'site-builds', f'{name}: the site does not build', error
        else:
            yield from judge_host(site, folder, name, stored, may_be_unknown=name == 'GitHub Pages')
    if not any(error for _, error in built):
        names = [{p.relative_to(site).as_posix() for p in site.rglob('*') if p.is_file()} for site, _ in built]
        if names[0] != names[1]:
            yield 'one-site', 'the two hosts do not have the same files (Cloudflare had a text file in each folder that counts as documentation)', str(sorted(names[0] ^ names[1])[:8])


SCENARIOS = {
    'coming days': coming_days, 'new year': new_year, 'midnight': midnight, 'bad lists': bad_lists, 'stopped writes': stopped_writes, 'broken page module': broken_page_module, 'both hosts': both_hosts,
    **{name: lambda shared, world, name=name, answers=answers: failing_sources(shared, world, name, answers) for name, answers in SOURCES.items()},
}


def findings(source, only=()):
    with tempfile.TemporaryDirectory(prefix='daily-') as folder:
        shared = Shared(source, Path(folder))
        server = ThreadingHTTPServer(('127.0.0.1', 0), Web)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        clock.environment('later', shared.folder)  # compiles the library once

        def one(name):
            start = monotonic()
            world = World(shared.folder / re.sub(r'\W', '-', name), shared.origin, server.server_port, shared)
            out = list(dict.fromkeys(SCENARIOS[name](shared, world)))
            print(f'  {name}: {monotonic() - start:.0f} s, {len(out)} findings', flush=True)
            return [known.Finding('daily', 'the daily job', rule, message, example) for rule, message, example in out]
        try:
            with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
                found = [f for result in pool.map(one, only or SCENARIOS) for f in result]
        finally:
            server.shutdown()
    return list({f.key: f for f in reversed(found)}.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=ROOT, help='the checkout to check')
    parser.add_argument('--base', type=Path, help='a checkout of the base: a fault that it has too on the same data is not new')
    parser.add_argument('--only', help=f'some of the scenarios, with commas: {", ".join(SCENARIOS)}')
    known.add_part(parser)
    known.add_options(parser)
    args = parser.parse_args()
    only = known.part_of(known.some_of({name: name for name in SCENARIOS}, args), args)
    of_base = (lambda: findings(args.base.resolve(), only)) if args.base else None
    return known.report_data(findings(args.root.resolve(), only), ['daily'], of_base, args.add_known, args.forget_fixed)


if __name__ == '__main__':
    sys.exit(main())
