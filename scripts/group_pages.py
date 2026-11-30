"""Group pages (site/group.html?g=<code>): main's own data, re-published. This module has no rules of its own.

- Rows on Fimea's shortage list: the current notices of the group, exactly as current.json holds them (one row for each notice).
- Other interchangeable packages: the medicine page list of the group (`build.group_lists`, the same list as in p/NN.json), unchanged. When two entries
  have the same VNR the first one stays (presentation only).
- Counts: the number of notices, `other_packages_count` of current.json, and the number of different companies among the alternative rows.
The page reads `g/NN.json`, NN being the last two digits of the group code (100 files, as with `p/NN.json`). A group with no current notice is in no file.
`assert_consistent` is run by the build: the page and its sources must agree, or the build fails and the deployed site stays as it was.
"""
import re
from collections import Counter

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


def group_page(events, entries, has_page):
    """The data of one group page from the current notices `events` of the group and the medicine page list `entries` (its `available` part)."""
    alt = alternative_rows(entries)
    companies = sorted({i['company'] for i in alt if i['company']}, key=str.casefold)

    def row(vnr, i, listed):
        return {'vnr': vnr, 'name': i.get('name', ''), 'strength': i.get('strength', ''), 'pack_label': i.get('pack_label', {}), 'company': i['company'], 'listed': listed,
                'alt': not listed, 'link': vnr if listed or vnr in has_page else ''}
    packages = [row(e['NordicArticleNumber'], dict(e, company=e.get('Company', '')), True) for e in events] + [row(i['vnr'], i, False) for i in alt]
    return {'heading': heading(events), 'counts': {'listed': len(events), 'alternatives': events[0]['other_packages_count'], 'companies': len(companies)},
            'alt_companies': companies, 'packages': packages}


def group_shards(current, lists, has_page, meta):
    """{'00': {...meta, 'groups': {code: page}}, ..., '99': ...} for the groups of the current notices."""
    shards = {f'{n:02d}': dict({k: meta[k] for k in META_KEYS}, groups={}) for n in range(100)}
    for code, events in sorted(by_group(current).items()):
        shards[shard_name(code)]['groups'][code] = group_page(events, lists.get(code, {}).get('available', []), has_page)
    return shards


def assert_consistent(current, shards, lists):
    """Fail the build when a group page differs from its sources: the listed rows are the current notices of the group, the alternative rows are the entries
    of the medicine page list (VNR, name, company), and the alternatives count is the `other_packages_count` of every notice and the number of rows."""
    pages = {c: page for shard in shards.values() for c, page in shard['groups'].items()}
    groups = by_group(current)
    problems = []
    for code, events in sorted(groups.items()):
        page = pages.get(code)
        if page is None:
            problems.append(f'{code}: no group page')
            continue
        listed = [p['vnr'] for p in page['packages'] if p['listed']]
        alt = [p for p in page['packages'] if p['alt']]
        entries = {(i['vnr'], i['name'], i['company']) for i in lists.get(code, {}).get('available', [])}
        if sorted(listed) != sorted(e['NordicArticleNumber'] for e in events):
            problems.append(f'{code}: listed rows differ from the current notices')
        if {a['vnr'] for a in alt} != {v for v, _, _ in entries} or any((a['vnr'], a['name'], a['company']) not in entries for a in alt):
            problems.append(f'{code}: alternative rows differ from the medicine page list')
        counts = {e['other_packages_count'] for e in events}
        if counts != {page['counts']['alternatives']} or len(alt) != page['counts']['alternatives']:
            problems.append(f'{code}: page alternatives {page["counts"]["alternatives"]} ({len(alt)} rows), current.json {sorted(counts)}')
    problems += [f'{c}: group page without a current notice' for c in sorted(set(pages) - set(groups))]
    if problems:
        raise ValueError('Group pages disagree with their sources: ' + '; '.join(problems[:10]))
