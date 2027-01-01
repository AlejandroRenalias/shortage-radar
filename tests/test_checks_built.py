"""The rules of checks/built_rules.py and the alterations of checks/altered.py do find what they are for.

The rules are tried on a built site in which one thing was broken: site/ of this checkout, or BUILT_SITE, a folder that `checks/altered.py --keep` made.
"""
import argparse
import json
import os
import re
import shutil
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'checks'))
import altered
import built_rules
import known
import page_programs

BUILT = Path(os.environ.get('BUILT_SITE') or ROOT).resolve()
built = pytest.mark.skipif(not (BUILT / 'site/current.json').exists() and not os.environ.get('BUILT_SITE'), reason='the site is not built')


def broken(folder, changes):
    """The built site with some files changed: {name: function of the data or the text}. The other files are links."""
    for name in ('data', 'scripts'):
        (folder / name).symlink_to(BUILT / name)
    for path in (BUILT / 'site').rglob('*'):
        if path.is_file():
            target = folder / 'site' / path.relative_to(BUILT / 'site')
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(path)
    for name, change in changes.items():
        target = folder / 'site' / name
        text = target.read_text(encoding='utf-8') if target.exists() else '{}'
        if target.is_symlink():
            target.unlink()
        if name.endswith('.json'):
            data = json.loads(text)
            change(data)
            text = json.dumps(data)
        else:
            text = change(text)
        target.write_text(text, encoding='utf-8')
    return folder


def kinds(found):
    return {(f['rule'], f['file']) for f in found}


@pytest.fixture(scope='module')
def as_built():
    return kinds(built_rules.findings(BUILT))


def first(rows, test=lambda x: True):
    return next(x for x in rows if test(x))


@built
def test_a_strength_of_today_is_not_called_old(tmp_path, as_built):
    found = set()
    def wrong(d):
        d['names_old'] = {str(i): list(range(row.count('|'))) for i, row in enumerate(d['names']) if '|' in row}
    for f in built_rules.findings(broken(tmp_path, {'names.json': wrong})):
        found.add((f['file'], f['message']))
    assert any(file == 'names.json' and message.startswith('says that no package has a strength') for file, message in found)


@built
@pytest.mark.parametrize('name, change, message', [
    ('r/end-dates.json', lambda d: d.update(uncertain=None), 'the listings that are not counted are of a question without an answer, or not said'),
    ('r/summary.json', lambda d: d['b'].update(n=d['b']['n'] + 1), 'the listings by their end date do not add up')])
def test_the_listings_by_their_end_date_are_checked(tmp_path, name, change, message):
    if not json.loads((BUILT / 'site/r/summary.json').read_text(encoding='utf-8'))['b']:
        pytest.skip('the question has no answer today')
    before, after = ({f['message'] for f in built_rules.findings(folder)} for folder in (BUILT, broken(tmp_path, {name: change})))
    assert message not in before and message in after


