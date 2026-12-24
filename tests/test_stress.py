"""The data of the stress test (scripts/stress.py), the sellers it reads (kanta.sellers), its page and its texts."""
import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kanta
import stress
from pack_size import Release, possible_packages, unusable
from pages import PAGES, render_pages
from stress import LEFT, OPEN, SHORT, build_stress, differences, lost, makers, medicines, possible_codes, publish_stress, states
from test_kanta import release as zipped

META = {'archive_start': '2026-12-01', 'snapshot_date': '2026-12-03', 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None}
RELEASE = Release(True, '', '2026.025', '2026-12-01', '2026-12-14', 'hash', {})


def product(**change):
    return dict({'substances': ['Quetiapine fumarate'], 'atc': 'N05AH04', 'form': 'tabletti', 'form_id': '', 'strength': '25 mg', 'human': True, 'group': '0100',
                 'name': 'Ketipinor', 'atc_name': 'ketiapiini', 'eu_flag': '0', 'label': {'en': '', 'fi': ''}, 'free': True}, **change)


def pack(*products, market='yes', **change):
    return {'old': set(), 'market': market, 'products': list(products) or [product(**change)]}


def sold(seller, name='Ketipinor', parallel=False):
    return seller, parallel, name


def in_kanta(atc='N05AH04', human=True):
    return {'atc': atc, 'human': human}


def members(register):
    """The {group: [package]} of build.register, with the numbers alone."""
    out = {}
    for vnr, p in register.items():
        for x in p.get('products', []):
            if x['group'] and not vnr.startswith('#'):
                out.setdefault(x['group'], []).append({'vnr': vnr})
    return out


def built(register, sellers, listed=(), medicines={}, groups={}):
    """The file when `listed` are the numbers on the shortage list, and Kanta has `medicines` ({vnr: in_kanta()}) and `groups` ({vnr: group})."""
    state = states(register, set(listed))
    release = RELEASE._replace(packages={vnr: (group, '') for vnr, group in groups.items()})
    return build_stress(META, register, sellers, release, state, possible_codes(state, register, medicines, set(listed)), possible_packages(release, set(listed), {}, members(register), register))


def names(doc, count='atc', maker=False):
    """{ATC code or group: the names of the companies with a pack left}."""
    label = lambda c: None if c is None else doc['companies'][c]
    return {(doc['atc'] if count == 'atc' else doc['groups'])[key][0]: {label(c) for c in companies} for key, companies in medicines(doc, count, maker).items()}


# ---- The companies of a medicine
def test_a_medicine_has_the_companies_with_a_pack_left():
    register = {'000001': pack(), '000002': pack(), '000003': pack(free=False), '000004': pack(atc='A02BC01', group='', atc_name='omepratsoli', substances=['Omeprazole'])}
    doc = built(register, {'000001': sold('A'), '000002': sold('B'), '000003': sold('C'), '000004': sold('A', 'Losec')}, listed=['000003'])
    assert names(doc) == {'N05AH04': {'A', 'B'}, 'A02BC01': {'A'}} and names(doc, 'group') == {'0100': {'A', 'B'}}
    assert [p[0] for p in doc['packs']] == ['000004', '000001', '000002', '000003'] and [p[5] for p in doc['packs']] == [LEFT, LEFT, LEFT, SHORT]
    a, b = doc['companies'].index('A'), doc['companies'].index('B')
    assert lost(doc, [a], 'atc', False) == {0} and lost(doc, [a, b], 'atc', False) == {0, 1} and lost(doc, [b], 'atc', False) == set()
    # Omeprazole has no substitution group, so it is only in the first way to count.
    assert doc['worst'] == {'atc': [[[1, [a]], [2, [a, b]]]] * 2, 'group': [[[0, [a]], [1, [a, b]]]] * 2} and doc['unplaced'] == 0


def test_a_medicine_without_a_pack_left_today_is_not_a_loss():
    doc = built({'000001': pack(free=False), '000002': pack(atc='A02BC01')}, {'000001': sold('A'), '000002': sold('A')}, listed=['000001'])
    assert names(doc) == {'N05AH04': set(), 'A02BC01': {'A'}}
    assert lost(doc, range(len(doc['companies'])), 'atc', False) == {0} and doc['worst']['atc'][0] == [[1, [0]]]


