"""data.html: every published download, what one row is, and the meaning of every field (data_dictionary.py)."""
import json
from datetime import date, timedelta
from html import escape

import data_dictionary as d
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


def facts(root, capture_days):
    """The dates of the current files, read from the files themselves. `capture_days` are the days of every capture, oldest first."""
    ledger = sorted((root / 'data/ledger').glob('????-??.jsonl'))
    counts = sorted((root / 'data/ledger/counts').glob('????-??-??.jsonl'))
    manifest = root / 'data/kanta/manifest.json'
    releases = [e for e in json.loads(manifest.read_text(encoding='utf-8')) if e.get('status') == 'ok'] if manifest.exists() else []
    return {'snapshot': capture_days[-1], 'start': capture_days[0], 'continuous': continuous_since(capture_days),
            'ledger': max(json.loads(line)['date'] for line in ledger[-1].read_text(encoding='utf-8').splitlines() if line) if ledger else None,
            'counts': counts[-1].stem if counts else None,
            'kanta': max(releases, key=lambda e: e['version']) if releases else None}


def _field(f):
    kind = tx(*d.KINDS[f.kind]) + (f' <span class="dd-values">{escape(f.values)}</span>' if f.values else '')
    blank = '' if f.blank == d.FILLED else f'<span class="dd-blank">{tx(*f.blank)}</span>'
    return f'<div class="dd-field"><dt><code>{escape(f.name)}</code><span class="dd-kind">{kind}</span></dt><dd>{tx(*f.meaning)}{blank}</dd></div>'


def _fields(fields):
    return (f'<details class="fold dd-fold"><summary>{tx(f"All fields ({len(fields)})", f"Kaikki kentät ({len(fields)})")}</summary>'
            f'<dl class="dd-fields">{"".join(map(_field, fields))}</dl></details>')


FIMEA = ('Finnish Medicines Agency Fimea, CC BY 4.0. Name Fimea, link the licence and say what you changed.',
         'Lääkealan turvallisuus- ja kehittämiskeskus Fimea, CC BY 4.0. Mainitse Fimea, linkitä lisenssi ja kerro, mitä muutit.')
FIMEA_KELA = ('Fimea, CC BY 4.0. Pack-size fields also: Kela (Kanta Services), CC BY 4.0.', 'Fimea, CC BY 4.0. Pakkauskokokentissä lisäksi Kela (Kanta-palvelut), CC BY 4.0.')
EMA_FIMEA = ('EU list: European Medicines Agency (EMA), to be named as the source. Shortages and register: Fimea, CC BY 4.0.',
             'EU-luettelo: Euroopan lääkevirasto (EMA), mainittava lähteenä. Häiriöt ja rekisteri: Fimea, CC BY 4.0.')
KELA = ('Pharmaceutical Database, Kela (Kanta Services), CC BY 4.0; selected and converted by Shortage Radar.',
        'Lääketietokanta, Kela (Kanta-palvelut), CC BY 4.0; Shortage Radarin valitsema ja muuntama.')
REBUILT = ('Rebuilt every day, and after each new copy of Fimea’s file.', 'Kootaan uudelleen joka päivä ja aina uuden Fimean tiedoston jälkeen.')