def change_of(rule):
    """{file: change} that breaks one rule."""
    site = built_rules.Site(BUILT)
    # The build leaves a file out when the data of the day is not sure enough for it. There is then nothing to break.
    for name, there in (('stress.json', lambda d: d), ('briefing.json', lambda d: d and d.get('leaving')), ('critical-feed.json', lambda d: d and d['items'])):
        if not there(site.json(name)):
            pytest.skip(f'the build has left {name} out or empty today')
    shard_of = {p['vnr']: f'a/{code[:3]}.json' for _, s in site.shards('a') for code, page in s['pages'].items() for p in built_rules.packs_of(page)}
    free = first(p[0] for p in site.json('stress.json')['packs'] if p[5] == 1 and p[0] in shard_of)
    listed = first(e['NordicArticleNumber'] for e in site.json('current.json')['events'] if e['NordicArticleNumber'] in shard_of)
    pack = lambda d, number: first(p for page in d['pages'].values() for p in built_rules.packs_of(page) if p['vnr'] == number)
    current = lambda d, test=lambda e: True: first(d['events'], lambda e: e.get('removed_on') is None and test(e))
    def left_long_ago(d):
        e = first(d['events'], lambda e: e['removed_on'])
        e['spans'][-1]['last_seen'] = d['snapshot_date']
    def last(d):
        code, page = first((x for _, s in site.shards('a') for x in s['pages'].items()), lambda x: sum(not p.get('leaves') for p in built_rules.packs_of(x[1])) > 1)
        d['leaving']['ahead'].insert(0, {'vnr': '000000', 'exit': d['snapshot_date'], 'last': True, 'atc': code})
    def spelled(d):
        forms = first(page['forms'] for page in d['pages'].values() if page.get('forms'))
        forms.append({**forms[0], 'fi': forms[0]['fi'] + ', toisin'})
    def market(d):
        d['market'][free] = 'no'
    return {
        'a_notice_is_listed_only_on_days_when_a_list_has_it': {'data.json': left_long_ago},
        'every_listed_package_is_in_the_lists_of_the_site': {'shortages.csv': lambda text: text[:text.rstrip().rindex('\n')] + '\n'},
        'every_file_says_the_same_about_who_is_listed': {shard_of[listed]: lambda d: pack(d, listed).pop('on')},
        'no_history_card_is_withheld': {f'h/{listed[-2:]}.json': lambda d: d['packages'].update({listed: {'withheld': 'dates'}})},
        'days_of_the_lines_are_the_days_of_the_lists': {shard_of[listed]: lambda d: pack(d, listed).update(runs=[0, 1, 1])},
        'the_counts_are_the_number_of_packages': {'summary.json': lambda d: d.update(total=d['total'] + 1)},
        'a_change_is_dated_only_between_two_near_lists': {'feed.xml': lambda text: re.sub(r'(/new</id>.*?<updated>)[\d-]{10}', r'\g<1>2026-10-01', text, count=1, flags=re.S)},
        'every_package_of_the_register_has_its_name': {'current.json': lambda d: current(d).update(name='')},
        'the_files_agree_about_the_market': {f'p/{free[-2:]}.json': market},
        'the_last_package_has_no_other': {'briefing.json': last},
        'the_last_package_shares_its_substance_with_no_other': {'briefing.json': lambda d: d['leaving']['ahead'].insert(0, {'vnr': '000001', 'exit': d['snapshot_date'], 'last': True, 'atc': 'Z99ZZ99'})},
        'every_number_of_a_package_opens_it': {'p/00.json': lambda d: d['events'].pop()},
        'a_disputed_package_is_never_a_sure_one': {f'p/{free[-2:]}.json': lambda d: None},
        'the_names_and_the_words_lead_to_pages': {'names.json': lambda d: d['codes'].append('Z99ZZ99')},
        'the_other_files_repeat_the_lists': {'critical-feed.json': lambda d: d['items'][0].update(date_published='2026-10-01T00:00:00Z')},
        'one_thing_has_one_name_in_each_language': {shard_of[listed]: spelled},
        'every_file_gives_a_package_the_same_form': {'current.json': lambda d: current(d, lambda e: e.get('form')).update(form='')},
        'the_address_of_a_script_names_its_content': {'index.html': lambda text: re.sub(r'(src="assets/[a-z]+)\.([0-9a-f]{10})\.js', r'\1.js?v=\2', text, count=1)},
        'every_data_file_is_checked': {'new-file.json': lambda d: d.update(a=1)},
    }[rule], free


def test_a_new_number_that_the_register_confirms_is_no_change(monkeypatch):
    # 000001 is now 000009 and the register says so, also when the site does not. 000002 has a record of its own, and two packages name 000003.
    lists = {'2026-12-01': dict.fromkeys(['000001', '000002', '000003'], 'K'), '2026-12-02': dict.fromkeys(['000009', '000008', '000004'], 'K')}
    record = lambda *old: [('', '', ('',) * 7, [*old])]
    monkeypatch.setattr(built_rules, 'register_of', lambda root: {'000009': record('000001'), '000008': record('000002', '000003'), '000002': record(), '000004': record('000003')})
    built_rules.newer_numbers.cache_clear()
    site = types.SimpleNamespace(root=None, lists=lists, longest_gap=14, owner={}, between=lambda a, b: sorted(lists))
    assert built_rules.changed(site, '2026-12-01', '2026-12-02') == ({'000008', '000004'}, {'000002', '000003'})
    built_rules.newer_numbers.cache_clear()


