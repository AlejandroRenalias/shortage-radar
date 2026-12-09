"""What a whole build publishes when the register repeats a VNR or carries old VNRs (scripts/vnr_rule.py).

Each case writes a small register, runs `build.build()` on it and reads the published files; the name search runs the site's own scripts."""
import itertools
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build
from counts import rows_for

DAY = '2026-12-09'
FILLERS = [f'9000{n:02d}' for n in range(40)]  # joined notices, so that an unjoined one stays under the 5 % the build allows


def record(vnr, ref='A', market='1', entry='', exit_='', old=()):
    dates = (f'<Kauppaantulopaiva>{entry}</Kauppaantulopaiva>' if entry else '') + (f'<Kaupastapoistumispaiva>{exit_}</Kaupastapoistumispaiva>' if exit_ else '')
    return (f'<Pakkaus Laakevalmiste-ref="{ref}"><VNR-numero>{vnr}</VNR-numero>' + ''.join(f'<VanhaVNR>{o}</VanhaVNR>' for o in old)
            + f'<Kaupanolo><Kaupan>{market}</Kaupan>{dates}</Kaupanolo><SaatavuushairioTiedot><Saatavuushairio>0</Saatavuushairio></SaatavuushairioTiedot>'
            '<Pakkauskokoteksti>10 kpl</Pakkauskokoteksti><Pakkaus_Laakeaine Laakeaine-ref="s1"/></Pakkaus>')


def product(ref, group, name, strength='20 mg', form=('235', 'tabletti'), route=('1055', 'Suun kautta'), holder='Holder Oy'):
    return (f'<Laakevalmiste id="{ref}"><Kauppanimi>{name}</Kauppanimi><Vahvuus>{strength}</Vahvuus><Laakemuoto id="{form[0]}" value="{form[1]}"/>'
            f'<ATC-koodi id="N01AA01" value="Substance"/><Antoreitti id="{route[0]}" value="{route[1]}"/>'
            + (f'<Substituutioryhma value="{group}"/>' if group else '') + f'<Myyntilupa><Haltija>{holder}</Haltija><Lupanumero>{ref}</Lupanumero></Myyntilupa></Laakevalmiste>')


PRODUCTS = [product('A', '1484', 'Medicine'), product('F', '', 'Filler', holder='Filler Oy'),
            product('AL', '1484', 'Alphamed', holder='Claimant Oy'), product('DE', '2736', 'Deltamed', holder='Claimant Oy'),
            product('G', '1484', 'Gammamed'), product('BE', '2736', 'Betamed', '40 mg', ('10', 'kapseli'), ('2', 'Muu antoreitti'))]


def write_register(path, records, ran=DAY):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'<Perusrekisteri><Ajopvm>{ran}</Ajopvm><Laakeaine id="s1"><VaikuttavaAine><Aine id="1" value="Substance A"/><Maara>10</Maara></VaikuttavaAine></Laakeaine>'
                    + ''.join(PRODUCTS) + ''.join(records) + ''.join(record(v, 'F') for v in FILLERS) + '</Perusrekisteri>', encoding='utf-8')
    return path


def notice(vnr):
    return dict(NordicArticleNumber=vnr, Valid='K', UnavailableFrom='2026-11-01', EndingDate='2027-02-01', DateOfTheNotification='2026-11-01', Updated='2026-11-01', Company='Reporting Oy')


def run(tmp_path, monkeypatch, records, captures, today=DAY, ran=DAY):
    """Build the site. `captures` is {day: [listed VNRs]}. Returns the site folder."""
    site = tmp_path / 'site'
    site.mkdir(parents=True)
    write_register(tmp_path / 'data/source/register.xml', records, ran)
    snapshots = [(day, [notice(v) for v in [*listed, *FILLERS]]) for day, listed in captures.items()]
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.setattr(build, 'load_snapshots', lambda: (snapshots, set()))
    monkeypatch.setattr(build, 'read_rss_counts', lambda: [])
    monkeypatch.setattr(build, 'helsinki_today', lambda: today)
    monkeypatch.setenv('LAST_CHECKED', today)
    build.build()
    return site


def load(site, name):
    return json.loads((site / name).read_text(encoding='utf-8'))


def current(site):
    return {e['NordicArticleNumber']: e for e in load(site, 'current.json')['events'] if e['NordicArticleNumber'] not in FILLERS}


def group_list(site, code, kind='available'):
    """The VNRs of one group list as the package files publish it (empty when no listed package is in the group)."""
    found = {}
    for path in (site / 'p').glob('*.json'):
        for group, lists in json.loads(path.read_text(encoding='utf-8'))['groups'].items():
            found[group] = lists
    return [r['vnr'] for r in found.get(code, {}).get(kind, [])]


