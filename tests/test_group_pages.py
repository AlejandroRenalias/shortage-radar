"""Group pages (scripts/group_pages.py): the page re-publishes main's own data, so it must equal current.json and the medicine page list for every register shape."""
import itertools
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build import group_lists, register
import group_pages
from group_pages import differences, group_page, group_shards, publish_groups, shard_name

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
    shards, withheld = group_shards(events, lists, META)
    return events, lists, shards, withheld


def same_everywhere(events, lists, shards, withheld, code='0001'):
    """The page, the medicine list and current.json say the same; returns the page."""
    assert withheld == {}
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
    events, lists, shards, withheld = outputs(tmp_path, packs, prods, [f'1{n:05}' for n in range(len(cases))])
    assert len(events) == len(cases)
    for n in range(len(cases)):
        same_everywhere([e for e in events if e['substitution_group'] == f'{n:04}'], lists, shards, withheld, f'{n:04}')


def test_listed_by_old_vnr_and_a_group_without_a_notice_has_no_page(tmp_path):
    packs = [package('100001', 'a', old='100009'), package('100002', 'a'), package('100003', 'a', market='0'),
             package('200001', 'b'), package('200002', 'b'), package('300001', 'c')]
    prods = [product('a', '0001'), product('b', '0002'), product('c', '')]
    events, lists, shards, withheld = outputs(tmp_path, packs, prods, ['100009', '300001'])   # a notice under the old VNR, and a package without a group
    page = same_everywhere([e for e in events if e['NordicArticleNumber'] == '100009'], lists, shards, withheld)
    assert page['counts'] == {'listed': 1, 'alternatives': 1, 'companies': 1} and [p['vnr'] for p in page['packages']] == ['100009', '100002']
    assert [c for s in shards.values() for c in s['groups']] == ['0001'] and sorted(shards) == [f'{n:02d}' for n in range(100)]
    assert shards['00']['snapshot_date'] == '2026-11-25'


def test_old_vnr_that_is_also_an_exact_vnr_is_withheld_not_fatal(tmp_path):
    """100002 lists 100001 as an old VNR while 100001 is a package of its own: main's medicine list marks both as on the list, current.json one. The page is not
    published for that group (it is in the withheld list) and the other group is."""
    packs = [package('100001', 'a'), package('100002', 'a', old='100001'), package('100003', 'a'), package('200001', 'b'), package('200002', 'b')]
    events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', '0001'), product('b', '0002')], ['100001', '200001'])
    assert withheld == {'0001': 'listed_package'} and '0001' not in shards['01']['groups']
    same_everywhere([e for e in events if e['substitution_group'] == '0002'], lists, shards, {}, '0002')


def test_two_register_records_of_one_vnr(tmp_path):
    packs = [package('100001', 'a'), package('100002', 'a'), package('100002', 'a'), package('100003', 'a', short='1'), package('100003', 'a')]
    events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', '0001')], ['100001'])
    page = same_everywhere(events, lists, shards, withheld)
    assert [p['vnr'] for p in page['packages']] == ['100001', '100002', '100003']


def test_duplicate_records_with_different_market_dates_in_either_order(tmp_path):
    for first, second in [('2026-12-01', '2020-01-01'), ('2020-01-01', '2026-12-01')]:
        packs = [package('100001', 'a'), package('100002', 'a', entry=first), package('100002', 'a', entry=second)]
        events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', '0001')], ['100001'])
        same_everywhere(events, lists, shards, withheld)


def test_reversed_exact_vnr_fixture(tmp_path):
    """The notice's own VNR has two records, Z Eligible with Kaupan 0 and A Flagged with Kaupan 1. In the order where current.json and the medicine list name the same
    package the page is published; where they name two, it is withheld."""
    prods = [product('a', '0001', 'Listed'), product('f', '0001', 'A Flagged', company='Flagged Co'), product('z', '0001', 'Z Eligible', company='Eligible Co')]
    z0, a1 = package('100001', 'z', market='0'), package('100001', 'f', market='1', short='1')
    events, lists, shards, withheld = outputs(tmp_path, [z0, a1, package('100005', 'a')], prods, ['100001'])
    same_everywhere(events, lists, shards, withheld)
    events, lists, shards, withheld = outputs(tmp_path, [a1, z0, package('100005', 'a')], prods, ['100001'])
    assert withheld == {'0001': 'listed_package'} and '0001' not in shards['01']['groups']


