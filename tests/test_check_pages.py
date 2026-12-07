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


def fault(value=15.0, rule='list-row-text', width=390, address='shortages.html', element='td.cell > span', lang='en'):
    return {'rule': rule, 'value': value, 'width': width, 'address': address, 'lang': lang, 'element': element, 'text': 'x'}


# Blocker 1: a fault of the base hides only the same fault, as large and as often.
def test_the_faults_of_the_base_are_not_new():
    base = [fault(), fault(), fault(404, 'sideways-scroll', element='body')]
    assert check_layout.compare(list(base), base) == []
    assert check_layout.compare([fault(15.5), fault(404, 'sideways-scroll', element='body')], base) == []


@pytest.mark.parametrize('worse', [
    fault(14.5), fault(width=360), fault(lang='fi'), fault(address='new.html'), fault(element='li > a'), fault(rule='small-text', value=13),
])
def test_a_smaller_text_or_another_place_is_new(worse):
    assert check_layout.compare([worse], [fault()]) == [worse]


def test_a_larger_overflow_or_one_more_occurrence_is_new():
    base = [fault(404, 'sideways-scroll', element='body'), fault()]
    wider = fault(2184, 'sideways-scroll', element='body')
    assert check_layout.compare([wider, fault()], base) == [wider]
    assert check_layout.compare([*base, fault()], base) == [fault()]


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


# Blocker 6: a pull request that changes data: both builds read that data on the same build date, each with its own code.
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


# A fault of one list row must not hide the same fault on another row. The rows are those of the shortage list; the style sheet is the site's.
APREPITANT = ('<tr class="row row-now"><th scope="row" class="cell-med"><a class="row-name" href="medicines.html?id=m9eb7e1258080&amp;vnr=131443">Aprepitant STADA</a>'
              '<span class="row-spec"><span>80&nbsp;mg</span> <span>2 capsules</span></span>{kind}<a class="row-group" href="group.html?g=2203">Packages of this group</a></th></tr>')
ATARAX = ('<tr class="row row-now"><th scope="row" class="cell-med"><a class="row-name" href="medicine.html?vnr=010168">Atarax</a>'
          '<span class="row-spec"><span>25&nbsp;mg</span> <span>100 tablets</span></span>{kind}<a class="row-group" href="group.html?g=0488">Packages of this group</a></th></tr>')
KIND = '<span class="row-kind"><span>{}</span> <span>{}</span></span>'


def shortage_list(browser, aprepitant, atarax):
    css = (ROOT / 'site/style.css').read_text(encoding='utf-8')
    html = (f'<!doctype html><html data-page="shortages"><head><meta name="viewport" content="width=device-width"><style>{css}</style></head><body>'
            f'<main><table class="short-table"><tbody>{APREPITANT.format(kind=aprepitant)}{ATARAX.format(kind=atarax)}</tbody></table></main></body></html>')
    view = opened(browser, html, 1440)
    found = [f for f in check_layout.judge(view.evaluate(check_layout.probe_script()), 'shortages.html', 'en', 1440) if f['rule'] == 'list-row-text']
    view.close()
    return found


def test_a_row_detail_that_moves_to_another_row_is_a_new_fault(browser):
    """The base has a 15 px detail on the Aprepitant STADA row. The change drops it there and adds one on the Atarax row: the number is the same."""
    base = shortage_list(browser, KIND.format('Capsule', 'Digestive and metabolic medicines'), '')
    head = shortage_list(browser, '', KIND.format('Tablet', 'Nervous system medicines'))
    moved = lambda faults, vnr: [f for f in faults if f['element'].endswith('span.row-kind > span') and vnr in f['row']]
    assert len(moved(base, '131443')) == len(moved(head, '010168')) == 2 and not moved(base, '010168') and not moved(head, '131443')
    new = check_layout.compare(head, base)
    assert new == moved(head, '010168')   # the row-group links of both rows are on the base too and stay accepted
    assert check_layout.compare(base, base) == []


def test_a_row_detail_that_stays_on_its_row_is_the_base_fault(browser):
    kind = KIND.format('Capsule', 'Digestive and metabolic medicines')
    assert check_layout.compare(shortage_list(browser, kind, ''), shortage_list(browser, kind, '')) == []


# ---- How a row is named: by its package, not by how its link or its words are written
def row(name, href='', kind=False, attrs='', group=''):
    link = f'<a class="row-name" href="{href}">{name}</a>' if href else f'<span class="row-name">{name}</span>'
    more = f'<a class="row-group" href="{group}">Packages of this group</a>' if group else ''
    return (f'<tr class="row row-now" {attrs}><th scope="row" class="cell-med">{link}<span class="row-spec"><span>80&nbsp;mg</span></span>'
            f'{KIND.format("Capsule", "Digestive") if kind else ""}{more}</th></tr>')


