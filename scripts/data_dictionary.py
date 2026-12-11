"""The data dictionary: every field of every published download, in English and Finnish.

scripts/data_page.py draws data.html from it, and tests/test_data_dictionary.py compares it with the files themselves, so a field that
is added or removed fails the test until this file says what it means.

A field is `F(name, kind, (meaning), (blank), values, optional)`. `kind` is a key of KINDS. `blank` says what an empty, null or missing value means.
`optional` marks a field that a given day's data may not have at all; every other field must be in the built files.
"""
from collections import namedtuple

Field = namedtuple('Field', 'name kind meaning blank values optional')

KINDS = {
    'text': ('text', 'teksti'),
    'date': ('date, YYYY-MM-DD', 'päivämäärä, VVVV-KK-PP'),
    'time': ('date and time', 'päivämäärä ja kellonaika'),
    'int': ('whole number', 'kokonaisluku'),
    'bool': ('true or false', 'true tai false'),
    'code': ('code', 'koodi'),
    'list': ('list', 'luettelo'),
    'object': ('object', 'objekti'),
    'element': ('XML element', 'XML-elementti'),
}

# What an empty value means.
FILLED = ('Always filled.', 'Aina täytetty.')
REGISTER = ('Empty or missing when Fimea’s medicine register does not have the VNR, or gives no value.',
            'Tyhjä tai puuttuu, jos Fimean lääkerekisterissä ei ole VNR-numeroa tai arvoa.')
NOTICE = ('Empty when the company gave no date.', 'Tyhjä, jos yritys ei ilmoittanut päivää.')
NO_GROUP = ('Empty when the package has no substitution group.', 'Tyhjä, jos pakkauksella ei ole vaihtokelpoisuusryhmää.')
CURRENT = ('Only on notices that are still listed. Missing on notices that have left the list.',
           'Vain listalla vielä olevissa ilmoituksissa. Puuttuu listalta poistuneista.')
SIZE = ('Null or empty for veterinary medicines. Also empty when the size cannot be told. Missing on notices that have left the list.',
        'Null tai tyhjä eläinlääkkeillä. Tyhjä myös, kun kokoa ei voi päätellä. Puuttuu listalta poistuneista ilmoituksista.')
NOT_RECORDED = ('Missing in rows written before the field existed: that means not recorded, not "unknown".',
                'Puuttuu riveiltä, jotka kirjoitettiin ennen kentän lisäämistä: tieto jäi tallentamatta, se ei ole ”unknown”.')


def F(name, kind, meaning, blank=FILLED, values='', optional=False):
    return Field(name, kind, meaning, blank, values, optional)


IMPACT = 'substitute · no_alternative · nogroup · vet · unknown'
SIZE_VALUES = 'same_size · other_size_only · none · unknown'
IMPACT_MEANING = ('Shortage Radar’s own label, not a Fimea field. substitute: an interchangeable package is found in the data. no_alternative: none is found. '
                  'nogroup: no substitution group. vet: veterinary medicine. unknown: the register does not have the package. It does not tell pharmacy stock.',
                  'Shortage Radarin oma luokitus, ei Fimean kenttä. substitute: aineistosta löytyy vaihtokelpoinen pakkaus. no_alternative: ei löydy. '
                  'nogroup: ei vaihtokelpoisuusryhmää. vet: eläinlääke. unknown: rekisterissä ei ole pakkausta. Se ei kerro apteekin varastosta.')
SIZE_MEANING = ('Whether an alternative of the same pack size is found (Kela’s substitution codes). other_size_only does not mean that the package cannot be substituted. unknown: it cannot be told.',
                'Löytyykö samankokoinen vaihtopakkaus (Kelan substituutiokoodit). other_size_only ei tarkoita, ettei pakkausta voi vaihtaa. unknown: ei voida päätellä.')
SAME = ('Interchangeable packages of the same pack size, found in the data.', 'Samankokoiset vaihtokelpoiset pakkaukset aineistossa.')
OTHER = ('Interchangeable packages of another pack size.', 'Muun kokoiset vaihtokelpoiset pakkaukset.')
HOLDERS = ('Marketing authorisation holders among the same-size alternatives.', 'Samankokoisten vaihtopakkausten myyntiluvan haltijoiden määrä.')
OTHERS = ('Other packages in the substitution group that the register lists as on the market and not short, and that are not on the shortage list. It does not tell pharmacy stock.',
          'Muut saman vaihtokelpoisuusryhmän pakkaukset, jotka rekisterin mukaan ovat kaupan eivätkä ole puutteessa eivätkä saatavuushäiriölistalla. Ei kerro apteekin varastosta.')
VNR = ('Nordic article number of the package: six digits. Keep the leading zeros.', 'Pakkauksen pohjoismainen tuotenumero (VNR): kuusi numeroa. Säilytä etunollat.')
VALID = ('K: the shortage has started. E: it has not started yet.', 'K: häiriö on alkanut. E: häiriö ei ole vielä alkanut.')
START = ('Start of the shortage, as the company reported it.', 'Häiriön alkamispäivä yrityksen ilmoituksen mukaan.')
END = ('The company’s estimated end. It is an estimate and it can change.', 'Yrityksen arvio päättymispäivästä. Se on arvio ja voi muuttua.')
NOTIFIED = ('Date of the notification to Fimea.', 'Päivä, jona ilmoitus tehtiin Fimealle.')
UPDATED = ('Date in Fimea’s file for the last change of the row.', 'Fimean tiedoston päivämäärä rivin viimeisimmälle muutokselle.')
COMPANY = ('Company that reported the shortage.', 'Häiriöstä ilmoittanut yritys.')
SOURCE_CREDIT = ('Credit and licence text. Keep it with the data.', 'Lähde- ja lisenssiteksti. Säilytä se aineiston mukana.')
GROUP = ('Fimea’s substitution group code. The same active substance alone does not make packages interchangeable.',
         'Fimean vaihtokelpoisuusryhmän koodi. Pelkkä sama vaikuttava aine ei tee pakkauksista vaihtokelpoisia.')

