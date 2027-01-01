"""Research page (site/research.html): questions answered one at a time from data the build already holds. Each question is built on its own;
a question whose data cannot be used is null in r/summary.json, a `::warning::` is printed, and the page leaves it out.

`a` Which medicines have no other pack of the same medicine outside the shortage list?
    The same medicine is the same active substances, strength and dosage form, read from the Kanta release that pack_size.py verified for the
    day (kanta.medicines). A medicine counts when it has an ongoing notice and no other pack of it is off the shortage file (upcoming notices
    are on the file too) and not ruled out of the market by the Fimea register. The other packs are looked for in both Kanta and the register,
    because a pack can be in one only (a special licence pack is not in Kanta). Nor may any package of the Fimea substitution group of its
    listed packs be so. Only human medicines. Whenever the data does not tell, the medicine does not count: a pack of a strength written in
    another way, a pack without a form, a pack the register does not know, the same ATC code under another substance number. A false
    "no other pack" is worse than a missed one.
`b` How long after the estimated end date do notices leave the list? Totals only: no company, medicine or group.
    One listing period for each package (an absence of MERGE_DAYS days or less does not split it) in the captures after the last long gap.
    The estimate is the first end date the archive shows for the period; periods count when that date is not before the first sight and at
    least WINDOW_DAYS days before the latest capture. A package left on one of the days after the last capture with it, up to
    the first one without it. The outcome compares the estimate with those days, and a period whose days have different outcomes is not counted:
    `uncertain` says how many these are. A package still listed at the latest capture always counts as later, and the days until that capture are a
    lower limit. Leaving the list often only means that the date passed.
`c` What changed this week? The packages of changes.week_events, the same rule and numbers as week.json (home and Trends pages).
`d` How long until a package leaves the list, by medicine group (the first letter of the ATC code)? The median time from the reported start to the first capture
    without the package, by Kaplan-Meier: a shortage that is still listed is not dropped and not counted as having left, it is known to last at least
    its age so far. A shortage that began before the first capture counts only from the age it had then. The listing periods are those of b.
    Only groups with MIN_ENDED shortages that left the list are shown, in the order of the ATC code, never by length.
`e` Which medicines have come back? Packages with two or more listing periods; an absence of MERGE_DAYS days or less (the days between the
    two captures that list the package) is not a return. Question d uses the same periods. Beside it, totals only: how often a package that left
    the list was on it again within BACK_DAYS days (back_within). There every absence counts, also a short one, each time a package leaves.
`f` How often does the estimated end date move? Totals only. The notices listed in one capture, the start, followed to the latest one, also
    those that left. The start is the capture nearest to MOVE_DAYS days before the latest (at most MOVE_SLACK days off; a tie takes the earlier
    one), and the page gives its date and the true number of days. A notice is one shortage period of build.events (periods.continued), and a
    move is a change of its end date, first seen after the start, that build.end_date_changes counts (history_cards.counted_changes), so there is
    no second rule for either. Saved captures can miss moves: a date moved and moved back between two of them, and a notice that leaves the list
    and returns is a new one. Without figures the file gives the reason: the captures are too short, more than gaps.MAX_GAP_DAYS lie between two
    of them, none is near enough to the start, or there are fewer than MIN_CASES notices. The page withholds them too when its data is stale.
    This is not the count of the Trends page, which is the notices on the list now that have changed at any time in the captures.
`g` Do the other packs of the group go on the list next? Totals only. A case is one Fimea substitution group in one capture that newly lists a human
    package of it (the listing periods of e). Its other packs are the available alternatives of that capture (triage.is_available_alternative). They
    are followed for FOLLOW_DAYS days, and a case counts only when the captures reach that far. It says what the list did, not why, and not that a
    pack off the list was available. The groups and market dates are today's, so a pack that has left the register since is missing.

The file is checked against the published current.json and week.json, read back from disk; any difference withholds it. The build never
fails because of this module.
"""
import hashlib
import json
import math
import re
import statistics
import unicodedata
from collections import Counter
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

import kanta
from changes import week_events
from end_date import OFF, ON, UNKNOWN
from gaps import add_capture, days_between, is_gap
from history_cards import counted_changes
from triage import is_available_alternative, medicine_name, one_per_vnr, package_numbers, with_package_number

# r/summary.json keeps the version and the keys that a page loaded before a deploy accepts; a later question has its own file.
V = 2
MOVES_V = 1
# r/left-end.json (`end` is null without a week): whether the packages that left in the week were on the list on their estimated end date (end_date.py). It is not in summary.json,
# whose `reached` keeps the meaning that a page loaded before a deploy reads.
END_V = 1
# r/next-listed.json: question g (null without an answer).
NEXT_V = 1
META_KEYS = ('archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked')
# r/end-dates.json: `uncertain` beside question b, the periods that are not counted in it (null without an answer).
ENDS_V = 1
# r/came-back.json: `back` beside question e (null without an answer).
BACK_V = 1
QUESTIONS = ('a', 'b', 'c', 'd', 'e', 'f', 'g')
MERGE_DAYS = 7
MIN_ATC_AGREEMENT = 0.95
WINDOW_DAYS = 14
# With fewer periods than this, shares say too little and question b is left out.
MIN_CASES = 50
# Fewer ended shortages than this say too little about a group (or all together, MIN_ENDED_ALL), and the group is left out.
MIN_ENDED = 14
MIN_ENDED_ALL = 30
# Fewer days of archive than this cannot show a return.
MIN_ARCHIVE_DAYS = 2 * MERGE_DAYS
Z95 = 1.96
# Question f: the window, and how far from it the start capture may be.
MOVE_DAYS = 30
MOVE_SLACK = 5
# The upper limits of the bands of a later move, in days; the last band has none.
MOVE_BANDS = (14, 30, 90)
# Question g: how long the other packs are followed.
FOLLOW_DAYS = 30
# Beside question e: how long a package that left is followed.
BACK_DAYS = 30

