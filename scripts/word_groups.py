"""Everyday words for the search of the home page: site/words.json, the medicines behind words like "blood pressure" or "verenpaine".

data/word-groups.json is written by hand. Each group has a title and words in Finnish and English and the ATC codes of its medicines: `codes` are codes or
beginnings of codes, and `not` are those left out again; the longest one that fits a code decides. A code can hold products with different approved uses. `only` keeps some products
of a code ({"N06AX12": ["Zyban"]}: the others are for depression), and `without` leaves some out. A product is written as its name, as its name and strength ("Skyrizi 360 mg"),
or with its form too when only the form tells two products apart ("Ketipinor 200 mg depottabletti"). A strength alone ("15 mg") stands for every product of the code with it, but not for a package of two strengths ("15 mg + 20 mg").
A product can have prescription packages and self-care packages of one name and strength with different approved uses. Its entry in data/word-groups-known.json then ends with the
packages that count for the group ("Pronaxen 250 mg [tabletti] (self-care)"), and the others are left out by their numbers. A package whose status the register does not tell is left out too.
`own_use` ({code: {product: [ids of groups]}}) has the products with another approved use than the rest of their code: they are only in the groups named there, or in none
("Hemangiol", propranolol for a birthmark of babies). A strength that is only a usual dose of one use is no reason to leave it out. A word of several groups gives a choice between them.
A new product of a code can have another approved use than the rest, so a group for an illness has only the products that data/word-groups-known.json names for it ({group: {code: [name, strength and form]}}).
A new form of a known product can have another approved use too, so each form has its own entry ("Ketipinor 200 mg [depottabletti]"), with the form as the register writes it. An entry without one is for packages whose form the register does not tell.
The build leaves out every other product and warns; `python scripts/word_groups.py` lists them after a build. A group with `kind` (statins, vaccines) is a kind of medicine and not a use: its codes alone decide.
The medicines and their counts are those of the medicine pages (site/a/*.json, substances.py), which the rows link to, so both say the same; only a row of a
code with two uses counts fewer packages than its page. A group says what the medicines are mainly used for. It never says that one can replace another, or that a medicine is available."""
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from medicine_map import owners
from research import strength_signature
from substances import form_key, link, packs_of, read_pages
from triage import market_state

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data/word-groups.json'
KNOWN = ROOT / 'data/word-groups-known.json'
V = 2
META_KEYS = ('snapshot_date', 'generated_at')
# An entry of the known products: the name and strength, the form, and the kind of packages that count when it is only one, by the names of SUPPLY in build.py.
ENTRY = re.compile(r'(.*?)(?: \[([^][]+)\])?(?: \((prescription|self-care)\))?')
# What a row says about them, in Finnish and English: when every package that it counts is of that kind or it names the product, and when it also counts other packages.
MARK_TEXTS = {'prescription': (('vain reseptipakkaukset', 'prescription packages only'), ('osasta valmisteita vain reseptipakkaukset', 'prescription packages only for some products')),
              'self-care': (('vain itsehoitopakkaukset', 'self-care packages only'), ('osasta valmisteita vain itsehoitopakkaukset', 'self-care packages only for some products'))}
# The words of ptWordOthers in site/i18n.js, for a row that says both.
OTHERS = ('{} ym.', '{} and others')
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


def entry_of(p):
    """A package as an entry of the known products: its name and strength, and its form when the register tells it."""
    return f'{product(p)} [{p["form"]}]' if p.get('form') else product(p)


def entries_of(p, names):
    """The entries of the known products with the name and strength of a package, in any form, as (form, kind of packages). Capitals and spaces in the name do not matter, and the strength
    is compared as everywhere else (strength_signature): the page writes the most common spelling of a strength, so the spelling of a product can change when another package comes or goes."""
    name = f'{" ".join(p["name"].split())} '.casefold()
    found = ((entry, *ENTRY.fullmatch(entry).groups()) for entry in names if entry.casefold().startswith(name.rstrip()))
    return [(form or '', kind or '') for _, x, form, kind in found if f'{x} '.casefold().startswith(name) and strength_signature(x[len(name):]) == strength_signature(p['strength'])]