@built
@pytest.mark.parametrize('rule', [r.__name__ for r in built_rules.RULES])
def test_each_rule_finds_a_broken_site(rule, tmp_path, as_built, monkeypatch):
    changes, free = change_of(rule)
    if rule == 'a_disputed_package_is_never_a_sure_one':
        record = ('2020-01-01', '', ('0001', 'A', '1 mg', 'B', '10', '1', '0'), [])
        monkeypatch.setattr(built_rules, 'register_of', lambda root: {free: [record, (*record[:2], ('0001', 'A', '2 mg', 'B', '10', '1', '0'), [])]})
    if rule == 'the_last_package_shares_its_substance_with_no_other':
        records, names = built_rules.read_register(BUILT)
        one, other = {number: [('2020-01-01', '', ('', number, '', '', '10', '1', '0'), [])] for number in ('000001', '000002')}, {'000001': {frozenset(('sodium', 'radarate'))}, '000002': {frozenset(('radarate', 'sodium'))}}
        monkeypatch.setattr(built_rules, 'read_register', lambda root: ({**records, **one}, {**names, **other}))
    found = built_rules.findings(broken(tmp_path, changes))
    # The site has some of these faults already, so the numbers of a kind that is there are compared too.
    more = [f for f in found if f['rule'] == rule]
    before = [f for f in built_rules.findings(BUILT) if f['rule'] == rule] if any(r == rule for r, _ in as_built) else []
    assert len(more) > len(before)


@built
@pytest.mark.parametrize('left, right', [(False, True), (True, False)])
def test_a_history_card_under_an_older_number_is_that_of_the_package(tmp_path, left, right):
    site = built_rules.Site(BUILT)
    noticed = {number for rows in site.lists.values() for number in rows}
    number, older = first((e['NordicArticleNumber'], old) for e in site.events if not e.get('removed_on') and site.owner[e['NordicArticleNumber']] == e['NordicArticleNumber']
                          for old in e.get('package_aliases', []) if old not in noticed)
    card = json.loads((BUILT / f'site/h/{number[-2:]}.json').read_text(encoding='utf-8'))['packages'][number]
    folder = broken(tmp_path, {f'h/{older[-2:]}.json': lambda d: d['packages'].update({older: {**card, 'left': site.days[-1] if left else None}})})
    rules = built_rules.every_file_says_the_same_about_who_is_listed, built_rules.days_of_the_lines_are_the_days_of_the_lists
    found = {where.split()[0] for rule in rules for _, _, where in rule(built_rules.Site(folder))}
    assert (older not in found) is right


@built
@pytest.mark.parametrize('says', [None, 0])
@pytest.mark.parametrize('markets, listed, unknown', [('11', '', True), ('10', '', True), ('1', '', False), ('00', '', False), ('11', 'now', False), ('11', 'older', False)])
def test_a_group_says_not_known_when_its_other_package_is_disputed_and_only_then(tmp_path, monkeypatch, markets, listed, unknown, says):
    """`markets`: what each register record of the other package says about the market. Two records name two companies, so they disagree. `listed`: the number under which it is on the list. The findings about other groups are of the real register."""
    alone = lambda group: group.get('packages') and not any(p['alt'] for p in group['packages'])
    file, name = first((f'g/{path.name}', name) for path in sorted((BUILT / 'site/g').glob('*.json')) for name, group in json.loads(path.read_text(encoding='utf-8'))['groups'].items() if alone(group))
    on_list = first(built_rules.Site(BUILT).today)
    other, older = on_list if listed == 'now' else '000001', [on_list] if listed == 'older' else []
    monkeypatch.setattr(built_rules, 'register_of', lambda root: {other: [('2020-01-01', '', (name, 'A', '1 mg', f'company {i}', '10', market, '0'), older) for i, market in enumerate(markets)]})
    site = built_rules.Site(broken(tmp_path, {file: lambda d: d['groups'][name]['counts'].update(alternatives=says)}))
    found = [where for f, _, where in built_rules.the_counts_are_the_number_of_packages(site) if f == 'g/*.json' and where.startswith(f'group {name}: ')]
    assert bool(found) is ((says is None) is not unknown), found


@built
def test_a_notice_under_an_older_number_keeps_its_own_days(tmp_path):
    """The package goes on under a newer number, but the notice left the list: only the history card of the older number has the days of the package."""
    today = built_rules.Site(BUILT).days[-1]
    def older(d):
        """The first notice becomes that of a listed package under an older number that no list has."""
        e, now = first(d['events'], lambda e: e['removed_on']), first(d['events'], lambda e: e['removed_on'] is None and (e.get('package_vnr') or e['NordicArticleNumber']) == e['NordicArticleNumber'])
        e.update(NordicArticleNumber='000001', package_vnr=now['NordicArticleNumber'], first_seen=today, last_seen=today, removed_on=None, spans=[{'first_seen': today, 'last_seen': today}])
    site = built_rules.Site(broken(tmp_path, {'data.json': older}))
    assert site.is_listed('000001', 'h/*.json') and not site.is_listed('000001')
    assert '000001' in {where.split()[0] for file, _, where in built_rules.a_notice_is_listed_only_on_days_when_a_list_has_it(site) if file == 'data.json'}