def test_a_pack_without_a_company_is_never_taken_away():
    register = {'000001': pack(), '000002': pack(), '000003': pack(atc='A02BC01')}
    doc = built(register, {'000001': sold('A'), '000002': sold(''), '000003': sold('A')})
    assert names(doc)['N05AH04'] == {'A', None} and doc['packs'][-1][3:5] == [None, None]
    assert lost(doc, [0], 'atc', False) == {0} and doc['worst']['atc'][0] == [[1, [0]]]
    # The same for a pack that Kanta does not have at all.
    assert names(built(register, {'000001': sold('A'), '000003': sold('A')}))['N05AH04'] == {'A', None}


def test_only_packs_for_people_on_the_market_are_in_the_test():
    register = {'000001': pack(), '000002': pack(market='no', free=False), '000003': pack(human=False, atc='N05AH03'), '000005': pack(atc=''), '#6': pack(market='no', free=False), '#7': pack(human=False)}
    doc = built(register, {vnr: sold('A') for vnr in register}, medicines={'000002': in_kanta(), '000008': in_kanta(human=False)}, groups={'000002': '0100'})
    # The pack without an ATC code has no square, and is counted.
    assert [p[0] for p in doc['packs']] == ['000001'] and doc['unplaced'] == 1
    assert names(doc) == {'N05AH04': {'A'}}


# ---- What the data does not settle is never a loss
@pytest.mark.parametrize('other', [
    {'#1': pack(free=False)},                                                        # on the market, and the register gives it no number
    {'000002': dict(pack(), agreed=False)},                                          # two records of one number disagree, and one says that it is left
    {'000002': dict(pack(), one_label=False)},
    {'000002': pack(product(), product(group='', free=False), market=None) | {'agreed': False}},
    {'000002': pack(free=False)}])                                                   # flagged short in the register, and not on the shortage list
def test_a_pack_that_the_register_does_not_settle_keeps_its_medicine_open(other):
    alone = built({'000001': pack()}, {'000001': sold('A')})
    assert lost(alone, [0], 'atc', False) == lost(alone, [0], 'group', False) == {0}
    doc = built({'000001': pack(), **other}, {'000001': sold('A'), '000002': sold('B')})
    for count in stress.COUNTS:
        # Such a pack is never the pack of a company that is left.
        assert medicines(doc, count, False)[0] == {doc['companies'].index('A'), None}
        assert lost(doc, range(len(doc['companies'])), count, False) == set() and doc['worst'][count] == [[], []]
    assert [p[5] for p in doc['packs']] == [LEFT] + [OPEN] * ('000002' in other)


@pytest.mark.parametrize('free, lost_groups', [(True, set()), (False, {0})])
def test_a_pack_without_a_code_keeps_its_substitution_group_open(free, lost_groups):
    # The pack without an ATC code has no square, but it can be the one that is left of the group. When it is short itself, it is not.
    register = {'000001': pack(), '000002': pack(atc='', free=free)}
    doc = built(register, {'000001': sold('A'), '000002': sold('B')}, listed=() if free else ['000002'])
    assert doc['unplaced'] == 1 and lost(doc, [doc['companies'].index('A')], 'group', False) == lost_groups


def test_a_pack_that_only_kanta_has_keeps_its_medicine_open():
    register = {'000001': pack(), '000002': pack(atc='A02BC01', group='0200')}
    sellers = {'000001': sold('A'), '000002': sold('A')}
    doc = built(register, sellers, medicines={'000009': in_kanta()}, groups={'000009': '0200'})
    assert names(doc) == {'N05AH04': {'A', None}, 'A02BC01': {'A'}} and names(doc, 'group') == {'0100': {'A'}, '0200': {'A', None}}
    # A pack that the two sources have under different codes could be another one of the second medicine.
    doc = built(register, sellers, medicines={'000001': in_kanta('A02BC01'), '000002': in_kanta('A02BC01')})
    assert names(doc) == {'N05AH04': {'A'}, 'A02BC01': {'A', None}}
    # On the shortage list: nothing is open. Under a code that no square has: counted as a pack without a square.
    doc = built(register, sellers, listed=['000009'], medicines={'000009': in_kanta(), '000010': in_kanta('B01AA03')}, groups={'000009': '0200'})
    assert names(doc) == {'N05AH04': {'A'}, 'A02BC01': {'A'}} and names(doc, 'group')['0200'] == {'A'} and doc['unplaced'] == 1


def test_a_medicine_whose_only_pack_is_not_settled_is_open_and_not_short():
    doc = built({'000001': pack(free=False), '000002': pack(atc='A02BC01', free=False, group='')}, {'000001': sold('A'), '000002': sold('A')}, listed=['000002'])
    assert names(doc) == {'N05AH04': {None}, 'A02BC01': set()} and [p[5] for p in doc['packs']] == [SHORT, OPEN]


