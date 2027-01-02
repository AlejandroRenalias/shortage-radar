"""The data of the medicine page (site/substance.html?atc=<code>): every package with one active substance, by form and strength.

One page is one ATC code, as on the medicine map (medicine_map.py), with the same packages: those for people that the register has on the market, and
those on the shortage list now. A package without one ATC code has no page. Added to them are the packages that left the market in the last GONE_DAYS
days, so that the page of a medicine whose last package left does not disappear: it says when that was. leaving.exit_state decides who leaves and who left.

A package that cannot be placed is counted and never guessed: `unclear` has those whose register records do not tell whether they are on the market, and those
on the market without a package number, because the list has only numbers. `unnumbered` has those without a number that left.

Each package is on one row: the form and the strength of the register, and the days it was on the list (the runs of the map). Packages are together only
because the register gives them the same form (`form_key`) and the same strength (research.strength_signature). That says nothing about which package can
replace another. Only the substitution group of the register does, and the page uses it for one thing: the day since which no other interchangeable package
is outside the list (triage.none_left_since), for a group that has none (`impact` of current.json).

An ATC code can be of several medicines ("timolol, combinations"). Then the first form of each one names it (`of`), and packages of different ones never share a row.

`ends` is the day on which the last of these packages leaves, given only when every one of them has a date and no other register package that shares the
substance can be on the market after it (leaving.others_stay).

`split` is whether the tablet can be split (splitting.splitting); a package without it is not a tablet.

`was` has the earlier estimated ends of an ongoing shortage (`moved_ends`), counted over the days of the lines.

The page reads `a/<first three characters of the code>.json`. The files are checked against the published current.json, read back from disk; any difference
withholds them all, and the search then has no links to them. The build never fails because of this module.
"""
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from form_names import english_form
from leaving import NAME_WORDS, by_substance, codes_of, exit_state, names_of, one_name, others_stay, remains, same_names
from medicine_map import META_KEYS, STATUS, before_comma, code_english, english_name, one, owners, register_names, runs, states_by_pack, substance_names, words_of
from research import recent_run, strength_signature
from splitting import splitting
from triage import counting, exit_date, market_state, one_per_vnr, records_that_count

V = 1
GONE_DAYS = 365
# The register gave this one date of leaving to many old packages at once, so it is not the day on which one left.
CLEAN_UP = '2020-10-06'
# The first day a package that was never on the list could be followed (My medicines).
FOLLOWED_FROM = '2026-12-23'
MIN_CODES = 500
SAME_START = 5
# A heading names this many substances in this many characters; above it, a section has the trade names.
MOST_NAMES = 4
MOST_LETTERS = 80
# Names of ATC codes that name no medicine.
CLASS_NAMES = {'yhdistelmävalmisteet', 'muut'}
TITLE_NAMES = 3
# A substance with this word is not the one without it ("Turoctocog alfa pegol").
OWN_WORD = 'pegol'


def shard_name(code):
    return code[:3]


def packs_of(page):
    return [p for f in page['forms'] for s in f['strengths'] for p in s['packs']]


def largest(codes, pages):
    """The page with the most packages, of some codes."""
    return min(codes, key=lambda code: (-len(packs_of(pages[code])), code))


def clean(text):
    return ' '.join(text.split())


def brand(names, substances):
    """The words that all trade names start with ("Levemir" for "Levemir Flexpen" and "Levemir Penfill"), '' when they share none."""
    shared = []
    for words in zip(*(name.split() for name in sorted(names))):
        if len({w.casefold() for w in words}) > 1:
            break
        shared.append(words[0])
    text = ' '.join(shared)
    # A trade name that is the substance itself ("Deflazacort XGX Pharma") adds nothing to the heading.
    return '' if any(text.casefold().startswith(s.casefold()[:SAME_START]) for s in substances if s) else text


def strength_order(text):
    """Smaller strengths first, by the numbers of the text; a text without numbers last."""
    signature = strength_signature(text)
    return (not (signature and signature[1]), signature[1] if signature else (), text)


def substance_key(substance):
    """The words of one substance without salt words, in any order: "Insulin human" and "Human insulin" are one."""
    return frozenset(one_name(substance).split())