NAME = ('Trade name.', 'Kauppanimi.')
STRENGTH = ('Strength, as the register writes it.', 'Vahvuus rekisterin kirjoitusasussa.')
FORM = ('Dosage form (Finnish).', 'Lääkemuoto (suomeksi).')
PACK = ('Pack size, as the register writes it.', 'Pakkauskoko rekisterin kirjoitusasussa.')
SUBSTANCES = ('Active substances, separated by commas.', 'Vaikuttavat aineet pilkuilla eroteltuina.')
ATC = ('ATC code of the medicine.', 'Lääkkeen ATC-koodi.')
CURRENT_VNR = ('The register’s current VNR for the package.', 'Pakkauksen nykyinen VNR rekisterissä.')

SHORTAGES_CSV = [
    F('VNR', 'text', VNR),
    F('current VNR', 'text', CURRENT_VNR, REGISTER),
    F('name', 'text', NAME, REGISTER),
    F('strength', 'text', STRENGTH, REGISTER),
    F('form', 'text', FORM, REGISTER),
    F('pack', 'text', PACK, REGISTER),
    F('active substances', 'text', SUBSTANCES, REGISTER),
    F('ATC', 'code', ATC, REGISTER),
    F('company', 'text', COMPANY),
    F('start date', 'date', START, NOTICE),
    F('estimated end date', 'date', END, NOTICE),
    F('notification date', 'date', NOTIFIED, NOTICE),
    F('veterinary', 'code', ('yes: veterinary medicine (ATC code starts with Q).', 'yes: eläinlääke (ATC-koodi alkaa Q:lla).'), ('Empty when there is no ATC code.', 'Tyhjä, jos ATC-koodia ei ole.'), 'yes · no'),
    F('other packages on market', 'int', OTHERS, NO_GROUP),
    F('substitution group', 'code', GROUP, NO_GROUP),
    F('impact', 'code', IMPACT_MEANING, FILLED, IMPACT),
    F('source credit', 'text', SOURCE_CREDIT),
    F('alternative pack size', 'code', SIZE_MEANING, ('Empty for veterinary medicines.', 'Tyhjä eläinlääkkeillä.'), SIZE_VALUES),
    F('same size alternatives', 'int', SAME, ('Empty when it does not apply or cannot be told.', 'Tyhjä, kun tieto ei koske pakkausta tai sitä ei voi päätellä.')),
    F('other size alternatives', 'int', OTHER, ('Empty when it does not apply or cannot be told.', 'Tyhjä, kun tieto ei koske pakkausta tai sitä ei voi päätellä.')),
    F('same size holders', 'int', HOLDERS, ('Empty when it does not apply or cannot be told.', 'Tyhjä, kun tieto ei koske pakkausta tai sitä ei voi päätellä.')),
]

_GAP_DAYS = ('Two captures more than max_gap_days apart are not joined.', 'Tilannekuvia, joiden väli on yli max_gap_days päivää, ei yhdistetä.')
EVENTS_NOTE = ('One event is one shortage period of one package, followed from capture to capture.', 'Yksi tapahtuma on yhden pakkauksen yksi häiriöjakso, jota seurataan tilannekuvasta toiseen.')

