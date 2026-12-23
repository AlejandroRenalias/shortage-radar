"""Audit the built Finnish medicine pages. Run after fetch_register.py and build.py.

Read the rendered HTML, never regenerate it as the expected answer. Count one comparison
per displayed field, sentence or link, separately from cross-checks between sources.
Notification and observation dates are source facts only on these static pages.
"""
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timedelta
from html import unescape
import json
import re
import xml.etree.ElementTree as ET

import build
import pack_size
from packs import strength_label
from periods import first_key, notice_key
from pilot_list import PILOT, INDEX_FILE, path
from pilot_pages import fi_key, medicine_notices, register_identities, Withhold
from removed import removed_index
from research import substance_words
from site_url import SITE_URL, page_url
from source_age import HELSINKI, stale_reasons

VNR = 'NordicArticleNumber'


def fi(day):
    d = date.fromisoformat(day)
    return f'{d.day}.{d.month}.{d.year}'


def text(node):
    return ' '.join(''.join(node.itertext()).split()) if node is not None else None


def main_element(html):
    # The generated main is an XML fragment apart from these two HTML constructs.
    fragment = re.search(r'<main\b.*?</main>', html, re.S)
    if not fragment:
        raise ValueError('missing main')
    return ET.fromstring(fragment.group().replace(' data-nosnippet>', ' data-nosnippet="">').replace('<wbr>', '<wbr/>'))


class Audit:
    def __init__(self):
        self.counts = Counter()
        self.errors = []

    def check(self, file, field, shown, expected, kind='HTML'):
        self.counts[kind] += 1
        if shown != expected:
            if isinstance(shown, Counter) and isinstance(expected, Counter):
                shown, expected = shown - expected, expected - shown
            elif isinstance(shown, set) and isinstance(expected, set):
                shown, expected = sorted(shown - expected), sorted(expected - shown)
            self.errors.append(f'{file}: {field}: found {shown!r}, expected {expected!r}')


def check_head(audit, file, html, entry=None):
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    audit.check(file, 'JSON-LD blocks', len(blocks), 1, 'structure')
    if not blocks:
        return
    data = json.loads(blocks[0])
    name = entry['name'] if entry else None
    expected = {
        '@context': 'https://schema.org', '@type': 'MedicalWebPage' if entry else 'CollectionPage',
        'url': page_url(file), 'inLanguage': 'fi',
        'isPartOf': {'@type': 'WebSite', 'name': 'Saatavuustutka', 'url': SITE_URL},
        'publisher': {'@type': 'Organization', 'name': 'Saatavuustutka', 'url': SITE_URL},
    }
    if entry:
        expected.update(name=f'{name}: saatavuus ja toimitushäiriöt | Saatavuustutka',
                        description=f'{name} ({entry["substance"]}), saatavuus ja toimitushäiriöt: mitä Fimean saatavuushäiriölistan aineisto kertoo, '
                                    'minkä päivän aineistosta on kyse ja linkki Fimean lähteeseen.',
                        about={'@type': 'Drug', 'name': name, 'activeIngredient': entry['substance']})
    else:
        expected.update(name='Lääkkeiden saatavuus ja toimitushäiriöt: lääkesivut A–Ö | Saatavuustutka',
                        description='Lääkesivut A–Ö: hae lääkkeen nimellä, mitä Fimean saatavuushäiriölistan aineisto kertoo lääkkeen saatavuudesta ja toimitushäiriöistä, ja avaa lääkkeen sivu.',
                        hasPart=[{'@type': 'MedicalWebPage', 'url': page_url(path(m)), 'name': m['name']} for m in ordered()])
    # Exact fields also reject new status, date, offer or stock properties.
    def compare(key, actual, wanted):
        if isinstance(wanted, dict) and isinstance(actual, dict):
            for k in sorted(actual.keys() | wanted.keys()):
                if k in wanted:
                    compare(f'{key}.{k}', actual.get(k), wanted[k])
                else:
                    audit.check(file, f'{key}.{k}', actual[k], '<absent>', 'structure')
        elif isinstance(wanted, list) and isinstance(actual, list):
            audit.check(file, key + ' length', len(actual), len(wanted), 'structure')
            for i, (a, b) in enumerate(zip(actual, wanted)):
                compare(f'{key}[{i}]', a, b)
        else:
            audit.check(file, key, actual, wanted, 'JSON-LD')
    for field, pattern, key in [
        ('title', r'<title>(.*?)</title>', 'name'),
        ('description', r'<meta name="description" content="([^"]*)">', 'description'),
        ('og:title', r'<meta property="og:title" content="([^"]*)">', 'name'),
        ('og:description', r'<meta property="og:description" content="([^"]*)">', 'description'),
    ]:
        audit.check(file, field, [unescape(value) for value in re.findall(pattern, html)], [expected[key]])
    compare('JSON-LD', data, expected)


