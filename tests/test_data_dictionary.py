"""The data dictionary (scripts/data_dictionary.py) against the downloads themselves: a field that is added, removed or renamed fails here.

The files that the build writes are read from site/. Without a build those tests are skipped, except where REQUIRE_BUILD is set (the CI job
that builds the real data). The dated files are committed, so they are always read.
"""
import csv
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import data_dictionary as d
from data_page import continuous_since, facts, render


def built(name):
    path = ROOT / 'site' / name
    if not path.exists():
        if os.environ.get('REQUIRE_BUILD'):
            pytest.fail(f'site/{name} is not built')
        pytest.skip('needs a built site (python scripts/build.py)')
    return path


class Seen:
    """What a file holds, path by path: every value found at a path, and for each kind of object the key sets of its instances.

    A scalar inside a list has the path of the list plus [], an XML attribute is `element/@name`.
    """

    def __init__(self):
        self.values = {}
        self.objects = {}

    def add(self, path, value):
        self.values.setdefault(path, []).append(value)

    def json(self, value, path=''):
        if isinstance(value, dict):
            self.objects.setdefault(path, []).append(set(value))
            for key, inner in value.items():
                name = f'{path}.{key}' if path else key
                self.add(name, inner)
                self.json(inner, name)
        elif isinstance(value, list):
            for inner in value:
                if isinstance(inner, (dict, list)):
                    self.json(inner, path + '[]')
                else:
                    self.add(path + '[]', inner)
        return self

    def csv(self, path, delimiter=','):
        with path.open(encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f, delimiter=delimiter):
                for key, value in row.items():
                    self.add(key, value)
        return self

    def xml(self, node, path):
        self.add(path, (node.text or '').strip() if len(node) == 0 else None)
        for key, value in node.attrib.items():
            self.add(f'{path}/@' + key.replace('{http://www.w3.org/XML/1998/namespace}', 'xml:'), value)
        for child in node:
            name = child.tag.replace('{http://www.w3.org/2005/Atom}', 'atom:' if node.tag in ('channel',) else '')
            self.xml(child, f'{path}/{name}')
        return self


def read_json(name):
    return json.loads(built(name).read_text(encoding='utf-8'))


def read_rows(pattern):
    for path in sorted(ROOT.glob(pattern)):
        for line in path.read_text(encoding='utf-8').splitlines():
            if line:
                yield json.loads(line)


# A day without a change or a new shortage gives an empty list: its fields cannot be asked for then.
MAY_BE_EMPTY = ('feed/entry', 'rss/channel/item', 'items[]', 'newly_critical[]')

DATE = re.compile(r'\d{4}-\d{2}-\d{2}$')
ISO_TIME = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$')
HTTP_TIME = re.compile(r'[A-Z][a-z]{2}, \d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}:\d{2} (GMT|[+-]\d{4})$')


def is_blank(f, value):
    return value is None or value == '' or (f.kind == 'list' and value == [])


def fits(f, value, native):
    """Whether a value that is not blank has the type and the format that the dictionary names for the field."""
    if f.kind == 'date':
        return isinstance(value, str) and bool(DATE.match(value))
    if f.kind == 'time':
        return isinstance(value, str) and bool(ISO_TIME.match(value))
    if f.kind == 'httptime':
        return isinstance(value, str) and bool(HTTP_TIME.match(value))
    if f.kind == 'vnr':
        return isinstance(value, str) and bool(re.fullmatch(r'\d{6}', value))
    if f.kind == 'int':
        return bool(re.fullmatch(r'\d+', value)) if not native else isinstance(value, int) and not isinstance(value, bool)
    if f.kind == 'bool':
        return isinstance(value, bool)
    if f.kind == 'list':
        return isinstance(value, list)
    if f.kind == 'object':
        return isinstance(value, dict)
    if f.kind == 'element':
        return True
    if f.kind == 'code' and native and f.values and not isinstance(value, str):
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, str)


