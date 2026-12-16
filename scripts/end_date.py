"""Whether a notice was on the list on its last seen estimated end date, and the sentences that say so.

`vs_end` is the only rule; `build.events` stores its value as `removed_vs_end`, and every place that shows it reads that value.
The same sentences are in site/i18n.js (tests/test_end_date.py compares them).
"""

OFF, ON, UNKNOWN = 'off_by_end', 'on_end', 'unknown'

# (English, Finnish). No date in them: the places that show the estimate show it next to the sentence, and removed.json carries none.
SENTENCES = {
    ON: ('The notice was still on the list on its last seen estimated end date.',
         'Ilmoitus oli vielä listalla viimeksi nähdyn päättymisarvion päivänä.'),
    OFF: ('The notice was already off the list by its last seen estimated end date.',
          'Ilmoitus oli poistunut listalta viimeksi nähdyn päättymisarvion päivään mennessä.'),
    UNKNOWN: ('Cannot tell whether the notice was still on the list on its last seen estimated end date.',
              'Ei voida päätellä, oliko ilmoitus vielä listalla viimeksi nähdyn päättymisarvion päivänä.'),
}


def vs_end(e, listed_days):
    """`e` is a removed event. `EndingDate` is the estimate of the last capture that listed it; `removed_on` is the first capture without it.

    `listed_days` are the days of the captures that listed it.
    off_by_end: the first capture without it is on or before the end date. on_end: a capture of the end date itself listed it.
    unknown: anything else, so there is no capture of that day that shows it.
    None when the notice has no estimated end date.
    """
    end = e.get('EndingDate')
    if not end:
        return None
    if e['removed_on'] <= end:
        return OFF
    return ON if end in listed_days else UNKNOWN
