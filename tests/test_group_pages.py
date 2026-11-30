"""Group pages (scripts/group_pages.py): the page data must come from the same classification as `alternatives` and `impact`."""
import itertools
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build import group_lists, register
from group_pages import assert_consistent, group_page, group_shards, shard_name

ROOT = Path(__file__).resolve().parents[1]
META = {'archive_start': '2026-11-01', 'snapshot_date': '2026-11-25', 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None}
DAY = '2026-11-25'


def package(vnr, ref, market='1', short='0', entry='', exit_='', old=''):
    kaupan = f'<Kaupanolo><Kaupan>{market}</Kaupan>' + (f'<Kauppaantulopaiva>{entry}</Kauppaantulopaiva>' if entry else '') + (f'<Kaupastapoistumispaiva>{exit_}</Kaupastapoistumispaiva>' if exit_ else '') + '</Kaupanolo>'
    return f'<Pakkaus Laakevalmiste-ref="{ref}"><VNR-numero>{vnr}</VNR-numero>{"<VanhaVNR>" + old + "</VanhaVNR>" if old else ""}{kaupan}<SaatavuushairioTiedot><Saatavuushairio>{short}</Saatavuushairio></SaatavuushairioTiedot></Pakkaus>'


def product(ref, group, name='Nimi', strength='1 mg', company='Firma'):
    grp = f'<Substituutioryhma value="{group}"/>' if group else ''
    return f'<Laakevalmiste id="{ref}"><Kauppanimi>{name}</Kauppanimi><Vahvuus>{strength}</Vahvuus><Laakemuoto value="tabletti"/>{grp}<Myyntilupa><Haltija>{company}</Haltija></Myyntilupa></Laakevalmiste>'


def test_page_alternatives_equal_the_impact_count_for_every_combination_of_register_fields(tmp_path):
    """Every combination of the fields the rule reads, one listed package and one other package in each group: the page's alternatives,
    the `other_packages_count` of the listed package and the medicine page list always agree."""
    cases = list(itertools.product(['1', '0'], ['0', '1', ''], ['', '2020-01-01', '2026-12-01'], ['', '2026-01-01', '2030-01-01']))
    packs, prods = [], []
    for n, (market, short, entry, exit_) in enumerate(cases):
        packs.append(package(f'1{n:05}', f'a{n}'))
        packs.append(package(f'2{n:05}', f'b{n}', market, short, entry, exit_))
        prods += [product(f'a{n}', f'{n:04}', 'Listed'), product(f'b{n}', f'{n:04}', 'Other', company=f'Firma {n % 3}')]
    path = tmp_path / 'register.xml'
    path.write_text('<Perusrekisteri>' + ''.join(packs + prods) + '</Perusrekisteri>', encoding='utf-8')
    listed = {f'1{n:05}' for n in range(len(cases))}
    members = {}
    found = register(path, listed, listed, members, day=DAY)
    codes = {found[v]['substitution_group'] for v in listed}
    shards = group_shards(codes, members, listed, DAY, listed, META)
    lists = group_lists([{'substitution_group': c} for c in codes], members, listed, DAY)
    for n in range(len(cases)):
        page = shards[shard_name(f'{n:04}')]['groups'][f'{n:04}']
        assert page['counts']['alternatives'] == found[f'1{n:05}']['other_packages_count'] == len(lists[f'{n:04}']['available']) == sum(p['alt'] for p in page['packages'])
        assert page['counts']['listed'] == sum(p['listed'] for p in page['packages']) == 1
        assert page['packages'][0]['listed'] is True


def test_listed_by_old_vnr_counts_once_and_a_group_without_a_listed_package_has_no_page(tmp_path):
    packs = [package('100001', 'a', old='100009'), package('100002', 'a'), package('100003', 'a', market='0'),
             package('200001', 'b'), package('200002', 'b'), package('300001', 'c')]
    prods = [product('a', '0001'), product('b', '0002'), product('c', '')]
    path = tmp_path / 'register.xml'
    path.write_text('<Perusrekisteri>' + ''.join(packs + prods) + '</Perusrekisteri>', encoding='utf-8')
    listed = {'100009', '300001'}   # a notice under the old VNR of 100001, and a package without a group
    members = {}
    found = register(path, listed, listed, members, day=DAY)
    assert found['100009']['current_vnr'] == '100001' and found['300001']['substitution_group'] == ''
    shards = group_shards({'0001'}, members, listed, DAY, {'100009'}, META)
    page = shards['01']['groups']['0001']
    assert page['counts'] == {'market': 2, 'listed': 1, 'alternatives': 1, 'companies': 1}   # 100003 is off the market and not listed: no row
    assert [(p['vnr'], p['listed'], p['link']) for p in page['packages']] == [('100001', True, '100009'), ('100002', False, '')]
    assert found['100009']['other_packages_count'] == page['counts']['alternatives']
    # Group 0002 has no listed package, and a package without a group has no page: neither is in any file.
    every = group_shards({'0001', '0002', ''}, members, listed, DAY, set(), META)
    assert [c for s in every.values() for c in s['groups']] == ['0001']
    assert sorted(every) == [f'{n:02d}' for n in range(100)] and every['00']['snapshot_date'] == '2026-11-25'


