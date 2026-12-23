"""Static pages for the site: one shared header and footer, five page bodies and the 404 page.

The English text here is the no-script text. site/i18n.js holds the same text for English and Finnish,
and tests/test_pages.py checks that the two agree, so a string is only ever changed in one idea.
"""
import os
from html import escape

import assets
from pilot_list import INDEX_FILE, PILOT, path as pilot_path
from site_url import SITE_URL, page_url


PREVIEW = SITE_URL + 'preview.png'
PREVIEW_ALT = 'Shortage Radar / Saatavuustutka: medicine shortages in Finland'
ARCHIVE_NOTE = 'Daily archive since 21 Nov 2026, with earlier captures from the Internet Archive.'

PAGES = {
    'index': {'file': 'index.html', 'nav': 'navHome', 'title': 'Shortage Radar: medicine shortages in Finland',
              'description': 'Is your medicine on Fimea’s shortage list? See the reported start and the company’s estimated end.', 'form_action': "'self'"},
    'professionals': {'file': 'professionals.html', 'nav': None, 'title': 'For professionals: shortage numbers in Finland | Shortage Radar',
                      'description': 'The numbers behind Fimea’s shortage list: counts, status strip, impact levels, forms and the newest packages.', 'form_action': "'self'"},
    'shortages': {'file': 'shortages.html', 'nav': 'navShortages', 'title': 'Medicine shortages in Finland | Shortage Radar',
                  'description': 'Search and filter every medicine package that Fimea lists as short in Finland, with start dates and the company’s estimated end dates.', 'form_action': "'none'"},
    # research.js: the briefing uses its checks and its lists.
    'briefing': {'file': 'briefing.html', 'nav': 'navBriefing', 'script': ('research.js', 'briefing.js'), 'title': 'Daily briefing: what changed on the shortage list | Shortage Radar',
                 'description': 'New on Fimea’s shortage list, left the list, and estimated ends that moved, one day at a time.', 'form_action': "'none'"},
    'trends': {'file': 'trends.html', 'nav': 'navTrends', 'title': 'Shortage trends in Finland | Shortage Radar',
               'description': 'How many medicine shortages Finland has had over time, what changed this week, and which medicine groups are most affected.', 'form_action': "'none'"},
    'critical': {'file': 'critical.html', 'nav': 'navEuList', 'own': True, 'title': 'EU critical medicines list: shortages in Finland | Shortage Radar',
                 'description': 'Medicines on the EU Union list of critical medicines that Fimea lists as short in Finland.', 'form_action': "'none'"},
    'about': {'file': 'about.html', 'nav': 'navAbout', 'title': 'About the data | Shortage Radar',
              'description': 'What a medicine shortage is, what to do about one, and how this site gets and uses Fimea’s open data.', 'form_action': "'none'"},
    'medicine': {'file': 'medicine.html', 'nav': None, 'noindex': True, 'title': 'Medicine | Shortage Radar',
                 'description': 'One medicine package on Fimea’s shortage list: status, timeline and what to do.', 'form_action': "'self'"},
    'group': {'file': 'group.html', 'nav': None, 'noindex': True, 'title': 'Packages of one group | Shortage Radar',
              'description': 'One group of interchangeable packages and which of them are on Fimea’s shortage list.', 'form_action': "'none'"},
    'substance': {'file': 'substance.html', 'nav': None, 'noindex': True, 'title': 'All packages of one medicine | Shortage Radar',
                  'description': 'Every package with one active substance in Finland, by form and strength, and which of them are on Fimea’s shortage list.', 'form_action': "'none'"},
    'my': {'file': 'my.html', 'nav': None, 'title': 'My medicines | Shortage Radar',
           'description': 'Medicine packages you follow on this device, and what changed on Fimea’s shortage list since you last looked.', 'form_action': "'none'"},
    'research': {'file': 'research.html', 'nav': None, 'title': 'Research: questions about Fimea’s list | Shortage Radar',
                 'description': 'Questions about Fimea’s shortage list, one answer at a time: medicines with no other pack, estimated end dates, this week’s changes, how long shortages last and which medicines come back.', 'form_action': "'none'"},
    'map': {'file': 'map.html', 'nav': None, 'title': 'The medicine map: shortages in Finland in one picture | Shortage Radar',
            'description': 'Medicine packs in Finland as squares on one map, and how Fimea’s shortage list has moved across them day by day.', 'form_action': "'none'"},
    # map.js: the stress test draws its picture with the functions of the medicine map.
    'stress': {'file': 'stress.html', 'nav': None, 'script': ('map.js', 'stress.js'), 'title': 'Stress test: what if a medicine company stopped delivering? | Shortage Radar',
               'description': 'Take a company away and see which medicines in Finland would have no pack left. Calculated from Fimea’s register and Kela’s data.', 'form_action': "'none'"},
    # research.js: the page uses its checks and its list styles.
    'gone': {'file': 'gone.html', 'nav': None, 'script': ('research.js', 'gone.js'), 'title': 'Medicines that are gone from the Finnish market | Shortage Radar',
             'description': 'Active ingredients once sold in Finland that have no package on the market now, in one picture. From Fimea’s medicine register.', 'form_action': "'none'"},
    'medicines': {'file': 'medicines.html', 'nav': None, 'noindex': True, 'title': 'Medicine and its packages | Shortage Radar',
                  'description': 'One medicine on Fimea’s shortage list, with the notices and history of each package.', 'form_action': "'self'"},
}
NAV_LABELS = {'navHome': 'Home', 'navShortages': 'Shortages', 'navBriefing': 'Daily briefing', 'navEuList': 'EU critical medicines', 'navTrends': 'Trends', 'navAbout': 'About'}


def asset(prefix, name):
    """The address of a script, style sheet or font, with a hash of its content in the file name (assets.py): a page only ever gets the files
    of its own build."""
    return prefix + assets.address(name)


def font_preloads(prefix):
    """The Latin faces of both families, at the same addresses that the published style.css names."""
    return ''.join(f'<link rel="preload" href="{asset(prefix, "fonts/" + name + ".woff2")}" as="font" type="font/woff2" crossorigin>' for name in ('figtree-latin', 'literata-latin'))


def head(page, prefix, meta):
    url = page_url(meta['file'])
    csp = f"default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'; form-action {meta['form_action']}"
    title, desc = escape(meta['title'], quote=True), escape(meta['description'], quote=True)
    scripts = f'<script src="{asset(prefix, "language.js")}"></script><script src="{asset(prefix, "i18n.js")}" defer></script><script src="{asset(prefix, "lib.js")}" defer></script>'
    for name in [meta['script']] if isinstance(meta.get('script'), str) else meta.get('script') or ():
        scripts += f'<script src="{asset(prefix, name)}" defer></script>'
    # A page marked `noindex` draws one package or group from its query. Its HTML is one empty shell for every query, and the shell's own
    # address shows "not found", so it names no canonical or sharing address and asks not to be indexed.
    noindex = meta.get('noindex', False)
    canonical = '<meta name="robots" content="noindex">' if noindex else f'<link rel="canonical" href="{url}">' if page != '404' else ''
    own_url = '' if noindex else f'<meta property="og:url" content="{url}">'
    verification = ('<meta name="google-site-verification" content="MgQu9w7egRcHPyDhEF2rZNLWJVI2sbkA2FBC5zLyvxg" />'
                    '<meta name="google-site-verification" content="IlrZQvLeyxCcQi5ZSzzbfhizEsUNCefxq_XV_9GK9bk" />') if page == 'index' else ''
    og = (f'<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}"><meta property="og:type" content="website">{own_url}'
          f'<meta property="og:image" content="{PREVIEW}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="{PREVIEW_ALT}">'
          '<meta property="og:locale" content="en_GB"><meta property="og:locale:alternate" content="fi_FI">'
          f'<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{title}"><meta name="twitter:description" content="{desc}"><meta name="twitter:image" content="{PREVIEW}"><meta name="twitter:image:alt" content="{PREVIEW_ALT}">') if page != '404' else ''
    return (f'<head>\n<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{csp}">\n<meta name="referrer" content="no-referrer">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="description" content="{desc}">\n<meta name="theme-color" content="#f1eadc">\n{canonical}\n{verification}{og}\n'
            f'<link rel="alternate" type="application/atom+xml" title="Shortage Radar: changes (English)" href="{prefix}feed.xml"><link rel="alternate" type="application/atom+xml" title="Saatavuustutka: muutokset (suomi)" href="{prefix}feed-fi.xml">\n'
            f'<link rel="icon" href="{prefix}favicon.svg" type="image/svg+xml"><link rel="icon" href="{prefix}favicon-32.png" sizes="32x32"><link rel="apple-touch-icon" href="{prefix}apple-touch-icon.png">\n'
            f'{font_preloads(prefix)}\n'
            f'<title>{escape(meta["title"])}</title><link rel="stylesheet" href="{asset(prefix, "style.css")}">{scripts}</head>')


