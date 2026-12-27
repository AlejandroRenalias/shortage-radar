"""Opens the built pages in Chromium and checks what a reader sees in conditions that nobody tries by hand each time: `python checks/rendered.py`.

scripts/check_pages.py compares every page with the base branch at five widths. This check asks other questions, of one page of each kind and of the pages with the most
and the least on them, in Finnish and English:
- on a phone and on a wide window: axe, words and values (`undefined`, a sentence in the other language, a Finnish word of the data on an English page, the decimal separator), the
  label of a control without the text that it shows, two items of a list that say the same, a package that is not on the list or that left it
  without the sentence on what that does not mean, broken words and dates, text under text,
  marks of a drawing under each other, a large empty area, the chosen control beside the others, a control that shrinks while it moves
- at 320 px and at each side of every width at which the style sheet changes something: no page is wider than the window
- with text of twice the size, and with the text spacing of WCAG 1.4.12: nothing is cut off or wider than the window
- with forced colours: the chosen control can still be told from the others
- with the keyboard, and with each link to a place on the page: the control or the place is not under a bar, the focus can be seen, and after Enter
  in a field it is still somewhere on the page

The questions are in checks/rendered.js. A finding names the kind of page and the rule, never a class or a text of the site. With `--base DIRECTORY`, a checkout of the base,
only what its code does not have with the same data is a failure.
"""
import argparse
import asyncio
import json
import re
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import known

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_layout
import check_pages
from substances import form_key

PHONE, WIDE = 390, 1280
HEIGHT = 844
PARALLEL = 8
EACH = 3  # pages of a kind of which there are many: the ones with the most, with the least and in the middle on them
AXE_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']
AXE = """async tags => (await axe.run(document, {runOnly: {type: 'tag', values: tags}, resultTypes: ['violations']})).violations.flatMap(v => v.nodes.map(n =>
  ({rule: 'axe-' + v.id, message: v.help, where: n.target.join(' ') + ': ' + (n.any[0] || n.all[0] || n.none[0] || {message: ''}).message})))"""
SPACING = '* { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; } p { margin-bottom: 2em !important; }'


def kind_of(address):
    """The kind of page of an address: `critical-*.html`, `laake/*.html`, `medicine.html`."""
    page = re.split('[?#]', address)[0] or 'index.html'
    return re.sub(r'-[A-Z]\d\d[A-Z0-9]*(?=\.html)', '-*', re.sub(r'(?<=/)[^/]+(?=\.html)', '*', page))


def longest_word(text):
    return max(map(len, re.split(r'[\s/-]+', text)), default=0)


def heading_of(path):
    """The text of the first heading of a built page; '' when a script writes it."""
    found = re.search(r'<h1\b[^>]*>(.*?)</h1>', path.read_text(encoding='utf-8'), re.S)
    return re.sub(r'<[^>]*>|&\w+;', '', found[1]) if found else ''


LEAST_WORDS = 100  # the data files have thousands of Finnish words: with fewer they are not read as they should


def finnish_words(site):
    """The words that only the Finnish texts of the data have. The files say most things twice, in `fi` and in `en`: a word that is never on the English side, or once in a
    hundred times, is Finnish. Two texts that are the same say nothing: it can be a name, or a text that nobody has translated. The name of a medicine, a substance of the register or a company is the same in
    both languages, so its words do not count. The register writes a strength in Finnish: its long words in small letters come along ("tuntia", not "mg" or "Speywood")."""
    letters, fi, en, names, strengths = re.compile(r'(?<!\w)[^\W\d_]{3,}'), Counter(), Counter(), set(), set()
    tokens = lambda value: letters.findall(json.dumps(value, ensure_ascii=False).casefold())
    def read(value):
        if isinstance(value, list):
            for v in value:
                read(v)
        elif isinstance(value, dict):
            for key, v in value.items():
                other = 'en' if key == 'fi' else re.sub(r'^fi_|_fi$', lambda m: m[0].replace('fi', 'en'), key)
                if other != key and other in value:
                    if v != value[other]:
                        fi.update(tokens(v))
                        en.update(tokens(value[other]))
                elif key in ('name', 'names', 'Company', 'company', 'holder') and '{' not in json.dumps(v) or key == 'substances' and isinstance(v, str):  # a list of substances has both languages
                    names.update(tokens(v))
                if key == 'strength' and isinstance(v, str):
                    strengths.update(w for w in letters.findall(v) if len(w) > 4 and w.islower())
                if other == key:
                    read(v)
    for path in [*site.glob('*.json'), *site.glob('*/*.json')]:
        read(check_pages.read_json(path))
    found = sorted({w for w, n in fi.items() if en[w] * 100 <= n and w not in names} | strengths)
    if len(found) < LEAST_WORDS:
        raise known.Unreadable(f'the data files: only {len(found)} Finnish words can be read')
    return found


