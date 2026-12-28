"""Rules that are written twice, once in scripts/ and once in site/, give the same answer (`python checks/lint.py --only parity`).

Each entry of `rules()` has the two names, the inputs, and how each side is asked. The inputs are the saved lists and the register of the repository
where a rule reads real text, else every combination of the values that matter.

A comment that says that a rule is the same as one of the other side is a promise that nobody checks. `claims()` finds these comments and `twins()` the
functions that have one name on both sides: each one needs an entry here, or a line in NOT_THE_SAME.
"""
import html
import itertools
import json
import lzma
import os
import random
import re
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import NamedTuple

ROOT = Path(os.environ.get('CHECKED_ROOT') or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(ROOT / 'scripts'))
import calendars
import changes
import form_names
import gaps
import group_pages
import medicine_pages
import packs
import pilot_pages
import slices
import snapshots
import source_age
import substances
import triage
import word_groups

LIB = ('i18n.js', 'lib.js')
NOW = '2026-12-05T10:00:00+00:00'
DAYS = ['2026-12-04', '2026-12-05', '2026-12-06', '2026-12-07']


class Rule(NamedTuple):
    python: str     # the names, as comments use them (two when one is a part of the other)
    js: str
    inputs: list
    ask_python: object
    ask_js: str     # a function of one input
    scripts: tuple = LIB
    lang: str = 'en'
    days: list | None = None  # the time that the page sees, for each input
    known: tuple | None = None  # (a difference that is known, whether an input with its two answers is one): any other difference is a new fault


def combinations(**values):
    return [dict(zip(values, row)) for row in itertools.product(*values.values())]


def without_empty(e):
    return {k: v for k, v in e.items() if v is not None}


def register_text():
    with lzma.open(next((ROOT / 'data/register').glob('*.xz')), 'rt', encoding='utf-8') as f:
        return f.read()


def values(text, tag):
    return sorted({html.unescape(v) for v in re.findall(f'<{tag}>([^<]+)</{tag}>', text)})


def lists():
    """Every saved shortage list, each also in two other orders, and lists of notices of one package that differ in one field after the other."""
    chance, out = random.Random(1), []
    for path in sorted((ROOT / 'data/snapshots').glob('*.txt'))[:12]:  # the oldest ones never change, so a new list cannot fail an unrelated change
        rows = snapshots.read_snapshot(path)
        out += [rows, rows[::-1], chance.sample(rows, len(rows))]
    notice = lambda: {'NordicArticleNumber': chance.choice(['111111', '222222']), 'Valid': chance.choice('KE'), 'DateOfTheNotification': chance.choice(DAYS),
                      'UnavailableFrom': chance.choice(DAYS), 'Company': chance.choice(['A', 'B', ''])}
    return out + [[notice() for _ in range(chance.randint(1, 5))] for _ in range(400)]


def package_notices():
    """The notices of package 111111: some under an old number, some no longer on the list."""
    chance, out = random.Random(2), []
    for _ in range(600):
        rows = []
        for i in range(chance.randint(1, 4)):
            old = chance.random() < .3
            e = {'NordicArticleNumber': chance.choice(['111110', '222222']) if old else '111111', 'package_vnr': '111111', 'Valid': chance.choice('KE'), 'id': i,
                 'DateOfTheNotification': chance.choice(DAYS), 'UnavailableFrom': chance.choice(DAYS), 'Company': chance.choice('AB'), 'last_seen': chance.choice(DAYS), 'removed_on': ''}
            rows.append(e | ({'removed_on': '2026-12-08'} if chance.random() < .5 else {'last_seen': DAYS[-1]}))
        out.append(rows)
    return out


def numbered():
    """Notices with an old number, a new number and other numbers of the same package, each with an id."""
    chance = random.Random(4)
    number = lambda: chance.choice(['111101', '111202', '111303', '222101', '222202'])
    rows = [{'id': i, 'NordicArticleNumber': number(), 'removed_on': '', 'package_vnr': chance.choice([number(), None]), 'package_aliases': chance.choice([[number()], [], None])} for i in range(80)]
    return [without_empty(e) for e in rows]


