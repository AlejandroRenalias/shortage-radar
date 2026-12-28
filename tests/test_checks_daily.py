"""checks/daily.py runs the workflow as GitHub does, and its rules do find what they are for."""
import argparse
import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip('yaml')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'checks'))
import daily

WORKFLOW = '''
jobs:
  work:
    steps:
      - uses: actions/checkout@v7
      - name: Save
        id: save
        run: |
          echo "date=$(date -u +%F)" >> "$GITHUB_OUTPUT"
          python save.py
      - name: May fail
        id: may
        continue-on-error: true
        run: exit 3
      - name: Sees the failure
        if: steps.may.outcome == 'failure' && steps.save.outputs.date != ''
        env:
          DAY: ${{ steps.save.outputs.date }}
        run: test "$DAY" = 2027-03-01
      - name: Fails
        id: fails
        if: ${{ github.event_name == 'schedule' }}
        run: exit 1
      - name: Not after a failure
        run: exit 0
      - name: Always
        if: always() && !cancelled()
        run: git config user.name a; git config user.email a@example.org; git add data; git commit -qm x; git push -q origin HEAD:main
      - name: On a failure
        if: failure() && steps.fails.outcome == 'failure'
        run: exit 0
'''
SAVE = 'import urllib.request, time; from pathlib import Path; time.sleep(999)\nPath("data/a.txt").write_bytes(urllib.request.urlopen("https://data.pilvi.fimea.fi/list.txt").read())\nPath("data/b.txt").write_text("0123456789")\n'


@pytest.fixture
def world(tmp_path):
    seed = tmp_path / 'seed'
    for name, text in (('.github/workflows/work.yml', WORKFLOW), ('save.py', SAVE), ('data/a.txt', 'old'), ('data/b.txt', 'old')):
        (seed / name).parent.mkdir(parents=True, exist_ok=True)
        (seed / name).write_text(text, encoding='utf-8')
    daily.git('init', '-q', '-b', 'main', cwd=seed)
    daily.git('add', '-A', cwd=seed)
    daily.git('commit', '-qm', 'a', cwd=seed)
    daily.git('clone', '-q', '--bare', seed, tmp_path / 'first.git')

    class Shared:
        folder, bin, inject, web = tmp_path, tmp_path / 'bin', tmp_path / 'inject', {}
    daily.Shared.programs(Shared)
    server = ThreadingHTTPServer(('127.0.0.1', 0), daily.Web)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield daily.World(tmp_path / 'world', tmp_path / 'first.git', server.server_port, Shared)
    server.shutdown()


def test_a_job_runs_as_on_github(world):
    world.serve(**{'data.pilvi.fimea.fi/list.txt': b'new'})
    run = world.run('work.yml', 'work', datetime(2027, 3, 1, 4, 35, tzinfo=timezone.utc))
    assert run.outcomes == {'Save': 'success', 'May fail': 'failure', 'Sees the failure': 'success', 'Fails': 'failure', 'Not after a failure': 'skipped', 'Always': 'success', 'On a failure': 'success'}, run.log
    assert not run.succeeded and run.failed() == ['May fail', 'Fails']
    assert world.blob('data/a.txt') == b'new' and set(world.files()) == {'data/a.txt', 'data/b.txt'}


def test_a_source_that_does_not_answer_and_a_write_that_is_cut(world):
    day = datetime(2027, 3, 1, 4, 35, tzinfo=timezone.utc)
    world.serve()
    run = world.run('work.yml', 'work', day)
    assert run.outcomes['Save'] == 'failure' and '404' in run.log['Save'] and world.blob('data/a.txt') == b'old'
    world.serve(**{'data.pilvi.fimea.fi/list.txt': (200, {'Content-Length': '99'}, b'half')})
    assert 'IncompleteRead' in world.run('work.yml', 'work', day).log['Save']
    world.serve(**{'data.pilvi.fimea.fi/list.txt': b'new'})
    cut = world.run('work.yml', 'work', day, until='Save', stop=('Save', 2))
    assert cut.outcomes == {'Save': 'failure'} and (cut.work / 'data/a.txt').read_text(encoding='utf-8') == 'new' and (cut.work / 'data/b.txt').read_text(encoding='utf-8') == '01234'


