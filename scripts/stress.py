"""The data of the stress test (site/stress.html): site/stress.json, who sells each pack in Finland, and the companies whose loss would leave the most
medicines without a pack.

The page answers "what if a company stopped delivering?". The visitor takes companies away, and a medicine is lost when no pack of it is left. It is
arithmetic on today's register, not a forecast: nothing here says that a company will stop, or how likely it is.

- The packs are those with a number, for people, that the register does not surely have off the market. A pack is LEFT when
  triage.is_available_alternative says so (on the market and not on the shortage list, which is not the same as in stock) and the register's records of
  its number agree, SHORT when it is on the shortage list of the day, and OPEN when the data does not settle which.
- A medicine is counted in two ways: `atc`, all packs with one ATC code, and `group`, the packs of one Fimea substitution group, which a pharmacy can
  change for one another. Packs without a group are only in the first.
- The company of a pack is its seller in Finland, `Markkinoija` in the Kanta release that pack_size.py verified for the day. Fimea's register names the
  licence holder instead, and one company has many of them (ratiopharm GmbH, Teva B.V. and Actavis are sold by TEVA FINLAND). Names are used as they are
  written: two companies of one corporate group that Kanta names apart are two companies here.
- A parallel import is bought in another country by another company. The data does not name the company whose product it is. `maker` is an assumption: for
  a parallel import, the one company that sells a pack with the same trade name, ATC code, form and strength directly. The page counts by seller, and by
  maker when asked to.

What the data does not settle is never a loss, so the page can miss one but not invent one. A medicine is marked `open` when a pack of it could be left
and the data does not tell that it is, or from which company: a pack without a number or known only to Kanta, records that disagree, a pack that the
register flags short and the list does not have, a pack without a seller. The rule is that of the research page and of the pack sizes
(research.could_be_free, pack_size.possible_packages). An open medicine is not in the worst cases and does not rest on one company. A parallel import
without exactly one such company goes only with its importer.

The worst cases (`worst`) come with a proof (worst_case.py). The file is checked against the published current.json, read back from disk, and its
counts are counted again from the file itself; any difference withholds it. The build never fails because of this module.
"""
import hashlib
import json
from collections import Counter
from pathlib import Path

import kanta
from medicine_map import META_KEYS, one, substance_names
from pack_size import possible_packages, unsettled_numbers
from research import could_be_free, listed_numbers
from worst_case import worst_sets

V = 2
# What the data tells about a pack today.
SHORT, LEFT, OPEN = 0, 1, 2
# The page takes away at most this many companies in the order of the worst case.
WORST = 20
COUNTS = ('atc', 'group')
# A file of few packs or companies means that something is wrong with the data.
MIN_PACKS = 1000
MIN_COMPANIES = 50
# The share of the packs that must have a seller. It was 99.7 % on 22 Dec 2026.
MIN_SOLD = 0.95


def kanta_data(release, folder=kanta.FOLDER):
    """The saved zip of the release that pack_size.verify accepted; raises when it accepted none."""
    if release is None or not release.ok:
        raise ValueError(f'Kanta cannot be used: {release.reason if release else "no release"}')
    data = (Path(folder) / kanta.manifest(Path(folder))[release.version]['file']).read_bytes()
    if hashlib.sha256(data).hexdigest() != release.sha256:
        raise ValueError('The saved release changed during the build')
    return data


def makers(sellers, register_packs):
    """{vnr: the company that a pack is counted for by maker} for every pack with a seller: the seller, or for a parallel import the one company that
    sells a pack with the same trade name, ATC code, form and strength directly. When one of the four is not known, or there is not exactly one such
    company, the import stays with its importer."""
    def product(vnr, name):
        found = records(register_packs[vnr]) if vnr in register_packs else []
        key = (name.casefold(), *(one(' '.join(p[field].split()) for p in found) for field in ('atc', 'form', 'strength')))
        return key if all(key) else None
    direct = {}
    for vnr, (seller, parallel, name) in sellers.items():
        if seller and parallel is False and (key := product(vnr, name)):
            direct.setdefault(key, set()).add(seller)
    out = {}
    for vnr, (seller, parallel, name) in sellers.items():
        if seller:
            origin = direct.get(product(vnr, name), ()) if parallel else ()
            out[vnr] = next(iter(origin)) if len(origin) == 1 else seller
    return out


def states(register_packs, listed):
    """{vnr: SHORT, LEFT or OPEN} of every pack with a number that is for people and not surely off the market. `listed` is research.listed_numbers."""
    unsettled, out = unsettled_numbers(register_packs), {}
    for vnr, pack in register_packs.items():
        products = pack['products']
        if vnr.startswith('#') or not products or not all(p['human'] for p in products):
            continue
        if vnr in listed:
            if pack['market'] != 'no':
                out[vnr] = SHORT
        elif vnr not in unsettled and any(p['free'] for p in products):
            out[vnr] = LEFT
        elif could_be_free(vnr, listed, register_packs):
            out[vnr] = OPEN
    return out


