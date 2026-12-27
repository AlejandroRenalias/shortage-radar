"""The questions of checks/rendered.js find a small page that is wrong, and nothing on the same page when it is right."""
import asyncio
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'checks'))
import rendered

BAR = '<div style="position: sticky; top: 0; height: 60px; background: white">A bar that stays</div>'
TABS = '<style>[aria-pressed=true] {{ {} }} button {{ border: 1px solid gray; background: white; forced-color-adjust: {} }}</style><button aria-pressed="true">All</button><button aria-pressed="false">Some</button>'
CHART = '<svg width="300" height="100"><path d="M10 80 L150 {} L290 80" fill="none" stroke="black" stroke-width="2"/><text x="130" y="30">768</text></svg>'
MARKS = '<svg width="300" height="100"><circle cx="50" cy="50" r="10"/><circle cx="{}" cy="50" r="10"/></svg>'
ROWS = '<section><p>{} packages have no reported shortage.</p><ul>' + '<li>Burana <span>No reported shortage</span></li>' * 3 + '</ul></section>'
OFF, LEFT = '<p>Burana is not on Fimea’s list now.</p>', '<p>Burana was on it earlier and is no longer on the list.</p>'
NARROW = '<p style="width: 6ch; font: 16px monospace; {}">{}</p>'

# (the question, the rule, a page that is wrong, the same page when it is right[, the size of the window])
CASES = {
    'undefined': ('words', 'no-value-is-code', '<p>undefined days</p>', '<p>12 days</p>'),
    'the explanation of a field': ('words', 'no-value-is-code', '<dl><dt>Days</dt><dd>null</dd></dl>', '<dl><dt><code>days</code></dt><dd>null when it could not be told</dd></dl>'),
    'a value in a label': ('words', 'no-value-is-code', '<button aria-label="NaN packages">x</button>', '<button aria-label="3 packages">x</button>'),
    'the other language': ('words', 'marked-language', '<p>Tämä ei ole saatavilla, ja apteekki voi auttaa.</p>', '<p lang="fi">Tämä ei ole saatavilla, ja apteekki voi auttaa.</p>'),
    'a decimal comma in English': ('words', 'decimal-separator', '<p>Ozempic 0,25 mg</p>', '<p>Ozempic 0.25 mg, 10,000 mg</p>'),
    'a decimal point in Finnish': ('words', 'decimal-separator', '<p lang="fi">Ozempic 0.25 mg</p>', '<p lang="fi">Ozempic 0,25 mg, kello 12.30, 1.12.2026</p>'),
    'not on the list': ('claims', 'not-listed-is-not-available', OFF, OFF + '<p>This does not show that a pharmacy has it.</p>'),
    'not on the list, in Finnish': ('claims', 'not-listed-is-not-available', '<p>Burana ei ole Fimean listalla.</p>', '<p>Burana ei ole Fimean listalla. Tämä ei kerro, onko lääkettä apteekissa.</p>'),
    'left the list': ('claims', 'left-the-list-is-not-supplied', LEFT + '<p>This is not a stock check.</p>', LEFT + '<p>Leaving the list does not show that supply returned.</p>'),
    'left the list, of all packages': ('claims', 'left-the-list-is-not-supplied', LEFT, '<p>53% left the list within two weeks.</p>'),
    'left the list, of a field': ('claims', 'left-the-list-is-not-supplied', LEFT, f'<table><tr><td><code>removed_on</code></td><td>{LEFT}</td></tr></table>'),
    'a count': ('counts', 'a-count-agrees-with-its-rows', ROWS.format(4), ROWS.format(3)),
    'a broken word': ('breaks', 'no-broken-word', NARROW.format('overflow-wrap: anywhere', 'Injektioneste'), NARROW.format('overflow-wrap: anywhere', 'Injek\u00adtio\u00adneste')),
    'a mark alone': ('breaks', 'no-lone-mark', NARROW.format('overflow-wrap: anywhere', 'Burana?'), NARROW.format('', 'Buran?')),
    'a broken date': ('breaks', 'no-broken-date', '<table><td style="width: 20px">26 Dec 2026</td></table>', '<table><td style="white-space: nowrap">26 Dec 2026</td></table>'),
    'text on text': ('covered', 'text-is-not-covered', '<p>One text here</p><p style="margin-top: -34px">Another text</p>', '<p>One text here</p><p>Another text</p>'),
    'text on a line of a drawing': ('covered', 'text-is-not-covered', CHART.format(20), CHART.format(60)),
    'text over the edge of a drawing': ('covered', 'text-is-not-cut', '<svg width="100" height="30"><text x="70" y="20">Injektioneste</text></svg>', '<svg width="200" height="30"><text x="70" y="20">Injektioneste</text></svg>'),
    'marks on marks': ('covered', 'marks-are-not-covered', MARKS.format(53), MARKS.format(90)),
    'an empty screen': ('empty', 'no-empty-screen', '<p>Title</p><div style="height: 500px"></div><p>The list</p>', '<p>Title</p><p>The list</p><div style="height: 500px"></div>'),
    'a wide page': ('sideways', 'fits-the-window', '<div style="width: 900px">Wide</div>', '<div style="overflow-x: auto"><div style="width: 900px">Wide</div></div>'),
    'cut text': ('cut', 'text-is-not-cut', '<div style="width: 60px; overflow: hidden; white-space: nowrap">A long name of a medicine</div>', '<div style="width: 60px; overflow: auto; white-space: nowrap">A long name of a medicine</div>'),
    'the chosen one': ('chosen', 'chosen-can-be-seen', TABS.format('', 'auto'), TABS.format('background: navy; color: white', 'auto')),
    'the chosen one with forced colours': ('forced', 'chosen-can-be-seen', TABS.format('background: navy; color: white', 'auto'), TABS.format('outline: 3px solid navy', 'auto')),
    'no focus': ('focus', 'focus-can-be-seen', '<style>:focus { outline: none }</style><button>All</button>', '<button>All</button>'),
    'the focus under a bar': ('focus', 'nothing-under-the-bar', BAR.replace('sticky; top: 0; height: 60px', 'fixed; inset: 0') + '<button>All</button>', BAR + '<button>All</button>'),
    'a place under a bar': ('places', 'nothing-under-the-bar', BAR + '<a href="#to">To</a><div style="height: 2000px"></div><h2 id="to">Here</h2><div style="height: 2000px"></div>',
                            BAR + '<a href="#to">To</a><div style="height: 2000px"></div><h2 id="to" style="scroll-margin-top: 80px">Here</h2><div style="height: 2000px"></div>'),
    'a link to nothing': ('places', 'a-link-leads-somewhere', '<a href="#nowhere">To</a>', '<a href="#to">To</a><p id="to">Here</p>'),
    'a control that grows': ('moving', 'a-control-keeps-its-size', '<style>@keyframes a { from { transform: scale(0.5) } }</style><button style="animation: a 3s">All</button>', '<style>@keyframes a { from { opacity: 0 } }</style><button style="animation: a 3s">All</button>'),
}


