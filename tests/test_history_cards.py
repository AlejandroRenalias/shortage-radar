"""History cards (scripts/history_cards.py): the card of a package must come from the events and captures the build holds, with the build's own gap and end date rules.

Fixtures go through the real parser (`read_snapshot`) and `events`. The real archive is checked against a separate, plain re-count from the raw rows (the rules of the phase 0 data check)."""
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import build
import gaps
import history_cards as H
from build import HEADER, end_date_changes, events, read_snapshot

ROOT = Path(__file__).resolve().parents[1]
META = {'archive_start': '2026-01-01', 'snapshot_date': '2026-01-13', 'generated_at': '2026-03-01T04:00:00+00:00'}


def row(vnr='111111', ending='2027-01-01', start='2026-01-01', notified='2026-01-01'):
    return dict(zip(HEADER, [vnr, 'K', start, ending, notified, '2026-01-01', 'Company']))


def after(day, n):
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def parsed(tmp_path, captures):
    """[(day, [row dict])] -> the captures as the real parser reads them from files."""
    out = []
    for day, rows in captures:
        path = tmp_path / f'{day}.txt'
        with path.open('w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=HEADER, delimiter=';', lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows or [row('999999')])      # a capture needs a row; another package fills it
        out.append((day, read_snapshot(path)))
    return out


def cards_of(tmp_path, captures, vnr='111111'):
    es, history = events(parsed(tmp_path, captures))
    found, withheld, _ = H.cards(es, history, end_date_changes)
    assert withheld == {}
    return found[vnr], es, history


def test_a_gap_longer_than_the_limit_is_not_a_repeat_and_is_not_listed_time(tmp_path):
    a, b = '2026-01-01', '2026-01-16'                   # 15 days: a gap
    c, es, _ = cards_of(tmp_path, [(a, [row()]), (b, [row()])])
    assert c['times'] == 1 and len(c['episodes']) == 1 and c['episodes'][0]['captures'] == 2
    assert c['gaps'] == [{'from': a, 'to': b, 'days': 15}]
    assert len(es) == 1 and len(es[0]['spans']) == 2


def test_exactly_the_limit_is_joined(tmp_path):
    a, b = '2026-01-01', '2026-01-15'
    c, _, _ = cards_of(tmp_path, [(a, [row()]), (b, [row()])])
    assert c['times'] == 1 and c['gaps'] == []


def test_one_capture_without_the_package_is_a_repeat(tmp_path):
    c, _, _ = cards_of(tmp_path, [('2026-01-01', [row()]), ('2026-01-05', [row()]), ('2026-01-09', [row('222222')]), ('2026-01-12', [row()])])
    assert c['times'] == 2
    assert [(e['first_seen'], e['last_seen'], e['captures']) for e in c['episodes']] == [('2026-01-01', '2026-01-05', 2), ('2026-01-12', '2026-01-12', 1)]
    assert c['gaps'] == [] and c['left'] is None


def test_an_absence_across_a_long_gap_is_still_a_repeat_but_never_a_repeat_made_by_the_gap_alone(tmp_path):
    # Listed, then not listed in one capture 20 days later, then listed again: the absence is observed, so two times.
    c, _, _ = cards_of(tmp_path, [('2026-01-01', [row()]), ('2026-01-21', [row('222222')]), ('2026-01-25', [row()])])
    assert c['times'] == 2
    # Listed in both captures that lie 40 days apart, with no capture between: one time with one gap.
    c, _, _ = cards_of(tmp_path, [('2026-01-01', [row()]), ('2026-02-10', [row()])])
    assert c['times'] == 1 and len(c['gaps']) == 1


def changed(notice, later, earlier):
    return {'notice': notice, 'changes': later + earlier, 'later': later, 'earlier': earlier}


def test_estimate_moved_later_earlier_and_twice_between_captures(tmp_path):
    c, es, history = cards_of(tmp_path, [('2026-01-01', [row(ending='2026-02-01')]), ('2026-01-05', [row(ending='2026-03-01')]), ('2026-01-09', [row(ending='2026-02-20')]),
                                         ('2026-01-13', [row(ending='2026-02-20')])])
    assert c['end'] == {'changes': 2, 'later': 1, 'earlier': 1, 'max_later': 28, 'by_notice': [changed('latest', 1, 1)], 'over_gap': [], 'estimate': '2026-02-20', 'current': True}
    # Two steps made between two captures are one change (the same limit as the build's own count).
    c, es, history = cards_of(tmp_path, [('2026-01-01', [row(ending='2026-02-01')]), ('2026-01-05', [row(ending='2026-02-08')])])
    assert c['end']['changes'] == 1 and c['end']['max_later'] == 7
    assert end_date_changes(es, history)['changed'] == 1


def test_an_estimate_change_across_a_gap_is_not_counted_and_the_limit_is_the_builds(tmp_path, monkeypatch):
    captures = [('2026-01-01', [row(ending='2026-02-01')]), ('2026-01-12', [row(ending='2026-02-08')])]
    c, es, history = cards_of(tmp_path, captures)
    assert c['end']['changes'] == 1 and end_date_changes(es, history)['changed'] == 1
    monkeypatch.setattr(gaps, 'MAX_GAP_DAYS', 7)           # the one place where the limit is set
    c, es, history = cards_of(tmp_path, captures)
    assert c['end']['changes'] == 0 and end_date_changes(es, history)['changed'] == 0
    assert H.empty_shards(META, [d for d, _ in parsed(tmp_path, captures)])['00']['max_gap_days'] == 7
    c, _, _ = cards_of(tmp_path, [('2026-01-01', [row(ending='2026-02-01')]), ('2026-02-10', [row(ending='2026-03-01')])])
    assert c['end']['changes'] == 0 and c['end']['estimate'] == '2026-03-01'


def test_the_changes_are_told_by_notice_the_latest_first(tmp_path):
    old, second, new = ({'start': day, 'notified': day} for day in ('2025-12-01', '2026-01-09', '2026-01-17'))
    captures = [('2026-01-01', [row(ending='2026-02-01', **old)]), ('2026-01-05', [row(ending='2026-03-01', **old)]), ('2026-01-09', [row(ending='2026-04-01', **second)]),
                ('2026-01-13', [row(ending='2026-03-20', **second)]), ('2026-01-17', [row(ending='2026-06-01', **new)])]
    # The estimate of the latest notice never moved: the two changes are those of two earlier ones, the newer one first.
    end = cards_of(tmp_path, captures)[0]['end']
    assert end['estimate'] == '2026-06-01' and end['by_notice'] == [changed('earlier', 0, 1), changed('earlier', 1, 0)] and (end['changes'], end['later'], end['earlier']) == (2, 1, 1)
    # When it moves too, it comes first.
    later = [*captures, ('2026-01-21', [row(ending='2026-07-01', **new)]), ('2026-01-25', [row(ending='2026-08-01', **new)])]
    assert cards_of(tmp_path, later)[0]['end']['by_notice'] == [changed('latest', 2, 0), changed('earlier', 0, 1), changed('earlier', 1, 0)]
    # A notice that is listed at the same time as the latest one is no earlier one. The order of the notices in the files does not matter.
    es, history = events(parsed(tmp_path, [('2026-01-01', [row(ending='2026-02-01', **old), row(ending='2026-06-01', **second)]), ('2026-01-05', [row(ending='2026-03-01', **old), row(ending='2026-06-01', **second)])]))
    assert H.changes_by_notice(es, history, end_date_changes) == H.changes_by_notice(es[::-1], history, end_date_changes) == [changed('other', 1, 0)]
    # Both are listed at the same time and both changed: the one whose estimate the card shows comes first, also when the other one began later.
    first, late = dict(start='2026-01-01', notified='2026-01-01'), dict(start='2025-12-20', notified='2025-12-20')
    both = [('2026-01-01', [row(ending='2026-05-01', **first)]), ('2026-01-05', [row(ending='2026-06-01', **first), row(ending='2026-02-01', **late)]), ('2026-01-09', [row(ending='2026-06-01', **first), row(ending='2026-03-01', **late)])]
    es, history = events(parsed(tmp_path, both))
    assert H.representative(es)['first_seen'] == '2026-01-01'
    assert [n['notice'] for n in H.changes_by_notice(es, history, end_date_changes)] == ['latest', 'other']
    # No change, no entry.
    assert cards_of(tmp_path, captures[:1])[0]['end']['by_notice'] == []


def move(old_day, new_day, old, new, notice='latest'):
    return {'from': old_day, 'to': new_day, 'old': old, 'new': new, 'notice': notice}


def test_an_estimate_that_moved_over_a_gap_is_given_with_both_dates(tmp_path):
    before, after_gap = ('2026-01-01', [row(ending='2026-02-01')]), ('2026-02-10', [row(ending='2026-03-01')])
    c, _, _ = cards_of(tmp_path, [before, after_gap])
    assert c['end']['over_gap'] == [move('2026-01-01', '2026-02-10', '2026-02-01', '2026-03-01')] and c['end']['changes'] == 0
    # A later change is counted, and the one over the gap is still there.
    c, _, _ = cards_of(tmp_path, [before, after_gap, ('2026-02-14', [row(ending='2026-04-01')])])
    assert c['end']['over_gap'] == [move('2026-01-01', '2026-02-10', '2026-02-01', '2026-03-01')] and (c['end']['changes'], c['end']['later'], c['end']['max_later']) == (1, 1, 31)
    # Two gaps: one entry for each, the old date with the last capture that shows it.
    c, _, _ = cards_of(tmp_path, [before, ('2026-01-05', [row(ending='2026-02-01')]), after_gap, ('2026-04-01', [row(ending='2026-02-15')])])
    assert c['end']['over_gap'] == [move('2026-01-05', '2026-02-10', '2026-02-01', '2026-03-01'), move('2026-02-10', '2026-04-01', '2026-03-01', '2026-02-15')] and c['end']['changes'] == 0
    # The same date on both sides of the gap is no change.
    c, _, _ = cards_of(tmp_path, [before, ('2026-02-10', [row(ending='2026-02-01')])])
    assert c['end']['over_gap'] == [] and c['gaps']


def test_a_move_over_a_gap_says_whose_notice_it_is_and_separate_notices_have_none(tmp_path):
    first, moved = ('2026-01-01', [row(ending='2026-02-01')]), row(ending='2026-03-01')
    new = row(ending='2026-06-01', start='2026-02-12', notified='2026-02-12')
    over = lambda *captures: cards_of(tmp_path, [first, *captures])[0]['end']
    assert over(('2026-02-10', [moved]), ('2026-02-14', [new]))['over_gap'] == [move('2026-01-01', '2026-02-10', '2026-02-01', '2026-03-01', 'earlier')]
    # Listed at the same time as the notice that stands for the package: neither the latest one nor an earlier one.
    both = over(('2026-02-10', [moved]), ('2026-02-14', [moved, new]))
    assert both['estimate'] == '2026-06-01' and both['over_gap'] == [move('2026-01-01', '2026-02-10', '2026-02-01', '2026-03-01', 'other')]
    # Another notification date is another notice, with an end date of its own: nothing moved.
    end = over(('2026-02-10', [new]))
    assert end['over_gap'] == [] and end['changes'] == 0 and end['estimate'] == '2026-06-01'


def test_moves_over_gaps_come_in_the_order_of_the_captures_and_not_of_the_notices(tmp_path):
    one, two = dict(start='2026-01-01', notified='2026-01-01'), dict(start='2025-12-01', notified='2025-12-01')
    a, b, c = '2026-01-01', '2026-02-10', '2026-04-01'
    es, history = events(parsed(tmp_path, [(a, [row(ending='2026-05-01', **one), row(ending='2026-06-01', **two)]), (b, [row(ending='2026-05-01', **one), row(ending='2026-07-01', **two)]),
                                           (c, [row(ending='2026-08-01', **one), row(ending='2026-07-01', **two)])]))
    days = H.capture_days(history)
    for order in (es, es[::-1]):
        assert [(m['from'], m['to'], m['new']) for m in H.moves_over_gaps(order, days, history, end_date_changes)] == [(a, b, '2026-07-01'), (b, c, '2026-08-01')]


def test_first_capture_only_and_first_capture_kinds(tmp_path):
    c, _, _ = cards_of(tmp_path, [('2026-01-01', [row()]), ('2026-01-05', [row('222222')])])
    assert (c['first_capture'], c['times'], c['first_seen']) == ('archive', 1, '2026-01-01')
    assert c['left'] == {'last_seen': '2026-01-01'}
    # first capture after a long gap
    c, _, _ = cards_of(tmp_path, [('2026-01-01', [row('222222')]), ('2026-03-01', [row()]), ('2026-03-05', [row()])])
    assert c['first_capture'] == 'series' and c['first_seen'] == '2026-03-01'
    c, _, _ = cards_of(tmp_path, [('2026-01-01', [row('222222')]), ('2026-01-05', [row()])])
    assert c['first_capture'] == ''


def test_a_package_that_left_the_list(tmp_path):
    c, _, _ = cards_of(tmp_path, [('2026-01-01', [row()]), ('2026-01-05', [row()]), ('2026-01-09', [row('222222')]), ('2026-01-13', [row('222222')])])
    assert c['left'] == {'last_seen': '2026-01-05'} and c['end']['current'] is False
    c, _, _ = cards_of(tmp_path, [('2026-01-01', [row()]), ('2026-02-10', [row('222222')])])      # removal seen across a long gap: the day it left is unknown
    assert c['left'] == {'last_seen': '2026-01-01'}


def test_two_notices_of_one_package_in_a_row_are_one_time(tmp_path):
    # The notification date changes: the old notice ends and a new one starts in the next capture. The package was listed in every capture.
    c, es, _ = cards_of(tmp_path, [('2026-01-01', [row()]), ('2026-01-05', [row(notified='2026-01-04')]), ('2026-01-09', [row(notified='2026-01-04')])])
    assert len(es) == 2 and c['notices'] == 2 and c['times'] == 1 and c['episodes'][0]['captures'] == 3


def renumbered(es, new='111111', old=('222222', '333333')):
    """The events as build.register names them when `new` is the checked current number of the package that was listed under `old` before."""
    return [dict(e, package_vnr=new, package_aliases=list(old)) if e['NordicArticleNumber'] in (new, *old) else e for e in es]


OLD_THEN_NEW = [('2026-01-01', [row('222222', '2026-02-01')]), ('2026-01-05', [row('222222', '2026-03-01')]), ('2026-01-09', [row('444444')]), ('2026-01-13', [row('111111', '2026-05-01'), row('444444')])]


def test_a_package_listed_under_an_older_number_has_one_history(tmp_path):
    es, history = events(parsed(tmp_path, OLD_THEN_NEW))
    found, withheld, packages = H.cards(renumbered(es), history, end_date_changes)
    assert withheld == {} and set(found) == set(packages) == {'111111', '444444'}
    c = found['111111']
    assert (c['notices'], c['times'], c['first_seen'], c['first_capture'], c['left']) == (2, 2, '2026-01-01', 'archive', None)
    assert c['end'] == {'changes': 1, 'later': 1, 'earlier': 0, 'max_later': 28, 'by_notice': [changed('earlier', 1, 0)], 'over_gap': [], 'estimate': '2026-05-01', 'current': True}
    # Without the checked number they are two packages.
    assert set(H.cards(es, history, end_date_changes)[0]) == {'111111', '222222', '444444'}


def test_the_older_number_that_left_does_not_say_that_the_package_left(tmp_path):
    # Both numbers are listed at first, and then only the current one: also under the older number the package is on the list.
    es, history = events(parsed(tmp_path, [('2026-01-01', [row('111111'), row('222222')]), ('2026-01-05', [row('111111')])]))
    c = H.cards(renumbered(es), history, end_date_changes)[0]['111111']
    assert c['left'] is None and c['times'] == 1 and c['episodes'][0]['captures'] == 2


def test_coverage_comes_from_the_captures(tmp_path):
    days = ['2024-11-18', '2026-09-15', '2026-09-23', '2026-10-06']
    assert H.coverage(days) == {'captures': 3, 'first': '2026-09-15', 'last': '2026-10-06', 'earlier': {'captures': 1, 'first': '2024-11-18', 'last': '2024-11-18'}}
    assert H.coverage(days[1:]) == {'captures': 3, 'first': '2026-09-15', 'last': '2026-10-06', 'earlier': None}
    assert H.coverage(['2024-11-18', '2024-11-20', '2026-09-15'])['earlier'] == {'captures': 2, 'first': '2024-11-18', 'last': '2024-11-20'}


# ---- the guard: compare with p/NN.json and history.json; a mismatch withholds the card, and the build goes on

def published_of(es, history, tmp_path, tamper=None):
    """The files the guard reads: p/NN.json (through the real shard writer) and history.json's end_changes."""
    from slices import package_shards
    site = tmp_path / 'site'
    (site / 'p').mkdir(parents=True)
    shards = package_shards(json.loads(json.dumps(es)), META)
    if tamper:
        tamper(shards)
    for name, shard in shards.items():
        (site / 'p' / f'{name}.json').write_text(json.dumps(shard), encoding='utf-8')
    (site / 'history.json').write_text(json.dumps({'end_changes': end_date_changes(es, history), 'history': history}), encoding='utf-8')
    return site


def fixture(tmp_path):
    caps = [('2026-01-01', [row('111111', '2026-02-01'), row('222222')]), ('2026-01-05', [row('111111', '2026-03-01'), row('222222')]), ('2026-01-09', [row('222222')]),
            ('2026-01-13', [row('111111', '2026-03-01'), row('222222')])]
    es, history = events(parsed(tmp_path, caps))
    return es, history


def test_a_clean_build_publishes_every_card_with_the_shape_the_page_reads(tmp_path):
    es, history = fixture(tmp_path)
    site = published_of(es, history, tmp_path)
    result = H.publish_cards(site, es, history, META, end_date_changes)
    assert result == {'cards': 2, 'withheld': 0}
    shard = json.loads((site / 'h' / '11.json').read_text(encoding='utf-8'))
    assert sorted(shard) == ['archive_start', 'built', 'coverage', 'max_gap_days', 'packages', 'snapshot_date', 'v'] and shard['built'] == META['generated_at']
    assert shard['packages']['111111']['times'] == 2 and shard['packages']['111111']['end']['later'] == 1
    assert sorted(p.name for p in (site / 'h').glob('*.json')) == [f'{n:02d}.json' for n in range(100)]


def test_the_card_stands_under_every_number_of_the_package(tmp_path):
    es, history = events(parsed(tmp_path, OLD_THEN_NEW))
    es = renumbered(es)
    site = published_of(es, history, tmp_path)
    assert H.publish_cards(site, es, history, META, end_date_changes) == {'cards': 4, 'withheld': 0}
    card = lambda n: json.loads((site / 'h' / f'{n[-2:]}.json').read_text(encoding='utf-8'))['packages'][n]
    # 333333 is an older number without a notice of its own: the page opens the package from it too.
    assert card('111111') == card('222222') == card('333333') and card('111111')['notices'] == 2 and card('444444')['notices'] == 1


def test_a_withheld_card_is_withheld_under_every_number(tmp_path):
    es, history = events(parsed(tmp_path, OLD_THEN_NEW))
    es = renumbered(es)
    site = published_of(es, history, tmp_path, lambda shards: [e.update(EndingDate='2030-01-01') for e in shards['11']['events']])
    assert H.publish_cards(site, es, history, META, end_date_changes) == {'cards': 1, 'withheld': 1}
    for n in ('111111', '222222', '333333'):
        assert json.loads((site / 'h' / f'{n[-2:]}.json').read_text(encoding='utf-8'))['packages'][n] == {'withheld': 'estimate'}


def test_a_card_that_differs_from_p_json_is_withheld_alone(tmp_path):
    es, history = fixture(tmp_path)
    def move_first_seen(shards):
        for e in shards['11']['events']:
            e['first_seen'] = '2025-12-31'
    site = published_of(es, history, tmp_path, move_first_seen)
    result = H.publish_cards(site, es, history, META, end_date_changes)
    assert result == {'cards': 1, 'withheld': 1}
    assert json.loads((site / 'h' / '11.json').read_text(encoding='utf-8'))['packages']['111111'] ['withheld'].split(',')[0] == 'dates'
    assert 'times' in json.loads((site / 'h' / '22.json').read_text(encoding='utf-8'))['packages']['222222']


def current_events(shards):
    return [e for e in shards['11']['events'] if not e['removed_on']]


@pytest.mark.parametrize('tamper,reason', [
    (lambda s: [e.update(removed_on='2026-01-14') for e in current_events(s)], 'left'),
    (lambda s: [e.update(last_seen='2026-01-12') for e in current_events(s)], 'dates'),
    (lambda s: [e.update(EndingDate='2030-01-01') for e in current_events(s)], 'estimate'),
    (lambda s: [e.update(end_changes=e['end_changes'][:1]) for e in s['11']['events']], 'end_changes'),
])
def test_every_difference_from_p_json_withholds_that_card(tmp_path, tamper, reason):
    es, history = fixture(tmp_path)
    site = published_of(es, history, tmp_path, tamper)
    H.publish_cards(site, es, history, META, end_date_changes)
    got = json.loads((site / 'h' / '11.json').read_text(encoding='utf-8'))['packages']['111111']
    assert reason in got['withheld'].split(',')
    assert 'times' in json.loads((site / 'h' / '22.json').read_text(encoding='utf-8'))['packages']['222222']


def test_a_notice_missing_from_p_json_publishes_no_card_at_all(tmp_path):
    es, history = fixture(tmp_path)
    site = published_of(es, history, tmp_path, lambda s: s['11']['events'].pop())
    H.publish_cards(site, es, history, META, end_date_changes)
    assert not list((site / 'h').glob('*.json'))


def test_a_total_that_differs_from_history_json_publishes_nothing_and_warns_in_ascii(tmp_path, capsys):
    es, history = fixture(tmp_path)
    site = published_of(es, history, tmp_path)
    (site / 'history.json').write_text(json.dumps({'end_changes': dict(end_date_changes(es, history), changed=5), 'history': history}), encoding='utf-8')
    (site / 'h').mkdir()
    (site / 'h' / '11.json').write_text('{"old": true}', encoding='utf-8')       # an old file must not survive
    assert H.publish_cards(site, es, history, META, end_date_changes) == {'cards': 0, 'withheld': '*'}
    assert not list((site / 'h').glob('*'))
    out = capsys.readouterr().out
    assert out.startswith('::warning::History cards not built') and out.isascii()


def test_a_failure_in_one_card_withholds_that_card_and_the_build_goes_on(tmp_path, monkeypatch, capsys):
    es, history = fixture(tmp_path)
    site = published_of(es, history, tmp_path)
    real = H.card
    def broken(events, *args):
        if events[0]['NordicArticleNumber'] == '111111':
            raise RuntimeError('bad ä')
        return real(events, *args)
    monkeypatch.setattr(H, 'card', broken)
    found, withheld, _ = H.cards(es, history, end_date_changes)
    assert set(found) == {'222222'} and withheld == {'111111': 'error'}
    assert capsys.readouterr().out.isascii()
    # the build's total no longer holds when a card is missing: no card is published, and nothing raises
    assert H.publish_cards(site, es, history, META, end_date_changes)['cards'] == 0


def test_shards_of_another_build_than_p_json_are_not_published(tmp_path, capsys):
    es, history = fixture(tmp_path)
    site = published_of(es, history, tmp_path)
    assert H.publish_cards(site, es, history, dict(META, generated_at='2026-03-02T04:00:00+00:00'), end_date_changes) == {'cards': 0, 'withheld': '*'}
    assert not list((site / 'h').glob('*.json')) and 'different builds' in capsys.readouterr().out


def test_cleanup_tries_every_file_and_reports_once_in_ascii(tmp_path, monkeypatch):
    folder = tmp_path / 'h'
    folder.mkdir()
    for n in range(5):
        (folder / f'{n:02d}.json').write_text('old', encoding='utf-8')
    real = Path.unlink
    def flaky(self, *args, **kwargs):
        if self.name == '01.json':
            raise PermissionError('kiinni ä')
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, 'unlink', flaky)
    errors = H.clear_folder(folder)
    assert sorted(p.name for p in folder.glob('*')) == ['01.json'] and len(errors) == 1 and ''.join(errors).isascii()


