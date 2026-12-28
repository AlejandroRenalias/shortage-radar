"""The data of the medicine map (site/map.html): site/map.json, one entry for each pack and the days it was on the shortage list.

A pack is a package number (VNR) of the register. The map has the packs for people that the register has on the market (triage.market_state), and
those that were on the list in a capture of the map. Its place on the picture comes only from the order of the file: ATC code, trade name,
strength, number. The days are the captures after the last long gap (research.recent_run). The status of a pack on a day is that of its
representative notice (triage.one_per_vnr); a notice under an old number belongs to the pack that has the number now, unless the old
number is a pack of its own.

Not on the map, and counted in `unplaced`: a listed number that the register does not have, and a pack without one ATC code. The packs are those
of the current register, so a pack that has left it is missing on every day.

The file is checked against the published current.json, read back from disk; any difference withholds it. The build never fails because of
this module.
"""
import json
import re
from collections import Counter
from pathlib import Path

from research import recent_run
from triage import MAX_NAMED_SUBSTANCES, SALT_WORDS, STEM_WORDS, counting, medicine_name, one_per_vnr

V = 1
META_KEYS = ('archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked')
STATUS = {'K': 1, 'E': 2}   # ongoing, not started; 0 is not on the list
# A map of few packs or days shows nothing and means that something is wrong with the data.
MIN_PACKS = 1000
MIN_DAYS = 2
LONG_NAME = 40


def owners(register_packs, unnumbered=False):
    """{number: the pack it belongs to}. An old number belongs to its pack only when no pack has it as its own and one pack names it. With `unnumbered` that can be a pack
    without a number of its own."""
    numbers = {v: v for v in register_packs if not v.startswith('#')}
    named = {}
    for vnr in register_packs if unnumbered else numbers:
        for old in register_packs[vnr]['old']:
            named.setdefault(old, set()).add(vnr)
    numbers.update({old: min(packs) for old, packs in named.items() if len(packs) == 1 and old not in numbers})
    return numbers


def one(values):
    """The value that all records give, else ''."""
    values = set(values)
    return values.pop() if len(values) == 1 else ''


def words_of(pack, day):
    """(trade name, strength, (pack size in English, in Finnish)) of a package, by the records that count (triage.counting). A strength or a size on which they differ is ''."""
    products = counting(pack, day)
    return (' / '.join(sorted({' '.join(p['name'].split()) for p in products})), one(' '.join(p['strength'].split()) for p in products), one((p['label']['en'], p['label']['fi']) for p in products) or ('', ''))


def english_name(names):
    """One English name for the packs of an ATC code, from their substances (triage.medicine_name): the name they share, or the words that all of them
    start with ("Nicotine" for "Nicotine" and "Nicotine resinate"). '' when they share none, or only a salt ("Sodium")."""
    parts = {frozenset(name.split(' + ')) for name in names}
    if len(parts) == 1:
        return min(names)
    shared = []
    for words in zip(*(name.replace(',', ' ').split() for name in names)):
        if len(set(words)) > 1:
            break
        shared.append(words[0])
    return ' '.join(shared) if shared and '+' not in ' '.join(names) and shared[-1].casefold() not in SALT_WORDS | STEM_WORDS else ''


def before_comma(substance):
    """A substance name without the description after its first comma; the comma of "2,4-Dichlorobenzylalcohol" is a part of the name."""
    return re.split(r',(?!\d)', substance)[0].strip()


def register_names(lists, most=MAX_NAMED_SUBSTANCES):
    """{the substances of a product, in words} of some products, each a list of the register's own names; '' in it for one that names none or more than `most`. What follows a comma in
    a long name is a description ("Hepatitis A virus, whole virus, inactivated") and is left out."""
    return {medicine_name([s if len(s) < LONG_NAME else before_comma(s) for s in x], most=most) for x in lists}


# {code: [Finnish name, English name]}, for codes whose packages share no English name. Written by hand after the ATC classification.
ENGLISH = json.loads((Path(__file__).resolve().parents[1] / 'data/english-names.json').read_text(encoding='utf-8'))


def code_english(code, finnish):
    """The English name of a code from ENGLISH, as long as its Finnish name is the one there; else ''."""
    own, english = ENGLISH.get(code, ('', ''))
    return english if own.casefold() == finnish.casefold() else ''


def substance_names(packs):
    """[ATC code, Finnish name, English name, words for the search] of each ATC code of `packs`, (code, the register's products of the pack), in the
    order in which the codes come."""
    substances, finnish = {}, {}
    for code, products in packs:
        for p in products:
            substances.setdefault(code, set()).add(tuple(p['substances']))
            finnish.setdefault(code, Counter())[' '.join(p['atc_name'].split())] += 1
    out = []
    for code in substances:
        names = register_names(substances[code])
        fi = finnish[code].most_common(1)[0][0] or code
        en = '' if '' in names else english_name(names)
        # Without one English name the name of the code is shown, and the substances only help the search.
        out.append([code, fi, en or code_english(code, fi) or fi, '' if en else ' '.join(sorted({w for s in substances[code] for w in ' '.join(s).replace(',', ' ').split()}))])
    return out


