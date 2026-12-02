"""Research page (site/research.html): three calm answers from data the build already holds. This module has no rules of its own about identity, "listed now" or gaps.

- Categories: how many packages on Fimea's list now have each ATC main group (first letter of `atc`; `-` when the register gives none), and the count on each capture day for the largest ones.
- Trend: the number of packages on the list on each capture day (the `count` of `history`), with the stretches between captures that are more than MAX_GAP_DAYS apart (`gaps.py`).
  A gap is unknown time: the page draws no line across it. No verdict is written anywhere; only counts.
- Concentration: the companies with most packages on the list now, with the company's marketed packages from the daily counts file (`data/ledger/counts/YYYY-MM-DD.jsonl`) as a separate count (not a denominator: a listed package need not be marked as marketed), only when the ledger rows of that day carry the SHA-256 of the shortage file and of the register file this build used, the file's
  register date is the page's and it says the same number of listed packages for the company; otherwise the count only. A package is a VNR: every tally counts one notice for each VNR. For groups only numbers, no names (no ranking of single medicines).

The numbers are those of current.json and history.json. Before the file is written it is checked against the published current.json, summary.json and history.json (read back from disk);
any difference withholds the file (no site/r/summary.json, the page says "Not available now"), a `::warning::` is printed and the build goes on. The build never fails because of this module.
"""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from gaps import MAX_GAP_DAYS, add_capture, days_between, is_gap

V = 1
META_KEYS = ('archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked')
COUNTS = Path(__file__).resolve().parents[1] / 'data/ledger/counts'
LEDGER = COUNTS.parent
TOP_SERIES = 6        # categories with a count for each capture day
TOP_COMPANIES = 10
TOP_GROUPS = 10
DAY = re.compile(r'\d{4}-\d{2}-\d{2}')


def category(atc):
    """The ATC main group: the first letter of the ATC code, `-` when there is none."""
    letter = (atc or '')[:1].upper()
    return letter if 'A' <= letter <= 'Z' and len(letter) == 1 else '-'


def one_per_vnr(events):
    """One notice for each VNR (a package is a VNR): the one with the latest notification date, then start date, then company, the rule of ledger.rows_for."""
    chosen = {}
    for e in events:
        key = (e.get('DateOfTheNotification', ''), e.get('UnavailableFrom', ''), e.get('Company', ''))
        if e['NordicArticleNumber'] not in chosen or key > chosen[e['NordicArticleNumber']][0]:
            chosen[e['NordicArticleNumber']] = (key, e)
    return [e for _, e in chosen.values()]


def listed_counts(events, days):
    """{category: [packages listed on each capture day]}, one package for each VNR. An event is listed on every capture from `first_seen` to `last_seen` (as history_cards.listed_days)."""
    seen = {}
    for e in events:
        sets = seen.setdefault(category(e.get('atc')), [set() for _ in days])
        for i, day in enumerate(days):
            if e['first_seen'] <= day <= e['last_seen']:
                sets[i].add(e['NordicArticleNumber'])
    return {code: [len(x) for x in sets] for code, sets in seen.items()}


