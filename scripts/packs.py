"""Readable pack sizes from the register's pack text, unit and Finnish form."""
import re

# (Finnish form keyword, English singular, English plural, Finnish nominative, Finnish partitive plural).
# The first keyword found in the form wins, so specific forms come first.
COUNT_NOUNS = [
    ('annospussi', 'sachet', 'sachets', 'annospussi', 'annospussia'),
    ('peräpuikko', 'suppository', 'suppositories', 'peräpuikko', 'peräpuikkoa'),
    ('laastari', 'patch', 'patches', 'laastari', 'laastaria'),
    ('kapseli', 'capsule', 'capsules', 'kapseli', 'kapselia'),
    ('tabletti', 'tablet', 'tablets', 'tabletti', 'tablettia'),
    ('bletti', 'tablet', 'tablets', 'tabletti', 'tablettia'),
]
# Register unit -> (English singular, English plural, Finnish singular, Finnish plural); None means keep the unit as written.
UNIT_NOUNS = {
    'kpl': ('pc', 'pcs', 'kpl', 'kpl'),
    'annos': ('dose', 'doses', 'annos', 'annosta'),
    'annosta': ('dose', 'doses', 'annos', 'annosta'),
    'suihketta': ('spray', 'sprays', 'suihke', 'suihketta'),
}
# Words the register uses inside its own pack text, written for English readers.
ENGLISH_WORDS = {'annosta': 'doses', 'annos': 'dose', 'suihketta': 'sprays', 'painallusta': 'actuations', 'kpl': 'pcs'}
ONE = re.compile(r'(?<![\d.,])(?<![\d.,] )1 (dose|spray|actuation)s\b')
PLAIN_COUNT = re.compile(r'\d+')
# Sums and multiples such as "11 + 42" or "3 x 28" get a noun only when the form is countable.
COMPOUND_COUNT = re.compile(r'\d+(?: *[+x] *\d+)+')
LETTERS = re.compile('[A-Za-zÅÄÖåäö]')


def _number(text, lang):
    # Only between digits: "25 milj. IU" keeps its full stop.
    return re.sub(r'(?<=\d)\.(?=\d)', ',', text) if lang == 'fi' else text


def pack_label(text, unit='', form=''):
    """Return {'en': ..., 'fi': ...} for a package, or empty strings when there is no pack text."""
    text, unit, form = ' '.join((text or '').split()), (unit or '').strip(), (form or '').lower()
    if not text:
        return {'en': '', 'fi': ''}
    noun = next((n for n in COUNT_NOUNS if n[0] in form), None)
    compound = COMPOUND_COUNT.fullmatch(text)
    if LETTERS.search(text) and not compound:
        # The register already gives a unit, so keep its wording, with the unit in English as in a strength. "Ja" stands between Finnish words that are not translated.
        english = re.sub(r'[^\W\d_]+', lambda m: ENGLISH_WORDS.get(m.group(0), m.group(0)), text)
        english = STRENGTH_WORD.sub(lambda m: m.group(0) if m.group(0).lower() == 'ja' else _english(m), MILLION.sub(' ', english))
        # "50 mikrog.+2 ml" and "10 x 1 annosta" are the words of the register.
        english = ONE.sub(r'1 \1', english.replace('microg.', 'microg'))
        return {'en': english, 'fi': _number(text, 'fi')}
    if not (PLAIN_COUNT.fullmatch(text) or (compound and noun and unit in ('', 'kpl'))):
        return {'en': text, 'fi': _number(text, 'fi')}
    plural = text != '1'
    if unit in ('', 'kpl') and noun:
        return {'en': f'{text} {noun[2] if plural else noun[1]}', 'fi': f'{text} {noun[4] if plural else noun[3]}'}
    if unit in UNIT_NOUNS:
        en_one, en_many, fi_one, fi_many = UNIT_NOUNS[unit]
        return {'en': f'{text} {en_many if plural else en_one}', 'fi': f'{text} {fi_many if plural else fi_one}'}
    if unit == '':
        return {'en': f'{text} pcs', 'fi': f'{text} kpl'}
    # Measured units such as ml, g or mg are the same in both languages.
    return {'en': f'{text} {unit}', 'fi': f'{text} {unit}'}


# Finnish words in a register strength, for English readers; site/lib.js has the same words. A word without a sure English one stays ("D-potenssia", "RI", "resepti / muut itsehoito").
STRENGTH_WORDS = {'tuntia': 'hours', 'tunti': 'hour', 'annosta': 'dose', 'annos': 'dose', 'mikrog': 'microg', 'yksikköä': 'units', 'yksikkö': 'unit', 'vuorokautta': 'day', 'vuorokausi': 'day',
                  'mikrogrammaa': 'microg', 'mikrol': 'microl', 'mikrolitra': 'microlitre', 'mikromol': 'micromol', 'milj': 'million', 'miljoona': 'million', 'miljoonaa': 'million', 'ky': 'IU', 'ja': 'and',
                  'suihke': 'spray', 'inhalaatio': 'inhalation', 'painallus': 'actuation', 'käyttökerta': 'actuation', 'pumpun': 'pump', 'tippa': 'drop', 'vapautunut': 'delivered',
                  'solua': 'cells', 'soluja': 'cells', 'elinkykyisiä': 'viable', 'solupalloa': 'spheroids', 'mikropalloa': 'microspheres', 'viruspartikkelia': 'viral particles', 'vektorigenomia': 'vector genomes', 'genomikopiota': 'genome copies',
                  'hepariini': 'heparin', 'glukoosi': 'glucose', 'kalsium': 'calcium', 'kalium': 'potassium', 'fosfaatti': 'phosphate'}
