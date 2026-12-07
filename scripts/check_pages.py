"""Open every built page in Chromium and run the two page checks: layout (check_layout.py) and nothing lost (check_elements.py).

    python scripts/check_pages.py --build --base ../base    build both checkouts and compare the pages with the base branch's
    python scripts/check_pages.py --base ../base            the same on sites that are already built
    python scripts/check_pages.py                           list every layout fault of site/
    python scripts/check_pages.py --shard 1/4 ...    one part of the pages (CI runs the parts side by side)

--build copies each checkout's code into a temporary folder, gives both copies this checkout's data/ folder and builds both as of the date
of the newest capture or source check in it, so the two sites differ only by the code. Every page is opened in Finnish and English. Pages that show one package, group or search get one example of each kind of case. The
browser's clock is set to the date of the data, so a build gives the same pages on any day; some pages are opened once more a month later,
when the old-data warnings show. Exit code 1 when a check fails. Needs Playwright with Chromium (version in .github/workflows/test.yml).
"""
import argparse
import asyncio
import functools
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

import check_elements
import check_layout

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = 'design-checks/removed-allowed.json'
FOLLOW_KEY = 'sr-follow-v1'
LANGS = ('en', 'fi')
PARALLEL = 8
# The questions of the research page are panels behind a menu: only the one named by the address is shown, so each has its own visit.
RESEARCH_MENU = re.compile(r"\{key: '\w+', id: '([a-z-]+)'")
RESEARCH_SCRIPT = re.compile(r'<script src="([^"]*research\.[0-9a-f]{10}\.js)"')
STALE_PAGES = ('index.html', 'professionals.html', 'shortages.html', 'trends.html', 'critical.html', 'about.html')


