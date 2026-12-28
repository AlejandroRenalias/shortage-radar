"""Whether a tablet can be split (scripts/splitting.py): the texts of the register, what is not a tablet, records that differ, and the built data."""
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build
from medicine_map import owners
from slices import package_shards
from splitting import CAN, MEANINGS, NOT, NOT_DESPITE_LINE, SWALLOW, UNKNOWN, of_notices, said, splitting, unread
from test_substances import DAY, made, pack

# Written out, not read from the script: a swapped meaning would tell somebody to split a tablet that must not be split.
EXPECTED = {
    ('1', 'jakouurre, tabletin voi jakaa yhtä suuriin annoksiin'): 1,
    ('2', 'jakouurre, jakouurre on tarkoitettu vain nielemisen helpottamiseksi eikä tabletin jakamiseksi yhtä suuriin annoksiin'): 2,
    ('6', 'ei jakouurretta, voidaan jakaa vain nielemisen helpottamiseksi (ei jakamiseksi yhtä suuriin annoksiin)'): 2,
    ('0', 'ei jakouurretta, ei saa jakaa eikä murskata'): 3,
    ('4', 'jakouurre, vaikka tabletissa on jakouurre, tablettia ei saa murtaa'): 4,
    ('3', 'jakouurre, ei tietoa jaettavuudesta'): 0,
    ('7', 'ei jakouurretta, ei tietoa jaettavuudesta'): 0,
    ('9', 'ei tietoa'): 0,
}
PAIR = {answer: pair for pair, answer in EXPECTED.items()}


def answer(split, form='tabletti', **more):
    return splitting(pack(splitting=split, form=form, **more), DAY)


def test_each_text_of_the_register_has_its_answer():
    assert MEANINGS == EXPECTED and {pair: answer(pair) for pair in EXPECTED} == EXPECTED
    assert (UNKNOWN, CAN, SWALLOW, NOT, NOT_DESPITE_LINE) == (0, 1, 2, 3, 4)


def test_a_number_counts_only_with_its_own_text():
    assert [answer(PAIR[x]) for x in (CAN, SWALLOW, NOT, NOT_DESPITE_LINE, UNKNOWN)] == [CAN, SWALLOW, NOT, NOT_DESPITE_LINE, UNKNOWN]
    for odd in (None, ('1', PAIR[NOT][1]), ('1', ''), ('', PAIR[CAN][1]), ('5', 'uusi')):
        assert answer(odd) == UNKNOWN
    found = {'1': pack(splitting=('5', 'uusi')), '2': pack(splitting=PAIR[CAN]), '3': pack(splitting=None), '4': pack()}
    assert unread(found) == [('5', 'uusi')]


def test_the_field_of_the_register_is_read_with_its_spaces_joined():
    assert said(ET.fromstring('<Jakouurre id="9" value=" ei\n tietoa "/>')) == ('9', 'ei tietoa')
    assert said(ET.fromstring('<Jakouurre/>')) is None and said(None) is None


def test_what_is_not_a_tablet_has_an_answer_only_when_it_must_not_be_split_or_crushed():
    assert [answer(PAIR[x], 'kapseli, kova') for x in (CAN, SWALLOW, NOT, NOT_DESPITE_LINE, UNKNOWN)] == [None, None, NOT, None, None]
    assert answer(None, 'oraaliliuos') is None and answer(None, 'Depottabletti') == answer(None, 'resoribletti') == UNKNOWN


def test_a_medicine_for_animals_has_no_answer():
    assert answer(PAIR[NOT], human=False) is None and answer(PAIR[CAN], human=None) is None


def test_records_that_differ_are_not_known_unless_one_has_left_the_market():
    def two(first, second):
        a, b = pack(splitting=PAIR[CAN], market=first), pack(splitting=PAIR[NOT], market=second)
        return dict(a, records=a['records'] + b['records'], products=a['products'] + b['products'])
    assert splitting(two('1', '1'), DAY) == splitting(two('0', '0'), DAY) == UNKNOWN
    assert splitting(two('1', '0'), DAY) == CAN and splitting(two('0', '1'), DAY) == NOT


def test_a_listed_package_has_the_answer_of_its_present_number_and_a_tablet_without_a_record_is_not_known():
    register = {'000001': pack(splitting=PAIR[CAN], old=['999999']), '000002': pack(form='voide')}
    events = [dict({'NordicArticleNumber': v}, **more) for v, more in (('000001', {}), ('999999', {}), ('000002', {}), ('000003', {'form': 'tabletti'}), ('000004', {'form': 'tabletti', 'atc': 'QN02'}), ('000005', {}))]
    found = of_notices(register, owners(register), events, DAY)
    assert found == {'000001': CAN, '999999': CAN, '000003': UNKNOWN}
    assert package_shards([], {}, splitting=found)['99']['splitting'] == {'999999': CAN} and package_shards([], {})['99']['splitting'] == {}


def test_the_page_by_substance_has_the_answer_of_each_package():
    page = made({'000001': pack(splitting=PAIR[CAN]), '000002': pack(splitting=PAIR[NOT]), '000003': pack(form='voide'), '000004': pack(exit_='2026-12-01', splitting=PAIR[CAN])})[0]['N05AH04']
    assert {p['vnr']: p.get('split') for f in page['forms'] for s in f['strengths'] for p in s['packs']} == {'000001': CAN, '000002': NOT, '000003': None}
    assert [p.get('split') for p in page['gone']] == [None]


def test_the_build_reads_the_field(tmp_path):
    path, packs = tmp_path / 'register.xml', {}
    path.write_text(f'''<R><Pakkaus Laakevalmiste-ref="p"><VNR-numero>000001</VNR-numero><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo></Pakkaus>
      <Laakevalmiste id="p"><Kauppanimi>A</Kauppanimi><Laakemuoto id="1" value="tabletti"/><Jakouurre id="{PAIR[NOT][0]}" value="{PAIR[NOT][1]}"/><HUM>1</HUM></Laakevalmiste></R>''', encoding='utf-8')
    build.register(path, set(), day=DAY, packs=packs)
    assert packs['000001']['products'][0]['splitting'] == PAIR[NOT] and splitting(packs['000001'], DAY) == NOT


def test_both_pages_of_the_built_site_give_a_package_the_same_answer():
    files = sorted((ROOT / 'site/a').glob('*.json'))
    if not files:
        pytest.skip('no built site')
    listed = {}
    for path in (ROOT / 'site/p').glob('*.json'):
        listed.update(json.loads(path.read_text(encoding='utf-8'))['splitting'])
    both = 0
    for path in files:
        for page in json.loads(path.read_text(encoding='utf-8'))['pages'].values():
            for p in (p for f in page['forms'] for s in f['strengths'] for p in s['packs']):
                if p.get('page'):
                    assert listed.get(p['vnr']) == p.get('split'), p['vnr']
                    both += p.get('split') is not None
    # Most answers are known: a change of Fimea's texts must not turn all of them into "not known" in silence.
    assert both > 100 and sum(x != UNKNOWN for x in listed.values()) > len(listed) * 0.4
