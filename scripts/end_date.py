"""Whether a notice left the list before or after its last estimated end date, and the sentences that say so.

`vs_end` is the only rule; `build.events` stores its value as `removed_vs_end`, and every place that shows it reads that value.
The same sentences are in site/i18n.js (tests/test_end_date.py compares them).
"""

BEFORE, AFTER, UNKNOWN = 'before', 'after', 'unknown'

# (English, Finnish). No date in them: the places that show the estimate show it next to the sentence, and removed.json carries none.
SENTENCES = {
    AFTER: ('The notice left the list after its estimated end date.',
            'Ilmoitus poistui listalta arvioidun päättymispäivän jälkeen.'),
    BEFORE: ('The notice left the list before its estimated end date.',
             'Ilmoitus poistui listalta ennen arvioitua päättymispäivää.'),
    UNKNOWN: ('Cannot tell whether the notice left the list before or after its estimated end date.',
              'Ei voida päätellä, poistuiko ilmoitus listalta ennen vai jälkeen arvioidun päättymispäivän.'),
}


def vs_end(e):
    """`e` is a removed event. It left between the captures `last_seen` and `removed_on`; `EndingDate` is the estimate of the last capture that listed it.

    before: it was already off the list on a day that is not after the end date. after: it was still listed on the end date or later.
    unknown: no end date, a long gap between the captures, or the end date falls between the two captures.
    """
    end = e.get('EndingDate')
    if not end or e['removed_after_gap']:
        return UNKNOWN
    if e['removed_on'] <= end:
        return BEFORE
    return AFTER if end <= e['last_seen'] else UNKNOWN
