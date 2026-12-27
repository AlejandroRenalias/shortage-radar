"""Compares what the pages say of the same package: `python checks/agreeing.py`.

The site is built from the `hard` data of checks/altered.py: packages with two notices, with register records that disagree, with a start that has passed, with an old number.
Each package of the list is opened on its own page, on the home page and in the list, and each substitution group with a package of the list on its page. In English, and every
fourth one in Finnish too:
- a package has the same status and the same dates on each of them
- a number in a sentence is the number of rows under it that say the same ("5 packages have no reported shortage")
- a page that says that a package is not on the list, or that it left, says what that does not mean (checks/rendered.js)

With `--base DIRECTORY`, a checkout of the base, only what its code does not have with the same data is a failure.
"""
import argparse
import asyncio
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import altered
import known
from searching import PACKAGE, Search

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_pages

PAGES = 8  # pages that are open at the same time
DATE = {'fi': re.compile(r'\b\d{1,2}\.\d{1,2}\.\d{4}\b'), 'en': re.compile(r'\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4}\b')}


class Agree(Search):
    async def read(self, lang, addresses):
        """{address: what the page says}"""
        async def part(some):
            page = await self.open('about.html', lang)
            out = {}
            try:
                for address in some:
                    await page.goto(self.address + address, wait_until='load')
                    await check_pages.settle(page, set(), [])
                    await page.evaluate(check_pages.OPEN_FOLDS)
                    for script in self.scripts:
                        await page.evaluate(script)
                    out[address] = await page.evaluate('searching.page()')
            finally:
                await page.context.close()
            return out
        return {k: v for some in await asyncio.gather(*(part(addresses[i::PAGES]) for i in range(PAGES) if addresses[i::PAGES])) for k, v in some.items()}

    async def language(self, lang):
        rows = (await self.ask('shortages.html', lang, 'list', [''], True))['']['rows']
        listed = {}
        for row in rows:
            number = next((m[1] for link in row['links'] if (m := PACKAGE.search(link))), None)
            if number and len(row['cells']) == 1:
                listed[number] = {'status': row['cells'][0][1], 'dates': [m.group() for cell in row['cells'][0][2:4] if (m := DATE[lang].search(cell or ''))]}
        statuses = {p['status'] for p in listed.values()}
        if len(listed) < 0.9 * len(rows) or len(statuses) < 2 or not all(statuses):
            raise known.Unreadable(f'shortages.html ({lang}): only {len(listed)} of {len(rows)} rows can be read, with {len(statuses)} statuses')
        groups = sorted({link for row in rows for link in row['links'] if link.startswith('group.html?g=')})
        if lang != 'en':
            listed, groups = dict(sorted(listed.items())[::4]), groups[::4]
        home, pages = await asyncio.gather(self.ask('index.html', lang, 'home', list(listed)), self.read(lang, [*(f'medicine.html?vnr={n}' for n in listed), *groups]))
        for address, page in pages.items():
            for f in page['found']:
                self.add(address.split('?')[0], f['rule'], f['message'], f"{address} ({lang}): {f['where']}")
        for number, package in listed.items():
            for file, text in (('medicine.html', pages[f'medicine.html?vnr={number}']['text']), ('index.html', home[number]['text'])):
                said = {status for status in statuses if re.search(rf'^{re.escape(status)}$', text, re.M)}
                if not said:
                    self.add(file, 'the-status-is-the-same-everywhere', 'does not give the status that the list gives', f"{number} ({lang}): {package['status']!r}")
                elif package['status'] not in said:
                    self.add(file, 'the-status-is-the-same-everywhere', 'gives another status than the list', f"{number} ({lang}): {sorted(said)} and {package['status']!r}")
                for name, date in zip(('start', 'end'), package['dates']):
                    if date not in text:
                        self.add(file, 'the-dates-are-the-same-everywhere', f'does not have the {name} date that the list gives', f'{number} ({lang}): {date}')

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
            return [f._replace(check='agreeing') for f in await Agree(browser, site, f'http://127.0.0.1:{server.server_port}/').run()]
        finally:
            await browser.close()
            server.shutdown()


def built(source, folder):
    if problem := altered.build(source, folder, altered.hard):
        print(*(p['where'] for p in problem[:3]), sep='\n')
    return folder / 'site'


def findings(source):
    """The findings for the code of the checkout `source` with the data of ROOT."""
    with tempfile.TemporaryDirectory(prefix='agreeing-', ignore_cleanup_errors=True) as folder:
        return asyncio.run(run(built(source, Path(folder) / 'copy')))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=ROOT, help='the checkout whose pages are checked; the data is always that of this checkout')
    parser.add_argument('--base', type=Path, help='a checkout of the base: a fault that its code also has is no failure')
    parser.add_argument('--site', type=Path, help='a built site to check as it is, in place of a build')
    known.add_options(parser)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='agreeing-', ignore_cleanup_errors=True) as folder, ThreadPoolExecutor() as pool:
        head = pool.submit(built, args.root.resolve(), Path(folder) / 'head') if not args.site else None
        base = pool.submit(built, args.base.resolve(), Path(folder) / 'base') if args.base else None
        site, base_site = head.result() if head else args.site.resolve(), base and base.result()
        of_base = (lambda: asyncio.run(run(base_site))) if args.base else None
        return known.report_data(asyncio.run(run(site)), ['agreeing'], of_base, args.add_known, args.forget_fixed)


if __name__ == '__main__':
    sys.exit(main())
