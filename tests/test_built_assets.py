"""The built site: every script, style sheet and font that an HTML page names is in assets/, under a name with the hash of its content."""
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import pytest

SITE = Path(__file__).resolve().parents[1] / 'site'


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.addresses = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'script' and 'src' in attrs:
            self.addresses.append(attrs['src'])
        elif tag == 'link' and (attrs.get('rel') in ('stylesheet', 'modulepreload') or attrs.get('as') in ('script', 'style', 'font')):
            self.addresses.append(attrs['href'])


def hashed(file):
    """True when the file exists in an assets/ folder and its name carries the hash of its content."""
    found = re.fullmatch(r'[a-z0-9-]+\.([0-9a-f]{10})\.(?:js|css|woff2)', file.name)
    return bool(found) and file.parent.name == 'assets' and file.is_file() and hashlib.sha256(file.read_bytes()).hexdigest()[:10] == found[1]


def problems(site):
    """(page, address) of each local reference that is not to a hashed file, and the number of local references."""
    bad, count = [], 0
    for page in sorted(site.rglob('*.html')):
        parser = Assets()
        parser.feed(page.read_text(encoding='utf-8'))
        for address in parser.addresses:
            url = urlsplit(address)
            if url.scheme or url.netloc:
                continue
            count += 1
            # Only 404.html has absolute addresses: from the root, or from /shortage-radar/ on GitHub Pages (SITE_PATH).
            file = site / url.path.removeprefix('/shortage-radar/').lstrip('/') if url.path.startswith('/') else page.parent / url.path
            if url.query or not hashed(file.resolve()):
                bad.append((page.relative_to(site).as_posix(), address))
    return bad, count


def test_the_check_finds_a_query_a_wrong_hash_a_plain_name_and_a_missing_file(tmp_path):
    (tmp_path / 'laake').mkdir()
    (tmp_path / 'assets').mkdir()
    good = f'a.{hashlib.sha256(b"a").hexdigest()[:10]}.js'
    for name, data in ((good, b'a'), ('a.0000000000.js', b'a'), ('a.js', b'a')):
        (tmp_path / 'assets' / name).write_bytes(data)
    wrong = ['../assets/a.js', '../assets/a.0000000000.js', f'../assets/{good}?v=1', '../assets/gone.0000000000.js']
    (tmp_path / 'laake/x.html').write_text(f'<script src="../assets/{good}" defer></script><script src="/shortage-radar/assets/{good}"></script>'
                                           '<script src="https://example.com/x.js"></script>'
                                           + ''.join(f'<script src="{address}"></script>' for address in wrong), encoding='utf-8')
    bad, count = problems(tmp_path)
    assert count == 6
    assert [address for _, address in bad] == wrong


@pytest.mark.skipif(not (SITE / 'index.html').exists(), reason='needs a build (python scripts/build.py); the pages-build job runs it')
def test_every_built_page_names_existing_hashed_files():
    pages = {p.relative_to(SITE).as_posix(): p.read_text(encoding='utf-8') for p in SITE.rglob('*.html')}
    # One page of each HTML writer: pages.py, critical_pages.py and pilot_pages.py.
    assert {'index.html', '404.html', 'critical.html'} <= set(pages) and any(p.startswith('laake/') for p in pages)
    bad, count = problems(SITE)
    assert count >= len(pages) * 3
    assert not bad, f'{len(bad)} references; run python scripts/build.py after a change to a script or style sheet: {bad[:10]}'
    assert not [name for name, html in pages.items() if '?v=' in html]


@pytest.mark.skipif(not (SITE / 'assets/manifest.json').exists(), reason='needs a build (python scripts/build.py); the pages-build job runs it')
def test_every_listed_file_and_every_font_of_a_published_style_sheet_is_there():
    names = {name for build in json.loads((SITE / 'assets/manifest.json').read_text(encoding='utf-8'))['builds'] for name in build}
    assert all(hashed(SITE / 'assets' / name) for name in names)
    for name in (n for n in names if n.endswith('.css')):
        css = (SITE / 'assets' / name).read_text(encoding='utf-8')
        fonts = re.findall(r"url\('([^']+)'\)", css)
        assert fonts and all(hashed(SITE / 'assets' / font) for font in fonts), (name, fonts)