DATA_JSON = [
    F('archive_start', 'date', ('Date of the first capture in the archive.', 'Arkiston ensimmäisen tilannekuvan päivä.')),
    F('snapshot_date', 'date', ('Date of the latest capture.', 'Viimeisimmän tilannekuvan päivä.')),
    F('generated_at', 'time', ('When this file was built (UTC).', 'Tiedoston koontiaika (UTC).')),
    F('last_checked', 'date', ('Date of the last successful check of Fimea’s file.', 'Fimean tiedoston viimeisin onnistunut tarkistuspäivä.'), ('null when it could not be told.', 'null, jos sitä ei voitu selvittää.')),
    F('max_gap_days', 'int', ('Longest distance between two captures that are still treated as continuous.', 'Pisin tilannekuvien väli, jota pidetään vielä yhtäjaksoisena.')),
    F('unmatched_vnrs', 'list', ('Listed VNRs that the register does not have.', 'Listalla olevat VNR-numerot, joita rekisterissä ei ole.'), ('An empty list means that all were found.', 'Tyhjä luettelo: kaikki löytyivät.')),
    F('history', 'list', ('One entry for each capture.', 'Yksi merkintä jokaisesta tilannekuvasta.')),
    F('history[].date', 'date', ('Capture date.', 'Tilannekuvan päivä.')),
    F('history[].count', 'int', ('Packages on the list in that capture.', 'Listalla olleet pakkaukset tilannekuvassa.')),
    F('history[].gap_days', 'int', ('Days since the capture before.', 'Päiviä edellisestä tilannekuvasta.'), ('null for the first capture.', 'null ensimmäisessä tilannekuvassa.')),
    F('history[].imported', 'bool', ('true: the capture comes from the Internet Archive.', 'true: tilannekuva on Internet Archivesta.')),
    F('events', 'list', EVENTS_NOTE),
    F('events[].NordicArticleNumber', 'text', VNR),
    F('events[].Valid', 'code', VALID, FILLED, 'K · E'),
    F('events[].UnavailableFrom', 'date', START, NOTICE),
    F('events[].EndingDate', 'date', END, NOTICE),
    F('events[].DateOfTheNotification', 'date', NOTIFIED, NOTICE),
    F('events[].Updated', 'date', UPDATED),
    F('events[].Company', 'text', COMPANY),
    F('events[].first_seen', 'date', ('First capture that listed the event. The shortage can have started before.', 'Ensimmäinen tilannekuva, jossa tapahtuma näkyi. Häiriö on voinut alkaa aiemmin.')),
    F('events[].first_seen_after', 'date', ('The capture before first_seen.', 'first_seen-päivää edeltävä tilannekuva.'), ('null when the event was already listed in the first capture.', 'null, jos tapahtuma oli jo ensimmäisessä tilannekuvassa.')),
    F('events[].listed_at_first_capture', 'bool', ('true: already listed in the first capture, so its arrival is not known.', 'true: jo ensimmäisessä tilannekuvassa, joten tuloaikaa ei tiedetä.')),
    F('events[].last_seen', 'date', ('Last capture that listed the event.', 'Viimeinen tilannekuva, jossa tapahtuma näkyi.')),
    F('events[].first_estimated_end', 'date', ('The first estimated end that was seen.', 'Ensimmäinen havaittu päättymisarvio.'), NOTICE),
    F('events[].end_changes', 'list', ('Each estimated end the event has had.', 'Tapahtuman kaikki päättymisarviot.')),
    F('events[].end_changes[].seen', 'date', ('Capture that first showed the date.', 'Tilannekuva, jossa päivä näkyi ensimmäisen kerran.')),
    F('events[].end_changes[].date', 'date', END, NOTICE),
    F('events[].start_changes', 'list', ('Each reported start the event has had.', 'Tapahtuman kaikki ilmoitetut alkamispäivät.')),
    F('events[].start_changes[].seen', 'date', ('Capture that first showed the date.', 'Tilannekuva, jossa päivä näkyi ensimmäisen kerran.')),
    F('events[].start_changes[].date', 'date', START, NOTICE),
    F('events[].removed_on', 'date', ('First capture without the event. Leaving the list does not prove that supply is back.', 'Ensimmäinen tilannekuva ilman tapahtumaa. Listalta poistuminen ei todista, että lääkettä saa taas.'),
      ('null while still listed.', 'null, kun on yhä listalla.')),
    F('events[].vnr_listed_at_removal', 'bool', ('true: the VNR was still listed under another notice when this one left.', 'true: sama VNR oli yhä listalla toisella ilmoituksella, kun tämä poistui.'),
      ('Only on notices that have left the list.', 'Vain listalta poistuneissa.')),
    F('events[].removed_after_gap', 'bool', ('true: the removal date is not known, because of a long gap between captures.', 'true: poistumisaikaa ei tiedetä pitkän tilannekuvavälin takia.')),
    F('events[].spans', 'list', ('Runs of captures that listed the event.', 'Yhtäjaksoiset tilannekuvajaksot, joissa tapahtuma näkyi.')),
    F('events[].spans[].first_seen', 'date', ('First capture of the run.', 'Jakson ensimmäinen tilannekuva.')),
    F('events[].spans[].last_seen', 'date', ('Last capture of the run.', 'Jakson viimeinen tilannekuva.')),
    F('events[].gaps', 'list', ('Stretches between the runs that were not observed.', 'Jaksojen väliset ajat, joilta ei ole havaintoja.'), ('An empty list means no long gap.', 'Tyhjä luettelo: ei pitkiä aukkoja.')),
    F('events[].gaps[].from', 'date', ('Last capture before the gap.', 'Viimeinen tilannekuva ennen aukkoa.')),
    F('events[].gaps[].to', 'date', ('First capture after the gap.', 'Ensimmäinen tilannekuva aukon jälkeen.')),
    F('events[].gaps[].days', 'int', ('Length of the gap in days.', 'Aukon pituus päivinä.')),
    F('events[].name', 'text', NAME, REGISTER),
    F('events[].strength', 'text', STRENGTH, REGISTER),
    F('events[].form', 'text', FORM, REGISTER),
    F('events[].atc', 'code', ATC, REGISTER),
    F('events[].substitution_group', 'code', GROUP, REGISTER),
    F('events[].current_vnr', 'text', CURRENT_VNR, REGISTER),
    F('events[].pack', 'text', PACK, REGISTER),
    F('events[].pack_label', 'object', ('Pack size written out in words.', 'Pakkauskoko sanoin kirjoitettuna.'), REGISTER),
    F('events[].pack_label.en', 'text', ('In English.', 'Englanniksi.'), REGISTER),
    F('events[].pack_label.fi', 'text', ('In Finnish.', 'Suomeksi.'), REGISTER),
    F('events[].substances', 'text', SUBSTANCES, REGISTER),
    F('events[].medicine_page', 'text', ('Identifier of the site’s page for the medicine (medicines.html?id=).', 'Lääkkeen sivun tunniste sivustolla (medicines.html?id=).'), ('Missing when there is no such page.', 'Puuttuu, jos sivua ei ole.')),
    F('events[].package_vnr', 'text', ('Current VNR of a package that has had other numbers.', 'Nykyinen VNR pakkaukselle, jolla on ollut muita numeroita.'), ('Missing when the package has had only one number.', 'Puuttuu, jos pakkauksella on ollut vain yksi numero.'), optional=True),
    F('events[].package_aliases', 'list', ('The earlier numbers of that package.', 'Saman pakkauksen aiemmat numerot.'), ('Missing when the package has had only one number.', 'Puuttuu, jos pakkauksella on ollut vain yksi numero.'), optional=True),
    F('events[].other_packages_count', 'int', OTHERS, ('null when the group is not known. Only on notices that are still listed.', 'null, jos ryhmää ei tiedetä. Vain listalla olevissa ilmoituksissa.')),
    F('events[].impact', 'code', IMPACT_MEANING, CURRENT, IMPACT),
    F('events[].medicine', 'text', ('Medicine name for people, from the active substances.', 'Lääkkeen yleiskielinen nimi vaikuttavien aineiden mukaan.'), CURRENT),
    F('events[].alternative_pack_size', 'code', SIZE_MEANING, SIZE, SIZE_VALUES),
    F('events[].same_size_alternatives', 'int', SAME, SIZE),
    F('events[].other_size_alternatives', 'int', OTHER, SIZE),
    F('events[].same_size_holders', 'int', HOLDERS, SIZE),
    F('events[].same_size_confirmed', 'int', ('Confirmed same-size alternatives, a lower bound, when another package cannot be confirmed.', 'Varmistetut samankokoiset vaihtopakkaukset (vähimmäismäärä), kun jotain muuta pakkausta ei voida varmistaa.'),
      ('Missing in all other cases.', 'Puuttuu muissa tapauksissa.'), optional=True),
    F('end_changes', 'object', ('How many listed notices have changed their estimated end.', 'Kuinka moni listalla oleva ilmoitus on muuttanut päättymisarviota.')),
    F('end_changes.current', 'int', ('Notices on the list now.', 'Listalla nyt olevat ilmoitukset.')),
    F('end_changes.changed', 'int', ('Of those, notices with a changed end date.', 'Näistä päättymispäivää muuttaneet.')),
    F('end_changes.from', 'date', ('First capture counted.', 'Ensimmäinen laskettu tilannekuva.')),
    F('end_changes.to', 'date', ('Last capture counted.', 'Viimeinen laskettu tilannekuva.')),
    F('end_changes.max_gap_days', 'int', _GAP_DAYS),
    F('rss_counts', 'list', ('Counts from old copies of Fimea’s RSS feed in the Internet Archive. They are not captures of the shortage file.', 'Lukumäärät Fimean RSS-syötteen vanhoista Internet Archive -kopioista. Ne eivät ole häiriötiedoston tilannekuvia.')),
    F('rss_counts[].archive_timestamp', 'text', ('Internet Archive time stamp.', 'Internet Archiven aikaleima.')),
    F('rss_counts[].archive_url', 'text', ('Address of the archived copy.', 'Arkistokopion osoite.')),
    F('rss_counts[].archive_digest', 'text', ('Internet Archive checksum of the copy.', 'Kopion tarkistussumma Internet Archivessa.')),
    F('rss_counts[].date', 'date', ('Date of the copy.', 'Kopion päivä.')),
    F('rss_counts[].items', 'int', ('Items in the feed.', 'Syötteen kohteiden määrä.'), ('Missing when the copy was skipped.', 'Puuttuu, jos kopio ohitettiin.')),
    F('rss_counts[].unique_guids', 'int', ('Items with different identifiers.', 'Eri tunnisteiset kohteet.'), ('Missing when the copy was skipped.', 'Puuttuu, jos kopio ohitettiin.')),
    F('rss_counts[].earliest_start', 'date', ('Earliest start date in the feed.', 'Syötteen varhaisin alkamispäivä.'), ('Missing when the copy was skipped.', 'Puuttuu, jos kopio ohitettiin.')),
    F('rss_counts[].latest_end', 'date', ('Latest end date in the feed.', 'Syötteen myöhäisin päättymispäivä.'), ('Missing when the copy was skipped.', 'Puuttuu, jos kopio ohitettiin.')),
    F('rss_counts[].status', 'code', ('skipped: the copy could not be used.', 'skipped: kopiota ei voitu käyttää.'), ('Missing when the copy was used.', 'Puuttuu, jos kopio käytettiin.'), 'skipped', optional=True),
    F('rss_counts[].reason', 'text', ('Why the copy was skipped.', 'Miksi kopio ohitettiin.'), ('Missing when the copy was used.', 'Puuttuu, jos kopio käytettiin.'), optional=True),
    F('source_metadata', 'object', ('Facts about the source files.', 'Tietoja lähdetiedostoista.')),
    F('source_metadata.shortages_last_modified', 'text', ('Last-Modified time of Fimea’s shortage file.', 'Fimean häiriötiedoston Last-Modified-aika.')),
    F('source_metadata.snapshot_date', 'date', ('Date of the saved capture.', 'Tallennetun tilannekuvan päivä.')),
    F('source_metadata.register_last_modified', 'text', ('Last-Modified time of the register file.', 'Rekisteritiedoston Last-Modified-aika.')),
    F('source_metadata.register_date', 'date', ('Run date written in the register file.', 'Rekisteritiedostoon kirjattu ajopäivä.')),
    F('source_metadata.register_file', 'text', ('Name of the register file.', 'Rekisteritiedoston nimi.')),
    F('source_metadata.source_credit', 'text', SOURCE_CREDIT),
    F('source_metadata.kanta', 'object', ('The Kela release used for pack sizes.', 'Pakkauskoissa käytetty Kelan julkaisu.')),
    F('source_metadata.kanta.used', 'bool', ('false: no usable release, and pack sizes are unknown.', 'false: käyttökelpoista julkaisua ei ollut, ja pakkauskoot ovat unknown.')),
    F('source_metadata.kanta.version', 'text', ('Release version.', 'Julkaisun versio.'), ('null when not used.', 'null, jos ei käytetty.')),
    F('source_metadata.kanta.valid_from', 'date', ('Start of the price period of the release.', 'Julkaisun hintakauden alku.'), ('null when not used.', 'null, jos ei käytetty.')),
    F('source_metadata.kanta.valid_to', 'date', ('End of the price period.', 'Hintakauden loppu.'), ('null when not used.', 'null, jos ei käytetty.')),
    F('newly_critical', 'list', ('Substitution groups where the check newly finds no interchangeable package.', 'Vaihtokelpoisuusryhmät, joista tarkistus ei enää löydä vaihtokelpoista pakkausta.')),
    F('newly_critical[].group', 'code', GROUP),
    F('newly_critical[].date', 'date', ('First capture of the new state.', 'Uuden tilan ensimmäinen tilannekuva.')),
    F('newly_critical[].after', 'date', ('The capture before.', 'Sitä edeltävä tilannekuva.')),
    F('newly_critical[].vnrs', 'list', ('Listed VNRs of the group.', 'Ryhmän listalla olevat VNR-numerot.')),
    F('newly_critical[].medicine', 'text', ('Medicine name.', 'Lääkkeen nimi.'), REGISTER),
    F('newly_critical[].strength', 'text', STRENGTH, REGISTER),
    F('newly_critical[].form', 'text', FORM, REGISTER),
    F('newly_critical[].packages', 'list', ('The listed packages.', 'Listalla olevat pakkaukset.')),
    F('newly_critical[].packages[].vnr', 'text', VNR),
    F('newly_critical[].packages[].name', 'text', NAME, REGISTER),
    F('newly_critical[].packages[].strength', 'text', STRENGTH, REGISTER),
    F('newly_critical[].packages[].pack_label', 'object', ('Pack size in words.', 'Pakkauskoko sanoin.'), REGISTER),
    F('newly_critical[].packages[].pack_label.en', 'text', ('In English.', 'Englanniksi.'), REGISTER),
    F('newly_critical[].packages[].pack_label.fi', 'text', ('In Finnish.', 'Suomeksi.'), REGISTER),
    F('triage_counts', 'list', ('Impact label counts for each recorded day.', 'Vaikutusluokkien määrät tallennetuilta päiviltä.')),
    F('triage_counts[].date', 'date', ('Capture date.', 'Tilannekuvan päivä.')),
    F('triage_counts[].register_date', 'date', ('Date of the register used.', 'Käytetyn rekisterin päivä.')),
    F('triage_counts[].total', 'int', ('Packages on the list.', 'Listalla olevat pakkaukset.')),
    F('triage_counts[].substitute', 'int', ('Packages with label substitute.', 'Pakkaukset, joiden luokka on substitute.')),
    F('triage_counts[].no_alternative', 'int', ('Packages with label no_alternative.', 'Pakkaukset, joiden luokka on no_alternative.')),
    F('triage_counts[].nogroup', 'int', ('Packages with label nogroup.', 'Pakkaukset, joiden luokka on nogroup.')),
    F('triage_counts[].vet', 'int', ('Veterinary packages.', 'Eläinlääkepakkaukset.')),
    F('triage_counts[].critical', 'int', ('Old name of no_alternative, with the same number.', 'no_alternative-luokan vanha nimi, sama luku.')),
]

