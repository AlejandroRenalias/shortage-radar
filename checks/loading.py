"""Opens every kind of page in Chromium while one of the files it asks for does not arrive as it should: `python checks/loading.py`.

The files are the ones that the page asks for, so a new page, file or part of a file is covered without a change here. Each one in turn is
- `missing`: an error page with status 404,
- `html`: a page with status 200, as a host or a hotel network can give,
- `empty`: `{}`, and `without KEY`: the file without one of its parts,
- `older`: the file of another build,
- `slow`: it comes after the visitor has typed,
and each script is `missing`, `html` or `slow`: then the visitor types before it is there.

Whatever happens, a page
- has no script error and shows no "undefined",
- does not go on saying that it loads,
- says that something did not load when much of it is not there,
- never says that something does not exist or is not on the list when it could not look,
- does not show the files of two builds as one, and saves nothing from an older one,
- keeps what the visitor typed, and in the end shows the same as when nothing was slow,
- gives no answer to a search that it changes later, unless it says that it is loading, and no medicine that the whole file keeps out of the answer,
- does not write the same words again into a line that a screen reader reads out.
"""
import argparse
import asyncio
import json
import re
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import known

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_pages

PARALLEL = 16
PROBE = 'Burana 400'
# The wording of the two languages, read as a visitor reads it. A line that says that a check was not possible is never a wrong "there is none". "We cannot show this"
# is such a line, "this does not show whether a pharmacy has it" is not: that one stands behind a claim that the page makes with all its files too.
FAILED = re.compile(r"(could|can|did|does|do|was|were|is|are) ?(not|n[’']t) (be )?(load|work|check|open|read|get|fetch)|(could|can) ?(not|n[’']t) (be )?show|failed to load|not available right now|try again|reload|"
                    r"ei(vät)? (latautu|lataudu|toimi|onnistu|avautu)|(ei(vät)?|emme) (voi(tu|da)?|saatu|saa) (nyt )?(ladat|lukea|luett|avat|näyt|tarkist|haett|hakea|käyttää)|lataa(minen)? .*(uudelleen|epäonnistui)|yritä .*uudelleen|epäonnistui", re.I)
LOADING = re.compile(r'^\W*(loading|checking|searching|ladataan|haetaan|tarkistetaan)\b', re.I)
# Claims that something does not exist. A claim is wrong only when the page does not make one of the same kind when all is well.
ABSENT = {
    'on the list': re.compile(r"\bnot (on|in) (the|fimea)[^.]*\blist|not listed|\bei (ole )?(nyt )?(fimean )?(saatavuushäiriö)?(listalla|luettelossa)|never been on", re.I),
    'found': re.compile(r"\bnot found|did not find|no (match|result|record)|not in (the|fimea)[^.]* register|\bei löydy|\bei löytynyt|emme löytäneet|ei (osumia|tuloksia)|ei ole[^.]*rekisterissä", re.I),
    'there at all': re.compile(r"\bno (reported|packages?|medicines?|shortages?|longer)\b|\b0 [a-z]|\bei (yhtään|enää)\b|\b0 (pakkau|lääke|osuma|tulos|puut)", re.I),
}
# What only a screen reader hears when the words come after the answer was drawn (`ptLoaded` of site/i18n.js). Whether it is there depends on the speed of the machine, not on the builds of the files.
SPOKEN = ('The list has loaded.', 'Lista on ladattu.')
NOT_A_VALUE = re.compile(r'\bundefined\b|\bNaN\b|\bnull\b|\[object |Invalid Date|\bInfinity\b')

