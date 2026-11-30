"""Group pages: one page for each substitution group that has at least one package on Fimea's shortage list (site/group.html?g=<code>).

The group page defines no package identity of its own. It uses the objects and rules that already decide `other_packages_count`/`impact` in current.json and
the list of other packages on the medicine page (`build.group_lists`): the register members of the group that `build.register` collects, a package is on
the shortage list when its VNR or an old VNR is in the shortage file, and a package is an interchangeable package found in the data by
`triage.is_available_alternative` (the rule that sets the impact level). So the page, current.json and the medicine page list agree by construction,
including their imperfect results where the register has duplicate VNR records or a VNR that is also an old VNR of another package (docs/internals.md,
"Known limit"). A VNR counts once on this page, as in current.json: records with the same VNR make one row.
`assert_consistent` checks the three against each other in every build.

The page reads `g/NN.json`, where NN is the last two digits of the group code (every one of the 100 files exists, as with `p/NN.json`).
A group without a listed package is not in any file: the page then gives a dated answer that no package of the group is listed, and nothing more.
Packages without a group (`nogroup`) never get a page. The page holds the shortage list of its capture date and the register of its date, no history.
"""
import re
from collections import Counter

from triage import is_available_alternative, medicine_name

META_KEYS = ('archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked')


def shard_name(code):
    return code[-2:]


def assert_consistent(current, shards, lists):
    """Fail the build when the group pages (`shards`), the medicine page lists (`lists`) and current.json (`current`, the notices on the list)
    disagree: for every group, the alternatives of the page equal `other_packages_count` of each of its notices and the alternative VNRs of the
    medicine page list, and the rows marked as listed include the package of every notice (a package that only lists a notice's VNR as an old VNR is listed too, as in the medicine page list). The deploy job runs only the build, not the tests,
    so this is the check that keeps a wrong page from going out."""
    pages = {c: page for shard in shards.values() for c, page in shard['groups'].items()}
    by_group = {}
    for e in current:
        if e.get('substitution_group'):
            by_group.setdefault(e['substitution_group'], []).append(e)
    problems = []
    for code, events in sorted(by_group.items()):
        page = pages.get(code)
        if page is None:
            problems.append(f'{code}: no group page')
            continue
        alt = {p['vnr'] for p in page['packages'] if p['alt']}
        listed = {p['vnr'] for p in page['packages'] if p['listed']}
        counts = {e['other_packages_count'] for e in events}
        if counts != {page['counts']['alternatives']} or len(alt) != page['counts']['alternatives']:
            problems.append(f'{code}: page alternatives {page["counts"]["alternatives"]}, current.json {sorted(counts)}')
        if code in lists and alt != {p['vnr'] for p in lists[code]['available']}:
            problems.append(f'{code}: alternatives differ from the medicine page list')
        elif code in lists:
            entries = {(i['vnr'], i['name'], i['company']) for i in lists[code]['available']}
            for p in page['packages']:
                if p['alt'] and (p['vnr'], p['name'], p['company']) not in entries:
                    problems.append(f'{code}: {p["vnr"]} is shown as {p["name"]} / {p["company"]}, not as in the medicine page list')
        if not {e.get('current_vnr') or e['NordicArticleNumber'] for e in events} <= listed or page['counts']['listed'] != len(listed):
            problems.append(f'{code}: listed rows differ from the listed packages')
    problems += [f'{c}: group page without a listed notice' for c in sorted(set(pages) - set(by_group))]
    if problems:
        raise ValueError('Group pages disagree with current.json: ' + '; '.join(problems[:10]))


def on_list(p, current_vnrs):
    """A register package is on the shortage list when its VNR or one of its old VNRs is in the current shortage file."""
    return bool(({p['vnr']} | p['old']) & current_vnrs)


def classify(members, current_vnrs, day):
    """[(package, on the shortage list, interchangeable package found in the data)] for the register packages of one group that are
    on the market (`Kaupan` 1) or on the list, in a stable order: name, strength, pack. The third value is `is_available_alternative`
    with the register day's flags, exactly the check the impact level uses. Records with the same VNR make one row, as current.json counts a VNR
    once: the row is listed or interchangeable if any record is, and ALL its fields (name, strength, pack, company, dates) come from one record, the
    first one that is an interchangeable package, else the first in the register file. Fields of two records are never mixed."""
    by_vnr = {}
    for p in members:                                    # the order of the register file
        listed = on_list(p, current_vnrs)
        if p['market'] == '1' or listed:
            alt = is_available_alternative(p, current_vnrs, day, True)
            first, was_listed, was_alt = by_vnr.get(p['vnr'], (None, False, False))
            by_vnr[p['vnr']] = (p if first is None or (alt and not was_alt) else first, was_listed or listed, was_alt or alt)
    return sorted(by_vnr.values(), key=lambda r: (r[0]['name'].casefold(), r[0]['strength'], r[0]['pack']))


def heading(rows):
    """The words of the page title: active substance, strength and form, from the register. They come from the packages on the shortage list
    (the register lists excipients as substances of some other packages, which would give a wrong title). A group can write its strength or
    form in different ways; the most common spelling among those packages wins, then alphabetical order."""
    count = Counter()
    for p, _, _ in [r for r in rows if r[1]] or rows:
        # medicine_name keeps the "hydrogen" of a salt such as "Rivastigmine hydrogen tartrate"; it is not part of the name of a medicine.
        name = ' '.join(re.sub(r'(?<=\w) hydrogen\b', '', medicine_name(p.get('substances', ''))).split())
        count[(name or p['name'], p['strength'], p.get('form', ''))] += 1
    substance, strength, form = sorted(count, key=lambda k: (-count[k], k))[0]
    return {'substance': substance, 'strength': strength, 'form': form}


def group_page(rows, has_page):
    """The data of one group page, from `classify`'s rows. `has_page` is the set of VNRs that have a package page (a notice, current or past)."""
    alt = [p for p, _, a in rows if a]
    companies = sorted({p['company'] for p in alt if p['company']}, key=str.casefold)
    packages = []
    for p, listed, a in sorted(rows, key=lambda r: not r[1]):  # listed first; sorted() is stable, so the order inside each part stays
        link = next((v for v in [p['vnr'], *sorted(p['old'])] if v in has_page), '')
        packages.append({'vnr': p['vnr'], 'name': p['name'], 'strength': p['strength'], 'pack_label': p['pack_label'], 'company': p['company'],
                         'listed': listed, 'alt': a, 'link': link})
    return {'heading': heading(rows),
            'counts': {'market': sum(p['market'] == '1' for p, _, _ in rows), 'listed': sum(listed for _, listed, _ in rows), 'alternatives': len(alt), 'companies': len(companies)},
            'alt_companies': companies, 'packages': packages}


def group_shards(codes, members, current_vnrs, day, has_page, meta):
    """{'00': {...meta, 'groups': {code: page}}, ..., '99': ...} for the groups in `codes` (the groups of the packages on the list today)."""
    shards = {f'{n:02d}': dict({k: meta[k] for k in META_KEYS}, groups={}) for n in range(100)}
    for code in sorted(codes):
        rows = classify(members.get(code, []), current_vnrs, day)
        if any(listed for _, listed, _ in rows):
            shards[shard_name(code)]['groups'][code] = group_page(rows, has_page)
    return shards
