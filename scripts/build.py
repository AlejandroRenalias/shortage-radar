"""Build a static dataset from Fimea snapshots and its basic register."""
import csv
import check_date
from collections import Counter
import json
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
import os
import re
import unicodedata
from itertools import permutations
from zoneinfo import ZoneInfo

import assets
from audit_groups import shortage_join
import critical as eu_list
from changes import _shift, feeds, week_summary
from end_date import vs_end
from gaps import MAX_GAP_DAYS, add_capture, days_between, gaps_of, is_gap
from group_pages import discard_groups, publish_groups
from leaving import exit_state
from medicine_pages import build_pages
from pack_size import FIELDS as PACK_SIZE_FIELDS, assess as assess_pack_sizes, dispensing_fee, named_prices, size_classes, unit_prices, unsettled_numbers
from packs import pack_label
from periods import continued, notice_key
from pages import render_pages
from site_url import SITE_URL
from removed import removed_index
from slices import package_shards, summary
from snapshots import HEADER, ROOT, read_snapshot
from source_age import register_date
from splitting import of_notices, said as said_of_splitting, unread
from triage import UNKNOWN, is_available_alternative, leaves_on, level, market_dates_apply, market_state, medicine_name, newly_critical, none_left_since, register_flag

# MAX_GAP_DAYS (scripts/gaps.py): captures further apart than this are not joined into one continuous series,
# and a change of an end date across a wider gap is not counted (end_date_changes).
# Product fields kept out of the shortage events: the holder, and the route and flag details the critical medicines join reads.
# The register's authorisation states that are over: marketing authorisation lapsed (6 and 7), registration withdrawn (19).
WITHDRAWN = {'6', '7', '19'}
PRIVATE = {'holder', 'routes', 'eu_flag', 'form_id', 'atc_name'}
CC_BY = 'https://creativecommons.org/licenses/by/4.0/'


def fimea_credit(sources):
    """The credit that goes with every copy of the shortage data (CSV, JSON): Fimea, the file times, the licence and the note that the data was changed.
    The EU critical medicines files carry their own credit (critical.credit), which names EMA as well."""
    modified = lambda key: f"file modification time {sources[key]} (HTTP Last-Modified)" if sources.get(key) else 'file modification time not recorded'
    return (f"Shortages: Finnish Medicines Agency Fimea, file Shortages.txt (also published as Saatavuushairiot.txt), {modified('shortages_last_modified')}. "
            f"Register: Fimea, file {sources.get('register_file') or 'Perusrekisteri (year not recorded)'}, {modified('register_last_modified')}. "
            f"Fimea data is licensed under CC BY 4.0 ({CC_BY}). Shortage Radar selected, joined and changed the data; Fimea does not endorse the result. "
            "The impact column or field is Shortage Radar's own reading of Fimea's files, not a Fimea field.")


def kela_credit(release):
    """The credit that follows fimea_credit when Kanta data was used for the pack-size fields (data/kanta/README.md)."""
    return (f"Pack-size fields ({', '.join(PACK_SIZE_FIELDS)}): substitution codes from the Pharmaceutical Database (L\u00e4\u00e4ketietokanta), "
            f"Kela (Kanta Services), release {release.version}, valid {release.valid_from} to {release.valid_to}, CC BY 4.0 ({CC_BY}). "
            "Shortage Radar selected, converted, joined and changed the data; Kela does not endorse the result.")


def week_file(week, metadata):
    """week.json carries the source credit too. The summary is null when there are too few captures, and stays null."""
    return None if week is None else dict(week, source_metadata=metadata)


def helsinki_today():
    return datetime.now(ZoneInfo('Europe/Helsinki')).date().isoformat()


def group_key(product):
    """Fimea's substitution group code decides interchangeability; strength and form text are not compared because the
    register writes them differently inside one group ("20 mg/ml" and "20 mg/g", film-coated tablets and capsules)."""
    return ' '.join(unicodedata.normalize('NFKC', product.get('substitution_group') or '').split()) or None


def one_word_substance_name(atc, name):
    """The Finnish ATC name of a full ATC code when it is one word ("tadalafiili"), else ''.
    The name of a group, a class or a combination ("progesteronia sisältävä muovikierukka") is not a substance name."""
    name = (name or '').strip().lower()
    ok = len(atc or '') == (8 if (atc or '').startswith('Q') else 7) and re.fullmatch(r'[^\W\d_]{5,}', name) and not name.endswith('t') and not any(w in name for w in CLASS_WORDS)
    return name if ok else ''


def _sound(word):
    """A check spelling for one English substance word or its Finnish name: "metyyliprednisoloni" and "methylprednisolone" both give
    "metilprednisolon", "ketiapiini" and "quetiapine" both give "cetiapin". Used only to confirm a pair, never to find one."""
    w = re.sub(r'^cef', 'kef', word.lower())  # cefalexin, kefaleksiini
    w = re.sub(r'^io', 'jo', w)  # iohexol, joheksoli
    w = w.replace('qu', 'k').replace('w', 'v').replace('kystei', 'cystei')  # quetiapine, warfarin, acetylcysteine
    w = re.sub(r'chloro?|kloori|kloro', 'klor', w)  # chlorhexidine, klooriheksidiini
    w = re.sub(r'bromi(?=[hf])', 'brom', w)  # bromhexine, bromiheksiini
    w = re.sub(r'yyli', 'yl', w)
    w = re.sub(r'ph', 'f', w)
    w = re.sub(r'c(?=[eiy])', 's', w)
    w = re.sub(r'ts', 's', w.replace('h', '').replace('z', 's'))
    w = w.replace('x', 'cs').replace('k', 'c').replace('y', 'i')
    return re.sub(r'(.)\1+', r'\1', w).rstrip('aeiou')


# Metals whose Finnish name does not spell like the English one.
METALS = {'sodium': 'natrium', 'potassium': 'kalium'}


def _spells_like(finnish, english):
    """Whether a Finnish ATC name spells like the English substance name `english` (lower case words). One of these must hold:
    - it is one of the words: "gemsitabiini" for "gemcitabine hydrochloride"; also without -ium: "vekuroni" for "vecuronium bromide";
    - it is two of the words written as one: "natriumkloridi", "dabigatraanieteksilaatti", "lisproinsuliini";
    - it is the acid of a word: "foolihappo" for "folic acid", "valproiinihappo" for "sodium valproate".
    So "aprepitantti" does not pass for "fosaprepitant dimeglumine", nor "siklosporiini" for "cycloserine" (an ATC code that the register has wrong)."""
    name, words = _sound(finnish), english.split()
    if len(name) < 5:
        return False
    if any(name == _sound(w) or (w.endswith('ium') and name == _sound(w[:-3])) for w in words):
        return True
    for w in words:
        if w.endswith('ic') and 'acid' in words:
            stem = _sound(w)[:-1]
            if name in (stem + 'ap', stem + 'niap', stem.rstrip('i') + 'ap'):  # "happo" sounds "ap"
                return True
        if w.endswith('ate'):
            stem = _sound(w)[:-2]
            if name in (stem + 'iap', stem + 'iniap'):
                return True
    parts = [x for x in (_sound(METALS.get(w, w)) for w in words) if x]
    return any(name in (first + link + last for link in ('', *'aeiou')) for first, last in permutations(parts, 2))