def test_build_removes_old_shards_before_the_module_is_imported_and_still_completes(tmp_path, monkeypatch, capsys):
    import builtins
    import build
    (tmp_path / 'site' / 'h').mkdir(parents=True)
    for n in range(100):
        (tmp_path / 'site' / 'h' / f'{n:02d}.json').write_text('{"old": true}', encoding='utf-8')
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.setattr(build, 'load_snapshots', lambda: ([('2026-11-01', [row('012345')])], set()))
    monkeypatch.setattr(build, 'read_rss_counts', lambda: [])
    monkeypatch.setattr(build, 'register', lambda *args: {'012345': {'name': 'Example', 'current_vnr': '012345', 'atc': 'N02'}})
    monkeypatch.setenv('LAST_CHECKED', '2026-11-02')
    real_import = builtins.__import__
    def refuse(name, *args, **kwargs):
        if name == 'history_cards':
            raise OSError('ei löydy ٣')
        return real_import(name, *args, **kwargs)
    monkeypatch.setattr(builtins, '__import__', refuse)
    build.build()                                      # does not raise
    assert (tmp_path / 'site/current.json').exists() and (tmp_path / 'site/removed.json').exists()
    assert list((tmp_path / 'site' / 'h').glob('*')) == []
    out = capsys.readouterr().out
    assert '::warning::History cards not built: OSError' in out and out.isascii()


