"""Group pages (site/group.html?g=<code>): main's own data, re-published. This module has no rules of its own.

- Rows on Fimea's shortage list: one for each VNR with a current notice in the group, its representative notice (triage.one_per_vnr) as current.json holds it.
- Other interchangeable packages: the medicine page list of the group (`build.group_lists`, the same list as in p/NN.json), unchanged. When two entries
  have the same VNR the first one stays (presentation only).
- The medicine page lists are read back from the published p/NN.json, so the page and p/ cannot come from two computations (two days).
- Counts: the number of listed packages (VNRs), `other_packages_count` of current.json (null: not known, build.register), and the number of different companies among the alternative rows.
The page reads `g/NN.json`, NN being the last two digits of the group code (100 files, as with `p/NN.json`). A group with no current notice is in no file.
`group_shards` compares every published field of a page with its sources and withholds a group that differs ({"withheld": reason} in its own shard); it never fails the build.
"""
import json
import re
from collections import Counter
from pathlib import Path

from triage import medicine_name, one_per_vnr

META_KEYS = ('archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked')


def shard_name(code):
    return code[-2:]


def by_group(current):
    out = {}
    for e in current:
        if e.get('substitution_group'):
            out.setdefault(e['substitution_group'], []).append(e)
    return out


def heading(events):
    """The words of the page title: active substance, strength and form of the notices of the group. A group can write its strength or form in
    different ways; the most common spelling wins, then alphabetical order."""
    count = Counter()
    for e in events:
        # medicine_name keeps the "hydrogen" of a salt such as "Rivastigmine hydrogen tartrate"; it is not part of the name of a medicine.
        name = ' '.join(re.sub(r'(?<=\w) hydrogen\b', '', medicine_name(e.get('substances', ''))).split())
        count[(name or e.get('name', ''), e.get('strength', ''), e.get('form', ''))] += 1
    substance, strength, form = sorted(count, key=lambda k: (-count[k], k))[0]
    return {'substance': substance, 'strength': strength, 'form': form}


def alternative_rows(entries):
    """The medicine page's alternatives for the group, one entry for each VNR (the first one, in the order of the list)."""
    seen, out = set(), []
    for i in entries:
        if i['vnr'] not in seen:
            seen.add(i['vnr'])
            out.append(i)
    return out


def group_page(events, entries):
    """The data of one group page from the current notices `events` of the group and the medicine page list `entries` (its `available` part).
    A listed row links to its notice; an alternative row is plain text with its VNR.
    A package is a VNR: one listed row and one count for each, from its representative notice (triage.one_per_vnr)."""
    events = one_per_vnr(events)
    alt = alternative_rows(entries)
    companies = sorted({i['company'] for i in alt if i['company']}, key=str.casefold)

    def row(vnr, i, listed):
        return {'vnr': vnr, 'name': i.get('name', ''), 'strength': i.get('strength', ''), 'pack_label': i.get('pack_label', {}), 'company': i['company'], 'listed': listed,
                'alt': not listed, 'link': vnr if listed else ''}
    packages = [row(e['NordicArticleNumber'], dict(e, company=e.get('Company', '')), True) for e in events] + [row(i['vnr'], i, False) for i in alt]
    return {'heading': heading(events), 'counts': {'listed': len(events), 'alternatives': events[0]['other_packages_count'], 'companies': len(companies)},
            'alt_companies': companies, 'packages': packages}


def differences(events, entries, page):
    """Reason codes (empty when the page agrees) for a published `page` against its sources: the current notices `events` of the group, the medicine page list `entries`
    as published in p/NN.json (`available` and `short`), and the alternatives count of current.json. Every published field is compared."""
    why = []
    events = one_per_vnr(events)
    listed = [p for p in page['packages'] if p['listed']]
    alt = [p for p in page['packages'] if not p['listed']]
    if any(p['link'] for p in alt):
        why.append('alternative_link')
    want = sorted((e['NordicArticleNumber'], e.get('name', ''), e.get('strength', ''), e.get('pack_label', {}), e.get('Company', '')) for e in events)
    if sorted((p['vnr'], p['name'], p['strength'], p['pack_label'], p['company']) for p in listed) != want or page['counts']['listed'] != len(events):
        why.append('listed_rows')
    first = alternative_rows(entries['available'])
    if [(p['vnr'], p['name'], p['strength'], p['pack_label'], p['company']) for p in alt] != [(i['vnr'], i['name'], i['strength'], i['pack_label'], i['company']) for i in first]:
        why.append('alternative_rows')
    if page['alt_companies'] != sorted({i['company'] for i in first if i['company']}, key=str.casefold) or page['counts']['companies'] != len(page['alt_companies']):
        why.append('companies')
    if {e['other_packages_count'] for e in events} != {page['counts']['alternatives']} or len(alt) != (page['counts']['alternatives'] or 0):
        why.append('count')
    # The package that p/NN.json marks as on the list must be the package of the notice, field for field.
    for i in (i for i in entries['short'] if i.get('listed')):
        mine = [e for e in events if (e.get('current_vnr') or e['NordicArticleNumber']) == i['vnr']]
        if not mine or any((e.get('name', ''), e.get('strength', ''), e.get('pack_label', {})) != (i['name'], i['strength'], i['pack_label']) for e in mine):
            why.append('listed_package')
            break
    for e in events:
        if any(i['vnr'] == (e.get('current_vnr') or e['NordicArticleNumber']) for i in entries['short'] if not i.get('listed')):
            why.append('listed_package')
            break
    return why