def sections(info):
    """(anchor, title, links, one row, updates, current file, licence, fields, extra note) for each download. A title and a note are (en, fi)."""
    capture = lambda: tx('Capture of ', 'Tilannekuva ') + day(info['snapshot'])
    kanta = info['kanta']
    latest = f"{info['snapshot']}.txt"
    out = [
        ('shortages-csv', ('Current shortages (CSV)', 'Nykyiset häiriöt (CSV)'), [('shortages.csv', 'shortages.csv')],
         ('One notice on the current list: a package (VNR) and its shortage.', 'Yksi nykyisen listan ilmoitus: pakkaus (VNR) ja sen häiriö.'), REBUILT, capture(), FIMEA_KELA, d.SHORTAGES_CSV, None),
        ('data-json', ('Full data with history (JSON)', 'Koko aineisto historioineen (JSON)'), [('data.json', 'data.json')],
         ('One object. Its events list has one entry for each shortage period of a package, current or gone.', 'Yksi objekti. Sen events-luettelossa on yksi merkintä jokaisesta pakkauksen häiriöjaksosta, nykyisistä ja päättyneistä.'),
         REBUILT, capture(), FIMEA_KELA, d.DATA_JSON, None),
        ('feeds', ('Change feeds (Atom)', 'Muutossyötteet (Atom)'), [('feed.xml', 'feed.xml (English)'), ('feed-fi.xml', 'feed-fi.xml (suomi)')],
         ('One entry for one change in the last 14 days.', 'Yksi merkintä yhdestä muutoksesta viimeisen 14 päivän ajalta.'), REBUILT, capture(), FIMEA, d._ATOM, None),
        ('critical-csv', ('EU critical medicines (CSV)', 'EU:n kriittiset lääkkeet (CSV)'), [('critical.csv', 'critical.csv')],
         ('One listed package that is on the EU list or flagged by Fimea.', 'Yksi listalla oleva pakkaus, joka on EU-luettelossa tai Fimean merkitsemä.'), REBUILT, capture(), EMA_FIMEA, d.CRITICAL_CSV, None),
        ('critical-json', ('EU critical medicines (JSON)', 'EU:n kriittiset lääkkeet (JSON)'), [('critical.json', 'critical.json')],
         ('One object. Its matches list has the same rows as the CSV file.', 'Yksi objekti. Sen matches-luettelossa ovat samat rivit kuin CSV-tiedostossa.'), REBUILT, capture(), EMA_FIMEA, d.CRITICAL_JSON, None),
        ('critical-rss', ('EU list alerts (RSS)', 'EU-luettelon hälytykset (RSS)'), [('critical-feed.xml', 'critical-feed.xml')],
         ('One item for one new shortage.', 'Yksi kohde yhdestä uudesta häiriöstä.'), REBUILT, capture(), EMA_FIMEA, d._RSS, None),
        ('critical-feed', ('EU list alerts (JSON Feed)', 'EU-luettelon hälytykset (JSON Feed)'), [('critical-feed.json', 'critical-feed.json')],
         ('One item for one new shortage.', 'Yksi kohde yhdestä uudesta häiriöstä.'), REBUILT, capture(), EMA_FIMEA, d.CRITICAL_FEED_JSON, None),
        ('captures', ('Dated copies of Fimea’s file', 'Päivätyt kopiot Fimean tiedostosta'),
         [(RAW + 'snapshots/' + latest, latest), (REPO + '/tree/main/data/snapshots', ('All dates on GitHub', 'Kaikki päivät GitHubissa'))],
         ('One notice, as Fimea published it. The file uses semicolons.', 'Yksi ilmoitus Fimean julkaisemassa muodossa. Erottimena on puolipiste.'),
         ('One file for each capture day. Older captures from the Internet Archive are in the imported folder.', 'Yksi tiedosto kutakin tilannekuvapäivää kohden. Internet Archiven vanhemmat kuvat ovat imported-kansiossa.'),
         capture(), FIMEA, d.CAPTURE, None),
    ]
    if info['ledger']:
        month = info['ledger'][:7] + '.jsonl'
        out.append(('ledger', ('Daily ledger (JSON Lines)', 'Päiväkirja (JSON Lines)'),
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
        name = kanta['version'] + '.csv'
        out.append(('kanta', ('Kela price and substitution data (CSV)', 'Kelan hinta- ja substituutiotiedot (CSV)'),
                    [(RAW + 'kanta/extract/' + name, name), (REPO + '/tree/main/data/kanta', ('All releases on GitHub', 'Kaikki julkaisut GitHubissa'))],
                    ('One package of one Kela release.', 'Yksi pakkaus yhdessä Kelan julkaisussa.'),
                    ('Saved when Kela publishes a release, usually two a month.', 'Tallennetaan, kun Kela julkaisee uuden version, yleensä kaksi kertaa kuussa.'),
                    tx(f"Release {kanta['version']}, valid ", f"Julkaisu {kanta['version']}, voimassa ") + day(kanta['valid_from']) + '–' + day(kanta['valid_to']), KELA, d.KANTA,
                    ('The releases folder holds Kela’s original ZIP files, unchanged. Their fields are described by Kela, not here.',
                     'releases-kansiossa ovat Kelan alkuperäiset ZIP-tiedostot muuttamattomina. Niiden kentät kuvaa Kela, ei tämä sivu.')))
    return out


def _link(href, label):
    return f'<a href="{href}">{tx(*label) if isinstance(label, tuple) else escape(label)}</a>'


def _section(anchor, title, links, row, updates, current, licence, fields, note):
    note_html = f'<p>{tx(*note)} <a href="https://www.kanta.fi/en/system-developers/pharmaceutical-database">Kanta</a></p>' if note else ''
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
            + tx(' there are gaps. From ', ' välillä on aukkoja. ') + day(info['continuous']) + tx(' there is a capture for every day.', ' alkaen on tilannekuva joka päivältä.'))
    return (f'<div class="wrap pg dd"><h1>{tx("Data for researchers", "Aineistot tutkijoille")}</h1>'
            f'<p class="pg-lead">{tx("Every download, what one row is, and what every field means. Free to reuse under the licences named for each file.", "Kaikki ladattavat tiedostot, mitä yksi rivi on ja mitä jokainen kenttä tarkoittaa. Vapaasti käytettävissä kunkin tiedoston kohdalla mainituilla lisensseillä.")} '
            '<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></p>'
            f'<section class="ab-box dd-box" aria-labelledby="h-know"><h2 id="h-know">{tx("Before you use the data", "Ennen kuin käytät aineistoa")}</h2><ul class="ab-three">'
            f'<li>{gaps}</li>'
            f'<li>{tx("The data does not show pharmacy stock.", "Aineisto ei kerro apteekkien varastoista.")}</li>'
            f'<li>{tx("“No reported shortage” never means available.", "”Ei ilmoitettua häiriötä” ei koskaan tarkoita, että lääkettä on saatavilla.")}</li>'
            f'<li>{tx("The same active substance never means that two medicines are interchangeable.", "Sama vaikuttava aine ei koskaan tarkoita, että kaksi lääkettä ovat vaihtokelpoisia.")}</li></ul></section>'
            f'<nav class="dd-toc" aria-labelledby="dd-toc"><h2 id="dd-toc">{tx("Files", "Tiedostot")}</h2><ul class="links">{toc}</ul></nav>'
            f'<p class="note">{tx("A grey note says when a field has no value. A field without one is always filled. Other files that the site loads for its own pages are not downloads and can change at any time.", "Harmaa huomautus kertoo, milloin kentällä ei ole arvoa. Muut kentät on aina täytetty. Muut sivuston omia sivujaan varten lataamat tiedostot eivät ole latauksia, ja ne voivat muuttua milloin tahansa.")}</p>'
            + ''.join(_section(*f) for f in files) + '</div>')


def render(info):
    return document('data', body(info), meta=META)
