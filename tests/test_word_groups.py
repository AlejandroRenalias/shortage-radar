import functools
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build
from medicine_map import one, owners
import word_groups
SITE = ROOT / 'site'
META = {'snapshot_date': '2026-12-23', 'generated_at': '2026-12-23T06:00:00Z'}
SOURCE = json.loads((ROOT / 'data/word-groups.json').read_text(encoding='utf-8'))
GROUPS, OWN_USE = SOURCE['groups'], SOURCE['own_use']
KNOWN = json.loads((ROOT / 'data/word-groups-known.json').read_text(encoding='utf-8'))
# Without a build these tests are skipped, except where REQUIRE_BUILD is set (the CI job that builds the site): there a missing file fails.
built = pytest.mark.skipif(not os.environ.get('REQUIRE_BUILD') and not ((SITE / 'words.json').exists() and (SITE / 'names.json').exists()), reason='The site is not built')


def group(id='pressure', codes=('C02',), out=(), fi=('verenpaine',), en=('blood pressure',)):
    return {'id': id, 'fi': {'title': f'{id} fi', 'words': list(fi)}, 'en': {'title': f'{id} en', 'words': list(en)}, 'codes': list(codes), 'not': list(out)}


def page(*on, fi='moksonidiini', en='Moxonidine', **more):
    packs = [dict({'vnr': f'{i:06d}', 'name': 'Moxon'}, **({'on': status} if status else {})) for i, status in enumerate(on)]
    return dict({'fi': fi, 'en': en, 'brand': '', 'finnish': 0, 'english': 0, 'forms': [{'fi': 'tabletti', 'en': 'Tablet', 'strengths': [{'strength': '', 'packs': packs}]}] if packs else []}, **more)


def read(name):
    return json.loads((SITE / name).read_text(encoding='utf-8'))


def test_the_longest_entry_decides_whether_a_code_belongs():
    g = group(codes=['C02', 'C02KX01'], out=['C02KX'])
    assert [word_groups.belongs(code, g) for code in ('C02AC05', 'C02KX02', 'C02KX01', 'C03CA01')] == [True, False, True, False]


def test_the_medicines_are_the_pages_with_a_package_on_the_market():
    pages = {'C02AC05': page(1, 2, None), 'C02CA01': page(None, fi='pratsosiini', en='Prazosin'), 'C02DB02': page(), 'N05CF01': page(1)}
    doc = word_groups.build([group(), group('empty', codes=['V01'])], pages, META)
    assert doc['medicines'] == [['C02AC05', 'moksonidiini', 'Moxonidine', '', 0, 2, 3], ['C02CA01', 'pratsosiini', 'Prazosin', '', 0, 0, 1]]
    assert [(g['id'], g['rows']) for g in doc['groups']] == [('pressure', [0, 1])]


def test_a_medicine_of_two_groups_is_written_once():
    doc = word_groups.build([group(), group('other')], {'C02AC05': page(1, finnish=1), 'C02CA01': page(None, english=1)}, META)
    assert [m[4] for m in doc['medicines']] == [1, 2] and [g['rows'] for g in doc['groups']] == [[0, 1], [0, 1]]


def test_a_code_with_two_uses_counts_the_packages_of_the_group():
    packs = [{'vnr': '000001', 'name': 'Zyban', 'on': 1}, {'vnr': '000002', 'name': 'Zyban'}, {'vnr': '000003', 'name': 'Voxra', 'on': 1}]
    pages = {'N06AX12': dict(page(), forms=[{'strengths': [{'strength': '150 mg', 'packs': packs}]}], fi='bupropioni', en='Bupropion')}
    smoking = dict(group('smoking', codes=['N06AX12']), only={'N06AX12': ['Zyban']})
    mood = dict(group('mood', codes=['N06A']), without={'N06AX12': ['Zyban']})
    doc = word_groups.build([smoking, group('all', codes=['N06A']), mood], pages, META)
    assert [(m[3], m[5], m[6]) for m in doc['medicines']] == [('Zyban', 1, 2), ('', 2, 3), ('', 1, 1)] and [g['rows'] for g in doc['groups']] == [[0], [1], [2]]
    assert word_groups.faults([dict(smoking, without={'N05CD08': ['Dormicum']})]) == ['smoking: a product of N05CD08, which is not of the group']
    assert word_groups.faults([dict(smoking, only={'N06AX12': 'Zyban'})]) == ['smoking: the products of N06AX12 are not a list']


def strengths(name, *rows, **more):
    """A page with a package of `name` in each strength."""
    return dict(page(), forms=[{'strengths': [{'strength': s, 'packs': [{'vnr': f'{i:06d}', 'name': name}]} for i, s in enumerate(rows)]}], **more)


def test_a_product_with_a_use_of_its_own_is_only_in_the_groups_named_for_it():
    pages = {'C07AA05': dict(page(), forms=[{'strengths': [{'strength': '40 mg', 'packs': [{'vnr': '000001', 'name': 'Propral'}]}, {'strength': '3.75 mg/ml', 'packs': [{'vnr': '000002', 'name': 'Hemangiol', 'on': 1}]}]}]),
             'L04AC18': strengths('Skyrizi', '150 mg', '360 mg', '600 mg')}
    own = {'C07AA05': {'Hemangiol': []}, 'L04AC18': {'Skyrizi 150 mg': ['skin'], 'Skyrizi 360 mg': ['bowel'], 'Skyrizi 600 mg': ['bowel']}}
    groups = [group('heart', codes=['C07']), group('skin', codes=['L04AC']), group('bowel', codes=['L04AC']), group('all', codes=['L04AC'])]
    assert word_groups.faults(groups, own) == []
    doc = word_groups.build(groups, pages, META, own, ['poison'])
    # The birthmark medicine counts in no group, also when it is on the list; a group with no product left has no medicine.
    assert [(g['id'], [doc['medicines'][i][5:7] for i in g['rows']]) for g in doc['groups']] == [('heart', [[0, 1]]), ('skin', [[0, 1]]), ('bowel', [[0, 2]])]
    assert doc['names'] == {'0': [[], ['Hemangiol']], '1': [[], ['Skyrizi 360 mg', 'Skyrizi 600 mg']], '2': [[], ['Skyrizi 150 mg']]} and doc['not_names'] == ['poison']
    assert word_groups.faults(groups, {'C07AA05': {'Hemangiol': ['skin', 'none']}}) == ['Hemangiol: skin is not a group with C07AA05', 'Hemangiol: none is not a group with C07AA05']


def test_a_product_ends_at_a_space():
    label = word_groups.product({'name': 'Xeljanz', 'strength': '1  mg/ml'})
    assert label == 'Xeljanz 1 mg/ml' and [word_groups.of_product(label, [x]) for x in ('Xeljanz', 'Xeljanz 1 mg/ml', 'Xeljanz 1 mg', 'Xel', 'Xeljanz 1 mg/ml XR')] == [True, True, False, False, False]


def test_a_form_tells_two_products_with_the_same_name_and_strength_apart():
    tablets = dict(page(), forms=[{'fi': fi, 'strengths': [{'strength': '200 mg', 'packs': [{'vnr': vnr, 'name': 'Ketipinor'}]}]} for fi, vnr in (('depottabletti', '000001'), ('tabletti, kalvopäällysteinen', '000002'))])
    count = lambda name: [m[6] for m in word_groups.build([dict(group('g', codes=['N05AH']), only={'N05AH04': [name]})], {'N05AH04': tablets}, META)['medicines']]
    assert [count(x) for x in ('Ketipinor 200 mg', 'Ketipinor 200 mg depottabletti', 'Ketipinor 200 mg depot', 'depottabletti', '200 mg')] == [[2], [1], [], [], [2]]


def test_a_strength_stands_for_every_product_with_it():
    assert [word_groups.of_product('Xarelto 10 mg', [x]) for x in ('10 mg', '0 mg', '1 mg', '10 mg/ml', '10')] == [True, False, False, False, False]
    # A name without a strength, and one that holds a number itself, are no strength.
    assert not word_groups.of_product('Olimel N9', ['9']) and not word_groups.of_product('Xarelto', ['10 mg'])
    # A package with two strengths is another product: a starter pack of 15 mg and 20 mg is for a blood clot only.
    assert not any(word_groups.of_product(x, ['15 mg', '20 mg']) for x in ('Xarelto 15 mg + 20 mg', 'Xarelto 15 mg / 20 mg', 'Xarelto 15 mg/20 mg'))
    doc = word_groups.build([dict(group('af', codes=['B01AF']), only={'B01AF01': ['15 mg', '20 mg']})], {'B01AF01': strengths('Xarelto', '2.5 mg', '10 mg', '15 mg', '20 mg')}, META)
    assert (doc['medicines'][0][3], doc['medicines'][0][6]) == ('15 mg, 20 mg', 2)


def test_the_brackets_name_the_products_of_the_group():
    tell = lambda only, pages: word_groups.build([dict(group('g', codes=['G04']), only={'G04BE08': only})], {'G04BE08': pages}, META)['medicines'][0][3]
    assert tell(['Cialis'], strengths('Cialis', '5 mg', '20 mg')) == 'Cialis'
    # A strength stands there only when every product with it is in the group.
    two = dict(page(), forms=[{'strengths': [{'strength': '5 mg', 'packs': [{'vnr': str(i), 'name': n} for i, n in enumerate(('Cialis', 'Cialis', 'Other', 'Third'))]}]}])
    assert tell(['Cialis 5 mg', 'Other 5 mg'], two) == 'Cialis 5 mg, Other 5 mg' and tell(['Cialis 5 mg', 'Other 5 mg', 'Third'], two) == '5 mg'
    assert tell(['Cialis 5 mg', 'Other 5 mg'], strengths('Cialis', '5 mg', '20 mg')) == '5 mg' and tell(['Cialis 5 mg', 'Cialis 2.5 mg'], strengths('Cialis', '2.5 mg', '5 mg', '20 mg')) == '2.5 mg, 5 mg'
    pens = dict(page(), forms=[{'strengths': [{'strength': '0.3 mg/annos', 'packs': [{'vnr': str(i), 'name': n} for i, n in enumerate(('Jext', 'Epipen', 'Adrenalin'))]}]}])
    assert tell(['Epipen', 'Jext', 'Gone'], pens) == 'Epipen, Jext'


def test_more_than_three_products_are_named_by_the_most_common_one_and_others():
    many = dict(page(), forms=[{'strengths': [{'strength': '600 mg', 'packs': [{'vnr': str(i), 'name': n} for i, n in enumerate('ABBCDE')]}]}])
    row = lambda only: word_groups.build([dict(group('g', codes=['M01']), **({'only': {'M01AE01': only}} if only else {}))], {'M01AE01': many}, META)['medicines'][0]
    assert row(['A', 'B 600 mg', 'C', 'D'])[3:] == ['', 0, 0, 5, ['B 600 mg', 'B 600 mg', 1]]
    # One name with several entries is counted as one, and stands alone when the group has all its packages.
    burana = dict(page(), forms=[{'strengths': [{'strength': x, 'packs': [{'vnr': x + str(i), 'name': n} for i, n in enumerate(names)]} for x, names in (('400 mg', 'CD'), ('600 mg', 'BCC'), ('800 mg', 'BBE'))]}])
    of = lambda *only: word_groups.build([dict(group('g', codes=['M01']), only={'M01AE01': only})], {'M01AE01': burana}, META)['medicines'][0][7]
    assert of('B 600 mg', 'B 800 mg', 'C 600 mg', 'D') == ['B', 'B', 1] and of('C 400 mg', 'C 600 mg', 'B 600 mg', 'E') == ['C', 'C', 1] and of('B 800 mg', 'C 600 mg', 'D', 'E') == ['B 800 mg', 'B 800 mg', 1]
    # A tie of its entries: a strength of a tablet and not of a liquid.
    liquid = dict(page(), forms=[{'strengths': [{'strength': x, 'packs': [{'vnr': x + str(i), 'name': n} for i, n in enumerate(names)]} for x, names in (('40 mg/ml', 'B'), ('600 mg', 'B'), ('800 mg', 'CDEB'))]}])
    assert word_groups.build([dict(group('g', codes=['M01']), only={'M01AE01': ['B 40 mg/ml', 'B 600 mg', 'C', 'D', 'E']})], {'M01AE01': liquid}, META)['medicines'][0][7] == ['B 600 mg', 'B 600 mg', 1]
    # The group has all products: nothing to say.
    assert row(['A', 'B', 'C', 'D', 'E'])[3:] == ['600 mg', 0, 0, 6] and row([])[7:] == []


@pytest.mark.parametrize('groups, fault', [
    ([group(), group()], 'an id is used twice'),
    ([group(codes=['c02'])], 'pressure: c02 is not an ATC code'),
    ([group(out=['C02'])], 'pressure: C02 is both in and out'),
    ([group(fi=['Särky', 'sarky'])], 'pressure: sarky is written twice'),
    ([group('a'), dict(group('b'), en={'title': 'A-en', 'words': ['x y']})], 'the title a en is used by 2 groups')])
def test_a_fault_in_the_file_is_found(groups, fault):
    assert fault in word_groups.faults(groups)


def publish(tmp_path, monkeypatch, groups, generated_at=META['generated_at'], codes=('C02AC05',), left=None):
    (tmp_path / 'a').mkdir()
    (tmp_path / 'a/C02.json').write_text(json.dumps({'generated_at': generated_at, 'pages': {'C02AC05': page(1)}}), encoding='utf-8')
    (tmp_path / 'words.json').write_text('old', encoding='utf-8')
    source = tmp_path / 'groups.json'
    source.write_text(json.dumps({'groups': groups, 'own_use': {}, 'not_names': ['poison']}), encoding='utf-8')
    monkeypatch.setattr(word_groups, 'SOURCE', source)
    known = tmp_path / 'known.json'
    known.write_text(json.dumps({'pressure': {'C02AC05': ['Moxon [tabletti]']}}), encoding='utf-8')
    monkeypatch.setattr(word_groups, 'KNOWN', known)
    return word_groups.publish_words(tmp_path, META, codes, left=left or {})