# ---- Strength: the free text of Kanta, e.g. "50 mg", "50mg", "0,5 mg/ml", "20/12,5 mg", "100 000 IU".
_MASS = {'g': 1000, 'mg': 1, 'mikrog': Fraction(1, 1000), 'mcg': Fraction(1, 1000), 'µg': Fraction(1, 1000), 'μg': Fraction(1, 1000)}
# "20 mg per capsule" and "20 mg/kapseli" are the amount in one unit of the form, the same as "20 mg". Volumes and doses ("/ml", "/annos") stay.
_PER_UNIT = re.compile(r'(?:/|per)(?:kova|pehmeä|hard|soft)?(?:depottabletti|purutabletti|resoribletti|poretabletti|tabletti|tablet|kapseli|kapsel|capsule|annospussi|pussi|sachet|'
                       r'injektiopullo|vial|ampulli|ampoule|esitäytettyruisku|ruisku|syringe|esitäytettykynä|kynä|laastari|patch|peräpuikko|puikko)s?(?![a-zåäö])')
# The one positive sign of a homeopathic product in the register: a strength written as potencies ("D6", "C30", "DN, M, CM", "6 D-potenssia").
# The register has no homeopathy flag, and a missing substance or ATC code says nothing.
_POTENCY = r'(?:(?:d|dh|c|ch|ck|lm|q) ?(?:\d+|[ivx]+(?:-[ivx]+)?)|m|cm|xm|mm|\d+)'
_HOMEOPATHIC = re.compile(rf'\d+ ?d-potenssia|(?=(?:d|dh|c|ch|ck|lm) ?\d){_POTENCY}(?:(?: ?[,/-] ?| ){_POTENCY})*[.,]?')
_TOKEN = re.compile(r'(\d+(?:\.\d+)?)|(?<![a-z])(mikrog|mcg|µg|μg|mg|g)(?![a-z])')


def strength_signature(text):
    """(the text with every number as `#` and every mass unit of an amount as `mg`, the numbers, in mg where they are masses); None for no text.
    Two strengths with the same signature are the same strength. Spaces, the decimal comma, g/mg/mikrog and KY/IU (international units) do not matter."""
    text = unicodedata.normalize('NFC', text or '').casefold().replace(',', '.')
    text = re.sub(r'(?<![\d.])(\d{1,3})((?: \d{3})+)(?!\d)', lambda m: m[1] + m[2].replace(' ', ''), text)
    text = re.sub(r'(?<![^\W\d_])ky(?![^\W\d_])', 'iu', text)
    text = _PER_UNIT.sub('', re.sub(r'\s+', '', text))
    if not text:
        return None
    shape, numbers, waiting, end = [], [], [], 0
    for m in _TOKEN.finditer(text):
        between = text[end:m.start()]
        shape.append(between)
        end = m.end()
        if m[1]:
            waiting.append(len(numbers))
            numbers.append(Fraction(m[1]))
            shape.append('#')
        elif waiting and not between.endswith('/'):
            # The unit of the amounts before it ("20/12.5mg" is two amounts in mg).
            for i in waiting:
                numbers[i] *= _MASS[m[2]]
            waiting = []
            shape.append('mg')
        else:
            shape.append(m[2])      # the unit under the line ("mg/g"): not an amount
    shape.append(text[end:])
    return ''.join(shape), tuple(numbers)


def strengths_differ(a, b):
    """Are two strength texts surely different? Only when both are written the same way and the numbers differ. "20 mg/ml" and "20 mg/g",
    or "50 mg/5 ml" and "10 mg/ml", are not sure; nor are two amounts for a quantity with the same ratio ("50 mg/5 ml", "100 mg/10 ml")."""
    a, b = strength_signature(a), strength_signature(b)
    if a is None or b is None or a[0] != b[0] or a[1] == b[1]:
        return False
    if re.fullmatch(r'#[^#/+]*/#[^#/+]*', a[0]) and a[1][1] and b[1][1]:
        return a[1][0] / a[1][1] != b[1][0] / b[1][1]
    return True


def is_homeopathic(strength):
    return bool(_HOMEOPATHIC.fullmatch(' '.join((strength or '').casefold().split())))


def form_label(text):
    """A dosage form text without differences of case and spacing."""
    return re.sub(r' ?([,/-]) ?', r'\1', ' '.join(unicodedata.normalize('NFC', text or '').casefold().split()))


def forms_differ(product, codes, label):
    """Is a register product surely of another dosage form than a listed package with the form codes `codes` and the form text `label`?
    The same code or the same text is the same form; without a code and a text on either side nothing is sure."""
    if product.get('form_id') and product['form_id'] in codes:
        return False
    theirs, mine = form_label(product['form']), form_label(label)
    return theirs != mine and bool(theirs or (codes and product.get('form_id'))) and bool(mine or (codes and product.get('form_id')))


