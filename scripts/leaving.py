"""Packages that leave the market, by the date in Fimea's register (`Kaupastapoistumispaiva`, "the package's date of leaving the market").

`leaving` gives the packages that the register has on the market with such a date in the next AHEAD days, and those that left in the last BACK days.
A package has left only when the register's own market flag says so as well: on the date itself a package that still has the flag is one that leaves, and
one that has it after its date is in neither list, because the register does not agree with itself. Nor is a package whose records do not agree on the date
(triage.exit_date).

`last` is True only when the data shows that no other package has the active substance: no register package that shares an ATC code or a substance
name with it can be on the market after the window (`others_stay`). A combination with the substance counts as another package, and so does a package
whose records do not tell. It says nothing about which medicine can replace another.
"""
from datetime import date, timedelta

from medicine_map import before_comma, one, owners, substance_names
from triage import counting, exit_date, leaves_on, market_state, medicine_name, on_market, one_per_vnr, records_that_count

AHEAD = 14
BACK = 7
# Below this length a name is of the same substance only as the same name (`same_names`).
SHORTEST_START = 6
NAME_WORDS = 3
# The register's other names of a substance, for a comparison only.
SYNONYMS = {'bicarbonate': 'hydrogen carbonate', 'glyceryl trinitrate': 'glycerol trinitrate', 'digluconate': 'gluconate', 'isopropyl alcohol': '2-propanol', 'ibandronate': 'ibandronic acid',
            'ferric carboxymaltose': 'iron carboxymaltose', 'clostridium botulinum': 'botulinum', 'sodium fusidate': 'fusidic acid', 'diphtheria formol toxoid': 'corynebacterium diphtheriae toxoid',
            'rota virus': 'rotavirus', 'chlorhexidin di-d-gluconate': 'chlorhexidine gluconate', 'calcium levofolinate': 'levofolinate', 'disodium levofolinate': 'levofolinate'}


def one_name(substance):
    """A substance name for a comparison: small letters, without salt words, one of the names that mean the same."""
    name = medicine_name([substance]).casefold()
    for other, usual in SYNONYMS.items():
        name = name.replace(other, usual)
    return name


def names_of(pack):
    """The substance names of a package for a comparison: without salt words, and without what follows a comma ("Hepatitis A virus, whole virus, inactivated").
    A longer text is a description ("Pneumococcal polysaccharide serotype 1 conjugated to CRM197"), written differently for each product: its first two words count."""
    names = (one_name(before_comma(s)).split() for p in pack['products'] for s in p['substances'])
    return {' '.join(words if len(words) <= NAME_WORDS else words[:2]) for words in names if words}


def codes_of(pack):
    return {p['atc'] for p in pack['products'] if p['atc']}


def exit_state(pack, day):
    """('leaves' or 'left' or None, the date of leaving the market), by the one decision on the market state (triage.market_state): on the date itself the market flag decides.
    None without one date in all records, and when the flag does not agree with the date."""
    gone = exit_date(records_that_count(pack['records'], day))
    if leaves_on(pack['records'], day):
        return 'leaves', gone
    return ('left' if gone and gone <= day and market_state(pack['records'], day) == 'no' else None), gone


def by_substance(register_packs):
    """The register packages by ATC code and by substance name, for `others_stay`: ({code: packages}, {name: packages})."""
    codes, names = {}, {}
    for pack in register_packs.values():
        for index, keys in ((codes, codes_of(pack)), (names, names_of(pack))):
            for key in keys:
                index.setdefault(key, []).append(pack)
    return codes, names


def same_names(name, names):
    """The names of the index that are of the same substance as `name`: one starts with the other, or has all its words ("Isophane insulin human", "Human insulin").
    It joins more names than it should, never fewer: a name too many only means that a package is not called the last one."""
    words = set(name.split())
    return [other for other in names if other == name or min(len(name), len(other)) >= SHORTEST_START
            and (other.startswith(name) or name.startswith(other) or words <= (theirs := set(other.split())) or theirs <= words)]


def remains(pack, until):
    """Whether a package can be on the market after `until`: one of its records is on the market that day or enters it later, or its records do not tell."""
    return pack['market'] is None or any(on_market(p, max(until, p.get('entry') or '')) for p in pack['records'])


def others_stay(index, pack, until):
    """Whether a register package that shares an ATC code or a substance name with `pack` can be on the market after `until`. Also True when the register
    names neither for `pack`, because then nothing can be said. A package that itself leaves by `until` does not count."""
    codes, names = index
    mine, named = codes_of(pack), names_of(pack)
    return not (mine or named) or any(remains(other, until) for code in mine for other in codes[code]) \
        or any(remains(other, until) for name in named for same in same_names(name, names) for other in names[same])


def leaving(register_packs, events, day, pages=None):
    """{'day', 'until', 'since', 'ahead': rows, 'past': rows}. `events` are the notices of the archive, `day` the day the register is read for,
    `pages` the ATC codes of the packages whose substance has a page (substances.py)."""
    today = date.fromisoformat(day)
    until, since = (today + timedelta(days=AHEAD)).isoformat(), (today - timedelta(days=BACK)).isoformat()
    owner = owners(register_packs)
    known = {e['NordicArticleNumber'] for e in events}
    listed = {owner.get(e['NordicArticleNumber'], e['NordicArticleNumber']): e for e in one_per_vnr([e for e in events if not e['removed_on']])}
    ahead, past = {}, {}
    for vnr, pack in register_packs.items():
        state, gone = (None, '') if vnr.startswith('#') else exit_state(pack, day)
        if state and since < gone <= until:
            (ahead if state == 'leaves' else past)[vnr] = gone
    index = by_substance(register_packs)
    last = {vnr for vnr in ahead | past if not others_stay(index, register_packs[vnr], until)}
    return {'day': day, 'until': until, 'since': since, 'ahead': rows(ahead, register_packs, listed, known, last, pages or {}, day), 'past': rows(past, register_packs, listed, known, last, pages or {}, day)}


def rows(found, register_packs, listed, known, last, pages, day):
    """One row for each product, date and estimated end. `pack` is its pack size, None when the row joins several packages. `end` is the estimated end of a
    listed package when it is not before the date of leaving the market. `page` tells whether the site has a page for the package, `atc` is the code of the
    page of its substance, '' without one."""
    out = {}
    for vnr in sorted(found):
        products, notice = counting(register_packs[vnr], day), listed.get(vnr)
        name, strength, form = (one(' '.join(p[key].split()) for p in products) for key in ('name', 'strength', 'form'))
        label = one((p['label']['en'], p['label']['fi']) for p in products)
        code = one(p['atc'] for p in products)
        substance = substance_names([(code, products)])[0][1:3] if code else ['', '']
        end = notice['EndingDate'] if notice and notice['EndingDate'] >= found[vnr] else None
        row = {'vnr': vnr, 'name': name, 'strength': strength, 'form': form, 'pack': {'en': label[0], 'fi': label[1]} if label else None, 'substance': {'fi': substance[0], 'en': substance[1]},
               'packs': 1, 'exit': found[vnr], 'end': end, 'last': vnr in last, 'page': vnr in known, 'atc': pages.get(vnr, '')}
        key = (name or vnr, strength, form, *substance, found[vnr], end, row['last'], row['page'])
        if key in out:
            out[key].update(pack=None, packs=out[key]['packs'] + 1)
        else:
            out[key] = row
    return sorted(out.values(), key=lambda r: (not r['last'], r['exit'], r['name'].casefold(), r['strength'], r['vnr']))