STRENGTH_WORD = re.compile(r'(?<![^\W\d_])(?:milj\.\s*|(?:' + '|'.join(sorted(STRENGTH_WORDS, key=len, reverse=True)) + r')(?![^\W\d_]))', re.IGNORECASE)


# "3milj.IU" is "3 million IU".
MILLION = re.compile(r'(?<=\d)(?=milj)', re.IGNORECASE)


def _english(match):
    return STRENGTH_WORDS.get(match.group(0).lower(), 'million ')


def strength_label(strength, lang):
    """A strength as written for a language: Finnish keeps the register wording with a decimal comma ("2,5 mg"); English translates the Finnish words."""
    text = ' '.join((strength or '').split())
    if lang == 'fi':
        return re.sub(r'(?<=\d)\.(?=\d)', ',', text)
    text = re.sub(r'(?<=\d )h(?![^\W\d_])', 'hours', text)
    return STRENGTH_WORD.sub(_english, MILLION.sub(' ', text))


def name_with_strength(name, strength, lang, pack=''):
    """The medicine name followed by its strength, unless the name or the pack label already starts with it."""
    label = strength_label(strength, lang)
    pack, own = (pack or '').lower(), label.lower()
    # A name that holds the strength with a decimal point ("4.25 %") already has it as the label's decimal comma ("4,25 %").
    point = lambda text: re.sub(r'(?<=\d),(?=\d)', '.', text)
    # The names keep the register's words, so in English the strength is looked for in both.
    held = [own] if lang == 'fi' else [own, ' '.join((strength or '').split()).lower()]
    if not label or any(pack.startswith(s) and not re.match(r'[^\W_]|[.,]', pack[len(s):len(s) + 1]) or point(s) in point((name or '').lower()) for s in held):
        return name or ''
    return f'{name} {label}' if name else label


# The count of tablets or capsules in a package, for the price per unit (pack_size.unit_prices). One number, and only when the register and
# Kanta give the same total; every other pack text (a sum such as "11 + 42", strengths in the text, a unit that is not a count) gives None.
REGISTER_COUNT = re.compile(r'(\d+(?: *x *\d+)*)(?: *\((\d+(?: *x *\d+)+)\))?')
KANTA_COUNT = re.compile(r'(\d+)(?: x (\d+))? (fol|kpl)')


def _product(text):
    total = 1
    for factor in re.split(r' *x *', text):
        total *= int(factor)
    return total


def register_count(text, unit):
    """The total of the register's pack text: "100", "3 x 28" (84), "60 x 1", "3 x 60 x 1", or "180 (3 x 60)" when the total and the multipack
    agree. The register unit is none or "kpl"."""
    found = REGISTER_COUNT.fullmatch(' '.join((text or '').split()))
    if not found or (unit or '').strip() not in ('', 'kpl'):
        return None
    total = _product(found.group(1))
    if found.group(2) and not (found.group(1).isdigit() and total == _product(found.group(2))):
        return None
    return total or None


def kanta_count(text, multiplier, size, unit):
    """The total of Kanta's pack: its text ("100 fol", "3 x 28 fol", "180 kpl") must say the same total as multiplier x size, in a counted unit."""
    found = KANTA_COUNT.fullmatch(' '.join((text or '').split()))
    if not found or not re.fullmatch(r'\d+', multiplier or '') or not re.fullmatch(r'\d+', size or '') or unit != found.group(3):
        return None
    total = int(found.group(1)) * int(found.group(2) or 1)
    return total if total and total == int(multiplier) * int(size) else None


def unit_kind(form):
    """'tablet' or 'capsule' for a Finnish register form that is one of them (the nouns of COUNT_NOUNS); None for any other form."""
    noun = next((n for n in COUNT_NOUNS if n[0] in (form or '').lower()), None)
    return {'tabletti': 'tablet', 'bletti': 'tablet', 'kapseli': 'capsule'}.get(noun[0]) if noun else None


ORAL_ROUTE = '1055'  # Fimea Antoreitti "Suun kautta" (data/critical/routes.json)


def is_oral(route_ids):
    """True only when the register gives at least one route and every route is "by mouth". A missing route, another route (inhalation, vaginal,
    buccal, sublingual) or a mix of routes is not clearly oral."""
    ids = [str(r) for r in route_ids or ()]
    return bool(ids) and all(r == ORAL_ROUTE for r in ids)


def unit_cents(cents, count):
    """The price of one tablet or capsule in thousandths of a euro, as it is shown: the true price (cents / count) rounded half up once, to
    thousandths under 1 EUR and to hundredths from 1 EUR on (so, in thousandths, a multiple of 10). Integer arithmetic only."""
    milli = (cents * 20 + count) // (2 * count)
    return milli if milli < 1000 else (cents * 2 + count) // (2 * count) * 10