_ATOM = [
    F('feed', 'element', ('The feed: changes of the last 14 days, at most 200.', 'Syöte: viimeisten 14 päivän muutokset, enintään 200.')),
    F('feed/id', 'text', ('Address of the feed.', 'Syötteen tunniste.')),
    F('feed/title', 'text', ('Name of the feed.', 'Syötteen nimi.')),
    F('feed/subtitle', 'text', ('What the feed holds.', 'Mitä syöte sisältää.')),
    F('feed/updated', 'time', ('Date of the latest capture.', 'Viimeisimmän tilannekuvan päivä.')),
    F('feed/link', 'element', ('Addresses of the feed and the site.', 'Syötteen ja sivuston osoitteet.')),
    F('feed/author', 'element', ('Publisher of the feed.', 'Syötteen julkaisija.')),
    F('feed/author/name', 'text', ('Its name.', 'Nimi.')),
    F('feed/author/uri', 'text', ('Its address.', 'Osoite.')),
    F('feed/rights', 'text', SOURCE_CREDIT),
    F('feed/entry', 'element', ('One change: a package new on the list or gone from it, or a group newly without an interchangeable package in the data.', 'Yksi muutos: listalle tullut tai poistunut pakkaus tai ryhmä, jolle ei enää löydy vaihtokelpoista pakkausta.'), ('No entry when there was no change.', 'Ei merkintöjä, jos muutoksia ei ollut.')),
    F('feed/entry/id', 'text', ('Stable identifier of the change.', 'Muutoksen pysyvä tunniste.')),
    F('feed/entry/title', 'text', ('Short description.', 'Lyhyt kuvaus.')),
    F('feed/entry/updated', 'time', ('Capture date that showed the change.', 'Tilannekuvan päivä, jossa muutos näkyi.')),
    F('feed/entry/link', 'element', ('Page of the package.', 'Pakkauksen sivu.')),
    F('feed/entry/summary', 'text', ('The facts as text. “Not given” means that the source has no value.', 'Tiedot tekstinä. ”Ei ilmoitettu” tarkoittaa, että lähteessä ei ole arvoa.')),
]


