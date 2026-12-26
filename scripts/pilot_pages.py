"""Static Finnish pages for the medicines of the list (scripts/pilot_list.py): site/laake/<slug>.html, the A to Ö index page site/laakkeet.html and site/sitemap.xml.

The whole content is in the HTML, so the pages read the same with JavaScript off, and they are Finnish only: there is no language
switch that could leave a page half English. The output depends only on the notices, the source and build dates and the site files,
never on the clock. Notice dates are read as of the capture date.

Old data: the build writes the site's warning into the page when its sources are already old on the build day, and site/laake.js
applies the same rule again on the visitor's day, to the dates the page itself carries.

A search engine can quote a page long after it changed. So the title and the description never state a status, and every block that
states a status or a date is marked data-nosnippet (on a div or a section: Google reads it on div, span and section).

A page has one of three states: `listed` (the capture has notices), `absent` (it has none: no dates are shown) and `withheld`
(the data cannot be read safely: no statement about the list either way). The rules fail closed:
- `absent` only when every notice of the capture is identified in the register: any one that is not could be this medicine.
  A listed page then gives no package count and says that packages can be missing.
- A VNR (also an old VNR) that the register gives to records that differ in product, strength, form or pack is never shown.
Data problems give the withheld page and never fail the build. A page that cannot be written does fail it (check_pilot), so that the
site is not deployed with links and sitemap addresses that lead nowhere.

The Finnish text is a draft. Strings that the site already has are copied from site/i18n.js (SHARED; a test keeps them equal).
"""
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime
from html import escape

from packs import strength_label
from pages import PAGES, PREVIEW, PREVIEW_ALT, asset, font_preloads, repair_script, script_policy
from pilot_list import FOLDER, INDEX_FILE, PILOT, check_list, path
from site_url import SITE_URL, page_url
from sitemap import sitemap_xml
from source_age import HELSINKI, iso_day, stale_reasons
from triage import one_per_vnr, shown_exit