def possible_codes(state, register_packs, kanta_medicines, listed):
    """{ATC code: numbers} of the packs that could be left although the data does not settle it: what pack_size.possible_packages tells of the
    substitution groups. '' is the code of those that have none."""
    out = {}
    for vnr, pack in register_packs.items():
        if could_be_free(vnr, listed, register_packs) and not (state.get(vnr) == LEFT and one(p['atc'] for p in records(pack))):
            for p in pack['products']:
                if p['human'] is not False:
                    out.setdefault(p['atc'], set()).add(vnr)
    for vnr, m in kanta_medicines.items():
        if m['human'] is not False and could_be_free(vnr, listed, register_packs) and not (
                state.get(vnr) == LEFT and m['atc'] in ('', one(p['atc'] for p in records(register_packs[vnr])))):
            out.setdefault(m['atc'], set()).add(vnr)
    return out


def records(pack):
    """The register records of a pack that speak for it today: those that count as an available alternative, or all when none does. A pack can have an
    old record beside the one it is sold under, with another substitution group or none."""
    return [p for p in pack['products'] if p['free']] or pack['products']


def most(values):
    """The value given most often; of several, the first in sorted order."""
    counted = Counter(values)
    return min(counted, key=lambda v: (-counted[v], v))


def medicines(doc, count, maker):
    """{place of the medicine: set of the companies that have a pack left, with None when it is open}. `count` is `atc` or `group`. A medicine with an
    empty set has no pack left today: all of them are on the shortage list."""
    out = {i: {None} if row[-1] else set() for i, row in enumerate(doc['atc' if count == 'atc' else 'groups'])}
    for _, atc, group, seller, origin, state, _ in doc['packs']:
        key = atc if count == 'atc' else group
        if key is not None and state == LEFT:
            out[key].add(origin if maker else seller)
    return out


def lost(doc, away, count, maker):
    """The medicines that have a pack left today and none when the companies `away` (their places in `companies`) are gone."""
    return {key for key, companies in medicines(doc, count, maker).items() if companies and companies <= set(away)}


def build_stress(meta, register_packs, sellers, release, state, codes_open={}, groups_open=()):
    """The file. `state` is the answer of `states`; `codes_open` ({ATC code: numbers}, possible_codes) and `groups_open` (pack_size.possible_packages)
    are the medicines with a pack that could be left. `unplaced` counts the packs without a square: those without one ATC code, and those that could be
    left under a code that no pack in the file has; the substitution group of a pack without a code is open when that pack is, or could be, left."""
    origin = makers(sellers, register_packs)
    found, unplaced, groups_unplaced = [], set(), set()
    for vnr in state:
        pack = register_packs[vnr]
        code = one(p['atc'] for p in records(pack))
        if not code:
            unplaced.add(vnr)
            # It has no square, but it can be the pack that is left of its substitution group.
            if state[vnr] != SHORT:
                groups_unplaced.update(p['group'] for p in records(pack) if p['group'])
            continue
        found.append((code, ' / '.join(sorted({' '.join(p['name'].split()) for p in records(pack)})), vnr))
    found.sort(key=lambda p: (p[0], p[1].casefold(), p[2]))
    names = sorted({name for _, _, vnr in found if vnr in origin for name in (sellers[vnr][0], origin[vnr])}, key=lambda x: (x.casefold(), x))
    company = {name: i for i, name in enumerate(names)}
    codes = {code: i for i, code in enumerate(dict.fromkeys(p[0] for p in found))}
    group_of = {vnr: one(p['group'] for p in records(register_packs[vnr])) for _, _, vnr in found}
    grouped = {}
    for code, _, vnr in found:
        if group_of[vnr]:
            grouped.setdefault(group_of[vnr], []).append((code, vnr))
    # In the order of the picture: by the ATC code of most of their packs, then the strength.
    rows = []
    for key, packs in grouped.items():
        products = [p for _, vnr in packs for p in records(register_packs[vnr])]
        rows.append((codes[most(code for code, _ in packs)], most(' '.join(p['strength'].split()) for p in products), most(p['form'] for p in products), key))
    rows.sort()
    place = {row[3]: i for i, row in enumerate(rows)}
    trade = {}
    critical = lambda numbers: int(any(p.get('eu_flag') == '1' for vnr in numbers for p in records(register_packs[vnr])))
    of_code = {}
    for code, _, vnr in found:
        of_code.setdefault(code, []).append(vnr)
    packs = [[vnr, codes[code], place.get(group_of[vnr]), company.get(sellers[vnr][0]) if vnr in origin else None, company.get(origin.get(vnr)),
              state[vnr], trade.setdefault(name, len(trade))] for code, name, vnr in found]
    unplaced |= {vnr for code, numbers in codes_open.items() if code not in codes for vnr in numbers}
    # A pack of the file that is not settled, or that is left and has no seller, makes its medicines open too.
    unknown = [(code, group_of[vnr]) for code, _, vnr in found if state[vnr] == OPEN or state[vnr] == LEFT and vnr not in origin]
    codes_open, groups_open = {*codes_open, *(code for code, _ in unknown)}, {*groups_open, *groups_unplaced, *(group for _, group in unknown)}
    atc = [[*texts, critical(of_code[texts[0]]), int(texts[0] in codes_open)] for texts in substance_names((code, records(register_packs[vnr])) for code, _, vnr in found)]
    doc = dict({'v': V}, **{k: meta[k] for k in META_KEYS}, kanta={'version': release.version, 'valid_from': release.valid_from, 'valid_to': release.valid_to},
               companies=names, atc=atc, groups=[[key, a, strength, form, critical(vnr for _, vnr in grouped[key]), int(key in groups_open)] for a, strength, form, key in rows],
               names=list(trade), packs=packs, unplaced=len(unplaced))
    doc['worst'] = {count: [worst_of(doc, count, maker) for maker in (False, True)] for count in COUNTS}
    return doc


