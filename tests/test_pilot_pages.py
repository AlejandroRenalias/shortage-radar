"""The static Finnish medicine pages of the list (scripts/pilot_list.py, scripts/pilot_pages.py), for every entry of the list."""
import json
import re
import shutil
import subprocess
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
from pages import HOME_LINKS, PAGES, render_pages, repair_script, script_policy
import assets
from site_url import SITE_URL, page_url
from pilot_list import INDEX_FILE, PILOT, path
from pilot_pages import SHARED, fi_date, publish_pilot

DAY = '2026-12-03'
META = {'snapshot_date': DAY}


def notice(entry, vnr, **over):
    return dict({'NordicArticleNumber': vnr, 'name': entry['name'], 'atc': entry['atc'], 'substances': entry['substance'], 'strength': '2.5 mg',
                 'form': 'tabletti', 'pack_label': {'en': '30 tablets', 'fi': '30 tablettia'}, 'Company': 'Firma Oy', 'Valid': 'K',
                 'UnavailableFrom': '2026-11-02', 'EndingDate': '2027-01-20', 'DateOfTheNotification': '2026-11-01', 'removed_on': None}, **over)


def fixture():
    return [notice(m, v) for m in PILOT for v in m['vnrs']]


def records_of(events):
    """What register_identities gives for a register with one record for each VNR of these notices."""
    try:
        return {e['NordicArticleNumber']: {(e['name'], e.get('atc', ''))} for e in events if e.get('name')}
    except Exception:
        return {}


def build(tmp_path, events, meta=META, records=None):
    states = publish_pilot(tmp_path, events, meta, records_of(events) if records is None else records)
    return states, {m['slug']: (tmp_path / path(m)).read_text(encoding='utf-8') for m in PILOT}


def one(pattern, html):
    found = re.findall(pattern, html)
    assert len(found) == 1, (pattern, found)
    return found[0]


def visible(html):
    # A break point after a slash (<span class="sb"><wbr></span>) adds no character, as in the browser; every other tag reads as a space.
    main = html.split('<main', 1)[1].split('</main>')[0].replace('<span class="sb"><wbr></span>', '')
    return unescape(re.sub(r'<[^>]+>', ' ', main))


