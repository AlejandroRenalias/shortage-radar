"""Group pages (scripts/group_pages.py): the page re-publishes main's own data, so it must equal current.json and the medicine page list for every register shape."""
import itertools
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build import group_lists, register
import group_pages
from triage import UNKNOWN, level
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
    assert page['counts']['alternatives'] == events[0]['other_packages_count'] and len({p['vnr'] for p in alt}) == len(alt) == (page['counts']['alternatives'] or 0)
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
    assert withheld == {'0001': 'listed_package'} and shards['01']['groups']['0001'] == {'withheld': withheld['0001']}
    same_everywhere([e for e in events if e['substitution_group'] == '0002'], lists, shards, {}, '0002')


def test_two_register_records_of_one_vnr(tmp_path):
    packs = [package('100001', 'a'), package('100002', 'a'), package('100002', 'a'), package('100003', 'a', short='1'), package('100003', 'a')]
    events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', '0001')], ['100001'])
    page = same_everywhere(events, lists, shards, withheld)
    # The two records of 100002 say the same. Those of 100003 do not agree on the shortage flag: it is not counted or named as an alternative.
    assert [p['vnr'] for p in page['packages']] == ['100001', '100002'] and page['counts']['alternatives'] == 1


def test_duplicate_records_with_different_market_dates_in_either_order(tmp_path):
    for first, second in [('2026-12-01', '2020-01-01'), ('2020-01-01', '2026-12-01')]:
        packs = [package('100001', 'a'), package('100002', 'a', entry=first), package('100002', 'a', entry=second)]
        events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', '0001')], ['100001'])
        same_everywhere(events, lists, shards, withheld)


def test_reversed_exact_vnr_fixture(tmp_path):
    """Both rows can apply. The group is shared, but the name is unresolved and the group page is withheld in either order."""
    prods = [product('a', '0001', 'Listed'), product('f', '0001', 'A Flagged', company='Flagged Co'), product('z', '0001', 'Z Eligible', company='Eligible Co')]
    prods += [product('b', '0002', 'Own'), product('c', '0002', 'Other', company='Other Co')]
    other = [package('200001', 'b'), package('200002', 'c')]
    z0, a1 = package('100001', 'z', market='0'), package('100001', 'f', market='1', short='1')
    for order in ([z0, a1], [a1, z0]):
        events, lists, shards, withheld = outputs(tmp_path, order + [package('100005', 'a')] + other, prods, ['100001', '200001'])
        # The build goes on, and every other group is the same as without it.
        assert shards['02'] == outputs(tmp_path, other, prods, ['200001'])[2]['02']
        same_everywhere([e for e in events if e['substitution_group'] == '0002'], lists, shards, {}, '0002')
        event, = [e for e in events if e['substitution_group'] == '0001']
        assert event['current_vnr'] == '100001' and event['substitution_group'] == '0001'
        assert 'name' not in event
        assert withheld == {'0001': 'listed_package'} and shards['01']['groups']['0001'] == {'withheld': withheld['0001']}


def test_duplicate_records_with_different_names_and_holders_in_either_order(tmp_path):
    """100002 is the only other package and has two records, A Flagged (short) and Z Eligible: it is not known if there is an alternative, and none is named."""
    prods = [product('a', '0001', 'Listed'), product('f', '0001', 'A Flagged', company='Flagged Co'), product('z', '0001', 'Z Eligible', company='Eligible Co')]
    flagged, eligible = package('100002', 'f', short='1', entry='2020-01-01'), package('100002', 'z', short='0', entry='2020-01-01')
    for order in ([flagged, eligible], [eligible, flagged]):
        events, lists, shards, withheld = outputs(tmp_path, [package('100001', 'a')] + order, prods, ['100001'])
        page = same_everywhere(events, lists, shards, withheld)
        assert page['counts'] == {'listed': 1, 'alternatives': None, 'companies': 0} and level(events[0]) == UNKNOWN
        # Nor is it named as one with a shortage flag: only one of its records says so. On the shortage list itself, it is.
        assert [p['vnr'] for p in lists['0001']['short']] == ['100001']
        assert {p['vnr'] for p in outputs(tmp_path, [package('100001', 'a')] + order, prods, ['100001', '100002'])[1]['0001']['short']} == {'100001', '100002'}
        # With a package whose records agree beside it, only that one is counted and named.
        page = same_everywhere(*outputs(tmp_path, [package('100001', 'a'), package('100003', 'a')] + order, prods, ['100001']))
        assert page['counts']['alternatives'] == 1 and [p['vnr'] for p in page['packages'] if p['alt']] == ['100003']