# At least this share of the products with a Finnish ATC name must give the same one.
AGREE = 0.8
# One-word ATC names that are classes, not substances ("elektrolyytit", "rokotteet", "liuokset"): plural words and generic nouns.
CLASS_WORDS = ('rokote', 'valmiste', 'liuos', 'seos', 'yhdistelm', 'entsyymi')


def finnish_pairs(single):
    """Finnish names for the register's English substance names, from the register itself.

    `single` is an iterable of (substance, atc, atc_name) for products that have exactly one active substance. The whole substance
    name pairs with the one-word ATC name of the product ("Tadalafil" with G04BE08 "tadalafiili"). Nothing is inferred: no shared first
    word, no made-up spelling. A pair is kept only when the Finnish name spells like the English one (_spells_like) and at least AGREE of the
    substance's products give it. A product whose ATC name is a class ("elektrolyytit"), a label of a code ("progesteronia sisältävä
    muovikierukka") or left in English ("telmisartan") says nothing about the Finnish name. One product is enough: the spelling is the proof.
    A name that is not kept is left out: no result is better than a wrong one."""
    found = {}
    for substance, atc, atc_name in single:
        finnish = one_word_substance_name(atc, atc_name)
        key = ' '.join(re.findall(r'[^\W\d_]+', (substance or '').lower()))
        if finnish and key:
            found.setdefault(key, Counter())[finnish] += 1
    pairs = {}
    for key, names in found.items():
        names = Counter({name: n for name, n in names.items() if name not in key.split()}) or names
        name, n = min(names.items(), key=lambda item: (-item[1], item[0]))
        if n >= AGREE * names.total() and _spells_like(name, key):
            pairs[key] = name
    return pairs


def search_names(substances, pairs):
    """The Finnish names of a package's active substances, for the search: "levonorgestreeli" for "Levonorgestrel".

    The register writes its active substances (`Aine`) in English only; `finnish_pairs` gives the Finnish names, matched on the whole
    substance name and on nothing else (a salt such as "Meglumine amidotrizoate" is not matched through "Meglumine gadopentate").
    The ATC name of the package itself is not used, because a code can carry a class label. A substance without a name adds nothing.
    The result is a search aid for finding packages. It says nothing about availability."""
    found = [pairs.get(' '.join(re.findall(r'[^\W\d_]+', (substance or '').lower()))) for substance in substances]
    return ' '.join(dict.fromkeys(sorted(x for x in found if x)))


def agreed_fields(rows):
    """Keep only the fields shared by all applicable records."""
    return {k: value for k, value in rows[0].items() if all(row[k] == value for row in rows[1:])}


def applicable_records(rows, day):
    """The (package, dates) records of one number whose market dates allow them on `day`, or all of them if none do."""
    return [(package, dates) for package, dates in rows if market_dates_apply(dates, day)] or rows


def old_number_records(rows, day, number):
    """(the records that an old number can mean on `day`, whether it is shared). `rows`: the (package, dates) records that have it as an old number, `number` gives
    a package's own number, '' without one. Records with a number of their own come first. Two different numbers share it: nothing tells which one a notice means."""
    claims = {}
    for package, dates in rows:
        claims.setdefault(number(package), []).append((package, dates))
    numbered = [found for own, found in claims.items() if own]
    return [x for found in numbered or claims.values() for x in applicable_records(found, day)], len(numbered) > 1


# Whether a package needs a prescription, by the id of `Reseptistatus` ("Legal Status of Supply Package"). The register writes the meaning beside each: R "Resepti", K "Itsehoito".
SUPPLY = {'R': 'prescription', 'K': 'self-care'}