# ---- Names, the same for a and c.
def _capital(text):
    return text[:1].upper() + text[1:]


def names(event, med=None):
    """{'fi', 'en'}: the active substances (Finnish from Kanta, English from the register); the product name when they are not known, or
    for a mixture of more than two."""
    trade = event.get('name') or f"VNR {event['NordicArticleNumber']}"
    finnish = list(dict.fromkeys((med or {}).get('substance_fi') or []))
    english = medicine_name(event.get('substances', ''))
    return {'fi': _capital(' + '.join(finnish)) if 0 < len(finnish) <= 2 else trade, 'en': _capital(english) if english else trade}


def _row(event, med):
    """The strength is the register's; where the register gives none (one product with several strengths), the package's own from Kanta;
    '' when neither tells, and then the row is not shown."""
    strength = (event.get('strength') or '').strip() or (med or {}).get('strength', '')
    return {'vnr': event['NordicArticleNumber'], 'name': names(event, med), 'strength': strength, 'form': event.get('form', '')}


def substance_words(names):
    """What tells the substances of two sources apart when in doubt: the first word of each name, so salts, esters and water of
    crystallisation ("Quetiapine fumarate", "Quetiapine") do not."""
    return frozenset(name.casefold().split()[0] for name in names if name.strip())


def check_atc(current, medicines):
    """The ATC codes of Kanta are used to find other packs: they must be the register's for the listed packages."""
    pairs = [(e['atc'], med['atc']) for e in current if e.get('atc') and (med := medicine_of(medicines, e))]
    same = sum(a == b for a, b in pairs)
    if not pairs or same < MIN_ATC_AGREEMENT * len(pairs):
        raise ValueError(f'The ATC code of Kanta is the register\'s for only {same} of {len(pairs)} listed notices')


def medicine_of(medicines, event):
    """The Kanta entry of the listed package: by its own number, or by the number that the register has checked to be the same package."""
    return medicines.get(event.get('package_vnr') or event['NordicArticleNumber']) or medicines.get(event['NordicArticleNumber'])


# ---- Identity: which numbers are the listed packages, and which others could be on the market. pack_size.py uses the same two.
def listed_numbers(current):
    """A package is the listed one by its own number, or by a number that build.register has checked to be the same package (`package_vnr`,
    `package_aliases`). A register record that merely names a listed number as an old one is another package until that is checked."""
    listed = {e['NordicArticleNumber'] for e in current}
    listed |= {e['package_vnr'] for e in current if e.get('package_vnr')}
    return listed | {number for e in current for number in e.get('package_aliases') or []}


def could_be_free(vnr, listed, register_packs):
    """Not on the shortage file and not surely off the market. A package the register does not know could be."""
    record = register_packs.get(vnr)
    return vnr not in listed and (record is None or record['market'] != 'no')


# ---- a
def question_a(current, register_packs, members, medicines):
    """{'count', 'total', 'rows'}: of `total` medicines with an ongoing notice, `count` have no other pack. `current` are the notices on the
    list, `register_packs` and `members` come from build.register, `medicines` from kanta.medicines."""
    check_atc(current, medicines)
    listed = listed_numbers(current)

    free_by_substances, free_by_atc, unplaced = {}, {}, []
    for vnr, m in medicines.items():
        if m['human'] is False or not could_be_free(vnr, listed, register_packs):
            continue
        if m['substances']:
            free_by_substances.setdefault(m['substances'], []).append(m)
        if len(m['atc']) >= 7:
            free_by_atc.setdefault(m['atc'], []).append(m)
        elif not m['substances']:
            unplaced.append(m)     # nothing says what it is: it could be any medicine of its form and strength

    register_by_words, register_by_atc, register_partial, register_homeopathic = {}, {}, [], []
    for key, record in register_packs.items():
        if not could_be_free(key, listed, register_packs):
            continue
        for p in record['products']:
            if p['human'] is False:
                continue
            words = substance_words(p['substances'])
            if is_homeopathic(p['strength']):
                register_homeopathic.append(p)
            elif words and p['atc']:
                register_by_words.setdefault(words, []).append(p)
                register_by_atc.setdefault(p['atc'], []).append(p)
            else:
                register_partial.append(p)     # the substance or the ATC code is missing: it could be any medicine

    def other_in_register(med, event):
        own = register_packs.get(event.get('package_vnr') or event['NordicArticleNumber']) or register_packs.get(event['NordicArticleNumber']) or {'products': []}
        # Where records of one number disagree, the notice has only the fields they share: every record of the number speaks for the package.
        wordsets = {substance_words((event.get('substances') or '').split(', '))} | {substance_words(p['substances']) for p in own['products']}
        strength = (event.get('strength') or '').strip() or med['strength']
        codes = {p['form_id'] for p in own['products'] if p.get('form_id')}
        # A homeopathic product could be this medicine only if its potency is written as the very strength.
        homeopathic = [p for p in register_homeopathic if strength_signature(p['strength']) == strength_signature(strength)]
        same = [p for words in wordsets for p in register_by_words.get(words, [])] + register_by_atc.get(event.get('atc'), []) + register_by_atc.get(med['atc'], []) + register_partial + homeopathic
        return any(not forms_differ(p, codes, event.get('form', '')) and not strengths_differ(p['strength'], strength) for p in same)

    def other_pack(med, event):
        if other_in_register(med, event):
            return True
        same = free_by_substances.get(med['substances'], []) + free_by_atc.get(med['atc'], []) + unplaced
        if any((not m['form'] or m['form'] == med['form']) and not strengths_differ(m['strength'], med['strength']) for m in same):
            return True
        if event.get('substitution_group') is None:
            return True     # the records of the number disagree on the group, so it is not known: do not say there is no other pack
        own = {event['NordicArticleNumber'], event.get('package_vnr')}
        record = register_packs.get(event.get('package_vnr') or event['NordicArticleNumber']) or {'products': []}
        groups = {event['substitution_group']} | {p['group'] for p in record['products'] if p.get('group')}
        return any(p['vnr'] not in own and could_be_free(p['vnr'], listed, register_packs) for group in groups if group for p in members.get(group, []))

    found = {}
    for e in one_per_vnr(current):
        if e.get('Valid') != 'K' or (e.get('atc') or '').startswith('Q'):
            continue
        med = medicine_of(medicines, e)
        if not med or med['human'] is not True or not med['substances'] or not med['form'] or strength_signature(med['strength']) is None:
            continue    # the data does not tell which medicine this is
        key = (med['substances'], strength_signature(med['strength']), med['form'])
        group = found.setdefault(key, {'events': [], 'other': False})
        group['events'].append((e, med))
        group['other'] = group['other'] or other_pack(med, e)
    rows = []
    for group in found.values():
        if group['other']:
            continue
        events = sorted(group['events'], key=lambda x: (x[0]['EndingDate'], x[0]['NordicArticleNumber']))
        rows.append(dict(_row(*events[0]), packs=len(events), end=events[0][0]['EndingDate']))
    rows.sort(key=lambda r: (-r['packs'], r['end'], r['name']['fi'].casefold(), r['strength'], r['vnr']))
    return {'count': len(rows), 'total': len(found), 'rows': rows}


