"""Static Finnish pages for the five medicines of the SEO pilot (scripts/pilot_list.py): site/laake/<slug>.html.

The whole content is in the HTML, so the pages read the same with JavaScript off, and they are Finnish only: there is no language
switch that could leave a page half English. The output depends only on the notices, the source and build dates and the site files,
never on the clock. Notice dates are read as of the capture date.

Old data: the build writes the site's warning into the page when its sources are already old on the build day, and site/laake.js
applies the same rule again on the visitor's day, to the dates the page itself carries.

A page has one of three states: `listed` (the capture has notices), `absent` (it has none: no dates are shown) and `withheld`
(the data cannot be read safely: no statement about the list either way). Every pilot address gets a file in every case, and nothing
here stops the build.

The Finnish text is a draft. Strings that the site already has are copied from site/i18n.js (SHARED; a test keeps them equal).
"""
import json
from datetime import date, datetime
from html import escape

from packs import strength_label
from pages import MARK, PAGES, PREVIEW, PREVIEW_ALT, SITE_URL, asset, icon
from pilot_list import FOLDER, PILOT, path
from source_age import HELSINKI, iso_day, stale_reasons
from triage import one_per_vnr

SHARED = {
    'brand': 'Saatavuustutka',
    'skip': 'Siirry sisältöön',
    'navLabel': 'Päävalikko',
    'navHome': 'Etusivu',
    'navShortages': 'Saatavuus­häiriöt',
    'navEuList': 'EU-lista',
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
    'startPassed': 'Ilmoitettu alkamispäivä on ohi. Aineisto ei vahvista, että häiriö on alkanut.',
    'estimatePassed': 'Arviopäivä on ohi',
    'company': 'Yritys',
    'substance': 'Vaikuttava aine',
    'strength': 'Vahvuus',
    'form': 'Lääkemuoto',
    'pack': 'Pakkauskoko',
    'vnr': 'VNR',
    'mdPackagePage': 'Pakkaussivu',
    'pastOpen': 'Katso arkistosivu',
    'otherNotice': 'Toinen ilmoitus samasta pakkauksesta',
    'histLeftNote': 'Tämä ei kerro, onko apteekilla sitä.',
    'ptInfoStock': 'Tämä ei ole varastotarkistus. Listaus ei kerro, onko lääke omassa apteekissasi.',
    'ptInfoSource': 'Lähde: Fimea, Lääkealan turvallisuus- ja kehittämiskeskus, avoin data (CC BY 4.0). Päivämäärät ilmoittaa yritys.',
    'sourceLink': 'Lähde ja lisenssi',
    'whatTitle': 'Mitä tehdä',
    'whatTextRest': 'Farmaseutti kertoo, mitä on saatavilla ja voiko pakkauksen tai lääkkeen korvata toisella. Älä lopeta tai vaihda lääkettäsi äläkä ota käyttöön kotona olevaa toista valmistetta kysymättä ensin farmaseutilta tai lääkäriltä.',
    'noticeTitle': 'Tämä ei ole lääketieteellinen neuvo.',
}
T = SHARED
FIMEA_DATA = 'https://fimea.fi/avoin_data'
LICENCE = 'https://creativecommons.org/licenses/by/4.0/'
# The banner texts of site/i18n.js (staleFile, staleRegister, stale); a test keeps them equal. {d} is the file's date.
STALE_TEXT = {
    'shortages': 'Fimean saatavuushäiriötiedosto on muuttunut viimeksi {d}, yli 2 päivää sitten. Lista voi olla vanhentunut.',
    'register': 'Fimean perusrekisterin päiväys on {d}, yli 2 päivää sitten. Tiedot vaihtokelpoisista valmisteista voivat olla vanhentuneita.',
    'checked': 'Aineisto on tarkistettu yli 3 päivää sitten.',
}
# freshnessInfo in site/lib.js: the last successful source check is old after more than this many days.
CHECK_STALE_DAYS = 3
LEFT = 'Listalta poistuminen ei osoita, että saatavuus on palautunut.'


class Withhold(ValueError):
    """The data does not allow a safe page for one medicine."""


def fi_date(iso):
    d = date.fromisoformat(iso)
    return f'{d.day}.{d.month}.{d.year}'


