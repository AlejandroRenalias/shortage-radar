"""The data of the medicine page (scripts/substances.py), the English form names, and the links to the page."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build
import substances
from form_names import ENGLISH, FIMEA, english_form
from pages import PAGES, render_pages
from slices import package_shards
from substances import brand, build_pages, differences, follow_forms, follow_rows, publish_pages, search_codes, shard_name, tell_apart
from triage import market_state, medicine_name, none_left_since

DAY = '2026-12-22'
META = {'archive_start': '2026-12-20', 'snapshot_date': DAY, 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None}


def pack(exit_='', market=None, atc='N05AH04', substances=('Quetiapine fumarate',), human=True, old=(), **change):
    records = [{'market': market or ('0' if exit_ and exit_ <= DAY else '1'), 'entry': '2020-01-01', 'exit': exit_}]
    product = dict({'name': 'Ketipinor', 'strength': '25 mg', 'form': 'tabletti', 'atc': atc, 'atc_name': 'ketiapiini', 'substances': list(substances), 'human': human, 'group': '',
                    'label': {'en': '100 tablets', 'fi': '100 tablettia'}}, **change)
    return {'market': market_state(records, DAY), 'records': records, 'old': set(old), 'products': [product]}


def notice(vnr, state='K', **change):
    return dict({'NordicArticleNumber': vnr, 'Valid': state, 'atc': 'N05AH04', 'UnavailableFrom': '2026-12-01', 'EndingDate': '2027-01-31', 'DateOfTheNotification': '2026-11-20'}, **change)


def made(register, *captures, since=None, known=()):
    """(pages, days) with the last capture as the current list."""
    captures = captures or ([],)
    snapshots = [(f'2026-12-{23 - len(captures) + i}', list(rows)) for i, rows in enumerate(captures)]
    days, pages = build_pages(snapshots, register, list(captures[-1]), set(known), since or {}, DAY)
    return pages, days


def numbers(page):
    return [[p['vnr'] for p in s['packs']] for f in page['forms'] for s in f['strengths']]


# ---- Which packages, and where
def test_a_page_has_the_packages_on_the_market_and_those_on_the_list():
    register = {'000001': pack(), '000002': pack(market='0'), '000003': pack(market='0'), '000004': pack(human=False), '000005': pack(human=None), '000006': pack(atc=''), '#1': pack()}
    pages, _ = made(register, [notice('000002')])
    assert list(pages) == ['N05AH04'] and sorted(sum(numbers(pages['N05AH04']), [])) == ['000001', '000002']


def test_packages_are_by_form_and_strength_the_small_strength_first():
    register = {'000001': pack(strength='100 mg'), '000002': pack(strength='25 mg'), '000003': pack(strength='25mg'), '000004': pack(form='Depottabletti', strength='50 mg'), '000005': pack(strength='')}
    page = made(register)[0]['N05AH04']
    assert [(f['fi'], f['en']) for f in page['forms']] == [('tabletti', 'Tablet'), ('Depottabletti', 'Prolonged-release tablet')]
    # The two spellings of one strength are one row, and a package without a strength is last, not guessed.
    assert [s['strength'] for s in page['forms'][0]['strengths']] == ['25 mg', '100 mg', ''] and numbers(page) == [['000002', '000003'], ['000001'], ['000005'], ['000004']]


def test_products_of_one_package_that_disagree_leave_the_field_empty():
    two = pack()
    two['products'].append(dict(two['products'][0], strength='50 mg', label={'en': '30 tablets', 'fi': '30 tablettia'}))
    page = made({'000001': two})[0]['N05AH04']
    assert page['forms'][0]['strengths'][0]['strength'] == '' and page['forms'][0]['strengths'][0]['packs'][0]['label'] == ['', '']
    two['products'][1]['atc'] = 'N05AH03'
    assert made({'000001': two})[0] == {}


def test_a_package_on_the_list_has_its_dates_and_days_and_comes_first():
    register = {'000001': pack(name='A'), '000002': pack(name='B', old=['999999']), '000003': pack(name='C')}
    pages, days = made(register, [notice('999999')], [], [notice('000002'), notice('000003', 'E', EndingDate='')], known=['000002'])
    assert days == ['2026-12-20', '2026-12-21', DAY]
    b, c, a = pages['N05AH04']['forms'][0]['strengths'][0]['packs']
    # A notice with an old number counts for the package that has it now.
    assert b == {'vnr': '000002', 'name': 'B', 'label': ['100 tablets', '100 tablettia'], 'runs': [0, 1, 1, 2, 3, 1], 'split': 0, 'old': ['999999'], 'page': 1, 'on': 1, 'start': '2026-12-01', 'end': '2027-01-31'}
    assert (c['on'], c['end'], c['runs']) == (2, '', [2, 3, 2]) and 'page' not in c and 'on' not in a and a['runs'] == []


def test_the_earlier_estimates_are_those_seen_to_move_in_the_days_of_the_lines():
    moves = [{'seen': '2026-09-01', 'date': '2026-10-31'}, {'seen': '2026-12-20', 'date': '2026-11-30'}, {'seen': '2026-12-21', 'date': '2026-12-31'}, {'seen': DAY, 'date': '2027-01-31'}]
    row = lambda *captures, **change: made({'000001': pack()}, *captures, [notice('000001', **change)])[0]['N05AH04']['forms'][0]['strengths'][0]['packs'][0].get('was')
    # The lines begin on 20 December: the move seen on that day was somewhere before it.
    assert row([], [], end_changes=moves) == ['2026-11-30', '2026-12-31'] and row([], end_changes=moves) == ['2026-12-31']
    assert row([], [], end_changes=moves[3:]) is None and row([], []) is None
    # A date that comes back counts each time; one that was only missing for a while did not move.
    assert row([], [], end_changes=[moves[0], moves[2], dict(moves[3], date='2026-10-31')]) == ['2026-10-31', '2026-12-31']
    assert row([], [], end_changes=[moves[0], dict(moves[2], date=''), dict(moves[3], date='2026-10-31')]) is None
    # The dates are of an ongoing shortage with an estimate.
    assert row([], [], end_changes=moves, EndingDate='') is None and row([], [], state='E', end_changes=moves) is None


# ---- The market
def test_a_coming_date_of_leaving_is_given_and_a_past_one_is_in_its_own_list():
    register = {'000001': pack('2027-01-01'), '000002': pack(), '000003': pack('2026-12-01'), '000004': pack('2025-12-22'), '000005': pack('2025-12-23')}
    page = made(register)[0]['N05AH04']
    assert [p.get('leaves') for p in page['forms'][0]['strengths'][0]['packs']] == ['2027-01-01', None]
    assert [(p['vnr'], p['leaves']) for p in page['gone']] == [('000005', '2025-12-23'), ('000003', '2026-12-01')] and 'ends' not in page


def test_on_the_date_itself_the_market_flag_tells_whether_a_package_has_left():
    page = made({'000001': pack(DAY, market='1')})[0]['N05AH04']
    assert numbers(page) == [['000001']] and page['ends'] == DAY and 'gone' not in page
    page = made({'000001': pack(DAY, market='0')})[0]['N05AH04']
    assert page['forms'] == [] and [p['vnr'] for p in page['gone']] == ['000001']
    # The day after, a package that still has the flag is neither: the register does not agree with itself.
    page = made({'000001': pack('2026-12-21', market='1'), '000002': pack('2026-12-01')})[0]['N05AH04']
    assert page['forms'] == [] and [p['vnr'] for p in page['gone']] == ['000002'] and page['unclear'] == 1 and 'ends' not in page


def test_a_package_that_left_the_market_and_is_still_on_the_list_says_so():
    register = {'000001': pack('2026-12-20'), '000002': pack(DAY, market='0')}
    page = made(register, [notice('000001'), notice('000002')])[0]['N05AH04']
    assert [(p['vnr'], p['on'], p['leaves'], p.get('left')) for p in page['forms'][0]['strengths'][0]['packs']] == [('000001', 1, '2026-12-20', 1), ('000002', 1, DAY, 1)]
    assert page['ends'] == DAY and 'gone' not in page
    # Another package that stays: the first two have left, the medicine has not. A coming date is not one of having left.
    page = made(dict(register, **{'000003': pack(), '000004': pack('2027-01-01')}), [notice('000001'), notice('000002'), notice('000004')])[0]['N05AH04']
    assert 'ends' not in page and {p['vnr']: p.get('left') for p in page['forms'][0]['strengths'][0]['packs']} == {'000001': 1, '000002': 1, '000003': None, '000004': None}


def test_a_package_that_cannot_be_placed_is_counted_and_not_guessed():
    torn = pack()
    torn['market'] = None
    page = made({'000001': pack(), '000002': torn, '#1': pack(), '#2': pack('2026-12-01'), '#3': pack(market='0'), '000003': pack(market='0')})[0]['N05AH04']
    assert numbers(page) == [['000001']] and (page['unclear'], page['unnumbered']) == (2, 1)
    [form], [row] = page['forms'], page['unclear_of']
    assert row == [form['strengths'][0]['packs'][0]['name'], form['fi'], form['en'], form['strengths'][0]['strength'], 2]
    assert not {'unclear', 'unnumbered'} & set(made({'000001': pack()})[0]['N05AH04']) and made({'000002': torn})[0] == {}
    # The strength is spelled as on the page, also when the form differs; one that is not known stays so.
    def unclear(**change):
        return dict(pack(**change), market=None)
    register = {'000001': pack(strength='1000 mg'), '000002': unclear(strength='1 g'), '000003': unclear(strength='1000 mg'), '000004': unclear(strength='1 g', form='kapseli, kova'), '000005': unclear(strength='2 g'), '000006': unclear(strength='')}
    assert sorted((r[1], r[3], r[4]) for r in made(register)[0]['N05AH04']['unclear_of']) == [('kapseli, kova', '1000 mg', 1), ('tabletti', '', 1), ('tabletti', '1000 mg', 2), ('tabletti', '2 g', 1)]
    # On the list it has its row, whatever the register says about the market.
    assert numbers(made({'000002': torn}, [notice('000002')])[0]['N05AH04']) == [['000002']]


def test_the_end_of_the_medicine_needs_a_date_on_every_package_of_the_substance():
    assert made({'000001': pack('2027-01-01'), '000002': pack('2027-02-01')})[0]['N05AH04']['ends'] == '2027-02-01'
    assert 'ends' not in made({'000001': pack('2027-01-01'), '000002': pack()})[0]['N05AH04']
    # Another code with the same substance, or a package whose records do not tell, is still a package.
    assert 'ends' not in made({'000001': pack('2027-01-01'), '000002': pack(atc='N05AH99', substances=('Quetiapine hemifumarate',))})[0]['N05AH04']
    unclear = pack(substances=('Quetiapine',), atc='')
    unclear['market'] = None
    assert 'ends' not in made({'000001': pack('2027-01-01'), '000002': unclear})[0]['N05AH04']
    # When the last package has left, the page stays and says when.
    page = made({'000001': pack('2026-12-01'), '000002': pack('2026-12-22')})[0]['N05AH04']
    assert page['forms'] == [] and page['ends'] == DAY and [p['vnr'] for p in page['gone']] == ['000001', '000002']


# ---- The last interchangeable package
def test_the_day_without_another_interchangeable_package_is_shown_only_while_it_is_true():
    register = {'000001': pack(group='1234'), '000002': pack(group='1234'), '000003': pack(group='5678'), '000004': pack(), '000005': pack(group='9999')}
    rows = [notice('000001', substitution_group='1234', impact='no_alternative'), notice('000005', substitution_group='9999', impact='no_alternative'), notice('000003', substitution_group='5678', impact='substitute')]
    packs = {p['vnr']: p for p in made(register, rows, since={'1234': '2026-11-17', '5678': '2026-10-01', '9999': ''})[0]['N05AH04']['forms'][0]['strengths'][0]['packs']}
    # The day of the group is on its packages on the list, '' when it is not known; never for a group that has an alternative.
    assert {v: p.get('alone') for v, p in packs.items()} == {'000001': '2026-11-17', '000002': None, '000003': None, '000004': None, '000005': ''}


def test_the_day_begins_again_when_the_group_had_an_alternative_in_between():
    members = {'1': [{'vnr': v, 'old': set(), 'market': '1', 'entry': '2020-01-01', 'exit': ''} for v in ('000001', '000002')]}
    none, one_left = [notice('000001'), notice('000002')], [notice('000001')]
    days = lambda *rows: [(f'2026-12-{23 - len(rows) + i}', list(r)) for i, r in enumerate(rows)]
    assert none_left_since(days(one_left, none, none, none), members) == {'1': '2026-12-20'}
    # One day with an alternative is enough, and a stretch from the first capture or after a long gap can be older than it looks.
    assert none_left_since(days(one_left, none, none, one_left, none), members) == {'1': DAY}
    assert none_left_since(days(none, none), members) == {'1': ''} and none_left_since(days(none, one_left), members) == {} == none_left_since([], members)
    assert none_left_since([('2026-10-01', one_left), ('2026-12-21', none), (DAY, none)], members) == {'1': ''}


# ---- Names
def test_a_name_keeps_the_words_that_it_needs():
    assert medicine_name('Dimethyl fumarate') == 'Dimethyl fumarate' and medicine_name('Ferrous sulfate') == 'Ferrous sulfate' and medicine_name('Quetiapine fumarate') == 'Quetiapine'
    assert medicine_name('Sodium dihydrogen phosphate') == 'Sodium dihydrogen phosphate' and medicine_name('Trisodium citrate') == 'Trisodium citrate'
    # A comma parts the substances of a notice, and is a part of a name in the register.
    assert medicine_name('Charcoal, activated') == 'Charcoal + activated' and medicine_name(['Charcoal, activated']) == 'Charcoal, activated' and medicine_name([]) == medicine_name('') == ''
    assert medicine_name(['A', 'B', 'C']) == '' and medicine_name(['A', 'B', 'C'], most=3) == 'A + B + C'


def test_a_heading_names_the_medicine_and_not_a_class():
    title = lambda *packs: [made({f'{i:06}': p for i, p in enumerate(packs)})[0]['N05AH04'][k] for k in ('fi', 'en', 'finnish', 'brand')]
    many = [f'Acid {i}' for i in range(9)]
    assert title(pack(atc_name='yhdistelmävalmisteet', substances=('Lidocaine', 'Prilocaine'), name='Emla')) == ['Lidocaine + Prilocaine', 'Lidocaine + Prilocaine', 0, 'Emla']
    assert title(*(pack(atc_name='yhdistelmävalmisteet', substances=many, name=n) for n in ('Olimel N9', 'Kabiven', 'Omegaven', 'Numeta'))) == ['Kabiven, Numeta, Olimel …'] * 2 + [0, '']
    assert title(pack(atc_name='MUUT LÄÄKKEET', substances=many)) == ['muut lääkkeet', 'muut lääkkeet', 1, 'Ketipinor']
    # A page with a package that left the market has a heading for that one too.
    assert title(pack(atc_name='rokotteet', substances=('Alphavax',), name='A'), pack('2026-12-01', atc_name='rokotteet', substances=('Betavax',), name='B')) == ['rokotteet', 'rokotteet', 1, '']
    # What follows the comma is left out of a long name.
    long = [f'{x} virus (strain {x} 12345), live attenuated, produced in cells' for x in ('Measles', 'Mumps', 'Rubella')]
    assert [medicine_name([s]) for s in ('Tiotropium bromide, anhydrous', 'Doxylamine hydrogen succinate')] == ['Tiotropium', 'Doxylamine']
    assert title(pack(atc_name='rokote', substances=long))[1:3] == ['rokote', 1] and title(pack(atc_name='rokote', substances=long[:2]))[1:3] == ['Measles virus (strain Measles 12345) + Mumps virus (strain Mumps 12345)', 0]


def test_a_code_without_a_shared_english_name_has_the_one_of_the_classification():
    acids = lambda name, atc='N03AG01': made({'000001': pack(atc=atc, atc_name=name, substances=('Sodium valproate',)), '000002': pack(atc=atc, atc_name=name, substances=('Valproic acid',))})[0][atc]
    assert [(p['fi'], p['en'], p['finnish']) for p in (acids('valproiinihappo'), acids('VALPROIINIHAPPO'))] == [('valproiinihappo', 'Valproic acid', 0)] * 2
    # A code that the classification gives to another medicine, and one that is not in the file, keep the Finnish name.
    assert [(p['en'], p['finnish']) for p in (acids('toinen aine'), acids('valproiinihappo', 'X03AA01'))] == [('toinen aine', 1), ('valproiinihappo', 1)]
    # The name that the packages share comes first.
    assert made({'000001': pack(atc='N03AG01', atc_name='valproiinihappo', substances=('Sodium valproate',))})[0]['N03AG01']['en'] == 'Sodium valproate'


def test_medicines_of_one_code_have_their_own_sections():
    drops = lambda *substances, form='silmätipat, liuos': pack(atc='S01ED51', atc_name='timololi, yhdistelmävalmisteet', substances=substances, form=form, strength='5 mg/ml')
    page = made({'000001': drops('Timolol maleate', 'Latanoprost'), '000002': drops('Dorzolamide', 'Timolol'), '000003': drops('Timolol', 'Dorzolamide hydrochloride'), '000004': drops('Timolol', 'Dorzolamide', form='geeli')})[0]['S01ED51']
    assert [(f['en'], f.get('of')) for f in page['forms']] == [('Eye drops, solution', 'Dorzolamide + Timolol'), ('Gel', None), ('Eye drops, solution', 'Timolol + Latanoprost')]
    assert numbers(page) == [['000002', '000003'], ['000004'], ['000001']] and (page['en'], page['finnish']) == ('Timolol, combinations', 0)
    # A salt is not another medicine. A Finnish name that has one substance of two gets the names.
    assert not any('of' in f for f in made({'000001': pack(), '000002': pack(substances=('Quetiapine hemifumarate',))})[0]['N05AH04']['forms'])
    of = lambda *packs: [f.get('of') for f in made({f'{i:06}': p for i, p in enumerate(packs)})[0]['N05AH04']['forms']]
    assert of(pack(atc_name='hydrokortisoni', substances=('Hydrocortisone', 'Dexpanthenol'))) == ['Hydrocortisone + Dexpanthenol'] and of(pack(atc_name='a ja b', substances=('A', 'B'))) == [None]


def test_packages_that_the_register_calls_interchangeable_are_of_one_medicine_whatever_their_names():
    of = lambda *packs: [f.get('of') for f in made({f'{i:06}': p for i, p in enumerate(packs)})[0]['N05AH04']['forms']]
    assert of(pack(substances=('Alpha',), group='1234'), pack(substances=('Beta',), group='1234')) == [None] and len(of(pack(substances=('Alpha',), group='1234'), pack(substances=('Beta',), group='5678'))) == 2
    # Two names of one substance, and a third package that joins two others.
    for names in (('Iron carboxymaltose', 'Ferric carboxymaltose'), ('Chlorhexidine gluconate', 'Chlorhexidine digluconate'), ('Glyceryl trinitrate', 'Glycerol trinitrate'), ('Ibandronic acid', 'Ibandronate sodium')):
        assert of(*(pack(substances=(n,)) for n in names)) == [None], names
    assert of(pack(substances=('Alpha',), group='1'), pack(substances=('Beta',), group='2'), pack(substances=('Alpha',), group='2')) == [None]


def test_medicines_whose_substances_are_too_many_or_alike_are_told_apart_by_trade_name():
    of = lambda *packs: [f.get('of') for f in made({f'{i:06}': p for i, p in enumerate(packs)})[0]['N05AH04']['forms']]
    many = lambda letter: [f'{letter}acid {i}' for i in range(9)]
    assert of(pack(substances=many('Gamma'), name='Olimel N9'), pack(substances=many('Delta'), name='Kabiven Peri'), pack(substances=(), name='Numeta')) == ['Olimel N9', 'Kabiven Peri', 'Numeta']
    # The parts of a vaccine are described in long texts that begin alike.
    types = lambda n: [f'Pneumococcal polysaccharide serotype {n} conjugated to CRM197 carrier protein and adsorbed on aluminium phosphate']
    assert of(pack(substances=types(1), name='Prevenar'), pack(substances=types(2), name='Capvaxive')) == ['Prevenar', 'Capvaxive']
    # A pegylated substance is another one, and a name in capital letters is written like the others.
    assert of(pack(substances=('TUROCTOCOG ALFA',)), pack(substances=('Turoctocog alfa pegol',))) == ['Turoctocog alfa', 'Turoctocog alfa pegol']


def test_the_trade_name_is_in_the_heading_only_when_all_packages_share_it():
    assert brand({'Levemir Flexpen', 'Levemir Penfill'}, ['detemirinsuliini', 'Insulin detemir']) == 'Levemir' and brand({'Levemir Flexpen'}, []) == 'Levemir Flexpen'
    assert brand({'SEROQUEL XR', 'Seroquel Prolong'}, []) == brand({'Seroquel Prolong', 'SEROQUEL XR'}, []) == 'SEROQUEL'
    assert brand({'Ketipinor', 'Seroquel'}, []) == '' and brand({'Deflazacort XGX'}, ['deflatsakortti', 'Deflazacort']) == ''


def test_a_trade_name_that_other_medicines_have_too_is_not_in_the_heading():
    register = {'000001': pack(name='Oftan Chlora', atc='S01AA01', substances=('Chloramphenicol',)), '000002': pack(name='Oftan Syklo', atc='S01FA04', substances=('Cyclopentolate',)),
                '000003': pack(name='Xalatan', atc='S01EE01', substances=('Latanoprost',)), '000004': pack(name='Xalatan', atc='S01EE99', substances=('Latanoprost',))}
    assert {code: page['brand'] for code, page in made(register)[0].items()} == {'S01AA01': 'Oftan Chlora', 'S01FA04': 'Oftan Syklo', 'S01EE01': 'Xalatan', 'S01EE99': 'Xalatan'}
    register['000005'] = pack(name='Oftan Dexa', atc='S01AA01', substances=('Chloramphenicol',))
    assert made(register)[0]['S01AA01']['brand'] == ''


def test_other_codes_of_the_same_substance_are_linked_from_each_other():
    register = {'000001': pack(), '000002': pack(), '000003': pack(atc='X01AA01', form='geeli', name='Ketigel'), '000004': pack(atc='X02AA01', form='geeli', name='A'), '000005': pack(atc='X02AA01', form='geeli', name='B'), '000006': pack(atc='X03AA01', substances=('Other',))}
    pages, _ = made(register)
    assert pages['N05AH04']['also'] == [{'atc': 'X02AA01', 'brand': '', 'form': {'fi': 'geeli', 'en': 'Gel'}, 'strengths': ['25 mg']}, {'atc': 'X01AA01', 'brand': 'Ketigel', 'form': {'fi': '', 'en': ''}, 'strengths': []}]
    assert [x['atc'] for x in pages['X01AA01']['also']] == ['N05AH04', 'X02AA01'] and 'also' not in pages['X03AA01']
    # A code can hold several medicines ("Electrolytes"): the link has the form and the strengths of the same one only.
    mixed = {'000001': pack(), '000002': pack(atc='X05AA01', strength='1 mg'), '000003': pack(atc='X05AA01', strength='9 mg', substances=('Other',), form='geeli', name='B'), '000004': pack(atc='X05AA01', strength='8 mg', substances=('Other',), form='geeli', name='B')}
    assert made(mixed)[0]['N05AH04']['also'] == [{'atc': 'X05AA01', 'brand': '', 'form': {'fi': 'tabletti', 'en': 'Tablet'}, 'strengths': ['1 mg']}]
    # Two other pages with one trade name are told apart by their form as well.
    two = dict(register, **{'000007': pack(atc='X04AA01', form='tabletti', name='Ketigel')})
    assert [(x['atc'], x['brand'], x['form']['en']) for x in made(two)[0]['N05AH04']['also'] if x['brand']] == [('X01AA01', 'Ketigel', 'Gel'), ('X04AA01', 'Ketigel', 'Tablet')]
    # A page of several medicines is linked for each of them; a combination is not the same medicine as its parts.
    register = {'000001': pack(atc='A01', substances=('Insulin human',)), '000002': pack(atc='A02', substances=('Human insulin',)), '000003': pack(atc='A02', substances=('Other',)), '000004': pack(atc='A03', substances=('Human insulin', 'Other'))}
    assert {code: [x['atc'] for x in page.get('also', [])] for code, page in made(register)[0].items()} == {'A01': ['A02'], 'A02': ['A01'], 'A03': []}


def test_every_english_form_name_is_a_plain_name_and_an_unknown_form_has_none():
    assert english_form(' Tabletti,  kalvopäällysteinen') == 'Film-coated tablet' and english_form('uusi lääkemuoto') == english_form('') == ''
    for finnish, english in ENGLISH.items():
        assert finnish == ' '.join(finnish.split()).casefold() and english[0].isupper() and english == english.strip(), finnish


def test_a_name_opens_the_largest_page_and_a_substance_one_where_it_is_alone():
    register = {'000001': pack(name='Kombi', atc='C09BB04', substances=('Amlodipine', 'Perindopril')), '000002': pack(name='Kombi', atc='C09BB04', substances=('Amlodipine', 'Perindopril')),
                '000003': pack(name='Norvasc', atc='C08CA01', substances=('Amlodipine',)), '000004': pack(name='Kombi', atc='C08CA01', substances=('Amlodipine',)), '000005': pack('2026-12-01', name='Gone', atc='C08CA01', substances=('Amlodipine',))}
    codes = search_codes(made(register)[0], register)
    assert codes['names'] == {'kombi': 'C08CA01', 'norvasc': 'C08CA01', 'gone': 'C08CA01'} and codes['substances'] == {'amlodipine': 'C08CA01', 'perindopril': 'C09BB04', 'amlodipine + perindopril': 'C09BB04', 'ketiapiini': 'C08CA01'}
    assert codes['packages']['000001'] == 'C09BB04' and codes['packages']['000005'] == 'C08CA01'
    # A salt opens the page of the substance itself, a name that is only in several combinations opens none, and an earlier number has the page of its package.
    more = dict(register, **{'000006': pack(atc='C09BA04', substances=('Perindopril', 'Indapamide')), '000007': pack(atc='C08CA02', substances=('Indapamide hydrochloride',), old=['999999'])})
    found = search_codes(made(more)[0], more)
    assert found['substances'] == {'amlodipine': 'C08CA01', 'indapamide': 'C08CA02', 'indapamide hydrochloride': 'C08CA02', 'amlodipine + perindopril': 'C09BB04', 'perindopril + indapamide': 'C09BA04', 'ketiapiini': 'C08CA01'} and found['packages']['999999'] == 'C08CA02' and found['codes'] == ['C08CA01', 'C08CA02', 'C09BA04', 'C09BB04']
    names = {'trade': Counter(['Norvasc', 'Zyx']), 'substances': Counter(['Perindopril']), 'strengths': {'Norvasc': {'5 mg'}}}
    out = build.name_index(names, DAY, codes)
    assert out['names'] == ['Norvasc|5 mg', 'Zyx'] and [out['codes'][i] if i >= 0 else '' for i in out['name_pages']] == ['C08CA01', '']
    # Each page is found by its own titles, also one that the register's list of substances does not have.
    assert {name: out['codes'][i] for name, i in zip(out['substances'], out['substance_pages'])} == {'Perindopril': 'C09BB04', 'Amlodipine': 'C08CA01', 'Amlodipine + Perindopril': 'C09BB04', 'ketiapiini': 'C08CA01'}
    assert 'animals' not in out and out['leaving'] == {}
    assert set(build.name_index(names, DAY)) == {'register_date', 'names', 'substances'}


def test_the_file_of_a_package_has_the_code_of_its_page():
    shards = package_shards([], {}, substance={'100001': 'N05AH04'})
    assert shards['01']['substance'] == {'100001': 'N05AH04'} and shards['02']['substance'] == {} and package_shards([], {})['01']['substance'] == {}


def test_my_medicines_gets_a_row_of_every_package_also_under_an_earlier_number():
    register = {'000001': pack('2027-01-01', name='A', old=['999999']), '000002': pack('2026-12-01', name='B', strength='50 mg')}
    rows = follow_rows(made(register)[0], register, DAY)
    assert rows == {'000001': ['A', '25 mg', '100 tablets', '100 tablettia', 'N05AH04', '2027-01-01', 0, '2027-01-01'], '999999': rows['000001'], '000002': ['B', '50 mg', '100 tablets', '100 tablettia', 'N05AH04', '2026-12-01', 1, '2027-01-01']}
    # Off the market and still on the list.
    assert follow_rows(made(register, [notice('000002')])[0], register, DAY)['000002'][5:] == ['2026-12-01', 1, '2027-01-01']
    # The day from which there is no package of the medicine is told while it is to come. After it the number says so, and nothing is said while another package stays.
    assert follow_rows(made({'000002': register['000002']})[0], {'000002': register['000002']}, DAY)['000002'][5:] == ['2026-12-01', 2, '']
    assert follow_rows(made(dict(register, **{'000003': pack()}))[0], dict(register, **{'000003': pack()}), DAY)['000001'][5:] == ['2027-01-01', 0, '']
    # What the register does not settle is None: a date that passed with the flag still on, as in a copy of the register from before the date, a flag that is off without a date, and
    # records that differ. A package keeps its row then, also without a page.
    lone = lambda p: follow_rows({}, {'000001': p}, DAY)
    assert lone(pack('2026-12-21', '1'))['000001'][5:] == ['', None, ''] == lone(pack('', '0'))['000001'][5:]
    torn = pack(); torn['records'] = torn['records'] + [dict(torn['records'][0], exit='2027-01-01')]
    assert lone(torn)['000001'][5:] == ['', None, ''] and lone(pack())['000001'][5:] == ['', 0, '']
    listed = {'000001': pack('2026-12-21', '1')}
    assert follow_rows(made(listed, [notice('000001')])[0], listed, DAY)['000001'][5:] == ['', None, '']
    # One that left before packages could be followed has a row only while its page shows it; one that left later keeps its row.
    assert lone(pack('2025-12-01')) == {} and follow_rows(made({'000001': pack('2026-05-01')})[0], {'000001': pack('2026-05-01')}, DAY)['000001'][5:] == ['2026-05-01', 2, '']
    assert follow_rows({}, {'000001': pack('2026-12-31', '0')}, '2028-02-01')['000001'][5:] == ['2026-12-31', 1, '']
    assert lone(pack(human=False)) == {} and follow_rows({}, {'#1': pack()}, DAY) == {}
    assert package_shards([], {}, packs=rows)['01']['packs'] == {'000001': rows['000001']} and package_shards([], {})['01']['packs'] == {}


# ---- The published files
@pytest.fixture
def ready(tmp_path, monkeypatch):
    monkeypatch.setattr(substances, 'MIN_CODES', 1)
    register = {'000001': pack(name='A'), '000002': pack(name='B'), '000003': pack(atc='V03AB')}
    rows = [notice('000001')]
    (tmp_path / 'current.json').write_text(json.dumps(dict(META, events=rows)), encoding='utf-8')
    return tmp_path, register, rows


def publish(ready):
    site, register, rows = ready
    return publish_pages(site, [(DAY, rows)], META, register, rows, {'000001'}, {}, DAY)


def test_the_files_are_written_by_the_first_three_characters_of_the_code(ready, capsys):
    codes, out = publish(ready), capsys.readouterr().out
    assert sorted(p.name for p in (ready[0] / 'a').iterdir()) == ['N05.json', 'V03.json'] and shard_name('V03AB') == 'V03'
    doc = json.loads((ready[0] / 'a/N05.json').read_text(encoding='utf-8'))
    assert 'no English name' not in out
    assert (doc['v'], doc['days'], doc['snapshot_date'], list(doc['pages'])) == (1, [DAY], DAY, ['N05AH04']) and codes['packages']['000003'] == 'V03AB'


@pytest.mark.parametrize('change, reason', [
    (lambda d: d['events'][0].update(EndingDate='2027-02-01'), 'list'), (lambda d: d['events'][0].update(Valid='E'), 'list'), (lambda d: d['events'].append(notice('000002')), 'list'),
    (lambda d: d['events'].clear(), 'list'), (lambda d: d.update(generated_at='y'), 'meta')])
def test_a_difference_from_the_published_list_withholds_every_file(ready, change, reason, capsys):
    publish(ready)
    path = ready[0] / 'current.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    change(data)
    path.write_text(json.dumps(data), encoding='utf-8')
    assert publish(ready) is None and list((ready[0] / 'a').iterdir()) == [] and f"withheld ('{reason}')" in capsys.readouterr().out


def test_too_few_pages_or_an_error_never_stop_the_build(ready, monkeypatch, capsys):
    monkeypatch.setattr(substances, 'MIN_CODES', 500)
    assert publish(ready) is None and "withheld ('packs')" in capsys.readouterr().out
    monkeypatch.setattr(substances, 'build_pages', lambda *a: 1 / 0)
    assert publish(ready) is None and 'ZeroDivisionError' in capsys.readouterr().out


def test_a_form_without_an_english_name_is_named_in_the_build(ready, capsys):
    ready[1]['000002'] = pack(form='uusi muoto')
    assert publish(ready) and "no English name in form_names.py: 'uusi muoto'" in capsys.readouterr().out


def test_the_days_of_the_lines_agree_with_the_list(ready):
    _, register, rows = ready
    days, pages = build_pages([(DAY, rows)], register, rows, set(), {}, DAY)
    current = dict(META, events=rows)
    assert differences(days, pages, META, current, register) == []
    pages['N05AH04']['forms'][0]['strengths'][0]['packs'][0]['runs'] = []
    assert differences(days, pages, META, current, register) == ['days']


# ---- The page
def test_the_page_is_not_indexed_and_is_not_in_the_menu():
    page = render_pages(749)['substance.html']
    assert PAGES['substance']['nav'] is None and '<meta name="robots" content="noindex' in page and 'data-page="substance"' in page and 'src="assets/substance.' in page and '<noscript>' in page


# ---- The built site
BUILT = sorted((ROOT / 'site/a').glob('*.json')) if (ROOT / 'site/a').is_dir() else []


@pytest.mark.skipif(not BUILT, reason='the site is not built')
def test_the_built_pages_and_the_search_agree():
    docs = {path.stem: json.loads(path.read_text(encoding='utf-8')) for path in BUILT}
    pages = {code: page for doc in docs.values() for code, page in doc['pages'].items()}
    current = json.loads((ROOT / 'site/current.json').read_text(encoding='utf-8'))
    assert all(code[:3] == name for name, doc in docs.items() for code in doc['pages']) and {doc['generated_at'] for doc in docs.values()} == {current['generated_at']}
    rows = [p for page in pages.values() for p in substances.packs_of(page)]
    listed = {e['NordicArticleNumber'] for e in current['events'] if e.get('atc') and not e['atc'].startswith('Q')}
    # An old number on the list is on the page under the number that the package has now, so the numbers can differ and the count cannot grow.
    assert len(rows) == len({p['vnr'] for p in rows}) and 0 < len([p for p in rows if 'on' in p]) <= len(listed)
    names = json.loads((ROOT / 'site/names.json').read_text(encoding='utf-8'))
    assert names['codes'] == sorted(pages)
    assert all(len(names[key]) == len(names[place]) and all(-1 <= i < len(names['codes']) for i in names[place]) for key, place in (('names', 'name_pages'), ('substances', 'substance_pages')))


@pytest.mark.skipif(not BUILT, reason='the site is not built')
def test_the_rows_of_the_list_have_the_titles_of_their_medicine_page():
    read = lambda path: json.loads(path.read_text(encoding='utf-8'))
    titles = {p['vnr']: [page['fi'], page['en'], *([page['brand']] if page['brand'] else [])] for path in (ROOT / 'site/a').glob('*.json') for page in read(path)['pages'].values() for p in substances.packs_of(page)}
    for name in ('current.json', 'removed.json'):
        rows = [e for e in read(ROOT / 'site' / name)['events'] if e['NordicArticleNumber'] in titles]
        assert rows and [e['NordicArticleNumber'] for e in rows if e.get('page_names') != titles[e['NordicArticleNumber']]] == [], name


@pytest.mark.skipif(not BUILT, reason='the site is not built')
def test_the_rows_of_the_list_have_the_form_of_the_package_files():
    read = lambda name: json.loads((ROOT / 'site' / name).read_text(encoding='utf-8'))
    forms = {vnr: row for i in range(100) for vnr, row in read(f'p/{i:02d}.json')['forms'].items()}
    for name, events in (('current.json', read('current.json')['events']), ('removed.json', read('removed.json')['events']), ('summary.json', read('summary.json')['newest'])):
        # One rule for the cards, the follow buttons and the rows: the same words, and the number on the same packages.
        # An earlier row can have the number for a reason of its own: another number of the same package looks the same (tell_apart).
        same = lambda mine, rule: mine == rule or name == 'removed.json' and mine == [*rule[:2], 1]
        assert events and [e['NordicArticleNumber'] for e in events if not same(e.get('form_names'), forms[e['NordicArticleNumber']])] == [], name
    for name in ('current.json', 'removed.json'):
        alike = {}
        for e in read(name)['events']:
            alike.setdefault((e.get('name'), e.get('strength'), json.dumps(e.get('pack_label')), *e['form_names'][:2]), []).append(e['form_names'])
        assert all(len(row) == 3 for rows in alike.values() if len(rows) > 1 for row in rows), f'two rows of {name} with the same text both have the number'


def test_two_numbers_of_one_package_that_look_the_same_both_show_the_number_in_the_earlier_rows():
    row = lambda vnr, names=FILM, **extra: dict({'NordicArticleNumber': vnr, 'name': 'Apixaban Sandoz', 'strength': '2.5 mg', 'pack_label': {'en': '60 tablets', 'fi': '60 tablettia'}, 'form_names': list(names)}, **extra)
    marked = lambda *rows: [e.get('form_names', [])[2:] for e in tell_apart(list(rows))]
    assert marked(row('409871'), row('584836')) == [[1], [1]]
    assert marked(row('409871'), row('584836', name='APIXABAN SANDOZ', strength='2,5 mg')) == [[1], [1]], 'however the notice writes them'
    # What the row shows tells these apart, and a mark that is there already stays.
    assert marked(row('1'), row('2', names=DEPOT), row('3', strength='5 mg'), row('4', pack_label={'en': '20 tablets', 'fi': '20 tablettia'}), row('5', name='Eliquis', names=[*FILM, 1])) == [[], [], [], [], [1]]
    # Rows without the names of the form (no pages by substance) show the number anyway, and rows without a strength or a size do not stop the build.
    bare = {'NordicArticleNumber': '6', 'name': 'X'}
    assert tell_apart([bare, bare]) == [bare, bare] and marked(dict(bare, form_names=['', '', 1]), dict(bare, form_names=['', '', 1])) == [[1], [1]]


def test_an_old_record_does_not_hide_the_name_the_strength_or_the_pack_size():
    haemate = pack(name='Haemate', strength='1000 IU', label={'en': '1000 IU + 15 ml', 'fi': '1000 IU + 15 ml'})
    old = dict(haemate['products'][0], name='HAEMATE', strength='', label={'en': '1000 IU+15ml', 'fi': '1000 IU+15ml'})
    haemate['products'].insert(0, old)
    haemate['records'].insert(0, dict(haemate['records'][0], market='0'))
    assert substances.words_of(haemate, DAY) == ('Haemate', '1000 IU', ('1000 IU + 15 ml', '1000 IU + 15 ml'))
    # Two records on the market that differ, or two that are not on it, do not settle it.
    for flag in '10':
        haemate['records'] = [dict(r, market=flag) for r in haemate['records']]
        assert substances.words_of(haemate, DAY) == ('HAEMATE / Haemate', '', ('', ''))


def test_a_trade_name_leaves_only_when_every_package_on_the_market_does():
    register = {'000001': pack('2027-01-01', name='A'), '000002': pack('2027-02-01', name='A'), '000003': pack('2026-12-01', name='A'), '000004': pack('2027-01-01', name='B'), '000005': pack(name='B'),
                '000006': pack('2026-12-01', name='Gone'), '000007': pack('2027-01-01', name='C', market='0')}
    assert substances.leaving_names(register, DAY) == {'a': '2027-02-01'}
    index = build.name_index({'trade': Counter(['A', 'B']), 'substances': Counter()}, DAY, {'codes': [], 'names': {}, 'substances': {}, 'leaving': {'a': '2027-02-01'}})
    assert index['names'] == ['A', 'B'] and index['leaving'] == {'0': '2027-02-01'}


def used_again(exit_, old, now):
    """A package number with an old record and one on the market, with the words of `old` and `now`."""
    package = pack(exit_, **now)
    package['records'].insert(0, {'market': '0', 'entry': '2004-04-15', 'exit': '2005-10-30'})
    package['products'].insert(0, dict(package['products'][0], **old))
    return dict(package, market=market_state(package['records'], DAY))


def test_a_number_that_is_used_again_is_on_the_page_of_its_record_on_the_market():
    page = made({'000001': used_again('', {'name': 'Old', 'strength': '5 mg'}, {'name': 'Now'})})[0]['N05AH04']
    assert 'unclear' not in page and [(s['strength'], [p['name'] for p in s['packs']]) for f in page['forms'] for s in f['strengths']] == [('25 mg', ['Now'])]


def test_the_date_of_leaving_of_a_number_that_is_used_again_is_not_one_of_its_old_name():
    assert substances.leaving_names({'000001': used_again('2027-01-05', {'name': 'Old'}, {'name': 'Now'})}, DAY) == {'now': '2027-01-05'}


def test_the_day_without_an_interchangeable_package_is_that_of_the_group_of_the_notice():
    register = {'000001': used_again('', {'group': '1111'}, {'group': '2222'}), '000002': pack(group='2222')}
    def alone(group):
        rows = [notice('000001', substitution_group=group, impact='no_alternative'), notice('000002', substitution_group='2222', impact='no_alternative')]
        pages = made(register, rows, since={'1111': '2026-12-01', '2222': '2026-12-10'})[0]
        return {p['vnr']: p.get('alone') for s in pages['N05AH04']['forms'][0]['strengths'] for p in s['packs']}
    assert alone('2222') == {'000001': '2026-12-10', '000002': '2026-12-10'} and alone('1111') == {'000001': None, '000002': '2026-12-10'}


# ---- The names of which no package is on the market, for the search
def gone(register, *withdrawn):
    return substances.gone_names(register, DAY, set(withdrawn))


def test_a_name_without_a_package_on_the_market_has_the_date_of_the_last_one():
    left = {'000001': pack('2020-05-01', name='Zantac'), '000002': pack('2021-04-09', name='ZANTAC'), '000003': pack('2020-03-01', name='Other', atc='B01', substances=('Warfarin',), atc_name='varfariini')}
    assert gone(left) == ({'zantac': '2021-04-09', 'other': '2020-03-01'}, {'quetiapine fumarate': '2021-04-09', 'ketiapiini': '2021-04-09', 'warfarin': '2020-03-01', 'varfariini': '2020-03-01'})
    # On the day itself the package has left; a package that leaves later, that is sold, or that comes later keeps the name out.
    assert gone({'000001': pack(DAY, name='A')})[0] == {'a': DAY}
    coming = pack(name='Zantac', market='0'); coming['records'][0]['entry'] = '2027-01-01'
    for other in (pack('2027-01-01', name='Zantac'), pack(name='Zantac'), coming):
        assert 'zantac' not in gone({**left, '000004': other})[0]


def test_no_date_is_given_for_a_name_that_the_register_does_not_settle():
    never = pack(name='A', market='0'); never['records'][0]['entry'] = ''
    differs = pack('2020-05-01', name='A'); differs['records'].append(dict(differs['records'][0], exit='2020-06-01'))
    for found in (never, differs, pack(substances.CLEAN_UP, name='A')):
        assert gone({'000001': found})[0] == {'a': ''}
    # A package that was never on the market does not hide the date of the others, and a package that left after the shared date settles it.
    assert gone({'000001': never, '000002': pack('2021-04-09', name='A')})[0] == {'a': '2021-04-09'} == gone({'000001': pack(substances.CLEAN_UP, name='A'), '000002': pack('2021-04-09', name='A')})[0]
    assert gone({'000001': differs, '000002': pack('2021-04-09', name='A')})[0] == {'a': ''}
    # Records that differ on the market mark, or have none, say nothing, and neither does a date that has passed with the mark still on, or a mark that is off without a date.
    assert gone({'000001': pack(name='A', market='0')}) == ({}, {})
    mixed = pack('2020-05-01', name='A'); mixed['records'].append(dict(mixed['records'][0], market='1'))
    unmarked = pack('2020-05-01', name='A', market='-'); unmarked['market'] = None
    assert gone({'000001': mixed}) == gone({'000001': unmarked}) == gone({'000001': pack('2020-05-01', name='A', market='1')}) == ({}, {})


def test_a_substance_is_gone_only_when_no_other_package_shares_its_code_or_name():
    left = pack('2021-04-09')
    assert gone({'000001': left, '000002': pack(name='B', substances=('Quetiapine',))})[1] == {} == gone({'000001': left, '000002': pack(name='B', atc='B01', substances=('Quetiapine', 'Warfarin'), atc_name='x')})[1]
    assert set(gone({'000001': left, '000002': pack(name='B', atc='B01', substances=('Warfarin',), atc_name='varfariini')})[1]) == {'quetiapine fumarate', 'ketiapiini'}


def test_a_name_without_any_package_is_gone_only_when_its_authorisations_are_withdrawn():
    assert gone({'000001': pack(name='B')}, 'stemetil retard', 'b') == ({'stemetil retard': ''}, {})
    xml = ROOT / 'tests/fixtures/withdrawn.xml'
    names = {'trade': Counter(), 'substances': Counter(), 'strengths': {}}
    build.register(xml, set(), set(), {}, {}, DAY, names, {})
    assert {name for name, all_of_them in names['withdrawn'].items() if all_of_them} == {'over', 'registration over'}


def test_a_package_that_lost_its_number_has_its_date_of_leaving_under_the_earlier_one():
    register = {'#1': pack('2026-10-30', old=['027102']), '000002': pack('2026-12-01', old=['000003']), '000004': pack('2027-01-01'), '000005': pack(), '000006': pack(substances.CLEAN_UP)}
    left, leaves = substances.left_dates(register, DAY)
    assert left == {'027102': '2026-10-30', '000002': '2026-12-01', '000003': '2026-12-01'} and leaves == {'000004': '2027-01-01'}


def test_the_index_has_the_rows_of_the_names_by_their_date():
    pages = {'codes': [], 'names': {}, 'substances': {}, 'gone': ({'a': '2021-04-09', 'c': '', 'd': '2021-04-09'}, {'x': '2020-01-01'})}
    index = build.name_index({'trade': Counter(['A', 'B', 'C', 'D']), 'substances': Counter(['X', 'Y']), 'strengths': {'A': {'5 mg'}}}, DAY, pages)
    assert index['names'] == ['A|5 mg', 'B', 'C', 'D'] and index['names_left'] == {'': [2], '2021-04-09': [0, 3]} and index['substances_left'] == {'2020-01-01': [0]}


def test_the_index_marks_the_strengths_that_no_package_has_now():
    def sold(name, strength, market='1'):
        return pack(name=name, strength=strength, market=market)
    register = {'000001': sold('Botox', '100 Allergan-yksikköä'), '000002': sold('Botox', '100 U', '0'), '000003': sold('Botox', '50 U', '?'), '000004': sold('Gone', '5 mg', '0'), '000005': sold('Unclear', '1 mg', '?')}
    pages = {'M03AX01': {'forms': [{'strengths': [{'packs': [{'vnr': '000001'}]}]}]}}
    now = substances.strengths_now(register, pages, DAY)
    # A package of which the register does not say whether it is on the market can be on it. A name without a package on a page has nothing to show.
    assert now == {'botox': {'100 Allergan-yksikköä', '50 U'}}
    # A package on the list counts although it is off the market.
    pages['M03AX01']['forms'][0]['strengths'][0]['packs'].append({'vnr': '000002'})
    assert '100 U' in substances.strengths_now(register, pages, DAY)['botox']
    names = {'trade': Counter(['Botox', 'Gone']), 'substances': Counter(), 'strengths': {'Botox': {'100 Allergan-yksikköä', '100 U', '50 U', '50U', ''}, 'Gone': {'5 mg'}}}
    index = build.name_index(names, DAY, {'codes': [], 'names': {}, 'substances': {}, 'strengths': now})
    assert index['names'][0] == 'Botox|100 Allergan-yksikköä|100 U|50 U|50U' and index['names_old'] == {'0': [1]}


@pytest.mark.skipif(not (ROOT / 'site/names.json').exists(), reason='The site is not built')
def test_the_built_index_never_calls_a_listed_or_a_leaving_name_gone():
    names, removed = (json.loads((ROOT / f'site/{file}.json').read_text(encoding='utf-8')) for file in ('names', 'removed'))
    day = names['register_date']
    for key, label in (('names', 'names_left'), ('substances', 'substances_left')):
        rows = [i for found in names[label].values() for i in found]
        assert len(rows) == len(set(rows)) and 500 < len(rows) < len(names[key]) and all(not date or date <= day for date in names[label])
    assert not {str(i) for found in names['names_left'].values() for i in found} & set(names['leaving'])
    assert all(e['left_market'] <= day for e in removed['events'] if 'left_market' in e) and any('left_market' in e for e in removed['events'])


# ---- What tells two packages with the same name, strength and pack size apart
DEPOT, FILM = ['depottabletti', 'Prolonged-release tablet'], ['tabletti, kalvopäällysteinen', 'Film-coated tablet']


def test_a_package_has_its_form_and_whether_its_number_is_needed_too():
    register = {'386574': pack(strength='200 mg', form='depottabletti'), '180996': pack(strength='200 mg', form='tabletti, kalvopäällysteinen', old=['999999']),
                '010168': pack(name='Atarax', form='tabletti, kalvopäällysteinen'), '067587': pack(name='ATARAX', strength='0,025 g', form='Tabletti, kalvopäällysteinen'),
                '000001': pack(name='Atarax', form='tabletti, kalvopäällysteinen', label={'en': '30 tablets', 'fi': '30 tablettia'}), '#1': pack(), '000002': pack(human=False)}
    forms = follow_forms(register, [], DAY)
    # The form tells the first two apart. The other two have the same form as well, however the register writes the name and the strength, so their numbers are needed.
    assert forms['386574'] == DEPOT and forms['180996'] == FILM == forms['999999'], 'a package and its earlier number are one'
    assert forms['010168'] == [*FILM, 1] and forms['067587'] == ['Tabletti, kalvopäällysteinen', 'Film-coated tablet', 1] and forms['000001'] == FILM and '#1' not in forms
    assert package_shards([], {}, forms=forms)['74']['forms'] == {'386574': DEPOT} and package_shards([], {})['74']['forms'] == {}


def test_a_form_that_the_register_gives_in_two_ways_is_not_known_and_the_number_is_needed():
    torn = pack(form='depottabletti')
    torn['products'].append(dict(torn['products'][0], form='kapseli, kova'))
    torn['records'].append(dict(torn['records'][0]))
    assert follow_forms({'000001': torn, '000002': pack(form='')}, [], DAY) == {'000001': ['', '', 1], '000002': ['', '', 1]}
    # Two records on the market that disagree stay unknown, whatever the notice says. With none on the market the form is that of the notice, as on the package page.
    row = {'name': 'Ketipinor', 'strength': '25 mg', 'pack_label': {'en': '100 tablets', 'fi': '100 tablettia'}}
    assert follow_forms({'000001': torn}, [notice('000001', form='depottabletti', **row)], DAY) == {'000001': ['', '', 1]}
    torn['market'] = 'no'
    torn['records'] = [dict(r, market='0') for r in torn['records']]
    assert follow_forms({'000001': torn}, [notice('000001', form='depottabletti', **row)], DAY) == {'000001': DEPOT}
    assert follow_forms({'000001': torn}, [notice('000001', **row)], DAY) == {'000001': ['', '', 1]}
    # Two Finnish texts with one English name look the same in English.
    pair = {'000001': pack(form='depottabletti'), '000002': pack(form='Depottabletti ')}
    assert [row[2:] for row in follow_forms(pair, [], DAY).values()] == [[1], [1]]
    assert follow_forms({'000001': pack(form='uusi muoto')}, [], DAY) == {'000001': ['uusi muoto', '']}


def two_records(old, now, **change):
    """A package with a record that left the market in 2022 and one that is on it, each with its form."""
    both = pack(form=old, **change)
    both['records'] = [{'market': '0', 'entry': '2019-12-01', 'exit': '2022-02-15'}, {'market': '1', 'entry': '2026-02-01', 'exit': ''}]
    both['products'].append(dict(both['products'][0], form=now))
    both['market'] = market_state(both['records'], DAY)
    return both


def test_a_record_that_left_the_market_does_not_hide_the_form_of_the_one_on_it():
    listed = [notice('000001')]
    said = lambda register: (follow_forms(register, listed, DAY)['000001'][:2], [[f['fi'], f['en']] for f in made(register, listed)[0]['N05AH04']['forms']])
    assert said({'000001': two_records('tabletti', 'depottabletti')}) == (DEPOT, [DEPOT])
    # In any order of the records.
    turned = two_records('tabletti', 'depottabletti')
    turned['records'].reverse()
    turned['products'].reverse()
    assert said({'000001': turned}) == (DEPOT, [DEPOT])
    # A record that does not tell whether it is on the market can be the one that is sold: the form stays unknown. So it does with two on the market, and with a form missing on one of them.
    for change in ({'market': None}, {'market': '1', 'exit': ''}):
        unsure = two_records('tabletti', 'depottabletti')
        unsure['records'][0].update(change)
        assert said({'000001': unsure}) == (['', ''], [['', '']]), change
    missing = two_records('', 'depottabletti')
    missing['records'][0].update(market='1', exit='')
    assert said({'000001': missing}) == (['', ''], [['', '']])


INJECTION = ('injektio-/infuusioneste, liuos', 'injektio/infuusioneste, liuos')


def test_two_spellings_of_one_form_are_one_heading_with_all_packages():
    hyphen, plain = INJECTION
    register = {'000001': pack(form=hyphen), '000002': pack(form=hyphen, strength='50 mg'), '000003': pack(form=plain), '000004': pack(form='injektioneste, liuos'), '000005': pack(form='infuusioneste, liuos')}
    page = made(register)[0]['N05AH04']
    # The spelling that most packages have, in both languages once. A solution for injection only, or for infusion only, is another form.
    assert sorted((f['fi'], f['en']) for f in page['forms']) == [('infuusioneste, liuos', 'Solution for infusion'), (hyphen, 'Solution for injection/infusion'), ('injektioneste, liuos', 'Solution for injection')]
    assert numbers(page)[:2] == [['000001', '000003'], ['000002']]
    # Two records on the market that differ only in the spelling do not disagree.
    both = two_records(plain, hyphen)
    both['records'][0].update(market='1', exit='')
    assert follow_forms({'000001': both}, [], DAY) == {'000001': [hyphen, 'Solution for injection/infusion']}
    # Without an English name only the same text is the same form.
    other = made({'000001': pack(form='uusi muoto'), '000002': pack(form='Uusi  muoto'), '000003': pack(form='uusi-muoto')})[0]['N05AH04']
    assert sorted(f['fi'].casefold() for f in other['forms']) == ['uusi muoto', 'uusi-muoto']


def test_only_forms_that_fimea_gives_one_english_name_share_one_here():
    # Fimea's own list of forms (scripts/fetch_critical.py). Forms with one English name are one heading, so two forms that Fimea names apart must not share a name in form_names.py.
    with (ROOT / 'data/critical/forms.csv').open(encoding='utf-8') as file:
        fimea = {' '.join(row['name_fi'].split()).casefold(): ' '.join(row['name_en'].split()).casefold() for row in csv.DictReader(file)}
    shared = {}
    for form in ENGLISH:
        shared.setdefault(english_form(form).casefold(), []).append(form)
    pairs = {name: forms for name, forms in shared.items() if len(forms) > 1}
    assert pairs and {name: forms for name, forms in pairs.items() if len({fimea[f] for f in forms}) > 1} == {}
    assert english_form('Rakeet entero-oraalisuspensiota varten, annospussi') != english_form('enterorakeet oraalisuspensiota varten, annospussi')


def test_an_older_name_of_a_form_has_the_english_name_of_fimea():
    with (ROOT / 'data/critical/forms.csv').open(encoding='utf-8') as file:
        rows = list(csv.DictReader(file))
    same = lambda text: ' '.join(text.split()).casefold()
    fimea = {}
    for row in rows:
        fimea.setdefault(same(row['name_fi']), set()).add(same(row['name_en']))
    # The list has "tipat" twice. The register gives it the number 175, "drops", and does not say that the drops are for the mouth.
    assert fimea['tipat'] == {'drops', 'oral drops'} and [same(row['name_en']) for row in rows if row['id'] == '175'] == ['drops']
    fimea['tipat'] = {'drops'}
    assert len(FIMEA) == 35 and {form: english for form, english in FIMEA.items() if fimea.get(form) != {same(english)}} == {}
    assert english_form('Mikstuura') == 'Oral liquid' and english_form('tipat') == 'Drops'
    assert english_form('uusi muoto') == '', 'a form that is in neither list keeps its Finnish text'


@pytest.mark.skipif(not BUILT, reason='the site is not built')
def test_a_form_without_an_english_name_is_not_in_the_list_of_fimea():
    with (ROOT / 'data/critical/forms.csv').open(encoding='utf-8') as file:
        fimea = {' '.join(row['name_fi'].split()).casefold() for row in csv.DictReader(file)}
    rows = [row for path in sorted((ROOT / 'site/p').glob('*.json')) for row in json.loads(path.read_text(encoding='utf-8'))['forms'].values()]
    assert rows and {row[0] for row in rows if row[0] and not row[1] and ' '.join(row[0].split()).casefold() in fimea} == set()


def test_a_package_that_only_a_notice_has_gets_its_form_from_the_notice():
    row = {'name': 'Ketipinor', 'strength': '25 mg', 'pack_label': {'en': '100 tablets', 'fi': '100 tablettia'}}
    gone, other = notice('000009', form='tabletti', **row), notice('000008', form='depottabletti', **row)
    assert follow_forms({}, [gone, other], DAY) == {'000009': ['tabletti', 'Tablet'], '000008': DEPOT}
    # It looks the same as a package of the register. Several notices of one package do not make it two.
    assert follow_forms({'000001': pack()}, [gone, gone], DAY) == {'000001': ['tabletti', 'Tablet', 1], '000009': ['tabletti', 'Tablet', 1]}
    assert follow_forms({'000001': pack(old=['000009'])}, [gone], DAY) == {'000001': ['tabletti', 'Tablet'], '000009': ['tabletti', 'Tablet']}
    assert follow_forms({}, [notice('000009', **row)], DAY) == {'000009': ['', '', 1]}


def test_in_the_built_files_packages_that_look_the_same_have_their_number_and_every_package_has_its_form():
    files, pages = sorted((ROOT / 'site/p').glob('*.json')), sorted((ROOT / 'site/a').glob('*.json'))
    if not files or not pages:
        pytest.skip('the site is not built')
    shards = [json.loads(path.read_text(encoding='utf-8')) for path in files]
    forms = {vnr: row for shard in shards for vnr, row in shard['forms'].items()}
    assert len(forms) > 1000 and not {vnr for shard in shards for vnr in shard['packs']} - set(forms)
    assert not {e['NordicArticleNumber'] for shard in shards for e in shard['events']} - set(forms)
    # The pages of the substances put the same packages under their form and strength.
    wrong = []
    for path in pages:
        for page in json.loads(path.read_text(encoding='utf-8'))['pages'].values():
            for form in page['forms']:
                for strength in form['strengths']:
                    same = Counter((p['name'].casefold(), *p['label']) for p in strength['packs'])
                    for p in strength['packs']:
                        row = forms[p['vnr']]
                        # A heading has the packages of every spelling of its form.
                        if (row[1] or row[0]).casefold() != (form['en'] or form['fi']).casefold() or len(row) == 2 and (not form['fi'] or same[(p['name'].casefold(), *p['label'])] > 1):
                            wrong.append((p['vnr'], row, form['fi'], p['name'], strength['strength']))
        for page in json.loads(path.read_text(encoding='utf-8'))['pages'].values():
            medicine, seen = 0, set()
            for form in page['forms']:
                medicine += 'of' in form
                key = (medicine, (form['en'] or form['fi']).casefold())
                assert key not in seen, f'{page["en"]}: the heading {key[1]} twice for one medicine'
                seen.add(key)
    assert not wrong, wrong[:5]
    for vnr, form in {'386574': DEPOT, '180996': FILM, '010168': [*FILM, 1], '067587': [*FILM, 1]}.items():
        assert vnr not in forms or forms[vnr] == form
