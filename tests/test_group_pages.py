"""Group pages (scripts/group_pages.py): the page re-publishes main's own data, so it must equal current.json and the medicine page list for every register shape."""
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


def outputs(tmp_path, packs, prods, notices):
    """The register through the real parser, then main's own outputs for the notices: (events as in current.json, medicine page lists, group page shards)."""
    path = tmp_path / 'register.xml'
    path.write_text('<Perusrekisteri>' + ''.join(packs + prods) + '</Perusrekisteri>', encoding='utf-8')
    members = {}
    found = register(path, set(notices), set(notices), members, day=DAY)
    events = [dict(found[v], NordicArticleNumber=v, Company=f'Notifier {v}') for v in notices if v in found]
    lists = group_lists(events, members, set(notices), DAY)
    return events, lists, group_shards(events, lists, set(notices), META)


def same_everywhere(events, lists, shards, code='0001'):
    """The page, the medicine list and current.json say the same; returns the page."""
    page = shards[code[-2:]]['groups'][code]
    listed = [p for p in page['packages'] if p['listed']]
    alt = [p for p in page['packages'] if p['alt']]
    assert sorted(p['vnr'] for p in listed) == sorted(e['NordicArticleNumber'] for e in events)
    for p in listed:                                  # a listed row is the notice, field for field
        e = next(e for e in events if e['NordicArticleNumber'] == p['vnr'])
        assert (p['name'], p['strength'], p['pack_label'], p['company']) == (e['name'], e['strength'], e['pack_label'], e['Company'])
    entries = {(i['vnr'], i['name'], i['company']) for i in lists[code]['available']}
    assert {(p['vnr'], p['name'], p['company']) for p in alt} <= entries and {p['vnr'] for p in alt} == {v for v, _, _ in entries}
    assert len({p['vnr'] for p in alt}) == len(alt) == page['counts']['alternatives'] == events[0]['other_packages_count']
    return page


def test_page_equals_current_json_and_the_medicine_list_for_every_combination_of_register_fields(tmp_path):
    cases = list(itertools.product(['1', '0'], ['0', '1', ''], ['', '2020-01-01', '2026-12-01'], ['', '2026-01-01', '2030-01-01']))
    packs, prods = [], []
    for n, (market, short, entry, exit_) in enumerate(cases):
        packs.append(package(f'1{n:05}', f'a{n}'))
        packs.append(package(f'2{n:05}', f'b{n}', market, short, entry, exit_))
        prods += [product(f'a{n}', f'{n:04}', 'Listed'), product(f'b{n}', f'{n:04}', 'Other', company=f'Firma {n % 3}')]
    events, lists, shards = outputs(tmp_path, packs, prods, [f'1{n:05}' for n in range(len(cases))])
    assert len(events) == len(cases)
    for n in range(len(cases)):
        same_everywhere([e for e in events if e['substitution_group'] == f'{n:04}'], lists, shards, f'{n:04}')
    assert_consistent(events, shards, lists)


def test_listed_by_old_vnr_and_a_group_without_a_notice_has_no_page(tmp_path):
    packs = [package('100001', 'a', old='100009'), package('100002', 'a'), package('100003', 'a', market='0'),
             package('200001', 'b'), package('200002', 'b'), package('300001', 'c')]
    prods = [product('a', '0001'), product('b', '0002'), product('c', '')]
    events, lists, shards = outputs(tmp_path, packs, prods, ['100009', '300001'])   # a notice under the old VNR, and a package without a group
    page = same_everywhere([e for e in events if e['NordicArticleNumber'] == '100009'], lists, shards)
    assert page['counts'] == {'listed': 1, 'alternatives': 1, 'companies': 1} and [p['vnr'] for p in page['packages']] == ['100009', '100002']
    assert [c for s in shards.values() for c in s['groups']] == ['0001'] and sorted(shards) == [f'{n:02d}' for n in range(100)]
    assert shards['00']['snapshot_date'] == '2026-11-25'


def test_old_vnr_that_is_also_an_exact_vnr(tmp_path):
    """100002 lists 100001 as an old VNR while 100001 is a package of its own: whatever main gives, the page gives too."""
    packs = [package('100001', 'a'), package('100002', 'a', old='100001'), package('100003', 'a')]
    events, lists, shards = outputs(tmp_path, packs, [product('a', '0001')], ['100001'])
    same_everywhere(events, lists, shards)


def test_two_register_records_of_one_vnr(tmp_path):
    packs = [package('100001', 'a'), package('100002', 'a'), package('100002', 'a'), package('100003', 'a', short='1'), package('100003', 'a')]
    events, lists, shards = outputs(tmp_path, packs, [product('a', '0001')], ['100001'])
    page = same_everywhere(events, lists, shards)
    assert [p['vnr'] for p in page['packages']] == ['100001', '100002', '100003']