@pytest.mark.parametrize('text, value', [
    ("steps.a.outputs.x == 'yes' && 'one' || 'two'", 'one'), ("steps.a.outcome == 'failure' && 'error' || steps.a.outputs.x", 'yes'),
    ("!inputs.b && always()", True), ("steps.none.outputs.x", ''), ("github.ref != 'refs/heads/main'", False), ("'a && !b'", 'a && !b'),
])
def test_the_expressions_of_a_workflow(text, value):
    context = {'steps': {'a': {'outcome': 'success', 'outputs': {'x': 'yes'}}}, 'inputs': {}, 'github': {'ref': 'refs/heads/main'}, 'job': {'failed': False}}
    assert daily.expression(text, context) == value


def test_the_list_of_the_next_day_has_no_estimate_that_has_passed(tmp_path):
    row = lambda n, end: [f'{n:06d}', 'K', '2026-12-01', end, '2026-12-01', '2026-12-01', 'A;B']
    rows = [row(n, end) for n, end in enumerate(['2026-12-30', '2026-12-31', '2027-01-01'])]
    assert daily.rows_of(daily.as_list(rows)) == rows
    # Eight lists before, a package with an estimate that lies ahead and one with an estimate that has passed: the first one comes back.
    (tmp_path / 'data/snapshots').mkdir(parents=True)
    for n in range(8):
        (tmp_path / f'data/snapshots/2026-12-2{n}.txt').write_bytes(daily.as_list([row(8, '2027-03-01'), row(9, '2026-12-30')] if n == 0 else []))
    shared = argparse.Namespace(seed=tmp_path)
    after = daily.Shared.next_rows(shared, rows, date(2026, 12, 31))
    assert [(r[0], r[3]) for r in after] == [('000008', '2027-03-01'), ('000001', '2026-12-31'), ('000002', '2027-01-01')]


def test_scenarios_that_run_side_by_side_share_one_list_of_releases(tmp_path, monkeypatch):
    (tmp_path / 'data/kanta').mkdir(parents=True)
    (tmp_path / 'data/kanta/a.zip').write_bytes(b'first')
    (tmp_path / 'data/kanta/manifest.json').write_text(json.dumps([{'version': '2026.24', 'valid_from': '2026-12-15', 'valid_to': '2026-12-31', 'file': 'a.zip'}]), encoding='utf-8')
    monkeypatch.setattr(daily, 'release_of', lambda data, *about: (time.sleep(0.01), data + b'+')[1])
    shared = argparse.Namespace(seed=tmp_path, made=[], lock=threading.Lock())
    with ThreadPoolExecutor(8) as pool:
        lists = list(pool.map(lambda _: daily.Shared.releases(shared, date(2027, 3, 1)), range(8)))
    assert all(made == lists[0] for made in lists) and [r[:2] for r in lists[0]] == [(2026, 24), (2027, 1), (2027, 2), (2027, 3), (2027, 4), (2027, 5)] and all(r[4] for r in lists[0])


def test_a_step_says_when_it_was_stopped_and_shows_the_folder_that_it_finds(world):
    world.serve(**{'data.pilvi.fimea.fi/list.txt': b'new'})
    day, found = datetime(2027, 3, 1, tzinfo=timezone.utc), {}
    look = lambda name, work: found.setdefault(name, (work / 'data/a.txt').read_text(encoding='utf-8'))
    world.run('work.yml', 'work', day, until='May fail', before=look)
    logs = [world.run('work.yml', 'work', day, until='Save', stop=('Save', number)).log['Save'] for number in (1, 2, 3)]
    assert ['STOPPED in a write' in log for log in logs] == [True, True, False]
    assert found == {'Save': 'old', 'May fail': 'new'}


