"""Research page data (scripts/research.py): the three questions on small fixtures with their traps, the missing-field case, the guard
that withholds the file, and the words of the strings."""
import io
import json
import re
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import kanta
import research
from build import end_date_changes, events, group_key
from changes import week_summary
from history_cards import counted_changes
from pages import PAGES, render_pages
from research import back_within, differences, kaplan_meier, listing_periods, publish_research, question_a, question_b, question_c, question_d, question_e, question_f, question_g, strength_signature, strengths_differ

ROOT = Path(__file__).resolve().parents[1]


# ---- Strength text
@pytest.mark.parametrize('a, b', [('50 mg', '50mg'), ('0,5 mg/ml', '0.5mg/ml'), ('0,5 mg/ml', '0,50 mg/ml'), ('1 g', '1000 mg'), ('500 mikrog', '0,5 mg'),
                                  ('100 000 IU', '100000 IU'), ('20/12,5 mg', '20 / 12,5 mg'), ('1 MG', '1 mg'), ('15 000 KY', '15000 IU'), ('1200 mg / 800 KY', '1200 mg / 800 IU')])
def test_the_same_strength_written_another_way_is_the_same(a, b):
    assert strength_signature(a) == strength_signature(b) and not strengths_differ(a, b)


@pytest.mark.parametrize('a, b', [('50 mg', '5 mg'), ('0,5 mg/ml', '5 mg/ml'), ('500 mg', '1 g'), ('50 mikrog/g', '50 mg/g'), ('20/12,5 mg', '20/25 mg'), ('0,1 %', '1 %'), ('10 mg/ml', '20 mg/ml')])
def test_clearly_different_strengths(a, b):
    assert strengths_differ(a, b) and strengths_differ(b, a)


@pytest.mark.parametrize('a, b', [('20 mg/ml', '20 mg/g'), ('50 mg/5 ml', '10 mg/ml'), ('50 mg/5 ml', '100 mg/10 ml'), ('25 mg/g+25 mg/g', '25/25 mg/g'), ('50 U', '50 Allergan-yksikköä'),
                                  ('1 mg/annos', '1 mg/suihke'), ('2 %', '20 mg/g'), ('', '50 mg'), ('15000 IU', '15000 KY')])
def test_when_unsure_the_strengths_are_not_called_different(a, b):
    assert not strengths_differ(a, b) and not strengths_differ(b, a)


# ---- a
def med(substances=('1',), strength='50 mg', form='10', human=True, atc='N05AH04', fi=('ketiapiini',)):
    return {'substances': tuple(substances), 'substance_fi': list(fi), 'strength': strength, 'form': form, 'human': human, 'atc': atc}


def notice(vnr, valid='K', end='2027-01-01', atc='N05AH04', group='', **more):
    return dict({'NordicArticleNumber': vnr, 'Valid': valid, 'EndingDate': end, 'DateOfTheNotification': '2026-11-01', 'UnavailableFrom': '2026-11-01', 'Company': 'Firma',
                 'name': 'Tuote ' + vnr, 'substances': 'Quetiapine fumarate', 'strength': '50 mg', 'form': 'depottabletti', 'atc': atc, 'substitution_group': group}, **more)


def packs(**markets):
    return {v.lstrip('v'): record(m) for v, m in markets.items()}


def record(market='yes', old=(), **product):
    """A register record; with no `product` it says nothing the register search can use (the Kanta search is tested on its own)."""
    return {'market': market, 'old': set(old), 'products': [dict({'substances': ['Testine'], 'atc': 'A01AA01', 'form': 'x', 'form_id': '', 'strength': '', 'human': True, 'group': ''}, **product)] if product else []}


def ask(current, medicines, register=None, members=None):
    register = register if register is not None else {v: record() for v in medicines}
    return question_a(current, register, members or {}, medicines)


def test_a_medicine_counts_when_no_other_pack_of_it_is_off_the_list():
    found = ask([notice('1', end='2027-02-01'), notice('2', end='2027-01-01')], {'1': med(), '2': med(strength='50mg')})
    assert (found['count'], found['total']) == (1, 1)
    assert found['rows'] == [{'vnr': '2', 'name': {'fi': 'Ketiapiini', 'en': 'Quetiapine'}, 'strength': '50 mg', 'form': 'depottabletti', 'packs': 2, 'end': '2027-01-01'}]
    # A pack of the same medicine off the list and on the market: not counted.
    assert ask([notice('1')], {'1': med(), '2': med(strength='50mg')})['count'] == 0
    # The same pack when the register says it is not on the market: counted.
    assert ask([notice('1')], {'1': med(), '2': med()}, packs(v1='yes', v2='no'))['count'] == 1


@pytest.mark.parametrize('other', [med(strength='100 mg'), med(form='11'), med(substances=('2',), atc='N05AH03'), med(human=False)])
def test_another_strength_form_substance_or_an_animal_medicine_is_not_the_same_medicine(other):
    assert ask([notice('1')], {'1': med(), '2': other})['count'] == 1


@pytest.mark.parametrize('other', [med(strength='50 mg/ml'), med(strength=''), med(form=''), med(substances=('9',)), med(substances=(), atc=''), med(human=None)])
def test_when_the_data_does_not_tell_it_may_be_another_pack(other):
    assert ask([notice('1')], {'1': med(), '2': other})['count'] == 0


def test_a_pack_that_the_register_does_not_know_or_cannot_place_may_be_another_pack():
    medicines = {'1': med(), '2': med()}
    assert ask([notice('1')], medicines, packs(v1='yes'))['count'] == 0
    assert ask([notice('1')], medicines, packs(v1='yes', v2=None))['count'] == 0


def test_an_upcoming_notice_disqualifies_a_pack_as_the_other_pack_and_does_not_count_alone():
    medicines = {'1': med(), '2': med()}
    assert ask([notice('1'), notice('2', valid='E')], medicines)['count'] == 1
    assert ask([notice('2', valid='E')], {'2': med()}) == {'count': 0, 'total': 0, 'rows': []}


def test_a_record_without_a_vnr_does_not_decide_for_its_old_number():
    register = {'1': record(), '#3': record('no', old={'2'})}
    assert question_a([notice('1')], register, {}, {'1': med(), '2': med()})['count'] == 0


def test_only_a_checked_old_number_makes_a_pack_the_listed_one():
    """build.register puts `package_vnr` on a notice only when the old number and the current number name one register record."""
    register = {'2': record(old={'1'})}
    assert question_a([notice('1', package_vnr='2')], register, {}, {'1': med(), '2': med()})['count'] == 1     # checked: the same package
    assert question_a([notice('2', package_vnr='2', package_aliases=['1'])], register, {}, {'1': med(), '2': med()})['count'] == 1    # the listed one is the current number; its checked old number is the same package
    assert question_a([notice('2', package_vnr='2')], {'2': record(old={'1'})}, {}, {'1': med(), '2': med()})['count'] == 0       # an old number that is not checked may be a pack of its own
    assert question_a([notice('1', current_vnr='2')], register, {}, {'1': med(), '2': med()})['count'] == 0      # only named by the register: another pack
    assert question_a([notice('1')], register, {}, {'1': med(), '2': med()})['count'] == 0


def test_a_register_pack_that_claims_the_listed_number_as_an_old_one_is_another_pack_until_checked():
    claim = record(old=('1',), **SAME)
    medicines = {'1': med()}
    assert ask([notice('1')], medicines, {'1': record(), '8': claim})['count'] == 0
    assert ask([notice('1', package_vnr='8')], medicines, {'1': record(), '8': claim})['count'] == 1


def test_a_notice_that_lost_its_fields_to_a_disagreement_still_finds_the_pack():
    bare = {k: v for k, v in notice('1').items() if k not in ('substances', 'atc', 'strength', 'form', 'name')}
    own = record(**dict(SAME, substances=['Quetiapine']))
    other = (notice('9', atc='A01AA01'), med(substances=('9',), atc='A01AA01', form='11'))     # a notice that has its ATC code, as the others do
    both = lambda register: question_a([bare, other[0]], register, {}, {'1': med(), '9': other[1]})['rows']
    assert both({'1': own, '9': record(), '8': record(**SAME)}) == []
    assert [r['vnr'] for r in both({'1': own, '9': record(), '8': record(**dict(SAME, strength='100 mg'))})] == ['1', '9']


