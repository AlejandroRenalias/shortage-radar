"""Packages that leave the market, by the date in Fimea's register (`Kaupastapoistumispaiva`, "the package's date of leaving the market").

`leaving` gives the packages that the register has on the market with such a date in the next AHEAD days, and those that left in the last BACK days.
A package has left only when the register's own market flag says so as well: on the date itself a package that still has the flag is one that leaves, and
one that has it after its date is in neither list, because the register does not agree with itself. Nor is a package whose records do not agree on the date
(triage.exit_date).

`last` is True only when the data shows that no other package has the active substance: no register package that shares an ATC code or a substance
name with it can be on the market after the window (`others_stay`). A combination with the substance counts as another package, and so does a package
whose records do not tell. It says nothing about which medicine can replace another.
"""
from bisect import bisect_left
from datetime import date, timedelta

from medicine_map import one, owners, substance_names
from triage import exit_date, medicine_name, on_market, one_per_vnr

AHEAD = 14
BACK = 7
# Two names are of one substance when the longer one starts with the shorter one ("Darunavir", "Darunavir ethanolate"). Below this length only the same name counts.
SHORTEST_START = 6


def names_of(pack):
    """The substance names of a package for a comparison: without salt words, and without what follows a comma ("Hepatitis A virus, whole virus, inactivated")."""
    return {name.casefold() for p in pack['products'] for s in p['substances'] if (name := medicine_name(s.split(',')[0].strip()))}


def codes_of(pack):
    return {p['atc'] for p in pack['products'] if p['atc']}


def by_substance(register_packs):
    """The register packages by ATC code and by substance name, for `others_stay`: ({code: packages}, {name: packages}, the names in order)."""
    codes, names = {}, {}
    for pack in register_packs.values():
        for index, keys in ((codes, codes_of(pack)), (names, names_of(pack))):
            for key in keys:
                index.setdefault(key, []).append(pack)
    return codes, names, sorted(names)


def same_names(name, names, ordered):
    """The names of the index that are of the same substance as `name`. It joins more names than it should, never fewer: a name too many only means that a
    package is not called the last one."""
    found = {name} & names.keys()
    if len(name) >= SHORTEST_START:
        found |= {name[:n] for n in range(SHORTEST_START, len(name))} & names.keys()
        for i in range(bisect_left(ordered, name), len(ordered)):
            if not ordered[i].startswith(name):
                break
            found.add(ordered[i])
    return found


def remains(pack, until):
    """Whether a package can be on the market after `until`: one of its records is on the market that day or enters it later, or its records do not tell."""
    return pack['market'] is None or any(on_market(p, max(until, p.get('entry') or '')) for p in pack['records'])


def others_stay(index, pack, until):
    """Whether a register package that shares an ATC code or a substance name with `pack` can be on the market after `until`. Also True when the register
    names neither for `pack`, because then nothing can be said. A package that itself leaves by `until` does not count."""
    codes, names, ordered = index
    mine, named = codes_of(pack), names_of(pack)
    return not (mine or named) or any(remains(other, until) for code in mine for other in codes[code]) \
        or any(remains(other, until) for name in named for same in same_names(name, names, ordered) for other in names[same])


def leaving(register_packs, events, day):
    """{'day', 'until', 'since', 'ahead': rows, 'past': rows}. `events` are the notices of the archive, `day` the day the register is read for."""
    today = date.fromisoformat(day)
    until, since = (today + timedelta(days=AHEAD)).isoformat(), (today - timedelta(days=BACK)).isoformat()
    owner = owners(register_packs)
    known = {e['NordicArticleNumber'] for e in events}
    listed = {owner.get(e['NordicArticleNumber'], e['NordicArticleNumber']): e for e in one_per_vnr([e for e in events if not e['removed_on']])}
    ahead, past = {}, {}
    for vnr, pack in register_packs.items():
        gone = '' if vnr.startswith('#') else exit_date(pack['records'])
        if since < gone <= until:
            flag = one(r['market'] for r in pack['records'])
            if flag == '1' and (pack['market'] == 'yes' or gone == day):
                ahead[vnr] = gone
            elif flag == '0' and gone <= day:
                past[vnr] = gone
    index = by_substance(register_packs)
    last = {vnr for vnr in ahead | past if not others_stay(index, register_packs[vnr], until)}
    return {'day': day, 'until': until, 'since': since, 'ahead': rows(ahead, register_packs, listed, known, last), 'past': rows(past, register_packs, listed, known, last)}


def rows(found, register_packs, listed, known, last):
    """One row for each product, date and estimated end. `pack` is its pack size, None when the row joins several packages. `end` is the estimated end of a
    listed package when it is not before the date of leaving the market. `page` tells whether the site has a page for the package."""
    out = {}
    for vnr in sorted(found):
        products, notice = register_packs[vnr]['products'], listed.get(vnr)
        name, strength, form = (one(' '.join(p[key].split()) for p in products) for key in ('name', 'strength', 'form'))
        label = one((p['label']['en'], p['label']['fi']) for p in products)
        code = one(p['atc'] for p in products)
        substance = substance_names([(code, products)])[0][1:3] if code else ['', '']
        end = notice['EndingDate'] if notice and notice['EndingDate'] >= found[vnr] else None
        row = {'vnr': vnr, 'name': name, 'strength': strength, 'form': form, 'pack': {'en': label[0], 'fi': label[1]} if label else None, 'substance': {'fi': substance[0], 'en': substance[1]},
               'packs': 1, 'exit': found[vnr], 'end': end, 'last': vnr in last, 'page': vnr in known}
        key = (name or vnr, strength, form, *substance, found[vnr], end, row['last'], row['page'])
        if key in out:
            out[key].update(pack=None, packs=out[key]['packs'] + 1)
        else:
            out[key] = row
    return sorted(out.values(), key=lambda r: (not r['last'], r['exit'], r['name'].casefold(), r['strength'], r['vnr']))
