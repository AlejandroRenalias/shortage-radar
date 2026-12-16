import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build import events
from changes import feeds
from critical import history as critical_history
from critical_pages import timeline_item
from end_date import AFTER, BEFORE, SENTENCES, UNKNOWN, vs_end
from removed import removed_index
from research import question_c


def event(end, last, gone, gap=False):
    return {'EndingDate': end, 'last_seen': last, 'removed_on': gone, 'removed_after_gap': gap}


@pytest.mark.parametrize('case, expected', [
    (event('2026-12-10', '2026-12-10', '2026-12-11'), AFTER),    # listed on the end date, gone the next day
    (event('2026-12-05', '2026-12-10', '2026-12-11'), AFTER),
    (event('2026-12-11', '2026-12-10', '2026-12-11'), BEFORE),   # off the list on the end date itself
    (event('2026-12-20', '2026-12-10', '2026-12-11'), BEFORE),
    (event('2026-12-11', '2026-12-10', '2026-12-13'), UNKNOWN),  # the end date falls between the two captures
    (event('2026-12-10', '2026-12-09', '2026-12-11'), UNKNOWN),
    (event('', '2026-12-10', '2026-12-11'), UNKNOWN),
    (event('2026-12-01', '2026-12-10', '2027-01-20', gap=True), UNKNOWN),
    (event('2027-12-01', '2026-12-10', '2027-01-20', gap=True), UNKNOWN),
])
def test_rule(case, expected):
    assert vs_end(case) == expected


def notice(vnr, end):
    return {'NordicArticleNumber': vnr, 'Valid': 'K', 'UnavailableFrom': '2026-11-01', 'EndingDate': end, 'DateOfTheNotification': '2026-10-01', 'Updated': '2026-10-01', 'Company': 'Firma'}


ENDS = {'000001': ('2026-12-05', AFTER), '000002': ('2027-03-01', BEFORE), '000003': ('2026-12-06', UNKNOWN)}


def archive():
    """Captures of 1, 5 and 8 December. 1 is gone on the 8th and was listed on its end date, 2 left long before its date, the date of 3 falls between the captures."""
    all_rows = [notice(v, end) for v, (end, _) in ENDS.items()]
    keeper = notice('000009', '2027-03-01')
    snapshots = [('2026-12-01', all_rows + [keeper]), ('2026-12-05', all_rows + [keeper]), ('2026-12-08', [keeper])]
    es, history = events(snapshots)
    for e in es:
        e.update(name='Tuote', substances='Testine', strength='5 mg', form='tabletti', atc='N05AH04')
    return es, snapshots, history


def test_only_a_removed_notice_has_the_value():
    es = archive()[0]
    assert {e['NordicArticleNumber']: e.get('removed_vs_end') for e in es} == {**{v: k for v, (_, k) in ENDS.items()}, '000009': None}


def test_every_place_shows_the_value_of_the_event():
    es, snapshots, history = archive()
    expected = {v: kind for v, (_, kind) in ENDS.items()}
    assert {r['NordicArticleNumber']: r['removed_vs_end'] for r in removed_index(es)} == expected

    feed = feeds(es, snapshots, history)
    matches = {v: {'atc': 'N05AH04', 'match_type': 'exact', 'name': 'Tuote', 'strength': '5 mg'} for v in expected}
    notices = {n['NordicArticleNumber']: n for n in critical_history(es, matches, [d for d, _ in snapshots])['N05AH04']['notices']}
    for vnr, (_, kind) in ENDS.items():
        entry = next(x for x in feed['feed-fi.xml'].split('<entry>') if f'VNR: {vnr}' in x)
        assert SENTENCES[kind][1] in entry
        assert notices[vnr]['removed_vs_end'] == kind
        html = timeline_item(dict(notices[vnr], match_type='exact'))
        assert SENTENCES[kind][0] in html

    week = question_c(es, snapshots, history, {})
    assert week['reached'] == 1
    assert sorted((r['vnr'], r['reached']) for r in week['left_rows']) == [(v, {AFTER: True, BEFORE: False, UNKNOWN: None}[k]) for v, k in expected.items()]


@pytest.mark.skipif(not shutil.which('node'), reason='node is not installed')
def test_the_page_uses_the_same_sentences():
    script = ("const fs=require('fs'),vm=require('vm');const c={window:{},document:undefined};vm.createContext(c);"
              "vm.runInContext(fs.readFileSync('site/i18n.js','utf8')+';out=copy',c);"
              "console.log(JSON.stringify(['en','fi'].map(l=>[c.out[l].leftAfterEnd,c.out[l].leftBeforeEnd,c.out[l].leftEndUnknown])))")
    out = json.loads(subprocess.run(['node', '-e', script], cwd=ROOT, check=True, capture_output=True, encoding='utf-8').stdout)
    assert out == [[SENTENCES[kind][i] for kind in (AFTER, BEFORE, UNKNOWN)] for i in (0, 1)]
