"""The conditions of the test runs (tests/conftest.py) and the runs on other days (checks/clock.py) stop the tests that they are for."""
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'checks'), str(ROOT / 'scripts')]
import clock
from check_pages import Quiet, Server


def outcome(folder, text, *options):
    """Runs a test file with the conditions of this folder's tests, on a machine that has a git identity and a network."""
    (folder / 'home').mkdir(exist_ok=True)
    (folder / 'home/.gitconfig').write_text('[user]\n name = a\n email = a@example.org\n', encoding='utf-8')
    (folder / 'test_it.py').write_text(text, encoding='utf-8')
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')} | {'HOME': str(folder / 'home'), 'PYTHONPATH': str(ROOT / 'tests')}
    done = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'conftest', '-p', 'no:cacheprovider', '--rootdir', str(folder), *options, 'test_it.py'],
                          cwd=folder, env=env, capture_output=True, text=True)
    return done.returncode, done.stdout


@pytest.mark.parametrize('body, reason', [
    ('subprocess.run(["git", "init", "-q"], check=True); subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "a"], check=True)', 'returned non-zero'),
    ('socket.create_connection(("192.0.2.1", 80), timeout=1)', 'must not need the network'),
    ('try: urllib.request.urlopen("http://192.0.2.1/", timeout=1)\n    except OSError: pass', 'must not need the network'),
    ('subprocess.run([sys.executable, "-c", "import urllib.request; urllib.request.urlopen(\\"http://192.0.2.1/\\", timeout=1)"], check=True)', 'refused'),
    ('assert ThreadingHTTPServer(("127.0.0.1", 0), None).server_port > 10080', 'AssertionError'),
])
def test_a_test_that_depends_on_the_machine_fails(tmp_path, body, reason):
    code, out = outcome(tmp_path, f'import socket, subprocess, sys, urllib.request\nfrom http.server import ThreadingHTTPServer\n\ndef test_a(tmp_path):\n    {body}\n')
    assert code == 1 and reason in out, out


def test_a_test_that_brings_its_own_conditions_passes(tmp_path):
    code, out = outcome(tmp_path, 'import subprocess\n\ndef test_a(tmp_path):\n    run = lambda *a: subprocess.run(["git", *a], cwd=tmp_path, check=True)\n'
                                  '    run("init", "-q")\n    run("-c", "user.name=a", "-c", "user.email=b", "commit", "-q", "--allow-empty", "-m", "a")\n')
    assert code == 0, out


def test_shuffle_finds_a_test_that_needs_another_one(tmp_path):
    text = 'seen = []\n\n' + '\n\n'.join(f'def test_{n}():\n    seen.append({n})\n    assert len(seen) == {n + 1}\n' for n in range(6))
    assert outcome(tmp_path, text)[0] == 0
    first, second = (outcome(tmp_path, text, '--shuffle=a') for _ in range(2))
    assert first[0] == second[0] == 1
    assert [line for line in first[1].splitlines() if line.startswith('FAILED')] == [line for line in second[1].splitlines() if line.startswith('FAILED')]


def test_a_server_for_a_browser_gets_a_port_that_browsers_open():
    ports = []
    for kind in (Server, ThreadingHTTPServer, Server, Server):
        with kind(('127.0.0.1', 0), Quiet) as server:
            ports.append(server.server_port)
    assert min(ports[0], ports[2], ports[3]) > 10080


# ---- Another day

@pytest.mark.parametrize('name, now, expected', [
    ('later', '2026-12-26T10:00', '2027-02-09T10:00'),
    ('new-year', '2026-12-26T10:00', '2026-12-31T22:30'), ('new-year', '2026-12-31T23:00', '2027-12-31T22:30'),
    ('leap-day', '2026-12-26T10:00', '2028-02-29T21:30'), ('leap-day', '2028-03-01T10:00', '2032-02-29T21:30'),
    ('2027-03-31T21:30', '2026-12-26T10:00', '2027-03-31T21:30'),
])
def test_the_named_days_are_ahead(name, now, expected):
    at = lambda text: datetime.fromisoformat(text).replace(tzinfo=timezone.utc)
    assert clock.moment(name, at(now)) == at(expected)


@pytest.mark.skipif(not sys.platform.startswith('linux') or not shutil.which('cc'), reason='checks/clock.py needs Linux and a C compiler')
def test_the_clock_moves_for_python_and_for_node_and_a_wait_stays_a_wait():
    code = ('import datetime, subprocess, time\n'
            'start = time.monotonic(); time.sleep(0.05)\n'
            'print(datetime.datetime.now(datetime.timezone.utc).date(), time.strftime("%F", time.gmtime()), 0.04 < time.monotonic() - start < 30)\n'
            'print(subprocess.run(["node", "-p", "new Date().toISOString().slice(0, 10)"], capture_output=True, text=True).stdout)\n')
    done = subprocess.run([sys.executable, ROOT / 'checks/clock.py', '2031-05-06T12:00', sys.executable, '-c', code], capture_output=True, text=True)
    assert done.stdout.split()[-4:] == ['2031-05-06', '2031-05-06', 'True', '2031-05-06'], done.stdout + done.stderr
