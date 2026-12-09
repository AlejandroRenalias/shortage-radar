"""Warn when a number on Fimea's shortage list is in a register case that the package matching can get wrong.

Run by the archive job after the daily validation. It only reads the register and the latest snapshot. A finding prints a
`::warning::` line and gives status=warn, which opens the vnr-check entry of the data-pipeline issue; it changes and stops nothing.
An error in the check itself is not caught: the step fails, and the same entry opens.
"""
import argparse
import os
from collections import defaultdict
from pathlib import Path

from audit_groups import read_register
from build import ROOT, helsinki_today, load_snapshots
from ledger import run_day
from triage import on_market


def findings(listed, records, day):
    """[(listed number, text of the case)] for `records` (audit_groups.read_register) read for `day`."""
    own, claims = defaultdict(list), defaultdict(list)  # records by their VNR; records with a VNR by an old VNR of another number
    for p in records:
        if p['vnr']:
            own[p['vnr']].append(p)
            for old in p['old']:
                if old != p['vnr']:
                    claims[old].append(p)
    out = []
    for v in sorted(listed):
        mine, others = own.get(v, []), claims.get(v, [])
        claimants = sorted({q['vnr'] for q in others})
        live = sum(on_market(p, day) for p in mine)
        if live >= 2:
            out.append((v, f'{live} register records with this VNR are on the market'))
        # Two numbers of one product that name each other as old are one renumbering written both ways, not a clash.
        clash = sorted({q['vnr'] for q in others
                        if mine and not any(p['product'] == q['product'] and q['vnr'] in p['old'] for p in mine)})
        if clash:
            out.append((v, f"a current VNR and also an old VNR of another package ({', '.join(clash)})"))
        if len(claimants) >= 2:
            out.append((v, f"an old VNR of two or more packages ({', '.join(claimants)})"))
        retired = sorted({q['vnr'] for q in others if len(own[q['vnr']]) >= 2})
        if not mine and retired and not any(on_market(q, day) for q in others):
            out.append((v, f"an old VNR found only on a retired record of a repeated VNR ({', '.join(retired)})"))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--register', default=str(ROOT / 'data/source/register.xml'))
    args = parser.parse_args(argv)
    day = run_day() or helsinki_today()
    listed = {r['NordicArticleNumber'] for r in load_snapshots()[0][-1][1]}
    records = read_register(Path(args.register))
    if not records:
        raise ValueError(f'{args.register}: no packages')
    found = findings(listed, records, day)
    for v, text in found:
        print(f'::warning::VNR {v} on the shortage list: {text}')
    print(f'VNR check for {day}: {len(found)} warnings for {len(listed)} listed numbers')
    status = 'warn' if found else 'ok'
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write(f'status={status}\n')
    print(f'status={status}')


if __name__ == '__main__':
    main()