def header(current, prefix, nosnippet=False):
    links = []
    for key, meta in PAGES.items():
        if not meta['nav']:
            continue
        mark = ' aria-current="page"' if key == current else ''
        links.append(f'<a href="{prefix}{meta["file"]}"{mark} data-i18n="{meta["nav"]}">{NAV_LABELS[meta["nav"]]}</a>')
    return ('<header class="site-header"><div class="wrap header-bar">'
            f'<a class="brand" href="{prefix}index.html"><span data-i18n="brand">Shortage Radar</span></a>'
            f'<nav class="nav" aria-label="Main menu" data-i18n-attr="aria-label=navLabel">{"".join(links)}</nav>'
            '<div class="lang needs-js" role="group" aria-label="Language" data-i18n-attr="aria-label=languageLabel"><button type="button" lang="fi" data-lang-btn="fi" aria-pressed="false">Suomi</button><button type="button" lang="en" data-lang-btn="en" aria-pressed="false">English</button></div>'
            '</div></header>\n'
            f'<div class="stale" id="stale"{" data-nosnippet" if nosnippet else ""} hidden><div class="wrap"><svg class="uicon" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false"><path d="M12 3.500 2.500 20h19z"/><path d="M12 10v4.500M12 17.500h.01"/></svg><p id="stale-text"></p></div></div>')


def footer(prefix, nosnippet=False):
    pages = ''.join(f'<li><a href="{prefix}{m["file"]}" data-i18n="{m["nav"]}">{NAV_LABELS[m["nav"]]}</a></li>' for m in PAGES.values() if m['nav'])
    times = '<p id="source-times" class="foot-times"></p>'
    if nosnippet:  # Google reads data-nosnippet on div, span and section only, and the script replaces the text of the paragraph
        times = f'<div data-nosnippet>{times}</div>'
    return ('<footer class="site-footer"><div class="wrap foot"><div class="foot-about">'
            f'<p class="foot-brand"><span data-i18n="brand">Shortage Radar</span></p>'
            '<p data-i18n="footerTag">Reported medicine shortages in Finland, from Fimea open data. Not medical advice.</p>'
            '<p><span data-i18n="footerAgency">Finnish Medicines Agency Fimea</span>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. <span data-i18n="footerTransform">Data was selected, joined and transformed.</span></p>'
            '<p data-i18n="footerEma">EU list of critical medicines: European Medicines Agency (EMA).</p>'
            f'<p class="foot-feedback"><a href="{prefix}about.html#feedback" data-i18n="footerFeedback">About and feedback</a></p>'
            f'<p class="foot-feedback"><a href="{prefix}professionals.html" data-i18n="footerPros">For professionals</a></p>'
            '<p><span data-i18n="archiveCredit">Earlier captures:</span> <a href="https://web.archive.org/">Internet Archive (web.archive.org)</a></p>'
            f'{times}<p class="foot-times" data-i18n="footerNote">Source times show when the files were last modified; the publisher does not provide release times.</p></div>'
            f'<div><h2 class="foot-title" data-i18n="footerPages">Pages</h2><ul>{pages}</ul></div>'
            f'<div><h2 class="foot-title" data-i18n="footerData">Data</h2><ul><li><a href="{prefix}data.html" data-i18n="footerDictionary">Data dictionary</a></li><li><a href="{prefix}shortages.csv" data-i18n="footerCsv">Table (CSV)</a></li><li><a href="{prefix}data.json" data-i18n="footerJson">Full data (JSON)</a></li>'
            f'<li><a href="{prefix}feed.xml" data-feed data-i18n="footerFeed">Changes (feed)</a></li><li><a href="https://fimea.fi/en/about_us/open-data" data-fimea="data" data-i18n="sourceLink">Source and licence</a></li></ul></div>'
            '</div></footer>')


def document(page, body, prefix='', meta=None):
    meta = meta or PAGES[page]
    skip = f'<a class="skip-link" href="#main" data-i18n="skip">Skip to content</a>'
    noscript = f'<noscript><p class="noscript">JavaScript is needed to show the shortage data. / Saatavuustietojen näyttäminen edellyttää JavaScriptiä. <a href="{prefix}shortages.csv">CSV</a>, <a href="{prefix}data.json">JSON</a>, <a href="https://fimea.fi/en/about_us/open-data">Fimea</a></p></noscript>'
    return (f'<!doctype html>\n<html lang="en" data-page="{page}">\n{head(page, prefix, meta)}\n<body>\n{skip}\n{header(page, prefix, meta.get('nosnippet', False))}\n{noscript}\n'
            f'<main id="main" tabindex="-1">\n{body}\n</main>\n{footer(prefix, meta.get('nosnippet', False))}\n</body></html>\n')


def load_error(link=True):
    fimea = ' <a href="https://fimea.fi/en/about_us/open-data">Fimea</a>' if link else ''
    return f'<p class="state" id="load-error" hidden>Data could not be loaded. Try again later. / Tietoja ei voitu ladata. Yritä myöhemmin uudelleen.{fimea}</p>'


def search_icon():
    return '<svg class="uicon" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false"><circle cx="11" cy="11" r="7"/><path d="m16.500 16.500 4 4"/></svg>'


IMPACT_NAMES = {'substitute': 'Interchangeable package found in the data', 'no_alternative': 'No interchangeable package found in the data', 'nogroup': 'No substitution group'}
IMPACT_NOTES = {'substitute': 'Another package in the group meets the check.', 'no_alternative': 'No other package in the group meets the check. Talk to your pharmacist or doctor before your medicine runs out.',
                'nogroup': 'Often hospital medicines or medicines from one company. Ask your pharmacist.'}


def triage_bar(share):
    """One level's share of the human packages, as a bar. The number beside it says the same in words."""
    return (f'<svg class="tri-bar" viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true" focusable="false"><rect class="track" width="100" height="6"/>'
            f'<rect class="part" width="{share:.2f}" height="6"/></svg>')


def chevron():
    return '<svg class="uicon pro-go" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false"><path d="m9 6 6 6-6 6"/></svg>'


def triage_list(impact):
    total = sum(impact.get(k, 0) for k in IMPACT_NAMES) or 1
    rows = []
    for key, name in IMPACT_NAMES.items():
        n = impact.get(key, 0)
        rows.append(f'<li><a class="tri tri-{key}" href="shortages.html?impact={key}"><span class="tri-num">{n:,}</span>'
                    f'<span class="tri-text"><strong data-i18n="impact_{key}">{name}</strong><span data-i18n="triageNote_{key}">{IMPACT_NOTES[key]}</span></span>'
                    f'{triage_bar(100 * n / total)}{chevron()}</a></li>')
    return ''.join(rows)


def strip_tile(key, href, num, label, text, hidden=False):
    return (f'<li{" hidden" if hidden else ""} id="strip-{key}"><a class="strip-tile strip-{key}" id="strip-{key}-link" href="{href}"><span class="strip-num" id="strip-{key}-num">{num:,}</span>'
            f'<span class="strip-label" data-i18n="{label}">{text}</span>{chevron()}</a></li>')


def _en_date(iso):
    y, m, d = iso.split('-')
    return f"{int(d)} {'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[int(m) - 1]} {y}"


def strip_href(query, as_of):
    """A tile's list link: the same data date as the tile's count, so the list shows exactly the packages counted."""
    return 'shortages.html?' + query + (f'&asof={as_of}' if as_of else '')


