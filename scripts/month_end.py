"""What happened to the shortages that were estimated to end on the last day of a month. Companies give that day more often than any other.

The packages are those whose notice had that estimated end in the first capture of the month (`from`). Each is in one list by its newest capture:
- same, later, earlier: the same shortage period (periods.py) is still on the list, with that date or another one.
- renewed: that period ended and another notice of the package is on the list, by its number then or by its new one.
- left: the package is not on the list. That does not show that supply returned: Fimea removes a notice by itself after its estimated end.

From the SWITCH_DAY of a month its own last day is followed, before it that of the month before, so that the result stays for two weeks. No block is
made when a long gap (gaps.py) lies between the two captures.
"""
from datetime import date, timedelta

from periods import notice_key
from research import recent_run
from triage import one_per_vnr, package_number, package_numbers

SWITCH_DAY = 15
STATES = ('same', 'later', 'earlier', 'renewed', 'left')


def followed_month(day):
    """(first day, last day) of the month whose last day is followed on `day`, as text."""
    newest = date.fromisoformat(day)
    first = newest.replace(day=1)
    if newest.day < SWITCH_DAY:
        first = (first - timedelta(days=1)).replace(day=1)
    return first.isoformat(), ((first + timedelta(days=31)).replace(day=1) - timedelta(days=1)).isoformat()


def value_on(changes, day):
    """The value of `end_changes` or `start_changes` that was on the list on `day`."""
    return [c['date'] for c in changes if c['seen'] <= day][-1]


def month_end(events, snapshots):
    """{'end', 'from', 'same': notices, ...} with the notices of `events`, one for each package, or None."""
    captures = recent_run(snapshots)
    first, end = followed_month(captures[-1][0])
    start = next(((day, rows) for day, rows in captures[:-1] if first <= day < end), None)
    if start is None:
        return None
    day, notices = start
    then, now = {}, {}
    for e in events:
        if e['first_seen'] <= day and not (e['removed_on'] and e['removed_on'] <= day):
            then[(e['NordicArticleNumber'], value_on(e['start_changes'], day), e['DateOfTheNotification'], e['Company'])] = e
    for e in one_per_vnr([e for e in events if not e['removed_on']], package_number):
        now[package_number(e)] = e
    numbers, out = package_numbers(events), {name: [] for name in STATES}
    package = lambda row: numbers[row['NordicArticleNumber']]
    for row in one_per_vnr(notices, package):
        if row['EndingDate'] != end:
            continue
        e = then[notice_key(row)]
        if e['removed_on']:
            # A package that was on the list under two numbers is followed by the other one, when that one had the same end and is still there.
            others = [then[notice_key(r)] for r in notices if package(r) == package(row) and r['NordicArticleNumber'] != row['NordicArticleNumber'] and r['EndingDate'] == end]
            e = next((x for x in others if not x['removed_on']), e)
        if not e['removed_on']:
            out['same' if e['EndingDate'] == end else 'later' if e['EndingDate'] > end else 'earlier'].append(e)
        elif package_number(e) in now:
            out['renewed'].append(now[package_number(e)])
        else:
            out['left'].append(e)
    for found in out.values():   # the order of the rows of a capture says nothing
        found.sort(key=lambda e: e['NordicArticleNumber'])
    return dict({'end': end, 'from': day}, **out) if any(out.values()) else None
