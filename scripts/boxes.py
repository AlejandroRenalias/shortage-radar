"""The medicine boxes of the home page: site/boxes.json, how many packages each medicine name has and which of them are on Fimea's list.

A box is a trade name, or a substance, that a visitor adds on the home page (site/boxes.js). The file is one for every visitor: a request for it does not tell which
medicines somebody has. The packages are those of the medicine pages (site/a/*.json, substances.py), which the boxes link to, so both say the same.
A row is one name, form and strength: [name, place in `forms`, strength, one digit for each package (0 not on the list, 1 on it, 2 on it and starts later),
the package numbers of the digits that are not 0, {place of a package: its date of leaving the market}]; empty fields at the end are left out.
A row of packages with unclear register data is [name, place in `forms`, strength, how many, [other spellings of the strength]]: a form or a strength that is not known is empty.
The other spellings are there only when the page writes the strength in several ways ("1 g", "1000 mg") and no form settles which: the package can be in a box of each.
A page is [Finnish name, English name, trade name when all have one, 1 or 2 when a name is Finnish or English in both languages, rows of the packages with unclear register data, rows,
codes of the other pages with the same medicine]."""
import json
from pathlib import Path

from research import strength_signature
from substances import form_key, packs_of, read_pages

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


def unclear_rows(page, forms):
    """The rows of the packages with unclear register data. `forms`: see rows_of."""
    spelled, own = {}, set()
    for form in page['forms']:
        for strength in form['strengths']:
            spelled.setdefault(strength_signature(strength['strength']), set()).add(strength['strength'])
            own.add((form_key(form['fi']), strength['strength']))
    out = []
    for name, fi, en, strength, n in page.get('unclear_of', []):
        others = sorted(spelled.get(strength_signature(strength), set()) - {strength}) if strength and not (fi and (form_key(fi), strength) in own) else []
        out.append([name, forms.setdefault((fi, en), len(forms)), strength, n, *([others] if others else [])])
    return out


def build(pages, meta, current):
    """The document of site/boxes.json. A page without a package on the market or on the list has no rows and is left out. `unresolved` has the names of listed
    packages whose register data disagree: a box with such a name does not say that it is not on the list."""
    forms, out = {}, {}
    for code, page in sorted(pages.items()):
        if rows := rows_of(page, forms):
            foreign = 1 if page.get('finnish') else 2 if page.get('english') else 0
            out[code] = [page['fi'], page['en'], page.get('brand', ''), foreign, unclear_rows(page, forms), rows, [x['atc'] for x in page.get('also', [])]]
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


def publish_boxes(site, meta, codes):
    """Write site/boxes.json from the medicine pages just written (their `codes`), or nothing when they are missing or differ (a warning is printed; the home page then answers with
    cards and says that the boxes could not be checked). Never raises; an old file is removed first."""
    out, doc = Path(site) / 'boxes.json', {}
    try:
        out.unlink(missing_ok=True)
        pages = read_pages(site, meta, codes)
        current = json.loads((Path(site) / 'current.json').read_text(encoding='utf-8'))
        doc = build(pages, meta, current)
        why = differences(doc, pages, current) if pages else ['no medicine pages']
        if not why:
            temp = out.with_suffix('.tmp')
            temp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            temp.replace(out)
    except Exception as error:
        why = [f'{type(error).__name__}: {error}']
    if why:
        print(f'::warning::Medicine boxes not built ({ascii("; ".join(why))})')
    else:
        print(f'medicine boxes: {len({row[0] for page in doc["pages"].values() for row in page[5]})} names, {sum(len(row[3]) for page in doc["pages"].values() for row in page[5])} packages')
    return why