def register(path, wanted, current_shortages=(), members=None, details=None, day=None, names=None, packs=None):
    """Register details for the wanted VNRs, with the count of other packages in the same substitution group that are
    on the market, not flagged short in the register and not in the current shortage file.

    When `members` is a dict, it is filled with {group: [package]} for every package with a substitution group, for the
    history of the groups and for the list of alternatives on the medicine page. `shared_old`: its old numbers that a package with another number claims too, in any group. `disputed`: the register records of the number disagree
    (pack_size.unsettled_numbers), so nothing counts it as an alternative today.
    `other_packages_count` of a product is the number of available alternatives without the disputed ones. None: it is not known if there is one,
    because the records disagree on the group of the product itself, or because every alternative that was found is disputed.
    When `details` is a dict, it is filled with {vnr: {'routes', 'eu_flag', 'form_id', 'substances', 'market', 'leaves', 'exit'}} for the wanted VNRs:
    what the critical medicines join and the medicine page need and the other files do not. Exact VNRs use the records whose market dates
    allow them on `day`, or all exact records if none apply. When records disagree, only their shared fields are published.
    When `names` is a dict, it is filled with {'trade': Counter of every trade name, 'substances': Counter of every active substance name,
    'strengths': {trade name: set of the strengths the register writes for it}} for the name index (`name_index`).
    When `packs` is a dict, it is filled for every package record with {vnr: {'market': triage.market_state, 'records': [{'market', 'entry', 'exit'}], 'old': set of old VNRs,
    'agreed': False, only when the records that apply on `day` disagree on group,
    market flag, shortage flag or holder, 'one_label': False, only when they disagree on name, strength or pack label (pack_size.unsettled_numbers reads both), 'products': [{'substances', 'atc', 'form', 'form_id', 'strength', 'human', 'group', 'name', 'atc_name', 'eu_flag', 'splitting': what the register says of splitting (splitting.said), 'label',
    'free': is this record an available alternative on `day` (triage.is_available_alternative; the substitution group is not asked)}],
    'supply': 'prescription' or 'self-care' (SUPPLY), only when all records of the number say the same}} for the everyday words (word_groups.py), the research page
    (research.py), the medicine map (medicine_map.py) and the stress test (stress.py). A record without a VNR gets a key of its own that starts with `#`.
    `day` (default: today in Helsinki) is the day the register is read for; see triage.is_available_alternative.
    """
    day = day or helsinki_today()
    packages, exact, products, substances = {}, {}, {}, {}
    candidates = []
    candidate_substances, human, splits, supply = [], {}, {}, {}     # for `packs`: the substance records of each candidate, the HUM flag and the splitting of each product, and what the records of each number say of its prescription status
    pack_refs = set()
    current_shortages = set(current_shortages)
    for _, el in ET.iterparse(path, events=('end',)):
        if el.tag == 'Pakkaus':
            vnr = el.findtext('VNR-numero')
            unit = el.find('Pakkauskokoyksikko')
            package = (el.get('Laakevalmiste-ref'), [x.get('Laakeaine-ref') for x in el.findall('Pakkaus_Laakeaine')], el.findtext('Pakkauskokoteksti', ''), vnr or '', unit.get('value', '') if unit is not None else '')
            old_vnrs = {x.text for x in el.findall('VanhaVNR') if x.text}
            pack_refs.add((el.get('Laakevalmiste-ref'), tuple(package[1])))
            candidate_substances.append(package[1])
            status = el.find('Reseptistatus')
            supply.setdefault(vnr, set()).add(SUPPLY.get(status.get('id')) if status is not None else None)
            market = register_flag(el, 'Kaupanolo/Kaupan')
            entry = el.findtext('Kaupanolo/Kauppaantulopaiva')
            exit_ = el.findtext('Kaupanolo/Kaupastapoistumispaiva')
            candidates.append((package[0], vnr, old_vnrs, market, register_flag(el, 'SaatavuushairioTiedot/Saatavuushairio'),
                               entry, exit_, package[2], package[4]))
            if vnr in wanted:
                exact.setdefault(vnr, []).append((package, {'market': market, 'entry': entry, 'exit': exit_}))
            for old in old_vnrs & wanted:
                packages.setdefault(old, []).append((package, {'market': market, 'entry': entry, 'exit': exit_}))
            el.clear()
        elif el.tag == 'Laakevalmiste':
            atc, form, group = el.find('ATC-koodi'), el.find('Laakemuoto'), el.find('Substituutioryhma')
            routes = [(x.get('id', ''), x.get('value', '')) for x in el.findall('Antoreitti')]
            if names is not None and el.findtext('Kauppanimi', '').strip():
                trade = ' '.join(el.findtext('Kauppanimi', '').split())
                names['trade'][trade] += 1
                # Every strength the register writes for the name, so a label such as "Panadol 500 mg" is found as a label, not only its name.
                names['strengths'].setdefault(trade, set()).add(' '.join(el.findtext('Vahvuus', '').split()))
            human[el.get('id')] = {'1': True, '0': False}.get((el.findtext('HUM') or '').strip())
            splits[el.get('id')] = said_of_splitting(el.find('Jakouurre'))
            if names is not None and el.findtext('Kauppanimi', '').strip():
                # A name is of animal medicines only when every product of that name is.
                key = ' '.join(el.findtext('Kauppanimi', '').split()).casefold()
                animals = names.setdefault('animals', {})
                animals[key] = animals.get(key, True) and human[el.get('id')] is False
                # Whether every authorisation of every product of the name is withdrawn.
                states, withdrawn = [x.get('id') for x in (*el.findall('Myyntilupa/Tila'), *el.findall('Rekisterointi/Tila'), *el.findall('Erityislupa/Tila'))], names.setdefault('withdrawn', {})
                withdrawn[key] = withdrawn.get(key, True) and bool(states) and set(states) <= WITHDRAWN
            products[el.get('id')] = {'routes': routes, 'eu_flag': (el.findtext('EUKriittinenValmiste') or '').strip(), 'form_id': form.get('id', '') if form is not None else '', 'name': el.findtext('Kauppanimi', ''), 'strength': el.findtext('Vahvuus', ''), 'form': form.get('value', '') if form is not None else '', 'atc': atc.get('id', '') if atc is not None else '', 'atc_name': atc.get('value', '') if atc is not None else '', 'substitution_group': group.get('value', '') if group is not None else '', 'holder': el.findtext('Myyntilupa/Haltija', '')}
            el.clear()
        elif el.tag == 'Laakeaine':
            substances[el.get('id')] = [x.get('value', '') for x in el.findall('./VaikuttavaAine/Aine')]
            if names is not None:
                names['substances'].update(' '.join(x.split()) for x in substances[el.get('id')] if x.strip())
            el.clear()
    # A listed number is no sign of a shortage of a package that had it before when a package of another group has it now and is on the market: the notice means that one.
    # In the same group, or when the record with the number is retired, the notice can mean either, so the package does not count as an alternative.
    holders = {}
    for c in candidates:
        if c[1]:
            holders.setdefault(c[1], []).append((c[3], group_key(products.get(c[0], {}))))
    for c in candidates:
        group = group_key(products.get(c[0], {}))
        c[2].difference_update([old for old in c[2] if any(market == '1' for market, _ in holders.get(old, ())) and all(other != group for _, other in holders[old])])
    # Products with one active substance pair that substance with the one-word ATC name of the product (finnish_pairs).
    single = {(ref, names[0]) for ref, refs in pack_refs for names in [list(dict.fromkeys(s for r in refs for s in substances.get(r, []) if s))] if len(names) == 1 and ref in products}
    dictionary = finnish_pairs((substance, products[ref]['atc'], products[ref]['atc_name']) for ref, substance in single)
    if names is not None:
        names['substances'].update(set(dictionary.values()))
    claimants = {}
    for c in candidates:
        for old in c[2] if c[1] else ():
            claimants.setdefault(old, set()).add(c[1])
    shared_numbers = {old for old, numbers in claimants.items() if len(numbers) > 1}
    available = {}
    for ref, vnr, old_vnrs, market, shortage, entry, exit_, pack, unit in candidates:
        product = products.get(ref, {})
        key = group_key(product)
        if not (key and vnr):
            continue
        member = {'vnr': vnr, 'old': old_vnrs, 'shared_old': old_vnrs & shared_numbers, 'market': market, 'short': shortage == '1', 'shortage_flag': shortage, 'entry': entry, 'exit': exit_,
                  'name': product['name'], 'strength': product['strength'], 'pack': pack, 'unit': unit, 'form': product['form'], 'routes': tuple(r[0] for r in product['routes']), 'pack_label': pack_label(pack, unit, product['form']), 'company': product['holder']}
        # The same rule as the history of newly critical groups (triage.is_available_alternative); today's register reads the flags.
        if is_available_alternative(member, current_shortages, day, True):
            available.setdefault(key, set()).add(vnr)
        if members is not None:
            members.setdefault(key, []).append(member)
    own_records = {}  # the records that have a VNR as their own, for the market flag of that package
    for c in candidates:
        own_records.setdefault(c[1], []).append({'market': c[3], 'entry': c[5], 'exit': c[6]})
    packs = {} if packs is None else packs
    # What the records of each number say about it, to tell whether those that apply on `day` agree (pack_size.py counts only such a number).
    said = {}
    for ref, vnr, _, market, shortage, entry, exit_, pack, unit in candidates:
        product = products.get(ref, {})
        label = pack_label(pack, unit, product.get('form', ''))
        said.setdefault(vnr, []).append(({'entry': entry, 'exit': exit_}, (group_key(product), market, shortage, ' '.join(product.get('holder', '').split())),
                                         (' '.join(product.get('name', '').split()), ' '.join(product.get('strength', '').split()), label['en'], label['fi'])))
    for i, (c, refs) in enumerate(zip(candidates, candidate_substances)):
        ref, vnr = c[0], c[1]
        if (key := vnr or f'#{i}') not in packs:
            records = own_records[vnr] if vnr else [{'market': c[3], 'entry': c[5], 'exit': c[6]}]
            packs[key] = {'old': set(), 'products': [], 'market': market_state(records, day), 'records': records}
            if vnr and len(supply[vnr]) == 1 and None not in supply[vnr]:
                packs[key]['supply'] = min(supply[vnr])
        record = packs[key]
        record['old'].update(x for x in c[2] if x)
        # The same date rule as for a listed number: records whose market dates apply, or all if none do.
        if vnr:
            applicable = [x for x in said[vnr] if market_dates_apply(x[0], day)] or said[vnr]
            if len({x[1] for x in applicable}) > 1:
                record['agreed'] = False
            if len({x[2] for x in applicable}) > 1:
                record['one_label'] = False
        product = products.get(ref, {})
        record['products'].append({'substances': [s for r in refs for s in substances.get(r, []) if s], 'atc': product.get('atc', ''),
                                   'form': product.get('form', ''), 'form_id': product.get('form_id', ''), 'strength': product.get('strength', ''), 'human': human.get(ref),
                                   'group': group_key(product) or '', 'name': product.get('name', ''), 'atc_name': product.get('atc_name', ''), 'eu_flag': product.get('eu_flag', ''), 'splitting': splits.get(ref),
                                   'label': pack_label(c[7], c[8], product.get('form', '')),
                                   # The one rule of an available alternative, also for a package without a group.
                                   'free': bool(vnr) and is_available_alternative({'vnr': vnr, 'old': c[2], 'market': c[3], 'shortage_flag': c[4], 'entry': c[5], 'exit': c[6]},
                                                                                  current_shortages, day, True)})
    unsettled = unsettled_numbers(packs)
    for member in (p for packages_of_group in (members or {}).values() for p in packages_of_group):
        member['disputed'] = member['vnr'] in unsettled
    # Give lookup and actions an alias only when both the old number and its assigned current number identify one register record.
    identities = [{'product': c[0], 'vnr': c[1], 'old': c[2]} for c in candidates]
    relevant = {old for p in identities if p['vnr'] in wanted or p['old'] & wanted for old in p['old']}
    matches = shortage_join(identities, relevant)['matched']
    aliases = {}
    for old, p in matches.items():
        current = p['vnr']
        if (old not in own_records and re.fullmatch(r'[0-9]{6}', old) and
                re.fullmatch(r'[0-9]{6}', current or '') and len(own_records[current]) == 1):
            aliases.setdefault(current, []).append(old)
    by_old = {old: current for current, numbers in aliases.items() for old in numbers}
    def enrich(package):
        ref, refs, pack, current_vnr, unit = package
        product = products[ref]
        ingredients = list(dict.fromkeys(s for r in refs for s in substances.get(r, []) if s))
        public = {k: v for k, v in product.items() if k not in PRIVATE}
        public.update(current_vnr=current_vnr, pack=pack, pack_label=pack_label(pack, unit, product['form']),
                      substances=', '.join(ingredients), substance_fi=search_names(ingredients, dictionary))
        detail = dict({k: product[k] for k in ('routes', 'eu_flag', 'form_id')}, substances=ingredients, pack_unit=unit)
        return public, detail

    result = {}
    for vnr in sorted(packages.keys() | exact.keys()):
        if vnr in exact or len(packages[vnr]) > 1:
            if vnr in exact:
                applicable, shared = applicable_records(exact[vnr], day), False
            else:
                applicable, shared = old_number_records(packages[vnr], day, lambda package: package[3])
            if any(package[0] not in products for package, _ in applicable):
                continue
            public_rows, detail_rows = zip(*(enrich(package) for package, _ in applicable))
            product, detail = agreed_fields(public_rows), agreed_fields(detail_rows)
            label_fields = ('name', 'strength', 'substances', 'substance_fi')
            if vnr in current_shortages and any(field not in product for field in label_fields):
                # The home search uses these labels only to withhold an absence claim.
                labels = sorted({tuple(row[field] for field in label_fields) for row in public_rows})
                detail['unresolved_search'] = [dict(zip(label_fields, label)) for label in labels]
            # Null means the records disagree. An empty string means the register gives no group.
            product.setdefault('substitution_group', None)
            records = [dates for _, dates in applicable]
            if shared:
                # Only what all claimants say is published. Also a group that they share is withheld: each of them can be the listed one, so neither counts as its alternative.
                product.update(substitution_group=None, current_vnr='')
                records = []
        else:
            package = packages[vnr][0][0]
            if package[0] not in products:
                continue
            product, detail = enrich(package)
            market_vnr = by_old[vnr] if by_old.get(vnr) == product['current_vnr'] else vnr
            records = own_records.get(market_vnr, [])
        current_vnr = product['current_vnr']
        key = group_key(product)
        if product['substitution_group'] is None:
            product['other_packages_count'] = None
        else:
            others = available.get(key, set()) - {vnr, current_vnr} if key else set()
            confirmed = others - unsettled
            product['other_packages_count'] = len(confirmed) if confirmed or not others else None
        if current_vnr in aliases and (vnr == current_vnr or by_old.get(vnr) == current_vnr):
            product.update(package_vnr=current_vnr, package_aliases=aliases[current_vnr])
        result[vnr] = product
        if details is not None:
            state = market_state(records, day)
            details[vnr] = dict(detail, market=state, leaves=leaves_on(records, day), exit=exit_state({'records': records, 'market': state}, day))
    return result


