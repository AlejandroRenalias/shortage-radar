"""The proven worst case of the stress test (scripts/worst_case.py), against every possible choice on small problems."""
import random
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import worst_case
from worst_case import lost, worst_sets


def sets(*rows):
    return Counter(frozenset(row) for row in rows)


def by_hand(medicines, k):
    names = sorted({c for companies in medicines for c in companies})
    return max(lost(medicines, frozenset(away)) for away in combinations(names, k))


def test_a_medicine_is_lost_when_all_its_companies_are_away():
    medicines = sets('A', 'A', 'AB', 'BC')
    assert [lost(medicines, frozenset(away)) for away in ('', 'A', 'AB', 'BC', 'ABC')] == [0, 2, 3, 1, 4]


def test_the_worst_two_need_not_hold_the_worst_one():
    # A alone loses the most. B and C lose one each, and nine more together.
    medicines = sets(*['A'] * 3, 'B', 'C', *['BC'] * 9)
    assert worst_sets(medicines, 5) == [(['A'], 3), (['B', 'C'], 11), (['A', 'B', 'C'], 14)]


def test_every_result_is_the_best_of_all_choices():
    chance = random.Random(7)
    for _ in range(250):
        names = 'ABCDEFGHI'[:chance.randint(1, 9)]
        medicines = Counter()
        for _ in range(chance.randint(1, 30)):
            medicines[frozenset(chance.sample(names, min(len(names), chance.choice((1, 1, 2, 2, 3, 4)))))] += chance.randint(1, 4)
        found = worst_sets(medicines, 9)
        assert len(found) == len({c for companies in medicines for c in companies})
        for k, (companies, number) in enumerate(found, 1):
            assert len(set(companies)) == k and lost(medicines, frozenset(companies)) == number == by_hand(medicines, k), (medicines, k)


def test_the_answer_does_not_depend_on_the_order_of_the_data():
    rows = ['AB', 'CD', 'EF', 'A', 'C', 'E', 'BD', 'ACE']
    assert worst_sets(sets(*rows), 6) == worst_sets(sets(*reversed(rows)), 6)


def test_nothing_is_given_without_its_proof(monkeypatch, capsys):
    medicines = sets('AB', 'BC', 'CD', 'DE', 'EA', 'AC')
    assert len(worst_sets(medicines, 5)) == 5
    monkeypatch.setattr(worst_case, 'MAX_CASES', 0)
    assert worst_sets(medicines, 5) == [] and 'not proven' in capsys.readouterr().out
    assert worst_sets(Counter(), 5) == []