def counts_as(p, names):
    """Which packages of a product count, by its entry among the known products: 'prescription' or 'self-care' when the entry ends with one, '' for all, None when the product is not known in
    the form of the package (form_key in substances.py), or when its entries do not agree."""
    found = {kind for form, kind in entries_of(p, names) if form_key(form) == form_key(p.get('form') or '')}
    return found.pop() if len(found) == 1 else None


def marks_of(p, names):
    """The kinds of packages that count for the product of a package: of its form, or of every form when it is not known in its own."""
    kind = counts_as(p, names)
    return {kind for _, kind in entries_of(p, names)} if kind is None else {kind}


def is_known(p, names):
    """Is the package one of the known products?"""
    return counts_as(p, names) is not None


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
            read = [ENTRY.fullmatch(name).groups() for name in names]
            plain = [f'{name} [{form}]' if form else name for name, form, _ in read]
            # A mistyped mark would be read as a part of the strength.
            out += [f'{g["id"]}: {name} ends with an unknown mark' for name in plain if re.search(r'\([^()\d]*\)$', name)]
            out += [f'{g["id"]}: {name} has a form that cannot be read' for name, _, _ in read if '[' in name or ']' in name]
            out += [f'{g["id"]}: {entry} is known and left out' for entry, (name, form, _) in zip(plain, read) if of_product(name, left_out(code, g, own_use), form or '')]
            out += [f'{g["id"]}: {name} is written twice' for name in sorted({n for n in plain if plain.count(n) > 1})]
            # Other spellings of a name or a form are the same product (counts_as), which cannot count in two ways.
            kinds = {}
            for entry, (name, form, kind) in zip(plain, read):
                kinds.setdefault((' '.join(name.split()).casefold(), form_key(form or '')), set()).add((entry, kind))
            out += [f'{g["id"]}: {name} has entries that do not agree' for (name, _), found in kinds.items() if min(len(set(x)) for x in zip(*found)) > 1]
    return out


def label_of(only, packs, rest):
    """What stands in brackets after a medicine of which the group has some products only, and the mark after it: the one product, their strengths when there are one or two that
    no package of the `rest` has, up to three products, or the most common name "and others": the name alone when no package with it is in the `rest`."""
    if len(only) == 1:
        return only[0], []
    strengths, names = {p['strength'] for p in packs}, [name for name in only if any(of_product(product(p), [name], p['form']) for p in packs)]
    if len(strengths) < 3 and all(re.fullmatch(r'[\d.]+ mg', s) for s in strengths) and not strengths & {p['strength'] for p in rest}:
        return ', '.join(sorted(strengths, key=lambda s: float(s.split()[0]))), []
    if len(names) < 4 or not rest:
        return ', '.join(names) if len(names) < 4 else '', []
    # The packages are counted by their name, because one name can have several entries ("Burana 600 mg", "Burana 800 mg").
    called = Counter(p['name'] for p in packs)
    top = min(called, key=lambda n: (-called[n], n))
    count = Counter(name for name in names for p in packs if p['name'] == top and of_product(product(p), [name], p['form']))
    # Of as many packages, a strength in mg goes before that of a liquid.
    most = min(count, key=lambda n: (-count[n], not n.endswith(' mg'), n))
    return '', [[*[top if len(count) > 1 and top not in {p['name'] for p in rest} else most] * 2, 1]]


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


