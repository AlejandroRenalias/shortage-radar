"""data.html: every published download, what one row is, and the meaning of every field (data_dictionary.py)."""
import json
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timedelta
from html import escape
from zoneinfo import ZoneInfo

import data_dictionary as d
import kanta
from gaps import MAX_GAP_DAYS
from changes import date_text
from critical_copy import bi
from pages import document

REPO = 'https://github.com/AlejandroRenalias/shortage-radar'
RAW = 'https://raw.githubusercontent.com/AlejandroRenalias/shortage-radar/main/data/'
META = {'file': 'data.html', 'title': 'Data for researchers | Shortage Radar',
        'description': 'Every download of Shortage Radar, what one row is, and what every field means.', 'form_action': "'none'", 'script': 'common.js'}


def tx(en, fi):
    """Plain text in both languages."""
    return bi(escape(en), escape(fi))


def day(value):
    return tx(date_text(value, 'en'), date_text(value, 'fi'))


def continuous_since(days):
    """The first capture day from which there is a capture for every day up to the latest one."""
    first = date.fromisoformat(days[-1])
    seen = set(days)
    while (first - timedelta(days=1)).isoformat() in seen:
        first -= timedelta(days=1)
    return first.isoformat()


def _version(entry):
    return tuple(int(x) for x in entry['version'].split('.'))


def without_vnr(root, entry):
    """How many packages of the saved original of a Kela release have no VNR, and so are left out of the extract; None when the file cannot be read."""
    try:
        with zipfile.ZipFile(root / 'data/kanta' / entry['file']) as archive:
            members = [i for i in archive.infolist() if i.filename.lower().endswith('.xml')]
            packages = ET.fromstring(archive.read(members[0])).findall(kanta.NS + 'Laakepakkaus')
        return sum(kanta.text(p, 'Yksilointitiedot/TunnuksenTyyppi') != '1' for p in packages)
    except Exception:
        return None


def kanta_facts(root, today):
    """The saved Kela releases that matter: `current` is the highest that covers `today` (as scripts/pack_size.py chooses it), `newest` the highest saved."""
    manifest = root / 'data/kanta/manifest.json'
    releases = [e for e in json.loads(manifest.read_text(encoding='utf-8')) if e.get('status') == 'ok'] if manifest.exists() else []
    if not releases:
        return None
    covering = [e for e in releases if e['valid_from'] <= today <= e['valid_to']]
    current = max(covering, key=_version) if covering else None
    return {'current': current, 'newest': max(releases, key=_version), 'without_vnr': without_vnr(root, current) if current else None}


def facts(root, capture_days, today=None):
    """The dates of the current files, read from the files themselves. `capture_days` are the days of every capture, oldest first.
    `today` (default: today in Helsinki, as the build reads it) decides which Kela release is the current one."""
    ledger = sorted((root / 'data/ledger').glob('????-??.jsonl'))
    counts = sorted((root / 'data/ledger/counts').glob('????-??-??.jsonl'))
    today = today or datetime.now(ZoneInfo('Europe/Helsinki')).date().isoformat()
    return {'snapshot': capture_days[-1], 'start': capture_days[0], 'continuous': continuous_since(capture_days),
            'ledger': max(json.loads(line)['date'] for line in ledger[-1].read_text(encoding='utf-8').splitlines() if line) if ledger else None,
            'counts': counts[-1].stem if counts else None, 'kanta': kanta_facts(root, today)}


def _field(f):
    kind = tx(*d.KINDS[f.kind]) + (f' <span class="dd-values">{escape(f.values)}</span>' if f.values else '')
    blank = '' if f.blank == d.FILLED else f'<span class="dd-blank">{tx(*f.blank)}</span>'
    return f'<div class="dd-field"><dt><code>{escape(f.name)}</code><span class="dd-kind">{kind}</span></dt><dd>{tx(*f.meaning)}{blank}</dd></div>'


def _fields(fields):
    return (f'<details class="fold dd-fold"><summary>{tx(f"All fields ({len(fields)})", f"Kaikki kentät ({len(fields)})")}</summary>'
            f'<dl class="dd-fields">{"".join(map(_field, fields))}</dl></details>')