def patient_home():
    """The home page for everyone: one question, one search field and the answer rows (site/patient.js).
    Under the search sit the status text and four links. The numbers are not in this HTML: site/patient.js fills them from summary.json and week.json,
    and hides the card when summary.json does not load, so a stale build count is never shown as current. A search hides them."""
    links = ''.join(
        f'<li><a class="pt-go" href="{href}"><span class="pt-go-text"><strong data-i18n="{nav}">{label}</strong><span data-i18n="{text_key}">{text}</span></span>'
        + ('<span class="pt-badge" id="pt-my-badge" hidden></span>' if href == 'my.html' else '')
        + '</a></li>'
        for href, nav, label, text_key, text in (
            ('shortages.html', 'navShortages', 'Shortages', 'ptGoShortagesText', 'See every package on Fimea’s list, with its dates.'),
            ('critical.html', 'navEuList', NAV_LABELS['navEuList'], 'ptGoEuText', 'Medicines the EU lists as critical, and which of them are on Fimea’s list.'),
            ('trends.html', 'navTrends', 'Trends', 'ptGoTrendsText', 'How the number of shortages changes over time.'),
            ('my.html', 'ptGoMy', 'My medicines', 'ptGoMyText', 'Follow packages on this device and see what changed.')))
    return f'''<section class="pt wrap" id="pt-page">
<div class="pt-first">
<h1 id="pt-question" data-i18n="ptQuestion">Is your medicine on the shortage list?</h1>
<form class="bigsearch pt-search" id="pt-form" action="shortages.html" method="get" role="search">
<label for="q" data-i18n="ptLabel">Medicine name</label>
<div class="searchrow"><input id="q" name="q" type="search" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="search" maxlength="100" aria-describedby="pt-hint"><button type="submit" class="btn" data-i18n="searchButton">Search</button></div>
<p class="hint" id="pt-hint" data-i18n="ptHint">E.g. Burana, Panadol, Lantus</p>
</form>
<p class="state" id="loading" hidden data-i18n="ptLoading">Loading the list…</p>
{load_error()}
<div class="pt-results" id="pt-results" aria-live="polite"></div>
<p class="pt-more" id="pt-more-row" hidden><button type="button" class="btn-quiet" id="pt-more" data-i18n="more">Show more</button></p>
</div>
<div class="pt-extra" id="pt-extra">
<section class="pt-status" id="pt-status" aria-labelledby="pt-status-title" hidden>
<h2 id="pt-status-title" data-i18n="ptStatusLabel">Fimea’s list today</h2>
<div class="pt-status-main"><p class="pt-count" id="pt-count"></p>
<p class="pt-fresh" id="hero-fresh" hidden><span id="hero-file"></span><span id="hero-checked"></span></p></div>
</section>
<section class="pt-latest" id="pt-latest" aria-labelledby="pt-latest-title" hidden>
<h2 id="pt-latest-title" data-i18n="ptLatestTitle">Latest started shortages</h2>
<ul id="pt-latest-rows"></ul>
<p class="pt-latest-all"><a href="shortages.html" data-i18n="medBack">All shortages</a></p>
</section>
<section class="pt-week" id="pt-week" aria-labelledby="pt-week-title" hidden>
<h2 id="pt-week-title" data-i18n="factsTitle">This week</h2>
<p class="pt-week-since" id="pt-week-since"></p>
<dl id="pt-week-list"><div><dt data-i18n="factNew">New on the list</dt><dd class="pt-week-n" id="pt-week-new"></dd><dd class="pt-week-note" data-i18n="factNewNote">Packages added to the list.</dd></div>
<div><dt data-i18n="factLeft">Left the list</dt><dd class="pt-week-n" id="pt-week-left"></dd><dd class="pt-week-note" id="pt-week-note" data-i18n="factLeftNote">Packages removed from the list. This does not show that supply returned.</dd></div></dl>
</section>
<nav class="pt-paths" aria-labelledby="pt-paths-title"><h2 id="pt-paths-title" data-i18n="pathsTitle">Where to next</h2><ul>{links}</ul></nav>
</div>
<details class="eu-fold eu-notes pt-info"><summary data-i18n="ptInfoTitle">More information</summary>
<p data-i18n="ptInfoStock">This is not a stock check. A listing does not tell whether the medicine is at your pharmacy.</p>
<p><span data-i18n="ptInfoSource">Source: Fimea, the Finnish Medicines Agency, open data (CC BY 4.0). The company reports the dates.</span> <a href="https://fimea.fi/en/about_us/open-data" data-fimea="data" data-i18n="sourceLink">Source and licence</a></p>
<p><a href="about.html" data-i18n="footerFeedback">About and feedback</a></p>
<p><a href="professionals.html" data-i18n="footerPros">For professionals</a></p></details>
</section>'''


def home(count, impact=None, soon=0, as_of=''):
    """`count` packages are short now, and `soon` more are expected within two weeks, both counted as of the data date `as_of`."""
    line = f'Fimea’s list: {count:,} {"package" if count == 1 else "packages"} with a reported shortage now{f", {soon:,} more expected to start within 2 weeks" if soon else ""}.'
    impact = impact or {}
    sub, vet = impact.get('substitute', 0), impact.get('vet', 0)
    answer = f'<p class="hero-answer" id="hero-answer" data-count="{sub}">Of all packages on Fimea’s list, including any that start after 2 weeks: for {sub:,}, the check found another package of the group that the register marks as on the market and not short, and that is not on the shortage list.</p>' if impact else '<p class="hero-answer" id="hero-answer"></p>'
    asof_text = f'Counts are as of {_en_date(as_of)}. “Starting within 2 weeks” means a start date up to 14 days after that date.' if as_of else ''
    vet_line = f'Also on the list: {vet:,} veterinary medicine {"package" if vet == 1 else "packages"}.'
    strip = ''.join([strip_tile('now', strip_href('status=now', as_of), count, 'stripNow', 'Short now'),
                     strip_tile('soon', strip_href('status=soon&within=14', as_of), soon, 'stripSoon', 'Starting within 2 weeks'),
                     strip_tile('sub', strip_href('impact=substitute', as_of), sub, 'stripSub', 'Listed packages with an interchangeable package found in the data', hidden=not impact)])
    paths = ''.join(
        f'<li><a class="pro-card" href="{href}"><span><strong data-i18n="{title}">{label}</strong><span data-i18n="{title}Text">{text}</span></span>{chevron()}</a></li>'
        for href, title, label, text in (
            ('shortages.html', 'pathFind', 'Find a medicine', 'Search the full list and filter it by group, form and company.'),
            ('trends.html', 'pathTrends', 'See trends', 'How many shortages there are and how that has changed.'),
            ('about.html#what-to-do', 'pathAdvice', 'What to do if your medicine is short', 'Short steps for patients and relatives.')))
    note = ('<p class="note"><span data-i18n="triageHint">Counts are packages. “On the market” is not a pharmacy stock check.</span> '
            '<a href="about.html#impact" data-i18n="impactLink">What the impact label means</a></p>')
    return f'''<div class="pg pro wrap"><div class="pro-main">
<section class="pro-head">
<h1 id="hero-line" data-count="{count}" data-soon="{soon}">{line}</h1>
<p class="hero-fresh" id="hero-fresh" hidden><span id="hero-file"></span><span id="hero-checked"></span></p>
<form class="bigsearch pro-search" action="shortages.html" method="get" role="search">
<label for="q" data-i18n="homeSearchLabel">Search for your medicine</label>
<div class="searchrow"><input id="q" name="q" type="search" autocomplete="off" maxlength="100" placeholder="e.g. Burana or ibuprofen" data-i18n-attr="placeholder=placeholder"><button type="submit" class="btn" data-i18n="searchButton">Search</button></div>
<p class="note" data-i18n="hint">Search by medicine, active substance, ATC, company or VNR.</p>
</form>
<p class="pro-safety"><span id="hero-label" data-i18n="heroReading">Our reading of Fimea’s register, not a stock check.</span> <span id="hero-sub" data-i18n="heroSub">Includes shortages that have started and ones expected to start later, also after two weeks. A listing does not tell you whether a medicine is available at your pharmacy.</span></p>
<details class="pro-notes home-notes"><summary data-i18n="homeNotes">How to read these numbers</summary>
{answer}
<p id="strip-asof" data-asof="{as_of}">{asof_text}</p>
<p data-i18n="stripSubNote">The third count is listed packages, short now or expected to start (including any that start after 2 weeks), for which Shortage Radar’s check found an interchangeable package in the data. It counts the listed packages, not the alternatives.</p>
<p data-i18n="triageVetNote">Substitution groups are for human medicines.</p>
{note}</details>
<h2 data-i18n="ptStatusLabel">Fimea’s list today</h2>
<ul class="strip" id="strip" aria-label="Package counts" data-i18n-attr="aria-label=stripLabel">{strip}</ul>
</section>
<section class="triage" id="triage" aria-labelledby="triage-title" data-impact="{escape(','.join(f'{k}:{impact.get(k, 0)}' for k in ('substitute', 'no_alternative', 'nogroup', 'vet')) if impact else '', quote=True)}"><h2 id="triage-title" data-i18n="impactQuestion">Interchangeable packages in the data</h2>
<ul class="triage-list" id="triage-list">{triage_list(impact)}</ul>
<p class="triage-vet"><a href="shortages.html?impact=vet" id="triage-vet">{vet_line}</a></p>
{note}</section>
<section class="pro-sec newest needs-js" aria-labelledby="newest-title"><h2 id="newest-title" data-i18n="heroNewest">Newest on the list</h2>{list_note()}<div id="newest"></div></section>
<section class="pro-sec needs-js" aria-labelledby="facts-title">
<h2 id="facts-title">This week</h2><p class="note" id="facts-since"></p>
<dl class="pro-facts" id="facts"></dl>
<p><a class="pg-tap" href="briefing.html" data-i18n="bfLink">What changed day by day</a></p>
</section>
<p><a class="pg-tap" href="data.html" data-i18n="prosData">Data for researchers: downloads and fields</a></p>
</div>
<div class="pro-tools">
<section class="needs-js" aria-labelledby="shelf-title"><h2 id="shelf-title" data-i18n="shelfTitle">Browse by form</h2><p class="note" data-i18n="shelfIntro">Pick a form to see its shortages.</p><ul class="shelf-grid" id="shelf"></ul></section>
<nav aria-labelledby="paths-title"><h2 id="paths-title" data-i18n="pathsTitle">Where to next</h2><ul class="pro-paths">{paths}</ul></nav>
</div></div>
<div class="wrap">{load_error()}</div>'''


