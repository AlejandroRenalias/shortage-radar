"""The page checks (scripts/check_pages.py): what counts as a lost element and as a layout fault, and that a browser finds them.

The comparison and the rules run everywhere. The browser tests need Playwright with Chromium (the design job installs it;
REQUIRE_BROWSER=1 there makes a missing browser a failure, not a skip).
"""
import json
import os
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


def fault(rule='list-row-text', value=15.0, width=390, address='shortages.html', element='td.cell > span'):
    return {'rule': rule, 'value': value, 'width': width, 'address': address, 'lang': 'en', 'element': element, 'text': 'x'}


def test_a_known_fault_is_hidden_only_where_and_as_far_as_the_entry_says():
    entry = {'rule': 'list-row-text', 'page': 'shortages.html*', 'element': 'td.cell > *', 'min_px': 15, 'widths': [390], 'reason': 'r'}
    assert check_layout.split_known([fault()], [entry]) == ([], [])
    others = [fault(value=14.5), fault(width=360), fault(address='about.html'), fault(element='li > a'), fault(rule='small-text')]
    assert check_layout.split_known(others, [entry]) == (others, [entry])


def test_content_that_starts_below_the_middle_of_the_desktop_screen_is_a_fault():
    rules = lambda top, width=1440: [f['rule'] for f in check_layout.judge({'found': [], 'firstContent': top}, 'a.html', 'en', width)]
    assert rules(120) == [] and rules(460) == ['empty-first-screen'] and rules(None) == ['empty-first-screen']
    assert rules(2000, width=390) == []


def test_every_known_fault_has_its_fields():
    for entry in json.loads((ROOT / check_pages.KNOWN).read_text(encoding='utf-8')):
        assert entry['reason'] and entry['page'] and entry['element']
        assert set(entry.get('widths', [])) <= set(check_layout.WIDTHS)
        assert ('min_px' in entry) == (entry['rule'] in check_layout.SIZE_RULES)
    assert isinstance(json.loads((ROOT / check_pages.ALLOWED).read_text(encoding='utf-8')), list)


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
    out = view.evaluate(check_elements.COLLECT, [check_elements.NOTICES, check_elements.SAFETY_WORDS])
    view.close()
    return out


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
