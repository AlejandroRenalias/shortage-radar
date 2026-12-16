"""Shortage periods (scripts/periods.py): the one definition of which notices of two captures are the same period."""
import csv
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import history_cards as H
from build import HEADER, end_date_changes, events, load_snapshots
from changes import feeds, week_summary
from periods import continued, first_key, notice_key

ATOM = '{http://www.w3.org/2005/Atom}'
VNR = '111111'


def row(start='2026-11-01', end='2026-12-01', notified='2026-10-01', company='Company', valid='K', vnr=VNR):
    return dict(zip(HEADER, [vnr, valid, start, end, notified, '2026-11-01', company]))


def other():
    return row(vnr='999999')


def run(*captures):
    """The events of VNR 111111 and the history, for captures given as (day, row, row, ...)."""
    found, history = events([(day, [*rows, other()]) for day, *rows in captures])
    return [e for e in found if e['NordicArticleNumber'] == VNR], history


def test_a_start_date_only_edit_is_the_same_period():
    es, history = run(('2026-11-01', row()), ('2026-11-02', row(start='2026-11-05', valid='E')), ('2026-11-03', row(start='2026-10-28')))
    (e,) = es
    assert (e['first_seen'], e['last_seen'], e['removed_on'], e['UnavailableFrom']) == ('2026-11-01', '2026-11-03', None, '2026-10-28')
    assert e['start_changes'] == [{'seen': '2026-11-01', 'date': '2026-11-01'}, {'seen': '2026-11-02', 'date': '2026-11-05'}, {'seen': '2026-11-03', 'date': '2026-10-28'}]
    assert e['spans'] == [{'first_seen': '2026-11-01', 'last_seen': '2026-11-03'}]
    assert first_key(e) == (VNR, '2026-11-01', '2026-10-01', 'Company') and notice_key(e)[1] == '2026-10-28'
    assert end_date_changes(es, history)['changed'] == 0


@pytest.mark.parametrize('change', [{'notified': '2026-11-02'}, {'company': 'Other Oy'}, {'notified': '2026-11-02', 'start': '2026-11-05'},
                                    {'company': 'Other Oy', 'start': '2026-11-05'}])
def test_a_new_notification_date_or_company_is_a_new_period(change):
    es, _ = run(('2026-11-01', row()), ('2026-11-02', row(**change)))
    assert len(es) == 2 and es[0]['removed_on'] == '2026-11-02' and es[0]['vnr_listed_at_removal'] and es[1]['first_seen'] == '2026-11-02'


def test_a_real_gap_is_a_new_period_and_exactly_the_limit_is_not():
    edited = row(start='2026-11-05')
    assert len(run(('2026-11-01', row()), ('2026-11-15', edited))[0]) == 1      # 14 days
    es, _ = run(('2026-11-01', row()), ('2026-11-16', edited))                  # 15 days
    assert len(es) == 2 and es[0]['removed_on'] == '2026-11-16' and es[0]['removed_after_gap']
    # A capture without the notice ends the period, so an edited or an unchanged notice that comes back is a new one.
    for back in (edited, row()):
        assert len(run(('2026-11-01', row()), ('2026-11-02',), ('2026-11-03', back))[0]) == 2
    # Unchanged on both sides of a long gap: one period with an unobserved stretch, as before.
    (e,), _ = run(('2026-11-01', row()), ('2026-11-16', row()))
    assert e['gaps'] == [{'from': '2026-11-01', 'to': '2026-11-16', 'days': 15}]


def test_an_end_date_move_inside_one_period_is_counted_once_also_with_a_start_date_edit():
    # The end date moves before the start edit, and again in the same capture as the edit.
    es, history = run(('2026-11-01', row()), ('2026-11-02', row(end='2026-12-10')), ('2026-11-03', row(start='2026-11-02', end='2026-12-10')),
                      ('2026-11-04', row(start='2026-11-03', end='2026-12-20')))
    (e,) = es
    assert [c['date'] for c in e['end_changes']] == ['2026-12-01', '2026-12-10', '2026-12-20']
    assert end_date_changes(es, history)['changed'] == 1                        # one notice, however often it moved
    card = H.card(es, H.capture_days(history), history, end_date_changes, history[0]['date'])
    assert card['notices'] == 1 and card['times'] == 1 and (card['end']['changes'], card['end']['later'], card['end']['max_later']) == (2, 2, 10)
    # Only the edit capture moves the end date: before this rule that move was lost.
    es, history = run(('2026-11-01', row()), ('2026-11-02', row(start='2026-11-02', end='2026-12-10')))
    assert end_date_changes(es, history)['changed'] == 1