READ = """() => {
  const seen = e => { for (; e; e = e.parentElement) if (e.hidden && e.getAttribute('hidden') !== 'until-found') return false; return true; };
  return {
    lines: document.body.innerText.split('\\n').map(s => s.replace(/\\s+/g, ' ').trim()).filter(Boolean),
    typed: [...document.querySelectorAll('input')].filter(e => seen(e) && !['checkbox', 'radio', 'range', 'date', 'hidden'].includes(e.type)).map(e => e.value),
    saved: Object.fromEntries(Object.entries(localStorage)),
    // {address: the name that it stands with}: a link can have the text "Open medicine page".
    medicines: Object.fromEntries([...document.querySelectorAll('main a[href]')].filter(e => /[?&](vnr|atc|g|id)=/.test(e.getAttribute('href'))).map(e => [e.getAttribute('href'), ((e.closest('tr, li, article') || e).innerText.split('\\n').find(s => s.trim()) || '').replace(/\\s+/g, ' ').trim()])),
  };
}"""
# What a screen reader reads out again although it has not changed: a line that is announced (a live region) and that is written once more with the same words.
AGAIN = """{
  const LIVE = '[aria-live]:not([aria-live=off]), [role=status], [role=alert], output', last = new WeakMap(), text = e => e.textContent.replace(/\\s+/g, ' ').trim();
  const added = new Set();
  window.saidAgain = [];
  document.addEventListener('DOMContentLoaded', () => { for (const e of document.querySelectorAll(LIVE)) last.set(e, text(e)); });
  new MutationObserver(list => {
    for (const e of list.flatMap(m => [...m.addedNodes]).filter(n => n.querySelectorAll).flatMap(n => [n, ...n.querySelectorAll(LIVE)])) if (e.matches(LIVE) && !last.has(e)) { last.set(e, text(e)); added.add(e); }
    for (const e of new Set(list.map(m => (m.target.closest ? m.target : m.target.parentElement)?.closest(LIVE)).filter(Boolean))) {
      const now = text(e);
      if (now && last.get(e) === now && !added.has(e)) saidAgain.push(now);
      last.set(e, now);
    }
    added.clear();
  }).observe(document, {subtree: true, childList: true, characterData: true});
}"""
FIELD = 'input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=date]):not([type=range])'


def everyday_words(site):
    """Words that a visitor types for an illness: one that is also a part of the name of a listed package, so that there is an answer before the words are read, one that no name has, and
    those of the two groups whose listed medicines have the most exceptions (`names`: only some products count), because there the loss of this part shows most often."""
    words, listed = (check_pages.read_json(site / name) or {} for name in ('words.json', 'current.json'))
    if not words:
        # The build leaves the file out when its groups have a fault. When no script asks for it, it has another name now.
        if not any('words.json' in p.read_text(encoding='utf-8') for p in site.glob('assets/*.js')):
            raise known.Unreadable('no words.json, and no script asks for it: where are the words for an illness?')
        print('::warning::checks/loading.py finds no words.json: a search for an illness is not checked')
        return []
    names = {e['name'].casefold() for e in listed.get('events', []) if e.get('name')}
    codes = {e.get('atc') for e in listed.get('events', [])}
    of_list = [g for g in words.get('groups', []) if len({words['medicines'][n][0] for n in g['rows']} & codes) > 1]
    typed = [w for g in of_list for w in (*g['fi_words'], *g['en_words']) if len(w) > 3]
    in_name = [w for w in typed if any(w.casefold() in n for n in names)]
    if 'names' not in words:
        raise known.Unreadable('words.json has no part `names`: which medicines have exceptions?')
    exceptions = lambda g: sum(str(n) in words['names'] and words['medicines'][n][0] in codes for n in g['rows'])
    special = [w for g in sorted(of_list, key=exceptions, reverse=True)[:2] if exceptions(g) for w in [*g['fi_words'], *g['en_words']][:1]]
    if not special:
        print('::warning::checks/loading.py finds no group of words.json with an exception: whether a page notices the loss of `names` is not checked')
    chosen = list(dict.fromkeys([*in_name[:1], *[w for w in typed if w not in in_name][:1], *special]))
    if not chosen:
        raise known.Unreadable('words.json: no word leads to a medicine of the list')
    return chosen


