"""The data of the daily briefing (site/briefing.html): site/briefing.json, what changed on the shortage list in each capture of the last DAYS days.

Every list comes from a rule that another page already uses; this module only sorts the results by day.
- New on the list and left it: changes.day_events, the rule of the week's numbers and the feeds. A changed notice of a listed package is neither.
- Estimated end moved: the changes that build.end_date_changes counts (history_cards.counted_changes). An estimate that came with a
  new notice (periods.py) belongs to another shortage period and is not a move.
- No interchangeable package any more: triage.newly_critical, the list of the Trends page. That rule asks for the same result in two captures in a row,
  which the newest capture cannot have yet. `critical` is therefore made with the newest capture given twice: a group that the rule
  would count if the next capture says the same is in it. For the newest capture a group is kept only when the shortage list of the site also
  says `no_alternative` for each listed package of it, because that label reads the register's own flags.

Two blocks belong to the newest day only:
- `month`: what happened to the shortages that were estimated to end on the last day of the month (month_end.py), None when it cannot be told.
- `leaving`: the packages that leave the market in the next two weeks, and those that left in the last (leaving.py), by the register's own date.

The captures are used, not the ledger: the ledger keeps the first file of a day, and Fimea can change the file later on the same day.

A day is a capture and the one before it, at most MAX_GAP_DAYS apart (gaps.py); nothing older than a long gap is shown. Numbers are packages (VNR).
A row joins the packages of one product (name, strength, form, company) with the same dates. Dates are as they were in that capture.

The file is checked against the published current.json, read back from disk; any difference withholds it. The build never fails because of
this module.
"""
import json
from datetime import date, timedelta
from pathlib import Path

import kanta
from changes import day_events
from gaps import days_between, is_gap
from history_cards import counted_changes
from leaving import leaving
from month_end import STATES, month_end
from research import kanta_medicines, medicine_of, names
from triage import one_per_vnr

V = 1
DAYS = 14
META_KEYS = ('archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked')
LISTS = ('new', 'moved', 'left')
OPTIONAL = {'month', 'leaving'}


def day_pairs(history):
    """[(the capture before, the capture)], newest first: the captures of the last DAYS days, up to a long gap."""
    first = (date.fromisoformat(history[-1]['date']) - timedelta(days=DAYS)).isoformat()
    out = []
    for before, after in reversed(list(zip(history, history[1:]))):
        if after['date'] <= first or is_gap(before['date'], after['date']):
            break
        out.append((before, after))
    return out


def rows(notices, facts):
    """One row for each product and set of dates. `pack` is its pack size, None when the row joins several packages.
    The first number stands for them, whatever the order of the notices."""
    out = {}
    for e in sorted(notices, key=lambda e: e['NordicArticleNumber']):
        own = facts(e)
        name = e.get('name') or ''
        key = (name or e['NordicArticleNumber'], e.get('strength', ''), e.get('form', ''), e['Company'], *own.values())
        if key in out:
            out[key].update(pack=None, packs=out[key]['packs'] + 1)
        else:
            out[key] = dict({'vnr': e['NordicArticleNumber'], 'name': name, 'strength': e.get('strength', ''), 'form': e.get('form', ''), 'pack': e.get('pack_label'),
                             'company': e['Company'], 'packs': 1}, **own)
    return sorted(out.values(), key=lambda r: (r['name'].casefold(), r['strength'], r['vnr']))


def moves(events, history, end_date_changes, days):
    """{day: [(notice, estimate before, estimate after)]} of the counted end date changes that a capture of `days` was the first to show."""
    out = {day: [] for day in days}
    for e in events:
        if not any(c['seen'] in out for c in e['end_changes'][1:]):
            continue
        for before, after in counted_changes(e, history, end_date_changes):
            if after['seen'] in out:
                out[after['seen']].append((e, before['date'], after['date']))
    return out


def lost_groups(critical, events, medicines, newest, labels):
    """{day: rows} of the groups in `critical` (build.critical_events); `labels` is {VNR: impact} of the packages on the list now."""
    known = {e['NordicArticleNumber']: e for e in events}
    out = {}
    for c in critical:
        if c['date'] == newest and any(labels.get(vnr) != 'no_alternative' for vnr in c['vnrs']):
            continue
        shown = next((p for p in c['packages'] if p['name']), c['packages'][0])
        e = known[shown['vnr']]
        out.setdefault(c['date'], []).append({'vnr': shown['vnr'], 'name': names(e, medicine_of(medicines, e)), 'strength': c['strength'], 'form': c['form'], 'packs': len(c['vnrs'])})
    return {day: sorted(found, key=lambda r: (r['name']['fi'].casefold(), r['strength'], r['vnr'])) for day, found in out.items()}


def month_rows(found):
    """The rows of month_end.month_end: the furthest new date first; the last to leave the list first."""
    if not found:
        return None
    end = found['end']
    facts = {'same': lambda e: {}, 'left': lambda e: {'on': e['removed_on']}, 'renewed': lambda e: {'end': e['EndingDate']}}
    moved = lambda e: {'end': e['EndingDate'], 'days': days_between(end, e['EndingDate'])}
    out = {name: rows(found[name], facts.get(name, moved)) for name in STATES}
    for name, key in (('later', 'end'), ('earlier', 'end'), ('renewed', 'end'), ('left', 'on')):
        out[name].sort(key=lambda r: r[key], reverse=True)
    return dict({'end': end, 'from': found['from']}, **out)