def test_alias_only_duplicate_is_not_its_own_alternative_and_changes_nothing_else(tmp_path):
    """The notice 100001 is only an old VNR of A Flagged (no record of its own) and 100002 has a second record Z Eligible: 100002 is the listed package itself, so it is not named as
    another one. Every other group is the same as without it."""
    prods = [product('a', '0001', 'Listed'), product('f', '0001', 'A Flagged', company='Flagged Co'), product('z', '0001', 'Z Eligible', company='Eligible Co'),
             product('b', '0002', 'Own'), product('c', '0002', 'Other', company='Other Co')]
    other = [package('200001', 'b'), package('200002', 'c')]
    flagged, eligible = package('100002', 'f', short='1', entry='2020-01-01', old='100001'), package('100002', 'z', short='0', entry='2020-01-01')
    for order in ([flagged, eligible], [eligible, flagged]):
        events, lists, shards, withheld = outputs(tmp_path, order + other, prods, ['100001', '200001'])
        page = same_everywhere([e for e in events if e['substitution_group'] == '0001'], lists, shards, withheld)
        assert page['counts']['alternatives'] == 0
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
    assert not [c for c, page in pages.items() if 'withheld' in page]      # on the real data no group is withheld
    assert all(json.loads((ROOT / f'site/g/{n:02d}.json').read_text(encoding='utf-8'))['v'] == 1 for n in range(100))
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


@pytest.mark.parametrize('code', ['7', '12345', '', 'abc', '00 1', '07', '٠٠٠١', '０００１', '000١', '²²²²'])
def test_an_odd_group_code_never_stops_the_build(tmp_path, code):
    """Main builds p/NN.json for any code the register writes; a group page exists only for exactly four ASCII digits. Other codes (Arabic-Indic, full-width and other
    Unicode digits too) have no shard entry and are reported with reason `code`."""
    packs = [package('100001', 'a'), package('100002', 'a'), package('200001', 'b'), package('200002', 'b')]
    events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', code), product('b', '0002')], ['100001', '200001'])
    assert sorted(shards) == [f'{n:02d}' for n in range(100)] and all(sh['v'] == 1 for sh in shards.values())
    assert '0002' in shards['02']['groups'] and 'withheld' not in shards['02']['groups']['0002']
    if code:
        assert withheld == {code: 'code'} and not any(code in sh['groups'] for sh in shards.values())
    else:
        assert withheld == {}


def test_a_forced_exception_withholds_the_group_and_the_build_goes_on(tmp_path, monkeypatch, capsys):
    packs = [package('100001', 'a'), package('100002', 'a'), package('200001', 'b'), package('200002', 'b')]
    events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', '0001'), product('b', '0002')], ['100001', '200001'])
    real = group_pages.differences

    def broken(events, entries, page):
        if events[0]['substitution_group'] == '0001':
            raise RuntimeError('forced')
        return real(events, entries, page)
    monkeypatch.setattr(group_pages, 'differences', broken)
    shards, withheld = group_shards(events, lists, META)
    assert withheld == {'0001': 'error'} and shards['01']['groups']['0001'] == {'withheld': 'error'} and 'rows' not in json.dumps(shards['01']['groups'])
    assert 'withheld' not in shards['02']['groups']['0002'] and '::warning::' in capsys.readouterr().out


def write_site(tmp_path, events, *, old=True):
    site = tmp_path / 'site'
    (site / 'p').mkdir(parents=True, exist_ok=True)
    (site / 'g').mkdir(exist_ok=True)
    if old:       # an earlier build left a populated shard behind
        (site / 'g' / '01.json').write_text(json.dumps({'v': 1, 'groups': {'0001': {'heading': {}, 'counts': {}, 'alt_companies': [], 'packages': []}}}), encoding='utf-8')
    return site