@built
def test_a_card_that_is_left_out_does_not_stop_the_other_rules(tmp_path):
    listed = first(e['NordicArticleNumber'] for e in built_rules.Site(BUILT).json('current.json')['events'])
    before = {(f['rule'], f['message']) for f in built_rules.findings(BUILT)}
    found = {(f['rule'], f['message']) for f in built_rules.findings(broken(tmp_path, {f'h/{listed[-2:]}.json': lambda d: d['packages'].update({listed: {'withheld': 'dates'}})}))}
    assert {rule for rule, _ in found - before} == {'no_history_card_is_withheld'}, found - before


@built
@pytest.mark.parametrize('key', ['form', 'strengths'])
def test_the_forms_are_compared_only_when_both_kinds_of_file_have_them(tmp_path, key):
    def without(x):
        return {k: without(v) for k, v in x.items() if k != key} if isinstance(x, dict) else [without(v) for v in x] if isinstance(x, list) else x

    site = tmp_path / 'site'
    for path in (BUILT / 'site').rglob('*.json'):
        (site / path.relative_to(BUILT / 'site')).parent.mkdir(parents=True, exist_ok=True)
        (site / path.relative_to(BUILT / 'site')).write_text(json.dumps(without(json.loads(path.read_text(encoding='utf-8')))), encoding='utf-8')
    found = list(built_rules.every_file_gives_a_package_the_same_form(types.SimpleNamespace(site=site, events=built_rules.Site(BUILT).events)))
    assert [message for _, message, _ in found] == ['the forms of the packages cannot be compared']


@built
def test_a_script_that_was_changed_under_its_old_name_is_found(tmp_path):
    name = re.search(r'src="(assets/lib[^"]+)"', (BUILT / 'site/index.html').read_text(encoding='utf-8'))[1]
    found = built_rules.the_address_of_a_script_names_its_content(built_rules.Site(broken(tmp_path, {name: lambda text: text + '\n'})))
    assert [where.partition(': ')[2] for _, _, where in found].count(name) == 1


@built
def test_a_rule_that_cannot_read_a_file_is_a_finding_and_the_others_still_run(tmp_path):
    found = built_rules.findings(broken(tmp_path, {'week.json': lambda d: d.pop('count_from'), 'new-file.json': lambda d: d.update(a=1)}))
    assert any('cannot read the site any more' in f['message'] for f in found)
    assert ('every_data_file_is_checked', 'new-file.json') in kinds(found)


@built
def test_the_scripts_of_the_pages_are_those_of_the_built_pages():
    """checks/page_programs.py names two kinds of page by hand."""
    known_programs = {tuple(p) for p in page_programs.programs(ROOT)}
    for path in (BUILT / 'site').rglob('*.html'):
        scripts = page_programs.scripts_of(path.read_text(encoding='utf-8'))
        assert not scripts or scripts in known_programs, path


# ---- The alterations
RECORD = '''    <Pakkaus Laakevalmiste-ref="REL{n}">
        <VNR-numero>{n}</VNR-numero>
        <Pakkauskokoteksti>10</Pakkauskokoteksti>
        <Kaupanolo>
            <Kaupan>1</Kaupan>
        </Kaupanolo>
    </Pakkaus>
'''
REGISTER = ('<?xml version="1.0"?>\n<Perusrekisteri>\n' + ''.join(RECORD.format(n=n) for n in (111111, 222222)) + '    <Laakevalmiste id="REL111111">\n    </Laakevalmiste>\n    <Laakevalmiste id="REL222222">\n    </Laakevalmiste>\n'
            + '    <Laakeaine id="RES1">\n    </Laakeaine>\n</Perusrekisteri>\n')


