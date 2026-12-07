"""An ongoing notice stands for its package even when a newer upcoming notice of the same VNR exists (review of the two-notices fix, fixture VNR 068937)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import critical
from build import end_date_changes, events, read_snapshot
from group_pages import group_page
from history_cards import card, coverage, differences
from medicine_pages import page_data
from research import question_a
from slices import summary
from triage import one_per_vnr

VNR = '068937'
DAYS = ['2026-12-02', '2026-12-03']


def fixture():
    """The real capture of 2 Dec 2026, then the same capture with a newer upcoming notice for VNR 068937, whose ongoing notice stays."""
    rows = read_snapshot(ROOT / 'data/snapshots/2026-12-02.txt')
    ongoing = next(r for r in rows if r['NordicArticleNumber'] == VNR)
    assert ongoing['Valid'] == 'K' and ongoing['EndingDate'] == '2027-02-15'
    upcoming = dict(ongoing, Valid='E', UnavailableFrom='2026-12-10', EndingDate='2026-12-31', DateOfTheNotification='2026-12-02', Company='Review Fixture Oy')
    return rows, ongoing, upcoming


def built(extra_first=False):
    rows, ongoing, upcoming = fixture()
    later = [upcoming] + rows if extra_first else rows + [upcoming]
    es, history = events([(DAYS[0], rows), (DAYS[1], later)])
    return rows, es, history


def test_headline_keeps_the_package_as_short_now():
    for extra_first in (False, True):
        rows, es, _ = built(extra_first)
        meta = {'snapshot_date': DAYS[1]}
        control = summary([dict(r) for r in rows], meta)
        home = summary([e for e in es if not e['removed_on']], meta)
        assert (home['total'], home['short_now'], home['expected_soon']) == (control['total'], control['short_now'], control['expected_soon'])
        assert home['companies'] == control['companies']


def test_history_card_shows_the_ongoing_estimate_and_both_notices_keep_theirs():
    _, es, history = built()
    mine = [e for e in es if e['NordicArticleNumber'] == VNR]
    c = card(mine, DAYS, history, end_date_changes, coverage(DAYS)['first'])
    assert c['notices'] == 2 and c['end']['estimate'] == '2027-02-15' and c['end']['current']
    assert differences(VNR, c, mine, DAYS, history, end_date_changes) == []
    assert sorted(e['EndingDate'] for e in mine) == ['2026-12-31', '2027-02-15']


def test_group_research_recorded_notice_eu_row_and_medicine_page_use_the_ongoing_notice():
    _, es, _ = built()
    mine = [dict(e, atc='N06DA04', name='Galantamin Orion', other_packages_count=0, substitution_group='1233', medicine_page='m1') for e in es if e['NordicArticleNumber'] == VNR]
    ongoing = next(e for e in mine if e['Valid'] == 'K')
    assert one_per_vnr(mine) == [ongoing] and one_per_vnr(mine[::-1]) == [ongoing]
    page = group_page(mine, [])
    assert page['counts']['listed'] == 1 and page['packages'][0]['company'] == ongoing['Company']
    kanta = {VNR: {'substances': ('1',), 'substance_fi': ['galantamiini'], 'strength': '8 mg', 'form': '10', 'human': True, 'atc': 'N06DA04'}}
    assert [r['end'] for r in question_a(mine, {}, {}, kanta)['rows']] == [ongoing['EndingDate']]
    (row,) = critical.current_rows(mine, {VNR: {'vnr': VNR, 'match_type': 'exact', 'atc': 'N06DA04', 'name': 'Galantamin Orion'}})
    assert row['status'] == 'ongoing' and row['end'] == '2027-02-15'
    group = {'id': 'm1', 'inputs': {'substances': [], 'form': ['', ''], 'routes': [], 'atc': '', 'device': ['', ''], 'presentation': {}}}
    meta = dict.fromkeys(('archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked'), '')
    assert [e['EndingDate'] for e in page_data(group, mine[::-1], meta)['packages'][0]['events']] == ['2027-02-15', '2026-12-31']


def test_within_one_status_the_latest_notification_wins():
    base = {'NordicArticleNumber': VNR, 'Valid': 'E', 'UnavailableFrom': '2026-12-10', 'Company': 'A'}
    old, new = dict(base, DateOfTheNotification='2026-11-01'), dict(base, DateOfTheNotification='2026-12-02')
    assert one_per_vnr([old, new]) == [new] and one_per_vnr([new, old]) == [new]