def test_publish_removes_every_old_shard_and_a_failed_write_leaves_none(tmp_path, monkeypatch, capsys):
    packs = [package('100001', 'a'), package('100002', 'a')]
    events, lists, shards, withheld = outputs(tmp_path, packs, [product('a', '0001')], ['100001'])
    site = write_site(tmp_path, events)
    (site / 'p' / '01.json').write_text(json.dumps({'groups': lists}), encoding='utf-8')
    # 1. Normal run over an old folder: old files are gone, 100 new ones are there, each self-describing, and no temporary file remains.
    assert publish_groups(site, events, META) == {}
    names = sorted(f.name for f in (site / 'g').iterdir())
    assert names == [f'{n:02d}.json' for n in range(100)]
    assert json.loads((site / 'g' / '01.json').read_text(encoding='utf-8'))['groups']['0001']['counts']['listed'] == 1
    # 2. A write error on one shard, over a folder that holds an old populated shard: nothing is left, the build goes on.
    (site / 'g' / '01.json').write_text(json.dumps({'v': 1, 'groups': {'0001': {'old': True}}}), encoding='utf-8')
    real = Path.replace

    def failing(self, target):
        if Path(target).name == '05.json':
            raise PermissionError('forced')
        return real(self, target)
    monkeypatch.setattr(Path, 'replace', failing)
    capsys.readouterr()
    result = publish_groups(site, events, META)
    out = capsys.readouterr().out
    assert result == {'*': 'error'} and list((site / 'g').iterdir()) == [] and '::warning::Group pages not written' in out
    # 3. The whole step breaks (an unreadable p/ file): no shard at all, nothing raised.
    monkeypatch.setattr(Path, 'replace', real)
    (site / 'g' / '01.json').write_text('old', encoding='utf-8')
    (site / 'p' / '01.json').write_text('not json', encoding='utf-8')
    assert publish_groups(site, events, META) == {'*': 'error'}
    assert list((site / 'g').iterdir()) == [] and '::warning::Group pages not built' in capsys.readouterr().out
    # 4. A folder that cannot be written does not raise either.
    publish_groups(tmp_path / 'missing' / 'deeper', events, META)


def test_an_exception_escaping_the_publisher_does_not_stop_the_build_and_logs_are_ascii(tmp_path, monkeypatch, capsys):
    import build
    (tmp_path / 'site').mkdir()
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.setattr(build, 'load_snapshots', lambda: ([('2026-11-01', [{'NordicArticleNumber': '012345', 'Valid': 'K', 'UnavailableFrom': '2026-11-01', 'EndingDate': '2026-12-01', 'DateOfTheNotification': '2026-10-01', 'Updated': '2026-11-01', 'Company': 'Firma'}])], set()))
    monkeypatch.setattr(build, 'read_rss_counts', lambda: [])
    monkeypatch.setattr(build, 'register', lambda *args: {'012345': {'name': 'Example', 'current_vnr': '012345', 'atc': 'N02'}})
    monkeypatch.setenv('LAST_CHECKED', '2026-11-02')

    def boom(site, current, meta):
        (Path(site) / 'g').mkdir(exist_ok=True)
        (Path(site) / 'g' / '01.json').write_text('old', encoding='utf-8')
        raise RuntimeError('forced \u0663')
    monkeypatch.setattr(build, 'publish_groups', boom)
    build.build()                                       # does not raise
    assert (tmp_path / 'site/current.json').exists() and (tmp_path / 'site/removed.json').exists()
    out = capsys.readouterr().out
    assert '::warning::Group pages failed: RuntimeError' in out and out.isascii()
    assert list((tmp_path / 'site' / 'g').iterdir()) == []


def test_group_step_output_is_ascii_for_an_arabic_indic_code_and_a_cp1252_console(tmp_path):
    import subprocess
    script = tmp_path / 'run.py'
    script.write_text(
        "import sys\nsys.path.insert(0, %r)\nfrom group_pages import publish_groups\nfrom pathlib import Path\n"
        "site = Path(%r)\n(site / 'p').mkdir(parents=True)\n"
        "events = [{'NordicArticleNumber': '1', 'substitution_group': '\u0660\u0660\u0660\u0661', 'other_packages_count': 0, 'Company': 'x'}]\n"
        "meta = {'archive_start': 'a', 'snapshot_date': '2026-11-25', 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None}\n"
        "print(ascii(publish_groups(site, events, meta)))\n" % (str(ROOT / 'scripts'), str(tmp_path / 'site')), encoding='utf-8')
    run = subprocess.run([sys.executable, str(script)], capture_output=True, env=dict(__import__('os').environ, PYTHONIOENCODING='cp1252:strict'))
    assert run.returncode == 0, run.stderr.decode('cp1252', 'replace')
    assert b'::warning::Group page' in run.stdout and run.stdout.isascii()