SHARED = {
    'brand': 'Saatavuustutka',
    'skip': 'Siirry sisältöön',
    'navLabel': 'Päävalikko',
    'navHome': 'Etusivu',
    'navShortages': 'Saatavuus­häiriöt',
    'navBriefing': 'Päivän katsaus',
    'navEuList': 'EU:n kriittiset lääkkeet',
    'navTrends': 'Tilastot',
    'navAbout': 'Tietoa',
    'footerTag': 'Suomessa ilmoitetut lääkkeiden saatavuushäiriöt Fimean avoimen datan pohjalta. Ei lääketieteellinen neuvo.',
    'footerAgency': 'Lääkealan turvallisuus- ja kehittämiskeskus Fimea',
    'footerTransform': 'Aineistoa on valikoitu, yhdistetty ja muokattu.',
    'footerFeedback': 'Tietoa ja palaute',
    'footerPages': 'Sivut',
    'medBack': 'Kaikki saatavuushäiriöt',
    'out': 'Ilmoitettu häiriö',
    'soon': 'Ilmoitettu alkavaksi',
    'fromLabel': 'Ilmoitettu alkamispäivä',
    'startsLabel': 'Arvioitu alkamispäivä',
    'backLabel': 'Yrityksen arvioima päättymispäivä',
    'leavesLabel': 'Poistuu kaupasta',
    'leftLabel': 'Poistui kaupasta',
    'startPassed': 'Ilmoitettu alkamispäivä on ohi. Aineisto ei vahvista, että häiriö on alkanut.',
    'startPassedShort': 'Ilmoitettu alkamispäivä on ohi',
    'estimatePassed': 'Arviopäivä on ohi',
    'company': 'Yritys',
    'substance': 'Vaikuttava aine',
    'substanceNote': 'Vaikuttavan aineen nimi on rekisterin englanninkielinen nimi.',
    'strength': 'Vahvuus',
    'form': 'Lääkemuoto',
    'pack': 'Pakkauskoko',
    'vnr': 'VNR',
    'mdPackagePage': 'Pakkaussivu',
    'pastOpen': 'Katso arkistosivu',
    'otherNotice': 'Toinen ilmoitus samasta pakkauksesta',
    'ptInfoStock': 'Tämä ei ole varastotarkistus. Listaus ei kerro, onko lääke omassa apteekissasi.',
    'ptInfoSource': 'Lähde: Fimea, Lääkealan turvallisuus- ja kehittämiskeskus, avoin data (CC BY 4.0). Päivämäärät ilmoittaa yritys.',
    'sourceLink': 'Lähde ja lisenssi',
    'whatTitle': 'Mitä tehdä',
    'whatTextRest': 'Farmaseutti kertoo, mitä on saatavilla ja voiko pakkauksen tai lääkkeen korvata toisella. Älä lopeta tai vaihda lääkettäsi äläkä ota käyttöön kotona olevaa toista valmistetta kysymättä ensin farmaseutilta tai lääkäriltä.',
    'noticeTitle': 'Tämä ei ole lääketieteellinen neuvo.',
}
T = SHARED
FIMEA_DATA = 'https://fimea.fi/tietoa_fimeasta/avoin-data'
LICENCE = 'https://creativecommons.org/licenses/by/4.0/'
# The banner texts of site/i18n.js (staleFile, staleRegisterName, stale); a test keeps them equal. {d} is the file's date. The register
# sentence is the one of the medicine pages: these pages show no interchangeable packages (site/laake.js sets the same key).
STALE_TEXT = {
    'shortages': 'Fimean saatavuushäiriötiedosto on muuttunut viimeksi {d}, yli 2 päivää sitten. Lista voi olla vanhentunut.',
    'register': 'Fimean perusrekisterin päiväys on {d}, yli 2 päivää sitten. Rekisteritiedot voivat olla vanhentuneita.',
    'checked': 'Aineisto on tarkistettu yli 3 päivää sitten.',
}
# freshnessInfo in site/lib.js: the last successful source check is old after more than this many days.
CHECK_STALE_DAYS = 3
LEFT = 'Listalta poistuminen ei osoita, että saatavuus on palautunut.'
# Under the lead of every medicine page, inside data-nosnippet: what the page cannot tell, said with its subject.
STOCK = 'Tämän sivun tiedoista ei voi päätellä, onko lääkettä saatavilla. Sivulla ei näytetä apteekkien varastotietoja.'
INDEX_LINK = 'Kaikki lääkesivut A–Ö'
INDEX_TITLE = f"Lääkkeiden saatavuus ja toimitushäiriöt: lääkesivut A–Ö | {T['brand']}"
INDEX_DESCRIPTION = ('Lääkesivut A–Ö: hae lääkkeen nimellä, mitä Fimean saatavuushäiriölistan aineisto kertoo lääkkeen saatavuudesta ja toimitushäiriöistä, '
                     'ja avaa lääkkeen sivu.')


class Withhold(ValueError):
    """The data does not allow a safe page for one medicine."""


def name_html(name):
    """A medicine name in the page's own HTML (heading, sentences, package headings and links), escaped: on a phone (under 641 px) a line may break after a slash, as nameHtml in site/lib.js
    ("Sitagliptin/Metformin STADA"), so a long name breaks at its parts, not inside a word. <wbr> adds no character."""
    return escape(name).replace('/', '/<span class="sb"><wbr></span>')


def fi_date(iso):
    d = date.fromisoformat(iso)
    return f'{d.day}.{d.month}.{d.year}'


def title(entry):
    return f"{entry['name']}: saatavuus ja toimitushäiriöt | {T['brand']}"


def description(entry):
    return (f"{entry['name']} ({entry['substance']}), saatavuus ja toimitushäiriöt: mitä Fimean saatavuushäiriölistan aineisto kertoo, "
            'minkä päivän aineistosta on kyse ja linkki Fimean lähteeseen.')