def name_index(names, day='', pages=None):
    """The name index for the home page search (site/names.json): every trade name and active substance name of the register, once each.

    A trade name is written "Name|strength|strength": the name, then every strength the register writes for it ("Panadol|125 mg|250 mg|500 mg"),
    so the page can tell a label that is in the register ("Panadol 500 mg") from a strength that is not. A substance is written as its name.
    A name is kept once whatever its case ("PANADOL" and "Panadol"); the spelling used most often wins, then the first in sorted order, and the
    strengths of the spellings are joined. The lists are sorted, so the file is the same for the same register. The index says only that the
    register has the name and strength: it says nothing about shortages or about whether a package is on the market.

    `pages` (substances.search_codes) adds the page that a name opens: `codes` has the ATC codes, and `name_pages` and `substance_pages` a place in it for each row of the
    two lists, -1 for a name without a page. The titles of the pages are names too, so that each page is found by its own title. `leaving` has, for the row of a
    trade name of which every package on the market leaves it, the last of the dates; `animals` the rows of the names that only animal medicines have. `names_left` and
    `substances_left` have the rows of the names of which no package is on the market, by the date of leaving ('' without one): {date: [rows]} (substances.gone_names).
    `names_old` has, for the row of a trade name with packages now, the places of the strengths that none of them has in these words: {row: [places]} (substances.strengths_now).
    It does not say that such a strength is gone: "100 U" of an old product can be what a package of today writes as "100 Allergan-yksikköä", and the register does not tell."""
    def unique(counter):
        best = {}
        for name, n in sorted(counter.items(), key=lambda item: (-item[1], item[0])):
            best.setdefault(name.casefold(), name)
        return best
    strengths = names.get('strengths', {})
    trade = unique(names['trade'])
    joined = {}
    for name, strength_set in strengths.items():
        joined.setdefault(name.casefold(), set()).update(x for x in strength_set if x)
    rows = [name + ''.join('|' + x for x in sorted(joined.get(key, ()))) for key, name in trade.items()]
    substances = unique(names['substances'])
    for title in (pages or {}).get('titles', ()):
        substances.setdefault(title.casefold(), title)
    out = {'register_date': day, 'names': sorted(rows, key=lambda x: (x.casefold(), x)),
           'substances': sorted(substances.values(), key=lambda x: (x.casefold(), x))}
    keys = [row.split('|')[0].casefold() for row in out['names']]
    animals = [i for i, key in enumerate(keys) if names.get('animals', {}).get(key)]
    if animals:
        out['animals'] = animals
    if pages:
        out['codes'] = pages['codes']
        place = {code: i for i, code in enumerate(out['codes'])}
        for key, label in (('names', 'name_pages'), ('substances', 'substance_pages')):
            out[label] = [place.get(pages[key].get(row.split('|')[0].casefold()), -1) for row in out[key]]
        out['leaving'] = {str(i): pages['leaving'][key] for i, key in enumerate(keys) if key in pages.get('leaving', {})}
        for key, label, gone in zip(('names', 'substances'), ('names_left', 'substances_left'), pages.get('gone', ({}, {}))):
            left = {}
            for i, row in enumerate(out[key]):
                name = row.split('|')[0].casefold()
                if name in gone:
                    left.setdefault(gone[name], []).append(i)
            out[label] = {date: left[date] for date in sorted(left)}
        # "50/500 mikrog/g" and "50 / 500 mikrog/g" are one text.
        plain = lambda text: ''.join(text.split()).casefold()
        now = {name: {plain(x) for x in found} for name, found in pages.get('strengths', {}).items()}
        old = {str(i): [place for place, x in enumerate(row.split('|')[1:]) if plain(x) not in now[keys[i]]] for i, row in enumerate(out['names']) if keys[i] in now}
        out['names_old'] = {i: places for i, places in old.items() if places}
    return out