def situations(site, older, words=None):
    """[address]: each kind of page, and the sample addresses of the page check with searches for numbers."""
    built = sorted(p.relative_to(site).as_posix() for p in [*site.glob('*.html'), *site.glob('laake/*.html')])
    one_of = lambda start: [a for a in built if a.startswith(start)][:1]
    pages = [a for a in built if not a.startswith(('critical-', 'laake/'))] + one_of('critical-A') + one_of('laake/')
    extra, saved = check_pages.samples(site)
    read = lambda name: check_pages.read_json(site / name) or {}
    numbers_in = lambda e: {e['NordicArticleNumber'], e.get('package_vnr'), *(e.get('package_aliases') or [])}
    listed = set().union(*map(numbers_in, read('current.json')['events'])) - {None}  # a package can be on the list under another number
    left = next(e['NordicArticleNumber'] for e in read('removed.json')['events'] if not numbers_in(e) & listed)
    numbers = [min(listed), left, '000000']
    # The device follows the samples of the page check and some packages that are not the same in the older build: new on the list, gone from it, or with another estimated end.
    ends = [{e['NordicArticleNumber']: e['EndingDate'] for e in check_pages.read_json(folder / 'current.json')['events']} for folder in (site, older)]
    follow = json.loads(saved[check_pages.FOLLOW_KEY])
    numbers_of = sorted(ends[0].keys() | ends[1].keys())
    differ = [[v for v in numbers_of if v not in ends[1]], [v for v in numbers_of if v not in ends[0]], [v for v in numbers_of if v in ends[0] and v in ends[1] and ends[0][v] != ends[1][v]]]
    changed = [v for kind in differ for v in kind[:2] if v not in {i['vnr'] for i in follow['items']}]
    follow['items'] += [{**follow['items'][0], 'vnr': v, 'listed': v in ends[0], 'end': ends[0].get(v)} for v in changed]
    saved = {**saved, check_pages.FOLLOW_KEY: json.dumps(follow)}
    return [*pages, *extra, *(f'{page}?q={quote(q)}' for page in ('index.html', 'shortages.html') for q in [*numbers, *(everyday_words(site) if words is None else words)])], saved


def pattern(name):
    """p/36.json -> p/*.json: the files of a folder are one kind."""
    folder, _, _ = name.rpartition('/')
    return f'{folder}/*.json' if folder and name.endswith('.json') and folder != 'r' else re.sub(r'\.[0-9a-f]{10}\.', '.', name)


def page_of(address):
    page = urlsplit(address).path
    return re.sub(r'^(critical-|laake/).*', r'\1*.html', page)


class Fault:
    """How one file arrives. `file` is its path on the site; `answer` gives the status, type and text. A `dropped` connection breaks after `file`: no other data file comes."""
    def __init__(self, kind, file, answer=None):
        self.kind, self.file, self.answer, self.released = kind, file, answer, asyncio.Event()

    def applies(self, base, url):
        path = unquote(url.removeprefix(base))
        return path.endswith('.json') and path != self.file if self.kind == 'dropped' else path == self.file

    async def handle(self, route):
        if self.kind == 'dropped':
            return await route.abort('connectionreset')
        if self.answer is None:
            await self.released.wait()
            return await route.continue_()
        status, kind, text = self.answer
        await route.fulfill(status=status, content_type=kind, body=text)

    def __str__(self):
        return f'{pattern(self.file)} {self.kind}'


ERROR_PAGE = '<!doctype html><html lang="en"><title>Error</title><body>Error</body></html>'


def data_faults(site, older, file):
    text = (site / file).read_text(encoding='utf-8')
    yield Fault('missing', file, (404, 'text/html', ERROR_PAGE))
    yield Fault('html', file, (200, 'text/html', ERROR_PAGE))
    yield Fault('empty', file, (200, 'application/json', '{}'))
    data = json.loads(text)
    for key in data:
        yield Fault(f'without {key}', file, (200, 'application/json', json.dumps({k: v for k, v in data.items() if k != key})))
    if (older / file).exists():
        yield Fault('older', file, (200, 'application/json', (older / file).read_text(encoding='utf-8')))
    yield Fault('slow', file)


def script_faults(file):
    yield Fault('slow', file)
    yield Fault('missing', file, (404, 'text/html', ERROR_PAGE))
    yield Fault('html', file, (200, 'text/html', ERROR_PAGE))


