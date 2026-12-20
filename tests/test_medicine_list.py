"""The list of medicine pages (scripts/pilot_list.py) as a whole: its rules, the published addresses that it keeps, and the sitemap that follows it."""
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import pilot_pages
from pilot_list import FOLDER, INDEX_FILE, PILOT, check_list, path, published, slugify
from site_url import page_url
from sitemap import SITE_PAGES, sitemap_urls, sitemap_xml
from test_pilot_pages import META, build, fixture, notice, records_of, visible

NS = '{http://www.sitemaps.org/schemas/sitemap/0.9}loc'


def entry(name, atc='N05AH04', vnr='900001', substance='Quetiapine'):
    return {'slug': slugify(name), 'name': name, 'atc': atc, 'substance': substance, 'vnrs': (vnr,)}


def test_the_list_is_valid():
    assert check_list(PILOT) == []


def test_every_entry_has_the_fields_the_pages_read_and_a_slug_by_the_rule():
    for m in PILOT:
        assert set(m) == {'slug', 'name', 'atc', 'substance', 'vnrs'} and m['vnrs'], m
        assert re.fullmatch(r'[A-Z]\d\d[A-Z][A-Z]\d\d', m['atc']) and all(re.fullmatch(r'\d{6}', v) for v in m['vnrs']), m
        assert m['slug'] == slugify(m['name']) and re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', m['slug'])


@pytest.mark.parametrize('entries,problem', [
    ([entry('Zyprexa'), entry('zyprexa ', vnr='900002')], 'two entries have the name zyprexa'),
    ([entry('Zyprexa'), dict(entry('Zyprexa Velotab', vnr='900002'), slug='zyprexa')], 'two entries have the address zyprexa'),
    ([entry('Zyprexa'), dict(entry('Other', vnr='900002'), slug='wrong')], 'the address of Other is not other'),
    ([entry('Seroquel'), entry('Seroquel Retard', vnr='900002')], 'the name seroquel is the start of the name seroquel retard'),
    ([entry('Seroquel Retard', vnr='900002'), entry('seroquel')], 'the name seroquel is the start of the name seroquel retard'),
    ([entry('Omnic', atc='G04CA02'), entry('Omnic Ocas', atc='G04CA02', vnr='900002')], 'the name omnic is the start of the name omnic ocas'),
    ([entry('Alfa'), entry('Beta')], 'two entries have the VNR 900001'),
])
def test_a_list_that_breaks_a_rule_is_refused(entries, problem):
    assert problem in check_list(entries, [])


def test_a_name_that_starts_another_name_is_not_a_name_that_only_looks_alike():
    # "Imigran" and "Imigran Radis" would be a pair; "Imigran" and "Imitrex" are not, and neither are names in two words with a common first word.
    assert check_list([entry('Imigran'), entry('Imitrex', vnr='900002'), entry('Losec MUPS', vnr='900003'), entry('Losartan', vnr='900004')], []) == []


def test_the_build_fails_on_a_list_that_breaks_a_rule(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot_pages, 'PILOT', (*PILOT, entry('Estradot Uusi', atc='G03CA03', vnr='900005')))
    with pytest.raises(RuntimeError, match='the name estradot is the start of the name estradot uusi'):
        build(tmp_path, fixture())
    assert not (tmp_path / 'laake').exists() or not any((tmp_path / 'laake').iterdir())


def test_the_published_file_has_no_duplicates_and_follows_the_rule():
    addresses = published()
    assert addresses and len(addresses) == len(set(addresses))
    for address in addresses:
        assert re.fullmatch(r'laake/[a-z0-9]+(-[a-z0-9]+)*\.html', address), address


def test_the_list_keeps_every_published_address():
    assert set(published()) <= {path(m) for m in PILOT}
    assert check_list(PILOT, published()) == []


def test_an_entry_removed_from_the_list_fails_the_check():
    # A list without Rybelsus, with the published file as it is committed: the check and the build refuse it.
    shorter = [m for m in PILOT if m['slug'] != 'rybelsus']
    assert 'the published address laake/rybelsus.html is no longer in the list' in check_list(shorter)


def test_an_entry_removed_from_the_list_fails_the_build(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot_pages, 'PILOT', tuple(m for m in PILOT if m['slug'] != 'estradot'))
    with pytest.raises(RuntimeError, match='the published address laake/estradot.html is no longer in the list'):
        build(tmp_path, fixture())


def test_an_entry_may_be_added_and_keeps_the_rest():
    assert check_list([*PILOT, entry('Zzyzx', atc='N03AX22', vnr='900009')]) == []


