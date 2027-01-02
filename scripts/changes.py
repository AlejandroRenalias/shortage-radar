"""Weekly summary and Atom feeds built from the capture history."""
import hashlib
from datetime import date, datetime, timedelta
from xml.sax.saxutils import escape

from end_date import ON, SENTENCES
from gaps import is_gap
from packs import name_with_strength, strength_label
from periods import first_key, notice_key
from site_url import FEED_ID_URL, SITE_URL, page_url
from triage import package_numbers

TAG_BASE = 'tag:alejandrorenalias.github.io,2026:shortage-radar/'
WEEK_DAYS = 7
# A comparison capture further back than this is no longer "this week".
MAX_WEEK_WINDOW_DAYS = 10
FEED_DAYS = 14
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

TEXT = {
    'en': {
        'lang': 'en', 'file': 'feed.xml', 'author': 'Shortage Radar', 'title': 'Shortage Radar — Finland: changes',
        'rights': 'Data: Finnish Medicines Agency Fimea, CC BY 4.0. Selected, joined and transformed.',
        'subtitle': 'Observed changes: medicine shortages that appeared on or left the Fimea list in the last 14 days, and medicines that newly have no interchangeable package found in the data. Changes across a gap of more than 14 days between captures are left out.',
        'new': 'New on the list', 'left': 'Left the list', 'unknown': 'Unnamed package', 'company': 'Company',
        'since': 'Reported start', 'end': 'Estimated end', 'notified': 'Notification date', 'none': 'not given',
        'first_seen': lambda day, after: f'First seen in the capture of {day}' + (f' (not in the capture of {after})' if after else '') + '.',
        'last_seen': lambda last, day: f'Last listed in the capture of {last}; absent from the capture of {day}. Removal from the list is not proof that supply returned.',
        'critical': 'No interchangeable package found in the data',
        'critical_when': lambda day, after: f'In the capture of {day} (not yet in the capture of {after}), the check found no other qualifying package in this substitution group. A package qualifies when it is on the market by its market dates and not on that capture’s shortage list; the register’s own flags count only on the register’s own date.',
        'critical_advice': 'Talk to your pharmacist or doctor before your medicine runs out. “On the market” comes from the register and is not a pharmacy stock check.',
        'listed': 'Packages on the shortage list',
        'unobserved': lambda a, b: f'Not observed between {a} and {b}.',
    },
    'fi': {
        'lang': 'fi', 'file': 'feed-fi.xml', 'author': 'Saatavuustutka', 'title': 'Saatavuustutka — Suomi: muutokset',
        'rights': 'Aineisto: Lääkealan turvallisuus- ja kehittämiskeskus Fimea, CC BY 4.0. Aineistoa on valikoitu, yhdistetty ja muokattu.',
        'subtitle': 'Havaitut muutokset: Fimean listalle tulleet ja siltä poistuneet lääkkeiden saatavuushäiriöt viimeisen 14 päivän aikana sekä lääkkeet, joille aineistosta ei enää löydy vaihtokelpoista pakkausta. Muutoksia, joiden kohdalla tilannekuvien väli on yli 14 päivää, ei ole mukana.',
        'new': 'Uusi listalla', 'left': 'Poistui listalta', 'unknown': 'Nimetön pakkaus', 'company': 'Yritys',
        'since': 'Ilmoitettu alkamispäivä', 'end': 'Arvioitu päättymispäivä', 'notified': 'Ilmoituspäivä', 'none': 'ei ilmoitettu',
        'first_seen': lambda day, after: f'Havaittu ensimmäisen kerran tilannekuvassa {day}' + (f' (ei ollut tilannekuvassa {after})' if after else '') + '.',
        'last_seen': lambda last, day: f'Viimeksi listalla tilannekuvassa {last}; ei enää tilannekuvassa {day}. Listalta poistuminen ei todista, että lääkettä on taas saatavilla.',
        'critical': 'Aineistosta ei löydy vaihtokelpoista pakkausta',
        'critical_when': lambda day, after: f'Tilannekuvassa {day} (ei vielä tilannekuvassa {after}) tarkistus ei löytänyt tämän vaihtokelpoisuusryhmän muuta tarkistuksen täyttävää pakkausta. Pakkaus täyttää tarkistuksen, kun se on kaupan olon päivämäärien mukaan eikä ole tuon tilannekuvan saatavuushäiriölistalla; rekisterin omat merkinnät otetaan huomioon vain rekisterin omana päivänä.',
        'critical_advice': 'Kysy apteekista tai lääkäriltä, ennen kuin lääkkeesi loppuu. Tieto kaupan olosta tulee lääkerekisteristä, eikä se kerro apteekin varastosta.',
        'listed': 'Saatavuushäiriölistalla olevat pakkaukset',
        'unobserved': lambda a, b: f'Ei havaintoja välillä {a}–{b}.',
    },
}


