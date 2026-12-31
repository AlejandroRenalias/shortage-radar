"""A browser across a deploy: a kept page with the new site, and a new page with the scripts the browser kept.

Two builds of the whole site run on small data. The second renames functions that the shared script gives to every page script, so a page
that gets files of both builds throws. A local server stands for the hosts: like them it ignores a query.
Needs Playwright with Chromium (the pages-build job installs it; REQUIRE_BROWSER=1 there makes a missing browser a failure, not a skip).
"""
import functools
import os
import re
import shutil
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import assets
import build
import research
from check_pages import Server
from test_build import row
from test_check_pages import RESEARCH_SUMMARY

if os.environ.get('REQUIRE_BROWSER'):
    from playwright import sync_api
else:
    sync_api = pytest.importorskip('playwright.sync_api')

PAGES = ('index.html', 'shortages.html', 'medicine.html?vnr=012345', 'critical.html', 'trends.html', 'professionals.html', 'research.html')


class Host(SimpleHTTPRequestHandler):
    """HTML from `html`, everything else from `files`. A script, style sheet or font may be kept by the browser, as on GitHub Pages."""
    html = files = None

    def translate_path(self, path):
        name = urlsplit(path).path.lstrip('/') or 'index.html'
        return str((self.html if name.endswith('.html') else self.files) / name)

    def end_headers(self):
        page = urlsplit(self.path).path.endswith(('.html', '/', '.json'))
        self.send_header('Cache-Control', 'no-store' if page else 'max-age=600')
        super().end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture(scope='module')
def sites(tmp_path_factory):
    """The site folders of two deploys, the second with changed scripts and style sheet and with the files of the first kept."""
    tmp = tmp_path_factory.mktemp('deploys')
    old_source, new_source = tmp / 'source-old', tmp / 'source-new'
    for source in (old_source, new_source):
        shutil.copytree(ROOT / 'site/fonts', source / 'fonts')
        for file in [*(ROOT / 'site').glob('*.js'), ROOT / 'site/style.css']:
            shutil.copy(file, source / file.name)
    for file in new_source.glob('*.js'):
        file.write_text(re.sub(r'\b(markReady|fetchJson)\b', r'\1Next', file.read_text(encoding='utf-8')), encoding='utf-8')
    # The research script of the first deploy is the released one: it accepts only the summary file of version 2 with its five questions.
    shutil.copy(ROOT / 'tests/fixtures/research-v2.js', old_source / 'research.js')
    (new_source / 'style.css').write_text((new_source / 'style.css').read_text(encoding='utf-8') + '\n/* next */\n', encoding='utf-8')
    out = {}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(build, 'load_snapshots', lambda: ([('2026-11-01', [row()]), ('2026-11-08', [row()])], set()))
        patch.setattr(build, 'read_rss_counts', lambda: [])
        patch.setattr(build, 'register', lambda *args: {'012345': {'name': 'Example'}})
        # The five released questions get fixed answers, so that the small data publishes a research file; the build writes it.
        for key in 'abcde':
            patch.setattr(research, f'question_{key}', lambda *args, key=key: RESEARCH_SUMMARY[key])
        make = research.build_research
        patch.setattr(research, 'kanta_medicines', lambda *args: {})
        patch.setattr(research, 'differences', lambda *args: [])
        patch.setattr(research, 'build_research', lambda events, history, snapshots, meta, current, packs, members, release, *args, **kw:
                      make(events, history, snapshots, meta, current, packs, members, SimpleNamespace(version='2026.001'), *args, **kw))
        for name, source in (('old', old_source), ('new', new_source)):
            root = tmp / name
            (root / 'site').mkdir(parents=True)
            for file in source.rglob('*'):  # the sources are published at their own names too, as on the hosts
                if file.is_file():
                    (root / 'site' / file.relative_to(source)).parent.mkdir(exist_ok=True)
                    shutil.copy(file, root / 'site' / file.relative_to(source))
            patch.setattr(build, 'ROOT', root)
            patch.setattr(assets, 'SOURCE', source)
            build.build()
            out[name] = root / 'site'
    assets.keep_previous(out['new'], out['old'].as_uri() + '/')
    return out


@pytest.fixture(scope='module')
def browser():
    with sync_api.sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        yield chromium
        chromium.close()


