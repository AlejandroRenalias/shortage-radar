"""What a search engine can show of the site: titles, descriptions, snippet text, canonical and noindex, and the sitemap.

A search result can be days or weeks older than the page. So a title or a description never states a status, and the text of the
medicine pages that states a status or a date is marked data-nosnippet in the HTML as built.
"""
import json
import re
from html import unescape
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from pages import render_pages, repair_script
from pilot_list import INDEX_FILE, PILOT, path
from pilot_pages import INDEX_DESCRIPTION, INDEX_TITLE, SHARED, index_page, medicine_page, name_html, publish_pilot
from site_url import SITE_URL, page_url
from test_pilot_pages import META, fixture, meta_for, notice, records_of

UNINDEXED = ('medicine.html', 'medicines.html', 'group.html', 'substance.html', 'compare.html')
# Words that say something about the list, a notice or supply. "saatavuus" and "toimitushäiriöt" alone name the subject of a page.
STATUS = re.compile(r'saatavilla|ei ole ilmoitusta|on ilmoitus|ei ilmoitusta|tulevas|alkamispäivä|päättymispäivä|arviopäivä|häiriö(stä|llä)|'
                    r'ilmoitettu (häiriö|alkavaksi)|ei voi nyt näyttää|vanhentun|apteekilla sitä|listalta poistuminen|aiemmin listalla|'
                    r'\b(?:listed|absent)\b|\d{4}-\d{2}-\d{2}|\bvnr\b|\d{1,2}\.\d{1,2}\.\d{4}|\b\d{6}\b', re.I)
VOID = {'meta', 'link', 'br', 'wbr', 'col', 'img', 'input', 'hr', 'path', 'rect', 'circle'}


class Snippet(HTMLParser):
    """The body text that a search engine may quote: everything outside data-nosnippet, which Google reads on div, span and section."""

    def __init__(self, html):
        super().__init__()
        self.stack, self.text, self.hidden, self.marked = [], [], [], set()
        self.feed(html.split('<body>', 1)[1].split('</body>')[0])

    def handle_starttag(self, tag, attrs):
        mine = 'data-nosnippet' in dict(attrs)
        if mine:
            self.marked.add(tag)
        if tag not in VOID:
            self.stack.append((tag, mine))

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag not in VOID:
            opened, _ = self.stack.pop()
            assert opened == tag, (opened, tag)

    def handle_data(self, data):
        (self.hidden if any(mine for _, mine in self.stack) else self.text).append(data)


def head_values(html):
    head = html.split('</head>')[0]
    return (re.findall(r'<title>(.*?)</title>', head)
            + re.findall(r'<meta (?:name|property)="(?:description|og:title|og:description|twitter:title|twitter:description)" content="([^"]*)">', head))


def ld_blocks(html):
    return re.findall(r'<script type="application/ld\+json">(.*?)</script>', html.split('</head>')[0], re.S)


def json_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for child in value.values() if isinstance(value, dict) else value:
            yield from json_strings(child)


def check_structured_head(html, medicine=None):
    """Check all nested values after JSON decoding, then require exactly the permanent fields."""
    block, = ld_blocks(html)
    data = json.loads(block)
    for value in json_strings(data):
        assert not STATUS.search(value), value
    name, description = head_values(html)[:2]
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)">', html)
    expected = {
        '@context': 'https://schema.org', '@type': 'MedicalWebPage' if medicine else 'CollectionPage',
        'name': unescape(name), 'description': unescape(description), 'url': canonical, 'inLanguage': 'fi',
        'isPartOf': {'@type': 'WebSite', 'name': 'Saatavuustutka', 'url': SITE_URL},
        'publisher': {'@type': 'Organization', 'name': 'Saatavuustutka', 'url': SITE_URL},
    }
    if medicine:
        expected['about'] = {'@type': 'Drug', 'name': medicine['name'], 'activeIngredient': medicine['substance']}
    else:
        links = re.findall(r'<li><a href="(laake/[^"]+)">(.*?)</a></li>', html)
        assert len(links) == len(PILOT)
        expected['hasPart'] = [{'@type': 'MedicalWebPage', 'url': page_url(url), 'name': unescape(re.sub(r'<[^>]+>', '', label))} for url, label in links]
    assert data == expected
    return block


