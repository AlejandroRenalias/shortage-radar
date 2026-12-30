"""What happened to the dates at the end of a month (scripts/month_end.py)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build import events
from month_end import STATES, followed_month, month_end


def notice(vnr, end='2026-12-31', notified='2026-10-20', start='2026-11-01', company='Firma'):
    return {'NordicArticleNumber': vnr, 'Valid': 'K', 'UnavailableFrom': start, 'EndingDate': end, 'DateOfTheNotification': notified, 'Updated': notified, 'Company': company}


def made(*captures):
    out = month_end(events(list(captures))[0], list(captures))
    return out and {name: [e['NordicArticleNumber'] for e in out[name]] for name in STATES if out[name]}


def test_the_month_changes_in_its_middle():
    assert followed_month('2026-12-22') == followed_month('2027-01-14') == followed_month('2026-12-15') == ('2026-12-01', '2026-12-31')
    assert followed_month('2026-12-14') == ('2026-11-01', '2026-11-30') and followed_month('2027-03-01') == ('2027-02-01', '2027-02-28') and followed_month('2028-02-20')[1] == '2028-02-29'


def test_each_package_has_one_answer():
    first = [notice(f'00000{i}') for i in range(1, 7)] + [notice('000009', end='2027-01-31')]
    now = [notice('000001'), notice('000002', end='2027-02-01'), notice('000003', end='2026-12-25'), notice('000004', notified='2026-12-10', end='2027-05-01'), notice('000006', start='2026-11-05'), notice('000009')]
    captures = [('2026-11-30', first), ('2026-12-01', first), ('2026-12-08', first), ('2026-12-16', now)]
    assert made(*captures) == {'same': ['000001', '000006'], 'later': ['000002'], 'earlier': ['000003'], 'renewed': ['000004'], 'left': ['000005']}
    out = month_end(events(captures)[0], captures)
    assert (out['end'], out['from']) == ('2026-12-31', '2026-12-01') and out['renewed'][0]['EndingDate'] == '2027-05-01' and out['left'][0]['removed_on'] == '2026-12-16'


def test_the_date_is_that_of_the_first_capture_of_the_month():
    assert made(('2026-11-30', [notice('000001')]), ('2026-12-02', [notice('000001', end='2027-01-15')]), ('2026-12-16', [notice('000001')])) is None
    assert made(('2026-12-02', [notice('000001')]), ('2026-12-09', [notice('000001', end='2027-01-15')]), ('2026-12-16', [notice('000001')])) == {'same': ['000001']}


def test_a_package_that_came_back_with_the_same_notice_has_another_period():
    assert made(('2026-12-01', [notice('000001'), notice('000002')]), ('2026-12-08', [notice('000002')]), ('2026-12-16', [notice('000001'), notice('000002')])) == {'same': ['000002'], 'renewed': ['000001']}


def test_a_package_that_got_a_new_number_is_on_the_list():
    captures = [('2026-12-02', [notice('000001'), notice('000002'), notice('000003')]), ('2026-12-16', [notice('000009', notified='2026-12-10', end='2027-06-30')])]
    es = [dict(e, package_vnr='000009', package_aliases=['000001', '000002']) if e['NordicArticleNumber'] != '000003' else e for e in events(captures)[0]]
    out = month_end(es, captures)
    assert [(e['NordicArticleNumber'], e['EndingDate']) for e in out['renewed']] == [('000009', '2027-06-30')] and [e['NordicArticleNumber'] for e in out['left']] == ['000003']


def test_the_order_of_the_rows_changes_nothing():
    first, now = [notice('000001'), notice('000002')], [notice('000008', notified='2026-12-10'), notice('000009', notified='2026-12-10')]
    def renewed(rows):
        captures = [('2026-12-02', rows), ('2026-12-16', now)]
        new = {'000001': '000009', '000002': '000008'}
        es = [dict(e, package_vnr=new.get(e['NordicArticleNumber'], e['NordicArticleNumber'])) for e in events(captures)[0]]
        return [e['NordicArticleNumber'] for e in month_end(es, captures)['renewed']]
    assert renewed(first) == renewed(first[::-1]) == ['000008', '000009']


def test_a_package_on_the_list_under_two_numbers_is_followed_once():
    old, new, both = notice('000001'), notice('000009'), [notice('000001'), notice('000009')]
    def followed(before, *after):
        captures = [('2026-12-02', before), ('2026-12-16', [*after, notice('000005', end='2027-05-01')])]
        es = [dict(e, package_vnr='000009', package_aliases=['000001']) if e['NordicArticleNumber'] != '000005' else e for e in events(captures)[0]]
        out = month_end(es, captures)
        return {name: [e['NordicArticleNumber'] for e in out[name]] for name in STATES if out[name]}
    assert followed(both, new) == {'same': ['000009']} and followed(both, old) == {'same': ['000001']}
    assert len(followed(both, old, new)['same']) == 1 and len(followed(both)['left']) == 1
    # The one that went was notified later, and still the package is followed by the one that stayed.
    assert followed([notice('000001', notified='2026-11-20'), new], new) == {'same': ['000009']}
    # The other number had another end: the notice that ended is followed, as with two notices of one number.
    late = dict(notice('000009', end='2027-03-01', notified='2026-10-01'), Valid='E')
    assert followed([old, late], late) == {'renewed': ['000009']}


def test_a_package_with_two_notices_is_followed_by_the_one_that_stands_for_it():
    two = [notice('000001', end='2027-03-01', notified='2026-11-20'), notice('000001')]
    assert made(('2026-12-03', two), ('2026-12-16', two)) is None
    assert made(('2026-12-03', two[::-1] + [notice('000002')]), ('2026-12-16', two)) == {'left': ['000002']}


def test_nothing_is_told_across_a_long_gap_or_from_one_capture():
    assert made(('2026-12-02', [notice('000001')]), ('2026-12-16', [notice('000001')])) == {'same': ['000001']}
    assert made(('2026-12-02', [notice('000001')]), ('2026-12-17', [notice('000001')])) is None
    assert made(('2026-12-20', [notice('000001')])) is None