# The explanation of the package cards, once for each page that shows cards; the card itself carries only its own facts. The script shows it
# when there are cards, and the second line only when a card has a passed start date.
LIST_NOTE = ('This list is not stock information: ask your pharmacy. The number in brackets counts packages of the same substitution group that the register marks as on the market, that have no shortage flag in the basic register and that are not listed in Fimea’s shortage file. '
             'If no interchangeable package is found in the data, this does not mean there is no treatment: talk to your pharmacist or doctor before your medicine runs out. For a veterinary medicine, ask your veterinarian or pharmacy.')


def list_note():
    return (f'<div class="list-note" id="list-note" hidden><p><span id="list-note-text" data-i18n="listNote">{escape(LIST_NOTE)}</span> <a href="about.html#impact" data-i18n="impactLink">What the impact label means</a></p>'
            '<p id="list-note-start" data-i18n="startPassed" hidden>The reported start date has passed. The data does not confirm that the shortage has started.</p></div>')


HOME_LINKS = 5  # the links to medicine pages on a page of the site; the others are on the A to Ö index page


def pilot_links():
    """Plain links to the first medicine pages of the list (pilot_list.py) and to the A to Ö index page of all of them, in the HTML so that they
    work without JavaScript. The heading is in both languages. The list grows; the number of links here does not."""
    items = ''.join(f'<li><a href="{pilot_path(m)}">{escape(m["name"])}: saatavuushäiriötiedot</a></li>' for m in PILOT[:HOME_LINKS])
    items += f'<li><a href="{INDEX_FILE}">Kaikki lääkesivut A–Ö</a></li>'
    return ('<section class="wrap home-section" aria-labelledby="pilot-title"><h2 id="pilot-title"><span lang="fi">Lääkesivut suomeksi</span> / Medicine pages in Finnish</h2>'
            f'<ul class="links" lang="fi">{items}</ul></section>')


def shortages():
    return f'''<div class="wrap page-head"><h1 data-i18n="listTitle">Medicine shortages</h1><p class="lead" data-i18n="listIntro">Every package Fimea lists as short or soon to be short. Open a package to see its timeline.</p></div>
<div class="wrap list-layout">
<div class="wrap finder needs-js">
<form id="finder" role="search" novalidate>
<label class="search-label" for="search" data-i18n="searchLabel">Search shortages</label>
<input id="search" type="search" autocomplete="off" maxlength="100" placeholder="e.g. Burana or ibuprofen" data-i18n-attr="placeholder=placeholder">
<p class="hint" id="search-hint" data-i18n="hint">Search by medicine, active substance, ATC, company or VNR.</p>
<details class="filters" id="filters"><summary><span data-i18n="filters">Filter and sort</span><span id="filters-count"></span></summary>
<div class="filter-grid">
<fieldset class="choice"><legend data-i18n="filterStatus">Status</legend>
<label><input type="radio" name="status" value="" checked><span data-i18n="statusAll">All</span></label>
<label><input type="radio" name="status" value="now"><span data-i18n="statusNow">Reported shortage</span></label>
<label><input type="radio" name="status" value="soon"><span data-i18n="statusSoon">Reported as upcoming</span></label></fieldset>
<fieldset class="choice choice-impact"><legend data-i18n="impactFilter">Impact</legend>
<label><input type="radio" name="impact" value="" checked><span data-i18n="impactAll">All</span></label>
<label><input type="radio" name="impact" value="no_alternative"><span data-i18n="impact_no_alternative">No interchangeable package found in the data</span></label>
<label><input type="radio" name="impact" value="substitute"><span data-i18n="impact_substitute">Interchangeable package found in the data</span></label>
<label><input type="radio" name="impact" value="nogroup"><span data-i18n="impact_nogroup">No substitution group</span></label>
<label><input type="radio" name="impact" value="vet"><span data-i18n="impact_vet">Veterinary medicines</span></label></fieldset>
<div class="field"><label for="f-group" data-i18n="filterGroup">Medicine group</label><select id="f-group"></select></div>
<div class="field"><label for="f-form" data-i18n="filterForm">Form</label><select id="f-form"></select></div>
<div class="field"><label for="f-company" data-i18n="filterCompany">Company</label><select id="f-company"></select></div>
<div class="field"><label for="sort" data-i18n="sortLabel">Sort by</label><select id="sort"><option value="" data-i18n="sortDefault">Current first</option><option value="name" data-i18n="sortName">Name</option><option value="longest" data-i18n="sortLongest">Earliest reported start</option><option value="end" data-i18n="sortEnd">Earliest estimated end</option></select></div>
<button type="button" class="btn-quiet" id="clear" data-i18n="clearFilters" hidden>Clear filters</button>
</div></details>
</form>
</div>
<div class="wrap results needs-js">
<div class="list-panel">
<p class="crit-callout" id="crit-callout" hidden><span id="crit-callout-text"></span> <a href="shortages.html?impact=no_alternative" id="crit-show" data-i18n="critShow">Show them by medicine</a></p>
<p class="crit-intro" id="crit-intro" data-i18n="critIntro" hidden>One row for each medicine and form. Open a row to see its packages.</p>
<p class="note tile-note" id="tile-note" hidden></p>
{list_note()}
</div>
<div class="size-filter" id="size-filter" role="group" aria-labelledby="size-filter-title" hidden><strong id="size-filter-title" data-i18n="sizeFilterTitle">Interchangeable packs in the same size</strong>
<a href="shortages.html" data-size="">All</a>
<a href="shortages.html?size=none" data-size="none">None</a>
<a href="shortages.html?size=one" data-size="one">One</a>
<a href="shortages.html?size=many" data-size="many">Two or more</a>
<a href="shortages.html?size=noswitch" data-size="noswitch">No group</a></div>
<p class="note size-note" id="size-note" data-i18n="sizeFilterNote" hidden>Counts: ongoing shortages of human medicines. Same size means the same pack-size class, for example 98 and 100 tablets. This site does not show pharmacy stock. Ask your pharmacy.</p>
<div class="list-meta"><p id="result-count" aria-live="polite" aria-atomic="true"></p><button type="button" class="btn-quiet" id="copy-link" data-i18n="copyLink">Copy search link</button><span id="copy-status" role="status"></span></div>
<div id="list" class="pkg-list"><p class="state" id="loading">Loading…</p></div>
<div class="more"><p id="more-count"></p><button type="button" class="btn" id="more" data-i18n="more" hidden>Show more</button></div>
{load_error()}
</div>
</div>
{pilot_links()}'''


def medicine():
    return f'''<div class="wrap needs-js" id="medicine"><p class="state" id="loading">Loading…</p></div>
<div class="wrap">{load_error()}</div>'''


def group():
    return f'''<div class="wrap needs-js" id="group"><p class="state" id="loading">Loading…</p></div>
<div class="wrap">{load_error()}</div>'''


def substance():
    return f'''<div class="needs-js sp" id="substance"><div class="wrap"><p class="state" id="loading">Loading…</p></div></div>
<div class="wrap">{load_error()}</div>'''


def my():
    return '''<div class="wrap page-head"><h1 id="my-title" tabindex="-1" data-i18n="myTitle">My medicines</h1><p class="lead" id="my-lead" data-i18n="myLead">Packages you follow on this device, and what changed.</p></div>
<div class="wrap needs-js my" id="my"><p class="state" id="loading" data-i18n="myLoading">Loading your packages…</p></div>
<div class="wrap">''' + load_error() + '</div>'


def research():
    return '''<div class="wrap page-head rs-head"><h1 data-i18n="rsTitle">Shortages, examined</h1><p class="lead" data-i18n="rsLead">Questions about Fimea’s shortage list, one answer at a time.</p><p class="note" data-i18n="rsStock">This page does not show pharmacy stock. Ask your pharmacy what it has.</p></div>
<div class="wrap needs-js rs" id="research"><p class="state" id="loading" data-i18n="rsLoading">Loading…</p></div>
<div class="wrap">''' + load_error(link=False) + '</div>'