def _critical_counts():
    types = {'exact': 'exact', 'route-mismatch': 'route does not fit', 'ingredient-mismatch': 'ingredient not confirmed', 'unmatched': 'not in the register', 'flag-only': 'Fimea flag only'}
    out = [F('counts', 'object', ('Current matches by status and match type.', 'Nykyiset täsmäykset tilan ja täsmäystyypin mukaan.'))]
    for status, fi in (('ongoing', 'käynnissä olevat'), ('upcoming', 'tulevat')):
        out.append(F(f'counts.{status}', 'object', (f'Matches with status {status}.', f'Täsmäykset, {fi}.')))
        out += [F(f'counts.{status}.{kind}', 'int', (f'Number of {status} rows: {label}.', f'Rivien määrä, {fi}, tyyppi {kind}.')) for kind, label in types.items()]
    return out + [F('counts.disagree', 'int', ('Ongoing rows where Fimea’s EU-critical flag and the match disagree.', 'Käynnissä olevat rivit, joilla Fimean EU-merkintä ja täsmäys eroavat.'))]


MATCH_TYPES = 'exact · route-mismatch · ingredient-mismatch · unmatched · flag-only'
ROUTE_STATUS = 'fits · does not fit · unclear'
MATCH_NOTE = ('How the package matches the EU list. exact: ATC code, ingredient and route fit.', 'Miten pakkaus täsmää EU:n luetteloon. exact: ATC-koodi, vaikuttava aine ja antoreitti sopivat.')
EU_REG = ('Empty or missing when the VNR is not in the register.', 'Tyhjä tai puuttuu, jos VNR ei ole rekisterissä.')
EU_ROW = ('Empty, null or missing when the package has no matching list row.', 'Tyhjä, null tai puuttuu, jos pakkaukselle ei ole vastaavaa luettelon riviä.')
FIMEA_FLAG_BLANK = ('Empty when the register gives no flag.', 'Tyhjä, jos rekisterissä ei ole merkintää.')
NOTE = ('The match explained in English.', 'Täsmäyksen selitys englanniksi.')

