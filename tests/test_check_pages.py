"""The page checks (scripts/check_pages.py): what counts as a lost element and as a layout fault, and that a browser finds them.

The comparison and the rules run everywhere. The browser tests need Playwright with Chromium (the design job installs it;
REQUIRE_BROWSER=1 there makes a missing browser a failure, not a skip).
"""
import json
import lzma
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import check_elements
import check_layout
import check_pages


def page(*items, text=None):
    return {'items': [list(i) for i in items], 'text': text if text is not None else ' '.join(t for _, t in items)}


WARNING = ('warning', 'A package that is not on the list is not necessarily available.')
SEARCH = ('button', 'Search')


def test_a_missing_button_and_a_missing_warning_are_found():
    assert check_elements.missing(page(SEARCH, WARNING), page(text='')) == [(*SEARCH, 1), (*WARNING, 1)]


def test_the_same_page_and_new_elements_are_no_loss():
    assert check_elements.missing(page(SEARCH, WARNING), page(SEARCH, WARNING, ('button', 'Show more'))) == []


def test_dates_and_counts_are_not_compared():
    assert check_elements.missing(page(('button', 'Show 5 other packages'), ('warning', 'Checked 1.12.2026')),
                                  page(('button', 'Show 12 other packages'), text='Checked 24.1.2027')) == []


def test_a_warning_may_change_its_element_but_not_its_words():
    base = page(WARNING)
    assert check_elements.missing(base, page(text=f'About. {WARNING[1]} More.')) == []
    assert check_elements.missing(base, page(text='A package that is not on the list is available.')) == [(*WARNING, 1)]


def test_every_copy_counts():
    assert check_elements.missing(page(SEARCH, SEARCH), page(SEARCH)) == [(*SEARCH, 1)]
    assert check_elements.missing(page(WARNING, WARNING), page(text=WARNING[1])) == [(*WARNING, 1)]


def test_a_button_that_became_plain_text_or_a_menu_link_is_lost():
    assert check_elements.missing(page(SEARCH), page(('menu link', 'Search'), text='Search')) == [(*SEARCH, 1)]


def lost(kind='button', text='Show 3 packages', address='shortages.html?q=a'):
    return {'address': address, 'lang': 'en', 'width': 390, 'kind': kind, 'text': text}


def test_the_allow_list_names_page_kind_and_text():
    entry = {'page': 'shortages.html*', 'kind': 'button', 'text': 'Show 10 packages', 'reason': 'replaced by a link'}
    other = [lost(kind='warning'), lost(text='Show all'), lost(address='about.html')]
    assert check_elements.judge([lost(), *other], [entry]) == (other, [])
    assert check_elements.judge([], [entry]) == ([], [entry])


def test_an_allow_list_entry_needs_a_reason():
    with pytest.raises(ValueError):
        check_elements.judge([], [{'page': '*', 'kind': 'button', 'text': '*', 'reason': ' '}])


def test_only_the_entries_of_this_change_count():
    old, new = {'text': 'old'}, {'text': 'new'}
    assert check_elements.new_entries([old, new], [old]) == [new]


def test_the_difference_names_page_element_and_text():
    out = '\n'.join(check_elements.report([lost(), lost(address='about.html')]))
    assert "missing button: 'Show 3 packages'" in out and 'about.html, shortages.html?q=a' in out


def test_a_page_that_is_gone_is_a_loss():
    assert check_pages.losses({('a.html', '', 'en', 390): page(SEARCH)}, {}) == [
        {'address': 'a.html', 'lang': 'en', 'width': 390, 'kind': 'page', 'text': 'a.html'}]


def fault(value=15.0, rule='list-row-text', width=390, address='shortages.html', element='td.cell > span', lang='en', row=''):
    return {'rule': rule, 'value': value, 'width': width, 'address': address, 'lang': lang, 'element': element, 'row': row, 'text': 'x'}


# A fault of the base hides only as many faults of its kind as the base has.
def test_the_faults_of_the_base_are_not_new():
    base = [fault(), fault(), fault(404, 'sideways-scroll', element='body')]
    assert check_layout.compare(list(base), base) == []
    assert check_layout.compare([fault(15.5), fault(404, 'sideways-scroll', element='body')], base) == []


@pytest.mark.parametrize('worse', [fault(width=360), fault(lang='fi'), fault(address='new.html'), fault(rule='small-text', value=13), fault(row='vnr:1')])
def test_another_page_language_width_rule_or_row_is_new(worse):
    new = check_layout.compare([worse], [fault()])
    assert [(n['rule'], n['address'], n['lang'], n['width'], n['row'], n['base'], n['head']) for n in new] == [
        (worse['rule'], worse['address'], worse['lang'], worse['width'], worse.get('row', ''), 0, 1)]


def test_one_more_occurrence_is_new_and_names_the_head_elements():
    base = [fault(404, 'sideways-scroll', element='body'), fault()]
    new = check_layout.compare([*base, fault(element='li > a')], base)
    assert [(n['rule'], n['base'], n['head']) for n in new] == [('list-row-text', 1, 2)]
    assert sorted(f['element'] for f in new[0]['faults']) == ['li > a', 'td.cell > span']


def test_the_count_of_a_kind_decides_not_the_element_or_the_size():
    assert check_layout.compare([fault(14.5, element='b > i')], [fault(15.9)]) == []
    assert check_layout.compare([fault(2184, 'sideways-scroll', element='body')], [fault(404, 'sideways-scroll', element='body')]) == []
    assert check_layout.compare([fault()], [fault(), fault()]) == []


def test_a_keyed_row_is_counted_for_its_key_and_rule():
    one, two = fault(row='vnr:010168'), fault(row='vnr:131443')
    assert check_layout.compare([one, two], [one, two]) == [] and check_layout.compare([two, one], [one, two]) == []
    new = check_layout.compare([one, one], [one])
    assert [(n['row'], n['base'], n['head']) for n in new] == [('vnr:010168', 1, 2)]
    assert [n['row'] for n in check_layout.compare([two], [one])] == ['vnr:131443']          # the fault moved to another package
    assert [n['row'] for n in check_layout.compare([fault()], [one])] == ['']                # a row that lost its key: its fault is counted without one


def test_the_same_key_in_several_rows_counts_together():
    one = fault(row='vnr:010168')
    assert check_layout.compare([one, one, fault(rule='small-text', value=13, row='vnr:010168')], [one, one]) != []
    assert check_layout.compare([one, one], [one, one]) == []                                # a reorder of the two rows gives the same counts


def test_the_report_names_page_width_rule_counts_and_head_elements():
    out = '; '.join(check_layout.report(check_layout.compare([fault(), fault(element='li > a')], [fault()])))
    assert 'shortages.html [en 390 px] list-row-text: base 1, head 2' in out and 'li > a' in out and 'td.cell > span' in out
    assert 'vnr:7' in '; '.join(check_layout.report(check_layout.compare([fault(row='vnr:7')], [])))


def test_no_list_of_exempt_components_is_left():
    assert not (ROOT / 'design-checks/layout-known.json').exists()


def test_content_that_starts_below_the_middle_of_the_desktop_screen_is_a_fault():
    rules = lambda top, width=1440: [f['rule'] for f in check_layout.judge({'found': [], 'firstContent': top}, 'a.html', 'en', width)]
    assert rules(120) == [] and rules(460) == ['empty-first-screen'] and rules(None) == ['empty-first-screen']
    assert rules(2000, width=390) == []


def test_the_shards_are_all_the_visits_once():
    todo = [(f'{n}.html', '') for n in range(10)]
    parts = [check_pages.shard_of(todo, (n, 3)) for n in (1, 2, 3)]
    assert sorted(v for part in parts for v in part) == sorted(todo)


# ---- In a browser

GOOD = '''<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{margin:0;font-size:18px}main{padding:16px}li{font-size:16px}.note{font-size:15px}button{font:inherit}</style></head><body>
<header><nav><a href="a.html">Home</a></nav></header>
<main><h1>Title</h1><ul><li>Row</li></ul><button>Search</button><p class="note">This is not a stock check.</p>
<div style="overflow-x:auto"><div style="width:900px">A wide table in its own box</div></div></main></body></html>'''


@pytest.fixture(scope='module')
def browser():
    if os.environ.get('REQUIRE_BROWSER'):
        from playwright import sync_api
    else:
        sync_api = pytest.importorskip('playwright.sync_api')
    with sync_api.sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        yield chromium
        chromium.close()


def opened(browser, html, width):
    view = browser.new_page(viewport={'width': width, 'height': 900})
    view.set_content(html)
    return view


def rules(browser, html, width=360):
    view = opened(browser, html, width)
    found = check_layout.judge(view.evaluate(check_layout.probe_script()), 'a.html', 'en', width)
    view.close()
    return {f['rule'] for f in found}