def test_duplicate_records_with_different_market_dates_in_either_order(tmp_path):
    for first, second in [('2026-12-01', '2020-01-01'), ('2020-01-01', '2026-12-01')]:
        packs = [package('100001', 'a'), package('100002', 'a', entry=first), package('100002', 'a', entry=second)]
        events, lists, shards = outputs(tmp_path, packs, [product('a', '0001')], ['100001'])
        same_everywhere(events, lists, shards)


def test_duplicate_records_with_different_names_and_holders_in_either_order(tmp_path):
    """Review fixtures. (1) 100002 has two records, A Flagged (short, sorts first) and Z Eligible, one of them with the notice as old VNR. (2) The notice's own
    VNR has two records, Z Eligible with Kaupan 0 and A Flagged with Kaupan 1."""
    prods = [product('a', '0001', 'Listed'), product('f', '0001', 'A Flagged', company='Flagged Co'), product('z', '0001', 'Z Eligible', company='Eligible Co')]
    flagged, eligible = package('100002', 'f', short='1', entry='2020-01-01'), package('100002', 'z', short='0', entry='2020-01-01', old='100001')
    for order in ([flagged, eligible], [eligible, flagged]):
        events, lists, shards = outputs(tmp_path, [package('100001', 'a')] + order, prods, ['100001'])
        page = same_everywhere(events, lists, shards)
        for row in (p for p in page['packages'] if p['alt']):      # every alternative shows the record of the medicine list
            assert (row['name'], row['company']) == (lists['0001']['available'][0]['name'], lists['0001']['available'][0]['company'])
        assert_consistent(events, shards, lists)
    z0, a1 = package('100001', 'z', market='0'), package('100001', 'f', market='1', short='1')
    for order in ([z0, a1], [a1, z0]):
        events, lists, shards = outputs(tmp_path, order + [package('100005', 'a')], prods, ['100001'])
        same_everywhere(events, lists, shards)
        assert_consistent(events, shards, lists)


def test_the_build_check_stops_a_page_that_differs_from_its_sources(tmp_path):
    packs = [package('100001', 'a'), package('100002', 'z'), package('100003', 'z')]
    prods = [product('a', '0001', 'Listed'), product('z', '0001', 'Z Eligible', company='Eligible Co')]
    for change in (lambda p: p['packages'][1].update(name='Other'), lambda p: p['counts'].update(alternatives=5), lambda p: p['packages'][0].update(vnr='999999')):
        events, lists, shards = outputs(tmp_path, packs, prods, ['100001'])
        same_everywhere(events, lists, shards)
        assert_consistent(events, shards, lists)
        change(shards['01']['groups']['0001'])
        with pytest.raises(ValueError, match='0001'):
            assert_consistent(events, shards, lists)


def test_heading_comes_from_the_notices_of_the_group():
    def event(vnr, name, substances):
        return {'NordicArticleNumber': vnr, 'name': name, 'substances': substances, 'strength': '18 mikrog', 'form': 'inhalaatiojauhe', 'pack_label': {'en': '30', 'fi': '30'}, 'Company': 'X',
                'other_packages_count': 0}
    assert group_page([event('3', 'Stada', 'Tiotropium bromide monohydrate')], [], set())['heading']['substance'] == 'Tiotropium'
    assert group_page([event('4', 'Salt', 'Rivastigmine hydrogen tartrate')], [], set())['heading']['substance'] == 'Rivastigmine'


@pytest.mark.skipif(not (ROOT / 'site/current.json').exists() or not (ROOT / 'site/g/00.json').exists(), reason='needs a build (python scripts/build.py); the pages-build job runs it')
def test_real_build_every_group_page_agrees_with_current_json():
    """Exhaustive, over the real build output: for every group with a current notice, the page lists exactly its notices, and its alternatives count is the value
    current.json holds for each of them."""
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
    assert set(pages) == set(by_group) and len(pages) > 300      # a page for every group with a notice, and for no other
    for code, events in by_group.items():
        page = pages[code]
        assert {e['other_packages_count'] for e in events} == {page['counts']['alternatives']}, code
        assert page['counts']['alternatives'] == sum(p['alt'] for p in page['packages']) and page['counts']['listed'] == sum(p['listed'] for p in page['packages']) == len(events)
        assert sorted(p['vnr'] for p in page['packages'] if p['listed']) == sorted(e['NordicArticleNumber'] for e in events), code
        assert page['counts']['companies'] == len(page['alt_companies']) <= page['counts']['alternatives']
        assert all(p['listed'] for p in page['packages'][:page['counts']['listed']])         # listed ones first
        assert not any(p['alt'] and p['listed'] for p in page['packages'])
    nogroup = {e['NordicArticleNumber'] for e in current if not e.get('substitution_group')}
    assert not nogroup & {p['vnr'] for g in pages.values() for p in g['packages']}            # a package without a group is on no group page
    sizes = [(ROOT / f'site/g/{n:02d}.json').stat().st_size for n in range(100)]
    assert max(sizes) < 60000, max(sizes)                                                    # small files, one per two last digits