def valid_code(code):
    """A group code the page can show: exactly four ASCII digits 0-9 (the same rule as site/group.js, /^[0-9]{4}$/). The shard of a code is its last two digits."""
    return isinstance(code, str) and bool(re.fullmatch(r'[0-9]{4}', code))


def empty_shards(meta):
    """Every shard says what it is: `v` 1, the dates of the data, and its groups. A group is a page or {"withheld": reason}."""
    return {f'{n:02d}': dict({'v': 1}, **{k: meta[k] for k in META_KEYS}, groups={}) for n in range(100)}


def group_shards(current, lists, meta):
    """({'00': {...meta, 'groups': {code: page | {'withheld': reason}}}, ..., '99': ...}, {code: reason}) for the groups of the current notices. `lists` is the medicine
    page lists as published in p/NN.json. A group whose page differs from its sources in any field, or whose check raises an error, gets {'withheld': reason} in its own
    shard and no rows anywhere. A code the page cannot show (not four ASCII digits) has no shard; it is only in the second part, with reason `code`."""
    shards = empty_shards(meta)
    withheld = {}
    for code, events in sorted(by_group(current).items(), key=lambda kv: str(kv[0])):
        try:
            if not valid_code(code):
                withheld[code] = 'code'
                continue
            entries = lists.get(code, {'available': [], 'short': []})
            page = group_page(events, entries['available'])
            why = differences(events, entries, json.loads(json.dumps(page)))
            if why:
                withheld[code] = ','.join(why)
        except Exception as error:     # a group page must never stop the build
            withheld[str(code)] = 'error'
            print(f'::warning::Group page {ascii(code)}: {type(error).__name__}: {ascii(str(error))}')
        if valid_code(code):
            shards[shard_name(code)]['groups'][code] = {'withheld': withheld[code]} if code in withheld else page
    return shards, withheld


def publish_groups(site, current, meta):
    """Write site/g/NN.json from the current notices and the p/NN.json files already written in `site`. Never raises. It first removes everything in site/g/, writes each
    shard under a temporary name and renames it, and if anything fails it removes every shard again: no shard is left (not an old one either), a warning is printed, and the
    page then shows its neutral message for every group."""
    group_dir = Path(site) / 'g'
    try:
        published = {}
        for shard_file in sorted((Path(site) / 'p').glob('[0-9][0-9].json')):
            published.update(json.loads(shard_file.read_text(encoding='utf-8'))['groups'])
        shards, withheld = group_shards(current, published, meta)
    except Exception as error:
        print(f'::warning::Group pages not built: {type(error).__name__}: {ascii(str(error))}')
        shards, withheld = None, {'*': 'error'}
    def clear():
        for old in list(group_dir.glob('*')):
            if old.is_file():
                old.unlink()
    try:
        group_dir.mkdir(exist_ok=True)
        clear()
        if shards is not None:
            for name, shard in shards.items():
                temp = group_dir / f'{name}.json.tmp'
                temp.write_text(json.dumps(shard, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
                temp.replace(group_dir / f'{name}.json')
    except Exception as error:
        print(f'::warning::Group pages not written: {type(error).__name__}: {ascii(str(error))}')
        withheld = {'*': 'error'}
        try:
            clear()
        except Exception:
            pass
    for code, why in withheld.items():
        print(f'::warning::Group page {ascii(code)} withheld ({ascii(why)})')
    print(f'group pages withheld: {len(withheld)}')
    return withheld


def discard_groups(site, error):
    """Last resort, called by the build when `publish_groups` itself raised: print a warning (ASCII only, safe in any console) and empty site/g/ as far as possible,
    so the page shows its neutral message for every group. Never raises."""
    try:
        print(f'::warning::Group pages failed: {type(error).__name__}: {ascii(str(error))}')
        for old in list((Path(site) / 'g').glob('*')):
            if old.is_file():
                old.unlink()
    except Exception:
        pass