def stale_banner(meta):
    """The site's old-data banner (header() in pages.py), as it stands on the build day, with the dates that site/laake.js judges again.
    The same rule as renderChrome in site/lib.js. A date that is missing or unreadable is unknown, not old. Never raises."""
    data, warnings = None, []
    try:
        sources = meta.get('source_metadata') or {}
        data = {'source_metadata': {k: sources[k] for k in ('shortages_last_modified', 'register_date') if sources.get(k)},
                'snapshot_date': meta.get('snapshot_date'), 'last_checked': meta.get('last_checked')}
        checked = iso_day(data['last_checked'])
        if not checked:
            data['generated_at'] = meta.get('generated_at')  # the script's fallback: the page itself is more than 3 days old
        today = datetime.fromisoformat(meta['generated_at']).astimezone(HELSINKI).date()
        warnings = [STALE_TEXT[r['file']].format(d=fi_date(r['date'])) for r in stale_reasons(data['source_metadata'], today)]
        snapshot = iso_day(data['snapshot_date'])
        if checked and (today - checked).days > CHECK_STALE_DAYS and not (snapshot and snapshot > checked):
            warnings.append(STALE_TEXT['checked'])
    except Exception:
        pass  # no readable build day: the script still judges the dates there are
    own = f' data-source="{escape(json.dumps(data, sort_keys=True))}"' if data else ''
    return (f'<div class="stale" id="stale" data-nosnippet{own}{"" if warnings else " hidden"}><div class="wrap"><svg class="uicon" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">'
            f'<path d="M12 3.500 2.500 20h19z"/><path d="M12 10v4.500M12 17.500h.01"/></svg><p id="stale-text">{escape(" ".join(warnings))}</p></div></div>')


def check_meta(meta):
    try:
        return date.fromisoformat(meta['snapshot_date']).isoformat()
    except (KeyError, TypeError, ValueError) as error:
        raise Withhold('capture date') from error


def named(entry, e):
    return (e.get('name') or '').casefold() == entry['name'].casefold()


def register_identities(path, *, names=None):
    """{VNR: set of what the register says the package is} for every VNR and old VNR: (name, ATC, strength, form, pack, unit), or None
    for a record whose product the register does not resolve. Returns None when the register cannot be read.
    When supplied, names collects (trade name, ATC) pairs even for products without a VNR."""
    try:
        packs, products = [], {}
        for _, el in ET.iterparse(path, events=('end',)):
            if el.tag == 'Pakkaus':
                unit = el.find('Pakkauskokoyksikko')
                vnrs = {(x.text or '').strip() for x in [*el.findall('VNR-numero'), *el.findall('VanhaVNR')]} - {''}
                packs.append((vnrs, el.get('Laakevalmiste-ref'), (el.findtext('Pakkauskokoteksti', '').strip(), unit.get('value', '') if unit is not None else '')))
                el.clear()
            elif el.tag == 'Laakevalmiste':
                atc, form = el.find('ATC-koodi'), el.find('Laakemuoto')
                products[el.get('id')] = (el.findtext('Kauppanimi', '').strip(), atc.get('id', '') if atc is not None else '',
                                          el.findtext('Vahvuus', '').strip(), form.get('value', '') if form is not None else '')
                el.clear()
        if names is not None:
            names.update((name, atc) for name, atc, _, _ in products.values() if name)
        found = {}
        for vnrs, ref, pack in packs:
            product = products.get(ref)
            for vnr in vnrs:
                found.setdefault(vnr, set()).add(product + pack if product and product[0] and product[1] else None)
        return found
    except Exception as error:
        print(f'::warning::Medicine pages: the register cannot be read: {type(error).__name__}: {ascii(str(error))}')
        return None


def unidentified(e, records):
    """Whether a notice could be any medicine: its VNR is not resolved to a named product with an ATC code."""
    found = records.get(e['NordicArticleNumber'])
    return not found or None in found or not (e.get('name') or '').strip() or not (e.get('atc') or '').strip()


