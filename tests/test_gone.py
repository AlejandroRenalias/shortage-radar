"""Medicines that are gone: scripts/gone.py, the page and the built file."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import gone
from pages import PAGES, render_pages
from triage import market_state

DAY = '2026-12-22'
META = {'generated_at': 'x', 'source_metadata': {}}


def record(entry='1980-05-01', exit_='', market=None):
    return {'market': market or ('0' if not entry or exit_ and exit_ <= DAY else '1'), 'entry': entry, 'exit': exit_}


def pack(*records, name='Tuote', atc='N05AA01', fi='testiini', substances=('Testine hydrochloride',), human=True):
    product = {'name': name, 'strength': '5 mg', 'form': 'tabletti', 'atc': atc, 'atc_name': fi, 'substances': list(substances), 'human': human}
    return {'market': market_state(list(records), DAY), 'records': list(records), 'old': set(), 'products': [product]}


def made(*packs):
    return gone.build_gone(META, {f'{i:06}': p for i, p in enumerate(packs, 1)}, DAY)


def names(*packs):
    return [m['fi'] for m in made(*packs)['medicines']]


LEFT = record(exit_='2010-03-01')
OTHER = dict(atc='C07AA01', fi='muu', substances=('Otherol',))


# ---- What is gone
def test_a_medicine_is_gone_when_all_its_packages_that_were_on_the_market_have_left():
    doc = made(pack(LEFT, name='Vanha'), pack(record('1975-01-01', '1999-01-01')), pack(record('', '')))
    assert [(m['atc'], m['fi'], m['en'], m['first'], m['last'], m['settled']) for m in doc['medicines']] == [('N05AA01', 'testiini', 'Testine', '1975-01-01', '2010-03-01', True)]
    assert names(pack(LEFT), pack(record())) == []
    # On its last day a package that still has the market flag is on the market; one that leaves later is too.
    assert names(pack(record(exit_=DAY, market='1'))) == names(pack(record(exit_='2027-01-01'))) == []
    # One that was never on the market has not left it.
    assert names(pack(record('', ''))) == []


def test_a_medicine_is_not_gone_while_its_substance_is_in_another_package():
    for more in (dict(atc='S01AA01', fi='toinen'), dict(atc='N05AA51', fi='testiini, yhdistelmävalmisteet', substances=('Testine maleate', 'Otherol')), dict(atc='QN05AA01', human=False), dict(atc='N05AA01', substances=('Otherol',))):
        assert names(pack(LEFT), pack(record(), **more)) == [], more
    assert names(pack(LEFT), pack(record(), **OTHER)) == ['testiini']


@pytest.mark.parametrize('left, sold', [('Diphtheria formol toxoid', 'Corynebacterium diphtheriae toxoid, adsorbed'), ('Rota virus, live, serotype 1', 'Human-bovine rotavirus reassortants, live, serotype G1'),
                                        ('Chlorhexidin di-d-gluconate', 'Chlorhexidine digluconate'), ('Calcium levofolinate', 'Disodium levofolinate')])
def test_two_names_of_the_register_for_one_substance_are_one(left, sold):
    assert names(pack(LEFT, substances=(left,)), pack(record(), atc='J07AA01', fi='toinen', substances=(sold,))) == []


def test_a_package_that_the_register_does_not_settle_leaves_the_medicine_out():
    # The market flag is off without a date of leaving, and it is on after the date.
    assert names(pack(record(market='0'))) == names(pack(record(exit_='2010-01-01', market='1'))) == []


def test_animal_medicines_and_codes_of_a_group_are_not_shown():
    assert names(pack(LEFT, human=False)) == names(pack(LEFT, atc='N05A')) == names(pack(LEFT, atc='')) == []


def test_codes_with_the_same_name_and_substance_are_one_medicine():
    drops = dict(atc='S01BC01', name='Tipat')
    doc = made(pack(LEFT), pack(record('1970-01-01', '2015-01-01'), **drops))
    assert [(m['atc'], m['first'], m['last'], m['names']) for m in doc['medicines']] == [('N05AA01', '1970-01-01', '2015-01-01', ['Tipat', 'Tuote'])]
    # The same words for different substances ("yhdistelmävalmisteet") are two medicines.
    assert len(names(pack(LEFT, fi='yhdistelmävalmisteet'), pack(LEFT, atc='R05CA10', fi='yhdistelmävalmisteet', substances=('Otherol',)))) == 2


def test_a_date_of_the_clean_up_day_is_not_settled():
    assert [m['settled'] for m in made(pack(record(exit_=gone.CLEAN_UP)))['medicines']] == [False]


def test_trade_names_have_the_brands_first_then_the_number_of_packages():
    packs = [pack(LEFT, name=name) for name in ('Testin Sandoz', 'Testin Sandoz', 'Testin Sandoz', 'Alfa', 'Beeta', 'Beeta', 'Testiini Oy')]
    assert made(*packs)['medicines'][0]['names'] == ['Beeta', 'Alfa', 'Testin Sandoz']


def test_an_english_name_of_the_table_comes_before_the_substance():
    assert made(pack(LEFT, atc='D02BB01', fi='beetakaroteeni', substances=('Food Orange 5',)))['medicines'][0]['en'] == 'Betacarotene'
    assert all(re.fullmatch(r'[A-V]\d\d[A-Z]{2}\d\d', code) and name.strip() == name != '' for code, name in gone.ENGLISH.items())


def test_the_years_count_what_was_on_the_market_whether_it_is_gone_or_not(monkeypatch):
    monkeypatch.setattr(gone, 'MIN_YEAR', 2)
    doc = made(pack(record('1980-01-01', '2010-01-01')), pack(record('1990-06-01'), **OTHER))
    years = dict(enumerate(doc['years']['counts'], doc['years']['first']))
    assert (min(years), max(years), years[1990], years[2010], years[2011], years[2026]) == (1990, 2026, 2, 2, 1, 1)


# ---- The file
def test_the_file_is_withheld_when_the_data_does_not_look_right(tmp_path, capsys, monkeypatch):
    out = tmp_path / 'gone.json'
    out.write_text('old', encoding='utf-8')
    assert gone.publish_gone(tmp_path, META, {'000001': pack(LEFT)}, DAY) == ['few_medicines', 'few_years'] and not out.exists()
    assert gone.publish_gone(tmp_path, META, None, DAY) == ['error'] and 'withheld' in capsys.readouterr().out
    for name in ('MIN_GONE', 'MIN_YEARS', 'MIN_YEAR'):
        monkeypatch.setattr(gone, name, 1)
    assert gone.publish_gone(tmp_path, META, {'000001': pack(LEFT)}, DAY) == [] and json.loads(out.read_text(encoding='utf-8'))['day'] == DAY


def test_differences_finds_a_medicine_outside_its_years():
    doc = made(pack(LEFT))
    doc['years'] = {'first': 1980, 'counts': [0] * 47}
    assert 'years' in gone.differences(doc)
    doc['medicines'][0]['last'] = '2027-01-01'
    assert 'dates' in gone.differences(doc)


def test_the_built_file_has_no_medicine_that_the_site_shows_on_the_market():
    site = ROOT / 'site'
    if not (site / 'gone.json').exists() or not (site / 'a').exists():
        pytest.skip('no build')
    doc = json.loads((site / 'gone.json').read_text(encoding='utf-8'))
    assert gone.differences(doc) == [] and len({m['atc'] for m in doc['medicines']}) == len(doc['medicines'])
    pages = {code: page for path in (site / 'a').glob('*.json') for code, page in json.loads(path.read_text(encoding='utf-8'))['pages'].items()}
    for m in doc['medicines']:
        packs = [p for form in pages.get(m['atc'], {}).get('forms', []) for s in form['strengths'] for p in s['packs']]
        assert all(p.get('left') for p in packs), m['atc']
    # Without a script or a table the English page would show these in Finnish.
    assert [m['atc'] for m in doc['medicines'] if not m['en']] == []


# ---- The page and the words
def test_the_page_is_outside_the_menu_with_a_link_from_trends_and_the_briefing():
    assert PAGES['gone']['nav'] is None
    out = render_pages(749)
    page = out['gone.html']
    assert page.index('src="assets/lib.') < page.index('src="assets/research.') < page.index('src="assets/gone.') and 'data-page="gone"' in page
    assert page.count('<h1') == 1 and 'aria-current' not in page and '<noscript>' in page and '<label for="gn-year"' in page
    assert [name for name, html in out.items() if 'href="gone.html' in html] == ['trends.html'] and out['trends.html'].count('href="gone.html"') == 1
    assert 'data-i18n="gnLink"' in out['trends.html'] and "{href: 'gone.html'}" in (ROOT / 'site/briefing.js').read_text(encoding='utf-8')


def strings(lang):
    part = (ROOT / 'site/i18n.js').read_text(encoding='utf-8').split('\n  fi: {', 1)[lang == 'fi']
    return dict(re.findall(r'^    (gn[A-Za-z]+|title_gone|desc_gone): (.+),\s*$', part, re.M))


def test_both_languages_have_the_same_strings_and_the_safety_sentences():
    en, fi = strings('en'), strings('fi')
    assert list(en) == list(fi) and len(en) == 21
    for text, wanted in ((en['gnSafety'], ('special permit', 'ask your pharmacy', 'does not show pharmacy stock')), (fi['gnSafety'], ('erityisluvalla', 'kysy apteekista', 'ei näytä apteekkien varastoja')),
                         (en['gnHowEarly'], ('before 1996', 'are missing')), (fi['gnHowEarly'], ('ennen vuotta 1996', 'puuttuu'))):
        assert all(part in text for part in wanted), text
    assert not any('—' in text for text in [*en.values(), *fi.values()])
    page = render_pages(749)['gone.html']
    for key in {'gnTitle', 'gnLead', 'gnUnavailable', 'gnYear', 'gnSafety', 'gnHowGone', 'gnHowEarly', 'gnHowBy'}:
        assert re.search(f'data-i18n="{key}"( hidden)?>{re.escape(json.loads(en[key]))}<', page), key
    # The note stands open above the list, never in a fold.
    assert page.index('data-i18n="gnSafety"') < page.index('id="gn-list"') < page.index('<details')