async def settle(page, pending, wait=8):
    """Until no file is on its way and the page has stopped changing."""
    try:
        await page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=wait * 1000)
    except Exception:  # a page whose script did not arrive: what it shows is judged
        pass
    quiet, before = 0, None
    for _ in range(400):
        now = await page.evaluate('document.body ? document.body.innerHTML.length : 0')
        quiet = 0 if pending or now != before else quiet + 1
        if quiet >= 8:  # longer than a search field waits for the next letter
            break
        before = now
        await page.wait_for_timeout(50)


class Browser:
    def __init__(self, browser, address, day):
        self.browser, self.base, self.day = browser, address, day

    async def visit(self, address, lang, saved, faults=()):
        """What a visitor sees and what the device has saved in the end: {lines, typed, saved, errors, files}."""
        context = await self.browser.new_context(reduced_motion='reduce', viewport={'width': 1000, 'height': 900}, service_workers='block')
        try:
            await context.add_init_script(f"try {{ for (const [key, text] of Object.entries({json.dumps({'language': lang, **saved})})) localStorage.setItem(key, text) }} catch (_) {{}}")
            await context.add_init_script(AGAIN)
            late = any(f.file.endswith('.js') and f.kind == 'slow' for f in faults)  # the visitor types before the script is there
            script = any(f.file.endswith('.js') for f in faults) and not late
            await (context.clock.install(time=self.day) if script else context.clock.set_fixed_time(self.day))
            for fault in faults:
                await context.route(lambda url, fault=fault: fault.applies(self.base, url), fault.handle)
            page, pending, errors, files = await context.new_page(), set(), [], []
            page.on('request', lambda r: (pending.add(r), files.append(unquote(r.url.removeprefix(self.base)))))
            page.on('requestfinished', lambda r: pending.discard(r))
            page.on('requestfailed', lambda r: pending.discard(r))
            page.on('pageerror', lambda error: errors.append(str(error)))
            slow = [f for f in faults if f.kind == 'slow']
            waits = pending if not slow or late else set()
            await page.goto(self.base + address, wait_until='commit' if late else 'load')
            if late:
                from playwright.async_api import TimeoutError as TooLate
                try:
                    await page.wait_for_selector('footer', state='attached', timeout=3000)
                    typed = [] if 'q=' in address else await self.type(page)
                except TooLate:  # the page waits for a script in its head: there is no field yet, and the visitor types when it is there
                    late = False
                for fault in slow:
                    fault.released.set()
                await page.wait_for_load_state('load')
            for _ in range(6 if script else 0):  # site/repair.js asks again for a missing script, with waits: they are over at once here
                await page.wait_for_timeout(60)
                try:
                    await page.clock.run_for(4000)
                except Exception as error:  # playwright's Error: a script that a timer started has failed
                    if 'Clock.run_for: ' not in str(error):
                        raise
                    errors.append(str(error).removeprefix('Clock.run_for: ').splitlines()[0])
            await settle(page, waits, 0.1 if script or slow and waits is not pending else 8)  # a page is not ready before its files are there
            # The field of an address with a search gets its text from the page.
            if not late:
                typed = [] if 'q=' in address else await self.type(page)
            soon = (await page.evaluate(READ))['lines'] if slow and 'q=' in address else []
            await page.evaluate('saidAgain.length = 0')
            for fault in slow:
                fault.released.set()
            await settle(page, pending, 0.1)
            await page.evaluate(check_pages.OPEN_FOLDS)
            await settle(page, pending, 0.1)
            return {**await page.evaluate(READ), 'asked': 'q=' in address, 'expected': typed, 'soon': soon, 'again': await page.evaluate('saidAgain') if slow else [], 'errors': errors, 'files': list(dict.fromkeys(files))}
        finally:
            for fault in faults:
                fault.released.set()
            await context.close()

    async def type(self, page):
        """Writes the probe in every empty field that shows; the values that the fields must still have at the end."""
        fields = page.locator(FIELD)
        for i in range(await fields.count()):
            field = fields.nth(i)
            if await field.is_visible() and await field.is_enabled() and not await field.input_value():
                await field.press_sequentially(PROBE, delay=5)
        return [v for v in (await page.evaluate(READ))['typed'] if v]