def medicine_map():
    return f'''<div class="pg mm"><div class="wrap pg-head"><h1 data-i18n="mmTitle">The medicine map</h1><p class="pg-lead" data-i18n="mmLead">Each square is one medicine pack. Packs with the same active substance are side by side. Press Play to see how Fimea’s shortage list has moved.</p><p class="note" data-i18n="mmSafety">A pack that is not on the list is not necessarily available. This page does not show pharmacy stock. Ask your pharmacy what it has.</p></div>
<div class="wrap needs-js"><p class="state" id="loading" data-i18n="rsLoading">Loading…</p><p class="state" id="mm-none" data-i18n="mmUnavailable" hidden>The map cannot be shown now. Try again later.</p></div>
<div class="needs-js" id="mm-app" hidden>
<div class="wrap"><div class="mm-bar"><button type="button" class="btn" id="mm-play">Play</button><p class="mm-count"><strong id="mm-n"></strong> <span id="mm-when"></span></p></div>
<label for="mm-day" data-i18n="mmDay">Day of the saved list</label><input type="range" id="mm-day" min="0" step="1"><p class="mm-ends"><span id="mm-first"></span><span id="mm-last"></span></p>
<div class="mm-map" id="mm-map"><canvas id="mm-canvas" role="img"></canvas></div><p class="mm-point" id="mm-point"></p>
<ul class="mm-key"><li><i class="mm-on" aria-hidden="true"></i><span data-i18n="mmKeyOn">On the list</span></li><li><i class="mm-soon" aria-hidden="true"></i><span data-i18n="mmKeySoon">On the list, starts later</span></li><li><i class="mm-off" aria-hidden="true"></i><span data-i18n="mmKeyOff">Not on the list</span></li></ul></div>
<div class="wrap pg-cols pg-half">
<div><div class="mm-find"><label for="mm-q" data-i18n="mmFind">Find a medicine or an active substance on the map</label><input type="search" id="mm-q" maxlength="100" autocomplete="off" spellcheck="false"><p class="note" id="mm-found-text" role="status"></p><div id="mm-found"></div></div>
<section class="pg-panel" id="mm-panel"></section></div>
<section class="pg-sec" aria-labelledby="mm-groups-title"><h2 id="mm-groups-title" data-i18n="byGroup">By medicine group</h2><p class="note" id="mm-groups-when"></p>
<table class="tr-table"><thead><tr><th scope="col" data-i18n="mmGroup">Medicine group</th><th scope="col" class="pg-n" data-i18n="mmOnList">On the list</th><th scope="col" class="pg-n" data-i18n="mmPacks">On the map</th></tr></thead><tbody id="mm-groups"></tbody></table></section>
</div>
<div class="wrap"><section class="pg-sec" aria-labelledby="mm-what"><h2 id="mm-what" data-i18n="mmWhat">What is on the map</h2><p id="mm-scope"></p><p id="mm-days"></p><p id="mm-left-out"></p><p class="note" id="mm-source"></p></section></div>
</div><div class="wrap">{load_error(link=False)}</div></div>'''


def stress():
    key = ''.join(f'<li><i class="{cls}" aria-hidden="true"></i><span data-i18n="{name}">{text}</span></li>' for cls, name, text in (
        ('sx-one', 'sxKey1', 'One company'), ('sx-two', 'sxKey2', 'Two'), ('sx-three', 'sxKey3', 'Three or more'), ('mm-on', 'sxKeyGone', 'No pack left'), ('sx-today', 'sxKeyToday', 'None even today'), ('sx-open', 'sxKeyOpen', 'Not known')))
    return f'''<div class="pg mm sx"><div class="wrap pg-head"><h1 data-i18n="sxTitle">What if a company stopped delivering?</h1><p class="pg-lead" data-i18n="sxLead">Each square is one medicine. Take companies away and see which medicines would have no pack left in Finland.</p><p class="note" data-i18n="sxSafety">This is a calculation, not a forecast. A pack that is left here is not necessarily available. This page does not show pharmacy stock.</p></div>
<div class="wrap needs-js"><p class="state" id="loading" data-i18n="rsLoading">Loading…</p><p class="state" id="sx-none" data-i18n="sxUnavailable" hidden>The stress test cannot be shown now. Try again later.</p></div>
<div class="needs-js" id="sx-app" hidden>
<div class="wrap"><div class="mm-bar"><button type="button" class="btn" id="sx-play">Play the worst case</button><p class="mm-count"><strong id="sx-n"></strong> <span id="sx-when"></span></p></div>
<label for="sx-k" data-i18n="sxWorst">Worst case: companies taken away</label><input type="range" id="sx-k" min="0" step="1" value="0"><p class="mm-ends"><span id="sx-first"></span><span id="sx-last"></span></p>
<div class="mm-map" id="sx-map"><canvas id="sx-canvas" role="img"></canvas></div><p class="mm-point" id="sx-point"></p>
<ul class="mm-key">{key}</ul>
<div class="sx-now"><p id="sx-away"></p><button type="button" class="btn-quiet" id="sx-clear" data-i18n="sxClear" hidden>Bring every company back</button></div></div>
<div class="wrap pg-cols pg-half sx-main">
<section class="pg-panel" aria-labelledby="sx-companies-title"><h2 id="sx-companies-title" data-i18n="sxCompanies">Companies</h2>
<div class="mm-find"><label for="sx-q" data-i18n="sxFind">Find a company or a medicine</label><input type="search" id="sx-q" maxlength="100" autocomplete="off" spellcheck="false"><p class="note" id="sx-found" role="status"></p><div id="sx-medicines"></div></div><p class="note" id="sx-companies-note"></p><div id="sx-companies"></div></section>
<section class="pg-panel" id="sx-list"></section>
</div>
<div class="wrap pg-folds">
<details id="sx-settings"><summary><h2 data-i18n="sxSettings">Change what is counted</h2></summary>
<fieldset class="sx-count"><legend data-i18n="sxCountTitle">What is one medicine?</legend><label><input type="radio" name="sx-count" id="sx-count-atc" checked><span data-i18n="sxCount_atc">All packs with the same active substance and use (ATC code)</span></label><label><input type="radio" name="sx-count" id="sx-count-group"><span data-i18n="sxCount_group">Only packs that a pharmacy can change for one another</span></label><p class="note" data-i18n="mmNotSame">The same active substance does not mean that packs are interchangeable. Ask your pharmacist.</p></fieldset>
<fieldset class="sx-count"><label><input type="checkbox" id="sx-maker"><span data-i18n="sxMaker">Count a parallel import as a pack of the company that sells the same product directly</span></label><p id="sx-second"></p><p class="note" data-i18n="sxMakerNote">This is an assumption: the product of an import is matched by trade name, ATC code, form and strength. Without one clear match the pack stays with its importer. If the product itself runs out, the import can run out too.</p></fieldset></details>
<details id="sx-chart-fold"><summary><h2 data-i18n="sxChartTitle">Worst case and chance</h2></summary><p id="sx-chart-text"></p><div id="sx-chart" class="tr-chart"></div>
<details class="data-table"><summary id="sx-table-title" data-i18n="tableToggle">Show the chart data as a table</summary><div id="sx-table" role="region" aria-labelledby="sx-table-title" tabindex="0"></div></details></details>
<details><summary><h2 data-i18n="byGroup">By medicine group</h2></summary><p class="note" id="sx-groups-note"></p>
<table class="tr-table"><thead><tr><th scope="col" data-i18n="mmGroup">Medicine group</th><th scope="col" class="pg-n" data-i18n="sxThGone">No pack left</th><th scope="col" class="pg-n" data-i18n="sxThOne">On one company</th><th scope="col" class="pg-n" data-i18n="sxThAll">All</th></tr></thead><tbody id="sx-groups"></tbody></table></details>
<details><summary><h2 data-i18n="sxWhat">How this is counted</h2></summary><p id="sx-scope"></p><p data-i18n="sxWho">The company is the one that markets the pack in Finland, by Kela’s Pharmaceutical Database, not the licence holder in Fimea’s register. Companies of one corporate group are counted apart.</p><p id="sx-unknown"></p><p data-i18n="sxProof">The worst case is proven, not estimated: no other choice of as many companies would leave more without a pack. Another choice can be as bad.</p><p data-i18n="sxLimits">The test does not know stocks, such as Finland’s mandatory reserve supplies, medicines with a special permit, or how likely a company is to stop. It does not know where a medicine is made either. One factory can make it for many companies, so the real dependence can be greater.</p><p class="note" id="sx-source"></p></details>
</div>
</div><div class="wrap">{load_error(link=False)}</div></div>'''