def events(snapshots):
    """Track events across captures. One event is one shortage period (scripts/periods.py says which notices of two captures are the
    same period). Its row is that of its latest capture; `end_changes` and `start_changes` list each estimated end date and reported
    start date it has had, with the capture that first showed it.

    Captures are days or weeks apart, so every start and end is a window:
    an event began after `first_seen_after` (None for the first capture) and
    no later than `first_seen`; it ended after `last_seen` and no later than
    `removed_on` (None while still listed).

    `first_seen` and `last_seen` are the first and last capture that listed the event. Captures more than MAX_GAP_DAYS
    apart (scripts/gaps.py) are not continuous: `spans` lists the runs of captures ({'first_seen', 'last_seen'}) and
    `gaps` the stretches between them that were not observed ({'from', 'to', 'days'}). `removed_after_gap` is true when the
    capture that no longer lists the event is more than MAX_GAP_DAYS after the last one that did, so the removal date is unknown.
    A removed event with an estimated end date has `removed_vs_end` (scripts/end_date.py): whether it was on the list on that date.
    """
    active, all_events, history = {}, [], []
    previous_day = None
    for day, rows in snapshots:
        # Fimea can publish multiple notifications for a VNR. Exact duplicates are rejected.
        seen = {}
        for row in rows:
            key = notice_key(row)
            if key in seen:
                raise ValueError(f'{day}: duplicate event identity {key}')
            seen[key] = row
        links = continued(active.keys(), seen.keys(), previous_day, day)
        # Taken out of `active` before any is put back: what is left there is not listed any more.
        carried = {key: active.pop(old) for key, old in links.items()}
        for key, row in seen.items():
            e = carried.get(key)
            if e is None:
                e = carried[key] = dict(row, first_seen=day, first_seen_after=previous_day, listed_at_first_capture=previous_day is None, last_seen=day, first_estimated_end=row['EndingDate'], end_changes=[{'seen': day, 'date': row['EndingDate']}], start_changes=[{'seen': day, 'date': row['UnavailableFrom']}], removed_on=None, spans=[], listed_days=set())
                all_events.append(e)
                add_capture(e['spans'], None, day)
            else:
                for changes, field in ((e['end_changes'], 'EndingDate'), (e['start_changes'], 'UnavailableFrom')):
                    if e[field] != row[field]:
                        changes.append({'seen': day, 'date': row[field]})
                e.update(row, last_seen=day)
                add_capture(e['spans'], previous_day, day)
        for key in seen:
            carried[key]['listed_days'].add(day)
        listed = {key[0] for key in seen}
        for key, e in active.items():
            # A changed notification date or company shows up as a removal plus a new event.
            e.update(removed_on=day, vnr_listed_at_removal=key[0] in listed, removed_after_gap=is_gap(e['last_seen'], day))
        active = carried
        history.append({'date': day, 'count': len(listed), 'gap_days': days_between(previous_day, day) if previous_day else None})
        previous_day = day
    for e in all_events:
        e['gaps'] = gaps_of(e['spans'])
        e.setdefault('removed_after_gap', False)
        listed_days = e.pop('listed_days')
        if e['removed_on'] and (value := vs_end(e, listed_days)):
            e['removed_vs_end'] = value
    return all_events, history


def end_date_changes(all_events, history):
    """How many current notices changed their estimated end date between two captures that are not separated by a gap.

    Only notices still on the list in the latest capture are counted (`removed_on` is None). A change is the first
    capture that shows a new end date; it counts only when the capture before it is at most MAX_GAP_DAYS earlier,
    because across a longer gap the date may have changed at any time and that is not observed (scripts/gaps.py).
    A notice counts once, however many times its date changed. The text of the site says "in our captures": a change
    before the first capture, or one that was undone between two captures, is not seen.
    """
    days = [h['date'] for h in history]
    before = {day: days[i - 1] for i, day in enumerate(days) if i}
    current = [e for e in all_events if not e['removed_on']]
    changed = sum(any(not is_gap(before[c['seen']], c['seen']) for c in e['end_changes'][1:]) for e in current)
    return {'current': len(current), 'changed': changed, 'from': days[0], 'to': days[-1], 'max_gap_days': MAX_GAP_DAYS}


def load_snapshots():
    """Own daily snapshots, plus imported captures for dates they do not cover."""
    folder = ROOT / 'data/snapshots'
    own = {p.stem: p for p in folder.glob('????-??-??.txt')}
    earlier = {p.stem: p for p in (folder / 'imported').glob('????-??-??.txt') if p.stem not in own}
    paths = {**earlier, **own}
    return [(day, read_snapshot(paths[day])) for day in sorted(paths)], set(earlier)


def read_triage_counts():
    path = ROOT / 'data/triage-counts.json'
    # `list_sha256` is for record_triage.py only.
    return [{k: v for k, v in c.items() if k != 'list_sha256'} for c in json.loads(path.read_text(encoding='utf-8'))['counts']] if path.exists() else []