@pytest.fixture
def host():
    server = Server(('127.0.0.1', 0), functools.partial(Host))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f'http://127.0.0.1:{server.server_port}/'
    server.shutdown()


def serve(html, files):
    Host.html, Host.files = html, files


def faults(context, url):
    """What went wrong while the page at `url` started: script errors, failed requests, the load error, or no start."""
    found = []
    page = context.new_page()
    page.on('pageerror', lambda error: found.append(f'error: {error}'))
    page.on('console', lambda message: message.type == 'error' and 'Failed to load resource' not in message.text and found.append(f'console: {message.text}'))
    page.on('response', lambda r: r.status >= 400 and re.search(r'\.(js|css|woff2|json)', r.url) and found.append(f'{r.status}: {r.url}'))
    page.goto(url, wait_until='load')
    try:
        page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=5000)
        page.wait_for_load_state('networkidle')
    except sync_api.TimeoutError:
        found.append('the page script did not start')
    if 'research.html' in url and (questions := page.locator('.rs-q').count()) < 5:
        found.append(f'{questions} research questions')
    if page.evaluate('(() => { const e = document.getElementById("load-error"); return !!e && !e.hidden; })()'):
        found.append('the load error shows')
    page.close()
    return found


@pytest.mark.parametrize('address', PAGES)
def test_a_kept_page_runs_with_its_own_scripts_after_a_deploy(sites, browser, host, address):
    serve(sites['old'], sites['new'])
    context = browser.new_context()
    assert faults(context, host + address) == []
    context.close()


@pytest.mark.parametrize('address', PAGES)
def test_a_new_page_runs_when_the_browser_kept_the_scripts_of_the_build_before(sites, browser, host, address):
    context = browser.new_context()
    serve(sites['old'], sites['old'])
    assert faults(context, host + address) == []
    serve(sites['new'], sites['new'])
    assert faults(context, host + address) == []
    context.close()


@pytest.mark.parametrize('address', PAGES)
def test_the_check_sees_a_page_that_gets_the_scripts_of_another_build(sites, browser, host, address, tmp_path):
    """The negative control: the new shared script at the old address, which is what a host does with `lib.js?v=<hash>`."""
    mixed = tmp_path / 'mixed'
    shutil.copytree(sites['old'], mixed)
    next((mixed / 'assets').glob('lib.*.js')).write_bytes(next(p for p in (sites['new'] / 'assets').glob('lib.*.js') if not (sites['old'] / 'assets' / p.name).exists()).read_bytes())
    serve(sites['old'], mixed)
    context = browser.new_context()
    assert any('is not defined' in fault for fault in faults(context, host + address))
    context.close()


# A new page whose new files are not there yet: Cloudflare Pages answers them for some seconds with status 404 and the type text/html (site/repair.js).
PHONE = {'viewport': {'width': 360, 'height': 740}, 'is_mobile': True, 'has_touch': True}
LANGUAGES = {'fi': 'fi-FI', 'en': 'en-GB'}
NOTE = {'fi': 'Sivu ei latautunut kokonaan.', 'en': 'This page did not load completely.'}
MISSING_PAGES = ('index.html', 'shortages.html', 'medicine.html?vnr=012345')
FIELDS = {'index.html': '#q', 'shortages.html': '#search'}
ANSWERS = {'index.html': '#pt-results', 'shortages.html': '#list'}


class Late(Host):
    """The new site. An asset whose name begins with a word of `late` gives 404 as text/html for `seconds` after the first page request.
    With `kept`, the browser keeps that answer for ten minutes at the same address."""
    late, seconds, kept, first = (), 0, False, None
    status = 404   # 200 is a web page in place of the file, as a hotel network can give: the browser sees no error of the file
    held, hold = (), 0   # assets that come after `hold` seconds, without an error of their own; a new try comes at once
    rest = 0   # the last part of the HTML of a page comes after this many seconds

    def do_GET(self):
        url, now = urlsplit(self.path), time.monotonic()
        name = url.path.rsplit('/', 1)[-1]
        if '/assets/' in url.path and name.split('.')[0] in self.held and not url.query:
            time.sleep(self.hold)
        if '/assets/' not in url.path and url.path.endswith(('.html', '/')) and Late.first is None:
            Late.first = now
        if '/assets/' in url.path and name.split('.')[0] in self.late and now - (Late.first or now) < self.seconds:
            body = b'<!doctype html><title>404</title>'
            self.send_response(self.status)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            super().end_headers() if self.kept else (self.send_header('Cache-Control', 'no-store'), SimpleHTTPRequestHandler.end_headers(self))
            self.wfile.write(body)
            return
        if self.rest and url.path.endswith('.html'):
            body = (self.html / name).read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body[:-20])
            self.wfile.flush()
            time.sleep(self.rest)
            self.wfile.write(body[-20:])
            return
        super().do_GET()