def ordered():
    return sorted(PILOT, key=lambda m: (fi_key(m['name']), m['slug']))


def check_index(audit, html):
    check_head(audit, INDEX_FILE, html)
    links = main_element(html).findall('.//section/ul/li/a')
    audit.check(INDEX_FILE, 'link count', len(links), len(PILOT), 'structure')
    for i, (link, m) in enumerate(zip(links, ordered()), 1):
        audit.check(INDEX_FILE, f'link {i} name', text(link), m['name'])
        audit.check(INDEX_FILE, f'link {i} address', link.get('href'), path(m))


def soon(e, day):
    return e['Valid'] == 'E' or e['UnavailableFrom'] > day


def fields(dl):
    return [(text(dt), text(dd)) for dt, dd in zip(dl.iter('dt'), dl.iter('dd'), strict=True)]


def last_date(e):
    """(label, date) of the last date in the row of a notice: the estimated end, or the date of leaving the market when the first day after that end is already without the package."""
    gone = e.get('market_exit')
    if gone and (e['market_left'] or date.fromisoformat(e['EndingDate']) + timedelta(days=1) >= date.fromisoformat(gone)):
        return 'Poistui kaupasta' if e['market_left'] else 'Poistuu kaupasta', gone
    return 'Yrityksen arvioima päättymispäivä', e['EndingDate']


def check_panel(audit, file, panel, notices, day):
    details, *dates = panel.findall('dl')
    e = notices[0]
    v = e[VNR]
    strength = strength_label(e['strength'], 'fi')
    pack = ' '.join(e['pack_label']['fi'].split())
    label = strength if strength.lower() == pack.lower() else f'{strength}, {pack}'
    title = f"{e['name']} {label}"
    audit.check(file, f'{v} package heading', text(panel.find('h2')), title)
    expected = [('Vahvuus:', strength), ('Lääkemuoto:', e['form'].strip()), ('Pakkauskoko:', pack),
                ('Vaikuttava aine:', e['substances']), ('VNR:', v)]
    actual = fields(details)
    audit.check(file, f'{v} package rows', len(actual), len(expected), 'structure')
    for row, wanted in zip(actual, expected):
        audit.check(file, f'{v} {wanted[0]}', row, wanted)
    link = panel.find('.//a')
    audit.check(file, f'{v} link', link.get('href'), f'../medicine.html?vnr={v}')
    audit.check(file, f'{v} link text', text(link), f'Pakkaussivu: {title} (VNR {v})')

    marks = [p for p in panel.findall("p") if "grp-mark" in p.get("class", "").split()]
    audit.check(file, f'{v} status count', len(marks), len(notices), 'structure')
    audit.check(file, f'{v} date groups', len(dates), len(notices), 'structure')
    # Compare complete notices, so two companies cannot silently trade dates.
    expected_rows = []
    notes = []
    for notice in notices:
        future = soon(notice, day)
        status = 'Ilmoitettu alkavaksi' if future else 'Ilmoitettu häiriö'
        start = 'Arvioitu alkamispäivä:' if future else 'Ilmoitettu alkamispäivä:'
        label, last = last_date(notice)
        expected_rows.append((status, ('Yritys:', notice['Company'].strip()), (start, fi(notice['UnavailableFrom'])),
                              (label + ':', fi(last))))
        if future and notice['UnavailableFrom'] < day:
            notes.append('Ilmoitettu alkamispäivä on ohi')
        if notice['EndingDate'] < day and last == notice['EndingDate']:
            notes.append('Arviopäivä on ohi')
    actual_rows = [(text(mark), *fields(dl)) for mark, dl in zip(marks, dates)]
    for i, (row, wanted) in enumerate(zip(sorted(actual_rows), sorted(expected_rows)), 1):
        for key, value, source in zip(('status', 'company', 'start', 'estimated end'), row, wanted, strict=True):
            audit.check(file, f'{v} notice {i} {key}', value, source)
    audit.check(file, f'{v} overdue dates', sorted(text(p) for p in panel.findall('p[@class="note"]')), sorted(notes), 'structure')


