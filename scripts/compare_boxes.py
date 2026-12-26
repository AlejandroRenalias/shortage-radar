"""What the page "Old box, new box" (site/compare.html) knows of each row of site/boxes.json: splitting, medicine, substances and strength.

The splitting and the medicine stand at the end of the row in boxes.json. The substances and the strength are in compare.json, which only that page loads, because boxes.json is
loaded at every visit of the home page.

The page puts two rows side by side and says what differs. It never says that one box can replace the other, so nothing here says it either.

- Splitting comes only from the field `Jakouurre` of the register. A number counts only with the text that it has in MEANINGS: when Fimea gives it another text, the answer is
  not known. Packages of one row that disagree have no answer, but when some of them must not be split, that is kept (SOME_NOT).
- The medicine is the group that the medicine page has (substances.medicine_groups; a form with `of` begins the next one). Groups of two pages are one medicine when a package of each
  is of the same salt-free substances (substances.medicines), the rule by which the pages link to each other.
- The substances are the register's own words with their salts, because the milligrams of two salts are not always the same amount.
- The strength is that of research.strength_signature, by which 1 g and 1000 mg are one.
- The unit is the one that the register writes in every package of the row, when each strength is one plain amount ("1 g"). A row can show the spelling of another package ("1000 mg"),
  because the page of a medicine writes one strength in one way."""
import re

from research import strength_signature
from substances import clean, medicines

V = 1
_PLAIN = re.compile(r'\d[\d\s]*(?:[.,]\d+)?\s*(mg|g|mikrog|iu)', re.IGNORECASE)
UNKNOWN, CAN, SWALLOW, NOT, NOT_DESPITE_LINE, NOT_BOTH, SOME_NOT = range(7)   # NOT: also not crushed. The register says that of NOT only.
MEANINGS = {
    ('1', 'jakouurre, tabletin voi jakaa yhtä suuriin annoksiin'): CAN,
    ('0', 'ei jakouurretta, ei saa jakaa eikä murskata'): NOT,
    ('4', 'jakouurre, vaikka tabletissa on jakouurre, tablettia ei saa murtaa'): NOT_DESPITE_LINE,
    ('2', 'jakouurre, jakouurre on tarkoitettu vain nielemisen helpottamiseksi eikä tabletin jakamiseksi yhtä suuriin annoksiin'): SWALLOW,
    ('6', 'ei jakouurretta, voidaan jakaa vain nielemisen helpottamiseksi (ei jakamiseksi yhtä suuriin annoksiin)'): SWALLOW,
    ('7', 'ei jakouurretta, ei tietoa jaettavuudesta'): UNKNOWN,
    ('3', 'jakouurre, ei tietoa jaettavuudesta'): UNKNOWN,
    ('9', 'ei tietoa'): UNKNOWN,
}


def splitting(number, text):
    """The answer of one product of the register."""
    return MEANINGS.get((number, clean(text)), UNKNOWN)


def agreed(answers):
    """The one answer of some packages. All of them "must not be split", some with a line and some not to be crushed: only the splitting is common to them. When only
    some must not be split, it is not known of the row, and the page says that there are such packages."""
    answers = set(answers)
    if answers == {NOT, NOT_DESPITE_LINE}:
        return NOT_BOTH
    if len(answers) == 1:
        return answers.pop()
    return SOME_NOT if answers & {NOT, NOT_DESPITE_LINE} else UNKNOWN


def unit_of(strengths):
    """The one unit of some strengths of the register that are each one plain amount, else ''."""
    found = {m[1].casefold() if (m := _PLAIN.fullmatch(clean(s))) else '' for s in strengths}
    return found.pop() if len(found) == 1 else ''


def rows_of(pages):
    """{(code, name, Finnish form, English form, strength): (the groups of its page, its package numbers)}."""
    rows = {}
    for code, page in pages.items():
        group = -1
        for at, form in enumerate(page['forms']):
            group += at == 0 or 'of' in form
            for strength in form['strengths']:
                for pack in strength['packs']:
                    groups, vnrs = rows.setdefault((code, pack['name'], form['fi'], form['en'], strength['strength']), (set(), []))
                    groups.add((code, group))
                    vnrs.append(pack['vnr'])
    return rows


def medicine_numbers(rows, register_packs):
    """{group of a page: number of its medicine}."""
    joined, first = {}, {}

    def top(group):
        while joined[group] != group:
            group = joined[group]
        return group

    for groups, vnrs in rows.values():
        for group in groups:
            joined.setdefault(group, group)
            for medicine in set().union(*(medicines(register_packs[v]) for v in vnrs)) if len(groups) == 1 else ():
                other = first.setdefault(medicine, group)
                if other[0] != group[0]:
                    joined[top(group)] = top(other)
    numbers = {}
    return {group: numbers.setdefault(top(group), len(numbers)) for group in joined}


def facts(pages, register_packs):
    """{row: [splitting, number of its medicine (-1: not known), the substances of its packages, its strength (None: not known), its unit]}. The substances are a list for each way in which the
    register gives them; the strength is its text without numbers, and the numbers."""
    rows, out = rows_of(pages), {}
    numbers = medicine_numbers(rows, register_packs)
    for key, (groups, vnrs) in rows.items():
        products, texts = [p for v in vnrs for p in register_packs[v]['products']], {}
        for p in products:
            names = tuple(dict.fromkeys(map(clean, p['substances'])))
            texts.setdefault(frozenset(names), names)
        out[key] = [agreed(p['score'] for p in products), numbers[next(iter(groups))] if len(groups) == 1 else -1, tuple(sorted(texts.values())), strength_signature(key[-1]), unit_of(p['strength'] for p in products)]
    return out


def document(doc, found, meta):
    """The document of site/compare.json for the boxes `doc`: {code: [place in `substances`, place in `strengths` (-1: not known), unit] of each row, in the order of its page}. Each text is there once."""
    substances, strengths, pages = {}, {}, {}
    number = lambda n: int(n) if n == int(n) else float(n)
    for code, page in doc['pages'].items():
        for row in page[5]:
            _, _, texts, signature, unit = found[(code, row[0], *doc['forms'][row[1]], row[2])]
            pages.setdefault(code, []).append([substances.setdefault(texts, len(substances)), -1 if signature is None else strengths.setdefault(signature, len(strengths)), unit])
    return dict({'v': V}, **meta, substances=[[list(names) for names in texts] for texts in substances], strengths=[[shape, [number(n) for n in values]] for shape, values in strengths], pages=pages)