def test_build_calls_the_module_only_in_a_try_block_and_only_adds_lines():
    text = (ROOT / 'scripts/build.py').read_text(encoding='utf-8')
    i = text.index('from history_cards import publish_cards')
    assert 'try:' in text[i - 80:i] and text.index("/ 'site/h').glob") < i and 'except Exception' in text[i:i + 200] and 'publish_cards(ROOT / \'site\', es, history, meta, end_date_changes)' in text[i:i + 200]


# ---- the real archive: every package has a card, and it equals a plain re-count from the raw rows (the rules of the phase 0 data check)

def reference(snaps, limit=14):
    """Per VNR from the raw rows only: (episodes separated by a capture without the VNR, end date changes between consecutive captures at most `limit` days apart,
    later, earlier, largest later move, first capture, last capture). One notice per VNR and capture, as the phase 0 check found."""
    ds = [d for d, _ in snaps]
    at = [{r['NordicArticleNumber']: r for r in rows} for _, rows in snaps]
    out = {}
    for v in {v for r in at for v in r}:
        flags = [v in r for r in at]
        episodes = sum(f and (i == 0 or not flags[i - 1]) for i, f in enumerate(flags))
        listed = [i for i, f in enumerate(flags) if f]
        out[v] = {'times': episodes, 'first': ds[listed[0]], 'last': ds[listed[-1]], 'deltas': [], 'over': [], 'latest': []}
    days_between = lambda i: (date.fromisoformat(ds[i]) - date.fromisoformat(ds[i - 1])).days
    notice = lambda j, v: (at[j][v]['DateOfTheNotification'], at[j][v]['Company']) if v in at[j] else None
    # The notice of the last listing: every capture up to it has the same notice, and no long gap with another start date lies between.
    is_last = lambda i, v: all(notice(j, v) == notice(i, v) and (j == i or days_between(j) <= limit or at[j - 1][v]['UnavailableFrom'] == at[j][v]['UnavailableFrom']) for j in range(i, ds.index(out[v]['last']) + 1))
    for i in range(1, len(ds)):
        step = days_between(i)
        for v, r in at[i].items():
            p = at[i - 1].get(v)
            if not p or (p['DateOfTheNotification'], p['Company']) != (r['DateOfTheNotification'], r['Company']) or p['EndingDate'] == r['EndingDate']:
                continue
            if step > limit and p['UnavailableFrom'] == r['UnavailableFrom']:
                out[v]['over'].append((ds[i - 1], ds[i], p['EndingDate'], r['EndingDate'], 'latest' if is_last(i, v) else 'earlier'))
            if step <= limit:
                out[v]['deltas'].append((date.fromisoformat(r['EndingDate']) - date.fromisoformat(p['EndingDate'])).days)
                out[v]['latest'] += out[v]['deltas'][-1:] if is_last(i, v) else []
    return out