def check_page(audit, entry, html, current, removed, identities, day, warnings):
    file = path(entry)
    main = main_element(html)
    try:
        mine, past, unknown = medicine_notices(entry, current + removed, identities)
    except Withhold as error:
        audit.errors.append(f'{file}: cannot verify notices: {error}')
        return
    check_head(audit, file, html, entry)
    name = entry['name']
    audit.check(file, 'heading', text(main.find('.//h1')), f'{name} ja Fimean saatavuus\u00adhäiriölista')
    audit.check(file, 'ingredient', text(main.find('.//h1/../p')), 'Vaikuttava aine: ' + entry['substance'])
    audit.check(file, 'capture', text(main.find('.//p[@class="data-date"]')), 'Aineiston päivä (tilannekuva): ' + fi(day))
    banner = re.search(r'<p id="stale-text">(.*?)</p>', html)
    audit.check(file, 'source dates', re.findall(r'\d+\.\d+\.\d{4}', banner[1]) if banner else None, warnings, 'structure')
    packages = defaultdict(list)
    for e in mine:
        packages[e[VNR]].append(e)
    prefix = f'Fimean {fi(day)} päivätyllä saatavuushäiriölistalla '
    if mine:
        count = len(packages)
        future = 'tulevasta ' if not unknown and all(soon(e, day) for e in mine) else ''
        ending = '.' if unknown else f': {count} {"pakkaus" if count == 1 else "pakkausta"}.'
        summary = f'on ilmoitus lääkkeen {name} {future}saatavuushäiriöstä{ending}'
    else:
        summary = f'ei ole ilmoitusta lääkkeestä {name}.'
    if not mine:
        scope = f'Sivu koskee vain kauppanimeä {name}. Muiden kauppanimien mahdolliset saatavuushäiriöilmoitukset eivät näy tällä sivulla.'
        audit.check(file, 'scope', text(main.find('.//p[@class="note"]')), scope)
    passed = any(e['Valid'] == 'E' and e['UnavailableFrom'] < day for e in mine)
    audit.check(file, 'past start warning', 'Aineisto ei vahvista, että häiriö on alkanut.' in text(main), passed, 'structure')
    audit.check(file, 'summary', text(main.find('.//p[@class="grp-summary"]')), prefix + summary)
    panels = main.findall('.//section[@class="panel"]')
    seen = []
    for panel in panels:
        if panel.find('dl') is None:
            continue
        v = text(panel.find('.//dt[.="VNR:"]/../dd'))
        seen.append(v)
        if v in packages:
            check_panel(audit, file, panel, packages[v], day)
    audit.check(file, 'current VNRs', Counter(seen), Counter(packages.keys()), 'structure')
    links = main.findall('.//section[@class="panel"]/ul/li/a')
    archive = [] if mine else past
    expected_dates = [fi(day)] * 2 + [fi(shown) for e in mine for shown in (e['UnavailableFrom'], last_date(e)[1])]
    audit.check(file, 'visible dates', Counter(re.findall(r'\d+\.\d+\.\d{4}|\d{4}-\d{2}-\d{2}', text(main))), Counter(expected_dates), 'structure')
    expected_vnrs = list(packages) * 2 + [e[VNR] for e in archive]
    audit.check(file, 'visible VNRs', Counter(re.findall(r'(?<!\d)\d{6}(?!\d)', text(main))), Counter(expected_vnrs), 'structure')
    audit.check(file, 'archive length', len(links), len(archive), 'structure')
    for link, e in zip(links, archive):
        v = e[VNR]
        strength = strength_label(e.get('strength'), 'fi')
        pack = e.get('pack_label', {}).get('fi', '')
        parts = [strength] if strength.casefold() == pack.casefold() else [strength, pack]
        label = ', '.join(filter(None, parts))
        audit.check(file, f'{v} archive address', link.get('href'), f'../medicine.html?vnr={v}')
        audit.check(file, f'{v} archive label', text(link), f'Katso arkistosivu: {name} {label} (VNR {v})')
    audit.counts['listed' if mine else 'absent'] += 1
    audit.counts['packages'] += len(packages)
    audit.counts['notices'] += len(mine)
    audit.counts['upcoming'] += sum(soon(e, day) for e in mine)
    audit.counts['archive links'] += len(archive)
    return set(packages) | {e[VNR] for e in archive}


def substances(names):
    """The substances of a register text without salt and water of crystallisation (research.substance_words). The page's heading names the substance of
    the trade name, and packs of one name can hold different salts of it (Imigran tablets "Sumatriptan", injection "Sumatriptan succinate"). The
    exact text of each pack is checked in the pack's own row."""
    return sorted(substance_words((names or '').split(',')))