@pytest.fixture(scope='module')
def answers():
    """{name of a case: (the rules that the wrong page breaks, those that the right one breaks)}"""
    if os.environ.get('REQUIRE_BROWSER'):
        from playwright import async_api
    else:
        async_api = pytest.importorskip('playwright.async_api')
    script = Path(rendered.__file__).with_name('rendered.js').read_text(encoding='utf-8')

    async def ask(browser, question, html):
        context = await browser.new_context(viewport={'width': 400, 'height': 600})
        page = await context.new_page()
        await page.route('**/*', lambda route: route.fulfill(content_type='text/html; charset=utf-8', body=f'<!doctype html><html lang="en"><head><title>A page</title></head><body><main>{html}</main></body></html>'))
        await page.goto('http://127.0.0.1/a.html')
        await page.evaluate(f'() => {{ {rendered.check_layout.SEEN}\nObject.assign(window, {{boxOf, seenPart, readable}}); }}')
        await page.evaluate(script)
        if question == 'forced':
            await page.emulate_media(forced_colors='active')
        found = {f['rule'] for f in await page.evaluate(f"rendered.{'chosen' if question == 'forced' else question}({60 if question == 'focus' else ''})")}
        await context.close()
        return found

    async def run():
        async with async_api.async_playwright() as playwright:
            browser = await playwright.chromium.launch()
            try:
                pages = [(name, question, html) for name, (question, _, wrong, right) in CASES.items() for html in (wrong, right)]
                found = await asyncio.gather(*(ask(browser, question, html) for _, question, html in pages))
                return {pages[i][0]: (found[i], found[i + 1]) for i in range(0, len(pages), 2)}
            finally:
                await browser.close()
    return asyncio.run(run())


@pytest.mark.parametrize('name', CASES)
def test_a_wrong_page_is_found_and_a_right_one_is_not(answers, name):
    wrong, right = answers[name]
    assert CASES[name][1] in wrong and not right


def test_every_question_has_a_page_that_is_wrong():
    asked = {question for question, *_ in CASES.values()} - {'forced'}
    script = Path(rendered.__file__).with_name('rendered.js').read_text(encoding='utf-8')
    assert asked == set(script[script.rindex('return {') + 8:script.rindex('};')].split(', ')) - {'enlarge'}


@pytest.mark.parametrize('address, kind', [('critical-A10AB05.html', 'critical-*.html'), ('laake/burana.html', 'laake/*.html'), ('medicine.html?vnr=012345', 'medicine.html'), ('', 'index.html'), ('critical.html#a', 'critical.html')])
def test_the_kind_of_a_page(address, kind):
    assert rendered.kind_of(address) == kind


def test_a_build_is_opened_like_the_one_it_is_compared_with(tmp_path, monkeypatch):
    monkeypatch.setattr(rendered.check_pages, 'samples', lambda site: ([], {}))
    here, base = tmp_path / 'here', tmp_path / 'base'
    for site, sizes in ((here, {'critical-A.html': 1, 'critical-B.html': 9, 'critical-C.html': 5, 'extra.html': 1}), (base, {'critical-A.html': 5, 'critical-B.html': 1, 'critical-C.html': 9, 'gone.html': 1})):
        site.mkdir()
        for name, size in sizes.items():
            (site / name).write_text('x' * size, encoding='utf-8')
    alone, like = rendered.pages_of(here)[0], rendered.like_pages_of(base, here)[0]
    assert [a for a in like if a.startswith('critical-')] == [a for a in alone if a.startswith('critical-')] and 'gone.html' in like and 'extra.html' not in like
    (here / 'style.css').write_text('@media (max-width: 660px) {}', encoding='utf-8')
    (base / 'style.css').write_text('', encoding='utf-8')
    assert rendered.Pages(None, base, here).widths == rendered.widths_of(here) != rendered.widths_of(base)


def test_the_widths_are_those_of_the_style_sheet(tmp_path):
    (tmp_path / 'a.css').write_text('@media (max-width:640px) {} @media (min-width: 900px) {} @media (min-width: 100px) {}', encoding='utf-8')
    assert rendered.widths_of(tmp_path) == [320, 640, 641, 899, 900]
