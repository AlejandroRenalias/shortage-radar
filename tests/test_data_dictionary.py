"""The data dictionary (scripts/data_dictionary.py) against the downloads themselves: a field that is added, removed, renamed or changed fails here.

Every record is checked, not only the set of paths: each object, row, XML element and array entry of a file is compared with the field
list. A field that the dictionary does not call optional or blank-able must be on every record; a value must have the type, the format
(a real calendar date, a six-digit VNR, an allowed enumeration value) and, when it is blank, the blank that the dictionary allows for the field.
A blank value is never required: a day without an unmatched VNR is as valid as one with one.

The files that the build writes are read from site/. Without a build those tests are skipped, except where REQUIRE_BUILD is set (the CI job
that builds the real data). The dated files are committed, so they are always read.
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import data_dictionary as d
from data_page import continuous_since, facts, render

ATOM = 'http://www.w3.org/2005/Atom'
XML = 'http://www.w3.org/XML/1998/namespace'
DATE = re.compile(r'\d{4}-\d{2}-\d{2}$')
ISO_TIME = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$')
HTTP_TIME = re.compile(r'[A-Z][a-z]{2}, \d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}:\d{2} (GMT|[+-]\d{4})$')


def built(name):
    path = ROOT / 'site' / name
    if not path.exists():
        if os.environ.get('REQUIRE_BUILD'):
            pytest.fail(f'site/{name} is not built')
        pytest.skip('needs a built site (python scripts/build.py)')
    return path


def read_json(name):
    return json.loads(built(name).read_text(encoding='utf-8'))


def read_rows(pattern):
    for path in sorted(ROOT.glob(pattern)):
        for line in path.read_text(encoding='utf-8').splitlines():
            if line:
                yield json.loads(line)


def read_csv(path, delimiter=','):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def header(path, delimiter=','):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return next(csv.reader(f, delimiter=delimiter))


# What a value of a field can be ---------------------------------------------------------------------------------------------------------

def blank_forms(f, native):
    """The ways in which a field may have no value: 'empty' (an empty cell or text), 'null', 'list' (an empty list) and 'absent' (the key is
    not there). They are read from the blank note of the dictionary, so the note and the data cannot differ. A field that is always filled has none."""
    if f.blank == d.FILLED:
        return set()
    if not native:
        return {'empty', 'absent'}
    text = f.blank[0]
    forms = set()
    if f.kind == 'list':
        forms.add('list')
    elif re.search(r'\b[Ee]mpty\b(?! list)', text):
        forms.add('empty')
    if re.search(r'\bnull\b', text):
        forms.add('null')
    if re.search(r'\b(?:[Mm]issing|[Oo]nly)\b', text) or text.startswith('In company'):
        forms.add('absent')
    return forms


def why_not(f, value, native):
    """None when a value that is not blank has the type and the format of the field, otherwise what is wrong."""
    kind = f.kind
    if kind in ('date', 'time', 'httptime', 'vnr') or (kind in ('code', 'text') and native) or (kind in ('code', 'text', 'int') and not native):
        if not isinstance(value, str):
            return f'{value!r} is not text'
    try:
        if kind == 'date':
            assert DATE.match(value)
            dt.date.fromisoformat(value)
        elif kind == 'time':
            assert ISO_TIME.match(value)
            dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        elif kind == 'httptime':
            assert HTTP_TIME.match(value)
            moment = dt.datetime.strptime(value[5:16], '%d %b %Y')
            assert moment.strftime('%a') == value[:3]
            dt.time.fromisoformat(value[17:25])
        elif kind == 'vnr':
            assert re.fullmatch(r'\d{6}', value)
        elif kind == 'int':
            if native:
                assert isinstance(value, int) and not isinstance(value, bool)
            else:
                assert re.fullmatch(r'\d+', value)
        elif kind == 'bool':
            assert isinstance(value, bool)
        elif kind == 'list':
            assert isinstance(value, list)
        elif kind == 'object':
            assert isinstance(value, dict)
    except (AssertionError, ValueError):
        return f'{value!r} is not {kind}'
    if f.values and value not in {w.strip() for w in f.values.split('·')}:
        return f'{value!r} is not in the values of the dictionary: {f.values}'
    return None


def blank_kind(f, value):
    """'null', 'empty' or 'list' when the value is one of the blanks, otherwise None."""
    if value is None:
        return 'null'
    if isinstance(value, str) and value == '':
        return 'empty'
    if f.kind == 'list' and isinstance(value, list) and value == []:
        return 'list'
    return None


class Fields:
    """The fields of a dictionary by name, and under each path the fields that are directly below it."""

    def __init__(self, fields, sep):
        self.by_name = {f.name: f for f in fields}
        self.below = defaultdict(list)
        for f in fields:
            self.below[self.parent(f.name, sep)].append(f)

    @staticmethod
    def parent(name, sep):
        if sep == '.' and name.endswith('[]'):
            return name[:-2]
        return name.rpartition(sep)[0]


def check_value(f, value, native, out, where):
    """One value of one field, at `where`."""
    forms = blank_forms(f, native)
    blank = blank_kind(f, value)
    if blank:
        if blank not in forms:
            out.append(f'{where}: {value!r} is a blank, and the dictionary allows {sorted(forms) or "no blank"} for this field')
        return
    problem = why_not(f, value, native)
    if problem:
        out.append(f'{where}: {problem}')


def check_json(fields, value, out=None, path='', where=''):
    """Every object, every array entry and every scalar of a JSON value against the fields. `path` is the dictionary path of the value."""
    top = out is None
    out = [] if top else out
    index = fields if isinstance(fields, Fields) else Fields(fields, '.')
    if not isinstance(value, dict):
        out.append(f'{where or "the file"}: {value!r} is not an object')
        return out
    for key in value:
        if (f'{path}.{key}' if path else key) not in index.by_name:
            out.append(f'{where or "the file"}: not in the data dictionary: {(path + "." if path else "") + key}')
    for f in index.below[path]:
        key = f.name[len(path) + 1:] if path else f.name
        here = f'{where}.{key}' if where else key
        if key not in value:
            if not (f.optional or 'absent' in blank_forms(f, True)):
                out.append(f'{here}: missing on this record, and the dictionary says it is filled')
            continue
        item = value[key]
        check_value(f, item, True, out, here)
        if blank_kind(f, item):
            continue
        if f.kind == 'object' and isinstance(item, dict):
            check_json(index, item, out, f.name, here)
        elif f.kind == 'list' and isinstance(item, list):
            element = index.by_name.get(f.name + '[]')
            for n, entry in enumerate(item):
                if element:
                    check_value(element, entry, True, out, f'{here}[{n}]')
                elif isinstance(entry, dict):
                    check_json(index, entry, out, f.name + '[]', f'{here}[{n}]')
                else:
                    out.append(f'{here}[{n}]: {entry!r} is not an object')
    return out


def check_flat(fields, rows, native=False):
    """Rows of text cells (CSV): every cell of every row."""
    out = []
    for n, row in enumerate(rows, 2):
        for f in fields:
            check_value(f, row.get(f.name), native, out, f'row {n} {f.name}')
    return out


def xml_name(node, atom_is_default):
    ns, _, local = node.tag[1:].rpartition('}') if node.tag.startswith('{') else ('', '', node.tag)
    if atom_is_default:
        return local if ns == ATOM else node.tag
    return local if not ns else 'atom:' + local if ns == ATOM else node.tag


def check_xml(fields, node, path, out=None, atom_is_default=True):
    """Every element and attribute of an XML tree against the fields; the Atom namespace is part of the name."""
    out = [] if out is None else out
    index = fields if isinstance(fields, Fields) else Fields(fields, '/')
    f = index.by_name.get(path)
    if f is None:
        out.append(f'not in the data dictionary: {path}')
        return out
    if f.kind == 'element':
        if (node.text or '').strip():
            out.append(f'{path}: has text, and the dictionary says it is only a container or attributes')
    elif len(node):
        out.append(f'{path}: has elements, and the dictionary says it is text')
    else:
        check_value(f, (node.text or '').strip(), False, out, path)
    names = set()
    for key, text in node.attrib.items():
        name = f'{path}/@' + key.replace('{%s}' % XML, 'xml:')
        names.add(name)
        if name not in index.by_name:
            out.append(f'not in the data dictionary: {name}')
        else:
            check_value(index.by_name[name], text, False, out, name)
    seen = set()
    for child in node:
        name = f'{path}/{xml_name(child, atom_is_default)}'
        seen.add(name)
        check_xml(index, child, name, out, atom_is_default)
    for g in index.below[path]:
        if g.name not in names | seen and not (g.optional or 'absent' in blank_forms(g, False)):
            out.append(f'{g.name}: missing on {path}, and the dictionary says it is filled')
    return out


def check_atom(root, lang):
    out = [] if root.tag == '{%s}feed' % ATOM else [f'the root is {root.tag}, not the Atom feed element']
    out += check_xml(d._ATOM, root, 'feed')
    if root.attrib.get('{%s}lang' % XML) != lang:
        out.append(f'xml:lang is {root.attrib.get("{%s}lang" % XML)!r}, the language of the file is {lang!r}')
    out += pairs(root.findall('{%s}link' % ATOM), {'self': 'application/atom+xml', 'alternate': 'text/html'}, 'feed/link')
    for entry in root.findall('{%s}entry' % ATOM):
        out += pairs(entry.findall('{%s}link' % ATOM), {'alternate': 'text/html'}, 'feed/entry/link')
    return out


def check_rss(root):
    out = [] if root.tag == 'rss' else [f'the root is {root.tag}, not rss']
    out += check_xml(d._RSS, root, 'rss', atom_is_default=False)
    out += pairs(root.findall('channel/{%s}link' % ATOM), {'self': 'application/rss+xml'}, 'rss/channel/atom:link')
    for item in root.iter('item'):
        if not (item.findtext('description') or '').find('Match: exact (') >= 0:
            out.append('rss/channel/item: the description does not say Match: exact (these alerts are for exact matches only)')
    return out


def pairs(links, allowed, where):
    """The rel and the type of an address belong together: `allowed` is {rel: type}, and each rel is there once."""
    out = [f'{where}: rel {link.get("rel")!r} has type {link.get("type")!r}, not {allowed.get(link.get("rel"))!r}' for link in links if allowed.get(link.get('rel')) != link.get('type')]
    rels = sorted(str(link.get('rel')) for link in links)
    return out + ([] if rels == sorted(allowed) else [f'{where}: the rel values are {rels}, not {sorted(allowed)}'])


def check_alerts(feed):
    """The JSON Feed items are exact matches only: the tags are the ATC code and `exact`."""
    return [f'items[{n}].tags: {item["tags"]} is not [ATC code, "exact"]' for n, item in enumerate(feed['items']) if len(item['tags']) != 2 or item['tags'][1] != 'exact']


def must_pass(problems):
    assert not problems, 'the data does not fit the dictionary:\n' + '\n'.join(problems[:20])


# The real files -------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('name, fields', [('shortages.csv', d.SHORTAGES_CSV), ('critical.csv', d.CRITICAL_CSV)])
def test_csv_columns(name, fields):
    assert header(built(name)) == [f.name for f in fields]
    must_pass(check_flat(fields, read_csv(built(name))))


@pytest.mark.parametrize('name, fields', [('data.json', d.DATA_JSON), ('critical.json', d.CRITICAL_JSON), ('critical-feed.json', d.CRITICAL_FEED_JSON)])
def test_json_fields(name, fields):
    data = read_json(name)
    must_pass(check_json(fields, data) + (check_alerts(data) if name == 'critical-feed.json' else []))


@pytest.mark.parametrize('name, lang', [('feed.xml', 'en'), ('feed-fi.xml', 'fi')])
def test_atom_elements(name, lang):
    must_pass(check_atom(ET.parse(built(name)).getroot(), lang))


def test_rss_elements():
    must_pass(check_rss(ET.parse(built('critical-feed.xml')).getroot()))


def test_capture_columns():
    files = sorted((ROOT / 'data/snapshots').rglob('????-??-??.txt'))
    assert files
    for path in files:
        assert header(path, ';') == [f.name for f in d.CAPTURE], path.name
        problems = check_flat(d.CAPTURE, read_csv(path, ';'))
        assert not problems, f'{path.name}: {problems[:5]}'


def test_ledger_fields():
    must_pass([p for row in read_rows('data/ledger/????-??.jsonl') for p in check_json(d.LEDGER, row)][:20])


def test_counts_fields():
    must_pass([p for row in read_rows('data/ledger/counts/*.jsonl') for p in check_json(d.COUNTS, row)][:20])


def test_kanta_columns():
    files = sorted((ROOT / 'data/kanta/extract').glob('*.csv'))
    assert files
    for path in files:
        assert header(path) == [f.name for f in d.KANTA], path.name
        problems = check_flat(d.KANTA, read_csv(path))
        assert not problems, f'{path.name}: {problems[:5]}'


# What each kind of change does to the check. Every case changes a copy of a real file in memory, so the file in site/ stays as it is.

def mutated(name, change, fields, lang=None):
    data = read_json(name)
    change(data)
    return check_json(fields, data)


def mutated_xml(name, change):
    root = ET.parse(built(name)).getroot()
    change(root)
    return check_rss(root) if name == 'critical-feed.xml' else check_atom(root, 'fi' if 'fi' in name else 'en')


def breaks(problems, text):
    assert any(re.search(text, p) for p in problems), (text, problems[:5])


def test_the_blank_notes_are_all_understood():
    """A note that names no blank form would let any blank through or none: every note of the JSON files must say how the field is blank."""
    for fields in (d.DATA_JSON, d.CRITICAL_JSON, d.CRITICAL_FEED_JSON, d.LEDGER, d.COUNTS):
        for f in fields:
            assert (f.blank == d.FILLED) == (not blank_forms(f, True)), f.name


def test_a_blank_that_a_day_does_not_have_is_not_required():
    """A field that may be blank is also valid on a day with no blank in it."""
    def filled(x):
        x['unmatched_vnrs'] = ['999998']
        for row in x['rss_counts']:
            row.update(items=1, unique_guids=1, earliest_start='2020-01-01', latest_end='2020-12-31')
            row.pop('status', None)
            row.pop('reason', None)
        for e in x['events']:
            e['removed_on'] = e['removed_on'] or '2026-12-11'
            e['first_seen_after'] = e['first_seen_after'] or '2026-01-01'
    assert mutated('data.json', filled, d.DATA_JSON) == []
    assert mutated('data.json', lambda x: x.update(unmatched_vnrs=[]), d.DATA_JSON) == []


def test_a_changed_scalar_type_fails():
    breaks(mutated('data.json', lambda x: x['history'][0].update(count=str(x['history'][0]['count'])), d.DATA_JSON), r'history\[0\]\.count')
    breaks(mutated('data.json', lambda x: x['events'][0].update(last_seen=20261211), d.DATA_JSON), r'last_seen')
    breaks(mutated('data.json', lambda x: x['events'][0].update(listed_at_first_capture='false'), d.DATA_JSON), r'listed_at_first_capture')
    breaks(mutated('data.json', lambda x: x['events'][0].update(NordicArticleNumber=int(x['events'][0]['NordicArticleNumber'])), d.DATA_JSON), r'NordicArticleNumber')


def test_a_changed_enum_or_format_fails():
    breaks(mutated('data.json', lambda x: x['events'][0].update(Valid='Y'), d.DATA_JSON), r'Valid.*not in the values')
    breaks(mutated('data.json', lambda x: x['events'][0].update(first_seen='11.12.2026'), d.DATA_JSON), r'first_seen')
    breaks(mutated('data.json', lambda x: x['events'][0].update(NordicArticleNumber='12345'), d.DATA_JSON), r'NordicArticleNumber')
    breaks(mutated('critical.json', lambda x: x['matches'][0].update(match_type='close'), d.CRITICAL_JSON), r'match_type.*not in the values')
    breaks(mutated('data.json', lambda x: x['source_metadata'].update(register_last_modified='2026-12-11'), d.DATA_JSON), r'register_last_modified')


def test_an_enum_value_of_another_type_fails():
    """The Fimea flag is the text 0 or 1: the numbers do not fit."""
    breaks(mutated('critical.json', lambda x: x['matches'][0].update(fimea_flag=1), d.CRITICAL_JSON), r'fimea_flag')
    breaks(mutated('critical.json', lambda x: x['matches'][0].update(fimea_flag=True), d.CRITICAL_JSON), r'fimea_flag')


def test_the_alerts_are_exact_matches_only():
    feed = read_json('critical-feed.json')
    assert check_alerts(feed) == []
    feed['items'][0]['tags'][1] = 'route-mismatch'
    breaks(check_alerts(feed), r'items\[0\]\.tags')

    def swap(root):
        root.find('channel/item/description').text = root.find('channel/item/description').text.replace('Match: exact (', 'Match: route-mismatch (')
    breaks(mutated_xml('critical-feed.xml', swap), r'item: the description')


def test_a_field_that_becomes_blankable_fails():
    breaks(mutated('data.json', lambda x: x['events'][0].update(Company=''), d.DATA_JSON), r'Company.*blank')
    breaks(mutated('data.json', lambda x: x['events'][0].update(EndingDate=None), d.DATA_JSON), r'EndingDate.*blank')
    breaks(mutated('data.json', lambda x: x['history'][1].update(count=None), d.DATA_JSON), r'history\[1\]\.count.*blank')


def test_the_wrong_kind_of_blank_fails():
    """The first gap is null, not an empty text; an empty list is not null."""
    breaks(mutated('data.json', lambda x: x['history'][0].update(gap_days=''), d.DATA_JSON), r'history\[0\]\.gap_days')
    breaks(mutated('data.json', lambda x: x['events'][0].update(spans=None), d.DATA_JSON), r'spans')
    breaks(mutated('critical.json', lambda x: x['matches'][0].update(product_routes=''), d.CRITICAL_JSON), r'product_routes')


def test_a_missing_field_on_one_record_fails():
    breaks(mutated('data.json', lambda x: x['history'][1].pop('count'), d.DATA_JSON), r'history\[1\]\.count.*missing')
    breaks(mutated('data.json', lambda x: x['events'][3].pop('Company'), d.DATA_JSON), r'events\[3\]\.Company.*missing')
    breaks(mutated('data.json', lambda x: x['events'][0]['spans'][0].pop('last_seen'), d.DATA_JSON), r'spans\[0\]\.last_seen.*missing')

    def remove_href(root):
        del root.findall('{%s}link' % ATOM)[1].attrib['href']
    breaks(mutated_xml('feed.xml', remove_href), r'feed/link/@href.*missing')

    def remove_title(root):
        root.findall('{%s}entry' % ATOM)[-1].remove(root.findall('{%s}entry' % ATOM)[-1].find('{%s}title' % ATOM))
    breaks(mutated_xml('feed.xml', remove_title), r'feed/entry/title.*missing')


def test_an_empty_or_wrongly_shaped_entry_fails():
    breaks(mutated('critical.json', lambda x: x['matches'][0]['product_routes'].append({}), d.CRITICAL_JSON), r'product_routes\[\d+\]')
    breaks(mutated('data.json', lambda x: x['events'][0]['spans'].append({}), d.DATA_JSON), r'spans\[\d+\]\.first_seen.*missing')
    breaks(mutated('data.json', lambda x: x['events'][0]['spans'].append([]), d.DATA_JSON), r'spans\[\d+\].*not an object')
    breaks(mutated('data.json', lambda x: x['events'][0]['spans'].append('2026-12-11'), d.DATA_JSON), r'spans\[\d+\].*not an object')
    breaks(mutated('critical.json', lambda x: x['matches'][0]['product_routes'].append(5), d.CRITICAL_JSON), r'product_routes\[\d+\]')
    breaks(mutated('data.json', lambda x: x['newly_critical'][0]['vnrs'].append(123456), d.DATA_JSON), r'vnrs\[\d+\]')
    breaks(mutated('critical.json', lambda x: x['matches'][0]['product_routes'].append({'route': 'x'}), d.CRITICAL_JSON), r'product_routes\[\d+\]')
    breaks(mutated('data.json', lambda x: x['unmatched_vnrs'].append({}), d.DATA_JSON), r'unmatched_vnrs\[\d+\]')


def test_a_date_that_is_not_on_the_calendar_fails():
    breaks(mutated('data.json', lambda x: x['events'][0].update(first_seen='2026-99-99'), d.DATA_JSON), r'first_seen')
    breaks(mutated('data.json', lambda x: x['events'][0].update(first_seen='2026-02-30'), d.DATA_JSON), r'first_seen')
    breaks(mutated('data.json', lambda x: x['source_metadata'].update(shortages_last_modified='Mon, 10 Dec 2026 23:20:01 GMT'), d.DATA_JSON), r'shortages_last_modified')
    breaks(mutated('data.json', lambda x: x.update(generated_at='2026-12-11T25:00:00Z'), d.DATA_JSON), r'generated_at')


def test_an_xml_change_fails():
    def drop(root):
        for link in root.findall('{%s}link' % ATOM):
            link.attrib.pop('rel')
    def add(root):
        root.find('{%s}link' % ATOM).attrib['title'] = 'x'
    breaks(mutated_xml('feed.xml', drop), r'feed/link/@rel')
    breaks(mutated_xml('feed.xml', add), r'feed/link/@title')
    breaks(mutated_xml('critical-feed.xml', lambda r: r.attrib.update(version='3.0')), r'rss/@version')
    breaks(mutated_xml('critical-feed.xml', lambda r: r.attrib.pop('version')), r'rss/@version')
    breaks(mutated_xml('feed.xml', lambda r: r.find('{%s}entry' % ATOM).append(ET.Element('{%s}extra' % ATOM))), r'feed/entry/extra')


def test_the_xml_namespace_and_paired_values_are_checked():
    def strip(root):
        for node in root.iter():
            node.tag = node.tag.rpartition('}')[2]
    breaks(mutated_xml('feed.xml', strip), r'root is feed|not in the data dictionary')
    breaks(mutated_xml('feed.xml', lambda r: r.findall('{%s}link' % ATOM)[0].attrib.update(type='text/html')), r'feed/link: rel')
    breaks(mutated_xml('feed.xml', lambda r: r.attrib.update({'{%s}lang' % XML: 'fi'})), r'xml:lang')
    breaks(mutated_xml('feed-fi.xml', lambda r: r.attrib.update({'{%s}lang' % XML: 'en'})), r'xml:lang')
    breaks(mutated_xml('feed.xml', lambda r: r.attrib.update({'{%s}lang' % XML: 'sv'})), r'xml:lang')
    breaks(mutated_xml('feed.xml', lambda r: r.find('{%s}entry' % ATOM).find('{%s}link' % ATOM).attrib.update(type='application/atom+xml')), r'feed/entry/link: rel')
    breaks(mutated_xml('critical-feed.xml', lambda r: r.find('channel/{%s}link' % ATOM).attrib.update(rel='alternate')), r'atom:link: rel')


def test_the_fimea_licence_link_is_one_that_works():
    """The Finnish address https://fimea.fi/avoin_data gives 404 (the working one is /tietoa_fimeasta/avoin-data)."""
    for path in ('site/lib.js', 'scripts/pages.py', 'scripts/pilot_pages.py'):
        assert 'fimea.fi/avoin_data' not in (ROOT / path).read_text(encoding='utf-8'), path
    assert 'https://fimea.fi/tietoa_fimeasta/avoin-data' in (ROOT / 'site/lib.js').read_text(encoding='utf-8')