def medicines(pack):
    """What a package is a medicine of: one set of substance keys for each of its products that names any."""
    return {frozenset(map(substance_key, p['substances'])) for p in pack['products'] if p['substances']}


def alike(name, names):
    """Whether one of the names is of the same substance as `name` (leaving.same_names). Of two long descriptions ("Pneumococcal polysaccharide serotype 1 conjugated to CRM197") only the same is."""
    long = len(name.split()) > NAME_WORDS
    return any(name == other or not (long and len(other.split()) > NAME_WORDS) and (OWN_WORD in name) == (OWN_WORD in other) and same_names(name, [other]) for other in names)


def medicine_groups(packs):
    """The packages ({number: pack}) of one code by medicine, the largest group first. Two packages are of one medicine when the register has them in one substitution group, or when each
    substance of one is alike one of the other, so a salt does not make another medicine."""
    named = {}
    for vnr, pack in packs.items():
        names = frozenset(one_name(before_comma(s)) for p in pack['products'] for s in p['substances'])
        named.setdefault((names, one(p['group'] for p in pack['products'])), []).append(vnr)
    groups = []
    for (names, group), vnrs in named.items():
        same = lambda other, theirs: group and group == theirs or bool(names) == bool(other) and all(alike(x, other) for x in names) and all(alike(x, names) for x in other)
        joined = [g for g in groups if any(same(*key) for key in g[0])]
        groups = [g for g in groups if g not in joined] + [([(names, group), *(key for g in joined for key in g[0])], [*vnrs, *(v for g in joined for v in g[1])])]
    return sorted((sorted(vnrs) for _, vnrs in groups), key=lambda vnrs: (-len(vnrs), vnrs))


def short_names(packs):
    """{the substances of each product, in words}, '' in it when a text is too long or missing."""
    names = register_names({tuple(p['substances']) for pack in packs for p in pack['products']}, most=MOST_NAMES)
    return {name if len(name) <= MOST_LETTERS else '' for name in names}


def trade_names(names):
    """The first words of the trade names, at most TITLE_NAMES of them."""
    first = sorted({name.split()[0] for name in names}, key=str.casefold)
    return ', '.join(first[:TITLE_NAMES]) + (' …' if len(first) > TITLE_NAMES else '')


def group_names(groups, packs, names):
    """What tells the medicines of one code apart: their substances, or the trade names where these are too many or the same for two of them."""
    texts = []
    for group in groups:
        found = short_names(packs[v] for v in group)
        text = '' if '' in found else english_name(found) or min(found, key=lambda n: (n.isupper(), len(n), n))
        texts.append(text.capitalize() if text.isupper() else text)
    for other in (lambda group: brand({names[v] for v in group}, ()) or trade_names(names[v] for v in group), lambda group: ', '.join(sorted({names[v] for v in group}, key=str.casefold))):
        texts = [other(group) if not text or texts.count(text) > 1 else text for text, group in zip(texts, groups)]
    return texts


def moved_ends(notice, first):
    """The earlier estimated ends of a notice, the oldest first: one for each move that was seen after `first`, the first day of the lines. A move seen on that day was somewhere in the gap
    before it."""
    changes = []
    for change in notice.get('end_changes', []):
        if change['date'] and (not changes or change['date'] != changes[-1]['date']):
            changes.append(change)
    return [before['date'] for before, after in zip(changes, changes[1:]) if after['seen'] > first]