def title(entry):
    return f"{entry['name']} ja Fimean saatavuushäiriölista | {T['brand']}"


def description(entry):
    return (f"{entry['name']} ({entry['substance']}): mitä Fimean saatavuushäiriölistan aineisto kertoo, minkä päivän aineistosta on kyse "
            'ja linkki Fimean lähteeseen.')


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
    return (f'<div class="stale" id="stale"{own}{"" if warnings else " hidden"}><div class="wrap"><svg class="uicon" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">'
            f'<path d="M12 3.500 2.500 20h19z"/><path d="M12 10v4.500M12 17.500h.01"/></svg><p id="stale-text">{escape(" ".join(warnings))}</p></div></div>')


def check_meta(meta):
    try:
        return date.fromisoformat(meta['snapshot_date']).isoformat()
    except (KeyError, TypeError, ValueError) as error:
        raise Withhold('capture date') from error


def named(entry, e):
    return (e.get('name') or '').casefold() == entry['name'].casefold()


def medicine_notices(entry, events):
    """(notices on the latest capture, packages that only the archive has) for one medicine."""
    current = [e for e in events if not e['removed_on']]
    if not current:
        raise Withhold('no current notices at all')
    mine = []
    for e in current:
        same = named(entry, e) and e.get('atc') == entry['atc']
        if same:
            mine.append(e)
        elif named(entry, e) or e['NordicArticleNumber'] in entry['vnrs']:
            raise Withhold(f"listed package {e['NordicArticleNumber']} does not match the name and ATC code")
    past = {}
    for e in events:
        if e['removed_on'] and named(entry, e) and e.get('atc') == entry['atc']:
            past[e['NordicArticleNumber']] = e
    for e in mine:
        past.pop(e['NordicArticleNumber'], None)
    return mine, [past[v] for v in sorted(past)]


def spec(e):
    """The register's description of a package, as text. Every part must be there."""
    values = {'strength': strength_label(e.get('strength', ''), 'fi'), 'form': e.get('form', ''), 'pack': (e.get('pack_label') or {}).get('fi', ''),
              'substances': e.get('substances', ''), 'vnr': e.get('NordicArticleNumber', '')}
    missing = [k for k, v in values.items() if not str(v).strip()]
    if missing or not (len(values['vnr']) == 6 and values['vnr'].isascii() and values['vnr'].isdigit()):
        raise Withhold(f"package data missing or wrong: {missing or values['vnr']}")
    return values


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
    if soon and start < day:
        notes.append(T['startPassed'])
    if end < day:
        notes.append(T['estimatePassed'])
    return (f'<p class="grp-mark {"grp-off" if soon else "grp-on"}">{T["soon"] if soon else T["out"]}</p>'
            '<dl class="pt-dates">' + row(T['company'], company) + row(T['startsLabel'] if soon else T['fromLabel'], fi_date(start))
            + row(T['backLabel'], fi_date(end)) + '</dl>' + ''.join(f'<p class="note">{escape(n)}</p>' for n in notes))


def package_html(vnr, notices, day):
    # An ongoing notice stands for the package before an upcoming one (triage.one_per_vnr, as on the other pages).
    first = one_per_vnr(notices)[0]
    others = sorted((e for e in notices if e is not first), key=lambda e: (e.get('Valid') != 'K', e.get('UnavailableFrom', ''), e.get('Company', '')))
    s = spec(first)
    body = (f'<h2>{escape(first["name"])} {escape(s["strength"])}, {escape(s["pack"])}</h2>'
            '<dl class="pt-dates">' + row(T['strength'], s['strength']) + row(T['form'], s['form']) + row(T['pack'], s['pack'])
            + row(T['substance'], s['substances']) + row(T['vnr'], s['vnr']) + '</dl>' + notice_html(first, day))
    body += ''.join(f'<h3>{T["otherNotice"]}</h3>{notice_html(e, day)}' for e in others)
    link_text = f'{T["mdPackagePage"]}: {first["name"]} {s["strength"]}, {s["pack"]} (VNR {vnr})'
    return f'<section class="panel">{body}<p class="group-link"><a href="../medicine.html?vnr={s["vnr"]}">{escape(link_text)}</a></p></section>'


