"""History cards (site/h/NN.json): what the captures show about one package over time. This module has no rules of its own about gaps or end dates.

A package can have notices under more than one number: its own VNR and older ones that build.register has checked (`package_vnr`, `package_aliases`). It has one card, made from all of
its notices, and the card stands under each of its numbers (triage.package_number, the rule by which the page collects the notices too).

Everything comes from the data the build already holds: the events (`first_seen`, `last_seen`, `removed_on`, `end_changes`) and the list of captures (`history`).
- Gaps between captures: `gaps.py` (`add_capture`, `gaps_of`, `is_gap`, `days_between`), the one place where MAX_GAP_DAYS is set.
- End date changes: `build.end_date_changes`, called once for each change (the caller passes it in). A change counts when that function counts it, so there is no second rule.
  A change that it does not count lies over a gap (`moves_over_gaps`): the card gives both dates with their captures instead of a number, and never says that no change was seen.
- An event is listed in every capture from its `first_seen` to its `last_seen` (an event that is missing from a capture ends and a new one starts), so the captures that list a package
  are the captures covered by any of its events.

A time the package was reported is an *episode*: a run of consecutive captures that all list it. Two episodes are separated only when a capture shows the package off the list ("proven"
repeats). A gap between captures (more than MAX_GAP_DAYS) never makes a repeat: the episode keeps one `gaps` entry, "not observed between". Counts are lower bounds, so the card says "at least".
The card states no length of a listing and no day on which a package left: only the last capture that lists it and that the latest capture does not.

Before the shards are written every card is checked against what the page reads, the published `p/NN.json` events and the capture list of `history.json`: the episodes, gaps and last listing
are counted again from those events, the end date changes are counted again with the build's own function (number, later, earlier, largest later move, and that the move fits between the
earliest and latest estimate seen), the counted changes and those over a gap must together be all the changes of the notices, and the coverage is compared with the capture list. A package whose card differs gets {"withheld": reason}; if a total differs no card is published.
The page then shows no card. The build never fails because of this module.
"""
import json
from pathlib import Path

import gaps
from gaps import add_capture, days_between, gaps_of
from triage import package_number, representative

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


def notice_of(e, latest):
    """Whose notice an event of the package is: the `latest` one, whose estimate the card shows, an `earlier` one that was gone before the latest one came, or an `other` one."""
    return 'latest' if e is latest else 'earlier' if e['last_seen'] < latest['first_seen'] else 'other'


def changes_by_notice(events, history, end_date_changes):
    """[{'notice', 'changes', 'later', 'earlier'}] for each notice whose end date changed, the latest one first and then from the newest to the oldest: the counted changes of the package are
    not all of the notice whose estimate the card shows."""
    latest, out = representative(events), []
    for e in events:
        if moves := [days_between(b['date'], a['date']) for b, a in counted_changes(e, history, end_date_changes)]:
            out.append(((e is latest, e['last_seen'], e['first_seen'], len(moves), sum(m > 0 for m in moves)),
                        {'notice': notice_of(e, latest), 'changes': len(moves), 'later': sum(m > 0 for m in moves), 'earlier': sum(m < 0 for m in moves)}))
    return [entry for _, entry in sorted(out, key=lambda x: x[0], reverse=True)]


def moves_over_gaps(events, days, history, end_date_changes):
    """[{'from', 'to', 'old', 'new', 'notice'}] for each end date change that the build does not count, because the capture before it is too long ago: the last capture with the old date, the
    first one with the new date, and whose notice it is (`notice_of`)."""
    latest, previous = representative(events), dict(zip(days[1:], days))
    out = []
    for e in events:
        counted = counted_changes(e, history, end_date_changes)
        notice = notice_of(e, latest)
        out += [{'from': previous[after['seen']], 'to': after['seen'], 'old': before['date'], 'new': after['date'], 'notice': notice}
                for before, after in zip(e['end_changes'], e['end_changes'][1:]) if (before, after) not in counted]
    return sorted(out, key=lambda m: (m['to'], m['notice'], m['old'], m['new']))