def test_an_unresolved_substitution_group_withholds_the_claim():
    members = {'0007': [{'vnr': '3', 'old': set()}]}
    medicines = {'1': med()}
    assert ask([notice('1', substitution_group=None)], medicines, {'1': record(), '3': record('no')}, members)['count'] == 0   # unknown, whatever the members say
    assert ask([notice('1', group='')], medicines, {'1': record(), '3': record('no')}, members)['count'] == 1                    # the register gives no group


def test_every_possible_group_of_the_number_is_checked():
    members = {'0007': [{'vnr': '3', 'old': set()}], '0008': [{'vnr': '4', 'old': set()}]}
    own = record(**dict(SAME, group='0008'))
    medicines = {'1': med()}
    free_in_other = {'1': own, '3': record('no'), '4': record('yes')}
    assert ask([notice('1', group='0007')], medicines, free_in_other, members)['count'] == 0
    assert ask([notice('1', group='0007')], medicines, dict(free_in_other, **{'4': record('no')}), members)['count'] == 1
    assert ask([notice('1', group='0007')], medicines, dict(free_in_other, **{'3': record('yes'), '4': record('no')}), members)['count'] == 0


def test_a_free_package_of_the_substitution_group_disqualifies():
    members = {'0007': [{'vnr': '1', 'old': set()}, {'vnr': '3', 'old': set()}]}
    free = {'1': med(), '3': med(substances=('5',), atc='A01AA01')}
    assert ask([notice('1', group='0007')], free, members=members)['count'] == 0
    assert ask([notice('1', group='0007')], free, packs(v1='yes', v3='no'), members)['count'] == 1


def test_veterinary_and_unclear_listed_packages_are_left_out_of_the_count_and_the_total():
    current = [notice('1', atc='QN05'), notice('2'), notice('3'), notice('4')]
    medicines = {'1': med(), '2': med(strength=''), '3': med(human=None)}
    medicines['1'] = med(atc='QN05')
    assert question_a(current, {}, {}, medicines) == {'count': 0, 'total': 0, 'rows': []}


# ---- a: other packs that only the Fimea register has
SAME = {'substances': ['Quetiapine'], 'atc': 'N05AH04', 'form': 'depottabletti', 'strength': '50 mg'}


def with_register_only(**product):
    """One listed medicine, and a marketed pack in the register that Kanta does not have."""
    return ask([notice('1')], {'1': med()}, {'1': record(), '8': record(**dict(SAME, **product))})['count']


def test_a_marketed_pack_that_only_the_register_has_is_another_pack():
    assert with_register_only() == 0
    assert with_register_only(substances=['Quetiapine hemifumarate'], atc='') == 0       # a salt is the same substance
    assert ask([notice('1')], {'1': med()}, {'1': record(), '#4': record(**SAME)})['count'] == 0       # also without a VNR
    assert ask([notice('1')], {'1': med()}, {'1': record(), '8': record('no', **SAME)})['count'] == 1    # not on the market
    assert ask([notice('1'), notice('8', valid='E')], {'1': med(), '8': med()}, {'1': record(), '8': record(**SAME)})['count'] == 1     # on the list


@pytest.mark.parametrize('product', [{'strength': '100 mg'}, {'form': 'tabletti'}, {'substances': ['Olanzapine'], 'atc': 'N05AH03'}, {'human': False}])
def test_a_register_pack_of_another_medicine_does_not_count(product):
    assert with_register_only(**product) == 1


@pytest.mark.parametrize('product', [{'strength': ''}, {'strength': '50 mg/ml'}, {'form': ''}, {'substances': [], 'atc': ''}, {'substances': ['Quetiapine'], 'atc': ''},
                                     {'atc': 'N05AH99'}, {'human': None}])
def test_an_ambiguous_register_match_counts_as_another_pack(product):
    assert with_register_only(**product) == 0


# The Dercutane case: a marketed capsule that only the register has, with fields missing or written another way.
CAPSULE = {'substances': ('1',), 'substance_fi': ['isotretinoiini'], 'strength': '20 mg', 'form': '251', 'human': True, 'atc': 'D10BA01'}


def dercutane(**product):
    listed = notice('1', atc='D10BA01', substances='Isotretinoin', strength='20 mg', form='kapseli, pehmeä')
    own = {'substances': ['Isotretinoin'], 'atc': 'D10BA01', 'form': 'kapseli, pehmeä', 'form_id': '251', 'strength': '20 mg'}
    register = {'1': record(**own), '838112': record(**dict(own, **product))}
    return question_a([listed], register, {}, {'1': CAPSULE})['count']


@pytest.mark.parametrize('product', [
    {},
    {'substances': [], 'atc': ''}, {'substances': []}, {'atc': ''},
    {'substances': [], 'atc': '', 'strength': ''}, {'strength': ''},
    {'strength': '20 mg per capsule'}, {'strength': '20 mg/kapseli'}, {'substances': [], 'atc': '', 'strength': '20 mg / kapseli, pehmeä'},
    {'form': 'Kapseli,  Pehmeä', 'form_id': ''}, {'form': 'KAPSELI , PEHMEÄ', 'form_id': '999'}, {'form': 'muu nimi'}, {'form': '', 'form_id': ''},
])
def test_unknown_or_partial_identity_is_a_possible_match(product):
    assert dercutane(**product) == 0


@pytest.mark.parametrize('product', [
    {'substances': [], 'atc': '', 'strength': '10 mg'}, {'substances': [], 'atc': '', 'strength': '40 mg/kapseli'},
    {'substances': [], 'atc': '', 'form': 'tabletti', 'form_id': '1'},
    {'substances': ['Muu'], 'atc': 'A01AA01'},
    {'substances': [], 'atc': '', 'strength': '6 D-potenssia'}, {'atc': '', 'strength': 'D6'}, {'substances': [], 'atc': '', 'strength': 'C30'},
    {'atc': '', 'strength': 'D6, D4, C30, M, CM, LM I-VI'},
])
def test_a_surely_different_or_homeopathic_record_is_no_match(product):
    assert dercutane(**product) == 1


def test_per_unit_wording_is_the_same_strength():
    for text in ('20 mg per capsule', '20 mg/kapseli', '20mg / kapseli', '20 mg per kapsel'):
        assert strength_signature(text) == strength_signature('20 mg'), text
    for text in ('20 mg/ml', '20 mg/annos', '20 mg/24 h'):
        assert strength_signature(text) != strength_signature('20 mg'), text


def test_the_sign_of_homeopathy_is_the_potency_and_nothing_else():
    assert all(research.is_homeopathic(x) for x in ('D6', 'C30', 'd 12', '6 D-potenssia', 'D4, D4, D8', 'D4, D6, M, CM'))
    assert not any(research.is_homeopathic(x) for x in ('', '20 mg', '800 IU', '50, 30, 20', 'M', 'CM', 'D-vitamiini', 'D3 800 IU'))


def test_the_atc_of_kanta_must_be_that_of_the_register():
    with pytest.raises(ValueError, match='ATC code'):
        ask([notice('1')], {'1': med(atc='A01AA01')})
    with pytest.raises(ValueError, match='ATC code'):
        ask([notice('1')], {'1': med(atc='')})


def test_the_register_gives_the_identity_of_every_package(tmp_path):
    import build
    path = tmp_path / 'register.xml'
    path.write_text('<r><Laakevalmiste id="P"><Kauppanimi>N</Kauppanimi><ATC-koodi id="D10BA01"/><Vahvuus>20 mg</Vahvuus><Laakemuoto id="1" value="kapseli, pehmeä"/><HUM>1</HUM></Laakevalmiste>'
                    '<Laakeaine id="S"><VaikuttavaAine><Aine value="Isotretinoin"/></VaikuttavaAine></Laakeaine>'
                    '<Pakkaus Laakevalmiste-ref="P"><VNR-numero>838112</VNR-numero><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo><Pakkaus_Laakeaine Laakeaine-ref="S"/></Pakkaus>'
                    '<Pakkaus Laakevalmiste-ref="P"><Kaupanolo><Kaupan>0</Kaupan></Kaupanolo><Pakkaus_Laakeaine Laakeaine-ref="S"/></Pakkaus></r>', encoding='utf-8')
    found = {}
    build.register(path, set(), packs=found, day='2026-12-05')
    identity = {'substances': ['Isotretinoin'], 'atc': 'D10BA01', 'form': 'kapseli, pehmeä', 'form_id': '1', 'strength': '20 mg', 'human': True, 'group': '',
                'name': 'N', 'atc_name': '', 'eu_flag': '', 'splitting': None, 'label': {'en': '', 'fi': ''}, 'free': False}
    assert found['838112'] == {'old': set(), 'market': 'yes', 'records': [{'market': '1', 'entry': None, 'exit': None}], 'products': [identity]}
    assert [r['market'] for k, r in found.items() if k.startswith('#')] == ['no']