def test_a_number_with_two_records_is_read_from_the_one_it_is_sold_under():
    old, live = product(group='', name='Old', free=False, eu_flag='1', strength=''), product()
    doc = built({'000001': pack(old, live)}, {'000001': sold('A')})
    assert [g[:4] for g in doc['groups']] == [['0100', 0, '25 mg', 'tabletti']] and doc['names'] == ['Ketipinor'] and doc['atc'][0][4] == 0
    # When no record is an alternative, all of them speak, and what they disagree on stays empty.
    doc = built({'000001': pack(old, dict(live, free=False))}, {'000001': sold('A')}, listed=['000001'])
    assert doc['groups'] == [] and doc['packs'][0][5] == SHORT and doc['names'] == ['Ketipinor / Old']


def test_a_medicine_with_one_marked_pack_is_marked_critical():
    doc = built({'000001': pack(), '000002': pack(eu_flag='1'), '000003': pack(group='0200')}, {})
    assert doc['atc'][0] == ['N05AH04', 'ketiapiini', 'Quetiapine', '', 1, 1] and {g[0]: g[4] for g in doc['groups']} == {'0100': 1, '0200': 0}


# ---- Parallel imports
def test_a_parallel_import_counts_for_the_one_company_that_sells_the_same_product_directly():
    register = {vnr: pack() for vnr in ('000001', '000002', '000003')}
    sellers = {'000001': sold('Maker', 'Seroquel'), '000002': sold('Importer', 'SEROQUEL', True), '000003': sold('Other')}
    assert makers(sellers, register) == {'000001': 'Maker', '000002': 'Maker', '000003': 'Other'}
    doc = built(register, sellers)
    assert names(doc) == {'N05AH04': {'Maker', 'Importer', 'Other'}} and names(doc, maker=True) == {'N05AH04': {'Maker', 'Other'}}


@pytest.mark.parametrize('direct', [
    {},                                                                         # nobody sells it directly
    {'000001': sold('Maker', 'Seroquel'), '000003': sold('Second', 'Seroquel')},  # two companies do
    {'000001': sold('Maker', 'Seroquel Prolong')},                              # another name
    {'000004': sold('Maker', 'Seroquel')},                                      # another ATC code
    {'000005': sold('Maker', 'Seroquel')}, {'000006': sold('Maker', 'Seroquel')},  # another strength, or another form
    {'000001': sold('Maker', 'Seroquel', None)},                                # it is not known whether it is an import
    {'000001': sold('', 'Seroquel')}])
def test_an_import_of_unknown_origin_stays_with_its_importer(direct):
    register = {'000001': pack(), '000002': pack(), '000003': pack(), '000004': pack(atc='N05AH03'), '000005': pack(strength='100 mg'), '000006': pack(form='depottabletti')}
    assert makers({**direct, '000002': sold('Importer', 'Seroquel', True)}, register)['000002'] == 'Importer'


def test_an_import_with_no_strength_in_the_register_is_not_matched():
    register = {'000001': pack(strength=''), '000002': pack(strength='')}
    assert makers({'000001': sold('Maker', 'Seroquel'), '000002': sold('Importer', 'Seroquel', True)}, register)['000002'] == 'Importer'


def test_the_order_of_the_groups_follows_their_medicines():
    register = {'000001': pack(group='0300', strength='100 mg'), '000002': pack(group='0200', strength='25 mg'), '000003': pack(group='0900', atc='A02BC01'),
                '000004': pack(group='0900', atc='A02BC01'), '000005': pack(group='0900')}
    doc = built(register, {})
    # A group whose packs have two codes stands with the code of most of them.
    assert [(g[0], doc['atc'][g[1]][0]) for g in doc['groups']] == [('0900', 'A02BC01'), ('0300', 'N05AH04'), ('0200', 'N05AH04')]


# ---- The sellers in the Kanta file
def package(vnr, seller='Seller Oy', flag='0', name='Losec', kind='1'):
    field = lambda tag, value: '' if value is None else f'<{tag}>{value}</{tag}>'
    return (f'<Laakepakkaus><Yksilointitiedot><TunnuksenTyyppi>{kind}</TunnuksenTyyppi><Yksilointitunnus>{vnr}</Yksilointitunnus>'
            f'{field("Kauppanimi", name)}{field("Markkinoija", seller)}{field("RinnakkaistuontiJakeluvalmiste", flag)}</Yksilointitiedot></Laakepakkaus>')


