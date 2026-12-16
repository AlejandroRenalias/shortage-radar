import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from medicine_pages import META_KEYS, page_data
from removed import FIELDS, removed_index


def event(vnr, first, last, removed, name='Elvanse', **extra):
    return dict({'NordicArticleNumber': vnr, 'first_seen': first, 'last_seen': last, 'removed_on': removed, 'name': name, 'Company': 'Takeda', 'gaps': [], 'removed_after_gap': False,
                 'UnavailableFrom': '2026-01-01', 'EndingDate': '2027-01-01', 'impact': 'no_alternative'}, **extra)


def test_only_packages_that_are_not_listed_now_are_in_the_index():
    events = [event('111111', '2026-09-01', '2026-09-15', '2026-09-23'), event('222222', '2026-09-01', '2026-09-15', '2026-09-23'), event('222222', '2026-10-01', '2026-11-20', None)]
    assert [r['NordicArticleNumber'] for r in removed_index(events)] == ['111111']


def test_one_row_for_each_package_the_most_recently_seen_notice_first():
    old, new = event('111111', '2026-01-01', '2026-02-01', '2026-02-08'), event('111111', '2026-09-01', '2026-09-15', '2026-09-23', name='Elvanse')
    other = event('333333', '2026-10-01', '2026-10-20', '2026-10-27', name='Ozempic')
    rows = removed_index([old, new, other])
    assert [(r['NordicArticleNumber'], r['last_seen']) for r in rows] == [('333333', '2026-10-20'), ('111111', '2026-09-15')]


def test_rows_carry_only_what_the_captures_and_the_register_say_and_keep_the_gaps():
    gaps = [{'from': '2026-01-05', 'to': '2026-03-01', 'days': 55}]
    row, = removed_index([event('111111', '2026-01-01', '2026-03-05', '2026-03-12', gaps=gaps, removed_after_gap=False, strength='')])
    assert set(row) <= set(FIELDS)
    assert row['gaps'] == gaps and row['last_seen'] == '2026-03-05' and row['removed_on'] == '2026-03-12'
    # No impact label, dates of the estimate or flags: a past listing makes no claim about supply.
    assert not {'impact', 'EndingDate', 'UnavailableFrom'} & set(row)
    assert 'strength' not in row and json.dumps(row)


def test_a_removal_after_a_long_gap_is_marked_so_its_date_is_not_shown_as_exact():
    row, = removed_index([event('111111', '2024-11-18', '2024-11-18', '2026-09-15', removed_after_gap=True)])
    assert row['removed_after_gap'] is True


def test_a_package_is_one_row_with_the_notice_its_pages_show_whatever_numbers_it_has_had():
    alias = {'package_vnr': '222222', 'package_aliases': ['111111']}
    old, new = event('111111', '2026-09-01', '2026-11-20', '2026-11-24', removed_vs_end='unknown', **alias), event('222222', '2026-09-01', '2026-12-08', '2026-12-09', removed_vs_end='on_end', **alias)
    row, = removed_index([old, new])
    assert (row['NordicArticleNumber'], row['removed_on'], row['removed_vs_end']) == ('222222', '2026-12-09', 'on_end')


def test_a_package_that_is_listed_under_another_number_has_no_row():
    alias = {'package_vnr': '222222', 'package_aliases': ['111111']}
    assert removed_index([event('111111', '2026-09-01', '2026-11-20', '2026-11-24', **alias), event('222222', '2026-12-01', '2026-12-08', None, **alias)]) == []


def test_of_equal_notices_the_order_does_not_matter():
    alias = {'package_vnr': '222222', 'package_aliases': ['111111']}
    both = [event(v, '2026-09-01', '2026-12-08', '2026-12-09', **alias) for v in ('222222', '111111')]
    assert [r['NordicArticleNumber'] for r in removed_index(both)] == [r['NordicArticleNumber'] for r in removed_index(both[::-1])] == ['111111']


@pytest.mark.skipif(not shutil.which('node'), reason='node is not installed')
def test_the_row_the_package_page_and_the_medicine_page_show_the_same_notice():
    alias = {'package_vnr': '222222', 'package_aliases': ['111111', '333333'], 'medicine_page': 'm1', 'pack_label': {'en': '30', 'fi': '30'}}
    events = [event('111111', '2026-09-01', '2026-12-08', '2026-12-09', DateOfTheNotification='2026-09-01', Valid='K', **alias),
              event('333333', '2026-09-01', '2026-12-08', '2026-12-09', DateOfTheNotification='2026-10-01', Valid='K', **alias),
              event('222222', '2026-09-01', '2026-11-20', '2026-11-24', DateOfTheNotification='2026-11-01', Valid='K', **alias)]
    row, = removed_index(events)
    group = {'id': 'm1', 'inputs': {'substances': [], 'form': ['', ''], 'routes': [], 'atc': '', 'device': ['', '']}}
    meta = {k: '' for k in META_KEYS}
    first = page_data(group, events, meta)['packages'][0]['events'][0]
    script = ("const fs=require('fs'),vm=require('vm');const c={Intl,Date,URLSearchParams,events:JSON.parse(process.argv[1])};vm.createContext(c);"
              "vm.runInContext(fs.readFileSync('site/i18n.js','utf8')+'\\n;\\n'+fs.readFileSync('site/lib.js','utf8')+"
              "';out=[\"111111\",\"222222\",\"333333\"].flatMap(v=>[events,[...events].reverse()].map(x=>lookup(v,{events:x}).events[0].NordicArticleNumber))',c);"
              "console.log(JSON.stringify(c.out))")
    out = json.loads(subprocess.run(['node', '-e', script, json.dumps(events)], cwd=ROOT, check=True, capture_output=True, encoding='utf-8').stdout)
    assert set(out) == {row['NordicArticleNumber'], first['NordicArticleNumber']} == {'333333'}