def build_pages(snapshots, register_packs, notices, known, since, day):
    """(the days of the lines, {ATC code: page}). `notices`: the current notices as current.json has them; `known`: numbers that have a package page; `since`:
    triage.none_left_since; `day`: the day the register is read for."""
    captures = recent_run(snapshots)
    owner, earlier = owners(register_packs), {}
    for number in sorted(owner):
        if number != owner[number]:
            earlier.setdefault(owner[number], []).append(number)
    states, _ = states_by_pack(captures, owner)
    now = {}
    for e in one_per_vnr(notices):
        vnr = owner.get(e['NordicArticleNumber'])
        if vnr and (vnr not in now or (e['Valid'] == 'K') > (now[vnr]['Valid'] == 'K')):
            now[vnr] = e
    none_left = {e['substitution_group'] for e in notices if e.get('impact') == 'no_alternative' and e.get('substitution_group')}
    old = (date.fromisoformat(day) - timedelta(days=GONE_DAYS)).isoformat()
    found, gone, unclear, unclear_of, unnumbered, leaves, has_left = {}, {}, Counter(), {}, Counter(), {}, set()
    for vnr, pack in register_packs.items():
        products = pack['products']
        if not products or not all(p['human'] for p in products):
            continue
        code = one(p['atc'] for p in products)
        if not code:
            continue
        state, on = exit_state(pack, day)
        if vnr in now or not vnr.startswith('#') and pack['market'] == 'yes':
            found.setdefault(code, []).append(vnr)
            leaves[vnr] = on if state else ''
            if state == 'left':
                has_left.add(vnr)
        elif state == 'left':
            if on > old:
                if vnr.startswith('#'):
                    unnumbered[code] += 1
                else:
                    gone.setdefault(code, []).append(vnr)
        elif pack['market'] != 'no':
            unclear[code] += 1
            form = form_of(pack, day)
            unclear_of.setdefault(code, Counter())[' / '.join(sorted({clean(p['name']) for p in products})), form, english_form(form), words_of(pack, day)[1]] += 1
    index = by_substance(register_packs)
    pages, medicines_of, groups_of = {}, {}, {}
    words = {x[0]: x[1:3] for x in substance_names((code, register_packs[vnr]['products']) for packs in (found, gone) for code, vnrs in packs.items() for vnr in vnrs)}
    for code in sorted(found.keys() | gone.keys()):
        here, left = found.get(code, []), gone.get(code, [])
        packs = {vnr: register_packs[vnr] for vnr in here + left}
        names = {vnr: words_of(register_packs[vnr], day)[0] for vnr in here + left}

        def row(vnr):
            pack, notice = register_packs[vnr], now.get(vnr)
            label = words_of(pack, day)[2]
            out = {'vnr': vnr, 'name': names[vnr], 'label': list(label), 'runs': runs(states.get(vnr, []))}
            split = splitting(pack, day)
            if split is not None and vnr not in left:
                out['split'] = split
            if vnr in earlier:
                out['old'] = earlier[vnr]
            if vnr in known:
                out['page'] = 1
            if notice:
                out['on'], out['start'], out['end'] = STATUS[notice['Valid']], notice.get('UnavailableFrom') or '', notice.get('EndingDate') or ''
                was = moved_ends(notice, captures[0][0]) if out['on'] == 1 and out['end'] else []
                if was:
                    out['was'] = was
            gone_on = exit_date(pack['records']) if vnr in left else leaves[vnr]
            if gone_on:
                out['leaves'] = gone_on
            # It is still on the list.
            if vnr in has_left:
                out['left'] = 1
            group = one(p['group'] for p in counting(pack, day))
            if notice and notice.get('impact') == 'no_alternative' and group == notice.get('substitution_group') and group in none_left:
                out['alone'] = since.get(group, '')
            return out

        groups = groups_of[code] = medicine_groups({vnr: packs[vnr] for vnr in here})
        page = dict(heading(words[code][0], packs, names, code), forms=[])
        # "Hydrokortisoni" can be the Finnish name of a code whose packages have a second substance.
        shown = len(groups) > 1 or ' + ' in page['en'] and not any(x in page['fi'].casefold() for x in (' ja ', ' + ', ',', 'yhdistelm', 'sekä'))
        for group, text in zip(groups, group_names(groups, packs, names)):
            forms = forms_of(group, register_packs, now, names, row, day)
            if shown:
                forms[0]['of'] = text
            page['forms'] += forms
        if left:
            page['gone'] = [row(v) for v in sorted(left, key=lambda v: (exit_date(register_packs[v]['records']), names[v].casefold(), v))]
        for key, count in (('unclear', unclear), ('unnumbered', unnumbered)):
            if count[code]:
                page[key] = count[code]
        # Their names, forms and strengths ('' when not known), so that a box can say it too (boxes.py): [name, form in Finnish, in English, strength, how many].
        if unclear[code]:
            # The strength is written as on the page ("1 g" for "1000 mg"), else a box of that strength would not find the package.
            written = {(form_key(f['fi']), strength_signature(s['strength'])): s['strength'] for f in page['forms'] for s in f['strengths']}
            spelled = {signature: strength for (_, signature), strength in written.items()}
            rows = Counter()
            for (name, form, english, strength), n in unclear_of[code].items():
                signature = strength_signature(strength)
                rows[name, form, english, strength and written.get((form_key(form), signature), spelled.get(signature, strength))] += n
            page['unclear_of'] = [[*key, n] for key, n in sorted(rows.items())]
        # The end of the medicine: every package has a date, and no other package with the substance is on the market after the last one.
        if all(leaves[v] for v in here) and not unclear[code]:
            last = max(leaves[v] for v in here) if here else max(exit_date(register_packs[v]['records']) for v in left)
            if not any(others_stay(index, register_packs[v], last) for v in here + left):
                page['ends'] = last
        pages[code] = page
        medicines_of[code] = set().union(*(medicines(register_packs[v]) for v in here + left))
    clear_brands(pages, medicines_of)
    def same_medicine(code, other):
        """The numbers of the packages on the page `other` that are of a medicine of the page `code`: a code can hold several ("Electrolytes")."""
        groups = groups_of[other]
        return {v for group in groups if len(groups) == 1 or any(medicines(register_packs[v]) & medicines_of[code] for v in group) for v in group}
    # The other pages with a medicine of this one: a gel has another code than a tablet.
    same = {}
    for code, found_ in medicines_of.items():
        for medicine in found_:
            same.setdefault(medicine, set()).add(code)
    for code, page in pages.items():
        others = set().union(*(same[m] for m in medicines_of[code])) - {code}
        if others:
            brands = Counter(pages[other]['brand'] for other in others)
            page['also'] = [link(other, pages[other], brands[pages[other]['brand']] == 1, same_medicine(code, other)) for other in sorted(others, key=lambda c: (-len(packs_of(pages[c])), c))]
    return [d for d, _ in captures], pages