def test_the_file_is_written(tmp_path, monkeypatch):
    assert publish(tmp_path, monkeypatch, [group()]) == []
    doc = json.loads((tmp_path / 'words.json').read_text(encoding='utf-8'))
    assert (doc['v'], doc['generated_at'], len(doc['groups'])) == (word_groups.V, META['generated_at'], 1)


def test_the_build_warns_of_a_product_that_nobody_has_checked_and_leaves_it_out(tmp_path, monkeypatch, capsys):
    assert publish(tmp_path, monkeypatch, [group(), group('other', fi=('muu',), en=('other',)), dict(group('kind', fi=('laji',), en=('kind',)), kind=True)]) == []
    assert [g['id'] for g in json.loads((tmp_path / 'words.json').read_text(encoding='utf-8'))['groups']] == ['pressure', 'kind']
    assert 'until checked against section 4.1: 1 (\'other C02AC05 Moxon\'). `python scripts/word_groups.py` lists all' in capsys.readouterr().out


def test_a_new_product_is_not_in_a_group_for_an_illness_before_it_is_checked():
    number = iter(range(9))
    packs = lambda *names: [{'vnr': f'{next(number):06d}', 'name': name, 'on': 1} for name in names]
    pages = {'C09CA03': dict(page(), forms=[{'fi': form, 'en': form, 'strengths': [{'strength': strength, 'packs': packs(*names)} for strength, names in found]} for form, found in
                                            (('tabletti', [('80 mg', ['Diovan', 'Newsartan']), ('320 mg', ['Diovan'])]), ('oraaliliuos', [('', ['Diovan'])]))])}
    new = []
    doc = word_groups.build([group('heart', codes=['C09'])], pages, META, known={'heart': {'C09CA03': ['Diovan 80 mg [tabletti]']}}, new=new)
    # They are left out by their numbers: the name alone of a product without a strength ("Diovan") would leave out the known one too.
    assert [x[2] for x in new] == ['Diovan 320 mg [tabletti]', 'Diovan [oraaliliuos]', 'Newsartan 80 mg [tabletti]'] and doc['names'] == {'0': [[], [], ['000001', '000002', '000003']]} and doc['medicines'][0][5:7] == [1, 1]
    # Without one known product the medicine is not in the group, and a kind of medicine needs no check.
    assert word_groups.build([group('heart', codes=['C09'])], pages, META, known={})['groups'] == []
    assert word_groups.build([dict(group('sartan', codes=['C09']), kind=True)], pages, META, known={})['medicines'][0][5:7] == [4, 4]


def forms_of(*rows, name='Example', strength='5 mg'):
    """A page with one package on the list in each form."""
    return dict(page(), forms=[{'fi': form, 'en': '', 'strengths': [{'strength': strength, 'packs': [{'vnr': f'{i:06d}', 'name': name, 'on': 1}]}]} for i, form in enumerate(rows)])


def test_a_new_form_of_a_known_product_waits_for_its_own_check():
    pages, groups = {'C09CA03': forms_of('tabletti', 'injektioneste, liuos')}, [group('heart', codes=['C09']), group('kidney', codes=['C09'])]
    known, new = {'heart': {'C09CA03': ['Example 5 mg [tabletti]']}, 'kidney': {'C09CA03': ['Example 5 mg [injektioneste, liuos]', 'Example 5 mg [tabletti]']}}, []
    doc = word_groups.build(groups, pages, META, known=known, new=new)
    # What waits is written as its entry will be, and a check for one group says nothing of another one.
    assert new == [('heart', 'C09CA03', 'Example 5 mg [injektioneste, liuos]')]
    assert doc['names'] == {'0': [[], [], ['000001']]} and [m[5:7] for m in doc['medicines']] == [[1, 1], [2, 2]] and [g['rows'] for g in doc['groups']] == [[0], [1]]


def test_the_form_of_a_known_product_is_compared_as_on_the_pages():
    is_known = lambda form, *known: word_groups.is_known({'name': 'Example', 'strength': '5 mg', 'form': form}, known)
    # Two spellings with one English name are one form (form_key in scripts/substances.py).
    assert is_known('injektio/infuusioneste, liuos', 'Example 5 mg [injektio-/infuusioneste, liuos]') and is_known('Tabletti', 'Example 5 mg [tabletti]')
    assert not is_known('depottabletti', 'Example 5 mg [tabletti]') and not is_known('tabletti', 'Example 5 mg [tabletti, kalvopäällysteinen]')
    # A form that the register does not tell is not guessed: it is an entry of its own, without a form.
    assert [is_known(form, entry) for form in ('', 'tabletti') for entry in ('Example 5 mg', 'Example 5 mg [tabletti]')] == [True, False, False, True]


def test_each_form_has_its_own_kind_of_packages():
    pages = {'M01AE02': forms_of('tabletti', 'geeli', 'tabletti')}
    known = {'gout': {'M01AE02': ['Example 5 mg [geeli]', 'Example 5 mg [tabletti] (prescription)']}}
    left = {'M01AE02': [{'vnr': vnr, 'name': 'Example', 'strength': '5 mg', 'form': form} for vnr, form in (('000007', 'tabletti'), ('000008', 'geeli'))]}
    supply, new = {'000000': 'prescription', '000001': 'self-care', '000002': 'self-care', '000007': 'self-care', '000008': 'self-care'}, []
    doc = word_groups.build([group('gout', codes=['M01AE02'])], pages, META, known=known, new=new, supply=supply, left=left)
    assert doc['names'] == {'0': [[], [], ['000002', '000007']]} and new == []


def test_a_listed_package_without_a_page_waits_when_its_form_or_product_is_not_checked():
    left = {'M01AE02': [{'vnr': vnr, 'old': old, 'name': name, 'strength': '5 mg', 'form': form, 'on': on} for vnr, old, name, form, on in (
        ('000007', [], 'Example', 'tabletti', True), ('000008', ['000018'], 'Example', 'geeli', True), ('000009', [], 'Other', 'tabletti', True), ('000010', [], 'Example', 'geeli', False),
        ('000011', [], 'Third', 'tabletti', True))]}
    new, known = [], {'gout': {'M01AE02': ['Example 5 mg [tabletti]']}}
    doc = word_groups.build([dict(group('gout', codes=['M01AE02']), without={'M01AE02': ['Third']})], {'M01AE02': forms_of('tabletti')}, META, known=known, new=new, left=left)
    assert doc['names'] == {'0': [[], ['Third'], ['000008', '000009', '000018']]} and new == [('gout', 'M01AE02', 'Example 5 mg [geeli]'), ('gout', 'M01AE02', 'Other 5 mg [tabletti]')]


def test_the_list_for_the_alert_has_a_listed_package_without_a_page_as_the_build_does(tmp_path, monkeypatch):
    assert word_groups.waiting_products(tmp_path) is None
    (tmp_path / 'a').mkdir()
    (tmp_path / 'a/C02.json').write_text(json.dumps(dict(META, pages={'C02AC05': page(1)})), encoding='utf-8')
    (tmp_path / 'current.json').write_text(json.dumps({'events': [{'NordicArticleNumber': number} for number in ('000000', '000007')]}), encoding='utf-8')
    product = lambda ref, name: f'<Laakevalmiste id="{ref}"><Kauppanimi>{name}</Kauppanimi><Vahvuus>5 mg</Vahvuus><HUM>1</HUM><ATC-koodi id="C02AC05" value="moksonidiini"/><Laakemuoto id="1" value="tabletti"/></Laakevalmiste>'
    package = lambda ref, number: f'<Pakkaus Laakevalmiste-ref="{ref}"><VNR-numero>{number}</VNR-numero><Kaupanolo><Kaupan>0</Kaupan></Kaupanolo></Pakkaus>'
    # Only the first of the two packages without a page is on the shortage list.
    (tmp_path / 'register.xml').write_text(f'<Perusrekisteri>{package("p1", "000007")}{package("p2", "000008")}{product("p1", "Listed")}{product("p2", "Other")}</Perusrekisteri>', encoding='utf-8')
    for name, value in (('SOURCE', {'groups': [group()], 'own_use': {}}), ('KNOWN', {'pressure': {'C02AC05': ['Moxon [tabletti]']}})):
        (tmp_path / f'{name}.json').write_text(json.dumps(value), encoding='utf-8')
        monkeypatch.setattr(word_groups, name, tmp_path / f'{name}.json')
    assert word_groups.waiting_products(tmp_path, tmp_path / 'register.xml') == [('pressure', 'C02AC05', 'Listed 5 mg [tabletti]')]


def test_entries_of_one_product_that_do_not_agree_let_nothing_in():
    names = ['Example 5 mg [injektio-/infuusioneste, liuos]', 'example 5 mg [injektio/infuusioneste, liuos] (prescription)']
    p = {'name': 'Example', 'strength': '5 mg', 'form': 'injektio-/infuusioneste, liuos'}
    assert [word_groups.counts_as(p, x) for x in (names[:1], names[1:], names, names[::-1])] == ['', 'prescription', None, None]
    faults = lambda entries: word_groups.known_faults([group('gout', codes=['M01AE02'])], {}, {'gout': {'M01AE02': entries}})
    assert faults(names) == ['gout: example 5 mg has entries that do not agree'] and faults([names[0], names[1].removesuffix(' (prescription)')]) == []


def kinds(*packs, form=('tabletti', 'Tablet')):
    """A page with packages of one strength: (number, name, more fields)."""
    return dict(page(), fi='naprokseeni', en='Naproxen', forms=[{'fi': form[0], 'en': form[1], 'strengths': [{'strength': '250 mg', 'packs': [dict({'vnr': number, 'name': name}, **more) for number, name, more in packs]}]}])


def test_only_the_packages_of_the_marked_kind_count():
    pages = {'M01AE02': kinds(('000001', 'Pronaxen', {'on': 1}), ('000002', 'Pronaxen', {'on': 1, 'old': ['000009']}), ('000003', 'Pronaxen', {}), ('000004', 'Pronaxen', {'on': 1}))}
    # The register does not tell the status of the last two: one is missing and one has no value.
    supply, new = {'000001': 'prescription', '000002': 'self-care', '000003': None}, []
    groups = [group(id, codes=['M01AE02']) for id in ('gout', 'headache', 'fever')]
    known = {'gout': {'M01AE02': ['Pronaxen 250 mg [tabletti] (prescription)']}, 'headache': {'M01AE02': ['Pronaxen 250 mg [tabletti] (self-care)']}, 'fever': {'M01AE02': ['Pronaxen 250 mg [tabletti]']}}
    doc = word_groups.build(groups, pages, META, known=known, new=new, supply=supply)
    assert [m[5:] for m in doc['medicines']] == [[1, 1, ['vain reseptipakkaukset', 'prescription packages only', 0]], [1, 1, ['vain itsehoitopakkaukset', 'self-care packages only', 0]], [3, 4]]
    # An earlier number of a package that does not count is left out too, and nothing of it waits for a check.
    assert doc['names'] == {'0': [[], [], ['000002', '000003', '000004', '000009']], '1': [[], [], ['000001', '000003', '000004']]} and new == []
    # A package that has left the market has no page, and can still be on the shortage list: the other kind is left out there too, and a product without a mark is not.
    left = {'M01AE02': [{'vnr': vnr, 'name': 'Pronaxen', 'strength': '250  mg', 'form': ''} for vnr in ('000001', '000005', '000006')]}
    doc = word_groups.build(groups, pages, META, known=known, supply={**supply, '000005': 'prescription', '000006': 'self-care'}, left=left)
    assert doc['names'] == {'0': [[], [], ['000002', '000003', '000004', '000006', '000009']], '1': [[], [], ['000001', '000003', '000004', '000005']]}
    # Without any status no package counts for a use of one kind, and the medicine is not in the group.
    assert [g['id'] for g in word_groups.build(groups, pages, META, known=known)['groups']] == ['fever']


def test_the_file_says_how_large_each_limit_is():
    pages = {'M01AE02': kinds(('000001', 'Pronaxen', {'old': ['000009']}), ('000002', 'Other', {})), 'M01AE01': strengths('Burana', '400 mg')}
    groups = [dict(group('gout', codes=['M01AE']), without={'M01AE02': ['Third', 'Fourth']}), dict(group('pain', codes=['M01AE02']), only={'M01AE02': ['Other']})]
    doc = word_groups.build(groups, pages, META, known={'gout': {'M01AE02': ['Other 250 mg [tabletti]'], 'M01AE01': ['Burana 400 mg']}, 'pain': {'M01AE02': ['Other 250 mg [tabletti]']}})
    assert doc['names'] == {'1': [[], ['Third', 'Fourth'], ['000001', '000009']], '2': [['Other'], []]} and doc['limits'] == {'1': [0, 2, 2], '2': [1, 0, 0]}