def slugify(name):
    plain = ''.join(c for c in unicodedata.normalize('NFKD', name) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', '-', plain.lower()).strip('-')


def test_distinct_medicines_with_addresses_that_follow_the_rule_and_cannot_collide():
    assert len(PILOT) >= 5
    for key in ('slug', 'name'):
        assert len({m[key].casefold() for m in PILOT}) == len(PILOT), key
    for m in PILOT:
        assert m['slug'] == slugify(m['name']) and re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', m['slug'])


def test_a_page_for_every_entry_with_its_own_title_description_and_canonical(tmp_path):
    states, pages = build(tmp_path, fixture())
    assert set(states.values()) == {'listed'}
    assert sorted(p.name for p in (tmp_path / 'laake').iterdir()) == sorted(m['slug'] + '.html' for m in PILOT)
    titles, descriptions, urls = set(), set(), set()
    for m in PILOT:
        html = pages[m['slug']]
        url = page_url(path(m))
        assert url.isascii() and '<html lang="fi"' in html and 'noindex' not in html
        # Only the old-data script and what it needs: no language.js, no inline executable script but the repair of a file that does not load, nothing that translates the page.
        assert re.findall(r'<script[^>]*src="\.\./assets/([a-z0-9]+)\.[0-9a-f]{10}\.js" defer></script>', html) == ['i18n', 'lib', 'laake'] and html.count('<script') == 5
        assert re.findall(r'<script>(.*?)</script>', html, re.S) == [repair_script()] and f"; {script_policy()}; " in html
        assert html.count('<script type="application/ld+json">') == 1
        title = one(r'<title>(.*?)</title>', html)
        description = one(r'<meta name="description" content="([^"]*)">', html)
        assert m['name'] in title and m['name'] in description
        assert one(r'<link rel="canonical" href="([^"]*)">', html) == url
        assert one(r'property="og:url" content="([^"]*)"', html) == url
        assert one(r'property="og:title" content="([^"]*)"', html) == title
        assert html.count('<h1') == 1
        titles.add(title), descriptions.add(description), urls.add(url)
    assert len(titles) == len(descriptions) == len(urls) == len(PILOT)


def test_the_details_are_in_the_html(tmp_path):
    _, pages = build(tmp_path, fixture())
    for m in PILOT:
        text = visible(pages[m['slug']])
        for part in (m['name'], m['substance'], '2,5 mg', 'tabletti', '30 tablettia', 'Firma Oy', '2.11.2026', '20.1.2027', '3.12.2026',
                     'Yrityksen arvioima päättymispäivä', 'päivätyllä saatavuushäiriölistalla on ilmoitus', pilot_pages.STOCK,
                     'Tämä ei ole lääketieteellinen neuvo.', 'CC BY 4.0', SHARED['ptInfoSource'], SHARED['footerTransform']):
            assert part in text, (m['slug'], part)
        for v in m['vnrs']:
            assert v in text
            assert f'href="../medicine.html?vnr={v}"' in pages[m['slug']]
        assert 'href="https://fimea.fi/tietoa_fimeasta/avoin-data"' in pages[m['slug']] and 'href="../shortages.html"' in pages[m['slug']]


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
    assert states[m['slug']] == 'absent' and list(states.values()).count('listed') == len(PILOT) - 1
    assert 'Fimean 3.12.2026 päivätyllä saatavuushäiriölistalla ei ole ilmoitusta lääkkeestä Yasmin.' in text
    assert pilot_pages.STOCK in text and 'Listalta poistuminen ei osoita' in text
    for old in ('4.3.2026', '28.11.2026', '1.12.2026', 'Vanha Oy', 'päättymispäivä', 'Ilmoitettu häiriö', 'alkamispäivä'):
        assert old not in text, old
    for v in m['vnrs']:
        assert f'href="../medicine.html?vnr={v}"' in html
    assert one(r'<link rel="canonical" href="([^"]*)">', html) == page_url(path(m)) and 'noindex' not in html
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


def test_a_package_that_does_not_stay_until_its_estimated_end_has_the_date_of_leaving_the_market(tmp_path):
    m = PILOT[0]
    for change, shown, hidden in [({'EndingDate': '2027-01-20'}, 'Poistuu kaupasta: 1.1.2027', '20.1.2027'), ({'EndingDate': '2026-11-20', 'market_left': True}, 'Poistui kaupasta: 1.1.2027', '20.11.2026'),
                                  ({'EndingDate': '2026-12-20'}, 'Yrityksen arvioima päättymispäivä: 20.12.2026', '1.1.2027')]:
        events = [notice(m, m['vnrs'][0], **{'market_exit': '2027-01-01', 'market_left': False, **change})] + [e for e in fixture() if e['name'] != m['name']]
        text = visible(build(tmp_path, events)[1][m['slug']])
        assert shown in ' '.join(text.split()) and hidden not in text and 'Arviopäivä on ohi' not in text, change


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
    assert 'ei voi nyt näyttää' in text and pilot_pages.STOCK in text
    assert 'ei ole ilmoitusta' not in text and 'on ilmoitus' not in text and not re.search(r'\d+\.\d+\.\d{4}', text)
    # A withheld page is not indexed: noindex, no canonical, no og:url, and no entry in the sitemap (scripts/sitemap.py).
    head = html.split('</head>')[0]
    assert head.count('<meta name="robots" content="noindex">') == 1 and 'rel="canonical"' not in head and 'og:url' not in head
    assert '::warning::Medicine page estradot withheld' in capsys.readouterr().out


@pytest.mark.parametrize('events,meta', [([], META), (None, META), ([{}], META), ('fixture', {}), ('fixture', {'snapshot_date': 'x'})])
def test_broken_input_never_raises_and_every_file_exists(tmp_path, events, meta):
    states, pages = build(tmp_path, fixture() if events == 'fixture' else events, meta)
    assert set(states.values()) == {'withheld'} and len(pages) == len(PILOT)


def test_same_input_same_output(tmp_path):
    (tmp_path / 'a').mkdir(), (tmp_path / 'b').mkdir()
    _, first = build(tmp_path / 'a', fixture())
    _, second = build(tmp_path / 'b', fixture()[::-1])
    assert first == second


def test_the_sitemap_has_the_index_page_and_every_page_that_has_a_file(tmp_path):
    build(tmp_path, fixture())
    urls = [e.text for e in ET.parse(tmp_path / 'sitemap.xml').getroot().iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
    pilot = [u for u in urls if '/laake/' in u]
    assert pilot == [page_url(path(m)) for m in PILOT] and len(urls) == len(set(urls)) and page_url(INDEX_FILE) in urls
    for url in pilot + [page_url(INDEX_FILE)]:
        assert (tmp_path / (url[len(SITE_URL):] + '.html')).is_file()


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
    built = set(linking) | {path(m) for m in PILOT} | {INDEX_FILE}
    # Files that build.py writes and render_pages does not.
    data = {'feed.xml', 'feed-fi.xml', 'shortages.csv', 'data.json', 'critical.html', 'data.html'}
    for name, html in [(path(m), pages[m['slug']]) for m in PILOT] + [(INDEX_FILE, (tmp_path / INDEX_FILE).read_text(encoding='utf-8')), ('shortages.html', linking['shortages.html'])]:
        found = Links(html)
        for ref in found.refs:
            url = urljoin(SITE_URL + name, ref)
            if not url.startswith(SITE_URL):
                continue
            target = urlsplit(url).path[len(urlsplit(SITE_URL).path):] or 'index.html'
            if url == page_url(name):  # the page's own canonical address, without `.html`
                target = name
            published = {assets.address(source) for source in assets.sources()}  # written by the build (assets.py)
            assert target in built or target in data or target in published or (ROOT / 'site' / target).is_file(), (name, ref)
            fragment = urlsplit(url).fragment
            if fragment:
                own = target == name
                assert fragment in (found if own else Links(linking[target])).ids, (name, ref)
    # The page of the shortage list keeps a few links and the index page; the index page has every entry.
    assert linking['shortages.html'].count('href="laake/') == min(len(PILOT), HOME_LINKS) and f'<a href="{INDEX_FILE}">' in linking['shortages.html']
    for m in PILOT[:HOME_LINKS]:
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
    states = publish_pilot(tmp_path, es, META, {})
    listed = {e['NordicArticleNumber'] for e in es if not e['removed_on']}
    for m in PILOT:
        if set(m['vnrs']) & listed:
            assert states[m['slug']] == 'withheld'


def meta_for(modified='Wed, 02 Dec 2026 23:20:00 GMT', register=DAY, checked=DAY, built='2026-12-03T05:00:00+00:00'):
    return {'snapshot_date': DAY, 'generated_at': built, 'last_checked': checked,
            'source_metadata': {'shortages_last_modified': modified, 'register_date': register}}


def banner(html):
    tag, text = re.search(r'<div class="stale" id="stale"([^>]*)>.*?<p id="stale-text">(.*?)</p>', html).groups()
    return not tag.endswith(' hidden'), unescape(text)


OLD_FILE = 'Fimean saatavuushäiriötiedosto on muuttunut viimeksi 30.11.2026, yli 2 päivää sitten. Lista voi olla vanhentunut.'
OLD_REGISTER = 'Fimean perusrekisterin päiväys on 30.11.2026, yli 2 päivää sitten. Rekisteritiedot voivat olla vanhentuneita.'


@pytest.mark.parametrize('meta,expected', [
    (meta_for(), ''),
    # Exactly STALE_DAYS old is not old; one day more is (the Helsinki day of the file and of the build).
    (meta_for(modified='Tue, 01 Dec 2026 12:00:00 GMT', register='2026-12-01'), ''),
    (meta_for(modified='Mon, 30 Nov 2026 12:00:00 GMT'), OLD_FILE),
    (meta_for(register='2026-11-30'), OLD_REGISTER),
    (meta_for(checked='2026-11-29'), ''),
    (meta_for(modified=None, register='', checked='2026-11-29') | {'snapshot_date': '2026-11-29'}, 'Aineisto on tarkistettu yli 3 päivää sitten.'),
    (meta_for(modified=None, register='', checked=None), ''),
])
def test_old_source_data_is_warned_about_in_the_html_itself(tmp_path, meta, expected):
    _, pages = build(tmp_path, fixture(), meta)
    for html in pages.values():
        assert banner(html) == (bool(expected), expected)


def test_a_withheld_page_warns_too(tmp_path):
    _, pages = build(tmp_path, [], meta_for(register='2026-11-30'))
    assert banner(pages[PILOT[0]['slug']]) == (True, OLD_REGISTER)


def test_banner_words_equal_the_site_words():
    source = (ROOT / 'site/i18n.js').read_text(encoding='utf-8')
    for key, name in (('shortages', 'staleFile'), ('register', 'staleRegisterName')):
        assert f"{name}: d=>`{pilot_pages.STALE_TEXT[key].replace('{d}', '${d}')}`" in source
    assert f'stale: "{pilot_pages.STALE_TEXT["checked"]}"' in source


# Runs the page's own scripts, in the page's order, on a chosen day, with an English browser. Only #stale and #stale-text exist,
# so anything the scripts tried to translate or write elsewhere would have nowhere to go; <html lang> must stay as built.
RUN = r"""
const fs = require('fs'), vm = require('vm');
const [page, now, site] = process.argv.slice(1);
const html = fs.readFileSync(page, 'utf8');
const unescape = s => s.replace(/&quot;/g, '"').replace(/&#x27;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
const open = html.match(/<div class="stale" id="stale"[^>]*>/)[0], source = open.match(/data-source="([^"]*)"/);
const stale = {hidden: / hidden>$/.test(open), dataset: source ? {source: unescape(source[1])} : {}};
const text = {textContent: unescape(html.match(/<p id="stale-text">(.*?)<\/p>/)[1])};
const touched = [], root = {lang: 'fi', dataset: {}};
const Real = Date;
class Fixed extends Real { constructor(...a) { super(...(a.length ? a : [now])); } static now() { return new Real(now).valueOf(); } }
const document = {documentElement: root, getElementById: id => ({stale, 'stale-text': text})[id] || null, querySelector: () => null, querySelectorAll: q => { touched.push(q); return []; }};
const context = vm.createContext({document, Date: Fixed, Intl, URLSearchParams, navigator: {languages: ['en-GB']}, localStorage: {getItem: () => 'en', setItem: () => { throw Error('written'); }}});
for (const [, name] of html.matchAll(/<script src="\.\.\/([^"?]+)/g)) vm.runInContext(fs.readFileSync(site + '/' + name, 'utf8'), context);
console.log(JSON.stringify({shown: !stale.hidden, text: stale.hidden ? '' : text.textContent, lang: root.lang, ready: root.dataset.appReady, touched}));
"""


@pytest.mark.skipif(not shutil.which('node'), reason='node is not installed')
@pytest.mark.parametrize('meta,now,expected', [
    (meta_for(), '2026-12-03T10:00:00Z', ''),
    (meta_for(), '2026-12-05T10:00:00Z', ''),
    (meta_for(), '2026-12-06T10:00:00Z', f'{OLD_FILE} {OLD_REGISTER}'.replace('30.11.2026', '3.12.2026')),
    (meta_for(), '2026-12-07T10:00:00Z', None),
    (meta_for(modified='Mon, 30 Nov 2026 12:00:00 GMT'), '2026-12-03T10:00:00Z', OLD_FILE),
    (meta_for(modified=None, register='', checked=None), '2026-12-07T10:00:00Z', 'Koostamisesta on yli 3 päivää.'),
])
def test_a_page_grown_old_warns_in_finnish_only(tmp_path, meta, now, expected):
    build(tmp_path, fixture(), meta)
    assets.publish(tmp_path / 'live')
    done = subprocess.run(['node', '-e', RUN, str(tmp_path / path(PILOT[0])), now, str(tmp_path / 'live')], capture_output=True, text=True, encoding='utf-8', check=True)
    result = json.loads(done.stdout)
    if expected is None:  # the check date is old as well: all three warnings
        expected = ' '.join([pilot_pages.STALE_TEXT['shortages'].format(d='3.12.2026'), pilot_pages.STALE_TEXT['register'].format(d='3.12.2026'), pilot_pages.STALE_TEXT['checked']])
    assert result == {'shown': bool(expected), 'text': expected, 'lang': 'fi', 'ready': 'true', 'touched': []}