FIMEA_RAW = ('Finnish Medicines Agency Fimea, CC BY 4.0. Name Fimea and link the licence. The files of the daily archive are saved as Fimea published them; imported older captures have a normalised header.',
             'Lääkealan turvallisuus- ja kehittämiskeskus Fimea, CC BY 4.0. Mainitse Fimea ja linkitä lisenssi. Päivittäisen arkiston tiedostot on tallennettu sellaisina kuin Fimea ne julkaisi; tuoduilla vanhemmilla tilannekuvilla on yhtenäistetty otsikkorivi.')
FIMEA = ('Finnish Medicines Agency Fimea, CC BY 4.0. Name Fimea, link the licence and say what you changed. Shortage Radar selected, joined and changed the data; Fimea does not endorse the result.',
         'Lääkealan turvallisuus- ja kehittämiskeskus Fimea, CC BY 4.0. Mainitse Fimea, linkitä lisenssi ja kerro, mitä muutit. Saatavuustutka on valinnut, yhdistänyt ja muuttanut aineistoa; Fimea ei ole hyväksynyt tulosta.')
FIMEA_KELA = ('Fimea, CC BY 4.0. Pack-size fields also: Kela (Kanta Services), CC BY 4.0. Shortage Radar selected, converted, joined and changed the data; neither Fimea nor Kela endorses the result.',
              'Fimea, CC BY 4.0. Pakkauskokokentissä lisäksi Kela (Kanta-palvelut), CC BY 4.0. Saatavuustutka on valinnut, muuntanut, yhdistänyt ja muuttanut aineistoa; Fimea tai Kela eivät ole hyväksyneet tulosta.')
EMA_FIMEA = ('EU list: European Medicines Agency (EMA). EMA is the source of the list and is named as such. Shortages and register: Fimea, CC BY 4.0. Shortage Radar selected, joined and changed the data; neither EMA nor Fimea endorses the result.',
             'EU-luettelo: Euroopan lääkevirasto (EMA). EMA on luettelon lähde, ja se mainitaan lähteenä. Häiriöt ja rekisteri: Fimea, CC BY 4.0. Saatavuustutka on valinnut, yhdistänyt ja muuttanut aineistoa; EMA tai Fimea eivät ole hyväksyneet tulosta.')
KELA = ('Source: Pharmaceutical Database, Kela (Kanta Services), CC BY 4.0; selected and converted by Shortage Radar. Kela does not endorse the result.',
        'Lähde: Lääketietokanta, Kela (Kanta-palvelut), CC BY 4.0; Saatavuustutkan valitsema ja muuntama. Kela ei ole hyväksynyt tulosta.')
EMA_NOTICE = ('Terms of use of the EU list:', 'EU-luettelon käyttöehdot:', 'https://www.ema.europa.eu/en/about-us/about-website/legal-notice', ('EMA legal notice', 'EMA:n oikeudellinen huomautus'))
ROW_EU = ('One listed package that has a candidate match to the EU list (exact; route-mismatch, where the ATC code is on the list and the ingredient check passed but the route check did not; or ingredient-mismatch), is flagged by Fimea (flag-only), or is not in the register (unmatched). Only exact is a full match, and a match is not a confirmation that the package is on the list.',
          'Yksi listalla oleva pakkaus, jolla on ehdokastäsmäys EU-luetteloon (exact; route-mismatch, jossa ATC-koodi on luettelossa ja vaikuttavan aineen tarkistus meni läpi mutta antoreitin ei; tai ingredient-mismatch), jonka Fimea on merkinnyt (flag-only) tai jota ei ole rekisterissä (unmatched). Vain exact on täysi täsmäys, eikä täsmäys vahvista, että pakkaus on luettelossa.')
ROW_ALERT = ('One item for one new shortage of an exact match: first seen in the last 30 days of captures, with a known capture before it. A notice that has not started yet can qualify. At most 100 items.',
             'Yksi kohde täsmällisen osuman uudesta häiriöstä: ensimmäinen havainto viimeisen 30 päivän tilannekuvissa, ja sitä edeltävä tilannekuva tunnetaan. Ilmoitus, joka ei ole vielä alkanut, voi kelvata. Enintään 100 kohdetta.')