def date_text(value, lang):
    """Dates as the site shows them: 21 Nov 2026 in English, 21.11.2026 in Finnish."""
    if not value:
        return ''
    d = date.fromisoformat(value)
    return f'{d.day}.{d.month}.{d.year}' if lang == 'fi' else f'{d.day} {MONTHS[d.month - 1]} {d.year}'


def _day(value):
    return date.fromisoformat(value)


def _shift(day, days):
    return (_day(day) - timedelta(days=days)).isoformat()


def _replaced(snapshots):
    """Return the check that tells whether a package had another record listed on a given capture."""
    listed = {day: {r['NordicArticleNumber'] for r in rows} for day, rows in snapshots}
    return lambda vnr, day: day is not None and vnr in listed.get(day, ())


def renumbered(es, snapshots):
    """{(capture, number)} of the numbers that came or went in a capture because one package has another number there: it is not new and has not left.
    Each number that went stands for one that came, so the packages before, plus the new and minus the left ones, are still the packages after."""
    numbers, out = package_numbers(es), set()
    listed = [(day, {r['NordicArticleNumber'] for r in rows}) for day, rows in snapshots]
    for (_, before), (day, after) in zip(listed, listed[1:]):
        went, came = {}, {}
        for found, changed in ((went, before - after), (came, after - before)):
            for number in sorted(changed & numbers.keys()):
                found.setdefault(numbers[number], []).append(number)
        out |= {(day, number) for package in went.keys() & came.keys() for pair in zip(went[package], came[package]) for number in pair}
    return out


def _arrivals_and_exits(es, snapshots, since):
    """New and removed events after `since`. A package whose record was only replaced by a changed one is not counted,
    also when the changed one has the new number of the package (package_number in triage.py)."""
    listed, same = _replaced(snapshots), renumbered(es, snapshots)
    new = [e for e in es if e['first_seen'] > since and not e['listed_at_first_capture'] and not listed(e['NordicArticleNumber'], e['first_seen_after'])
           and (e['first_seen'], e['NordicArticleNumber']) not in same]
    left = [e for e in es if e['removed_on'] and e['removed_on'] > since and not e.get('vnr_listed_at_removal') and (e['removed_on'], e['NordicArticleNumber']) not in same]
    return new, left


def week_events(es, snapshots, history):
    """(the capture compared with, the events that are new since it, the events that left since it), comparing the latest capture with the
    newest capture at least a week older; None when no such capture is close enough. The one rule for "new and left this week": the counts of
    week.json (week_summary) and the rows of the research page (research.py) both come from here."""
    latest = history[-1]
    cutoff = _shift(latest['date'], WEEK_DAYS)
    base = next((h for h in reversed(history) if h['date'] <= cutoff), None)
    if base is None or (_day(latest['date']) - _day(base['date'])).days > MAX_WEEK_WINDOW_DAYS:
        return None
    return (base, *_arrivals_and_exits(es, snapshots, base['date']))


def day_events(es, snapshots, before, day):
    """(new, left) of one capture: what changed from the capture `before` to the next one, `day`, by the rule of the week."""
    new, left = _arrivals_and_exits(es, snapshots, before)
    return [e for e in new if e['first_seen'] == day], [e for e in left if e['removed_on'] == day]


def week_summary(es, snapshots, history):
    """The counts of week_events, in packages (VNR); None when there are too few captures. `left_on_end` is how many of `left` were still listed on
    their last seen estimated end date (end_date.py): Fimea removes a notice after that date by itself, and many estimates share one date, so
    the list can fall by a hundred packages in one day at the end of a year."""
    found = week_events(es, snapshots, history)
    if found is None:
        return None
    base, new, left = found
    latest = history[-1]
    return {'from': base['date'], 'to': latest['date'], 'days': (_day(latest['date']) - _day(base['date'])).days,
            'new': len({e['NordicArticleNumber'] for e in new}), 'left': len({e['NordicArticleNumber'] for e in left}),
            'left_on_end': len({e['NordicArticleNumber'] for e in left if e.get('removed_vs_end') == ON}), 'count_from': base['count'], 'count_to': latest['count']}


