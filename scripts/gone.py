"""The data of the page "Medicines that are gone" (site/gone.html): site/gone.json, the medicines for people that Fimea's register has had on the market
and of which no package is there now.

One medicine is one name of the ATC classification: the codes that have the same Finnish name and share a substance are one medicine ("indometasiini" as a
capsule and as eye drops), and a combination is a medicine of its own. It is gone when each of its packages that has been on the market has left it
(leaving.exit_state) and no other package of the register shares an ATC code or a substance name with it (leaving.others_stay). So a medicine whose substance
is still sold under another code, in a combination or for animals is not gone. One with a package that the register does not settle is in neither group.

The first and the last day are the earliest entry and the latest exit of its packages. The register has few packages that left before 1996, so a medicine can
have been on the market before its first day here, and older losses are missing. On CLEAN_UP it gave one date of leaving to many old packages: a medicine
whose last package has that date had left by then (`settled` is false).

`years` counts the medicines that were on the market in a year, from their first to their last year, whether they are gone now or not: what the page
compares a birth year with. The first of them is the first year with MIN_YEAR medicines.
"""
import json
from collections import Counter
from pathlib import Path

from leaving import by_substance, codes_of, exit_state, names_of, others_stay, remains
from medicine_map import META_KEYS, substance_names

V = 1
CODE = 7            # letters of an ATC code that names a substance; a shorter one names a group
CLEAN_UP = '2020-10-06'
MIN_YEAR = 100
# A page with few medicines or years means that something is wrong with the data.
MIN_GONE = 100
MIN_YEARS = 40
TRADE_NAMES = 3
SAME_START = 5      # a trade name that starts like the substance is a generic name ("Captopril Sandoz")
# The English names of the ATC classification, where the register's substances give none (medicine_map.english_name) or one that names something else or a
# longer form ("Food Orange 5"). A medicine that is not here has the name of its substance.
ENGLISH = {
    'A02BX05': 'Bismuth subcitrate', 'A06AB03': 'Dantron', 'A06AC07': 'Wheat fibre', 'A07FA01': 'Lactic acid bacteria', 'A10BH03': 'Saxagliptin', 'A10BH04': 'Alogliptin', 'A10BK04': 'Ertugliflozin',
    'A10BX01': 'Guar gum', 'B01AE01': 'Desirudin', 'B01AE02': 'Lepirudin', 'B01AE04': 'Melagatran', 'B03AA09': 'Ferrous aspartate', 'C01BA01': 'Quinidine', 'C04AE01': 'Ergoloid mesylates',
    'C05CX03': 'Horse chestnut seed', 'C10AA02': 'Lovastatin', 'D02BB01': 'Betacarotene', 'D03BA02': 'Collagenase', 'D06BB12': 'Camellia sinensis (green tea)', 'D07AB01': 'Clobetasone',
    'G03CC04': 'Estrone', 'G03CC07': 'Conjugated estrogens + Bazedoxifene', 'H05AA03': 'Parathyroid hormone', 'J01MA23': 'Delafloxacin', 'J04AA01': 'Aminosalicylic acid', 'J05AX07': 'Enfuvirtide',
    'J06BB09': 'Cytomegalovirus immunoglobulin', 'J07BN02': 'COVID-19 vaccines, viral vector', 'J07BN03': 'COVID-19 vaccines, inactivated virus', 'L01DB11': 'Pixantrone', 'L01XX11': 'Estramustine',
    'L03AB01': 'Interferon alfa, natural', 'L03AB03': 'Interferon gamma', 'L03AB04': 'Interferon alfa-2a', 'L03AB05': 'Interferon alfa-2b', 'L04AE03': 'Siponimod', 'L04AG01': 'Muromonab-CD3',
    'M01AA01': 'Phenylbutazone', 'M05BA02': 'Clodronic acid', 'M05BC02': 'Eptotermin alfa', 'M09AX02': 'Autologous chondrocytes', 'N06AX18': 'Reboxetine', 'N06AX25': 'Hyperici herba (St John’s wort)',
    'P03AC51': 'Pyrethrum, combinations', 'R03DA05': 'Aminophylline', 'S01AE04': 'Lomefloxacin', 'S01AX08': 'Hexamidine', 'S02AA30': 'Antiinfectives for the ear, combinations', 'V04CF01': 'Tuberculin',
    'V08AA01': 'Diatrizoic acid', 'V08AB03': 'Ioxaglic acid', 'V08CA05': 'Mangafodipir', 'V08CA11': 'Gadofosveset', 'V08CB01': 'Ferumoxsil', 'V08CB03': 'Iron oxide, nanoparticles',
    'V08DA02': 'Microparticles of galactose', 'V09BA02': 'Technetium (99mTc) medronic acid', 'V09CA04': 'Technetium (99mTc) gluceptate', 'V09CA06': 'Technetium (99mTc) ethylenedicysteine',
    'V09CX03': 'Iodine (125I) iotalamate', 'V09CX04': 'Chromium (51Cr) edetate', 'V09DA02': 'Technetium (99mTc) etifenin', 'V09DA04': 'Technetium (99mTc) mebrofenin', 'V09EX03': 'Xenon (133Xe) gas',
    'V09GA05': 'Technetium (99mTc) furifosmin', 'V09GX03': 'Chromium (51Cr) chromate labelled cells', 'V09HA04': 'Technetium (99mTc) sulesomab', 'V09HB01': 'Indium (111In) oxinate labelled cells',
    'V09HX01': 'Gallium (67Ga) citrate', 'V09IA01': 'Technetium (99mTc) antiCEA antibody', 'V09IA09': 'Technetium (99mTc) tilmanocept', 'V09IB01': 'Indium (111In) pentetreotide',
    'V09XX03': 'Selenium (75Se) norcholesterol', 'V09XX04': 'Iron (59Fe) citrate', 'V10AA03': 'Yttrium (90Y) silicate colloid', 'V10BX01': 'Strontium (89Sr) chloride', 'V10XX01': 'Sodium phosphate (32P)'}