# What holds for Fimea's shortage file. How notices are matched is the rule of scripts/periods.py.
FILE_NOTE = (d.REMOVAL[0] + ' Fimea’s “uncertain availability” mark is not in the open data, so this site does not have it. '
             'Fimea’s open shortage file has no notice identifier. This site compares each capture with the one before it. A row continues a notice when the VNR, reported start date, notification date and company are the same. '
             f'It also continues it when only the start date changed, the captures are at most {MAX_GAP_DAYS} days apart, and exactly one row with that VNR, notification date and company left and exactly one arrived. '
             'A notice ends when no row of the next capture continues it. A row that continues no notice starts a new one, also when the same details were listed in an earlier capture.',
             d.REMOVAL[1] + ' Fimean merkintä ”epävarma saatavuus” ei ole avoimessa datassa, joten sitä ei ole tällä sivustolla. '
             'Fimean avoimessa häiriötiedostossa ei ole ilmoituksen tunnistetta. Tämä sivusto vertaa jokaista tilannekuvaa sitä edeltävään. Rivi jatkaa ilmoitusta, kun VNR, ilmoitettu alkamispäivä, ilmoituspäivä ja yritys ovat samat. '
             f'Se jatkaa sitä myös, kun vain alkamispäivä muuttui, tilannekuvien väli on enintään {MAX_GAP_DAYS} päivää ja täsmälleen yksi saman VNR:n, ilmoituspäivän ja yrityksen rivi poistui ja täsmälleen yksi tuli. '
             'Ilmoitus päättyy, kun seuraavan tilannekuvan yksikään rivi ei jatka sitä. Rivi, joka ei jatka mitään ilmoitusta, aloittaa uuden, vaikka samat tiedot olisivat olleet aiemmassa tilannekuvassa.')
REBUILT = ('Rebuilt every day, and after each new copy of Fimea’s file.', 'Kootaan uudelleen joka päivä ja aina uuden Fimean tiedoston jälkeen.')