def numbers_of(events):
    """Every number under which a page can ask for the package of `events`, as packageMatches in site/lib.js: the numbers of its notices, its current number and the older ones."""
    return {n for e in events for n in (e['NordicArticleNumber'], package_number(e), *e.get('package_aliases', []))}


def card(events, days, history, end_date_changes, series_start):
    """The card of one package from its events (all of them, current or gone). `series_start` is the first capture of the latest run of captures (coverage['first'])."""
    listed = listed_days(events, days)
    episodes = episodes_of(listed, days)
    gaps = [g for ep in episodes for g in gaps_of(ep['spans'])]
    first = episodes[0]['first_seen']
    last_day = days[-1]
    left = None
    if episodes[-1]['last_seen'] != last_day:
        end = episodes[-1]['last_seen']
        left = {'last_seen': end}
    changes = end_estimate_changes(events, history, end_date_changes)
    later = [days_between(a, b) for a, b in changes if days_between(a, b) > 0]
    latest = representative(events)
    return {'notices': len(events), 'first_seen': first,
            'first_capture': 'archive' if first == days[0] else 'series' if first == series_start else '',
            'episodes': [{'first_seen': ep['first_seen'], 'last_seen': ep['last_seen'], 'captures': ep['captures']} for ep in episodes],
            'times': len(episodes), 'gaps': gaps, 'left': left,
            'end': {'changes': len(changes), 'later': len(later), 'earlier': sum(days_between(a, b) < 0 for a, b in changes), 'max_later': max(later, default=0),
                    'by_notice': changes_by_notice(events, history, end_date_changes), 'over_gap': moves_over_gaps(events, days, history, end_date_changes), 'estimate': latest.get('EndingDate') or None, 'current': latest.get('removed_on') is None}}


def notices_changed(events, history, end_date_changes):
    """How many of the current notices of the package changed their estimate, as the build's own function counts them (what history.json sums over all packages)."""
    return end_date_changes([e for e in events if e.get('removed_on') is None], history)['changed']


def differences(vnr, c, mine, days, history, end_date_changes):
    """Reason codes (empty when the card agrees) for the card `c` against its sources: `mine`, the events of the package as published in p/NN.json (read back from the file),
    `days` and `history`, the capture list and the history entries of history.json, and the build's own end date function. Everything the card says is counted again from them."""
    if not mine or len(mine) != c['notices']:
        return ['notices']
    why = []
    last = max(e['last_seen'] for e in mine)
    if c['first_seen'] != min(e['first_seen'] for e in mine) or c['episodes'][0]['first_seen'] != c['first_seen'] or c['episodes'][-1]['last_seen'] != last:
        why.append('dates')
    again = episodes_of(listed_days(mine, days), days)
    if [(e['first_seen'], e['last_seen'], e['captures']) for e in again] != [(e['first_seen'], e['last_seen'], e['captures']) for e in c['episodes']] or c['times'] != len(again) \
            or c['gaps'] != [g for e in again for g in gaps_of(e['spans'])] or c['times'] > len(days) or sum(e['captures'] for e in c['episodes']) > len(days):
        why.append('episodes')
    now = [e for e in mine if not e.get('removed_on')]
    if bool(c['left']) != (not now) or bool(c['left']) != (last != days[-1]) or (c['left'] and c['left'] != {'last_seen': last}):
        why.append('left')
    if c['end']['estimate'] != representative(mine).get('EndingDate') or c['end']['current'] != bool(now):
        why.append('estimate')
    counted = [pair for e in mine for pair in counted_changes(e, history, end_date_changes)]
    moves = [days_between(b['date'], a['date']) for b, a in counted]
    end = c['end']
    dates = [x['date'] for e in mine for x in e['end_changes']]
    if (end['changes'], end['later'], end['earlier'], end['max_later']) != (len(moves), sum(m > 0 for m in moves), sum(m < 0 for m in moves), max([m for m in moves if m > 0], default=0)) \
            or end['later'] + end['earlier'] != end['changes'] or not 0 <= end['max_later'] <= days_between(min(dates), max(dates)) \
            or end['by_notice'] != changes_by_notice(mine, history, end_date_changes) or any(end[k] != sum(n[k] for n in end['by_notice']) for k in ('changes', 'later', 'earlier')) \
            or notices_changed(mine, history, end_date_changes) != sum(bool(counted_changes(e, history, end_date_changes)) for e in now):
        why.append('end_changes')
    if end['over_gap'] != moves_over_gaps(mine, days, history, end_date_changes) or len(counted) + len(end['over_gap']) != sum(len(e['end_changes']) - 1 for e in mine) \
            or any((m['from'], m['to']) not in [(g['from'], g['to']) for g in c['gaps']] for m in end['over_gap']):
        why.append('over_gap')
    return why


