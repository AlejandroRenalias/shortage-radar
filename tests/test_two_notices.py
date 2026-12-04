"""Two valid notices for one VNR (full-site review, blocker 3): both stay in the data, and every package count counts the VNR once."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import record_triage
from build import events, read_snapshot
from changes import week_summary
from group_pages import differences, group_shards
from research import publish_research
from slices import summary

VNR = '104836'
DAYS = ['2026-11-24', '2026-12-01']


def fixture():
    """The reviewer's fixture: the real capture of 1 Dec 2026 plus a second notice for VNR 104836; the capture a week before does not list the package."""
    rows = read_snapshot(ROOT / 'data/snapshots/2026-12-01.txt')
    first = next(r for r in rows if r['NordicArticleNumber'] == VNR)
    second = dict(first, DateOfTheNotification='2026-11-25', EndingDate='2026-12-04', Company='Second Oy')
    before = [r for r in rows if r['NordicArticleNumber'] != VNR]
    return [(DAYS[0], before), (DAYS[1], rows + [second])], len(before) + 1


def test_history_summary_week_and_research_count_a_package_once(tmp_path):
    snapshots, packages = fixture()
    es, history = events(snapshots)
    current = [dict(e, atc='N05', impact='nogroup' if e['Company'] == 'Second Oy' else 'substitute') for e in es if not e['removed_on']]
    assert len([e for e in current if e['NordicArticleNumber'] == VNR]) == 2      # both notices are kept
    assert [h['count'] for h in history] == [packages - 1, packages]
    meta = {'archive_start': DAYS[0], 'snapshot_date': DAYS[1], 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None}
    home = summary(current, meta)
    assert home['total'] == home['short_now'] + home['expected_soon'] + home['expected_later'] == packages
    assert sum(home['impact'][k] for k in ('substitute', 'no_alternative', 'nogroup', 'vet')) == packages
    assert sum(home['forms'].values()) == sum(home['atc'].values()) == sum(home['companies'].values()) == packages
    # The representative is the notice with the latest notification date: its company and impact stand for the package.
    assert home['companies']['Second Oy'] == 1 and home['impact']['nogroup'] == 1
    week = week_summary(es, snapshots, history)
    assert (week['new'], week['left'], week['count_from'], week['count_to']) == (1, 0, packages - 1, packages)
    # The Research guard agrees with the published files.
    site = tmp_path / 'site'
    site.mkdir()
    for name, value in (('current.json', dict(meta, events=current)), ('summary.json', home), ('history.json', {'history': history, 'max_gap_days': 14})):
        (site / name).write_text(json.dumps(value), encoding='utf-8')
    assert publish_research(site, [dict(e, atc='N05') for e in es], history, meta, current, tmp_path / 'none') == []
    assert json.loads((site / 'r/summary.json').read_text(encoding='utf-8'))['trend']['days'][-1]['count'] == packages


def test_both_notices_leaving_is_one_package_leaving():
    snapshots, packages = fixture()
    captures = [(DAYS[0], snapshots[1][1]), (DAYS[1], snapshots[0][1])]
    es, history = events(captures)
    week = week_summary(es, captures, history)
    assert (week['new'], week['left'], week['count_from'], week['count_to']) == (0, 1, packages, packages - 1)


def test_group_page_tally_and_rows_count_a_package_once():
    def notice(vnr, notified):
        return {'NordicArticleNumber': vnr, 'DateOfTheNotification': notified, 'UnavailableFrom': '2026-11-01', 'Company': 'Firma', 'substitution_group': '0001',
                'name': 'Nimi', 'strength': '1 mg', 'pack_label': {'en': '', 'fi': ''}, 'other_packages_count': 0}
    current = [notice('104836', '2026-10-01'), notice('104836', '2026-11-25'), notice('222222', '2026-10-01')]
    shards, withheld = group_shards(current, {}, {'archive_start': 'a', 'snapshot_date': 'b', 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None})
    page = shards['01']['groups']['0001']
    assert withheld == {} and page['counts']['listed'] == 2 and [p['vnr'] for p in page['packages']] == ['104836', '222222']
    assert differences(current, {'available': [], 'short': []}, page) == []
    assert 'listed_rows' in differences(current, {'available': [], 'short': []}, dict(page, counts=dict(page['counts'], listed=3)))


def test_the_recorded_triage_counts_count_a_package_once(monkeypatch, tmp_path):
    snapshots, packages = fixture()
    monkeypatch.setattr(record_triage, 'register', lambda *args: {})
    monkeypatch.setattr(record_triage, 'require_join', lambda *args: None)  # no register here; the join rule has its own tests
    monkeypatch.setattr(record_triage, 'register_date', lambda path: DAYS[1])
    entry = record_triage.entry(DAYS[1], snapshots[1][1], tmp_path / 'register.xml')
    assert entry['total'] == sum(entry[k] for k in ('substitute', 'no_alternative', 'nogroup', 'vet')) == packages