def worst_of(doc, count, maker):
    """[[medicines lost, [places of the companies]]] for 1, 2, ... companies: the most that so many companies can take away."""
    sets = Counter(frozenset(companies) for companies in medicines(doc, count, maker).values() if companies and None not in companies)
    return [[number, companies] for companies, number in worst_sets(sets, WORST)]


def differences(doc, site):
    """Reason codes (empty when the file agrees) against current.json of `site`, and of the counts against the file's own packs."""
    current = json.loads((Path(site) / 'current.json').read_text(encoding='utf-8'))
    why = []
    if any(doc[k] != current[k] for k in META_KEYS):
        why.append('meta')
    if len(doc['packs']) < MIN_PACKS or len({p[0] for p in doc['packs']}) != len(doc['packs']) or len(doc['companies']) < MIN_COMPANIES:
        why.append('packs')
    if sum(p[3] is not None for p in doc['packs']) < MIN_SOLD * len(doc['packs']):
        why.append('sellers')
    listed, group = listed_numbers(current['events']), {g[0]: i for i, g in enumerate(doc['groups'])}
    # What the page says about a pack must be what the published list says.
    if any((p[0] in listed) != (p[5] == SHORT) for p in doc['packs']):
        why.append('list')
    in_group = {}
    for p in doc['packs']:
        if p[5] == LEFT and p[2] is not None:
            in_group.setdefault(p[2], set()).add(p[0])
    for e in current['events']:
        # The shortage list says how many other packs of the group are left: the same number as here, or more when a pack of the group is open.
        if e.get('impact') in ('substitute', 'no_alternative'):
            at = group.get(' '.join(e['substitution_group'].split()))
            here = len(in_group.get(at, set()) - {e['NordicArticleNumber'], e.get('current_vnr') or ''})
            if e['other_packages_count'] < here or e['other_packages_count'] > here and not (at is not None and doc['groups'][at][-1]):
                why.append('groups')
                break
    for count in COUNTS:
        for maker in (False, True):
            worst = doc['worst'][count][maker]
            if not worst or any(len(set(companies)) != k or len(lost(doc, companies, count, maker)) != number for k, (number, companies) in enumerate(worst, 1)):
                why.append(f'worst-{count}-{"maker" if maker else "seller"}')
    return why


def publish_stress(site, meta, register_packs, release, current, products, members, folder=kanta.FOLDER):
    """Write site/stress.json from the VNRs of the shortage file (`current`) and what build.register gave, or nothing when Kanta cannot be used or the file differs from the published list (reason codes returned, a warning
    printed). Never raises; an old file is removed first."""
    out = Path(site) / 'stress.json'
    try:
        out.unlink(missing_ok=True)
        data = kanta_data(release, folder)
        listed = listed_numbers([dict(products.get(vnr, {}), NordicArticleNumber=vnr) for vnr in current])
        state = states(register_packs, listed)
        codes = possible_codes(state, register_packs, kanta.medicines(data), listed)
        doc = json.loads(json.dumps(build_stress(meta, register_packs, kanta.sellers(data), release, state, codes, possible_packages(release, current, products, members, register_packs))))
        why = differences(doc, site)
        if not why:
            temp = out.with_suffix('.tmp')
            temp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            temp.replace(out)
    except Exception as error:
        why = ['error']
        print(f'::warning::Stress test error: {type(error).__name__}: {ascii(str(error))}')
    if why:
        print(f'::warning::Stress test withheld ({ascii(",".join(why))})')
    else:
        print(f'stress test: {len(doc["packs"])} packs, {len(doc["companies"])} companies, the worst {len(doc["worst"]["atc"][0])} take away {doc["worst"]["atc"][0][-1][0]}')
    return why