def test_a_row_says_when_only_one_kind_of_packages_counts():
    supply = {'000001': 'prescription', '000002': 'self-care', '000003': 'prescription', '000004': 'self-care'}
    build = lambda names, *packs, **more: word_groups.build([dict(group('gout', codes=['M01AE02']), **more)], {'M01AE02': kinds(*packs)}, META, known={'gout': {'M01AE02': names}}, supply=supply)['medicines'][0]
    both = [('000001', 'Pronaxen', {}), ('000002', 'Pronaxen', {})]
    # Another product with a self-care package that counts: the words are for some of the products.
    assert build(['Pronaxen 250 mg [tabletti] (prescription)', 'Other 250 mg [tabletti]'], *both, ('000004', 'Other', {}))[6:] == [2, ['Pronaxen: vain reseptipakkaukset', 'Pronaxen: prescription packages only', 0]]
    assert build(['Pronaxen 250 mg [tabletti] (prescription)', 'Other 250 mg [tabletti]'], *both, ('000003', 'Other', {}))[6:] == [2, ['vain reseptipakkaukset', 'prescription packages only', 0]]
    # More than one product of one kind only: they are not named.
    two = [*both, ('000003', 'Second', {}), ('000005', 'Second', {}), ('000004', 'Other', {})]
    supply['000005'] = 'self-care'
    assert build(['Pronaxen 250 mg [tabletti] (prescription)', 'Second 250 mg [tabletti] (prescription)', 'Other 250 mg [tabletti]'], *two)[6:] == [3, ['osasta valmisteita vain reseptipakkaukset', 'prescription packages only for some products', 0]]
    # Nothing is left out: nothing to say.
    assert build(['Pronaxen 250 mg [tabletti] (prescription)'], both[0])[6:] == [1]
    # The words follow the name of the most common product.
    names = ['Aa', 'Bb', 'Cc', 'Dd']
    row = build(['Pronaxen 250 mg [tabletti] (prescription)', *(f'{x} 250 mg [tabletti]' for x in names)], *both, *((f'00001{i}', x, {}) for i, x in enumerate(names)), only={'M01AE02': ['Pronaxen', *names]})
    assert row[3] == '' and row[7][2] == 0 and re.fullmatch(r'\w+ ym\.; Pronaxen: vain reseptipakkaukset', row[7][0]) and re.fullmatch(r'\w+ and others; Pronaxen: prescription packages only', row[7][1])


def test_the_words_about_the_packages_stay_beside_what_tells_two_rows_apart():
    pages = {'M01AE02': kinds(('000001', 'Pronaxen', {}), ('000002', 'Pronaxen', {})), 'M02AA12': kinds(('000003', 'Gel', {}), form=('geeli', 'Gel'))}
    known = {'gout': {'M01AE02': ['Pronaxen 250 mg [tabletti] (prescription)'], 'M02AA12': ['Gel 250 mg [geeli]']}}
    build = lambda supply: [m[7:] for m in word_groups.build([group('gout', codes=['M01AE02', 'M02AA12'])], pages, META, known=known, supply=supply)['medicines']]
    plain, marked = build({'000001': 'prescription', '000002': 'prescription'}), build({'000001': 'prescription', '000002': 'self-care'})
    assert plain[0] and marked[1] == plain[1]
    assert marked[0][0][0].endswith(', vain reseptipakkaukset') and marked[0][0][0].startswith(plain[0][0][0]) and marked[0][0][1].endswith(', prescription packages only')


def test_another_spelling_of_a_strength_is_the_same_known_product():
    """The page writes the most common spelling of a strength, so that of a product changes when another package comes or goes."""
    is_known = lambda name, strength, *known: word_groups.is_known({'name': name, 'strength': strength}, known)
    assert is_known('Fortibec', '100 / 6 mikrog/annos', 'Fortibec 100 / 6 mikrog / annos') and is_known('Oftastad comp', '50 mikrog/ml + 5 mg/ml', 'Oftastad comp 50 mikrog/ml+ 5 mg/ml')
    assert is_known('Bimatoprost STADA', '0,3 mg/ml', 'Bimatoprost Stada 0.3 mg/ml') and is_known('Mirena', '', 'Mirena')
    assert not any((is_known('Abilify', '', 'Abilify 5 mg'), is_known('Abilify', '10 mg', 'Abilify 5 mg'), is_known('Abilify', '5 mg', 'Abilify Maintena 5 mg'), is_known('Abilify Maintena', '5 mg', 'Abilify 5 mg'), is_known('Abil', '5 mg', 'Abilify 5 mg')))


def test_the_list_of_known_products_fits_the_groups():
    assert word_groups.known_faults(GROUPS, OWN_USE, KNOWN) == []


@pytest.mark.parametrize('known, fault', [
    ({}, 'heart: C09 has no known product'), ({'heart': {'C09AA04': ['A 8 mg'], 'C02AC05': ['B']}}, 'heart: known products of C02AC05, which is not of the group'),
    ({'heart': {'C09AA04': ['Coversyl 10 mg']}}, 'heart: Coversyl 10 mg is known and left out'), ({'heart': {'C09AA04': ['A', 'A']}}, 'heart: A is written twice'),
    # A mark for one kind of packages: with the product a second time, on a product that is left out, and mistyped.
    ({'heart': {'C09AA04': ['A 5 mg', 'A 5 mg (prescription)']}}, 'heart: A 5 mg is written twice'), ({'heart': {'C09AA04': ['Coversyl 10 mg (self-care)']}}, 'heart: Coversyl 10 mg is known and left out'),
    ({'heart': {'C09AA04': ['A 5 mg [tabletti', 'A 5 mg [geeli]', 'A 5 mg [tabletti] (self-care)']}}, 'heart: A 5 mg [tabletti has a form that cannot be read'),
    ({'heart': {'C09AA04': ['A 5 mg [geeli] (prescription)', 'A 5 mg [geeli]']}}, 'heart: A 5 mg [geeli] is written twice'), ({'heart': {'C09AA04': ['Coversyl 10 mg [tabletti]']}}, 'heart: Coversyl 10 mg [tabletti] is known and left out'),
    ({'heart': {'C09AA04': ['A 5 mg (resepti)']}}, 'heart: A 5 mg (resepti) ends with an unknown mark'),
    ({'heart': {'C09AA04': []}, 'sartan': {}}, 'sartan: known products, but it is not a group for an illness'), ({'heart': {'C09AA04': []}, 'none': {}}, 'none: known products, but it is not a group for an illness')])
def test_a_fault_in_the_list_of_known_products_is_found(known, fault):
    groups = [dict(group('heart', codes=['C09']), without={'C09AA04': ['Coversyl 10 mg']}), dict(group('sartan', codes=['C09C']), kind=True)]
    assert word_groups.known_faults(groups, {}, known) == [fault]


def test_the_status_of_a_package_is_read_from_the_register(tmp_path):
    import build
    pack = lambda number, *status: f'<Pakkaus Laakevalmiste-ref="P"><VNR-numero>{number}</VNR-numero>{"".join(status)}<Kaupanolo><Kaupan>1</Kaupan></Kaupanolo></Pakkaus>'
    rx, otc, other = ('<Reseptistatus listname="Legal Status of Supply Package" id="R" value="Resepti"/>', '<Reseptistatus listname="Legal Status of Supply Package" id="K" value="Itsehoito"/>', '<Reseptistatus id="X" value="?"/>')
    path, found = tmp_path / 'register.xml', {}
    # Two records of a number that disagree, or of which one says nothing, leave the status unknown, in any order.
    path.write_text(f'<r><Laakevalmiste id="P"><Kauppanimi>N</Kauppanimi></Laakevalmiste>{pack("000001", rx)}{pack("000002", otc)}{pack("000003", other)}{pack("000004")}'
                    f'{pack("000005", rx)}{pack("000005", otc)}{pack("000006")}{pack("000006", otc)}{pack("000007", rx)}{pack("000007", rx)}</r>', encoding='utf-8')
    build.register(path, set(), packs=found, day='2026-12-05')
    assert {number: p['supply'] for number, p in found.items() if 'supply' in p} == {'000001': 'prescription', '000002': 'self-care', '000007': 'prescription'}


def test_the_build_warns_when_the_register_does_not_tell_the_status(tmp_path, monkeypatch, capsys):
    assert publish(tmp_path, monkeypatch, [group()]) == [] and '1 packages have no prescription status' in capsys.readouterr().out


@pytest.mark.parametrize('id, code', [('hives', 'C09CA03'), ('gout', 'C09CA01'), ('high-blood-sugar', 'A02BC02')])
def test_a_wrong_medicine_that_is_added_to_a_group_is_noticed(id, code):
    groups = [dict(g, codes=[*g['codes'], code]) if g['id'] == id else g for g in GROUPS]
    assert word_groups.known_faults(groups, OWN_USE, KNOWN) == [f'{id}: {code} has no known product']


# A page that the build made and that is not in the files, and a page too many, are faults as well: a group without its medicine would look whole.
@pytest.mark.parametrize('groups, generated_at, codes', [([group(codes=['x'])], META['generated_at'], ['C02AC05']), ([group()], 'another build', ['C02AC05']), ([group()], META['generated_at'], ['C02AC05', 'C02CA01']), ([group()], META['generated_at'], [])])
def test_nothing_is_written_with_a_fault_or_from_another_build(tmp_path, monkeypatch, capsys, groups, generated_at, codes):
    assert publish(tmp_path, monkeypatch, groups, generated_at, codes)
    assert not (tmp_path / 'words.json').exists() and '::warning::' in capsys.readouterr().out


def test_the_groups_have_no_fault():
    assert word_groups.faults(GROUPS, OWN_USE) == []


def test_the_words_are_no_emergency_and_a_choice_stays_short():
    """A list of medicines is the wrong answer to a word that can mean an emergency now. A word of many groups offers at most six."""
    emergency = re.compile(r'chest pain|heart attack|stroke|anaphyla|overdose|poison|suicid|^rintakipu|sydaninfarkt|sydankohtaus|aivoinfarkt|anafyla|myrkytys|itsemurha|hengenahdistus|shortness of breath')
    count = {}
    for g in GROUPS:
        for word in {word_groups.key(w) for language in ('fi', 'en') for w in g[language]['words']}:
            assert not emergency.search(word), (g['id'], word)
            count[word] = count.get(word, 0) + 1
    assert {word: n for word, n in count.items() if n > 6} == {}


@functools.lru_cache(maxsize=None)
def built_pages():
    return {code: page for path in (SITE / 'a').glob('*.json') for code, page in json.loads(path.read_text(encoding='utf-8'))['pages'].items()}


def build_day():
    """The day in Helsinki on which the site was built: the build reads the register for it, and the newest list can be older."""
    return datetime.fromisoformat(read('summary.json')['generated_at']).astimezone(ZoneInfo('Europe/Helsinki')).date().isoformat()


@functools.lru_cache(maxsize=None)
def register_packs():
    """The packages of the register that the site was built from (`packs` of build.register), on the market or not."""
    packs = {}
    build.register(ROOT / 'data/source/register.xml', set(), packs=packs, day=build_day())
    return packs


@functools.lru_cache(maxsize=None)
def in_register():
    """{code: packages} of the register (word_groups.register_packages). The market state is unknown of a number that gets no page whatever its state, as its records disagree on the code or
    are not all for people (substances.build_pages). A package on the shortage list now has a page whatever its market state, and counts here as one on the market."""
    placed = lambda vnr: all(x['human'] for x in register_packs()[vnr]['products']) and one(x['atc'] for x in register_packs()[vnr]['products'])
    found, owner = word_groups.register_packages(register_packs(), build_day()), owners(register_packs())
    listed = {owner.get(e['NordicArticleNumber']) for e in read('current.json')['events']}
    return {code: [dict(p, market='unknown' if not placed(p['vnr']) else 'yes' if p['vnr'] in listed else p['market']) for p in packages] for code, packages in found.items()}


def off_the_pages(name, exact=False):
    """Is a product on no medicine page because the register has no package of it on the market, or does not settle it? One that is on the market and has no page is a fault. `name` is its name
    and strength, with or without its form, or without `exact` the beginning of it ("Zyban"). The register can write the strength in another way than the page (word_groups.entries_of): 1.5 g and 1500 mg."""
    same = (lambda p: name in (word_groups.product(p), f'{word_groups.product(p)} {p["form"]}')) if exact else lambda p: word_groups.of_product(word_groups.product(p), [name], p['form'])
    called = lambda packages: [p for p in packages if same(p) or word_groups.entries_of(p, [name])]
    there = [p for packages in in_register().values() for p in called(packages)]
    return not any(called(word_groups.strengths_of(page)) for page in built_pages().values()) and bool(there) and not any(map(needs_a_page, there))


def needs_a_page(p):
    """Is a package of the register on the market or on the shortage list (in_register), with a number? The others have no page of their own (substances.py)."""
    return p['market'] == 'yes' and not p['vnr'].startswith('#')


def other_kind_only(id, name):
    """Has the group a product for only its prescription or only its self-care packages, and are all its packages on the medicine pages, and all in the register that need a page, of the other kind?"""
    called = lambda pages: [(p, KNOWN.get(id, {}).get(code, ())) for code, packages in pages.items() for p in packages if word_groups.of_product(word_groups.product(p), [name], p['form'])]
    packs = called({code: word_groups.strengths_of(page) for code, page in built_pages().items()})
    return bool(packs) and all((marks := word_groups.marks_of(p, names)) and not marks & {'', register_packs()[p['vnr']].get('supply')}
                               for p, names in packs + [x for x in called(in_register()) if needs_a_page(x[0])])


def on_market(id, code):
    """Is a package of a code that counts in the group on a medicine page? A product that nobody has checked for the group does not count, and neither does the other kind of package."""
    g = next(g for g in GROUPS if g['id'] == id)
    only, without, names = g.get('only', {}).get(code), word_groups.left_out(code, g, OWN_USE), KNOWN.get(id, {}).get(code, ())
    for p in word_groups.strengths_of(built_pages().get(code, {'forms': []})) if word_groups.belongs(code, g) else ():
        kind = '' if g.get('kind') else word_groups.counts_as(p, names)
        if (not only or word_groups.of_product(word_groups.product(p), only, p['form'])) and not word_groups.of_product(word_groups.product(p), without, p['form']) and (
                kind == '' or kind and register_packs()[p['vnr']].get('supply') == kind):
            return True
    return False


