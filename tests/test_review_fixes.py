"""Review fixes in the build: the reason of a listed package in the group lists (C2) and the veterinary package count (C6)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build import group_lists
from pages import home


def package(vnr, short=False):
    return {'vnr': vnr, 'old': set(), 'name': 'Medicine ' + vnr, 'strength': '80 mg', 'pack': '2', 'pack_label': {'en': '2', 'fi': '2'}, 'company': 'X',
            'market': '1', 'short': short, 'shortage_flag': '1' if short else '0', 'entry': '2020-01-01', 'exit': ''}


def notice(vnr, valid, start):
    return {'NordicArticleNumber': vnr, 'Valid': valid, 'UnavailableFrom': start, 'substitution_group': '0042'}


def test_group_lists_name_a_package_whose_notices_have_not_started():
    members = {'0042': [package('000001'), package('000002'), package('000003'), package('000004', short=True)]}
    current = [notice('000001', 'K', '2026-11-01'), notice('000002', 'E', '2026-12-04'), notice('000003', 'E', '2026-12-09'), notice('000003', 'K', '2026-11-01')]
    rows = {r['vnr']: r for r in group_lists(current, members, {'000001', '000002', '000003'}, day='2026-12-01')['0042']['short']}
    assert rows['000002']['upcoming_start'] == '2026-12-04'
    # A started notice, or no notice at all (only the register flag), has no upcoming start.
    assert [v for v in rows if 'upcoming_start' in rows[v]] == ['000002']
    assert rows['000004']['listed'] is False


def test_the_professionals_page_counts_veterinary_packages():
    assert 'Also on the list: 39 veterinary medicine packages.' in home(10, {'vet': 39})
    assert 'Also on the list: 1 veterinary medicine package.' in home(10, {'vet': 1})