def faults_of(browser, *rows, sections=1):
    css = (ROOT / 'site/style.css').read_text(encoding='utf-8')
    body = ''.join(f'<table class="short-table"><tbody>{r}</tbody></table>' for r in rows) if sections > 1 else f'<table class="short-table"><tbody>{"".join(rows)}</tbody></table>'
    html = f'<!doctype html><html data-page="shortages"><head><meta name="viewport" content="width=device-width"><style>{css}</style></head><body><main>{body}</main></body></html>'
    view = opened(browser, html, 1440)
    found = [f for f in check_layout.judge(view.evaluate(check_layout.probe_script()), 'shortages.html', 'en', 1440) if f['rule'] == 'list-row-text']
    view.close()
    return found


def test_a_link_written_with_a_dot_slash_is_the_same_row(browser):
    base = faults_of(browser, row('Aprepitant STADA', 'medicines.html?id=m9eb&amp;vnr=131443', True, group='group.html?g=2203'), row('Atarax', 'medicine.html?vnr=010168'))
    head = faults_of(browser, row('Aprepitant STADA', './medicines.html?id=m9eb&amp;vnr=131443#top', True, group='./group.html?g=2203'), row('Atarax', './medicine.html?vnr=010168'))
    assert base and check_layout.compare(head, base) == []


def test_a_link_without_a_package_number_is_compared_by_its_address(browser):
    base = faults_of(browser, row('Aprepitant STADA', 'laake/X.html', True), row('Atarax', 'laake/Y.html'))
    head = faults_of(browser, row('Aprepitant STADA', './laake/X.html#a', True), row('Atarax', './laake/Y.html'))
    assert base and check_layout.compare(head, base) == []
    other_query = faults_of(browser, row('Aprepitant STADA', './laake/X.html?utm=1', True), row('Atarax', './laake/Y.html'))
    assert check_layout.compare(other_query, base)   # a query parameter selects another link, so it is another row
    moved = faults_of(browser, row('Aprepitant STADA', 'laake/X.html'), row('Atarax', 'laake/Y.html', True))
    assert check_layout.compare(moved, base)


def test_a_label_that_gains_a_colon_is_the_same_row(browser):
    base = faults_of(browser, row('Aprepitant  STADA', kind=True), row('Atarax'))
    head = faults_of(browser, row('Aprepitant STADA:', kind=True), row('Atarax'))
    assert base and check_layout.compare(head, base) == []


def test_a_fault_that_moves_between_rows_with_the_same_words_is_new(browser):
    first, second = 'data-notice="n1"', 'data-notice="n2"'
    base = faults_of(browser, row('Same label', kind=True, attrs=first), row('Same label', attrs=second))
    head = faults_of(browser, row('Same label', attrs=first), row('Same label', kind=True, attrs=second))
    assert base and len(check_layout.compare(head, base)) == len(head)


def test_two_rows_of_one_package_are_not_merged(browser):
    href = 'medicine.html?vnr=010168'
    both = lambda a, b: (row('Atarax', href, a, 'data-notice="n1"'), row('Atarax', href, b, 'data-notice="n2"'))
    base = faults_of(browser, *both(True, False))
    head = faults_of(browser, *both(True, True))
    assert len(check_layout.compare(head, base)) == len([f for f in head if f['row'].endswith('n2')]) > 0   # the second row is new, not hidden by the first
    swapped = faults_of(browser, *reversed(both(True, False)))
    assert check_layout.compare(swapped, base) == []                                                          # a reorder is no fault


def test_two_rows_of_one_package_without_a_data_key_are_told_apart_by_their_place(browser):
    href = 'medicine.html?vnr=010168'
    base = faults_of(browser, row('Atarax', href, True), row('Atarax', href))
    head = faults_of(browser, row('Atarax', href, True), row('Atarax', href, True))
    assert len(check_layout.compare(head, base)) == len([f for f in head if '#1 in ' in f['row']]) > 0
    assert check_layout.compare(base, base) == []
    in_two_lists = faults_of(browser, row('Atarax', href, True), row('Atarax', href, True), sections=2)
    assert len({f['row'] for f in in_two_lists}) == 2 and len(in_two_lists) == 2 * len(base)   # the same row in two lists is two rows


def test_a_reorder_of_linked_and_linkless_rows_is_no_fault(browser):
    rows = [row('Atarax', 'medicine.html?vnr=010168', True), row('Plain label'), row('Aprepitant STADA', 'medicines.html?vnr=131443', True)]
    assert check_layout.compare(faults_of(browser, *reversed(rows)), faults_of(browser, *rows)) == []