def compare(snaps):
    es, history = events(snaps)
    found, withheld, by_vnr = H.cards(es, history, end_date_changes)
    ref = reference(snaps)
    assert withheld == {} and set(found) == set(ref) == set(by_vnr)
    for v, c in found.items():
        r, d = ref[v], ref[v]['deltas']
        assert (c['times'], c['first_seen'], c['episodes'][-1]['last_seen']) == (r['times'], r['first'], r['last']), v
        assert (c['end']['changes'], c['end']['later'], c['end']['earlier'], c['end']['max_later']) == (len(d), sum(x > 0 for x in d), sum(x < 0 for x in d), max([x for x in d if x > 0], default=0)), v
        assert [(m['from'], m['to'], m['old'], m['new'], m['notice']) for m in c['end']['over_gap']] == r['over'], v
        own = [changed('latest', sum(x > 0 for x in r['latest']), sum(x < 0 for x in r['latest']))] if r['latest'] else []
        assert c['end']['by_notice'][:len(own)] == own and all(n['notice'] == 'earlier' for n in c['end']['by_notice'][len(own):]), v
        assert [sum(n[k] for n in c['end']['by_notice']) for k in ('changes', 'later', 'earlier')] == [c['end'][k] for k in ('changes', 'later', 'earlier')], v
    assert sum(notices for notices in (H.notices_changed(by_vnr[v], history, end_date_changes) for v in found)) == end_date_changes(es, history)['changed']
    return found, ref


