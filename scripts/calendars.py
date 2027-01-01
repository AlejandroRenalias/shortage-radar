"""A calendar file for each package that has been on the list (site/c/fi/<number>.ics and site/c/en/<number>.ics), for a calendar to subscribe to.

A calendar asks for its file again from time to time, so its days move when the list changes. It holds the days of the notice that stands for the
package now, the one that the medicine page shows (lib.js, lookup):
- on the list: the reported start, and the company's estimated end when there is one;
- off the list: the first saved list without the package.
No day says that the package is available. Every text says the day of the list it is from and the day of the last check for a new one: a calendar can stop asking,
and only the day of the check shows it, because the list keeps its day while Fimea has no new one.

There is one file for every number that a package has had (its notices' number, its number in the register and its old numbers), so that the address
in a calendar keeps working when the register gives the package a new number. The files are written from the published p/NN.json, read back from disk.
The build never fails because of this module: after an error there are no calendar files, and the medicine page does not offer them.
"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from changes import date_text
from medicine_pages import package_number, representative
from packs import name_with_strength
from site_url import SITE_URL
from triage import one_per_vnr, real_day

HOST = SITE_URL.split('//')[1].strip('/')
LANGS = ('fi', 'en')
TEXTS = {
    'en': {
        'calendar': 'Shortage: {name}',
        'start': 'Reported start of shortage: {name}',
        'end': 'Company’s estimated end of shortage: {name}',
        'left': 'No longer on Fimea’s shortage list: {name}',
        'start_text': 'The company told Fimea that the shortage starts on this day.',
        'end_text': 'This is the company’s estimate and it can change. It does not mean that a pharmacy has the package on this day.',
        'end_passed': 'This day has passed, and the package was still on the list on {day}.',
        'left_text': 'The first saved list without the package is from this day. This does not mean that a pharmacy has it.',
        'left_gap': 'The package left the list after {seen} and by this day. This does not mean that a pharmacy has it.',
        'ask': 'Ask your pharmacy.',
        'as_of': 'From Fimea’s list of {day}.',
        'checked': 'Shortage Radar last checked for a new list on {checked}. If that check was more than a week ago, these dates may be out of date.',
        'unchecked': 'If this date is old, Fimea may not have a newer list, or your calendar may have stopped updating.',
        'source': 'Source: Fimea, CC BY 4.0. Shortage Radar selected and changed the data. Not medical advice.',
        'about': 'Days that companies have reported to Fimea. This calendar does not show pharmacy stock.',
    },
    'fi': {
        'calendar': 'Saatavuushäiriö: {name}',
        'start': 'Saatavuushäiriön ilmoitettu alku: {name}',
        'end': 'Yrityksen arvio häiriön päättymisestä: {name}',
        'left': 'Ei enää Fimean häiriölistalla: {name}',
        'start_text': 'Yritys on ilmoittanut Fimealle, että saatavuushäiriö alkaa tänä päivänä.',
        'end_text': 'Tämä on yrityksen arvio, ja se voi muuttua. Se ei tarkoita, että apteekissa on pakkausta tänä päivänä.',
        'end_passed': 'Tämä päivä on mennyt, ja pakkaus oli edelleen listalla {day}.',
        'left_text': 'Ensimmäinen tallennettu lista ilman pakkausta on tältä päivältä. Se ei tarkoita, että apteekissa on pakkausta.',
        'left_gap': 'Pakkaus poistui listalta päivän {seen} jälkeen ja viimeistään tänä päivänä. Se ei tarkoita, että apteekissa on pakkausta.',
        'ask': 'Kysy apteekista.',
        'as_of': 'Tiedot ovat Fimean listalta {day}.',
        'checked': 'Saatavuustutka tarkisti viimeksi {checked}, onko uutta listaa. Jos tarkistuksesta on yli viikko, nämä päivät voivat olla vanhentuneita.',
        'unchecked': 'Jos päivä on vanha, Fimealla ei ehkä ole uudempaa listaa tai kalenterisi ei ehkä enää päivity.',
        'source': 'Lähde: Fimea, CC BY 4.0. Saatavuustutka on valinnut ja muokannut tietoja. Ei lääketieteellinen neuvo.',
        'about': 'Päiviä, jotka yritykset ovat ilmoittaneet Fimealle. Kalenteri ei näytä apteekkien varastotietoja.',
    },
}


def standing_notice(notices):
    """The notice that stands for the package, as in lib.js lookup: a current one first, else the most recently seen one."""
    current = sorted((e for e in notices if not e['removed_on']), key=lambda e: e['NordicArticleNumber'])
    return one_per_vnr(current, package_number)[0] if current else representative(notices)


def days_of(e, snapshot_date):
    """[(kind, day, text key, values)] of the notice `e`."""
    if e['removed_on']:
        gone = real_day(e['removed_on'])
        return [('left', gone, 'left_gap' if e.get('removed_after_gap') else 'left_text', {'seen': e['last_seen']})] if gone else []
    start, end = real_day(e.get('UnavailableFrom')), real_day(e.get('EndingDate'))
    out = [('start', start, 'start_text', {})] if start else []
    if end:
        out.append(('end', end, 'end_passed' if end < date.fromisoformat(snapshot_date) else 'end_text', {'day': snapshot_date}))
    return out


def escape(text):
    return text.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\n', '\\n')


def fold(line):
    """A line of at most 75 bytes, continued on lines that start with a space (RFC 5545, 3.1); a letter is never cut in two."""
    out, size = [''], 0
    for char in line:
        n = len(char.encode('utf-8'))
        if size + n > (75 if len(out) == 1 else 74):
            out.append('')
            size = 0
        out[-1] += char
        size += n
    return '\r\n '.join(out)


def calendar(number, e, snapshot_date, lang, built, checked=None):
    """The text of the calendar file of one package number, from the notice `e` that stands for the package. `built` is the time of the build, the revision of the events: the list
    can change twice in a day. `checked` is the day of the last successful check (`last_checked`), None when it is not known; one before the day of the list is not used. There is no METHOD, because the file is a calendar to read and not a scheduling message, which would need an organizer (RFC 5546, 3.2.1)."""
    t, stamp = TEXTS[lang], datetime.fromisoformat(built).astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    pack = (e.get('pack_label') or {}).get(lang) or e.get('pack') or ''
    name = ', '.join(filter(None, (name_with_strength(e.get('name') or number, e.get('strength') or '', lang, pack), pack)))
    known = real_day(checked) and checked >= snapshot_date
    as_of = f"{t['as_of'].format(day=date_text(snapshot_date, lang))} {t['checked'].format(checked=date_text(checked, lang)) if known else t['unchecked']}"
    page = f'{SITE_URL}medicine.html?vnr={number}'
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Shortage Radar//Medicine shortages in Finland//' + lang.upper(), 'CALSCALE:GREGORIAN',
             'NAME:' + escape(t['calendar'].format(name=name)), 'X-WR-CALNAME:' + escape(t['calendar'].format(name=name)), 'X-WR-CALDESC:' + escape(t['about']),
             'REFRESH-INTERVAL;VALUE=DURATION:PT12H', 'X-PUBLISHED-TTL:PT12H']
    for kind, day, key, values in days_of(e, snapshot_date):
        text = ' '.join((t[key].format(**{k: date_text(v, lang) for k, v in values.items()}), t['ask'])) + '\n\n' + as_of + '\n' + t['source'] + '\n' + page
        # The same identity while the day moves: the calendar moves the day instead of adding another.
        lines += ['BEGIN:VEVENT', f'UID:{number}-{kind}@{HOST}', 'DTSTAMP:' + stamp, 'LAST-MODIFIED:' + stamp, f'DTSTART;VALUE=DATE:{day:%Y%m%d}', f'DTEND;VALUE=DATE:{day + timedelta(1):%Y%m%d}',
                  'SUMMARY:' + escape(t[kind].format(name=name)), 'DESCRIPTION:' + escape(text), 'URL:' + page, 'TRANSP:TRANSPARENT', 'CLASS:PRIVATE', 'END:VEVENT']
    return '\r\n'.join(fold(line) for line in lines + ['END:VCALENDAR']) + '\r\n'


def published_notices(site, built):
    """({number: its notices}, the day of the list) from every p/NN.json, as the medicine page finds them (lib.js, packageMatches)."""
    by_number, days, files = {}, set(), 0
    for path in sorted((Path(site) / 'p').glob('[0-9][0-9].json')):
        shard = json.loads(path.read_text(encoding='utf-8'))
        if shard.get('generated_at') != built:
            raise ValueError('p/NN.json and the calendars come from different builds')
        days.add(shard['snapshot_date'])
        files += 1
        for e in shard['events'] + shard.get('linked_events', []):
            for number in {e['NordicArticleNumber'], package_number(e), *(e.get('package_aliases') or [])}:
                mine = by_number.setdefault(number, [])
                e not in mine and mine.append(e)   # a notice is in the shard of each of its numbers
    if files != 100:
        raise ValueError(f'{files} of the 100 files p/NN.json are there')
    if len(days) != 1:
        raise ValueError('p/NN.json holds lists of different days')
    return by_number, days.pop()


def publish_calendars(site, meta):
    """Write site/c/<language>/<number>.ics. Never raises; old files go first, and after an error none is left."""
    folder, count = Path(site) / 'c', 0

    def clear():
        for old in folder.glob('*/*.ics'):
            old.unlink()
    try:
        clear()
        by_number, day = published_notices(site, meta['generated_at'])
        files = {(lang, number): calendar(number, standing_notice(notices), day, lang, meta['generated_at'], meta.get('last_checked')) for number, notices in by_number.items() if number.isdigit() and len(number) == 6 for lang in LANGS}
        for lang in LANGS:
            (folder / lang).mkdir(parents=True, exist_ok=True)
        for (lang, number), text in files.items():
            (folder / lang / f'{number}.ics').write_text(text, encoding='utf-8', newline='')
        count = len(files)
    except Exception as error:
        print(f'::warning::Calendars not built: {type(error).__name__}: {ascii(str(error))}')
        try:
            clear()
        except OSError:
            pass
    print(f'calendar files: {count}')
    return count
