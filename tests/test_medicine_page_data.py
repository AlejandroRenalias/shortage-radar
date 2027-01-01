"""What the medicine page gets in p/NN.json besides the notices: which other packages share a pack-size class, and the market flag."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import pack_size as ps
from slices import package_shards
from test_pack_size import CODES, DAY, GROUP, LARGE, LISTED, current, data, register_xml, save_releases  # noqa: F401 (data is a fixture)
from triage import market_state


def classes(data, codes=CODES, releases=None):
    tmp_path, products, members, packs = data
    folder = save_releases(tmp_path / 'kanta', *(releases or [current(codes)]))
    found, release = ps.assess(DAY, LISTED, products, members, build.group_key, packs, folder)
    return found, ps.size_classes(release, LISTED, products, members, build.group_key)


def test_each_other_package_of_the_group_gets_its_class_and_the_counts_agree(data):
    found, out = classes(data)
    # 100005 (off the market) and 100006 (flagged short) are named too: the page lists them with their status.
    assert out['100001'] == {'100002': 'same', '100003': 'same', '100004': 'other', '100005': 'same', '100006': 'same'}
    available = {'100002', '100003', '100004'}  # the alternatives that the counts are about
    assert sum(out['100001'][v] == 'same' for v in available) == found['100001']['same_size_alternatives']
    assert sum(out['100001'][v] == 'other' for v in available) == found['100001']['other_size_alternatives']
    assert '300001' not in out and '400001' not in out  # no group, veterinary


def test_a_missing_code_is_never_another_pack_size(data):
    codes = dict(CODES, **{'100003': (GROUP, ''), '100004': ('0999', LARGE)})
    del codes['100002']
    out = classes(data, codes)[1]['100001']
    assert '100002' not in out and '100003' not in out and '100004' not in out  # not in Kanta, no code, another group in Kanta


def test_no_class_without_an_own_code_or_a_usable_release(data):
    assert '100001' not in classes(data, dict(CODES, **{'100001': (GROUP, '')}))[1]
    assert classes(data, releases=[current(status='validation_failed')])[1] == {}


def test_market_state_needs_the_flag_and_the_dates_to_agree():
    record = lambda market, entry='', exit_='': {'market': market, 'entry': entry, 'exit': exit_}
    assert market_state([record('1')], DAY) == 'yes'
    assert market_state([record('0')], DAY) == 'no'
    assert market_state([record('1', '2020-01-01', DAY)], DAY) == 'yes'  # on the date itself the flag decides
    assert market_state([record('0', '2020-01-01')], DAY) == 'no'  # the flag wins on the register's day
    for unknown in ([], [record(None)], [record('')], [record('1'), record('0')],
                    [record('1', '2020-01-01', '2026-01-01')], [record('1', '2027-01-01')]):  # the flag is on, and the exit date has passed or the entry is to come
        assert market_state(unknown, DAY) is None


def test_a_passed_date_of_leaving_counts_also_without_a_date_of_entry():
    record = lambda entry, exit_: [{'market': '1', 'entry': entry, 'exit': exit_}]
    for entry in ('', None):
        assert market_state(record(entry, '2026-01-01'), DAY) is None  # the flag and the date do not agree
        assert market_state(record(entry, DAY), DAY) == 'yes' and market_state(record(entry, '2027-01-01'), DAY) == 'yes'
    assert market_state(record('2026-06-01', '2026-01-01'), DAY) == 'yes'  # back on the market after an earlier exit
    assert market_state([{'market': '0', 'entry': '', 'exit': '2026-01-01'}], DAY) == 'no'


def test_the_register_reads_the_market_flag_of_the_vnr_itself(tmp_path):
    path = tmp_path / 'register.xml'
    path.write_text(register_xml(), encoding='utf-8')
    details = {}
    build.register(path, {'100001', '100005'}, LISTED, details=details, day=DAY)
    assert details['100001']['market'] == 'yes' and details['100005']['market'] == 'no'


def test_the_package_files_carry_both_by_the_vnr_of_the_listed_package():
    shards = package_shards([], {}, market={'100001': 'yes', '200002': 'no'}, pack_sizes={'100001': {'100002': 'same'}}, leaves={'100001': '2027-01-01'})
    assert shards['01']['leaves'] == {'100001': '2027-01-01'} and shards['02']['leaves'] == {}
    assert shards['01']['market'] == {'100001': 'yes'} and shards['02']['market'] == {'200002': 'no'}
    assert shards['01']['pack_sizes'] == {'100001': {'100002': 'same'}} and shards['02']['pack_sizes'] == {}
