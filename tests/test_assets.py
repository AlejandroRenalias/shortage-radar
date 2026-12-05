"""scripts/assets.py: names from content, and the files of earlier builds taken from the site that is live."""
import json
import sys
import threading
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import assets


@pytest.fixture
def deploy(tmp_path, monkeypatch):
    """deploy(version, live) builds the assets of one version of the sources, keeping the files of the deploy `live`."""
    def run(version, live=None):
        source = tmp_path / f'source-{version}'
        (source / 'fonts').mkdir(parents=True, exist_ok=True)
        (source / 'fonts/f.woff2').write_bytes(b'font')
        (source / 'lib.js').write_text(f'// {version}', encoding='utf-8')
        (source / 'style.css').write_text("@font-face{src:url('fonts/f.woff2')}", encoding='utf-8')
        monkeypatch.setattr(assets, 'SOURCE', source)
        site = tmp_path / f'site-{version}-{len(list(tmp_path.glob("site-*")))}'
        assets.publish(site)
        if live is not None:
            assets.keep_previous(site, live.as_uri() + '/')
        return site
    return run


def builds(site):
    return json.loads((site / 'assets/manifest.json').read_text(encoding='utf-8'))['builds']


def files(site):
    return {p.name for p in (site / 'assets').iterdir()} - {'manifest.json'}


def test_a_new_deploy_keeps_the_files_of_the_one_before(deploy):
    one = deploy(1)
    two = deploy(2, one)
    assert files(one) < files(two) and builds(two)[1:] == builds(one)
    css = next((two / 'assets').glob('style.*.css')).read_text(encoding='utf-8')
    assert css.split("'")[1] in files(two) and '?' not in css


def test_a_rebuild_without_a_change_adds_nothing_and_loses_nothing(deploy):
    two = deploy(2, deploy(1))
    again = deploy(2, two)
    assert builds(again) == builds(two) and files(again) == files(two)


def test_only_the_latest_earlier_builds_are_kept(deploy):
    site = None
    for version in range(1, assets.KEEP + 4):
        site = deploy(version, site)
    assert len(builds(site)) == assets.KEEP + 1
    assert files(site) == {name for build in builds(site) for name in build}


def test_a_live_site_without_a_list_does_not_fail_the_build(deploy, tmp_path, capsys):
    site = deploy(1, tmp_path / 'nothing')
    assert len(builds(site)) == 1
    assert '::warning::Earlier scripts and styles not kept' in capsys.readouterr().out


def test_a_file_that_does_not_match_its_name_or_has_an_unsafe_name_is_not_taken(deploy, capsys):
    one = deploy(1)
    old_lib = next(n for n in builds(one)[0] if n.startswith('lib.'))
    (one / 'assets' / old_lib).write_text('<html>not found</html>', encoding='utf-8')
    (one / 'assets/manifest.json').write_text(json.dumps({'builds': [builds(one)[0] + ['../index.html', '..\\x.0000000000.js', 7]]}), encoding='utf-8')
    two = deploy(2, one)
    assert old_lib not in files(two) and not (two / 'index.html').exists()
    assert all(assets.NAME.fullmatch(name) for build in builds(two) for name in build)
    assert files(two) == {name for build in builds(two) for name in build}
    assert 'Earlier file not kept' in capsys.readouterr().out


def test_a_missing_file_is_asked_once_and_another_failure_again(monkeypatch):
    calls = []
    def failing(code):
        def open_(request, timeout):
            calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, code, 'x', {}, None)
        return open_
    monkeypatch.setattr(assets.time, 'sleep', lambda seconds: None)
    for code, expected in ((404, 1), (503, 3)):
        calls.clear()
        monkeypatch.setattr(assets.urllib.request, 'urlopen', failing(code))
        with pytest.raises(urllib.error.HTTPError):
            assets.fetch('https://example.test/assets/manifest.json')
        assert len(calls) == expected and '?t=' in calls[0]


def test_a_host_that_hangs_does_not_hold_the_build_past_its_time(deploy, monkeypatch, capsys):
    """The host gives the list, then sends each file one byte at a time without an end, which no socket timeout stops."""
    listed = [[f'lib.{n:010d}.js', f'my.{n:010d}.js'] for n in range(assets.KEEP)]
    asked, over = [], threading.Event()

    class Hanging(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_response(200)
            self.end_headers()
            if 'manifest.json' in self.path:
                self.wfile.write(json.dumps({'builds': listed}).encode())
                return
            try:
                while not over.wait(0.1):
                    self.wfile.write(b'x')
            except OSError:
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Hanging)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(assets, 'BUDGET', 2)
    monkeypatch.setattr(assets, 'TIMEOUT', 0.5)
    try:
        site = deploy(1)
        current, published = builds(site), files(site)
        start = time.monotonic()
        assets.keep_previous(site, f'http://127.0.0.1:{server.server_port}/')
        assert time.monotonic() - start < assets.BUDGET + 1
    finally:
        over.set()
        server.shutdown()
    assert builds(site) == current and files(site) == published
    assert not [path for path in asked if 'my.' in path]  # nothing more after the first file failed
    assert 'no more earlier files are asked for' in capsys.readouterr().out