def briefing():
    arrow = '<svg class="uicon" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false"><path d="{}"/></svg>'
    return f'''<div class="pg bf wrap">
<div class="bf-step needs-js" id="bf-step"><button type="button" id="bf-prev" aria-label="The day before" data-i18n-attr="aria-label=bfPrev">{arrow.format('m15 5-7 7 7 7')}</button><p id="bf-day"></p><button type="button" id="bf-next" aria-label="The day after" data-i18n-attr="aria-label=bfNext">{arrow.format('m9 5 7 7-7 7')}</button></div>
<div aria-live="polite"><h1 id="bf-headline" data-i18n="bfTitle">Daily briefing</h1><p id="bf-total" hidden></p><p id="bf-quiet" data-i18n="bfQuiet" hidden>No package came onto the list or left it, and no estimated end moved.</p></div>
<div class="needs-js"><p class="state" id="loading" data-i18n="rsLoading">Loading…</p><p class="state" id="bf-none" data-i18n="bfUnavailable" hidden>The briefing cannot be shown now. Try again later.</p></div>
<div class="needs-js" id="bf-app" hidden>
<div id="bf-lists"></div>
<p class="note bf-safety" data-i18n="bfSafety">Leaving the list does not show that supply returned. This page does not show pharmacy stock.</p>
<div class="pg-folds"><details><summary><h2 data-i18n="rsHow">How is this counted?</h2></summary><p data-i18n="bfHowDays">Each day is compared with the copy of the list saved before it. Fimea’s list is checked four times a day, so the newest day can still change. Numbers are packages.</p><p data-i18n="bfHowMoved">The estimated end is the company’s own estimate and can move again. Dates are shown as they were on that day.</p><p data-i18n="bfHowLost">The box at the top shows on days when a group was left with no other package that is on the market and off the shortage list. An older day counts only when the next copy says the same. For the newest day that is not known yet. The groups and market dates are today’s.</p><p data-i18n="bfHowMonth">One square is one package. The squares follow the packages that had this estimated end on the first saved day of the month. Fimea removes a notice by itself after its estimated end, so a package that is no longer on the list can still be short.</p><p data-i18n="bfHowLeaving">Leaving the market is the package’s own date in Fimea’s basic register. “Last packages of the active ingredient” means that the register has no other package with that ingredient that stays on the market. It does not mean that there is no treatment.</p><p><a class="pg-tap" href="about.html#impact" data-i18n="impactLink">What the impact label means</a></p><p class="note" id="bf-source"></p></details></div>
<p class="bf-links"><a class="pg-tap" href="feed.xml" data-feed data-i18n="feedLink">Follow changes (feed)</a></p>
</div>{load_error(link=False)}</div>'''


def gone():
    return f'''<div class="pg gn"><div class="wrap pg-head"><h1 data-i18n="gnTitle">Medicines that are gone</h1><p class="pg-lead" id="gn-lead" data-i18n="gnLead">Active ingredients once sold in Finland that have no package on the market now.</p></div>
<div class="wrap needs-js"><p class="state" id="loading" data-i18n="rsLoading">Loading…</p><p class="state" id="gn-none" data-i18n="gnUnavailable" hidden>The medicines cannot be shown now. Try again later.</p></div>
<div class="needs-js" id="gn-app" hidden>
<div class="wrap pg-cols pg-half"><div><div id="gn-picture"></div><p class="gn-point" id="gn-point" role="status"></p></div>
<div><label for="gn-year" data-i18n="gnYear">Your birth year</label><input type="text" id="gn-year" inputmode="numeric" maxlength="4" autocomplete="off"><p id="gn-then" role="status"></p>
<section aria-labelledby="gn-list-title"><h2 id="gn-list-title"></h2><p class="note" data-i18n="gnSafety">Some medicines can still be got with a special permit: ask your pharmacy. This page does not show pharmacy stock.</p><div id="gn-list"></div></section></div></div>
<div class="wrap pg-folds"><details><summary><h2 data-i18n="rsHow">How is this counted?</h2></summary><p data-i18n="gnHowGone">The dates are from Fimea’s register. An active ingredient is gone when all its packages have left the market and no other package has the same ingredient. A combination counts as one.</p><p data-i18n="gnHowEarly">The register has few packages that left before 1996. So a medicine can have been sold before its first day here, and older losses are missing.</p><p data-i18n="gnHowBy">“Gone by 2020”: on 6 October 2020 the register gave many old packages the same last day. They had left by then.</p><p class="note" id="gn-source"></p></details></div>
</div><div class="wrap">{load_error(link=False)}</div></div>'''


def medicines():
    return f'''<div class="wrap needs-js" id="medicines"><p class="state" id="loading">Loading…</p></div>
<div class="wrap">{load_error()}</div>'''


def trends():
    return f'''<div class="pg"><div class="wrap pg-head"><h1 data-i18n="trendsTitle">Trends</h1><p class="pg-lead" data-i18n="trendsIntro">How many packages Fimea lists as short, and how that has changed.</p><p class="data-date needs-js" id="data-date"></p></div>
<div class="needs-js">
<div class="wrap"><a class="tr-research" href="research.html"><svg class="uicon" viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" focusable="false"><path d="M4 20h16M7 16v-5M12 16V5M17 16V9"/></svg><span class="tr-research-text"><strong data-i18n="trendsResearchTitle">Research</strong><span data-i18n="trendsResearchText">Medicines with no other pack, estimated end dates and this week’s changes.</span></span><span class="btn"><span data-i18n="trendsResearchCta">Open research</span><span aria-hidden="true">→</span></span></a>
<a class="tr-research" href="map.html"><svg class="uicon" viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" focusable="false"><path d="M4 4h16v16H4zM4 12h16M12 4v16"/></svg><span class="tr-research-text"><strong data-i18n="mmTitle">The medicine map</strong><span data-i18n="trendsMapText">Medicine packs in Finland in one picture, and how the shortage list has moved.</span></span><span class="btn"><span data-i18n="trendsMapCta">Open the map</span><span aria-hidden="true">→</span></span></a>
<a class="tr-research" href="stress.html"><svg class="uicon" viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" focusable="false"><path d="M4 20h16M6 20V9M12 20V9M4 9h16M18 14v6"/></svg><span class="tr-research-text"><strong data-i18n="trendsStressTitle">The stress test</strong><span data-i18n="trendsStressText">Take a company away and see which medicines would have no pack left.</span></span><span class="btn"><span data-i18n="trendsStressCta">Open the test</span><span aria-hidden="true">→</span></span></a>
<a class="tr-research" href="gone.html"><svg class="uicon" viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" focusable="false"><path d="M4 6h9M4 10h13M4 14h7M4 18h16"/></svg><span class="tr-research-text"><strong data-i18n="gnTitle">Medicines that are gone</strong><span data-i18n="trendsGoneText">Active ingredients that have left the Finnish market, in one picture.</span></span><span class="btn"><span data-i18n="trendsGoneCta">See them</span><span aria-hidden="true">→</span></span></a></div>
<div class="wrap pg-cols pg-main-side">
<section class="pg-panel pg-top" aria-labelledby="chart-title"><h2 id="chart-title" data-i18n="chartTitle">Packages on the list over time</h2><div id="chart" class="tr-chart"></div>
<details class="data-table"><summary id="chart-table-title" data-i18n="tableToggle">Show the chart data as a table</summary><div id="chart-table" role="region" aria-labelledby="chart-table-title" tabindex="0"></div></details><p id="history-note" class="note"></p><p id="rss-note" class="note"></p></section>
<section class="pg-panel" id="week" aria-labelledby="week-title"><h2 id="week-title" data-i18n="weekTitle">This week</h2><dl class="tr-week" id="week-facts"></dl><p id="week-window" class="note"></p><p><a class="pg-tap" href="briefing.html" data-i18n="bfLink">What changed day by day</a></p><p><a class="pg-tap" id="feed-link" href="feed.xml" data-feed data-i18n="feedLink">Follow changes (feed)</a></p></section>
</div>
<div class="wrap pg-cols pg-half">
<section class="pg-sec" aria-labelledby="longest-title"><h2 id="longest-title" data-i18n="longestTitle">Earliest reported starts</h2><p class="note" data-i18n="longestNote">Current shortages ranked by the start date the company reported. Days since that date are not days observed on the list: the archive has gaps.</p>
<table class="tr-table"><thead><tr><th scope="col" data-i18n="thMedicine">Medicine</th><th scope="col" class="pg-n" data-i18n="thSinceStart">Days since the reported start</th></tr></thead><tbody id="longest-list"></tbody></table></section>
<section class="pg-sec" aria-labelledby="group-title"><h2 id="group-title" data-i18n="byGroup">By medicine group</h2><p class="note" data-i18n="byGroupNote">Packages on the list, by medicine group.</p><table class="tr-table tr-groups"><tbody id="atc"></tbody></table></section>
</div>
<div class="wrap"><section class="pg-panel" id="new-crit" aria-labelledby="new-crit-title"><h2 id="new-crit-title" data-i18n="newCritTitle">Newly without an interchangeable package in the data</h2><p class="note" data-i18n="newCritIntro">Days when the captures first show a substitution group with no other package that qualified in those captures. A package did not qualify when it was on that capture’s shortage list or its market end date had passed. The register’s own flags count only on the register’s day, as explained below.</p>
<table class="tr-table tr-stack"><thead><tr><th scope="col" data-i18n="thSubstance">Active substance and strength</th><th scope="col" data-i18n="thProducts">Products</th><th scope="col" data-i18n="thChange">Change</th></tr></thead><tbody id="new-crit-list"></tbody></table>
<p id="new-crit-method" class="note"></p><div id="triage-record"></div><p><a class="pg-tap" href="about.html#impact" data-i18n="impactLink">What the impact label means</a></p></section></div>
<div class="wrap pg-cols pg-half">
<section class="pg-sec" id="end-changes" aria-labelledby="end-changes-title"><h2 id="end-changes-title" data-i18n="endChangesTitle">End dates that changed</h2><p id="end-changes-text"></p><p id="end-changes-note" class="note"></p></section>
<section class="pg-sec" id="cite-box" aria-labelledby="cite-title" hidden><h2 id="cite-title" data-i18n="citeTitle">Cite this site</h2><p data-i18n="citeIntro">Use the data date and the source when you cite these figures.</p><p id="citation" class="pg-cite"></p><button type="button" class="btn" id="copy-cite" data-i18n="copyCite">Copy citation</button> <span id="copy-status" role="status"></span></section>
</div></div>
<div class="wrap">{load_error()}</div></div>'''