def read_json(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


# Run a build as of a given day: noon UTC of that day is "now" for everything the build does.
FROZEN = """
import datetime as dt, runpy, sys
at = dt.datetime.fromisoformat(sys.argv[1]).replace(hour=12, tzinfo=dt.timezone.utc)
class Day(dt.date):
    today = classmethod(lambda cls: cls(at.year, at.month, at.day))
class Moment(dt.datetime):
    now = classmethod(lambda cls, tz=None: cls.fromtimestamp(at.timestamp(), tz))
dt.date, dt.datetime = Day, Moment
sys.path.insert(0, 'scripts')
sys.argv = ['scripts/build.py']
runpy.run_path('scripts/build.py', run_name='__main__')
"""


def files_of(checkout, *paths):
    """The files of a git checkout that are its own: tracked or not yet added, never the ignored build output."""
    out = subprocess.run(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard', '--', *paths], cwd=checkout, capture_output=True, check=True)
    return [name for name in out.stdout.decode('utf-8').split('\0') if name and (checkout / name).is_file()]


def stage(code_root, data_root, destination):
    """A copy to build in: the code of `code_root` with the data/ folder of `data_root`."""
    for source, names in ((code_root, [n for n in files_of(code_root) if not n.startswith('data/')]), (data_root, files_of(data_root, 'data'))):
        for name in names:
            (destination / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, destination / name)
    return destination


def build_day(root):
    """The day both sites are built as of: the newest capture or source check in `root`'s data. (An earlier day would make the build refuse
    the check date as a date in the future.)"""
    checked = (read_json(root / 'data/source/last-check.json') or {}).get('last_checked') or ''
    return max(checked, *(p.stem for p in (root / 'data/snapshots').rglob('????-??-??.txt')))


def build(root):
    """Build a staged copy's site with its own code. The register is the committed copy, so no network is needed."""
    source = root / 'data/source'
    if not (source / 'register.xml').exists():
        with lzma.open(root / 'data/register/baseline.xml.xz') as packed, (source / 'register.xml').open('wb') as target:
            shutil.copyfileobj(packed, target)
        facts = read_json(root / 'data/register/baseline.json')
        (source / 'register-metadata.json').write_text(json.dumps({k: facts[k] for k in ('register_last_modified', 'register_date', 'register_file')}), encoding='utf-8')
    environment = {k: v for k, v in os.environ.items() if k not in ('LAST_CHECKED', 'LEDGER_DAY', 'SITE_PATH')}
    subprocess.run([sys.executable, '-c', FROZEN, build_day(root)], cwd=root, check=True, env=dict(environment, PREVIOUS_SITE_URL=''))


def samples(site):
    """(addresses, follow list) for the pages that show what their address or the device says: one of each kind of case in the data."""
    current = (read_json(site / 'current.json') or {}).get('events', [])
    removed = (read_json(site / 'removed.json') or {}).get('events', [])
    if not current:
        return [], None
    cases = {}
    for e in sorted(current, key=lambda e: e['NordicArticleNumber']):
        cases.setdefault((e.get('impact'), e.get('Valid'), e.get('alternative_pack_size')), e)
    longest = max(current, key=lambda e: (len(e.get('name', '') + e.get('substances', '')), e['NordicArticleNumber']))
    vnrs = [e['NordicArticleNumber'] for e in (*cases.values(), longest)] + sorted(r['NordicArticleNumber'] for r in removed)[:1] + ['000000']
    out = [f'medicine.html?vnr={v}' for v in dict.fromkeys(vnrs)]
    out += [f'medicines.html?id={m}' for m in sorted({e['medicine_page'] for e in current if e.get('medicine_page')})[:2]]
    groups = {}
    for e in cases.values():
        if e.get('substitution_group') and e.get('impact') != 'vet':
            groups.setdefault(e.get('impact'), e['substitution_group'])
    out += [f'group.html?g={quote(g)}' for g in dict.fromkeys(groups.values())]
    listed = {e.get('name') for e in (*current, *removed)}
    never = next((n.split('|')[0] for n in (read_json(site / 'names.json') or {}).get('names', []) if n.split('|')[0] not in listed and n[:1].isalpha()), None)
    out += [f'index.html?q={quote(q)}' for q in (longest.get('name'), never, 'zzzzzz') if q]
    out += ['shortages.html?impact=no_alternative', 'shortages.html?q=zzzzzz']
    snapshot = read_json(site / 'current.json')['snapshot_date']
    follow = [{'vnr': v, 'listed': True, 'end': None, 'seen': snapshot, 'since': snapshot} for v in dict.fromkeys(
        [current[0]['NordicArticleNumber'], longest['NordicArticleNumber'], *[r['NordicArticleNumber'] for r in removed[:1]]])]
    return out, json.dumps({'v': 1, 'items': follow, 'pending': []})


def research_questions(site):
    """The addresses of the research questions, as the built research page's menu offers them: the ids in the script that the page loads
    (research.html names it, with its content hash). A question added to that menu is visited without a change here."""
    page = site / 'research.html'
    script = RESEARCH_SCRIPT.search(page.read_text(encoding='utf-8')) if page.exists() else None
    ids = RESEARCH_MENU.findall((site / script.group(1)).read_text(encoding='utf-8')) if script else []
    if not ids:
        raise RuntimeError('the built research page names no questions: its menu is not in the script it loads')
    return [f'research.html#{i}' for i in dict.fromkeys(ids)]


def visits(site):
    """[(address, scenario)]: every built page, the sample addresses, the research questions, the old-data day and the dialog."""
    built = sorted(p.relative_to(site).as_posix() for p in [*site.glob('*.html'), *site.glob('laake/*.html')])
    extra, _ = samples(site)
    panels = research_questions(site) if 'research.html' in built else []
    out = [(a, '') for a in (*built, *panels, *extra)]
    out += [(a, 'month-later') for a in (*STALE_PAGES, *[a for a in built if a.startswith('laake/')], *extra[:1]) if a in built or a in extra]
    out += [(a, 'dialog') for a in extra if a.startswith('medicine.html')][:1]
    return out


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # many pages ask at once; the default of 5 drops connections


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(folder):
    server = Server(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


async def settle(page, pending, errors):
    """Wait until the page script has run, nothing is loading and the fonts are in."""
    try:
        await page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=15000)
    except Exception:
        errors.append('the page script did not start')
    quiet = 0
    for _ in range(400):
        quiet = 0 if pending else quiet + 1
        if quiet >= 4:
            break
        await page.wait_for_timeout(25)
    await page.evaluate('document.fonts.ready.then(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))))')


async def open_page(browser, base_url, address, scenario, lang, width, follow, snapshot):
    """(context, page, load faults). Every view has its own browser context, so what one page stores cannot change another."""
    context = await browser.new_context(reduced_motion='reduce', viewport={'width': width, 'height': check_layout.HEIGHT})
    await context.add_init_script(f"try {{ localStorage.setItem('language', {json.dumps(lang)}); localStorage.setItem({json.dumps(FOLLOW_KEY)}, {json.dumps(follow or '')}) }} catch (_) {{}}")
    if snapshot:
        day = datetime.fromisoformat(snapshot).replace(hour=12, tzinfo=timezone.utc)
        await context.clock.set_fixed_time(day + timedelta(days=30 if scenario == 'month-later' else 0))
    page, pending, errors = await context.new_page(), set(), []
    page.on('request', lambda r: pending.add(r))
    page.on('requestfinished', lambda r: pending.discard(r))
    page.on('requestfailed', lambda r: pending.discard(r))
    page.on('pageerror', lambda error: errors.append(f'script error: {error}'))
    await page.goto(base_url + address, wait_until='load')
    await settle(page, pending, errors)
    if scenario == 'dialog' and await page.locator('#pharm-btn').count():
        await page.click('#pharm-btn')
        await settle(page, pending, errors)
    return context, page, errors


OPEN_FOLDS = "() => document.querySelectorAll('details').forEach(d => { d.open = true; })"


async def run_site(browser, site, todo, follow, snapshot):
    """Open every visit. Returns ({(address, scenario, lang, width): collected elements}, layout faults)."""
    server = serve(site)
    base_url = f'http://127.0.0.1:{server.server_port}/'
    elements, faults = {}, []
    jobs = asyncio.Queue()
    for address, scenario in todo:
        for lang in LANGS:
            for load_width, widths in check_layout.LOADS:
                jobs.put_nowait((address, scenario, lang, load_width, widths))
    probe = check_layout.probe_script()

    async def worker():
        while not jobs.empty():
            address, scenario, lang, load_width, widths = jobs.get_nowait()
            name = f'{address} [{scenario}]' if scenario else address
            if not (site / (urlsplit(address).path or 'index.html')).is_file():
                continue
            context, page, errors = await open_page(browser, base_url, address, scenario, lang, load_width, follow, snapshot)
            faults.extend({'rule': 'page-error', 'element': f'page: {e[:120]}', 'value': 0, 'text': e[:120], 'address': name, 'lang': lang, 'width': load_width} for e in errors)
            if load_width == max(check_layout.WIDTHS):
                # The first screen is the page as it loads, before the folds are opened.
                first = check_layout.judge(await page.evaluate(probe), name, lang, load_width)
                faults.extend(f for f in first if f['rule'] == 'empty-first-screen')
            await page.evaluate(OPEN_FOLDS)
            elements[address, scenario, lang, load_width] = await page.evaluate(check_elements.COLLECT, check_elements.arguments())
            for width in widths:
                if width != load_width:
                    await page.set_viewport_size({'width': width, 'height': check_layout.HEIGHT})
                    # The trends chart is drawn again a moment after a resize.
                    await page.wait_for_timeout(250 if address.startswith('trends') else 20)
                faults.extend(f for f in check_layout.judge(await page.evaluate(probe), name, lang, width) if f['rule'] != 'empty-first-screen')
            await context.close()

    try:
        await asyncio.gather(*(worker() for _ in range(PARALLEL)))
    finally:
        server.shutdown()
    return elements, faults


def losses(base, head):
    out = []
    for (address, scenario, lang, width), before in sorted(base.items()):
        name = f'{address} [{scenario}]' if scenario else address
        after = head.get((address, scenario, lang, width))
        found = [('page', name, 1)] if after is None else check_elements.missing(before, after)
        out += [{'address': name, 'lang': lang, 'width': width, 'kind': kind, 'text': text} for kind, text, _ in found]
    return out


def shard_of(todo, shard):
    """The part `shard` = (number from 1, count) of the visits. The parts share nothing and together are all of them."""
    number, count = shard
    return todo[number - 1::count]


async def check(root, base_root, shard=(1, 1)):
    from playwright.async_api import async_playwright
    site = root / 'site'
    base_site = base_root and base_root / 'site'
    base_visits = visits(base_site) if base_root else []
    if base_root and not base_visits:
        raise SystemExit(f'no pages in {base_site}: build the base branch first')
    # The base's addresses are also opened here, so a page whose address the data no longer names is still compared.
    todo = shard_of(list(dict.fromkeys([*visits(site), *base_visits])), shard)
    if not todo:
        raise SystemExit(f'no pages in {site}: build it first')
    _, follow = samples(site)
    source = read_json(site / 'source.json') or {}
    snapshot = max(source.get('snapshot_date') or '', source.get('last_checked') or '') or None  # the browser's "today"
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        started = time.monotonic()
        head, faults = await run_site(browser, site, todo, follow, snapshot)
        print(f'{len(todo)} visits in {len(LANGS)} languages at widths {", ".join(map(str, check_layout.WIDTHS))}: {time.monotonic() - started:.0f} s')
        base, base_faults = {}, []
        if base_root:
            started = time.monotonic()
            base, base_faults = await run_site(browser, base_site, todo, follow, snapshot)
            print(f'The same on the base: {time.monotonic() - started:.0f} s')
        new = check_layout.compare(faults, base_faults)
        print(f'\nLayout: {len(new)} fault counts above the base; {len(faults)} faults here, {len(base_faults)} on the base')
        for line in check_layout.report(new):
            print('  ' + line)
        failed = bool(new)
        if base_root:
            entries = check_elements.new_entries(read_json(root / ALLOWED, []), read_json(base_root / ALLOWED, []))
            lost = losses(base, head)
            bad, spare = check_elements.judge(lost, entries)
            print(f'\nNothing lost: {len(base)} base page views compared; {len(bad)} losses, {len(lost) - len(bad)} allowed ({ALLOWED})')
            for line in check_elements.report(bad):
                print('  ' + line)
            for entry in spare if shard[1] == 1 else []:
                print(f'  note: this new allow-list entry matches nothing: {entry}')
            failed |= bool(bad)
        await browser.close()
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=ROOT, help='checkout to check')
    parser.add_argument('--base', type=Path, help='checkout of the base branch')
    parser.add_argument('--build', action='store_true', help='build both in temporary copies, from the data of --root')
    parser.add_argument('--shard', default=(1, 1), type=lambda s: tuple(int(x) for x in s.split('/')), help='check one part of the pages, e.g. 1/4')
    args = parser.parse_args(argv)
    if len(args.shard) != 2 or not 1 <= args.shard[0] <= args.shard[1]:
        parser.error('--shard is NUMBER/COUNT, e.g. 1/4')
    root, base = args.root.resolve(), args.base and args.base.resolve()
    if not args.build:
        return asyncio.run(check(root, base, args.shard))
    with tempfile.TemporaryDirectory(prefix='page-checks-', ignore_cleanup_errors=True) as folder:
        staged = {source: stage(source, root, Path(folder) / name) for name, source in (('head', root), ('base', base)) if source}
        with ThreadPoolExecutor() as pool:  # separate folders, so the two builds can run at the same time
            list(pool.map(build, staged.values()))
        return asyncio.run(check(staged[root], base and staged[base], args.shard))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