def number(text):
    """The first number of a strength, for the order of the packages."""
    head = (text or '').replace(',', '.').split(' ')[0]
    try:
        return float(head)
    except ValueError:
        return float('inf')


def listed_body(entry, mine, day):
    by_vnr = {}
    for e in mine:
        by_vnr.setdefault(e['NordicArticleNumber'], []).append(e)
    def order(vnr):
        first = one_per_vnr(by_vnr[vnr])[0]
        return (first.get('Valid') != 'K', number(first.get('strength')), (first.get('pack_label') or {}).get('fi', ''), vnr)
    n = len(by_vnr)
    upcoming = all(e.get('Valid') == 'E' or e.get('UnavailableFrom', '') > day for e in mine)
    lead = (f'Fimean {fi_date(day)} päivätyllä saatavuushäiriölistalla on ilmoitus lääkkeen {entry["name"]} '
            f'{"tulevasta " if upcoming else ""}saatavuushäiriöstä: {n} {"pakkaus" if n == 1 else "pakkausta"}.')
    return (f'<p class="grp-summary">{escape(lead)}</p><p class="grp-stock">{T["histLeftNote"]}</p>'
            '<p class="note">Sivulla näkyvät vain ne pakkaukset, joista listalla on ilmoitus. Päättymispäivä on yrityksen arvio.</p>'
            + ''.join(package_html(v, by_vnr[v], day) for v in sorted(by_vnr, key=order)))


def archive_links(past):
    """Links to the package pages of packages seen earlier. No dates and no notice details: nothing old can read as current."""
    items = []
    for e in past:
        vnr = e['NordicArticleNumber']
        parts = [x for x in (strength_label(e.get('strength', ''), 'fi'), (e.get('pack_label') or {}).get('fi', '')) if x]
        text = f"{T['pastOpen']}: {e['name']} {', '.join(parts)} (VNR {vnr})"
        items.append(f'<li><a href="../medicine.html?vnr={escape(vnr)}">{escape(text)}</a></li>')
    return f'<section class="panel"><h2>Aiemmin listalla olleet pakkaukset</h2><ul class="links">{"".join(items)}</ul></section>' if items else ''


def absent_body(entry, past, day):
    lead = f'Fimean {fi_date(day)} päivätyllä saatavuushäiriölistalla ei ole ilmoitusta lääkkeestä {entry["name"]}.'
    return (f'<p class="grp-summary">{escape(lead)}</p><p class="grp-stock">{T["histLeftNote"]}</p><p class="note">{LEFT}</p>'
            + archive_links(past))


def withheld_body(entry):
    return ('<p class="grp-summary">Tämän lääkkeen tietoja ei voi nyt näyttää. Hae saatavuushäiriölistalta, tarkista Fimean lähde tai kysy apteekista.</p>'
            f'<p class="grp-stock">{T["histLeftNote"]}</p>')