def build(folder, events, meta=META, records=None):
    folder.mkdir(exist_ok=True)
    states = publish_pilot(folder, events, meta, records_of(events) if records is None else records)
    return states, {m['slug']: (folder / path(m)).read_text(encoding='utf-8') for m in PILOT}


def one(medicine, events, meta=META, records=None):
    """(state, html) of the page of one medicine, as the whole build writes it (test_the_build_writes_each_page_as_built_alone)."""
    state, data = medicine_page(medicine, events, meta, records_of(events) if records is None else records)
    return state, data.decode('utf-8')


NAMES = [m['name'] for m in PILOT]
M = PILOT[1]


def cases(M):
    """name: (events, meta, records, expected state of M, words the page says inside data-nosnippet)"""
    vnr = M['vnrs'][0]
    others = [e for e in fixture() if e['name'] != M['name']]
    disputed = records_of(fixture()) | {vnr: {(M['name'], M['atc'], '14 mg'), (M['name'], M['atc'], '3 mg')}}
    return {
        'listed': (fixture(), META, None, 'listed', 'on ilmoitus'),
        'status changes to upcoming': ([notice(M, v, Valid='E', UnavailableFrom='2026-12-20') for v in M['vnrs']] + others, META, None, 'listed', 'Ilmoitettu alkavaksi'),
        'left the list': (others + [notice(M, v, removed_on='2026-12-01') for v in M['vnrs']], META, None, 'absent', 'ei ole ilmoitusta'),
        'register records disagree': (fixture(), META, disputed, 'withheld', 'ei voi nyt näyttää'),
        'old package number': (fixture() + [notice(M, '111111', removed_on='2026-10-01')], META, records_of(fixture() + [notice(M, '111111')]), 'listed', 'on ilmoitus'),
        'old number, no current notice': (others + [notice(M, '111111', removed_on='2026-10-01')], META, records_of(others + [notice(M, '111111')]), 'absent', 'Aiemmin listalla'),
        'built just before midnight': (fixture(), meta_for(built='2026-12-03T21:59:00+00:00'), None, 'listed', 'on ilmoitus'),
        'built just after midnight, stale source': (fixture(), meta_for(modified='Mon, 30 Nov 2026 12:00:00 GMT', built='2026-12-03T22:01:00+00:00'), None, 'listed', 'vanhentunut'),
        'missing strength': ([dict(e, strength='') if e['name'] == M['name'] else e for e in fixture()], META, None, 'withheld', 'ei voi nyt näyttää'),
    }


@pytest.mark.parametrize('case', list(cases(PILOT[0])))
def test_the_build_writes_each_page_as_built_alone(tmp_path, case):
    """The tests by name read the page of one medicine alone (one()); the build writes the same bytes for every entry, in every case."""
    events, meta, records, _, _ = cases(M)[case]
    states, pages = build(tmp_path, events, meta, records)
    for m in PILOT:
        assert (states[m['slug']], pages[m['slug']]) == one(m, events, meta, records), m['name']


@pytest.mark.parametrize('case', list(cases(PILOT[0])))
@pytest.mark.parametrize('name', NAMES)
def test_no_status_or_date_in_the_head_or_in_snippet_text(name, case):
    M = next(m for m in PILOT if m['name'] == name)
    events, meta, records, state, said = cases(M)[case]
    built, html = one(M, events, meta, records)
    assert built == state
    _, plain = one(M, fixture())
    assert head_values(html) == head_values(plain)
    indexed = state != 'withheld'  # a withheld page is not indexed: noindex, and no canonical or og:url
    if indexed:
        assert [check_structured_head(html, M)] == ld_blocks(plain)
    else:
        assert 'application/ld+json' not in html
    head = html.split('</head>')[0]
    assert (f'<link rel="canonical" href="{page_url(path(M))}">' in head) == indexed == ('og:url' in head) == ('noindex' not in head)
    assert 'noindex' not in head or head.count('<meta name="robots" content="noindex">') == 1
    snippet = Snippet(html)
    assert snippet.marked <= {'div', 'span', 'section'}
    # The general advice says that a pharmacist can tell what is available ("saatavilla"): the same on every page, and about no one medicine.
    quoted = ' '.join(' '.join(snippet.text).split())
    assert SHARED['whatTextRest'] in quoted
    for value in head_values(html) + [quoted.replace(SHARED['whatTextRest'], '')]:
        assert not STATUS.search(value), (case, STATUS.search(value).group(), value)
    assert said in ' '.join(snippet.hidden)


