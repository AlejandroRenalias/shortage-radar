"""Builds the site from data that was altered and checks the results: `python checks/altered.py` (two to four minutes, the builds run at the same time).

- `plain`: the data as it is.
- `shuffled`: the rows of the lists and of the register in another order. The site must stay the same as `plain`.
- `hard`: a second notice for a package, an edited start date, an upcoming shortage whose start has passed, a notice under an old package number, register records
  that disagree with each other or with themselves, an old record beside the one of today, two packages that only their form tells apart, an empty flag, a package that leaves the market before its estimated end, a package
  that the price list of Kanta does not have.
- `gap`: no saved lists for some weeks before the newest ones.
- `no_prices`: no saved price list of Kanta covers the day, as between two price periods.
- `docs`: other text in every file for which CI skips the page jobs, and new files where it skips those too. The site must stay the same as `plain`.

Every site must keep the rules of checks/built_rules.py and pass the audit of the medicine pages (scripts/audit_medicine_pages.py), which CI runs on the site of the day. The packages are chosen by what they are, never by number, so the check goes on working when the data changes.
A site that does not build, or that has lost a part that `plain` has, is a finding too.
A new list can bring a new kind of row at any time. So with `--base DIRECTORY`, a checkout of the base, only what its code does not give with the same data is a
failure: a pull request never fails for a fault that is there without it.
"""
import argparse
import csv
import hashlib
import io
import json
import lzma
import random
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import built_rules
import known
from built_rules import value

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_pages

EACH = 12       # packages for each kind of difficulty
FORM = 'injektioneste, voide'  # a form in Finnish words of the register that the site has no English name for
LONG_GAP = 20   # days without a list in `gap`


# ---- The source files
class Register:
    """The register as text: its records can be put in another order, copied and changed."""
    def __init__(self, text):
        self.head, self.packages, rest = self.cut(text, 'Pakkaus')
        self.middle, self.products, rest = self.cut(rest, 'Laakevalmiste')
        self.last, self.substances, self.tail = self.cut(rest, 'Laakeaine')

    @staticmethod
    def cut(text, tag):
        """(the text before the records of one kind, the records, the text after them)"""
        start, end = text.index(f'    <{tag} '), text.rindex(f'    </{tag}>\n') + len(f'    </{tag}>\n')
        records = [r + f'    </{tag}>\n' for r in text[start:end].split(f'    </{tag}>\n')[:-1]]
        if not all(r.startswith(f'    <{tag} ') for r in records):
            raise ValueError(f'the register has something between its records of {tag}')
        # A record without content closes itself (`<Laakeaine id="RES1"/>`), so it is still in front of the next one.
        records = [x for r in records for x in (re.split(f'(?<=\n)(?=    <{tag} )', r) if f'\n    <{tag} ' in r else [r])]
        return text[:start], records, text[end:]

    def text(self):
        return ''.join((self.head, *self.packages, self.middle, *self.products, self.last, *self.substances, self.tail))


def with_value(record, tag, new):
    return re.sub(f'<{tag}>[^<]*</{tag}>|<{tag}/>', f'<{tag}>{new}</{tag}>', record, count=1)


def with_form(product, new):
    """A copy of a product with the identifier `new` and the form FORM."""
    return re.sub(r'(<Laakemuoto [^>]*id=")[^"]*("[^>]*value=")[^"]*', r'\g<1>99999\g<2>' + FORM, re.sub(r'id="[^"]+"', f'id="{new}"', product, count=1), count=1)


def with_market(record, flag, entry, left):
    """The record with these market data; the dates can be missing in the original."""
    dates = f'<Kauppaantulopaiva>{entry}</Kauppaantulopaiva>' + (f'<Kaupastapoistumispaiva>{left}</Kaupastapoistumispaiva>' if left else '')
    return re.sub(r'<Kaupanolo>.*?</Kaupanolo>', f'<Kaupanolo><Kaupan>{flag}</Kaupan>{dates}</Kaupanolo>', record, count=1, flags=re.S)