def test_the_register_is_cut_into_records_and_put_together_again():
    register = altered.Register(REGISTER)
    assert (len(register.packages), len(register.products), len(register.substances)) == (2, 2, 1) and register.text() == REGISTER
    changed = altered.with_market(altered.with_value(register.packages[0], 'Pakkauskokoteksti', '7'), 0, '2020-01-01', '2021-01-01')
    assert altered.value(changed, 'Pakkauskokoteksti') == '7' and altered.value(changed, 'Kaupan') == '0' and altered.value(changed, 'Kaupastapoistumispaiva') == '2021-01-01'
    with pytest.raises(ValueError, match='between its records'):
        altered.Register(REGISTER.replace('    <Pakkaus Laakevalmiste-ref="REL222222">', '    <Other/>\n    <Pakkaus Laakevalmiste-ref="REL222222">'))


def test_a_record_without_content_is_a_record_of_its_own():
    text = REGISTER.replace('    <Laakeaine id="RES1">', '    <Laakeaine id="RES0"/>\n    <Laakeaine id="RES1">')
    register = altered.Register(text)
    assert [r.split('"')[1] for r in register.substances] == ['RES0', 'RES1'] and register.text() == text


def test_the_group_of_a_product_is_read_from_its_id():
    """The register writes a choice from a list as an attribute. Read as text it is always empty, and then no package has a group."""
    record = '<Laakevalmiste id="REL1"><Kauppanimi> A  B </Kauppanimi><Vahvuus/><Substituutioryhma listname="Substitution Group" id="0701" value="x"/></Laakevalmiste>'
    assert [built_rules.value(record, tag) for tag in ('Substituutioryhma', 'Kauppanimi', 'Vahvuus', 'Haltija')] == ['0701', 'A B', '', '']


def test_the_words_of_a_substance_have_no_order(tmp_path):
    aine = '<Laakeaine id="RES{}"><VaikuttavaAine><Aine listname="Substance" id="1" value="{}"/></VaikuttavaAine></Laakeaine>'
    pack = '<Pakkaus Laakevalmiste-ref="REL1"><VNR-numero>{}</VNR-numero><Pakkaus_Laakeaine Laakeaine-ref="RES{}"/></Pakkaus>'
    (tmp_path / 'data/source').mkdir(parents=True)
    (tmp_path / 'data/source/register.xml').write_text(pack.format('000001', 1) + pack.format('000002', 2) + '<Laakevalmiste id="REL1"></Laakevalmiste>' + aine.format(1, 'Insulin human') + aine.format(2, 'Human insulin'), encoding='utf-8')
    names = built_rules.read_register(tmp_path)[1]
    assert names['000001'] == names['000002'] == {frozenset(('human', 'insulin'))}


@pytest.mark.parametrize('script, found', [
    ('', []),
    ("print('laake/imigran.html: 012345 register substance: found x, expected y'); raise SystemExit(1)", [('laake/*', '# register substance')]),
    ("print('laake/imigran.html: 012345 has no Kanta row in the release')", []),
    ("print('laake/imigran.html: 012345 has no Kanta row in the release'); print('laakkeet.html: link count: found 3, expected 4'); raise SystemExit(1)", [('laakkeet.html', 'link count')]),
    ("print('laake/imigran.html: cannot verify notices: no file'); raise SystemExit(1)", [('laake/*', 'cannot verify notices: no file')]),
    ("raise ValueError('no saved release covers 2026-12-26')", [('scripts/', 'the audit of the medicine pages stops: ValueError: no saved release covers #-#-#')]),
])
def test_what_the_audit_of_the_medicine_pages_says(tmp_path, script, found):
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts/audit_medicine_pages.py').write_text(script, encoding='utf-8')
    assert [(f['file'], f['message']) for f in altered.audit(tmp_path)] == found


def test_an_audit_that_fails_without_a_reason_stops_the_check(tmp_path):
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts/audit_medicine_pages.py').write_text("print('changed its words'); raise SystemExit(1)", encoding='utf-8')
    with pytest.raises(SystemExit, match='without a reason'):
        altered.audit(tmp_path)


def test_a_day_that_no_price_release_covers(tmp_path):
    shutil.copytree(ROOT / 'data/kanta', tmp_path / 'data/kanta')
    shutil.copytree(ROOT / 'data/snapshots', tmp_path / 'data/snapshots')
    altered.no_prices(tmp_path, None)
    before, after = (json.loads((folder / 'data/kanta/manifest.json').read_text(encoding='utf-8')) for folder in (ROOT, tmp_path))
    assert 0 < len(after) < len(before) and all(x in before for x in after) and not altered.releases_of(tmp_path, altered.check_pages.build_day(tmp_path))[2]


