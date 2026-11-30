"""History cards (site/h/NN.json): what the captures show about one package (VNR) over time. This module has no rules of its own about gaps or end dates.

Everything comes from the data the build already holds: the events (`first_seen`, `last_seen`, `removed_on`, `end_changes`) and the list of captures (`history`).
- Gaps between captures: `gaps.py` (`add_capture`, `gaps_of`, `is_gap`, `days_between`), the one place where MAX_GAP_DAYS is set.
- End date changes: `build.end_date_changes`, called once for each change (the caller passes it in). A change counts when that function counts it, so there is no second rule.
- An event is listed in every capture from its `first_seen` to its `last_seen` (an event that is missing from a capture ends and a new one starts), so the captures that list a package
  are the captures covered by any of its events.

A time the package was reported is an *episode*: a run of consecutive captures that all list it. Two episodes are separated only when a capture shows the package off the list ("proven"
repeats). A gap between captures (more than MAX_GAP_DAYS) never makes a repeat: the episode keeps one `gaps` entry, "not observed between", and the stretch lengths stop at the gap.
Counts are lower bounds and the stretch is measured from the first to the last capture, so the card says "at least" and "up to".

The shards are checked against the published `p/NN.json` and `history.json` before they are written. A package whose card differs from them gets {"withheld": reason}; if the totals differ
no card is published. The page then shows no card. The build never fails because of this module.
"""
import json
from pathlib import Path

import gaps
from gaps import add_capture, days_between, gaps_of, is_gap

V = 1
META_KEYS = ('archive_start', 'snapshot_date')
# `built` is the build time (`generated_at`) that every p/NN.json shard of the same build carries: the page shows a card only when both files say the same.


def shard_name(vnr):
    return vnr[-2:]


def capture_days(history):
    return [h['date'] for h in history]


def coverage(days):
    """What the archive holds, in the words of the card: the latest run of captures without a long gap, and what lies before it.
    {'captures', 'first', 'last', 'earlier': None | {'captures', 'first', 'last'}} ('earlier' counts all the captures before the latest run)."""
    runs, previous = [], None
    for day in days:
        add_capture(runs, previous, day)
        previous = day
    last = runs[-1]
    count = lambda run: sum(run['first_seen'] <= d <= run['last_seen'] for d in days)
    earlier = None
    if len(runs) > 1:
        earlier = {'captures': sum(count(r) for r in runs[:-1]), 'first': runs[0]['first_seen'], 'last': runs[-2]['last_seen']}
    return {'captures': count(last), 'first': last['first_seen'], 'last': last['last_seen'], 'earlier': earlier}


def listed_days(events, days):
    """The captures (in order) that list the package: those covered by any of its events."""
    return [d for d in days if any(e['first_seen'] <= d <= e['last_seen'] for e in events)]


def episodes_of(listed, days):
    """Runs of consecutive captures that all list the package. Each: {'first_seen', 'last_seen', 'captures', 'spans'}; `spans` are the runs inside it without a long gap (gaps.add_capture)."""
    index = {d: i for i, d in enumerate(days)}
    out, previous = [], None
    for day in listed:
        if previous is not None and index[day] == index[previous] + 1:
            out[-1]['last_seen'] = day
            out[-1]['captures'] += 1
            add_capture(out[-1]['spans'], previous, day)
        else:
            out.append({'first_seen': day, 'last_seen': day, 'captures': 1, 'spans': []})
            add_capture(out[-1]['spans'], None, day)
        previous = day
    return out


def counted_changes(e, history, end_date_changes):
    """[(old, new)] entries of `end_changes` of one event that `end_date_changes` (scripts/build.py) counts: it is asked about each change on its own, as the only notice of a one-notice list."""
    return [(before, after) for before, after in zip(e['end_changes'], e['end_changes'][1:])
            if end_date_changes([{'removed_on': None, 'end_changes': [before, after]}], history)['changed'] == 1]


def end_estimate_changes(events, history, end_date_changes):
    """[(old date, new date)] of the changes the build counts, for all the events of a package."""
    return [(b['date'], a['date']) for e in events for b, a in counted_changes(e, history, end_date_changes)]