def sections(info):
    """(anchor, title, links, one row, updates, current file, licence, fields, extra note) for each download. A title and a note are (en, fi)."""
    capture = lambda: tx('Capture of ', 'Tilannekuva ') + day(info['snapshot'])
    kanta = info['kanta']
    latest = f"{info['snapshot']}.txt"
    out = [
        ('shortages-csv', ('Current shortages (CSV)', 'Nykyiset häiriöt (CSV)'), [('shortages.csv', 'shortages.csv')],
         ('One notice on the current list: a package (VNR) and its shortage notice.', 'Yksi nykyisen listan ilmoitus: pakkaus (VNR) ja sen häiriöilmoitus.'), REBUILT, capture(), FIMEA_KELA, d.SHORTAGES_CSV, None),
        ('data-json', ('Full data with history (JSON)', 'Koko aineisto historioineen (JSON)'), [('data.json', 'data.json')],
         ('One object. Its events list has one entry for each tracked shortage period of a package, still on the list or removed from it (removed_on). A notice that leaves the list and comes back has one entry for each period.', 'Yksi objekti. Sen events-luettelossa on yksi merkintä pakkauksen jokaisesta seuratusta häiriöjaksosta, joka on yhä listalla tai poistettu listalta (removed_on). Ilmoituksella, joka poistuu listalta ja palaa, on yksi merkintä jokaista jaksoa kohden.'),
         REBUILT, capture(), FIMEA_KELA, d.DATA_JSON, None),
        ('feeds', ('Change feeds (Atom)', 'Muutossyötteet (Atom)'), [('feed.xml', 'feed.xml (English)'), ('feed-fi.xml', 'feed-fi.xml (suomi)')],
         ('One entry for one change in the 14 days up to and including the latest capture: a package new on the list or removed from it, or a group that newly has no interchangeable package in the data. Leaving the list does not show that supply returned.',
          'Yksi merkintä yhdestä muutoksesta 14 päivän ajalta viimeisimpään tilannekuvaan asti, viimeinen tilannekuva mukaan lukien: listalle tullut tai listalta poistunut pakkaus tai ryhmä, jolle ei enää löydy vaihtokelpoista pakkausta. Listalta poistuminen ei osoita, että saatavuus on palautunut.'),
         REBUILT, capture(), FIMEA, d._ATOM, None),
        ('critical-csv', ('EU critical medicines (CSV)', 'EU:n kriittiset lääkkeet (CSV)'), [('critical.csv', 'critical.csv')],
         ROW_EU, REBUILT, capture(), EMA_FIMEA, d.CRITICAL_CSV, EMA_NOTICE),
        ('critical-json', ('EU critical medicines (JSON)', 'EU:n kriittiset lääkkeet (JSON)'), [('critical.json', 'critical.json')],
         ('One object. Its matches list has one entry for each row of the CSV file, with more fields.', 'Yksi objekti. Sen matches-luettelossa on yksi merkintä jokaista CSV-tiedoston riviä kohden, ja kenttiä on enemmän.'), REBUILT, capture(), EMA_FIMEA, d.CRITICAL_JSON, EMA_NOTICE),
        ('critical-rss', ('EU critical medicines alerts (RSS)', 'EU:n kriittisten lääkkeiden hälytykset (RSS)'), [('critical-feed.xml', 'critical-feed.xml')],
         ROW_ALERT, REBUILT, capture(), EMA_FIMEA, d._RSS, EMA_NOTICE),
        ('critical-feed', ('EU critical medicines alerts (JSON Feed)', 'EU:n kriittisten lääkkeiden hälytykset (JSON Feed)'), [('critical-feed.json', 'critical-feed.json')],
         ROW_ALERT, REBUILT, capture(), EMA_FIMEA, d.CRITICAL_FEED_JSON, EMA_NOTICE),
        ('captures', ('Dated copies of Fimea’s file', 'Päivätyt kopiot Fimean tiedostosta'),
         [(RAW + 'snapshots/' + latest, latest), (REPO + '/tree/main/data/snapshots', ('All dates on GitHub', 'Kaikki päivät GitHubissa'))],
         ('One notice, as Fimea published it. The file uses semicolons.', 'Yksi ilmoitus Fimean julkaisemassa muodossa. Erottimena on puolipiste.'),
         ('The archive checks Fimea’s file four times a day and writes a file only when the content has changed, so a day without a change can have no file. A later check of the same day can replace the day’s file. '
          'Older captures from the Internet Archive are in the imported folder: the import replaces their header line with the current one and removes a byte-order mark, so they are not byte copies of the Archive’s files.',
          'Arkisto tarkistaa Fimean tiedoston neljä kertaa päivässä ja kirjoittaa tiedoston vain, kun sisältö on muuttunut, joten päivältä, jolloin muutosta ei ollut, voi puuttua tiedosto. Saman päivän myöhempi tarkistus voi korvata päivän tiedoston. '
          'Internet Archiven vanhemmat kuvat ovat imported-kansiossa: tuonti korvaa niiden otsikkorivin nykyisellä ja poistaa tavujärjestysmerkin, joten ne eivät ole täsmälleen Archiven tiedostoja.'),
         capture(), FIMEA_RAW, d.CAPTURE, FILE_NOTE),
    ]
    if info['ledger']:
        month = info['ledger'][:7] + '.jsonl'
        out.append(('ledger', ('Daily ledger (JSON Lines)', 'Päivittäinen kirjanpito (JSON Lines)'),
                    [(RAW + 'ledger/' + month, month), (REPO + '/tree/main/data/ledger', ('All months on GitHub', 'Kaikki kuukaudet GitHubissa'))],
                    ('One package on the list on one day.', 'Yksi listalla ollut pakkaus yhtenä päivänä.'),
                    ('Rows are added once a day and never changed. A day without rows was not recorded.', 'Rivejä lisätään kerran päivässä, eikä niitä muuteta. Päivää ilman rivejä ei tallennettu.'),
                    tx('Latest day ', 'Uusin päivä ') + day(info['ledger']), FIMEA_KELA, d.LEDGER, None))
    if info['counts']:
        name = info['counts'] + '.jsonl'
        out.append(('counts', ('Daily counts (JSON Lines)', 'Päivän lukumäärät (JSON Lines)'),
                    [(RAW + 'ledger/counts/' + name, name), (REPO + '/tree/main/data/ledger/counts', ('All days on GitHub', 'Kaikki päivät GitHubissa'))],
                    ('One company, one substitution group or one unknown VNR on one day.', 'Yksi yritys, yksi vaihtokelpoisuusryhmä tai yksi tuntematon VNR yhtenä päivänä.'),
                    ('One file a day, never changed.', 'Yksi tiedosto päivässä, jota ei muuteta.'), tx('Latest day ', 'Uusin päivä ') + day(info['counts']), FIMEA, d.COUNTS, None))
    if kanta:
        shown = kanta['current'] or kanta['newest']
        name = shown['version'] + '.csv'
        period = lambda e: day(e['valid_from']) + '–' + day(e['valid_to'])
        if kanta['current']:
            current = tx(f"Release {shown['version']}, valid ", f"Julkaisu {shown['version']}, voimassa ") + period(shown) + tx('. It covers today and is the file of the link.', '. Se kattaa tämän päivän, ja linkki vie tähän tiedostoon.')
            if kanta['newest'] is not shown:
                current += tx(f" The newest saved release is {kanta['newest']['version']}, valid ", f" Uusin tallennettu julkaisu on {kanta['newest']['version']}, voimassa ") + period(kanta['newest']) + tx('. It does not cover today.', '. Se ei kata tämän päivän.')
        else:
            current = (tx('No saved release covers today. The newest saved release is ', 'Mikään tallennettu julkaisu ei kata tämän päivän. Uusin tallennettu julkaisu on ') + escape(shown['version'])
                       + tx(', valid ', ', voimassa ') + period(shown) + tx('. It is the file of the link.', '. Linkki vie tähän tiedostoon.'))
        excluded = kanta['without_vnr']
        row = ('One package that has a VNR, in one Kela release.', 'Yksi pakkaus, jolla on VNR, yhdessä Kelan julkaisussa.')
        if excluded is not None:
            row = (row[0] + f' Packages without a VNR (identifier type 0) are left out: {excluded} in release {shown["version"]}.',
                   row[1] + f' Pakkaukset ilman VNR:ää (tunnuksen tyyppi 0) jätetään pois: {excluded} julkaisussa {shown["version"]}.')
        out.append(('kanta', ('Kela price and substitution data (CSV)', 'Kelan hinta- ja substituutiotiedot (CSV)'),
                    [(RAW + 'kanta/extract/' + name, name), (REPO + '/tree/main/data/kanta', ('All releases on GitHub', 'Kaikki julkaisut GitHubissa'))],
                    row,
                    ('Saved when Kela publishes a release, usually two a month. Kela can publish a release before its period starts, so the newest file is not always the current one.',
                     'Tallennetaan, kun Kela julkaisee uuden version, yleensä kaksi kertaa kuussa. Kela voi julkaista version ennen sen voimassaolon alkua, joten uusin tiedosto ei aina ole nykyinen.'),
                    current, KELA, d.KANTA,
                    ('The releases folder holds Kela’s original ZIP files, unchanged. Their fields are described by Kela, not here. The medicine page shows list prices of prescription packages from the release of the day, and for tablets and capsules the price per tablet or capsule: the list price divided by the count of the pack, shown only when the register and the release give the same count.',
                     'releases-kansiossa ovat Kelan alkuperäiset ZIP-tiedostot muuttamattomina. Niiden kentät kuvaa Kela, ei tämä sivu. Lääkesivu näyttää reseptipakkausten listahinnat päivän julkaisusta ja tableteille ja kapseleille hinnan tablettia tai kapselia kohti: listahinta jaettuna pakkauksen lukumäärällä, vain kun rekisteri ja julkaisu antavat saman lukumäärän.',
                     'https://www.kanta.fi/en/system-developers/pharmaceutical-database', ('Kanta', 'Kanta'))))
    return out