def test_the_register_tells_for_each_record_whether_it_is_an_available_alternative(tmp_path):
    import build
    path = tmp_path / 'register.xml'
    record = lambda vnr, market='1', flag='<Saatavuushairio>0</Saatavuushairio>': (
        f'<Pakkaus Laakevalmiste-ref="P"><VNR-numero>{vnr}</VNR-numero><Kaupanolo><Kaupan>{market}</Kaupan><Kauppaantulopaiva>2020-01-01</Kauppaantulopaiva></Kaupanolo>'
        f'<SaatavuushairioTiedot>{flag}</SaatavuushairioTiedot></Pakkaus>')
    path.write_text('<r><Laakevalmiste id="P"><Kauppanimi>N</Kauppanimi><ATC-koodi id="D10BA01"/><HUM>1</HUM><EUKriittinenValmiste>1</EUKriittinenValmiste></Laakevalmiste>'
                    + record('000001') + record('000002') + record('000003', market='0') + record('000004', flag='') + record('000004') + '</r>', encoding='utf-8')
    found = {}
    build.register(path, set(), current_shortages={'000002'}, packs=found, day='2026-12-05')
    # On the shortage list, not on the market, or without a shortage flag: not an alternative. Each record of a number has its own answer.
    assert {vnr: [p['free'] for p in r['products']] for vnr, r in found.items()} == {'000001': [True], '000002': [False], '000003': [False], '000004': [False, True]}
    assert found['000001']['products'][0]['eu_flag'] == '1'


# ---- Rows without a register strength
def test_a_row_takes_the_strength_of_the_package_where_the_register_gives_none():
    current = [notice('1', strength=''), notice('2', strength='')]
    found = ask(current, {'1': med(strength='1 g'), '2': med(strength='2 g')})
    assert [r['strength'] for r in found['rows']] == ['1 g', '2 g']


def test_a_package_of_unknown_strength_is_counted_but_has_no_row():
    es, snapshots, history = week()
    for e in es:
        e['strength'] = '' if e['NordicArticleNumber'] in ('4', '2') else e['strength']
    found = question_c(es, snapshots, history, {})
    assert (found['new'], found['new_unlisted'], found['left'], found['left_unlisted']) == (4, 1, 3, 2)
    assert all(r['strength'] for r in found['new_rows'] + found['left_rows'])
    assert sum(r['packs'] for r in found['new_rows']) == 3 and sum(r['packs'] for r in found['left_rows']) == 1
    filled = question_c(es, snapshots, history, {'4': med(strength='7 mg')})
    assert filled['new_unlisted'] == 0 and '7 mg' in [r['strength'] for r in filled['new_rows']]