def test_duplicate_records_with_different_names_and_holders_in_either_order(tmp_path):
    """100002 has two records, A Flagged (short, sorts first) and Z Eligible: the page shows the alternative the medicine list shows."""
    prods = [product('a', '0001', 'Listed'), product('f', '0001', 'A Flagged', company='Flagged Co'), product('z', '0001', 'Z Eligible', company='Eligible Co')]
    flagged, eligible = package('100002', 'f', short='1', entry='2020-01-01'), package('100002', 'z', short='0', entry='2020-01-01')
    for order in ([flagged, eligible], [eligible, flagged]):
        events, lists, shards, withheld = outputs(tmp_path, [package('100001', 'a')] + order, prods, ['100001'])
        page = same_everywhere(events, lists, shards, withheld)
        assert [(p['name'], p['company']) for p in page['packages'] if p['alt']] == [('Z Eligible', 'Eligible Co')]


def test_alias_only_duplicate_withholds_the_group_and_changes_nothing_else(tmp_path):
    """The notice 100001 is only an old VNR of A Flagged (no record of its own) and 100002 has a second record Z Eligible: the register gives main's outputs that
    disagree. The build goes on, the group is withheld, and every other group is the same as without it."""
    prods = [product('a', '0001', 'Listed'), product('f', '0001', 'A Flagged', company='Flagged Co'), product('z', '0001', 'Z Eligible', company='Eligible Co'),
             product('b', '0002', 'Own'), product('c', '0002', 'Other', company='Other Co')]
    other = [package('200001', 'b'), package('200002', 'c')]
    flagged, eligible = package('100002', 'f', short='1', entry='2020-01-01', old='100001'), package('100002', 'z', short='0', entry='2020-01-01')
    for order in ([flagged, eligible], [eligible, flagged]):
        events, lists, shards, withheld = outputs(tmp_path, order + other, prods, ['100001', '200001'])
        assert list(withheld) == ['0001'] and '0001' not in shards['01']['groups']
        alone = outputs(tmp_path, other, prods, ['200001'])
        assert shards['02'] == alone[2]['02']
        same_everywhere([e for e in events if e['substitution_group'] == '0002'], lists, shards, {}, '0002')


def test_the_page_is_made_from_the_published_list_even_when_another_day_would_give_another(tmp_path):
    """Midnight between two builds of the list: 100002 is on the market until 25 Nov (exit 26 Nov) and 100003 enters on 26 Nov. The page follows the list that p/ holds (25 Nov), never a
    second one made on 26 Nov, so page and p/ cannot differ."""
    packs = [package('100001', 'a'), package('100002', 'a', entry='2020-01-01', exit_='2026-11-26'), package('100003', 'a', entry='2026-11-26')]
    events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', '0001')], ['100001'])
    page = same_everywhere(events, lists, shards, withheld)
    assert [p['vnr'] for p in page['packages'] if p['alt']] == ['100002']
    members = {}
    register(tmp_path / 'register.xml', {'100001'}, {'100001'}, members, day='2026-11-26')
    later = group_lists(events, members, {'100001'}, '2026-11-26')
    assert [i['vnr'] for i in later['0001']['available']] == ['100003']      # the other day really differs
    assert [p['vnr'] for p in page['packages'] if p['alt']] == [i['vnr'] for i in lists['0001']['available']]


def test_a_group_whose_page_differs_from_its_sources_in_any_field_is_withheld(tmp_path):
    packs = [package('100001', 'a'), package('100002', 'z'), package('100003', 'z')]
    prods = [product('a', '0001', 'Listed'), product('z', '0001', 'Z Eligible', company='Eligible Co')]
    events, lists, shards, withheld = outputs(tmp_path, packs, prods, ['100001'])
    same_everywhere(events, lists, shards, withheld)
    for change in (lambda e, l: e[0].update(strength='9 mg'), lambda e, l: e[0].update(other_packages_count=5), lambda e, l: e[0].update(Company='Else'),
                   lambda e, l: l['0001']['available'][0].update(company='Else'), lambda e, l: l['0001']['available'][0].update(strength='9 mg'),
                   lambda e, l: l['0001']['short'][0].update(name='Else')):
        events, lists, shards, withheld = outputs(tmp_path, packs, prods, ['100001'])
        page = shards['01']['groups']['0001']
        change(events, lists)       # the sources change after the page was made
        assert differences(events, lists['0001'], page)