def optional(name, make):
    """A block that the briefing can do without: an error in it leaves out the block and not the day."""
    try:
        return make()
    except Exception as error:
        print(f'::warning::Daily briefing without {name}: {type(error).__name__}: {ascii(str(error))}')
        return None


def build_briefing(events, history, snapshots, meta, critical, medicines, end_date_changes, register_packs=None, register_day=None, pages=None):
    """The document of site/briefing.json; `days` is empty when the newest capture has no capture near enough before it."""
    pairs = day_pairs(history)
    moved = moves(events, history, end_date_changes, [after['date'] for _, after in pairs])
    lost = lost_groups(critical, events, medicines, history[-1]['date'], {e['NordicArticleNumber']: e.get('impact') for e in events if not e['removed_on']})
    days = []
    for before, after in pairs:
        day = after['date']
        new, left = (one_per_vnr(found) for found in day_events(events, snapshots, before['date'], day))
        changed = {id(e): (was, end) for e, was, end in moved[day]}
        found = {'new': rows(new, lambda e: {'start': e['start_changes'][0]['date'], 'end': e['first_estimated_end']}),
                 'moved': rows(one_per_vnr([e for e, _, _ in moved[day]]), lambda e: {'was': changed[id(e)][0], 'end': changed[id(e)][1], 'days': days_between(*changed[id(e)])}),
                 'left': rows(left, lambda e: {'end': e['EndingDate']})}
        # The value on the right of a row decides the order: the latest estimate first, the longest move first.
        found['new'].sort(key=lambda r: r['end'], reverse=True)
        found['left'].sort(key=lambda r: r['end'], reverse=True)
        found['moved'].sort(key=lambda r: r['days'], reverse=True)
        days.append({'date': day, 'after': before['date'], 'listed': after['count'], 'before': before['count'], 'lost': lost.get(day, []), **found})
    return dict({'v': V}, **{k: meta[k] for k in META_KEYS}, days=days, month=optional('month', lambda: month_rows(month_end(events, snapshots))),
                leaving=optional('leaving', lambda: leaving(register_packs, events, register_day, pages) if register_packs else None))


def differences(doc, site):
    """Reason codes (empty when the document agrees) against current.json of `site`, read back from disk, and between its own days."""
    why = []
    current = json.loads((Path(site) / 'current.json').read_text(encoding='utf-8'))
    if any(doc[k] != current[k] for k in META_KEYS):
        why.append('meta')
    days = doc['days']
    if not days:
        return [*why, 'empty']
    labels = {e['NordicArticleNumber']: e.get('impact') for e in current['events']}
    if days[0]['date'] != current['snapshot_date'] or days[0]['listed'] != len(labels):
        why.append('newest')
    if any(r['vnr'] not in labels for r in days[0]['new'] + days[0]['moved']) or any(r['vnr'] in labels for r in days[0]['left']):
        why.append('listed')
    if any(labels.get(r['vnr']) != 'no_alternative' for r in days[0]['lost']):
        why.append('lost')
    count = lambda day, name: sum(r['packs'] for r in day[name])
    if any(d['before'] + count(d, 'new') - count(d, 'left') != d['listed'] for d in days):
        why.append('counts')
    if any((a['after'], a['before']) != (b['date'], b['listed']) for a, b in zip(days, days[1:])):
        why.append('days')
    month, going = doc['month'], doc['leaving']
    if month and (any(r['vnr'] not in labels for name in STATES if name != 'left' for r in month[name]) or any(r['vnr'] in labels for r in month['left'])):
        why.append('month')
    ends = {e.get('EndingDate') for e in current['events']}
    if going and any(r['end'] and r['end'] not in ends for name in ('ahead', 'past') for r in going[name]):
        why.append('leaving')
    return why


def publish_briefing(site, events, history, snapshots, meta, critical, release, end_date_changes, register_packs=None, register_day=None, pages=None, folder=kanta.FOLDER):
    """Write site/briefing.json, or nothing when it differs from the published list (reason codes returned, a warning printed). Never raises; an old
    file is removed first. Without a usable Kanta release a group has its product name in Finnish."""
    out = Path(site) / 'briefing.json'
    try:
        out.unlink(missing_ok=True)
        try:
            medicines = kanta_medicines(release, folder)
        except Exception as error:
            medicines = {}
            print(f'::warning::Daily briefing without Finnish substance names: {type(error).__name__}: {ascii(str(error))}')
        doc = json.loads(json.dumps(build_briefing(events, history, snapshots, meta, critical, medicines, end_date_changes, register_packs, register_day, pages)))
        why = differences(doc, site)
        # A block that disagrees with the published list is left out; the days are checked by themselves.
        for name in OPTIONAL & set(why):
            doc[name] = None
            why.remove(name)
            print(f'::warning::Daily briefing without {name}: it differs from the list')
        if not why:
            temp = out.with_suffix('.tmp')
            temp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            temp.replace(out)
    except Exception as error:
        why = ['error']
        print(f'::warning::Daily briefing error: {type(error).__name__}: {ascii(str(error))}')
    if why:
        print(f'::warning::Daily briefing withheld ({ascii(",".join(why))})')
    else:
        print(f'daily briefing: {len(doc["days"])} days, newest ' + ' '.join(f'{name}={sum(r["packs"] for r in doc["days"][0][name])}' for name in LISTS) + f' lost={len(doc["days"][0]["lost"])}')
    return why
