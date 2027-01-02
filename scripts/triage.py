"""Impact triage: can a pharmacy usually give a substitute for a package in shortage?

Each current shortage gets one level, from Fimea's substitution group (vaihtokelpoisuusryhmä) in the
basic register:

- `substitute`: the group has other packages that the register lists as on the market and not short,
  and that are not in the current shortage file. A pharmacy can usually offer one of them.
- `no_alternative`: the package has a group, but no other package in it is on the market without a shortage.
  (Named `critical` until the release that introduced `no_alternative`; `critical` is still read and written as an alias, see ALIASES.)
- `nogroup`: the package has no substitution group, so a pharmacy cannot change it on its own.
- `vet`: a veterinary medicine (ATC starting with Q). Substitution groups are for human medicines.
- `unknown` (UNKNOWN): it is not known if there is an interchangeable package. The caller sets it for a package that the register in use does not
  have; `level` gives it when the count of the other packages is null (build.register). It is counted only where there is such a package.

The register is current only, so the history of "newly critical" groups is rebuilt from the shortage
captures with today's group membership and the market dates the register gives for each package.
"""
import re
from datetime import date, timedelta

from gaps import is_gap

LEVELS = ('substitute', 'no_alternative', 'nogroup', 'vet')
# Not a level: the register does not tell if there is an interchangeable package.
UNKNOWN = 'unknown'
# The old name of a level, still accepted when reading and still written next to the new key in counts. Remove after one release.
ALIASES = {'critical': 'no_alternative'}
MAX_NAMED_SUBSTANCES = 2
DAY = re.compile(r'\d{4}-\d\d-\d\d')
# A group must be without alternatives in this many consecutive captures before it counts as newly critical,
# and must have had an alternative in as many captures before, so a one-capture glitch does not make an event.
CONFIRM_CAPTURES = 2
# Captures further apart than MAX_GAP_DAYS (scripts/gaps.py) do not tell when a change happened.
# Words for salts, esters and water of crystallisation at the end of a substance name: "Quetiapine fumarate" is shown as "Quetiapine".
SALT_WORDS = {
    'hydrochloride', 'dihydrochloride', 'hydrobromide', 'sodium', 'disodium', 'potassium', 'calcium', 'magnesium',
    'monohydrate', 'dihydrate', 'trihydrate', 'hemihydrate', 'sesquihydrate', 'hydrate', 'anhydrous',
    'acetate', 'tartrate', 'ditartrate', 'bitartrate', 'sulfate', 'sulphate', 'succinate', 'fumarate', 'maleate',
    'phosphate', 'bromide', 'citrate', 'besilate', 'besylate', 'mesilate', 'mesylate', 'tosilate', 'trometamol',
    'furoate', 'propionate', 'dipropionate', 'xinafoate', 'embonate', 'hyclate', 'disoproxil', 'cilexetil', 'etexilate',
}
# Words that name nothing without the word after them.
STEM_WORDS = {'dimethyl', 'monomethyl', 'diroximel', 'ferrous', 'ferric', 'trisodium', 'dipotassium', 'dihydrogen'}


def one_per_vnr(notices, number=lambda e: e['NordicArticleNumber']):
    """The representative notice of each package. A package is a VNR, so every package count counts one notice for each VNR. An ongoing notice
    (`Valid` K) always wins over one that has not started; among notices of the same status the latest notification date wins, then the latest
    start date, then the company name. Its status, estimate and company stand for the package; the other notices stay in the data, each with its
    own dates. The order of first appearance is kept. site/lib.js onePerVnr is the same rule."""
    chosen = {}
    for e in notices:
        key = (e.get('Valid') == 'K', e.get('DateOfTheNotification', ''), e.get('UnavailableFrom', ''), e.get('Company', ''))
        vnr = number(e)
        if vnr not in chosen or key > chosen[vnr][0]:
            chosen[vnr] = (key, e)
    return [e for _, e in chosen.values()]


def not_started(e, day):
    """Is the shortage of this notice still ahead on `day` (YYYY-MM-DD): it starts later, or the capture marks it as not started (`Valid` E)? The mark holds after the reported start
    passes: no later capture says that it began. A notice without a start date is not one of these. site/lib.js statusOf ('soon') is the same rule."""
    start = e.get('UnavailableFrom') or ''
    return bool(start) and (start > day or e.get('Valid') == 'E')


def package_number(e):
    """The number of the package that a notice is about: the current one when the notice has an older number that build.register has checked (`package_vnr`),
    else its own. site/lib.js packageNumber is the same rule."""
    return e.get('package_vnr', e['NordicArticleNumber'])