def products_of(id, forms=False):
    """The products of a group in the built file, each as its name and strength, and as its name, strength and form; with `forms` as (name and strength, form)."""
    doc, pages, found = read('words.json'), built_pages(), set()
    assert id in {g['id'] for g in GROUPS}
    for i in next((g['rows'] for g in doc['groups'] if g['id'] == id), ()):   # no rows when all its medicines have left the market
        only, without, waiting = [*doc['names'].get(str(i), [[], []]), []][:3]
        for p in word_groups.strengths_of(pages[doc['medicines'][i][0]]):
            label, form = word_groups.product(p), p['form']
            if p['vnr'] not in waiting and (not only or word_groups.of_product(label, only, form)) and not word_groups.of_product(label, without, form):
                found |= {(label, form)} if forms else {label, f'{label} {form}'}
    return found


@built
def test_medicines_for_opposite_conditions_and_for_another_use_are_not_in_one_answer():
    doc = read('words.json')
    codes = {g['id']: {doc['medicines'][i][0] for i in g['rows']} for g in doc['groups']}
    for id, right in (('underactive-thyroid', {'H03AA01'}), ('overactive-thyroid', {'C07AA05', 'C07AB02', 'C07AB03', 'H03BB01'}), ('low-blood-sugar', {'B05BA03', 'H04AA01'})):
        assert codes.get(id, set()) <= right and not any(on_market(id, code) for code in right - codes.get(id, set())), id
    assert not codes.get('low-blood-sugar', set()) & codes['high-blood-sugar']
    has = lambda id, name: any(word_groups.of_product(p, [name]) for p in products_of(id))
    # A product and the only uses that it is approved for: (in this group, and not in that one).
    for name, right, wrong in [('Zyban', 'quit-smoking', 'depression'), ('Loxentia', 'incontinence', 'depression'), ('Oracea', 'rosacea', 'antibiotic'), ('Skyrizi 600 mg', 'bowel-disease', 'psoriasis'), ('Emconcor Chf', 'heart-failure', 'blood-pressure'),
                               ('ZYPADHERA', 'psychosis', 'bipolar'), ('Kyleena', 'birth-control', 'periods'), ('Wegovy', 'weight', 'diabetes'), ('Dormicum', 'sleep', 'epilepsy'), ('Sandimmun 50 mg/ml', 'transplant', 'eczema')]:
        assert (has(right, name) or off_the_pages(name)) and not has(wrong, name), name
    assert [id for id in codes if any(has(id, name) for name in ('Hemangiol', 'XGEVA', 'Revatio', 'Tadalafil Aop', 'Zeffix', 'Octostim'))] == []