def test_the_sellers_are_read_from_the_original_file():
    many = [package(f'{i:06d}') for i in range(100, 130)]
    found = kanta.sellers(zipped('2026.025', packages=[package('000001', 'ORION  PHARMA '), package('000002', flag='1'), package('000003', None, '5', None), package('77', kind='0'), *many]))
    assert found['000001'] == ('ORION PHARMA', False, 'Losec') and found['000002'] == ('Seller Oy', True, 'Losec') and found['000003'] == ('', None, '')
    assert '77' not in found and len(found) == 33


@pytest.mark.parametrize('change, field', [({'seller': None}, 'Markkinoija'), ({'flag': None}, 'Rinnakkaistuonti')])
def test_a_file_without_the_sellers_is_not_used(change, field):
    with pytest.raises(ValueError, match=field):
        kanta.sellers(zipped('2026.025', packages=[package('000001'), package('000002', **change)]))


# ---- The checks before the file is written
@pytest.fixture
def ready(tmp_path, monkeypatch):
    """publish_stress(site, ...) with a small register, a saved release and a published list that agree."""
    monkeypatch.setattr(stress, 'MIN_PACKS', 3)
    monkeypatch.setattr(stress, 'MIN_COMPANIES', 2)
    data = zipped('2026.025', packages=[package('000001', 'A'), package('000002', 'B'), package('000003', 'A'), package('000004', 'B'), package('000005', 'A')])
    monkeypatch.setattr(kanta, 'medicines', lambda data: {vnr: in_kanta() for vnr in ('000001', '000002', '000003')})
    (tmp_path / 'kanta').mkdir()
    (tmp_path / 'kanta/one.zip').write_bytes(data)
    monkeypatch.setattr(kanta, 'manifest', lambda folder: {'2026.025': {'file': 'one.zip'}})
    events = [{'NordicArticleNumber': '000003', 'current_vnr': None, 'impact': 'substitute', 'other_packages_count': 2, 'substitution_group': '0100'}]
    register = {'000001': pack(), '000002': pack(), '000003': pack(free=False)}
    release = RELEASE._replace(sha256=hashlib.sha256(data).hexdigest())

    def publish(events=events, register=register, release=release, meta=META, current=('000003',)):
        (tmp_path / 'current.json').write_text(json.dumps(dict(META, events=events)), encoding='utf-8')
        return publish_stress(tmp_path, meta, register, release, current, {}, members(register), tmp_path / 'kanta')
    publish.events, publish.release, publish.register, publish.out = events, release, register, tmp_path / 'stress.json'
    return publish


def test_the_file_is_written_when_it_agrees_with_the_published_list(ready, tmp_path):
    assert ready() == []
    doc = json.loads(ready.out.read_text(encoding='utf-8'))
    assert doc['v'] == 2 and doc['generated_at'] == 'x' and doc['companies'] == ['A', 'B'] and doc['worst']['atc'][0] == [[0, [0]], [1, [0, 1]]]
    assert not list(tmp_path.glob('*.tmp'))
    for change, why in (({'packs': doc['packs'][:2]}, 'packs'), ({'packs': doc['packs'] + doc['packs'][:1]}, 'packs'), ({'companies': ['A']}, 'packs'),
                        ({'packs': [[*p[:3], None, None, *p[5:]] for p in doc['packs']]}, 'sellers'),
                        ({'worst': {**doc['worst'], 'atc': [[[1, [0]]], doc['worst']['atc'][1]]}}, 'worst-atc-seller'), ({'worst': {**doc['worst'], 'group': [doc['worst']['group'][0], []]}}, 'worst-group-maker')):
        assert why in differences({**doc, **change}, tmp_path), change


def test_a_difference_from_the_published_list_withholds_the_file(ready, capsys):
    event = ready.events[0]
    for events, why in (([event, dict(event, NordicArticleNumber='000001', impact='nogroup')], 'list'), ([dict(event, other_packages_count=3)], 'groups'), ([dict(event, substitution_group='0999')], 'groups'),
                        ([dict(event, current_vnr='000002')], 'groups')):
        assert ready() == [] and ready.out.exists()
        assert ready(events=events) == [why] and not ready.out.exists()
    # A pack that the page says is on the shortage list must be there.
    assert ready(events=[]) == ['list']
    # The list may count a pack that is open here, and never fewer than are left here.
    register = {**ready.register, '000004': dict(pack(), agreed=False), '000005': pack(atc='A02BC01', group='0200')}
    assert ready(register=register, events=[dict(event, other_packages_count=3)]) == [] and ready(register=register, events=[dict(event, other_packages_count=1)]) == ['groups']
    # A row without a count of other packs has nothing to compare.
    assert ready(events=[dict(event, impact='nogroup', other_packages_count=9)]) == []
    assert ready(meta=dict(META, generated_at='y')) == ['meta'] and 'withheld' in capsys.readouterr().out


