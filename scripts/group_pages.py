"""Group pages (site/group.html?g=<code>): main's own data, re-published. This module has no rules of its own.

- Rows on Fimea's shortage list: the current notices of the group, exactly as current.json holds them (one row for each notice).
- Other interchangeable packages: the medicine page list of the group (`build.group_lists`, the same list as in p/NN.json), unchanged. When two entries
  have the same VNR the first one stays (presentation only).
- The medicine page lists are read back from the published p/NN.json, so the page and p/ cannot come from two computations (two days).
- Counts: the number of notices, `other_packages_count` of current.json, and the number of different companies among the alternative rows.
The page reads `g/NN.json`, NN being the last two digits of the group code (100 files, as with `p/NN.json`). A group with no current notice is in no file.
`group_shards` compares every published field of a page with its sources and withholds a group that differs (site/g/withheld.json); it never fails the build.
"""
import json
import re
from collections import Counter
from pathlib import Path

from triage import medicine_name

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
    A listed row links to its notice; an alternative row is plain text with its VNR."""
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
    if {e['other_packages_count'] for e in events} != {page['counts']['alternatives']} or len(alt) != page['counts']['alternatives']:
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
    """A group code the page can show: four digits (the same rule as site/group.js). The shard of a code is its last two digits."""
    return bool(re.fullmatch(r'\d{4}', code or ''))


def empty_shards(meta):
    return {f'{n:02d}': dict({k: meta[k] for k in META_KEYS}, groups={}) for n in range(100)}


def group_shards(current, lists, meta):
    """({'00': {...meta, 'groups': {code: page}}, ..., '99': ...}, {code: reason}) for the groups of the current notices. `lists` is the medicine page lists as
    published in p/NN.json. A group whose page differs from its sources in any field, that has a code the page cannot show, or whose check raises an error, is not
    published: it is in the second part with a reason code."""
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
            else:
                shards[shard_name(code)]['groups'][code] = page
        except Exception as error:     # a group page must never stop the build
            withheld[str(code)] = 'error'
            print(f'::warning::Group page {code}: {type(error).__name__}: {error}')
    return shards, withheld


def publish_groups(site, current, meta):
    """Write site/g/NN.json and site/g/withheld.json from the current notices and the p/NN.json files already written in `site`. Never raises: if the whole step
    breaks, an empty set of shards is written with `*` in the withheld list (no group page is shown) and the build goes on."""
    group_dir = Path(site) / 'g'
    try:
        published = {}
        for shard_file in sorted((Path(site) / 'p').glob('[0-9][0-9].json')):
            published.update(json.loads(shard_file.read_text(encoding='utf-8'))['groups'])
        shards, withheld = group_shards(current, published, meta)
    except Exception as error:
        print(f'::warning::Group pages not built: {type(error).__name__}: {error}')
        shards, withheld = empty_shards(meta), {'*': 'error'}
    try:
        group_dir.mkdir(exist_ok=True)
        for name, shard in shards.items():
            (group_dir / f'{name}.json').write_text(json.dumps(shard, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        (group_dir / 'withheld.json').write_text(json.dumps({'withheld': withheld}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    except Exception as error:
        print(f'::warning::Group pages not written: {type(error).__name__}: {error}')
    for code, why in withheld.items():
        print(f'::warning::Group page {code} withheld ({why})')
    print(f'group pages withheld: {len(withheld)}')
    return withheld