def runs(states):
    """[first day, day after the last, status, ...]: the stretches on the list, flat."""
    out, start = [], 0
    for i in range(1, len(states) + 1):
        if i == len(states) or states[i] != states[start]:
            if states[start]:
                out += [start, i, states[start]]
            start = i
    return out


def states_by_pack(captures, owner):
    """({pack: its status on each capture}, the listed numbers that no pack has)."""
    listed, unknown = {}, set()
    for i, (_, rows) in enumerate(captures):
        for notice in one_per_vnr(rows):
            number = notice['NordicArticleNumber']
            if number not in owner:
                unknown.add(number)
                continue
            states = listed.setdefault(owner[number], [0] * len(captures))
            # Two numbers of one pack on one day: an ongoing notice wins, as in one_per_vnr.
            states[i] = min(filter(None, (states[i], STATUS[notice['Valid']])))
    return listed, unknown


def build_map(snapshots, meta, register_packs, day=None):
    """`day`: the day of the build, by which the records of a package count (words_of); without it that of the last capture."""
    captures = recent_run(snapshots)
    owner = owners(register_packs)
    listed, unknown = states_by_pack(captures, owner)
    found, no_code = [], 0
    for vnr, pack in register_packs.items():
        products = pack['products']
        if vnr.startswith('#') or not products or not all(p['human'] for p in products) or not (pack['market'] == 'yes' or vnr in listed):
            continue
        code = one(p['atc'] for p in products)
        if not code:
            no_code += 1
            continue
        name, strength, label = words_of(pack, day or meta['snapshot_date'])
        found.append((code, name, strength, vnr, label, runs(listed.get(vnr, []))))
    found.sort(key=lambda p: (p[0], p[1].casefold(), p[2], p[3]))
    # Texts that many packs share are written once, and a pack names them by their place.
    tables = {'names': {}, 'strengths': {}, 'labels': {}}
    place = lambda table, value: tables[table].setdefault(value, len(tables[table]))
    codes = {code: i for i, code in enumerate(dict.fromkeys(p[0] for p in found))}
    atc = substance_names((p[0], register_packs[p[3]]['products']) for p in found)
    packs = [[vnr, codes[code], place('names', name), place('strengths', strength), place('labels', label), spans] for code, name, strength, vnr, label, spans in found]
    return dict({'v': V}, **{k: meta[k] for k in META_KEYS}, days=[d for d, _ in captures], atc=atc, names=list(tables['names']), strengths=list(tables['strengths']),
                labels=[list(x) for x in tables['labels']], packs=packs, unplaced=len(unknown) + no_code)


def differences(doc, site, register_packs):
    """Reason codes (empty when the map agrees) against current.json of `site`: the same packs for people on the list, with the same status."""
    current = json.loads((Path(site) / 'current.json').read_text(encoding='utf-8'))
    why = []
    if any(doc[k] != current[k] for k in META_KEYS) or not doc['days'] or doc['days'][-1] != current['snapshot_date']:
        why.append('meta')
    if len(doc['packs']) < MIN_PACKS or len(doc['days']) < MIN_DAYS or len({p[0] for p in doc['packs']}) != len(doc['packs']):
        why.append('packs')
    owner, last = owners(register_packs), len(doc['days']) - 1
    mine = {p[0]: status for p in doc['packs'] for a, b, status in zip(p[5][::3], p[5][1::3], p[5][2::3]) if a <= last < b}
    theirs = {}
    for e in one_per_vnr(current['events']):
        # A veterinary medicine is told by its ATC code here and by the register's own flag in build_map.
        if e.get('atc') and not e['atc'].startswith('Q') and e['NordicArticleNumber'] in owner:
            vnr = owner[e['NordicArticleNumber']]
            theirs[vnr] = min(theirs.get(vnr, 9), STATUS[e['Valid']])
    if mine != theirs:
        why.append('list')
    return why


def publish_map(site, snapshots, meta, register_packs, day=None):
    """Write site/map.json, or nothing when it differs from the published list (reason codes returned, a warning printed). Never raises; an old file is
    removed first."""
    out = Path(site) / 'map.json'
    try:
        out.unlink(missing_ok=True)
        doc = json.loads(json.dumps(build_map(snapshots, meta, register_packs, day)))
        why = differences(doc, site, register_packs)
        if not why:
            temp = out.with_suffix('.tmp')
            temp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            temp.replace(out)
    except Exception as error:
        why = ['error']
        print(f'::warning::Medicine map error: {type(error).__name__}: {ascii(str(error))}')
    if why:
        print(f'::warning::Medicine map withheld ({ascii(",".join(why))})')
    else:
        print(f'medicine map: {len(doc["packs"])} packs, {len(doc["days"])} days, {doc["unplaced"]} not placed')
    return why