def by_package(events):
    """{package number: [event]}."""
    found = {}
    for e in events:
        found.setdefault(package_number(e), []).append(e)
    return found


def cards(events, history, end_date_changes):
    """({package number: card}, {package number: reason}, by_package) for every package with at least one event. A package whose card cannot be made is not in the first part."""
    days = capture_days(history)
    series = coverage(days)['first']
    packages = by_package(events)
    out, withheld = {}, {}
    for vnr, mine in sorted(packages.items()):
        try:
            out[vnr] = card(mine, days, history, end_date_changes, series)
        except Exception as error:     # one package must never stop the others
            withheld[vnr] = 'error'
            print(f'::warning::History card {ascii(vnr)}: {type(error).__name__}: {ascii(str(error))}')
    return out, withheld, packages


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
    return published, json.loads((Path(site) / 'history.json').read_text(encoding='utf-8'))


def build_shards(events, history, meta, end_date_changes, published, history_file):
    """(shards, withheld {package number: reason}). Raises when a total disagrees: then there is no card at all."""
    days = capture_days(history)
    found, withheld, packages = cards(events, history, end_date_changes)
    history_end = history_file['end_changes']
    days_pub = capture_days(history_file['history'])
    if days_pub != days or days[-1] != meta['snapshot_date'] or coverage(days_pub) != coverage(days):
        raise ValueError('the capture list of history.json differs from the cards')
    if history_end['max_gap_days'] != gaps.MAX_GAP_DAYS or history_end['to'] != days[-1]:
        raise ValueError('the history of the build and history.json use different limits')
    total = sum(notices_changed(packages[v], history, end_date_changes) for v in found) if len(found) == len(packages) else None
    if total != history_end['changed']:
        raise ValueError(f'end date changes of the cards ({total}) differ from history.json ({history_end["changed"]})')
    if len(published) != len(events):
        raise ValueError('p/NN.json holds a different number of notices')
    published_by = by_package(published)
    shards = empty_shards(meta, days)
    for vnr, c in found.items():
        try:
            why = differences(vnr, json.loads(json.dumps(c)), published_by.get(vnr, []), days_pub, history_file['history'], end_date_changes)
        except Exception as error:
            why = ['error']
            print(f'::warning::History card {ascii(vnr)}: {type(error).__name__}: {ascii(str(error))}')
        if why:
            withheld[vnr] = ','.join(why)
    for vnr, mine in packages.items():
        for number in sorted(numbers_of(mine)):
            shards[shard_name(number)]['packages'][number] = {'withheld': withheld[vnr]} if vnr in withheld else found[vnr]
    return shards, withheld


def clear_folder(folder):
    """Delete every file in `folder`. Nothing here can raise: a folder that cannot be read, or a file that cannot be deleted, is reported in the returned list (ASCII text) and the
    others are still tried."""
    errors = []
    try:
        found = list(Path(folder).glob('*'))
    except OSError as error:
        return [f'{type(error).__name__}: {ascii(str(error))}']
    for old in found:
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
        published, history_file = read_published(site, meta['generated_at'])
        shards, withheld = build_shards(events, history, meta, end_date_changes, published, history_file)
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
    return {'cards': sum('withheld' not in c for s in shards.values() for c in s['packages'].values()), 'withheld': len(withheld)}
