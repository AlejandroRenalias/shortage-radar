"""Searches the built site as a visitor does, and compares the answers with what the site shows elsewhere: `python checks/searching.py`.

What is typed comes from the pages themselves, so new medicines, pages and orders are covered without a change here. In Finnish and English, on the home page and on the shortage list:
- a package of the list is found by its name, with its strength and its form, also without the space between name and strength
- a strength that the register has for a name, and that no package of its medicine page has, does not hide that a package of the name is on the list
- a package number means the same with and without spaces, and with "Vnr" before it
- each medicine page is found by its own title, and a medicine with a package on the list is not said to be missing from it
- each name that the page offers ("Did you mean") has an answer
- a search for "5 mg" shows no row where 5 is only a part of a longer number
- two packages of the list with different strengths or forms can be told apart by what their rows say
- each order that the list offers can be seen in it, in both views
- an answer that says that something is not on the list, or that it left, says what that does not mean (checks/rendered.js)

With `--base DIRECTORY`, a checkout of the base, only what its code does not have with the same data is a failure.
"""
import argparse
import asyncio
import json
import re
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import known

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_layout
import check_pages
from substances import form_key

PAGES = 4  # pages that search at the same time
# Before the page: a list of what is on its way, and no waiting for a pause between two letters.
BEFORE = """window.waiting = new Set();
{
  const fetchNow = window.fetch, later = window.setTimeout;
  window.fetch = (...args) => {
    const mark = {}, answer = fetchNow(...args), done = () => later(() => waiting.delete(mark), 0);
    waiting.add(mark);
    answer.then(r => r.clone().arrayBuffer()).then(done, done);
    return answer;
  };
  window.setTimeout = (what, ms, ...args) => {
    if (!(ms > 0 && ms <= 1000)) return later(what, ms, ...args);
    const mark = {};
    waiting.add(mark);
    return later(() => { waiting.delete(mark); what(...args); }, 0);
  };
}"""
# An answer that says of a package or a name that it is on the list, now or soon. "0 of 6 on the list" and "Not on the list" do not.
LISTED = re.compile(r'\b[1-9]\d* of \d+:? (on the list|shortage coming)|\b[1-9]\d*/\d+:? (listalla|häiriö tulossa)|^(On the list|Listalla|Shortage coming|Häiriö tulossa|Reported shortage|Ilmoitettu häiriö|Reported as upcoming|Ilmoitettu tulevaksi)$', re.M)
DATE = re.compile(r'\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b')
PACKAGE = re.compile(r'[?&]vnr=(\d{6})\b')
AMOUNT = re.compile(r'\d+(?:[ \u00a0]\d{3})*(?:[.,]\d+)? ?(?!x\b)[^\W\d_]+')


NO_NAME = 'Qxzvkj'


def whole(number):
    """Finds a number where it is not a part of a longer one: 5 in "5 mg" and "3 mg / 5 ml", not in "25 mg", "0.5 mg" or "5,5 mg"."""
    digits = re.sub(r'\s', '', number)
    return re.compile(r'(?<![\d.,])(?<!\d )' + r'\s?'.join('[.,]' if d in '.,' else d for d in digits) + r'(?!\d|[.,]\d| \d{3}(?!\d))')


def as_written(number, i):
    """A package number as a box or a receipt has it: each number in one of these ways."""
    return (f'{number[:2]} {number[2:4]} {number[4:]}', f'{number[:3]} {number[3:]}', f'Vnr {number}', f'VNR: {number}')[i % 4]


def old_strengths(names, pages):
    """The texts "name strength" of the register index whose name has a package on the list and whose strength no package of the name, or of a longer one of the same medicine, has on its medicine page. An old product can have the strength of a
    package of today in other words, so an answer about the old one alone would hide a listed package."""
    # Only the decimal mark, spaces and last zeros ("2.10 mg") are read alike. A "0.5 g" beside "500 mg" stays a text to ask, because the search does not read them as one.
    plain = lambda text: re.sub(r'(?<![\d.])(\d+)\.(\d{1,2})(?![\d.])', lambda m: f'{m[1]}.{m[2]}'.rstrip('0').rstrip('.'), re.sub(r'\s+', '', text.casefold().replace(',', '.')))
    now, codes, listed = defaultdict(set), defaultdict(set), set()
    for code, page in pages.items():
        for form in page.get('forms', []):
            for strength in form['strengths']:
                for pack in strength['packs']:
                    name = pack['name'].casefold()
                    now[name, code].add(plain(strength['strength']))
                    codes[name].add(code)
                    if pack.get('on'):
                        listed.add(name)
    rows = [row.split('|') for row in names]
    return [f'{name} {strength}'[:100] for name, *strengths in rows if name.casefold() in listed for strength in strengths if not any(plain(strength) in found for (other, code), found in now.items() if code in codes[name.casefold()] and (other == name.casefold() or other.startswith((f'{name.casefold()} ', f'{name.casefold()}-'))))]


