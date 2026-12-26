"""The medicine boxes of the home page: site/boxes.json, how many packages each medicine name has and which of them are on Fimea's list.

A box is a trade name, or a substance, that a visitor adds on the home page (site/boxes.js). The file is one for every visitor: a request for it does not tell which
medicines somebody has. The packages are those of the medicine pages (site/a/*.json, substances.py), which the boxes link to, so both say the same.
A row is one name, form and strength: [name, place in `forms`, strength, one digit for each package (0 not on the list, 1 on it, 2 on it and starts later),
the package numbers of the digits that are not 0, {place of a package: its date of leaving the market}, [its splitting, the number of its medicine]]; empty fields at the end are left out. The last field is of
compare_boxes.py, for compare.html. It stands at the end, so a page script that a browser has kept still reads the file.
A page is [Finnish name, English name, trade name when all have one, 1 or 2 when a name is Finnish or English in both languages, {name: packages with unclear register data}, rows,
codes of the other pages with the same medicine]."""
import json
from pathlib import Path

from compare_boxes import document, facts
from substances import packs_of, read_pages

V = 1
META_KEYS = ('snapshot_date', 'generated_at')


def rows_of(page, forms):
    """The rows of one page, in the order of the page. `forms` ({(Finnish, English): place}) gets the forms that it does not have yet."""
    rows = {}
    for form in page['forms']:
        place = forms.setdefault((form['fi'], form['en']), len(forms))
        for strength in form['strengths']:
            for pack in strength['packs']:
                row = rows.setdefault((pack['name'], place, strength['strength']), ['', [], {}])
                if pack.get('leaves'):
                    row[2][str(len(row[0]))] = pack['leaves']
                if pack.get('on'):
                    row[1].append(pack['vnr'])
                row[0] += str(pack.get('on', 0))
    out = []
    for (name, place, strength), (digits, listed, leaves) in rows.items():
        row = [name, place, strength, digits, listed, leaves]
        while not row[-1]:
            row.pop()
        out.append(row)
    return out


def build(pages, meta, current, found=None):
    """The document of site/boxes.json. A page without a package on the market or on the list has no rows and is left out. `unresolved` has the names of listed
    packages whose register data disagree: a box with such a name does not say that it is not on the list. `found`: compare_boxes.facts."""
    forms, out = {}, {}
    for code, page in sorted(pages.items()):
        if rows := rows_of(page, forms):
            if found:
                names = list(forms)
                rows = [[*row, *([], {})[len(row) - 4:], found[(code, row[0], *names[row[1]], row[2])][:2]] for row in rows]
            foreign = 1 if page.get('finnish') else 2 if page.get('english') else 0
            out[code] = [page['fi'], page['en'], page.get('brand', ''), foreign, page.get('unclear_of', {}), rows, [x['atc'] for x in page.get('also', [])]]
    unresolved = [label for event in current['events'] for label in event.get('unresolved_search', [])]
    return dict({'v': V}, **{k: meta[k] for k in META_KEYS}, forms=[list(form) for form in forms], pages=out, unresolved=unresolved)


def differences(doc, pages, current):
    """Reason codes, empty when every package of the pages is in a row and every listed package for people is in one."""
    why, rows = [], [row for page in doc['pages'].values() for row in page[5]]
    if sum(len(row[3]) for row in rows) != sum(len(packs_of(page)) for page in pages.values()):
        why.append('packages')
    status = {}
    for row in rows:
        status.update(zip(row[4] if len(row) > 4 else [], row[3].replace('0', '')))
    listed = {p['vnr']: str(p['on']) for page in pages.values() for p in packs_of(page) if p.get('on')}
    if status != listed:
        why.append('status')
    if any(doc[k] != current[k] for k in META_KEYS):
        why.append('meta')
    return why


def compared(pages, register_packs):
    """compare_boxes.facts, or None when they cannot be made: the home page does not need them, and compare.html then says that it cannot compare."""
    try:
        return facts(pages, register_packs)
    except Exception as error:
        print(f'::warning::Comparison of boxes not built ({type(error).__name__}: {ascii(str(error))})')


def write(path, doc):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    temp.replace(path)


def publish_boxes(site, meta, codes, register_packs=None):
    """Write site/boxes.json from the medicine pages just written (their `codes`), or nothing when they are missing or differ (a warning is printed; the home page then answers with
    cards and says that the boxes could not be checked). With `register_packs` it also writes site/compare.json. Never raises; an old file is removed first."""
    out, comparison, doc = Path(site) / 'boxes.json', Path(site) / 'compare.json', {}
    try:
        for old in (out, comparison):
            old.unlink(missing_ok=True)
        pages = read_pages(site, meta, codes)
        current = json.loads((Path(site) / 'current.json').read_text(encoding='utf-8'))
        found = compared(pages, register_packs) if register_packs else None
        doc = build(pages, meta, current, found)
        why = differences(doc, pages, current) if pages else ['no medicine pages']
        if not why:
            write(out, doc)
            if found:
                write(comparison, document(doc, found, {k: meta[k] for k in META_KEYS}))
    except Exception as error:
        why = [f'{type(error).__name__}: {error}']
    if why:
        print(f'::warning::Medicine boxes not built ({ascii("; ".join(why))})')
    else:
        print(f'medicine boxes: {len({row[0] for page in doc["pages"].values() for row in page[5]})} names, {sum(len(row[3]) for page in doc["pages"].values() for row in page[5])} packages')
    return why