def _link(href, label):
    return f'<a href="{href}">{tx(*label) if isinstance(label, tuple) else escape(label)}</a>'


def _section(anchor, title, links, row, updates, current, licence, fields, note):
    # A note is (en, fi), or (en, fi, address, (label en, label fi)) with a link after it.
    note_html = f'<p>{tx(*note[:2])}' + (f' <a href="{note[2]}">{tx(*note[3])}</a>' if len(note) > 2 else '') + '</p>' if note else ''
    return (f'<section class="dd-file" id="{anchor}" aria-labelledby="h-{anchor}"><h2 id="h-{anchor}">{tx(*title)}</h2>'
            f'<ul class="links dd-links">{"".join(f"<li>{_link(*x)}</li>" for x in links)}</ul>'
            f'<dl class="dd-facts"><div><dt>{tx("One row", "Yksi rivi")}</dt><dd>{tx(*row)}</dd></div>'
            f'<div><dt>{tx("Updates", "Päivitys")}</dt><dd>{tx(*updates)}</dd></div>'
            f'<div><dt>{tx("Current file", "Nykyinen tiedosto")}</dt><dd>{current}</dd></div>'
            f'<div><dt>{tx("Licence and credit", "Lisenssi ja lähde")}</dt><dd>{tx(*licence)}</dd></div></dl>{note_html}{_fields(fields)}</section>')


