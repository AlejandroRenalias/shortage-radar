"""What must be true of every built site, read from the files of site/ and compared with the source files that it was built from.

A rule is a function of a `Site` that yields (file, what is wrong, an example). It knows the format of the files, never the way in which the build made them, so
the same rule holds after a rewrite of the build. checks/altered.py runs all of them on the real data and on data that was made difficult.

A new data file is a finding (`every_data_file_is_checked`) until a rule reads it or UNCHECKED says why none does.
"""
import csv
import hashlib
import json
import re
import traceback
from collections import Counter, defaultdict
from datetime import date
from functools import cache, cached_property
from pathlib import Path

RULES = []


def rule(function):
    RULES.append(function)
    return function


def days_between(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


class Site:
    def __init__(self, root):
        self.root, self.site = Path(root), Path(root) / 'site'
        self.read = set()
        # Days between two saved lists; nothing is known about a longer time. The one place where the limit is set.
        self.longest_gap = int(re.search(r'^MAX_GAP_DAYS = (\d+)$', (self.root / 'scripts/gaps.py').read_text(encoding='utf-8'), re.M)[1])

    @cache
    def json(self, name):
        self.read.add(name)
        path = self.site / name
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None

    def shards(self, folder):
        for path in sorted((self.site / folder).glob('*.json')):
            yield f'{folder}/*.json', self.json(f'{folder}/{path.name}')

    # ---- The truth: Fimea's lists as they were saved
    @cached_property
    def lists(self):
        """{day: {package number: 'K' or 'E'}} of every saved list. K, when one of its notices is ongoing."""
        out = {}
        for path in sorted((self.root / 'data/snapshots').rglob('????-??-??.txt'), key=lambda p: p.stem):
            with path.open(encoding='utf-8-sig', newline='') as f:
                rows = list(csv.DictReader(f, delimiter=';'))
            day = out.setdefault(path.stem, {})
            for row in rows:
                number = row['NordicArticleNumber'].strip()
                day[number] = 'K' if 'K' in (row['Valid'].strip(), day.get(number)) else 'E'
        return out

    @cached_property
    def days(self):
        return sorted(self.lists)

    @cached_property
    def today(self):
        return self.lists[self.days[-1]]

    @cached_property
    def events(self):
        return self.json('data.json')['events']

    @cached_property
    def owner(self):
        """{number of a notice: the number that its package has now}"""
        return {e['NordicArticleNumber']: e.get('package_vnr') or e.get('current_vnr') or e['NordicArticleNumber'] for e in self.events}

    @cached_property
    def listed_days(self):
        """{package: the days on which a list has it}, under the number of the notice and under the number that the package has now."""
        out = defaultdict(set)
        for day, rows in self.lists.items():
            for number in rows:
                out[number].add(day)
                out[self.owner.get(number, number)].add(day)
        return out

    @cached_property
    def card_days(self):
        """The same for the history cards, where an older number has the card of its package. Everywhere else it has the days of its own notices only."""
        days = self.listed_days
        return days | {number: days[self.owner[e['NordicArticleNumber']]] for e in self.events for number in (e['NordicArticleNumber'], *e.get('package_aliases', []))}

    def days_in(self, file, number):
        """The days on which the lists have the package that this file calls `number`."""
        return (self.card_days if file == 'h/*.json' else self.listed_days).get(number, set())

    def is_listed(self, number, file=''):
        return self.days[-1] in self.days_in(file, number)

    def between(self, first, last):
        return [d for d in self.days if first <= d <= last]

    def notices(self):
        """(file, notice) of every notice in every data file, also in files that are new: a dict with the number of a notice."""
        def walk(x):
            if isinstance(x, dict):
                if 'NordicArticleNumber' in x:
                    yield x
                for v in x.values():
                    yield from walk(v)
            elif isinstance(x, list):
                for v in x:
                    yield from walk(v)
        for path in sorted(self.site.rglob('*.json')):
            name = path.relative_to(self.site).as_posix()
            if '"NordicArticleNumber"' in path.read_text(encoding='utf-8'):
                for notice in walk(self.json(name)):
                    yield re.sub(r'/[^/]+\.json', '/*.json', name), notice


@rule
def a_notice_is_listed_only_on_days_when_a_list_has_it(s):
    for file, e in s.notices():
        number, spans = e['NordicArticleNumber'], e.get('spans')
        there = s.listed_days.get(number, set())
        for span in spans or [{'first_seen': e['first_seen'], 'last_seen': e['last_seen']}] if 'last_seen' in e else []:
            inside = s.between(span['first_seen'], span['last_seen'])
            if missing := [d for d in inside if d not in there]:
                if spans or not e.get('gaps'):
                    yield file, 'a notice is said to be listed on a day whose list does not have the package', f'{number} on {missing[0]}'
            elif spans and any(days_between(a, b) > s.longest_gap for a, b in zip(inside, inside[1:])):
                yield file, 'a notice is said to be listed all through a long time without a saved list', f'{number} {span}'
        if 'removed_on' in e and (e['removed_on'] is None) and number not in s.today:
            yield file, 'a notice is said to be on the list and is not', number


@rule
def every_listed_package_is_in_the_lists_of_the_site(s):
    with (s.site / 'shortages.csv').open(encoding='utf-8-sig', newline='') as f:
        table = {row['VNR'] for row in csv.DictReader(f)}
    found = {'shortages.csv': table, 'current.json': {e['NordicArticleNumber'] for e in s.json('current.json')['events']}, 'data.json': {e['NordicArticleNumber'] for e in s.events if e['removed_on'] is None},
             'p/*.json': {e['NordicArticleNumber'] for _, shard in s.shards('p') for e in shard['events'] if e['removed_on'] is None}}
    for file, numbers in found.items():
        for number in numbers ^ set(s.today):
            yield file, 'does not have the packages of the newest list', number
    before = {e['NordicArticleNumber'] for e in s.json('removed.json')['events']}
    for number in before & set(s.today):
        yield 'removed.json', 'says that a listed package has left the list', number


def cards_of(shard):
    """[(number, history card)] of the cards that are there. In place of a card that does not agree with its sources the build writes the reason."""
    return [(number, card) for number, card in shard['packages'].items() if 'withheld' not in card]


@rule
def no_history_card_is_withheld(s):
    for file, shard in s.shards('h'):
        for number in sorted(shard['packages'].keys() - dict(cards_of(shard)).keys()):
            yield file, 'a history card is left out because it does not agree with its sources', f"{number}: {shard['packages'][number]['withheld']}"


def marks(s):
    """(file, package number, whether the file says that it is on the list now)"""
    for file, shard in s.shards('g'):
        for group in shard['groups'].values():
            for p in group.get('packages', []):  # a group that the build withholds has no packages
                yield file, p['vnr'], p['listed']
    for file, shard in s.shards('p'):
        for group in shard['groups'].values():
            for p in group['available']:
                yield file, p['vnr'], False
            for p in group['short']:
                yield file, p['vnr'], p['listed']
    for file, shard in s.shards('a'):
        for page in shard['pages'].values():
            for p in packs_of(page):
                yield file, p['vnr'], bool(p.get('on'))
    for page in s.json('boxes.json')['pages'].values():
        for row in page[5]:
            if len([c for c in row[3] if c != '0']) != len(row[4] if len(row) > 4 else []):
                yield 'boxes.json', row[0], None
            for number in row[4] if len(row) > 4 else []:
                yield 'boxes.json', number, True
    stress = s.json('stress.json')
    for p in stress['packs'] if stress else []:
        yield 'stress.json', p[0], p[5] == 0
    day_map = s.json('map.json')
    for p in day_map['packs'] if day_map else []:
        yield 'map.json', p[0], len(day_map['days']) in p[5][1::3]
    for file, shard in s.shards('h'):
        for number, card in cards_of(shard):
            yield file, number, card['left'] is None
    for match in s.json('critical.json')['matches']:
        yield 'critical.json', match['vnr'], True


@rule
def the_files_agree_about_the_market(s):
    """Whether a package is on the market, and when it leaves it, is said by many files. No two of them may say different things."""
    said, leaves = defaultdict(dict), defaultdict(dict)
    def date_of(file, number, day):
        if day:
            leaves[number][file] = day
    for file, shard in s.shards('p'):
        for number, state in shard['market'].items():
            said[number][file] = state == 'yes'
        for number, day in shard.get('leaves', {}).items():
            date_of(file, number, day)
        for group in shard['groups'].values():
            for p in group['available']:
                said[p['vnr']]['p/*.json (alternatives)'] = True
    for file, shard in s.shards('g'):
        for group in shard['groups'].values():
            for p in group.get('packages', []):
                if p['alt']:
                    said[p['vnr']][file] = True
    for file, shard in s.shards('a'):
        for page in shard['pages'].values():
            for p in packs_of(page):
                if p.get('left') or not p.get('on'):
                    said[p['vnr']][file] = not p.get('left')
                date_of(file, p['vnr'], not p.get('left') and p.get('leaves'))
            for p in page.get('gone', []):
                said[p['vnr']][file] = False
    stress, briefing = s.json('stress.json'), s.json('briefing.json')
    for p in stress['packs'] if stress else []:
        if p[5] == 1:
            said[p[0]]['stress.json'] = True
    for file, notices in (('current.json', s.json('current.json')['events']), ('removed.json', s.json('removed.json')['events'])):
        for e in notices:
            number = s.owner.get(e['NordicArticleNumber'], e['NordicArticleNumber'])
            if e.get('left_market') or e.get('market_left'):
                said[number][file] = False
            date_of(file, number, e.get('leaves') or (e.get('market_exit') if e.get('market_left') is False else None))
    for row in briefing['leaving']['ahead'] if briefing and briefing.get('leaving') else []:
        date_of('briefing.json', row['vnr'], row['exit'])
    for number, by_file in said.items():
        if len(set(by_file.values())) > 1:
            yield ' and '.join(sorted(f for f, v in by_file.items() if v)[:1] + sorted(f for f, v in by_file.items() if not v)[:1]), 'the first says that a package is on the market, and the second that it is not', number
    for number, by_file in leaves.items():
        if off := [f for f, v in said[number].items() if not v]:
            yield ' and '.join([sorted(by_file)[0], off[0]]), 'the first says that a package leaves the market, and the second that it is not on it', number
        if len(set(by_file.values())) > 1:
            yield ' and '.join(sorted(by_file)), 'do not give the same date on which a package leaves the market', f'{number}: {by_file}'
    for e in s.json('current.json')['events']:
        day = next(iter(leaves.get(s.owner.get(e['NordicArticleNumber'], e['NordicArticleNumber']), {}).values()), None)
        if day and e['EndingDate'] and day <= e['EndingDate'] and not e.get('market_exit'):
            yield 'current.json', 'a notice does not say that its package leaves the market before the estimated end', e['NordicArticleNumber']


@rule
def the_last_package_has_no_other(s):
    """The briefing calls a package the last with its ingredient only when the medicine page has no other one that stays."""
    briefing, pages = s.json('briefing.json'), {code: page for _, shard in s.shards('a') for code, page in shard['pages'].items()}
    for row in briefing['leaving']['ahead'] if briefing and briefing.get('leaving') else []:
        page = pages.get(row['atc'])
        # The same medicine can have more than one code: the page links to the others, or they have the same name.
        same = [page, *(pages[x['atc']] for x in page.get('also', [])), *(x for x in pages.values() if x['fi'].casefold() == page['fi'].casefold())] if page else []
        others = [p['vnr'] for x in same for p in packs_of(x) if not p.get('leaves') or p['leaves'] > row['exit']]
        if row['last'] and others:
            yield 'briefing.json', 'calls a package the last with its ingredient, and the medicine page has another', f"{row['vnr']} and {others[0]}"


@rule
def the_last_package_shares_its_substance_with_no_other(s):
    """The same in the register: no package that stays on the market has a substance with the same words, in any order."""
    briefing = s.json('briefing.json')
    last = [row for row in (briefing['leaving']['ahead'] if briefing and briefing.get('leaving') else []) if row['last']]
    if not last:
        return
    records, names = read_register(s.root)
    for row in last:
        others = [n for n, theirs in names.items() if n != row['vnr'] and theirs & names[row['vnr']] and any(r[2][5] == '1' and (not r[1] or r[1] > row['exit']) for r in records[n])]
        if others:
            yield 'briefing.json', 'calls a package the last with its ingredient, and the register has another on the market', f"{row['vnr']} and {others[0]}"


def value(record, tag):
    """The text of an element of the register, or its id when it is a choice from one of the lists of the register."""
    found = re.search(f'<{tag}(?:>([^<]*)</{tag}>|\\s[^>]*?\\bid="([^"]*)")', record)
    return ' '.join((found[1] or found[2] or '').split()) if found else ''


def register_of(root):
    return read_register(root)[0]


@cache
def read_register(root):
    """({package number: [(day of entry, day of leaving, (group, name, strength, holder, pack size, on the market, short), its older numbers)]}, one for each record,
    {package number: the substances of its records, each as the set of its words}). Read as text: the file has 225 MB."""
    text = (root / 'data/source/register.xml').read_text(encoding='utf-8')
    packages, products = text[:text.rindex('</Pakkaus>')].split('</Pakkaus>'), text[text.index('<Laakevalmiste '):text.rindex('</Laakevalmiste>')].split('</Laakevalmiste>')
    about = {re.search(r'<Laakevalmiste id="([^"]+)"', r)[1]: tuple(value(r, tag) for tag in ('Substituutioryhma', 'Kauppanimi', 'Vahvuus', 'Haltija')) for r in products}
    substance = {m[1]: frozenset(re.findall(r'\w+', m[2].casefold())) for m in re.finditer(r'<Laakeaine id="([^"]+)"(?:(?!</Laakeaine>).)*?<Aine [^>]*value="([^"]*)"', text[text.rindex('</Laakevalmiste>'):], re.S)}
    out, names = defaultdict(list), defaultdict(set)
    for r in packages:
        if number := value(r, 'VNR-numero'):
            names[number] |= {substance[x] for x in re.findall(r'<Pakkaus_Laakeaine Laakeaine-ref="([^"]+)"', r) if substance.get(x)}
            product = re.search(r'Laakevalmiste-ref="([^"]+)"', r)
            out[number].append((value(r, 'Kauppaantulopaiva'), value(r, 'Kaupastapoistumispaiva'), (*about.get(product[1], ('',) * 4), value(r, 'Pakkauskokoteksti'), value(r, 'Kaupan'), value(r, 'Saatavuushairio')),
                                re.findall(r'<VanhaVNR>([^<]+)</VanhaVNR>', r)))
    return dict(out), dict(names)


def applies(record, day):
    """Whether the market dates of a register record allow it on `day`."""
    entry, leaving = record[:2]
    return not (entry and (entry > day or leaving and entry <= leaving <= day))


@cache
def disputed(root, day):
    """The numbers whose records of `day` disagree. What the site cannot know about them it leaves out, on purpose."""
    return {number for number, records in register_of(root).items() if len({r[2] for r in ([r for r in records if applies(r, day)] or records)}) > 1}


@rule
def every_number_of_a_package_opens_it(s):
    """The number on the box, the number of the notice and the older ones: the package page asks for p/NN.json by the last two digits of any of them."""
    for e in s.events:
        for number in {e['NordicArticleNumber'], e.get('package_vnr') or e.get('current_vnr') or e['NordicArticleNumber'], *e.get('package_aliases', [])} - (disputed(s.root, s.days[-1]) - {e['NordicArticleNumber']}):
            shard = s.json(f'p/{number[-2:]}.json')
            if not any(x['NordicArticleNumber'] == e['NordicArticleNumber'] and x['UnavailableFrom'] == e['UnavailableFrom'] for x in (*shard['events'], *shard.get('linked_events', []))):
                yield 'p/*.json', 'a notice is not in the file of each number of its package', f"{e['NordicArticleNumber']} by {number}"


@rule
def a_disputed_package_is_never_a_sure_one(s):
    """Records that disagree about a package today: it is not counted as an alternative with a known size, not as a pack that is left, and has no price. A record
    that says "on the market" and gives a day of leaving that has passed does not tell whether the package is on the market."""
    day = s.days[-1]
    unsure = disputed(s.root, day)
    torn = {number for number, records in register_of(s.root).items() if all(r[2][5] == '1' and r[1] and r[0] <= r[1] < day for r in records)}
    groups = {code: group for _, shard in s.shards('p') for code, group in shard['groups'].items()}
    for e in s.json('current.json')['events']:
        if e['impact'] == 'substitute' and e['substitution_group'] in groups and {p['vnr'] for p in groups[e['substitution_group']]['available']} <= unsure | {s.owner.get(e['NordicArticleNumber'])}:
            yield 'current.json', 'says that its group has another package, and the register records of each one disagree', e['NordicArticleNumber']
    for file, shard in s.shards('p'):
        for number, classes in shard.get('pack_sizes', {}).items():
            for other, size in classes.items():
                if size != 'unconfirmed' and unsure & {number, other}:
                    yield file, 'compares the pack size of a package whose register records disagree', f'{number} and {other}: {size}'
        for number in torn & shard['market'].keys():
            yield file, 'tells whether a package is on the market, and its register record does not agree with itself', number
        for number, price in shard.get('prices', {}).items():
            if price is not None and number in unsure:
                yield file, 'gives a price to a package whose register records disagree', number
    for e in s.json('current.json')['events']:
        if e['NordicArticleNumber'] in unsure and (e['alternative_pack_size'] in ('same_size', 'other_size_only') or e['same_size_alternatives'] is not None and e['alternative_pack_size'] != 'none'):
            yield 'current.json', 'compares the pack size of a package whose register records disagree', e['NordicArticleNumber']
        # The medicine page names every package of the group that is `available`, unless it is marked.
        shard = s.json(f"p/{e['NordicArticleNumber'][-2:]}.json")
        marks = shard.get('pack_sizes', {}).get(e['NordicArticleNumber'], {})
        for p in groups.get(e['substitution_group'], {'available': []})['available'] if e['impact'] != 'vet' and e['alternative_pack_size'] is not None else []:
            if p['vnr'] in unsure and p['vnr'] != e['NordicArticleNumber'] and marks.get(p['vnr']) != 'unconfirmed':
                yield 'p/*.json', 'names a package whose register records disagree among the others of the group, without a mark', f"{p['vnr']} for {e['NordicArticleNumber']}"
    stress = s.json('stress.json')
    for p in stress['packs'] if stress else []:
        if p[0] in unsure | torn and p[5] == 1:
            yield 'stress.json', 'counts a package whose register records disagree as one that is left', p[0]


@rule
def the_names_and_the_words_lead_to_pages(s):
    names, words, boxes = s.json('names.json'), s.json('words.json'), s.json('boxes.json')
    pages = {code: page for _, shard in s.shards('a') for code, page in shard['pages'].items()}
    for file, codes in (('names.json', names.get('codes', [])), ('words.json', [m[0] for m in words['medicines']]), ('boxes.json', list(boxes['pages']))):
        for code in codes:
            if code not in pages:
                yield file, 'names a medicine that has no page', code
    for key, places in (('names', 'name_pages'), ('substances', 'substance_pages')):
        if len(names[key]) != len(names.get(places, [])):
            yield 'names.json', f'{places} is not as long as {key}', len(names[key])
    known = {row.split('|')[0].casefold() for row in names['names']}
    for e in s.json('current.json')['events']:
        if e.get('name') and ' '.join(e['name'].split()).casefold() not in known:
            yield 'names.json', 'does not have the name of a listed package', e['name']
    # A name of which no package is on the market has no package on a medicine page that stays.
    gone = {names['names'][i].split('|')[0].casefold() for rows in names.get('names_left', {}).values() for i in rows}
    for code, page in pages.items():
        for p in packs_of(page):
            if ' '.join(p['name'].split()).casefold() in gone and not p.get('on') and not p.get('leaves'):
                yield 'names.json', 'says that no package of a name is on the market, and the medicine page has one', f"{p['name']} on {code}"
    # A strength that is said to be only on old products is not one that a package on a medicine page has.
    plain = lambda text: ''.join(text.split()).casefold()
    now = {(plain(p['name']), plain(strength['strength'])) for page in pages.values() for form in page['forms'] for strength in form['strengths'] for p in strength['packs']}
    for i, places in names.get('names_old', {}).items():
        name, *strengths = names['names'][int(i)].split('|')
        for place in places:
            if (plain(name), plain(strengths[place])) in now:
                yield 'names.json', 'says that no package has a strength, and the medicine page has one', f'{name} {strengths[place]}'
    for i, m in enumerate(words['medicines']):
        packs = packs_of(pages[m[0]]) if m[0] in pages else []
        if str(i) not in words['names'] and (m[5], m[6]) != (sum(bool(p.get('on')) for p in packs), len(packs)):  # `names`: medicines of which a group has some products only
            yield 'words.json', 'does not count the packages of the medicine page', f'{m[0]}: {m[5]} of {m[6]}, not {sum(bool(p.get("on")) for p in packs)} of {len(packs)}'
    for group in words['groups']:
        if any(row >= len(words['medicines']) for row in group['rows']):
            yield 'words.json', 'a group names a medicine that is not in the file', group['id']


@rule
def the_other_files_repeat_the_lists(s):
    """The feed of the critical medicines and the small files of the research page."""
    critical = {s.owner.get(m['vnr'], m['vnr']) for m in s.json('critical.json')['matches']}
    for item in s.json('critical-feed.json')['items']:
        number = item['id'].split('/')[-2]
        day = item['date_published'][:10]
        before = max((d for d in s.days if d < day), default=None)
        if day not in s.lists or number not in s.lists[day] or before and number in s.lists[before]:
            yield 'critical-feed.json', 'dates a new shortage to a day on which the package did not come on the list', f'{number} {day}'
        if s.is_listed(number) and s.owner.get(number, number) not in critical:
            yield 'critical-feed.json', 'has a listed package that is not in critical.json', number
    research = s.json('r/summary.json')
    end, moves, back, following = (s.json(f'r/{name}.json') for name in ('left-end', 'date-moves', 'came-back', 'next-listed'))
    if end and end['end'] and research and research.get('c') and end['end']['on'] + end['end']['off'] + end['end']['unknown'] != research['c']['left']:
        yield 'r/*.json', 'the packages that left by their end date and the others are not all that left', str(end['end'])[:80]
    if moves and 'later' in (moves['f'] or {}) and moves['f']['later'] + moves['f']['earlier'] + moves['f']['both'] != moves['f']['moved']:
        yield 'r/*.json', 'the moved dates do not add up', str(moves['f'])[:120]
    if following and following['g'] and following['g']['none'] + following['g']['some'] + following['g']['all'] != following['g']['cases']:
        yield 'r/*.json', 'the cases do not add up', str(following['g'])[:120]
    if back and back['back'] and not 0 <= back['back']['back'] <= back['back']['left']:
        yield 'r/*.json', 'more packages came back than left', str(back['back'])[:120]
    ends = s.json('r/end-dates.json')
    if ends and research and (ends['uncertain'] is None) != (research.get('b') is None):
        yield 'r/*.json', 'the listings that are not counted are of a question without an answer, or not said', str(ends['uncertain'])
    if research and research.get('b') and research['b']['within'] + research['b']['later'] + research['b']['earlier'] != research['b']['n']:
        yield 'r/*.json', 'the listings by their end date do not add up', str(research['b'])[:120]


def packs_of(page):
    return [p for form in page['forms'] for strength in form['strengths'] for p in strength['packs']]


@rule
def every_file_says_the_same_about_who_is_listed(s):
    for file, number, listed in marks(s):
        if listed is None:
            yield file, 'the marks of a row are not as many as its package numbers', number
        elif listed != s.is_listed(number, file):
            yield file, 'says of a package that it is listed, and it is not' if listed else 'says of a listed package that it is not listed', number


@rule
def days_of_the_lines_are_the_days_of_the_lists(s):
    """The lines of the medicine map and of the medicine pages, and the times of the history cards."""
    def of_runs(days, runs):
        return {days[i] for first, end in zip(runs[::3], runs[1::3]) for i in range(first, end)}
    day_map = s.json('map.json')
    rows = [('map.json', p[0], day_map['days'], of_runs(day_map['days'], p[5])) for p in day_map['packs']] if day_map else []
    for file, shard in s.shards('a'):
        rows += [(file, p['vnr'], shard['days'], of_runs(shard['days'], p['runs'])) for page in shard['pages'].values() for p in packs_of(page)]
    for file, shard in s.shards('h'):
        for number, card in cards_of(shard):
            said = {d for x in card['episodes'] for d in s.between(x['first_seen'], x['last_seen'])}
            rows.append((file, number, [d for d in s.days if d >= card['first_seen']], said))
    for file, number, days, said in rows:
        true = s.days_in(file, number) & set(days)
        if wrong := sorted(said ^ true):
            yield file, 'does not have the days on which the lists have a package', f'{number} on {wrong[0]}'
        if any(days_between(a, b) > s.longest_gap for a, b in zip(days, days[1:])) and file != 'h/*.json':
            yield file, 'draws one line over a long time without a saved list', number


@rule
def the_counts_are_the_number_of_packages(s):
    def expect(file, what, said, true, about=''):
        if said != true:
            yield file, f'{what} is not the number that its rows or the lists give', f'{about}{said}, not {true}'
    total, ongoing = len(s.today), sum(v == 'K' for v in s.today.values())
    home, week, history = s.json('summary.json'), s.json('week.json'), {h['date']: h['count'] for h in s.json('history.json')['history']}
    yield from expect('summary.json', 'total', home['total'], total)
    yield from expect('summary.json', 'short_now', home['short_now'], ongoing)
    yield from expect('summary.json', 'expected_soon + expected_later', home['expected_soon'] + home['expected_later'], total - ongoing)
    yield from expect('summary.json', 'impact', sum(n for k, n in home['impact'].items() if k != 'critical'), total)  # critical is the old name of no_alternative
    yield from expect('summary.json', 'company_count', home['company_count'], len(home['companies']))
    for name in ('longest', 'newest'):
        numbers = [e['NordicArticleNumber'] for e in home[name]]
        yield from expect('summary.json', f'packages in {name}', len(numbers), len(set(numbers)))
    yield from expect('history.json', 'count', history, {day: len(rows) for day, rows in s.lists.items()})
    if week:
        for end, n in (('from', week['count_from']), ('to', week['count_to'])):
            yield from expect('week.json', f'count_{end}', n, len(s.lists[week[end]]))
        new, left = changed(s, week['from'], week['to'])
        yield from expect('week.json', 'new', week['new'], len(new))
        yield from expect('week.json', 'left', week['left'], len(left))
    briefing, research = s.json('briefing.json'), s.json('r/summary.json')
    for day in briefing['days'] if briefing else []:
        new, left = changed(s, day['after'], day['date'])
        for what, said, true in (('listed', day['listed'], len(s.lists[day['date']])), ('before', day['before'], len(s.lists[day['after']])), ('new', sum(r['packs'] for r in day['new']), len(new)), ('left', sum(r['packs'] for r in day['left']), len(left))):
            yield from expect('briefing.json', what, said, true)
    if research and research.get('c'):
        c = research['c']
        new, left = changed(s, c['from'], c['to'])
        yield from expect('r/summary.json', 'new packages', c['new'], len(new))
        yield from expect('r/summary.json', 'packages that left', c['left'], len(left))
        yield from expect('r/summary.json', 'rows of new packages', sum(r['packs'] for r in c['new_rows']) + c['new_unlisted'], len(new))
        yield from expect('r/summary.json', 'rows of packages that left', sum(r['packs'] for r in c['left_rows']) + c['left_unlisted'], len(left))
    # "Not known" (null) is right in one case, and has to stand there: the group has no other package, apart from those whose register records disagree.
    # A package that is on the list under an older number is no other package without a shortage.
    unsure = {r[2][0] for number in disputed(s.root, s.days[-1]) for r in register_of(s.root)[number] if applies(r, s.days[-1]) and r[2][5:] == ('1', '0') and not any(map(s.is_listed, (number, *r[3])))}
    for file, shard in s.shards('g'):
        for name, group in shard['groups'].items():
            rows = group.get('packages')
            if rows is None:
                continue
            others = sum(p['alt'] for p in rows) or (None if name in unsure else 0)
            yield from expect(file, 'counts', group['counts'], {'listed': sum(p['listed'] for p in rows), 'alternatives': others, 'companies': len({p['company'] for p in rows if p['alt']})}, f'group {name}: ')
    counts, by_type = s.json('critical.json')['counts'], Counter((m['status'], m['match_type']) for m in s.json('critical.json')['matches'])
    yield from expect('critical.json', 'counts', {(status, kind): n for status in ('ongoing', 'upcoming') for kind, n in counts[status].items() if n}, dict(by_type))


@cache
def newer_numbers(root):
    """{older number: the numbers whose records name it}, of the register itself."""
    out = defaultdict(set)
    for number, records in register_of(root).items():
        for older in {x for r in records for x in r[3]}:
            out[older].add(number)
    return dict(out)


def package_of(s, number):
    """The number that the package of this notice has now. A number with a record of its own, or that the records of two packages name, stands for itself."""
    newer = newer_numbers(s.root).get(number, set())
    return min(newer) if len(newer) == 1 and number not in register_of(s.root) else number


def changed(s, before, after):
    """(packages that came on the list between two saved lists, packages that left it), each once, in any step without a long gap.
    A number that went when another number of the same package came is a new number, and neither of the two counts."""
    days, new, left = s.between(before, after), set(), set()
    for a, b in zip(days, days[1:]):
        if days_between(a, b) > s.longest_gap:
            continue
        came, went = sorted(s.lists[b].keys() - s.lists[a].keys()), sorted(s.lists[a].keys() - s.lists[b].keys())
        for number in [*came]:
            if old := next((x for x in went if package_of(s, x) == package_of(s, number)), None):
                came.remove(number)
                went.remove(old)
        new |= {*came}
        left |= {*went}
    return new, left


@rule
def a_change_is_dated_only_between_two_near_lists(s):
    """New on the list and left it, in the feeds, the briefing and the research page."""
    def wrong(kind, number, day):
        before = max((d for d in s.days if d < day), default=None)
        if day not in s.lists or before is None:
            return 'dates a change to a day without a list'
        if days_between(before, day) > s.longest_gap:
            return 'dates a change to the end of a long time without a saved list'
        old, new = number in s.lists[before], number in s.lists[day]
        if kind == 'new' and (old or not new):
            return 'calls a package new that was on the list before, or is not on it'
        if kind == 'left' and (new or not old):
            return 'says that a package left the list, and it is still there or was not on it'
        return None
    for file in ('feed.xml', 'feed-fi.xml'):
        for number, kind, day in re.findall(r'<id>[^<]*shortage-radar/(\d{6})/\w+/(\w+)</id>.*?<updated>([\d-]{10})', (s.site / file).read_text(encoding='utf-8'), re.S):
            if message := wrong({'new': 'new', 'removed': 'left', 'left': 'left'}.get(kind, kind), number, day):
                yield file, message, f'{number} {kind} {day}'
    briefing = s.json('briefing.json')
    for day in briefing['days'] if briefing else []:
        for kind in ('new', 'left'):
            for row in day[kind]:
                if message := wrong(kind, row['vnr'], day['date']):
                    yield 'briefing.json', message, f"{row['vnr']} {kind} {day['date']}"


@rule
def every_package_of_the_register_has_its_name(s):
    register = (s.root / 'data/source/register.xml').read_text(encoding='utf-8')
    known = set(re.findall(r'<(?:VNR-numero|VanhaVNR)>(\d{6})</', register)) - disputed(s.root, s.days[-1])
    for file, e in s.notices():
        if 'name' in e or 'removed_on' in e:
            if e['NordicArticleNumber'] in known and not e.get('name') and not e.get('unresolved_search'):
                yield file, 'a package that the register has is without a name', e['NordicArticleNumber']


@rule
def every_file_gives_a_package_the_same_form(s):
    """Two spellings of one form differ in spaces and hyphens only."""
    forms, bare, in_rows, in_sections = defaultdict(lambda: defaultdict(set)), lambda text: re.sub(r'\W+', '', text.casefold()), set(), set()

    def read(x, file):
        if isinstance(x, dict):
            number = x.get('NordicArticleNumber') or x.get('vnr')
            if isinstance(number, str) and isinstance(x.get('form'), str):
                forms[number][bare(x['form'])].add(file)
                in_rows.add(number)
            for section in x.get('forms') or ():  # a page of a substance: a section for each form
                for p in packs_of({'forms': [section]}) if isinstance(section, dict) and 'strengths' in section else ():
                    forms[p['vnr']][bare(section['fi'])].add(file)
                    in_sections.add(p['vnr'])
        for y in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
            read(y, file)

    for path in sorted(s.site.rglob('*.json')):
        read(json.loads(path.read_text(encoding='utf-8')), re.sub(r'/[^/]+$', '/*.json', path.relative_to(s.site).as_posix()))
    if len(both := in_rows & in_sections) * 2 < len(s.events):
        yield 'current.json', 'the forms of the packages cannot be compared', f'{len(both)} packages have one in a row and in a section of a page'
    for number, of in forms.items():
        if len(of) > 1:
            fewest = min(of, key=lambda form: (len(of[form]), form))
            yield min(of[fewest]), 'gives a package another form than the other files', f'{number}: {({form: sorted(files) for form, files in of.items()})}'


@rule
def one_thing_has_one_name_in_each_language(s):
    """Two sections of one list with the same name in one language have the same name in the other one too. Else a page has two headings that say the same: two spellings of one form,
    for example, are two headings in Finnish and twice the same heading in English."""
    def name_of(x):
        return (x['fi'].casefold(), x['en'].casefold()) if isinstance(x, dict) and all(isinstance(x.get(lang), str) and x[lang] for lang in ('fi', 'en')) else None

    def lists_in(x):
        if isinstance(x, list):
            yield x
        for y in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
            yield from lists_in(y)

    seen = 0
    for path in sorted(s.site.rglob('*.json')):
        file = re.sub(r'/[^/]+$', '/*.json', path.relative_to(s.site).as_posix())
        for items in lists_in(json.loads(path.read_text(encoding='utf-8'))):
            names = {name for item in items if (name := name_of(item))}
            seen += len(names)
            for i, lang in enumerate(('Finnish', 'English')):
                for same, n in Counter(name[i] for name in names).items():
                    if n > 1:
                        yield file, f'two items of a list have one {lang} name and two names in the other language', f'{same!r}: {sorted(name for name in names if name[i] == same)[:4]}'
    if not seen:
        yield 'a/*.json', 'no list has names in two languages: the names cannot be read', ''


@rule
def the_address_of_a_script_names_its_content(s):
    """A host ignores what follows a `?`, and a browser may keep a page or a script for a while. When the name of a script, a style sheet or a font has the hash of
    its content, a page can never run a script of another build."""
    wanted = r'<script\b[^>]*?\ssrc="([^"]+)"|<link\b(?=[^>]*rel="(?:stylesheet|preload|modulepreload)")[^>]*?\shref="([^"]+)"|url\(([^)]+)\)|\bimport\(?\s*[\'"]([^\'"]+)'
    seen, files = set(), sorted(s.site.rglob('*.html'))
    for path in files:  # and the style sheets and scripts that they load, which are added below
        for link in {next(filter(None, m)).strip('\'" ') for m in re.findall(wanted, path.read_text(encoding='utf-8'))}:
            target = (s.site / link.lstrip('/') if link.startswith('/') else path.parent / link).resolve()
            if (target, link) in seen or re.match(r'(?:[a-z]+:|#)', link):
                continue
            seen.add((target, link))
            if target.suffix in ('.css', '.js') and target.is_file():
                files.append(target)
            found = re.search(r'\b([0-9a-f]{8,})\.\w+$', link)
            if not found or target.is_file() and not hashlib.sha256(target.read_bytes()).hexdigest().startswith(found[1]):
                yield 'assets/', 'an address of a script, a style sheet or a font has no hash of the content in its name', f'{path.relative_to(s.site.resolve()) if path.is_relative_to(s.site.resolve()) else path.name}: {link}'


UNCHECKED = {
    'assets/manifest.json': 'the scripts and styles of the last builds; tests/test_assets.py',
    'source.json': 'the dates of the build only',
}


@rule
def every_data_file_is_checked(s):
    """Comes last: a rule has read every other file. `notices` reads the files that have notices."""
    for path in sorted(s.site.rglob('*.json')):
        name = path.relative_to(s.site).as_posix()
        if name not in s.read and name not in UNCHECKED:
            yield re.sub(r'/[^/]+\.json', '/*.json', name), 'no rule of checks/built_rules.py reads this data file', name


def findings(root):
    """Every finding of every rule. A rule that cannot read a file any more is a finding too, so the others still run."""
    s, out = Site(root), []
    for r in sorted(RULES, key=lambda r: r is every_data_file_is_checked):
        try:
            out += [{'rule': r.__name__, 'file': file, 'message': message, 'where': str(where)} for file, message, where in r(s)]
        except (KeyError, IndexError, TypeError, ValueError, AttributeError, OSError) as error:
            line = traceback.extract_tb(error.__traceback__)[-1]
            out.append({'rule': r.__name__, 'file': 'site/', 'message': f'the rule cannot read the site any more: {type(error).__name__}: {error}', 'where': f'{Path(line.filename).name}:{line.lineno}: {line.line}'})
    return out
