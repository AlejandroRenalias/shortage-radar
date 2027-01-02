"""Packages that leave the market: scripts/leaving.py and the two date rules in scripts/triage.py."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from leaving import AHEAD, BACK, exit_state, leaving
from triage import exit_date, leaves_on, market_state

DAY = '2026-12-22'


def record(exit_='', entry='2020-01-01', market=None):
    return {'market': market or ('0' if exit_ and exit_ <= DAY or entry > DAY else '1'), 'entry': entry, 'exit': exit_}


def pack(*records, name='Tuote', atc='A01AA01', substances=('Testine hydrochloride',), old=(), **more):
    records = list(records or [record()])
    product = dict({'name': name, 'strength': '5 mg', 'form': 'tabletti', 'atc': atc, 'atc_name': 'testiini', 'substances': list(substances), 'label': {'en': '30 tablets', 'fi': '30 tablettia'}}, **more)
    return {'market': market_state(records, DAY), 'records': records, 'old': set(old), 'products': [product]}


def notice(vnr, end='2027-02-01', removed_on=None):
    return {'NordicArticleNumber': vnr, 'Valid': 'K', 'UnavailableFrom': '2026-11-01', 'EndingDate': end, 'DateOfTheNotification': '2026-10-20', 'Company': 'Firma', 'removed_on': removed_on}


def made(events=(), **packs):
    """leaving() of packages named v1, v2...: {'000001': ...}."""
    return leaving({f'{int(name[1:]):06}': p for name, p in packs.items()}, list(events), DAY)


def last(**packs):
    return [r['last'] for r in made(**packs)['ahead']]


# ---- The date
def test_the_date_of_leaving_is_given_only_when_all_records_agree_and_the_package_is_on_the_market():
    assert exit_date([record('2027-01-01'), record('2027-01-01')]) == '2027-01-01'
    assert exit_date([record('2027-01-01'), record()]) == exit_date([record()]) == exit_date([record(None)]) == ''
    assert leaves_on([record('2027-01-01')], DAY) == '2027-01-01'
    assert leaves_on([record('2027-01-01', market='0')], DAY) is None and leaves_on([record('2027-01-01'), record('2027-01-02')], DAY) is None
    # On the day itself the market flag decides. A day that has passed with the flag still on is a register that does not agree with itself.
    assert leaves_on([record(DAY, market='1')], DAY) == DAY and leaves_on([record(DAY, market='0')], DAY) is None and leaves_on([record('2020-01-01', market='1')], DAY) is None
    # A text that is no real day is no date.
    assert exit_date([record('2027-02-30')]) == exit_date([record('soon')]) == '' and leaves_on([record('2027-02-30')], DAY) is None


@pytest.mark.parametrize('exit_day', ['2020-01-01', DAY, '2027-01-01'])
@pytest.mark.parametrize('market', ['1', '0', None])
def test_the_market_state_and_the_words_for_leaving_never_disagree(exit_day, market):
    records = [dict(record(exit_day), market=market)]
    state, words = market_state(records, DAY), exit_state(pack(*records), DAY)[0]
    assert (state, words) == {'1': (None, None) if exit_day < DAY else ('yes', 'leaves'), '0': ('no', 'left' if exit_day <= DAY else None), None: (None, None)}[market]


def test_the_two_lists_are_the_next_two_weeks_and_the_last_one():
    assert (AHEAD, BACK) == (14, 7)
    out = made(v1=pack(record('2026-12-23')), v2=pack(record('2027-01-05')), v3=pack(record('2027-01-06')), v4=pack(record(DAY)), v5=pack(record('2026-12-16')), v6=pack(record('2026-12-15')), v7=pack())
    assert (out['day'], out['until'], out['since']) == (DAY, '2027-01-05', '2026-12-15')
    assert [(r['vnr'], r['exit']) for r in out['ahead']] == [('000001', '2026-12-23'), ('000002', '2027-01-05')] and [r['vnr'] for r in out['past']] == ['000005', '000004']


def test_a_row_has_the_code_of_the_page_of_its_substance():
    out = leaving({'000001': pack(record('2026-12-23')), '000002': pack(record('2026-12-24'), name='B')}, [], DAY, {'000001': 'A01AA01'})
    assert [r['atc'] for r in out['ahead']] == ['A01AA01', ''] and made(v1=pack(record('2026-12-23')))['ahead'][0]['atc'] == ''


def test_a_package_has_left_only_when_the_market_flag_says_so_too():
    out = made(v1=pack(record(DAY, market='1')), v2=pack(record('2026-12-20', market='1')), v3=pack(record('2026-12-20', market='0')))
    assert [r['vnr'] for r in out['ahead']] == ['000001'] and [r['vnr'] for r in out['past']] == ['000003']


def test_a_number_that_is_used_again_leaves_with_the_words_of_its_record_on_the_market():
    used = pack(record('2005-10-30', '2004-04-15'), record('2026-12-31'), name='Old')
    used['products'].append(dict(used['products'][0], name='Current', strength='10 mg'))
    [row] = made(v1=used)['ahead']
    assert (row['name'], row['strength'], row['exit']) == ('Current', '10 mg', '2026-12-31')


def test_a_package_with_unclear_records_or_without_a_number_is_in_no_list():
    assert made(v1=pack(record('2026-12-31'), record()), v2=pack(record('2026-12-31', market='0')))['ahead'] == []
    assert leaving({'#4': pack(record('2026-12-31'))}, [], DAY)['ahead'] == []


# ---- The last packages of a substance
def test_the_last_packages_are_those_without_another_that_stays():
    going = pack(record('2026-12-31'))
    assert last(v1=going) == [True] and last(v1=going, v2=pack(record('2027-01-04'))) == [True, True]
    assert last(v1=going, v2=pack()) == [False] and last(v1=going, v2=pack(record('2026-11-30'))) == [True]
    assert last(v1=going, v2=pack(record('2027-03-01'))) == [False]


def test_another_package_is_one_with_the_code_or_the_substance_also_in_a_combination():
    going = pack(record('2026-12-31'))
    assert last(v1=going, v2=pack(atc='B02', substances=('Testine',))) == [False]
    assert last(v1=going, v2=pack(atc='B02', substances=('Other', 'Testine maleate'))) == [False]
    assert last(v1=going, v2=pack(substances=('Other',))) == [False]
    assert last(v1=going, v2=pack(atc='B02', substances=('Other',))) == [True]


def test_what_the_data_does_not_tell_never_makes_a_package_the_last_one():
    going = pack(record('2026-12-31'))
    assert last(v1=going, v2=pack(record(market='0'), record(market='1'))) == [False]
    assert last(v1=going, v2=pack(record(entry='2027-06-01'))) == [False]          # comes to the market later
    assert last(v1=pack(record('2026-12-31'), atc='', substances=())) == [False]
    assert last(v1=going, v2=pack({'market': None, 'entry': None, 'exit': None})) == [False]


@pytest.mark.parametrize('stays', ['Testine ethanolate', 'testine', 'Testine, micronized', 'Testine B virus, whole virus, inactivated'])
def test_a_name_that_starts_with_the_other_one_is_the_same_substance(stays):
    for one, other in ((stays, 'Testine hydrochloride'), ('Testine hydrochloride', stays)):
        assert last(v1=pack(record('2026-12-31'), substances=(one,)), v2=pack(atc='B02', substances=(other,))) == [False]


def test_a_short_name_is_the_same_only_when_it_is_the_whole_name():
    assert last(v1=pack(record('2026-12-31'), substances=('Iron',)), v2=pack(atc='B02', substances=('Ironine',))) == [True]
    assert last(v1=pack(record('2026-12-31'), substances=('Iron',)), v2=pack(atc='B02', substances=('Iron',))) == [False]


# ---- Rows
def test_the_last_packages_come_first_then_the_dates():
    out = made(v1=pack(record('2026-12-23'), name='B'), v2=pack(record('2027-01-02'), name='A', atc='B02', substances=('Alone',)), v3=pack(), v4=pack(record('2026-12-23'), name='a'))
    assert [r['vnr'] for r in out['ahead']] == ['000002', '000004', '000001']


def test_packages_of_one_product_with_the_same_dates_share_a_row():
    out = made(v1=pack(record('2026-12-31')), v2=pack(record('2026-12-31')), v3=pack(record('2027-01-01')))
    assert [(r['vnr'], r['packs'], r['pack']) for r in out['ahead']] == [('000001', 2, None), ('000003', 1, {'en': '30 tablets', 'fi': '30 tablettia'})]
    assert out['ahead'][0]['substance'] == {'fi': 'testiini', 'en': 'Testine'}


def test_the_estimated_end_is_shown_only_when_it_is_not_before_the_date_of_leaving():
    events = [notice('000001'), notice('000009'), notice('000003', end='2026-12-30'), notice('000004', removed_on='2026-12-20')]
    out = made(events, v1=pack(record('2026-12-31')), v2=pack(record('2026-12-31'), old=['000009'], name='X'), v3=pack(record('2026-12-31'), name='Y'), v4=pack(record('2026-12-31'), name='Z'))
    assert {r['vnr']: (r['end'], r['page']) for r in out['ahead']} == {'000001': ('2027-02-01', True), '000002': ('2027-02-01', False), '000003': (None, True), '000004': (None, True)}


@pytest.mark.parametrize('one, other', [
    ('Isophane insulin human', 'Human insulin'),
    ('Pneumococcal polysaccharide serotype 1 conjugated to protein D carrier', 'Pneumococcal polysaccharide serotype 1 conjugated to CRM197'),
    ('Diphtheria formol toxoid', 'Corynebacterium diphtheriae toxoid'), ('Rota virus', 'Rotavirus type G1P(8), live'), ('Chlorhexidin di-D-gluconate', 'Chlorhexidine gluconate'),
    ('Calcium levofolinate', 'Disodium levofolinate'),
])
def test_the_same_words_in_another_order_and_long_descriptions_count_as_the_same_substance(one, other):
    leaves = pack(record('2026-12-31'), substances=(one,))
    assert last(v1=leaves, v2=pack(atc='B02', substances=(other,))) == [False] and last(v1=leaves, v2=pack(atc='B02', substances=('Insulin detemir',))) == [True]