def look_alikes(events, pairs=2):
    """Pairs of packages with one name, strength and pack size and two forms (`form_key` of scripts/substances.py), for example a cartridge and a pen: where the page leaves the form out, nobody can tell them apart."""
    alike = defaultdict(dict)
    for e in events:
        if e.get('name') and e.get('form'):
            alike[e['name'], (e.get('strength') or '').casefold(), json.dumps(e.get('pack_label') or e.get('pack'))].setdefault(form_key(e['form']), e['NordicArticleNumber'])
    return [number for forms in [f for f in alike.values() if len(f) > 1][:pairs] for number in list(forms.values())[:2]]


def pages_of(site):
    """The addresses to open: every page of its own kind, EACH of a kind of which there are many, and the samples of scripts/check_pages.py with an address of their own. Of the
    pages with a name, the ones with the longest word come along."""
    many = defaultdict(list)
    for path in sorted([*site.glob('*.html'), *site.glob('*/*.html')]):
        many[kind_of(path.relative_to(site).as_posix())].append(path)
    out = []
    for paths in many.values():
        paths.sort(key=lambda p: (p.stat().st_size, p.name))
        long = max(paths, key=lambda p: (longest_word(heading_of(p)), p.name))
        out += dict.fromkeys([*(paths[i] for i in ((0, len(paths) // 2, -1) if len(paths) > EACH else range(len(paths)))), long])
    samples, saved = check_pages.samples(site)
    # A search in the list: a package that is on it, one that has left it, and a name with many packages.
    listed, left = ((check_pages.read_json(site / name) or {}).get('events', []) for name in ('current.json', 'removed.json'))
    on = {n for e in listed for n in (e['NordicArticleNumber'], e.get('package_vnr'), *(e.get('package_aliases') or []))}
    names = Counter(e['name'].split()[0] for e in listed if e.get('name'))
    words = [e['NordicArticleNumber'] for e in listed[:1]] + [e['NordicArticleNumber'] for e in left if e['NordicArticleNumber'] not in on and e.get('name')][:1] + [n for n, _ in names.most_common(1)]
    if listed:
        long = max(listed, key=lambda e: (longest_word(e.get('name') or ''), e['NordicArticleNumber']))
        samples.append(f"medicine.html?vnr={long['NordicArticleNumber']}")
        # The device also follows packages that are easily taken for one another.
        follow = json.loads(saved[check_pages.FOLLOW_KEY])
        followed = {i['vnr'] for i in follow['items']}
        follow['items'] += [{**follow['items'][0], 'vnr': n} for n in look_alikes(listed) if n not in followed]
        saved = {**saved, check_pages.FOLLOW_KEY: json.dumps(follow)}
    return [p.relative_to(site).as_posix() for p in out] + samples + [f'shortages.html?q={quote(w)}' for w in words] + [f'index.html?q={w}' for w in words[1:2]], saved


def like_pages_of(site, like):
    """The addresses of `pages_of` for `like`, a build of other code from the same data, as far as `site` has the page: which page is the largest or the middle one can be another
    in each. A kind of page that only `site` has comes along."""
    addresses, saved = pages_of(like)
    kinds = set(map(kind_of, addresses))
    return [a for a in addresses if (site / (re.split('[?#]', a)[0] or 'index.html')).exists()] + [a for a in pages_of(site)[0] if kind_of(a) not in kinds], saved


def widths_of(site):
    """320 px, and both sides of each width at which a style sheet changes something."""
    css = ''.join(p.read_text(encoding='utf-8') for p in site.rglob('*.css'))
    steps = {int(w) + (kind == 'max') for kind, w in re.findall(r'\(\s*(min|max)-width\s*:\s*(\d+)px', css)}
    return sorted({320, *(w for s in steps for w in (s - 1, s) if 320 <= w <= 1920)})


class Pages:
    def __init__(self, browser, site, like=None, words=None):
        """`like`: the build that this one is compared with. Both are opened at the same addresses and widths, or an old fault that a new width shows would be a new one. `words`: the
        Finnish words to look for, those of the site when none are given."""
        source = check_pages.read_json(site / 'source.json') or {}
        self.day = datetime.fromisoformat(max(source.get('snapshot_date') or '', source.get('last_checked') or '') or datetime.now(timezone.utc).date().isoformat()).replace(hour=12, tzinfo=timezone.utc)
        self.browser, self.site, self.like, self.widths = browser, site, like or site, widths_of(like or site)
        self.script = (Path(__file__).with_name('rendered.js')).read_text(encoding='utf-8')
        self.axe, self.found, self.finnish = '', [], words or finnish_words(site)

    async def enter(self, page):
        """After Enter in a search field the keyboard must be somewhere on the page: in the field, or at the answer. Without a place it starts again at the top."""
        found, fields = [], page.locator('input[type=search], input[type=text], input:not([type])')
        for i in range(await fields.count()):
            field = fields.nth(i)
            if not await field.is_visible() or not await field.is_enabled():
                continue
            if not await field.input_value():
                await field.fill('Burana 400')
            await page.evaluate('window.stillHere = true')
            await field.press('Enter')
            await page.wait_for_timeout(100)
            if await page.evaluate('window.stillHere === true && document.activeElement === document.body'):  # another page has its own beginning
                found.append({'rule': 'the-keyboard-has-a-place', 'message': 'after Enter in a field the keyboard is at the top of the page', 'where': await field.evaluate('e => e.id || e.name')})
        return found

    async def look(self, base, address, lang, saved, wide):
        """Every question to one page, on a phone or in a wide window."""
        def add(results, situation=''):
            for f in results or ():
                self.found.append(known.Finding('rendered', kind_of(address), f['rule'], f['message'] + situation, f"{address} ({lang}, {page.viewport_size['width']} px): {f['where']}"))
        ask = lambda question, *args: page.evaluate(f'(args) => rendered.{question}(...args)', list(args))
        context = await self.browser.new_context(viewport={'width': WIDE if wide else PHONE, 'height': HEIGHT}, has_touch=not wide, is_mobile=False, bypass_csp=True)
        try:
            await context.add_init_script(f"try {{ for (const [key, text] of Object.entries({json.dumps({'language': lang, **(saved or {})})})) localStorage.setItem(key, text) }} catch (_) {{}}")
            await context.clock.set_fixed_time(self.day)
            page, pending, errors = await context.new_page(), set(), []
            page.on('request', lambda r: pending.add(r))
            page.on('requestfinished', lambda r: pending.discard(r))
            page.on('requestfailed', lambda r: pending.discard(r))
            page.on('pageerror', lambda error: errors.append(str(error)))
            await page.goto(base + address, wait_until='load')
            await check_pages.settle(page, pending, errors)
            add({'rule': 'no-script-error', 'message': re.sub(r'\d+', '#', e)[:120], 'where': e} for e in errors)
            await page.evaluate(f'() => {{ {check_layout.SEEN}\nObject.assign(window, {{boxOf, seenPart, readable}}); }}')
            await page.evaluate(self.script)
            await page.evaluate('words => { window.finnishWords = new Set(words) }', self.finnish)
            await page.evaluate(self.axe)
            add(await ask('moving'))
            await page.emulate_media(reduced_motion='reduce')
            add(await ask('empty'))
            await page.evaluate(check_pages.OPEN_FOLDS)
            await page.wait_for_timeout(50)
            for question in ('words', 'claims', 'counts', 'twins', 'labels', 'breaks', 'covered', 'chosen'):
                add(await ask(question))
            add(await page.evaluate(AXE, AXE_TAGS))
            await page.emulate_media(forced_colors='active')
            add(await ask('chosen'), ' with forced colours')
            await page.emulate_media(forced_colors='none')
            if wide:
                for width in self.widths:
                    await page.set_viewport_size({'width': width, 'height': HEIGHT})
                    add(await ask('sideways'))
                    add(await ask('covered'))
                await page.set_viewport_size({'width': 800, 'height': HEIGHT})
                add(await ask('places'))
                await page.set_viewport_size({'width': WIDE, 'height': HEIGHT})
            add(await ask('focus', 60))
            add(await ask('places'))
            style = await page.add_style_tag(content=SPACING)
            for question in ('sideways', 'cut'):
                add(await ask(question), ' with the text spacing of WCAG')
            await style.evaluate('e => e.remove()')
            # The setting of a browser enlarges the text whose size depends on it; the zoom of the text alone enlarges all of it.
            await page.evaluate("document.documentElement.style.fontSize = '200%'")
            for width in (WIDE,) if wide else (320, PHONE):
                await page.set_viewport_size({'width': width, 'height': HEIGHT})
                for question in ('sideways', 'cut'):
                    add(await ask(question), ' with the font size of the browser doubled')
            await page.evaluate("document.documentElement.style.fontSize = ''")
            await page.evaluate('rendered.enlarge(2)')
            for question in ('sideways', 'cut'):
                add(await ask(question), ' with text of twice the size')
            add(await self.enter(page))  # last: Enter can open another page
        finally:
            await context.close()

    async def run(self, some=list):
        """`some` picks the kinds of pages from all of them."""
        self.axe = (Path(__file__).parent / 'node_modules/axe-core/axe.min.js').read_text(encoding='utf-8')
        addresses, saved = like_pages_of(self.site, self.like)
        chosen = some(list(dict.fromkeys(map(kind_of, addresses))))
        server, room = check_pages.serve(self.site), asyncio.Semaphore(PARALLEL)

        async def one(*args):
            async with room:
                await self.look(f'http://127.0.0.1:{server.server_port}/', *args)
        jobs = [(a, lang, saved, wide) for a in addresses if kind_of(a) in chosen for lang in check_pages.LANGS for wide in (False, True)]
        try:
            await asyncio.gather(*(one(*job) for job in jobs))
        finally:
            server.shutdown()
        print(f'{len(jobs)} pages opened')
        return self.found


async def run(site, some=list, like=None, words=None):
    from playwright.async_api import async_playwright
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            return await Pages(browser, site, like, words).run(some)
        finally:
            await browser.close()


def built(source, folder):
    check_pages.stage(source, ROOT, folder)
    check_pages.build(folder)
    return folder / 'site'


def findings(source, some=list, like=None):
    """The findings for the code of the checkout `source` with the data of ROOT. `like`: a built site that the result will be compared with, and whose Finnish words are looked for."""
    with tempfile.TemporaryDirectory(prefix='rendered-', ignore_cleanup_errors=True) as folder:
        return asyncio.run(run(built(source, Path(folder) / 'copy'), some, like, like and finnish_words(like)))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=ROOT, help='the checkout whose pages are checked; the data is always that of this checkout')
    parser.add_argument('--base', type=Path, help='a checkout of the base: a fault that its code also has is no failure')
    parser.add_argument('--site', type=Path, help='a built site to check as it is, in place of a build')
    parser.add_argument('--only', help='some kinds of pages, with commas: my.html,index.html')
    known.add_part(parser)
    known.add_options(parser)
    args = parser.parse_args()
    known.whole(args)
    some = lambda kinds: known.part_of(known.some_of({k: k for k in kinds}, args), args, steady=True)
    with tempfile.TemporaryDirectory(prefix='rendered-', ignore_cleanup_errors=True) as folder, ThreadPoolExecutor() as pool:
        head = pool.submit(built, args.root.resolve(), Path(folder) / 'head') if not args.site else None
        base = pool.submit(built, args.base.resolve(), Path(folder) / 'base') if args.base else None
        site, base_site = head.result() if head else args.site.resolve(), base and base.result()
        # The words are those of the base: a name whose English text the change loses would leave the list of words together with it.
        words = finnish_words(base_site or site)
        of_base = (lambda: asyncio.run(run(base_site, some, site, words))) if args.base else None
        return known.report_data(asyncio.run(run(site, some, words=words)), ['rendered'], of_base, args.add_known, args.forget_fixed)


if __name__ == '__main__':
    sys.exit(main())