# ---- b
def recent_run(snapshots):
    """The captures after the last gap longer than gaps.MAX_GAP_DAYS."""
    spans, previous = [], None
    for day, _ in snapshots:
        add_capture(spans, previous, day)
        previous = day
    return [(d, rows) for d, rows in snapshots if d >= spans[-1]['first_seen']]


def listing_periods(captures, observed=False):
    """[(vnr, [index of each capture that lists it])]: one period for each stretch on the list; an absence is not a new period when the next
    capture with the package is at most MERGE_DAYS days after the last one with it. With `observed` the absence is the days strictly between
    the two captures that list the package, so that a package back after an interval of MERGE_DAYS + 1 days (seven days missing) is still
    one period; question b keeps the interval."""
    allowed = MERGE_DAYS + (1 if observed else 0)
    days = [d for d, _ in captures]
    seen = {}
    for i, (_, rows) in enumerate(captures):
        for vnr in {r['NordicArticleNumber'] for r in rows}:
            seen.setdefault(vnr, []).append(i)
    out = []
    for vnr, found in sorted(seen.items()):
        period = [found[0]]
        for i in found[1:]:
            if i == period[-1] + 1 or days_between(days[period[-1]], days[i]) <= allowed:
                period.append(i)
            else:
                out.append((vnr, period))
                period = [i]
        out.append((vnr, period))
    return out


def question_b(snapshots):
    """Totals of how the first estimated end date of each period compares with the day the package left the list; None with too few periods.
    Every total is of the `n` periods whose outcome is certain. `within_after` has those that certainly left after the date."""
    captures = recent_run(snapshots)
    days = [d for d, _ in captures]
    last = days[-1]
    notices = [{} for _ in captures]
    for i, (_, rows) in enumerate(captures):
        for r in rows:
            notices[i].setdefault(r['NordicArticleNumber'], []).append(r)
    timing = lambda late: 'later' if late > WINDOW_DAYS else 'earlier' if late < -WINDOW_DAYS else 'within'
    cases, estimates, uncertain = [], [], 0
    for vnr, period in listing_periods(captures):
        first = period[0]
        estimate = one_per_vnr(notices[first][vnr])[0]['EndingDate']
        if not (days[first] <= estimate and days_between(estimate, last) >= WINDOW_DAYS):
            continue
        gone = days[period[-1] + 1] if period[-1] + 1 < len(days) else None
        # The first day off the list is one of the days after the last capture with the package, up to the first one without it. `late` is the least that it can be past the estimate.
        late, most = (days_between(estimate, days[period[-1]]) + 1, days_between(estimate, gone)) if gone else (days_between(estimate, last), None)
        # Still listed: it has not left near its date, whatever the days so far (at least WINDOW_DAYS).
        outcome = 'later' if gone is None else timing(late)
        if gone and timing(most) != outcome:
            uncertain += 1
            continue
        cases.append((outcome, late, gone))
        estimates.append(estimate)
    if len(cases) < MIN_CASES:
        return None
    count = lambda name: sum(c[0] == name for c in cases)
    later = [c for c in cases if c[0] == 'later']
    return {'n': len(cases), 'uncertain': uncertain, 'from': min(estimates), 'to': max(estimates), 'first_capture': days[0], 'last_capture': last,
            'within': count('within'), 'within_after': sum(c[0] == 'within' and c[2] is not None and c[1] > 0 for c in cases),
            'later': len(later), 'later_listed': sum(c[2] is None for c in later), 'earlier': count('earlier'),
            'median_late': int(statistics.median(c[1] for c in later)) if later else None}