def test_every_package_of_the_real_archive_equals_the_plain_recount():
    snaps, _ = build.load_snapshots()
    found, ref = compare(snaps)
    assert len(found) > 1500 and sum(c['times'] for c in found.values()) >= len(found)
    assert all(c['gaps'] == [] or c['times'] >= 1 for c in found.values())
    # A package with a gap is listed on both sides of it in the next captures: never a repeat by itself.
    gapped = [c for c in found.values() if c['gaps']]
    assert gapped and all(len(c['gaps']) >= 1 for c in gapped)


def test_the_archive_up_to_25_nov_2026_gives_the_phase_0_numbers():
    snaps = [s for s in build.load_snapshots()[0] if s[0] <= '2026-11-25']
    assert len(snaps) == 28
    found, _ = compare(snaps)
    repeats = [c for c in found.values() if c['times'] >= 2]
    first_only = [c for c in repeats if c['episodes'][0]['first_seen'] == c['episodes'][0]['last_seen'] == snaps[0][0]]
    assert (len(found), len(repeats), len(first_only), sum(c['times'] for c in found.values()), max(c['times'] for c in found.values())) == (1733, 76, 30, 1810, 3)
    # 735 before a start-date edit kept the period (scripts/periods.py); the 10 more are end date moves made in the same capture as such an edit.
    assert sum(c['end']['changes'] for c in found.values()) == 745
    assert found['437717']['times'] == 3


