"""Open every built page in Chromium and run the two page checks: layout (check_layout.py) and nothing lost (check_elements.py).

    python scripts/check_pages.py --build --base ../base    build both checkouts and compare the pages with the base branch's
    python scripts/check_pages.py --base ../base            the same on sites that are already built
    python scripts/check_pages.py                           list every layout fault of site/
    python scripts/check_pages.py --shard 1/4 ...    one part of the pages (CI runs the parts side by side)

--build copies each checkout's code into a temporary folder, gives both copies this checkout's data/ folder (without the files that belong to the code, OWN) and builds both as of the date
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
from urllib.parse import quote, urlencode, urlsplit

import check_elements
import check_layout

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = 'design-checks/removed-allowed.json'
FOLLOW_KEY, NAMES_KEY = 'sr-follow-v1', 'sr-names-v1'   # what a device saves: the followed packages, and the names added on the home page
LANGS = ('en', 'fi')
PARALLEL = 8
# The questions of the research page are panels behind a menu: only the one named by the address is shown, so each has its own visit.
RESEARCH = 'research.html#'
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


# The files in data/ that are written by hand and belong to the code that reads them; every other file there is the data of the day.
OWN = ('data/published_pages.txt', 'data/word-groups.json', 'data/word-groups-known.json')


def files_of(checkout, *paths):
    """The files of a git checkout that are its own: tracked or not yet added, never the ignored build output."""
    out = subprocess.run(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard', '--', *paths], cwd=checkout, capture_output=True, check=True)
    return [name for name in out.stdout.decode('utf-8').split('\0') if name and (checkout / name).is_file()]


def stage(code_root, data_root, destination):
    """A copy to build in: the code of `code_root` with the data/ folder of `data_root`. The files of OWN belong to the code, so a checkout builds
    with its own: the list of published pages is read with the page list in scripts/pilot_list.py, and the everyday words have the format that
    scripts/word_groups.py of the same checkout reads. A word that is taken out of the list is then a loss, as any other."""
    for source, names in ((code_root, [n for n in files_of(code_root) if not n.startswith('data/') or n in OWN]),
                          (data_root, [n for n in files_of(data_root, 'data') if n not in OWN])):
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
    """(addresses, {storage key: text}) for the pages that show what their address or the device says: one of each kind of case in the data."""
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
    # The page of all packages of a medicine: one on the list, the one with the most rows, and one whose packages have all left the market.
    rows = lambda page: sum(len(f['strengths']) for f in page['forms'])
    pages = {code: page for path in sorted((site / 'a').glob('*.json')) for code, page in (read_json(path) or {}).get('pages', {}).items()}
    if pages:
        ended = next((code for code, page in pages.items() if page.get('ends') and not page['forms']), None)
        out += [f'substance.html?atc={quote(code)}' for code in dict.fromkeys((max(pages, key=lambda code: rows(pages[code])), ended, f'{min(pages)[:3]}XX99')) if code]
        out += [f"substance.html?atc={quote(e['atc'])}&vnr={e['NordicArticleNumber']}" for e in [longest] if e.get('atc') in pages]
    listed = {e.get('name') for e in (*current, *removed)}
    never = next((n.split('|')[0] for n in (read_json(site / 'names.json') or {}).get('names', []) if n.split('|')[0] not in listed and n[:1].isalpha()), None)
    out += [f'index.html?q={quote(q)}' for q in (longest.get('name'), never, 'zzzzzz', 'verenpaine', 'sydän') if q]
    out += ['shortages.html?impact=no_alternative', 'shortages.html?q=zzzzzz']
    out += compare_samples(site)
    snapshot = read_json(site / 'current.json')['snapshot_date']
    follow = [{'vnr': v, 'listed': True, 'end': None, 'seen': snapshot, 'since': snapshot} for v in dict.fromkeys(
        [current[0]['NordicArticleNumber'], longest['NordicArticleNumber'], *[r['NordicArticleNumber'] for r in removed[:1]]])]
    return out, {FOLLOW_KEY: json.dumps({'v': 1, 'items': follow, 'pending': []}), NAMES_KEY: json.dumps({'v': 1, 'items': name_samples(site)})}


def compare_samples(site):
    """The comparison of two boxes: two that differ in splitting, two in strength, the longest names, nothing different, one box chosen, a search and an address that is not in the data."""
    if not (site / 'compare.html').exists():
        return []
    data = read_json(site / 'boxes.json') or {}
    rows = [('|'.join((code, row[0], row[2], data['forms'][row[1]][0])), row) for code, page in sorted(data.get('pages', {}).items()) for row in page[5]]
    find = lambda name, strength: next((key for key, row in rows if row[0] == name and row[2] == strength), None)
    long = [key for key, _ in sorted(rows, key=lambda x: (-len(x[1][0]), x[0]))[:2]]
    pairs = [(find('Atorvastatin ratiopharm', '20 mg'), find('Lipitor', '20 mg')), (find('Marevan', '3 mg'), find('Marevan Forte', '5 mg')), tuple(long), (long[0], long[0])]
    address = lambda **sides: 'compare.html#' + urlencode(sides)
    return [address(old=a, new=b) for a, b in pairs if a and b] + [address(old=long[0]), address(find='atorvastatin'), address(old='X|Not in the data|1 mg|', new=long[0])]


def name_samples(site):
    """Medicines as the home page saves them: the longest name, the substance with the most packages, one name of each kind of band, and one that has no package."""
    pages = (read_json(site / 'boxes.json') or {}).get('pages', {})
    rows = [(code, row) for code in sorted(pages) for row in pages[code][5]]
    if not rows:
        return []
    named = lambda pick: next(([code, row[0]] for code, row in rows if pick(row)), None)
    code, row = max(rows, key=lambda x: (len(x[1][0]), x))
    found = [[code, row[0]], [max(sorted(pages), key=lambda code: sum(len(row[3]) for row in pages[code][5])), ''], named(lambda row: '1' in row[3]), named(lambda row: set(row[3]) == {'2'}),
             named(lambda row: set(row[3]) == {'0'} and len(row) > 5 and len(row[5]) == len(row[3])), named(lambda row: set(row[3]) == {'0'}), [code, 'No such name']]
    return [{'atc': code, 'name': name, 'strength': ''} for code, name in dict.fromkeys(tuple(x) for x in found if x)]


# What the research page says about its questions, as the page draws them: the buttons of the menu (no source text is read, so any way of writing
# a question works) and the questions the page script declares, each with the state of its key in the summary file.
MENU = """() => ({
  menu: [...document.querySelectorAll('.rs-menu .rs-q')].map(b => b.getAttribute('data-q') || ''),
  declared: typeof QUESTIONS === 'undefined' || typeof data === 'undefined' ? null
    : QUESTIONS.map(q => [String(q.id), String(q.key), !data ? 'no summary' : !(q.key in data) ? 'absent' : data[q.key] ? 'data' : 'null'])
})"""
# A research question panel is valid on the page as it loads (folds as the page leaves them), at every measured width and language, at the
# address of each question and at the address without one: the address opens one question; its menu button (the only one of that question id)
# is enabled, can be seen and has a readable label; its panel is the only one shown and can be seen; and the panel shows text that can be
# read beyond its headings, its mark and its fold labels. It only reads the page.
PANEL_FAULT = '(id) => {' + check_layout.SEEN + r"""
  const buttons = [...document.querySelectorAll('.rs-q')], panels = [...document.querySelectorAll('.rs-panel')];
  const open = buttons.filter(b => b.getAttribute('aria-expanded') === 'true');
  if (!id && open.length !== 1) return 'the address without a question opens ' + open.length + ' questions, not one default question';
  if (id && !(open.length === 1 && open[0].getAttribute('data-q') === id)) return 'its button is not the only one open at its address';
  const button = open[0], q = button.getAttribute('data-q'), panel = panels.find(p => p.getAttribute('data-q') === q);
  const shown = panels.filter(p => !p.hidden && getComputedStyle(p).display !== 'none');
  const seen = e => !!seenPart(boxOf(e).getBoundingClientRect(), e, false);
  const reads = (root, skip) => {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) if (walker.currentNode.textContent.trim() && !(skip && walker.currentNode.parentElement.closest(skip)) && readable(walker.currentNode)) return true;
    return false;
  };
  if (buttons.filter(b => b.getAttribute('data-q') === q).length !== 1) return 'the menu has more than one button for it';
  if (!panel) return 'the page has no panel for it';
  if (button.disabled || button.getAttribute('aria-disabled') === 'true') return 'its menu button is disabled';
  if (!seen(button)) return 'its menu button cannot be seen';
  if (!reads(button)) return 'its menu button has no readable label';
  if (shown.length !== 1 || shown[0] !== panel) return 'its panel is not the only one shown at its address';
  if (!seen(panel)) return 'its panel cannot be seen at its address';
  if (!reads(panel, 'h1, h2, h3, h4, h5, h6, summary, .rs-mark, script, style, noscript')) return 'its panel is empty: it shows no readable answer beyond its heading and mark';
  return '';
}"""
BARE = 'research.html'
# The address without a question shows whichever question the menu lists first, so its panels are not compared with the base's: the collector
# leaves them out of what it collects and changes nothing on the page.
BARE_SKIP = '.rs-panels'


def is_research(address):
    return address == BARE or address.startswith(RESEARCH)


async def research_questions(browser, site, snapshot, strict=True, offered=()):
    """The addresses of the research questions that the built page's menu offers, read from the page in a browser in both languages and at every
    measured width. A question added to the menu is visited without a change here. A page that offers none (or no research page script that
    draws a menu) is an error. With `strict` (the site of the change) the menu must be the same in every language and width, and every question
    that the page script declares must be in it: one whose key the summary file does not have is an error (unless the base offers it: then its
    removal is the loss of that question, which the allow-list names), one whose data is null or empty is named, and one that has data and that
    no view's menu offers is an error (unless the base offers it: the same loss)."""
    if not (site / 'research.html').is_file():
        return []
    server = serve(site)
    views = {}
    try:
        for lang in LANGS:
            for width in check_layout.WIDTHS:
                context, page, errors = await open_page(browser, f'http://127.0.0.1:{server.server_port}/', BARE, '', lang, width, None, snapshot)
                try:
                    views[lang, width] = await page.evaluate(MENU)
                finally:
                    await context.close()
                if not views[lang, width]['menu'] or not all(views[lang, width]['menu']):
                    raise RuntimeError(f'the built research page of {site} shows no readable menu of questions ({lang}, {width} px)' + (f' ({errors[0]})' if errors else ''))
    finally:
        server.shutdown()
    ids = list(dict.fromkeys(i for view in views.values() for i in view['menu']))
    if not strict:
        return [RESEARCH + i for i in ids]
    for i in ids:
        lacking = [f'{lang} {width} px' for (lang, width), view in views.items() if i not in view['menu']]
        if lacking:
            raise RuntimeError(f'research question {i!r} is not in every language and width: the menu lacks it in ' + ', '.join(lacking))
    declared = {tuple(d) for view in views.values() if view['declared'] for d in view['declared']}
    if any(view['declared'] is None for view in views.values()):
        raise RuntimeError('the declared list of research questions (QUESTIONS in the page script) cannot be read from the built page of ' + str(site))
    for i, key, state in sorted(declared):
        if state in ('absent', 'no summary') and RESEARCH + i in offered:
            print(f'note: the research question {i!r} has no data in the summary ({key!r} is missing), so it is not in the menu')
        elif state in ('absent', 'no summary'):
            raise RuntimeError(f'the research question {i!r} is declared, but the summary has no {key!r}: the page drops it from the menu')
        if state == 'null':
            print(f'note: the research question {i!r} has no data in the summary ({key!r} is null or empty), so it is not in the menu')
        if state == 'data' and i not in ids and RESEARCH + i not in offered:
            raise RuntimeError(f'the research question {i!r} is declared and the summary has data for {key!r}, but the menu does not offer it in any language or width')
    return [RESEARCH + i for i in ids]