# ---- Which parameters of a link name the row, and which list the row is in
TRIAGE = {'substitute': 1200, 'no_alternative': 300, 'nogroup': 45, 'vet': 80}
WIDE = '<span class="probe-wide" style="display:block;width:370px;flex:none;height:2px"></span>'


def layout_faults(browser, body, width=1440):
    css = (ROOT / 'site/style.css').read_text(encoding='utf-8')
    html = f'<!doctype html><html data-page="shortages"><head><meta name="viewport" content="width=device-width"><style>{css}</style></head><body><main>{body}</main></body></html>'
    view = opened(browser, html, width)
    found = check_layout.judge(view.evaluate(check_layout.probe_script()), 'shortages.html', 'en', width)
    view.close()
    return found


def triage_section(order, wide=''):
    """The real triage list of For professionals (pages.triage_list), with its rows in the given order. `wide` goes into the substitute row."""
    import pages
    items = re.findall(r'<li>.*?</li>', pages.triage_list(TRIAGE))
    items = [item.replace('</a></li>', wide + '</a></li>') if 'tri-substitute' in item else item for item in items]
    return ('<section class="triage" id="triage" aria-labelledby="triage-title"><h2 id="triage-title">Interchangeable packages in the data</h2>'
            f'<ul class="triage-list" id="triage-list">{"".join(items[i] for i in order)}</ul></section>')


def test_a_reordered_triage_list_keeps_its_unchanged_overflow_at_390_px(browser):
    """The replay of the review: a 10 px overflow on the substitute row of the For professionals triage list stays the same when the rows reorder."""
    base = layout_faults(browser, triage_section([0, 1, 2], WIDE), 390)
    head = layout_faults(browser, triage_section([2, 1, 0], WIDE), 390)
    overflow = [f for f in base if f['rule'] == 'overflows-container' and 'probe-wide' in f['element']]
    assert len(overflow) == 1 and overflow[0]['value'] == 10
    assert check_layout.compare(head, base) == []
    assert check_layout.compare(base, base) == []


def test_a_link_that_selects_another_result_is_another_row(browser):
    base = faults_of(browser, row('Triage', 'shortages.html?impact=substitute', kind=True), row('Triage', 'shortages.html?impact=nogroup'))
    head = faults_of(browser, row('Triage', 'shortages.html?impact=nogroup', kind=True), row('Triage', 'shortages.html?impact=substitute'))
    assert base and len(check_layout.compare(head, base)) == len(head)


def test_the_order_of_the_parameters_of_a_link_does_not_make_another_row(browser):
    base = faults_of(browser, row('Aprepitant STADA', 'medicines.html?id=m9eb&g=2203', kind=True), row('Atarax'))
    head = faults_of(browser, row('Aprepitant STADA', 'medicines.html?g=2203&id=m9eb', kind=True), row('Atarax'))
    assert base and check_layout.compare(head, base) == []


def test_a_fault_that_moves_to_the_twin_of_a_list_is_new(browser):
    """Two identical lists with no id: a row detail that moves from the first list to the second is another place."""
    def twins(detail_in_first):
        item = lambda detail: f'<ul><li><a href="medicine.html?vnr=010168">Atarax</a>{detail}</li></ul>'
        detail = '<span style="font-size:15px">Detail</span>'
        first, second = (detail, '') if detail_in_first else ('', detail)
        return item(first) + item(second)
    base, head = layout_faults(browser, twins(True)), layout_faults(browser, twins(False))
    assert len(base) == 1 and check_layout.compare(base, base) == []
    assert len(check_layout.compare(head, base)) == 1


# ---- A row without a package number, link or key is named by its place, never by the words of a heading or a label
DETAIL = '<span style="font-size:15px">Detail</span>'


def plain(label, detail=True):
    return f'<li><span>{label}</span> {DETAIL if detail else ""}</li>'


def sections(*parts):
    """[(heading, [row, ...]), ...] as sections without id: a heading and a list of rows each."""
    return ''.join(f'<section><h2>{heading}</h2><ul>{"".join(rows)}</ul></section>' for heading, rows in parts)


def test_a_heading_that_is_reworded_does_not_make_new_faults_in_rows_without_a_key(browser):
    """The replay of the review: only the English Download heading changed, and every row under it was a new fault."""
    rows = [plain('English'), plain('Finnish'), plain('Swedish', detail=False)]
    base = layout_faults(browser, sections(('Download', rows), ('Other pages', rows)), 390)
    head = layout_faults(browser, sections(('Get the data file', rows), ('Further pages', rows)), 390)
    assert len(base) == 4 and check_layout.compare(head, base) == []