def heading(finnish, packs, names, code=''):
    """The names of a page. A code whose packages share no English name has its name from `code_english`. `finnish` is 1 without that: the Finnish name of the code then stands in both languages. `english` is 1 when the register has
    no Finnish name. A code that names no medicine ("yhdistelmävalmisteet") gets the English name, or the first trade names."""
    english = short_names(packs.values())
    en = '' if '' in english else english_name(english)
    fi = finnish.lower() if finnish.isupper() else finnish
    named = en
    if fi.casefold() in CLASS_NAMES:
        fi = en = en or trade_names(names.values())
    en = en or code_english(code, fi)
    return {'fi': fi, 'en': en or fi, 'finnish': int(not en), 'english': int(fi == named and fi[:1].isupper()), 'brand': brand({names[v] for v in packs}, (fi, *(part for name in english | {en} for part in name.split(' + '))))}


def form_key(form):
    """The same for two spellings of one form ("injektio/infuusioneste, liuos", "injektio-/infuusioneste, liuos"): those with one English name, else the same text."""
    return (english_form(form) or form).casefold()


def form_of(pack, day, notices=()):
    """The form of a package as the register writes it, '' when it is missing or not settled. When its records differ, those that count (triage.counting)
    have to agree. With none on the market the form is that of its `notices`, which have the record whose market dates apply (`register` of build.py)."""
    settled = lambda forms: min(forms) if len({form_key(f) for f in forms}) == 1 else ''
    products, told = pack.get('products', []), {clean(e.get('form') or '') for e in notices}
    written = {clean(p['form']) for p in products} or told
    if len(written) == 1:
        return min(written)
    if any(market_state([record], day) == 'yes' for record in pack.get('records', [])):
        return settled({clean(p['form']) for p in counting(pack, day)})
    return settled(told & written) or settled(written)


def look_of(name, strength, size, form):
    """What a row or a card shows of a package without its number: two with the same look need the number. `size`: {'fi': the pack size}, `form`: [Finnish, English]."""
    return clean(name or '').casefold(), strength_signature(strength or ''), (size or {}).get('fi', ''), (form[1] or form[0]).casefold()