# ---- c
def question_c(events, snapshots, history, medicines, no_other=()):
    """The packages that changes.week_events counts, one row for each medicine, strength, form and outcome. `no_other` are the rows of
    question a: a new row of such a medicine is marked and comes first. A package whose strength is not known is counted but has no row
    (`new_unlisted`, `left_unlisted`), because its row could not be told from that of another strength."""
    found = week_events(events, snapshots, history)
    if found is None:
        return None
    base, new, left = found
    marked = {(r['name']['fi'], r['strength'], r['form']) for r in no_other}

    def packages(chosen):
        latest = {}     # one event for each package: the latest that was seen
        for e in sorted(chosen, key=lambda e: (e['first_seen'], e.get('DateOfTheNotification', ''))):
            latest[e['NordicArticleNumber']] = e
        return [latest[v] for v in sorted(latest)]

    def rows(chosen, describe):
        out = {}
        for e in chosen:
            facts = describe(e)
            row = dict(_row(e, medicine_of(medicines, e)), **facts)
            if not row['strength']:
                continue
            key = (row['name']['fi'], row['name']['en'], row['strength'], row['form'], *facts.values())
            out.setdefault(key, dict(row, packs=0))['packs'] += 1
        return list(out.values())

    new, left = packages(new), packages(left)
    upcoming = lambda e: e.get('Valid') == 'E'
    reached = lambda e: e['EndingDate'] <= e['removed_on']
    outcome = lambda e: e.get('removed_vs_end', UNKNOWN)
    new_rows = rows(new, lambda e: {'date': e['UnavailableFrom'], 'upcoming': upcoming(e)})
    for row in new_rows:
        row['no_other'] = (row['name']['fi'], row['strength'], row['form']) in marked
    left_rows = rows(left, lambda e: {'date': e['removed_on'], 'reached': reached(e)})
    end_rows = rows(left, lambda e: {'date': e['removed_on'], 'end': outcome(e)})
    new_rows.sort(key=lambda r: (r['no_other'], r['date'], r['name']['fi'].casefold()), reverse=True)
    for found_rows in (left_rows, end_rows):
        found_rows.sort(key=lambda r: (r['date'], r['name']['fi'].casefold()), reverse=True)
    ends = Counter(map(outcome, left))
    return {'from': base['date'], 'to': history[-1]['date'], 'days': days_between(base['date'], history[-1]['date']),
            'new': len(new), 'left': len(left), 'upcoming': sum(map(upcoming, new)), 'reached': sum(map(reached, left)),
            'end': {'on': ends[ON], 'off': ends[OFF], 'unknown': ends[UNKNOWN], 'rows': end_rows},
            'new_rows': new_rows, 'left_rows': left_rows,
            'new_unlisted': len(new) - sum(r['packs'] for r in new_rows), 'left_unlisted': len(left) - sum(r['packs'] for r in left_rows)}


# ---- d
def kaplan_meier(observations):
    """(median, lower, upper) in days of [(entry, exit, ended)]: a shortage is at risk from `entry` (the age it had at the first capture) to
    `exit`; `ended` is False when it was still listed (it lasted at least `exit`). Lower and upper are the 95 % limits of the median (Greenwood),
    None where the curve does not get far enough; the median is None when it does not reach one half."""
    median = lower = upper = None
    survival, greenwood = 1.0, 0.0
    for t in sorted({exit for _, exit, ended in observations if ended}):
        risk = sum(entry < t <= exit for entry, exit, _ in observations)
        ended = sum(ended and exit == t for _, exit, ended in observations)
        if not risk:
            continue
        survival *= 1 - ended / risk
        greenwood = math.inf if ended == risk else greenwood + ended / (risk * (risk - ended))
        error = survival * math.sqrt(greenwood) if greenwood != math.inf else 1.0
        median = t if median is None and survival <= 0.5 else median
        lower = t if lower is None and survival - Z95 * error <= 0.5 else lower
        upper = t if upper is None and survival + Z95 * error <= 0.5 else upper
    return median, lower, upper


def duration_observations(snapshots, events):
    """[(ATC main group, entry, exit, ended)] for each listing period of a package of a human medicine that has a started (`Valid` K) notice."""
    captures = recent_run(snapshots)
    days = [d for d, _ in captures]
    last = days[-1]
    atc = {}
    for e in sorted(events, key=lambda e: e['first_seen']):
        atc[e['NordicArticleNumber']] = e.get('atc') or ''
    represent = [{} for _ in captures]
    for i, (_, rows) in enumerate(captures):
        for r in rows:
            represent[i].setdefault(r['NordicArticleNumber'], []).append(r)
    out = []
    for vnr, period in listing_periods(captures, observed=True):
        group = atc.get(vnr, '')[:1].upper()
        if not ('A' <= group <= 'Z') or group == 'Q':
            continue
        notices = [(days[i], one_per_vnr(represent[i][vnr])[0]) for i in period]
        started = [(day, n) for day, n in notices if n['Valid'] == 'K']
        if not started:
            continue
        begin = min(n['UnavailableFrom'] for _, n in started)
        gone = days[period[-1] + 1] if period[-1] + 1 < len(days) else None
        entry = max(days_between(begin, started[0][0]), 0)
        out.append((group, entry, max(days_between(begin, gone or last), entry + 1), gone is not None))
    return out