CRITICAL_CSV = [
    F('VNR', 'text', VNR),
    F('ATC', 'code', ATC, EU_REG),
    F('name', 'text', NAME, EU_REG),
    F('strength', 'text', STRENGTH, EU_REG),
    F('form', 'text', ('Dosage form, in English when Fimea gives a translation.', 'Lääkemuoto, englanniksi kun Fimea antaa käännöksen.'), EU_REG),
    F('active substances', 'text', SUBSTANCES, EU_REG),
    F('company', 'text', COMPANY),
    F('status', 'code', ('Whether the shortage has started.', 'Onko häiriö alkanut.'), FILLED, 'ongoing · starts later'),
    F('start date', 'date', START, NOTICE),
    F('estimated end date', 'date', END, NOTICE),
    F('notification date', 'date', NOTIFIED, NOTICE),
    F('match type', 'code', MATCH_NOTE, FILLED, MATCH_TYPES),
    F('route status', 'code', ('Whether a route of the product fits the list row.', 'Sopiiko valmisteen antoreitti luettelon riviin.'), EU_ROW, ROUTE_STATUS),
    F('product route', 'text', ('Routes of the product, in English.', 'Valmisteen antoreitit englanniksi.'), ('Empty when Fimea gives no usable route.', 'Tyhjä, jos Fimealta ei saada antoreittiä.')),
    F('list route', 'text', ('Route on the EU list row.', 'EU-luettelon rivin antoreitti.'), EU_ROW),
    F('list version', 'text', ('Version of the EU list.', 'EU-luettelon versio.')),
    F('list row', 'int', ('Row number on the EU list.', 'Rivin numero EU-luettelossa.'), EU_ROW),
    F('Fimea EU-critical flag', 'code', ('Fimea’s own EU-critical flag in the register.', 'Fimean oma EU-kriittisyysmerkintä rekisterissä.'), FIMEA_FLAG_BLANK, 'yes · no'),
    F('note', 'text', NOTE),
    F('source credit', 'text', SOURCE_CREDIT),
]

CRITICAL_JSON = [
    F('title', 'text', ('Title of the file.', 'Tiedoston otsikko.')),
    F('snapshot_date', 'date', ('Date of the capture used.', 'Käytetyn tilannekuvan päivä.')),
    F('list', 'object', ('The EU list used.', 'Käytetty EU-luettelo.')),
    F('list.version', 'text', ('Version.', 'Versio.')),
    F('list.reference', 'text', ('EMA reference number.', 'EMA:n viitenumero.')),
    F('list.published', 'date', ('Publication date.', 'Julkaisupäivä.')),
    F('list.source_url', 'text', ('Address of EMA’s file.', 'EMA:n tiedoston osoite.')),
    F('list.retrieved', 'date', ('Date the list was fetched.', 'Luettelon hakupäivä.')),
    F('list.rows', 'int', ('Rows on the list.', 'Luettelon rivien määrä.')),
    *_critical_counts(),
    F('source_credit', 'text', SOURCE_CREDIT),
    F('sources', 'object', ('The sources as fields.', 'Lähteet kenttinä.')),
    F('sources.ema', 'object', ('The EU list.', 'EU-luettelo.')),
    F('sources.ema.name', 'text', ('Name of the list.', 'Luettelon nimi.')),
    F('sources.ema.version', 'text', ('Version.', 'Versio.')),
    F('sources.ema.reference', 'text', ('EMA reference number.', 'EMA:n viitenumero.')),
    F('sources.ema.published', 'date', ('Publication date.', 'Julkaisupäivä.')),
    F('sources.ema.url', 'text', ('EMA’s page.', 'EMA:n sivu.')),
    F('sources.ema.credit', 'text', ('Who to name as the source.', 'Mainittava lähde.')),
    F('sources.fimea', 'object', ('Fimea’s files.', 'Fimean tiedostot.')),
    F('sources.fimea.licence', 'text', ('Licence name.', 'Lisenssin nimi.')),
    F('sources.fimea.licence_url', 'text', ('Licence address.', 'Lisenssin osoite.')),
    F('sources.fimea.changed', 'text', ('What was done to the data.', 'Mitä aineistolle on tehty.')),
    F('sources.fimea.files', 'list', ('The files used.', 'Käytetyt tiedostot.')),
    F('sources.fimea.files[].name', 'text', ('File name.', 'Tiedoston nimi.'), ('null when not recorded.', 'null, jos ei tallennettu.')),
    F('sources.fimea.files[].also_published_as', 'text', ('Other name of the same file.', 'Saman tiedoston toinen nimi.'), ('Missing when there is no other name.', 'Puuttuu, jos toista nimeä ei ole.')),
    F('sources.fimea.files[].file_modified', 'text', ('Modification time of the file.', 'Tiedoston muokkausaika.'), ('null when not recorded.', 'null, jos ei tallennettu.')),
    F('sources.fimea.files[].file_modified_is', 'text', ('Where that time comes from.', 'Mistä aika on peräisin.')),
    F('matches', 'list', ('One entry for each listed package on the EU list or flagged by Fimea.', 'Yksi merkintä jokaisesta listalla olevasta pakkauksesta, joka on EU-luettelossa tai Fimean merkitsemä.')),
    F('matches[].vnr', 'text', VNR),
    F('matches[].atc', 'code', ATC, EU_REG),
    F('matches[].name', 'text', NAME, EU_REG),
    F('matches[].strength', 'text', STRENGTH, EU_REG),
    F('matches[].form_en', 'text', ('Dosage form in English.', 'Lääkemuoto englanniksi.'), ('Empty when Fimea gives no translation.', 'Tyhjä, jos Fimealla ei ole käännöstä.')),
    F('matches[].substances', 'text', SUBSTANCES, EU_REG),
    F('matches[].pack', 'text', PACK, EU_REG),
    F('matches[].product_routes', 'list', ('Routes of the product, in English.', 'Valmisteen antoreitit englanniksi.'), ('Empty list when Fimea gives no usable route.', 'Tyhjä luettelo, jos Fimealta ei saada antoreittiä.')),
    F('matches[].fimea_flag', 'code', ('Fimea’s EU-critical flag: 1 yes, 0 no.', 'Fimean EU-kriittisyysmerkintä: 1 kyllä, 0 ei.'), FIMEA_FLAG_BLANK, '1 · 0'),
    F('matches[].substance_list', 'list', ('Active substances as a list.', 'Vaikuttavat aineet luettelona.'), EU_ROW),
    F('matches[].match_type', 'code', MATCH_NOTE, FILLED, MATCH_TYPES),
    F('matches[].route_status', 'code', ('Whether a route fits the list row.', 'Sopiiko antoreitti luettelon riviin.'), EU_ROW, ROUTE_STATUS),
    F('matches[].list_row', 'int', ('Row number on the EU list.', 'Rivin numero EU-luettelossa.'), EU_ROW),
    F('matches[].list_route', 'text', ('Route on that row.', 'Rivin antoreitti.'), EU_ROW),
    F('matches[].list_description', 'text', ('Substance named on that row.', 'Rivillä nimetty vaikuttava aine.'), EU_ROW),
    F('matches[].note', 'text', NOTE),
    F('matches[].company', 'text', COMPANY),
    F('matches[].start', 'date', START, NOTICE),
    F('matches[].end', 'date', END, NOTICE),
    F('matches[].notified', 'date', NOTIFIED, NOTICE),
    F('matches[].status', 'code', ('Whether the shortage has started.', 'Onko häiriö alkanut.'), FILLED, 'ongoing · upcoming'),
    F('matches[].list_version', 'text', ('Version of the EU list.', 'EU-luettelon versio.')),
    F('matches[].source_credit', 'text', SOURCE_CREDIT),
]