def medicine_notices(entry, events, records):
    """(notices on the latest capture, packages that only the archive has, whether the capture has unidentified notices) for one medicine."""
    if records is None:
        raise Withhold('no register to identify the notices with')
    current = [e for e in events if not e['removed_on']]
    if not current:
        raise Withhold('no current notices at all')
    mine, unknown = [], False
    for e in current:
        found = records.get(e['NordicArticleNumber']) or set()
        ours = named(entry, e) or e['NordicArticleNumber'] in entry['vnrs'] or any(x and x[0].casefold() == entry['name'].casefold() for x in found)
        if ours and len(found) > 1:
            raise Withhold(f"the register records of VNR {e['NordicArticleNumber']} differ")
        unknown = unknown or unidentified(e, records)
        same = named(entry, e) and e.get('atc') == entry['atc']
        if same:
            mine.append(e)
        elif named(entry, e) or e['NordicArticleNumber'] in entry['vnrs']:
            raise Withhold(f"listed package {e['NordicArticleNumber']} does not match the name and ATC code")
    past = {}
    for e in events:
        # An old package is linked only when its VNR still means one thing.
        if e['removed_on'] and named(entry, e) and e.get('atc') == entry['atc'] and len(records.get(e['NordicArticleNumber'], ())) == 1:
            past[e['NordicArticleNumber']] = e
    for e in mine:
        past.pop(e['NordicArticleNumber'], None)
    if unknown and not mine:
        raise Withhold('a listed notice is not identified, so the medicine cannot be called not listed')
    return mine, [past[v] for v in sorted(past)], unknown


def spec(e):
    """The register's description of a package, as text. Every part must be there."""
    values = {'strength': strength_label(e.get('strength', ''), 'fi'), 'form': e.get('form', ''), 'pack': (e.get('pack_label') or {}).get('fi', ''),
              'substances': e.get('substances', ''), 'vnr': e.get('NordicArticleNumber', '')}
    missing = [k for k, v in values.items() if not str(v).strip()]
    if missing or not (len(values['vnr']) == 6 and values['vnr'].isascii() and values['vnr'].isdigit()):
        raise Withhold(f"package data missing or wrong: {missing or values['vnr']}")
    return values


def pack_name(s):
    """The strength and the pack of a package for a heading or a link. A pack text equal to the strength (a vial of 10 mg whose pack size is
    "10 mg") is not repeated: it does not give the number of units, and the Pakkauskoko row still shows it as the register has it."""
    same = lambda text: ' '.join(text.replace('\u00a0', ' ').lower().split())
    return s['strength'] if same(s['pack']) == same(s['strength']) else f"{s['strength']}, {s['pack']}"


def unquoted(html):
    """A block that search results must not quote. Each block of .med-single gets its own, so the grid's gaps stay as they are."""
    return f'<div data-nosnippet>{html}</div>'


def row(term, value):
    return f'<div><dt>{escape(term)}:</dt><dd>{escape(value)}</dd></div>'


def notice_html(e, day):
    try:
        start, end = date.fromisoformat(e['UnavailableFrom']).isoformat(), date.fromisoformat(e['EndingDate']).isoformat()
    except (KeyError, TypeError, ValueError) as error:
        raise Withhold('notice date') from error
    company = (e.get('Company') or '').strip()
    if e.get('Valid') not in ('K', 'E') or not company:
        raise Withhold('notice status or company')
    # The same rule as statusOf in site/lib.js, read on the capture date.
    soon = e['Valid'] == 'E' or start > day
    notes = []
    # The short label for each notice; the sentence about what it means is written once, at the top of the page (listed_body).
    if soon and start < day:
        notes.append(T['startPassedShort'])
    gone = shown_exit(e)
    if end < day and not gone:
        notes.append(T['estimatePassed'])
    last = row(T['leftLabel'] if gone[1] else T['leavesLabel'], fi_date(gone[0])) if gone else row(T['backLabel'], fi_date(end))
    return (f'<p class="grp-mark {"grp-off" if soon else "grp-on"}">{T["soon"] if soon else T["out"]}</p>'
            '<dl class="pt-dates">' + row(T['company'], company) + row(T['startsLabel'] if soon else T['fromLabel'], fi_date(start))
            + last + '</dl>' + ''.join(f'<p class="note">{escape(n)}</p>' for n in notes))