# The approved uses of a product (section 4.1 of its product information at Fimea or EMA): the groups that have it, and the groups that do not.
APPROVED = [
    ('Pimafucort', 'fungus ear-canal-infection foot-fungus', 'eczema'), ('Konact 20 mg/g', '', 'fungus'), ('Ketoconazol Ratiopharm 20 mg/ml', '', 'fungus'),
    ('Aripiprazol Stada 5 mg', 'psychosis', 'bipolar'), ('Aripiprazol Stada 10 mg', 'psychosis', 'bipolar'), ('Aripiprazol Stada 15 mg', 'psychosis', 'bipolar'),
    ('Aripiprazol Stada 30 mg', 'psychosis', 'bipolar'), ('Aripiprazol Stada 1 mg/ml', 'psychosis', 'bipolar'),
    ('Citalopram-Ratiopharm 10 mg', 'depression', 'anxiety'), ('Citalopram-Ratiopharm 20 mg', 'depression', 'anxiety'), ('Citalopram-Ratiopharm 40 mg', 'depression', 'anxiety'),
    ('Diovan 160 mg', 'blood-pressure heart-failure', ''), ('Diovan 320 mg', 'blood-pressure', 'heart-failure'), ('Valsarstad 320 mg', 'blood-pressure', 'heart-failure'),
    ('Valsartan Actavis 320 mg', 'blood-pressure', 'heart-failure'), ('Valsartan Krka 320 mg', 'blood-pressure', 'heart-failure'),
    ('Perindopril Krka 8 mg', 'blood-pressure', 'heart-failure'), ('Perindopril Orion 8 mg', 'blood-pressure', 'heart-failure'), ('Perindopril Ratiopharm 8 mg', 'blood-pressure', 'heart-failure'),
    ('Coversyl Novum 10 mg', 'blood-pressure', 'heart-failure'), ('Medipam 5 mg', 'anxiety sleep', 'epilepsy'), ('Medipam 10 mg', 'anxiety', 'epilepsy'),
    ('Furosemid hameln 10 mg/ml', '', 'blood-pressure'), ('Furosemide Norameda 10 mg/ml', '', 'blood-pressure'), ('Toilax Yhdistelmäpakkaus', '', 'constipation'), ('Toilax 5 mg', 'constipation', ''),
    ('Prednison 5 mg', 'rheumatism allergy', 'bowel-disease hives'), ('Prednisolon 5 mg', 'bowel-disease allergy', 'hives gout joints'), ('Melatonin Glenmark 3 mg', '', 'sleep'),
    ('Ibuprofen Sandoz 600 mg', 'joints rheumatism pain', 'fever migraine migraine-prevention gout headache toothache period-pain back-pain muscle-pain joint-pain'), ('Ibuprofen B. Braun 600 mg', 'pain', 'fever rheumatism'), ('Di-Adreson F Aquosum 25 mg', 'rheumatism allergy', 'bowel-disease hives'),
    ('Rivaroxaban Sandoz 2.5 mg', 'blood-thinner', 'atrial-fibrillation'), ('Rivaroxaban Krka 10 mg', 'blood-thinner', 'atrial-fibrillation'), ('Xarelto 1 mg/ml', 'blood-thinner', 'atrial-fibrillation'),
    ('Xarelto 15 mg', 'blood-thinner atrial-fibrillation', ''), ('Rivaroxaban Stada 20 mg', 'blood-thinner atrial-fibrillation', ''), ('Dabigatran etexilate Krka 75 mg', 'blood-thinner', 'atrial-fibrillation'),
    ('Dabigatran etexilate Sandoz 110 mg', 'blood-thinner atrial-fibrillation', ''), ('Apixaban Orion 2.5 mg', 'blood-thinner atrial-fibrillation', ''),
    ('Tenoprin 25 mg', 'migraine migraine-prevention overactive-thyroid', 'heart-failure underactive-thyroid'), ('Atenblock 50 mg', 'migraine migraine-prevention overactive-thyroid', 'heart-failure underactive-thyroid'),
    ('Propral 10 mg', 'overactive-thyroid migraine-prevention angina', 'underactive-thyroid blood-pressure'), ('Propral 40 mg', 'overactive-thyroid migraine-prevention angina blood-pressure', 'glaucoma'), ('Ranoprin 40 mg', 'overactive-thyroid glaucoma', 'underactive-thyroid glaucoma-drops'), ('Metoprolin 100 mg', 'overactive-thyroid', 'underactive-thyroid'),
    ('Seloken Zoc 95 mg', 'migraine-prevention', 'overactive-thyroid'), ('RINVOQ 30 mg', 'patchy-hair-loss', 'hair-loss'), ('Napromex 500 mg', 'rheumatism joints migraine migraine-prevention gout pain', 'back-pain muscle-pain joint-pain'), ('Pronaxen 25 mg/ml', 'rheumatism joints gout', ''),
    ('Glucos B. Braun 100 mg/ml', 'low-blood-sugar', 'high-blood-sugar'), ('Glucosteril 100 mg/ml', 'low-blood-sugar', 'high-blood-sugar'), ('Glucos B. Braun 50 mg/ml', '', 'low-blood-sugar'), ('Glucos B. Braun 300 mg/ml', '', 'low-blood-sugar'),
    ('Xeljanz 5 mg', 'rheumatism bowel-disease', ''), ('Xeljanz 10 mg', 'rheumatism bowel-disease', ''), ('Xeljanz 11 mg', 'rheumatism', 'bowel-disease'), ('Xeljanz 1 mg/ml', 'rheumatism', 'bowel-disease'),
    ('RINVOQ 45 mg', 'rheumatism eczema bowel-disease', ''), ('RINVOQ 15 mg', 'rheumatism eczema bowel-disease', ''),
    ('Bisoproact 5 mg', 'heart-failure beta-blocker', 'blood-pressure angina arrhythmia'), ('Bisoprolol Ratiopharm 2.5 mg', 'heart-failure beta-blocker', 'blood-pressure angina arrhythmia'),
    ('Bisoprolol Sandoz 2.5 mg', 'heart-failure beta-blocker', 'blood-pressure angina arrhythmia'), ('Bisoprolol Ratiopharm 5 mg', 'blood-pressure angina beta-blocker', 'heart-failure arrhythmia'),
    ('Emconcor 5 mg', 'blood-pressure angina beta-blocker', 'heart-failure arrhythmia'), ('Bisoprolol Vitabalans 10 mg', 'blood-pressure angina beta-blocker', 'heart-failure arrhythmia'),
    ('Bisoprolol Orion 2.5 mg', 'blood-pressure angina heart-failure beta-blocker', 'arrhythmia'),
    ('Lugesteron 400 mg', '', 'infertility menopause periods'), ('Lugesteron 300 mg', 'infertility', 'menopause periods'), ('Lugesteron 200 mg', 'infertility menopause', 'periods'),
    ('Atarax 25 mg', 'anxiety', 'allergy hives'), ('Atarax 2 mg/ml', 'anxiety', 'allergy hives'), ('Hydroxyzine Orifarm 25 mg', 'anxiety', 'allergy hives'),
    ('Metohexal 23.75 mg', 'heart-failure blood-pressure beta-blocker', 'migraine migraine-prevention angina arrhythmia'), ('Metoprolol Orion 23.75 mg', 'heart-failure blood-pressure beta-blocker', 'migraine migraine-prevention angina arrhythmia'),
    ('Metohexal 47.5 mg', 'heart-failure blood-pressure beta-blocker migraine migraine-prevention angina arrhythmia', ''), ('Metoprolin 50 mg', 'blood-pressure beta-blocker migraine migraine-prevention angina arrhythmia', 'heart-failure'),
    ('Aerinaze 2.5 mg / 120 mg', 'allergy allergy-tablet antihistamine blocked-nose', 'hives cold-nose'), ('Acriseu 8 mg / 60 mg', 'allergy allergy-tablet antihistamine blocked-nose', 'hives cold-nose'),
    ('Fluanxol 0.5 mg', 'psychosis depression', ''), ('Fluanxol 1 mg', 'psychosis depression', ''), ('Fluanxol 5 mg', 'psychosis', 'depression'),
    ('Doximed 100 mg', 'antibiotic acne pneumonia sinus-infection ear-infection throat-infection lyme-disease', 'malaria'), ('Doximed 150 mg', 'antibiotic acne', 'malaria'), ('Doxitin 100 mg', 'antibiotic acne pneumonia lyme-disease', 'malaria sinus-infection ear-infection throat-infection'), ('Doxitin 150 mg', 'antibiotic acne', 'malaria'),
    ('Doximycin 100 mg', 'antibiotic pneumonia sinus-infection ear-infection throat-infection lyme-disease', 'acne malaria'), ('Doximycin 150 mg', 'antibiotic', 'acne malaria'),
    ('Norflex 100 mg', 'neck-pain back-pain muscle-pain muscle-spasm', 'shoulder-pain sciatica joint-pain'), ('Celeston Chronodose (3+3) mg/ml', 'neck-pain sciatica psoriasis rheumatism patchy-hair-loss allergy gout joints back-pain', 'shoulder-pain hair-loss hives muscle-pain joint-pain'), ('Piroxin 0.5 %', 'neck-pain shoulder-pain joints back-pain muscle-pain joint-pain pain-gel', 'sciatica gout'),
    ('Ketesse 25 mg', 'neck-pain shoulder-pain sciatica headache toothache period-pain back-pain muscle-pain joint-pain', ''), ('Ketesse 50 mg / 2 ml', 'back-pain pain', 'neck-pain shoulder-pain sciatica headache toothache period-pain muscle-pain joint-pain'), ('Panadol 500 mg', 'neck-pain shoulder-pain sciatica pain headache toothache period-pain back-pain muscle-pain joint-pain', 'gout joints pain-gel pain-patch'),
    ('V-Pen Mega 1000000 IU', 'pneumonia sinus-infection ear-infection throat-infection', 'lyme-disease'), ('Amoxin 500 mg', 'pneumonia sinus-infection ear-infection throat-infection lyme-disease', 'impetigo'),
    ('Doxycycline Macure 20 mg/ml', 'pneumonia lyme-disease', 'sinus-infection ear-infection throat-infection'), ('Oracea 40 mg', '', 'pneumonia sinus-infection ear-infection throat-infection lyme-disease'),
    ('Clindamycin Kalceks 150 mg/ml', 'sinus-infection', 'pneumonia ear-infection throat-infection'), ('Roxithromycin Sandoz 150 mg', 'pneumonia ear-infection throat-infection impetigo', 'sinus-infection lyme-disease'),
    ('Levofloxacin Fresenius Kabi 5 mg/ml', 'pneumonia', 'sinus-infection'), ('Zithromax IV 500 mg', 'pneumonia', 'sinus-infection ear-infection throat-infection'), ('Zomylac 80 mg/ml + 16 mg/ml', 'antibiotic', 'pneumonia sinus-infection ear-infection'),
    ('Fucidin 2 %', 'impetigo antibiotic-cream ear-canal-infection', ''), ('Bacibact 500 IU / g + 5 mg / g', 'impetigo', ''),
    ('Hydrex Semi 25 mg', 'fluid-retention heart-failure', ''), ('Vesix 40 mg', 'fluid-retention heart-failure', ''), ('Vesix Special 500 mg', 'diuretic', 'heart-failure fluid-retention'), ('Furesis 500 mg', 'heart-failure', 'fluid-retention'),
    ('Natrilix 2.5 mg', 'blood-pressure', 'fluid-retention'), ('Inspra 25 mg', 'heart-failure', 'fluid-retention'), ('Amitrid 5 mg / 50 mg', 'fluid-retention heart-failure', ''),
    ('Enanton Depot Dual 3.75 mg', 'endometriosis', ''), ('Enanton Depot Dual 11.25 mg', '', 'endometriosis'), ('Procren Depot PDS 11.25 mg', 'endometriosis', ''), ('Procren Depot PDS 30 mg', '', 'endometriosis'),
    ('Zoladex 3.6 mg', 'endometriosis infertility', ''), ('Zoladex 10.8 mg', 'endometriosis', 'infertility'),
    ('Perlinganit 1 mg/ml', 'heart-failure', ''), ('Transiderm-Nitro 5 mg / 24 tuntia', 'angina', 'heart-failure'), ('Dinit 1.25 mg/annos', 'heart-failure', ''), ('Ismox 20 mg', 'heart-failure', ''), ('Imdur 60 mg', 'angina', 'heart-failure'),
    ('Xalatan 50 mikrog/ml', 'glaucoma glaucoma-drops', ''), ('Triptyl 25 mg', 'night-urination', ''),
    ('Botox 100 Allergan-yksikköä', 'incontinence', ''), ('Dysport 500 U', 'incontinence', ''), ('Xeomin 100 yksikköä', '', 'incontinence'), ('Cemisiana 0.03 mg / 2 mg', 'acne', ''), ('Kelzyn 2 mg/0.02 mg', '', 'acne'),
    ('Locoid 0.1 %', 'psoriasis', ''), ('Hydrocortison 1 %', 'psoriasis', ''), ('Depo-Medrol 40 mg/ml', 'psoriasis bowel-disease patchy-hair-loss allergy gout joints', 'transplant hair-loss hives'), ('Medrol 16 mg', 'transplant bowel-disease', 'psoriasis'),
    # One product of each substance of the groups for an infection and of the glaucoma drops.
    ('Amorion 100 mg/ml', 'pneumonia sinus-infection ear-infection throat-infection lyme-disease', ''),
    ('Benzylpenicillin Panpharma 0.6 g', 'pneumonia sinus-infection ear-infection throat-infection lyme-disease', ''), ('Oricyclin 500 mg', 'pneumonia sinus-infection ear-infection throat-infection', 'lyme-disease'),
    ('A-Pen 1 g', 'pneumonia sinus-infection ear-infection throat-infection', 'lyme-disease'), ('V-Pen 1500 1500000 IU', 'pneumonia sinus-infection ear-infection throat-infection', 'lyme-disease'),
    ('Kefalex 500 mg', 'pneumonia sinus-infection ear-infection throat-infection', 'lyme-disease'), ('Abboticin 1 g', 'pneumonia sinus-infection ear-infection throat-infection', 'lyme-disease'),
    ('Azithromycin Krka 250 mg', 'pneumonia sinus-infection ear-infection throat-infection', 'lyme-disease'), ('Clindamycin MIP 150 mg/ml', 'pneumonia sinus-infection ear-infection throat-infection', 'lyme-disease'),
    ('Amorion Comp 500 mg / 125 mg', 'pneumonia sinus-infection ear-infection', 'throat-infection lyme-disease'), ('Ceftriaxon Fresenius Kabi 1 g', 'pneumonia ear-infection lyme-disease', 'sinus-infection throat-infection'),
    ('Cotrim 80 mg / 400 mg', 'pneumonia sinus-infection ear-infection', 'throat-infection lyme-disease'),
    ('Clarithromycin Krka 250 mg', 'pneumonia sinus-infection throat-infection', 'ear-infection lyme-disease'), ('Ciprofloxacin Fresenius Kabi 2 mg/ml', 'pneumonia sinus-infection ear-infection', 'throat-infection lyme-disease'),
    ('Cefotaxim Mip Pharma 1 g', 'pneumonia lyme-disease', 'sinus-infection ear-infection throat-infection'), ('Ceftazidim Fresenius Kabi 1000 mg', 'pneumonia ear-infection', 'sinus-infection throat-infection lyme-disease'),
    ('Ditrim duplo 16 mg/ml + 50 mg/ml', 'sinus-infection ear-infection', 'pneumonia throat-infection lyme-disease'), ('Levofloxacin Krka 500 mg', 'pneumonia sinus-infection', 'ear-infection throat-infection lyme-disease'),
    ('Moxifloxacin Krka 400 mg', 'pneumonia sinus-infection', 'ear-infection throat-infection lyme-disease'), ('Flucloxacillin Orion 500 mg', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Piperacillin/Tazobactam Fresenius Kabi 4 g / 0.5 g', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Cefirion 1500 mg', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'), ('Zavicefta 2 g / 0.5 g', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Cefepim MIP Pharma 1 g', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'), ('EXBLIFEP 2 g / 0.5 g', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Azactam', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'), ('Emblaveo 1.5 g / 0.5 g', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Meropenem B. Braun 1 g', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'), ('Ertapenem Qilu 1 g', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Andatin 500 mg / 500 mg', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'), ('Vaborem 1 g / 1 g', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Recarbrio 500 mg / 500 mg / 250 mg', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'), ('Zevtera 500 mg', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Zinforo 600 mg', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'), ('Fetcroja 1 g', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Zerbaxa 1 g / 0.5 g', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'), ('Gensumycin 40 mg/ml', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Vancomycin hameln 1000 mg', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'), ('Fosfomycin Infectopharm 40 mg/ml', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Linezolid Accord 2 mg/ml', 'pneumonia', 'sinus-infection ear-infection throat-infection lyme-disease'),
    ('Alphagan 0.2 % (2 mg/ml)', 'glaucoma glaucoma-drops', ''), ('Isopto Carpine 20 mg/ml', 'glaucoma glaucoma-drops', ''), ('Trusopt 20 mg/ml', 'glaucoma glaucoma-drops', ''), ('AZOPT 10 mg/ml', 'glaucoma glaucoma-drops', ''),
    ('SIMBRINZA 10 mg/ml + 2 mg/ml', 'glaucoma glaucoma-drops', ''), ('Timosan 1 mg/g', 'glaucoma glaucoma-drops', ''), ('Betoptic 5 mg/ml', 'glaucoma glaucoma-drops', ''),
    ('Azarga 10 mg/ml + 5 mg/ml', 'glaucoma glaucoma-drops', ''), ('Catiolanze 50 mikrog/ml', 'glaucoma glaucoma-drops', ''), ('Bimatoprost Sandoz 0.3 mg/ml', 'glaucoma glaucoma-drops', ''),
    ('Izba 30 mikrog/ml', 'glaucoma glaucoma-drops', ''), ('Taflotan 15 mikrog/ml', 'glaucoma glaucoma-drops', ''), ('Roclanda 50 mikrog/ml + 200 mikrog/ml', 'glaucoma glaucoma-drops', ''),
    # The main use of these is another one, and section 4.1 names the illness as a use of its own.
    ('Serenase 1 mg', 'bipolar psychosis mania', ''), ('Serenase 2 mg/ml', 'bipolar', ''), ('Serenase 5 mg/ml', '', 'bipolar'), ('Serenase Depot 50 mg/ml', 'psychosis', 'bipolar'), ('Azona 50 mg', 'sleep depression', ''), ('Tolvon 30 mg', 'depression', 'sleep'),
    ('Antrex 15 mg', 'anaemia', ''), ('Betadine 10 mg/ml', 'sore-throat', 'fungus'), ('Ovestin 2 mg', 'infertility menopause', ''), ('Ovestin 0.5 mg', 'menopause', 'infertility'), ('Deca-Durabolin 50 mg/ml', 'osteoporosis', ''),
    ('Terolut 10 mg', 'period-pain periods', ''), ('Orgametril 5 mg', 'period-pain periods', ''), ('Mirena 20 mikrog / 24 tuntia', 'period-pain periods hormonal-coil', ''), ('Librax 5 mg / 2.5 mg', 'period-pain benzodiazepine', 'incontinence'), ('Kyleena 19.5 mg', 'hormonal-coil', 'period-pain'),
    ('OFTAN STARINE 0.5 mg/ml', 'allergy allergy-eyes', ''), ('Terra-Cortril-P 5 mg/ml + 15 mg/ml + 10 000 IU/ml', 'allergy allergy-eyes ear-canal-infection', ''), ('Glitinum', 'migraine-prevention migraine', ''),
    # The text does not name the illness of the group.
    ('Cyklokapron 500 mg', '', 'periods'), ('Caprilon 500 mg', 'periods', ''), ('Carbomix', 'diarrhoea', ''), ('Carbo Medicinalis 250 mg', 'diarrhoea', ''), ('Vicks Vaporub', 'blocked-nose cold-nose', 'cough'), ('Mestinon 60 mg', '', 'constipation'),
    ('Cisordinol 10 mg', 'mania psychosis', 'bipolar'), ('Cisordinol Depot 200 mg/ml', 'psychosis', 'mania'), ('Lamictal 100 mg', 'bipolar', 'mania'), ('Acyclostad 200 mg', 'transplant', ''), ('Acyclostad 800 mg', '', 'transplant'),
    ('Betnovat Scalp 1 mg/ml', 'psoriasis', 'eczema'), ('Dermovat Scalp 0.5 mg/ml', 'psoriasis', 'eczema'), ('Elocon 0.1 % liuos iholle', 'psoriasis', 'eczema'), ('Elocon 0.1 % emulsiovoide', 'eczema', ''), ('Diprosalic 0.5 mg/g + 20 mg/g', 'psoriasis', 'eczema'),
    ('Stesolid 10 mg/annos', 'epilepsy', 'anxiety sleep'), ('Baqsimi 3 mg', 'low-blood-sugar', 'diabetes'),
    # These name the illness for one form or strength only, or as one use of many.
    ('Locoid 0.1 % liuos iholle', 'ear-canal-infection', ''), ('Locoid 0.1 % voide', 'eczema', 'ear-canal-infection'), ('Pronaxen 500 mg', 'periods migraine migraine-prevention gout joints', ''), ('Naprometin 500 mg', 'gout joints pain period-pain', 'periods headache toothache back-pain muscle-pain joint-pain'),
    ('Questran Loc 4 g', 'diarrhoea cholesterol', ''), ('Rinivent 21 mikrog/annos', 'allergy blocked-nose', ''), ('Ibuprofen Farmalider 40 mg/ml', 'sore-throat migraine', 'migraine-prevention'), ('Burana 400 mg', 'headache toothache period-pain back-pain muscle-pain joint-pain', 'sore-throat'),
    ('Valtrex 500 mg', 'transplant', 'anti-rejection'), ('Valcyte 50 mg/ml', 'transplant', ''), ('Cymevene 500 mg', '', 'transplant'), ('Sporanox 100 mg', 'foot-fungus nail-fungus', ''), ('Zyprexa 10 mg injektiokuiva-aine, liuosta varten', 'psychosis', 'bipolar'), ('Zyprexa 10 mg tabletti, päällystetty', 'bipolar', ''), ('Abilify 7.5 mg/ml', 'bipolar', ''),
    # A word for one form or one place gives no other.
    ('Ventoline 1 mg/ml', 'asthma-copd', 'inhaler'), ('Pulmicort 0.5 mg/ml', 'asthma-copd', 'inhaler'), ('Pulmicort Turbuhaler 200 mikrog/annos', 'inhaler asthma-copd', ''), ('Singulair 10 mg', 'asthma-copd allergy', 'inhaler hives'),
    ('Nicotinell 21 mg / 24 tuntia', 'nicotine-patch nicotine-replacement', 'nicotine-gum'), ('Nicotinell Mint 2 mg lääkepurukumi', 'nicotine-gum nicotine-replacement', 'nicotine-patch'), ('Nicotinell Mint 2 mg imeskelytabletti', 'nicotine-replacement', 'nicotine-gum nicotine-patch'), ('Champix 1 mg', '', 'nicotine-replacement'),
    ('Loceryl 5 %', 'nail-fungus', 'foot-fungus'), ('Canespor 10 mg/g', 'nail-fungus foot-fungus', ''), ('Pevisone 1 mg/g + 10 mg/g', '', 'foot-fungus nail-fungus'), ('Fluconazol Fresenius Kabi 2 mg/ml', '', 'foot-fungus nail-fungus'),
    ('Estradot 50 mikrog / 24 tuntia', 'hormone-patch menopause', ''), ('Evorel Conti', 'hormone-patch menopause', ''), ('Progynova 1 mg', 'menopause', 'hormone-patch'), ('PREVYMIS 480 mg', 'transplant', 'anti-rejection'), ('LIVTENCITY 200 mg', 'transplant', 'anti-rejection'), ('Prograf 1 mg', 'transplant anti-rejection', ''),
    ('Otiborin', 'ear-canal-infection ear', 'ear-infection'), ('Avamys 27.5 mikrog/suihke', 'blocked-nose', 'cold-nose'), ('Lariam 250 mg', 'malaria-prevention malaria', ''), ('Artesunate Amivas 110 mg', 'malaria', 'malaria-prevention'),
    ('Trimopan 160 mg', 'antibiotic', 'pneumonia sinus-infection ear-infection throat-infection lyme-disease'), ('Cayston 75 mg', '', 'pneumonia'), ('Oxybutynin Viatris 5 mg', 'night-urination incontinence', ''),
    ('Mannitol Braun 150 mg/ml', 'glaucoma', 'glaucoma-drops'), ('Mitoxantron Ebewe 2 mg/ml', 'ms-disease', ''), ('Opamox 15 mg', 'sleep anxiety', ''),
    ('Oxamin 15 mg', 'sleep', ''), ('Diapam 5 mg', 'sleep anxiety', ''), ('Diazepam Macure 5 mg/ml', '', 'sleep'), ('Tenox 10 mg', 'sleep anxiety', ''),
    ('Tenox 20 mg', 'sleep anxiety', ''), ('Anafranil 25 mg', 'anxiety depression', 'bipolar'), ('Mercaptopurin Orion 50 mg', 'bowel-disease', ''), ('Xaluprine 20 mg/ml', '', 'bowel-disease'),
    ('Mutaflor 100000000 CFU/ml', 'diarrhoea', 'bowel-disease'), ('Mutaflor 2.5-25x10exp 9 CFU', 'bowel-disease', 'diarrhoea'), ('Pratsiol 1 mg', 'prostate blood-pressure', ''),
    ('Solu-Medrol 1 g', 'transplant gout joints', ''), ('Solomet 16 mg', 'transplant allergy', 'hives gout joints'), ('Oradexon 5 mg/ml', 'transplant allergy', 'hives gout joints'), ('Dexavit 4 mg/ml', 'joints', 'transplant nausea allergy gout'),
    ('Deflazacort XGX Pharma 6 mg', 'bowel-disease rheumatism allergy', 'hives gout joints'), ('Solomet 4 mg', 'bowel-disease', 'ms-disease'), ('Betapred 4 mg/ml', 'allergy', 'psoriasis rheumatism hair-loss patchy-hair-loss hives gout joints back-pain muscle-pain joint-pain'), ('Aurorix 150 mg', 'anxiety depression', ''), ('Cetraxal Comp 3 mg/ml + 0.25 mg/ml', 'ear-infection ear', ''), ('Salagen 5 mg', '', 'dry-eyes'),
    ('Peratsin 4 mg', 'nausea psychosis', ''), ('Peratsin Dekanoaatti 108 mg/ml', 'psychosis', 'nausea'),
    ('Burana 600 mg', 'rheumatism migraine migraine-prevention gout joints', ''),
    ('Burana 800 mg', 'rheumatism gout joints', ''),
    ('Ibumax 600 mg', 'rheumatism gout joints headache toothache period-pain', ''),
    ('Ibumetin 600 mg', 'rheumatism migraine migraine-prevention gout joints', ''),
    ('Ibuxin 800 mg', 'rheumatism migraine migraine-prevention gout joints', ''),
    ('Keto 100 mg', 'rheumatism migraine migraine-prevention gout joints pain period-pain', 'headache toothache back-pain muscle-pain joint-pain'),
    ('Motifene Dual 75 mg', 'rheumatism', 'gout joints'),
    ('Voltaren 25 mg/ml', 'rheumatism', 'gout joints'),
    ('Voltaren 50 mg', 'rheumatism pain', 'migraine migraine-prevention gout joints back-pain muscle-pain joint-pain'),
    ('Voltaren Retard 75 mg', 'rheumatism', 'gout joints'),
    ('Dexacur 4 mg/ml', 'rheumatism joints', 'gout'),
    ('Zeqmelit 8 mg', 'rheumatism allergy', 'hives gout joints'),
    ('Ibumax Lysin 400 mg', '', 'rheumatism migraine migraine-prevention'),
    ('Ibutabs 400 mg', '', 'rheumatism migraine migraine-prevention gout joints'),
    ('Burana 20 mg/ml', 'headache toothache', 'rheumatism period-pain'),
    ('Keto 25 mg', '', 'rheumatism migraine migraine-prevention gout joints'),
    ('Ketorin 25 mg', 'back-pain muscle-pain joint-pain', 'rheumatism'),
    ('Voltaren Rapid 50 mg', 'migraine pain period-pain', 'rheumatism migraine-prevention gout joints headache toothache back-pain muscle-pain joint-pain'),
    ('Dicuno 50 mg', 'migraine headache toothache period-pain back-pain muscle-pain joint-pain', 'rheumatism migraine-prevention'),
    ('Dexametason Abcur 4 mg', '', 'rheumatism gout joints'),
    ('Dexamethasone Orifarm 4 mg', '', 'rheumatism'),
    ('Neofordex 40 mg', '', 'rheumatism'),
    # Only self-care packages are on the market, and only the text of the prescription packages names the use.
    ('Ibusal 400 mg', '', 'rheumatism migraine migraine-prevention gout joints'),
    # Migraine is a use of the prescription packages only, which KINDS holds for each product with both kinds.
    ('Ibumax 400 mg', 'migraine', 'migraine-prevention'),
    ('Miranax 550 mg', 'migraine migraine-prevention gout joints', ''),
    ('Ibumax 800 mg', 'migraine gout joints back-pain muscle-pain joint-pain', 'migraine-prevention'),
    ('Burana-Caps 400 mg', 'migraine', ''),
    ('Ibulinecaps 400 mg', 'migraine', 'migraine-prevention'),
    ('Ibuxin rapid 400 mg', 'migraine', 'migraine-prevention'),
    ('Voltaren 100 mg', 'migraine', 'migraine-prevention gout joints'),
    ('Diclomex Rapid 50 mg', 'migraine', 'migraine-prevention'),
    ('Voltaren Retard 100 mg', '', 'migraine migraine-prevention gout joints'),
    ('Clopidogrel Orion 75 mg', 'atrial-fibrillation blood-thinner', ''),
    ('Clopidogrel Krka 75 mg', 'atrial-fibrillation blood-thinner', ''),
    ('Clopidogrel Viatris 75 mg', 'atrial-fibrillation blood-thinner', ''),
    ('Plavix 75 mg', 'atrial-fibrillation blood-thinner', 'anticoagulant'),
    ('Plavix 300 mg', 'atrial-fibrillation blood-thinner', ''),
    ('Grepid 75 mg', 'atrial-fibrillation blood-thinner', ''),
    ('Suprium 50 mg', 'depression psychosis', ''),
    ('Suprium 200 mg', 'depression psychosis', ''),
    ('Biquetan 300 mg', 'depression psychosis', ''),
    ('Seroquel Prolong 50 mg', 'depression psychosis', ''),
    ('Quetiapin Hexal 200 mg', 'depression psychosis', ''),
    ('Quetiapin Ratiopharm 400 mg', 'depression psychosis', ''),
    ('Quetiapine Accord 150 mg', 'depression psychosis', ''),
    ('Ketipinor 400 mg', 'depression psychosis', ''),
    ('Seroquel 100 mg', 'psychosis', 'depression'),
    ('Quetiapine Teva 25 mg', 'psychosis', 'depression'),
    ('Quetiapine Accord 25 mg', 'psychosis', 'depression'),
    ('Ketipinor 25 mg', 'psychosis', 'depression'),
    ('Ketipinor 200 mg depottabletti', 'depression psychosis', ''),
    ('Ketipinor 300 mg depottabletti', 'depression psychosis', ''),
    ('Ketipinor 200 mg tabletti, kalvopäällysteinen', 'psychosis', 'depression'),
    ('Ketipinor 300 mg tabletti, kalvopäällysteinen', 'psychosis', 'depression'),
    ('Rogaine 50 mg/ml', 'hair-loss', 'patchy-hair-loss'),
    ('Propecia 1 mg', 'hair-loss', 'patchy-hair-loss'),
    ('Litfulo 50 mg', 'patchy-hair-loss', 'hair-loss'),
    ('Solu-Medrol 40 mg', 'allergy gout joints', 'hair-loss patchy-hair-loss hives'),
    ('Medrol 4 mg', 'allergy', 'hair-loss patchy-hair-loss hives gout joints'),
    ('Albetol 100 mg', 'angina blood-pressure', ''),
    ('Albetol 200 mg', 'angina blood-pressure', ''),
    ('Albetol 10 mg/ml', 'blood-pressure', 'angina'),
    ('Labetalol S.A.L.F. 5 mg/ml', 'blood-pressure', 'angina'),
    ('Montelukast Orion 10 mg', 'allergy', 'hives'),
    ('Montelukast Sandoz 10 mg', 'allergy', 'hives'),
    ('Solu-Cortef 100 mg', 'allergy', 'hives'),
    ('Oftan Dexa 1 mg/ml', 'allergy', ''),
    ('Softacort 3.35 mg/ml', 'allergy', ''),
    ('Ultracortenol 5 mg/g', 'allergy', ''),
    ('FML LIQUIFILM 1 mg/ml', 'allergy', ''),
    ('Oftan Dexa-Chlora', 'allergy', ''),
    ('Montelukast Krka 4 mg', '', 'allergy'),
    ('Montelukast Orion 5 mg', '', 'allergy'),
    ('Dexametason Abcur 1 mg', '', 'allergy'),
    ('Hydrocortison 10 mg', '', 'allergy'),
    ('Lederspan 20 mg/ml', 'joints', 'allergy gout'),
    ('Pred Forte 10 mg/ml', '', 'allergy'),
    ('Monopex 1 mg/ml', '', 'allergy'),
    ('Maxitrol 1 mg + 3500 IU + 6000 IU', '', 'allergy'),
    # Hives (urticaria): omalizumab 75 mg is approved for asthma and nasal polyps, not for hives.
    ('Xolair 150 mg', 'hives', 'allergy'),
    ('Xolair 300 mg', 'hives', 'allergy'),
    ('Xolair 75 mg', '', 'hives allergy'),
    ('Omlyclo 150 mg', 'hives', 'allergy'),
    ('Omlyclo 300 mg', 'hives', 'allergy'),
    ('Omlyclo 75 mg', '', 'hives allergy'),
    ('Dupixent 200 mg', 'hives', 'allergy'),
    ('Dupixent 300 mg', 'hives', 'allergy'),
    # Of the antihistamines, ebastine 20 mg and fexofenadine 120 mg name allergic rhinitis, not hives.
    ('Cetimax 10 mg', 'allergy hives', ''),
    ('Cetirizin Sandoz 10 mg', 'allergy hives', ''),
    ('Cetirizin-ratiopharm 10 mg', 'allergy hives', ''),
    ('Heinix 10 mg', 'allergy hives', ''),
    ('Histec 10 mg', 'allergy hives', ''),
    ('Zyrtec 1 mg/ml', 'allergy hives', ''),
    ('Zyrtec 10 mg', 'allergy hives', ''),
    ('Zyrtec 10 mg/ml', 'allergy hives', ''),
    ('Levocetirizin Ratiopharm 5 mg', 'allergy hives', ''),
    ('Levocetirizin Stada 5 mg', 'allergy hives', ''),
    ('Nocedan 5 mg', 'allergy hives', ''),
    ('Xyzal 5 mg', 'allergy hives', ''),
    ('Loratadin Ratiopharm 10 mg', 'allergy hives', ''),
    ('Loratadine Accord 10 mg', 'allergy hives', ''),
    ('Benadryl 8 mg', 'allergy hives', ''),
    ('Ebastin Orion 10 mg', 'allergy hives', ''),
    ('Kestine 10 mg', 'allergy hives', ''),
    ('Kestox 10 mg', 'allergy hives', ''),
    ('Aerius 0.5 mg/ml', 'allergy hives', ''),
    ('Aerius 5 mg', 'allergy hives', ''),
    ('Caredin 2.5 mg', 'allergy hives', ''),
    ('Dasselta 5 mg', 'allergy hives', ''),
    ('Desloratadin Orion 2.5 mg', 'allergy hives', ''),
    ('Desloratadin Orion 5 mg', 'allergy hives', ''),
    ('Desloratadin Stada 0.5 mg/ml', 'allergy hives', ''),
    ('Desloratadine Actavis 5 mg', 'allergy hives', ''),
    ('Desloratadine Sandoz 5 mg', 'allergy hives', ''),
    ('Deslox 2.5 mg', 'allergy hives', ''),
    ('Deslox 5 mg', 'allergy hives', ''),
    ('Destamin 5 mg', 'allergy hives', ''),
    ('Flynise 5 mg', 'allergy hives', ''),
    ('Kevenix 5 mg', 'allergy hives', ''),
    ('Revitelle 10 mg', 'allergy hives', ''),
    ('Revitelle 20 mg', 'allergy hives', ''),
    ('Ebastin Orion 20 mg', 'allergy', 'hives'),
    ('Kestine Lyo 20 mg', 'allergy', 'hives'),
    ('Kestox 20 mg', 'allergy', 'hives'),
    ('Fexofenadine ratiopharm 120 mg', 'allergy', 'hives'),
    ('Telfast 120 mg', 'allergy', 'hives'),
    # These name other allergic conditions or itching, not hives.
    ('Clemastine Macure 1 mg/ml', 'allergy', 'hives'),
    ('EURneffy 2 mg', 'allergy', 'hives'),
    ('Epipen 300 mikrog', 'allergy', 'hives'),
    ('Jext 300 mikrog', 'allergy', 'hives'),
    ('Pantadexa 5 mg/ml', 'allergy', 'hives gout joints'),
    ('Hydrocortisone Panpharma 100 mg', 'allergy', 'hives'),
    ('Montelukast Krka 10 mg', 'allergy', 'hives'),
    ('Montelukast Ratiopharm 10 mg', 'allergy', 'hives'),
    # Solu-Medrol names an urticarial reaction to a blood transfusion, and Ilaris a hereditary fever syndrome (familial cold urticaria): neither is hives.
    ('Solu-Medrol 500 mg', 'allergy gout joints', 'hives'),
    ('Ilaris 150 mg/ml', 'gout gout-attack', 'hives joints'),
    # Of the adrenaline ampoules only this one names urticaria, among allergic reactions.
    ('Adrenalin 1 mg/ml', 'adrenaline-pen hives', 'allergy'),
    ('Adrenalin 0.1 mg/ml', 'adrenaline-pen', 'hives allergy'),
    ('Adrenalin Noridem 1 mg/ml', 'adrenaline-pen', 'hives allergy'),
    ('Adrenalin Aguettant 1 mg/ml', 'adrenaline-pen', 'hives allergy'),
    ('Adrenalin Aguettant 0.1 mg/ml', 'adrenaline-pen', 'hives allergy'),
    ('Adrenalin Martindale Pharma 0.1 mg/ml', 'adrenaline-pen', 'hives allergy'),
    ('Gepretix 100 mg', 'periods', ''),
    ('Gepretix 200 mg', 'periods', ''),
    ('Qlaira', 'periods birth-control', ''),
    # Lugesteron 100 and 200 mg name functional bleeding disorders, not heavy or irregular periods.
    ('Lugesteron 100 mg', 'infertility menopause', 'periods'),
    ('Crinone 8 %', '', 'periods'),
    ('Vempadix 25 mikrog', 'menopause migraine-prevention', ''),
    ('Midazolam Accord 5 mg/ml', 'benzodiazepine', 'sleep epilepsy'),
    ('Midazolam Accordpharma 1 mg/ml', 'benzodiazepine', 'sleep epilepsy'),
    ('Midazolam hameln 1 mg/ml', 'benzodiazepine', 'sleep epilepsy'),
    ('Ozalin 2 mg/ml', 'benzodiazepine', 'sleep epilepsy'),
    ('Byfavo 20 mg', 'benzodiazepine', 'sleep epilepsy'),
    ('Byfavo 50 mg', 'benzodiazepine', 'sleep epilepsy'),
    # Gout and osteoarthritis: section 4.1 of the own text names the illness ("kihti", "nivelrikko", "artroosi"), strength by strength.
    ('Ibuxin 600 mg', 'gout joints', ''),
    ('Naproxen Krka 550 mg', 'gout joints', ''),
    ('Solu-Medrol 125 mg', 'gout joints', ''),
    ('Arcoxia 30 mg', 'gout joints', ''),
    ('Arcoxia 120 mg', 'gout joints', ''),
    # Osteoarthritis and not gout.
    ('Dexamethasone phosphate Kabi 4 mg/ml', 'joints', 'gout'),
    ('Dexamethasone phosphate hameln 4 mg/ml', 'joints', 'gout'),
    ('Solomet Depot C. Bupivacain. Hydrochlorid. 40 mg/ml + 5 mg/ml', 'joints', 'gout'),
    ('Panadol Extend 665 mg', 'joints', 'gout'),
    ('Para-Tabs 500 mg', 'joints', 'gout'),
    ('Para-Tabs 1000 mg', 'joints', 'gout'),
    ('Mobic 15 mg', 'joints pain', 'gout headache toothache period-pain back-pain muscle-pain joint-pain'),
    ('Celebra 200 mg', 'joints pain', 'gout headache toothache period-pain back-pain muscle-pain joint-pain'),
    ('Vimovo 500 mg / 20 mg', 'joints pain', 'gout headache toothache period-pain back-pain muscle-pain joint-pain'),
    ('Vamtexar 500 mg / 20 mg', 'joints', 'gout'),
    ('Arthrotec Forte', 'joints', 'gout'),
    ('Arthryl 750 mg', 'joints', 'gout'),
    ('Arthryl 1.5 g', 'joints', 'gout'),
    ('Glucosamin Pharma Nord 400 mg', 'joints', 'gout'),
    ('Cartexan 400 mg', 'joints', 'gout'),
    ('Chondroitin Sulphate Rovi 400 mg', 'joints', 'gout'),
    ('Droglican 200 mg / 250 mg', 'joints', 'gout'),
    ('Voltaren Emulgel 11.6 mg/g', 'joints pain pain-gel muscle-pain joint-pain', 'gout headache toothache period-pain back-pain'),
    ('Voltaren Forte 23.2 mg/g', 'joints', 'gout'),
    # Gout and not osteoarthritis.
    ('ADENURIC 80 mg', 'gout', 'joints gout-attack'),
    ('ADENURIC 120 mg', 'gout', 'joints gout-attack'),
    ('Febuxostat Krka 80 mg', 'gout', 'joints gout-attack'),
    ('Febuxostat Krka 120 mg', 'gout', 'joints gout-attack'),
    ('Allonol 100 mg', 'gout', 'joints gout-attack'),
    ('Zyloric 100 mg', 'gout', 'joints gout-attack'),
    ('Allopurinol Accord 300 mg', 'gout', 'joints gout-attack'),
    ('Allopurinol Orion 100 mg', 'gout', 'joints gout-attack'),
    ('Apurin Sandoz 300 mg', 'gout', 'joints gout-attack'),
    ('Colrefuz 500 mikrog', 'gout gout-attack', 'joints'),
    # These name osteoarthritis, and aches and fever only for the use without a prescription. Pamol has self-care packages only; for osteoarthritis Panadol Forte is in KINDS.
    ('Pamol 1000 mg', '', 'gout joints'),
    ('Panadol Forte 1000 mg', 'back-pain muscle-pain joint-pain', 'gout'),
    # These gels name sprains, strains and bruises only, Giduxa mild joint pain. Hyalgan has no text at Fimea.
    ('Buranagel 50 mg/g', 'muscle-pain joint-pain', 'gout joints back-pain'),
    ('Diclofenac ratiopharm 23.2 mg/g', 'pain-gel', 'gout joints back-pain muscle-pain joint-pain'),
    ('Giduxa', 'joint-pain', 'gout joints back-pain muscle-pain'),
    ('Hyalgan', '', 'gout joints'),
    # The self-care text of the same name and strength does not name the two illnesses, or no text does.
    ('Burana 200 mg', '', 'gout joints'),
    ('Ibumax 200 mg', '', 'gout joints'),
    ('Dexalcex 4 mg/ml', '', 'gout joints'),
    ('Depo-Medrol Cum Lidocain 40 mg/ml / 10 mg/ml', '', 'gout joints'),
    ('Panadol Zapp 500 mg', '', 'gout joints'),
    ('Pamol 500 mg', '', 'gout joints'),
    ('Paramax Forte 1000 mg', '', 'gout joints'),
    ('Lixim 70 mg', 'pain pain-patch', 'gout joints pain-gel headache back-pain muscle-pain joint-pain'),
    # Headache, toothache and period pain: a text that names it, or pain in general. A text for other conditions, a cold, children only (period pain) or an operation does not count.
    ('Panacod 500 mg / 30 mg', 'headache toothache period-pain strong-pain', ''),
    ('Arcoxia 60 mg', 'pain joints', 'headache toothache period-pain back-pain muscle-pain joint-pain'),
    ('Norgesic 35 mg / 450 mg', 'pain muscle-pain muscle-spasm', 'headache toothache period-pain back-pain joint-pain'),
    ('Toradol 30 mg/ml', 'pain', 'headache toothache period-pain back-pain muscle-pain joint-pain'), ('Paracetamol B. Braun 10 mg/ml', 'pain', 'headache toothache period-pain back-pain muscle-pain joint-pain'),
    ('Pronaxen 250 mg', 'toothache period-pain pain', ''), ('Panadol Hot 500 mg', 'headache muscle-pain', 'toothache period-pain back-pain joint-pain'), ('Burana-C', 'pain', 'headache toothache period-pain back-pain muscle-pain joint-pain'),
    ('Panadol 60 mg', 'headache toothache', 'period-pain'),
    # Mild to moderate pain.
    ('Ardinex 400 mg / 30 mg', 'pain opioid', 'strong-pain'),
    ('Marevan 3 mg', 'blood-thinner anticoagulant', ''), ('Primaspan 100 mg', 'blood-thinner', 'anticoagulant'), ('Arixtra 2.5 mg / 0.5 ml', 'blood-thinner anticoagulant', ''),
    ('Heparin Leo 100 IU/ml', '', 'blood-thinner anticoagulant'),
    # Back, muscle and joint pain: a text that names it, or pain in general. An injection or infusion counts only when its text names the pain, a text for a cold, an operation or a joint disease does not.
    ('Burana 40 mg/ml', 'back-pain muscle-pain joint-pain', ''),
    ('Ibumax-C 400 mg / 300 mg', 'back-pain muscle-pain joint-pain', ''), ('Skudexa 75 mg / 25 mg', 'back-pain muscle-pain joint-pain', ''),
    ('Ibuprofen B. Braun 400 mg', 'pain', 'back-pain muscle-pain joint-pain'), ('Tramal 50 mg', 'strong-pain', 'back-pain muscle-pain joint-pain'),
    ('Sirdalud 2 mg', 'back-pain muscle-pain muscle-spasm', 'joint-pain'), ('Lioresal 10 mg', 'muscle-spasm', 'back-pain muscle-pain joint-pain'),
    # The text for 11.6 mg/g names muscle pain, and the text for 23.2 mg/g sprains, strains and bruises only.
    # Pain patches: not the tablets of the same substances, and not a patch that numbs the skin.
    ('Durogesic 25 mikrog/tunti', 'pain-patch strong-pain', 'back-pain muscle-pain joint-pain'), ('Norspan 5 mikrog/tunti', 'pain-patch strong-pain', 'back-pain muscle-pain joint-pain'), ('Qutenza 179 mg', 'pain-patch nerve-pain', ''),
    ('Fentanyl Sandoz 100 mikrog', 'strong-pain', 'pain-patch'), ('Temgesic 0.2 mg', 'strong-pain', 'pain-patch'), ('Emla 25 mg + 25 mg', '', 'pain-patch'),
]