def all_outputs(tmp_path, packs, prods, listed):
    """The register through the real parser, then every output that reads it: (found, members, group page, medicine page lists)."""
    path = tmp_path / 'register.xml'
    path.write_text('<Perusrekisteri>' + ''.join(packs + prods) + '</Perusrekisteri>', encoding='utf-8')
    members = {}
    found = register(path, listed, listed, members, day=DAY)
    codes = {f['substitution_group'] for f in found.values() if f['substitution_group']}
    shards = group_shards(codes, members, listed, DAY, listed, META)
    lists = group_lists([{'substitution_group': c} for c in codes], members, listed, DAY)
    return found, members, shards, lists


def agree(found, shards, lists, notice, code='0001'):
    """Whatever the register's quirks give, current.json, the medicine page list and the group page give the SAME alternatives for the notice. Returns the VNRs."""
    page = shards[code[-2:]]['groups'][code]
    alt = [p['vnr'] for p in page['packages'] if p['alt']]
    assert len(alt) == len(set(alt)) == page['counts']['alternatives'] == found[notice]['other_packages_count']
    assert set(alt) == {p['vnr'] for p in lists[code]['available']}
    return alt


def test_an_old_vnr_that_is_also_an_exact_vnr_gives_the_same_result_on_the_page_the_list_and_current_json(tmp_path):
    """Notice 100001 is the exact package 100001, and package 100002 also lists 100001 as an old VNR. The register matching of main (kept as it is) treats
    both packages as on the list; the three outputs agree on it, so none can disagree with another."""
    packs = [package('100001', 'a'), package('100002', 'a', old='100001'), package('100003', 'a')]
    found, members, shards, lists = all_outputs(tmp_path, packs, [product('a', '0001')], {'100001'})
    assert agree(found, shards, lists, '100001') == ['100003']
    assert_consistent([dict(found['100001'], NordicArticleNumber='100001')], shards, lists)


def test_two_register_records_of_one_vnr_give_the_same_result_on_the_page_the_list_and_current_json(tmp_path):
    """Two records for the alternative VNR 100002, and two with different flags for 100003: current.json counts a VNR once; the page agrees, with one row."""
    packs = [package('100001', 'a'), package('100002', 'a'), package('100002', 'a'), package('100003', 'a', short='1'), package('100003', 'a')]
    found, members, shards, lists = all_outputs(tmp_path, packs, [product('a', '0001')], {'100001'})
    assert agree(found, shards, lists, '100001') == ['100002', '100003']
    page = shards['01']['groups']['0001']
    assert [p['vnr'] for p in page['packages']] == ['100001', '100002', '100003'] and page['counts']['market'] == 3
    assert_consistent([dict(found['100001'], NordicArticleNumber='100001')], shards, lists)


def test_duplicate_records_with_different_market_dates_give_the_same_result_in_either_order(tmp_path):
    """Two records for 100002, both Kaupan 1 and Saatavuushairio 0, entering the market on 1 Dec and in 2020; build day 25 Nov."""
    for first, second in [('2026-12-01', '2020-01-01'), ('2020-01-01', '2026-12-01')]:
        packs = [package('100001', 'a'), package('100002', 'a', entry=first), package('100002', 'a', entry=second)]
        found, members, shards, lists = all_outputs(tmp_path, packs, [product('a', '0001')], {'100001'})
        assert agree(found, shards, lists, '100001') == ['100002']


def test_a_row_with_two_records_takes_all_its_fields_from_the_record_that_qualifies(tmp_path):
    """Two records for 100002 with different names and holders, both on the market since 2020: A is flagged short and sorts first, Z is not. The page shows
    Z (name and company), as the medicine list does; fields of two records are never mixed. The same in both file orders."""
    flagged = package('100002', 'f', short='1', entry='2020-01-01')
    eligible = package('100002', 'z', short='0', entry='2020-01-01')
    prods = [product('a', '0001', 'Listed'), product('f', '0001', 'A Flagged', company='Flagged Co'), product('z', '0001', 'Z Eligible', company='Eligible Co')]
    for order in ([flagged, eligible], [eligible, flagged]):
        found, members, shards, lists = all_outputs(tmp_path, [package('100001', 'a')] + order, prods, {'100001'})
        assert agree(found, shards, lists, '100001') == ['100002']
        page = shards['01']['groups']['0001']
        row = next(p for p in page['packages'] if p['vnr'] == '100002')
        assert (row['name'], row['company']) == ('Z Eligible', 'Eligible Co') == (lists['0001']['available'][0]['name'], lists['0001']['available'][0]['company'])
        assert page['alt_companies'] == ['Eligible Co']
        assert_consistent([dict(found['100001'], NordicArticleNumber='100001')], shards, lists)
        row['name'] = 'A Flagged'      # a row that shows another record than the medicine list stops the build
        with pytest.raises(ValueError, match='100002'):
            assert_consistent([dict(found['100001'], NordicArticleNumber='100001')], shards, lists)