def visits(site, panels=()):
    """[(address, scenario)]: every built page, the sample addresses, the research questions `panels`, the old-data day and the dialog."""
    built = sorted(p.relative_to(site).as_posix() for p in [*site.glob('*.html'), *site.glob('laake/*.html')])
    extra, _ = samples(site)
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


async def open_page(browser, base_url, address, scenario, lang, width, saved, snapshot):
    """(context, page, load faults). Every view has its own browser context, so what one page stores cannot change another."""
    context = await browser.new_context(reduced_motion='reduce', viewport={'width': width, 'height': check_layout.HEIGHT})
    await context.add_init_script(f"try {{ localStorage.setItem('language', {json.dumps(lang)}); for (const [key, text] of Object.entries({json.dumps(saved or {})})) localStorage.setItem(key, text) }} catch (_) {{}}")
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


async def run_site(browser, site, todo, saved, snapshot):
    """Open every visit. Returns ({(address, scenario, lang, width): collected elements}, faults). A research question address (and the address
    without a question) is a page like the others, but each of its widths is a load of its own, not a resize, and its layout is measured as it
    loads, before any fold is opened. Its faults of the rule 'research-question' say that the panel is not what the address shows."""
    server = serve(site)
    base_url = f'http://127.0.0.1:{server.server_port}/'
    elements, faults = {}, []
    jobs = asyncio.Queue()
    for address, scenario in todo:
        for lang in LANGS:
            for load_width, widths in ([(w, (w,)) for w in check_layout.WIDTHS] if is_research(address) else check_layout.LOADS):
                jobs.put_nowait((address, scenario, lang, load_width, widths))
    probe = check_layout.probe_script()

    async def worker():
        while not jobs.empty():
            address, scenario, lang, load_width, widths = jobs.get_nowait()
            name = f'{address} [{scenario}]' if scenario else address
            if not (site / (urlsplit(address).path or 'index.html')).is_file():
                continue
            context, page, errors = await open_page(browser, base_url, address, scenario, lang, load_width, saved, snapshot)
            faults.extend({'rule': 'page-error', 'element': f'page: {e[:120]}', 'value': 0, 'text': e[:120], 'address': name, 'lang': lang, 'width': load_width} for e in errors)
            if is_research(address):
                broken = await page.evaluate(PANEL_FAULT, address[len(RESEARCH):])
                if broken:
                    faults.append({'rule': 'research-question', 'element': address, 'value': 0, 'text': broken, 'address': name, 'lang': lang, 'width': load_width})
                faults.extend(check_layout.judge(await page.evaluate(probe), name, lang, load_width))
            elif load_width == max(check_layout.WIDTHS):
                # The first screen is the page as it loads, before the folds are opened.
                first = check_layout.judge(await page.evaluate(probe), name, lang, load_width)
                faults.extend(f for f in first if f['rule'] == 'empty-first-screen')
            await page.evaluate(OPEN_FOLDS)
            elements[address, scenario, lang, load_width] = await page.evaluate(check_elements.COLLECT, check_elements.arguments(BARE_SKIP if address == BARE else ''))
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


