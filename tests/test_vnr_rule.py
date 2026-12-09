"""The VNR rule (scripts/vnr_rule.py): which register records stand for a package. Cases C1-C11 run on small register files through the real readers:
the build (`register`, `group_lists`, `newly_critical`) and the audit (`read_register`, `group_packages`, `shortage_join`)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from audit_groups import group_packages, read_register, shortage_join
from build import group_lists, register
from triage import group_states, newly_critical
from vnr_rule import keep, live_records, old_claims, one_row_per_vnr

DAY = '2026-12-09'


def record(vnr, ref='A', market='1', entry='', exit_='', old=(), short='0'):
    dates = (f'<Kauppaantulopaiva>{entry}</Kauppaantulopaiva>' if entry else '') + (f'<Kaupastapoistumispaiva>{exit_}</Kaupastapoistumispaiva>' if exit_ else '')
    return (f'<Pakkaus Laakevalmiste-ref="{ref}">' + (f'<VNR-numero>{vnr}</VNR-numero>' if vnr else '') + ''.join(f'<VanhaVNR>{o}</VanhaVNR>' for o in old)
            + f'<Kaupanolo><Kaupan>{market}</Kaupan>{dates}</Kaupanolo><SaatavuushairioTiedot><Saatavuushairio>{short}</Saatavuushairio></SaatavuushairioTiedot>'
            f'<Pakkauskokoteksti>10 kpl</Pakkauskokoteksti><Pakkaus_Laakeaine Laakeaine-ref="s1"/></Pakkaus>')


def product(ref, group, name='Medicine'):
    return (f'<Laakevalmiste id="{ref}"><Kauppanimi>{name}</Kauppanimi><Vahvuus>20 mg</Vahvuus><Laakemuoto id="235" value="tabletti"/>'
            f'<ATC-koodi id="N01AA01" value="Substance"/><Antoreitti id="1055" value="Suun kautta"/>'
            + (f'<Substituutioryhma value="{group}"/>' if group else '') + f'<Myyntilupa><Haltija>Holder</Haltija><Lupanumero>{ref}</Lupanumero></Myyntilupa></Laakevalmiste>')


SUBSTANCE = '<Laakeaine id="s1"><VaikuttavaAine><Aine id="1" value="Substance A"/><Maara>10</Maara></VaikuttavaAine></Laakeaine>'


def write(tmp_path, records, products=None):
    path = tmp_path / 'register.xml'
    products = products or [product('A', '1484'), product('NG', ''), product('B', '2736')]
    path.write_text('<Perusrekisteri>' + SUBSTANCE + ''.join(products) + ''.join(records) + '</Perusrekisteri>', encoding='utf-8')
    return path


def build(path, listed, members=None):
    """The build's outputs for notices under the VNRs `listed`: (register() result, members, group lists)."""
    members = {} if members is None else members
    found = register(path, set(listed), set(listed), members, day=DAY)
    events = [dict(found[v], NordicArticleNumber=v) for v in listed if v in found]
    return found, members, group_lists(events, members, set(listed), DAY)


def rows(lists, group, kind='available'):
    return [r['vnr'] for r in lists[group][kind]]


def test_c1_a_listed_vnr_on_two_records_uses_the_record_on_the_market(tmp_path):
    """018486: an old record off the market with no group, a live one in group 1484."""
    path = write(tmp_path, [record('018486', 'NG', '0', '2004-04-15', '2005-10-30'), record('018486', 'A', '1', '2016-07-01'),
                            record('100001'), record('100002'), record('100003'), record('100004')])
    found, members, lists = build(path, ['018486'])
    assert found['018486']['substitution_group'] == '1484' and found['018486']['other_packages_count'] == 4
    assert [m['vnr'] for m in members['1484']].count('018486') == 1 and rows(lists, '1484') == ['100001', '100002', '100003', '100004']
    assert rows(lists, '1484', 'short') == ['018486']
    [group] = group_packages(read_register(path, DAY), DAY, {'018486'})
    assert 'vnr_listed_twice' not in group['unsure_reasons'] and group['vnrs'] == ['018486', '100001', '100002', '100003', '100004']
    # Without a day the audit reads every record and still calls the group unsure (the old reading).
    assert 'vnr_listed_twice' in next(g for g in group_packages(read_register(path), DAY, {'018486'}) if '018486' in g['vnrs'])['unsure_reasons']


def test_c2_a_repeated_vnr_that_is_not_listed_is_one_row(tmp_path):
    path = write(tmp_path, [record('100001'), record('017304', 'NG', '0', '2004-01-01', '2005-01-01'), record('017304', 'A', '1', '2016-01-01'), record('100003')])
    found, members, lists = build(path, ['100001'])
    assert rows(lists, '1484') == ['017304', '100003'] and found['100001']['other_packages_count'] == 2


def test_c3_the_audit_does_not_hold_back_a_group_whose_repeated_vnr_has_one_live_record(tmp_path):
    path = write(tmp_path, [record('010215', 'NG', '0', '2004-01-01', '2005-01-01'), record('010215', 'A', '1', '2016-01-01'), record('100002')])
    assert 'vnr_listed_twice' not in group_packages(read_register(path, DAY), DAY)[0]['unsure_reasons']