def test_heading_comes_from_the_notices_of_the_group():
    def event(vnr, name, substances):
        return {'NordicArticleNumber': vnr, 'name': name, 'substances': substances, 'strength': '18 mikrog', 'form': 'inhalaatiojauhe', 'pack_label': {'en': '30', 'fi': '30'}, 'Company': 'X',
                'other_packages_count': 0}
    assert group_page([event('3', 'Stada', 'Tiotropium bromide monohydrate')], [])['heading']['substance'] == 'Tiotropium'
    assert group_page([event('4', 'Salt', 'Rivastigmine hydrogen tartrate')], [])['heading']['substance'] == 'Rivastigmine'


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
    assert json.loads((ROOT / 'site/g/withheld.json').read_text(encoding='utf-8')) == {'withheld': {}}      # on the real data no group is withheld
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


def test_no_alternative_row_has_a_link_target(tmp_path):
    """Only a listed row links (to its own notice); an alternative is plain text with its VNR."""
    packs = [package('100001', 'a'), package('100002', 'a'), package('100003', 'a')]
    events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', '0001')], ['100001', '100002'])
    page = shards['01']['groups']['0001']
    assert all(p['link'] == '' for p in page['packages'] if p['alt'])
    assert [p['link'] for p in page['packages'] if p['listed']] == [p['vnr'] for p in page['packages'] if p['listed']]
    page['packages'][-1]['link'] = '100003'
    page['packages'][-1]['alt'] = True
    page['packages'][-1]['listed'] = False
    assert 'alternative_link' in differences(events, lists['0001'], page)


@pytest.mark.parametrize('code', ['7', '12345', '', 'abc', '00 1', '07'])
def test_an_odd_group_code_never_stops_the_build(tmp_path, code):
    """Main builds p/NN.json for any code the register writes; a group page exists only for four digits, other codes are withheld (or have no group at all)."""
    packs = [package('100001', 'a'), package('100002', 'a'), package('200001', 'b'), package('200002', 'b')]
    events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', code), product('b', '0002')], ['100001', '200001'])
    assert sorted(shards) == [f'{n:02d}' for n in range(100)]
    assert '0002' in shards['02']['groups']
    if code:
        assert withheld == {code: 'code'} and not any(code in sh['groups'] for sh in shards.values())
    else:
        assert withheld == {}


def test_a_forced_exception_withholds_the_group_or_the_whole_step_and_the_build_goes_on(tmp_path, monkeypatch, capsys):
    packs = [package('100001', 'a'), package('100002', 'a'), package('200001', 'b'), package('200002', 'b')]
    events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', '0001'), product('b', '0002')], ['100001', '200001'])
    real = group_pages.differences

    def broken(events, entries, page):
        if events[0]['substitution_group'] == '0001':
            raise RuntimeError('forced')
        return real(events, entries, page)
    monkeypatch.setattr(group_pages, 'differences', broken)
    shards, withheld = group_shards(events, lists, META)
    assert withheld == {'0001': 'error'} and '0002' in shards['02']['groups'] and '::warning::' in capsys.readouterr().out
    # The whole step breaks (no p/ files, unreadable meta): empty shards and `*`, nothing raised.
    site = tmp_path / 'site'
    (site / 'p').mkdir(parents=True)
    (site / 'p' / '01.json').write_text('not json', encoding='utf-8')
    result = publish_groups(site, events, META)
    assert result == {'*': 'error'}
    assert json.loads((site / 'g' / 'withheld.json').read_text(encoding='utf-8')) == {'withheld': {'*': 'error'}}
    assert all(json.loads((site / 'g' / f'{n:02d}.json').read_text(encoding='utf-8'))['groups'] == {} for n in range(100))
    assert '::warning::Group pages not built' in capsys.readouterr().out
    # A site folder that cannot be written does not raise either.
    publish_groups(tmp_path / 'missing' / 'deeper', events, META)