def published(rows):
    """{number: the ids of its notices}, read from the files of the build as calendars.py reads them."""
    meta = {'generated_at': NOW, 'snapshot_date': '2026-12-05'}
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / 'p').mkdir()
        for name, shard in slices.package_shards(rows, meta).items():
            (Path(folder) / f'p/{name}.json').write_text(json.dumps(shard), encoding='utf-8')
        found, _ = calendars.published_notices(folder, NOW)
    return {number: sorted(e['id'] for e in mine) for number, mine in sorted(found.items())}


def sources():
    """The dates of the source files around the limits, also missing and unreadable ones, at midday and just before midnight in Helsinki."""
    changed = ['Thu, 03 Dec 2026 10:00:00 GMT', 'Wed, 02 Dec 2026 10:00:00 GMT', 'Wed, 02 Dec 2026 22:30:00 GMT', 'Wed, 02 Dec 2026 21:30:00 GMT', 'Tue, 01 Dec 2026 10:00:00 GMT', None]
    register = ['2026-12-04', '2026-12-03', '2026-12-02', '2026-02-30', None]
    checked = ['2026-12-05', '2026-12-02', '2026-12-01', 'unknown', None]
    return [without_empty({'source_metadata': without_empty({'shortages_last_modified': c, 'register_date': r}), 'last_checked': k, 'snapshot_date': s, 'generated_at': at})
            for c, r, k, s, at in itertools.product(changed, register, checked, ['2026-12-01', '2026-12-05'], [NOW, '2026-12-05T21:30:00+00:00'])]


def banner(meta):
    found = re.search(r'<div class="stale"[^>]*?( hidden)?><div class="wrap">.*?<p id="stale-text">(.*?)</p>', pilot_pages.stale_banner(meta))
    return [bool(found[1]), html.unescape(found[2])]


def notices():
    return [{'UnavailableFrom': start, 'EndingDate': '2027-02-01', 'Valid': valid, 'Company': 'A'} for start in DAYS for valid in 'KE']


def soon_link():
    """The number of days in the link of the home page to the packages whose shortage starts soon. A visitor gets that list, so the count beside the link has to be of the same days."""
    return re.search(r'status=soon&within=(\d+)', (ROOT / 'scripts/pages.py').read_text(encoding='utf-8'))[1]


def current_lists():
    """[the packages of a list, its data date]: started, not started and without a start, and starts around the limit of what is soon."""
    starts = ['', *((date(2026, 12, 5) + timedelta(days=n)).isoformat() for n in (-30, -1, 0, 1, slices.SOON_DAYS - 1, slices.SOON_DAYS, slices.SOON_DAYS + 1, 60))]
    rows = [{'NordicArticleNumber': f'{100000 + i}', 'UnavailableFrom': start, 'EndingDate': '2027-03-01', 'Valid': valid, 'Company': 'A', 'atc': 'A01AA01', 'form': 'tabletti', 'substitution_group': '0001', 'other_packages_count': 1}
            for i, (start, valid) in enumerate(itertools.product(starts, 'KE'))]
    return [[rows, '2026-12-05'], *([[e], '2026-12-05'] for e in rows)]


def products(text):
    """(label, form, product) with products that the label begins with, ends with and nearly has."""
    names, strengths = values(text, 'Kauppanimi'), values(text, 'Vahvuus')
    chance, out = random.Random(3), []
    for _ in range(3000):
        name, strength, form = chance.choice(names), chance.choice(strengths), chance.choice(['tabletti', 'depottabletti', ''])
        label = f'{name} {strength}'
        for product in {name, label, strength, label[:-1], f'{label} {form}'.strip(), name.split(' ')[0], label.split(' ', 1)[-1], strength.split(' ')[-1], strength[1:]}:
            if ' '.join(product.split()):
                out.append({'name': name, 'strength': strength, 'form': form, 'product': ' '.join(product.split())})
    return out