def test_c4_two_live_records_of_one_vnr_are_one_row_and_one_count(tmp_path):
    path = write(tmp_path, [record('100001'), record('222222', entry='2020-01-01'), record('222222', entry='2021-01-01'), record('333333')])
    found, members, lists = build(path, ['100001'])
    assert rows(lists, '1484') == ['222222', '333333'] and found['100001']['other_packages_count'] == 2
    assert sorted(m['vnr'] for m in members['1484']) == ['100001', '222222', '222222', '333333']   # members keep every record on the market, for the holders
    # The audit keeps both records and says the VNR is on two records.
    assert 'vnr_listed_twice' in group_packages(read_register(path, DAY), DAY)[0]['unsure_reasons']


def test_c4_of_two_live_records_one_that_passes_the_check_stands_for_the_package(tmp_path):
    path = write(tmp_path, [record('100001'), record('222222', short='1'), record('222222'), record('333333', short='1'), record('333333', short='1')])
    found, members, lists = build(path, ['100001'])
    assert rows(lists, '1484') == ['222222'] and found['100001']['other_packages_count'] == 1
    assert rows(lists, '1484', 'short') == ['100001', '333333']


def test_c5_a_listed_old_vnr_joins_the_package_that_lists_it(tmp_path):
    path = write(tmp_path, [record('594817', 'NG', old=['433660']), record('100001')])
    found, _, _ = build(path, ['433660'])
    assert found['433660']['current_vnr'] == '594817'
    assert shortage_join(read_register(path, DAY), {'433660'})['matched']['433660']['vnr'] == '594817'


def test_c6_an_old_vnr_written_by_a_record_without_a_vnr_does_not_hide_the_exact_package(tmp_path):
    path = write(tmp_path, [record('160192'), record('', old=['160192']), record('100001')])
    found, _, _ = build(path, ['160192'])
    assert found['160192']['current_vnr'] == '160192' and 'package_aliases' not in found['160192']
    assert shortage_join(read_register(path, DAY), {'160192'})['matched']['160192']['vnr'] == '160192'


def test_c7_an_old_vnr_that_is_a_current_vnr_names_only_the_exact_package(tmp_path):
    """130014 lists the listed VNR 018485 as old, but 018485 is a package of its own: 130014 stays an alternative in its own group."""
    path = write(tmp_path, [record('018485', 'B'), record('130014', 'B', old=['018485']), record('130015', 'B')])
    found, members, lists = build(path, ['018485'])
    assert found['018485']['current_vnr'] == '018485' and found['018485']['other_packages_count'] == 2
    assert rows(lists, '2736') == ['130014', '130015'] and rows(lists, '2736', 'short') == ['018485']
    assert next(m for m in members['2736'] if m['vnr'] == '130014')['old'] == set()
    assert shortage_join(read_register(path, DAY), {'018485'})['matched']['018485']['vnr'] == '018485'
    # The history of newly critical groups reads the same members: the group is not critical while 130014 is an alternative.
    assert group_states(DAY, [{'NordicArticleNumber': '018485'}], members, {'018485': '2736', '130014': '2736'}, True) == {'2736': False}
    assert newly_critical([(DAY, [{'NordicArticleNumber': '018485'}])], members) == []


def test_c8_two_packages_that_list_each_other_as_old_stay_two_packages(tmp_path):
    path = write(tmp_path, [record('551292', old=['196862']), record('196862', old=['551292']), record('100001')])
    found, _, _ = build(path, ['551292', '196862'])
    assert found['551292']['current_vnr'] == '551292' and found['196862']['current_vnr'] == '196862'
    assert 'package_aliases' not in found['551292'] and 'package_aliases' not in found['196862']
    assert set(shortage_join(read_register(path, DAY), {'551292', '196862'})['matched']) == {'551292', '196862'}


def test_c9_an_old_vnr_claimed_by_two_packages_is_not_joined_and_is_reported(tmp_path, capsys):
    path = write(tmp_path, [record('100001', old=['555555']), record('100002', old=['555555']), record('100003')])
    found, _, _ = build(path, ['555555'])
    assert '555555' not in found
    assert 'old VNR 555555 is claimed by packages 100001, 100002' in capsys.readouterr().out
    assert shortage_join(read_register(path, DAY), {'555555'})['ambiguous'] == ['555555']


def test_c9_a_package_with_a_vnr_comes_before_a_record_without_one(tmp_path, capsys):
    path = write(tmp_path, [record('', old=['555555']), record('100001', old=['555555'])])
    found, _, _ = build(path, ['555555'])
    assert found['555555']['current_vnr'] == '100001' and capsys.readouterr().out == ''


def test_c10_a_repeated_vnr_with_no_record_on_the_market_stays_out_of_every_list(tmp_path):
    path = write(tmp_path, [record('100001'), record('999999', 'A', '0', '2004-01-01', '2005-01-01'), record('999999', 'NG', '0', '2006-01-01', '2007-01-01'), record('100003')])
    found, members, lists = build(path, ['100001'])
    assert '999999' not in rows(lists, '1484') + rows(lists, '1484', 'short') and found['100001']['other_packages_count'] == 1
    assert [p['vnr'] for p in read_register(path, DAY)].count('999999') == 2   # none is on the market, so all are kept (the old reading)