def question_d(snapshots, events):
    """{'median', 'lower', 'upper', 'periods', 'ended', 'listed_age', 'groups': [...]} in days (the range of a group or of all together is
    None where it is not known); None with too few ended shortages."""
    observed = duration_observations(snapshots, events)
    everyone = [(entry, exit, ended) for _, entry, exit, ended in observed]
    median, lower, upper = kaplan_meier(everyone)
    if sum(o[2] for o in everyone) < MIN_ENDED_ALL or median is None:
        return None
    groups = []
    for code in sorted({o[0] for o in observed}):
        mine = [(entry, exit, ended) for g, entry, exit, ended in observed if g == code]
        found = kaplan_meier(mine)
        if sum(o[2] for o in mine) >= MIN_ENDED and found[0] is not None:
            groups.append({'code': code, 'median': found[0], 'lower': found[1], 'upper': found[2], 'periods': len(mine), 'listed': sum(not o[2] for o in mine)})
    ages = [exit for _, exit, ended in everyone if not ended]
    days = [d for d, _ in recent_run(snapshots)]
    return {'first_capture': days[0], 'last_capture': days[-1], 'median': median, 'lower': lower, 'upper': upper, 'periods': len(everyone), 'ended': sum(o[2] for o in everyone),
            'listed_age': int(statistics.median(ages)) if ages else None, 'groups': groups}


# ---- e
def question_e(snapshots, events, medicines):
    """Packages that have been off the list for more than MERGE_DAYS days and back, one row for each medicine, strength, form and number of
    periods. A package without a known strength is counted but has no row (`unlisted`). None when the archive is too short to show a return."""
    captures = recent_run(snapshots)
    days = [d for d, _ in captures]
    if days_between(days[0], days[-1]) < MIN_ARCHIVE_DAYS:
        return None
    latest = {}
    for e in sorted(events, key=lambda e: (e['first_seen'], e.get('DateOfTheNotification', ''))):
        latest[e['NordicArticleNumber']] = e
    periods = {}
    for vnr, period in listing_periods(captures, observed=True):
        periods.setdefault(vnr, []).append(period)
    back = {vnr: p for vnr, p in periods.items() if len(p) >= 2 and vnr in latest}
    # The longest absence of each package (the days between the captures that list it), then the median over the packages.
    away = [max(days_between(days[a[-1]], days[b[0]]) - 1 for a, b in zip(p, p[1:])) for p in back.values()]
    rows = {}
    for vnr, p in sorted(back.items()):
        row = dict(_row(latest[vnr], medicine_of(medicines, latest[vnr])), times=len(p), now=p[-1][-1] == len(days) - 1, since=days[p[-1][0]])
        if not row['strength']:
            continue
        key = (row['name']['fi'], row['name']['en'], row['strength'], row['form'], row['times'], row['now'])
        found = rows.setdefault(key, dict(row, packs=0))
        found['packs'] += 1
        found['since'] = max(found['since'], row['since'])
    rows = sorted(rows.values(), key=lambda r: (-r['times'], not r['now'], r['since'], r['name']['fi'].casefold()), reverse=False)
    rows.sort(key=lambda r: (r['times'], r['now'], r['since']), reverse=True)
    return {'count': len(back), 'now': sum(p[-1][-1] == len(days) - 1 for p in back.values()), 'median_away': int(statistics.median(away)) if away else None,
            'first_capture': days[0], 'last_capture': days[-1], 'days': days_between(days[0], days[-1]), 'rows': rows,
            'unlisted': len(back) - sum(r['packs'] for r in rows)}



def back_within(snapshots):
    """Totals of how often a package that left the list was on it again at most BACK_DAYS days after the first capture without it; None with too
    few cases. Each time a package is in one capture and not in the next is a case, when the captures reach BACK_DAYS days further."""
    captures = recent_run(snapshots)
    days = [d for d, _ in captures]
    listed = [{r['NordicArticleNumber'] for r in rows} for _, rows in captures]
    left, back = [], 0
    for i in range(1, len(days)):
        if days_between(days[i], days[-1]) < BACK_DAYS:
            break
        gone = listed[i - 1] - listed[i]
        later = set().union(*(listed[k] for k in range(i + 1, len(days)) if days_between(days[i], days[k]) <= BACK_DAYS))
        left += [days[i]] * len(gone)
        back += len(gone & later)
    if len(left) < MIN_CASES:
        return None
    return {'left': len(left), 'back': back, 'days': BACK_DAYS, 'from': left[0], 'to': left[-1], 'first_capture': days[0], 'last_capture': days[-1]}


