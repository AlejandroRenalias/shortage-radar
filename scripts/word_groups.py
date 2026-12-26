"""Everyday words for the search of the home page: site/words.json, the medicines behind words like "blood pressure" or "verenpaine".

data/word-groups.json is written by hand. Each group has a title and words in Finnish and English and the ATC codes of its medicines: `codes` are codes or
beginnings of codes, and `not` are those left out again; the longest one that fits a code decides. A code can hold products with different approved uses. `only` keeps some products
of a code ({"N06AX12": ["Zyban"]}: the others are for depression), and `without` leaves some out. A product is written as its name, as its name and strength ("Skyrizi 360 mg"),
or with its form too when only the form tells two products apart ("Ketipinor 200 mg depottabletti"). A strength alone ("15 mg") stands for every product of the code with it, but not for a package of two strengths ("15 mg + 20 mg").
The prescription status of a package is not read: a product is in a group with all its packages or with none.
`own_use` ({code: {product: [ids of groups]}}) has the products with another approved use than the rest of their code: they are only in the groups named there, or in none
("Hemangiol", propranolol for a birthmark of babies). A strength that is only a usual dose of one use is no reason to leave it out. A word of several groups gives a choice between them.
A new product of a code can have another approved use than the rest, so a group for an illness has only the products that data/word-groups-known.json names for it ({group: {code: [name and strength]}}).
The build leaves out every other product and warns; `python scripts/word_groups.py` lists them after a build. A group with `kind` (statins, vaccines) is a kind of medicine and not a use: its codes alone decide.
The medicines and their counts are those of the medicine pages (site/a/*.json, substances.py), which the rows link to, so both say the same; only a row of a
code with two uses counts fewer packages than its page. A group says what the medicines are mainly used for. It never says that one can replace another, or that a medicine is available."""
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from research import strength_signature
from substances import link, packs_of, read_pages

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data/word-groups.json'
KNOWN = ROOT / 'data/word-groups-known.json'
V = 2
META_KEYS = ('snapshot_date', 'generated_at')
CODE = re.compile(r'[A-Z](\d\d([A-Z]([A-Z](\d\d)?)?)?)?')


def key(text):
    """A word as the search compares it (wordKey in site/words.js): lower case, no accents or apostrophes, one space for spaces and hyphens."""
    plain = ''.join(c for c in unicodedata.normalize('NFD', text.lower()) if not '\u0300' <= c <= '\u036f')
    return ' '.join(re.sub(r"[’'`´]", '', plain).replace('-', ' ').split())


def belongs(code, group):
    """Is the code one of the group? The longest entry of `codes` and `not` that begins the code decides."""
    fit = lambda entries: max((len(c) for c in entries if code.startswith(c)), default=0)
    return fit(group['codes']) > fit(group.get('not', ()))


def product(p):
    """How a package is compared with the products of `only`, `without` and `own_use`: its name and strength. The same as productOf in site/words.js."""
    return ' '.join(f'{p["name"]} {p["strength"]}'.split())


def of_product(label, products, form=''):
    """Is the package one of the products? A product begins the label and ends at a space, so "Xeljanz 1 mg" is not "Xeljanz 1 mg/ml". It can go on with the form, when that alone
    tells two products apart ("Ketipinor 200 mg depottabletti"). A strength alone ends the label, and is not the second one of two."""
    return any(f'{label} {form} '.startswith(f'{name} ') or (name[0].isdigit() and label.endswith(f' {name}') and not label[:-len(name)].endswith(('+ ', '/ '))) for name in products)


def left_out(code, group, own_use):
    """The products of a code that are not in the group: those the group leaves out, and those with a use of their own elsewhere."""
    return [*group.get('without', {}).get(code, ()), *(name for name, ids in own_use.get(code, {}).items() if group['id'] not in ids)]


def is_known(p, names):
    """Is the package one of the known products (name and strength)? Capitals and spaces in the name do not matter, and the strength is compared as everywhere else (strength_signature):
    the page writes the most common spelling of a strength, so the spelling of a product can change when another package comes or goes."""
    name = f'{" ".join(p["name"].split())} '.casefold()
    return any(f'{x} '.casefold().startswith(name) and strength_signature(x[len(name):]) == strength_signature(p['strength']) for x in names)


def known_faults(groups, own_use, known):
    """What is wrong with the list of known products, as texts. A product that is no longer on the market may stay in it,
    and a code without a product on the market has an empty list."""
    by_id = {g['id']: g for g in groups}
    out = [f'{id}: known products, but it is not a group for an illness' for id in known if id not in by_id or by_id[id].get('kind')]
    for g in groups:
        if g.get('kind'):
            continue
        mine = known.get(g['id'], {})
        out += [f'{g["id"]}: {c} has no known product' for c in g['codes'] if not any(code.startswith(c) for code in mine)]
        for code, names in mine.items():
            out += [f'{g["id"]}: known products of {code}, which is not of the group'] if not belongs(code, g) else []
            out += [f'{g["id"]}: {name} is known and left out' for name in names if of_product(name, left_out(code, g, own_use))]
            out += [f'{g["id"]}: {name} is written twice' for name in sorted({n for n in names if names.count(n) > 1})]
    return out