def _entry_text(e, lang, kind):
    t = TEXT[lang]
    pack = (e.get('pack_label') or {}).get(lang) or e.get('pack', '')
    name = name_with_strength(e.get('name'), e.get('strength'), lang, pack) if e.get('name') else f"VNR {e['NordicArticleNumber']}"
    d = lambda value: date_text(value, lang)
    when = t['first_seen'](d(e['first_seen']), d(e['first_seen_after'])) if kind == 'new' else t['last_seen'](d(e['last_seen']), d(e['removed_on']))
    gaps = [t['unobserved'](d(g['from']), d(g['to'])) for g in e.get('gaps', [])]
    ended = [SENTENCES[e['removed_vs_end']][lang == 'fi']] if kind == 'left' and e.get('removed_vs_end') else []
    lines = [when, *ended, *gaps, f"{t['since']}: {d(e['UnavailableFrom']) or t['none']}", f"{t['end']}: {d(e['EndingDate']) or t['none']}", f"{t['notified']}: {d(e['DateOfTheNotification']) or t['none']}", f"{t['company']}: {e['Company']}", f"VNR: {e['NordicArticleNumber']}"]
    return f"{t[kind]}: {name}" + (f', {pack}' if pack else ''), '\n'.join(lines)


def _entry_id(e, kind):
    # The arrival is named by the first notice of the period, so a later edit of the start date does not make a feed reader show it again.
    key = '|'.join(first_key(e) if kind == 'new' else notice_key(e))
    return f"{TAG_BASE}{e['NordicArticleNumber']}/{hashlib.sha1(key.encode('utf-8')).hexdigest()[:10]}/{kind}"


def _critical_text(c, lang):
    t = TEXT[lang]
    d = lambda value: date_text(value, lang)
    name = ' '.join(x for x in (c.get('medicine'), strength_label(c.get('strength'), lang)) if x) or f"VNR {c['vnrs'][0]}"
    def package(p):
        pack = (p.get('pack_label') or {}).get(lang, '')
        return ', '.join(x for x in (name_with_strength(p['name'], p['strength'], lang, pack), pack, f"VNR {p['vnr']}") if x)
    return f"{t['critical']}: {name}", '\n'.join([t['critical_when'](d(c['date']), d(c['after'])), t['critical_advice'], f"{t['listed']}: {'; '.join(map(package, c['packages']))}"])


def feeds(es, snapshots, history, critical=()):
    """Return {'feed.xml': ..., 'feed-fi.xml': ...} with one entry per new and per removed event in the last 14 days, and one per
    substitution group that newly has no interchangeable product on the market (`critical`); newest first.
    The days are the only limit: 14 days often have more than 200 changes, and a limit on the number of entries would drop the oldest without a word.
    A change between two captures more than MAX_GAP_DAYS apart is left out: when it happened is unknown, so it is not dated in the last 14 days."""
    latest = history[-1]['date']
    cutoff = _shift(latest, FEED_DAYS)
    new, left = _arrivals_and_exits(es, snapshots, cutoff)
    new = [e for e in new if not is_gap(e['first_seen_after'], e['first_seen'])]
    left = [e for e in left if not e['removed_after_gap']]
    entries = [(e['first_seen'], 'new', e) for e in new] + [(e['removed_on'], 'left', e) for e in left]
    entries += [(c['date'], 'critical', c) for c in critical if c['date'] > cutoff]
    entries.sort(key=lambda x: (x[0], x[1], x[2].get('NordicArticleNumber') or x[2].get('group')), reverse=True)
    out = {}
    for lang, t in TEXT.items():
        parts = ['<?xml version="1.0" encoding="utf-8"?>', f'<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="{lang}">',
                 f'<id>{FEED_ID_URL}{t["file"]}</id>', f'<title>{escape(t["title"])}</title>', f'<subtitle>{escape(t["subtitle"])}</subtitle>',
                 f'<updated>{latest}T00:00:00Z</updated>', f'<link rel="self" type="application/atom+xml" href="{SITE_URL}{t["file"]}"/>', f'<link rel="alternate" type="text/html" href="{SITE_URL}"/>',
                 f'<author><name>{t["author"]}</name>' + f'<uri>{SITE_URL}</uri></author>', '<rights>' + t['rights'] + '</rights>']
        for day, kind, e in entries:
            if kind == 'critical':
                title, body = _critical_text(e, lang)
                parts.append(f'<entry><id>{TAG_BASE}group/{e["group"]}/{e["date"]}/critical</id><title>{escape(title)}</title><updated>{day}T00:00:00Z</updated><link rel="alternate" type="text/html" href="{page_url("medicine.html")}?vnr={e["vnrs"][0]}"/><summary type="text">{escape(body)}</summary></entry>')
                continue
            title, body = _entry_text(e, lang, kind)
            parts.append(f'<entry><id>{_entry_id(e, kind)}</id><title>{escape(title)}</title><updated>{day}T00:00:00Z</updated><link rel="alternate" type="text/html" href="{page_url("medicine.html")}?vnr={e['NordicArticleNumber']}"/><summary type="text">{escape(body)}</summary></entry>')
        parts.append('</feed>')
        out[t['file']] = '\n'.join(parts) + '\n'
    return out