def sentences(lines):
    """What the page says, one sentence at a time and without its numbers and dates: a list of another day has other numbers. Zero stays, it is a claim."""
    text = '\n'.join(lines)
    text = re.sub(r'\d{1,2} (?:[A-Z][a-z]{2,8}|\w+kuuta) \d{4}|\d{1,2}\.\d{1,2}\.\d{4}', 'DAY', text)
    text = re.sub(r'\d[\d,. \u00a0]*(?<=\d)', lambda m: '0' if m[0] == '0' else '#', text)
    return Counter(s for s in (x.strip() for x in re.split(r'\n|(?<=[.!?:]) ', text)) if s)


def judge(good, bad, fault):
    """[(rule, message, example)] of one visit with a broken file, compared with the same visit when all is well."""
    script = fault.file.endswith('.js')
    before, after = sentences(good['lines']), sentences(bad['lines'])
    new, gone = [s for s in after if s not in before], [s for s in before if s not in after]
    lost, tells = len(gone) / max(1, len(before)), any(FAILED.search(s) for s in new)
    late = script and fault.kind == 'slow'  # the script comes, only later: the page is judged like any other in the end
    if bad['errors'] and (late or not script):
        yield 'script-error', 'has a script error', bad['errors'][0]
    for s in new:
        if NOT_A_VALUE.search(s):
            yield 'not-a-value', 'shows a value that is not there', s
        if LOADING.search(s):
            yield 'still-loading', 'goes on saying that it loads', s
    for kind, pattern_of in ABSENT.items() if not (script or fault.kind in ('slow', 'older')) else ():
        # A message about another file excuses a claim about the files that came. When only the first file came, it does not excuse "not found".
        if (claims := [s for s in new if pattern_of.search(s)]) and not any(pattern_of.search(s) for s in before) and not (tells and (fault.kind, kind) != ('dropped', 'found')):
            yield 'false-absence', f'says that something is not {kind}, and not that it could not look', claims[0]
    if fault.kind == 'slow':
        if bad['again'] and not script:
            yield 'announced-again', 'writes the same words again into a line that a screen reader reads out, when the file is there', bad['again'][0]
        if new or gone:
            yield 'slow-differs', 'ends with another text than when the file is quick', f'new: {new[:2]}, gone: {gone[:2]}'
        # What the answer to a search said while the file was on its way and does not say in the end. It may do that only when it also said that this file was loading.
        if not script and (taken := [s for s in bad['soon'] if s not in bad['lines']]) and not any(LOADING.search(s) or FAILED.search(s) for s in sentences(taken)):
            yield 'answers-too-soon', 'answers a search before the file is there and changes the answer later, without a word about loading', f'{taken[:3]}'
    elif fault.kind != 'slow' and lost > 0.2 and not tells:
        yield 'silent', 'has lost a part and does not say that something did not load', f'{lost:.0%} of the sentences are gone, for example {gone[0]!r}'
    # Fewer answers are a loss, more of them are a mistake: a medicine that the whole file keeps out of the answer. An answer that keeps few of its links is one of another form: it
    # links the packages, for example, where the other one names the medicine. Then only a name that the other one does not have is more.
    kept = sum(x in bad['medicines'] for x in good['medicines']) * 2 >= max(1, len(good['medicines']))
    named = lambda name: any(name.startswith(s) or s.startswith(name) for s in good['lines'] if len(s) > 3)
    more = [x for x, name in bad['medicines'].items() if x not in good['medicines'] and (kept or not named(name))]
    if good['asked'] and more and not script and fault.kind not in ('slow', 'older') and not tells:
        yield 'adds-a-medicine', 'answers a search with a medicine that is not in the answer when the file is whole, and does not say that something did not load', f'{len(more)}: {more[:3]}'
    if (late or not script) and Counter(bad['expected']) - Counter(bad['typed']):
        yield 'typed-text', 'loses what the visitor typed', f"{bad['expected']} became {bad['typed']}"