def test_the_head_has_the_medicine_name_and_the_search_words(tmp_path):
    _, pages = build(tmp_path, fixture())
    for m in PILOT:
        title, description, og_title, og_description = head_values(pages[m['slug']])
        for value in (title, og_title):
            assert value == f"{m['name']}: saatavuus ja toimitushäiriöt | Saatavuustutka"
        for value in (description, og_description):
            assert m['name'] in value and 'saatavuus ja toimitushäiriöt' in value


def test_the_advice_stays_quotable(tmp_path):
    _, pages = build(tmp_path, fixture())
    text = ' '.join(Snippet(pages[M['slug']]).text)
    assert 'Mitä tehdä' in text and M['name'] in text and M['substance'] in text


@pytest.mark.parametrize('site_path', [None, '/shortage-radar/'])  # Cloudflare Pages and the GitHub Pages copy
def test_the_script_pages_are_not_indexed_and_name_no_other_address(monkeypatch, site_path):
    if site_path:
        monkeypatch.setenv('SITE_PATH', site_path)
    else:
        monkeypatch.delenv('SITE_PATH', raising=False)
    out = render_pages(749)
    for name, html in out.items():
        head = html.split('</head>')[0]
        if name in UNINDEXED:
            assert head.count('<meta name="robots" content="noindex">') == 1, name
            assert 'rel="canonical"' not in head and 'og:url' not in head, name
        else:
            assert 'noindex' not in head, name
            if name != '404.html':
                assert f'<link rel="canonical" href="{page_url(name)}">' in head, name
        for address in re.findall(r'(?:rel="canonical" href|property="og:url" content)="([^"]*)"', head):
            assert address not in {page_url(f) for f in UNINDEXED}, name


def test_no_script_writes_a_canonical_or_robots_tag():
    for script in (ROOT / 'site').glob('*.js'):
        source = script.read_text(encoding='utf-8')
        assert not re.search(r'canonical[\'"\]]|[\'"]robots[\'"]|noindex|og:url|document\.head\b', source), script.name