def tell_apart(rows):
    """The rows of removed.json (with `form_names`), with the number asked for on those that look the same. For follow_forms a package and its earlier numbers are one, but here each number has a row."""
    look = lambda e: look_of(e.get('name'), e.get('strength'), e.get('pack_label'), e['form_names'])
    seen = Counter(look(e) for e in rows if 'form_names' in e)
    return [dict(e, form_names=[*e['form_names'][:2], 1]) if 'form_names' in e and seen[look(e)] > 1 else e for e in rows]


def forms_of(vnrs, register_packs, now, names, row, day):
    """The sections of some packages: one for each form, the largest first, with a row for each strength."""
    forms = {}
    for vnr in vnrs:
        form, strength = form_of(register_packs[vnr], day, [now[vnr]] if vnr in now else []), words_of(register_packs[vnr], day)[1]
        forms.setdefault(form_key(form), {}).setdefault(strength_signature(strength), []).append((form, strength, vnr))
    spelling = lambda values: min(Counter(values).items(), key=lambda x: (-x[1], x[0]))[0]
    out = []
    for of_strength in sorted(forms.values(), key=lambda x: (-sum(map(len, x.values())), min(f for rows in x.values() for f, _, _ in rows).casefold())):
        form = spelling(f for rows in of_strength.values() for f, _, _ in rows)
        strengths = [{'strength': spelling(s for _, s, _ in rows), 'packs': [row(v) for v in sorted((v for _, _, v in rows), key=lambda v: (v not in now, names[v].casefold(), v))]}
                     for rows in of_strength.values()]
        out.append({'fi': form, 'en': english_form(form), 'strengths': sorted(strengths, key=lambda s: strength_order(s['strength']))})
    return out


def clear_brands(pages, medicines_of):
    """Takes away a trade name that packages of other medicines have too ("Oftan", "Alutard SQ"): it does not name this one."""
    starts = {}
    for code, page in pages.items():
        for name in {p['name'].casefold() for p in packs_of(page) + page.get('gone', [])}:
            parts = name.split()
            for n in range(1, len(parts) + 1):
                starts.setdefault(' '.join(parts[:n]), set()).add(code)
    for code, page in pages.items():
        if page['brand'] and any(not medicines_of[other] & medicines_of[code] for other in starts[page['brand'].casefold()] - {code}):
            page['brand'] = ''


def link(code, page, enough=True, only=None):
    """What tells one page of a substance from another: its trade name when that is `enough`, else the most common form of its packages (of the numbers `only`) with their strengths."""
    count = lambda packs: sum(only is None or p['vnr'] in only for p in packs)
    forms = [(form, strengths) for form in page['forms'] if (strengths := [(s['strength'], n) for s in form['strengths'] if (n := count(s['packs']))])]
    if page['brand'] and enough or not forms:
        return {'atc': code, 'brand': page['brand'], 'form': {'fi': '', 'en': ''}, 'strengths': []}
    form, strengths = max(forms, key=lambda x: sum(n for _, n in x[1]))
    return {'atc': code, 'brand': page['brand'], 'form': {'fi': form['fi'], 'en': form['en']}, 'strengths': [strength for strength, _ in strengths if strength]}


def titles_of(page):
    """The titles of a page, in Finnish and in English."""
    return {clean(page[key]) for key in ('fi', 'en') if page[key]}


def search_codes(pages, register_packs):
    """{'codes': all, 'names': {trade name: code}, 'substances': {substance name: code}, 'packages': {number: code}}: the page that a name (in lower case) or a package opens.
    A name of several pages opens the largest one, which has links to the others. A substance opens a page where it is alone; a name that is only in combinations opens a
    page when that is the only one. A package has its page under its earlier numbers too. `titles` has the titles of the
    pages in Finnish and English, which open them as a substance name does."""
    trade, alone, mixed, spelled, titled = {}, {}, {}, {}, {}
    for code, page in pages.items():
        for title in titles_of(page):
            titled.setdefault(title.casefold(), set()).add(code)
        for p in packs_of(page) + page.get('gone', []):
            for product in register_packs[p['vnr']]['products']:
                trade.setdefault(clean(product['name']).casefold(), set()).add(code)
                keys = {substance_key(s) for s in product['substances']}
                for s in product['substances']:
                    spelled[clean(s).casefold()] = substance_key(s)
                    (alone if len(keys) == 1 else mixed).setdefault(substance_key(s), set()).add(code)
    substances = {}
    for name, key in spelled.items():
        if key in alone:
            substances[name] = largest(alone[key], pages)
        elif len(mixed[key]) == 1:
            substances[name] = min(mixed[key])
    for title, codes in titled.items():
        substances.setdefault(title, largest(codes, pages))
    packages = {p['vnr']: code for code, page in pages.items() for p in packs_of(page) + page.get('gone', [])}
    packages.update({number: packages[vnr] for number, vnr in owners(register_packs).items() if vnr in packages})
    return {'codes': sorted(pages), 'names': {name: largest(codes, pages) for name, codes in trade.items()}, 'substances': substances, 'packages': packages,
            'titles': sorted({title for page in pages.values() for title in titles_of(page)})}


