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
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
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
    server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Host))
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