def judge_older(good, again, bad, missing, data):
    """The same for a file of an older build. `again` is the second visit with nothing broken, `missing` the visit in which the file did not come."""
    if missing is None:  # every file is older: the page shows one build, and only what it saves is judged
        data = data[:1]
    said = lambda visit: sentences([line for line in visit['lines'] if line not in SPOKEN])
    now, then = said(bad), said(missing) if missing else None
    # Without its main file the page is not there, and with an older one it is the page of that build. The file of the other build is then judged in its own turn.
    main = missing and sum((sentences(good['lines']) - then).values()) > 0.5 * sum(sentences(good['lines']).values())
    if len(data) > 1 and not main and now != then and now != said(good) and not any(FAILED.search(s) for s in now if s not in sentences(good['lines'])):
        yield 'mixed-builds', 'shows the files of two builds as one', f'{list((now - sentences(good["lines"])).keys())[:2]}'
    for key in again['saved'].keys() | bad['saved'].keys():
        if again['saved'].get(key) != bad['saved'].get(key):
            yield 'older-is-saved', f'changes what the device has saved ({key})', f"{again['saved'].get(key)} became {bad['saved'].get(key)}"


async def look(playwright, site, older, some=list, words=None):
    """[Finding]: one for each page, broken file and rule. `some` picks the kinds of pages from all of them, `words` are the searches for an illness."""
    words = everyday_words(site) if words is None else words
    source = check_pages.read_json(site / 'source.json')
    day = datetime.fromisoformat(max(source.get('snapshot_date') or '', source.get('last_checked') or '')).replace(hour=12, tzinfo=timezone.utc)
    addresses, saved = situations(site, older, words)
    chosen = some(list(dict.fromkeys(map(page_of, addresses))))
    addresses, for_a_word = [a for a in addresses if page_of(a) in chosen], {f'{page}?q={quote(w)}' for page in ('index.html', 'shortages.html') for w in words}
    server, browser = check_pages.serve(site), await playwright.chromium.launch()
    visitor, room = Browser(browser, f'http://127.0.0.1:{server.server_port}/', day), asyncio.Semaphore(PARALLEL)

    async def visit(*args):
        async with room:
            return await visitor.visit(*args)

    def add(address, lang, fault, results):
        for rule, message, example in results:
            found.setdefault((page_of(address), rule, str(fault)), known.Finding('loading', page_of(address), rule, f'{fault}: {message}', f'{address} ({lang}): {example}'))

    async def one(address, lang, good, faults):
        # An older file comes to a device that has seen the newer one.
        results = await asyncio.gather(*(visit(address, lang, good['saved'] if f.kind == 'older' else saved, [f]) for f in faults))
        for fault, bad in zip(faults, results):
            add(address, lang, fault, judge(good, bad, fault))
        data = [f for f in good['files'] if f.endswith('.json') and (older / f).is_file()]
        if data and lang == 'en':
            every = [Fault('older', file, (200, 'application/json', (older / file).read_text(encoding='utf-8'))) for file in dict.fromkeys([*data, *(p.relative_to(older).as_posix() for p in (older / 'p').glob('*.json'))])]
            again, whole = await asyncio.gather(visit(address, lang, good['saved']), visit(address, lang, good['saved'], every))
            by = {(f.file, f.kind): bad for f, bad in zip(faults, results)}
            for file in data:
                add(address, lang, f'{pattern(file)} older', judge_older(good, again, by[file, 'older'], by[file, 'missing'], data))
            add(address, lang, 'every-file older', judge_older(good, again, whole, None, data))

    def faults_of(address, lang, good):
        """A script, a file without a part or in another shape is tried on the first address of each kind of page, the file with the everyday words on each search for such a word. The other
        faults are tried on every address."""
        files = [f for f in good['files'] if (site / f).is_file()]
        faults = [f for file in files for f in (data_faults(site, older, file) if file.endswith('.json') else script_faults(file) if file.endswith('.js') else ())]
        data = [f for f in files if f.endswith('.json')]
        faults += [Fault('dropped', data[0])] if len(data) > 1 else []
        for fault in faults:
            key = (address if fault.file == 'words.json' and address in for_a_word else page_of(address), str(fault))
            if lang == 'fi' and fault.kind not in ('missing', 'dropped') or lang == 'fi' and fault.file.endswith('.js'):
                continue
            if fault.kind in ('missing', 'older', 'slow', 'dropped') and fault.file.endswith('.json') or key not in done:
                done.add(key)
                yield fault

    done, found = set(), {}
    try:
        views = [(a, lang) for a in addresses for lang in check_pages.LANGS]
        goods = await asyncio.gather(*(visit(a, lang, saved) for a, lang in views))
        todo = [(a, lang, good, list(faults_of(a, lang, good))) for (a, lang), good in zip(views, goods)]
        await asyncio.gather(*(one(*x) for x in todo))
    finally:
        server.shutdown()
        await browser.close()
    print(f'{len(views)} pages opened, and {sum(len(x[3]) for x in todo)} times with a broken file')
    return list(found.values())