def package_html(vnr, notices, day):
    # An ongoing notice stands for the package before an upcoming one (triage.one_per_vnr, as on the other pages).
    first = one_per_vnr(notices)[0]
    others = sorted((e for e in notices if e is not first), key=lambda e: (e.get('Valid') != 'K', e.get('UnavailableFrom', ''), e.get('Company', '')))
    s = spec(first)
    body = (f'<h2>{name_html(first["name"])} {escape(pack_name(s))}</h2>'
            '<dl class="pt-dates">' + row(T['strength'], s['strength']) + row(T['form'], s['form']) + row(T['pack'], s['pack'])
            + row(T['substance'], s['substances']) + row(T['vnr'], s['vnr']) + '</dl>' + notice_html(first, day))
    body += ''.join(f'<h3>{T["otherNotice"]}</h3>{notice_html(e, day)}' for e in others)
    # One span in the link: it is inline-flex, and each break span of the name would be a flex item of its own.
    link_html = f'{escape(T["mdPackagePage"])}: {name_html(first["name"])} {escape(pack_name(s))} (VNR {escape(vnr)})'
    return f'<section class="panel" data-nosnippet>{body}<p class="group-link"><a href="../medicine.html?vnr={s["vnr"]}"><span>{link_html}</span></a></p></section>'


def number(text):
    """The first number of a strength, for the order of the packages."""
    head = (text or '').replace(',', '.').split(' ')[0]
    try:
        return float(head)
    except ValueError:
        return float('inf')


def listed_body(entry, mine, day, unknown=False):
    by_vnr = {}
    for e in mine:
        by_vnr.setdefault(e['NordicArticleNumber'], []).append(e)
    def order(vnr):
        first = one_per_vnr(by_vnr[vnr])[0]
        return (first.get('Valid') != 'K', number(first.get('strength')), (first.get('pack_label') or {}).get('fi', ''), vnr)
    n = len(by_vnr)
    # With an unidentified notice on the list this page claims less: no count, and nothing about all of the medicine's notices being upcoming.
    upcoming = not unknown and all(e.get('Valid') == 'E' or e.get('UnavailableFrom', '') > day for e in mine)
    lead = (f'Fimean {escape(fi_date(day))} päivätyllä saatavuushäiriölistalla on ilmoitus lääkkeen {name_html(entry["name"])} '
            f'{"tulevasta " if upcoming else ""}saatavuushäiriöstä' + ('.' if unknown else f': {n} {"pakkaus" if n == 1 else "pakkausta"}.'))
    shown = ('Joitakin listan pakkauksia ei voitu tunnistaa, joten tältä sivulta voi puuttua pakkauksia.' if unknown
             else 'Sivulla näkyvät vain ne pakkaukset, joista listalla on ilmoitus.')
    # The same case as the label in notice_html: only a notice that is marked as not started can have a start date behind it.
    passed = any(e.get('Valid') == 'E' and e.get('UnavailableFrom', '') < day for e in mine)
    return (unquoted(f'<p class="grp-summary">{lead}</p>') + unquoted(f'<p class="grp-stock">{STOCK}</p>')
            + unquoted(f'<p class="note">{shown} Päättymispäivä on yrityksen arvio.</p>')
            + unquoted(f'<p class="note">{T["substanceNote"]}</p>')
            + (unquoted(f'<p class="note">{T["startPassed"]}</p>') if passed else '')
            + ''.join(package_html(v, by_vnr[v], day) for v in sorted(by_vnr, key=order)))


def archive_links(past):
    """Links to the package pages of packages seen earlier. No dates and no notice details: nothing old can read as current."""
    items = []
    for e in past:
        vnr = e['NordicArticleNumber']
        strength, pack = strength_label(e.get('strength', ''), 'fi'), (e.get('pack_label') or {}).get('fi', '')
        parts = [x for x in (strength, '' if ' '.join(pack.lower().split()) == ' '.join(strength.lower().split()) else pack) if x]
        text = f"{escape(T['pastOpen'])}: {name_html(e['name'])} {escape(', '.join(parts))} (VNR {escape(vnr)})"
        # One span: the link is inline-flex, and each break span of the name would be a flex item of its own.
        items.append(f'<li><a href="../medicine.html?vnr={escape(vnr)}"><span>{text}</span></a></li>')
    return f'<section class="panel" data-nosnippet><h2>Aiemmin listalla olleet pakkaukset</h2><ul class="links">{"".join(items)}</ul></section>' if items else ''