def archive_runs(days):
    runs, previous = [], None
    for day in days:
        add_capture(runs, previous, day)
        previous = day
    return runs


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_company_counts(day, folder=COUNTS, ledger=LEDGER, shortages_sha256=None, register_date=None, register_sha256=None):
    """{company: (listed, on_market)} of the counts file of exactly `day`, only when the file provably describes the capture this build uses: the ledger rows of that day carry the
    SHA-256 of the shortage file (`shortages_sha256`, the snapshot of the page) and of the register file (`register_sha256`, the register the build read; a row without it does not
    count) and the company rows carry the register date of the page. Anything else, or a missing or broken
    file: {} (then no denominator is known). The file name is the run day of the archive, so the name alone proves nothing."""
    try:
        if not DAY.fullmatch(day or '') or not shortages_sha256 or not register_date or not register_sha256:
            return {}
        hashes = set()
        for line in (Path(ledger) / f'{day[:7]}.jsonl').read_text(encoding='utf-8').splitlines():
            row = json.loads(line) if line.strip() else {}
            if row.get('date') == day:
                hashes.add((row.get('shortages_sha256'), row.get('register_sha256')))
        out, dates = {}, set()
        for line in (Path(folder) / f'{day}.jsonl').read_text(encoding='utf-8').splitlines():
            row = json.loads(line) if line.strip() else {}
            if row.get('type') == 'company' and isinstance(row.get('company'), str) and all(type(row.get(k)) is int for k in ('listed', 'on_market')):
                out[row['company']] = (row['listed'], row['on_market'])
                dates.add(row.get('register_date'))
        return out if out and hashes == {(shortages_sha256, register_sha256)} and dates == {register_date} else {}
    except Exception:
        return {}


def now_parts(current, counts):
    """The three answers about the packages on the list now, from the notices of current.json (a list of dicts with `atc`, `Company`, `substitution_group`)."""
    current = one_per_vnr(current)
    cats = Counter(category(e.get('atc')) for e in current)
    items = sorted(cats.items(), key=lambda kv: (-kv[1], kv[0]))
    by_company = Counter(e['Company'] for e in current)
    top = sorted(by_company.items(), key=lambda kv: (-kv[1], kv[0].casefold(), kv[0]))[:TOP_COMPANIES]
    rows = []
    for name, n in top:
        listed, on_market = counts.get(name, (None, None))
        rows.append({'company': name, 'listed': n, 'register_total': on_market if listed == n and on_market >= n else None})
    sizes = Counter(e['substitution_group'] for e in current if e.get('substitution_group'))
    ordered = sorted(sizes.values(), reverse=True)
    return {'categories': items,
            'companies': {'count': len(by_company), 'top': rows, 'top_packages': sum(r['listed'] for r in rows)},
            'groups': {'in_groups': sum(sizes.values()), 'no_group': len(current) - sum(sizes.values()), 'count': len(sizes), 'top_packages': sum(ordered[:TOP_GROUPS]),
                       'single': sum(1 for n in ordered if n == 1)}}


def build_research(events, history, meta, current, counts=None):
    """The document of site/r/summary.json. `events` are all events, `history` the capture list, `current` the notices on the list now."""
    days = [h['date'] for h in history]
    matrix = listed_counts(events, days)
    totals = [sum(series[i] for series in matrix.values()) for i in range(len(days))]
    if totals != [h['count'] for h in history]:
        raise ValueError('day_counts')
    parts = now_parts(current, counts or {})
    runs = archive_runs(days)
    run = runs[-1]
    return dict({'v': V}, **{k: meta[k] for k in META_KEYS},
                archive={'captures': len(days), 'first': days[0], 'last': days[-1]},
                trend={'max_gap_days': MAX_GAP_DAYS, 'days': [{'date': h['date'], 'count': h['count']} for h in history],
                       'gaps': [{'from': a, 'to': b, 'days': days_between(a, b)} for a, b in zip(days, days[1:]) if is_gap(a, b)],
                       'run': {'first': run['first_seen'], 'last': run['last_seen'], 'days': days_between(run['first_seen'], run['last_seen']),
                               'captures': sum(run['first_seen'] <= d <= run['last_seen'] for d in days)}},
                categories=[{'code': code, 'now': n, 'series': matrix.get(code, [0] * len(days)) if i < TOP_SERIES else None} for i, (code, n) in enumerate(parts['categories'])],
                companies=parts['companies'], groups=parts['groups'], counts_day=meta['snapshot_date'] if any(r['register_total'] is not None for r in parts['companies']['top']) else None)