def named(text):
    """Names, strengths and pack texts; the name or the pack text begins with the strength, holds it or nearly does."""
    names, strengths = values(text, 'Kauppanimi'), values(text, 'Vahvuus')
    chance, out = random.Random(5), []
    for _ in range(1500):
        name, strength = chance.choice(names), chance.choice(strengths)
        for pack in ('', '30 tablettia', strength, f'{strength} + 2 ml', f'{strength}a', strength[:-1]):
            out += [{'name': n, 'strength': strength, 'pack': pack} for n in (name, f'{name} {strength}', f'{name} {strength[:-1]}')]
    return out


def spellings(text):
    """Pairs of the forms of the register, as [[Finnish, Finnish], [[Finnish, English], [Finnish, English]]]."""
    forms = sorted({html.unescape(v) for v in re.findall(r'<Laakemuoto [^>]*value="([^"]+)"', text)})
    both = lambda f: [f, form_names.english_form(f) or '']
    near = [(a, b) for a in forms for b in forms if a < b and a[:9].casefold() == b[:9].casefold()]
    return [[[a, b], [both(a), both(b)]] for a, b in near]


# Functions of the two sides with one name that are about different things. A new pair needs a rule below or a line here.
NOT_THE_SAME = {
    'current_rows': 'the rows of the EU list; on the home page the packages of one medicine',
    'facts_of': 'the source file of a saved register; on My medicines the lines of a box',
    'form_of': 'chooses between register records; on the site it reads the result (`forms` of the data files)',
    'group_key': 'the substitution group; on the site the area of the body for the filter',
    'label_of': 'the text behind a medicine in words.json; on the home page the label of a box',
    'list_row': 'a row of the EU list; on the site a row of the shortage list',
    'name_words': 'how many words of a substance name are compared; on the site a store of the words of names',
    'not_found': 'the 404 page; on the site the message for an unknown package number',
}


def twins(root):
    """[(Python name, JavaScript name)] of the functions and constants of the two sides with one name of two words or more: "one_per_vnr" and "onePerVnr"."""
    plain = lambda name: name.replace('_', '').casefold()
    python = {n for path in (root / 'scripts').glob('*.py') for n in re.findall(r'^(?:def )?([A-Za-z]\w*?_\w+)(?=\(| = )', path.read_text(encoding='utf-8'), re.M)}
    script = {n for path in (root / 'site').glob('*.js') for n in re.findall(r'^(?:async )?(?:function|const|let) (\w+)', path.read_text(encoding='utf-8'), re.M)}
    return sorted((a, b) for a in python for b in script if plain(a) == plain(b))