_NO_ITEMS = ('No items when there was no new shortage.', 'Ei kohteita, jos uusia häiriöitä ei ollut.')
_RSS = [
    F('rss', 'element', ('RSS 2.0 feed of new shortages of exact matches, last 30 days, at most 100.', 'RSS 2.0 -syöte täsmällisten osumien uusista häiriöistä, 30 päivää, enintään 100.')),
    F('rss/channel', 'element', ('The feed.', 'Syöte.')),
    F('rss/channel/title', 'text', ('Name of the feed.', 'Syötteen nimi.')),
    F('rss/channel/link', 'text', ('Page of the EU list.', 'EU-luettelon sivu.')),
    F('rss/channel/description', 'text', ('What the feed holds.', 'Mitä syöte sisältää.')),
    F('rss/channel/language', 'code', ('Language of the feed.', 'Syötteen kieli.'), FILLED, 'en'),
    F('rss/channel/lastBuildDate', 'time', ('Date of the latest capture.', 'Viimeisimmän tilannekuvan päivä.')),
    F('rss/channel/atom:link', 'element', ('Address of the feed.', 'Syötteen osoite.')),
    F('rss/channel/copyright', 'text', SOURCE_CREDIT),
    F('rss/channel/item', 'element', ('One new shortage.', 'Yksi uusi häiriö.'), _NO_ITEMS),
    F('rss/channel/item/title', 'text', ('Name, strength and ATC code.', 'Nimi, vahvuus ja ATC-koodi.')),
    F('rss/channel/item/link', 'text', ('Page of the ATC code.', 'ATC-koodin sivu.')),
    F('rss/channel/item/guid', 'text', ('Stable identifier.', 'Pysyvä tunniste.')),
    F('rss/channel/item/pubDate', 'time', ('First capture that showed the shortage.', 'Ensimmäinen tilannekuva, jossa häiriö näkyi.')),
    F('rss/channel/item/category', 'code', ATC),
    F('rss/channel/item/description', 'text', ('The facts as text.', 'Tiedot tekstinä.')),
]

CRITICAL_FEED_JSON = [
    F('version', 'text', ('JSON Feed version.', 'JSON Feed -versio.')),
    F('title', 'text', ('Name of the feed.', 'Syötteen nimi.')),
    F('description', 'text', ('What the feed holds.', 'Mitä syöte sisältää.')),
    F('language', 'code', ('Language of the feed.', 'Syötteen kieli.'), FILLED, 'en'),
    F('home_page_url', 'text', ('Page of the EU list.', 'EU-luettelon sivu.')),
    F('feed_url', 'text', ('Address of the feed.', 'Syötteen osoite.')),
    F('authors', 'list', ('Publisher.', 'Julkaisija.')),
    F('authors[].name', 'text', ('Its name.', 'Nimi.')),
    F('authors[].url', 'text', ('Its address.', 'Osoite.')),
    F('_credit', 'text', SOURCE_CREDIT),
    F('items', 'list', ('One new shortage each.', 'Yksi uusi häiriö kussakin.'), _NO_ITEMS),
    F('items[].id', 'text', ('Stable identifier.', 'Pysyvä tunniste.')),
    F('items[].url', 'text', ('Page of the ATC code.', 'ATC-koodin sivu.')),
    F('items[].title', 'text', ('Name, strength and ATC code.', 'Nimi, vahvuus ja ATC-koodi.')),
    F('items[].content_text', 'text', ('The facts as text.', 'Tiedot tekstinä.')),
    F('items[].date_published', 'time', ('First capture that showed the shortage.', 'Ensimmäinen tilannekuva, jossa häiriö näkyi.')),
    F('items[].tags', 'list', ('ATC code and match type.', 'ATC-koodi ja täsmäystyyppi.')),
]

CAPTURE = [
    F('NordicArticleNumber', 'text', VNR),
    F('Valid', 'code', VALID, FILLED, 'K · E'),
    F('UnavailableFrom', 'date', START, NOTICE),
    F('EndingDate', 'date', END, NOTICE),
    F('DateOfTheNotification', 'date', NOTIFIED, NOTICE),
    F('Updated', 'date', UPDATED),
    F('Company', 'text', COMPANY),
]