def losses(base, head, base_panels=(), head_panels=()):
    """What the base's views have and the head's lack. A research question is compared only when both menus offer it: one that only the
    head offers has nothing to lose, and one that only the base offers is one loss of the question (kind 'question', text its id). The menu
    button of that question (found by its question id, never by its label), lost from every view that has the menu, is a part of that loss
    (`with`): one entry names both."""
    out = []
    removed = {a for a in base_panels if a not in head_panels}
    for (address, scenario, lang, width), before in sorted(base.items()):
        name = f'{address} [{scenario}]' if scenario else address
        if address.startswith(RESEARCH) and address not in head_panels:
            if address in base_panels:
                out.append({'address': name, 'lang': lang, 'width': width, 'kind': 'question', 'text': address[len(RESEARCH):]})
            continue
        after = head.get((address, scenario, lang, width))
        found = [('page', name, 1)] if after is None else check_elements.missing(before, after)
        out += [{'address': name, 'lang': lang, 'width': width, 'kind': kind, 'text': text} for kind, text, _ in found]
        # The menu buttons are compared by their question: only the button of a removed question goes with that question's loss.
        for text, question, _ in [] if after is None else check_elements.missing_menu(before, after):
            lost = {'address': name, 'lang': lang, 'width': width, 'kind': 'button', 'text': text}
            if question and RESEARCH + question in removed:
                lost['with'] = {'address': RESEARCH + question, 'lang': lang, 'width': width, 'kind': 'question', 'text': question}
            out.append(lost)
    return out