def leaving_names(register_packs, day):
    """{trade name in lower case: date} of the names of which every package that is on the market leaves it by the register, with the last of the dates. A package of which the
    register does not settle the date, or the market mark, stays: its name is not here."""
    dates = {}
    for pack in register_packs.values():
        state, gone = exit_state(pack, day)
        if state == 'leaves' or pack['market'] != 'no':
            for name in {clean(product['name']).casefold() for product in (counting(pack, day) if pack['market'] == 'yes' else pack['products'])}:
                dates.setdefault(name, []).append(gone if state == 'leaves' else '')
    return {name: max(found) for name, found in dates.items() if all(found)}


def strengths_now(register_packs, pages, day):
    """{trade name in lower case: the strengths that its packages have now, as the register writes them}, for the names that have a package on a page. A package counts when it is on a page or when
    the register does not say that it is off the market; of its records, those that count (triage.counting). Every other strength of the name is only on old products (`names_old` of build.name_index)."""
    shown = {p['vnr'] for page in pages.values() for p in packs_of(page)}
    out, on_page = {}, set()
    for vnr, pack in register_packs.items():
        if vnr in shown or pack['market'] != 'no':
            for product in counting(pack, day):
                name = clean(product['name']).casefold()
                out.setdefault(name, set()).add(clean(product['strength']))
                if vnr in shown:
                    on_page.add(name)
    return {name: found for name, found in out.items() if name in on_page}


def gone_names(register_packs, day, withdrawn=()):
    """({trade name in lower case: date}, {substance name: date}) of the names of which the register has no package on the market. The date is the last on which a package of
    the name left, and '' when none was ever on the market or the register does not settle it: a package whose records differ on the date, or the date CLEAN_UP. A name with a
    package that can be on the market (leaving.remains), that still leaves it, or of which the market mark is not clear is not here. A substance has also its Finnish name of the ATC
    classification, and is here only when no other package shares its code or name (leaving.others_stay). `withdrawn` are the trade names of which every authorisation is
    withdrawn: one of them without any package in the register is here too."""
    stays, dates, packs = (set(), set()), ({}, {}), {}
    for pack in register_packs.values():
        state, gone = exit_state(pack, day)
        found = ({clean(p['name']).casefold() for p in pack['products']}, {clean(s).casefold() for p in pack['products'] for s in (*p['substances'], p['atc_name'])})
        if state == 'leaves' or remains(pack, day) or one(r['market'] for r in pack['records']) != '0':
            for kept, names in zip(stays, found):
                kept.update(names)
            continue
        entered = any(r['entry'] for r in pack['records'])
        for known, names in zip(dates, found):
            for name in names:
                known.setdefault(name, []).extend([gone if state == 'left' else ''] if entered else [])
        for name in found[1]:
            packs.setdefault(name, []).append(pack)
    index, asked = by_substance(register_packs), {}
    def stay(pack):   # the same for every package with the same codes and names
        key = (frozenset(codes_of(pack)), frozenset(names_of(pack)))
        if key not in asked:
            asked[key] = others_stay(index, pack, day)
        return asked[key]
    stays[1].update([name for name in packs if name not in stays[1] and any(map(stay, packs[name]))])
    dates[0].update({name: [] for name in withdrawn if name not in dates[0]})
    return tuple({name: max(found) if found and all(found) and max(found) != CLEAN_UP else '' for name, found in known.items() if name and name not in kept}
                 for kept, known in zip(stays, dates))