@built
def test_a_product_is_in_the_groups_of_its_approved_uses():
    groups = {id: products_of(id) for _, right, wrong in APPROVED for id in (*right.split(), *wrong.split())}
    faults = [f'{name}: {"not " * (name not in groups[id])}in {id}' for name, right, wrong in APPROVED for ids, there in ((right, True), (wrong, False)) for id in ids.split() if (name in groups[id]) != there and not (there and (off_the_pages(name, exact=True) or other_kind_only(id, name)))]
    assert faults == [] and [name for name, n in Counter(row[0] for row in APPROVED).items() if n > 1] == []


# Products with prescription packages and self-care packages of one name and strength, of which section 4.1 does not allow the same uses: the numbers of the two kinds of packages,
# the groups of the first kind only, those of the second kind only, and some of both.
KINDS = [
    ('Burana 400 mg', '117655', '436162 136618 117648 070009 371320', 'gout gout-attack joints rheumatism migraine migraine-prevention', '', 'headache period-pain back-pain'),
    ('Burana-Caps 400 mg', '591305', '591230 140917 145297', 'gout gout-attack joints rheumatism migraine-prevention', '', 'migraine headache'),
    ('Ibumax 400 mg', '176073', '175968 132864 175992 418361', 'gout gout-attack joints rheumatism migraine', '', 'headache'),
    ('Ibuxin 400 mg', '013615', '013094 155494 524956 446238', 'gout gout-attack joints rheumatism migraine migraine-prevention', '', 'headache'),
    ('Pronaxen 250 mg', '049155 049221', '101993', 'gout gout-attack joints rheumatism migraine migraine-prevention periods', 'headache back-pain muscle-pain joint-pain neck-pain shoulder-pain sciatica', 'toothache period-pain fever'),
    ('Panadol Forte 1000 mg', '383992', '519580', 'joints', '', 'headache back-pain'),
    ('Valavir 500 mg', '463695 463869', '533268', 'transplant', '', 'herpes'),
]


