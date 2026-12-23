import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import word_groups
SITE = ROOT / 'site'
META = {'snapshot_date': '2026-12-23', 'generated_at': '2026-12-23T06:00:00Z'}
GROUPS = json.loads((ROOT / 'data/word-groups.json').read_text(encoding='utf-8'))['groups']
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
    pages = {'N06AX12': dict(page(), forms=[{'strengths': [{'packs': packs}]}], fi='bupropioni', en='Bupropion')}
    smoking = dict(group('smoking', codes=['N06AX12']), only={'N06AX12': 'Zyban'})
    mood = dict(group('mood', codes=['N06A']), without={'N06AX12': ['Zyban']})
    doc = word_groups.build([smoking, group('all', codes=['N06A']), mood], pages, META)
    assert [(m[3], m[5], m[6]) for m in doc['medicines']] == [('Zyban', 1, 2), ('', 2, 3), ('', 1, 1)] and [g['rows'] for g in doc['groups']] == [[0], [1], [2]]
    assert word_groups.faults([dict(smoking, without={'N05CD08': ['Dormicum']})]) == ['smoking: a trade name for N05CD08, which is not of the group']


@pytest.mark.parametrize('groups, fault', [
    ([group(), group()], 'an id is used twice'),
    ([group(codes=['c02'])], 'pressure: c02 is not an ATC code'),
    ([group(out=['C02'])], 'pressure: C02 is both in and out'),
    ([group(fi=['Särky', 'sarky'])], 'pressure: sarky is written twice'),
    ([group('a'), dict(group('b'), en={'title': 'A-en', 'words': ['x y']})], 'the title a en is used by 2 groups')])
def test_a_fault_in_the_file_is_found(groups, fault):
    assert fault in word_groups.faults(groups)


def publish(tmp_path, monkeypatch, groups, generated_at=META['generated_at']):
    (tmp_path / 'a').mkdir()
    (tmp_path / 'a/C02.json').write_text(json.dumps({'generated_at': generated_at, 'pages': {'C02AC05': page(1)}}), encoding='utf-8')
    (tmp_path / 'words.json').write_text('old', encoding='utf-8')
    source = tmp_path / 'groups.json'
    source.write_text(json.dumps({'groups': groups}), encoding='utf-8')
    monkeypatch.setattr(word_groups, 'SOURCE', source)
    return word_groups.publish_words(tmp_path, META)


def test_the_file_is_written(tmp_path, monkeypatch):
    assert publish(tmp_path, monkeypatch, [group()]) == []
    doc = json.loads((tmp_path / 'words.json').read_text(encoding='utf-8'))
    assert (doc['v'], doc['generated_at'], len(doc['groups'])) == (1, META['generated_at'], 1)


@pytest.mark.parametrize('groups, generated_at', [([group(codes=['x'])], META['generated_at']), ([group()], 'another build')])
def test_nothing_is_written_with_a_fault_or_from_another_build(tmp_path, monkeypatch, capsys, groups, generated_at):
    assert publish(tmp_path, monkeypatch, groups, generated_at)
    assert not (tmp_path / 'words.json').exists() and '::warning::' in capsys.readouterr().out


def test_the_groups_have_no_fault():
    assert word_groups.faults(GROUPS) == []


def test_the_words_are_no_emergency_and_a_choice_stays_short():
    """A list of medicines is the wrong answer to a word that can mean an emergency now. A word of many groups offers at most six."""
    emergency = re.compile(r'chest pain|heart attack|stroke|anaphyla|overdose|poison|suicid|^rintakipu|sydaninfarkt|sydankohtaus|aivoinfarkt|anafyla|myrkytys|itsemurha|hengenahdistus|shortness of breath')
    count = {}
    for g in GROUPS:
        for word in {word_groups.key(w) for language in ('fi', 'en') for w in g[language]['words']}:
            assert not emergency.search(word), (g['id'], word)
            count[word] = count.get(word, 0) + 1
    assert {word: n for word, n in count.items() if n > 6} == {}


@built
def test_every_group_has_medicines_and_every_code_is_used():
    pages = {code for path in (SITE / 'a').glob('*.json') for code in json.loads(path.read_text(encoding='utf-8'))['pages']}
    assert {g['id'] for g in read('words.json')['groups']} == {g['id'] for g in GROUPS}
    assert [(g['id'], c) for g in GROUPS for c in (*g['codes'], *g['not']) if not any(code.startswith(c) for code in pages)] == []


@built
def test_every_trade_name_has_packages():
    pages = {code: page for path in (SITE / 'a').glob('*.json') for code, page in json.loads(path.read_text(encoding='utf-8'))['pages'].items()}
    named = [(g['id'], code, name) for g in GROUPS for code, names in (*g.get('only', {}).items(), *g.get('without', {}).items()) for name in ([names] if isinstance(names, str) else names)]
    assert [x for x in named if not any(p['name'].startswith(x[2]) for p in word_groups.packs_of(pages[x[1]]))] == []


@built
def test_the_counts_are_those_of_the_shortage_list():
    listed = {e['NordicArticleNumber'] for e in read('current.json')['events']}
    pages = {code: page for path in (SITE / 'a').glob('*.json') for code, page in json.loads(path.read_text(encoding='utf-8'))['pages'].items()}
    # A package on the list under an earlier number counts too.
    split = {code for g in GROUPS for code in (*g.get('only', ()), *g.get('without', ()))}
    medicines = read('words.json')['medicines']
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