def test_c11_the_history_and_the_group_lists_read_the_same_members(tmp_path):
    path = write(tmp_path, [record('018486', 'NG', '0', '2004-04-15', '2005-10-30'), record('018486', 'A', '1', '2016-07-01'), record('100001')])
    _, members, lists = build(path, ['018486'])
    assert [m['vnr'] for m in members['1484']] == ['018486', '100001']
    assert group_states(DAY, [{'NordicArticleNumber': '018486'}], members, {'018486': '1484'}, True) == {'1484': False}
    assert rows(lists, '1484') == ['100001']


SHAPES = [record('018486', 'NG', '0', '2004-04-15', '2005-10-30'), record('018486', 'A', '1', '2016-07-01'), record('100001'), record('100002', old=['018486']),
          record('222222', entry='2020-01-01'), record('222222', entry='2021-01-01'), record('333333', 'B'), record('333334', 'B', old=['333333']),
          record('', old=['100001']), record('555551', 'B', old=['666666']), record('555552', 'B', old=['666666']), record('777777', 'A', '0', '2004-01-01', '2005-01-01'),
          record('777777', 'NG', '0', '2006-01-01', '2007-01-01'), record('551292', old=['196862']), record('196862', old=['551292'])]
LISTED = ['018486', '333333', '666666', '100001', '196862', '551292']


def test_no_output_lists_one_vnr_twice_in_one_alternative_list(tmp_path):
    path = write(tmp_path, SHAPES)
    _, members, lists = build(path, LISTED)
    for group, both in lists.items():
        for kind, listed_rows in both.items():
            assert len({r['vnr'] for r in listed_rows}) == len(listed_rows), (group, kind)
    assert any(len(both['available']) > 1 for both in lists.values())


def test_the_build_and_the_audit_agree_on_one_register(tmp_path):
    """register() (members, notices) and the audit (read_register, shortage_join) apply the rule to the same file and keep the same packages."""
    path = write(tmp_path, SHAPES)
    found, members, _ = build(path, LISTED)
    audit = read_register(path, DAY)
    from_build = {(m['vnr'], tuple(sorted(m['old']))) for ms in members.values() for m in ms}
    from_audit = {(p['vnr'], tuple(p['old'])) for p in audit if p['substitution_group']}
    assert from_build == from_audit
    # The same notices join the same packages.
    joined = shortage_join(audit, set(LISTED))
    for v in LISTED:
        if v in found:
            assert (v in joined['matched']) == (found[v]['other_packages_count'] is not None and v not in joined['ambiguous'] and v not in joined['unmatched'])
    assert {v: p['vnr'] for v, p in joined['matched'].items()} == {v: found[v]['current_vnr'] for v in joined['matched'] if v in found}
    assert '666666' in joined['ambiguous'] and '666666' not in found


def test_keep_on_plain_records():
    a, b = {'vnr': '1', 'old': {'2'}, 'market': '1', 'entry': '', 'exit': ''}, {'vnr': '2', 'old': set(), 'market': '0', 'entry': '', 'exit': ''}
    assert keep([a, b], DAY) == [dict(a, old=set()), b]
    off, live = {'vnr': '5', 'old': [], 'market': '0', 'entry': '', 'exit': ''}, {'vnr': '5', 'old': [], 'market': '1', 'entry': '', 'exit': ''}
    assert keep([off, live], DAY) == [live] and keep([off, dict(off)], DAY) == [off, dict(off)]
    assert live_records([off, live], DAY) == [live] and live_records([off], DAY) == [off]
    # A flag and dates that disagree: the dates decide when there is an entry date (triage.on_market), the flag otherwise.
    flag_off_dates_on = {'vnr': '6', 'old': [], 'market': '0', 'entry': '2020-01-01', 'exit': ''}
    assert keep([off | {'vnr': '6'}, flag_off_dates_on], DAY) == [flag_off_dates_on]
    assert old_claims([{'vnr': '1', 'old': ['9']}, {'vnr': '2', 'old': ['9', '8']}, {'vnr': '', 'old': ['8']}]) == {'9': ['1', '2']}
    assert [r['n'] for r in one_row_per_vnr([{'vnr': '1', 'n': 1}, {'vnr': '1', 'n': 2}, {'vnr': '2', 'n': 3}])] == [1, 3]
    assert [r['n'] for r in one_row_per_vnr([{'vnr': '1', 'n': 1}, {'vnr': '1', 'n': 2}], lambda r: r['n'] == 2)] == [2]


def test_the_daily_check_counts_a_vnr_on_two_records_once(tmp_path):
    from validate_daily import register_facts
    path = write(tmp_path, [record('100001'), record('222222', entry='2020-01-01'), record('222222', entry='2021-01-01'), record('333333')])
    _, others = register_facts([{'vnr': '100001'}], path, DAY)
    assert others == {'100001': 2}