def left_dates(register_packs, day):
    """({package number: the date on which the package left the market}, {package number: the date on which it leaves}), also under the earlier numbers. A package can lose
    its number when it leaves."""
    exits = {number: exit_state(register_packs[vnr], day) for number, vnr in owners(register_packs, unnumbered=True).items()}
    return tuple({number: gone for number, (state, gone) in exits.items() if state == wanted and gone != CLEAN_UP} for wanted in ('left', 'leaves'))


def follow_rows(pages, register_packs, day):
    """{number: [name, strength, pack size in English, in Finnish, ATC code, date of leaving the market or '', left, ends]} of every package for people that can be followed or could be
    since FOLLOWED_FROM, also under its earlier numbers: what My medicines needs of a package that was never on the list. `left` is 1 when it has left, and 2 when no package of the
    medicine is on the market any more. It is None while the register does not settle it: a date that has passed with the market flag still on (as in a register copy from before the
    date), a flag that is off without a date, or records that differ. `ends` is the day from which no package is on the market, while that is still to come, else ''."""
    ended = {code for code, page in pages.items() if 'ends' in page and all('left' in p for p in packs_of(page))}
    rows = {}
    for vnr, pack in register_packs.items():
        code = one(p['atc'] for p in pack['products'])
        if vnr.startswith('#') or not code or not all(p['human'] for p in pack['products']):
            continue
        state, on = exit_state(pack, day)
        page = pages.get(code, {'forms': []})
        if state == 'left' and on < FOLLOWED_FROM and not any(p['vnr'] == vnr for p in packs_of(page) + page.get('gone', [])):
            continue
        records = records_that_count(pack['records'], day)
        settled = state or not any(r['exit'] for r in records) and one(r['market'] for r in records) == '1'
        name, strength, label = words_of(pack, day)
        rows[vnr] = [name, strength, *label, code, on if state else '',
                     None if not settled else 0 if state != 'left' else 2 if code in ended else 1, '' if code in ended else page.get('ends', '')]
    rows.update({number: rows[vnr] for number, vnr in owners(register_packs).items() if vnr in rows})
    return rows


def follow_forms(register_packs, events, day, followed=None):
    """{number: [form in Finnish, in English]} of the packages that can be followed, with a third value 1 when another of them looks the same: the name, the strength, the pack size
    and the form are the same, so the pages show the package number too. `events`: every notice, current or gone; a package that only a notice has gets its form from the notice.
    `followed`: the other numbers that can be followed (`follow_rows`), None for every package for people. The form is that of `form_of`, as on the pages by substance. One that is missing, or
    that nothing settles, is '' and needs the number. A package and its earlier numbers are one package."""
    noticed, owner = {}, owners(register_packs)
    for e in events:
        noticed.setdefault(owner.get(e['NordicArticleNumber'], e['NordicArticleNumber']), []).append(e)
    forms, looks, alike = {}, {}, {}
    for vnr in {**dict.fromkeys(register_packs), **dict.fromkeys(noticed)}:
        products, notices = register_packs.get(vnr, {}).get('products', []), noticed.get(vnr, [])
        if vnr.startswith('#') or not notices and not (products and all(p['human'] for p in products) and (followed is None or vnr in followed)):
            continue
        fi = form_of(register_packs.get(vnr, {}), day, notices)
        forms[vnr] = [fi, english_form(fi)]
        # A card shows the words of the notice, or without one those of the register.
        shown = [(e.get('name') or '', e.get('strength') or '', e.get('pack_label') or {}) for e in notices]
        if products:
            name, strength, label = words_of(register_packs[vnr], day)
            shown.append((name, strength, {'en': label[0], 'fi': label[1]}))
        looks[vnr] = {look_of(name, strength, size, forms[vnr]) for name, strength, size in shown}
        for look in looks[vnr]:
            alike.setdefault(look, set()).add(vnr)
    for vnr, row in forms.items():
        if not row[0] or any(len(alike[look]) > 1 for look in looks[vnr]):
            row.append(1)
    return {number: forms[owner.get(number, number)] for number in {**dict.fromkeys(owner), **dict.fromkeys(forms)} if owner.get(number, number) in forms}


