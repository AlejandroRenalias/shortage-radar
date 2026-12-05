"""The built site: every local script and style sheet of every HTML page exists, and its address carries the hash of that file."""
import hashlib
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
        elif tag == 'link' and (attrs.get('rel') in ('stylesheet', 'modulepreload') or attrs.get('as') in ('script', 'style')):
            self.addresses.append(attrs['href'])


def problems(site):
    """(page, address) of each local reference without the right version, and the number of local references."""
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
            if not file.is_file() or url.query != 'v=' + hashlib.sha256(file.read_bytes()).hexdigest()[:10]:
                bad.append((page.relative_to(site).as_posix(), address))
    return bad, count


def test_the_check_finds_a_missing_version_a_wrong_version_and_a_missing_file(tmp_path):
    (tmp_path / 'laake').mkdir()
    (tmp_path / 'a.js').write_bytes(b'a')
    good = 'v=' + hashlib.sha256(b'a').hexdigest()[:10]
    (tmp_path / 'laake/x.html').write_text(f'<script src="../a.js?{good}" defer></script><script src="/shortage-radar/a.js?{good}"></script>'
                                           '<script src="https://example.com/x.js"></script><script src="../a.js"></script>'
                                           f'<link rel="stylesheet" href="../a.js?v=0000000000"><script src="../gone.js?{good}"></script>', encoding='utf-8')
    bad, count = problems(tmp_path)
    assert count == 5
    assert [address for _, address in bad] == ['../a.js', '../a.js?v=0000000000', f'../gone.js?{good}']


@pytest.mark.skipif(not (SITE / 'index.html').exists(), reason='needs a build (python scripts/build.py); the pages-build job runs it')
def test_every_built_page_names_existing_versioned_files():
    pages = {p.relative_to(SITE).as_posix() for p in SITE.rglob('*.html')}
    # One page of each HTML writer: pages.py, critical_pages.py and pilot_pages.py.
    assert {'index.html', '404.html', 'critical.html'} <= pages and any(p.startswith('laake/') for p in pages)
    bad, count = problems(SITE)
    assert count >= len(pages) * 3
    assert not bad, f'{len(bad)} references; run python scripts/build.py after a change to a script or style sheet: {bad[:10]}'