def test_without_a_verified_release_there_is_no_file_and_the_build_goes_on(ready, capsys):
    for release in (None, unusable('no saved release'), ready.release._replace(sha256='0' * 64)):
        ready.out.write_text('old', encoding='utf-8')
        assert ready(release=release) == ['error'] and not ready.out.exists()
    assert ready(register={'000001': {}}) == ['error'] and 'Stress test error' in capsys.readouterr().out


def test_the_built_file_agrees_with_todays_list():
    site = ROOT / 'site'
    if not (site / 'stress.json').exists():
        pytest.skip('no build')
    doc, current = (json.loads((site / name).read_text(encoding='utf-8')) for name in ('stress.json', 'current.json'))
    assert differences(doc, site) == [] and doc['generated_at'] == current['generated_at']
    for count in stress.COUNTS:
        by_seller, by_maker = ([number for number, _ in doc['worst'][count][maker]] for maker in (False, True))
        assert len(by_seller) == len(by_maker) == stress.WORST and by_seller == sorted(by_seller) and by_maker == sorted(by_maker)
    # Few medicines are open; many would mean that the two sources no longer fit together.
    assert 0 < sum(a[5] for a in doc['atc']) < 0.1 * len(doc['atc']) and 0 < sum(g[5] for g in doc['groups']) < 0.1 * len(doc['groups'])
    # What the data does not tell is not filled in.
    assert all((p[3] is None) == (p[4] is None) for p in doc['packs']) and all(name.strip() for name in doc['companies'])


# ---- page and words
def test_the_stress_test_is_a_page_outside_the_menu_with_one_link_from_trends():
    assert PAGES['stress']['nav'] is None
    out = render_pages(749)
    page = out['stress.html']
    assert page.index('src="assets/lib.') < page.index('src="assets/map.') < page.index('src="assets/stress.') and 'data-page="stress"' in page
    assert page.count('<h1') == 1 and 'aria-current' not in page and '<noscript>' in page and 'role="img"' in page
    assert [name for name, html in out.items() if 'href="stress.html' in html] == ['trends.html'] and out['trends.html'].count('href="stress.html"') == 1
    assert '<label for="sx-k"' in page and '<label for="sx-q"' in page and page.count('type="radio" name="sx-count"') == 2


def strings(lang):
    part = (ROOT / 'site/i18n.js').read_text(encoding='utf-8').split('\n  fi: {', 1)[lang == 'fi']
    return dict(re.findall(r'^    (sx[A-Za-z0-9_]+|trendsStress[A-Za-z]+|title_stress|desc_stress): (.+),\s*$', part, re.M))


def test_both_languages_have_the_same_strings_and_the_safety_sentences():
    en, fi = strings('en'), strings('fi')
    assert list(en) == list(fi) and len(en) > 70
    for text, wanted in ((en['sxSafety'], ('not a forecast', 'is not necessarily available', 'does not show pharmacy stock')), (fi['sxSafety'], ('ei ennuste', 'ei välttämättä ole saatavilla', 'ei näytä apteekkien varastoja')),
                         (en['sxNotTreatment'], ('does not mean that there is no treatment', 'doctor or pharmacist')), (fi['sxNotTreatment'], ('ei tarkoita, että hoitoa ei ole', 'lääkärin tai apteekin')),
                         (en['sxLimits'], ('reserve supplies', 'special permit', 'how likely a company is to stop')), (fi['sxLimits'], ('velvoitevarastoja', 'erityisluvallisia', 'kuinka todennäköisesti yritys lopettaa'))):
        assert all(part in text for part in wanted), text
    assert not any('—' in text for text in [*en.values(), *fi.values()])
    # Without a script the page has the same words as i18n.js.
    page = render_pages(749)['stress.html']
    keys = set(re.findall(r'data-i18n="(sx[A-Za-z0-9_]+)"', page))
    assert {'sxTitle', 'sxLead', 'sxSafety', 'sxUnavailable', 'sxWho', 'sxProof', 'sxLimits', 'sxCount_atc', 'sxCount_group', 'sxMaker', 'sxMakerNote', 'sxKeyGone', 'sxKeyToday'} <= keys
    for key in keys:
        assert re.search(f'data-i18n="{key}"( hidden)?>{re.escape(json.loads(en[key]))}<', page), key
    assert 'data-i18n="mmNotSame"' in page
    # What the page does not tell stands open above the picture, never in a fold.
    assert page.index('data-i18n="sxSafety"') < page.index('id="sx-canvas"') < page.index('<details')