def register_packages(register_packs, day, listed=()):
    """{code: packages} of every package of the register (`packs` of build.register for `day`), on the market or not: `on` when its number, or an earlier one, is in `listed`. An earlier number
    that belongs to another package is not one of its own (medicine_map.owners, as on the medicine pages). `market` is that of the number (triage.market_state), or when the number is on the
    market that of the record of the product: a number can have an old product and the one of today."""
    out, owner = {}, owners(register_packs)
    for vnr, pack in register_packs.items():
        old = sorted(v for v in pack['old'] if owner.get(v, vnr) == vnr)
        states = [market_state([record], day) for record in pack.get('records', ())] if pack['market'] == 'yes' else []
        if len(states) != len(pack['products']):
            states = [pack['market']] * len(pack['products'])
        for x, state in zip(pack['products'], states):
            out.setdefault(x['atc'], []).append({'vnr': vnr, 'old': old, 'name': x['name'], 'strength': x['strength'], 'form': x['form'], 'on': not {vnr, *old}.isdisjoint(listed), 'market': state})
    return out


def without_packages(groups, own_use, pages, register):
    """(the entries that are off the market, those of which the register does not say so, those that are not in the register) of the hand-written groups: the codes of `codes` and `not` and
    the products of `only`, `without` and `own_use` that have no package on the medicine pages, as (code, product), with '' for a code. `register` is {code: packages} (register_packages).
    An entry is off the market when the register says so of all its packages there; it need not say that they were on it before. An entry of the first two kinds does no harm, and is right again when the product has a package on a page; one of
    the third is misspelled or has another code."""
    named = {(c, '') for g in groups for c in (*g['codes'], *g.get('not', ()))} | {(c, name) for c, products in own_use.items() for name in products}
    named |= {(c, name) for g in groups for x in ('only', 'without') for c, names in g.get(x, {}).items() for name in names}
    def found(entry, packages):
        code, name = entry
        return [p for p in packages.get(code, ()) if of_product(product(p), [name], p['form'])] if name else [p for c, every in packages.items() if c.startswith(code) for p in every]
    on_pages, kinds = {code: strengths_of(page) for code, page in pages.items()}, ([], [], [])
    for entry in sorted(named):
        if not found(entry, on_pages):
            there = found(entry, register)
            kinds[2 if not there else 0 if all(p['market'] == 'no' for p in there) else 1].append(entry)
    return kinds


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


def add_marks(notes, medicines):
    """Write in the brackets of a row that only the prescription packages, or only the self-care packages, count for all or some of its products. `notes`: {place: [Finnish, English]}. It is added to
    what the eighth item already says (label_of, tell_apart)."""
    for i, note in notes.items():
        *said, others = medicines[i][7] if len(medicines[i]) > 7 else ('', '', 0)
        medicines[i][7:] = [[*(('; ' if ': ' in more else ', ').join(x for x in (form.format(text) if others else text, more) if x) for form, text, more in zip(OTHERS, said, note)), 0]]


def texts_of(kind, marked, packs, supply):
    """What a row says about the products of which only this kind of packages counts (`marked`, of all its `packs`), in Finnish and English. When other packages count too, it names the product if it is one."""
    if all(supply.get(p['vnr']) == kind for p in packs):
        return MARK_TEXTS[kind][0]
    names = {p['name'] for p in marked}
    if names & {p['name'] for p in packs if p not in marked}:
        names = {product(p) for p in marked}
    return tuple(f'{min(names)}: {text}' for text in MARK_TEXTS[kind][0]) if len(names) == 1 else MARK_TEXTS[kind][1]


def limits_of(names):
    """{place: [how many products count, how many are left out, how many packages are left out]} of `names`, so that the page notices an entry that is missing or has lost a part
    (wordLimits in site/words.js): it would show medicines that are not approved for the illness."""
    return {i: [len(part) for part in [*parts, []][:3]] for i, parts in names.items()}