def package_numbers(events):
    """{number: the current number} of every number that build.register has checked to be of one package."""
    return {number: package_number(e) for e in events for number in (e['NordicArticleNumber'], *(e.get('package_aliases') or []))}


def with_package_number(rows, numbers):
    """The notices with the current number of their package (`numbers`: package_numbers), so that a package that got a new number is one package."""
    return [dict(r, NordicArticleNumber=numbers.get(r['NordicArticleNumber'], r['NordicArticleNumber'])) for r in rows]


def representative(notices):
    """The notice that stands for a package that left the list: of the most recently seen notices, the one of triage.one_per_vnr.
    Of equal notices the lowest VNR wins, as in site/lib.js, so the order of the notices does not matter."""
    last = max(e['last_seen'] for e in notices)
    return one_per_vnr(sorted((e for e in notices if e['last_seen'] == last), key=lambda e: e['NordicArticleNumber']), package_number)[0]


def holder_name(text):
    return ' '.join((text or '').split())


def holder_count(packs):
    """The number of distinct licence holders of `packs` (register packages from build.register, each with `company`, the holder text).
    A package with no holder text names no holder and is not counted."""
    return len({holder_name(p.get('company')) for p in packs} - {''})


def level(e):
    """The impact level of one current shortage (a dict with `atc`, `substitution_group` and `other_packages_count`)."""
    if (e.get('atc') or '').startswith('Q'):
        return 'vet'
    if e.get('substitution_group', '') is None:
        return UNKNOWN
    if not e.get('substitution_group'):
        return 'nogroup'
    count = e.get('other_packages_count', 0)
    # None: the only other packages that were found have register records that disagree (build.register).
    return UNKNOWN if count is None else 'substitute' if count > 0 else 'no_alternative'


def canonical_impact(value):
    """The current name of an impact level: the old `critical` is `no_alternative`. Ledger rows written before the rename keep the old name, so every
    history query that reads old `impact` values must pass them through this one function (ledger.read_rows does) before it compares or counts them."""
    return ALIASES.get(value, value)


def counts(current):
    out = dict.fromkeys(LEVELS, 0)
    for e in current:
        key = canonical_impact(e.get('impact') or level(e))
        out[key] = out.get(key, 0) + 1
    return out


def with_aliases(c):
    """`counts` plus the old key for each renamed level, for the files that readers of the old name still use (summary.json, triage-counts.json)."""
    return dict(c, **{old: c[new] for old, new in ALIASES.items()})


def medicine_name(substances, most=MAX_NAMED_SUBSTANCES):
    """Active substances without salt words, for naming a medicine across its packages: "Ipratropium bromide monohydrate" -> "Ipratropium".
    `substances` is the text of a notice, or the register's own list, in which a comma is a part of the name ("Charcoal, activated"). '' for more than `most` substances."""
    names = []
    for part in (substances or '').split(', ') if isinstance(substances or '', str) else substances:
        words = part.split()
        while len(words) > 1 and words[-1].strip(',').casefold() in SALT_WORDS:
            words.pop()
            # "Rivastigmine hydrogen tartrate"
            if len(words) > 1 and words[-1].casefold() == 'hydrogen':
                words.pop()
        # "Sodium sulphate" and "Dimethyl fumarate" stay as they are: what is left names nothing.
        if all(w.casefold() in SALT_WORDS | STEM_WORDS for w in words):
            words = part.split()
        name = ' '.join(words).rstrip(',')
        if name and name not in names:
            names.append(name)
    # A mixture of many substances is better named by its product name.
    return ' + '.join(names) if len(names) <= most else ''


def register_flag(element, path):
    """A yes/no field of a register record (`Kaupan`, `Saatavuushairio`) without the white space XML allows around the value; None when the
    element is absent. Every reader of these fields, the structure check included, uses this: " 1" must never read as "not 1"."""
    text = element.findtext(path)
    return None if text is None else text.strip()


def market_dates_apply(p, day):
    """Whether the market dates allow this row on the given day. Without an entry date the dates do not decide."""
    entry, exit_ = p.get('entry') or '', p.get('exit') or ''
    if not entry:
        return True
    if entry > day:
        return False
    # An exit before the latest entry is an earlier period off the market.
    return not (exit_ and entry <= exit_ <= day)


def on_market(p, day):
    """Whether a register package was on the market on `day`; the market flag decides when there is no entry date."""
    return market_dates_apply(p, day) if p.get('entry') else p.get('market') == '1'