def rules():
    text = register_text()
    strengths, names = values(text, 'Vahvuus'), values(text, 'Kauppanimi')
    days = ['2027-01-01', '2027-02-30', '2028-02-29', '2027-02-29', '2027-1-1', '2027-01-01T00:00', ' 2027-01-01', '2027-13-01', '0000-00-00', '', None, 'x']
    ends = combinations(EndingDate=[*DAYS, '', '2026-02-30', None], market_exit=[*DAYS, '', '2026-02-30', None], removed_on=['', '2026-12-05'], market_left=[True, False, None])
    chosen = lambda rows: [rows.index(e) for e in triage.one_per_vnr(rows)]
    same_space = '.replace(/\\u00a0/g, " ")'
    banners = sources()
    return [
        Rule('real_day', 'parsedDate', days, lambda x: triage.real_day(x) and triage.real_day(x).isoformat(), 'x => parsedDate(x)?.toISOString().slice(0, 10)'),
        Rule('one_per_vnr', 'onePerVnr', lists(), chosen, 'rows => onePerVnr(rows).map(e => rows.indexOf(e))'),
        Rule('standing_notice', 'lookup', package_notices(), lambda rows: calendars.standing_notice(rows)['id'], 'rows => lookup("111111", {events: rows}).events[0].id',
             known=('two notices that differ only in the number', lambda rows, a, b: len({json.dumps({k: v for k, v in rows[i].items() if k not in ('id', 'NordicArticleNumber')}, sort_keys=True) for i in (a, b)}) == 1)),
        Rule('representative', 'packageNumber', [[e for e in rows if e['removed_on']] for rows in package_notices() if any(e['removed_on'] for e in rows)],
             lambda rows: medicine_pages.representative(rows)['id'], 'rows => lookup("111111", {events: rows}).events[0].id'),
        Rule('published_notices', 'packageMatches', [numbered()], published,
             'rows => Object.fromEntries([...new Set(rows.flatMap(e => [e.NordicArticleNumber, packageNumber(e), ...(e.package_aliases || [])]))].sort().map(n => [n, rows.filter(e => packageMatches(e, n)).map(e => e.id)]))'),
        Rule('shown_exit', 'endShown', ends, lambda e: [bool(triage.shown_exit(e)), bool((triage.shown_exit(e) or (0, 0))[1])],
             'e => { const x = endShown(e, "estimate"); return [x.exit, x.label === copy.en.leftLabel]; }'),
        Rule('notice_html', 'statusOf', [[e, day] for e in notices() for day in DAYS], lambda x: 'grp-off' in pilot_pages.notice_html(*x), '([e, day]) => statusOf(e, Date.parse(day)) === "soon"'),
        Rule('summary', 'filterPackages', current_lists(), lambda x: [(found := slices.summary(x[0], {'snapshot_date': x[1]}))['short_now'], found['expected_soon'], found['expected_soon'] + found['expected_later']],
             f'([rows, day]) => [{{status: "now"}}, {{status: "soon", within: "{soon_link()}"}}, {{status: "soon"}}].map(f => filterPackages(rows, f, Date.parse(day)).length)'),
        Rule('SOON_DAYS', 'SOON_DAYS', [0], lambda _: slices.SOON_DAYS, '() => SOON_DAYS'),
        Rule('STALE_DAYS', 'STALE_DAYS', [0], lambda _: source_age.STALE_DAYS, '() => STALE_DAYS'),
        Rule('stale_reasons', 'staleSources', banners, lambda m: [[r['file'], r['date']] for r in source_age.stale_reasons(m['source_metadata'], date(2026, 12, 5))],
             'm => staleSources(m.source_metadata, Date.UTC(2026, 11, 5)).map(x => [x.file, x.date])'),
        Rule('stale_banner', 'renderChrome', banners, banner, 'm => { renderChrome(m); return [$("stale").hidden, $("stale-text").textContent]; }',
             scripts=(*LIB, 'laake.js'), lang='fi', days=[m['generated_at'] for m in banners]),
        Rule('CHECK_STALE_DAYS', 'freshnessInfo', [(date(2026, 12, 5) - timedelta(days=n)).isoformat() for n in range(6)], lambda day: (date(2026, 12, 5) - date.fromisoformat(day)).days > pilot_pages.CHECK_STALE_DAYS,
             'day => freshnessInfo({last_checked: day}, 0, Date.UTC(2026, 11, 5)).stale'),
        Rule('STRENGTH_WORDS', 'strengthWords', [0], lambda _: packs.STRENGTH_WORDS, '() => strengthWords'),
        *(Rule('strength_label STRENGTH_WORD', 'strengthText strengthWord', strengths, lambda s, lang=lang: packs.strength_label(s, lang), f's => strengthText({{strength: s}}){same_space}', lang=lang) for lang in ('en', 'fi')),
        *(Rule('name_with_strength', 'nameWithStrength', named(text), lambda x, lang=lang: packs.name_with_strength(x['name'], x['strength'], lang, x['pack']), f'e => nameWithStrength(e){same_space}', lang=lang,
               known=('a Finnish strength with a decimal that the name has too', lambda x, a, b, lang=lang: lang == 'fi' and '.' in x['strength'] and x['strength'].strip() in x['name']))
          for lang in ('en', 'fi')),
        *(Rule('date_text', 'dateText', ['2026-12-05', '2027-01-31', '2028-02-29'], lambda d, lang=lang: changes.date_text(d, lang), 'd => dateText(d)', lang=lang) for lang in ('en', 'fi')),
        Rule('days_between', 'daysBetween', [[a, b] for a in [*DAYS, '2026-03-28'] for b in [*DAYS, '2027-10-31']], lambda x: gaps.days_between(*x), '([a, b]) => daysBetween(Date.parse(a), Date.parse(b))'),
        Rule('form_key', 'formKey', spellings(text), lambda x: substances.form_key(x[0][0]) == substances.form_key(x[0][1]), '([, [a, b]]) => formKey(a) === formKey(b)'),
        Rule('name_html', 'nameHtml', names, lambda s: html.unescape(pilot_pages.name_html(s)), 's => nameHtml(s).replace(/&(amp|lt|gt|quot|#39);/g, (_, x) => ({amp: "&", lt: "<", gt: ">", quot: "\\"", "#39": "\'"}[x]))'),
        Rule('key', 'wordKey', [*names, *strengths, 'Crohn’s disease', "Crohn's  disease", 'ÄÄKKÖSET- ja-viivat', ' a´b`c '], word_groups.key, 's => wordKey(s)', scripts=(*LIB, 'words.js')),
        Rule('product', 'productOf', [{'name': n, 'strength': s} for n, s in zip(names, itertools.cycle(strengths))], word_groups.product, 'e => productOf(e)', scripts=(*LIB, 'words.js')),
        Rule('of_product', 'wordHas', products(text), lambda x: word_groups.of_product(word_groups.product(x), [x['product']], x['form']),
             'x => wordHas({rows: [0]}, {medicines: [["A"]], names: {0: [[x.product], []]}}, Object.assign({atc: "A"}, x))', scripts=(*LIB, 'words.js')),
        Rule('valid_code', 'validCode', ['0000', '1234', '123', '12345', '１２３４', '12a4', ' 1234', '1234\n', ''], group_pages.valid_code, 'x => validCode(x)', scripts=(*LIB, 'group.js')),
        Rule('detectLanguage', 'detectLanguage', [['fi'], ['sv', 'fi-FI', 'en'], ['EN-gb'], ['sv'], [], ['de', '']], None, 'list => detectLanguage({languages: list, language: list[0]})'),
    ]