def test_continuous_since():
    assert continuous_since(['2026-01-01', '2026-01-05', '2026-01-06', '2026-01-07']) == '2026-01-05'
    assert continuous_since(['2026-01-01']) == '2026-01-01'


def test_page_lists_every_field_in_both_languages():
    days = sorted(p.stem for p in (ROOT / 'data/snapshots').rglob('????-??-??.txt'))
    page = render(facts(ROOT, days))
    for fields in (d.SHORTAGES_CSV, d.DATA_JSON, d.CRITICAL_CSV, d.CRITICAL_JSON, d.CRITICAL_FEED_JSON, d.CAPTURE, d.LEDGER, d.COUNTS, d.KANTA, d._ATOM, d._RSS):
        names = [f.name for f in fields]
        assert len(names) == len(set(names))
        assert all(f'<code>{name}</code>' in page for name in names)
        assert all(all(f.meaning) and all(f.blank) for f in fields)
    assert 'never means available' in page and 'ei koskaan tarkoita' in page
    assert not re.search(r'>None<', page)


def test_listed_downloads_exist():
    """Every link to a file of the site or of the repository names a file that is there."""
    built('data.html')
    page = (ROOT / 'site/data.html').read_text(encoding='utf-8')
    for name in re.findall(r'class="links dd-links">(.*?)</ul>', page):
        for href in re.findall(r'href="([^"]+)"', name):
            if href.startswith('https://raw.githubusercontent.com/'):
                assert (ROOT / href.split('/main/', 1)[1]).is_file(), href
            elif '/tree/main/' in href:
                assert (ROOT / href.split('/tree/main/', 1)[1]).is_dir(), href
            else:
                assert (ROOT / 'site' / href).is_file(), href