def check(seen, fields, native=True):
    """The names, then for every field the type and format of its values, the values of an enumeration, and whether it can be blank."""
    same(seen.values, fields)
    problems = []
    for f in fields:
        if f.name not in seen.values or f.kind == 'element':
            continue
        values = seen.values[f.name]
        blank = any(is_blank(f, v) for v in values)
        parent, _, key = f.name.rpartition('.')
        absent = not f.name.endswith('[]') and parent in seen.objects and any(key not in keys for keys in seen.objects[parent])
        for v in values:
            if not is_blank(f, v) and not fits(f, v, native):
                problems.append(f'{f.name}: {v!r} is not {f.kind}')
                break
        if f.values:
            allowed = {w.strip() for w in f.values.split('·')}
            found = {str(v) for v in values if not is_blank(f, v)} - allowed
            if found:
                problems.append(f'{f.name}: {sorted(found)} not in the values of the dictionary: {sorted(allowed)}')
        if f.blank == d.FILLED and blank:
            problems.append(f'{f.name}: has blank values, and the dictionary says it is always filled')
        if f.blank != d.FILLED and not (blank or absent) and f.blank not in d.RARE:
            problems.append(f'{f.name}: has no blank value, and the dictionary says it can be blank')
    assert not problems, 'the data does not fit the dictionary:\n' + '\n'.join(problems)


def same(found, fields):
    found, known = set(found), {f.name for f in fields}
    assert not found - known, f'not in the data dictionary: {sorted(found - known)}'
    empty = tuple(p for p in MAY_BE_EMPTY if not any(k.startswith(p) for k in found))
    gone = {f.name for f in fields if not f.optional and not (empty and f.name.startswith(empty))} - found
    assert not gone, f'in the data dictionary but not in the file: {sorted(gone)}'


def header(path, delimiter=','):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return next(csv.reader(f, delimiter=delimiter))


@pytest.mark.parametrize('name, fields', [('shortages.csv', d.SHORTAGES_CSV), ('critical.csv', d.CRITICAL_CSV)])
def test_csv_columns(name, fields):
    assert header(built(name)) == [f.name for f in fields]
    check(Seen().csv(built(name)), fields, native=False)


@pytest.mark.parametrize('name, fields', [('data.json', d.DATA_JSON), ('critical.json', d.CRITICAL_JSON), ('critical-feed.json', d.CRITICAL_FEED_JSON)])
def test_json_fields(name, fields):
    check(Seen().json(read_json(name)), fields)


@pytest.mark.parametrize('name', ['feed.xml', 'feed-fi.xml'])
def test_atom_elements(name):
    check(Seen().xml(ET.parse(built(name)).getroot(), 'feed'), d._ATOM, native=False)


def test_rss_elements():
    check(Seen().xml(ET.parse(built('critical-feed.xml')).getroot(), 'rss'), d._RSS, native=False)


def test_capture_columns():
    files = sorted((ROOT / 'data/snapshots').rglob('????-??-??.txt'))
    assert files
    seen = Seen()
    for path in files:
        assert header(path, ';') == [f.name for f in d.CAPTURE], path.name
        seen.csv(path, ';')
    check(seen, d.CAPTURE, native=False)


def test_ledger_fields():
    seen = Seen()
    for row in read_rows('data/ledger/????-??.jsonl'):
        seen.json(row)
    check(seen, d.LEDGER)


def test_counts_fields():
    seen = Seen()
    for row in read_rows('data/ledger/counts/*.jsonl'):
        seen.json(row)
    check(seen, d.COUNTS)


def test_kanta_columns():
    files = sorted((ROOT / 'data/kanta/extract').glob('*.csv'))
    assert files
    seen = Seen()
    for path in files:
        assert header(path) == [f.name for f in d.KANTA], path.name
        seen.csv(path)
    check(seen, d.KANTA, native=False)


def test_a_field_the_dictionary_does_not_have_fails():
    with pytest.raises(AssertionError, match='not in the data dictionary'):
        same([f.name for f in d.CAPTURE] + ['fake'], d.CAPTURE)
    with pytest.raises(AssertionError, match='not in the file'):
        same([f.name for f in d.CAPTURE][1:], d.CAPTURE)


# What each kind of change of a download does to the check. Every case changes a copy of the real built file in memory, so the file in site/ stays as it is.
def seen_json(name, change):
    data = read_json(name)
    change(data)
    return Seen().json(data)


def seen_xml(name, top, change):
    root = ET.parse(built(name)).getroot()
    change(root)
    return Seen().xml(root, top)


def fails(seen, fields, text, native=True):
    with pytest.raises(AssertionError, match=text):
        check(seen, fields, native)


