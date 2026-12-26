"""What the comparison of two boxes (site/compare.html) knows of each row of site/boxes.json: scripts/compare_boxes.py."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import boxes
import compare_boxes
from build import register
from pages import PAGES, render_pages
from research import strengths_differ
from substances import medicines

SITE = ROOT / 'site'
META = {'snapshot_date': '2026-12-23', 'generated_at': '2026-12-23T06:00:00Z'}
CURRENT = dict(META, events=[])
CAN, SWALLOW, NOT, NOT_DESPITE_LINE, NOT_BOTH, SOME_NOT = 1, 2, 3, 4, 5, 6
built = pytest.mark.skipif(not os.environ.get('REQUIRE_BUILD') and not (SITE / 'boxes.json').exists(), reason='The site is not built')


def entry(score='', substances=('Warfarin sodium',), group='', strength=''):
    return {'products': [{'score': score, 'strength': strength, 'substances': list(substances), 'group': group, 'atc': 'B01AA03'}]}


def page(*forms, **more):
    return dict({'fi': 'varfariini', 'en': 'Warfarin', 'brand': '', 'finnish': 0, 'english': 0, 'forms': [
        dict({'fi': fi, 'en': en, 'strengths': [{'strength': s, 'packs': [{'vnr': v, 'name': n} for v, n in packs]} for s, packs in strengths]}, **extra)
        for fi, en, strengths, extra in forms]}, **more)


def tablets(*strengths, **extra):
    return 'tabletti', 'Tablet', strengths, extra


def made(pages, packs):
    """(boxes.json, compare.json) of some pages."""
    found = compare_boxes.facts(pages, packs)
    doc = boxes.build(pages, META, CURRENT, found)
    return doc, compare_boxes.document(doc, found, META)


def rows(docs, code='B01AA03'):
    """{(name, strength): [splitting, medicine, substances, strength]}"""
    doc, more = docs
    return {(r[0], r[2]): r[6] + [more['substances'][s], more['strengths'][n] if n > -1 else None] for r, (s, n, _) in zip(doc['pages'][code][5], more['pages'][code], strict=True)}


# The texts are those of the register: a number whose text changes is not read by its old meaning.
@pytest.mark.parametrize('number, text, answer', [
    ('1', 'jakouurre, tabletin voi jakaa yhtä suuriin annoksiin', CAN),
    ('0', 'ei jakouurretta, ei saa jakaa eikä murskata', NOT),
    ('4', 'jakouurre, vaikka tabletissa on jakouurre, tablettia ei saa murtaa', NOT_DESPITE_LINE),
    ('2', 'jakouurre, jakouurre on tarkoitettu vain nielemisen helpottamiseksi eikä tabletin jakamiseksi yhtä suuriin annoksiin', SWALLOW),
    ('6', 'ei jakouurretta, voidaan jakaa vain nielemisen helpottamiseksi (ei jakamiseksi yhtä suuriin annoksiin)', SWALLOW),
    ('7', 'ei jakouurretta, ei tietoa jaettavuudesta', 0), ('3', 'jakouurre, ei tietoa jaettavuudesta', 0), ('9', 'ei tietoa', 0), ('', '', 0),
    ('1', 'ei saa jakaa', 0), ('0', 'jakouurre, tabletin voi jakaa yhtä suuriin annoksiin', 0), ('8', 'uusi arvo', 0)])
def test_splitting_is_read_only_from_a_number_and_text_that_are_known(number, text, answer):
    assert compare_boxes.splitting(number, text) == answer


@pytest.mark.parametrize('answers, one', [([CAN, CAN], CAN), ([CAN, NOT], SOME_NOT), ([NOT, 0], SOME_NOT), ([NOT_DESPITE_LINE, 0], SOME_NOT), ([CAN, 0], 0), ([SWALLOW, 0], 0), ([NOT, NOT_DESPITE_LINE], NOT_BOTH), ([], 0)])
def test_packages_of_one_row_that_disagree_give_no_answer(answers, one):
    assert compare_boxes.agreed(answers) == one


def test_the_register_reader_keeps_the_answer_of_each_product(tmp_path):
    fields = {'1': '<Jakouurre id="1" value="jakouurre, tabletin voi jakaa yhtä suuriin annoksiin"/>', '2': '<Jakouurre/>', '3': '', '4': '<Jakouurre id="1" value="toinen teksti"/>'}
    made = [(f'<Pakkaus Laakevalmiste-ref="{ref}"><VNR-numero>00000{ref}</VNR-numero></Pakkaus>', f'<Laakevalmiste id="{ref}"><Kauppanimi>A</Kauppanimi>{field}</Laakevalmiste>') for ref, field in fields.items()]
    path, packs = tmp_path / 'register.xml', {}
    path.write_text('<Perusrekisteri>' + ''.join(a for a, _ in made) + ''.join(b for _, b in made) + '</Perusrekisteri>', encoding='utf-8')
    register(path, {'000001'}, packs=packs)
    assert {vnr: [p['score'] for p in pack['products']] for vnr, pack in packs.items()} == {'000001': [CAN], '000002': [0], '000003': [0], '000004': [0]}


def test_a_row_says_splitting_and_medicine_at_its_end_and_the_rest_is_in_a_file_of_its_own():
    pages = {'B01AA03': page(tablets(('3 mg', [('000001', 'Marevan'), ('000002', 'Marevan')]), ('5 mg', [('000003', 'Marevan Forte')])))}
    doc, more = made(pages, {'000001': entry(CAN), '000002': entry(CAN), '000003': entry(NOT)})
    assert more == dict(META, v=1, substances=[[['Warfarin sodium']]], strengths=[['#mg', [3]], ['#mg', [5]]], pages={'B01AA03': [[0, 0, ''], [0, 1, '']]})
    # The fields before it keep their places, so a page script that a browser has kept still reads the file.
    assert doc['pages']['B01AA03'][5] == [['Marevan', 0, '3 mg', '00', [], {}, [CAN, 0]], ['Marevan Forte', 0, '5 mg', '0', [], {}, [NOT, 0]]] and doc['v'] == 1
    assert boxes.differences(doc, pages, CURRENT) == []


def test_the_medicine_of_a_row_is_the_group_of_its_page_and_joins_pages_with_the_same_medicine():
    packs = {'000001': entry(substances=['Timolol maleate', 'Latanoprost']), '000002': entry(substances=['Timolol maleate', 'Bimatoprost']), '000003': entry(substances=['Latanoprost', 'Timolol'])}
    pages = {'B01AA03': page(tablets(('1 mg', [('000001', 'A')]), of='Latanoprost + Timolol'), tablets(('1 mg', [('000002', 'B')]), of='Bimatoprost + Timolol')),
             'B01AA04': page(tablets(('1 mg', [('000003', 'C')])))}
    docs = made(pages, packs)
    a, b, c = rows(docs)['A', '1 mg'][1], rows(docs)['B', '1 mg'][1], rows(docs, 'B01AA04')['C', '1 mg'][1]
    assert a == c != b


def test_a_name_that_is_in_two_medicines_of_a_page_has_no_known_medicine():
    packs = {'000001': entry(substances=['Latanoprost']), '000002': entry(substances=['Bimatoprost'])}
    docs = made({'B01AA03': page(tablets(('1 mg', [('000001', 'A')]), of='Latanoprost'), tablets(('1 mg', [('000002', 'A')]), of='Bimatoprost'))}, packs)
    assert rows(docs)['A', '1 mg'][1:3] == [-1, [['Bimatoprost'], ['Latanoprost']]]


def test_substances_keep_their_salt_and_the_order_of_the_register_and_every_text_of_a_row():
    packs = {'000001': entry(substances=['Sitagliptin', 'Metformin  hydrochloride', 'Sitagliptin']), '000002': entry(substances=['Tacrolimus']), '000003': entry(substances=['Tacrolimus monohydrate']), '000004': entry(substances=[])}
    found = rows(made({'B01AA03': page(tablets(('1 mg', [('000001', 'A'), ('000002', 'B'), ('000003', 'B'), ('000004', 'C')])))}, packs))
    assert {name: fact[2] for (name, _), fact in found.items()} == {'A': [['Sitagliptin', 'Metformin hydrochloride']], 'B': [['Tacrolimus'], ['Tacrolimus monohydrate']], 'C': [[]]}


def test_one_strength_written_in_two_ways_is_one_and_an_empty_one_is_not_known():
    pages = {'B01AA03': page(tablets(('1 g', [('000001', 'A')]), ('1000 mg', [('000002', 'A')]), ('', [('000003', 'A')]), ('50 mg / 1000 mg', [('000004', 'A')])))}
    docs = made(pages, {f'00000{n}': entry() for n in range(1, 5)})
    assert {strength: fact[3] for (_, strength), fact in rows(docs).items()} == {'1 g': ['#mg', [1000]], '1000 mg': ['#mg', [1000]], '': None, '50 mg / 1000 mg': ['#mg/#mg', [50, 1000]]}
    assert len(docs[1]['strengths']) == 2


@pytest.mark.parametrize('strengths, unit', [(['1 g'], 'g'), (['1 g', '1 G'], 'g'), (['1 g', '1000 mg'], ''), (['1000 mg', '1 000 mg'], 'mg'), (['0,5 mg'], 'mg'), (['50 mg / 1000 mg'], ''), (['5 mg/ml'], ''), (['5 mg', ''], ''), ([''], ''), ([], '')])
def test_the_unit_is_the_one_that_the_register_writes_in_every_package(strengths, unit):
    assert compare_boxes.unit_of(strengths) == unit


def test_a_row_that_shows_the_spelling_of_another_package_keeps_the_unit_of_its_own():
    pages = {'B01AA03': page(tablets(('1000 mg', [('000001', 'A'), ('000002', 'B')])))}
    _, more = made(pages, {'000001': entry(strength='1 g'), '000002': entry(strength='1000 mg')})
    assert [unit for _, _, unit in more['pages']['B01AA03']] == ['g', 'mg']


# The browser has its own copy of strengths_differ (cmSurely in site/compare.js). It must give the same answer for every pair of two boxes of one medicine.
SURELY = '''const fs = require('fs'), vm = require('vm'), read = f => fs.readFileSync('site/' + f, 'utf8');
const env = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, document: {getElementById: () => ({}), documentElement: {dataset: {}}}, window: {}, navigator: {}, location: {hash: ''}});
vm.runInContext(['i18n.js', 'lib.js', 'boxes.js', 'compare.js'].map(read).join('\\n'), env);
env.data = ['boxes.json', 'compare.json', 'source.json'].map(f => JSON.parse(read(f)));
console.log(vm.runInContext(`(() => { const rows = cmLoad(...data).rows, groups = {}, out = new Map();
  for (const x of rows) if (x.medicine >= 0 && x.signature) (groups[x.medicine] ||= []).push(x);
  for (const g of Object.values(groups)) for (const a of g) for (const b of g) {
    const several = [a, b].some(x => x.substances.some(n => n.length > 1)), pair = [a.strength, b.strength, several, a.name !== b.name], key = JSON.stringify(pair);
    if (!out.has(key)) out.set(key, [...pair, cmSurely(a, b) && a.place !== b.place]);
  }
  return JSON.stringify([...out.values()]); })()`, env));'''


@built
def test_the_browser_and_the_build_have_one_rule_for_two_strengths():
    pairs = json.loads(subprocess.run(['node', '-e', SURELY], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    assert len(pairs) > 5000 and sum(p[4] for p in pairs) > 1000 and sum(p[2] for p in pairs) > 300
    assert [p for p in pairs if strengths_differ(*p[:4]) != p[4]] == []


def site(tmp_path, pages):
    (tmp_path / 'a').mkdir()
    (tmp_path / 'a/B01.json').write_text(json.dumps(dict(META, pages=pages)), encoding='utf-8')
    (tmp_path / 'current.json').write_text(json.dumps(CURRENT), encoding='utf-8')
    (tmp_path / 'compare.json').write_text('old', encoding='utf-8')
    return tmp_path


def test_a_fault_in_the_comparison_leaves_the_medicine_boxes_of_the_home_page_as_they_were(tmp_path, capsys):
    pages = {'B01AA03': page(tablets(('3 mg', [('000001', 'Marevan')])))}
    assert boxes.publish_boxes(site(tmp_path, pages), META, ['B01AA03'], {'000009': entry()}) == []   # the register does not have the package
    assert json.loads((tmp_path / 'boxes.json').read_text(encoding='utf-8'))['pages']['B01AA03'][5] == [['Marevan', 0, '3 mg', '0']] and not (tmp_path / 'compare.json').exists()
    assert '::warning::Comparison' in capsys.readouterr().out


def test_both_files_are_of_one_build(tmp_path):
    pages = {'B01AA03': page(tablets(('3 mg', [('000001', 'Marevan')])))}
    assert boxes.publish_boxes(site(tmp_path, pages), META, ['B01AA03'], {'000001': entry(CAN)}) == []
    assert {json.loads((tmp_path / name).read_text(encoding='utf-8'))['generated_at'] for name in ('boxes.json', 'compare.json')} == {META['generated_at']}


def test_the_page_is_out_of_the_menu_and_not_indexed_and_has_its_scripts_and_safety_words():
    html, meta = render_pages(1)['compare.html'], PAGES['compare']
    assert meta['nav'] is None and '<meta name="robots" content="noindex">' in html and 'data-page="compare"' in html
    assert html.index('assets/boxes.') < html.index('assets/compare.') and "form-action 'none'" in html
    assert 'compare.html' not in ''.join(html for name, html in render_pages(1).items() if name != 'compare.html')
    from check_elements import SAFETY_KEYS
    assert {'cmLead', 'cmSafety', 'cmNoDiff', 'cmUnknown', 'cmDown', 'cmGone', 'cmNone'} <= set(SAFETY_KEYS)


@built
def test_the_built_file_says_what_the_register_says_of_every_package():
    doc, more = (json.loads((SITE / name).read_text(encoding='utf-8')) for name in ('boxes.json', 'compare.json'))
    packs = {}
    register(ROOT / 'data/source/register.xml', set(), packs=packs)
    pages = {}
    for path in (SITE / 'a').glob('*.json'):
        pages.update(json.loads(path.read_text(encoding='utf-8'))['pages'])
    vnrs = {}
    for code, p in pages.items():
        for form in p['forms']:
            for s in form['strengths']:
                for k in s['packs']:
                    vnrs.setdefault((code, k['name'], form['fi'], s['strength']), []).append(k['vnr'])
    found = {(code, r[0], doc['forms'][r[1]][0], r[2]): r[6] + place for code, p in doc['pages'].items() for r, place in zip(p[5], more['pages'][code], strict=True)}
    assert found.keys() == vnrs.keys()
    for key, (split, medicine, substances, strength, unit) in found.items():
        answers = {min(p['score'], NOT) for v in vnrs[key] for p in packs[v]['products']}
        expected = answers.pop() if len(answers) == 1 else SOME_NOT if NOT in answers else 0
        assert (split if split == SOME_NOT else min(split, NOT)) == expected, key
        assert {frozenset(x) for x in more['substances'][substances]} == {frozenset(' '.join(s.split()) for s in p['substances']) for v in vnrs[key] for p in packs[v]['products']}, key
        written = {(re.fullmatch(r'[\d\s.,]+(mg|g|mikrog|iu)', ' '.join(p['strength'].split()).casefold()) or [0, ''])[1] for v in vnrs[key] for p in packs[v]['products']}
        assert unit == (written.pop() if len(written) == 1 else ''), key
    # Two rows of one salt-free medicine are never called different.
    names = {}
    for key, fact in found.items():
        for v in vnrs[key]:
            for m in medicines(packs[v]):
                names.setdefault(m, set()).add(fact[1])
    assert all(len(ids) == 1 for ids in names.values())


@built
def test_the_register_has_no_splitting_text_that_the_table_does_not_know():
    text = (ROOT / 'data/source/register.xml').read_text(encoding='utf-8')
    found = {m for m in re.findall(r'<Jakouurre[^>]*id="(\w*)" value="([^"]*)"', text)}
    assert found and found <= set(compare_boxes.MEANINGS)