def group_lists(current, members, current_vnrs, day=None):
    """{group: {'available': [...], 'short': [...]}} for the groups of current shortages: the other packages on the market,
    split into those that meet the check (triage.is_available_alternative, the rule that sets the impact level) and `short`: those on the list or flagged in the register.
    One whose register records disagree (`disputed`) is in neither, unless it is on the list: `other_packages_count` does not count it, and a shortage flag in one of its records is not certain.
    Small, so it goes with the medicine pages."""
    day = day or helsinki_today()
    def item(p):
        return {k: p[k] for k in ('vnr', 'name', 'strength', 'pack_label', 'company')}
    def listed(p):
        return bool(({p['vnr']} | p['old']) & current_vnrs)
    def reason(p):
        # `upcoming_start`: every notice of the package is one that had not started (Valid E); the page names its reported start.
        mine = [e for e in current if e.get('NordicArticleNumber') in {p['vnr']} | p['old']]
        upcoming = mine and all(e.get('Valid') == 'E' and e.get('UnavailableFrom') for e in mine)
        return dict(item(p), listed=listed(p), **({'upcoming_start': min(e['UnavailableFrom'] for e in mine)} if upcoming else {}))
    out = {}
    for g in sorted({e['substitution_group'] for e in current if e.get('substitution_group')}):
        packs = sorted((p for p in members.get(g, []) if p['market'] == '1'), key=lambda p: (p['name'].casefold(), p['strength'], p['pack']))
        out[g] = {'available': [item(p) for p in packs if is_available_alternative(p, current_vnrs, day, True) and not p.get('disputed')],
                  'short': [reason(p) for p in packs if listed(p) or p['short'] and not p.get('disputed')]}
    return out


def critical_events(snapshots, members, products, register_date=None):
    """Newly critical groups, newest first, with names for people: the medicine, its strength and the packages listed."""
    out = []
    for ev in newly_critical(snapshots, members, register_date):
        listed = [dict(vnr=v, **{k: products.get(v, {}).get(k, '') for k in ('name', 'strength', 'substances', 'form', 'pack_label')}) for v in ev['vnrs']]
        first = next((x for x in listed if x['name']), {})
        out.append(dict(ev, medicine=medicine_name(first.get('substances', '')) or first.get('name', ''), strength=first.get('strength', ''), form=first.get('form', ''),
                        packages=[{k: x[k] for k in ('vnr', 'name', 'strength', 'pack_label')} for x in listed]))
    return sorted(out, key=lambda x: (x['date'], x['group']), reverse=True)


def read_rss_counts():
    path = ROOT / 'data/snapshots/imported/rss-counts.json'
    return json.loads(path.read_text(encoding='utf-8'))['captures'] if path.exists() else []


def last_checked():
    """The date of the last successful source check. A caller that sets LAST_CHECKED (the GitHub Pages workflow; empty means it
    could not tell) decides; without it (Cloudflare Pages) the date stored in the repository is used."""
    value = os.environ.get('LAST_CHECKED')
    return check_date.read(ROOT) if value is None else value or None