# ---- f
def question_f(events, snapshots, history, end_date_changes):
    """Totals of the end date moves from a capture about MOVE_DAYS days ago to the newest, of the notices that capture listed, or {'reason': why there are none}."""
    days = [d for d, _ in snapshots]
    run = [d for d, _ in recent_run(snapshots)]
    last = run[-1]
    # The start is a capture: the one nearest to MOVE_DAYS before the newest (a tie takes the earlier one). What was listed on any other day is not known.
    near = [d for d in run if abs(days_between(d, last) - MOVE_DAYS) <= MOVE_SLACK]
    if not near:
        target = (date.fromisoformat(last) - timedelta(MOVE_DAYS)).isoformat()
        return {'reason': 'history' if days[0] > target else 'gap' if run[0] > target else 'start'}
    start = min(near, key=lambda d: (abs(days_between(d, last) - MOVE_DAYS), d))
    listed = [e for e in events if e['first_seen'] <= start <= e['last_seen']]
    if len(listed) < MIN_CASES:
        return {'reason': 'few'}
    kinds, later, earlier = {'later': 0, 'earlier': 0, 'both': 0}, [], []
    for e in listed:
        moves = [days_between(a['date'], b['date']) for a, b in counted_changes(e, history, end_date_changes) if b['seen'] > start and a['date'] and b['date']]
        up, down = [m for m in moves if m > 0], [-m for m in moves if m < 0]
        if up or down:
            kinds['both' if up and down else 'later' if up else 'earlier'] += 1
        later += up
        earlier += down
    bands = [sum(low < m <= high for m in later) for low, high in zip((0, *MOVE_BANDS), (*MOVE_BANDS, math.inf))]
    # median_low: a whole number of days that at least half of the moves do not pass.
    return {'from': start, 'to': last, 'days': days_between(start, last), 'listed': len(listed), 'moved': sum(kinds.values()), **kinds,
            'moves_later': len(later), 'moves_earlier': len(earlier), 'bands': bands,
            'median_later': statistics.median_low(later) if later else None, 'median_earlier': statistics.median_low(earlier) if earlier else None}


def question_g(events, snapshots, members, group_key, register_date=None):
    """Totals of what the list did with the other packs of a substitution group in the FOLLOW_DAYS days after a new listing in it; None with too few
    cases. `members` is {group: [package]} of build.register, `group_key` its key for a group, `register_date` the register's own day (triage.is_available_alternative)."""
    captures = recent_run(snapshots)
    days = [d for d, _ in captures]
    listed = [{r['NordicArticleNumber'] for r in rows} for _, rows in captures]
    # The group the build gave the package. None (the register disagrees with itself) and no group are left out.
    group = {e['NordicArticleNumber']: group_key(e) for e in events if e.get('substitution_group') and not (e.get('atc') or '').startswith('Q')}
    # The first capture lists what was there before it: nothing in it is new.
    cases = {(period[0], group[vnr]) for vnr, period in listing_periods(captures, observed=True) if period[0] and vnr in group}
    found = {'none': 0, 'some': 0, 'all': 0}
    no_other, packs, packs_listed, used = 0, 0, 0, []
    for i, g in sorted(cases):
        if days_between(days[i], days[-1]) < FOLLOW_DAYS:
            continue
        others = {}
        for p in members.get(g, ()):
            if is_available_alternative(p, listed[i], days[i], days[i] == register_date):
                others.setdefault(p['vnr'], set()).update({p['vnr']} | p['old'])
        if not others:
            no_other += 1
            continue
        later = [listed[k] for k in range(i + 1, len(days)) if days_between(days[i], days[k]) <= FOLLOW_DAYS]
        came = sum(any(numbers & capture for capture in later) for numbers in others.values())
        together = any(all(numbers & capture for numbers in others.values()) for capture in later)
        found['all' if together else 'some' if came else 'none'] += 1
        packs += len(others)
        packs_listed += came
        used.append(days[i])
    if len(used) < MIN_CASES:
        return None
    return {'cases': len(used), **found, 'no_other': no_other, 'packs': packs, 'packs_listed': packs_listed, 'days': FOLLOW_DAYS,
            'from': used[0], 'to': used[-1], 'first_capture': days[0], 'last_capture': days[-1]}


# ---- publishing
def kanta_medicines(release, folder=kanta.FOLDER):
    """The medicine fields of the release that pack_size.verify accepted; raises when it accepted none, or the fields are not there."""
    if release is None or not release.ok:
        raise ValueError(f'Kanta cannot be used: {release.reason if release else "no release"}')
    data = (Path(folder) / kanta.manifest(Path(folder))[release.version]['file']).read_bytes()
    if hashlib.sha256(data).hexdigest() != release.sha256:
        raise ValueError('The saved release changed during the build')
    return kanta.medicines(data)


def _attempt(name, make):
    try:
        found = make()
        if found is None:
            print(f'::warning::Research question {name} left out: not enough captures')
        return found
    except Exception as error:
        print(f'::warning::Research question {name} left out: {type(error).__name__}: {ascii(str(error))}')
        return None


def build_research(events, history, snapshots, meta, current, register_packs, members, release, folder=kanta.FOLDER, end_date_changes=None, register_date=None, group_key=None):
    """The document of site/r/summary.json. `events` are all events, `history` the capture list, `current` the notices on the list now."""
    try:
        medicines, why = kanta_medicines(release, folder), None
    except Exception as error:
        medicines, why = {}, error

    def a():
        if why:
            raise why
        return question_a(current, register_packs, members, medicines)
    found_a = _attempt('a', a)
    # How long a package is on the list and whether it came back: a package that got a new number has not left.
    numbers = package_numbers(events)
    packages, notices = [(day, with_package_number(rows, numbers)) for day, rows in snapshots], with_package_number(events, numbers)
    found = {'a': found_a,
             'b': _attempt('b', lambda: question_b(packages)),
             'c': _attempt('c', lambda: question_c(events, snapshots, history, medicines, found_a['rows'] if found_a else ())),
             'd': _attempt('d', lambda: question_d(packages, notices)),
             'e': _attempt('e', lambda: question_e(packages, notices, medicines)),
             'back': _attempt('e, back within 30 days,', lambda: back_within(packages)),
             'f': _attempt('f', lambda: question_f(events, snapshots, history, end_date_changes)),
             'g': _attempt('g', lambda: question_g(notices, packages, members, group_key, register_date))}
    return dict({'v': V}, **{k: meta[k] for k in META_KEYS}, kanta={'version': release.version} if found_a else None, **found)