def test_a_heading_that_is_reworded_is_no_change_for_a_list_with_and_without_ids(browser):
    rows = lambda ident: f'<h3>{ident}</h3><ol {"id=" + chr(34) + "files" + chr(34) if ident == "Files" else ""}><li>{DETAIL}</li></ol>'
    base = layout_faults(browser, f'<section>{rows("Files")}</section><section>{rows("More")}</section>')
    head = layout_faults(browser, f'<section>{rows("Files")}</section><section>{rows("Even more")}</section>'.replace('<h3>Files</h3>', '<h3>The files</h3>'))
    assert len(base) == 2 and check_layout.compare(head, base) == []


def test_a_label_word_that_changes_in_a_row_without_a_key_is_the_same_row(browser):
    base = layout_faults(browser, sections(('List', [plain('Aprepitant tablets'), plain('Atarax', detail=False)])), 390)
    head = layout_faults(browser, sections(('List', [plain('Aprepitant capsules'), plain('Atarax', detail=False)])), 390)
    assert len(base) == 1 and check_layout.compare(head, base) == []


def test_rows_without_a_key_are_told_by_their_list_and_count_together(browser):
    """Rows that nothing tells apart are interchangeable: a reorder is no fault, one more fault or a worse one in the list is."""
    base = layout_faults(browser, sections(('List', [plain('First'), plain('Second', detail=False), plain('Third', detail=False)])), 390)
    moved = layout_faults(browser, sections(('List', [plain('Third', detail=False), plain('Second', detail=False), plain('First')])), 390)
    more = layout_faults(browser, sections(('List', [plain('First'), plain('Second'), plain('Third', detail=False)])), 390)
    assert len(base) == 1 and check_layout.compare(moved, base) == [] and len(check_layout.compare(more, base)) == 1


def test_rows_without_a_key_with_other_classes_are_not_interchangeable(browser):
    row = lambda cls, detail: f'<li class="{cls}">{DETAIL if detail else ""}</li>'
    base = layout_faults(browser, f'<ul>{row("a", True)}{row("b", False)}</ul>')
    head = layout_faults(browser, f'<ul>{row("a", False)}{row("b", True)}</ul>')
    assert check_layout.compare(head, base) == head and check_layout.compare(base, base) == []


def test_the_same_row_in_another_section_is_another_place(browser):
    base = layout_faults(browser, sections(('One', [plain('Row')]), ('Two', [plain('Row', detail=False)])), 390)
    head = layout_faults(browser, sections(('One', [plain('Row', detail=False)]), ('Two', [plain('Row')])), 390)
    assert check_layout.compare(head, base) == head


def test_a_section_with_an_id_or_a_list_with_a_data_key_keeps_its_name_when_others_move(browser):
    named = lambda detail: f'<section id="files"><h2>Files</h2><ul><li>{detail}</li></ul></section>'
    keyed = lambda detail: f'<section><ul data-key="a"><li>{detail}</li></ul></section>'
    other = '<section><h2>New section before</h2><ul><li>Nothing wrong</li></ul></section>'
    for make in (named, keyed):
        base = layout_faults(browser, make(DETAIL), 390)
        head = layout_faults(browser, other + make(DETAIL), 390)
        assert len(base) == 1 and check_layout.compare(head, base) == []


def test_rows_in_no_list_are_compared_by_their_normalised_words(browser):
    article = lambda text, detail: f'<article>{text} {"<small style=" + chr(34) + "font-size:13px" + chr(34) + ">Tiny</small>" if detail else ""}</article>'
    base = layout_faults(browser, article('Aprepitant  STADA', True) + article('Atarax', False))
    assert len(base) == 1
    assert check_layout.compare(layout_faults(browser, article('aprepitant stada:', True) + article('Atarax', False)), base) == []
    assert check_layout.compare(layout_faults(browser, article('Aprepitant STADA', False) + article('Atarax', True)), base)


def test_a_link_that_only_points_inside_the_page_does_not_name_a_row(browser):
    row_with = lambda anchor, detail: f'<li><a href="{anchor}">Top</a> {detail}</li>'
    base = layout_faults(browser, f'<ul>{row_with("#top", DETAIL)}{row_with("#top", "")}</ul>')
    head = layout_faults(browser, f'<ul>{row_with("#top", "")}{row_with("#top", DETAIL)}</ul>')
    assert len(base) == 1 and base[0]['row'] == 'li in ul#0' and check_layout.compare(head, base) == []   # told by its place, not by the anchor
    assert check_layout.compare(layout_faults(browser, f'<ul>{row_with("#top", DETAIL)}{row_with("#top", DETAIL)}</ul>'), base)


def test_the_order_of_the_parameters_of_a_repeated_name_is_fixed(browser):
    base = faults_of(browser, row('Row', 'list.html?a=2&a=1&b=0', kind=True), row('Other', 'x.html'))
    head = faults_of(browser, row('Row', 'list.html?b=0&a=1&a=2', kind=True), row('Other', 'x.html'))
    assert base and check_layout.compare(head, base) == []