def absent_body(entry, past, day):
    lead = f'Fimean {escape(fi_date(day))} päivätyllä saatavuushäiriölistalla ei ole ilmoitusta lääkkeestä {name_html(entry["name"])}.'
    # Many names on the list are a substance and a company ("Galantamin Orion"): the page says nothing about other trade names, and does not say that one exists.
    scope = f'Sivu koskee vain kauppanimeä {name_html(entry["name"])}. Muiden kauppanimien mahdolliset saatavuushäiriöilmoitukset eivät näy tällä sivulla.'
    return (unquoted(f'<p class="grp-summary">{lead}</p>') + unquoted(f'<p class="grp-stock">{STOCK}</p>')
            + unquoted(f'<p class="note">{scope}</p>') + unquoted(f'<p class="note">{LEFT}</p>') + archive_links(past))


def withheld_body(entry):
    return (unquoted('<p class="grp-summary">Tämän lääkkeen tietoja ei voi nyt näyttää. Hae saatavuushäiriölistalta, tarkista Fimean lähde tai kysy apteekista.</p>')
            + unquoted(f'<p class="grp-stock">{STOCK}</p>'))


def structured_data(name, description, url, *, entry=None, parts=None):
    """Only permanent page facts belong here. Search results can outlive the notices."""
    brand = T['brand']
    data = {
        '@context': 'https://schema.org',
        '@type': 'MedicalWebPage' if entry else 'CollectionPage',
        'name': name, 'description': description, 'inLanguage': 'fi', 'url': url,
        'isPartOf': {'@type': 'WebSite', 'name': brand, 'url': SITE_URL},
        'publisher': {'@type': 'Organization', 'name': brand, 'url': SITE_URL},
    }
    if entry:
        data['about'] = {'@type': 'Drug', 'name': entry['name'], 'activeIngredient': entry['substance']}
    else:
        data['hasPart'] = [{'@type': 'MedicalWebPage', 'name': m['name'], 'url': page_url(path(m))} for m in parts]
    # Script data is raw text in HTML. A JSON escape keeps even a closing script tag inside the string.
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    return payload.replace('<', r'\u003c').replace('\u2028', r'\u2028').replace('\u2029', r'\u2029')


def head(name, description, file, indexed, up='../', *, entry=None, parts=None):
    """A withheld page has no canonical, og:url or structured data."""
    t, d = escape(name), escape(description)
    url = page_url(file)
    markup = ''
    if indexed:
        payload = structured_data(name, description, url, entry=entry, parts=parts)
        markup = f'<script type="application/ld+json">{payload}</script>\n'
    tags = (f'<link rel="canonical" href="{url}">\n' if indexed else '<meta name="robots" content="noindex">\n')
    og_url = f'<meta property="og:url" content="{url}">' if indexed else ''
    return ('<!doctype html>\n<html lang="fi" data-page="laake">\n<head>\n<meta charset="utf-8">\n'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; img-src \'self\' data:; style-src \'self\'; ' + script_policy() + '; base-uri \'none\'; form-action \'none\'">\n'
            '<meta name="referrer" content="no-referrer">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<meta name="description" content="{d}">\n<meta name="theme-color" content="#f1eadc">\n{tags}'
            f'<meta property="og:title" content="{t}"><meta property="og:description" content="{d}"><meta property="og:type" content="website">{og_url}'
            f'<meta property="og:image" content="{PREVIEW}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="{PREVIEW_ALT}">'
            '<meta property="og:locale" content="fi_FI"><meta name="twitter:card" content="summary_large_image">\n'
            f'<link rel="alternate" type="application/atom+xml" title="Saatavuustutka: muutokset (suomi)" href="{up}feed-fi.xml">\n'
            f'<link rel="icon" href="{up}favicon.svg" type="image/svg+xml"><link rel="icon" href="{up}favicon-32.png" sizes="32x32"><link rel="apple-touch-icon" href="{up}apple-touch-icon.png">\n'
            f'{font_preloads(up)}\n'
            f'<title>{t}</title><script>{repair_script()}</script><link rel="stylesheet" href="{asset(up, "style.css")}">'
            + markup + ''.join(f'<script src="{asset(up, name)}" defer></script>' for name in ('i18n.js', 'lib.js', 'laake.js'))
            + '</head>\n<body>\n')