def differences(days, pages, meta, current, register_packs):
    """Reason codes (empty when the pages agree) against current.json: the same packages for people on the list, with the same status and dates."""
    why = []
    if any(meta[k] != current[k] for k in META_KEYS) or not days or days[-1] != current['snapshot_date']:
        why.append('meta')
    rows = [p for page in pages.values() for p in packs_of(page)]
    if len(pages) < MIN_CODES or len({p['vnr'] for p in rows}) != len(rows):
        why.append('packs')
    owner = owners(register_packs)
    mine = {p['vnr']: (p['on'], p['start'], p['end']) for p in rows if 'on' in p}
    theirs = {}
    for e in one_per_vnr(current['events']):
        # A veterinary medicine is told by its ATC code here and by the register's own flag in build_pages.
        if e.get('atc') and not e['atc'].startswith('Q') and e['NordicArticleNumber'] in owner:
            vnr, value = owner[e['NordicArticleNumber']], (STATUS[e['Valid']], e.get('UnavailableFrom') or '', e.get('EndingDate') or '')
            theirs[vnr] = min(theirs.get(vnr, value), value)
    if mine != theirs:
        why.append('list')
    if any((p['runs'][-1] if p['runs'] and p['runs'][-2] == len(days) else None) != p.get('on') for p in rows):
        why.append('days')
    return why


def read_pages(site, meta, codes):
    """{ATC code: page} from the files site/a/*.json that `publish_pages` has just written, for the files made from them (word_groups.py, boxes.py). `codes` are the codes it
    wrote. A file of another build, or a missing one, is an error: a list made from the rest would say too little and look whole."""
    pages = {}
    for path in sorted((Path(site) / 'a').glob('*.json')):
        shard = json.loads(path.read_text(encoding='utf-8'))
        if shard['generated_at'] != meta['generated_at']:
            raise ValueError('the medicine pages are of another build')
        pages.update(shard['pages'])
    if missing := set(codes) ^ set(pages):
        raise ValueError(f'the medicine pages are not whole ({len(missing)} differ)')
    return pages


def publish_pages(site, snapshots, meta, register_packs, notices, known, since, day, withdrawn=(), events=()):
    """Write site/a/<first three characters>.json and return what the search needs (`search_codes`) and My medicines (`follow_rows`, `follow_forms`), or write nothing and return None when a page differs from the published
    list (a warning is printed). Never raises; old files are removed first."""
    folder = Path(site) / 'a'
    try:
        folder.mkdir(exist_ok=True)
        for old in folder.glob('*.json'):
            old.unlink()
        days, pages = build_pages(snapshots, register_packs, notices, known, since, day)
        why = differences(days, pages, meta, json.loads((Path(site) / 'current.json').read_text(encoding='utf-8')), register_packs)
        if not why:
            codes = search_codes(pages, register_packs)
            shards = {}
            for code, page in pages.items():
                shards.setdefault(shard_name(code), {})[code] = page
            for name, found in shards.items():
                doc = dict({'v': V}, **{k: meta[k] for k in META_KEYS}, days=days, pages=found)
                (folder / f'{name}.json').write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            print(f'medicine pages by substance: {len(pages)} in {len(shards)} files')
            # The page shows such a form in Finnish.
            unnamed = sorted({f['fi'] for page in pages.values() for f in page['forms'] if f['fi'] and not f['en']})
            if unnamed:
                print(f'forms with no English name in form_names.py: {ascii(", ".join(unnamed))}')
            rows = follow_rows(pages, register_packs, day)
            return dict(codes, page_names={code: [page['fi'], page['en'], *([page['brand']] if page['brand'] else [])] for code, page in pages.items()}, leaving=leaving_names(register_packs, day), gone=gone_names(register_packs, day, withdrawn), strengths=strengths_now(register_packs, pages, day), rows=rows, forms=follow_forms(register_packs, events, day, rows))
    except Exception as error:
        why = ['error']
        print(f'::warning::Medicine pages by substance, error: {type(error).__name__}: {ascii(str(error))}')
        for old in folder.glob('*.json') if folder.is_dir() else ():
            old.unlink(missing_ok=True)
    print(f'::warning::Medicine pages by substance withheld ({ascii(",".join(why))})')
    return None