def test_the_build_check_stops_pages_that_disagree_with_current_json(tmp_path):
    found, members, shards, lists = all_outputs(tmp_path, [package('100001', 'a'), package('100002', 'a')], [product('a', '0001')], {'100001'})
    event = dict(found['100001'], NordicArticleNumber='100001')
    assert_consistent([event], shards, lists)
    with pytest.raises(ValueError, match='0001'):
        assert_consistent([dict(event, other_packages_count=2)], shards, lists)
    shards['01']['groups']['0001']['packages'][0]['listed'] = False
    with pytest.raises(ValueError, match='0001'):
        assert_consistent([event], shards, lists)


def test_heading_comes_from_the_listed_packages_and_rows_list_the_listed_first():
    def member(vnr, name, substances, listed):
        return ({'vnr': vnr, 'old': set(), 'market': '1', 'short': False, 'name': name, 'strength': '18 mikrog', 'form': 'inhalaatiojauhe', 'pack': '30', 'pack_label': {'en': '30', 'fi': '30'},
                 'company': 'X', 'substances': substances, 'entry': '', 'exit': ''}, listed, not listed)
    rows = [member('1', 'Tiogiva', 'Tiotropium bromide monohydrate, Lactose anhydrous', False), member('2', 'Tiogiva', 'Tiotropium bromide monohydrate, Lactose anhydrous', False),
            member('3', 'Stada', 'Tiotropium bromide monohydrate', True), member('4', 'Salt', 'Rivastigmine hydrogen tartrate', True)]
    assert group_page(rows[:3], set())['heading']['substance'] == 'Tiotropium'
    assert group_page(rows[3:], set())['heading']['substance'] == 'Rivastigmine'
    assert [p['vnr'] for p in group_page(rows[:3], set())['packages']] == ['3', '1', '2']


@pytest.mark.skipif(not (ROOT / 'site/current.json').exists() or not (ROOT / 'site/g/00.json').exists(), reason='needs a build (python scripts/build.py); the pages-build job runs it')
def test_real_build_every_group_page_agrees_with_current_json():
    """Exhaustive, over the real build output: for every group on the list, the page's alternatives count is the value current.json holds
    for each of its packages, and the rows marked as on the shortage list are exactly the listed packages of the group."""
    current = json.loads((ROOT / 'site/current.json').read_text(encoding='utf-8'))['events']
    pages = {}
    for n in range(100):
        shard = json.loads((ROOT / f'site/g/{n:02d}.json').read_text(encoding='utf-8'))
        for code, page in shard['groups'].items():
            assert shard_name(code) == f'{n:02d}' and code not in pages
            pages[code] = page
    by_group = {}
    for e in current:
        if e.get('substitution_group'):
            by_group.setdefault(e['substitution_group'], []).append(e)
    assert set(pages) == set(by_group) and len(pages) > 300      # a page for every group with a listed package, and for no other
    for code, events in by_group.items():
        page = pages[code]
        assert {e['other_packages_count'] for e in events} == {page['counts']['alternatives']}, code
        assert page['counts']['alternatives'] == sum(p['alt'] for p in page['packages']) and page['counts']['listed'] == sum(p['listed'] for p in page['packages'])
        assert {p['vnr'] for p in page['packages'] if p['listed']} >= {e.get('current_vnr') or e['NordicArticleNumber'] for e in events}, code
        assert page['counts']['companies'] == len(page['alt_companies']) <= page['counts']['alternatives']
        assert all(p['listed'] for p in page['packages'][:page['counts']['listed']])         # listed ones first
        assert not any(p['alt'] and p['listed'] for p in page['packages'])
    nogroup = {e['NordicArticleNumber'] for e in current if not e.get('substitution_group')}
    assert not nogroup & {p['vnr'] for g in pages.values() for p in g['packages']}            # a package without a group is on no group page
    sizes = [(ROOT / f'site/g/{n:02d}.json').stat().st_size for n in range(100)]
    assert max(sizes) < 60000, max(sizes)                                                    # small files, one per two last digits