def shown_in(answer):
    """The packages in the rows of an answer."""
    return {m[1] for row in answer['rows'] for link in row['links'] if (m := PACKAGE.search(link))}


def seen_order(rows, out_of_order):
    """The columns in which the rows are in order: 'name', or the place of a column of dates. The first day of a medicine counts, as it has a row for each package."""
    out = {'name'} if out_of_order == -1 else set()
    width = min((len(cells) for row in rows for cells in row['cells']), default=0)
    for column in range(width):
        days = []
        for row in rows:
            found = [DATE.search(cells[column]) for cells in row['cells'] if cells[column] is not None]
            if len(found) == len(row['cells']):
                days.append(min((f'{m[3]}-{int(m[2]):02}-{int(m[1]):02}' for m in found if m), default='9999'))
        if len(set(days)) > 1 and days == sorted(days):
            out.add(column)
    return out


class Search:
    def __init__(self, browser, site, address):
        self.browser, self.site, self.address = browser, site, address
        self.scripts = [f'() => {{ {check_layout.SEEN}\nObject.assign(window, {{boxOf, seenPart, readable}}); }}', *(Path(__file__).with_name(name).read_text(encoding='utf-8') for name in ('rendered.js', 'searching.js'))]
        self.found, self.asked, self.finnish = [], 0, None
        self.titles = {}
        for path in sorted((site / 'a').glob('*.json')):
            self.titles.update((check_pages.read_json(path) or {}).get('pages') or {})

    def add(self, page, rule, message, where):
        self.found.append(known.Finding('searching', page, rule, message, where))

    async def open(self, address, lang):
        context = await self.browser.new_context(viewport={'width': 1280, 'height': 844}, reduced_motion='reduce')
        await context.add_init_script(BEFORE + f"\ntry {{ localStorage.setItem('language', '{lang}') }} catch (_) {{}}")
        page = await context.new_page()
        await page.goto(self.address + address, wait_until='load')
        await check_pages.settle(page, set(), [])
        for script in self.scripts:
            await page.evaluate(script)
        if self.finnish:
            await page.evaluate('words => { window.finnishWords = new Set(words) }', self.finnish)
        return page

    async def ask(self, address, lang, question, texts, *args):
        """{text: answer}, asked on PAGES pages at the same time."""
        texts = list(dict.fromkeys(texts))
        self.asked += len(texts)

        async def part(some):
            page = await self.open(address, lang)
            try:
                return await page.evaluate(f'(args) => searching.{question}(...args)', [some, *args])
            finally:
                await page.context.close()
        parts = await asyncio.gather(*(part(texts[i::PAGES]) for i in range(PAGES) if texts[i::PAGES]))
        return {k: v for p in parts for k, v in p.items()}

    async def follow(self, lang, texts):
        """{text: {offered name: answer}}"""
        self.asked += len(texts)

        async def part(some):
            page = await self.open('index.html', lang)
            try:
                return {t: await page.evaluate('t => searching.follow(t)', t) for t in some}
            finally:
                await page.context.close()
        parts = await asyncio.gather(*(part(texts[i::PAGES]) for i in range(PAGES) if texts[i::PAGES]))
        return {k: v for p in parts for k, v in p.items()}

    async def orders(self, lang):
        for view in ('shortages.html', 'shortages.html?impact=no_alternative'):
            page = await self.open(view, lang)
            orders = await page.evaluate('searching.orders()')
            seen = {}
            for value, rows in orders.items():
                if value:
                    seen[value] = seen_order(rows, await page.evaluate('args => searching.inOrder(...args)', [[r['name'] for r in rows], lang]))
            await page.context.close()
            if len(seen) < 2:
                raise known.Unreadable(f'{view}: the page offers no order to choose')
            # Each order is seen in a column of its own.
            for value, columns in seen.items():
                others = set().union(*(c for v, c in seen.items() if v != value and len(c) == 1))
                if not columns - others and (lang == 'fi' or value == 'name'):  # the dates are read in Finnish only
                    self.add('shortages.html', 'a-chosen-order-is-seen', f'the order "{value}" cannot be seen in the rows' + (' by medicine' if '?' in view else ''), f'{view} ({lang}): in order: {sorted(map(str, columns)) or "nothing"}')

    async def language(self, lang):
        everything = (await self.ask('shortages.html', lang, 'list', [''], True))['']['rows']
        events = {e['NordicArticleNumber']: e for e in check_pages.read_json(self.site / 'current.json')['events']}
        events.update({e['package_vnr']: e for e in events.values() if e.get('package_vnr')})
        packages = []
        for row in everything:
            number = next((m[1] for link in row['links'] if (m := PACKAGE.search(link))), None)
            if number:
                packages.append({'vnr': number, 'name': row['name'], 'atc': events[number].get('atc') or '', 'strength': row['spec'][0] if events[number].get('strength') and row['spec'] else '', 'spec': row['spec'], 'pack': row['spec'][-1] if len(row['spec']) > bool(events[number].get('strength')) else '', 'form': row['form'], 'text': row['text']})
        if len(packages) < 0.9 * len(everything) or not any(p['strength'] for p in packages):
            raise known.Unreadable(f'shortages.html: only {len(packages)} of {len(everything)} rows can be read')
        if not any(p['form'] for p in packages):
            self.add('shortages.html', 'two-packages-can-be-told-apart', 'no row of the list shows the form of its package', f'{len(packages)} rows ({lang})')
        human = [p for p in packages if not p['atc'].startswith('Q')]
        alike = defaultdict(dict)
        for p in packages:
            e = events[p['vnr']]
            alike[p['name'], *p['spec'], p['form']].setdefault(((e.get('strength') or '').casefold(), form_key(e.get('form') or '')), p['vnr'])
        for what, different in alike.items():
            if len(different) > 1:
                self.add('shortages.html', 'two-packages-can-be-told-apart', 'the rows of two packages with different strengths or forms say the same', f'{" ".join(what)} ({lang}): {different}')
        # Each package of the list, by what its own row says of it.
        texts = {
            'its name': lambda p: p['name'],
            'its name and strength': lambda p: f"{p['name']} {p['strength']}",
            'its name and strength without a space': lambda p: f"{p['name']}{p['strength'].replace(' ', '')}" if p['strength'] and not p['name'][-1].isdigit() else p['name'],
            'its name and pack size': lambda p: f"{p['name']} {p['pack']}",
            'its name, strength and form': lambda p: f"{p['name']} {p['strength']} {re.split(r'[,/(]', p['form'])[0]}",
        }
        typed = {kind: {p['vnr']: re.sub(r'\s+', ' ', make(p)).strip()[:100] for p in human} for kind, make in texts.items()}
        titles = {code: (page['fi'] if lang == 'fi' else page['en']) for code, page in self.titles.items()}
        titles = {code: title[:1].upper() + title[1:] for code, title in titles.items() if title}
        old = old_strengths((check_pages.read_json(self.site / 'names.json') or {}).get('names', []), self.titles)
        written = {p['vnr']: as_written(p['vnr'], i) for i, p in enumerate(human)}
        on_the_list = lambda kind: [t for k, some in typed.items() if k in kind for t in some.values()]
        # Packages that left the list: with the older lists the page can say so, and must say what it does not mean.
        left = sorted({e['NordicArticleNumber'] for e in check_pages.read_json(self.site / 'removed.json')['events'] if e.get('name')} - events.keys())
        left = left[::max(1, len(left) // 40)]
        # The list has no answer for a name that is written together with its strength; the home page has.
        in_list = [kind for kind in typed if 'without' not in kind]
        home, listed, _ = await asyncio.gather(
            self.ask('index.html', lang, 'home', [*on_the_list(typed), *titles.values(), *written, *written.values(), *left, *old, NO_NAME]),
            self.ask('shortages.html', lang, 'list', [*on_the_list(in_list), *(titles[c] for c in {p['atc'] for p in human} & titles.keys()), *left], True),
            self.orders(lang))
        if (read := sum(bool(LISTED.search(home[n]['text'])) for n in written)) < 0.9 * len(written):
            raise known.Unreadable(f'index.html ({lang}): only {read} of {len(written)} answers to a package number of the list can be read. Was the wording changed?')

        for file, answers in (('index.html', home), ('shortages.html', listed)):
            for text, answer in answers.items():
                for claim in answer['claims']:
                    self.add(file, claim['rule'], claim['message'], f'"{text}" ({lang}): {claim["where"]}')

        # A name that the page only offers is followed.
        unsure = sorted({t for some in typed.values() for t in some.values() if home[t]['offers']})
        shorter = [t for t in dict.fromkeys(t[:3] + t[4:] for t in (p['name'] for p in human) if len(t) > 7 and t.isalpha())]
        near = {t: a for t, a in (await self.ask('index.html', lang, 'home', shorter)).items() if a['offers']}
        if not near:
            raise known.Unreadable(f'index.html ({lang}): no name is offered for {len(shorter)} misspelled names')
        followed = await self.follow(lang, [*unsure, *list(near)[:40]])
        nothing = home[NO_NAME]['text'].split('\n')[0]  # what the page says of a name that nothing has
        for text, answers in followed.items():
            for name, answer in answers.items():
                if name in answer['offers'] or answer['text'].startswith(nothing):
                    self.add('index.html', 'an-offered-name-has-an-answer', 'a name that the page offers has no answer of its own', f'"{text}" ({lang}) offers "{name}": {answer["text"][:160]!r}')

        for kind, some in typed.items():
            for number, text in some.items():
                answer = home[text]
                if not LISTED.search(answer['text']) and not any(LISTED.search(a['text']) for a in followed.get(text, {}).values()):
                    self.add('index.html', 'a-listed-package-is-found', f'the answer to {kind} does not say that it is on the list', f'"{text}" ({lang}), {number}: {answer["text"][:160]!r}')
                if kind in in_list and number not in shown_in(listed[text]):
                    self.add('shortages.html', 'a-listed-package-is-found', f'a search for {kind} does not show the package', f'"{text}" ({lang}), {number}: {len(listed[text]["rows"])} rows')
        for number, text in written.items():
            if home[text] != home[number]:
                self.add('index.html', 'a-number-is-read-as-it-is-written', 'a package number with spaces or with "Vnr" has another answer than without', f'"{text}" ({lang}): {home[text]["text"][:160]!r}')
        for text in old:
            if not LISTED.search(home[text]['text']):
                self.add('index.html', 'an-old-strength-hides-no-package', 'the answer to a strength that no package has now does not say that a package of the name is on the list', f'"{text}" ({lang}): {home[text]["text"][:160]!r}')
        shown = defaultdict(list)
        for p in human:
            shown[p['atc']].append(p['vnr'])
        for code, title in titles.items():
            answer = home[title]
            if answer['offers'] or answer['text'].startswith(nothing):
                self.add('index.html', 'a-page-is-found-by-its-title', 'the title of a medicine page has no answer', f'"{title}" ({lang}), {code}: {answer["text"][:160]!r}')
            if code in shown and not LISTED.search(answer['text']):
                self.add('index.html', 'a-listed-package-is-found', 'the answer to the title of its medicine page does not say that one is on the list', f'"{title}" ({lang}), {shown[code][0]}: {answer["text"][:160]!r}')
            if code in shown and not set(shown[code]) & shown_in(listed[title]):
                self.add('shortages.html', 'a-listed-package-is-found', 'a search for the title of its medicine page shows none of its packages', f'"{title}" ({lang}), {shown[code][0]}: {len(listed[title]["rows"])} rows')

        amounts = sorted({m.group() for p in packages for m in AMOUNT.finditer(p['strength'])})
        for text, answer in (await self.ask('shortages.html', lang, 'list', amounts, True)).items():
            number = whole(re.match(r'[\d\s\u00a0.,]*\d', text).group())
            if not answer['rows']:
                self.add('shortages.html', 'a-number-is-found', 'a strength that a row shows finds no row', f'"{text}" ({lang})')
            for row in answer['rows']:
                if not number.search(row['text']):
                    self.add('shortages.html', 'a-number-is-not-part-of-a-longer-one', 'a search for an amount shows a row that does not have it', f'"{text}" ({lang}): {row["text"][:160]!r}')

    async def run(self):
        await asyncio.gather(*(self.language(lang) for lang in check_pages.LANGS))
        print(f'{self.asked} searches')
        return self.found


async def run(site):
    from playwright.async_api import async_playwright
    server = check_pages.serve(site)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            return await Search(browser, site, f'http://127.0.0.1:{server.server_port}/').run()
        finally:
            await browser.close()
            server.shutdown()


def built(source, folder):
    check_pages.stage(source, ROOT, folder)
    check_pages.build(folder)
    return folder / 'site'


def findings(source):
    """The findings for the code of the checkout `source` with the data of ROOT."""
    with tempfile.TemporaryDirectory(prefix='searching-', ignore_cleanup_errors=True) as folder:
        return asyncio.run(run(built(source, Path(folder) / 'copy')))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=ROOT, help='the checkout whose pages are checked; the data is always that of this checkout')
    parser.add_argument('--base', type=Path, help='a checkout of the base: a fault that its code also has is no failure')
    parser.add_argument('--site', type=Path, help='a built site to check as it is, in place of a build')
    known.add_options(parser)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='searching-', ignore_cleanup_errors=True) as folder, ThreadPoolExecutor() as pool:
        head = pool.submit(built, args.root.resolve(), Path(folder) / 'head') if not args.site else None
        base = pool.submit(built, args.base.resolve(), Path(folder) / 'base') if args.base else None
        site, base_site = head.result() if head else args.site.resolve(), base and base.result()
        of_base = (lambda: asyncio.run(run(base_site))) if args.base else None
        return known.report_data(asyncio.run(run(site)), ['searching'], of_base, args.add_known, args.forget_fixed)


if __name__ == '__main__':
    sys.exit(main())