# The published addresses against the base branch of the pull request, not against the files of this checkout: a line deleted from
# data/published_pages.txt, or an entry deleted from the list, would otherwise take its own protection away. The base is `origin/main`
# (BASE_REF changes it). The CI job fetches it (`git fetch --depth=1 origin main`, .github/workflows/test.yml). Without it these tests skip
# locally with a message and fail in CI (the CI variable that GitHub sets).
BASE_REF = os.environ.get('BASE_REF', 'origin/main')


def git_show(ref, name):
    done = subprocess.run(['git', 'show', f'{ref}:{name}'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    return done.stdout if done.returncode == 0 else None


def base_addresses():
    """The addresses that the base branch publishes: the lines of its data/published_pages.txt (if it has the file) and the slugs of its
    list in scripts/pilot_list.py (every entry of the list of the base is a published page)."""
    listing = git_show(BASE_REF, 'scripts/pilot_list.py')
    if listing is None:
        message = f'the base {BASE_REF} is not available (git fetch origin main)'
        if os.environ.get('CI'):
            pytest.fail(message)
        pytest.skip(message)
    found = {f"{FOLDER}/{slug}.html" for slug in re.findall(r"'slug': '([a-z0-9-]+)'", listing)}
    lines = (git_show(BASE_REF, 'data/published_pages.txt') or '').splitlines()
    found |= {line.split('#')[0].strip() for line in lines if line.split('#')[0].strip()}
    assert len(found) >= 5, found  # the base has at least the five published pages: a smaller set means that it was not read
    return found


def test_the_list_keeps_every_address_of_the_base_branch():
    assert base_addresses() <= {path(m) for m in PILOT}


def test_the_published_file_keeps_every_address_of_the_base_branch():
    assert base_addresses() <= set(published())


def test_every_entry_of_the_list_is_in_the_published_file():
    # Merging an entry publishes its page, so the file names it too. With the test above, an address of this pull request cannot be dropped
    # from the file either: it would be an entry without a line.
    assert {path(m) for m in PILOT} <= set(published())


def test_every_address_of_the_base_branch_is_checked_by_name(monkeypatch):
    # The check names the address that is gone, for every address of the base.
    for address in sorted(base_addresses()):
        assert f'the published address {address} is no longer in the list' in check_list([m for m in PILOT if path(m) != address], [address])


def test_an_entry_with_a_veterinary_atc_code_is_refused():
    # Alfaxan Multidose (VNR 428186) is a veterinary medicine on the register, with the ATC code QN01AX05.
    alfaxan = entry('Alfaxan Multidose', atc='QN01AX05', vnr='428186', substance='Alfaxalone')
    assert any('QN01AX05' in p and 'starts with Q' in p for p in check_list([*PILOT, alfaxan]))
    assert check_list([*PILOT, dict(alfaxan, atc='N01AX05')]) == []
    assert [p for p in check_list([alfaxan], []) if 'starts with Q' in p]


# The sitemap.
def urls_of(file):
    return [e.text for e in ET.parse(file).getroot().iter(NS)]


def committed_sitemap():
    """site/sitemap.xml as committed (HEAD), not as a local build left it: a build with a withheld page writes a shorter file. Where git
    cannot give it (no repository), the file of the checkout."""
    text = git_show('HEAD', 'site/sitemap.xml')
    return text if text is not None else (ROOT / 'site/sitemap.xml').read_text(encoding='utf-8')


def test_the_committed_sitemap_is_the_one_the_build_writes_when_no_page_is_withheld():
    text = committed_sitemap()
    assert [e.text for e in ET.fromstring(text).iter(NS)] == sitemap_urls(PILOT)
    assert text == sitemap_xml(PILOT) and 'lastmod' not in text
    assert sitemap_xml(PILOT).count('<url>') == len(SITE_PAGES) + 1 + len(PILOT)


def test_the_sitemap_has_one_address_for_every_page_with_a_normal_page_and_none_for_a_withheld_page(tmp_path):
    events = [dict(e, strength='') if e['name'] == PILOT[1]['name'] else e for e in fixture()]  # Rybelsus: missing strength
    states, _ = build(tmp_path, events)
    urls = urls_of(tmp_path / 'sitemap.xml')
    assert states[PILOT[1]['slug']] == 'withheld'
    expected = [page_url(path(m)) for m in PILOT if states[m['slug']] != 'withheld']
    assert [u for u in urls if '/laake/' in u] == expected and page_url(path(PILOT[1])) not in urls
    assert urls[:len(SITE_PAGES) + 1] == [page_url(f) for f in (*SITE_PAGES, INDEX_FILE)] and len(urls) == len(set(urls))
    # The withheld page still has its file, the index page still links it, and its head says noindex.
    assert (tmp_path / path(PILOT[1])).is_file() and f'href="{path(PILOT[1])}"' in (tmp_path / INDEX_FILE).read_text(encoding='utf-8')
    assert '<meta name="robots" content="noindex">' in (tmp_path / path(PILOT[1])).read_text(encoding='utf-8')


def test_a_listed_and_an_absent_page_are_both_in_the_sitemap(tmp_path):
    m = PILOT[2]
    states, _ = build(tmp_path, [e for e in fixture() if e['name'] != m['name']])
    assert states[m['slug']] == 'absent'
    assert urls_of(tmp_path / 'sitemap.xml') == sitemap_urls(PILOT)


def test_the_sitemap_names_a_file_for_every_url_the_build_wrote(tmp_path):
    build(tmp_path, fixture())
    for url in urls_of(tmp_path / 'sitemap.xml'):
        name = url[len(page_url('index.html')):]
        if name.startswith('laake') or name == 'laakkeet':
            assert (tmp_path / (name + '.html')).is_file(), url


def pages_of(folder):
    return {p.stem: p.read_text(encoding='utf-8') for p in (folder / 'laake').glob('*.html')}


# Names that are alike. The pages are by exact name and ATC code: another register name never counts for an entry.
def test_a_name_that_starts_another_register_name_is_a_page_by_the_exact_name(tmp_path, monkeypatch):
    prolong = entry('Seroquel Retard', vnr='900101')
    imigran = entry('Imitrex', atc='N02CC01', vnr='900103', substance='Sumatriptan')
    monkeypatch.setattr(pilot_pages, 'PILOT', (*PILOT, prolong, imigran))
    # The register lists "Seroquel" and "Imitrex Radis"; the list has neither. Both are identified, so neither blocks the other pages.
    events = fixture() + [notice(entry('Seroquel'), '900199'), notice(entry('Imitrex Radis', atc='N02CC01'), '900198')]
    states, _ = build(tmp_path, events)
    pages = pages_of(tmp_path)
    assert states['seroquel-retard'] == states['imitrex'] == 'absent'
    for slug, name, other in (('seroquel-retard', 'Seroquel Retard', '900199'), ('imitrex', 'Imitrex', '900198')):
        text = visible(pages[slug])
        assert f'ei ole ilmoitusta lääkkeestä {name}.' in text and other not in pages[slug]
        assert 'Tämä ei kerro, onko apteekilla sitä.' in text and 'Listalta poistuminen ei osoita' in text
    # The other direction: a listed package of the entry's own name does not appear on the page of the shorter name that is not an entry.
    events = fixture() + [notice(prolong, '900101'), notice(entry('Seroquel'), '900199')]
    (tmp_path / 'listed').mkdir()
    states, _ = build(tmp_path / 'listed', events)
    pages = pages_of(tmp_path / 'listed')
    assert states['seroquel-retard'] == 'listed' and '900101' in pages['seroquel-retard'] and '900199' not in pages['seroquel-retard']


@pytest.mark.parametrize('name, related', [
    ('Imigran', 'Imigran Radis'), ('Zyprexa', 'Zyprexa Velotab'),
    ('Losatrix', 'Losatrix Comp'), ('Candemox', 'Candemox Comp'), ('Atrovent Eco', 'Atrovent'),
    ('Estrogel', 'Lenzetto'), ('Biquetan', 'Ketipinor'),
    ('Galantamin Orion', 'Galantamin Stada'), ('Quetiapin Hexal', 'Quetiapine Accord'), ('Duloxetin Stada', 'Duloxetine Accord'),
    ('Bupropion Sandoz', 'Bupropion Accord'), ('Isotretinoin Actavis', 'Isotretinoin Orifarm'), ('Rybelsus', 'Wegovy FlexTouch'),
    ('Duloxetine Accord', 'Duloxetine Accordpharma'),
    ('Wegovy FlexTouch', 'Wegovy'), ('Risperidon ratiopharm', 'Risperidon Ratio'),
    ('Carvedilol Orion', 'Carvedilol Orion Pharma'), ('Buranagel', 'Burana'), ('Palladon', 'Palladon Unotard'),
    ('Dabigatran etexilate STADA Nordic', 'Dabigatran etexilate STADA'), ('Dimethyl fumarate STADA', 'Dimethyl fumarate STADA Nordic'),
    ('Enalapril Orion', 'Enalapril Comp Orion'),
    ('Diuramin', 'Diuramin mite'), ('Losarstad Comp', 'Losarstad'), ('Oftastad comp', 'Oftastad'), ('Cotrim Forte', 'Cotrim'),
    ('Renitec Comp', 'Renitec'), ('Renitec Comp', 'Renitec Plus'),
])
def test_only_a_related_name_listed_leaves_the_exact_page_absent(tmp_path, name, related):
    medicine = next(m for m in PILOT if m['name'] == name)
    other = entry(related, atc=medicine['atc'], substance=medicine['substance'])
    states, pages = build(tmp_path, [notice(other, '900198')])
    slug = medicine['slug']
    assert states[slug] == 'absent' and '900198' not in pages[slug]
    assert page_url(path(medicine)) in urls_of(tmp_path / 'sitemap.xml')


def test_an_absent_page_says_it_covers_only_its_own_trade_name(tmp_path):
    # A substance-and-company name ("Galantamin Orion") with no notice must not read as "galantamine has no notice".
    medicine = next(m for m in PILOT if m['name'] == 'Galantamin Orion')
    other = entry('Galantamin Stada', atc=medicine['atc'], substance=medicine['substance'])
    states, pages = build(tmp_path, [notice(other, '900198')])
    assert states['galantamin-orion'] == 'absent'
    assert ('Sivu koskee vain kauppanimeä Galantamin Orion. Muiden kauppanimien mahdolliset saatavuushäiriöilmoitukset eivät näy tällä sivulla.'
            in visible(pages['galantamin-orion']))


def test_another_atc_for_a_listed_name_withholds_its_page(tmp_path):
    medicine = next(m for m in PILOT if m['name'] == 'Losatrix')
    states, pages = build(tmp_path, fixture() + [notice(medicine, '900198', atc='C09DA01')])
    assert states['losatrix'] == 'withheld' and 'noindex' in pages['losatrix']
    assert page_url(path(medicine)) not in urls_of(tmp_path / 'sitemap.xml')


def test_the_letter_links_of_the_index_page_are_a_named_navigation(tmp_path):
    build(tmp_path, fixture())
    html = (tmp_path / INDEX_FILE).read_text(encoding='utf-8')
    nav = re.search(r'<nav class="az-letters" aria-label="Alkukirjaimet">(.*?)</nav>', html, re.S)
    assert nav and html.count('aria-label="Alkukirjaimet"') == 1
    targets = re.findall(r'<a href="#([a-z0-9]+)">', nav.group(1))
    assert targets and all(f'<section id="{t}" ' in html for t in targets)



@pytest.mark.parametrize('name', ['Sitagliptin/Metformin STADA', 'Oxycodone/Naloxone Krka'])
def test_a_name_with_a_slash_may_break_after_it_on_a_phone(tmp_path, name):
    # As nameHtml in site/lib.js: the heading may break after each slash (not inside "Metformin"); the text is unchanged.
    medicine = next(m for m in PILOT if m['name'] == name)
    states, pages = build(tmp_path, fixture())
    assert states[medicine['slug']] == 'listed'
    heading = pages[medicine['slug']].split('<h1 class="grp-title med-name">', 1)[1].split('</h1>', 1)[0]
    assert heading.count('<wbr>') == name.count('/') and heading.count('<span class="sb"><wbr></span>') == name.count('/')
    assert all(part.endswith('/') for part in heading.split('<span class="sb"><wbr></span>')[:-1])
    assert heading.endswith(' ja Fimean saatavuus\u00adhäiriölista')
    assert re.sub(r'<[^>]+>', '', heading).replace('\u00ad', '') == f'{name} ja Fimean saatavuushäiriölista'


def test_a_name_with_slashes_may_break_after_them_in_the_body_and_its_links_wrap(tmp_path):
    # "Amlodipin/Valsartan/Hydrochlorothiazide Orion" in a sentence or a link is one word without break points: the page scrolls sideways
    # on a phone. The links are inline-flex, so the name and its break spans are inside one span (one flex item that wraps).
    medicine = next(m for m in PILOT if m['name'].count('/') == 2)
    states, pages = build(tmp_path, fixture())
    html = pages[medicine['slug']]
    assert states[medicine['slug']] == 'listed'
    lead = html.split('<p class="grp-summary">', 1)[1].split('</p>', 1)[0]
    assert lead.count('<span class="sb"><wbr></span>') == 2 and medicine['name'] in re.sub(r'<[^>]+>', '', lead)
    for link in re.findall(r'<a href="\.\./medicine\.html\?vnr=\d+">(.*?)</a>', html):
        assert link.startswith('<span>') and link.endswith('</span>') and link.count('<span class="sb"><wbr></span>') == 2, link
        assert medicine['name'] in re.sub(r'<[^>]+>', '', link)
