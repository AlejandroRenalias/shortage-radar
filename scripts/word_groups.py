"""Everyday words for the search of the home page: site/words.json, the medicines behind words like "blood pressure" or "verenpaine".

data/word-groups.json is written by hand. Each group has a title and words in Finnish and English and the ATC codes of its medicines: `codes` are codes or
beginnings of codes, and `not` are those left out again; the longest one that fits a code decides. `only` keeps the packages of one trade name of a code that
has two uses ({"N06AX12": "Zyban"}: the others are for depression), and `without` leaves out the packages of some names. A word of several groups gives a choice between them.
The medicines and their counts are those of the medicine pages (site/a/*.json, substances.py), which the rows link to, so both say the same; only a row of a
code with two uses counts fewer packages than its page. A group says what the medicines are mainly used for. It never says that one can replace another, or that a medicine is available."""
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from substances import link, packs_of

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data/word-groups.json'
V = 1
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


def faults(groups):
    """What is wrong with the hand-written groups, as texts."""
    out, titles = [], {}
    if len({g['id'] for g in groups}) != len(groups):
        out.append('an id is used twice')
    for g in groups:
        out += [f'{g["id"]}: {c} is not an ATC code' for c in (*g['codes'], *g.get('not', ())) if not CODE.fullmatch(c)]
        out += [f'{g["id"]}: {c} is both in and out' for c in set(g['codes']) & set(g.get('not', ()))]
        out += [f'{g["id"]}: a trade name for {c}, which is not of the group' for c in (*g.get('only', ()), *g.get('without', ())) if not belongs(c, g)]
        for language in ('fi', 'en'):
            titles.setdefault(key(g[language]['title']), set()).add(g['id'])
            words = [key(w) for w in g[language]['words']]
            out += [f'{g["id"]}: {w} is written twice' for w in sorted({w for w in words if words.count(w) > 1})]
            out += [f'{g["id"]}: a word is too short' for w in words if len(w) < 2]
    # A title is the answer to a choice, so it must lead to its own group.
    return out + [f'the title {title} is used by {len(ids)} groups' for title, ids in titles.items() if len(ids) > 1]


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


def build(groups, pages, meta):
    """The document of site/words.json. A medicine is a page with a package on the market: [code, Finnish name, English name, trade name in brackets,
    1 when the English name is missing, 2 when the Finnish one is, packages on the shortage list, packages, and what tells it from a medicine with the same name
    in its group (tell_apart)]. `names` has the trade names of a medicine of a code with two uses: {place: [the beginning of its names, [beginnings of the names left out]]}.
    A group without medicines is left out."""
    medicines, place, names, out = [], {}, {}, []
    for group in groups:
        rows = []
        for code in sorted(pages):
            only, without = group.get('only', {}).get(code, ''), tuple(group.get('without', {}).get(code, ()))
            packs = [p for p in packs_of(pages[code]) if p['name'].startswith(only) and not p['name'].startswith(without)]
            if not packs or not belongs(code, group):
                continue
            if (code, only, without) not in place:
                page, place[code, only, without] = pages[code], len(medicines)
                medicines.append([code, page['fi'], page['en'], only or page['brand'], 1 if page['finnish'] else 2 if page['english'] else 0,
                                  sum('on' in p for p in packs), len(packs)])
                if only or without:
                    names[str(place[code, only, without])] = [only, list(without)]
            rows.append(place[code, only, without])
        if rows:
            tell_apart(rows, medicines, pages)
            out.append({'id': group['id'], 'fi': group['fi']['title'], 'en': group['en']['title'], 'fi_words': group['fi']['words'],
                        'en_words': group['en']['words'], 'rows': rows})
    return dict({'v': V}, **{k: meta[k] for k in META_KEYS}, medicines=medicines, names=names, groups=out)


def publish_words(site, meta):
    """Write site/words.json from the medicine pages just written, or nothing when they are missing or the groups have a fault (a warning is printed; the
    search then answers names only). Never raises; an old file is removed first."""
    out = Path(site) / 'words.json'
    try:
        out.unlink(missing_ok=True)
        groups = json.loads(SOURCE.read_text(encoding='utf-8'))['groups']
        pages = {}
        for path in sorted((Path(site) / 'a').glob('*.json')):
            shard = json.loads(path.read_text(encoding='utf-8'))
            if shard['generated_at'] != meta['generated_at']:
                raise ValueError('the medicine pages are of another build')
            pages.update(shard['pages'])
        why = faults(groups) if pages else ['no medicine pages']
        if not why:
            doc = build(groups, pages, meta)
            temp = out.with_suffix('.tmp')
            temp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            temp.replace(out)
    except Exception as error:
        why = [f'{type(error).__name__}: {error}']
    if why:
        print(f'::warning::Search with everyday words not built ({ascii("; ".join(why[:5]))})')
    else:
        print(f'everyday words: {len(doc["groups"])} groups, {sum(len(g["fi_words"]) + len(g["en_words"]) for g in doc["groups"])} words, {len(doc["medicines"])} medicines')
    return why