def collected(browser, html):
    view = opened(browser, html, 390)
    out = view.evaluate(check_elements.COLLECT, check_elements.arguments())
    view.close()
    return out


@pytest.mark.parametrize('width', [360, 390])
@pytest.mark.parametrize('break_after_slash', [False, True])
def test_medicine_heading_may_wrap_after_a_slash_but_not_inside_metformin(browser, width, break_after_slash):
    # 16 columns fit "Sitagliptin/Metf". A break opportunity at the slash keeps both words whole.
    separator = '<span class="sb"><wbr></span>' if break_after_slash else ''
    heading = f'<h1 style="font:24px monospace;width:16ch;overflow-wrap:anywhere">Sitagliptin/{separator}Metformin STADA</h1>'
    view = opened(browser, GOOD.replace('<h1>Title</h1>', heading), width)
    measured = view.evaluate(check_layout.probe_script())
    view.close()
    faults = check_layout.judge(measured, 'laake/example.html', 'fi', width)
    if break_after_slash:
        assert not faults
    else:
        report = check_layout.report(check_layout.compare(faults, faults))
        assert len(report) == 1 and f'laake/example.html [fi {width} px] heading-word-break' in report[0] and 'Metf | ormin' in report[0]
        assert not check_layout.judge(measured, 'other.html', 'fi', width)


@pytest.mark.parametrize('width', [360, 390])
@pytest.mark.parametrize('mark', ['', '\u00ad'])
def test_medicine_heading_wraps_at_a_soft_hyphen_only(browser, width, mark):
    word = f'saatavuus{mark}häiriölista'
    heading = f'<h1 style="font:24px monospace;width:12ch;overflow-wrap:anywhere">{word}</h1>'
    view = opened(browser, GOOD.replace('<h1>Title</h1>', heading), width)
    # Verify the marked example actually wraps before the second part.
    split = view.locator('h1').evaluate("""h => {
        const range = document.createRange(), node = h.firstChild;
        const top = i => {
            range.setStart(node, i);
            range.setEnd(node, i + 1);
            return [...range.getClientRects()].at(-1).top;
        };
        return [...node.data].findIndex((_, i) => top(i) > top(0));
    }""")
    measured = view.evaluate(check_layout.probe_script())
    view.close()
    faults = check_layout.judge(measured, 'laake/example.html', 'fi', width)
    if mark:
        assert split == word.index('h') and not faults
    else:
        assert split > 0
        assert [f['text'] for f in faults if f['rule'] == 'heading-word-break'] == [word[:split] + ' | ' + word[split:]]


def test_a_sound_page_has_no_layout_fault(browser):
    assert rules(browser, GOOD) == set()
    assert rules(browser, GOOD, 1440) == set()


@pytest.mark.parametrize('added, rule', [
    ('<div style="width:420px">Too wide</div>', 'sideways-scroll'),
    ('<div style="width:100px"><span style="white-space:nowrap">A line that is far too long for it</span></div>', 'overflows-container'),
    ('<div style="width:100px;overflow:hidden"><p style="white-space:nowrap;margin:0">A line that is cut off at the side</p></div>', 'clipped-text'),
    ('<p style="font-size:13px">Tiny</p>', 'small-text'),
    ('<ul><li><span style="font-size:15px">Detail</span></li></ul>', 'list-row-text'),
    ('<style>body{font-size:16px}</style>', 'body-text'),
])
def test_the_browser_finds_each_layout_fault(browser, added, rule):
    assert rule in rules(browser, GOOD.replace('<h1>', added + '<h1>'))


def test_the_browser_finds_an_empty_first_screen(browser):
    assert rules(browser, GOOD.replace('<main>', '<main style="padding-top:600px">'), 1440) == {'empty-first-screen'}


def test_text_for_screen_readers_is_not_measured(browser):
    assert rules(browser, GOOD.replace('<h1>', '<span style="position:absolute;width:1px;height:1px;overflow:hidden;font-size:10px">Read aloud</span><h1>')) == set()


def test_the_browser_collects_buttons_menu_links_and_warnings(browser):
    got = collected(browser, GOOD)
    assert got['items'] == [['button', 'Search'], ['menu link', 'Home'], ['warning', 'This is not a stock check.']]


@pytest.mark.parametrize('before, after, kind', [
    ('<button>Search</button>', '', 'button'),
    ('<a href="a.html">Home</a>', '', 'menu link'),
    ('<p class="note">This is not a stock check.</p>', '', 'warning'),
    ('<p class="note">', '<p class="note" style="display:none">', 'warning'),
])
def test_the_browser_sees_what_was_removed_or_hidden(browser, before, after, kind):
    changed = GOOD.replace(before, after)
    assert [k for k, _, _ in check_elements.missing(collected(browser, GOOD), collected(browser, changed))] == [kind]


# Blocker 2: a small negative margin or a transform does not excuse a box that is wider than its container.
@pytest.mark.parametrize('style', ['margin-left:-2px', 'transform:translateX(1px)'])
def test_a_box_wider_than_its_container_is_found_inside_the_window(browser, style):
    html = GOOD.replace('<h1>', f'<div style="width:100px;margin-left:20px"><div style="width:150px;height:20px;{style}"></div></div><h1>')
    assert 'overflows-container' in rules(browser, html)


def test_a_bleed_that_the_negative_margin_declares_is_no_fault(browser):
    assert rules(browser, GOOD.replace('<h1>', '<div style="width:100px;margin-left:20px"><div style="margin-right:-44px;height:20px"></div></div><h1>')) == set()


# Blocker 3: only text that can be seen counts for the first screen.
def test_clipped_text_above_the_content_does_not_fill_the_first_screen(browser):
    html = GOOD.replace('<main>', '<main><div style="height:20px;overflow:hidden"><h2 style="position:relative;top:-300px;margin:0">Clipped away</h2></div>'
                        '<div style="height:1000px"></div>')
    assert 'empty-first-screen' in rules(browser, html, 1440)


# Blocker 5: a warning that cannot be seen is gone.
STALE = '<p class="stale">The list may be out of date.</p>'


@pytest.mark.parametrize('hidden', [
    '<div style="opacity:0">{}</div>', '<div style="height:0;overflow:hidden">{}</div>', '<div style="height:6px;overflow:hidden">{}</div>',
    '<div style="position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)">{}</div>', '<div style="clip-path:inset(50%)">{}</div>',
    '<div style="position:absolute;left:-9999px">{}</div>', '<div style="color:transparent">{}</div>',
])
def test_an_invisible_data_age_warning_is_lost(browser, hidden):
    base = GOOD.replace('<h1>', STALE + '<h1>')
    got = check_elements.missing(collected(browser, base), collected(browser, base.replace(STALE, hidden.format(STALE))))
    assert [(k, t) for k, t, _ in got] == [('warning', 'The list may be out of date.')]


def test_a_warning_in_a_fold_that_the_reader_can_open_is_kept(browser):
    base = GOOD.replace('<h1>', STALE + '<h1>')
    view = opened(browser, base.replace(STALE, f'<details><summary>More</summary>{STALE}</details>'), 390)
    view.evaluate(check_pages.OPEN_FOLDS)
    after = view.evaluate(check_elements.COLLECT, check_elements.arguments())
    view.close()
    assert check_elements.missing(collected(browser, base), after) == []


# Blocker 4: the safety and freshness notes are listed by their text key, so one cannot go just because of its markup or wording.
def about_page(tmp_path, html_change=lambda h: h):
    import assets
    import pages
    assets.publish(tmp_path)
    meta = dict(pages.PAGES['about'], script='about.js')
    (tmp_path / 'about.html').write_text(html_change(pages.document('about', pages.about(), meta=meta)), encoding='utf-8')


@pytest.mark.parametrize('lang', ['en', 'fi'])
def test_removing_a_real_limit_from_the_about_page_is_a_loss(browser, tmp_path, lang):
    views = {}
    for name, change in (('base', lambda h: h), ('head', lambda h: re.sub(r'<li data-i18n="aboutLim3">.*?</li>', '', h, count=1))):
        about_page(tmp_path / name, change)
        server = check_pages.serve(tmp_path / name)
        view = browser.new_page()
        view.add_init_script(f"localStorage.setItem('language', '{lang}')")
        view.goto(f'http://127.0.0.1:{server.server_port}/about.html')
        view.wait_for_selector('html[data-app-ready="true"]', state='attached')
        views[name] = view.evaluate(check_elements.COLLECT, check_elements.arguments())
        view.close()
        server.shutdown()
    lost = [text for kind, text, _ in check_elements.missing(views['base'], views['head']) if kind == 'warning']
    expected = {'en': 'A package that leaves the list is not proof that supply is back.', 'fi': None}[lang]
    assert len(lost) == 1 and (expected is None or lost[0] == expected)