def test_a_changed_scalar_type_fails():
    fails(seen_json('data.json', lambda x: x['history'][0].update(count=str(x['history'][0]['count']))), d.DATA_JSON, r'history\[\]\.count')
    fails(seen_json('data.json', lambda x: x['events'][0].update(last_seen=20261211)), d.DATA_JSON, r'last_seen')
    fails(seen_json('data.json', lambda x: x['events'][0].update(listed_at_first_capture='false')), d.DATA_JSON, r'listed_at_first_capture')
    fails(seen_json('data.json', lambda x: x['events'][0].update(NordicArticleNumber=int(x['events'][0]['NordicArticleNumber']))), d.DATA_JSON, r'NordicArticleNumber')


def test_a_changed_enum_or_format_fails():
    fails(seen_json('data.json', lambda x: x['events'][0].update(Valid='Y')), d.DATA_JSON, r'Valid.*not in the values')
    fails(seen_json('data.json', lambda x: x['events'][0].update(first_seen='11.12.2026')), d.DATA_JSON, r'first_seen')
    fails(seen_json('data.json', lambda x: x['events'][0].update(NordicArticleNumber='12345')), d.DATA_JSON, r'NordicArticleNumber')
    fails(seen_json('critical.json', lambda x: x['matches'][0].update(match_type='close')), d.CRITICAL_JSON, r'match_type.*not in the values')
    fails(seen_json('critical.json', lambda x: x['matches'][0].update(fimea_flag=2)), d.CRITICAL_JSON, r'fimea_flag.*not in the values')
    fails(seen_json('data.json', lambda x: x['source_metadata'].update(register_last_modified='2026-12-11')), d.DATA_JSON, r'register_last_modified')


def test_a_field_that_becomes_blankable_fails():
    fails(seen_json('data.json', lambda x: x['events'][0].update(Company='')), d.DATA_JSON, r'Company.*always filled')
    fails(seen_json('data.json', lambda x: x['events'][0].update(EndingDate=None)), d.DATA_JSON, r'EndingDate.*always filled')
    fails(seen_json('data.json', lambda x: x['history'][1].update(count=None)), d.DATA_JSON, r'history\[\]\.count.*always filled')


def test_a_field_that_stops_being_blankable_fails():
    def keep_all(x):
        for e in x['events']:
            e['removed_on'] = e['removed_on'] or '2026-12-11'
    fails(seen_json('data.json', keep_all), d.DATA_JSON, r'removed_on.*can be blank')

    def after(x):
        for e in x['events']:
            e['first_seen_after'] = e['first_seen_after'] or '2026-01-01'
    fails(seen_json('data.json', after), d.DATA_JSON, r'first_seen_after.*can be blank')


def test_an_array_element_change_fails():
    fails(seen_json('critical.json', lambda x: x['matches'][0]['product_routes'].append(5)), d.CRITICAL_JSON, r'product_routes\[\]')
    fails(seen_json('data.json', lambda x: x['events'][0]['spans'].append('2026-12-11')), d.DATA_JSON, r'spans\[\]')
    fails(seen_json('data.json', lambda x: x['newly_critical'][0]['vnrs'].append(123456)), d.DATA_JSON, r'vnrs\[\].*not vnr')
    fails(seen_json('critical.json', lambda x: x['matches'][0]['product_routes'].append({'route': 'x'})), d.CRITICAL_JSON, r'not in the data dictionary')


def test_an_xml_attribute_change_fails():
    def drop(root):
        for link in root.findall('{http://www.w3.org/2005/Atom}link'):
            link.attrib.pop('rel')
    def add(root):
        root.find('{http://www.w3.org/2005/Atom}link').attrib['title'] = 'x'
    def lang(root):
        root.attrib['{http://www.w3.org/XML/1998/namespace}lang'] = 'sv'
    fails(seen_xml('feed.xml', 'feed', drop), d._ATOM, r'feed/link/@rel', native=False)
    fails(seen_xml('feed.xml', 'feed', add), d._ATOM, r'feed/link/@title', native=False)
    fails(seen_xml('feed.xml', 'feed', lang), d._ATOM, r'xml:lang', native=False)
    fails(seen_xml('critical-feed.xml', 'rss', lambda r: r.attrib.update(version='3.0')), d._RSS, r'rss/@version', native=False)
    fails(seen_xml('critical-feed.xml', 'rss', lambda r: r.attrib.pop('version')), d._RSS, r'rss/@version', native=False)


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