@pytest.mark.skipif(not (ROOT / 'site/p/00.json').exists() or not (ROOT / 'site/h/00.json').exists(), reason='needs a build (python scripts/build.py); the pages-build job runs it')
def test_the_published_cards_equal_p_json_and_history_json_for_every_package():
    cards, mine, notices = {}, {}, {}
    for n in range(100):
        shard = json.loads((ROOT / f'site/h/{n:02d}.json').read_text(encoding='utf-8'))
        assert shard['v'] == 1 and all(v[-2:] == f'{n:02d}' for v in shard['packages'])
        cards.update(shard['packages'])
        for e in json.loads((ROOT / f'site/p/{n:02d}.json').read_text(encoding='utf-8'))['events']:
            for v in {e['NordicArticleNumber'], e.get('package_vnr', e['NordicArticleNumber']), *e.get('package_aliases', [])}:
                mine.setdefault(v, []).append((e['first_seen'], e['last_seen']))
                notices.setdefault(v, []).append(e)
    assert set(cards) == set(mine) and len(cards) > 1500
    assert not [v for v, c in cards.items() if 'withheld' in c]
    for v, c in cards.items():
        assert (c['notices'], c['first_seen'], c['episodes'][-1]['last_seen']) == (len(mine[v]), min(f for f, _ in mine[v]), max(last for _, last in mine[v])), v
        # Whose end date moved over a gap: the only notice of the last capture is the latest one, and a notice that ended before the others of that capture began is an earlier one.
        last = [e for e in notices[v] if e['last_seen'] == c['episodes'][-1]['last_seen']]
        for m in c['end']['over_gap']:
            owner, = (e for e in notices[v] for a, b in zip(e['end_changes'], e['end_changes'][1:]) if (a['date'], b['seen'], b['date']) == (m['old'], m['to'], m['new']))
            assert m['notice'] == ('latest' if last == [owner] else 'earlier' if all(e['first_seen'] > owner['last_seen'] for e in last) else m['notice']), v
    history = json.loads((ROOT / 'site/history.json').read_text(encoding='utf-8'))
    current = json.loads((ROOT / 'site/current.json').read_text(encoding='utf-8'))['events']
    assert history['end_changes']['max_gap_days'] == json.loads((ROOT / 'site/h/00.json').read_text(encoding='utf-8'))['max_gap_days']
    days = [h['date'] for h in history['history']]
    before = {d: days[i - 1] for i, d in enumerate(days) if i}
    changed = sum(any(not gaps.is_gap(before[b['seen']], b['seen']) for b in e['end_changes'][1:]) for e in current)
    assert changed == history['end_changes']['changed']
    sizes = [(ROOT / f'site/h/{n:02d}.json').stat().st_size for n in range(100)]
    assert max(sizes) < 40_000