def test_two_notices_of_one_vnr_at_the_same_time():
    a, b = row(start='2026-11-01'), row(start='2026-11-20', notified='2026-10-05')
    # Different notification dates: each keeps its own period through a start edit of one of them.
    es, _ = run(('2026-11-01', a, b), ('2026-11-02', a, row(start='2026-11-22', notified='2026-10-05')))
    assert [(e['UnavailableFrom'], e['removed_on']) for e in es] == [('2026-11-01', None), ('2026-11-22', None)]
    # Same notification date and company, one edited: the unchanged one matches itself, so the other is linked.
    twin = row(start='2026-11-20')
    es, _ = run(('2026-11-01', a, twin), ('2026-11-02', a, row(start='2026-11-22')))
    assert [(e['UnavailableFrom'], len(e['start_changes'])) for e in es] == [('2026-11-01', 1), ('2026-11-22', 2)]
    # Both edited at once, or one notice becomes two: which is which is not known, so nothing is linked.
    es, _ = run(('2026-11-01', a, twin), ('2026-11-02', row(start='2026-11-02'), row(start='2026-11-22')))
    assert len(es) == 4
    es, _ = run(('2026-11-01', a), ('2026-11-02', row(start='2026-11-02'), row(start='2026-11-22')))
    assert len(es) == 3


def test_an_edit_onto_the_start_date_of_a_notice_that_left():
    a, b = row(start='2026-11-01'), row(start='2026-11-20', notified='2026-10-05')
    es, _ = run(('2026-11-01', a, b), ('2026-11-02', row(start='2026-11-20')))
    assert len(es) == 2 and es[0]['removed_on'] is None and es[0]['UnavailableFrom'] == '2026-11-20' and es[1]['removed_on'] == '2026-11-02'


def test_continued_links_nothing_without_a_capture_before():
    key = notice_key(row())
    assert continued(set(), {key}, None, '2026-11-01') == {}


def test_feed_entry_ids_do_not_change_when_the_start_date_is_edited():
    def entries(captures):
        es, history = events(captures)
        return [e.findtext(ATOM + 'id') for e in ET.fromstring(feeds(es, captures, history)['feed.xml'].encode('utf-8')).findall(ATOM + 'entry')]
    before = [('2026-11-01', [other()]), ('2026-11-02', [row(), other()])]
    after = before + [('2026-11-03', [row(start='2026-11-05'), other()])]
    assert entries(before) == entries(after) and len(entries(after)) == 1


def test_real_captures_have_no_replacement_that_differs_only_in_the_start_date():
    """Over every saved capture: no period ends while the next one of the package starts in a close capture with only another start date."""
    snapshots, _ = load_snapshots()
    es, history = events(snapshots)
    started = {}
    for e in es:
        started.setdefault((e['NordicArticleNumber'], e['first_seen'], first_key(e)[2], first_key(e)[3]), []).append(e)
    ended = {}
    for e in es:
        if e['removed_on'] and not e['removed_after_gap']:
            ended.setdefault((e['NordicArticleNumber'], e['removed_on'], e['DateOfTheNotification'], e['Company']), []).append(e)
    assert [k for k in ended if len(ended[k]) == 1 and len(started.get(k, [])) == 1] == []
    # Every period counted on a capture is one that lists the package, so the packages per capture are as the files say.
    for (day, rows), h in zip(snapshots, history):
        assert h['count'] == len({r['NordicArticleNumber'] for r in rows}) == len({e['NordicArticleNumber'] for e in es if e['first_seen'] <= day <= e['last_seen']})


def test_a_start_date_that_returns_stays_in_the_same_event():
    """VNR 524198: the start of 30 November was not listed for some captures and returned on 1 December."""
    found, _ = run(('2026-11-17', row('2026-11-30')), ('2026-11-21', row('2026-12-03')),
                   ('2026-11-25', row('2026-12-02')), ('2026-12-01', row('2026-11-30')))
    assert len(found) == 1 and [c['date'] for c in found[0]['start_changes']] == ['2026-11-30', '2026-12-03', '2026-12-02', '2026-11-30']


def test_the_texts_about_matching_state_the_limit_and_the_one_to_one_rule():
    root = Path(__file__).resolve().parents[1]
    for name in ('scripts/data_page.py', 'scripts/critical_copy.py', 'scripts/critical_copy_methods.py', 'site/i18n.js'):
        text = (root / name).read_text(encoding='utf-8')
        assert 'exactly one arrived' in text and 'täsmälleen yksi tuli' in text, name
        for blurred in ('comes back after a capture without it', 'samoin ilmoitus, joka palaa', 'leaves the list and returns counts'):
            assert blurred not in text, (name, blurred)