def body(info):
    files = sections(info)
    toc = ''.join(f'<li><a href="#{a}">{tx(*title)}</a></li>' for a, title, *_ in files)
    gaps = (tx('Captures are not daily everywhere. From ', 'Tilannekuvia ei ole joka päivältä koko ajalta. Päivien ') + day(info['start']) + tx(' to ', ' ja ') + day(info['continuous'])
            + tx(' there are days without a file. From ', ' välillä on päiviä ilman tiedostoa. ') + day(info['continuous']) + tx(' there is a file for every day.', ' alkaen on tiedosto joka päivältä.'))
    return (f'<div class="wrap pg dd"><h1>{tx("Data for researchers", "Aineistot tutkijoille")}</h1>'
            f'<p class="pg-lead">{tx("Every download, what one row is, and what every field means. Free to reuse under the licences named for each file.", "Kaikki ladattavat tiedostot, mitä yksi rivi on ja mitä jokainen kenttä tarkoittaa. Vapaasti käytettävissä kunkin tiedoston kohdalla mainituilla lisensseillä.")} '
            '<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></p>'
            f'<section class="ab-box dd-box" aria-labelledby="h-know"><h2 id="h-know">{tx("Before you use the data", "Ennen kuin käytät aineistoa")}</h2><ul class="ab-three">'
            f'<li>{gaps}</li>'
            f'<li>{tx("The data does not show pharmacy stock.", "Aineisto ei kerro apteekkien varastoista.")}</li>'
            f'<li>{tx("“No reported shortage” never means available.", "”Ei ilmoitettua häiriötä” ei koskaan tarkoita, että lääkettä on saatavilla.")}</li>'
            f'<li>{tx("The same active substance never means that two medicines are interchangeable.", "Sama vaikuttava aine ei koskaan tarkoita, että kaksi lääkettä ovat vaihtokelpoisia.")}</li></ul></section>'
            f'<nav class="dd-toc" aria-labelledby="dd-toc"><h2 id="dd-toc">{tx("Files", "Tiedostot")}</h2><ul class="links">{toc}</ul></nav>'
            f'<p class="note">{tx("A grey note says when a field has no value. A field without one is always filled. The date of a current file that is built from a capture is the day of that capture, not the time it was built: data.json has the build time in generated_at. The Kela file shows the validity period of its release instead. Other files that the site loads for its own pages are not downloads and can change at any time.", "Harmaa huomautus kertoo, milloin kentällä ei ole arvoa. Muut kentät on aina täytetty. Tilannekuvasta koostetun nykyisen tiedoston päivä on sen tilannekuvan päivä, ei koontiaika: data.json:n generated_at kertoo koontiajan. Kelan tiedosto näyttää sen sijaan julkaisunsa voimassaoloajan. Muut sivuston omia sivujaan varten lataamat tiedostot eivät ole latauksia, ja ne voivat muuttua milloin tahansa.")}</p>'
            + ''.join(_section(*f) for f in files) + '</div>')


def render(info):
    return document('data', body(info), meta=META)