@pytest.fixture
def late(sites):
    """late(names, seconds) serves the new site with those assets missing at first, and gives its address."""
    serve(sites['new'], sites['new'])
    server = Server(('127.0.0.1', 0), Late)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def run(names, seconds, kept=False, held=(), hold=0, rest=0, status=404):
        Late.late, Late.seconds, Late.kept, Late.first, Late.held, Late.hold, Late.rest, Late.status = tuple(names), seconds, kept, None, tuple(held), hold, rest, status
        return f'http://127.0.0.1:{server.server_port}/'
    yield run
    server.shutdown()


def visit(browser, language, url):
    """A phone in `language` at `url`, with the requests of the page in `page.asked`. The page can still be on its way."""
    page = browser.new_context(locale=LANGUAGES[language], **PHONE).new_page()
    page.asked = []
    page.on('request', lambda r: page.asked.append((r.url, r.is_navigation_request())))
    page.goto(url, wait_until='commit')
    return page


def visits(browser, url):
    """Every page of MISSING_PAGES in both languages, all open at the same time: (page, language, address)."""
    return [(visit(browser, language, url + address), language, address) for address in MISSING_PAGES for language in LANGUAGES]


def loads(page):
    """How many times the browser asked for a page: 1 when it never loaded the page again."""
    return sum(navigation for _, navigation in page.asked)


def files(page):
    return [url for url, _ in page.asked if '/assets/' in url]


def wait_until(page, true, seconds):
    """page.wait_for_function needs eval, which the content policy of the pages blocks."""
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, page.locator('body').inner_text()[:600]
        page.wait_for_timeout(100)


def assert_whole(page, language, address):
    """The page runs, has its style sheet, is in its language and says nothing about a fault."""
    page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=12000)
    wait_until(page, lambda: page.evaluate('getComputedStyle(document.documentElement).getPropertyValue("--paper")') == '#f1eadc', 12)
    page.wait_for_load_state('networkidle')
    assert page.evaluate('document.documentElement.lang') == language
    assert page.locator('.nav a').first.inner_text() == {'fi': 'Etusivu', 'en': 'Home'}[language]
    assert page.locator('#repair-note').count() == 0
    assert not page.locator('#load-error').is_visible() and not page.locator('#loading').is_visible()
    if address in FIELDS:
        page.fill(FIELDS[address], 'Example')
        wait_until(page, lambda: 'Example' in page.locator(ANSWERS[address]).inner_text(), 5)
    else:
        assert 'Example' in page.locator('h1').inner_text()


OWN = {'index.html': 'patient', 'shortages.html': 'shortages', 'medicine.html?vnr=012345': 'medicine'}
ALL = ('style', 'language', 'i18n', 'lib', 'words', 'boxes', *OWN.values())


@pytest.mark.parametrize('names', [('style',), ('language',), ('i18n',), ('lib',), tuple(OWN.values()), ALL], ids='+'.join)
def test_a_new_page_repairs_itself_when_its_new_files_come_late(browser, late, names):
    for page, language, address in visits(browser, late(names, 3)):
        assert_whole(page, language, address)
        assert [url for url in files(page) if '?try=' in url], address  # the file was missing at first
        assert loads(page) == 1  # never a reload
        page.context.close()


def test_a_web_page_in_place_of_the_language_file_is_repaired(browser, late):
    for page, language, address in visits(browser, late(('language',), 3, status=200)):
        assert_whole(page, language, address)
        assert [url for url in files(page) if '?try=' in url] and loads(page) == 1, address
        page.context.close()


