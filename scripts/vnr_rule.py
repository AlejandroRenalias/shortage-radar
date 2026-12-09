"""The one rule for which register records stand for a package (docs/internals.md, "Matching rule").

A register package record is a dict with `vnr` (empty when the record has none), `old` (its old VNRs: a set or a list) and the market fields
`market`, `entry`, `exit` that `triage.on_market` reads. Every reader of the register applies this module once, at the source, and then reads
the result as plain packages: the build (`build.register`), the group audit and the medicine pages (`audit_groups.read_register`).
Nothing downstream filters again.

1. Exact VNR first. A VNR text names the package whose current VNR is that text. An old VNR counts only when no register record has that
   text as its current VNR.
2. Date-aware duplicates. When several records carry one VNR, the records on the market on the day (`triage.on_market`: the market dates decide
   when there is an entry date, the flag otherwise) are the package and the others are ignored. When none is on the market, all are kept.
   When several are on the market they all stay, and the readers publish only what the records share.
3. One row for each VNR in every list of alternatives (`one_row_per_vnr`).
"""
from triage import on_market


def live_records(records, day, dates=lambda r: r):
    """The records of one VNR that stand for the package on `day`: those on the market, else all of them. `dates` reads the market fields of a record."""
    live = [r for r in records if on_market(dates(r), day)]
    return live or list(records)


def keep(rows, day):
    """The register records after rules 1 and 2, in their order. A record without a VNR is kept. A kept record that lists an old VNR
    which is the current VNR of any record gets a copy without that old VNR; a record that needs no change is returned as it is."""
    by_vnr = {}
    for r in rows:
        if r['vnr']:
            by_vnr.setdefault(r['vnr'], []).append(r)
    live = {id(r) for records in by_vnr.values() for r in live_records(records, day)}
    out = []
    for r in rows:
        if r['vnr'] and id(r) not in live:
            continue
        old = type(r['old'])(o for o in r['old'] if o not in by_vnr)
        out.append(r if len(old) == len(r['old']) else dict(r, old=old))
    return out


def old_claims(rows):
    """{old VNR: [package VNRs]} for the old VNRs claimed by more than one package that has a VNR. `rows` come from `keep`.
    Such an old VNR does not identify a package: no reader joins it."""
    claims = {}
    for r in rows:
        if r['vnr']:
            for old in r['old']:
                claims.setdefault(old, set()).add(r['vnr'])
    return {old: sorted(vnrs) for old, vnrs in sorted(claims.items()) if len(vnrs) > 1}


def one_row_per_vnr(rows, passes=None):
    """One row for each VNR, in the order of first appearance. When a VNR has several rows, the first row that passes `passes` is kept, else the
    first row: a VNR passes a check when any of its records passes, as it did before the rows were joined."""
    chosen = {}
    for r in rows:
        v = r['vnr']
        if v not in chosen or (passes and not passes(chosen[v]) and passes(r)):
            chosen[v] = r
    return list(chosen.values())