def build(groups, pages, meta, own_use={}, not_names=(), known=None, new=None, supply={}, left={}):
    """The document of site/words.json. A medicine is a page with a package on the market: [code, Finnish name, English name, trade name in brackets,
    1 when the English name is missing, 2 when the Finnish one is, packages on the shortage list, packages, and what tells it from a medicine with the same name
    in its group (tell_apart) or the most common product when the group has only some, more than three (label_of), and which packages count (add_marks)]. `names` has the products of a medicine of which the group has some only: {place: [the products, or none for all, [the products left out], and the numbers of the packages
    that are not known or do not count (a third list, only when there are some)]}. `limits` has the size of each of these entries (limits_of).
    With `known`, the products that are not in that list are left out, and added to the list `new` as (group, code, entry_of the product). `supply` ({number: 'prescription' or 'self-care'}) tells
    the packages of a product with a mark apart; one without a status does not count for it, and does not wait for a check either. `left` ({code: packages}) has the packages
    of the register, of which those without a page count here; `on` when the package is on the shortage list now. A group without medicines is left out. `not_names` are everyday words without a group for which the search guesses no similar names (medicines for cancer, a poisoning)."""
    medicines, place, names, notes, out = [], {}, {}, {}, []
    for group in groups:
        rows = []
        for code in sorted(pages):
            if not belongs(code, group):
                continue
            only, without = tuple(group.get('only', {}).get(code, ())), tuple(left_out(code, group, own_use))
            every = strengths_of(pages[code])
            packs = [p for p in every if (not only or of_product(product(p), only, p['form'])) and not of_product(product(p), without, p['form'])]
            # Left out by their numbers, not by a text: the shortage list can write the strength of a package in another way than its page.
            waiting, note = (), ()
            if known is not None and not group.get('kind'):
                kinds = [(p, counts_as(p, known.get(group['id'], {}).get(code, ()))) for p in packs]
                unknown = [p for p, kind in kinds if kind is None]
                other = [p for p, kind in kinds if kind and supply.get(p['vnr']) != kind]
                # A package without a page has left the market, and can still be on the shortage list: then it waits for a check like one with a page. In the earlier rows of the list its
                # product need not be known in its form.
                paged = {p['vnr'] for p in every}
                unknown += [p for p in left.get(code, ()) if p.get('on') and p['vnr'] not in paged and (not only or of_product(product(p), only, p['form']))
                            and not of_product(product(p), without, p['form']) and counts_as(p, known.get(group['id'], {}).get(code, ())) is None]
                gone = [p for p in left.get(code, ()) if p['vnr'] not in paged and (marks := marks_of(p, known.get(group['id'], {}).get(code, ()))) and not marks & {'', supply.get(p['vnr'])}]
                waiting = tuple(sorted({v for p in unknown + other + gone for v in (p['vnr'], *p.get('old', ()))}))
                packs = [p for p in packs if p not in unknown and p not in other]
                if other:
                    note = tuple(', '.join(x) for x in zip(*(texts_of(kind, [p for p, k in kinds if k == kind and p in packs], packs, supply) for kind in sorted({k for p, k in kinds if k and p in packs}))))
                if new is not None:
                    new += [(group['id'], code, name) for name in sorted({entry_of(p) for p in unknown})]
            if not packs:
                continue
            key_of = (code, only, without, waiting, note)
            if key_of not in place:
                page, i = pages[code], len(medicines)
                label, mark = label_of(only, packs, [p for p in every if p not in packs]) if only else (page['brand'], [])
                medicines.append([code, page['fi'], page['en'], label, 1 if page['finnish'] else 2 if page['english'] else 0,
                                  sum('on' in p for p in packs), len(packs), *mark])
                place[key_of] = i
                if only or without or waiting:
                    names[str(i)] = [list(only), list(without), *([list(waiting)] if waiting else [])]
                if note:
                    notes[i] = note
            rows.append(place[key_of])
        if rows:
            tell_apart(rows, medicines, pages)
            out.append({'id': group['id'], 'fi': group['fi']['title'], 'en': group['en']['title'], 'fi_words': group['fi']['words'],
                        'en_words': group['en']['words'], 'rows': rows})
    add_marks(notes, medicines)
    return dict({'v': V}, **{k: meta[k] for k in META_KEYS}, medicines=medicines, names=names, limits=limits_of(names), not_names=list(not_names), groups=out)