def shard_of(todo, shard):
    """The part `shard` = (number from 1, count) of the visits. The parts share nothing and together are all of them."""
    number, count = shard
    return todo[number - 1::count]


async def check(root, base_root, shard=(1, 1)):
    from playwright.async_api import async_playwright
    site = root / 'site'
    base_site = base_root and base_root / 'site'
    source = read_json(site / 'source.json') or {}
    snapshot = max(source.get('snapshot_date') or '', source.get('last_checked') or '') or None  # the browser's "today"
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        base_panels = await research_questions(browser, base_site, snapshot, strict=False) if base_root else []
        head_panels = await research_questions(browser, site, snapshot, offered=base_panels)
        base_visits = visits(base_site, base_panels) if base_root else []
        if base_root and not base_visits:
            raise SystemExit(f'no pages in {base_site}: build the base branch first')
        # The base's addresses are also opened here, so a page whose address the data no longer names is still compared.
        todo = shard_of(list(dict.fromkeys([*visits(site, head_panels), *base_visits])), shard)
        if not todo:
            raise SystemExit(f'no pages in {site}: build it first')
        _, saved = samples(site)
        # A question that only one menu offers is opened on that site only: the other site would show its first question at that address.
        head_todo = [v for v in todo if not v[0].startswith(RESEARCH) or v[0] in head_panels]
        base_todo = [v for v in todo if not v[0].startswith(RESEARCH) or v[0] in base_panels]
        started = time.monotonic()
        head, faults = await run_site(browser, site, head_todo, saved, snapshot)
        print(f'{len(head_todo)} visits in {len(LANGS)} languages at widths {", ".join(map(str, check_layout.WIDTHS))}: {time.monotonic() - started:.0f} s')
        base, base_faults = {}, []
        if base_root:
            started = time.monotonic()
            base, base_faults = await run_site(browser, base_site, base_todo, saved, snapshot)
            print(f'The same on the base: {time.monotonic() - started:.0f} s')
        broken = [f for f in faults if f['rule'] == 'research-question']
        faults, base_faults = [f for f in faults if f['rule'] != 'research-question'], [f for f in base_faults if f['rule'] != 'research-question']
        for f in broken:
            print(f"research question {f['element']} ({f['lang']}, {f['width']} px): {f['text']}")
        new = check_layout.compare(faults, base_faults)
        print(f'\nLayout: {len(new)} fault counts above the base or broken medicine headings; {len(faults)} faults here, {len(base_faults)} on the base')
        for line in check_layout.report(new):
            print('  ' + line)
        failed = bool(new) or bool(broken)
        if base_root:
            entries = check_elements.new_entries(read_json(root / ALLOWED, []), read_json(base_root / ALLOWED, []))
            lost = losses(base, head, base_panels, head_panels)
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