def latest_event(events):
    return max(events, key=lambda e: (e['last_seen'], e['first_seen'], e.get('DateOfTheNotification', '')))


def card(events, days, history, end_date_changes, series_start):
    """The card of one package from its events (all of them, current or gone). `series_start` is the first capture of the latest run of captures (coverage['first'])."""
    listed = listed_days(events, days)
    episodes = episodes_of(listed, days)
    spans = [s for ep in episodes for s in ep['spans']]
    gaps = [g for ep in episodes for g in gaps_of(ep['spans'])]
    first = episodes[0]['first_seen']
    last_day = days[-1]
    left = None
    if episodes[-1]['last_seen'] != last_day:
        end = episodes[-1]['last_seen']
        after = days[days.index(end) + 1]
        left = {'on': after, 'last_seen': end, 'after_gap': is_gap(end, after)}
    changes = end_estimate_changes(events, history, end_date_changes)
    later = [days_between(a, b) for a, b in changes if days_between(a, b) > 0]
    latest = latest_event(events)
    return {'notices': len(events), 'first_seen': first,
            'first_capture': 'archive' if first == days[0] else 'series' if first == series_start else '',
            'episodes': [{'first_seen': ep['first_seen'], 'last_seen': ep['last_seen'], 'captures': ep['captures']} for ep in episodes],
            'times': len(episodes), 'gaps': gaps, 'longest': max(days_between(s['first_seen'], s['last_seen']) for s in spans), 'left': left,
            'end': {'changes': len(changes), 'later': len(later), 'earlier': sum(days_between(a, b) < 0 for a, b in changes), 'max_later': max(later, default=0),
                    'estimate': latest.get('EndingDate') or None, 'current': latest.get('removed_on') is None}}


def notices_changed(events, history, end_date_changes):
    """How many of the current notices of the package changed their estimate, as the build's own function counts them (what history.json sums over all packages)."""
    return end_date_changes([e for e in events if e.get('removed_on') is None], history)['changed']


def differences(vnr, c, mine, history, end_date_changes):
    """Reason codes (empty when the card agrees) for the card `c` against its sources: `mine`, the events of the package as published in p/NN.json (read back from the file),
    and the build's own end date function."""
    if not mine or len(mine) != c['notices']:
        return ['notices']
    why = []
    if c['first_seen'] != min(e['first_seen'] for e in mine) or c['episodes'][0]['first_seen'] != c['first_seen'] or c['episodes'][-1]['last_seen'] != max(e['last_seen'] for e in mine):
        why.append('dates')
    now = [e for e in mine if not e.get('removed_on')]
    if bool(c['left']) != (not now) or (c['left'] and c['left']['on'] != max(e['removed_on'] for e in mine)):
        why.append('left')
    if c['end']['estimate'] != latest_event(mine).get('EndingDate'):
        why.append('estimate')
    if c['end']['changes'] != sum(len(counted_changes(e, history, end_date_changes)) for e in mine) or notices_changed(mine, history, end_date_changes) != sum(bool(counted_changes(e, history, end_date_changes)) for e in now):
        why.append('end_changes')
    return why


def cards(events, history, end_date_changes):
    """({vnr: card}, {vnr: reason}) for every package with at least one event. A package whose card cannot be made is in the second part only."""
    days = capture_days(history)
    series = coverage(days)['first']
    by_vnr = {}
    for e in events:
        by_vnr.setdefault(e['NordicArticleNumber'], []).append(e)
    out, withheld = {}, {}
    for vnr, mine in sorted(by_vnr.items()):
        try:
            out[vnr] = card(mine, days, history, end_date_changes, series)
        except Exception as error:     # one package must never stop the others
            withheld[vnr] = 'error'
            print(f'::warning::History card {ascii(vnr)}: {type(error).__name__}: {ascii(str(error))}')
    return out, withheld, by_vnr