_UNUSED = ('null when Kela’s file was not used.', 'null, jos Kelan tiedostoa ei käytetty.')
LEDGER = [
    F('date', 'date', ('Day of the row.', 'Rivin päivä.')),
    F('vnr', 'text', VNR),
    F('group', 'code', GROUP, ('Empty: the register gives no group. null: the register does not have the VNR.', 'Tyhjä: rekisterissä ei ole ryhmää. null: rekisterissä ei ole VNR-numeroa.')),
    F('impact', 'code', (IMPACT_MEANING[0] + ' Old rows say critical for no_alternative.', IMPACT_MEANING[1] + ' Vanhoilla riveillä critical tarkoittaa no_alternative.'), FILLED, IMPACT + ' · critical'),
    F('alternatives', 'int', OTHERS, ('null when there is no group.', 'null, jos ryhmää ei ole.')),
    F('register_date', 'date', ('Date of the register used.', 'Käytetyn rekisterin päivä.')),
    F('shortages_sha256', 'text', ('SHA-256 of the shortage file used.', 'Käytetyn häiriötiedoston SHA-256.')),
    F('register_sha256', 'text', ('SHA-256 of the register file used.', 'Käytetyn rekisteritiedoston SHA-256.')),
    F('alternative_pack_size', 'code', SIZE_MEANING, ('null for veterinary medicines. ' + NOT_RECORDED[0], 'null eläinlääkkeillä. ' + NOT_RECORDED[1]), SIZE_VALUES),
    F('same_size_alternatives', 'int', SAME, ('null when it does not apply or cannot be told. ' + NOT_RECORDED[0], 'null, kun tieto ei koske pakkausta tai sitä ei voi päätellä. ' + NOT_RECORDED[1])),
    F('other_size_alternatives', 'int', OTHER, ('null when it does not apply or cannot be told. ' + NOT_RECORDED[0], 'null, kun tieto ei koske pakkausta tai sitä ei voi päätellä. ' + NOT_RECORDED[1])),
    F('same_size_holders', 'int', HOLDERS, ('null when it does not apply or cannot be told. ' + NOT_RECORDED[0], 'null, kun tieto ei koske pakkausta tai sitä ei voi päätellä. ' + NOT_RECORDED[1])),
    F('kanta_version', 'text', ('Kela release used.', 'Käytetty Kelan julkaisu.'), _UNUSED),
    F('kanta_sha256', 'text', ('SHA-256 of that release.', 'Julkaisun SHA-256.'), _UNUSED),
]

_ONLY_COMPANY = ('Only in company rows.', 'Vain company-riveillä.')
_ONLY_GROUP = ('Only in group rows.', 'Vain group-riveillä.')
COUNTS = [
    F('date', 'date', ('Day of the row.', 'Rivin päivä.')),
    F('type', 'code', ('What the row counts. unknown: a listed VNR that the register does not have.', 'Mitä rivi laskee. unknown: listalla oleva VNR, jota rekisterissä ei ole.'), FILLED, 'company · group · unknown'),
    F('register_date', 'date', ('Date of the register used.', 'Käytetyn rekisterin päivä.')),
    F('listed', 'int', ('Packages on the shortage list.', 'Saatavuushäiriölistalla olevat pakkaukset.'), ('In company and group rows.', 'company- ja group-riveillä.')),
    F('on_market', 'int', ('Packages on the market by the register. Not a stock count.', 'Rekisterin mukaan kaupan olevat pakkaukset. Ei varastosaldo.'), ('In company and group rows.', 'company- ja group-riveillä.')),
    F('company', 'text', ('Marketing authorisation holder.', 'Myyntiluvan haltija.'), _ONLY_COMPANY),
    F('listed_human', 'int', ('Listed packages for people.', 'Listalla olevat ihmislääkepakkaukset.'), _ONLY_COMPANY),
    F('listed_vet', 'int', ('Listed veterinary packages.', 'Listalla olevat eläinlääkepakkaukset.'), _ONLY_COMPANY),
    F('on_market_human', 'int', ('On the market, for people.', 'Kaupan olevat ihmislääkepakkaukset.'), _ONLY_COMPANY),
    F('on_market_vet', 'int', ('On the market, veterinary.', 'Kaupan olevat eläinlääkepakkaukset.'), _ONLY_COMPANY),
    F('group', 'code', GROUP, _ONLY_GROUP),
    F('alternatives', 'int', OTHERS, _ONLY_GROUP),
    F('holders_on_market', 'int', ('Holders with a package of the group on the market.', 'Haltijat, joilla on ryhmän pakkaus kaupan.'), ('Only in group rows. Missing in earlier days: not recorded.', 'Vain group-riveillä. Puuttuu aiemmilta päiviltä: ei tallennettu.')),
    F('holders_not_in_shortage', 'int', ('Holders with a package that is on the market and not short.', 'Haltijat, joilla on kaupan oleva pakkaus ilman häiriötä.'), ('Only in group rows. Missing in earlier days: not recorded.', 'Vain group-riveillä. Puuttuu aiemmilta päiviltä: ei tallennettu.')),
    F('vnr', 'text', VNR, ('Only in unknown rows.', 'Vain unknown-riveillä.'), optional=True),
]

_NO_VALUE = ('Empty: Kela’s file has no value.', 'Tyhjä: Kelan tiedostossa ei ole arvoa.')
KANTA = [
    F('vnr', 'text', VNR),
    F('substitution_group', 'code', ('Kela’s substitution group.', 'Kelan substituutioryhmä.'), _NO_VALUE),
    F('substitution_code', 'code', ('Substitution group and pack-size class.', 'Substituutioryhmä ja pakkauskokoluokka.'),
      ('Empty: no code. This is not the same as a different pack-size class.', 'Tyhjä: ei koodia. Se ei tarkoita eri pakkauskokoluokkaa.')),
    F('retail_price_incl_vat_cents', 'int', ('Retail price with VAT, in cents. The file also has the value 0.', 'Verollinen vähittäishinta sentteinä. Tiedostossa on myös arvoa 0.'), _NO_VALUE),
    F('reference_price_cents', 'int', ('Reference price, in cents.', 'Viitehinta sentteinä.'), _NO_VALUE),
    F('reimbursement_class', 'text', ('Reimbursement class codes, separated by semicolons.', 'Korvausluokkien koodit puolipisteillä eroteltuina.'), _NO_VALUE),
    F('leaving_market', 'code', ('1: leaving the market. 0: not.', '1: poistumassa kaupasta. 0: ei.'), _NO_VALUE, '1 · 0'),
]