@pytest.mark.parametrize('status', [200, 404])
def test_a_page_without_its_language_file_says_so_and_still_works(browser, late, status):
    for page, language, address in visits(browser, late(('language',), 3600, status=status)):
        page.wait_for_selector('#repair-note', timeout=15000)
        note = page.locator('#repair-note')
        assert note.is_visible() and note.inner_text().startswith(NOTE[language]) and note.get_attribute('lang') == language, address
        page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=12000)
        page.wait_for_load_state('networkidle')
        assert note.is_visible() and loads(page) == 1 and not page.locator('#loading').is_visible()
        assert page.evaluate('document.documentElement.lang') == language
        assert page.locator('.nav a').first.inner_text() == {'fi': 'Etusivu', 'en': 'Home'}[language]
        if address == 'index.html':
            page.fill('#q', 'Example')
            wait_until(page, lambda: 'Example' in page.locator('#pt-results').inner_text(), 5)
        page.context.close()


@pytest.mark.parametrize('names', [('style',), tuple(OWN.values()), ALL], ids='+'.join)
def test_a_new_page_says_so_when_its_new_files_never_come(browser, late, names):
    open_pages = visits(browser, late(names, 3600))
    before = []
    for page, language, address in open_pages:
        page.wait_for_selector('#repair-note', timeout=15000)
        note = page.locator('#repair-note')
        assert note.is_visible() and note.inner_text().startswith(NOTE[language]) and note.get_attribute('lang') == language
        assert note.locator('a[href*="fimea.fi"]').is_visible()  # the source stays one tap away
        assert NOTE['en' if language == 'fi' else 'fi'] not in page.locator('body').inner_text()
        assert note.bounding_box()['y'] < 740  # on the first screen
        if names == tuple(OWN.values()):
            assert page.locator('.nav a').first.inner_text() == {'fi': 'Etusivu', 'en': 'Home'}[language]
        assert not page.locator('#loading').is_visible() and not page.locator('#load-error').is_visible()
    open_pages[0][0].wait_for_timeout(1000)
    for page, *_ in open_pages:
        before.append(files(page))
        assert all(sum(url.rsplit('/', 1)[-1].startswith(n + '.') for url in before[-1]) <= 6 for n in names)  # the first request and five more
    open_pages[0][0].wait_for_timeout(4500)  # longer than the longest wait between two tries
    for (page, *_), asked in zip(open_pages, before):
        assert files(page) == asked and loads(page) == 1  # nothing more is asked for, never a reload
        page.context.close()


def test_a_filter_chosen_twice_before_the_repair_keeps_the_last_choice(browser, late):
    page = visit(browser, 'en', late(('shortages',), 3) + 'shortages.html')
    page.locator('#search').wait_for(state='visible')
    page.locator('#filters > summary').click()
    for value in ('now', '', 'now'):
        page.locator(f'input[name="status"][value="{value}"]').check(force=True)
    assert page.evaluate('document.documentElement.dataset.appReady') is None
    page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=12000)
    page.wait_for_load_state('networkidle')
    assert page.locator('input[name="status"][value="now"]').is_checked()
    wait_until(page, lambda: 'status=now' in page.url, 5)
    page.context.close()


@pytest.mark.parametrize('language', LANGUAGES)
@pytest.mark.parametrize('address', FIELDS)
@pytest.mark.parametrize('missing', ['i18n', 'language', 'own'])
def test_typed_text_stays_and_is_answered_after_the_repair(browser, late, language, address, missing):
    # The search of the list is hidden until language.js runs, so text can be typed there only when that file is not the missing one.
    if address == 'shortages.html' and missing == 'language':
        pytest.skip('the field is not shown before language.js')
    # A page in Finnish is hidden for at most 2 seconds while its text is missing (style.css, i18n-pending), so the files stay away longer.
    page = visit(browser, language, late([OWN[address] if missing == 'own' else missing], 4) + address)
    field = page.locator(FIELDS[address])
    field.wait_for(state='visible')
    field.focus()
    page.keyboard.type('Example')
    assert page.evaluate('document.documentElement.dataset.appReady') is None  # typed before the repair
    page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=12000)
    wait_until(page, lambda: 'Example' in page.locator(ANSWERS[address]).inner_text(), 5)
    assert field.input_value() == 'Example' and loads(page) == 1
    page.context.close()


SLOW = {'fi': 'Sivu latautuu vielä.', 'en': 'This page is still loading.'}