def rows_with(number):
    """{group: its row} for the groups of the built file that count the package."""
    doc, found = read('words.json'), {}
    code, pack = next(((code, p) for code, page in built_pages().items() for p in word_groups.strengths_of(page) if p['vnr'] == number), (None, None))
    for g in doc['groups'] if pack else ():
        for i in g['rows']:
            only, without, left = [*doc['names'].get(str(i), [[], []]), []][:3]
            if doc['medicines'][i][0] == code and number not in left and (not only or word_groups.of_product(word_groups.product(pack), only, pack['form'])) and not word_groups.of_product(word_groups.product(pack), without, pack['form']):
                found[g['id']] = doc['medicines'][i]
    return found


@built
@pytest.mark.parametrize('name, prescription, self_care, first, second, both', KINDS, ids=[x[0] for x in KINDS])
def test_the_packages_of_a_product_are_in_the_groups_of_their_own_text(name, prescription, self_care, first, second, both):
    on_market = {p['vnr'] for page in built_pages().values() for p in word_groups.packs_of(page)}
    need_a_page = {p['vnr'] for packages in in_register().values() for p in packages if needs_a_page(p)}
    # A package that is on the market by the register and has no page is a fault of the build, not one that left.
    faults, seen = [f'{number}: no page' for number in sorted(need_a_page.intersection([*prescription.split(), *self_care.split()]) - on_market)], 0
    for numbers, others, right, wrong in ((prescription, self_care, first, second), (self_care, prescription, second, first)):
        for number in on_market.intersection(numbers.split()):
            rows, seen = rows_with(number), seen + 1
            faults += [f'{number}: not in {id}' for id in (*right.split(), *both.split()) if id not in rows] + [f'{number}: in {id}' for id in wrong.split() if id in rows]
            # The row says that not all packages count, while one of the others is on the market.
            faults += [f'{id}: {rows[id][7:]}' for id in right.split() if id in rows and not on_market.isdisjoint(others.split()) and not re.search(r'(prescription|self-care) packages only', (rows[id][7:] or [['', '']])[0][1])]
    # None on the market: the register has them as packages that have left it.
    assert (seen or {*prescription.split(), *self_care.split()} <= {p['vnr'] for packages in in_register().values() for p in packages}) and faults == []


@built
def test_a_group_for_one_form_has_only_that_form():
    forms = {'inhaler': r'inhal', 'nicotine-patch': r'laastari', 'nicotine-gum': r'purukumi', 'enema': r'peräruiske|rektaali', 'hormone-patch': r'laastari', 'contraceptive-patch': r'laastari', 'contraceptive-ring': r'emät', 'contraceptive-implant': r'implantaatti|kapseli',
             'hormonal-coil': r'kohtuun', 'contraceptive-pill': r'tabletti', 'minipill': r'tabletti', 'allergy-tablet': r'tabletti|kapseli|oraali|siirappi|tipat',
             **{id: r'voide|iholle|geeli|vaahto|shampoo|puuteri' for id in ('eczema-cream', 'psoriasis-cream', 'fungus-cream')}}
    assert [(id, p) for id, form in forms.items() for p in sorted(products_of(id, forms=True)) if not re.search(form, p[1].lower())] == [] and all(products_of(id) for id in forms if id in {g['id'] for g in read('words.json')['groups']})
    # And every cream of the illness.
    for id in ('eczema', 'psoriasis', 'fungus'):
        assert {p for p in products_of(id, forms=True) if re.search(r'voide|iholle|geeli|vaahto|shampoo', p[1].lower()) and not re.search(r'emät', p[1].lower())} <= products_of(f'{id}-cream', forms=True), id
    assert [p for p in products_of('inhaler') if 'sumutinliuos' in p.lower() or 'sumutinsuspensio' in p.lower()] == []


