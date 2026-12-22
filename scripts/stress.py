"""The data of the stress test (site/stress.html): site/stress.json, who sells each pack in Finland, and the companies whose loss would leave the most
medicines without a pack.

The page answers "what if a company stopped delivering?". The visitor takes companies away, and a medicine is lost when no pack of it is left. It is
arithmetic on today's register, not a forecast: nothing here says that a company will stop, or how likely it is.

- The packs are those for people that the register has on the market (triage.market_state) or that count as an available alternative. A pack is
  left today when triage.is_available_alternative says so: on the market and not on the shortage list. That is not the same as in stock.
- A medicine is counted in two ways: `atc`, all packs with one ATC code, and `group`, the packs of one Fimea substitution group, which a pharmacy can
  change for one another. Packs without a group are only in the first.
- The company of a pack is its seller in Finland, `Markkinoija` in the Kanta release that pack_size.py verified for the day. Fimea's register names the
  licence holder instead, and one company has many of them (ratiopharm GmbH, Teva B.V. and Actavis are sold by TEVA FINLAND). Names are used as they are
  written: two companies of one corporate group that Kanta names apart are two companies here.
- A parallel import is the same product, bought in another country by another company. `maker` is the company whose product a pack is: for a parallel
  import, the one company that sells a pack with the same trade name and ATC code directly. The page counts by seller, and by maker when asked to.

What the data does not tell keeps a pack in its place, so the page can miss a loss but not invent one: a pack without a seller in Kanta is never taken
away, and a parallel import whose origin is not known, or not one company, goes only with its importer.

The worst cases (`worst`) come with a proof (worst_case.py). The file is checked against the published current.json, read back from disk, and its
counts are counted again from the file itself; any difference withholds it. The build never fails because of this module.
"""
import hashlib
import json
from collections import Counter
from pathlib import Path

import kanta
from medicine_map import META_KEYS, one, substance_names
from worst_case import worst_sets

V = 1
# The page takes away at most this many companies in the order of the worst case.
WORST = 20
COUNTS = ('atc', 'group')
# A file of few packs or companies means that something is wrong with the data.
MIN_PACKS = 1000
MIN_COMPANIES = 50
# The share of the packs that must have a seller. It was 99.7 % on 22 Dec 2026.
MIN_SOLD = 0.95


def kanta_sellers(release, folder=kanta.FOLDER):
    """kanta.sellers of the release that pack_size.verify accepted; raises when it accepted none."""
    if release is None or not release.ok:
        raise ValueError(f'Kanta cannot be used: {release.reason if release else "no release"}')
    data = (Path(folder) / kanta.manifest(Path(folder))[release.version]['file']).read_bytes()
    if hashlib.sha256(data).hexdigest() != release.sha256:
        raise ValueError('The saved release changed during the build')
    return kanta.sellers(data)


def makers(sellers, register_packs):
    """{vnr: the company whose product the pack is} for every pack with a seller: the seller, or for a parallel import the one company that sells a
    pack with the same trade name and ATC code directly. Without exactly one such company the import stays with its importer."""
    code = lambda vnr: one(p['atc'] for p in records(register_packs[vnr])) if vnr in register_packs else ''
    direct = {}
    for vnr, (seller, parallel, name) in sellers.items():
        if seller and parallel is False and name and code(vnr):
            direct.setdefault((name.casefold(), code(vnr)), set()).add(seller)
    out = {}
    for vnr, (seller, parallel, name) in sellers.items():
        if seller:
            origin = direct.get((name.casefold(), code(vnr)), ()) if parallel else ()
            out[vnr] = next(iter(origin)) if len(origin) == 1 else seller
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
    """{place of the medicine: set of the companies that have a pack left, None for a pack without a company}. `count` is `atc` or `group`. A medicine
    with an empty set has no pack left today."""
    out = {}
    for _, atc, group, seller, origin, left, _ in doc['packs']:
        key = atc if count == 'atc' else group
        if key is None:
            continue
        companies = out.setdefault(key, set())
        if left:
            companies.add(origin if maker else seller)
    return out


def lost(doc, away, count, maker):
    """The medicines that have a pack left today and none when the companies `away` (their places in `companies`) are gone."""
    return {key for key, companies in medicines(doc, count, maker).items() if companies and companies <= set(away)}


def build_stress(meta, register_packs, sellers, release):
    origin = makers(sellers, register_packs)
    found, no_code = [], 0
    for vnr, pack in register_packs.items():
        products = pack['products']
        if vnr.startswith('#') or not products or not all(p['human'] for p in products) or not (pack['market'] == 'yes' or any(p['free'] for p in products)):
            continue
        code = one(p['atc'] for p in records(pack))
        if not code:
            no_code += 1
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
              int(any(p['free'] for p in register_packs[vnr]['products'])), trade.setdefault(name, len(trade))] for code, name, vnr in found]
    atc = [[*texts, critical(of_code[texts[0]])] for texts in substance_names((code, records(register_packs[vnr])) for code, _, vnr in found)]
    doc = dict({'v': V}, **{k: meta[k] for k in META_KEYS}, kanta={'version': release.version, 'valid_from': release.valid_from, 'valid_to': release.valid_to},
               companies=names, atc=atc, groups=[[key, a, strength, form, critical(vnr for _, vnr in grouped[key])] for a, strength, form, key in rows],
               names=list(trade), packs=packs, unplaced=no_code)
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
    left, group = {p[0] for p in doc['packs'] if p[5]}, {g[0]: i for i, g in enumerate(doc['groups'])}
    in_group = {}
    for p in doc['packs']:
        if p[5] and p[2] is not None:
            in_group.setdefault(p[2], set()).add(p[0])
    for e in current['events']:
        numbers = {e['NordicArticleNumber'], e.get('current_vnr') or ''}
        if e['NordicArticleNumber'] in left:
            why.append('list')
            break
        # The shortage list says how many other packs of the group are left: the same number as here.
        if e.get('impact') in ('substitute', 'no_alternative') and e['other_packages_count'] != len(in_group.get(group.get(' '.join(e['substitution_group'].split())), set()) - numbers):
            why.append('groups')
            break
    for count in COUNTS:
        for maker in (False, True):
            worst = doc['worst'][count][maker]
            if not worst or any(len(set(companies)) != k or len(lost(doc, companies, count, maker)) != number for k, (number, companies) in enumerate(worst, 1)):
                why.append(f'worst-{count}-{"maker" if maker else "seller"}')
    return why


def publish_stress(site, meta, register_packs, release, folder=kanta.FOLDER):
    """Write site/stress.json, or nothing when Kanta cannot be used or the file differs from the published list (reason codes returned, a warning
    printed). Never raises; an old file is removed first."""
    out = Path(site) / 'stress.json'
    try:
        out.unlink(missing_ok=True)
        doc = json.loads(json.dumps(build_stress(meta, register_packs, kanta_sellers(release, folder), release)))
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
