"""Small data files for single pages, so a page does not download the whole archive.

`p/NN.json` holds every event (current or gone) of the packages whose VNR ends in NN, for the medicine page.
It also holds, for the substitution groups of its current packages, the other packages in each group; for the medicine page,
`market` (is the package marked as on the market in the register) and `pack_sizes` (which of those other packages share its pack-size class).
`prices` ({vnr: cents or null}, prescription packages only, pack_size.prices) has the packages of the shard and of its groups, and
`price_period` the days on which they hold. `dispensing_fee` is the pharmacy's fee in cents (pack_size.dispensing_fee) or null. `units` ({vnr: [count, thousandths of a euro per tablet or capsule, 'tablet' | 'capsule']}, pack_size.unit_prices) is the price per unit of the packages that have a price and a safe count.
`packs` ({vnr: row}, substances.follow_rows) has the packages of the substance pages, also those that were never on the list, for My medicines.
`forms` ({vnr: [Finnish, English] and 1 when the number has to be shown too}, substances.follow_forms) has the form of each package that can be followed.
`splitting` ({vnr: number}, splitting.splitting) has whether the tablet can be split, for the packages of the shard's notices.
`summary.json` holds the counts and a few packages that the home, trends and about pages need.
"""
from collections import Counter
from datetime import date, timedelta

from triage import counts, not_started, one_per_vnr, with_aliases

META_KEYS = ('archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked')
LONGEST = 8
NEWEST = 8
SOON_DAYS = 14  # 'starting within 2 weeks': not started (triage.not_started) and a start date up to 14 days after the data date (day 14 in, day 15 out). site/lib.js SOON_DAYS is the same.


def shard_name(vnr):
    return vnr[-2:]


def package_shards(events, meta, groups=None, market=None, pack_sizes=None, prices=None, price_period=None, units=None, leaves=None, substance=None, packs=None, fee=None, forms=None, splitting=None):
    """Return {'00': {...meta, 'events': [...], 'groups': {...}}, ..., '99': ...}; every shard exists so the page never meets a missing file."""
    groups = groups or {}
    shards = {f'{n:02d}': dict(meta, events=[], groups={}) for n in range(100)}
    for e in events:
        vnr = e['NordicArticleNumber']
        own = shard_name(vnr)
        shard = shards[own]
        shard['events'].append(e)
        linked = {shard_name(v) for v in (e.get('package_vnr', vnr), *e.get('package_aliases', []))} - {own}
        for suffix in linked:
            shards[suffix].setdefault('linked_events', []).append(e)
        g = e.get('substitution_group')
        if not e.get('removed_on') and g in groups:
            for suffix in linked | {own}:
                shards[suffix]['groups'][g] = groups[g]
    for key, values in (('market', market), ('leaves', leaves), ('substance', substance), ('packs', packs), ('forms', forms), ('splitting', splitting), ('pack_sizes', pack_sizes)):
        for shard in shards.values():
            shard[key] = {}
        for vnr, value in (values or {}).items():
            shards[shard_name(vnr)][key][vnr] = value
        for shard in shards.values():
            for e in shard.get('linked_events', []):
                vnr = e['NordicArticleNumber']
                if vnr in (values or {}):
                    shard[key][vnr] = values[vnr]
    for shard in shards.values():
        wanted = [e['NordicArticleNumber'] for e in shard['events'] + shard.get('linked_events', [])]
        wanted += [p['vnr'] for group in shard['groups'].values() for rows in (group['available'], group['short']) for p in rows]
        shard['prices'] = {v: prices[v] for v in wanted if v in prices} if prices else {}
        shard['units'] = {v: list(units[v]) for v in wanted if v in units and v in shard['prices']} if units and prices else {}
        shard['price_period'] = price_period if prices else None
        shard['dispensing_fee'] = fee if prices else None
    return shards


def summary(current, meta):
    """Counts by raw form, by ATC prefix (3 letters) and by company, the longest running and the newest current packages.
    A package is a VNR: of several notices of one VNR only the representative is counted and listed here (triage.one_per_vnr)."""
    current = one_per_vnr(current)
    upcoming = [e for e in current if not_started(e, meta['snapshot_date'])]
    started = sorted((e for e in current if not not_started(e, meta['snapshot_date'])), key=lambda e: e['UnavailableFrom'])
    # Every count and every list link on the home page uses the data date (snapshot_date), never the date of the visitor's clock.
    cutoff = (date.fromisoformat(meta['snapshot_date']) + timedelta(days=SOON_DAYS)).isoformat()
    # The list behind the link `within=14` has the same packages (filterPackages in site/lib.js), also those not started whose reported start has passed.
    later = sum(e['UnavailableFrom'] > cutoff for e in upcoming)
    soon = len(upcoming) - later
    return dict(meta, total=len(current), short_now=len(current) - soon - later, expected_soon=soon, expected_later=later, company_count=len({e['Company'] for e in current}),
                forms=dict(Counter(e.get('form', '') for e in current)),
                atc=dict(Counter((e.get('atc') or '')[:3] for e in current)),
                companies=dict(Counter(e['Company'] for e in current)), impact=with_aliases(counts(current)),
                longest=started[:LONGEST], newest=started[::-1][:NEWEST])
