"""Rank potential Finnish medicine pages after scripts/build.py.

The ATC cap counts only new names. It spreads each batch across ATC codes without permanently
excluding a code just because earlier batches already covered two of its trade names.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import kanta
import pack_size
import pilot_list
import pilot_pages

ROOT = Path(__file__).resolve().parents[1]
DECLINED = ROOT / 'data/declined_pages.json'


def retail_prices(day, folder=kanta.FOLDER):
    """Use the verified original for the snapshot date, including non-prescription packages."""
    release = pack_size.load(day, folder)
    if not release.ok:
        raise ValueError(f'Cannot select Kanta prices for {day}: {release.reason}')
    data = (folder / kanta.manifest(folder)[release.version]['file']).read_bytes()
    if hashlib.sha256(data).hexdigest() != release.sha256:
        raise ValueError('Kanta release changed after verification')
    _, _, rows = kanta.read_release(data, release.version)
    return {vnr: (int(price or 0), classes) for vnr, _, _, price, _, classes, _ in rows}


# Conditions of supply (Maaraamisehto) under which a patient does not collect the product from a community pharmacy: hospital use only,
# or supply from a pharmacy to the patient forbidden (opioid substitution treatment).
NO_PHARMACY = re.compile(r'^(vain|ainoastaan) sairaalakäyttöön\.|tarkoitettu ainoastaan sairaalakäyttöön|'
                         r'ei saa (määrätä )?toimittaa(vaksi)? apteekista potilaalle|määrätä apteekista potilaalle toimitettavaksi', re.I)


def no_pharmacy_vnrs(path):
    """VNRs and old VNRs of packages whose product has a condition of supply in NO_PHARMACY. Raises when the register cannot be read."""
    refs, packs = set(), []
    for _, el in ET.iterparse(path, events=('end',)):
        if el.tag == 'Laakevalmiste':
            if any(NO_PHARMACY.search(c.get('value', '').strip()) for c in el.iter('Maaraamisehto')):
                refs.add(el.get('id'))
            el.clear()
        elif el.tag == 'Pakkaus':
            packs.append((el.get('Laakevalmiste-ref'), {(x.text or '').strip() for x in [*el.findall('VNR-numero'), *el.findall('VanhaVNR')]} - {''}))
            el.clear()
    return {vnr for ref, vnrs in packs if ref in refs for vnr in vnrs}


def declined_names(path=DECLINED):
    """{(trade name casefolded, ATC): reason} of data/declined_pages.json: names reviewed and left out of the list, so that a later batch
    does not propose them again. Each entry needs name, atc and reason; a broken file stops the report instead of proposing them."""
    entries = json.loads(path.read_text(encoding='utf-8'))
    found = {}
    for e in entries:
        if not all(isinstance(e.get(k), str) and e[k].strip() for k in ('name', 'atc', 'reason')):
            raise ValueError(f'{path.name}: every entry needs name, atc and reason: {e!r}')
        key = (e['name'].strip().casefold(), e['atc'].strip())
        if key in found:
            raise ValueError(f'{path.name}: {e["name"]} {e["atc"]} is declined twice')
        found[key] = e['reason'].strip()
    return found


def listed_days(notices):
    days = set()
    for notice in notices:
        for span in notice['spans']:
            start = date.fromisoformat(span['first_seen']).toordinal()
            end = date.fromisoformat(span['last_seen']).toordinal()
            days.update(range(start, end + 1))
    return len(days)


def injection(form):
    form = form.casefold()
    return ('injek' in form or 'infuusio' in form) and not any(word in form for word in ('kynä', 'ruisku', 'sylinteriampulli'))


def overlap(a, b):
    return a.startswith(b) or b.startswith(a)


def rejection(entry, notices, records, codes, prices, chosen, addresses=None, no_pharmacy=frozenset()):
    atc, name, vnrs = entry['atc'], entry['name'].casefold(), entry['vnrs']
    if atc.startswith('Q'):
        return 'veterinary'
    if len(codes[name]) > 1:
        return 'multiple ATC codes'
    for vnr in vnrs:
        found = records.get(vnr, set())
        if len(found) > 1:
            return f'multiple register identities for {vnr}'
        if not found or None in found or not any(r[0].casefold() == name and r[1] == atc for r in found):
            return f'unconfirmed register identity for {vnr}'
    for other in chosen:
        if set(vnrs).intersection(other['vnrs']):
            return f'VNR already used by {other["name"]}'
        if overlap(name, other['name'].strip().casefold()):
            return f'name overlap with {other["name"]}'
        if entry['slug'] == other['slug']:
            return f'address already used by {other["name"]}'
    # Another trade name of the register with the same address ("Paracetamol-ratiopharm" for "Paracetamol ratiopharm"): someone who
    # holds that product would land on a page about another name.
    shared = sorted(n for n in (addresses or {}).get(entry['slug'], ()) if n.casefold() != name)
    if shared:
        return f'address shared with {shared[0]}'
    if atc.startswith(('N01', 'V08')):
        return 'hospital-only ATC'
    if all(v in no_pharmacy for v in vnrs):
        return 'register: not supplied from a pharmacy to the patient'
    packages = [prices[v] for v in vnrs if v in prices]
    if not any(price > 0 for price, _ in packages):
        return 'no current Kanta retail-price record'
    if any(not (e.get('form') or '').strip() for e in notices):
        return 'dosage form unknown'
    reimbursed = any(code.strip() not in ('', 'EK') for _, classes in packages for code in classes.split(';'))
    if not reimbursed and all(injection(e.get('form', '')) for e in notices):
        return 'hospital-only injection or infusion'
    return ''


def candidates(events, meta, records, prices, live=pilot_list.PILOT, count=50, per_atc=2, register_names=(), declined=None,
               no_pharmacy=frozenset()):
    names = set(register_names)
    names.update((r[0], r[1]) for identities in records.values() for r in identities if r)
    codes, addresses = defaultdict(set), defaultdict(set)
    for name, atc in names:
        if atc:
            codes[name.casefold()].add(atc)
        if name:
            addresses[pilot_list.slugify(name)].add(name)
    published = {(m['name'].casefold(), m['atc']) for m in live}
    grouped = defaultdict(list)
    for e in events:
        key = ((e.get('name') or '').casefold(), e.get('atc'))
        if all(key) and key not in published:
            grouped[key].append(e)

    rows = []
    for (_, atc), notices in grouped.items():
        name = notices[0]['name']
        vnrs = tuple(sorted({e['NordicArticleNumber'] for e in notices}))
        entry = dict(slug=pilot_list.slugify(name), name=name, atc=atc, substance=notices[0].get('substances', ''), vnrs=vnrs)
        rows.append(dict(entry=entry, days=listed_days(notices)))
    rows.sort(key=lambda r: (-r['days'], -len(r['entry']['vnrs']), pilot_pages.fi_key(r['entry']['name']), r['entry']['atc']))

    chosen, counts, result = list(live), Counter(), []
    for row in rows:
        entry = row['entry']
        name, atc = entry['name'].casefold(), entry['atc']
        notices = grouped[name, atc]
        reason = f'declined: {declined[name, atc]}' if declined and (name, atc) in declined else rejection(entry, notices, records, codes, prices, chosen, addresses, no_pharmacy)
        if not reason:
            try:
                state, _ = pilot_pages.page(entry, events, meta, records)
                if state not in ('listed', 'absent'):
                    reason = f'trial page {state}'
            except pilot_pages.Withhold as error:
                reason = f'withheld: {error}'
        if not reason and counts[atc] >= per_atc:
            reason = 'ATC cap'
        related = []
        if not reason:
            counts[atc] += 1
            chosen.append(entry)
            related = sorted({n for n, _ in names if n.casefold() != name and overlap(n.casefold(), name)},
                             key=lambda n: (pilot_pages.fi_key(n), n))
        result.append(dict(row, reason=reason, related=related))
        if len(chosen) - len(live) >= count:
            break
    return result


def notices_from_build(site):
    current, removed, archive = [json.loads((site / f'{file}.json').read_text(encoding='utf-8')) for file in ('current', 'removed', 'data')]
    if len({file['generated_at'] for file in (current, removed, archive)}) != 1:
        raise ValueError('Rebuild the site: the notice files are from different builds')
    # removed.json indexes only the last notice for each VNR no longer listed. Recover all
    # removed notices and their spans, including earlier notices for a VNR listed again.
    events = current.pop('events')
    indexed = {e['NordicArticleNumber'] for e in events + removed['events']}
    if indexed != {e['NordicArticleNumber'] for e in archive['events']}:
        raise ValueError('The search indexes and archive disagree on package numbers')
    return events + [e for e in archive['events'] if e['removed_on']], current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=50, help='stop after this many accepted names')
    parser.add_argument('--per-atc', type=int, default=2, help='maximum new names per ATC code')
    parser.add_argument('--json', type=Path, help='also write the report and Python entries here')
    args = parser.parse_args()
    if min(args.count, args.per_atc) < 1:
        parser.error('count and per-atc must be positive')
    if args.json and args.json.exists() and any(args.json.samefile(p) for p in (pilot_list.__file__, pilot_list.PUBLISHED)):
        parser.error('choose a separate report file')
    events, meta = notices_from_build(ROOT / 'site')
    prices = retail_prices(meta['snapshot_date'])
    names = set()
    records = pilot_pages.register_identities(ROOT / 'data/source/register.xml', names=names)
    if not records:
        parser.error('cannot read register identities')
    rows = candidates(events, meta, records, prices, count=args.count, per_atc=args.per_atc, register_names=names, declined=declined_names(),
                      no_pharmacy=no_pharmacy_vnrs(ROOT / 'data/source/register.xml'))
    print('| Trade name | ATC | Days | VNRs | Decision | Related register names |')
    print('|---|---|---:|---:|---|---|')
    for row in rows:
        entry = row['entry']
        cells = (entry['name'], entry['atc'], row['days'], len(entry['vnrs']), row['reason'] or 'accepted', ', '.join(row['related']))
        print('| ' + ' | '.join(str(c).replace('|', r'\|') for c in cells) + ' |')
    if args.json:
        entries = [repr(r['entry']) + ',' for r in rows if not r['reason']]
        report = dict(snapshot_date=meta['snapshot_date'], rows=rows, entries=entries)
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