def test_a_register_that_is_not_read_as_it_should_stops_the_check(tmp_path):
    """A difficulty without packages is only a warning, because the data of a day can have none. Several at once are a fault of the check."""
    (tmp_path / 'data/snapshots').mkdir(parents=True)
    for source in sorted((ROOT / 'data/snapshots').glob('*.txt'))[:3]:
        (tmp_path / 'data/snapshots' / source.name).write_bytes(source.read_bytes())
    with pytest.raises(SystemExit, match='not read as it should'):
        altered.hard(tmp_path, altered.Register(REGISTER))


def test_a_saved_list_is_rewritten_as_the_build_reads_it(tmp_path):
    source = sorted((ROOT / 'data/snapshots').glob('*.txt'))[0]
    (path := tmp_path / source.name).write_bytes(source.read_bytes())
    altered.edit_list(path, lambda rows: rows[::-1])
    import snapshots
    assert snapshots.read_snapshot(path) == snapshots.read_snapshot(source)[::-1]


def test_only_the_order_of_lists_may_differ(tmp_path):
    a, b = tmp_path / 'a', tmp_path / 'b'
    for folder, data, page in ((a, {'rows': [{'n': 1, 'x': [1, 2]}, {'n': 2, 'x': []}]}, 'one\ntwo\n'), (b, {'rows': [{'x': [], 'n': 2}, {'x': [2, 1], 'n': 1}]}, 'two\none\n')):
        folder.mkdir()
        (folder / 'a.json').write_text(json.dumps(data), encoding='utf-8')
        (folder / 'a.csv').write_text(page, encoding='utf-8')
    assert not list(altered.same_site(a, b, 'rule', 'the order'))
    (b / 'a.json').write_text(json.dumps({'rows': [{'n': 1, 'x': [1, 2]}, {'n': 3, 'x': []}]}), encoding='utf-8')
    (b / 'a.csv').write_text('one\nthree\n', encoding='utf-8')
    (b / 'new.json').write_text('{}', encoding='utf-8')
    assert [(f['file'], f['message'].split(' ')[0]) for f in altered.same_site(a, b, 'rule', 'the order')] == [('a.csv', 'the'), ('a.json', 'rows[].n'), ('new.json', 'the')]


@pytest.mark.parametrize('a, b', [
    ({'groups': {'0001': {'n': 1}}}, {'groups': {}}), ({'groups': {}}, {'groups': {'0001': {'n': 1}}}),
    ([{'v': 1}, {'v': 1}], [{'v': 1}]), ([{'v': 1}], [{'v': 1}, {'v': 1}]), ({'a': [1]}, {'a': None}), ({'a': {'b': 1}}, {'a': [1]}),
])
def test_a_part_that_only_one_side_has_is_a_difference(a, b):
    assert list(altered.differences(a, b)) and not list(altered.differences(a, a))


@pytest.mark.parametrize('one, other', [('one\n', 'one\ntwo\n'), ('one\ntwo\n', 'one\n'), ('one\n', 'one\none\n'), ('<p>one</p>\n', '<p>one</p><p>two</p>\n')])
def test_a_line_that_only_one_side_has_is_a_difference(tmp_path, one, other):
    for folder, text in (('a', one), ('b', other)):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / 'a.csv').write_text(text, encoding='utf-8')
    assert len(list(altered.same_site(tmp_path / 'a', tmp_path / 'b', 'rule', 'the order'))) == 1


def test_a_part_that_the_build_leaves_out_of_the_hard_data_is_a_finding(tmp_path):
    for folder, names in (('plain', ('briefing.json', 'r/moves.json', 'p/01.json', 'p/02.json')), ('hard', ('p/01.json',))):
        for name in names:
            (tmp_path / folder / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / folder / name).write_text('{}', encoding='utf-8')
    assert [f['file'] for f in altered.lost_parts(tmp_path / 'plain', tmp_path / 'hard')] == ['briefing.json', 'r/*']


def test_a_site_that_does_not_build_is_a_finding(tmp_path, monkeypatch):
    """The base is asked about it like about any other finding. A build that stops the check would turn every pull request red on a day with difficult data."""
    monkeypatch.setattr(altered.check_pages, 'stage', lambda source, data, folder: [(folder / x).mkdir(parents=True) for x in ('site', 'data/source')])
    found = altered.build(ROOT, tmp_path / 'copy', altered.plain)
    assert [f['rule'] for f in found] == ['the_site_builds'] and not (tmp_path / 'copy/site').exists()