def empty_shards(meta, days):
    head = dict({'v': V}, **{k: meta[k] for k in META_KEYS}, built=meta['generated_at'], max_gap_days=gaps.MAX_GAP_DAYS, coverage=coverage(days))
    return {f'{n:02d}': dict(head, packages={}) for n in range(100)}


def read_published(site, meta_built):
    """(events of every p/NN.json, history.json's end_changes), read back from the files the page reads."""
    published, built = [], set()
    for shard_file in sorted((Path(site) / 'p').glob('[0-9][0-9].json')):
        shard = json.loads(shard_file.read_text(encoding='utf-8'))
        published += shard['events']
        built.add(shard.get('generated_at'))
    if built != {meta_built}:
        raise ValueError('p/NN.json and the cards come from different builds')
    return published, json.loads((Path(site) / 'history.json').read_text(encoding='utf-8'))['end_changes']


def build_shards(events, history, meta, end_date_changes, published, history_end):
    """(shards, withheld {vnr: reason}). Raises when a total disagrees: then there is no card at all."""
    days = capture_days(history)
    found, withheld, by_vnr = cards(events, history, end_date_changes)
    if history_end['max_gap_days'] != gaps.MAX_GAP_DAYS or history_end['to'] != days[-1]:
        raise ValueError('the history of the build and history.json use different limits')
    total = sum(notices_changed(by_vnr[v], history, end_date_changes) for v in found) if len(found) == len(by_vnr) else None
    if total != history_end['changed']:
        raise ValueError(f'end date changes of the cards ({total}) differ from history.json ({history_end["changed"]})')
    if len(published) != len(events):
        raise ValueError('p/NN.json holds a different number of notices')
    published_by = {}
    for e in published:
        published_by.setdefault(e['NordicArticleNumber'], []).append(e)
    shards = empty_shards(meta, days)
    for vnr, c in found.items():
        try:
            why = differences(vnr, json.loads(json.dumps(c)), published_by.get(vnr, []), history, end_date_changes)
        except Exception as error:
            why = ['error']
            print(f'::warning::History card {ascii(vnr)}: {type(error).__name__}: {ascii(str(error))}')
        if why:
            withheld[vnr] = ','.join(why)
        shards[shard_name(vnr)]['packages'][vnr] = {'withheld': withheld[vnr]} if vnr in withheld else c
    for vnr, reason in withheld.items():
        shards[shard_name(vnr)]['packages'].setdefault(vnr, {'withheld': reason})
    return shards, withheld


def clear_folder(folder):
    """Delete every file in `folder`. A file that cannot be deleted does not stop the others; the errors are returned (ASCII text) for one warning."""
    errors = []
    for old in list(Path(folder).glob('*')):
        try:
            if old.is_file():
                old.unlink()
        except OSError as error:
            errors.append(f'{ascii(old.name)}: {type(error).__name__}: {ascii(str(error))}')
    return errors


def publish_cards(site, events, history, meta, end_date_changes):
    """Write site/h/NN.json. Never raises. It first removes everything in site/h/; if anything fails or a total differs, no shard is left and a warning is printed (the page then shows no card)."""
    folder = Path(site) / 'h'
    errors = clear_folder(folder)
    try:
        published, history_end = read_published(site, meta['generated_at'])
        shards, withheld = build_shards(events, history, meta, end_date_changes, published, history_end)
        folder.mkdir(exist_ok=True)
        for name, shard in shards.items():
            (folder / f'{name}.json').write_text(json.dumps(shard, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    except Exception as error:
        print(f'::warning::History cards not built: {type(error).__name__}: {ascii(str(error))}')
        errors += clear_folder(folder)
        if errors:
            print(f'::warning::History cards: files not removed: {errors[:5]}')
        return {'cards': 0, 'withheld': '*'}
    if errors:
        print(f'::warning::History cards: files not removed: {errors[:5]}')
    if withheld:
        print(f'::warning::History cards withheld: {ascii(sorted(withheld.items())[:10])}')
    return {'cards': sum(len(s['packages']) for s in shards.values()) - len(withheld), 'withheld': len(withheld)}