def real_day(text):
    """The date of a text like "2027-01-01", or None when it is missing or no real day ("2027-02-30"). The same rule as parsedDate in site/lib.js."""
    try:
        return date.fromisoformat(text) if text and DAY.fullmatch(text) else None
    except ValueError:
        return None


def market_state(records, day):
    """Is a package on the market, from its register records (each {'market', 'entry', 'exit'}): 'yes', 'no', or None when the data does not tell.
    The flag `Kaupan` 0 says no. The flag 1 says yes when the market dates allow it; on the date of leaving itself the flag decides. The flag 1 with a date of leaving that has
    passed (a register from before that date), with or without a date of entry, or with a coming date of entry, does not agree with itself and tells nothing, as a record without the flag, or records that disagree.
    A number can be used again: an old record that says no, and whose market dates are real days that are over, has no say beside one that says yes (marketed_records).
    exit_state (leaving.py) says "leaves" and "left" by this answer. An alternative needs more: is_available_alternative. This says nothing about pharmacy stock."""
    def of(p):
        if p.get('market') != '1':
            return 'no' if p.get('market') == '0' else None
        if not p.get('entry') and p.get('exit') and p['exit'] < day:
            return None  # without a date of entry, on_market reads the flag alone
        return 'yes' if on_market(p, day) or p.get('exit') == day >= (p.get('entry') or '') else None
    states = {of(p) for p in records}
    if states == {'yes', 'no'}:
        dated = all(real_day(p.get(key)) for p in records if of(p) == 'no' for key in ('entry', 'exit'))
        return 'yes' if dated and marketed_records(records, day) else None
    return states.pop() if len(states) == 1 else None


def records_that_count(records, day):
    """The records that say whether and when a package leaves the market: of a package that is on the market, those that say so. An old record of the same number has an old date. Else all of them."""
    return [p for p in records if market_state([p], day) == 'yes'] if market_state(records, day) == 'yes' else records


def marketed_records(records, day):
    """The register records of one package that say that it is on the market on the register's own day (`market_state`). None of them when another record whose market dates
    apply that day does not have the market flag: the records disagree, and the package is not counted. An old record, whose dates do not apply, does not count."""
    # On the date of leaving itself the flag decides (market_state), so a record that leaves today has a say too.
    if any(p.get('market') != '1' for p in records if market_dates_apply(p, day) or p.get('exit') == day >= (p.get('entry') or '')):
        return []
    return [p for p in records if market_state([p], day) == 'yes']


def counting(pack, day):
    """The products of a package whose words count: when one of its records is on the market on `day`, those that are not do not count beside it. Else all of them. What the counting ones do not
    agree on is not known (medicine_map.one, substances.form_of). Products that cannot be matched with their records all count."""
    products, states = pack.get('products', []), [market_state([record], day) for record in pack.get('records', [])]
    return [p for p, state in zip(products, states) if state != 'no'] if 'yes' in states and len(states) == len(products) else products


def exit_date(records):
    """The date of leaving the market that all register records of a package give, '' when they give none, do not agree, or give no real day."""
    dates = {p.get('exit') or '' for p in records}
    gone = dates.pop() if len(dates) == 1 else ''
    return gone if real_day(gone) else ''


def leaves_on(records, day):
    """The date, today or later, on which a package that is on the market leaves it, by its register records, or None."""
    gone = exit_date(records_that_count(records, day))
    return gone if gone >= day and market_state(records, day) == 'yes' else None


def shown_exit(notice):
    """(the date of leaving the market, whether it has left) of a current notice whose package has no day on the market after the estimated end: it leaves by the day after that
    end, the first day without it, or has left. None: the estimate is shown. The same rule as endShown in site/lib.js; the build puts `market_exit` and `market_left` on the notices (leaving.exit_state)."""
    gone, end = real_day(notice.get('market_exit')), real_day(notice.get('EndingDate'))
    if not gone or notice.get('removed_on') or not notice.get('market_left') and end and gone - end > timedelta(days=1):
        return None
    return notice['market_exit'], bool(notice.get('market_left'))