def for_people(pack):
    return all(p['human'] for p in pack['products'])


def names_and_packs(register_packs):
    """[(Finnish ATC name, {code: packages})] of each medicine with a package that has been on the market."""
    codes = {}
    for vnr in sorted(register_packs):
        if for_people(register_packs[vnr]):
            for code in codes_of(register_packs[vnr]):
                if len(code) == CODE:
                    codes.setdefault(code, []).append(register_packs[vnr])
    found = {}
    for code in sorted(codes):
        if any(r['entry'] for pack in codes[code] for r in pack['records']):
            name = Counter(' '.join(p['atc_name'].split()) for pack in codes[code] for p in pack['products'] if p['atc'] == code).most_common(1)[0][0]
            substances = set().union(*map(names_of, codes[code]))
            same = found.setdefault(name.casefold() or code, [])
            for medicine in same:
                if medicine['substances'] & substances:
                    medicine['substances'] |= substances
                    medicine['codes'][code] = codes[code]
                    break
            else:
                same.append({'name': name, 'substances': substances, 'codes': {code: codes[code]}})
    return [(m['name'], m['codes']) for same in found.values() for m in same]


def trade_names(name_fi, name_en, codes):
    """Up to TRADE_NAMES trade names, those of a brand first, then by the number of packages."""
    packs = Counter(' '.join(p['name'].split()) for code in codes for pack in codes[code] if any(r['entry'] for r in pack['records']) for p in pack['products'] if p['atc'] == code)
    starts = {n.casefold()[:SAME_START] for n in (name_fi, name_en)}
    names = sorted((n for n in packs if n), key=lambda n: (n.casefold()[:SAME_START] in starts, -packs[n], n))
    return names[:TRADE_NAMES]


def state(codes, index, day):
    """'here', 'gone' or None (the register does not settle it)."""
    packs = [pack for code in codes for pack in codes[code]]
    if any(remains(pack, day) for pack in packs):
        return 'here'
    different = {(frozenset(codes_of(pack)), frozenset(names_of(pack))): pack for pack in packs}
    if any(others_stay(index, pack, day) for pack in different.values()):
        return 'here'
    return 'gone' if all(exit_state(pack, day)[0] == 'left' for pack in packs if any(r['entry'] for r in pack['records'])) else None


def build_gone(meta, register_packs, day):
    index, medicines, spans = by_substance(register_packs), [], []
    for name, codes in names_and_packs(register_packs):
        now = state(codes, index, day)
        if not now:
            continue
        records = [r for code in codes for pack in codes[code] for r in pack['records'] if r['entry']]
        first, last = min(r['entry'] for r in records), max(r['exit'] or '' for r in records) if now == 'gone' else None
        spans.append((int(first[:4]), int(last[:4]) if last else int(day[:4])))
        if last:
            code = min(codes)
            # Without an English name the Finnish name of the code is shown.
            en = ENGLISH.get(code) or substance_names([(code, [p for c in codes for pack in codes[c] for p in pack['products'] if p['atc'] == c])])[0][2]
            medicines.append({'atc': code, 'fi': name or code, 'en': en, 'names': trade_names(name, en, codes), 'first': first, 'last': last, 'settled': last != CLEAN_UP})
    medicines.sort(key=lambda m: (m['first'], m['last'], m['atc']))
    counts = {y: sum(first <= y <= last for first, last in spans) for y in range(min(first for first, _ in spans), int(day[:4]) + 1)} if spans else {}
    start = next((y for y in counts if counts[y] >= MIN_YEAR), None)
    return {'v': V, **{key: meta[key] for key in META_KEYS if key in meta}, 'day': day, 'medicines': medicines,
            'years': {'first': start, 'counts': [counts[y] for y in counts if start and y >= start]}}


def differences(doc):
    """Reason codes for withholding the file; [] when it can be published."""
    why, medicines, years = [], doc['medicines'], doc['years']
    if len(medicines) < MIN_GONE:
        why.append('few_medicines')
    if len(years['counts']) < MIN_YEARS:
        why.append('few_years')
    if any(not m['first'] < m['last'] <= doc['day'] for m in medicines):
        why.append('dates')
    if any(sum(m['first'][:4] <= str(y) <= m['last'][:4] for m in medicines) > n for y, n in enumerate(years['counts'], years['first'] or 0)):
        why.append('years')
    return why


def publish_gone(site, meta, register_packs, day):
    """Write site/gone.json, or nothing when the data does not look right (reason codes returned, a warning printed). Never raises; an old file is removed first."""
    out = Path(site) / 'gone.json'
    try:
        out.unlink(missing_ok=True)
        doc = json.loads(json.dumps(build_gone(meta, register_packs, day)))
        why = differences(doc)
        if not why:
            temp = out.with_suffix('.tmp')
            temp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            temp.replace(out)
    except Exception as error:
        why = ['error']
        print(f'::warning::Medicines that are gone: {type(error).__name__}: {ascii(str(error))}')
    if why:
        print(f'::warning::Medicines that are gone withheld ({ascii(",".join(why))})')
    else:
        print(f'medicines that are gone: {len(doc["medicines"])}, years from {doc["years"]["first"]}')
    return why