def audit_site(site):
    audit = Audit()
    current, removed, data = [json.loads((site / f'{key}.json').read_text(encoding='utf-8')) for key in ('current', 'removed', 'data')]
    day = data['snapshot_date']
    built = datetime.fromisoformat(data['generated_at']).astimezone(HELSINKI).date()
    warnings = [fi(r['date']) for r in stale_reasons(data['source_metadata'], built)]
    for file, index in [('current.json', current), ('removed.json', removed)]:
        for field in ('snapshot_date', 'generated_at'):
            audit.check(file, field, index[field], data[field], 'source')
    snapshots, _ = build.load_snapshots()
    audit.check('data.json', 'latest capture', day, snapshots[-1][0], 'source')
    periods, _ = build.events(snapshots)
    history = {(first_key(e), e['first_seen']): e for e in periods}
    audit.check('data.json', 'periods vs captures', Counter((first_key(e), e['first_seen']) for e in data['events']),
                Counter(history.keys()), 'source')
    latest = {notice_key(e): e for e in data['events'] if not e['removed_on']}
    previous = {e[VNR]: e for e in removed_index(data['events'])}
    audit.check('current.json', 'notice keys', Counter(map(notice_key, current['events'])), Counter(latest.keys()), 'source')
    audit.check('removed.json', 'archive VNRs', Counter(e[VNR] for e in removed['events']), Counter(previous.keys()), 'source')
    register = build.ROOT / 'data/source/register.xml'
    identities = register_identities(register)
    details = {}
    products = build.register(register, {e[VNR] for e in data['events']}, details=details, day=built.isoformat())
    release = pack_size.load(built.isoformat())
    # Between two price periods no saved release may cover the day. The build then uses none and says so; with nothing to compare, the audit checks that.
    audit.check('data.json', 'Kanta version', data['source_metadata']['kanta']['version'], release.version if release.ok else None, 'source')
    if release.ok:
        with (build.ROOT / f'data/kanta/extract/{release.version}.csv').open(encoding='utf-8') as f:
            extract = {r['vnr']: (r['substitution_group'], r['substitution_code']) for r in csv.DictReader(f)}
        extracted = release._replace(packages=extract)
    else:
        print(f'Kanta rows not compared: {release.reason}')
    audit.check('laake/', 'page files', {p.name for p in (site / 'laake').glob('*.html')},
                {m['slug'] + '.html' for m in PILOT}, 'structure')
    pages = {}
    for entry in PILOT:
        file = path(entry)
        try:
            numbers = check_page(audit, entry, (site / file).read_text(encoding='utf-8'), current['events'], removed['events'], identities, day, warnings)
            for v in numbers or ():
                pages[v] = file
                product = products.get(v, {})
                for field in ('name', 'atc'):
                    audit.check(file, f'{v} register {field}', product.get(field), entry[field], 'source')
                audit.check(file, f'{v} register substance', *map(substances, (product.get('substances'), entry['substance'])), 'source')
                if not release.ok:
                    continue
                code = pack_size._entry(extracted, product, v)
                audit.check(file, f'{v} Kanta extract', code, pack_size._entry(release, product, v), 'source')
                audit.counts['Kanta matched' if code else 'Kanta missing'] += 1
                if not code:
                    print(f'{file}: {v} has no Kanta row in {release.version}')
        except (OSError, ValueError, ET.ParseError, AttributeError, KeyError) as error:
            audit.errors.append(f'{file}: unreadable page or field: {error}')
    try:
        check_index(audit, (site / INDEX_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError, ET.ParseError) as error:
        audit.errors.append(f'{INDEX_FILE}: unreadable page: {error}')
    for e in current['events'] + removed['events']:
        v = e[VNR]
        if v not in pages:
            continue
        old = bool(e['removed_on'])
        source = previous.get(v, {}) if old else latest.get(notice_key(e), {})
        keys = ['name', 'atc', 'strength', 'form', 'pack_label', 'substances', 'first_seen', 'last_seen', 'removed_on', 'Company']
        if not old:
            keys.extend(('Valid', 'UnavailableFrom', 'EndingDate', 'DateOfTheNotification', 'market_exit', 'market_left'))
            state, gone = details.get(v, {}).get('exit') or (None, '')
            audit.check(pages[v], f'{v} register date of leaving the market', (e.get('market_exit'), e.get('market_left')), (gone, state == 'left') if state else (None, None), 'source')
        for key in keys:
            audit.check(pages[v], f'{v} {key} vs data.json', e.get(key), source.get(key), 'source')
        for key in ('strength', 'form', 'pack_label', 'substances'):
            audit.check(pages[v], f'{v} register {key}', e.get(key), products.get(v, {}).get(key), 'source')
    for e in data['events']:
        v = e[VNR]
        if v in pages:
            saved = history.get((first_key(e), e['first_seen']), {})
            for key in ('Valid', 'UnavailableFrom', 'EndingDate', 'DateOfTheNotification', 'first_seen', 'last_seen', 'removed_on'):
                audit.check(pages[v], f'{v} {key} vs captures', e[key], saved.get(key), 'source')
    return audit


if __name__ == '__main__':
    result = audit_site(build.ROOT / 'site')
    for error in result.errors:
        print(error)
    print(f"{len(PILOT)} medicine pages and index: {result.counts['HTML'] + result.counts['JSON-LD']} statements")
    print(dict(result.counts))
    print(f'{len(result.errors)} mismatches')
    raise SystemExit(bool(result.errors))