# ---- every value of a card is counted again from p/NN.json and history.json; a plausible but wrong number is withheld

def sources(tmp_path):
    """(card, events as published, capture list, history entries) of package 111111 of the fixture, the way the guard reads them."""
    es, history = fixture(tmp_path)
    found, _, _ = H.cards(es, history, end_date_changes)
    published = json.loads(json.dumps(es))
    return json.loads(json.dumps(found['111111'])), [e for e in published if e['NordicArticleNumber'] == '111111'], H.capture_days(history), json.loads(json.dumps(history))


def reasons(card, mine, days, history):
    return H.differences('111111', card, mine, days, history, end_date_changes)


def test_the_untouched_card_has_no_difference(tmp_path):
    card, mine, days, history = sources(tmp_path)
    assert card['left'] is None and 'longest' not in card
    assert reasons(card, mine, days, history) == []


@pytest.mark.parametrize('name,change,reason', [
    ('directional counts 3/0/100 for 1/1/28', lambda c: c['end'].update(changes=3, later=3, earlier=0, max_later=100), 'end_changes'),
    ('later and earlier do not add up', lambda c: c['end'].update(earlier=c['end']['earlier'] + 1), 'end_changes'),
    ('999 changes', lambda c: c['end'].update(changes=999, later=999), 'end_changes'),
    ('largest move beyond the estimates seen', lambda c: c['end'].update(max_later=400), 'end_changes'),
    ('negative move', lambda c: c['end'].update(max_later=-1), 'end_changes'),
    ('the change of another notice', lambda c: c['end']['by_notice'][0].update(notice='other'), 'end_changes'),
    ('a notice left out', lambda c: c['end']['by_notice'].clear(), 'end_changes'),
    ('last listing of an episode shifted by a day', lambda c: c['episodes'][-1].update(last_seen='2026-01-14'), 'dates'),
    ('captures of an episode', lambda c: c['episodes'][0].update(captures=99), 'episodes'),
    ('times reported', lambda c: c.update(times=5), 'episodes'),
    ('a gap that is not there', lambda c: c.update(gaps=[{'from': '2026-01-01', 'to': '2026-03-01', 'days': 59}]), 'episodes'),
    ('estimate', lambda c: c['end'].update(estimate='2030-01-01'), 'estimate'),
    ('current flag', lambda c: c['end'].update(current=False), 'estimate'),
    ('made-up left', lambda c: c.update(left={'last_seen': '2026-01-05'}), 'left'),
])
def test_a_mutated_card_value_is_withheld(tmp_path, name, change, reason):
    card, mine, days, history = sources(tmp_path)
    change(card)
    assert reason in reasons(card, mine, days, history), name


@pytest.mark.parametrize('name,change', [
    ('left out', lambda m: m.clear()),
    ('another old date', lambda m: m[0].update(old='2026-02-02')),
    ('another capture', lambda m: m[0].update({'from': '2026-01-02'})),
    ('of another notice', lambda m: m[0].update(notice='earlier')),
    ('twice', lambda m: m.append(m[0])),
])
def test_a_card_that_does_not_tell_every_move_over_a_gap_is_withheld(tmp_path, name, change):
    es, history = events(parsed(tmp_path, [('2026-01-01', [row(ending='2026-02-01')]), ('2026-02-10', [row(ending='2026-03-01')])]))
    card = json.loads(json.dumps(H.cards(es, history, end_date_changes)[0]['111111']))
    assert reasons(card, es, H.capture_days(history), history) == []
    change(card['end']['over_gap'])
    assert reasons(card, es, H.capture_days(history), history) == ['over_gap'], name