def test_the_sitemap_lists_only_indexable_pages_and_no_lastmod():
    root = ET.parse(ROOT / 'site/sitemap.xml').getroot()
    urls = [e.text for e in root.iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
    assert not any(e.tag.endswith('lastmod') for e in root.iter())
    assert not {page_url(f) for f in UNINDEXED} & set(urls)
    out = render_pages(749)
    for url in urls:
        name = url[len(SITE_URL):]
        html = out.get((name or 'index') + '.html')
        if html:
            assert 'noindex' not in html, url


def test_the_finnish_home_description_names_both_words():
    source = (ROOT / 'site/i18n.js').read_text(encoding='utf-8')
    description = re.findall(r'^ *desc_index: "(.*)",\r?$', source, re.M)[-1]
    assert 'saatavuushäiriö' in description and 'toimitushäiriöt' in description


@pytest.mark.parametrize('name', NAMES)
def test_the_quotable_text_is_the_same_with_and_without_data(name):
    """What a search engine may quote of a page is the same text whatever the data says, apart from the name and the substance."""
    M = next(m for m in PILOT if m['name'] == name)
    quotable = {}
    for case, (events, meta, records, state, _) in cases(M).items():
        quotable[case] = ' '.join(' '.join(Snippet(one(M, events, meta, records)[1]).text).split())
    assert len(set(quotable.values())) == 1, {k: v for k, v in quotable.items()}


def test_the_index_page_names_every_entry_and_states_nothing_that_the_data_decides(tmp_path):
    build(tmp_path, fixture())
    html = (tmp_path / INDEX_FILE).read_text(encoding='utf-8')
    head = html.split('</head>')[0]
    check_structured_head(html)
    assert re.findall(r'<title>(.*?)</title>', head) == [INDEX_TITLE]
    assert f'<link rel="canonical" href="{page_url(INDEX_FILE)}">' in head and 'noindex' not in head
    for value in head_values(html):
        assert 'saatavuus' in value and 'toimitushäiriö' in value and not STATUS.search(value), value
    main = re.sub(r'<[^>]+>', ' ', html.split('<main', 1)[1].split('>', 1)[1].split('</main>')[0])
    assert not STATUS.search(main) and not re.search(r'\d', main.replace('0–9', '')), main
    assert not Snippet(html).hidden and 'data-nosnippet' not in html and 'id="stale"' not in html
    # The scripts of the other pages, so that the page loads like them (the page check needs them); they write nothing into this page.
    assert re.findall(r'<script[^>]*src="assets/([a-z0-9]+)\.[0-9a-f]{10}\.js" defer></script>', html) == ['i18n', 'lib', 'laake'] and html.count('<script') == 5
    assert re.findall(r'<script>(.*?)</script>', html, re.S) == [repair_script()]
    assert html.count('<script type="application/ld+json">') == 1
    for m in PILOT:
        # The name may break after a slash on a phone (pilot_pages.name_html); the link is inline-flex, so its text is one span.
        assert f'<a href="{path(m)}"><span>{name_html(m["name"])}</span></a>' in html
    assert html.count('<a href="laake/') == len(PILOT)


@pytest.mark.parametrize('case', list(cases(PILOT[0])))
def test_the_index_page_is_the_same_whatever_the_data_says(tmp_path, case):
    events, meta, records, _, _ = cases(PILOT[0])[case]
    build(tmp_path / 'case', events, meta, records)
    build(tmp_path / 'plain', fixture())
    assert (tmp_path / 'case' / INDEX_FILE).read_bytes() == (tmp_path / 'plain' / INDEX_FILE).read_bytes() == index_page().encode('utf-8')


@pytest.mark.parametrize('site_path', [None, '/shortage-radar/'])
def test_the_medicine_and_index_pages_name_the_main_host_whatever_the_copy(monkeypatch, tmp_path, site_path):
    """The GitHub Pages copy (SITE_PATH) has the same canonical addresses, the same sitemap and the same pages."""
    if site_path:
        monkeypatch.setenv('SITE_PATH', site_path)
    else:
        monkeypatch.delenv('SITE_PATH', raising=False)
    _, pages = build(tmp_path, fixture())
    for file, html in [(path(m), pages[m['slug']]) for m in PILOT] + [(INDEX_FILE, (tmp_path / INDEX_FILE).read_text(encoding='utf-8'))]:
        assert f'<link rel="canonical" href="{page_url(file)}">' in html and page_url(file).startswith(SITE_URL), file
    assert (tmp_path / 'sitemap.xml').read_text(encoding='utf-8').count('<loc>' + SITE_URL) == len(PILOT) + 9


def test_structured_data_is_identical_on_two_days_and_omitted_when_withheld(tmp_path):
    payloads = []
    for day in ('2026-12-03', '2026-12-04'):
        for case in ('listed', 'left the list', 'register records disagree'):
            events, _, records, expected, _ = cases(M)[case]
            states, pages = build(tmp_path, events, dict(META, snapshot_date=day), records)
            assert states[M['slug']] == expected
            html = pages[M['slug']]
            if expected == 'withheld':
                assert 'noindex' in html and 'application/ld+json' not in html
            else:
                payloads.append(check_structured_head(html, M).encode('utf-8'))
    assert len(payloads) == 4 and len(set(payloads)) == 1


@pytest.mark.parametrize('bad', ['saatavilla', 'on ilmoitus', '3.12.2026', '2026-12-03'])
def test_structured_head_rejects_status_and_dates_in_nested_values(tmp_path, bad):
    _, pages = build(tmp_path, fixture())
    html = pages[M['slug']]
    original, = ld_blocks(html)
    data = json.loads(original)
    data['about']['name'] += ' ' + bad
    with pytest.raises(AssertionError, match=re.escape(bad)):
        check_structured_head(html.replace(original, json.dumps(data)), M)


def test_json_ld_round_trips_script_end_tags_and_special_characters():
    from pilot_pages import document
    special = '</script><script>alert(1)</script>"&\u2028\u2029'
    medicine = dict(M, name='Name ' + special, substance='Substance ' + special)
    html = document(medicine, '', META)
    raw = check_structured_head(html, medicine)
    assert '<' not in raw and '\u2028' not in raw and '\u2029' not in raw
    assert html.count('<script') == 5  # with the repair of a file that does not load