def about():
    return f'''<div class="pg ab wrap"><div class="ab-head"><h1 data-i18n="aboutH1">About the data</h1><p class="pg-lead" data-i18n="aboutIntro">A reported shortage means a company has told Fimea it cannot supply a package normally for a period. Your pharmacy may still have some. Ask your pharmacy what is available.</p></div>
<aside class="ab-box" aria-labelledby="h-three"><h2 id="h-three" data-i18n="aboutNotTitle">Three things to keep in mind</h2><ul class="ab-three"><li data-i18n="aboutNot1">A reported shortage does not mean the medicine is unavailable everywhere. A pharmacy may still have it.</li><li data-i18n="aboutNot2">A package that is not on the list is not necessarily available. The list shows reports only. It does not show stock.</li><li data-i18n="aboutNot3">A listed alternative is information, not medical advice. Ask a pharmacist or doctor before you change a medicine.</li></ul></aside>
<nav class="toc" aria-labelledby="toc-title"><p id="toc-title" class="toc-title" data-i18n="aboutToc">On this page</p><ul>
<li><a href="#about-site" data-i18n="aboutShortTitle">About Shortage Radar</a></li><li><a href="#what-to-do" data-i18n="pathAdvice">What to do if your medicine is short</a></li><li><a href="#substitution" data-i18n="substTitle">Substitution groups</a></li><li><a href="#impact" data-i18n="impactTitle">What the impact label means</a></li><li><a href="#how" data-i18n="howTitle2">How the data works</a></li><li><a href="#limits" data-i18n="limitsTitle">What the data cannot tell you</a></li><li><a href="#downloads" data-i18n="downloadsTitle">Downloads</a></li><li><a href="#cite" data-i18n="citeTitle">Cite this site</a></li><li><a href="#privacy" data-i18n="privacyTitle">Privacy</a></li><li><a href="#licence" data-i18n="licenceTitle">Licence</a></li><li><a href="#feedback" data-i18n="feedbackTitle">Feedback</a></li></ul></nav>
<div class="ab-text">
<section id="about-site" aria-labelledby="h-about-site"><h2 id="h-about-site" data-i18n="aboutShortTitle">About Shortage Radar</h2><p data-i18n="aboutPurpose">Shortage Radar shows the medicine shortages that companies report in Finland. It makes Fimea’s open list easy to search and read.</p><p data-i18n="aboutIndep">It is an independent open-source project. Fimea and EMA do not run it and do not endorse it.</p>
<details class="fold"><summary data-i18n="aboutSrcTitle">Sources and licences</summary><div><p><span data-i18n="aboutSrcFimea">Shortages: Finnish Medicines Agency Fimea, open data, licensed CC BY 4.0.</span> <a href="https://fimea.fi/en/about_us/open-data" data-fimea="data" data-i18n="aboutSrcFimeaLink">Fimea open data and licence</a></p>
<p><span data-i18n="aboutSrcEma">EU list of critical medicines: European Medicines Agency (EMA) and the Heads of Medicines Agencies. EMA is the source of the list.</span> <a href="https://www.ema.europa.eu/en/human-regulatory-overview/post-authorisation/medicine-shortages-availability-issues/availability-medicines-during-crises/union-list-critical-medicines" data-i18n="aboutSrcEmaLink">EMA Union list of critical medicines</a></p>
<p><span data-i18n="aboutSrcEmaReuse">EMA says that reuse of its content needs an acknowledgement of EMA as the source. This is separate from the Fimea CC BY 4.0 licence.</span> <a href="https://www.ema.europa.eu/en/about-us/about-website/legal-notice" data-i18n="aboutSrcEmaNoticeLink">EMA legal notice</a></p>
<p data-i18n="aboutSrcChanged">We selected, joined and changed the data. Neither Fimea nor EMA endorses the result.</p><p data-i18n="aboutSrcTimes">Source times show when files were last changed. The publishers give no release times.</p><p data-i18n="aboutSrcArchive">Older history comes from Internet Archive captures.</p></div></details>
<details class="fold"><summary data-i18n="aboutShowsTitle">What the data shows</summary><div><ul class="steps"><li data-i18n="aboutShows1">Packages that companies report as short, with the start date and the company’s estimated end date.</li><li data-i18n="aboutShows2">A label for each package. It uses another package in the same Fimea substitution group that the register lists as on the market, that the register does not flag as short, and that is not in the current shortage file.</li><li><span data-i18n="aboutShows3">Shortage Radar matches Fimea package notices to entries on the EMA Union list of critical medicines.</span> <a href="critical-methods.html" data-i18n="aboutShowsMatchLink">How the match works</a></li><li data-i18n="aboutShows4">How the list changes over time.</li></ul></div></details>
<h3 data-i18n="aboutLimTitle">Limits</h3><ul class="steps"><li data-i18n="aboutLim1">Companies report shortages. A report can be late or wrong.</li><li data-i18n="aboutLim2">The list does not show stock. A pharmacy may have a package that the list shows as short.</li><li data-i18n="aboutLim3">A package that leaves the list is not proof that supply is back.</li><li data-i18n="aboutLim4">Older history has gaps. Dates are capture dates.</li><li data-i18n="aboutLim5">An alternative on this site is another package that meets that rule. Being listed does not mean a pharmacy has it. Ask a pharmacist or doctor before you take a different package or medicine.</li></ul></section>
<section id="what-to-do" aria-labelledby="h-what-to-do"><h2 id="h-what-to-do" data-i18n="pathAdvice">What to do if your medicine is short</h2><p data-i18n="doIntro">These steps are general information. They are not medical advice.</p>
<ul class="steps"><li data-i18n="doCheck">Check the package. The list shows single packages, so compare the strength and pack size with your box.</li><li data-i18n="doAsk">Ask your pharmacy. A pharmacist can check what is available, order it, or suggest another package.</li><li data-i18n="doSubst">Another package may be possible. If your medicine is in a substitution group, your pharmacy can offer an interchangeable one. You or your doctor can decide against a change.</li><li data-i18n="doDoctor">Do not stop or change your medicine on your own. If your pharmacy cannot help, contact your doctor, who can prescribe another medicine.</li><li data-i18n="doUrgent">If you feel unwell, contact health care. In an emergency, call 112.</li></ul></section>
<section id="substitution" aria-labelledby="h-subst"><h2 id="h-subst" data-i18n="substTitle">Substitution groups</h2><p data-i18n="aboutGroup">Fimea keeps a list of interchangeable medicines with the same active substance and strength and a similar form. A pharmacy can change a medicine to an interchangeable one and tell you which packages are available; you or your doctor can decide against a change. A group does not guarantee that every package fits you.</p><p><a id="about-group-link" href="https://fimea.fi/en/marketing_authorisations/interchangeable_medicinal_products" data-fimea="group" data-i18n="aboutGroupLink">Fimea’s interchangeable medicines</a></p><p><span data-i18n="fimeaSearchText">To check a package in the source, use Fimea’s own search.</span> <a href="https://fimea.fi/en/databases_and_registers/shortages" data-fimea="search" data-i18n="moreInfoLink">Fimea’s shortage search</a></p></section>
<section id="impact" aria-labelledby="h-impact"><h2 id="h-impact" data-i18n="impactTitle">What the impact label means</h2><p data-i18n="impactAbout">Each shortage gets one label. It says whether our check found another interchangeable package in the data. The check uses Fimea’s substitution groups, its basic register and the shortage list. A package meets the check when the register marks it as on the market and not short, and it is not on the shortage list.</p>
<ul class="ab-terms"><li data-i18n="aboutImpact_substitute">Interchangeable package found in the data: another package in the same substitution group meets the check. The register marks it as on the market and not short, and it is not on the shortage list. The register does not show stock. Ask your pharmacy if one is in stock.</li>
<li data-i18n="aboutImpact_critical">No interchangeable package found in the data: the package has a substitution group, but no other package in it meets the check (on the market and not short in the register, and not on the shortage list). This does not mean that there is no treatment. Talk to your pharmacist or doctor before your medicine runs out.</li>
<li data-i18n="aboutImpact_nogroup">No substitution group: the data shows no substitution group for the package. This is common for hospital medicines and medicines from one company. Ask your pharmacist or prescriber what options are possible.</li>
<li data-i18n="aboutImpact_vet">Veterinary medicines: substitution groups are for human medicines. They are counted apart.</li></ul>
<h3 data-i18n="impactCaveatsTitle">Limits of the label</h3>
<ul class="steps"><li data-i18n="impactCaveat1">“On the market” means that the register lists the package as marketed in Finland. It is not a stock check. Your pharmacy may not have it today.</li><li data-i18n="impactCaveatRule">One rule decides what an available alternative is, both for today’s labels and for the history of groups newly without an interchangeable package in the data: another package of the same group that is not on the shortage list and is on the market by its market dates. For today, the register’s own flags must agree: marked as marketed and not marked short. The register has no earlier flags, so earlier captures use the market dates; a package with no entry date is read by today’s market flag.</li><li data-i18n="impactCaveat2">A substitute can also be short in your area, or run out when many people need it at once.</li><li data-i18n="impactCaveat3">If the check finds no interchangeable package, ask your pharmacist or prescriber what options are possible. Your pharmacist can tell you if you need a new prescription.</li><li data-i18n="impactCaveat4">The label is information, not medical advice. Ask a pharmacist or doctor about your medicines.</li></ul></section>
<section id="how" aria-labelledby="h-how"><h2 id="h-how" data-i18n="howTitle2">How the data works</h2><h3 data-i18n="aboutSourceTitle">Where the data comes from</h3><p data-i18n="aboutSource">The list comes from Fimea, the Finnish Medicines Agency, which publishes it as open data. The archive checks Fimea’s file every day. {ARCHIVE_NOTE}</p><p data-i18n="howUpdate">A scheduled job checks Fimea’s file four times a day and saves a dated copy when it changes. The site is rebuilt from these copies every day.</p><h3 data-i18n="aboutRecordTitle">What one record is</h3><p data-i18n="aboutRecord">One record is one medicine package. The company that holds the marketing authorisation reported it to Fimea. A medicine can have several packages, so the counts are records, not medicines.</p><h3 data-i18n="ledgerTitle">Daily ledger</h3><p data-i18n="ledgerText">Once a day the archive adds rows to a ledger: one row for each package on Fimea’s list, with its VNR, substitution group, impact label, number of alternatives, the date of the register used, and a SHA-256 fingerprint of each source file. Rows are only added, never changed. The first check of a day writes that day. Later checks on the same day add nothing. The ledger records what the files said on that day, so it does not depend on a later register. A day without rows was not recorded. There is one file for each month: data/ledger/YYYY-MM.jsonl.</p><p><a href="https://github.com/AlejandroRenalias/shortage-radar/tree/main/data/ledger" data-i18n="ledgerLink">Open the ledger files</a></p></section>
<section id="limits" aria-labelledby="h-limits"><h2 id="h-limits" data-i18n="limitsTitle">What the data cannot tell you</h2><ul class="steps"><li data-i18n="limitsUnlisted">Shortages of parallel-distributed and veterinary medicines do not have to be reported to Fimea, so the list can miss them. A product without a VNR number is not on the list.</li><li data-i18n="limitsSuspected">A suspected shortage, one that no company has reported, can be missing from this data. Fimea’s own search can mark a medicine “epävarma saatavuus” (uncertain availability). This mark is not in the open data, so this site does not have it.</li><li data-i18n="limitsEndDate">Fimea removes a notice from its website and open data automatically after the estimated end date. Leaving the list does not prove that supply is back.</li></ul><p data-i18n="aboutLimits">The history from before this site started saving the file comes from the Internet Archive and has gaps. Dates in the history are capture dates, not exact event dates. When two captures are more than 14 days apart, nothing is known about the days between them: a notice listed on both sides is shown as “Not observed between” those dates, not as listed throughout.</p><p><strong data-i18n="noticeTitle">Not medical advice.</strong> <span data-i18n="aboutAdvice">This site does not tell you what to take or whether a medicine is available. Ask a pharmacist or doctor about your medicines.</span></p></section>
<section id="downloads" aria-labelledby="h-downloads"><h2 id="h-downloads" data-i18n="downloadsTitle">Downloads</h2><p><span data-i18n="downloadsText">Free to reuse under </span><a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a><span data-i18n="downloadsTextRest">: name the Finnish Medicines Agency Fimea and the source files, link the licence, and say if you changed the data.</span></p><ul class="links"><li><a href="data.html" data-i18n="dlDictionary">All downloads and what each field means</a></li><li><a href="shortages.csv" data-i18n="dlCsv">Current shortages as a table (CSV)</a></li><li><a href="data.json" data-i18n="dlJson">Full data with event history (JSON)</a></li><li><a href="feed.xml" data-i18n="dlFeedEn">Changes of the last 14 days, English (Atom feed)</a></li><li><a href="feed-fi.xml" data-i18n="dlFeedFi">Changes of the last 14 days, Finnish (Atom feed)</a></li></ul></section>
<section id="cite" aria-labelledby="h-cite"><h2 id="h-cite" data-i18n="citeTitle">Cite this site</h2><p id="citation" class="pg-cite"></p><button type="button" class="btn" id="copy-cite" data-i18n="copyCite">Copy citation</button> <span id="copy-status" role="status"></span><p data-i18n="aboutCite">Fimea’s data is licensed under CC BY 4.0. This site selects, joins and transforms it.</p></section>
<section id="privacy" aria-labelledby="h-privacy"><h2 id="h-privacy" data-i18n="privacyTitle">Privacy</h2><p data-i18n="privacyText">The site code adds no tracking, analytics, ads or cookies. The main address, shortage-radar.pages.dev, is hosted on Cloudflare Pages, and a copy is on GitHub Pages. So Cloudflare (main address) or GitHub (copy) receives the usual technical data of each page request, such as your IP address. On the main address, Cloudflare also adds a visit counter, Cloudflare Web Analytics. It counts visits, for example the pages viewed. Cloudflare states that it uses no cookies or other browser storage to count visits and collects no personal data of visitors. The copy on GitHub Pages has no such counter. On the main address, your browser may send Cloudflare technical reports about failed requests. Your language choice and the list of packages you follow are stored in your browser. If you follow packages, your browser asks the site host for public package data files based on that list. A search link that you open or reload contains the search text, so the host receives it.</p></section>
<section id="licence" aria-labelledby="h-licence"><h2 id="h-licence" data-i18n="licenceTitle">Licence</h2><p data-i18n="licenceText">Code: MIT licence. Data: Fimea, CC BY 4.0, selected, joined and transformed by this site. Fonts: Literata and Figtree, SIL Open Font License.</p><p><a href="https://github.com/AlejandroRenalias/shortage-radar" data-i18n="aboutGithub">Code, data files and method on GitHub</a></p></section>
<section id="feedback" aria-labelledby="h-feedback"><a id="report"></a><h2 id="h-feedback" data-i18n="feedbackTitle">Feedback</h2><p data-i18n="feedbackText">Did you find an error? Open a report on GitHub. You need a GitHub account. The form asks for the page link, what is wrong and a source.</p><p data-i18n="feedbackPublic">Reports are public. Do not write personal or health details.</p><p><a class="btn" href="https://github.com/AlejandroRenalias/shortage-radar/issues/new?template=data-problem.yml" data-i18n="feedbackLink">Report an error on GitHub</a></p></section>
</div></div>
<div class="wrap">{load_error()}</div>'''