def language_script(folder, inputs):
    """What site/language.js chooses for a browser with these languages. It is a script of its own, so it cannot use detectLanguage."""
    code = ('const fs = require("node:fs"), vm = require("node:vm"); const text = fs.readFileSync(process.argv[1], "utf8");'
            'console.log(JSON.stringify(JSON.parse(process.argv[2]).map(languages => { const root = {dataset: {}, classList: {add() {}}};'
            'vm.runInNewContext(text, {localStorage: {getItem: () => null}, navigator: {languages, language: languages[0]}, document: {documentElement: root}, window: {addEventListener() {}}, setTimeout() {}}); return root.lang; })))')
    return json.loads(subprocess.run(['node', '-e', code, str(folder / 'language.js'), json.dumps(inputs)], capture_output=True, text=True, encoding='utf-8', check=True).stdout)


def differences(rules, folder=None):
    """[(rule, input, the answer of Python, the answer of the page)] for every input on which the two sides differ."""
    cases = [{'scripts': r.scripts, 'js': r.ask_js, 'lang': r.lang, 'inputs': r.inputs, 'days': r.days} for r in rules]
    done = subprocess.run(['node', str(Path(__file__).with_name('parity.cjs'))], input=json.dumps({'folder': str(folder or ROOT / 'site'), 'cases': cases}), capture_output=True, text=True, encoding='utf-8', check=False)
    if done.returncode:
        raise RuntimeError(done.stderr[-3000:])
    out = []
    for rule, answers in zip(rules, json.loads(done.stdout), strict=True):
        ours = [rule.ask_python(x) for x in rule.inputs] if rule.ask_python else language_script(folder or ROOT / 'site', rule.inputs)
        out += [(rule, x, a, b) for x, a, b in zip(rule.inputs, ours, answers, strict=True) if a != b]
    return out