def build():
    snapshots, imported = load_snapshots()
    if not snapshots:
        raise ValueError('No snapshots')
    es, history = events(snapshots)
    for h in history:
        h['imported'] = h['date'] in imported
    current_vnrs = {e['NordicArticleNumber'] for e in es if e['removed_on'] is None}
    members = {}
    details = {}
    names = {'trade': Counter(), 'substances': Counter(), 'strengths': {}, 'animals': {}}
    day = helsinki_today()  # one day for the register's alternatives and for the choice of the Kanta release
    register_packs = {}
    products = register(ROOT / 'data/source/register.xml', {e['NordicArticleNumber'] for e in es}, current_vnrs, members, details, day, names, register_packs)
    search_words = {}
    for e in es:
        e.update(products.get(e['NordicArticleNumber'], {}))
        # Finnish substance words for the search; kept only in current.json and removed.json, so the other files stay as they were.
        if e.get('substance_fi') is not None:
            search_words[e['NordicArticleNumber']] = e.pop('substance_fi')
        if e['removed_on'] is None:
            e.setdefault('other_packages_count', 0)
            e['impact'] = level(e) if e['NordicArticleNumber'] in products else UNKNOWN
            e['medicine'] = medicine_name(e.get('substances', ''))
        else:
            e.pop('other_packages_count', None)
    current = [e for e in es if e['removed_on'] is None]
    unmatched = sorted(current_vnrs - products.keys())
    matched = sum(e['NordicArticleNumber'] in products for e in current)
    if matched * 100 < len(current) * 95:
        raise ValueError(f'Register matched only {matched} of {len(current)} current rows')
    metadata_path = ROOT / 'data/source/metadata.json'
    metadata = json.loads(metadata_path.read_text(encoding='utf-8')) if metadata_path.exists() else {}
    register_metadata = ROOT / 'data/source/register-metadata.json'
    if register_metadata.exists():
        metadata.update(json.loads(register_metadata.read_text(encoding='utf-8')))
    metadata['source_credit'] = fimea_credit(metadata)
    # Pack-size classes of the alternatives (scripts/pack_size.py). Without a usable Kanta release every value is `unknown` and the build goes on.
    pack_sizes, release = assess_pack_sizes(day, current_vnrs, products, members, group_key, register_packs, ROOT / 'data/kanta')
    for e in current:
        e.update(pack_sizes[e['NordicArticleNumber']])
        # The date of leaving the market, where the register settles it (leaving.exit_state): the pages show it in place of an estimated end with no day on the market after it.
        state, gone = (details.get(e['NordicArticleNumber']) or {}).get('exit') or (None, '')
        if state:
            e.update(market_exit=gone, market_left=state == 'left')
    metadata['kanta'] = {'used': release.ok, 'version': release.version if release.ok else None, 'valid_from': release.valid_from, 'valid_to': release.valid_to}
    if release.ok:
        metadata['source_credit'] += ' ' + kela_credit(release)
    else:
        print(f'::warning::Kanta not used, alternative_pack_size is unknown: {ascii(release.reason)}')
    # The register's own run date: the history reads the register's flags only for the capture of that day.
    register_path = ROOT / 'data/source/register.xml'
    register_day = metadata.get('register_date') or (register_date(register_path) if register_path.exists() else None)
    critical = critical_events(snapshots, members, products, register_day)
    # One page for each verified group of register packages (scripts/medicine_pages.py); it puts `medicine_page` on the notices of its packages.
    shard_meta = {'archive_start': history[0]['date'], 'snapshot_date': history[-1]['date'], 'source_metadata': metadata, 'generated_at': datetime.now(timezone.utc).isoformat(), 'last_checked': last_checked()}
    medicine_dir = ROOT / 'site/m'
    # Without a register file (tests that replace `register`) there are no groups and no pages.
    medicine_counts = build_pages(register_path, register_date(register_path), current_vnrs, es, shard_meta, medicine_dir) if register_path.exists() else {}
    output = {'archive_start': history[0]['date'], 'snapshot_date': history[-1]['date'], 'history': history, 'events': es, 'unmatched_vnrs': unmatched, 'end_changes': end_date_changes(es, history), 'rss_counts': read_rss_counts(), 'max_gap_days': MAX_GAP_DAYS, 'source_metadata': metadata,
              'newly_critical': critical, 'triage_counts': read_triage_counts()}
    output['generated_at'] = shard_meta['generated_at']
    output['last_checked'] = shard_meta['last_checked']
    csv_columns = ['VNR', 'current VNR', 'name', 'strength', 'form', 'pack', 'active substances', 'ATC', 'company', 'start date', 'estimated end date', 'notification date', 'veterinary', 'other packages on market', 'substitution group', 'impact', 'source credit', *(name.replace('_', ' ') for name in PACK_SIZE_FIELDS)]
    with (ROOT / 'site/shortages.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(csv_columns)
        for e in current:
            writer.writerow([e['NordicArticleNumber'], e.get('current_vnr', ''), e.get('name', ''), e.get('strength', ''), e.get('form', ''), e.get('pack', ''), e.get('substances', ''), e.get('atc', ''), e['Company'], e['UnavailableFrom'], e['EndingDate'], e['DateOfTheNotification'], 'yes' if e.get('atc', '').startswith('Q') else 'no' if e.get('atc') else '', e.get('other_packages_count', 0) if e.get('substitution_group') else '', e.get('substitution_group', ''), e['impact'], metadata['source_credit'], *(e[name] for name in PACK_SIZE_FIELDS)])
    (ROOT / 'site/data.json').write_text(json.dumps(output, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    current_data = {k: output[k] for k in ('archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked')}
    current_data['events'] = []
    for e in current:
        vnr = e['NordicArticleNumber']
        search_event = dict(e)
        if search_words.get(vnr):
            search_event['substance_fi'] = search_words[vnr]
        if labels := details.get(vnr, {}).get('unresolved_search'):
            search_event['unresolved_search'] = labels
        current_data['events'].append(search_event)
    history_data = {k: output[k] for k in ('history', 'end_changes', 'rss_counts', 'max_gap_days', 'newly_critical', 'triage_counts')}
    history_data['source_metadata'] = metadata
    history_data['generated_at'] = output['generated_at']  # the page compares it with summary.json before it draws them together
    history_data['first_capture_count'] = sum(bool(e.get('listed_at_first_capture')) for e in es)
    for name, value in [('current.json', current_data), ('history.json', history_data)]:
        (ROOT / 'site' / name).write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    meta = {k: output[k] for k in ('archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked')}
    # The medicine pages (substance.html?atc=<code>) (substances.py): checked against current.json just written; whatever happens there, the build goes on.
    from substances import left_dates, publish_pages, tell_apart
    pages = publish_pages(ROOT / 'site', snapshots, meta, register_packs, current, {e['NordicArticleNumber'] for e in es}, none_left_since(snapshots, members, register_day), day,
                          {name for name, all_of_them in names.get('withdrawn', {}).items() if all_of_them}, es)
    # The form of each package, and whether its number has to be shown too, for the rows of the list and the cards of the search: the rule of the followed packages (`forms` of p/NN.json).
    # It is known only now, so the list is written once more; without the medicine pages a row shows the form of its notice, and the number.
    forms = pages['forms'] if pages else {}
    # Whether each package can be split, for its page; the pages by substance have it in their own files.
    from medicine_map import owners
    can_split = of_notices(register_packs, owners(register_packs), es, day)
    if new := unread(register_packs):
        print(f'::warning::Splitting: the register has an answer that is not in scripts/splitting.py, shown as not known: {ascii(new[:5])}')
    with_form = lambda e: dict(e, form_names=forms[e['NordicArticleNumber']]) if e['NordicArticleNumber'] in forms else e
    # The title of the medicine page of each package, so that the search of the list finds the package by it: "Vildagliptin + Metformin" is in no other field of its row.
    page_of, page_names = (pages['packages'], pages['page_names']) if pages else ({}, {})
    with_page = lambda e: dict(e, page_names=page_names[page_of[e['NordicArticleNumber']]]) if e['NordicArticleNumber'] in page_of else e
    current_data['events'] = [with_page(with_form(e)) for e in current_data['events']]
    (ROOT / 'site/current.json').write_text(json.dumps(current_data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    # The name index of the home page: every register name, so a name that was never short is not answered with "not found", and the page that it opens.
    (ROOT / 'site/names.json').write_text(json.dumps(name_index(names, metadata.get('register_date') or '', pages), ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    # Everyday words for the search of the home page (words.json) (word_groups.py): made from the medicine pages just written; whatever happens there, the build goes on.
    from word_groups import publish_words
    codes = pages['codes'] if pages else ()
    # Also the packages without a page (`left`): one that has left the market can still be on the shortage list.
    left, now_listed = {}, {e['NordicArticleNumber'] for e in current}
    for vnr, pack in register_packs.items():
        for x in pack['products']:
            left.setdefault(x['atc'], []).append({'vnr': vnr, 'old': sorted(pack['old']), 'name': x['name'], 'strength': x['strength'], 'form': x['form'], 'on': bool(({vnr} | pack['old']) & now_listed)})
    publish_words(ROOT / 'site', meta, codes, {vnr: pack['supply'] for vnr, pack in register_packs.items() if 'supply' in pack}, left)
    # The medicine boxes of the home page (boxes.json) (boxes.py): made from the same pages; whatever happens there, the build goes on.
    from boxes import publish_boxes
    publish_boxes(ROOT / 'site', meta, codes)
    # The pages that load no other data (the EU critical medicines pages, 404) read this for the freshness banner and footer, from the same build.
    (ROOT / 'site/source.json').write_text(json.dumps(meta, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    shard_dir = ROOT / 'site/p'
    shard_dir.mkdir(exist_ok=True)
    market = {v: d['market'] for v, d in details.items() if d.get('market')}
    leaves = {v: d['leaves'] for v, d in details.items() if d.get('leaves')}
    classes = size_classes(release, current_vnrs, products, members, group_key, unsettled_numbers(register_packs))
    named = named_prices(release, current_vnrs, products, members, group_key, unsettled_numbers(register_packs), ROOT / 'data/kanta')
    prices = {v: cents for v, (_, cents) in named.items()}
    units = unit_prices(release, named, products, members, details, ROOT / 'data/kanta')
    period = {'from': release.valid_from, 'to': release.valid_to} if prices else None
    for name, shard in package_shards(es, dict(meta, max_gap_days=MAX_GAP_DAYS), group_lists(current, members, current_vnrs), market, classes, prices, period, units, leaves, pages and pages['packages'], pages and pages['rows'], dispensing_fee(release, ROOT / 'data/kanta') if prices else None, pages and pages['forms'], can_split).items():
        (shard_dir / f'{name}.json').write_text(json.dumps(shard, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    # The group pages (group.html?g=<code>) (group_pages.py): built from main's notices and the p/NN.json just written; whatever happens there, the build goes on.
    try:
        publish_groups(ROOT / 'site', current, meta)
    except Exception as error:
        discard_groups(ROOT / 'site', error)
    # The history card of each package (h/NN.json) (history_cards.py): checked against the p/NN.json and history.json just written; whatever happens there, the build goes on.
    # Old shards go first, before the optional module is even imported, so that no failure can leave an old card published; every file is tried, then one warning.
    left_over = []
    try:
        for old in list((ROOT / 'site/h').glob('*')):
            try:
                old.is_file() and old.unlink()
            except OSError as error:
                left_over.append(f'{ascii(old.name)}: {type(error).__name__}: {ascii(str(error))}')
    except OSError as error:
        left_over.append(f'{type(error).__name__}: {ascii(str(error))}')
    left_over and print(f'::warning::History cards: files not removed: {left_over[:5]}')
    try:
        from history_cards import publish_cards
        publish_cards(ROOT / 'site', es, history, meta, end_date_changes)
    except Exception as error:
        print(f'::warning::History cards not built: {type(error).__name__}: {ascii(str(error))}')
    # The calendar file of each package (c/<language>/<number>.ics) (calendars.py): made from the p/NN.json just written; whatever happens there, the build goes on.
    try:
        from calendars import publish_calendars
        publish_calendars(ROOT / 'site', meta)
    except Exception as error:
        print(f'::warning::Calendars not built: {type(error).__name__}: {ascii(str(error))}')
    # A package that left the list and has left the market, or leaves it: the search says when, as it does for a name.
    left_market, leaves_market = left_dates(register_packs, day)
    (ROOT / 'site/removed.json').write_text(json.dumps(dict(meta, events=tell_apart([dict(with_page(with_form(r)), **{k: v for k, v in (('substance_fi', search_words.get(r['NordicArticleNumber'])), ('left_market', left_market.get(r['NordicArticleNumber'])), ('leaves', leaves_market.get(r['NordicArticleNumber']))) if v}) for r in removed_index(es)])), ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    home = summary(current, meta)
    home['newest'] = [with_form(e) for e in home['newest']]
    (ROOT / 'site/summary.json').write_text(json.dumps(home, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    # The Finnish medicine pages of the list (laake/<slug>.html), the A to Ö index page and the sitemap (pilot_pages.py). Unsafe data gives a
    # neutral page that is not indexed and not in the sitemap; any other failure fails the build (also checked at the end), because the
    # sitemap and the shortage list name these addresses.
    from pilot_pages import check_pilot, publish_pilot, register_identities
    page_states = publish_pilot(ROOT / 'site', es, meta, register_identities(register_path))
    print('laake_pages=' + str(len(page_states)) + ' ' + ' '.join(f'{k}={sum(v == k for v in page_states.values())}' for k in ('listed', 'absent', 'withheld')))
    week = week_file(week_summary(es, snapshots, history), metadata)
    week and week.update(generated_at=shard_meta['generated_at'])  # the same build time, for the same comparison
    (ROOT / 'site/week.json').write_text(json.dumps(week, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    # The research page (r/summary.json) (research.py): checked against current.json and week.json just written; whatever happens there, the build goes on.
    try:
        from research import publish_research
        publish_research(ROOT / 'site', es, history, snapshots, meta, current, register_packs, members, release, end_date_changes=end_date_changes,
                         register_date=register_day, group_key=group_key)
    except Exception as error:
        print(f'::warning::Research page not built: {type(error).__name__}: {ascii(str(error))}')
    # The medicine map (map.json) (medicine_map.py): checked against current.json just written; whatever happens there, the build goes on.
    try:
        from medicine_map import publish_map
        publish_map(ROOT / 'site', snapshots, meta, register_packs, day)
    except Exception as error:
        print(f'::warning::Medicine map not built: {type(error).__name__}: {ascii(str(error))}')
    # The stress test (stress.json) (stress.py): checked against current.json just written; whatever happens there, the build goes on.
    try:
        from stress import publish_stress
        publish_stress(ROOT / 'site', meta, register_packs, release, current_vnrs, products, members, ROOT / 'data/kanta')
    except Exception as error:
        print(f'::warning::Stress test not built: {type(error).__name__}: {ascii(str(error))}')
    # The daily briefing (briefing.json) (briefing.py): checked against current.json just written; whatever happens there, the build goes on.
    # The newest capture is given twice, so that a group whose last alternative is missing only in that capture is in the list too.
    try:
        from briefing import publish_briefing
        publish_briefing(ROOT / 'site', es, history, snapshots, meta, critical_events([*snapshots, snapshots[-1]], members, products, register_day), release, end_date_changes,
                         register_packs, day, pages and pages['packages'])
    except Exception as error:
        print(f'::warning::Daily briefing not built: {type(error).__name__}: {ascii(str(error))}')
    for name, text in feeds(es, snapshots, history, critical).items():
        (ROOT / 'site' / name).write_text(text, encoding='utf-8', newline='\n')
    eu = eu_list.load_eu_list()
    matches = eu_list.match_all(es, products, details, eu, eu_list.load_routes(), eu_list.load_forms(), eu_list.load_ingredient_rules())
    rows = eu_list.current_rows(es, matches)
    alerts = eu_list.new_alerts(es, matches, snapshots, _shift(history[-1]['date'], eu_list.ALERT_DAYS))
    eu_list.write_outputs(ROOT / 'site', rows, eu['meta'], metadata, history[-1]['date'], alerts)
    critical_data = {'substance_fi': search_words, 'packs': {e['NordicArticleNumber']: e.get('pack_label') for e in current}, 'eu': eu, 'rows': rows, 'counts': eu_list.counts(rows), 'history': eu_list.history(es, matches, [d for d, _ in snapshots]), 'archive_start': history[0]['date'], 'snapshot_date': history[-1]['date'], 'source_metadata': metadata}
    assets.publish(ROOT / 'site')  # the scripts, style sheet and fonts that the pages name
    for name, html in render_pages(home['short_now'], home['impact'], critical_data, home['expected_soon'], home['snapshot_date']).items():
        (ROOT / 'site' / name).write_text(html, encoding='utf-8', newline='\n')
    from data_page import facts, render as render_data_page
    (ROOT / 'site/data.html').write_text(render_data_page(facts(ROOT, [d for d, _ in snapshots])), encoding='utf-8', newline='\n')
    print(f"rows={len(current)} matched_names={sum(bool(e.get('name')) for e in current)} unmatched_vnrs={len(unmatched)} impact={home['impact']} newly_critical={len(critical)} eu_list={eu_list.counts(rows)} eu_alerts={len(alerts)} medicine_pages={medicine_counts}")
    check_pilot(ROOT / 'site')


if __name__ == '__main__':
    build()
    # The site that is live now has the files that kept pages name. The GitHub Pages workflow names its own copy; empty means none.
    previous = os.environ.get('PREVIOUS_SITE_URL', SITE_URL)
    if previous:
        assets.keep_previous(ROOT / 'site', previous)