@pytest.mark.parametrize('language', LANGUAGES)
@pytest.mark.parametrize('address', FIELDS)
def test_text_that_is_typed_while_a_script_is_on_its_way_is_answered(browser, late, language, address):
    # No file fails here: the script of the page only comes late, as on a slow connection. An address with a search does not take the typed text back.
    for more in ('', '?q=Other'):
        page = visit(browser, language, late((), 0, held=(OWN[address],), hold=3) + address + more)
        field = page.locator(FIELDS[address])
        field.wait_for(state='visible')
        field.focus()
        page.keyboard.type('Example')
        assert page.evaluate('document.documentElement.dataset.appReady') is None  # typed before the script
        page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=8000)
        wait_until(page, lambda: 'Example' in page.locator(ANSWERS[address]).inner_text(), 5)
        assert field.input_value() == 'Example' and page.locator('#repair-note').count() == 0
        assert not [url for url in files(page) if '?try=' in url] and loads(page) == 1
        page.context.close()


def test_an_early_choice_on_the_list_keeps_the_other_filters_of_the_address(browser, late):
    typing = lambda page: (page.locator('#search').focus(), page.keyboard.type('Example'))
    soon = lambda page: page.locator('input[name="status"][value="soon"]').check(force=True)
    steps = [('?group=N&impact=no_alternative&status=now&sort=name', typing, {'q=Example', 'group=N', 'impact=no_alternative', 'status=now', 'sort=name'}),
             ('?q=burana&group=N', soon, {'q=burana', 'group=N', 'status=soon'}),
             ('?q=burana&group=N', lambda page: page.locator('#sort').select_option('name'), {'q=burana', 'group=N', 'sort=name'})]
    for names, seconds, held, hold in (((), 0, ('shortages',), 3), (('shortages',), 3, (), 0)):   # a slow script, and one that is missing at first
        for query, act, expected in steps:
            page = visit(browser, 'en', late(names, seconds, held=held, hold=hold) + 'shortages.html' + query)
            page.locator('#search').wait_for(state='visible')
            page.evaluate('document.getElementById("filters").open = true')
            act(page)
            assert page.evaluate('document.documentElement.dataset.appReady') is None
            page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=12000)
            wait_until(page, lambda: set(urlsplit(page.url).query.split('&')) == expected, 5)
            page.context.close()


def test_a_script_that_comes_late_and_then_fails_is_not_called_a_failure_before_the_repair_ends(browser, late):
    page = visit(browser, 'en', late(('patient',), 16, held=('patient',), hold=13) + 'index.html')
    page.locator('#q').fill('Example')
    page.wait_for_selector('#repair-note', timeout=14000)
    seen = set()
    while page.evaluate('document.documentElement.dataset.appReady') is None:
        seen.add(tuple(page.evaluate('''(() => { const n = document.getElementById("repair-note"), l = document.getElementById("loading");
            return [n ? n.getAttribute("role") + ": " + n.textContent.slice(0, 27) : "", !!l && l.offsetHeight > 0]; })()''')))
        page.wait_for_timeout(100)
    assert seen <= {(f'status: {SLOW["en"]}'[:35], False), ('', False)} and len(seen) >= 1
    wait_until(page, lambda: 'Example' in page.locator('#pt-results').inner_text(), 5)
    assert page.locator('#repair-note').count() == 0
    page.context.close()


def test_a_page_whose_html_and_script_are_both_slow_says_that_it_is_loading(browser, late):
    page = visit(browser, 'en', late((), 0, held=('patient',), hold=15, rest=12.5) + 'index.html')
    page.wait_for_selector('#repair-note', timeout=14900)
    assert page.locator('#repair-note').inner_text().startswith(SLOW['en'])
    page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=8000)
    assert page.locator('#repair-note').count() == 0
    page.context.close()


def test_a_page_that_is_ready_never_says_later_that_it_is_loading(browser, late):
    page = browser.new_context(locale='en-GB').new_page()
    page.clock.install()
    page.goto(late((), 0) + 'index.html')
    page.wait_for_selector('html[data-app-ready="true"]', state='attached')
    page.clock.fast_forward(20000)
    assert page.locator('#repair-note').count() == 0
    page.context.close()