def document(entry, body, meta, day=None):
    url = SITE_URL + path(entry)
    t, d = escape(title(entry)), escape(description(entry))
    nav = ''.join(f'<a href="../{m["file"]}">{icon(m["icon"])}<span>{T[m["nav"]]}</span></a>' for m in PAGES.values() if m['nav'])
    foot_links = ''.join(f'<li><a href="../{m["file"]}">{T[m["nav"]]}</a></li>' for m in PAGES.values() if m['nav'])
    captured = f'<p class="data-date">Aineiston päivä (tilannekuva): {fi_date(day)}</p>' if day else ''
    return ('<!doctype html>\n<html lang="fi" data-page="laake">\n<head>\n<meta charset="utf-8">\n'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; img-src \'self\' data:; style-src \'self\'; script-src \'self\'; base-uri \'none\'; form-action \'none\'">\n'
            '<meta name="referrer" content="no-referrer">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<meta name="description" content="{d}">\n<meta name="theme-color" content="#fbfdfc">\n<link rel="canonical" href="{url}">\n'
            f'<meta property="og:title" content="{t}"><meta property="og:description" content="{d}"><meta property="og:type" content="website"><meta property="og:url" content="{url}">'
            f'<meta property="og:image" content="{PREVIEW}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="{PREVIEW_ALT}">'
            '<meta property="og:locale" content="fi_FI"><meta name="twitter:card" content="summary_large_image">\n'
            '<link rel="alternate" type="application/atom+xml" title="Saatavuustutka: muutokset (suomi)" href="../feed-fi.xml">\n'
            '<link rel="icon" href="../favicon.svg" type="image/svg+xml"><link rel="icon" href="../favicon-32.png" sizes="32x32"><link rel="apple-touch-icon" href="../apple-touch-icon.png">\n'
            '<link rel="preload" href="../fonts/atkinson-latin.woff2" as="font" type="font/woff2" crossorigin><link rel="preload" href="../fonts/public-sans-digits.woff2" as="font" type="font/woff2" crossorigin>\n'
            f'<title>{t}</title><link rel="stylesheet" href="{asset("../", "style.css")}">'
            + ''.join(f'<script src="{asset("../", name)}" defer></script>' for name in ('i18n.js', 'lib.js', 'laake.js'))
            + '</head>\n<body>\n'
            f'<a class="skip-link" href="#main">{T["skip"]}</a>\n'
            f'<header class="site-header"><div class="wrap header-bar"><a class="brand" href="../index.html">{MARK}<span>{T["brand"]}</span></a>'
            f'<nav class="nav" aria-label="{T["navLabel"]}">{nav}</nav></div></header>\n{stale_banner(meta)}\n'
            '<main id="main" tabindex="-1">\n<div class="wrap med-single">\n'
            f'<p><a class="back" href="../shortages.html">← {T["medBack"]}</a></p>\n'
            f'<div><h1 class="grp-title">{escape(entry["name"])} ja Fimean saatavuushäiriölista</h1>'
            f'<p>{T["substance"]}: {escape(entry["substance"])}</p>{captured}</div>\n'
            f'{body}\n'
            f'<section class="grp-foot"><h2>{T["whatTitle"]}</h2><p>Kysy apteekista. {T["whatTextRest"]}</p>'
            f'<p class="grp-stock">{T["noticeTitle"]} {T["ptInfoStock"]}</p>'
            f'<p class="source-note">{T["ptInfoSource"]} {T["footerTransform"]} <a href="{FIMEA_DATA}">Fimean avoin data: {T["sourceLink"].lower()}</a> · <a href="{LICENCE}">CC BY 4.0</a></p></section>\n'
            '</div>\n</main>\n'
            f'<footer class="site-footer"><div class="wrap foot"><div class="foot-about"><p class="foot-brand">{MARK}<span>{T["brand"]}</span></p><p>{T["footerTag"]}</p>'
            f'<p>{T["footerAgency"]}, <a href="{LICENCE}">CC BY 4.0</a>. {T["footerTransform"]}</p>'
            f'<p class="foot-feedback"><a href="../about.html#feedback">{T["footerFeedback"]}</a></p></div>'
            f'<div><h2 class="foot-title">{T["footerPages"]}</h2><ul>{foot_links}</ul></div></div></footer>\n</body></html>\n')


def page(entry, events, meta):
    """(state, html) for one medicine. Raises Withhold when the data does not allow a safe page."""
    day = check_meta(meta)
    mine, past = medicine_notices(entry, events)
    if mine:
        return 'listed', document(entry, listed_body(entry, mine, day), meta, day)
    return 'absent', document(entry, absent_body(entry, past, day), meta, day)


def publish_pilot(site, events, meta):
    """Write site/laake/<slug>.html for every entry of the pilot. Returns {slug: state}. A medicine whose page cannot be built gets the
    withheld page and a GitHub Actions warning; the others are not affected."""
    folder = site / FOLDER
    folder.mkdir(exist_ok=True)
    states = {}
    for entry in PILOT:
        try:
            state, html = page(entry, events, meta)
        except Exception as error:
            state, html = 'withheld', document(entry, withheld_body(entry), meta)
            print(f"::warning::Medicine page {entry['slug']} withheld: {type(error).__name__}: {ascii(str(error))}")
        (site / path(entry)).write_text(html, encoding='utf-8', newline='\n')
        states[entry['slug']] = state
    return states