def test_every_listed_safety_key_is_a_text_in_both_languages():
    script = "const c = new Function(require('fs').readFileSync('site/i18n.js', 'utf8') + ';return copy')(); console.log(JSON.stringify({en: c.en, fi: c.fi}))"
    texts = json.loads(subprocess.run(['node', '-e', script], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', check=True).stdout)
    assert {f'aboutLim{n}' for n in range(1, 6)} | {f'aboutNot{n}' for n in (1, 2, 3)} | {'stale', 'ptInfoStock'} <= set(check_elements.SAFETY_KEYS)
    for key in check_elements.SAFETY_KEYS:
        assert all(isinstance(texts[lang].get(key), str) for lang in ('en', 'fi')), key


# The research page: its questions are visited from the menu of the built page, and each note of a question is protected.
def item(vnr, **extra):
    return {'vnr': vnr, 'name': {'fi': 'Ketiapiini', 'en': 'Quetiapine'}, 'strength': '50 mg', 'form': 'depottabletti', 'packs': 1, **extra}


RESEARCH_SUMMARY = {
    'v': 2, 'archive_start': '2024-11-18', 'snapshot_date': '2026-12-05', 'source_metadata': {}, 'generated_at': '2026-12-05T05:00:00+00:00',
    'last_checked': None, 'kanta': {'version': '2026.024'},
    'a': {'count': 7, 'total': 40, 'rows': [item(f'{100000 + i}', end='2027-04-19') for i in range(7)]},
    'b': {'n': 100, 'within': 54, 'within_after': 40, 'later': 40, 'later_listed': 25, 'earlier': 6, 'median_late': 35, 'from': '2026-09-15',
          'to': '2026-11-21', 'first_capture': '2026-09-15', 'last_capture': '2026-12-05'},
    'c': {'from': '2026-11-28', 'to': '2026-12-05', 'days': 7, 'new': 3, 'left': 2, 'upcoming': 1, 'reached': 1, 'new_unlisted': 0, 'left_unlisted': 0,
          'new_rows': [item('200000', date='2026-12-08', upcoming=True, no_other=True), item('200001', packs=2, date='2026-11-30', upcoming=False, no_other=False)],
          'left_rows': [item('300000', date='2026-12-05', reached=True), item('300001', date='2026-12-05', reached=False)]},
    'd': {'first_capture': '2026-09-15', 'last_capture': '2026-12-05', 'median': 47, 'lower': 41, 'upper': 53, 'periods': 1200, 'ended': 545,
          'listed_age': 94, 'groups': [{'code': 'C', 'median': 43, 'lower': 33, 'upper': 59, 'periods': 169, 'listed': 82},
                                       {'code': 'J', 'median': 63, 'lower': 30, 'upper': 92, 'periods': 89, 'listed': 52},
                                       {'code': 'N', 'median': 56, 'lower': 41, 'upper': None, 'periods': 299, 'listed': 185}]},
    'e': {'count': 8, 'now': 6, 'median_away': 28, 'first_capture': '2026-09-15', 'last_capture': '2026-12-05', 'days': 81, 'unlisted': 1,
          'rows': [item('400000', times=3, now=False, since='2026-10-27'), item('400001', packs=2, times=2, now=True, since='2026-12-04')]
          + [item(f'{100000 + i}', times=2, now=True, since='2026-12-01') for i in range(4)]},
}
RESEARCH_MOVES = {'v': 1, 'generated_at': RESEARCH_SUMMARY['generated_at'], 'f': {
    'from': '2026-11-05', 'to': '2026-12-05', 'days': 30, 'listed': 100, 'moved': 36, 'later': 28, 'earlier': 6,
    'both': 2, 'moves_later': 34, 'moves_earlier': 9, 'bands': [8, 7, 14, 5], 'median_later': 31, 'median_earlier': 18}}
RESEARCH_NEXT = {'v': 1, 'generated_at': RESEARCH_SUMMARY['generated_at'], 'g': {
    'cases': 317, 'none': 249, 'some': 64, 'all': 4, 'no_other': 19, 'packs': 1870, 'packs_listed': 87, 'days': 30,
    'from': '2026-09-23', 'to': '2026-11-05', 'first_capture': '2026-09-15', 'last_capture': '2026-12-05'}}
# A note of the research page: its key, the question it is in, the element, and the start of its text in English and Finnish.
RESEARCH_NOTES = [
    ('rsDApprox', 'how-long', '.rs-warn', 'This is an estimate.', 'Tämä on arvio.'),
    ('rsEArchive', 'come-back', '.rs-warn', 'The archive covers', 'Arkisto kattaa'),
    ('rsGWarn', 'other-packs-next', '.rs-warn', 'A pack that is not on the list', 'Listalta puuttuvaa pakkausta'),
    ('rsDShort', 'how-long', '.rs-counts', 'Time from the reported start', 'Aika ilmoitetusta alusta'),
]
RESEARCH_QUESTIONS = ('no-other-pack', 'other-packs-next', 'end-dates', 'date-moves', 'this-week', 'how-long', 'come-back')


def research_site(folder):
    """The research page as the build writes it, with a summary file of the same shape as the build's."""
    import assets
    import pages
    assets.publish(folder)
    (folder / 'research.html').write_text(pages.document('research', pages.research(), meta=dict(pages.PAGES['research'], script='research.js')),
                                          encoding='utf-8')
    (folder / 'r').mkdir(exist_ok=True)
    (folder / 'r/summary.json').write_text(json.dumps(RESEARCH_SUMMARY), encoding='utf-8')
    (folder / 'r/date-moves.json').write_text(json.dumps(RESEARCH_MOVES), encoding='utf-8')
    (folder / 'r/next-listed.json').write_text(json.dumps(RESEARCH_NEXT), encoding='utf-8')
    (folder / 'r/end-dates.json').write_text(json.dumps({'v': 1, 'generated_at': RESEARCH_SUMMARY['generated_at'], 'uncertain': 3}), encoding='utf-8')


REMOVE_NOTE = """([question, selector, start]) => {
    const note = [...document.getElementById('rs-panel-' + question).querySelectorAll(selector)].find(e => e.textContent.trim().startsWith(start));
    note.remove();
}"""


def research_view(browser, folder, lang, question, note=None):
    """What the check collects from the research page at one question, with one note removed when `note` is given."""
    server = check_pages.serve(folder)
    view = browser.new_page()
    try:
        view.add_init_script(f"localStorage.setItem('language', '{lang}')")
        view.goto(f'http://127.0.0.1:{server.server_port}/research.html#{question}')
        # Some questions come from files of their own, after the page is drawn: all of them are there before anything is collected.
        for each in RESEARCH_QUESTIONS:
            view.wait_for_selector(f'#rs-panel-{each}', state='attached', timeout=15000)
        if note:
            view.evaluate(REMOVE_NOTE, list(note))
        return view.evaluate(check_elements.COLLECT, check_elements.arguments())
    finally:
        view.close()
        server.shutdown()


@pytest.mark.parametrize('lang', ['en', 'fi'])
def test_a_research_page_has_no_loss_against_itself(browser, tmp_path, lang):
    research_site(tmp_path)
    assert check_elements.missing(research_view(browser, tmp_path, lang, 'how-long'), research_view(browser, tmp_path, lang, 'how-long')) == []


@pytest.mark.parametrize('lang', ['en', 'fi'])
@pytest.mark.parametrize('key, question, selector, en, fi', RESEARCH_NOTES, ids=[n[0] for n in RESEARCH_NOTES])
def test_removing_a_research_note_is_a_loss(browser, tmp_path, lang, key, question, selector, en, fi):
    research_site(tmp_path)
    start = {'en': en, 'fi': fi}[lang]
    base = research_view(browser, tmp_path, lang, question)
    head = research_view(browser, tmp_path, lang, question, (question, selector, start))
    lost = check_elements.missing(base, head)
    assert [(kind, text.startswith(start), count) for kind, text, count in lost] == [('warning', True, 1)], key


SIXTH = "  {key: 'a', id: 'new-one', text: 'rsA', value: () => '1', body: () => [el('p', 'rs-answer', 'A sixth answer')]},\n"


def research_checkout(folder, edit=None, sixth=None, css='', summary=None):
    """A checkout with only the research page, as built, for the page check. `edit(text)` changes the script of the page; a `sixth`
    entry is added to the menu; it answers from the data of the first question, as the summary file has exactly the keys of the five."""
    site = folder / 'site'
    site.mkdir(parents=True)
    research_site(site)
    if edit or sixth:
        script = next(site.glob('assets/research.*.js'))
        text = script.read_text(encoding='utf-8')
        if sixth:
            assert '\n];\n\n// Opens one question' in text
            text = text.replace('\n];\n\n// Opens one question', ',\n' + sixth.rstrip(',\n') + '\n];\n\n// Opens one question')
        changed = edit(text) if edit else text
        assert changed != text or not edit, 'the edit found nothing to change'
        script.write_text(changed, encoding='utf-8')
    if css:
        sheet = next(site.glob('assets/style.*.css'))
        sheet.write_text(sheet.read_text(encoding='utf-8') + '\n' + css, encoding='utf-8')
    if summary:
        (site / 'r/summary.json').write_text(json.dumps(summary(json.loads((site / 'r/summary.json').read_text(encoding='utf-8')))), encoding='utf-8')
    return folder


def page_check(head, base=None):
    """(exit code, output) of the page check on a checkout, against a base checkout."""
    command = [sys.executable, '-B', str(ROOT / 'scripts/check_pages.py'), '--root', str(head)] + (['--base', str(base)] if base else [])
    done = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    return done.returncode, done.stdout + done.stderr


@pytest.fixture(scope='module')
def research_base(browser, tmp_path_factory):
    return research_checkout(tmp_path_factory.mktemp('base'))


def visit_count(out):
    return int(re.match(r'(\d+) visits in', out).group(1))


@pytest.fixture(scope='module')
def base_visits(research_base):
    """The visits of the page and its questions in the source as it is, whatever number of questions it has."""
    return visit_count(page_check(research_base, research_base)[1])


def test_the_five_questions_pass_against_themselves(research_base, tmp_path):
    code, out = page_check(research_checkout(tmp_path), research_base)
    assert code == 0, out
    assert '0 losses' in out and 'research question' not in out


@pytest.mark.parametrize('entry', [SIXTH, SIXTH.replace("'a'", '"a"').replace("id: 'new-one'", 'id: "new-one"'),
                                   "  {key:'a',id:`new-one`,text:'rsA',value:()=>'1',body:()=>[el('p','rs-answer','A sixth answer')]},\n"],
                         ids=['single quotes', 'double quotes', 'backticks, no spaces'])
def test_a_new_valid_question_is_visited_and_is_no_fault_or_loss(research_base, base_visits, tmp_path, entry):
    code, out = page_check(research_checkout(tmp_path, sixth=entry), research_base)
    assert code == 0, out
    assert '0 losses' in out and 'research question' not in out
    assert 'Layout: 0 fault counts above the base' in out
    assert visit_count(out) == base_visits + 1, out  # the new question is visited, whatever the source style


def test_a_new_question_is_visited_on_the_head_only(research_base, base_visits, tmp_path):
    """The page and its questions are visited on both sites; the new one only on the head, so the base has one visit fewer (10 views each: a load at each measured width and language)."""
    head = research_checkout(tmp_path, sixth=SIXTH)
    _, out = page_check(head, research_base)
    assert visit_count(out) == base_visits + 1 and f'{10 * base_visits} base page views compared; 0 losses' in out, out


def test_a_new_question_whose_hash_matches_nothing_fails(research_base, tmp_path):
    head = research_checkout(tmp_path, sixth=SIXTH.replace("id: 'new-one'", "id: 'new one'"))
    code, out = page_check(head, research_base)
    assert code == 1 and "research question research.html#new one" in out, out


def test_a_new_question_with_an_empty_panel_fails(research_base, tmp_path):
    head = research_checkout(tmp_path, sixth=SIXTH.replace("[el('p', 'rs-answer', 'A sixth answer')]", '[]'))
    code, out = page_check(head, research_base)
    assert code == 1 and 'its panel is empty' in out, out


def test_a_menu_entry_that_shows_the_default_panel_fails(research_base, tmp_path):
    # The panel is written with another id than the button names: the address shows the first question.
    head = research_checkout(tmp_path, sixth=SIXTH, edit=lambda t: t.replace("'data-q': q.id, 'aria-labelledby'", "'data-q': q.id === 'new-one' ? 'other' : q.id, 'aria-labelledby'"))
    code, out = page_check(head, research_base)
    assert code == 1 and 'research.html#new-one' in out and 'research question' in out, out


def test_a_menu_that_cannot_be_read_is_an_error(research_base, tmp_path):
    head = research_checkout(tmp_path, edit=lambda t: t.replace("el('ul', 'rs-menu')", "el('ul', 'menu')"))
    code, out = page_check(head, research_base)
    assert code != 0 and 'no readable menu' in out, out


def test_a_question_that_is_gone_is_a_loss_unless_it_is_allowed(research_base, tmp_path):
    head = research_checkout(tmp_path, edit=lambda t: t.replace("{key: 'e', id: 'come-back'", "{key: 'z', id: 'come-back'"))
    code, out = page_check(head, research_base)
    assert code == 1 and "missing question: 'come-back'" in out, out
    allowed = [{'kind': 'question', 'page': 'research.html#come-back', 'text': 'come-back', 'reason': 'The question moved to the data page.'},
               {'kind': 'button', 'page': 'research.html*', 'text': '*come back*', 'reason': 'Its menu button went with the question.'},
               {'kind': 'button', 'page': 'research.html*', 'text': '*palanneet*', 'reason': 'Its menu button went with the question.'}]
    (head / 'design-checks').mkdir()
    (head / 'design-checks/removed-allowed.json').write_text(json.dumps(allowed), encoding='utf-8')
    (research_base / 'design-checks').mkdir(exist_ok=True)
    (research_base / 'design-checks/removed-allowed.json').write_text('[]', encoding='utf-8')
    code, out = page_check(head, research_base)
    assert code == 0 and '; 0 losses' in out, out


def test_a_removed_note_of_a_kept_question_is_a_loss(research_base, tmp_path):
    head = research_checkout(tmp_path, edit=lambda t: t.replace("el('p', 'rs-warn', t.rsBNotProof),", ''))
    code, out = page_check(head, research_base)
    assert code == 1 and 'missing warning' in out, out


# ---- Round 2 of the review of the page checks: the bare address, a readable answer, both languages and widths, one allow-list entry.
MARKER = '\n];\n\n// Opens one question'


def after_questions(code):
    """An edit of the page script that runs `code` once the questions are declared."""
    return lambda t: t.replace(MARKER, f'\n];\n{code}\n\n// Opens one question', 1)


@pytest.mark.parametrize('code, sixth', [('QUESTIONS.reverse();', None), ('QUESTIONS.unshift(QUESTIONS.pop());', SIXTH)], ids=['reordered menu', 'new question first'])
def test_the_bare_address_is_compared_for_load_layout_and_controls_only(research_base, tmp_path, code, sixth):
    """The address without a question shows whichever question the menu lists first: its panel is not compared with the base's."""
    code_, out = page_check(research_checkout(tmp_path, sixth=sixth, edit=after_questions(code)), research_base)
    assert code_ == 0, out
    assert '; 0 losses' in out and 'Layout: 0 fault counts above the base' in out and 'research question' not in out


def test_a_note_that_is_lost_from_a_question_is_still_found_when_the_menu_is_reordered(research_base, tmp_path):
    head = research_checkout(tmp_path, edit=lambda t: after_questions('QUESTIONS.reverse();')(t.replace("el('p', 'rs-warn', t.rsBNotProof),", '')))
    code, out = page_check(head, research_base)
    assert code == 1 and 'missing warning' in out and 'research.html#end-dates' in out, out


NO_ANSWER = SIXTH.replace("[el('p', 'rs-answer', 'A sixth answer')]", '[]').replace("text: 'rsA',", "text: 'rsA', mark: 'rsDMark',")


def test_a_question_with_a_mark_and_a_heading_but_no_answer_fails(research_base, tmp_path):
    code, out = page_check(research_checkout(tmp_path, sixth=NO_ANSWER), research_base)
    assert code == 1 and 'research.html#new-one' in out and 'no readable answer' in out, out


@pytest.mark.parametrize('css', [
    '.rs-panel[data-q="new-one"]{visibility:hidden}',
    '.rs-panel[data-q="new-one"]{opacity:0}',
    '.rs-panel[data-q="new-one"] .rs-answer{display:none}',
    '.rs-panel[data-q="new-one"] .rs-answer{color:transparent}',
    '.rs-panel[data-q="new-one"] .rs-answer{font-size:0}',
    '.rs-panel[data-q="new-one"] .rs-answer{position:absolute;left:-9999px}',
    '.rs-q[data-q="new-one"]{display:none}',
    '.rs-q[data-q="new-one"]{visibility:hidden}',
    '.rs-panel[data-q="new-one"]{display:none}',
], ids=['panel invisible', 'panel transparent', 'answer display none', 'answer transparent', 'answer no size', 'answer off screen', 'button display none', 'button invisible', 'panel display none'])
def test_a_question_that_a_stylesheet_hides_fails(research_base, tmp_path, css):
    code, out = page_check(research_checkout(tmp_path, sixth=SIXTH, css=css), research_base)
    assert code == 1 and 'research.html#new-one' in out, out


FINNISH_ONLY = "language === 'fi'"


@pytest.mark.parametrize('condition, where', [("language === 'fi'", 'only in Finnish'), ("language === 'en'", 'only in English'),
                                              ('innerWidth < 600', 'only on a phone'), ('innerWidth >= 600', 'only on a desktop')])
def test_a_question_that_one_language_or_one_width_shows_fails(research_base, tmp_path, condition, where):
    edit = lambda t: t.replace('QUESTIONS.filter(q => data[q.key])', f"QUESTIONS.filter(q => data[q.key] && (q.id !== 'new-one' || {condition}))")
    code, out = page_check(research_checkout(tmp_path, sixth=SIXTH, edit=edit), research_base)
    assert code != 0 and 'new-one' in out and 'not in every language and width' in out, (where, out)


def test_a_declared_question_whose_summary_key_is_missing_is_an_error(research_base, tmp_path):
    code, out = page_check(research_checkout(tmp_path, sixth=SIXTH.replace("key: 'a'", "key: 'z'")), research_base)
    assert code != 0 and 'new-one' in out and "summary has no 'z'" in out, out


def test_a_declared_question_whose_data_is_null_is_named_and_is_no_error(research_base, tmp_path):
    def empty(summary):
        summary['d'] = None
        return summary
    base = research_checkout(tmp_path / 'base', summary=empty)
    code, out = page_check(research_checkout(tmp_path / 'head', summary=empty), base)
    assert code == 0 and "'how-long' has no data" in out, out


def test_one_entry_for_a_removed_question_covers_its_button_and_panel_only(research_base, tmp_path):
    head = research_checkout(tmp_path, edit=lambda t: t.replace("{key: 'e', id: 'come-back'", "{key: 'z', id: 'come-back'"))
    (head / 'design-checks').mkdir()
    (head / 'design-checks/removed-allowed.json').write_text(json.dumps([
        {'kind': 'question', 'page': 'research.html#come-back', 'text': 'come-back', 'reason': 'The question moved to the data page.'}]), encoding='utf-8')
    (research_base / 'design-checks').mkdir(exist_ok=True)
    (research_base / 'design-checks/removed-allowed.json').write_text('[]', encoding='utf-8')
    code, out = page_check(head, research_base)
    assert code == 0 and '; 0 losses' in out and 'note: this new allow-list entry matches nothing' not in out, out


def test_an_unrelated_button_or_note_still_needs_its_own_entry(research_base, tmp_path):
    def edit(t):
        t = t.replace("{key: 'e', id: 'come-back'", "{key: 'z', id: 'come-back'")
        t = t.replace("el('p', 'rs-warn', t.rsBNotProof),", '')
        return t.replace("el('p', 'rs-warn', t.rsDApprox),", '')
    head = research_checkout(tmp_path, edit=edit)
    (head / 'design-checks').mkdir()
    (head / 'design-checks/removed-allowed.json').write_text(json.dumps([
        {'kind': 'question', 'page': 'research.html#come-back', 'text': 'come-back', 'reason': 'The question moved to the data page.'}]), encoding='utf-8')
    code, out = page_check(head, research_base)
    assert code == 1 and 'missing warning' in out and 'research.html#how-long' in out and "missing question" not in out, out
    assert 'come back' not in out.lower() and 'palanneet' not in out.lower(), out


def test_a_loss_that_belongs_to_another_loss_is_allowed_with_it():
    owner = {'address': 'research.html#a', 'lang': 'en', 'width': 390, 'kind': 'question', 'text': 'a'}
    part = {'address': 'research.html', 'lang': 'en', 'width': 390, 'kind': 'button', 'text': 'A?', 'with': owner}
    other = {'address': 'research.html', 'lang': 'en', 'width': 390, 'kind': 'button', 'text': 'B?'}
    entry = {'kind': 'question', 'page': 'research.html#a', 'text': 'a', 'reason': 'moved'}
    assert check_elements.judge([owner, part, other], [entry]) == ([other], [])
    assert check_elements.judge([owner, part, other], []) == ([owner, part, other], [])

# ---- Round 3 of the review of the page checks: one definition of a valid research question panel, judged at every width and language.
# A panel is valid when: the address shows one question (the bare address opens one default question), its menu button can be seen, its panel
# is the only one shown and can be seen, and it holds an answer that can be read (not a heading, mark, warning or method note).
RENDERED = '  show(open);\n}\nfunction loadResearch'


def at_render(code):
    """An edit of the page script that runs `code` once the page is drawn (`panels` is the box of the panels)."""
    return lambda t: t.replace(RENDERED, f'  show(open);\n  {code}\n}}\nfunction loadResearch', 1)


def failed(research_base, tmp_path, where, **kw):
    code, out = page_check(research_checkout(tmp_path, **kw), research_base)
    assert code == 1 and 'research question ' + where in out, out
    return out


def passes(research_base, tmp_path, **kw):
    code, out = page_check(research_checkout(tmp_path, **kw), research_base)
    assert code == 0 and '; 0 losses' in out and 'Layout: 0 fault counts above the base' in out and 'research question' not in out, out


# P1: the address without a question is judged on its own, on the untouched page.
def test_a_bare_address_that_opens_no_question_fails(research_base, tmp_path):
    out = failed(research_base, tmp_path, 'research.html (', edit=lambda t: t.replace(RENDERED, '  show(fromAddress());\n}\nfunction loadResearch', 1))
    assert 'opens 0 questions' in out


def test_a_bare_address_whose_default_panel_is_hidden_fails(research_base, tmp_path):
    out = failed(research_base, tmp_path, 'research.html (', edit=at_render("if (!fromAddress()) panels.style.display = 'none';"))
    assert 'cannot be seen' in out


def test_a_bare_address_with_a_harmless_inline_style_passes(research_base, tmp_path):
    passes(research_base, tmp_path, edit=at_render("if (!fromAddress()) panels.style.display = 'grid';"))


def test_a_layout_fault_that_needs_the_inline_display_of_the_bare_address_is_found(research_base, tmp_path):
    """The collector left the inline `display` of the panels removed, so a fault that depended on it was never measured."""
    head = research_checkout(tmp_path, edit=at_render("if (!fromAddress()) { panels.style.display = 'grid'; panels.style.gridTemplateColumns = '1800px'; }"))
    code, out = page_check(head, research_base)
    assert code == 1 and 'research.html [' in out and 'Layout: 0 fault counts above the base' not in out, out


def test_a_real_overflow_of_the_bare_address_still_fails(research_base, tmp_path):
    head = research_checkout(tmp_path, edit=at_render("if (!fromAddress()) panels.style.width = '1800px';"))
    code, out = page_check(head, research_base)
    assert code == 1 and 'Layout: 0 fault counts above the base' not in out, out


def test_collecting_the_bare_address_changes_nothing_on_the_page(browser, tmp_path):
    research_site(tmp_path)
    server = check_pages.serve(tmp_path)
    view = browser.new_page()
    try:
        view.goto(f'http://127.0.0.1:{server.server_port}/research.html')
        view.wait_for_selector('.rs-panel', state='attached')
        before = view.evaluate('document.documentElement.outerHTML')
        collected = view.evaluate(check_elements.COLLECT, check_elements.arguments(check_pages.BARE_SKIP))
        assert view.evaluate('document.documentElement.outerHTML') == before
        assert 'Show all' not in collected['text'] and not any('rs-' in t for _, t in collected['items'])
        everything = view.evaluate(check_elements.COLLECT, check_elements.arguments())
        assert len(everything['text']) > len(collected['text'])
    finally:
        view.close()
        server.shutdown()


# P2: the panel is valid at every width of the design gate (360, 390, 768, 1024, 1440) and in both languages.
SHEET = '.rs-panel[data-q="new-one"]'


@pytest.mark.parametrize('css, width', [
    (f'@media (max-width:370px){{{SHEET} .rs-answer{{display:none}}}}', '360'),
    (f'@media (min-width:1000px) and (max-width:1100px){{{SHEET} .rs-answer{{display:none}}}}', '1024'),
    (f'@media (min-width:760px) and (max-width:780px){{{SHEET} .rs-answer{{color:transparent}}}}', '768'),
    ('@media (max-width:370px){.rs-q[data-q="new-one"]{display:none}}', '360'),
    (f'@media (min-width:1000px) and (max-width:1100px){{{SHEET}{{display:none}}}}', '1024'),
    (f'html[lang="fi"] {SHEET} .rs-answer{{display:none}}', 'fi'),
], ids=['answer at 360', 'answer at 1024', 'answer at 768', 'button at 360', 'panel at 1024', 'answer in Finnish'])
def test_a_question_that_is_hidden_at_one_measured_width_or_language_fails(research_base, tmp_path, css, width):
    out = failed(research_base, tmp_path, 'research.html#new-one (', sixth=SIXTH, css=css)
    assert (f'{width} px' if width != 'fi' else '(fi, ') in out, out


@pytest.mark.parametrize('css', [f'@media (max-width:370px){{{SHEET} .rs-answer{{font-weight:600}}}}',
                                 f'@media (min-width:1000px) and (max-width:1100px){{{SHEET}{{margin-top:1px}}}}'], ids=['phone', 'desktop'])
def test_a_style_that_changes_the_look_at_one_width_but_hides_nothing_passes(research_base, tmp_path, css):
    passes(research_base, tmp_path, sixth=SIXTH, css=css)


def test_an_answer_in_a_fold_that_starts_closed_fails_at_every_width(research_base, tmp_path):
    folded = SIXTH.replace("[el('p', 'rs-answer', 'A sixth answer')]", "[add(el('details'), el('summary', null, 'More'), el('p', 'rs-answer', 'A sixth answer'))]")
    out = failed(research_base, tmp_path, 'research.html#new-one (', sixth=folded)
    assert all(f'{w} px)' in out for w in check_layout.WIDTHS), out


# P3: a panel shows text that can be read beyond its heading, mark and fold labels.
@pytest.mark.parametrize('body', ["method(['A method note'])", "el('h3', null, 'A heading')"], ids=['method fold', 'heading'])
def test_a_panel_with_only_a_closed_fold_or_a_heading_fails(research_base, tmp_path, body):
    out = failed(research_base, tmp_path, 'research.html#new-one (', sixth=SIXTH.replace("el('p', 'rs-answer', 'A sixth answer')", body))
    assert 'no readable answer' in out


@pytest.mark.parametrize('body', ["add(el('details', null, null, {open: ''}), el('summary', null, 'More'), el('p', 'rs-answer', 'A sixth answer'))",
                                  "el('p', null, 'A plain answer')", "add(el('div'), el('span', null, 'An answer in a box'))",
                                  "el('p', 'rs-answer', 'An answer'), el('p', 'rs-warn', 'Careful'), method(['How'])"],
                         ids=['open details', 'plain paragraph', 'box', 'with a warning and a method note'])
def test_an_answer_that_is_not_a_note_passes_wherever_it_is(research_base, tmp_path, body):
    passes(research_base, tmp_path, sixth=SIXTH.replace("el('p', 'rs-answer', 'A sixth answer')", body))


# P4: the allowance of a question covers its own menu button and panel, not another button with the same label.
INDEPENDENT = ("  if (root.querySelector('.rs-q[data-q=\"come-back\"]')) add(root, el('button', null, root.querySelector('.rs-q[data-q=\"come-back\"]').textContent,"
               " {type: 'button'}));\n")


def test_an_unrelated_button_with_the_label_of_a_removed_question_is_not_covered_by_its_entry(browser, tmp_path):
    base = research_checkout(tmp_path / 'base', edit=lambda t: t.replace('  show(open);\n}\nfunction loadResearch', INDEPENDENT + '  show(open);\n}\nfunction loadResearch', 1))
    head = research_checkout(tmp_path / 'head', edit=lambda t: t.replace("{key: 'e', id: 'come-back'", "{key: 'z', id: 'come-back'").replace(
        '  show(open);\n}\nfunction loadResearch', INDEPENDENT + '  show(open);\n}\nfunction loadResearch', 1))
    (head / 'design-checks').mkdir()
    (head / 'design-checks/removed-allowed.json').write_text(json.dumps([
        {'kind': 'question', 'page': 'research.html#come-back', 'text': 'come-back', 'reason': 'The question moved to the data page.'}]), encoding='utf-8')
    (base / 'design-checks').mkdir()
    (base / 'design-checks/removed-allowed.json').write_text('[]', encoding='utf-8')
    code, out = page_check(head, base)
    assert code == 1 and 'missing button' in out and 'come back' in out.lower() and "missing question" not in out, out


def test_menu_buttons_are_compared_by_their_question_and_general_buttons_by_their_count():
    menu = lambda *buttons: dict(page(), menu=[list(b) for b in buttons])
    assert check_elements.missing_menu(menu(('Is it back?', 'a'), ('Is it back?', 'b')), menu(('Is it back?', 'a'))) == [('Is it back?', 'b', 1)]
    assert check_elements.missing_menu(menu(('Is it back? 12', 'a')), menu(('Is it back? 30', 'a'))) == []
    assert check_elements.missing_menu(menu(('Is it back?', 'a')), menu(('Is it back?', 'b'))) == [('Is it back?', 'a', 1)]
    assert check_elements.missing_menu(menu(('One', 'a')), menu(('Two', 'a'), ('One', 'b'))) == []  # the label is not the identity
    assert check_elements.missing_menu(menu(('One', 'a'), ('Two', 'b')), menu(('Two', 'b'), ('One', 'a'))) == []
    assert check_elements.missing(page(('button', 'Is it back?'), ('button', 'Is it back?')), page(('button', 'Is it back?'))) == [('button', 'Is it back?', 1)]


# P5: a declared question that has data and that no menu offers is an error; one that the base offered is a loss of that question.
def test_a_declared_question_with_data_that_no_menu_offers_fails(research_base, tmp_path):
    head = research_checkout(tmp_path, sixth=SIXTH, edit=lambda t: t.replace('QUESTIONS.filter(q => data[q.key])', "QUESTIONS.filter(q => data[q.key] && q.id !== 'new-one')"))
    code, out = page_check(head, research_base)
    assert code != 0 and "'new-one'" in out and 'does not offer it' in out, out


def test_a_question_that_the_base_offered_and_the_menu_no_longer_offers_is_the_loss_of_that_question(research_base, tmp_path):
    head = research_checkout(tmp_path, edit=lambda t: t.replace('QUESTIONS.filter(q => data[q.key])', "QUESTIONS.filter(q => data[q.key] && q.id !== 'come-back')"))
    code, out = page_check(head, research_base)
    assert code == 1 and "missing question: 'come-back'" in out and 'does not offer it' not in out, out


def test_a_benign_edit_of_text_that_is_not_protected_passes(research_base, tmp_path):
    passes(research_base, tmp_path, edit=lambda t: t.replace("el('p', 'rs-answer', t.rsAAnswer(", "el('p', 'rs-answer', 'Changed. ' + t.rsAAnswer(", 1))


# Blocker 6: a pull request that changes data: both builds read that data on the same build date, each with its own code.
# ---- Round 4: a research question address is a page like the others. Each of its widths is a load of its own, its layout is measured as it
# loads, and the menu button is known by its question id.
def test_a_bare_address_that_opens_no_question_at_one_width_fails(research_base, tmp_path):
    """Only a load at 360 px shows it: a resize of the 390 px page keeps the question that the page opened."""
    out = failed(research_base, tmp_path, 'research.html (', edit=lambda t: t.replace(RENDERED, '  show(innerWidth === 360 ? fromAddress() : open);\n}\nfunction loadResearch', 1))
    assert 'opens 0 questions' in out and '(en, 360 px)' in out and '(en, 390 px)' not in out


def test_an_answer_that_a_script_hides_at_one_width_and_language_of_its_load_fails(research_base, tmp_path):
    hide = "if (innerWidth === 1024 && language === 'fi') document.querySelector('.rs-panel[data-q=\"new-one\"] .rs-answer').style.display = 'none';"
    out = failed(research_base, tmp_path, 'research.html#new-one (fi, 1024 px)', sixth=SIXTH, edit=at_render(hide))
    assert 'research.html#new-one (en' not in out


def test_a_menu_that_lacks_a_question_at_one_width_and_language_of_its_load_fails(research_base, tmp_path):
    edit = lambda t: t.replace('QUESTIONS.filter(q => data[q.key])', "QUESTIONS.filter(q => data[q.key] && (q.id !== 'new-one' || !(innerWidth === 768 && language === 'fi')))")
    code, out = page_check(research_checkout(tmp_path, sixth=SIXTH, edit=edit), research_base)
    assert code != 0 and "'new-one'" in out and 'fi 768 px' in out, out


def test_layout_that_only_a_closed_fold_hides_is_measured_as_the_page_loads(research_base, tmp_path):
    """Opening the folds takes the overflow away: the page as it loads has it."""
    code = ("if (!fromAddress()) { const a = panels.querySelector('.rs-answer'); a.style.width = '1800px';"
            " new MutationObserver(() => { a.style.width = ''; }).observe(document.body, {subtree: true, attributes: true, attributeFilter: ['open']}); }")
    code_, out = page_check(research_checkout(tmp_path, edit=at_render(code)), research_base)
    assert code_ == 1 and 'Layout: 0 fault counts above the base' not in out, out


def test_a_menu_button_that_is_disabled_fails(research_base, tmp_path):
    edit = lambda t: t.replace("{type: 'button', 'data-q': q.id,", "{type: 'button', disabled: q.id === 'new-one' ? '' : null, 'data-q': q.id,")
    assert 'its menu button is disabled' in failed(research_base, tmp_path, 'research.html#new-one (', sixth=SIXTH, edit=edit)


def test_a_menu_button_with_no_readable_label_at_one_width_fails(research_base, tmp_path):
    css = '@media (min-width:760px) and (max-width:780px){.rs-q[data-q="new-one"] span{color:transparent}}'
    out = failed(research_base, tmp_path, 'research.html#new-one (', sixth=SIXTH, css=css)
    assert 'its menu button has no readable label' in out and '768 px' in out


NAV = "QUESTIONS[0].body = (body => found => [...body(found), add(el('nav'), el('a', null, 'Source', {href: 'https://example.org/'}))])(QUESTIONS[0].body);"


def test_a_source_link_inside_a_panel_is_no_loss_when_the_menu_is_reordered(research_base, tmp_path):
    base = research_checkout(tmp_path / 'base', edit=after_questions(NAV))
    code, out = page_check(research_checkout(tmp_path / 'head', edit=after_questions(NAV + 'QUESTIONS.reverse();')), base)
    assert code == 0 and '; 0 losses' in out, out


TITLE = "el('span', 'rs-ql', t[q.text + 'Title'])"
LABELS = {
    'one label': lambda t: t.replace(TITLE, "el('span', 'rs-ql', q.id === 'end-dates' ? t[q.text + 'Title'].replace(/[?]$/, '') : t[q.text + 'Title'])"),
    'every title': lambda t: t.replace(TITLE, "el('span', 'rs-ql', t[q.text + 'Title'] + '.')").replace("el('h2', null, t[q.text + 'Title']", "el('h2', null, t[q.text + 'Title'] + '.'"),
}


@pytest.mark.parametrize('name', LABELS)
def test_trailing_punctuation_of_a_question_label_or_title_is_no_loss(research_base, tmp_path, name):
    passes(research_base, tmp_path, edit=LABELS[name])


def test_two_new_questions_and_a_reordered_menu_pass(research_base, tmp_path):
    passes(research_base, tmp_path, sixth=SIXTH + SIXTH.replace("new-one", "new-two"), edit=after_questions('QUESTIONS.reverse();'))


def checkout(root, code, rows):
    for path, text in {
        'scripts/build.py': "from datetime import date, datetime, timezone\nfrom pathlib import Path\n"
                            "rows = Path('data/rows.txt').read_text()\n"
                            f"Path('site/out.txt').write_text(f'{code} {{rows}} {{date.today()}} {{datetime.now(timezone.utc).date()}}')\n",
        'site/style.css': code, '.gitignore': 'site/out.txt\nsite/old.html\n',
        'data/rows.txt': rows, 'data/snapshots/2026-11-07.txt': 'x', 'data/source/last-check.json': '{"last_checked": "2026-11-08"}',
        'data/register/baseline.json': json.dumps({'register_last_modified': 'x', 'register_date': '2026-11-08', 'register_file': 'r.xml'}),
    }.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding='utf-8')
    with lzma.open(root / 'data/register/baseline.xml.xz', 'wb') as packed:
        packed.write(b'<r/>')
    (root / 'site/old.html').write_text('left over from an earlier local build', encoding='utf-8')
    subprocess.run(['git', 'init', '-q'], cwd=root, check=True)


def test_a_data_only_change_is_built_into_both_sites_on_the_same_day(tmp_path):
    checkout(tmp_path / 'base', 'base-code', 'old-rows')
    checkout(tmp_path / 'head', 'head-code', 'new-rows')
    out = {}
    for name in ('base', 'head'):
        built = check_pages.stage(tmp_path / name, tmp_path / 'head', tmp_path / 'staged' / name)
        check_pages.build(built)
        out[name] = (built / 'site/out.txt').read_text()
        assert not (built / 'site/old.html').exists()
    assert out == {name: f'{name}-code new-rows 2026-11-08 2026-11-08' for name in ('base', 'head')}
    assert (tmp_path / 'base/data/rows.txt').read_text() == 'old-rows'


# ---- Real pages in a browser: the rows of the shortage list, the style sheet is the site's
APREPITANT = ('<tr class="row row-now"><th scope="row" class="cell-med"><a class="row-name" href="medicines.html?id=m9eb7e1258080&amp;vnr=131443">Aprepitant STADA</a>'
              '<span class="row-spec"><span>80&nbsp;mg</span> <span>2 capsules</span></span>{kind}<a class="row-group" href="group.html?g=2203">Packages of this group</a></th></tr>')
ATARAX = ('<tr class="row row-now"><th scope="row" class="cell-med"><a class="row-name" href="medicine.html?vnr=010168">Atarax</a>'
          '<span class="row-spec"><span>25&nbsp;mg</span> <span>100 tablets</span></span>{kind}<a class="row-group" href="group.html?g=0488">Packages of this group</a></th></tr>')
KIND = '<span class="row-kind" style="font-size:15px"><span>{}</span> <span>{}</span></span>'
DETAIL = '<span style="font-size:15px">Detail</span>'


def layout_faults(browser, body, width=1440, rule=None):
    css = (ROOT / 'site/style.css').read_text(encoding='utf-8')
    html = f'<!doctype html><html data-page="shortages"><head><meta name="viewport" content="width=device-width"><style>{css}</style></head><body><main>{body}</main></body></html>'
    view = opened(browser, html, width)
    found = check_layout.judge(view.evaluate(check_layout.probe_script()), 'shortages.html', 'en', width)
    view.close()
    return [f for f in found if rule in (None, f['rule'])]


def short_list(browser, *rows, width=1440):
    return layout_faults(browser, f'<table class="short-table"><tbody>{"".join(rows)}</tbody></table>', width, 'list-row-text')


def counts(new):
    return sorted((n['row'], n['rule'], n['base'], n['head']) for n in new)


def test_a_new_row_detail_on_atarax_is_found(browser):
    kind = KIND.format('Tablet', 'Nervous system medicines')
    base = short_list(browser, APREPITANT.format(kind=''), ATARAX.format(kind=''))
    head = short_list(browser, APREPITANT.format(kind=''), ATARAX.format(kind=kind))
    new = check_layout.compare(head, base)
    assert counts(new) == [('vnr:010168', 'list-row-text', len([f for f in base if f['row'] == 'vnr:010168']), len([f for f in head if f['row'] == 'vnr:010168']))]
    assert any('row-kind' in f['element'] for f in new[0]['faults']) and check_layout.compare(base, base) == []


def test_a_row_detail_that_moves_to_another_package_is_found(browser):
    kind = KIND.format('Capsule', 'Digestive')
    base = short_list(browser, APREPITANT.format(kind=kind), ATARAX.format(kind=''))
    head = short_list(browser, APREPITANT.format(kind=''), ATARAX.format(kind=kind))
    assert [n['row'] for n in check_layout.compare(head, base)] == ['vnr:010168']


def row(name, href='', kind=False, attrs='', group=''):
    link = f'<a class="row-name" href="{href}">{name}</a>' if href else f'<span class="row-name">{name}</span>'
    more = f'<a class="row-group" href="{group}">Packages of this group</a>' if group else ''
    return (f'<tr class="row row-now" {attrs}><th scope="row" class="cell-med">{link}<span class="row-spec"><span>80&nbsp;mg</span></span>'
            f'{KIND.format("Capsule", "Digestive") if kind else ""}{more}</th></tr>')


def test_links_written_in_another_way_are_the_same_row(browser):
    base = short_list(browser, row('Aprepitant STADA', 'medicines.html?id=m9eb&vnr=131443', True, group='group.html?g=2203&h=1'), row('Atarax', 'laake/Y.html?b=2&a=1'))
    head = short_list(browser, row('Aprepitant STADA', './medicines.html?id=m9eb&vnr=131443#top', True, group='./group.html?h=1&g=2203'), row('Atarax', './laake/Y.html?a=1&b=2#x'))
    assert base and check_layout.compare(head, base) == []


def test_a_link_without_a_package_number_names_the_row_by_its_address(browser):
    base = short_list(browser, row('Row', 'laake/X.html?a=1&b=2', True), row('Other', 'laake/Y.html'))
    assert {f['row'] for f in base} == {'link:/laake/X.html?a=1&b=2'}
    assert check_layout.compare(short_list(browser, row('Row', './laake/X.html?b=2&a=1#a', True), row('Other', 'laake/Y.html')), base) == []
    assert check_layout.compare(short_list(browser, row('Row', 'laake/X.html?a=1&b=2&utm=1', True), row('Other', 'laake/Y.html')), base)   # another link: another key
    assert check_layout.compare(short_list(browser, row('Row', 'laake/X.html?a=1&b=2'), row('Other', 'laake/Y.html', True)), base)       # the fault moved to another key


def test_a_link_that_selects_another_result_is_another_row(browser):
    base = short_list(browser, row('Triage', 'shortages.html?impact=substitute', True), row('Triage', 'shortages.html?impact=nogroup'))
    head = short_list(browser, row('Triage', 'shortages.html?impact=substitute'), row('Triage', 'shortages.html?impact=nogroup', True))
    assert [n['row'] for n in check_layout.compare(head, base)] == ['link:/shortages.html?impact=nogroup']


def test_rows_of_one_package_count_together_and_a_reorder_is_no_fault(browser):
    href = 'medicine.html?vnr=010168'
    both = lambda a, b: (row('Atarax', href, a), row('Atarax', href, b))
    base = short_list(browser, *both(True, False))
    assert check_layout.compare(short_list(browser, *reversed(both(True, False))), base) == []
    assert [(n['base'], n['head']) for n in check_layout.compare(short_list(browser, *both(True, True)), base)] == [(len(base), 2 * len(base))]   # a second fault on a repeated package


def test_a_second_clean_link_of_one_package_is_no_fault(browser):
    """A clean row of Atarax added to the list does not change the identity of the rows that were there."""
    href = 'medicine.html?vnr=010168'
    base = short_list(browser, row('Aprepitant STADA', 'medicines.html?vnr=131443', True), row('Atarax', href, True))
    for rows in ((row('Atarax', href), row('Aprepitant STADA', 'medicines.html?vnr=131443', True), row('Atarax', href, True)),
                 (row('Aprepitant STADA', 'medicines.html?vnr=131443', True), row('Atarax', href, True), row('Atarax', href))):
        head = short_list(browser, *rows)
        assert base and check_layout.compare(head, base) == []


def test_a_reorder_of_linked_and_linkless_rows_is_no_fault(browser):
    rows = [row('Atarax', 'medicine.html?vnr=010168', True), row('Plain label'), row('Aprepitant STADA', 'medicines.html?vnr=131443', True), row('Other label', kind=True)]
    assert check_layout.compare(short_list(browser, *reversed(rows)), short_list(browser, *rows)) == []


TRIAGE = {'substitute': 1200, 'no_alternative': 300, 'nogroup': 45, 'vet': 80}
WIDE = '<span class="probe-wide" style="display:block;width:370px;flex:none;height:2px"></span>'


def triage_section(order, wide=''):
    """The real triage list of For professionals (pages.triage_list), with its rows in the given order. `wide` goes into the substitute row."""
    import pages
    items = re.findall(r'<li>.*?</li>', pages.triage_list(TRIAGE))
    items = [item.replace('</a></li>', wide + '</a></li>') if 'tri-substitute' in item else item for item in items]
    return ('<section class="triage" id="triage" aria-labelledby="triage-title"><h2 id="triage-title">Interchangeable packages in the data</h2>'
            f'<ul class="triage-list" id="triage-list">{"".join(items[i] for i in order)}</ul></section>')


def test_a_reordered_triage_list_keeps_its_unchanged_overflow_at_390_px(browser):
    base = layout_faults(browser, triage_section([0, 1, 2], WIDE), 390)
    head = layout_faults(browser, triage_section([2, 1, 0], WIDE), 390)
    overflow = [f for f in base if f['rule'] == 'overflows-container' and 'probe-wide' in f['element']]
    assert len(overflow) == 1 and overflow[0]['value'] == 10
    assert check_layout.compare(head, base) == [] and check_layout.compare(base, base) == []


# ---- Rows without a package number, link or key, and elements outside rows: only the count of each kind
def plain(label, detail=True):
    return f'<li><span>{label}</span> {DETAIL if detail else ""}</li>'


def sections(*parts):
    """[(heading, [row, ...]), ...] as sections without id: a heading and a list of rows each."""
    return ''.join(f'<section><h2>{heading}</h2><ul>{"".join(rows)}</ul></section>' for heading, rows in parts)


def test_a_heading_or_label_that_is_reworded_makes_no_new_fault(browser):
    rows = [plain('English'), plain('Finnish'), plain('Swedish', detail=False)]
    base = layout_faults(browser, sections(('Download', rows), ('Other pages', rows)), 390)
    head = layout_faults(browser, sections(('Get the data file', rows), ('Further pages', rows)), 390)
    assert len(base) == 4 and check_layout.compare(head, base) == []
    label = layout_faults(browser, sections(('Download', [plain('Englisch'), plain('Finnish'), plain('Swedish', detail=False)]), ('Other pages', rows)), 390)
    assert check_layout.compare(label, base) == []


def test_a_plain_section_added_before_a_section_is_no_fault(browser):
    """A plain section added before Download does not make the faults of the sections after it new ones."""
    rows = [plain('English'), plain('Finnish'), plain('Swedish', detail=False)]
    page = lambda *parts: layout_faults(browser, sections(*parts), 390)
    base = page(('Files', rows), ('Download', rows))
    assert len(base) == 4
    assert check_layout.compare(page(('Notes', [plain('Plain', detail=False)]), ('Files', rows), ('Download', rows)), base) == []
    assert check_layout.compare(page(('Files', rows), ('Notes', [plain('Plain', detail=False)]), ('Download', rows)), base) == []


def test_a_new_fault_on_a_row_without_a_key_raises_the_count(browser):
    base = layout_faults(browser, sections(('List', [plain('First'), plain('Second', detail=False), plain('Third', detail=False)])), 390)
    more = layout_faults(browser, sections(('List', [plain('First'), plain('Second'), plain('Third', detail=False)])), 390)
    moved = layout_faults(browser, sections(('List', [plain('Third', detail=False), plain('Second', detail=False), plain('First')])), 390)
    assert len(base) == 1 and check_layout.compare(moved, base) == []
    new = check_layout.compare(more, base)
    assert [(n['row'], n['rule'], n['base'], n['head']) for n in new] == [('', 'list-row-text', 1, 2)] and len(new[0]['faults']) == 2


def test_a_fault_that_moves_between_rows_without_a_key_is_not_reported(browser):
    """The accepted limit: the count of the kind is the same."""
    base = layout_faults(browser, sections(('List', [plain('First'), plain('Second', detail=False)])), 390)
    head = layout_faults(browser, sections(('List', [plain('First', detail=False), plain('Second')])), 390)
    assert len(base) == 1 and check_layout.compare(head, base) == []


def test_a_fault_outside_a_row_is_counted_by_its_kind(browser):
    small = lambda n: '<p style="font-size:13px">Tiny</p>' * n
    base = layout_faults(browser, small(1))
    assert check_layout.compare(layout_faults(browser, small(1)), base) == []
    assert [(n['row'], n['rule'], n['base'], n['head']) for n in check_layout.compare(layout_faults(browser, small(2)), base)] == [('', 'small-text', 1, 2)]


def test_a_link_that_only_points_inside_the_page_does_not_name_a_row(browser):
    row_with = lambda detail: f'<li><a href="#top">Top</a> {detail}</li>'
    base = layout_faults(browser, f'<ul>{row_with(DETAIL)}{row_with("")}</ul>')
    assert len(base) == 1 and base[0]['row'] == ''
    assert check_layout.compare(layout_faults(browser, f'<ul>{row_with("")}{row_with(DETAIL)}</ul>'), base) == []
    assert check_layout.compare(layout_faults(browser, f'<ul>{row_with(DETAIL)}{row_with(DETAIL)}</ul>'), base)


@pytest.mark.parametrize('own', ['data/published_pages.txt', 'data/word-groups.json', 'data/word-groups-known.json', 'data/english-names.json'])
def test_a_staged_checkout_builds_with_its_own_hand_written_lists(tmp_path, own):
    """The list of published pages and the everyday words are read by the code of the same checkout: the base branch is not built with the head's longer list, or with a format
    that its code does not know."""
    code, data = tmp_path / 'code', tmp_path / 'data'
    for root, text in ((code, 'laake/old.html\n'), (data, 'laake/old.html\nlaake/new.html\n')):
        (root / 'data').mkdir(parents=True)
        (root / own).write_text(text, encoding='utf-8')
        (root / 'data/other.json').write_text(root.name, encoding='utf-8')
        (root / 'script.py').write_text(root.name, encoding='utf-8')
    subprocess.run(['git', 'init', '-q'], cwd=code, check=True)
    subprocess.run(['git', 'init', '-q'], cwd=data, check=True)
    out = check_pages.stage(code, data, tmp_path / 'out')
    assert (out / own).read_text(encoding='utf-8') == 'laake/old.html\n'
    assert (out / 'data/other.json').read_text(encoding='utf-8') == 'data'
    assert (out / 'script.py').read_text(encoding='utf-8') == 'code'
