"""One public address (scripts/site_url.py), two hosts, and feed ids that never change."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import changes
import critical
from pages import render_pages
from site_url import FEED_ID_URL, SITE_URL, page_url

ROOT = Path(__file__).resolve().parents[1]
OLD_HOST = 'alejandrorenalias.github.io'


def test_page_addresses_are_the_ones_cloudflare_pages_serves_without_a_redirect():
    assert SITE_URL == 'https://shortage-radar.pages.dev/'
    assert page_url('index.html') == SITE_URL
    assert page_url('shortages.html') == SITE_URL + 'shortages'
    assert page_url('laake/estradot.html') == SITE_URL + 'laake/estradot'


def test_canonical_and_sharing_addresses_of_every_page():
    for name, html in render_pages(749).items():
        assert OLD_HOST not in html, name
        if name in ('404.html', 'medicine.html', 'group.html', 'substance.html', 'medicines.html', 'compare.html'):  # no address of their own: test_search_visibility.py
            continue
        assert f'<link rel="canonical" href="{page_url(name)}">' in html, name
        assert f'<meta property="og:url" content="{page_url(name)}">' in html, name
        assert f'<meta property="og:image" content="{SITE_URL}preview.png">' in html, name


@pytest.mark.parametrize('name', ['site/i18n.js', 'site/sitemap.xml', 'site/robots.txt', 'README.md'])
def test_the_files_that_python_does_not_build_use_the_same_address(name):
    text = (ROOT / name).read_text(encoding='utf-8')
    assert SITE_URL in text and OLD_HOST not in text


def test_robots_names_the_sitemap_and_the_sitemap_has_final_addresses():
    assert f'\nSitemap: {SITE_URL}sitemap.xml\n' in (ROOT / 'site/robots.txt').read_text(encoding='utf-8')
    urls = re.findall(r'<loc>([^<]+)</loc>', (ROOT / 'site/sitemap.xml').read_text(encoding='utf-8'))
    assert urls and all(url.startswith(SITE_URL) and not url.endswith('.html') for url in urls)


@pytest.mark.parametrize('site_path, prefix', [(None, '/'), ('/shortage-radar/', '/shortage-radar/')])
def test_the_404_page_uses_the_folder_of_the_host(monkeypatch, site_path, prefix):
    monkeypatch.delenv('SITE_PATH', raising=False)
    if site_path:
        monkeypatch.setenv('SITE_PATH', site_path)
    html = render_pages(749)['404.html']
    own = [a for a in re.findall(r'(?:href|src)="([^"]*)"', html) if not a.startswith(('https://', '#'))]
    assert own and all(a.startswith(prefix) for a in own), own
    if prefix == '/':
        assert 'shortage-radar/' not in ''.join(own)


def test_only_the_github_pages_build_sets_the_site_folder():
    assert 'SITE_PATH: /shortage-radar/\n' in (ROOT / '.github/workflows/pages.yml').read_text(encoding='utf-8')


def test_feed_ids_keep_their_first_names():
    old = 'https://alejandrorenalias.github.io/shortage-radar/'
    assert FEED_ID_URL == old
    assert changes.TAG_BASE == 'tag:alejandrorenalias.github.io,2026:shortage-radar/'
    assert critical.TAG_BASE == 'tag:alejandrorenalias.github.io,2026:shortage-radar/critical/'
    history = [{'date': '2026-11-21', 'count': 0}]
    feeds = changes.feeds([], [('2026-11-21', [])], history)
    for name, text in feeds.items():
        assert f'<id>{old}{name}</id>' in text
        assert f'<link rel="self" type="application/atom+xml" href="{SITE_URL}{name}"/>' in text
        assert text.count(OLD_HOST) == 1  # the id and nothing else