def test_a_move_that_does_not_lie_over_a_gap_of_the_card_is_found_without_the_rule_that_made_the_card(tmp_path, monkeypatch):
    es, history = events(parsed(tmp_path, [('2026-01-01', [row(ending='2026-02-01')]), ('2026-02-10', [row(ending='2026-03-01')])]))
    monkeypatch.setattr(H, 'moves_over_gaps', lambda *a: [move('2026-01-02', '2026-02-10', '2026-02-01', '2026-03-01')])
    card = json.loads(json.dumps(H.cards(es, history, end_date_changes)[0]['111111']))
    assert reasons(card, es, H.capture_days(history), history) == ['over_gap']


def test_a_change_that_nobody_tells_is_found_without_the_rule_that_made_the_card(tmp_path, monkeypatch):
    es, history = events(parsed(tmp_path, [('2026-01-01', [row(ending='2026-02-01')]), ('2026-02-10', [row(ending='2026-03-01')])]))
    monkeypatch.setattr(H, 'moves_over_gaps', lambda *a: [])
    card = H.cards(es, history, end_date_changes)[0]['111111']
    assert reasons(card, es, H.capture_days(history), history) == ['over_gap']


def test_the_last_listing_of_a_package_that_left_is_checked_to_the_day(tmp_path):
    es, history = events(parsed(tmp_path, [('2026-01-01', [row()]), ('2026-01-05', [row()]), ('2026-01-09', [row('222222')])]))
    found, _, _ = H.cards(es, history, end_date_changes)
    card = json.loads(json.dumps(found['111111']))
    mine, days, hist = json.loads(json.dumps(es)), H.capture_days(history), json.loads(json.dumps(history))
    assert card['left'] == {'last_seen': '2026-01-05'} and H.differences('111111', card, [e for e in mine if e['NordicArticleNumber'] == '111111'], days, hist, end_date_changes) == []
    for shifted in ('2026-01-04', '2026-01-06', '2026-01-01'):
        wrong = json.loads(json.dumps(card))
        wrong['left'] = {'last_seen': shifted}
        assert 'left' in H.differences('111111', wrong, [e for e in mine if e['NordicArticleNumber'] == '111111'], days, hist, end_date_changes)
    wrong = json.loads(json.dumps(card))
    wrong['left'] = None
    assert 'left' in H.differences('111111', wrong, [e for e in mine if e['NordicArticleNumber'] == '111111'], days, hist, end_date_changes)


def test_a_capture_list_that_differs_from_history_json_publishes_nothing(tmp_path):
    es, history = fixture(tmp_path)
    cases = {'one_capture_fewer': lambda h: h.pop(1), 'latest_capture_a_day_later': lambda h: h[-1].update(date='2026-01-14'),
             'an_extra_capture': lambda h: h.append(dict(h[-1], date='2026-01-17'))}
    for name, change in cases.items():
        site = published_of(es, history, tmp_path / name)
        edited = json.loads(json.dumps(history))
        change(edited)
        (site / 'history.json').write_text(json.dumps({'end_changes': end_date_changes(es, history), 'history': edited}), encoding='utf-8')
        assert H.publish_cards(site, es, history, META, end_date_changes) == {'cards': 0, 'withheld': '*'}, name
        assert not list((site / 'h').glob('*.json')), name


def test_build_survives_a_folder_that_cannot_be_read_at_all(tmp_path, monkeypatch, capsys):
    import errno
    import build
    (tmp_path / 'site' / 'h').mkdir(parents=True)
    (tmp_path / 'site' / 'h' / '00.json').write_text('{"old": true}', encoding='utf-8')
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.setattr(build, 'load_snapshots', lambda: ([('2026-11-01', [row('012345')])], set()))
    monkeypatch.setattr(build, 'read_rss_counts', lambda: [])
    monkeypatch.setattr(build, 'register', lambda *args: {'012345': {'name': 'Example', 'current_vnr': '012345', 'atc': 'N02'}})
    monkeypatch.setenv('LAST_CHECKED', '2026-11-02')
    real_stat = Path.stat
    def denied(self, *args, **kwargs):
        if self.parts[-2:] == ('site', 'h'):
            raise PermissionError(errno.EACCES, 'zugriff verweigert ä')
        return real_stat(self, *args, **kwargs)
    monkeypatch.setattr(Path, 'stat', denied)
    build.build()                                        # completes through the summary
    monkeypatch.setattr(Path, 'stat', real_stat)
    assert (tmp_path / 'site/summary.json').exists() and (tmp_path / 'site/week.json').exists()
    out = capsys.readouterr().out
    assert '::warning::History cards' in out and out.isascii()
    # Whatever stayed in the folder is an old shard: it carries another build time, so the page refuses it (node tests); no new card was written.
    assert [p.name for p in (tmp_path / 'site' / 'h').glob('*')] == ['00.json']


def test_clear_folder_never_raises_when_the_folder_cannot_be_listed(tmp_path, monkeypatch):
    import errno
    real_stat = Path.stat
    def denied(self, *args, **kwargs):
        if self.name == 'h':
            raise PermissionError(errno.EACCES, 'no ä')
        return real_stat(self, *args, **kwargs)
    (tmp_path / 'h').mkdir()
    monkeypatch.setattr(Path, 'stat', denied)
    errors = H.clear_folder(tmp_path / 'h')
    assert len(errors) == 1 and errors[0].isascii() and 'PermissionError' in errors[0]
