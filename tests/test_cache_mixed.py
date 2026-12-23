"""Browser caches keep a file for 10 minutes: hashed script and style file names, and one build time in the files that pages combine."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import assets
from pages import render_pages
from test_build import row
ASSET = re.compile(r'(?:<script src|<link rel="stylesheet" href)="([^"]+)"')


def test_every_script_and_style_address_carries_a_hash_of_the_file():
    for page, html in render_pages(749).items():
        addresses = ASSET.findall(html)
        assert len(addresses) >= 4, page
        for address in addresses:
            found = re.fullmatch(r'/?assets/([a-z0-9-]+)\.([0-9a-f]{10})\.(js|css)', address)
            assert found, (page, address)
            assert found[2] == assets.digest(assets.content(f'{found[1]}.{found[3]}')), (page, address)


def test_pages_with_their_own_message_can_show_a_load_error():
    out = render_pages(749)
    for page in ('my.html', 'research.html', 'map.html', 'stress.html', 'briefing.html', 'gone.html'):
        assert out[page].count('id="load-error"') == 1, page


def test_files_that_trends_combines_carry_the_build_time(tmp_path, monkeypatch):
    import build
    (tmp_path / 'site').mkdir()
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.setattr(build, 'load_snapshots', lambda: ([('2026-11-01', [row()]), ('2026-11-08', [row()])], set()))
    monkeypatch.setattr(build, 'read_rss_counts', lambda: [])
    monkeypatch.setattr(build, 'register', lambda *args: {'012345': {'name': 'Example'}})
    build.build()
    read = lambda name: json.loads((tmp_path / 'site' / name).read_text(encoding='utf-8'))
    stamp = read('summary.json')['generated_at']
    for name in ('week.json', 'history.json', 'current.json', 'removed.json', 'source.json', 'p/45.json'):
        assert read(name).get('generated_at') == stamp, name