def top(banner, up='../'):
    nav = ''.join(f'<a href="{up}{m["file"]}">{T[m["nav"]]}</a>' for m in PAGES.values() if m['nav'])
    return (f'<a class="skip-link" href="#main">{T["skip"]}</a>\n'
            f'<header class="site-header"><div class="wrap header-bar"><a class="brand" href="{up}index.html"><span>{T["brand"]}</span></a>'
            f'<nav class="nav" aria-label="{T["navLabel"]}">{nav}</nav></div></header>\n{banner}\n')


def foot(up='../'):
    foot_links = ''.join(f'<li><a href="{up}{m["file"]}">{T[m["nav"]]}</a></li>' for m in PAGES.values() if m['nav'])
    foot_links += f'<li><a href="{up}{INDEX_FILE}">{INDEX_LINK}</a></li>'
    return (f'<footer class="site-footer"><div class="wrap foot"><div class="foot-about"><p class="foot-brand"><span>{T["brand"]}</span></p><p>{T["footerTag"]}</p>'
            f'<p>{T["footerAgency"]}, <a href="{LICENCE}">CC BY 4.0</a>. {T["footerTransform"]}</p>'
            f'<p class="foot-feedback"><a href="{up}about.html#feedback">{T["footerFeedback"]}</a></p></div>'
            f'<div><h2 class="foot-title">{T["footerPages"]}</h2><ul>{foot_links}</ul></div></div></footer>\n</body></html>\n')


def document(entry, body, meta, day=None, indexed=True):
    captured = unquoted(f'<p class="data-date">Aineiston päivä (tilannekuva): {fi_date(day)}</p>') if day else ''
    return (head(title(entry), description(entry), path(entry), indexed, entry=entry) + top(stale_banner(meta))
            + '<main id="main" tabindex="-1">\n<div class="wrap med-single">\n'
            f'<p><a class="back" href="../shortages.html">← {T["medBack"]}</a></p>\n'
            f'<div><h1 class="grp-title med-name">{name_html(entry["name"])} ja Fimean saatavuus\u00adhäiriölista</h1>'
            f'<p>{T["substance"]}: {escape(entry["substance"])}</p>{captured}</div>\n'
            f'{body}\n'
            f'<section class="grp-foot"><h2>{T["whatTitle"]}</h2><p>Kysy apteekista. {T["whatTextRest"]}</p>'
            f'<p class="grp-stock">{T["noticeTitle"]} {T["ptInfoStock"]}</p>'
            f'<p class="source-note">{T["ptInfoSource"]} {T["footerTransform"]} <a href="{FIMEA_DATA}">Fimean avoin data: {T["sourceLink"].lower()}</a> · <a href="{LICENCE}">CC BY 4.0</a></p></section>\n'
            '</div>\n</main>\n' + foot())


def page(entry, events, meta, records):
    """(state, html) for one medicine. Raises Withhold when the data does not allow a safe page."""
    day = check_meta(meta)
    mine, past, unknown = medicine_notices(entry, events, records)
    if mine:
        return 'listed', document(entry, listed_body(entry, mine, day, unknown), meta, day)
    return 'absent', document(entry, absent_body(entry, past, day), meta, day)


def fi_key(name):
    """The order of the Finnish alphabet: å, ä and ö after z. Other letters by their base letter."""
    plain = ''.join(c for c in unicodedata.normalize('NFD', name.casefold()) if not unicodedata.combining(c) or c in '\u030a\u0308')
    return ''.join({'a\u030a': '{', 'a\u0308': '|', 'o\u0308': '}'}.get(c, c) for c in re.findall(r'[a-z]\u030a|[ao]\u0308|.', plain))


def initial(name):
    first = fi_key(name)[:1]
    return {'{': 'Å', '|': 'Ä', '}': 'Ö'}.get(first) or (first.upper() if first.isalpha() else '0–9')