def test_with_the_code_of_the_base_only_what_it_has_less_often_is_new(tmp_path, capsys):
    file, one, other = tmp_path / 'known.json', known.Finding('built', 'a.json', 'r', 'm', 'example 1'), known.Finding('built', 'b.json', 'r', 'm')
    file.write_text(known.dump({one.key: 16}), encoding='utf-8')
    assert known.report_data([one] * 3, ['built'], lambda: [one] * 3, file=file) == 0
    # The number in the list is from another day: it leaves no room for more.
    assert known.report_data([one] * 3, ['built'], lambda: [one] * 2, file=file) == 1
    assert 'example 1' in capsys.readouterr().out
    assert known.report_data([], ['built'], lambda: [], file=file) == 0  # the data of today is without it
    assert known.report_data([], ['built'], lambda: [one], file=file) == 1  # fixed, and still in the list
    assert 'GONE' in capsys.readouterr().out
    assert known.report_data([one, other], ['built'], lambda: [one, other], file=file) == 0  # new data brought it
    assert 'NOTE' in capsys.readouterr().out


def test_without_a_base_what_is_not_in_the_list_is_new(tmp_path):
    file, one, other = tmp_path / 'known.json', known.Finding('built', 'a.json', 'r', 'm'), known.Finding('built', 'b.json', 'r', 'm')
    file.write_text(known.dump({one.key: 2}), encoding='utf-8')
    assert known.report_data([one] * 3, ['built'], file=file) == 0 and known.report_data([one, other], ['built'], file=file) == 1
    assert known.report_data([one] * 3, ['built'], add_known=True, file=file) == 0 and known.load(file.read_text(encoding='utf-8')) == {one.key: 3}
    assert known.report_data([one], ['built'], forget_fixed=True, file=file) == 0 and known.load(file.read_text(encoding='utf-8')) == {one.key: 1}


def test_a_part_of_a_check_that_does_not_exist_is_an_error():
    parts = {'plain': 1, 'hard': 2, 'gap': 3}
    asked = lambda only, **more: known.some_of(parts, argparse.Namespace(**{'only': only, 'add_known': False, 'forget_fixed': False, **more}), always=('plain',))
    assert asked(None) == [1, 2, 3] and asked('gap') == [1, 3]
    with pytest.raises(SystemExit, match='no such part: hrad'):
        asked('hard,hrad')
    with pytest.raises(SystemExit, match='needs the whole check'):
        asked('hard', forget_fixed=True)


def test_a_page_more_moves_no_other_page_to_another_part():
    kinds = [f'{c}.html' for c in 'abcdefghij']
    parts = lambda names: [known.part_of(names, argparse.Namespace(part=f'{n}/2', add_known=False, forget_fixed=False), steady=True) for n in (1, 2)]
    before, after = parts(kinds), parts(['aa.html', *kinds])
    assert all(set(b) <= set(a) for b, a in zip(before, after, strict=True)) and sorted(before[0] + before[1]) == kinds and all(before)


def test_each_name_is_in_one_part_of_a_check():
    asked = lambda part, **more: known.part_of('abcdefg', argparse.Namespace(**{'part': part, 'add_known': False, 'forget_fixed': False, **more}))
    assert asked('1/1') == [*'abcdefg'] and sorted(asked('1/3') + asked('2/3') + asked('3/3')) == [*'abcdefg']
    for wrong in ('0/3', '4/3', '1/0', '1'):
        with pytest.raises(SystemExit, match='write 1/3'):
            asked(wrong)
    with pytest.raises(SystemExit, match='needs the whole check'):
        asked('1/3', add_known=True)


def test_only_files_that_ci_skips_are_changed(tmp_path):
    for name in ('scripts/a.py', 'site/a.html', 'docs/a.txt', 'README.md', '.git/a'):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text('x', encoding='utf-8')
    (tmp_path / 'scripts/docs_only.py').write_text("def docs_only(changes):\n    return all(p.startswith('docs/') or p.endswith('.md') for _, p in changes)\n", encoding='utf-8')
    altered.docs(tmp_path, None)
    changed = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob('*') if p.is_file() and b'no page may show' in p.read_bytes()}
    assert changed == {'README.md', 'scripts/README.md', 'site/README.md', 'docs/README.md', 'docs/LICENSE', 'docs/a.txt'}
