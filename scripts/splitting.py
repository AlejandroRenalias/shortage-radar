"""Whether a tablet can be split, as Fimea's register says it (the field `Jakouurre` of a product).

A number of the register counts only with the exact text that it has in MEANINGS: when Fimea gives it another text, or adds a number, the answer is not known, and the build says so.
The register's text for NOT is the only one that also forbids crushing, so the page says that of NOT only.

It is one fact about one package. It never says that one package can replace another."""
from packs import unit_kind
from triage import market_state

UNKNOWN, CAN, SWALLOW, NOT, NOT_DESPITE_LINE = range(5)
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


def said(field):
    """(number, text) of the field of a product, None when the register does not give it."""
    return (field.get('id', ''), ' '.join(field.get('value', '').split())) if field is not None and (field.get('id') or field.get('value')) else None


def splitting(pack, day):
    """The answer for a package of build.register (`packs`), or None when the page says nothing: a medicine for animals, for which the register has no answer, and what is not a tablet, unless
    it must not be split or crushed. When the records of the package differ, those that are not on the market on `day` do not count beside one that is, as for the form
    (substances.form_of); the others have to agree, else it is not known."""
    products = pack.get('products', [])
    if not products or not all(p['human'] for p in products):
        return None
    if len({_answer(p) for p in products}) > 1:
        states = [market_state([record], day) for record in pack.get('records', [])]
        if 'yes' in states:
            products = [p for p, state in zip(products, states) if state != 'no']
    answers = {_answer(p) for p in products}
    return answers.pop() if len(answers) == 1 else UNKNOWN


def _answer(product):
    answer = MEANINGS.get(product.get('splitting'), UNKNOWN)
    return answer if answer == NOT or unit_kind(product['form']) == 'tablet' else None


def unread(register_packs):
    """What the register says and MEANINGS does not have, for the warning of the build."""
    return sorted({p['splitting'] for pack in register_packs.values() for p in pack['products'] if p.get('splitting')} - MEANINGS.keys())


def of_notices(register_packs, owner, events, day):
    """{number: answer} of the packages with a notice, current or gone, for their own pages. `owner`: medicine_map.owners. A tablet for people that has no record of its own in the register is not
    known, not left out: a missing line could be read as "no limit"."""
    out = {}
    for e in events:
        vnr = e['NordicArticleNumber']
        pack = register_packs.get(owner.get(vnr))
        if pack:
            answer = splitting(pack, day)
        else:
            answer = UNKNOWN if unit_kind(e.get('form')) == 'tablet' and not (e.get('atc') or '').startswith('Q') else None
        if answer is not None:
            out[vnr] = answer
    return out
