"""site/boxes.json, the packages of the medicine boxes on the home page (scripts/boxes.py)."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import boxes
from substances import packs_of
SITE = ROOT / 'site'
META = {'snapshot_date': '2026-12-23', 'generated_at': '2026-12-23T06:00:00Z'}
CURRENT = dict(META, events=[])
built = pytest.mark.skipif(not os.environ.get('REQUIRE_BUILD') and not (SITE / 'boxes.json').exists(), reason='The site is not built')


def pack(vnr, name='Marevan', on=0, **more):
    return dict({'vnr': vnr, 'name': name}, **({'on': on} if on else {}), **more)


def page(*strengths, **more):
    return dict({'fi': 'varfariini', 'en': 'Warfarin', 'brand': '', 'finnish': 0, 'english': 0,
                 'forms': [{'fi': 'tabletti', 'en': 'Tablet', 'strengths': [{'strength': s, 'packs': list(packs)} for s, packs in strengths]}]}, **more)


def site(tmp_path, pages, meta=META, current=CURRENT):
    (tmp_path / 'a').mkdir()
    (tmp_path / 'a/B01.json').write_text(json.dumps(dict(meta, pages=pages)), encoding='utf-8')
    (tmp_path / 'current.json').write_text(json.dumps(current), encoding='utf-8')
    (tmp_path / 'boxes.json').write_text('old', encoding='utf-8')
    return tmp_path


def test_a_row_has_a_digit_for_each_package_and_the_numbers_of_the_listed_ones():
    pages = {'B01AA03': page(('3 mg', [pack('000001', on=1), pack('000002'), pack('000003', on=2)]), ('5 mg', [pack('000004', 'Marevan Forte')]))}
    doc = boxes.build(pages, META, CURRENT)
    assert doc['pages'] == {'B01AA03': ['varfariini', 'Warfarin', '', 0, [], [['Marevan', 0, '3 mg', '102', ['000001', '000003']], ['Marevan Forte', 0, '5 mg', '0']], []]}
    assert doc['forms'] == [['tabletti', 'Tablet']] and boxes.differences(doc, pages, CURRENT) == []


def test_a_date_of_leaving_stays_with_its_package():
    doc = boxes.build({'B01AA03': page(('3 mg', [pack('000001'), pack('000002', leaves='2026-12-31')]))}, META, CURRENT)
    assert doc['pages']['B01AA03'][5] == [['Marevan', 0, '3 mg', '00', [], {'1': '2026-12-31'}]]


def test_a_page_without_packages_is_left_out_and_a_name_in_one_language_is_marked():
    pages = {'B01AA03': dict(page(), forms=[]), 'B01AA04': page(('', [pack('000001')]), finnish=1, unclear=2, unclear_of=[['Marevan', 'kapseli', 'Capsule', '3 mg', 2]], also=[{'atc': 'B01AA05'}]), 'B01AA05': page(('', [pack('000002')]), english=1)}
    doc = boxes.build(pages, META, CURRENT)
    assert [(code, p[3], p[4], p[6]) for code, p in doc['pages'].items()] == [('B01AA04', 1, [['Marevan', 1, '3 mg', 2]], ['B01AA05']), ('B01AA05', 2, [], [])] and doc['forms'][1] == ['kapseli', 'Capsule']


def test_an_unclear_package_has_every_spelling_of_its_strength_that_it_can_be_listed_under():
    def unclear(*rows):
        forms = [{'fi': 'kapseli', 'en': 'Capsule', 'strengths': [{'strength': '1 g', 'packs': [pack('000001')]}]}, {'fi': 'tabletti', 'en': 'Tablet', 'strengths': [{'strength': '1000 mg', 'packs': [pack('000002')]}, {'strength': '500 mg', 'packs': [pack('000003')]}]}]
        return boxes.build({'B01AA03': dict(page(), forms=forms, unclear_of=[list(row) for row in rows])}, META, CURRENT)['pages']['B01AA03'][4]
    assert unclear(('Marevan', '', '', '1000 mg', 1)) == [['Marevan', 2, '1000 mg', 1, ['1 g']]]
    # The form is known and has the strength: it is in that row only. Without a strength, or with one spelling, there is nothing to add.
    assert unclear(('Marevan', 'tabletti', 'Tablet', '1000 mg', 1)) == [['Marevan', 1, '1000 mg', 1]]
    assert unclear(('Marevan', '', '', '', 1), ('Marevan', '', '', '500 mg', 1)) == [['Marevan', 2, '', 1], ['Marevan', 2, '500 mg', 1]]
    # Two Finnish spellings of one form are that form (form_key in scripts/substances.py).
    forms = [{'fi': 'injektio-/infuusioneste, liuos', 'en': 'Solution for injection/infusion', 'strengths': [{'strength': '1 g', 'packs': [pack('000001')]}]}, {'fi': 'tabletti', 'en': 'Tablet', 'strengths': [{'strength': '1000 mg', 'packs': [pack('000002')]}]}]
    made = dict(page(), forms=forms, unclear_of=[['Marevan', 'injektio/infuusioneste, liuos', 'Solution for injection/infusion', '1 g', 1]])
    assert boxes.build({'B01AA03': made}, META, CURRENT)['pages']['B01AA03'][4] == [['Marevan', 2, '1 g', 1]]
    # A known form without that strength on the page can be looked for under both.
    assert unclear(('Marevan', 'liuos', 'Solution', '1000 mg', 1)) == [['Marevan', 2, '1000 mg', 1, ['1 g']]]


def test_names_with_register_data_that_disagree_are_carried_over():
    label = {'name': 'Marevan', 'strength': '3 mg'}
    assert boxes.build({}, META, dict(CURRENT, events=[{'unresolved_search': [label]}, {}]))['unresolved'] == [label]


@pytest.mark.parametrize('change, fault', [
    (lambda doc: doc['pages']['B01AA03'][5][0].__setitem__(3, '1'), 'packages'),
    (lambda doc: doc['pages']['B01AA03'][5][0].__setitem__(3, '20'), 'status'),
    (lambda doc: doc['pages']['B01AA03'][5][0].__setitem__(4, ['000002']), 'status'),
    (lambda doc: doc.__setitem__('generated_at', 'other'), 'meta')])
def test_a_difference_from_the_medicine_pages_is_a_fault(change, fault):
    pages = {'B01AA03': page(('3 mg', [pack('000001', on=1), pack('000002')]))}
    doc = boxes.build(pages, META, CURRENT)
    change(doc)
    assert boxes.differences(doc, pages, CURRENT) == [fault]


def test_the_file_is_written_only_from_pages_of_the_same_build(tmp_path, capsys):
    pages = {'B01AA03': page(('3 mg', [pack('000001', on=1)]))}
    assert boxes.publish_boxes(site(tmp_path, pages), META, ['B01AA03']) == []
    assert json.loads((tmp_path / 'boxes.json').read_text(encoding='utf-8'))['generated_at'] == META['generated_at']
    assert boxes.publish_boxes(tmp_path, dict(META, generated_at='later'), ['B01AA03']) and not (tmp_path / 'boxes.json').exists()
    # A medicine that the build made and whose file is not there: the list would look whole without it.
    assert boxes.publish_boxes(tmp_path, META, ['B01AA03', 'C01AA05']) and not (tmp_path / 'boxes.json').exists()
    assert '::warning::' in capsys.readouterr().out


def test_no_medicine_pages_leaves_no_old_file(tmp_path, capsys):
    assert boxes.publish_boxes(site(tmp_path, {}), META, []) == ['no medicine pages'] and not (tmp_path / 'boxes.json').exists()
    assert '::warning::' in capsys.readouterr().out


@built
def test_the_built_file_has_every_package_of_the_pages_and_every_listed_one_for_people():
    doc, current = (json.loads((SITE / name).read_text(encoding='utf-8')) for name in ('boxes.json', 'current.json'))
    pages = {}
    for path in (SITE / 'a').glob('*.json'):
        pages.update(json.loads(path.read_text(encoding='utf-8'))['pages'])
    assert boxes.differences(doc, pages, current) == [] and set(doc['pages']) == {code for code, p in pages.items() if packs_of(p)}
    numbers = {v for p in doc['pages'].values() for row in p[5] if len(row) > 4 for v in row[4]}
    listed = {e.get('current_vnr') or e['NordicArticleNumber'] for e in current['events'] if not e.get('removed_on') and not (e.get('atc') or '').startswith('Q')}
    assert numbers == listed