def test_the_texts_say_what_the_data_does():
    page = render(facts(ROOT, sorted(p.stem for p in (ROOT / 'data/snapshots').rglob('????-??-??.txt'))))
    flat = re.sub(r'<[^>]+>', ' ', page)
    unmatched = next(f for f in d.DATA_JSON if f.name == 'events[].other_packages_count').blank
    assert all('not in the register' in t or 'ei ole rekisterissä' in t for t in unmatched)
    assert 'tracked shortage period' in flat and 'seuratusta häiriöjaksosta' in flat
    assert 'one entry for each notice' not in flat.lower()
    assert 'viimeisimpään tilannekuvaan asti' in flat and 'edeltävien 14 päivän' not in flat
    assert 'marked-as-marketed flag' in flat and 'Kela file shows the validity period' in flat
    for f in d.CRITICAL_JSON + d.CRITICAL_FEED_JSON + d._RSS:
        if f.name in ('matches', 'description', 'rss/channel/description'):
            assert all(w in f.meaning[0] for w in (('candidate', 'unmatched') if f.name == 'matches' else ('30 days', 'exact', '100')))
    assert 'ingredient check passed' in flat and 'byte-order mark' in flat


def test_the_text_of_the_change_feeds_says_that_leaving_the_list_is_not_supply():
    html = render({'snapshot': '2026-12-01', 'start': '2026-11-01', 'continuous': '2026-11-21', 'ledger': None, 'counts': None, 'kanta': None})
    feeds = html[html.index('id="feeds"'):html.index('id="critical-csv"')]
    assert 'removed from it' in feeds and 'Leaving the list does not show that supply returned.' in feeds
    assert 'poistunut pakkaus' in feeds and 'Listalta poistuminen ei osoita, että saatavuus on palautunut.' in feeds


def test_the_page_states_the_facts_about_fimeas_file_in_both_languages():
    html = render({'snapshot': '2026-12-01', 'start': '2026-11-01', 'continuous': '2026-11-21', 'ledger': None, 'counts': None, 'kanta': None})
    section = html[html.index('id="captures"'):]
    for phrase in ('automatically after the estimated end date', 'Leaving the list does not prove that supply is back', 'not in the open data',
                   'no notice identifier', 'at most 14 days apart',
                   'automaattisesti arvioidun päättymispäivän jälkeen', 'ei ole ilmoituksen tunnistetta', 'ei ole avoimessa datassa', 'enintään 14 päivää',
                   'The day the company notified Fimea of the shortage.', 'Päivä, jona yritys ilmoitti häiriöstä Fimealle.',
                   'Date of the last change to the notice.', 'Päivä, jona ilmoitusta viimeksi muutettiin.'):
        assert phrase in section, phrase