def not_found(prefix):
    return f'''<div class="wrap page-head narrow"><h1 data-i18n="nfPageTitle">Page not found</h1><p class="lead" data-i18n="nfPageText">The page you requested could not be found. Try the shortage list, or go back to the start.</p>
<p><a class="btn" href="{prefix}shortages.html" data-i18n="nfSearch">Search the shortage list</a> <a class="btn-quiet" href="{prefix}index.html" data-i18n="navHome">Home</a></p></div>'''


def render_pages(count, impact=None, critical=None, soon=0, as_of=''):
    """Return {file name: html} for every page; `count` is the number of shortages that have started and `soon` the number
    expected within two weeks, shown in the home headline,
    and `impact` the counts by impact level ({'substitute': n, ...}) for the triage on the home page."""
    out = {}
    for key, meta in PAGES.items():
        if meta.get('own'):
            continue
        body = {'index': patient_home, 'professionals': lambda: home(count, impact, soon, as_of), 'shortages': shortages, 'trends': trends, 'about': about, 'medicine': medicine, 'group': group, 'substance': substance, 'my': my, 'research': research, 'map': medicine_map, 'stress': stress, 'briefing': briefing, 'gone': gone, 'medicines': medicines}[key]()
        meta = dict(meta, script=meta.get('script') or {'index': 'patient.js', 'professionals': 'home.js'}.get(key, f'{key}.js'))
        out[meta['file']] = document(key, body, meta=meta)
    # The 404 page is served at any depth, so its addresses are absolute. SITE_PATH is the folder the site is served from:
    # the root on Cloudflare Pages; the GitHub Pages workflow sets /shortage-radar/.
    prefix = os.environ.get('SITE_PATH') or '/'
    nf = {'file': '404.html', 'title': 'Page not found | Shortage Radar', 'description': 'The page you requested could not be found.', 'form_action': "'none'", 'script': 'common.js'}
    out['404.html'] = document('404', not_found(prefix), prefix, nf)
    if critical:
        from critical_pages import render_critical  # imported here: that module imports this one
        out.update(render_critical(critical))
    return out
