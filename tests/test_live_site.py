"""The published site against main (scripts/live_site.py): the alert for a Cloudflare Pages build that failed outside GitHub Actions."""
import json
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import live_site
import pipeline_alert

WANT = {'snapshot_date': '2026-12-17', 'last_checked': '2026-12-17'}


@pytest.mark.parametrize('live, status', [
    ({'snapshot_date': '2026-12-17', 'last_checked': '2026-12-17'}, 'current'),
    ({'snapshot_date': '2026-12-18', 'last_checked': '2026-12-18'}, 'current'),     # newer than the checkout: a later push is live already
    ({'snapshot_date': '2026-12-16', 'last_checked': '2026-12-17'}, 'behind'),
    ({'snapshot_date': '2026-12-17', 'last_checked': '2026-12-16'}, 'behind'),     # the Fimea file did not change; the check date did
    ({'snapshot_date': '2026-12-17', 'last_checked': None}, 'behind'),
    ({'snapshot_date': '2026-12-17'}, 'behind'),
    ({'snapshot_date': '17.12.2026', 'last_checked': '2026-12-17'}, 'down'),
    ({'last_checked': '2026-12-17'}, 'down'),
    ([], 'down'),
])
def test_judge(live, status):
    result, reasons = live_site.judge(live, WANT)
    assert result == status and bool(reasons) == (status != 'current')


def test_an_unknown_check_date_on_main_is_not_held_against_the_site():
    assert live_site.judge({'snapshot_date': '2026-12-17', 'last_checked': None}, dict(WANT, last_checked=None)) == ('current', [])


def test_expected_reads_the_captures_of_the_build_and_the_stored_check_date(tmp_path):
    (tmp_path / 'data/snapshots/imported').mkdir(parents=True)
    for name in ('2026-12-01.txt', '2026-12-03.txt', 'imported/2026-11-20.txt', 'notes.txt'):
        (tmp_path / 'data/snapshots' / name).write_text('', encoding='utf-8')
    assert live_site.expected(tmp_path) == {'snapshot_date': '2026-12-03', 'last_checked': None}
    (tmp_path / 'data/source').mkdir()
    (tmp_path / 'data/source/last-check.json').write_text('{"last_checked": "2026-12-03"}', encoding='utf-8')
    assert live_site.expected(tmp_path)['last_checked'] == '2026-12-03'


def test_expected_equals_what_the_build_wrote_into_source_json():
    """The same rule as the build: after `python scripts/build.py` (no LAST_CHECKED, as on Cloudflare Pages) the two agree."""
    path = ROOT / 'site/source.json'
    if not path.exists():
        pytest.skip('no build: run python scripts/build.py')
    built = json.loads(path.read_text(encoding='utf-8'))
    assert live_site.expected() == {k: built[k] for k in ('snapshot_date', 'last_checked')}


@pytest.fixture
def site():
    """A local server; set `answers[path] = (status, body)`."""
    answers = {}
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            code, body = answers.get(self.path, (404, b'not found'))
            self.send_response(code)
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}', answers
    server.shutdown()


@pytest.fixture
def quick(monkeypatch, tmp_path):
    """No pauses, an old enough main, and a checkout with one capture and a check date."""
    monkeypatch.setattr(live_site, 'PAUSE', 0)
    monkeypatch.setattr(live_site, 'TIMEOUT', 5)
    monkeypatch.setattr(live_site, 'head_age_minutes', lambda root=None: 600)
    monkeypatch.setattr(live_site, 'expected', lambda root=None: dict(WANT))
    output = tmp_path / 'github_output'
    monkeypatch.setenv('GITHUB_OUTPUT', str(output))
    return output


@pytest.mark.parametrize('answer, status', [
    ((200, json.dumps(WANT).encode()), 'current'),
    ((200, json.dumps(dict(WANT, snapshot_date='2026-12-15')).encode()), 'behind'),
    ((404, b'not found'), 'down'),
    ((200, b'<html>'), 'down'),
    ((200, b'\xff\xfe'), 'down'),
])
def test_main_writes_the_status_for_the_workflow(site, quick, capsys, answer, status):
    base, answers = site
    answers['/source.json'] = answer
    assert live_site.main(['--url', base + '/source.json']) == 0
    assert quick.read_text(encoding='utf-8') == f'status={status}\n'
    out = capsys.readouterr().out
    assert ('::warning::' in out) == (status in ('behind', 'down')) and out.isascii()


def test_a_host_that_does_not_answer_is_down_after_every_try(quick, monkeypatch, capsys):
    tries = []
    real = live_site.urllib.request.urlopen
    monkeypatch.setattr(live_site.urllib.request, 'urlopen', lambda *a, **k: tries.append(1) or real(*a, **k))
    with socket.socket() as s:                           # a port that nothing listens on
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    live_site.main(['--url', f'http://127.0.0.1:{port}/source.json'])
    assert quick.read_text(encoding='utf-8') == 'status=down\n' and len(tries) == live_site.ATTEMPTS


def test_a_main_that_changed_within_the_hour_is_not_checked(quick, monkeypatch):
    monkeypatch.setattr(live_site, 'head_age_minutes', lambda root=None: 12)
    monkeypatch.setattr(live_site, 'fetch', lambda *a, **k: pytest.fail('fetched'))
    live_site.main(['--url', 'http://127.0.0.1:9/source.json'])
    assert quick.read_text(encoding='utf-8') == 'status=unknown\n'


def test_an_age_that_git_cannot_tell_does_not_skip_the_check(quick, monkeypatch, site):
    base, answers = site
    answers['/source.json'] = (200, json.dumps(WANT).encode())
    monkeypatch.setattr(live_site, 'head_age_minutes', lambda root=None: None)
    live_site.main(['--url', base + '/source.json'])
    assert quick.read_text(encoding='utf-8') == 'status=current\n'


def test_head_age_of_this_checkout(tmp_path):
    age = live_site.head_age_minutes(ROOT)
    assert age is None or age >= 0
    assert live_site.head_age_minutes(tmp_path) is None      # not a git checkout


def test_the_archive_workflow_checks_the_site_before_it_changes_anything_and_reports_it():
    text = (ROOT / '.github/workflows/archive.yml').read_text(encoding='utf-8')
    assert text.index('python scripts/live_site.py') < text.index('python scripts/archive.py')
    assert "live_site: ${{ steps.live_site.outcome == 'failure' && 'error' || steps.live_site.outputs.status }}" in text
    alert = text[text.index('  alert:'):]
    assert "case '${{ needs.archive.outputs.live_site }}' in" in alert
    assert 'behind|down|error) PIPELINE=live-site RESULT=failure' in alert and 'current) PIPELINE=live-site RESULT=success' in alert
    assert 'live-site' in pipeline_alert.MEANING