# ---- Missing fields
def release_zip(packages=20, **missing):
    """A small Kanta zip; `missing` names how many packages lack a field."""
    body = ''
    for i in range(packages):
        has = lambda field: i >= missing.get(field, 0)
        body += ('<Laakepakkaus><Yksilointitiedot><TunnuksenTyyppi>1</TunnuksenTyyppi>'
                 f'<Yksilointitunnus>{i:06d}</Yksilointitunnus><VaikuttavaAine>' + ('<Laakeaine nro="7" suomeksi="aine"/>' if has('substances') else '') + '</VaikuttavaAine>'
                 + ('<Vahvuus>50 mg</Vahvuus>' if has('strength') else '') + ('<Laakemuoto koodi="10"/>' if has('form') else '') + '</Yksilointitiedot>'
                 '<MuutTiedot>' + ('<LaakeKohde hum="1"/>' if has('human') else '') + ('<ATC koodi="N05AH04"/>' if has('atc') else '<ATC koodi="??"/>') + '</MuutTiedot></Laakepakkaus>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr('a.xml', f'<Laaketietokanta xmlns="http://www.kanta.fi/skeemat/laaketietokanta/2022">{body}</Laaketietokanta>')
    return out.getvalue()


def test_kanta_medicine_fields_and_the_missing_field_case():
    found = kanta.medicines(release_zip(strength=1))
    assert found['000001'] == {'substances': ('7',), 'substance_fi': ['aine'], 'strength': '50 mg', 'form': '10', 'human': True, 'atc': 'N05AH04'}
    assert found['000000']['strength'] == ''
    for field in kanta.MEDICINE_FIELDS:
        name = 'substances' if field == 'substance_fi' else field
        with pytest.raises(ValueError, match='filled for only'):
            kanta.medicines(release_zip(**{name: 5}))


def test_a_group_code_is_kept_but_does_not_count_as_a_full_atc():
    data = release_zip()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read('a.xml').decode('utf-8')
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr('a.xml', xml.replace('koodi="N05AH04"', 'koodi="N05A"'))
    with pytest.raises(ValueError, match='atc is filled for only 0'):
        kanta.medicines(out.getvalue())


def test_the_saved_releases_of_the_repository_have_the_fields():
    entry = max((e for e in kanta.manifest(kanta.FOLDER).values() if e['status'] == 'ok'), key=lambda e: e['valid_from'])
    found = kanta.medicines((kanta.FOLDER / entry['file']).read_bytes())
    assert len(found) == entry['packages']


# ---- b
def days_from(first, n):
    return [(date.fromisoformat(first) + timedelta(days=i)).isoformat() for i in range(n)]


def captures(spans, first='2026-09-01', n=80):
    """Daily captures; `spans` is {vnr: (estimate, [days on the list as offsets])}."""
    days = days_from(first, n)
    out = [(d, []) for d in days]
    for vnr, (estimate, listed) in spans.items():
        for i in listed:
            out[i][1].append({'NordicArticleNumber': vnr, 'Valid': 'K', 'UnavailableFrom': first, 'EndingDate': estimate, 'DateOfTheNotification': first, 'Company': 'Salainen Oy'})
    return out


def test_an_absence_of_seven_days_is_one_period_and_of_eight_is_two():
    found = listing_periods(captures({'a': ('2026-09-30', [0, 1, 8]), 'b': ('2026-09-30', [0, 1, 9])}, n=12))
    assert found == [('a', [0, 1, 8]), ('b', [0, 1]), ('b', [9])]


def test_the_outcomes_of_the_end_dates_and_no_company_anywhere():
    day = days_from('2026-09-01', 80)
    spans = {}
    for i in range(30):      # left the day after the estimate: within, and only after the date
        spans[f'w{i}'] = (day[20], range(0, 22))
    for i in range(10):      # left two days before the estimate: within
        spans[f'x{i}'] = (day[20], range(0, 18))
    for i in range(12):      # still listed at the last capture: later
        spans[f'l{i}'] = (day[20], range(0, 80))
    for i in range(8):       # left 30 days before the estimate: earlier
        spans[f'e{i}'] = (day[40], range(0, 10))
    spans['moved'] = (day[20], range(0, 5))
    snapshots = captures(spans)
    snapshots[3][1][-1] = dict(snapshots[3][1][-1], EndingDate=day[70])      # a later estimate does not replace the first one
    spans_not_counted = {'due-soon': (day[70], range(0, 10)), 'past-at-first-sight': (day[0], range(5, 10))}
    for d, rows in captures(spans_not_counted):
        dict(snapshots)[d].extend(rows)
    found = question_b(snapshots)
    assert found == {'n': 61, 'uncertain': 0, 'from': day[20], 'to': day[40], 'first_capture': day[0], 'last_capture': day[79],
                     'within': 40, 'within_after': 30, 'later': 12, 'later_listed': 12, 'earlier': 9, 'median_late': 59}
    assert 'Salainen' not in json.dumps(found)


@pytest.mark.parametrize('days_before_last, outcome', [(14, 'later'), (15, 'later'), (20, 'later')])
def test_a_package_still_listed_at_the_cutoff_is_never_on_time(days_before_last, outcome):
    """First estimated 14 days before the latest capture, then extended: still listed there, so it did not leave near the date."""
    day = days_from('2026-09-01', 40)
    estimate = day[39 - days_before_last]
    spans = {str(i): (estimate, range(0, 40)) for i in range(research.MIN_CASES)}
    snapshots = captures(spans, n=40)
    snapshots[-1] = (day[39], [dict(r, EndingDate='2027-06-01') for r in snapshots[-1][1]])
    found = question_b(snapshots)
    assert (found[outcome], found['within'], found['later_listed'], found['median_late']) == (research.MIN_CASES, 0, research.MIN_CASES, days_before_last)


def test_a_package_gone_fourteen_days_after_its_date_is_on_time():
    day = days_from('2026-09-01', 40)
    found = question_b(captures({str(i): (day[10], range(0, 24)) for i in range(research.MIN_CASES)}, n=40))
    assert (found['within'], found['later']) == (research.MIN_CASES, 0)


def test_a_package_that_left_between_two_captures_counts_only_when_all_its_days_have_one_outcome():
    """The estimate is offset 15, and the list was saved up to offset 22 and again on offset 35 (the case of 16 September, 23 September and 6 October 2026)."""
    day = days_from('2026-09-01', 80)
    sure = {f's{i}': (day[10], range(0, 11)) for i in range(research.MIN_CASES)}
    def found(estimate, listed, first_without):
        spans = dict(sure, x=(day[estimate], range(0, listed + 1)))
        return question_b([s for i, s in enumerate(captures(spans)) if not listed < i < first_without])
    unsure = found(15, 22, 35)                                   # 8 to 20 days late
    assert (unsure['n'], unsure['uncertain'], unsure['within'], unsure['later'], unsure['to']) == (50, 1, 50, 0, day[10])
    for estimate, listed, first_without, outcome in ((15, 22, 29, 'within'), (15, 22, 30, None), (15, 28, 35, None), (15, 29, 35, 'later'),
                                                     (40, 12, 25, 'earlier'), (40, 12, 26, None), (40, 25, 27, 'within')):
        b = found(estimate, listed, first_without)
        assert (b['n'], b['uncertain']) == ((51, 0) if outcome else (50, 1)), (estimate, listed, first_without)
        assert outcome is None or b[outcome] == (51 if outcome == 'within' else 1)
        assert b['within'] + b['later'] + b['earlier'] == b['n']
    assert found(15, 29, 35)['median_late'] == 15                # the least that it can be late
    assert found(20, 18, 21)['within_after'] == found(20, 18, 20)['within_after'] == 50      # it may have left on the date itself
    assert found(20, 20, 23)['within_after'] == 51


def test_b_uses_the_captures_after_the_last_long_gap_and_needs_enough_periods():
    old = [('2024-11-18', captures({'z': ('2024-12-01', [0])}, first='2024-11-18', n=1)[0][1])]
    spans = {str(i): ('2026-09-10', range(0, 12)) for i in range(research.MIN_CASES)}
    found = question_b(old + captures(spans))
    assert (found['n'], found['first_capture']) == (research.MIN_CASES, '2026-09-01')
    assert question_b(old + captures(dict(list(spans.items())[1:]))) is None


# ---- d
def with_events(snapshots, groups=None, **more):
    """The events of the captures, each with its ATC main group taken from `groups` ({vnr prefix: letter})."""
    es, _ = events(snapshots)
    for e in es:
        letter = next((g for prefix, g in (groups or {}).items() if e['NordicArticleNumber'].startswith(prefix)), 'N')
        e.update(dict({'atc': letter + '01AA01', 'name': 'Tuote', 'substances': 'Testine', 'strength': '5 mg', 'form': 'tabletti'}, **more))
    return es


def shortages(prefix, ended_after, n, listed=None):
    """n packages that are listed from day 0: `ended_after` days (they leave), or throughout when None."""
    return {f'{prefix}{i:04d}': ('2026-12-01', range(0, 80 if ended_after is None else ended_after)) for i in range(n)}


def test_kaplan_meier_keeps_the_shortages_that_are_still_going():
    assert kaplan_meier([(0, 10, True), (0, 20, True), (0, 30, False)])[0] == 20
    # Taking only the ended ones would give 10; with 70 of 100 still going, half of them have not ended at 10 days and there is no median.
    assert kaplan_meier([(0, 10, True)] * 30 + [(0, 10, False)] * 70)[0] is None
    assert kaplan_meier([(0, 10, True)] * 60 + [(0, 10, False)] * 40)[0] == 10
    # A shortage that began before the archive is at risk only from the age it had at the first capture.
    assert kaplan_meier([(100, 105, True), (0, 10, True), (0, 20, True)])[0] == 10
    assert kaplan_meier([(0, 105, True), (0, 10, True), (0, 20, True)])[0] == 20      # counted from its first day it would pull the median up
    assert kaplan_meier([]) == (None, None, None)


def test_the_range_of_the_median_is_known_only_where_the_curve_gets_that_far():
    median, lower, upper = kaplan_meier([(0, t, True) for t in range(1, 101)])
    assert median == 50 and lower < median < upper
    assert kaplan_meier([(0, 10, True)] * 3 + [(0, 50, False)]) == (10, 10, None)


def test_d_counts_the_ongoing_shortages_as_running_and_leaves_out_small_and_empty_groups():
    spans = dict(shortages('1', 10, 100), **shortages('2', None, 40), **shortages('3', 10, 20), **shortages('4', None, 80), **shortages('5', 10, 5), **shortages('6', 10, 40), **shortages('7', None, 40))
    groups = {'1': 'N', '2': 'N', '3': 'C', '4': 'C', '5': 'A', '6': 'Q', '7': '-'}
    snapshots = captures(spans)
    found = question_d(snapshots, with_events(snapshots, groups))
    assert (found['median'], found['periods'], found['ended']) == (10, 245, 125)
    assert found['listed_age'] == 79       # the age of the shortages still on the list at the latest capture
    # N: 100 of 140 ended: median 10. C: 20 of 100 ended: the curve stays above one half, no median, no row. A: 5 ended: too few. Q and no group are not here.
    assert [(g['code'], g['median'], g['periods'], g['listed']) for g in found['groups']] == [('N', 10, 140, 40)]
    assert (found['first_capture'], found['last_capture']) == ('2026-09-01', '2026-11-19')


def test_d_groups_come_in_the_order_of_their_code_not_by_length():
    spans = dict(shortages('1', 30, 60), **shortages('2', 5, 60), **shortages('3', 15, 60))
    snapshots = captures(spans)
    found = question_d(snapshots, with_events(snapshots, {'1': 'R', '2': 'C', '3': 'J'}))
    assert [(g['code'], g['median']) for g in found['groups']] == [('C', 5), ('J', 15), ('R', 30)]


def test_d_takes_a_short_absence_as_one_shortage_and_a_longer_one_as_two():
    days = range(0, 80)
    spans = {f'1{i:04d}': ('2026-12-01', [d for d in days if d < 10 or d >= 15]) for i in range(60)}            # away 5 days: one, still going
    merged = captures(dict(spans, **shortages('2', 10, 40), **shortages('3', 5, 40)))
    found = question_d(merged, with_events(merged))
    assert (found['periods'], found['ended']) == (140, 80)
    spans = {f'1{i:04d}': ('2026-12-01', [d for d in days if d < 10 or d >= 25]) for i in range(60)}            # away 15 days: two, one ended
    again = captures(dict(spans, **shortages('2', 10, 40), **shortages('3', 5, 40)))
    assert question_d(again, with_events(again))['periods'] == 200


def test_d_is_left_out_with_too_few_ended_shortages():
    snapshots = captures(shortages('1', None, 80))
    assert question_d(snapshots, with_events(snapshots)) is None
    snapshots = captures(dict(shortages('1', 10, 20), **shortages('2', None, 5)))
    assert question_d(snapshots, with_events(snapshots)) is None


# ---- e
def test_e_counts_packages_with_two_periods_and_not_a_short_absence():
    days = list(range(0, 60))
    spans = {'000001': ('2026-12-01', [d for d in days if d < 10 or d >= 16]),         # away 6 days (10 to 15): one period
             '000002': ('2026-12-01', [d for d in days if d < 10 or d >= 18]),         # away 8 days (10 to 17): two periods
             '000003': ('2026-12-01', [d for d in days if d < 10 or 25 <= d < 30 or d >= 40]),   # three periods, listed again now
             '000004': ('2026-12-01', [d for d in days if d < 10 or 25 <= d < 30]),    # two periods, off the list now
             '000005': ('2026-12-01', days)}
    snapshots = captures(spans, n=60)
    found = question_e(snapshots, with_events(snapshots), {})
    assert (found['count'], found['now'], found['days']) == (3, 2, 59)
    assert [(r['times'], r['now'], r['packs']) for r in found['rows']] == [(3, True, 1), (2, True, 1), (2, False, 1)]
    assert found['median_away'] == 15 and found['unlisted'] == 0       # the longest absence of each package: 8, 15 and 15 days
    assert (found['first_capture'], found['last_capture']) == ('2026-09-01', '2026-10-30')


@pytest.mark.parametrize('absent, periods', [(6, 1), (7, 1), (8, 2), (9, 2)])
def test_an_observed_absence_of_seven_days_is_not_a_return_and_eight_is(absent, periods):
    """Missing from `absent` daily captures in a row: the captures that list the package are `absent + 1` days apart."""
    spans = {'000001': ('2026-12-01', [d for d in range(60) if d < 10 or d >= 10 + absent])}
    snapshots = captures(spans, n=60)
    assert len(research.listing_periods(captures(spans, n=60), observed=True)) == periods
    found = question_e(snapshots + [], with_events(snapshots), {})
    assert found['count'] == (1 if periods == 2 else 0)
    # Question b keeps its rule: the interval between the captures, not the days missing.
    assert len(research.listing_periods(snapshots)) == (1 if absent <= 6 else 2)


def test_d_counts_a_package_missing_for_seven_days_as_one_shortage_and_for_eight_as_two():
    for absent, periods in ((7, 60 + 80), (8, 60 + 80 + 60)):
        spans = dict({f'1{i:04d}': ('2026-12-01', [d for d in range(80) if d < 10 or d >= 10 + absent]) for i in range(60)}, **shortages('2', 10, 40), **shortages('3', 5, 40))
        snapshots = captures(spans)
        assert question_d(snapshots, with_events(snapshots))['periods'] == periods


def test_e_takes_one_longest_absence_for_each_package_then_the_median():
    spans = {'000001': ('2026-12-01', [d for d in range(60) if d < 5 or 20 <= d < 25 or 26 <= d < 28 or d >= 50]),    # absent 14, 1, 22 days: the longest is 22
             '000002': ('2026-12-01', [d for d in range(60) if d < 5 or d >= 15]),                                 # absent 9 days
             '000003': ('2026-12-01', [d for d in range(60) if d < 5 or d >= 35])}                                 # absent 29 days
    snapshots = captures(spans, n=60)
    found = question_e(snapshots, with_events(snapshots), {})
    assert found['count'] == 3 and found['median_away'] == 22      # the median of 22, 9 and 29; all gaps together would give 14


def test_e_joins_the_packages_of_one_medicine_and_leaves_a_row_out_when_the_strength_is_unknown():
    spans = {f'00000{i}': ('2026-12-01', [d for d in range(60) if d < 10 or d >= 30]) for i in range(1, 5)}
    snapshots = captures(spans, n=60)
    es = with_events(snapshots)
    for e in es:
        e['strength'] = '' if e['NordicArticleNumber'] == '000001' else e['strength']
    found = question_e(snapshots, es, {})
    assert (found['count'], found['unlisted'], [r['packs'] for r in found['rows']]) == (4, 1, [3])


def back(spans, n=60, others=50):
    """back_within of packages listed on the offsets of `spans`, plus `others` packages that leave on offset 1 for good."""
    quiet = {f'9{i:05d}': ('2026-12-01', range(1)) for i in range(others)}
    return back_within(captures(dict({v: ('2026-12-01', listed) for v, listed in spans.items()}, **quiet), n=n))


@pytest.mark.parametrize('returns, counted', [(11, 1), (20, 1), (40, 1), (41, 0)])
def test_back_within_30_days_of_the_first_capture_without_the_package(returns, counted):
    found = back({'000001': [d for d in range(60) if d < 10 or d >= returns]})
    assert (found['left'], found['back'], found['days']) == (51, counted, 30)


def test_back_counts_only_what_30_days_of_captures_follow():
    # 60 captures, offsets 0 to 59: a package gone on offset 29 is followed for 30 days, one gone on offset 30 is not.
    assert back({'000001': range(29)})['left'] == 51 and back({'000001': range(30)})['left'] == 50
    # Back at once, but it left too late to count.
    assert back({'000001': [d for d in range(60) if d != 40]})['left'] == 50


def test_back_counts_each_time_a_package_leaves():
    found = back({'000001': [d for d in range(60) if d not in (5, 15)]})
    assert (found['left'], found['back']) == (52, 2)
    assert (found['from'], found['to'], found['first_capture'], found['last_capture']) == ('2026-09-02', '2026-09-16', '2026-09-01', '2026-10-30')


def test_a_package_that_got_a_new_number_has_not_left_the_list():
    # 000001 is on the list for 20 days, and then under its new number.
    quiet = {f'9{i:05d}': ('2026-12-01', range(1)) for i in range(50)}
    snapshots = captures(dict({'000001': ('2026-12-01', range(20)), '000002': ('2026-12-01', range(20, 60))}, **quiet), n=60)
    es, history = events(snapshots)
    meta = {k: '' for k in research.META_KEYS}
    found = lambda notices: research.build_research(notices, history, snapshots, meta, [], {}, {}, None)['back']
    assert (found(es)['left'], found(es)['back']) == (51, 0)
    assert found([dict(e, package_vnr='000002', package_aliases=['000001']) if e['NordicArticleNumber'] < '900000' else e for e in es])['left'] == 50


def test_back_needs_enough_cases_and_starts_after_the_last_long_gap():
    assert back({}, others=49) is None and back({}) is not None
    snapshots = captures({f'9{i:05d}': ('2026-12-01', range(1)) for i in range(60)}, n=60)
    assert back_within([s for i, s in enumerate(snapshots) if not 1 <= i < 17]) is None      # they left in the gap


def test_back_has_its_own_file_and_is_checked(tmp_path, monkeypatch):
    site, args = site_of(tmp_path)
    good = dict(back({}), last_capture=args[3]['snapshot_date'])
    for found, why in ((good, []), (None, []), (dict(good, back=good['left'] + 1), ['back']), (dict(good, last_capture='2026-01-01'), ['back'])):
        monkeypatch.setattr(research, 'back_within', lambda *a: found)
        assert publish_research(site, *args, release=None, end_date_changes=end_date_changes, group_key=group_key) == why
        if why:
            assert not (site / 'r/came-back.json').exists() and not (site / 'r/summary.json').exists()
            continue
        summary = json.loads((site / 'r/summary.json').read_text(encoding='utf-8'))
        assert 'back' not in summary
        assert json.loads((site / 'r/came-back.json').read_text(encoding='utf-8')) == {'v': 1, 'generated_at': summary['generated_at'], 'back': found}


def test_the_periods_that_b_does_not_count_have_their_own_file(tmp_path, monkeypatch):
    site, args = site_of(tmp_path)
    counted = {'n': 50, 'within': 30, 'within_after': 20, 'later': 15, 'later_listed': 5, 'earlier': 5, 'median_late': 20}
    for uncertain in (3, 0, None):
        b = dict(counted, uncertain=uncertain) if uncertain is not None else None
        monkeypatch.setattr(research, 'question_b', lambda *a: b and dict(b))
        monkeypatch.setattr(research, 'back_within', lambda *a: dict(back({}), last_capture=args[3]['snapshot_date']))
        assert publish_research(site, *args, release=None, end_date_changes=end_date_changes, group_key=group_key) == []
        summary = json.loads((site / 'r/summary.json').read_text(encoding='utf-8'))
        # A page loaded before a deploy accepts only the earlier keys.
        assert summary['b'] == (b and counted)
        assert json.loads((site / 'r/end-dates.json').read_text(encoding='utf-8')) == {'v': 1, 'generated_at': summary['generated_at'], 'uncertain': uncertain}


def test_back_says_that_off_the_list_is_not_available():
    assert 'does not mean that the package is available' in strings('en')['rsEBackWarn']
    assert 'ei tarkoita, että pakkausta on saatavilla' in strings('fi')['rsEBackWarn']


def test_e_needs_an_archive_long_enough_to_show_a_return():
    snapshots = captures({'000001': ('2026-12-01', range(10))}, n=10)
    assert question_e(snapshots, with_events(snapshots), {}) is None


# ---- c
def row(vnr, valid='K', end='2026-12-01', start='2026-11-01', notified='2026-10-01'):
    return {'NordicArticleNumber': vnr, 'Valid': valid, 'UnavailableFrom': start, 'EndingDate': end, 'DateOfTheNotification': notified, 'Updated': start, 'Company': 'Firma'}


def week():
    days = ['2026-11-28', '2026-11-30', '2026-12-02', '2026-12-05']
    snapshots = [
        (days[0], [row('1'), row('2', end='2026-11-29'), row('3', end='2027-01-01'), row('9')]),
        # 3 is away for one capture and back (the site counts it as left and as new); 9 gets a new notice while it stays listed (neither).
        (days[1], [row('1'), row('4'), row('9', notified='2026-11-29')]),
        (days[2], [row('1'), row('3', end='2027-01-01'), row('9', notified='2026-11-29'), row('5', valid='E', start='2026-12-20'), row('6', valid='E', start='2026-12-20')]),
        (days[3], [row('1'), row('3', end='2027-01-01'), row('9', notified='2026-11-29'), row('5', valid='E', start='2026-12-20'), row('6', valid='E', start='2026-12-20')]),
    ]
    es, history = events(snapshots)
    for e in es:
        e.update(name='Tuote', substances='Testine', strength='5 mg', form='tabletti', atc='N05')
    return es, snapshots, history


def test_the_week_is_the_week_of_the_site():
    es, snapshots, history = week()
    site, found = week_summary(es, snapshots, history), question_c(es, snapshots, history, {})
    assert (site['new'], site['left']) == (4, 3)       # new: 3 (back), 4, 5, 6; left: 2, 3, 4
    assert {k: found[k] for k in ('from', 'to', 'days', 'new', 'left')} == {k: site[k] for k in ('from', 'to', 'days', 'new', 'left')}
    assert (found['upcoming'], found['reached']) == (2, 2)      # 5 and 6; of those that left, the estimate of 2 and of 4 had come
    assert sum(r['packs'] for r in found['new_rows']) == 4 and sum(r['packs'] for r in found['left_rows']) == 3
    assert [(r['packs'], r['upcoming']) for r in found['new_rows'] if r['date'] == '2026-12-20'] == [(2, True)]   # one row for one medicine


def test_a_new_row_of_a_medicine_without_another_pack_comes_first():
    es, snapshots, history = week()
    es[[e['NordicArticleNumber'] for e in es].index('4')]['strength'] = '7 mg'
    marked = [{'name': {'fi': 'Tuote', 'en': 'Testine'}, 'strength': '7 mg', 'form': 'tabletti'}]
    found = question_c(es, snapshots, history, {}, marked)
    assert [r['no_other'] for r in found['new_rows']][0] is True and sum(r['no_other'] for r in found['new_rows']) == 1


def test_no_week_without_a_close_capture():
    es, snapshots, history = week()
    assert question_c(es, snapshots[-1:], history[-1:], {}) is None


# ---- publishing
def site_of(tmp_path):
    es, snapshots, history = week()
    meta = {'archive_start': history[0]['date'], 'snapshot_date': history[-1]['date'], 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None}
    current = [e for e in es if not e['removed_on']]
    site = tmp_path / 'site'
    site.mkdir()
    (site / 'current.json').write_text(json.dumps(dict(meta, events=current)), encoding='utf-8')
    (site / 'week.json').write_text(json.dumps(week_summary(es, snapshots, history)), encoding='utf-8')
    return site, (es, history, snapshots, meta, current, {}, {})


def test_without_kanta_question_a_is_left_out_and_the_build_goes_on(tmp_path, capsys):
    site, args = site_of(tmp_path)
    assert publish_research(site, *args, release=None) == []
    doc = json.loads((site / 'r/summary.json').read_text(encoding='utf-8'))
    assert doc['v'] == 2 and doc['a'] is None and doc['kanta'] is None and doc['b'] is None and doc['c']['new'] == 4 and doc['d'] is None and doc['e'] is None
    out = capsys.readouterr().out
    assert '::warning::Research question a left out' in out and '::warning::Research question b left out' in out


def test_a_missing_kanta_field_hides_question_a_with_a_warning(tmp_path, capsys):
    import hashlib
    from pack_size import Release
    data = release_zip(strength=10)
    folder = tmp_path / 'kanta'
    folder.mkdir()
    (folder / 'r.zip').write_bytes(data)
    kanta.write_manifest(folder, {'2026.001': {'version': '2026.001', 'file': 'r.zip'}})
    release = Release(True, '', '2026.001', '2026-12-01', '2026-12-14', hashlib.sha256(data).hexdigest(), {})
    site, args = site_of(tmp_path)
    assert publish_research(site, *args, release=release, folder=folder) == []
    assert json.loads((site / 'r/summary.json').read_text(encoding='utf-8'))['a'] is None
    assert 'strength is filled for only 10 of 20' in capsys.readouterr().out


def test_the_file_is_withheld_when_it_disagrees_with_the_published_files(tmp_path, capsys):
    site, args = site_of(tmp_path)
    assert publish_research(site, *args, release=None) == []
    doc = json.loads((site / 'r/summary.json').read_text(encoding='utf-8'))
    assert differences(doc, site) == []
    for name, change in (('week.json', lambda d: dict(d, new=d['new'] + 1)), ('week.json', lambda d: None), ('current.json', lambda d: dict(d, snapshot_date='2026-12-04'))):
        original = (site / name).read_text(encoding='utf-8')
        (site / name).write_text(json.dumps(change(json.loads(original))), encoding='utf-8')
        assert publish_research(site, *args, release=None) != [], name
        assert not (site / 'r/summary.json').exists()
        (site / name).write_text(original, encoding='utf-8')
    assert publish_research(tmp_path / 'missing', *args, release=None) == ['error']
    assert 'withheld' in capsys.readouterr().out


def test_the_guard_checks_d_and_e(tmp_path):
    site, args = site_of(tmp_path)
    assert publish_research(site, *args, release=None) == []
    doc = json.loads((site / 'r/summary.json').read_text(encoding='utf-8'))
    good_d = {'first_capture': 'x', 'last_capture': 'x', 'median': 10, 'lower': 8, 'upper': 12, 'periods': 50, 'ended': 30, 'listed_age': 40, 'groups': [{'code': 'C', 'median': 9, 'lower': None, 'upper': None, 'periods': 20, 'listed': 5}]}
    good_e = {'count': 2, 'now': 1, 'median_away': 9, 'first_capture': 'x', 'last_capture': 'x', 'days': 80, 'unlisted': 1, 'rows': [{'packs': 1}]}
    assert differences(dict(doc, d=good_d, e=good_e), site) == []
    assert differences(dict(doc, d=dict(good_d, ended=51)), site) == ['d']
    assert differences(dict(doc, d=dict(good_d, groups=good_d['groups'] + [dict(good_d['groups'][0], code='B')])), site) == ['d']
    assert differences(dict(doc, e=dict(good_e, now=3)), site) == ['e']
    assert differences(dict(doc, e=dict(good_e, unlisted=0)), site) == ['e']


# ---- page and words
def test_research_is_a_page_outside_the_menu_with_one_link_from_trends():
    assert PAGES['research']['nav'] is None and PAGES['research']['file'] == 'research.html'
    out = render_pages(749)
    page = out['research.html']
    assert 'src="assets/research.' in page and 'data-page="research"' in page and page.count('<h1') == 1 and 'aria-current' not in page
    assert 'data-i18n="rsStock">This page does not show pharmacy stock.' in page and 'needs-js rs" id="research"' in page and '<noscript>' in page
    assert [name for name, html in out.items() if 'href="research.html' in html] == ['trends.html']
    assert out['trends.html'].count('href="research.html"') == 1


def strings(lang):
    i18n = (ROOT / 'site' / 'i18n.js').read_text(encoding='utf-8')
    part = i18n.split('\n  fi: {', 1)[lang == 'fi']
    return dict(re.findall(r'^    (rs[A-Za-z]+): (.+),\s*$', part, re.M))


def test_both_languages_have_the_same_strings_and_the_safety_sentences():
    en, fi = strings('en'), strings('fi')
    assert list(en) == list(fi) and len(en) > 50 and all(en.values()) and all(fi.values())
    assert 'does not prove that the medicine is available again' in en['rsBNotProof'] and 'ei todista' in fi['rsBNotProof'].lower()
    assert 'does not show pharmacy stock' in en['rsStock'] and 'ei näytä apteekkien varastoja' in fi['rsStock']
    assert 'The same count as on the home and Trends pages' in en['rsCShort']
    # No verdict, no promise, and no word that says two medicines can be swapped.
    for lang, words in ((en, r'\b(substitute|interchangeable|safe|reliable|reliability|ranking|worse|better|in stock|back on the market)\b'),
                        (fi, r'(korvaava|vaihtokelpoinen|turvallinen|luotettav|parantunut|huonontunut)')):
        assert [k for k, v in lang.items() if re.search(words, v, re.I)] == []


# ---- f
def moving(extra=None, days=None, n=50):
    """{day: rows} of `n` steady notices listed every capture, plus `extra` {vnr: {day offset: end date}}; a notice is listed on the offsets given."""
    days = days or days_from('2026-10-01', 61)
    out = []
    for i, d in enumerate(days):
        rows = [row(f's{k}', end='2027-01-01') for k in range(n)]
        rows += [row(vnr, end=ends[i]) for vnr, ends in (extra or {}).items() if i in ends]
        out.append((d, rows))
    return out


def moved(extra=None, **more):
    snapshots = moving(extra, **more)
    es, history = events(snapshots)
    return question_f(es, snapshots, history, end_date_changes)


def ends(*steps, last=60):
    """{offset: end date}: each step is (first offset, date); the notice is listed from the first step to `last`."""
    return {i: next(date for first, date in reversed(steps) if i >= first) for i in range(steps[0][0], last + 1)}


def test_f_counts_one_later_one_earlier_and_both():
    found = moved({'later': ends((0, '2027-01-01'), (40, '2027-02-01')), 'earlier': ends((0, '2027-01-01'), (40, '2026-12-22')),
                   'both': ends((0, '2027-01-01'), (40, '2027-04-11'), (50, '2027-04-01'))})
    assert (found['listed'], found['moved'], found['later'], found['earlier'], found['both']) == (53, 3, 1, 1, 1)
    assert (found['moves_later'], found['moves_earlier'], found['bands']) == (2, 2, [0, 0, 1, 1])
    assert (found['median_later'], found['median_earlier']) == (31, 10)


@pytest.mark.parametrize('days, band', [(14, 0), (15, 1), (30, 1), (31, 2), (90, 2), (91, 3)])
def test_f_bands_of_a_later_move(days, band):
    new = (date(2027, 1, 1) + timedelta(days)).isoformat()
    assert moved({'a': ends((0, '2027-01-01'), (45, new))})['bands'].index(1) == band


def test_f_counts_only_the_window_and_only_notices_listed_at_its_start():
    found = moved({'before': ends((0, '2027-01-01'), (30, '2027-02-01')),         # seen in the first capture of the window: before it
                   'new': ends((31, '2027-01-01'), (40, '2027-02-01')),           # came after the start
                   'left': ends((0, '2027-01-01'), (35, '2027-02-01'), last=38)})  # left, still counted
    assert (found['from'], found['to'], found['days']) == ('2026-10-31', '2026-11-30', 30)
    assert (found['listed'], found['moved'], found['later']) == (52, 1, 1)


def test_f_without_figures_gives_the_reason():
    gap = days_from('2026-10-01', 40) + days_from('2026-11-25', 6)       # 16 days without a capture, inside the window
    assert moved({'a': ends((0, '2027-01-01'), (30, '2027-02-01'), last=44)}, days=gap) == {'reason': 'gap'}
    apart = days_from('2026-10-01', 10) + ['2026-10-14', '2026-10-26'] + days_from('2026-11-08', 7)    # no gap, but captures 31 and 19 days back
    assert moved(days=apart)['days'] == 31
    assert moved(days=[d for d in apart if d != '2026-10-14'] ) == {'reason': 'gap'}
    sparse = days_from('2026-10-01', 9) + ['2026-10-21'] + days_from('2026-11-02', 13)    # 36 and 24 days back, 12 apart
    assert moved(days=sparse) == {'reason': 'start'}
    assert moved(days=days_from('2026-10-01', 25)) == {'reason': 'history'}      # 24 days
    assert moved(days=days_from('2026-10-01', 26))['days'] == 25
    assert moved(n=49) == {'reason': 'few'}


def listing(days, extra):
    """moving() with 50 steady notices, plus `extra` {vnr: (days that list it, end date of a day)}."""
    return [(d, [row(f's{k}', end='2027-01-01') for k in range(50)] + [row(vnr, end=end(d)) for vnr, (on, end) in extra.items() if on(d)]) for d in days]


@pytest.mark.parametrize('missing, start, days', [((), '2026-10-31', 30), (('2026-10-31',), '2026-10-30', 31),
                                                  (('2026-10-30', '2026-10-31'), '2026-11-01', 29)])
def test_f_names_only_a_capture_and_the_notices_it_listed(missing, start, days):
    snapshots = listing([d for d in days_from('2026-10-01', 61) if d not in missing], {
        'early': (lambda d: d <= start, lambda d: '2027-01-01'),                 # left right after the start
        'late': (lambda d: d > start, lambda d: '2027-01-01'),                   # not there at the start
        'seen': (lambda d: True, lambda d: '2027-02-01' if d >= start else '2027-01-01'),      # the new date is already on the start capture
        'after': (lambda d: True, lambda d: '2027-02-01' if d > start else '2027-01-01')})
    es, history = events(snapshots)
    found = question_f(es, snapshots, history, end_date_changes)
    assert (found['from'], found['to'], found['days']) == (start, '2026-11-30', days)
    assert start in [d for d, _ in snapshots]
    assert (found['listed'], found['moved']) == (53, 1)


def test_f_takes_the_capture_nearest_to_30_days_back():
    # 33 days back against 29 days back: the nearer one, with its own number of days.
    days = [d for d in days_from('2026-10-01', 61) if not '2026-10-29' <= d <= '2026-10-31']
    assert moved(days=days)['from'] == '2026-11-01'


def test_f_has_its_own_file_and_the_summary_keeps_the_released_shape(tmp_path):
    site, args = site_of(tmp_path)
    assert publish_research(site, *args, release=None, end_date_changes=end_date_changes) == []
    summary = json.loads((site / 'r/summary.json').read_text(encoding='utf-8'))
    assert set(summary) == {'v', 'archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked', 'kanta', 'a', 'b', 'c', 'd', 'e'}
    moves = json.loads((site / 'r/date-moves.json').read_text(encoding='utf-8'))
    assert moves == {'v': 1, 'generated_at': summary['generated_at'], 'f': {'reason': 'history'}}


def test_f_leaves_a_change_across_a_long_gap_to_the_build_rule():
    snapshots = moving({'a': ends((0, '2027-01-01'), (40, '2027-02-01'))})
    es, history = events(snapshots)
    asked = []

    def rule(found, captured):
        asked.append(found)
        return end_date_changes(found, captured)
    assert question_f(es, snapshots, history, rule)['moved'] == 1 and asked
    far = [{'date': '2026-10-01'}, {'date': '2026-10-17'}]
    change = [{'removed_on': None, 'end_changes': [{'seen': '2026-10-01', 'date': '2027-01-01'}, {'seen': '2026-10-17', 'date': '2027-02-01'}]}]
    assert end_date_changes(change, far)['changed'] == 0
    assert counted_changes(change[0], far, end_date_changes) == []


# ---- g
def pack(vnr, old=(), **more):
    return dict({'vnr': vnr, 'old': set(old), 'market': '1', 'shortage_flag': '0', 'entry': '2020-01-01', 'exit': ''}, **more)


def after(spells, members, *, groups=50, days=None, products=None, register_date=None):
    """question_g of `groups` quiet groups (N0, N1, ...), each with one new listing on offset 1 and one other pack never listed, plus the packages of
    `spells` {vnr: offsets that list it}. `members` {group: [pack]} are the groups under test; every listed package gets the group that has it."""
    days = days or days_from('2026-10-01', 61)
    spells = dict({f'q{i}': range(1, 61) for i in range(groups)}, **spells)
    members = dict({f'N{i}': [pack(f'q{i}'), pack(f'o{i}')] for i in range(groups)}, **members)
    snapshots = [(d, [row('steady')] + [row(v) for v, on in spells.items() if i in on]) for i, d in enumerate(days)]
    es, _ = events(snapshots)
    of = {n: g for g, ps in members.items() for p in ps for n in {p['vnr']} | p['old']}
    for e in es:
        vnr = e['NordicArticleNumber']
        e.update({'substitution_group': of.get(vnr, ''), 'atc': 'N02'}, **(products or {}).get(vnr, {}))
    return question_g(es, snapshots, members, group_key, register_date)


def outcome(*args, **more):
    """(none, some, all, no_other, packs, packs_listed) without the 50 quiet groups."""
    found = after(*args, **more)
    assert found['none'] + found['some'] + found['all'] == found['cases']
    return found['none'] - 50, found['some'], found['all'], found['no_other'], found['packs'] - 50, found['packs_listed']


ABC = {'G': [pack('a'), pack('b'), pack('c')]}


def test_g_none_some_and_all():
    assert outcome({'a': range(5, 61)}, ABC) == (1, 0, 0, 0, 2, 0)
    # b follows; b's own listing is a case with only c left to follow, and too late to count when 30 days do not follow it.
    assert outcome({'a': range(5, 61), 'b': range(33, 61)}, ABC) == (0, 1, 0, 0, 2, 1)
    assert outcome({'a': range(5, 61), 'b': range(33, 61), 'c': range(34, 61)}, ABC) == (0, 0, 1, 0, 2, 2)


def test_g_all_means_at_the_same_time():
    assert outcome({'a': range(5, 61), 'b': range(31, 33), 'c': range(34, 61)}, ABC) == (0, 1, 0, 0, 2, 2)


@pytest.mark.parametrize('offset, listed', [(35, 1), (36, 0)])
def test_g_follows_a_new_listing_for_30_days(offset, listed):
    assert outcome({'a': range(5, 61), 'b': range(offset, 61)}, ABC)[-1] == listed


@pytest.mark.parametrize('offset, cases', [(30, 1), (31, 0)])
def test_g_counts_a_new_listing_only_when_30_days_follow_it(offset, cases):
    assert sum(outcome({'a': range(offset, 61)}, ABC)[:3]) == cases


def test_g_the_first_capture_and_a_short_absence_are_no_new_listing():
    assert outcome({'a': range(0, 61)}, ABC) == (0, 0, 0, 0, 0, 0)
    assert outcome({'a': [i for i in range(0, 61) if not 5 <= i < 12]}, ABC)[0] == 0      # seven days without it
    assert outcome({'a': [i for i in range(0, 61) if not 5 <= i < 13]}, ABC)[0] == 1      # eight


def test_g_packs_of_one_group_in_one_capture_are_one_new_listing():
    assert outcome({'a': range(5, 61), 'b': range(5, 61)}, ABC) == (1, 0, 0, 0, 1, 0)


def test_g_follows_only_the_available_alternatives_of_the_day():
    listed = {'a': range(5, 61), 'b': range(0, 61)}
    # b is on the list already, c has left the market: nothing to follow.
    assert outcome(listed, {'G': [pack('a'), pack('b'), pack('c', exit='2026-10-03')]}) == (0, 0, 0, 1, 0, 0)
    # Not on the market until later, and no entry date with a market flag 0.
    assert outcome({'a': range(5, 61)}, {'G': [pack('a'), pack('b', entry='2026-10-20'), pack('c', entry='', market='0')]})[3] == 1


def test_g_an_old_number_is_the_same_pack():
    # c is on the list under its old number: listed from the start, so not followed; listed later, so it followed.
    group = {'G': [pack('a'), pack('b'), pack('c', old=['c0'])]}
    assert outcome({'a': range(5, 61), 'c0': range(0, 61)}, group) == (1, 0, 0, 0, 1, 0)
    assert outcome({'a': range(5, 61), 'c0': range(33, 61)}, group) == (0, 1, 0, 0, 2, 1)
    # Two register records of one number are one pack.
    assert outcome({'a': range(5, 61)}, {'G': [pack('a'), pack('b'), pack('b')]}) == (1, 0, 0, 0, 1, 0)


@pytest.mark.parametrize('product', [{'substitution_group': None}, {'substitution_group': ''}, {'atc': 'QN02'}])
def test_g_leaves_out_an_unknown_group_no_group_and_veterinary_medicines(product):
    assert outcome({'a': range(5, 61)}, ABC, products={'a': product}) == (0, 0, 0, 0, 0, 0)


def test_g_starts_after_the_last_long_gap():
    # Offsets 0-9, then 16 days without a capture: the packages of the first capture after the gap are not new.
    days = days_from('2026-08-01', 1) + days_from('2026-08-17', 60)
    assert after({}, {}, days=days) is None
    assert after({'a': range(5, 61)}, ABC, days=days, groups=0) is None


def test_g_needs_enough_new_listings():
    assert after({}, {}, groups=49) is None
    assert after({}, {}) == {'cases': 50, 'none': 50, 'some': 0, 'all': 0, 'no_other': 0, 'packs': 50, 'packs_listed': 0, 'days': 30,
                             'from': '2026-10-02', 'to': '2026-10-02', 'first_capture': '2026-10-01', 'last_capture': '2026-11-30'}


def test_g_has_its_own_file_and_is_checked(tmp_path, monkeypatch):
    site, args = site_of(tmp_path)
    good = dict(after({}, {}), last_capture=args[3]['snapshot_date'])
    monkeypatch.setattr(research, 'question_g', lambda *a: good)
    assert publish_research(site, *args, release=None, end_date_changes=end_date_changes, group_key=group_key) == []
    summary = json.loads((site / 'r/summary.json').read_text(encoding='utf-8'))
    assert 'g' not in summary
    assert json.loads((site / 'r/next-listed.json').read_text(encoding='utf-8')) == {'v': 1, 'generated_at': summary['generated_at'], 'g': good}
    for change in ({'none': 49}, {'packs': 49}, {'packs_listed': 51}, {'none': 49, 'some': 1}, {'last_capture': '2026-01-01'}):
        monkeypatch.setattr(research, 'question_g', lambda *a: dict(good, **change))
        assert publish_research(site, *args, release=None, end_date_changes=end_date_changes, group_key=group_key) == ['g']
        assert not (site / 'r/next-listed.json').exists() and not (site / 'r/summary.json').exists()


def test_g_without_an_answer_still_has_its_file(tmp_path, monkeypatch):
    site, args = site_of(tmp_path)
    monkeypatch.setattr(research, 'question_g', lambda *a: None)
    assert publish_research(site, *args, release=None, end_date_changes=end_date_changes, group_key=group_key) == []
    summary = json.loads((site / 'r/summary.json').read_text(encoding='utf-8'))
    assert json.loads((site / 'r/next-listed.json').read_text(encoding='utf-8')) == {'v': 1, 'generated_at': summary['generated_at'], 'g': None}


def test_g_says_what_it_is_not():
    # The sentence on pharmacy stock stands once, above all questions (rsStock).
    en, fi = strings('en'), strings('fi')
    assert 'is not necessarily available' in en['rsGWarn'] and 'not a forecast' in en['rsGWarn'] and 'does not show pharmacy stock' in en['rsStock']
    assert 'ei välttämättä ole saatavilla' in fi['rsGWarn'] and 'eivät ole ennuste' in fi['rsGWarn'] and 'ei näytä apteekkien varastoja' in fi['rsStock']