def lists_of(folder):
    """[path] of the saved lists, oldest first."""
    return sorted((folder / 'data/snapshots').rglob('????-??-??.txt'), key=lambda p: p.stem)


def edit_list(path, change):
    """Rewrites one saved list: `change` gets its rows (lists of seven texts) and gives the new ones."""
    rows = list(csv.reader(io.StringIO(path.read_text(encoding='utf-8-sig')), delimiter=';'))
    out = io.StringIO()
    csv.writer(out, delimiter=';', quoting=csv.QUOTE_ALL, lineterminator='\n').writerows([rows[0], *change(rows[1:])])
    path.write_text(out.getvalue(), encoding='utf-8')


# ---- The alterations. Each gets the folder of the copy and its register.
def plain(folder, register):
    pass


def shuffled(folder, register):
    chance = random.Random(1)
    for records in (register.packages, register.products, register.substances):
        chance.shuffle(records)
    for path in lists_of(folder):
        edit_list(path, lambda rows: chance.sample(rows, len(rows)))


def repacked(data, change):
    """A Kanta release with another content: `change` gets the text of its file."""
    with zipfile.ZipFile(io.BytesIO(data)) as old:
        name = next(n for n in old.namelist() if n.lower().endswith('.xml'))
        content = old.read(name)
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as new:
        new.writestr(name, change(content))
    return packed.getvalue()


def releases_of(folder, day):
    """(the path of the list of the saved Kanta releases, the list, the ones that cover the day)"""
    path = folder / 'data/kanta/manifest.json'
    releases = json.loads(path.read_text(encoding='utf-8'))
    return path, releases, [r for r in releases if r['status'] == 'ok' and r['valid_from'] <= day <= r['valid_to']]


def without_prices(folder, numbers):
    """Takes packages out of the Kanta releases of the day."""
    path, releases, today = releases_of(folder, check_pages.build_day(folder))
    gone = re.compile(rb'\s*<Laakepakkaus>(?:(?!</Laakepakkaus>).)*?<Yksilointitunnus>(?:' + '|'.join(numbers).encode() + rb')<.*?</Laakepakkaus>', re.S)
    for release in today:
        file, extract = folder / 'data/kanta' / release['file'], folder / 'data/kanta' / release['extract']
        data = repacked(file.read_bytes(), lambda xml: gone.sub(b'', xml))
        file.write_bytes(data)
        release.update(size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), sha512=hashlib.sha512(data).hexdigest())
        extract.write_text(''.join(line for line in extract.read_text(encoding='utf-8').splitlines(True) if line[:6] not in numbers), encoding='utf-8')
    path.write_text(json.dumps(releases, indent=1) + '\n', encoding='utf-8')