@built
def test_a_word_for_eye_drops_a_nasal_spray_a_gel_or_a_patch_gives_only_those_forms():
    # The whole beginning of the word: "kalvopäällysteinen", a film-coated tablet, ends in "nen".
    way = {'silmä': re.compile(r'silmatip|eye ?drop'), 'nenä': re.compile(r'nenasu|nenatip|nuhasuihke|(nose|nasal) ?spray'), 'geeli': re.compile(r'geeli|\bgel\b'), 'laastari': re.compile(r'(kipu|sarky)laastar|pain .*(patch|plaster)')}
    of = {form: [g['id'] for g in GROUPS if any(word.search(word_groups.key(w)) for lang in ('fi', 'en') for w in g[lang]['words'])] for form, word in way.items()}
    assert all(of.values()) and [(id, p) for form, ids in of.items() for id in ids for p in sorted(products_of(id, forms=True)) if form not in p[1].lower()] == []


@built
def test_a_word_for_eye_drops_or_a_nasal_spray_finds_every_one_on_the_market():
    """Beside those that wait for a check. EURneffy is for a severe allergic reaction, and a spray for a blocked nose is no answer to that."""
    waits = {number for i in read('words.json')['names'].values() for number in (i[2] if len(i) > 2 else ())}
    for form, word in (('silmätipat', 'silmatipat'), ('nenäsumute', 'nenasumute')):
        ids = [g['id'] for g in GROUPS if word in {word_groups.key(w) for w in g['fi']['words']}]
        found = {p for id in ids for p in products_of(id, forms=True)}
        every = {(word_groups.product(p), p['form']) for page in built_pages().values() for p in word_groups.strengths_of(page) if form in p['form'] and p['vnr'] not in waits}
        assert len(every) > 10 and every - found == every & {('EURneffy 2 mg', 'nenäsumute, liuos, kerta-annospakkaus')}


@built
def test_every_pain_patch_is_found_or_waits_for_a_check():
    """The build warns of a product that waits, but not of one that the group leaves out."""
    group = next(g for g in GROUPS if g['id'] == 'pain-patch')
    patches = {(code, word_groups.product(p)) for code, page in built_pages().items() if code.startswith(('M02A', 'N01BX', 'N02A')) for p in word_groups.strengths_of(page) if 'laastari' in p['form']}
    assert patches and [x for x in sorted(patches) if not word_groups.belongs(x[0], group) or word_groups.of_product(x[1], word_groups.left_out(x[0], group, OWN_USE)) or x[0] in group.get('only', {})] == []


@built
def test_every_group_has_medicines_that_are_on_the_market():
    """A group is left out only when none of its medicines has a package left, or when its known products have left and the others wait for a check."""
    with_packages, published = {g['id'] for g in word_groups.build(GROUPS, built_pages(), META, OWN_USE)['groups']}, {g['id'] for g in read('words.json')['groups']}
    known_left = {id for id in with_packages - published if not any(on_market(id, code) for code in built_pages())}
    assert published | known_left == with_packages <= {g['id'] for g in GROUPS}


@built
def test_every_package_that_needs_a_page_has_one_and_every_group_has_each_medicine_that_counts():
    """The tests of the words in tests/test_word_search.cjs ask for a medicine only where the built file has it, so one that is missing by a fault of the build is found here."""
    with_page = {p['vnr'] for page in built_pages().values() for p in word_groups.packs_of(page)}
    assert sorted({p['vnr'] for packages in in_register().values() for p in packages if needs_a_page(p)} - with_page) == []
    doc = read('words.json')
    codes = {g['id']: {doc['medicines'][i][0] for i in g['rows']} for g in doc['groups']}
    assert {g['id']: found for g in GROUPS if (found := {code for code in built_pages() if on_market(g['id'], code)} ^ codes.get(g['id'], set()))} == {}


@built
def test_every_code_and_product_has_packages_or_has_left_the_market():
    """A misspelled name fails. The build names those that have left in its log: no change of this repository causes that, and none has to wait for it."""
    _, unsettled, missing = word_groups.without_packages(GROUPS, OWN_USE, built_pages(), in_register())
    # A product that is on the market by the register and has no page is a fault of the build.
    assert missing == [] and [(code, name) for code, name in unsettled if any(needs_a_page(p) and (not name or word_groups.of_product(word_groups.product(p), [name], p['form']))
                              for c, packages in in_register().items() if c == code or not name and c.startswith(code) for p in packages)] == []


def package(vnr, name, strength='5 mg', market='no'):
    return {'vnr': vnr, 'name': name, 'strength': strength, 'form': 'tabletti', 'old': [], 'on': False, 'market': market}


def test_a_product_that_left_the_market_is_told_from_one_that_never_was():
    register = {'C02AC05': [package('000000', 'Moxon', '', 'yes'), package('000001', 'Gone'), package('000003', 'Half'), package('000004', 'Half', market='unknown')], 'C03AA03': [package('000002', 'Other')]}
    groups = [dict(group(codes=('C02', 'C03', 'C09'), out=('C02KX',)), without={'C02AC05': ['Gone 5 mg', 'Gnoe 5 mg', 'Half', 'Moxon'], 'C03AA03': ['Gone 5 mg']})]
    # C03 has a package in the register and none on a page; its page can still be there, with the packages that left. A name is of its own code.
    for pages in ({'C02AC05': page(1)}, {'C02AC05': page(1), 'C03AA03': page(gone=[{'vnr': '000002', 'name': 'Other'}])}):
        assert word_groups.without_packages(groups, {'C03AA03': {'Other': []}}, pages, register) == (
            [('C02AC05', 'Gone 5 mg'), ('C03', ''), ('C03AA03', 'Other')], [('C02AC05', 'Half')], [('C02AC05', 'Gnoe 5 mg'), ('C02KX', ''), ('C03AA03', 'Gone 5 mg'), ('C09', '')])
    assert word_groups.without_packages(groups, {}, {'C02AC05': page(1)}, {})[:2] == ([], [])


def test_the_build_names_a_product_that_has_left_the_market_and_goes_on(tmp_path, monkeypatch, capsys):
    left = {'C03AA03': [package('000002', 'Gone'), package('000003', 'Unclear', market='unknown')]}
    assert publish(tmp_path, monkeypatch, [dict(group(codes=('C02', 'C03AA03')), without={'C03AA03': ['Gone 5 mg', 'Unclear 5 mg']})], left=left) == []
    out = capsys.readouterr().out
    assert (tmp_path / 'words.json').exists() and "off the market by the register: 1 ('C03AA03 Gone 5 mg')" in out and "does not say that they are off the market: 2 ('C03AA03; C03AA03 Unclear 5 mg')" in out and '::warning::In data' not in out


def test_a_name_that_the_register_does_not_have_has_not_left_the_market(monkeypatch):
    on_page, names = {'N06AX12': forms_of('tabletti', name='Zyban', strength='150 mg')}, ('Zyban', 'Zyban 150 mg', 'Zyban 150 mg tabletti', 'Zybann', 'Zyban 7 mg')
    for pages, market, left in ((on_page, 'yes', False), ({}, 'no', True), ({}, 'unknown', True), ({}, 'yes', False)):
        monkeypatch.setitem(globals(), 'in_register', lambda market=market: {'N06AX12': [package('000001', 'Zyban', '150 mg', market)]})
        monkeypatch.setitem(globals(), 'built_pages', lambda pages=pages: pages)
        assert [off_the_pages(name) for name in names] == [left, left, left, False, False]
        assert [off_the_pages(name, exact=True) for name in names] == [False, left, left, False, False]
    # Another product whose name begins with the same words is still there.
    monkeypatch.setitem(globals(), 'in_register', lambda: {'N06AX12': [package('000001', 'Zyban', ''), package('000000', 'Zyban Forte', '', 'yes')]})
    monkeypatch.setitem(globals(), 'built_pages', lambda: {'N06AX12': forms_of('tabletti', name='Zyban Forte', strength='')})
    assert off_the_pages('Zyban', exact=True) and not off_the_pages('Zyban') and not off_the_pages('Zyban Forte', exact=True)


def test_the_packages_of_the_register_are_told_by_their_code_and_their_numbers():
    product = {'atc': 'C02AC05', 'name': 'Moxon', 'strength': '5 mg', 'form': 'tabletti'}
    # A retired record without a number claims 000002 too, which is the number of another package now.
    packs = {'000001': {'old': {'000009'}, 'products': [product], 'market': 'yes'}, '000002': {'old': set(), 'products': [dict(product, atc='C03AA03')], 'market': 'no'},
             '#1': {'old': {'000002', '000009'}, 'products': [product], 'market': 'no'},
             # A number with an old product and the one of today.
             '000003': {'old': set(), 'products': [dict(product, atc='C09'), dict(product, atc='C10')], 'market': 'yes', 'records': [{'market': '0', 'entry': None, 'exit': '2020-01-31'}, {'market': '1', 'entry': None, 'exit': None}]}}
    found = word_groups.register_packages(packs, '2026-07-01', {'000009', '000002'})
    assert [found.pop(code)[0]['market'] for code in ('C09', 'C10')] == ['no', 'yes'] and found['C02AC05'][1]['market'] == 'no'
    assert {code: [(p['vnr'], p['old'], p['on']) for p in packages] for code, packages in found.items()} == {'C02AC05': [('000001', ['000009'], True), ('#1', [], False)], 'C03AA03': [('000002', [], True)]}


@built
def test_the_counts_are_those_of_the_shortage_list():
    listed, pages = {e['NordicArticleNumber'] for e in read('current.json')['events']}, built_pages()
    # A package on the list under an earlier number counts too.
    medicines, names = read('words.json')['medicines'], read('words.json')['names']
    # A product of today's register that nobody has checked yet is left out too: those codes are in `names`.
    split = {code for g in GROUPS for code in (*g.get('only', ()), *g.get('without', ()))} | set(OWN_USE) | {medicines[int(i)][0] for i in names}
    count = {code: (sum(not listed.isdisjoint([p['vnr'], *p.get('old', ())]) for p in word_groups.packs_of(page)), len(word_groups.packs_of(page))) for code, page in pages.items()}
    assert [m for m in medicines if m[0] not in split and (m[5], m[6]) != count[m[0]]] == []
    assert [m for m in medicines if m[0] in split and not (m[5] <= count[m[0]][0] and m[5] <= m[6] <= count[m[0]][1])] == []
    assert sum(m[5] for m in medicines) > 0


@built
def test_no_two_rows_of_a_group_read_the_same():
    doc = read('words.json')
    for g in doc['groups']:
        for name, mark in ((1, 0), (2, 1)):
            rows = [(m[name].casefold(), m[3], m[7][mark] if len(m) > 7 else '') for m in (doc['medicines'][i] for i in g['rows'])]
            assert sorted({r for r in rows if rows.count(r) > 1}) == [], g['id']


@built
def test_no_word_is_the_name_of_a_medicine():
    """A word that is a trade name or a substance with a page ("insulin") must find that medicine, not a group."""
    names = read('names.json')
    known = {word_groups.key(row.split('|')[0]) for row, at in zip(names['names'], names['name_pages']) if at >= 0}
    known |= {word_groups.key(name) for name, at in zip(names['substances'], names['substance_pages']) if at >= 0}
    assert sorted({w for g in GROUPS for language in ('fi', 'en') for w in g[language]['words'] if word_groups.key(w) in known}) == []


def test_medicines_with_the_same_name_are_told_apart():
    def page(name, forms, names=('Zovirax', 'Zovirax', 'Virono')):
        row = {'fi': name, 'en': name.title(), 'finnish': 0, 'english': 0, 'brand': ''}
        return dict(row, forms=[{'fi': fi, 'en': en, 'strengths': [{'strength': '5 %', 'packs': [{'vnr': f'{i:06d}', 'name': n} for i, n in enumerate(names)]}]} for fi, en in forms])
    pages = {'D06BB03': page('asikloviiri', [('emulsiovoide', 'Cream')]), 'J05AB01': page('asikloviiri', [('tabletti', 'Tablet'), ('oraalisuspensio', 'Oral suspension')]), 'J05AB11': page('valasikloviiri', [('tabletti', 'Tablet')])}
    marks = lambda pages: [m[7:] for m in word_groups.build([group('herpes', codes=('D06', 'J05'))], pages, META)['medicines']]
    assert marks(pages) == [[['emulsiovoide', 'cream', 0]], [['tabletti', 'tablet', 1]], []]
    # The same form does not tell them apart: the most common package name does.
    pages['D06BB03'] = page('asikloviiri', [('tabletti', 'Tablet')], names=('Anti', 'Anti'))
    assert marks(pages) == [[['Anti', 'Anti', 0]], [['Zovirax', 'Zovirax', 1]], []]


@built
def test_a_row_for_headache_or_toothache_names_the_few_products_it_has():
    doc = read('words.json')
    marks = {id: {m[0]: m[3] for m in (doc['medicines'][i] for i in next(g['rows'] for g in doc['groups'] if g['id'] == id))} for id in ('headache', 'toothache')}
    for id, of in marks.items():
        for code, text in (('M01AB05', 'Dicuno'), ('M01AE03', '25 mg'), ('M01AE17', 'Ketesse 25 mg'), ('M01AE51', 'Ibumax-C')):
            assert of.get(code) == (text if on_market(id, code) else None), (id, code)