# ---- The comments that promise a second rule
SAME = r"same (?:limit |words |order )?(?:and )?(?:rule|limit|words|order|as)\b|\bis the same\b|\bhas the same\b|\bas (?:in |[a-zA-Z_]+ in |the \w+ page (?:finds|shows) )"
OTHER = {'.js': r'(?:scripts/)?\w+\.py\b|language\.js|lib\.js', '.py': r'(?:site/)?\w+\.js\b'}


COMMENT = {'.js': r'\s*(//|\*|/\*)', '.py': r'\s*#'}


def claims(root):
    """[(file, line number, the comment and the code that it is about)] of each comment that says that a rule of the other side is the same. The code is the line itself,
    or the first one after the comment; a text at the start of a function is about the function."""
    out = []
    for path in [*sorted((root / 'site').glob('*.js')), *sorted((root / 'scripts').glob('*.py'))]:
        lines, comment = path.read_text(encoding='utf-8').splitlines(), re.compile(COMMENT[path.suffix])
        for i, line in enumerate(lines):
            if not any(re.search(OTHER[path.suffix], sentence) and re.search(SAME, sentence) for sentence in re.split(r'(?<=[.;:)])\s', line)):
                continue
            first, last = i, i
            if comment.match(line):
                while first and comment.match(lines[first - 1]):
                    first -= 1
                while last + 1 < len(lines) and comment.match(lines[last]):
                    last += 1
            elif path.suffix == '.py' and not re.search(r'#', line):
                first = next((j for j in range(i, -1, -1) if re.match(r'\s*(def|class) ', lines[j])), 0)
            out.append((f'{path.parent.name}/{path.name}', i + 1, '\n'.join(lines[first:last + 1])))
    return out


def names_it(name, text):
    """Whether a text is about the function `name`. A name that is an ordinary word (key, product) counts only where it is defined, called or named with its file."""
    if re.search(r'[_A-Z]', name[1:]):
        return re.search(rf'\b{name}\b', text)
    return re.search(rf'\b(def|function|const|let) {name}\b|\b{name}\(|\.(js|py) {name}\b|\b{name} (in|of) \w+(/\w+)?\.(js|py)\b', text)


def unchecked(rules, root):
    """The claims, and the functions of one name, that no rule is about."""
    names = {name for r in rules for name in f'{r.python} {r.js}'.split()}
    alone = [(a, b) for a, b in twins(root) if not {a, b} & names and a.casefold() not in NOT_THE_SAME]
    return [(f'scripts/ and site/, {a} and {b}', '') for a, b in alone] + [(file, line) for file, line, text in claims(root) if not any(names_it(name, text) for name in names)]


def main():
    found, seen = [], set()
    checked = rules()
    for rule, given, ours, theirs in differences(checked):
        kind = rule.known[0] if rule.known and rule.known[1](given, ours, theirs) else ''
        if (rule.python, kind) not in seen:  # one finding for each rule and kind of difference; the first input shows why
            seen.add((rule.python, kind))
            found.append({'file': 'scripts/', 'rule': rule.python.split()[0], 'message': f'does not give the same answer as {rule.js.split()[0]} in site/' + (f' for {kind}' if kind else ''),
                          'where': f'for {json.dumps(given, ensure_ascii=False)[:400]} it is {str(ours)[:200]} and not {str(theirs)[:200]}'})
    found += [{'file': file, 'rule': 'unchecked-promise', 'message': 'two rules have one name, or a comment says that they are the same, and checks/parity.py does not compare them', 'where': str(line)}
              for file, line in unchecked(checked, ROOT)]
    print(json.dumps(found))


if __name__ == '__main__':
    main()
