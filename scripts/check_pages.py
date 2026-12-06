"""Open every built page in Chromium and run the two page checks: layout (check_layout.py) and nothing lost (check_elements.py).

    python scripts/check_pages.py                    layout of site/
    python scripts/check_pages.py --base ../base     also compare with the pages built in ../base (a checkout of the base branch)
    python scripts/check_pages.py --build ...        build the pages first, from the repository's own data (no download)

Every page is opened in Finnish and English. Pages that show one package, group or search get one example of each kind of case. The
browser's clock is set to the date of the data, so a build gives the same pages on any day; some pages are opened once more a month later,
when the old-data warnings show. Exit code 1 when a check fails. Needs Playwright with Chromium (version in .github/workflows/test.yml).
"""
import argparse
import asyncio
import functools
import json
import lzma
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

import check_elements
import check_layout

ROOT = Path(__file__).resolve().parents[1]
KNOWN = 'design-checks/layout-known.json'
ALLOWED = 'design-checks/removed-allowed.json'
FOLLOW_KEY = 'sr-follow-v1'
LANGS = ('en', 'fi')
PARALLEL = 8
STALE_PAGES = ('index.html', 'professionals.html', 'shortages.html', 'trends.html', 'critical.html', 'about.html')


def read_json(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def build(root):
    """Build `root`'s site with its own code and data. Without a downloaded register the committed copy is used, so no network is needed."""
    source = root / 'data/source'
    if not (source / 'register.xml').exists():
        with lzma.open(root / 'data/register/baseline.xml.xz') as packed, (source / 'register.xml').open('wb') as target:
            shutil.copyfileobj(packed, target)
        facts = read_json(root / 'data/register/baseline.json')
        (source / 'register-metadata.json').write_text(json.dumps({k: facts[k] for k in ('register_last_modified', 'register_date', 'register_file')}), encoding='utf-8')
    subprocess.run([sys.executable, 'scripts/build.py'], cwd=root, check=True, env=dict(os.environ, PREVIOUS_SITE_URL=''))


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


def visits(site):
    """[(address, scenario)]: every built page, the sample addresses, the old-data day and the dialog."""
    built = sorted(p.relative_to(site).as_posix() for p in [*site.glob('*.html'), *site.glob('laake/*.html')])
    extra, _ = samples(site)
    out = [(a, '') for a in (*built, *extra)]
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


async def open_page(context, base_url, address, scenario):
    """(page, load faults)."""
    page, pending, errors = await context.new_page(), set(), []
    page.on('request', lambda r: pending.add(r))
    page.on('requestfinished', lambda r: pending.discard(r))
    page.on('requestfailed', lambda r: pending.discard(r))
    page.on('pageerror', lambda error: errors.append(f'script error: {error}'))
    width = context.load_width
    await page.set_viewport_size({'width': width, 'height': check_layout.HEIGHT})
    await page.goto(base_url + address, wait_until='load')
    await settle(page, pending, errors)
    if scenario == 'dialog' and await page.locator('#pharm-btn').count():
        await page.click('#pharm-btn')
        await settle(page, pending, errors)
    return page, errors


async def contexts_for(browser, follow, snapshot):
    """One browser context for each language, load width and clock."""
    day = datetime.fromisoformat(snapshot).replace(hour=12, tzinfo=timezone.utc) if snapshot else None
    out = {}
    for lang in LANGS:
        for width, _ in check_layout.LOADS:
            for later in (False, True):
                context = await browser.new_context(reduced_motion='reduce', viewport={'width': width, 'height': check_layout.HEIGHT})
                script = f"try {{ localStorage.setItem('language', {json.dumps(lang)}); localStorage.setItem({json.dumps(FOLLOW_KEY)}, {json.dumps(follow or '')}) }} catch (_) {{}}"
                await context.add_init_script(script)
                if day:
                    await context.clock.set_fixed_time(day + timedelta(days=30 if later else 0))
                context.load_width = width
                out[lang, width, later] = context
    return out


async def run_site(browser, site, todo, follow, snapshot, layout):
    """Open every visit. Returns ({(address, scenario, lang, width): collected elements}, layout faults)."""
    server = serve(site)
    base_url = f'http://127.0.0.1:{server.server_port}/'
    contexts = await contexts_for(browser, follow, snapshot)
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
            page, errors = await open_page(contexts[lang, load_width, scenario == 'month-later'], base_url, address, scenario)
            elements[address, scenario, lang, load_width] = await page.evaluate(check_elements.COLLECT, [check_elements.NOTICES, check_elements.SAFETY_WORDS])
            if layout:
                faults.extend({'rule': 'page-error', 'element': 'page', 'value': 0, 'text': e[:120], 'address': name, 'lang': lang, 'width': load_width} for e in errors)
                if load_width == max(check_layout.WIDTHS):
                    # The first screen is the page as it loads, before the folds are opened.
                    first = check_layout.judge(await page.evaluate(probe), name, lang, load_width)
                    faults.extend(f for f in first if f['rule'] == 'empty-first-screen')
                await page.evaluate("document.querySelectorAll('details').forEach(d => { d.open = true; })")
                for width in widths:
                    if width != load_width:
                        await page.set_viewport_size({'width': width, 'height': check_layout.HEIGHT})
                        # The trends chart is drawn again a moment after a resize.
                        await page.wait_for_timeout(250 if address.startswith('trends') else 20)
                    faults.extend(f for f in check_layout.judge(await page.evaluate(probe), name, lang, width) if f['rule'] != 'empty-first-screen')
            await page.close()

    try:
        await asyncio.gather(*(worker() for _ in range(PARALLEL)))
    finally:
        for context in contexts.values():
            await context.close()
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


async def check(root, base_root):
    from playwright.async_api import async_playwright
    site = root / 'site'
    todo = visits(site)
    _, follow = samples(site)
    snapshot = (read_json(site / 'source.json') or {}).get('snapshot_date')
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        started = time.monotonic()
        head, faults = await run_site(browser, site, todo, follow, snapshot, layout=True)
        print(f'{len(todo)} visits in {len(LANGS)} languages at widths {", ".join(map(str, check_layout.WIDTHS))}: {time.monotonic() - started:.0f} s')
        failed = False
        new, unused = check_layout.split_known(faults, read_json(root / KNOWN, []))
        print(f'\nLayout: {len(new)} new faults, {len(faults) - len(new)} known ({KNOWN})')
        for line in check_layout.report(new):
            print('  ' + line)
        for entry in unused:
            print(f'  note: no page has this known fault now, remove the entry: {entry["rule"]} {entry["page"]} {entry["element"]}')
        failed |= bool(new)
        if base_root:
            base_site = base_root / 'site'
            started = time.monotonic()
            base_todo = visits(base_site)
            base, _ = await run_site(browser, base_site, base_todo, follow, snapshot, layout=False)
            if not base:
                raise SystemExit(f'no pages in {base_site}: build the base branch first')
            entries = check_elements.new_entries(read_json(root / ALLOWED, []), read_json(base_root / ALLOWED, []))
            lost = losses(base, head)
            bad, spare = check_elements.judge(lost, entries)
            print(f'\nNothing lost: {len(base)} base page views compared in {time.monotonic() - started:.0f} s; {len(bad)} losses, {len(lost) - len(bad)} allowed ({ALLOWED})')
            for line in check_elements.report(bad):
                print('  ' + line)
            for entry in spare:
                print(f'  note: this new allow-list entry matches nothing: {entry}')
            failed |= bool(bad)
        await browser.close()
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=ROOT, help='checkout with a built site/')
    parser.add_argument('--base', type=Path, help='checkout of the base branch with a built site/')
    parser.add_argument('--build', action='store_true', help='build the site (and the base site) first')
    args = parser.parse_args(argv)
    if args.build:
        for root in filter(None, (args.root, args.base)):
            build(root.resolve())
    return asyncio.run(check(args.root.resolve(), args.base and args.base.resolve()))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