def label_of(only, packs, rest):
    """What stands in brackets after a medicine of which the group has some products only, and the mark after it: the one product, their strengths when there are one or two that
    no package of the `rest` has, up to three products, or the most common product "and others"."""
    if len(only) == 1:
        return only[0], []
    strengths, names = {p['strength'] for p in packs}, [name for name in only if any(of_product(product(p), [name], p['form']) for p in packs)]
    if len(strengths) < 3 and all(re.fullmatch(r'[\d.]+ mg', s) for s in strengths) and not strengths & {p['strength'] for p in rest}:
        return ', '.join(sorted(strengths, key=lambda s: float(s.split()[0]))), []
    if len(names) < 4 or not rest:
        return ', '.join(names) if len(names) < 4 else '', []
    count = Counter(name for name in names for p in packs if of_product(product(p), [name], p['form']))
    return '', [[*[min(names, key=lambda n: (-count[n], n))] * 2, 1]]


def faults(groups, own_use={}):
    """What is wrong with the hand-written groups, as texts."""
    out, titles, by_id = [], {}, {g['id']: g for g in groups}
    for code, products in own_use.items():
        out += [f'{name}: {id} is not a group with {code}' for name, ids in products.items() for id in ids if id not in by_id or not belongs(code, by_id[id])]
    if len({g['id'] for g in groups}) != len(groups):
        out.append('an id is used twice')
    for g in groups:
        out += [f'{g["id"]}: {c} is not an ATC code' for c in (*g['codes'], *g.get('not', ())) if not CODE.fullmatch(c)]
        out += [f'{g["id"]}: {c} is both in and out' for c in set(g['codes']) & set(g.get('not', ()))]
        out += [f'{g["id"]}: a product of {c}, which is not of the group' for c in (*g.get('only', ()), *g.get('without', ())) if not belongs(c, g)]
        out += [f'{g["id"]}: the products of {c} are not a list' for x in ('only', 'without') for c, names in g.get(x, {}).items() if not isinstance(names, list) or not names]
        for language in ('fi', 'en'):
            titles.setdefault(key(g[language]['title']), set()).add(g['id'])
            words = [key(w) for w in g[language]['words']]
            out += [f'{g["id"]}: {w} is written twice' for w in sorted({w for w in words if words.count(w) > 1})]
            out += [f'{g["id"]}: a word is too short' for w in words if len(w) < 2]
    # A title is the answer to a choice, so it must lead to its own group.
    return out + [f'the title {title} is used by {len(ids)} groups' for title, ids in titles.items() if len(ids) > 1]


def strengths_of(page):
    """The packages of a page, each with its strength and form."""
    return [dict(p, strength=s['strength'], form=form.get('fi', '')) for form in page['forms'] for s in form['strengths'] for p in s['packs']]


def tell_apart(rows, medicines, pages):
    """Two rows of a group with the same name ("Aciclovir": tablets and a cream) get what tells them apart, as an eighth item [Finnish, English, 1 when there are others]:
    their most common form (substances.link), or the most common name of their packages when the form is the same."""
    for name in (1, 2):
        same = {}
        for row in rows:
            same.setdefault((medicines[row][name].casefold(), medicines[row][3]), []).append(row)
        for twins in (x for x in same.values() if len(x) > 1):
            of = [pages[medicines[row][0]] for row in twins]
            forms = [link('', page, False)['form'] for page in of]
            if all(f['fi'] for f in forms) and len({f['fi'].casefold() for f in forms}) == len(twins):
                small = lambda text: text[:1].lower() + text[1:]
                marks = [[small(f['fi']), small(f['en'] or f['fi']), int(len({x['fi'] for x in page['forms']}) > 1)] for f, page in zip(forms, of)]
            else:
                names = [Counter(p['name'] for p in packs_of(page)) for page in of]
                marks = [[*[min(n, key=lambda x: (-n[x], x))] * 2, int(len(n) > 1)] for n in names]
            for row, mark in zip(twins, marks):
                medicines[row][7:] = [mark]