class Kept:
    """A repository after a run, for the rules about it."""
    def __init__(self, newest, checked):
        self.blobs = {'data/snapshots/2026-12-26.txt': b'old', 'data/snapshots/2026-12-27.txt': newest, 'data/source/last-check.json': json.dumps({'last_checked': checked}).encode()}

    def files(self):
        return dict.fromkeys(self.blobs, '')

    def blob(self, name):
        return self.blobs[name]


@pytest.mark.parametrize('newest, checked, outcomes, rules', [
    (b'new', '2026-12-27', {'a': 'success'}, []), (b'cut', '2026-12-27', {'a': 'success'}, ['the-list-is-kept']), (b'new', '2026-12-26', {'a': 'success'}, ['the-list-is-kept']),
    (b'new', '2026-12-27', {'a': 'failure'}, ['no-step-fails']),
])
def test_what_a_good_day_leaves_behind(newest, checked, outcomes, rules):
    run = daily.Run(None, outcomes, {}, True, {})
    assert [r for r, *_ in daily.good_run(Kept(newest, checked), run, datetime(2026, 12, 27, tzinfo=timezone.utc).date(), b'new', 'a day')] == rules


PAGE = '<link rel="canonical" href="https://a.pages.dev/about"><meta property="og:url" content="https://a.pages.dev/about"><a href="./">Home</a><a href="about.html#x">About</a><script src="assets/a.js"></script>'
SITE = {'index.html': PAGE, 'about.html': PAGE, '404.html': '<a href="/r/">Home</a><script src="/r/assets/a.js"></script>', 'assets/a.js': '', 'sitemap.xml': '<loc>https://a.pages.dev/about</loc>',
        'feed.xml': '<id>https://old.github.io/x</id><link href="https://a.pages.dev/feed.xml"/>', 'source.json': '{"last_checked": "2026-12-20"}'}


@pytest.mark.parametrize('change, rule', [
    ({}, None),
    ({'about.html': PAGE.replace('./', 'gone.html')}, 'links-lead-somewhere'),
    ({'about.html': PAGE.replace('./', '/')}, 'links-lead-somewhere'),  # outside the folder of the site
    ({'404.html': '<script src="assets/a.js"></script>'}, 'links-lead-somewhere'),
    ({'about.html': PAGE.replace('a.pages.dev/about', 'a.pages.dev/gone')}, 'links-lead-somewhere'),
    ({'feed.xml': '<link href="https://a.pages.dev/gone.xml"/>'}, 'links-lead-somewhere'),
    ({'sitemap.xml': '<loc>https://b.github.io/about</loc>'}, 'one-host'),
    ({'about.html': PAGE.replace('a.pages.dev', 'b.github.io')}, 'one-host'),
    ({'source.json': '{"last_checked": "2026-12-27"}'}, 'check-date'),
    ({'source.json': '{"last_checked": null}'}, 'check-date'),
    ({'source.json': '{}'}, 'check-date'),
])
def test_what_is_wrong_on_a_host_is_found(tmp_path, change, rule):
    for name, text in {**SITE, **change}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf-8')
    found = [r for r, *_ in daily.judge_host(tmp_path, '/r/', 'a host', '2026-12-20', may_be_unknown=False)]
    assert set(found) == ({rule} if rule else set())


def test_a_date_that_is_not_known_is_right_where_it_cannot_be_looked_up(tmp_path):
    for name, text in {**SITE, 'source.json': '{"last_checked": null}'}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf-8')
    assert not list(daily.judge_host(tmp_path, '/r/', 'a host', '2026-12-20', may_be_unknown=True))


def test_a_scenario_that_does_not_exist_is_an_error():
    done = subprocess.run([sys.executable, ROOT / 'checks/daily.py', '--only', 'comming days'], capture_output=True, text=True, check=False)
    assert done.returncode and 'no such part' in done.stderr
