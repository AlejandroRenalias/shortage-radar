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


def keys(value, path=''):
    """Every key path of a JSON value; a list adds [] to the path of what it holds."""
    if isinstance(value, dict):
        for key, inner in value.items():
            name = f'{path}.{key}' if path else key
            yield name
            yield from keys(inner, name)
    elif isinstance(value, list):
        for inner in value:
            yield from keys(inner, path + '[]')


def elements(node, path):
    yield path
    for child in node:
        name = child.tag.replace('{http://www.w3.org/2005/Atom}', 'atom:' if node.tag in ('channel',) else '')
        yield from elements(child, f'{path}/{name}')


# A day without a change or a new shortage gives an empty list: its fields cannot be asked for then.
MAY_BE_EMPTY = ('feed/entry', 'rss/channel/item', 'items[]', 'newly_critical[]')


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


@pytest.mark.parametrize('name, fields', [('data.json', d.DATA_JSON), ('critical.json', d.CRITICAL_JSON), ('critical-feed.json', d.CRITICAL_FEED_JSON)])
def test_json_fields(name, fields):
    same(keys(json.loads(built(name).read_text(encoding='utf-8'))), fields)


@pytest.mark.parametrize('name', ['feed.xml', 'feed-fi.xml'])
def test_atom_elements(name):
    root = ET.parse(built(name)).getroot()
    same(elements(root, 'feed'), d._ATOM)


def test_rss_elements():
    root = ET.parse(built('critical-feed.xml')).getroot()
    same(elements(root, 'rss'), d._RSS)


def test_capture_columns():
    files = sorted((ROOT / 'data/snapshots').rglob('????-??-??.txt'))
    assert files
    for path in files:
        assert header(path, ';') == [f.name for f in d.CAPTURE], path.name


def rows(pattern):
    for path in sorted(ROOT.glob(pattern)):
        for line in path.read_text(encoding='utf-8').splitlines():
            if line:
                yield json.loads(line)


def test_ledger_fields():
    same({k for row in rows('data/ledger/????-??.jsonl') for k in row}, d.LEDGER)


def test_counts_fields():
    same({k for row in rows('data/ledger/counts/*.jsonl') for k in row}, d.COUNTS)


def test_kanta_columns():
    files = sorted((ROOT / 'data/kanta/extract').glob('*.csv'))
    assert files
    for path in files:
        assert header(path) == [f.name for f in d.KANTA], path.name


def test_a_field_the_dictionary_does_not_have_fails():
    with pytest.raises(AssertionError, match='not in the data dictionary'):
        same([f.name for f in d.CAPTURE] + ['fake'], d.CAPTURE)
    with pytest.raises(AssertionError, match='not in the file'):
        same([f.name for f in d.CAPTURE][1:], d.CAPTURE)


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
