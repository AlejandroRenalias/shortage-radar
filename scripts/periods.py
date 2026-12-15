"""The one definition of a shortage period (notice episode), shared by every part of the build.

A period belongs to one package (VNR). `build.events` makes the periods from the captures with the rules below, and every other part
(the pages, feeds, end date changes, history cards, the EU critical medicines history and alerts) reads those events and joins nothing itself.

A notice in a capture continues a period of the capture before it when
1. its VNR, reported start, notification date and company are the same (also across a long gap: the days between are then unknown,
   scripts/gaps.py); or
2. only the reported start date differs among those four, and the two captures are at most MAX_GAP_DAYS apart. The estimated end date,
   `Valid` and `Updated` may change in any period. The edit is linked only when exactly one notice of that VNR, notification date and
   company went and exactly one came; with more, which one was edited is not known, and none is linked.

A new notification date or company starts a new period, also when the package stays on the list. A notice that is missing from a capture
ends its period; if it comes back, that is a new period.
"""
from gaps import is_gap


def notice_key(row):
    """What tells the notices of one capture apart."""
    return (row['NordicArticleNumber'], row['UnavailableFrom'], row['DateOfTheNotification'], row['Company'])


def first_key(event):
    """The `notice_key` of the first notice of a period: it does not change when the start date is edited, so it can name the period."""
    changes = event.get('start_changes')
    vnr, start, notified, company = notice_key(event)
    return (vnr, changes[0]['date'] if changes else start, notified, company)


def continued(previous, keys, previous_day, day):
    """{key of this capture: key of the capture before whose period it continues}.

    `previous` and `keys` are the `notice_key`s of the capture of `previous_day` (None before the first) and of the capture of `day`.
    A key of `keys` that is not in the result starts a new period; a key of `previous` that is no value of it has ended.
    """
    out = {k: k for k in keys if k in previous}
    if previous_day is None or is_gap(previous_day, day):
        return out
    went, came = {}, {}
    for found, mine, other in ((went, previous, keys), (came, keys, previous)):
        for vnr, start, notified, company in mine:
            if (vnr, start, notified, company) not in other:
                found.setdefault((vnr, notified, company), []).append((vnr, start, notified, company))
    for same, new in came.items():
        old = went.get(same, [])
        if len(new) == 1 and len(old) == 1:
            out[new[0]] = old[0]
    return out