def differences(doc, site):
    """Reason codes (empty when the document agrees) against the published files of `site`: current.json, summary.json and history.json, read back from disk."""
    why = []
    site = Path(site)
    cur = json.loads((site / 'current.json').read_text(encoding='utf-8'))
    summary = json.loads((site / 'summary.json').read_text(encoding='utf-8'))
    hist = json.loads((site / 'history.json').read_text(encoding='utf-8'))
    notices = cur['events']
    if [(d['date'], d['count']) for d in doc['trend']['days']] != [(h['date'], h['count']) for h in hist['history']]:
        why.append('days')
    # A package is a VNR: when the notices of main's totals are not one for each VNR, the counts of a package and of a notice differ, so nothing is published.
    if doc['trend']['days'][-1]['count'] != len(notices) or len(notices) != summary['total'] or len({e['NordicArticleNumber'] for e in notices}) != len(notices):
        why.append('latest_total')
    if doc['archive'] != {'captures': len(hist['history']), 'first': hist['history'][0]['date'], 'last': cur['snapshot_date']} or {doc['snapshot_date'], summary['snapshot_date']} != {cur['snapshot_date']}:
        why.append('archive')
    if any(doc[k] != cur[k] for k in META_KEYS):
        why.append('meta')
    if doc['trend']['max_gap_days'] != hist['max_gap_days']:
        why.append('max_gap')
    again = now_parts(notices, {})
    if [(c['code'], c['now']) for c in doc['categories']] != again['categories'] or sum(c['now'] for c in doc['categories']) != len(notices):
        why.append('categories')
    totals = [d['count'] for d in doc['trend']['days']]
    shown = [c['series'] for c in doc['categories'] if c['series'] is not None]
    for c in doc['categories']:
        if c['series'] is not None and (len(c['series']) != len(totals) or c['series'][-1] != c['now'] or any(type(v) is not int or v < 0 or v > t for v, t in zip(c['series'], totals))):
            why.append('series')
            break
    else:
        # On every day the shown categories add up to at most the total of the day (the others are not shown).
        if any(sum(x[i] for x in shown) > t for i, t in enumerate(totals)):
            why.append('series')
    if [(r['company'], r['listed']) for r in doc['companies']['top']] != [(r['company'], r['listed']) for r in again['companies']['top']] or doc['companies']['count'] != again['companies']['count']:
        why.append('companies')
    if any(r['register_total'] is not None and r['register_total'] < r['listed'] for r in doc['companies']['top']):
        why.append('denominator')
    if doc['groups'] != again['groups'] or doc['groups']['in_groups'] + doc['groups']['no_group'] != len(notices):
        why.append('groups')
    return sorted(set(why))


def publish_research(site, events, history, meta, current, counts_folder=COUNTS, ledger_folder=LEDGER, shortages_sha256=None, register_date=None, register_sha256=None):
    """Write site/r/summary.json, or nothing when the document differs from the published files (reason codes returned, a warning printed). Never raises; an old file is removed first."""
    out = Path(site) / 'r'
    try:
        out.mkdir(exist_ok=True)
        for old in list(out.glob('*')):
            old.is_file() and old.unlink()
    except Exception as error:
        print(f'::warning::Research page: old file not removed: {type(error).__name__}: {ascii(str(error))}')
    try:
        doc = json.loads(json.dumps(build_research(events, history, meta, current, read_company_counts(meta['snapshot_date'], counts_folder, ledger_folder, shortages_sha256, register_date, register_sha256))))
        why = differences(doc, site)
        if not why:
            temp = out / 'summary.json.tmp'
            temp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            temp.replace(out / 'summary.json')
    except Exception as error:
        why = ['error']
        print(f'::warning::Research page error: {type(error).__name__}: {ascii(str(error))}')
    if why:
        print(f'::warning::Research page withheld ({ascii(",".join(why))})')
        try:
            (out / 'summary.json').unlink(missing_ok=True)
        except Exception:
            pass
    print(f'research page withheld: {len(why)}')
    return why