def hard(folder, register):
    paths, products = lists_of(folder), {re.search(r'id="([^"]+)"', r)[1]: r for r in register.products}
    newest = {row[0]: row for row in csv.reader(io.StringIO(paths[-1].read_text(encoding='utf-8-sig')), delimiter=';')}
    before = {row[0] for row in csv.reader(io.StringIO(paths[-2].read_text(encoding='utf-8-sig')), delimiter=';')}
    day = date.fromisoformat(paths[-1].stem)
    records, groups = defaultdict(list), defaultdict(set)
    for i, r in enumerate(register.packages):
        if number := value(r, 'VNR-numero'):
            product = re.search(r'Laakevalmiste-ref="([^"]+)"', r)[1]
            records[number].append(i)
            if group := value(products.get(product, ''), 'Substituutioryhma'):
                groups[group].add(number)
    group_of = {n: g for g, numbers in groups.items() for n in numbers}
    listed, missing = [n for n in sorted(newest) if n in before and len(records[n]) == 1], []
    def take(what, numbers, n=EACH):
        """Some of the numbers, from the whole range, and never one that is used already. The data of a day can have none for `what`: that must not stop an unrelated change."""
        chosen = numbers[::max(1, len(numbers) // n)][:n]
        print(f'hard data: {len(chosen)} of {len(numbers)} {what}', file=sys.stderr)
        if not chosen:
            missing.append(what)
            print(f'::warning::checks/altered.py finds no package for "{what}": this difficulty is not checked')
            if len(missing) > 2:
                raise SystemExit(f'the register is not read as it should: no package for {", ".join(missing)}')
        listed[:] = [x for x in listed if x not in chosen]
        return chosen

    # Two notices of one package: an ongoing one beside one that has not started, and a second ongoing one of another company.
    double = take('two notices', listed)
    def second(rows):
        return rows + [[r[0], 'E' if i % 2 else 'K', (day + timedelta(9 if i % 2 else -9)).isoformat(), (day + timedelta(200)).isoformat(), r[4], r[5], 'Another Company Oy'] for i, r in enumerate(r for r in rows if r[0] in double and r[1] == 'K')]
    for path in paths[-3:]:
        edit_list(path, second)

    # The start date is edited in the newest list only: the notice is the same one.
    moved = take('edited start', [n for n in listed if newest[n][1] == 'K'])
    edit_list(paths[-1], lambda rows: [[r[0], r[1], (date.fromisoformat(r[2]) - timedelta(4)).isoformat(), *r[3:]] if r[0] in moved and r[2] else r for r in rows])

    # Fimea still calls a shortage upcoming on the days after its reported start.
    late = take('upcoming with a start that has passed', [n for n in listed if newest[n][1] == 'K'])
    for path in paths[-2:]:
        edit_list(path, lambda rows: [[r[0], 'E', (day - timedelta(2)).isoformat(), *r[3:]] if r[0] in late else r for r in rows])

    # Notices under the old number of their package.
    olds = Counter(o for r in register.packages for o in re.findall(r'<VanhaVNR>(\d{6})</VanhaVNR>', r))
    old_of = {n: old for n in listed for old in re.findall(r'<VanhaVNR>(\d{6})</VanhaVNR>', register.packages[records[n][0]])[:1] if olds[old] == 1 and old not in records and old not in newest}
    renamed = take('old number', [n for n in listed if n in old_of])
    for path in paths[-3:]:
        edit_list(path, lambda rows: [[old_of[r[0]] if r[0] in renamed else r[0], *r[1:]] for r in rows])

    # Two records of today that disagree: about a listed package (its size or its name), and about an alternative (whether it is sold).
    twins = set()
    def twin(number, change):
        twins.add(number)
        register.packages.append(change(register.packages[records[number][0]]))
    for i, number in enumerate(take('records that disagree about size or name', [n for n in listed if n in group_of and value(register.packages[records[n][0]], 'Kaupan') == '1'])):
        if i % 2:
            twin(number, lambda r: with_value(r, 'Pakkauskokoteksti', '3 x 77'))
        else:
            copy = re.sub(r'id="[^"]+"', f'id="TWIN{i}"', with_value(products[re.search(r'Laakevalmiste-ref="([^"]+)"', register.packages[records[number][0]])[1]], 'Kauppanimi', 'Another Name'), count=1)
            register.products.append(copy)
            twin(number, lambda r, i=i: re.sub(r'Laakevalmiste-ref="[^"]+"', f'Laakevalmiste-ref="TWIN{i}"', r, count=1))
    others = sorted({n for x in listed if x in group_of for n in groups[group_of[x]] if n not in newest and len(records[n]) == 1 and value(register.packages[records[n][0]], 'Kaupan') == '1'})
    for number in take('alternatives with records that disagree', others, 3 * EACH):
        twin(number, lambda r: with_market(r, 0, value(r, 'Kauppaantulopaiva') or '2020-01-01', ''))

    # The price list does not have a listed package, and the records of another package of its group disagree.
    neighbours = {n: next((x for x in others if x not in twins and group_of[x] == group_of[n]), '') for n in listed if n in group_of}
    unpriced = take('not in the price list', [n for n, other in neighbours.items() if other])
    without_prices(folder, unpriced)
    for number in unpriced:
        if neighbours[number] not in twins:
            twin(neighbours[number], lambda r: with_market(r, 0, value(r, 'Kauppaantulopaiva') or '2020-01-01', ''))

    # A second record of a listed package that left the market long ago, with another pack size and form.
    for i, number in enumerate(take('old record beside the one of today', [n for n in listed if value(register.packages[records[n][0]], 'Kaupan') == '1'])):
        register.products.append(with_form(products[re.search(r'Laakevalmiste-ref="([^"]+)"', register.packages[records[number][0]])[1]], f'OLD{i}'))
        twin(number, lambda r, i=i: with_market(with_value(re.sub(r'Laakevalmiste-ref="[^"]+"', f'Laakevalmiste-ref="OLD{i}"', r, count=1), 'Pakkauskokoteksti', '7'), 0, '1999-01-04', '2001-01-01'))

    # One substance with its words in two orders, under two codes that no other package has: one package leaves the market next week, the other one stays.
    substance = {re.search(r'id="([^"]+)"', r)[1]: r for r in register.substances}
    single = lambda n: re.findall(r'Laakeaine-ref="([^"]+)"', register.packages[records[n][0]])
    product_of = lambda n: products[re.search(r'Laakevalmiste-ref="([^"]+)"', register.packages[records[n][0]])[1]]
    code_of = lambda n: (re.search(r'<ATC-koodi [^>]*id="([^"]*)"', product_of(n)) or ['', ''])[1]
    codes, used = Counter(re.findall(r'<ATC-koodi [^>]*id="([^"]*)"', ''.join(register.products))), records.keys() | newest.keys() | olds.keys()
    free = (n for n in (f'{i:06d}' for i in range(999999, 900000, -7)) if n not in used)
    for i, number in enumerate(take('substance with its words in two orders', [n for n in others if n not in twins and len(single(n)) == 1 and len(code_of(n)) == 7], 3)):
        pack, ref = register.packages[records[number][0]], single(number)[0]
        product = re.search(r'Laakevalmiste-ref="([^"]+)"', pack)[1]
        code = code_of(number)
        for j, name in enumerate((f'Radarium exemplare{"abc"[i]}', f'Exemplare{"abc"[i]} radarium')):
            new, own = f'WORDS{i}{j}', next(c for c in (f'{code[:5]}{k:02d}' for k in range(99, -1, -1)) if c not in codes)
            codes[own] += 1
            register.substances.append(re.sub(r'(<Aine [^>]*value=")[^"]*', rf'\g<1>{name}', substance[ref].replace(f'id="{ref}"', f'id="{new}"', 1), count=1))
            register.products.append(re.sub(r'(<ATC-koodi [^>]*id=")[^"]*("[^>]*value=")[^"]*', rf'\g<1>{own}\g<2>radarium', with_value(with_value(products[product].replace(f'id="{product}"', f'id="{new}"', 1), 'Kauppanimi', f'Radarina {i}{j}'), 'Substituutioryhma', ''), count=1))
            copy = with_value(pack.replace(f'Laakevalmiste-ref="{product}"', f'Laakevalmiste-ref="{new}"').replace(f'Laakeaine-ref="{ref}"', f'Laakeaine-ref="{new}"'), 'VNR-numero', next(free))
            copy = re.sub(r'<VanhaVNR>\d*</VanhaVNR>', '', copy)
            register.packages.append(copy if j else with_market(copy, 1, '2020-01-01', (day + timedelta(6)).isoformat()))

    # A package with the name, strength and size of a listed one and another form, for which the site has no English name: the form alone tells the two apart. It is in no group.
    second_form = {}
    for i, number in enumerate(take('the same name, strength and size in another form', [n for n in listed if n not in twins])):
        pack, product = register.packages[records[number][0]], product_of(number)
        register.products.append(with_value(with_form(product, f'FORM{i}'), 'Substituutioryhma', ''))
        second_form[number] = next(free)
        copy = with_value(re.sub(r'Laakevalmiste-ref="[^"]+"', f'Laakevalmiste-ref="FORM{i}"', pack, count=1), 'VNR-numero', second_form[number])
        register.packages.append(re.sub(r'<VanhaVNR>\d*</VanhaVNR>', '', copy))
    for path in paths[-3:]:
        edit_list(path, lambda rows: rows + [[second_form[r[0]], *r[1:]] for r in rows if r[0] in second_form])

    # The register does not say whether a package is sold.
    for number in take('no market flag', [n for n in others if n not in twins]):
        i = records[number][0]
        register.packages[i] = with_value(register.packages[i], 'Kaupan', '')

    # A listed package leaves the market before its estimated end, and one has left it.
    leaving = take('leaves before its estimated end', [n for n in listed if newest[n][3] > (day + timedelta(20)).isoformat() and value(register.packages[records[n][0]], 'Kaupan') == '1'])
    for i, number in enumerate(leaving):
        at = records[number][0]
        register.packages[at] = with_market(register.packages[at], 1 if i % 2 else 0, '2020-01-01', (day + timedelta(10 if i % 2 else -10)).isoformat())

    # A record that does not agree with itself (it is sold, and it left the market last week), and one that leaves today; of listed packages and of others.
    more = [n for n in others if n not in twins and value(register.packages[records[n][0]], 'Kaupan') == '1']
    for i, number in enumerate(take('record that does not agree with itself, listed', [n for n in listed if value(register.packages[records[n][0]], 'Kaupan') == '1']) + take('record that does not agree with itself, not listed', more)):
        at = records[number][0]
        register.packages[at] = with_market(register.packages[at], 1, '2020-01-01', (day - timedelta(7 * (i % 2))).isoformat())


def gap(folder, register):
    paths = lists_of(folder)
    for path in paths[:-2]:
        if (date.fromisoformat(paths[-2].stem) - date.fromisoformat(path.stem)).days <= LONG_GAP:
            path.unlink()


def no_prices(folder, register):
    path, releases, today = releases_of(folder, check_pages.build_day(folder))
    left = [r for r in releases if r not in today]
    if not left:
        raise ValueError('data/kanta/manifest.json has no release for another day')
    path.write_text(json.dumps(left, indent=1) + '\n', encoding='utf-8')


def docs(folder, register):
    """Every file that the page jobs are skipped for (scripts/docs_only.py) is changed, and a new one is added where a new one is skipped too."""
    folders = {p.parent for p in folder.rglob('*') if p.is_file() and '.git' not in p.parts}
    new = [p / name for p in folders for name in ('README.md', 'LICENSE') if not (p / name).exists()]
    paths = {p.relative_to(folder).as_posix(): p for p in [*new, *folder.rglob('*')] if (p in new or p.is_file()) and '.git' not in p.parts}
    done = subprocess.run([sys.executable, '-c', 'import json, sys; sys.path.insert(0, sys.argv[1]); from docs_only import docs_only; print(json.dumps([p for p in json.load(sys.stdin) if docs_only([("M", p)])]))',
                           str(folder / 'scripts')], input=json.dumps(sorted(paths)), capture_output=True, text=True, check=True)
    for name in json.loads(done.stdout):
        with paths[name].open('ab') as f:
            f.write(b'\nA line that no page may show.\n')


ALTERATIONS = (plain, shuffled, hard, gap, no_prices, docs)


# ---- Building and comparing
def build(source, folder, alteration):
    """A copy of the checkout `source` with the data of ROOT, altered, and its site."""
    check_pages.stage(source, ROOT, folder)
    with lzma.open(ROOT / 'data/register/baseline.xml.xz', 'rt', encoding='utf-8') as f:
        register = Register(f.read())
    alteration(folder, register)
    (folder / 'data/source/register.xml').write_text(register.text(), encoding='utf-8')
    facts = json.loads((ROOT / 'data/register/baseline.json').read_text(encoding='utf-8'))
    (folder / 'data/source/register-metadata.json').write_text(json.dumps({k: facts[k] for k in ('register_last_modified', 'register_date', 'register_file')}), encoding='utf-8')
    done = subprocess.run([sys.executable, '-c', 'import sys; sys.path[:0] = [sys.argv[1]]; from pathlib import Path; import check_pages; check_pages.build(Path(sys.argv[2]))', str(ROOT / 'scripts'), str(folder)],
                          capture_output=True, text=True, encoding='utf-8', check=False)
    if done.returncode:
        print(f'The site does not build from the {alteration.__name__} data:\n{done.stdout[-1500:]}{done.stderr[-3000:]}', file=sys.stderr)
        shutil.rmtree(folder / 'site', ignore_errors=True)  # a part of a site is not judged
        last = (done.stderr.strip().splitlines() or ['no message'])[-1]
        return [{'rule': 'the_site_builds', 'file': 'scripts/', 'message': f'does not build: {re.sub(r"[0-9]+", "#", last)[:160]}', 'where': last[:400]}]
    audited = audit(folder)
    # A part of the site that the build leaves out only gives a warning. That is right on the day, and a finding here, unless the altered data asks for it: for that
    # `lost_parts` compares the files.
    return audited if alteration in (hard, gap, no_prices) else audited + [{'rule': 'the_build_leaves_nothing_out', 'file': 'scripts/', 'message': re.sub(r'\d+', '#', line.removeprefix('::warning::'))[:160], 'where': line[:400]}
            for line in done.stdout.splitlines() if line.startswith('::warning::')]


def audit(folder):
    """What the audit of the medicine pages finds. A fault that is there with data that can come on any day would stop every pull request on that day."""
    done = subprocess.run([sys.executable, 'scripts/audit_medicine_pages.py'], cwd=folder, capture_output=True, text=True, encoding='utf-8', check=False)
    found = [line for line in done.stdout.splitlines() if re.search(r': found .*, expected |: cannot verify ', line)]
    if 'Traceback (most recent call last)' in done.stderr:
        last = done.stderr.strip().splitlines()[-1]
        return [{'rule': 'the_audit_agrees', 'file': 'scripts/', 'message': f'the audit of the medicine pages stops: {re.sub(r"[0-9]+", "#", last)[:160]}', 'where': last[:400]}]
    if done.returncode and not found:
        raise SystemExit(f'the audit of the medicine pages failed without a reason: {done.stdout[-300:]}{done.stderr[-1500:]}')
    # "laake/imigran.html: 012345 register substance: found ...": the kind of the page and the name of the fact.
    return [{'rule': 'the_audit_agrees', 'file': kind_of(line.split(': ')[0]), 'message': re.sub(r'[0-9]+', '#', re.split(r': found |: cannot ', line.split(': ', 1)[1])[0])[:160], 'where': line[:400]} for line in found]


def unordered(x):
    """A value without the order of its lists. What a page shows in the order of the file is put in order by the page."""
    if isinstance(x, dict):
        return tuple(sorted((k, unordered(v)) for k, v in x.items()))
    if isinstance(x, list):
        return tuple(sorted((unordered(v) for v in x), key=repr))
    return x


def without(rows, others):
    """The rows that `others` does not have, or has less often."""
    left, out = Counter(map(unordered, others)), []
    for x in rows:
        if left[unordered(x)]:
            left[unordered(x)] -= 1
        else:
            out.append(x)
    return out


def differences(a, b, path=''):
    """The places in which two values differ, without numbers in the names: `days[].new[].vnr`."""
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(a.keys() | b.keys()):
            yield from differences(a.get(k), b.get(k), f'{path}.{"#" if any(c.isdigit() for c in k) else k}'.lstrip('.'))
    elif isinstance(a, list) and isinstance(b, list) and unordered(a) != unordered(b):
        only_a, only_b = without(a, b), without(b, a)
        if len(only_a) == len(only_b) and all(isinstance(x, dict | list) for x in only_a + only_b):
            for x, y in zip(sorted(only_a, key=lambda v: repr(unordered(v))), sorted(only_b, key=lambda v: repr(unordered(v)))):
                yield from differences(x, y, f'{path}[]')
        else:
            yield f'{path}[]', f'{str(only_a[:2])[:200]} and {str(only_b[:2])[:200]}'
    elif unordered(a) != unordered(b):
        yield path, f'{str(a)[:200]!r} and {str(b)[:200]!r}'


# What is altered in the sites that must be the same as `plain`: (the rule, what a place in a file then depends on).
SAME = {'shuffled': ('the_order_of_the_rows_changes_nothing', 'the order of the rows'), 'docs': ('what_ci_skips_changes_nothing', 'a file for which CI skips the page jobs')}


def same_site(one, other, rule, what):
    """The findings of a site that must be the same as `plain`: each place in the files that is not."""
    names = {p.relative_to(folder).as_posix() for folder in (one, other) for p in folder.rglob('*') if p.is_file()}
    for name in sorted(names):
        a, b = one / name, other / name
        kind = re.sub(r'/[^/]+\.', '/*.', name) if '/' in name else name
        found = []
        if not (a.exists() and b.exists()):
            found = [('', f'only in one of the two sites: {name}')]
        elif a.read_bytes() != b.read_bytes():
            if name.endswith('.json'):
                found = list(differences(*(json.loads(p.read_text(encoding='utf-8')) for p in (a, b))))
            else:
                lines = [p.read_bytes().decode('utf-8', 'replace').splitlines() for p in (a, b)]
                if only := without(*lines) or without(*lines[::-1]):
                    found = [('', f'{only[0][:200]!r} is only in one, or more often')]
        for place, example in found:
            yield {'rule': rule, 'file': kind, 'message': f'{place or "the text"} depends on {what}', 'where': f'{name}: {example}'}


def kind_of(name):
    return re.sub(r'/[^/]+$', '/*', name) if '/' in name else name


def lost_parts(one, other):
    """The findings of data that was made difficult: each kind of file that `plain` has and this site has not. The build leaves a part out when it stops halfway."""
    here, there = ({kind_of(p.relative_to(folder).as_posix()) for p in folder.rglob('*') if p.is_file()} for folder in (one, other))
    for name in sorted(here - there if there else ()):
        yield {'rule': 'the_build_leaves_nothing_out', 'file': name, 'message': 'is not there with data that is hard to read', 'where': name}


def findings(source, alterations=ALTERATIONS, keep=None):
    with tempfile.TemporaryDirectory(prefix='altered-', ignore_cleanup_errors=True) as folder, ThreadPoolExecutor() as pool:
        folder = keep or folder
        copies = {a.__name__: Path(folder) / a.__name__ for a in alterations}
        out = dict(zip(copies, pool.map(lambda a: build(source, copies[a.__name__], a), alterations)))
        sites = {name: folder / 'site' for name, folder in copies.items() if (folder / 'site').exists()}
        for name, site in sites.items():
            out[name] = out[name] + built_rules.findings(copies[name])
            if 'plain' in sites and name != 'plain':
                out[name] += same_site(sites['plain'], site, *SAME[name]) if name in SAME else lost_parts(sites['plain'], site) if name != 'no_prices' else []
        return [known.Finding('built', **f)._replace(where=f'{name} data: {f["where"]}') for name, found in out.items() for f in found]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=ROOT, help='the checkout whose site is checked; the data is always that of this checkout')
    parser.add_argument('--base', type=Path, help='a checkout of the base: a finding that its code also has is no failure')
    parser.add_argument('--only', help=f'some of the alterations, with commas ({", ".join(a.__name__ for a in ALTERATIONS)}); `plain`, which the others are compared with, always comes along')
    parser.add_argument('--keep', type=Path, help='an empty folder for the altered copies, to look at them afterwards')
    known.add_part(parser)
    known.add_options(parser)
    args = parser.parse_args()
    chosen = known.some_of({a.__name__: a for a in ALTERATIONS}, args, always=('plain',))
    # `plain` is in every part: the others are compared with it.
    alterations = [plain, *known.part_of([a for a in chosen if a is not plain], args)]
    of_base = (lambda: findings(args.base.resolve(), alterations)) if args.base else None
    return known.report_data(findings(args.root.resolve(), alterations, args.keep), ['built'], of_base, args.add_known, args.forget_fixed)


if __name__ == '__main__':
    sys.exit(main())
