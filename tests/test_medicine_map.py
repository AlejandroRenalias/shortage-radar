"""The data of the medicine map (scripts/medicine_map.py), its page and its texts."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import medicine_map
from medicine_map import before_comma, build_map, differences, english_name, owners, publish_map, register_names, runs
from pages import PAGES, render_pages

META = {'archive_start': '2026-12-01', 'snapshot_date': '2026-12-03', 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None}


def product(**change):
    return dict({'substances': ['Quetiapine fumarate'], 'atc': 'N05AH04', 'form': '', 'form_id': '', 'strength': '25 mg', 'human': True, 'group': '',
                 'name': 'Ketipinor', 'atc_name': 'ketiapiini', 'label': {'en': '100 tablets', 'fi': '100 tablettia'}}, **change)


def pack(old=(), market='yes', **change):
    return {'old': set(old), 'market': market, 'products': [product(**change)]}


def notice(vnr, state='K', **change):
    return dict({'NordicArticleNumber': vnr, 'Valid': state, 'atc': 'N05AH04', 'UnavailableFrom': '2026-11-01', 'DateOfTheNotification': '2026-11-01', 'EndingDate': '2027-01-01'}, **change)


def spans(doc):
    return {p[0]: p[5] for p in doc['packs']}


def days(*rows):
    return [(f'2026-12-0{i + 1}', list(r)) for i, r in enumerate(rows)]


def test_a_pack_has_the_days_it_was_on_the_list():
    doc = build_map(days([notice('000001')], [], [notice('000001', 'E'), notice('000002')]), META, {'000001': pack(), '000002': pack(), '000003': pack()})
    assert doc['days'] == ['2026-12-01', '2026-12-02', '2026-12-03']
    assert spans(doc) == {'000001': [0, 1, 1, 2, 3, 2], '000002': [2, 3, 1], '000003': []}
    assert runs([0, 1, 1, 2, 0, 1]) == [1, 3, 1, 3, 4, 2, 5, 6, 1] and runs([]) == [] and runs([0]) == []


def test_only_packs_for_people_on_the_market_or_once_on_the_list_are_on_the_map():
    register = {'000001': pack(market='no'), '000002': pack(market='no'), '000003': pack(market=None), '000004': pack(human=False, atc='QN05'), '000005': pack(human=None),
                '000006': pack(), '#1': pack()}
    doc = build_map(days([notice('000001'), notice('000004')], []), META, register)
    assert set(spans(doc)) == {'000001', '000006'} and doc['unplaced'] == 0


def test_what_cannot_be_placed_is_counted_and_never_guessed():
    register = {'000001': pack(atc=''), '000002': pack(), '000003': {'old': set(), 'market': 'yes', 'products': [product(), product(atc='N05AH03')]}}
    doc = build_map(days([notice('999999')], [notice('999999')]), META, register)
    assert set(spans(doc)) == {'000002'} and doc['unplaced'] == 3
    # Products that disagree on a detail leave it empty.
    two = {'000001': {'old': set(), 'market': 'yes', 'products': [product(strength='25 mg'), product(strength='50 mg', label={'en': '30 tablets', 'fi': '30 tablettia'})]}}
    doc = build_map(days([], []), META, two)
    assert doc['strengths'] == [''] and doc['labels'] == [['', '']]
    # An old record that is not on the market does not count beside one that is, as on the pages by substance.
    two['000001']['records'] = [{'market': '0', 'entry': '2020-01-01', 'exit': '2022-01-01'}, {'market': '1', 'entry': '2026-01-01', 'exit': ''}]
    doc = build_map(days([], []), META, two)
    assert doc['strengths'] == ['50 mg'] and doc['labels'] == [['30 tablets', '30 tablettia']]


def test_a_notice_under_an_old_number_belongs_to_the_pack_that_has_it_now():
    register = {'000001': pack(old=['000009', '000002']), '000002': pack(), '000003': pack(old=['000008']), '000004': pack(old=['000008'])}
    assert owners(register) == {'000001': '000001', '000002': '000002', '000003': '000003', '000004': '000004', '000009': '000001'}
    # A pack without a number of its own is found by an earlier one only when asked for, and not when another pack names that number too.
    more = dict(register, **{'#1': pack(old=['000007', '000009'])})
    assert owners(more) == owners(register) and owners(more, unnumbered=True) == {**{v: w for v, w in owners(register).items() if v != '000009'}, '000007': '#1'}
    doc = build_map(days([notice('000009')], [notice('000009', 'E'), notice('000001')], [notice('000002'), notice('000008')]), META, register)
    # An ongoing notice wins on the day with two; the number that two packs name is left out.
    assert spans(doc) == {'000001': [0, 2, 1], '000002': [2, 3, 1], '000003': [], '000004': []} and doc['unplaced'] == 1


def test_packs_of_a_substance_are_together_in_the_order_of_the_file():
    register = {'000003': pack(name='b'), '000001': pack(name='C'), '000002': pack(name='a'), '000004': pack(atc='A02BC01', substances=['Omeprazole'], atc_name='omepratsoli')}
    doc = build_map(days([], []), META, register)
    assert [p[0] for p in doc['packs']] == ['000004', '000002', '000003', '000001']
    assert doc['atc'] == [['A02BC01', 'omepratsoli', 'Omeprazole', ''], ['N05AH04', 'ketiapiini', 'Quetiapine', '']]


def test_the_english_name_is_shared_by_all_packs_or_the_finnish_one_is_used():
    assert english_name({'Quetiapine'}) == 'Quetiapine'
    assert english_name({'Nicotine', 'Nicotine resinate'}) == 'Nicotine'
    assert english_name({'Sodium chloride', 'Sodium lactate'}) == '' and english_name({'Levodopa + Carbidopa', 'Levodopa + Benserazide'}) == ''
    assert english_name({'Codeine + Paracetamol', 'Paracetamol + Codeine'}) == 'Codeine + Paracetamol'
    assert english_name({'Hepatitis A virus, inactivated', 'Hepatitis A virus'}) == 'Hepatitis A virus'
    # What follows a comma in a long name is a description, unless it is a number of a chemical name.
    assert [before_comma(s) for s in ('Hepatitis A virus, inactivated', '2,4-Dichlorobenzylalcohol', 'B polysaccharide,tetanus toxoid')] == ['Hepatitis A virus', '2,4-Dichlorobenzylalcohol', 'B polysaccharide']
    assert register_names({('Hepatitis B virus, surface antigen, rDNA',), ('Air, medicinal',), ()}) == {'Hepatitis B virus', 'Air, medicinal', ''}
    register = {'000001': pack(atc='N04BA02', atc_name='levodopa', substances=['Levodopa', 'Carbidopa']), '000002': pack(atc='N04BA02', atc_name='levodopa', substances=['Levodopa', 'Benserazide'])}
    assert build_map(days([], []), META, register)['atc'] == [['N04BA02', 'levodopa', 'levodopa', 'Benserazide Carbidopa Levodopa']]
    # A code with a name in data/english-names.json has that one; the substances still help the search.
    acids = {vnr: pack(atc='N03AG01', atc_name='valproiinihappo', substances=[name]) for vnr, name in (('000001', 'Sodium valproate'), ('000002', 'Valproic acid'))}
    assert build_map(days([], []), META, acids)['atc'] == [['N03AG01', 'valproiinihappo', 'Valproic acid', 'Sodium Valproic acid valproate']]


def site_of(tmp_path, events):
    (tmp_path / 'current.json').write_text(json.dumps(dict(META, events=events)), encoding='utf-8')
    return tmp_path


def test_the_file_is_written_only_when_it_agrees_with_the_published_list(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(medicine_map, 'MIN_PACKS', 2)
    register = {'000001': pack(), '000002': pack(), '000003': pack(human=False)}
    # The veterinary pack and a number that the register does not have are on the list and not on the map.
    listed = [notice('000001'), notice('000003', atc='QN05'), notice('999999')]
    snapshots, out = days([], [notice('000002')], listed), tmp_path / 'map.json'
    site = site_of(tmp_path, listed)
    assert publish_map(site, snapshots, META, register) == []
    doc = json.loads(out.read_text(encoding='utf-8'))
    assert spans(doc) == {'000001': [2, 3, 1], '000002': [1, 2, 1]} and doc['v'] == 1 and doc['generated_at'] == 'x'
    for events in ([], listed + [notice('000002')], [notice('000001', 'E')], [notice('000002')]):
        assert publish_map(site_of(tmp_path, events), snapshots, META, register) == ['list'] and not out.exists()
    site_of(tmp_path, listed)
    assert differences(doc, tmp_path, register) == []
    for change, why in (({'generated_at': 'y'}, 'meta'), ({'days': doc['days'][:-1]}, 'meta'), ({'packs': doc['packs'][:1]}, 'packs'), ({'packs': doc['packs'] + doc['packs'][:1]}, 'packs')):
        assert why in differences(dict(doc, **change), tmp_path, register)
    assert 'withheld' in capsys.readouterr().out


def test_an_error_withholds_the_map_and_never_stops_the_build(tmp_path, capsys):
    (tmp_path / 'map.json').write_text('old', encoding='utf-8')
    assert publish_map(tmp_path, days([], []), META, {'000001': {}}) == ['error']
    assert not (tmp_path / 'map.json').exists() and 'Medicine map error' in capsys.readouterr().out


def test_the_built_map_has_todays_list_for_people():
    site = ROOT / 'site'
    if not (site / 'map.json').exists():
        pytest.skip('no build')
    doc, current = (json.loads((site / name).read_text(encoding='utf-8')) for name in ('map.json', 'current.json'))
    last = len(doc['days']) - 1
    listed = sum(1 for p in doc['packs'] if any(a <= last < b for a, b in zip(p[5][::3], p[5][1::3])))
    people = {e['NordicArticleNumber'] for e in current['events'] if not (e.get('atc') or 'Q').startswith('Q')}
    assert 0 <= len(people) - listed <= doc['unplaced'] and doc['generated_at'] == current['generated_at']
    assert all(a[0] and a[1] and a[2] and a[0][0] != 'Q' for a in doc['atc'])


# ---- page and words
def test_the_map_is_a_page_outside_the_menu_with_one_link_from_trends():
    assert PAGES['map']['nav'] is None
    out = render_pages(749)
    page = out['map.html']
    assert 'src="assets/map.' in page and 'data-page="map"' in page and page.count('<h1') == 1 and 'aria-current' not in page and '<noscript>' in page
    assert [name for name, html in out.items() if 'href="map.html' in html] == ['trends.html'] and out['trends.html'].count('href="map.html"') == 1
    assert 'role="img"' in page and '<label for="mm-day"' in page and '<label for="mm-q"' in page


def strings(lang):
    part = (ROOT / 'site/i18n.js').read_text(encoding='utf-8').split('\n  fi: {', 1)[lang == 'fi']
    return dict(re.findall(r'^    (mm[A-Za-z_]+|trendsMap[A-Za-z]+): (.+),\s*$', part, re.M))


def test_both_languages_have_the_same_strings_and_the_safety_sentences():
    en, fi = strings('en'), strings('fi')
    assert list(en) == list(fi) and len(en) > 40
    assert 'is not necessarily available' in en['mmSafety'] and 'does not show pharmacy stock' in en['mmSafety'] and 'does not mean that packs are interchangeable' in en['mmNotSame']
    assert 'ei välttämättä ole saatavilla' in fi['mmSafety'] and 'ei näytä apteekkien varastoja' in fi['mmSafety'] and 'ei tarkoita, että pakkaukset ovat keskenään vaihtokelpoisia' in fi['mmNotSame']
    page = render_pages(749)['map.html']
    for key in ('mmTitle', 'mmLead', 'mmSafety', 'mmKeyOn', 'mmKeySoon', 'mmKeyOff', 'mmUnavailable', 'mmDay', 'mmFind'):
        assert f'data-i18n="{key}"' in page and en[key].strip('"') in page, key