def differences(doc, site):
    """Reason codes (empty when the document agrees) against current.json and week.json of `site`, read back from disk."""
    why = []
    site = Path(site)
    current = json.loads((site / 'current.json').read_text(encoding='utf-8'))
    week = json.loads((site / 'week.json').read_text(encoding='utf-8'))
    if any(doc[k] != current[k] for k in META_KEYS):
        why.append('meta')
    ongoing = {e['NordicArticleNumber'] for e in current['events'] if e.get('Valid') == 'K'}
    a, b, c, d, e, f, g = (doc.get(q) for q in QUESTIONS)   # f and g are in files of their own
    if a and (a['count'] != len(a['rows']) or a['count'] > a['total'] or any(r['vnr'] not in ongoing or not r['strength'] for r in a['rows'])):
        why.append('a')
    if b and (b['within'] + b['later'] + b['earlier'] != b['n'] or b['within_after'] > b['within'] or b['later_listed'] > b['later']):
        why.append('b')
    if c and (week is None or any(c[k] != week[k] for k in ('from', 'to', 'days', 'new', 'left'))
              or any(sum(r['packs'] for r in c[f'{k}_rows']) + c[f'{k}_unlisted'] != c[k] for k in ('new', 'left'))):
        why.append('week')
    end = c and c.get('end')
    if end and (end['on'] + end['off'] + end['unknown'] != c['left'] or sum(r['packs'] for r in end['rows']) + c['left_unlisted'] != c['left']):
        why.append('end')
    if d and (d['ended'] > d['periods'] or any(g['listed'] > g['periods'] for g in d['groups']) or [g['code'] for g in d['groups']] != sorted(g['code'] for g in d['groups'])):
        why.append('d')
    if e and (e['now'] > e['count'] or sum(r['packs'] for r in e['rows']) + e['unlisted'] != e['count']):
        why.append('e')
    back = doc.get('back')
    if back and (back['back'] > back['left'] or back['last_capture'] != current['snapshot_date']):
        why.append('back')
    if f and 'reason' not in f and (f['later'] + f['earlier'] + f['both'] != f['moved'] or f['moved'] > f['listed'] or sum(f['bands']) != f['moves_later'] or f['to'] != current['snapshot_date']):
        why.append('f')
    if g and (g['none'] + g['some'] + g['all'] != g['cases'] or g['packs_listed'] < g['some'] + g['all'] or g['packs'] < g['cases'] or g['packs_listed'] > g['packs']
              or g['last_capture'] != current['snapshot_date']):
        why.append('g')
    return why


def publish_research(site, events, history, snapshots, meta, current, register_packs, members, release, folder=kanta.FOLDER, end_date_changes=None, register_date=None, group_key=None):
    """Write site/r/summary.json and the files of their own beside it (date-moves, next-listed, end-dates, came-back, left-end), or nothing when no question can be answered or the document differs from the published files (reason codes
    returned, a warning printed). Never raises; an old file is removed first."""
    out = Path(site) / 'r'
    try:
        out.mkdir(exist_ok=True)
        for old in list(out.glob('*')):
            old.is_file() and old.unlink()
    except Exception as error:
        print(f'::warning::Research page: old file not removed: {type(error).__name__}: {ascii(str(error))}')
    try:
        doc = json.loads(json.dumps(build_research(events, history, snapshots, meta, current, register_packs, members, release, folder, end_date_changes, register_date, group_key)))
        why = differences(doc, site) if any(doc[q] for q in QUESTIONS) else ['empty']
        if not why:
            moves, following = doc.pop('f'), doc.pop('g')
            files = {'date-moves.json': {'v': MOVES_V, 'generated_at': doc['generated_at'], 'f': moves}} if moves else {}
            # Written without an answer too (null), so that the page never asks for a file that is missing.
            files['next-listed.json'] = {'v': NEXT_V, 'generated_at': doc['generated_at'], 'g': following}
            files['end-dates.json'] = {'v': ENDS_V, 'generated_at': doc['generated_at'], 'uncertain': doc['b'].pop('uncertain', None) if doc['b'] else None}
            files['came-back.json'] = {'v': BACK_V, 'generated_at': doc['generated_at'], 'back': doc.pop('back')}
            end = doc['c'].pop('end', None) if doc['c'] else None
            files['left-end.json'] = {'v': END_V, 'generated_at': doc['generated_at'], 'end': end}
            for name, content in {**files, 'summary.json': doc}.items():
                temp = out / f'{name}.tmp'
                temp.write_text(json.dumps(content, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
                temp.replace(out / name)
    except Exception as error:
        why = ['error']
        print(f'::warning::Research page error: {type(error).__name__}: {ascii(str(error))}')
    if why:
        print(f'::warning::Research page withheld ({ascii(",".join(why))})')
        try:
            (out / 'summary.json').unlink(missing_ok=True)
        except Exception:
            pass
    print(f'research page withheld: {len(why)}')
    return why