def is_available_alternative(p, listed, day, register_day=False):
    """The one definition of an available alternative, used by the impact levels, the medicine page and the history of newly critical groups.

    A register package `p` of the same substitution group is an available alternative on `day` when
    1. neither its VNR nor an old VNR is in `listed`, the shortage file of that day, and
    2. it is on the market that day: its market entry and exit dates say so (`on_market`), and
    3. on the register's own day, the register's flags agree: market flag `Kaupan` is 1 and agrees with the dates (`market_state`), and shortage flag `Saatavuushairio` is 0.

    The register describes only today and has no past flags, so for one record 3 is the only difference between the current view
    (`register_day` true: the impact levels, the medicine page, and the capture of the history dated the same day as the register's `Ajopvm`)
    and every other capture of the history (`register_day` false). It is written here once. In the other captures `on_market` reads the market dates;
    a package with no entry date has no dates to read, so today's market flag decides for it. On 23 Nov 2026 nine register packages have an entry date and no exit date
    while the flag says they are not on the market; the flag wins on the register's day. An empty shortage flag is not "0", so it does not count.
    This looks at one record. That the records of a number disagree (`disputed`, build.register) is left to the callers: today's count and lists leave such a package out,
    the history counts it, so that it never reports a loss that is only a disagreement in the register.
    """
    if ({p['vnr']} | p['old']) & listed or not on_market(p, day):
        return False
    return not register_day or (market_state([p], day) == 'yes' and p.get('shortage_flag', '0') == '0')


def groups_of_numbers(members):
    """{number: the group of its package}: a package's own number first, then an old one. An old number that several packages claim
    (`shared_old`, build.register) is left out: nothing tells which of them a notice means."""
    own, old = {}, {}
    for g, packs in members.items():
        for p in packs:
            own.setdefault(p['vnr'], g)
            for v in p['old'] - p.get('shared_old', set()):
                old.setdefault(v, set()).add(g)
    return {**{v: min(groups) for v, groups in old.items() if len(groups) == 1}, **own}


def group_states(day, rows, members, alias, register_day=False):
    """{group: True when no member is an available alternative} for every group with a package listed in this capture.
    `register_day` is true only for a capture dated the same day as the register; see is_available_alternative."""
    listed = {r['NordicArticleNumber'] for r in rows}
    groups = {alias[v] for v in listed if v in alias}
    return {g: not any(is_available_alternative(p, listed, day, register_day) for p in members[g]) for g in groups}


def none_left_since(snapshots, members, register_date=None):
    """{group: day} for the substitution groups without an available alternative in the last capture: the first day of the unbroken stretch of captures that all say so.
    '' when the stretch reaches the first capture or a gap of more than MAX_GAP_DAYS, because it can be older. Unlike `newly_critical` it needs no second capture:
    a group that had an alternative for one day begins again after it."""
    alias = groups_of_numbers(members)
    since, open_ = {}, None
    for i in range(len(snapshots) - 1, -1, -1):
        day, rows = snapshots[i]
        none_left = {g for g, state in group_states(day, rows, members, alias, day == register_date).items() if state}
        open_ = none_left if open_ is None else open_ & none_left
        if not open_:
            break
        known = i > 0 and not is_gap(snapshots[i - 1][0], day)
        since.update({g: day if known else '' for g in open_})
        if not known:
            break
    return since


def newly_critical(snapshots, members, register_date=None):
    """Events when a substitution group lost its last available alternative.

    `members` maps a group code to its register packages ({'vnr', 'old', 'market', 'entry', 'exit', ...}).
    A group is critical in a capture when a package in it is listed and no other package is an available alternative (is_available_alternative).
    The first capture, and the first after a gap of more than MAX_GAP_DAYS, only sets the starting state. After that a
    group changes state only when the new state holds in CONFIRM_CAPTURES consecutive captures, each at most
    MAX_GAP_DAYS apart. A change to critical is an event, dated by the first capture of the new state and the capture before it.
    """
    alias = groups_of_numbers(members)
    days = [d for d, _ in snapshots]
    raw = [group_states(d, rows, members, alias, d == register_date) for d, rows in snapshots]
    listed = [{r['NordicArticleNumber'] for r in rows} for _, rows in snapshots]
    stable, out = None, []
    for i, day in enumerate(days):
        if stable is None or is_gap(days[i - 1], day):
            stable = dict(raw[i])
            continue
        window = range(i, i + CONFIRM_CAPTURES)
        if window[-1] >= len(days) or any(is_gap(days[j], days[j + 1]) for j in window[:-1]):
            continue
        for g in sorted(set(raw[i]) | {g for g, v in stable.items() if v}):
            now = raw[i].get(g, False)
            if stable.get(g, False) == now or any(raw[j].get(g, False) != now for j in window):
                continue
            stable[g] = now
            if now:
                out.append({'group': g, 'date': day, 'after': days[i - 1], 'vnrs': sorted(v for v in listed[i] if alias.get(v) == g)})
    return out