def group_page(site, code):
    return load(site, f'g/{code[-2:]}.json')['groups'].get(code)


def medicine_pages(site):
    return [json.loads(p.read_text(encoding='utf-8')) for p in (site / 'm').glob('m*.json')]


def search(site, queries, pack=''):
    """{query: states of the home page's answer}, and with `pack` the state of that package's own page, from the site's scripts."""
    script = r'''
const fs = require('node:fs'), vm = require('node:vm');
const [site, queries, pack] = process.argv.slice(1);
const context = vm.createContext({Intl, Date, URLSearchParams});
vm.runInContext(['i18n.js', 'lib.js', 'patient.js'].map(n => fs.readFileSync('site/' + n, 'utf8')).join('\n'), context);
const read = n => JSON.parse(fs.readFileSync(site + '/' + n, 'utf8'));
context.now = read('current.json').events; context.past = read('removed.json').events; context.names = read('names.json');
context.queries = JSON.parse(queries); context.shard = pack ? read(`p/${pack.slice(-2)}.json`) : null; context.pack = pack;
process.stdout.write(JSON.stringify(vm.runInContext(`({answers: Object.fromEntries(queries.map(q => [q, answerFor(q, now, past, names).map(x => x.state)])),
  state: pack ? lookup(pack, shard).state : null, follow: pack ? followView(pack, shard, shard.generated_at) : null,
  unconfirmed: queries.filter(q => unconfirmedName(now, q))})`, context)));
'''
    done = subprocess.run(['node', '-e', script, str(site), json.dumps(queries), pack], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', check=True)
    return json.loads(done.stdout)


# 1. The register is a day older than the build: the notice and the medicine page must read the same records.
def test_a_notice_and_its_medicine_page_read_the_same_record_when_the_register_is_older(tmp_path, monkeypatch):
    records = [record('222222', 'G', entry='2020-01-01', exit_='2026-12-10'), record('222222', 'BE', entry='2026-12-10')]
    site = run(tmp_path, monkeypatch, records, {'2026-12-10': ['222222']}, today='2026-12-10', ran=DAY)
    e = current(site)['222222']
    assert (e['name'], e['strength'], e['form']) == ('Betamed', '40 mg', 'kapseli')
    [page] = [p for p in medicine_pages(site) if any(x['vnr'] == '222222' for x in p['packages'])]
    m = page['medicine']
    assert (m['name'], m['strength'], m['form'], m['routes']) == ('Betamed', '40 mg', 'kapseli', ['Muu antoreitti'])


def test_an_old_number_of_a_record_that_has_left_the_market_joins_in_the_notice_and_the_page_alike(tmp_path, monkeypatch):
    records = [record('222222', 'G', entry='2020-01-01', exit_='2026-12-10', old=['666666']), record('222222', 'BE', entry='2026-12-10')]
    site = run(tmp_path, monkeypatch, records, {'2026-12-10': ['666666']}, today='2026-12-10', ran=DAY)
    e = current(site)['666666']
    assert (e['current_vnr'], e['form']) == ('222222', 'kapseli')
    [page] = medicine_pages(site)
    assert page['medicine']['form'] == 'kapseli' and page['medicine']['routes'] == ['Muu antoreitti']


# 2. A past capture reads the records that applied on its own day.
def test_the_history_reads_the_records_of_its_own_day(tmp_path, monkeypatch):
    records = [record('100001'), record('222222', market='0', entry='2020-01-01', exit_='2026-12-06'), record('222222', entry='2026-12-09')]
    site = run(tmp_path, monkeypatch, records, {f'2026-12-0{d}': ['100001'] for d in range(4, 10)})
    assert [(x['group'], x['date'], x['after'], x['vnrs']) for x in load(site, 'history.json')['newly_critical']] == [('1484', '2026-12-06', '2026-12-05', ['100001'])]
    assert group_list(site, '1484') == ['222222']


# 3. An old number that only a retired record carries still names the package.
RENEWED = [record('100001'), record('222222', market='0', entry='2020-01-01', exit_='2026-12-06', old=['666666']), record('222222', entry='2026-12-07')]


def test_an_old_number_on_a_retired_record_joins_and_hides_no_listed_package_as_an_alternative(tmp_path, monkeypatch):
    site = run(tmp_path, monkeypatch, RENEWED, {DAY: ['100001', '666666']})
    assert current(site)['666666']['current_vnr'] == '222222'
    assert group_list(site, '1484') == [] and group_list(site, '1484', 'short') == ['100001', '222222']
    assert current(site)['100001']['other_packages_count'] == 0
    assert 'withheld' not in group_page(site, '1484')


def test_an_old_number_on_a_retired_record_is_found_by_name(tmp_path, monkeypatch):
    site = run(tmp_path, monkeypatch, RENEWED, {DAY: ['666666']})
    assert search(site, ['Medicine'])['answers']['Medicine'] == ['shortage']


# 4. An old number that two packages claim names neither of them.
CLAIMED = [record('100001'), record('222222', 'AL', old=['666666']), record('333333', 'DE', old=['666666']), record('444444'), record('555555', 'DE')]


def claimed_site(tmp_path, monkeypatch, records=CLAIMED):
    # 222222 and 333333 each had a notice of their own earlier; later only the shared old number is on the list.
    captures = {'2026-12-05': ['100001', '222222', '333333'], '2026-12-06': ['100001'], '2026-12-07': ['100001', '666666'], '2026-12-08': ['100001', '666666'], DAY: ['100001', '666666']}
    return run(tmp_path, monkeypatch, records, captures)


def test_a_claimed_old_number_is_not_joined_and_no_claimant_is_an_alternative(tmp_path, monkeypatch):
    site = claimed_site(tmp_path, monkeypatch)
    assert 'current_vnr' not in current(site)['666666']
    assert group_list(site, '1484') == ['444444'] and group_list(site, '1484', 'short') == ['100001']
    assert current(site)['100001']['other_packages_count'] == 1
    assert 'withheld' not in group_page(site, '1484')
    assert not any(p['vnr'] in ('222222', '333333') for page in medicine_pages(site) for p in page['packages'])


def test_a_claimed_old_number_places_no_group_in_the_history(tmp_path, monkeypatch):
    # No other package in either group: a number placed in one of them would make that group newly critical.
    captures = {'2026-12-05': [], '2026-12-06': [], '2026-12-07': ['666666'], '2026-12-08': ['666666'], DAY: ['666666']}
    site = run(tmp_path, monkeypatch, CLAIMED[1:3], captures)
    assert load(site, 'history.json')['newly_critical'] == []


def test_a_claimed_old_number_counts_for_no_company_and_no_group(tmp_path, monkeypatch):
    path = write_register(tmp_path / 'register.xml', CLAIMED)
    ledger = [{'vnr': '100001', 'group': '1484', 'alternatives': 1, 'impact': 'substitute'}]
    rows = rows_for(DAY, [notice('100001'), notice('666666')], path, ledger)
    assert [r['company'] for r in rows if r['type'] == 'company'] == ['Holder Oy']
    assert [r['listed'] for r in rows if r['type'] == 'group'] == [1]


def test_a_claimant_is_never_called_not_on_the_list(tmp_path, monkeypatch):
    site = claimed_site(tmp_path, monkeypatch)
    queries = ['Alphamed', 'Deltamed', '222222', '333333']
    found = search(site, queries, '222222')
    assert found['answers'] == {q: ['nameuncertain'] for q in queries}
    assert found['unconfirmed'] == queries
    assert found['state'] == 'unconfirmed' and found['follow'] is None


def test_the_row_order_of_a_claimed_old_number_changes_nothing(tmp_path, monkeypatch):
    def published(site):
        shards = [load(site, f'p/{p.name}') for p in sorted((site / 'p').glob('*.json'))]
        return current(site), [(s['groups'], s.get('unconfirmed')) for s in shards], load(site, 'history.json')['newly_critical']
    orders = [CLAIMED, CLAIMED[::-1], [CLAIMED[0], CLAIMED[2], CLAIMED[1], *CLAIMED[3:]]]
    first, *others = [published(claimed_site(tmp_path / str(n), monkeypatch, order)) for n, order in enumerate(orders)]
    assert all(other == first for other in others)


# 5. A joined old number on one of several records of a VNR is the number of the whole package.
TWO_ROWS = [record('100001'), record('222222', entry='2020-01-01'), record('222222', entry='2021-01-01', old=['666666'])]


def test_a_package_joined_through_one_of_its_records_is_listed_everywhere(tmp_path, monkeypatch):
    for n, records in enumerate((TWO_ROWS, TWO_ROWS[::-1])):
        site = run(tmp_path / str(n), monkeypatch, records, {DAY: ['100001', '666666']})
        e = current(site)['666666']
        assert (e['current_vnr'], e['package_aliases']) == ('222222', ['666666'])
        assert group_list(site, '1484') == [] and sorted(group_list(site, '1484', 'short')) == ['100001', '222222']
        assert current(site)['100001']['other_packages_count'] == 0
        assert [x['NordicArticleNumber'] for x in load(site, 'p/22.json')['linked_events']] == ['666666']
        assert 'withheld' not in group_page(site, '1484')