def publish_words(site, meta, codes, supply={}, left={}):
    """Write site/words.json from the medicine pages just written (their `codes`), or nothing when they are missing or the groups have a fault (a warning is printed; the
    search then answers names only). `supply`: the prescription status of the packages, `left`: every package of the register
    (`register_packages`), of which `build` counts those without a page. Prints the entries of the groups that have left the market (`without_packages`). Never raises; an old file is removed first."""
    out = Path(site) / 'words.json'
    try:
        out.unlink(missing_ok=True)
        source = json.loads(SOURCE.read_text(encoding='utf-8'))
        groups, own_use, not_names = source['groups'], source['own_use'], source['not_names']
        known, new = json.loads(KNOWN.read_text(encoding='utf-8')), []
        pages = read_pages(site, meta, codes)
        why = faults(groups, own_use) if pages else ['no medicine pages']
        if not why:
            doc = build(groups, pages, meta, own_use, not_names, known, new, supply, left)
            gone, unsettled, _ = without_packages(groups, own_use, pages, left)
            untold = sum(not supply.get(p['vnr']) for page in pages.values() for p in packs_of(page))
            temp = out.with_suffix('.tmp')
            temp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            temp.replace(out)
    except Exception as error:
        why = [f'{type(error).__name__}: {error}']
    if why:
        print(f'::warning::Search with everyday words not built ({ascii("; ".join(why[:5]))})')
    else:
        if untold:
            print(f'::warning::{untold} packages have no prescription status: they do not count for a use of only the prescription or only the self-care packages of a product')
        print(f'everyday words: {len(doc["groups"])} groups, {sum(len(g["fi_words"]) + len(g["en_words"]) for g in doc["groups"])} words, {len(doc["medicines"])} medicines')
        for entries, text in ((gone, 'off the market by the register'), (unsettled, 'on no medicine page, although the register does not say that they are off the market')):
            if entries:     # No `::warning::`: that is for what the site leaves out (checks/altered.py), and such an entry leaves nothing out.
                print(f'In data/word-groups.json, and {text}: {len(entries)} ({ascii("; ".join(" ".join(x).strip() for x in entries[:20]))})')
        if new:
            print(f'::warning::Left out of the groups for an illness until checked against section 4.1: {len(new)} ({ascii("; ".join(" ".join((group, code, ENTRY.fullmatch(entry)[1])) for group, code, entry in new[:5]))}). `python scripts/word_groups.py` lists all with their form')
    return why


def waiting_products(site=ROOT / 'site', register_file=ROOT / 'data/source/register.xml'):
    """The products that the last build left out of the groups for an illness until they are checked, as (group, code, entry for data/word-groups-known.json), or None without a build. The same as the build warns of: also those
    of a package on the shortage list that has no page, which only the register has."""
    from build import helsinki_today, register
    shards = [json.loads(path.read_text(encoding='utf-8')) for path in sorted((Path(site) / 'a').glob('*.json'))]
    if not shards:
        return None
    source, known, new, packs = json.loads(SOURCE.read_text(encoding='utf-8')), json.loads(KNOWN.read_text(encoding='utf-8')), [], {}
    listed = {e['NordicArticleNumber'] for e in json.loads((Path(site) / 'current.json').read_text(encoding='utf-8'))['events']}
    # What waits does not depend on the market state, so nor on the day for which the register is read.
    day = helsinki_today()
    register(register_file, set(), packs=packs, day=day)
    build(source['groups'], {code: page for shard in shards for code, page in shard['pages'].items()}, shards[0], source['own_use'], (), known, new, left=register_packages(packs, day, listed))
    return new


if __name__ == '__main__':
    # What waits for a check, one product on a line: group, code and entry. With --json, their number and the first 200, for scripts/waiting_alert.py.
    found = waiting_products()
    if found is None:
        raise SystemExit('Build the site first.')
    print(json.dumps({'count': len(found), 'rows': found[:200]}) if '--json' in sys.argv else '\n'.join('\t'.join(x) for x in found) or 'Every product of the groups for an illness is known.')
