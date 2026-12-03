"""The SEO pilot: five static Finnish medicine pages (scripts/pilot_list.py, scripts/pilot_pages.py)."""
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import pilot_pages
from pages import PAGES, SITE_URL, render_pages
from pilot_list import PILOT, path
from pilot_pages import SHARED, fi_date, publish_pilot

DAY = '2026-12-03'
META = {'snapshot_date': DAY}


def notice(entry, vnr, **over):
    return dict({'NordicArticleNumber': vnr, 'name': entry['name'], 'atc': entry['atc'], 'substances': entry['substance'], 'strength': '2.5 mg',
                 'form': 'tabletti', 'pack_label': {'en': '30 tablets', 'fi': '30 tablettia'}, 'Company': 'Firma Oy', 'Valid': 'K',
                 'UnavailableFrom': '2026-11-02', 'EndingDate': '2027-01-20', 'DateOfTheNotification': '2026-11-01', 'removed_on': None}, **over)


def fixture():
    return [notice(m, v) for m in PILOT for v in m['vnrs']]


def build(tmp_path, events, meta=META):
    states = publish_pilot(tmp_path, events, meta)
    return states, {m['slug']: (tmp_path / path(m)).read_text(encoding='utf-8') for m in PILOT}


def one(pattern, html):
    found = re.findall(pattern, html)
    assert len(found) == 1, (pattern, found)
    return found[0]


def visible(html):
    return unescape(re.sub(r'<[^>]+>', ' ', html.split('<main', 1)[1].split('</main>')[0]))