def index_page():
    """site/laakkeet.html: every entry of the list, grouped by the first letter. It depends on the list only, never on the data or the
    day, and states no status: every entry is linked whatever its page says today."""
    groups = {}
    for entry in sorted(PILOT, key=lambda m: (fi_key(m['name']), m['slug'])):
        groups.setdefault(initial(entry['name']), []).append(entry)
    letters = ''.join(f'<a href="#{"digit" if g == "0–9" else g.lower()}">{g}</a> ' for g in groups).strip()
    lists = ''.join(f'<section id="{"digit" if g == "0–9" else g.lower()}" class="az-group"><h2>{g}</h2><ul class="links">'
                    + ''.join(f'<li><a href="{escape(path(m))}"><span>{name_html(m["name"])}</span></a></li>' for m in entries)
                    + '</ul></section>' for g, entries in groups.items())
    body = ('<main id="main" tabindex="-1">\n<div class="wrap med-single">\n'
            f'<p><a class="back" href="shortages.html">← {T["medBack"]}</a></p>\n'
            '<div><h1 class="grp-title">Lääkesivut A–Ö</h1>'
            '<p>Lääkkeen sivulla on Fimean saatavuushäiriölistan aineisto kyseisen lääkkeen nimellä. Sivu ei kerro, onko lääke apteekissa.</p>'
            f'<nav class="az-letters" aria-label="Alkukirjaimet">{letters}</nav></div>\n{lists}\n</div>\n</main>\n')
    parts = [m for entries in groups.values() for m in entries]
    return head(INDEX_TITLE, INDEX_DESCRIPTION, INDEX_FILE, True, up='', parts=parts) + top('', up='') + body + foot(up='')


def medicine_page(entry, events, meta, records):
    """(state, UTF-8 bytes) of the page of one entry, as publish_pilot writes it: the withheld page, with a GitHub Actions warning, when
    the data does not allow a safe page. A page depends on its own entry only, never on the other entries of the list."""
    try:
        state, html = page(entry, events, meta, records)
        return state, html.encode('utf-8')  # text that cannot be written as UTF-8 is a data problem, not a write failure
    except Exception as error:
        data = document(entry, withheld_body(entry), meta, indexed=False).encode('utf-8')
        print(f"::warning::Medicine page {entry['slug']} withheld: {type(error).__name__}: {ascii(str(error))}")
        return 'withheld', data


def publish_pilot(site, events, meta, records):
    """Write site/laake/<slug>.html for every entry of the list and site/laakkeet.html. `records` is register_identities of the build's
    register. Returns {slug: state}. A medicine whose data does not allow a page gets the withheld page (noindex) and a GitHub Actions
    warning. An error in writing a file is not caught: it fails the build. A list that breaks its rules (check_list) fails it too."""
    problems = check_list(PILOT)
    if problems:
        raise RuntimeError('The list of medicine pages is not valid: ' + '; '.join(problems))
    folder = site / FOLDER
    folder.mkdir(exist_ok=True)
    states = {}
    for entry in PILOT:
        state, data = medicine_page(entry, events, meta, records)
        # Whole file or none: a half-written page must not count as built.
        temporary = folder / f".{entry['slug']}.tmp"
        temporary.write_bytes(data)
        temporary.replace(site / path(entry))
        states[entry['slug']] = state
    temporary = site / '.laakkeet.tmp'
    temporary.write_bytes(index_page().encode('utf-8'))
    temporary.replace(site / INDEX_FILE)
    (site / 'sitemap.xml').write_text(sitemap_xml(PILOT, [slug for slug, state in states.items() if state == 'withheld']), encoding='utf-8', newline='\n')
    return states


def check_pilot(site):
    """The last step of the build: every address that the sitemap and the shortage list name must have its file. Raises, so that the
    Pages build fails and the site that is already published stays."""
    missing = [name for name in (INDEX_FILE, *(path(entry) for entry in PILOT)) if not (site / name).is_file()]
    if missing:
        raise RuntimeError(f'Medicine pages missing from the build: {", ".join(missing)}')