def test_a_page_whose_script_takes_long_says_that_it_is_loading_and_then_works(browser, late):
    open_pages = [(visit(browser, language, late((), 0, held=tuple(OWN.values()), hold=15) + address), language, address) for address in FIELDS for language in LANGUAGES]
    for page, language, address in open_pages:
        page.locator(FIELDS[address]).fill('Example')
    for page, language, _ in open_pages:
        page.wait_for_selector('#repair-note', timeout=14000)
        note = page.locator('#repair-note')
        assert note.is_visible() and note.inner_text().startswith(SLOW[language]) and note.get_attribute('lang') == language
        assert not page.locator('#load-error').is_visible()
    for page, language, address in open_pages:
        page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=8000)
        wait_until(page, lambda: 'Example' in page.locator(ANSWERS[address]).inner_text(), 5)
        assert page.locator('#repair-note').count() == 0 and loads(page) == 1
        page.context.close()


@pytest.mark.parametrize('names', [('style',), ('lib',)], ids='+'.join)
def test_a_404_that_the_browser_keeps_does_not_stop_the_repair(browser, late, names):
    page = visit(browser, 'en', late(names, 2, kept=True) + 'index.html')
    assert_whole(page, 'en', 'index.html')
    page.context.close()


@pytest.mark.parametrize('address', (*MISSING_PAGES, 'laake/'))
def test_a_page_that_loads_normally_asks_for_each_file_once_and_shows_no_message(sites, browser, late, address):
    if address == 'laake/':
        address += sorted(p.name for p in (sites['new'] / 'laake').glob('*.html'))[0]
    page = visit(browser, 'en', late((), 0) + address)
    page.wait_for_selector('html[data-app-ready="true"]', state='attached')
    page.wait_for_load_state('networkidle')
    asked = files(page)
    assert asked and len(asked) == len(set(asked)) and not [p for p in asked if '?' in p]
    assert page.locator('#repair-note').count() == 0 and loads(page) == 1
    page.context.close()


@pytest.mark.parametrize('seconds', [2, 3600])
def test_a_static_medicine_page_repairs_itself_or_says_so_in_finnish(sites, browser, late, seconds):
    name = sorted(p.name for p in (sites['new'] / 'laake').glob('*.html'))[0]
    page = visit(browser, 'en', late(('style', 'i18n', 'lib', 'laake'), seconds) + 'laake/' + name)
    if seconds == 2:
        page.wait_for_selector('html[data-app-ready="true"]', state='attached', timeout=12000)
        wait_until(page, lambda: page.evaluate('getComputedStyle(document.documentElement).getPropertyValue("--paper")') == '#f1eadc', 12)
        assert page.locator('#repair-note').count() == 0
    else:
        page.wait_for_selector('#repair-note', timeout=15000)
        assert page.locator('#repair-note').inner_text().startswith(NOTE['fi'])
    assert loads(page) == 1
    page.context.close()


def test_only_the_files_of_the_site_are_repaired(browser, late):
    """Cloudflare can add its visit counter to a page. The content policy blocks it, which is an error of a script too. A file of the same host outside /assets/ is not one of the site either."""
    page = visit(browser, 'en', late((), 0) + 'index.html')
    page.wait_for_selector('html[data-app-ready="true"]', state='attached')
    # A new try is a new element whose address has "?try=". It is counted when it is added, because a blocked file gives no request.
    tries = page.evaluate("""() => new Promise(done => {
        const tries = [], add = (tag, address) => new Promise(failed => { const el = document.createElement(tag); if (tag === 'link') el.rel = 'stylesheet';
            el.onerror = failed; el[tag === 'link' ? 'href' : 'src'] = address; document.body.append(el); });
        new MutationObserver(all => all.forEach(m => m.addedNodes.forEach(n => { if (/[?]try=/.test(n.src || n.href || '')) tries.push(n.src || n.href); }))).observe(document, {childList: true, subtree: true});
        const all = ['https://static.cloudflareinsights.com/beacon.min', '/cdn-cgi/scripts/beacon.min'].flatMap(a => [add('script', a + '.js'), add('link', a + '.css')]);
        Promise.all(all).then(() => setTimeout(() => done(tries), 1500));
    })""")
    assert tries == [] and not page.evaluate("'repair' in document.documentElement.dataset")
    assert page.locator('#repair-note').count() == 0
    page.context.close()
