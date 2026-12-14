"""What a search engine can show of the site: titles, descriptions, snippet text, canonical and noindex, and the sitemap.

A search result can be days or weeks older than the page. So a title or a description never states a status, and the text of the
medicine pages that states a status or a date is marked data-nosnippet in the HTML as built.
"""
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from pages import render_pages
from pilot_list import PILOT, path
from pilot_pages import SHARED, publish_pilot
from site_url import SITE_URL, page_url
from test_pilot_pages import META, fixture, meta_for, notice, records_of

UNINDEXED = ('medicine.html', 'medicines.html', 'group.html')
# Words that say something about the list, a notice or supply. "saatavuus" and "toimitushäiriöt" alone name the subject of a page.
STATUS = re.compile(r'saatavilla|ei ole ilmoitusta|on ilmoitus|ei ilmoitusta|tulevas|alkamispäivä|päättymispäivä|arviopäivä|häiriö(stä|llä)|'
                    r'ilmoitettu (häiriö|alkavaksi)|ei voi nyt näyttää|vanhentun|apteekilla sitä|listalta poistuminen|aiemmin listalla|'
                    r'\bvnr\b|\d{1,2}\.\d{1,2}\.\d{4}|\b\d{6}\b', re.I)
VOID = {'meta', 'link', 'br', 'col', 'img', 'input', 'hr', 'path', 'rect', 'circle'}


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


def build(folder, events, meta=META, records=None):
    folder.mkdir(exist_ok=True)
    states = publish_pilot(folder, events, meta, records_of(events) if records is None else records)
    return states, {m['slug']: (folder / path(m)).read_text(encoding='utf-8') for m in PILOT}


M = PILOT[1]  # Rybelsus
VNR = M['vnrs'][0]


def others():
    return [e for e in fixture() if e['name'] != M['name']]


def disputed():
    return records_of(fixture()) | {VNR: {(M['name'], M['atc'], '14 mg'), (M['name'], M['atc'], '3 mg')}}


# name: (events, meta, records, expected state of M, words the page says inside data-nosnippet)
CASES = {
    'listed': (fixture(), META, None, 'listed', 'on ilmoitus'),
    'status changes to upcoming': ([notice(M, v, Valid='E', UnavailableFrom='2026-12-20') for v in M['vnrs']] + others(), META, None, 'listed', 'Ilmoitettu alkavaksi'),
    'left the list': (others() + [notice(M, v, removed_on='2026-12-01') for v in M['vnrs']], META, None, 'absent', 'ei ole ilmoitusta'),
    'register records disagree': (fixture(), META, disputed(), 'withheld', 'ei voi nyt näyttää'),
    'old package number': (fixture() + [notice(M, '111111', removed_on='2026-10-01')], META, records_of(fixture() + [notice(M, '111111')]), 'listed', 'on ilmoitus'),
    'old number, no current notice': (others() + [notice(M, '111111', removed_on='2026-10-01')], META, records_of(others() + [notice(M, '111111')]), 'absent', 'Aiemmin listalla'),
    'built just before midnight': (fixture(), meta_for(built='2026-12-03T21:59:00+00:00'), None, 'listed', 'on ilmoitus'),
    'built just after midnight, stale source': (fixture(), meta_for(modified='Mon, 30 Nov 2026 12:00:00 GMT', built='2026-12-03T22:01:00+00:00'), None, 'listed', 'vanhentunut'),
    'missing strength': ([dict(e, strength='') if e['name'] == M['name'] else e for e in fixture()], META, None, 'withheld', 'ei voi nyt näyttää'),
}


@pytest.mark.parametrize('case', CASES)
def test_no_status_or_date_in_the_head_or_in_snippet_text(tmp_path, case):
    events, meta, records, state, said = CASES[case]
    states, pages = build(tmp_path / 'case', events, meta, records)
    _, plain = build(tmp_path / 'plain', fixture())
    html = pages[M['slug']]
    assert states[M['slug']] == state
    # The head is the same in every state, so a change after the build cannot leave a wrong title or description behind.
    assert head_values(html) == head_values(plain[M['slug']])
    for page in pages.values():
        snippet = Snippet(page)
        assert snippet.marked <= {'div', 'span', 'section'}
        # The general advice says that a pharmacist can tell what is available ("saatavilla"): the same on every page, and about no one medicine.
        quoted = ' '.join(' '.join(snippet.text).split())
        assert SHARED['whatTextRest'] in quoted
        for value in head_values(page) + [quoted.replace(SHARED['whatTextRest'], '')]:
            assert not STATUS.search(value), (case, STATUS.search(value).group(), value)
    assert said in ' '.join(Snippet(html).hidden)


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