def built(source, folder, earlier=False):
    """A built copy of the checkout `source`. `earlier`: as an earlier run of the same day built it, when the list of the day still was the one of five lists before. The date
    of the data is then the same, so only the build time tells the two apart."""
    check_pages.stage(source, ROOT, folder)
    if earlier:
        lists = sorted((folder / 'data/snapshots').glob('????-??-??.txt'), key=lambda p: p.stem)
        lists[-1].write_bytes(lists[-6].read_bytes())
    check_pages.build(folder)
    if earlier:
        for path in (folder / 'site').rglob('*.json'):
            path.write_text(path.read_text(encoding='utf-8').replace('T12:00:00', 'T06:00:00'), encoding='utf-8')


async def run(site, older, some=list, words=None):
    from playwright.async_api import async_playwright
    async with async_playwright() as playwright:
        return await look(playwright, site, older, some, words)


def both_built(source, folder):
    """`folder` with the two built copies: it has them already, or gets them."""
    if not (folder / 'now').exists():
        with ThreadPoolExecutor() as pool:
            list(pool.map(lambda x: built(source, folder / x, earlier=x == 'older'), ('now', 'older')))
    return folder


def findings(source, folder=None, some=list, words=None):
    """The findings for the code of the checkout `source` with the data of ROOT. `words`: the searches for an illness, when the result will be compared with that of another checkout."""
    with tempfile.TemporaryDirectory(prefix='loading-', ignore_cleanup_errors=True) as own:
        folder = both_built(source, Path(folder or own))
        return asyncio.run(run(folder / 'now/site', folder / 'older/site', some, words))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=ROOT, help='the checkout whose site is checked; the data is always that of this checkout')
    parser.add_argument('--base', type=Path, help='a checkout of the base: a finding that its code also has is no failure')
    parser.add_argument('--keep', type=Path, help='a folder for the two built copies; when they are there already, they are not built again')
    parser.add_argument('--only', help='some kinds of pages, with commas: my.html,index.html')
    known.add_part(parser)
    known.add_options(parser)
    args = parser.parse_args()
    known.whole(args)
    some = lambda kinds: known.part_of(known.some_of({k: k for k in kinds}, args), args, steady=True)
    with tempfile.TemporaryDirectory(prefix='loading-', ignore_cleanup_errors=True) as own, ThreadPoolExecutor() as pool:
        head = pool.submit(both_built, args.root.resolve(), args.keep or Path(own) / 'head')
        base = pool.submit(both_built, args.base.resolve(), Path(own) / 'base') if args.base else None
        # The words are those of the base: a word that the change adds is not tried on one side only.
        words = everyday_words((base or head).result() / 'now/site')
        if base:
            everyday_words(head.result() / 'now/site')  # it stops when the change makes the file unreadable for this check
        of_base = (lambda: findings(args.base, base.result(), some, words)) if base else None
        return known.report_data(findings(args.root, head.result(), some, words), ['loading'], of_base, args.add_known, args.forget_fixed)


if __name__ == '__main__':
    sys.exit(main())