def slugify(name):
    plain = ''.join(c for c in unicodedata.normalize('NFKD', name) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', '-', plain.lower()).strip('-')


def test_five_distinct_medicines_with_addresses_that_follow_the_rule_and_cannot_collide():
    assert len(PILOT) == 5
    for key in ('slug', 'name', 'atc', 'substance'):
        assert len({m[key] for m in PILOT}) == 5, key
    for m in PILOT:
        assert m['slug'] == slugify(m['name']) and re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', m['slug'])


def test_five_pages_with_their_own_title_description_and_canonical(tmp_path):
    states, pages = build(tmp_path, fixture())
    assert set(states.values()) == {'listed'}
    assert sorted(p.name for p in (tmp_path / 'laake').iterdir()) == sorted(m['slug'] + '.html' for m in PILOT)
    titles, descriptions, urls = set(), set(), set()
    for m in PILOT:
        html = pages[m['slug']]
        url = SITE_URL + path(m)
        assert url.isascii() and '<html lang="fi"' in html and 'noindex' not in html and '<script' not in html
        title = one(r'<title>(.*?)</title>', html)
        description = one(r'<meta name="description" content="([^"]*)">', html)
        assert m['name'] in title and m['name'] in description
        assert one(r'<link rel="canonical" href="([^"]*)">', html) == url
        assert one(r'property="og:url" content="([^"]*)"', html) == url
        assert one(r'property="og:title" content="([^"]*)"', html) == title
        assert html.count('<h1') == 1
        titles.add(title), descriptions.add(description), urls.add(url)
    assert len(titles) == len(descriptions) == len(urls) == 5


def test_the_details_are_in_the_html(tmp_path):
    _, pages = build(tmp_path, fixture())
    for m in PILOT:
        text = visible(pages[m['slug']])
        for part in (m['name'], m['substance'], '2,5 mg', 'tabletti', '30 tablettia', 'Firma Oy', '2.11.2026', '20.1.2027', '3.12.2026',
                     'Yrityksen arvioima päättymispäivä', 'päivätyllä saatavuushäiriölistalla on ilmoitus', 'Tämä ei kerro, onko apteekilla sitä.',
                     'Tämä ei ole lääketieteellinen neuvo.', 'CC BY 4.0', SHARED['ptInfoSource'], SHARED['footerTransform']):
            assert part in text, (m['slug'], part)
        for v in m['vnrs']:
            assert v in text
            assert f'href="../medicine.html?vnr={v}"' in pages[m['slug']]
        assert 'href="https://fimea.fi/avoin_data"' in pages[m['slug']] and 'href="../shortages.html"' in pages[m['slug']]


def test_all_data_text_is_escaped(tmp_path):
    bad = '<img src=x onerror=1>"&\''
    events = fixture()
    events[0] = dict(events[0], Company=bad, form=bad, strength=bad, substances=bad, pack_label={'fi': bad, 'en': bad})
    states, pages = build(tmp_path, events)
    html = pages[PILOT[0]['slug']]
    assert states[PILOT[0]['slug']] == 'listed'
    assert '<img' not in html and '&lt;img src=x onerror=1&gt;' in html and bad in visible(html)
    assert 'content="<' not in html


def test_a_medicine_that_left_the_list_keeps_its_page_without_old_dates(tmp_path):
    m = PILOT[3]
    events = [e for e in fixture() if e['name'] != m['name']]
    events += [notice(m, v, removed_on='2026-12-01', UnavailableFrom='2026-03-04', EndingDate='2026-11-28', Company='Vanha Oy') for v in m['vnrs']]
    states, pages = build(tmp_path, events)
    html, text = pages[m['slug']], visible(pages[m['slug']])
    assert states[m['slug']] == 'absent' and list(states.values()).count('listed') == 4
    assert 'Fimean 3.12.2026 päivätyllä saatavuushäiriölistalla ei ole ilmoitusta lääkkeestä Yasmin.' in text
    assert 'Tämä ei kerro, onko apteekilla sitä.' in text and 'Listalta poistuminen ei osoita' in text
    for old in ('4.3.2026', '28.11.2026', '1.12.2026', 'Vanha Oy', 'päättymispäivä', 'Ilmoitettu häiriö', 'alkamispäivä'):
        assert old not in text, old
    for v in m['vnrs']:
        assert f'href="../medicine.html?vnr={v}"' in html
    assert one(r'<link rel="canonical" href="([^"]*)">', html) == SITE_URL + path(m) and 'noindex' not in html
    _, listed = build(tmp_path, fixture())
    for pattern in (r'<title>(.*?)</title>', r'<meta name="description" content="([^"]*)">'):
        assert one(pattern, html) == one(pattern, listed[m['slug']])


def test_two_notices_of_one_package_the_ongoing_one_first(tmp_path):
    m = PILOT[1]
    vnr = m['vnrs'][0]
    events = fixture() + [notice(m, vnr, Valid='E', UnavailableFrom='2026-12-20', EndingDate='2027-03-05', DateOfTheNotification='2026-11-30', Company='Toinen Oy')]
    # Upcoming first in the input: the order of the rows must not decide.
    for rows in (events, events[::-1]):
        _, pages = build(tmp_path, rows)
        text = visible(pages[m['slug']])
        assert text.count('VNR:') == 1 and '1 pakkaus.' in text
        assert text.index('Firma Oy') < text.index('Toinen ilmoitus samasta pakkauksesta') < text.index('Toinen Oy')
        assert text.index('Ilmoitettu häiriö') < text.index('Ilmoitettu alkavaksi')
        assert '20.12.2026' in text and '5.3.2027' in text and 'tulevasta' not in text


def test_an_upcoming_notice_is_never_worded_as_started(tmp_path):
    m = PILOT[2]
    events = [notice(m, m['vnrs'][0], Valid='E', UnavailableFrom='2026-12-15')] + [e for e in fixture() if e['name'] != m['name']]
    text = visible(build(tmp_path, events)[1][m['slug']])
    assert 'tulevasta saatavuushäiriöstä' in text and 'Ilmoitettu alkavaksi' in text and 'Arvioitu alkamispäivä' in text
    assert 'Ilmoitettu häiriö' not in text


@pytest.mark.parametrize('change', [
    {'Company': ''}, {'EndingDate': 'soon'}, {'UnavailableFrom': ''}, {'strength': ''}, {'form': ''}, {'pack_label': None}, {'Valid': 'X'},
    {'atc': 'A00AA00'}, {'name': 'Estradot Uusi'}, {'name': ''},
])
def test_unsafe_data_withholds_one_page_and_makes_no_claim(tmp_path, capsys, change):
    events = fixture()
    events[0] = dict(events[0], **change)
    states, pages = build(tmp_path, events)
    assert states == {m['slug']: 'withheld' if i == 0 else 'listed' for i, m in enumerate(PILOT)}
    html = pages[PILOT[0]['slug']]
    text = visible(html)
    assert 'ei voi nyt näyttää' in text and 'Tämä ei kerro, onko apteekilla sitä.' in text
    assert 'ei ole ilmoitusta' not in text and 'on ilmoitus' not in text and not re.search(r'\d+\.\d+\.\d{4}', text)
    assert one(r'<link rel="canonical" href="([^"]*)">', html) == SITE_URL + path(PILOT[0])
    assert '::warning::Medicine page estradot withheld' in capsys.readouterr().out


@pytest.mark.parametrize('events,meta', [([], META), (None, META), ([{}], META), ('fixture', {}), ('fixture', {'snapshot_date': 'x'})])
def test_broken_input_never_raises_and_all_five_files_exist(tmp_path, events, meta):
    states, pages = build(tmp_path, fixture() if events == 'fixture' else events, meta)
    assert set(states.values()) == {'withheld'} and len(pages) == 5


def test_build_catches_a_failure_of_the_whole_pilot():
    source = (ROOT / 'scripts/build.py').read_text(encoding='utf-8')
    assert re.search(r'try:\n\s+from pilot_pages import publish_pilot\n\s+publish_pilot\(.*\n\s+except Exception', source)


def test_same_input_same_output(tmp_path):
    (tmp_path / 'a').mkdir(), (tmp_path / 'b').mkdir()
    _, first = build(tmp_path / 'a', fixture())
    _, second = build(tmp_path / 'b', fixture()[::-1], dict(META, generated_at='later', last_checked='2030-01-01'))
    assert first == second


def test_sitemap_adds_exactly_these_five_and_each_has_a_file(tmp_path):
    build(tmp_path, fixture())
    urls = [e.text for e in ET.parse(ROOT / 'site/sitemap.xml').getroot().iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
    pilot = [u for u in urls if '/laake/' in u]
    assert pilot == [SITE_URL + path(m) for m in PILOT] and len(urls) == len(set(urls))
    for url in pilot:
        assert (tmp_path / url[len(SITE_URL):]).is_file()


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.refs, self.ids = [], set()
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.ids.add(a.get('id'))
        self.refs += [a[k] for k in ('href', 'src') if a.get(k)]


def test_every_internal_link_on_the_pages_and_the_linking_page_resolves(tmp_path):
    _, pages = build(tmp_path, fixture())
    linking = render_pages(749)
    built = set(linking) | {path(m) for m in PILOT}
    # Files that build.py writes and render_pages does not.
    data = {'feed.xml', 'feed-fi.xml', 'shortages.csv', 'data.json', 'critical.html'}
    for name, html in [(path(m), pages[m['slug']]) for m in PILOT] + [('shortages.html', linking['shortages.html'])]:
        found = Links(html)
        for ref in found.refs:
            url = urljoin(SITE_URL + name, ref)
            if not url.startswith(SITE_URL):
                continue
            target = urlsplit(url).path[len(urlsplit(SITE_URL).path):] or 'index.html'
            assert target in built or target in data or (ROOT / 'site' / target).is_file(), (name, ref)
            fragment = urlsplit(url).fragment
            if fragment:
                own = target == name
                assert fragment in (found if own else Links(linking[target])).ids, (name, ref)
    for m in PILOT:
        assert f'<a href="{path(m)}">' in linking['shortages.html']
    assert all('laake/' not in html for f, html in linking.items() if f != 'shortages.html')


def test_copied_strings_equal_the_site_strings():
    source = (ROOT / 'site/i18n.js').read_text(encoding='utf-8')
    for key, value in SHARED.items():
        found = [bytes(x, 'ascii', 'backslashreplace').decode('unicode_escape') if '\\u' in x else x
                 for x in re.findall(rf'\b{key}: "((?:[^"\\]|\\.)*)"', source)]
        assert value in found, key
    assert {m['nav'] for m in PAGES.values() if m['nav']} <= set(SHARED)


def test_real_captures_without_register_details_never_say_not_on_the_list(tmp_path):
    from build import events, load_snapshots
    es, _ = events(load_snapshots()[0])
    # The captures have no register details, so a listed package cannot match by name: the pages must be withheld, never "not on the list".
    states = publish_pilot(tmp_path, es, META)
    listed = {e['NordicArticleNumber'] for e in es if not e['removed_on']}
    for m in PILOT:
        if set(m['vnrs']) & listed:
            assert states[m['slug']] == 'withheld'
