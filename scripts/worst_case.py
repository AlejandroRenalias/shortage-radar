"""The worst case of the stress test: which k companies, taken away together, would leave the most medicines without a pack.

A medicine here is the set of the companies that have a pack of it. It is lost when all of them are away. Finding the k companies that lose the
most medicines is a hard problem (the densest k-subhypergraph), and adding the next worst company to the worst ones so far does not solve it:
companies that are each other's only alternatives lose little one by one and much together. So `worst_sets` searches, and then proves.

- The search starts from the best set of k - 1 companies and exchanges one company at a time while that loses more medicines.
- The proof is an upper limit that holds for every set. Each medicine divides its weight among its companies in any way; a set that loses the
  medicine holds all of them, so it holds the whole weight. No set of k companies can then lose more than the k largest sums of weight.
  `_limit` moves weight from companies with a large sum to those with a small one, which lowers the limit (the dual of the linear relaxation).
- Where the limit does not reach the set that was found, the companies are divided into cases (this one is in the set, this one is not) until
  every case has a limit that does (branch and bound).

A result is given only with its proof. If a proof needs more than MAX_CASES cases, the list ends before that k.
"""
from collections import Counter

# The proofs of the current data need from 0 to about a hundred cases for each k.
MAX_CASES = 4000
ROUNDS = 120
# The sums are floating point numbers; the counts are whole, so a limit under count + 1 proves the count.
EPS = 1e-6


def lost(medicines, away):
    """The number of medicines all of whose companies are in `away`. `medicines` is {frozenset of companies: number of medicines}."""
    return sum(n for companies, n in medicines.items() if companies <= away)


def _exchange(units, count, chosen):
    """Exchange one company of the set for another while that loses more. `units` are (companies, number) with companies as numbers."""
    value = sum(n for u, n in units if u <= chosen)
    while True:
        best = None
        for out in sorted(chosen):
            rest, base, gain = chosen - {out}, 0, [0] * count
            for u, n in units:
                missing = u - rest
                if not missing:
                    base += n
                elif len(missing) == 1:
                    gain[next(iter(missing))] += n
            into = max((c for c in range(count) if c not in rest), key=lambda c: (gain[c], -c))
            if base + gain[into] > value:
                value, best = base + gain[into], (rest | {into})
        if best is None:
            return chosen, value
        chosen = best


def _limit(units, count, k, target):
    """(an upper limit of the medicines that k companies can lose, the sum of weight of each company). Stops once the limit proves `target`."""
    units = [(tuple(sorted(u)), n) for u, n in units if len(u) <= k]
    share = [[n / len(u)] * len(u) for u, n in units]
    total = [0.0] * count
    for (u, _), parts in zip(units, share):
        for c, part in zip(u, parts):
            total[c] += part
    several = [(u, n, parts) for (u, n), parts in zip(units, share) if len(u) > 1]
    best, kept = float('inf'), total
    for turn in range(ROUNDS):
        value = sum(sorted(total, reverse=True)[:k])
        if value < best:
            best, kept = value, list(total)
        if best < target + 1 - EPS or not several:
            break
        step = 0.5 / (1 + turn / 10)
        for u, n, parts in several:
            high = max((i for i in range(len(u)) if parts[i] > 0), key=lambda i: total[u[i]])
            low = min(range(len(u)), key=lambda i: total[u[i]])
            move = min(parts[high], (total[u[high]] - total[u[low]]) / 2, n * step)
            if move > 0:
                parts[high] -= move
                parts[low] += move
                total[u[high]] -= move
                total[u[low]] += move
    return best, kept


def _prove(units, count, k, chosen, value):
    """(set, value) with the proof that no k companies lose more, or None when the proof takes too many cases."""
    cases, waiting = 0, [(frozenset(), frozenset())]    # (companies surely in the set, companies surely not in it)
    while waiting:
        inside, outside = waiting.pop()
        cases += 1
        if cases > MAX_CASES:
            return None
        left, sure, open_units = k - len(inside), 0, Counter()
        for u, n in units:
            if u & outside:
                continue
            need = u - inside
            if not need:
                sure += n
            elif len(need) <= left:
                open_units[need] += n
        if sure > value:
            # Fewer than k companies already lose more: fill the set up with any others.
            others = [c for c in range(count) if c not in inside and c not in outside][:left]
            chosen, value = inside | set(others), sure
        if not left or not open_units:
            continue
        limit, weight = _limit(list(open_units.items()), count, left, value - sure)
        if sure + limit < value + 1 - EPS:
            continue
        # The set of the companies with the largest sums is often the best of this case.
        top = sorted((c for c in range(count) if c not in inside and c not in outside), key=lambda c: (-weight[c], c))[:left]
        here = inside | set(top)
        found = sum(n for u, n in units if u <= here)
        if found > value:
            chosen, value = here, found
        branch = max((c for need in open_units for c in need), key=lambda c: (weight[c], -c))
        waiting += [(inside, outside | {branch}), (inside | {branch}, outside)]
    return frozenset(chosen), value


def worst_sets(medicines, largest):
    """[(sorted companies, medicines lost)] for k = 1, 2, ... up to `largest`, each proven to be the most that any k companies can lose. Several
    sets can lose as many; one of them is given. The list is shorter when there are fewer companies, or when a proof takes too long."""
    names = sorted({c for companies in medicines for c in companies})
    number = {c: i for i, c in enumerate(names)}
    units = [(frozenset(number[c] for c in companies), n) for companies, n in sorted(medicines.items(), key=lambda x: sorted(x[0]))]
    out, before = [], frozenset()
    for k in range(1, min(largest, len(names)) + 1):
        gain = [0] * len(names)
        for u, n in units:
            missing = u - before
            if len(missing) == 1:
                gain[next(iter(missing))] += n
        start = before | {max((c for c in range(len(names)) if c not in before), key=lambda c: (gain[c], -c))}
        proven = _prove(units, len(names), k, *_exchange(units, len(names), start))
        if proven is None:
            print(f'::warning::Stress test: the worst {k} companies are not proven, the list ends at {k - 1}')
            break
        before = proven[0]
        out.append((sorted(names[c] for c in before), proven[1]))
    return out