def build(groups, pages, meta, own_use={}, not_names=(), known=None, new=None):
    """The document of site/words.json. A medicine is a page with a package on the market: [code, Finnish name, English name, trade name in brackets,
    1 when the English name is missing, 2 when the Finnish one is, packages on the shortage list, packages, and what tells it from a medicine with the same name
    in its group (tell_apart) or the most common product when the group has only some, more than three (label_of)]. `names` has the products of a medicine of which the group has some only: {place: [the products, or none for all, [the products left out], and the numbers of the packages
    that are not known (a third list, only when there are some)]}.
    With `known`, the products that are not in that list are left out, and added to the list `new` as (group, code, product). A group without medicines is left out. `not_names` are everyday words without a group for which the search guesses no similar names (medicines for cancer, a poisoning)."""
    medicines, place, names, out = [], {}, {}, []
    for group in groups:
        rows = []
        for code in sorted(pages):
            if not belongs(code, group):
                continue
            only, without = tuple(group.get('only', {}).get(code, ())), tuple(left_out(code, group, own_use))
            every = strengths_of(pages[code])
            packs = [p for p in every if (not only or of_product(product(p), only, p['form'])) and not of_product(product(p), without, p['form'])]
            # Left out by their numbers, not by a text: the shortage list can write the strength of a package in another way than its page.
            waiting = ()
            if known is not None and not group.get('kind'):
                unknown = [p for p in packs if not is_known(p, known.get(group['id'], {}).get(code, ()))]
                waiting = tuple(sorted({v for p in unknown for v in (p['vnr'], *p.get('old', ()))}))
                packs = [p for p in packs if p not in unknown]
                if new is not None:
                    new += [(group['id'], code, name) for name in sorted({product(p) for p in unknown})]
            if not packs:
                continue
            if (code, only, without, waiting) not in place:
                page, place[code, only, without, waiting] = pages[code], len(medicines)
                label, mark = label_of(only, packs, [p for p in every if p not in packs]) if only else (page['brand'], [])
                medicines.append([code, page['fi'], page['en'], label, 1 if page['finnish'] else 2 if page['english'] else 0,
                                  sum('on' in p for p in packs), len(packs), *mark])
                if only or without or waiting:
                    names[str(place[code, only, without, waiting])] = [list(only), list(without), *([list(waiting)] if waiting else [])]
            rows.append(place[code, only, without, waiting])
        if rows:
            tell_apart(rows, medicines, pages)
            out.append({'id': group['id'], 'fi': group['fi']['title'], 'en': group['en']['title'], 'fi_words': group['fi']['words'],
                        'en_words': group['en']['words'], 'rows': rows})
    return dict({'v': V}, **{k: meta[k] for k in META_KEYS}, medicines=medicines, names=names, not_names=list(not_names), groups=out)


def publish_words(site, meta, codes):
    """Write site/words.json from the medicine pages just written (their `codes`), or nothing when they are missing or the groups have a fault (a warning is printed; the
    search then answers names only). Never raises; an old file is removed first."""
    out = Path(site) / 'words.json'
    try:
        out.unlink(missing_ok=True)
        source = json.loads(SOURCE.read_text(encoding='utf-8'))
        groups, own_use, not_names = source['groups'], source['own_use'], source['not_names']
        known, new = json.loads(KNOWN.read_text(encoding='utf-8')), []
        pages = read_pages(site, meta, codes)
        why = faults(groups, own_use) if pages else ['no medicine pages']
        if not why:
            doc = build(groups, pages, meta, own_use, not_names, known, new)
            temp = out.with_suffix('.tmp')
            temp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            temp.replace(out)
    except Exception as error:
        why = [f'{type(error).__name__}: {error}']
    if why:
        print(f'::warning::Search with everyday words not built ({ascii("; ".join(why[:5]))})')
    else:
        print(f'everyday words: {len(doc["groups"])} groups, {sum(len(g["fi_words"]) + len(g["en_words"]) for g in doc["groups"])} words, {len(doc["medicines"])} medicines')
        if new:
            print(f'::warning::Left out of the groups for an illness until checked against section 4.1: {len(new)} ({ascii("; ".join(" ".join(x) for x in new[:5]))})')
    return why


if __name__ == '__main__':
    # The products that the last build left out, one on a line: group, code, product. With --json, their number and the first 200, for scripts/waiting_alert.py.
    source, found = json.loads(SOURCE.read_text(encoding='utf-8')), []
    shards = [json.loads(path.read_text(encoding='utf-8')) for path in sorted((ROOT / 'site/a').glob('*.json'))]
    if not shards:
        raise SystemExit('Build the site first.')
    build(source['groups'], {code: page for shard in shards for code, page in shard['pages'].items()}, shards[0], source['own_use'], (), json.loads(KNOWN.read_text(encoding='utf-8')), found)
    print(json.dumps({'count': len(found), 'rows': found[:200]}) if '--json' in sys.argv else '\n'.join('\t'.join(x) for x in found) or 'Every product of the groups for an illness is known.')
