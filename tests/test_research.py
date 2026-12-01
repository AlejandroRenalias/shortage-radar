"""Research page data (scripts/research.py): shape, the build guard that withholds the file on any disagreement, gaps, missing denominators, and the words of the new strings."""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import research
from gaps import MAX_GAP_DAYS
from pages import PAGES, render_pages
from research import build_research, category, differences, now_parts, publish_research, read_company_counts

ROOT = Path(__file__).resolve().parents[1]
META = {'archive_start': '2026-11-01', 'snapshot_date': '2026-11-20', 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None}
DAYS = ['2026-11-01', '2026-11-02', '2026-11-03', '2026-11-20']   # 17 days between the third and the last capture: a gap


def event(vnr, atc, company, first, last, group='', removed=None):
    return {'NordicArticleNumber': vnr, 'atc': atc, 'Company': company, 'first_seen': first, 'last_seen': last, 'removed_on': removed, 'substitution_group': group}


EVENTS = [event('1', 'N05AH', 'Alfa Oy', '2026-11-01', '2026-11-20', '0001'), event('2', 'N06AB', 'Alfa Oy', '2026-11-01', '2026-11-03', '0001', removed='2026-11-20'),
          event('3', 'C09AA', 'Beta Oy', '2026-11-02', '2026-11-20', '0002'), event('4', 'Q07', 'Beta Oy', '2026-11-03', '2026-11-20'), event('5', '', 'Gamma Oy', '2026-11-20', '2026-11-20', '0003')]


def history_of(events, days):
    return [{'date': d, 'count': sum(e['first_seen'] <= d <= e['last_seen'] for e in events), 'gap_days': None} for d in days]


def site_of(tmp_path, events=EVENTS, days=DAYS, meta=META):
    """A site folder with the three published files the guard reads, made from the same events as the research file."""
    site = tmp_path / 'site'
    site.mkdir()
    current = [e for e in events if e['removed_on'] is None]
    history = history_of(events, days)
    (site / 'current.json').write_text(json.dumps(dict(meta, events=current)), encoding='utf-8')
    (site / 'summary.json').write_text(json.dumps(dict(meta, total=len(current))), encoding='utf-8')
    (site / 'history.json').write_text(json.dumps({'history': history, 'max_gap_days': MAX_GAP_DAYS}), encoding='utf-8')
    return site, current, history


def counts_folder(tmp_path, rows, day='2026-11-20'):
    folder = tmp_path / 'counts'
    folder.mkdir()
    (folder / f'{day}.jsonl').write_text(''.join(json.dumps(dict({'type': 'company', 'date': day}, **r)) + '\n' for r in rows), encoding='utf-8')
    return folder


def test_category_is_the_first_letter_of_the_atc_code():
    assert [category(x) for x in ('N05AH', 'q07', '', None, '5X', 'ÄB')] == ['N', 'Q', '-', '-', '-', '-']


def test_the_document_has_the_counts_of_the_data(tmp_path):
    site, current, history = site_of(tmp_path)
    doc = build_research(EVENTS, history, META, current)
    assert doc['v'] == 1 and doc['archive'] == {'captures': 4, 'first': '2026-11-01', 'last': '2026-11-20'}
    assert [d['count'] for d in doc['trend']['days']] == [h['count'] for h in history] == [2, 3, 4, 4]
    # Sorted by count, then by code; the series are the counts on each capture day (notice 2 left the list: it is in the N series of the first three days, not in "now").
    assert [(c['code'], c['now']) for c in doc['categories']] == [('-', 1), ('C', 1), ('N', 1), ('Q', 1)]
    assert {c['code']: c['series'] for c in doc['categories']} == {'-': [0, 0, 0, 1], 'C': [0, 1, 1, 1], 'N': [2, 2, 2, 1], 'Q': [0, 0, 1, 1]}
    assert doc['groups'] == {'in_groups': 3, 'no_group': 1, 'count': 3, 'top_packages': 3, 'single': 3}
    assert doc['companies']['count'] == 3 and [(r['company'], r['listed']) for r in doc['companies']['top']] == [('Beta Oy', 2), ('Alfa Oy', 1), ('Gamma Oy', 1)]
    assert differences(json.loads(json.dumps(doc)), site) == []


def test_a_gap_longer_than_the_limit_is_a_gap_and_exactly_the_limit_is_not(tmp_path):
    site, current, history = site_of(tmp_path)
    doc = build_research(EVENTS, history, META, current)
    assert doc['trend']['gaps'] == [{'from': '2026-11-03', 'to': '2026-11-20', 'days': 17}]
    assert doc['trend']['run'] == {'first': '2026-11-20', 'last': '2026-11-20', 'days': 0, 'captures': 1}
    days = ['2026-11-01', '2026-11-15', '2026-11-30']      # exactly 14 days, then 15 days
    ev = [event('1', 'N', 'A', '2026-11-01', '2026-11-30')]
    meta = dict(META, snapshot_date='2026-11-30')
    doc = build_research(ev, history_of(ev, days), meta, ev)
    assert doc['trend']['gaps'] == [{'from': '2026-11-15', 'to': '2026-11-30', 'days': 15}]
    assert doc['trend']['run']['first'] == '2026-11-30' and doc['trend']['max_gap_days'] == MAX_GAP_DAYS == 14


def test_the_document_has_no_verdict_and_no_medicine_name(tmp_path):
    site, current, history = site_of(tmp_path)
    text = json.dumps(build_research(EVENTS, history, META, current))
    assert not re.search(r'\b(worsening|improving|worse|better|trend_verdict)\b', text)
    assert 'name' not in set(re.findall(r'"(\w+)":', text))


def test_denominators_only_when_the_counts_file_of_the_day_agrees(tmp_path):
    ev = [event(str(i), 'N', 'Alfa Oy', '2026-11-20', '2026-11-20') for i in range(3)] + [event('9', 'N', 'Beta Oy', '2026-11-20', '2026-11-20'), event('10', 'N', 'Gamma Oy', '2026-11-20', '2026-11-20')]
    rows = {'Alfa Oy': {'company': 'Alfa Oy', 'listed': 3, 'on_market': 40}, 'Beta Oy': {'company': 'Beta Oy', 'listed': 2, 'on_market': 9},
            'Gamma Oy': {'company': 'Gamma Oy', 'listed': 1, 'on_market': 0}}
    folder = counts_folder(tmp_path, list(rows.values()))
    top = {r['company']: r['register_total'] for r in now_parts(ev, read_company_counts('2026-11-20', folder))['companies']['top']}
    assert top == {'Alfa Oy': 40, 'Beta Oy': None, 'Gamma Oy': None}     # Beta: the counts say 2 listed, the list says 1; Gamma: a total below the listed count
    # No file for the day, a file of another day, a broken file, a missing company: no denominator at all.
    assert read_company_counts('2026-11-21', folder) == {}
    (folder / '2026-11-22.jsonl').write_text('{not json', encoding='utf-8')
    assert read_company_counts('2026-11-22', folder) == {} and read_company_counts('', folder) == {} and read_company_counts('../x', folder) == {}
    assert all(r['register_total'] is None for r in now_parts(ev, {})['companies']['top'])
    site, current, history = site_of(tmp_path, ev, ['2026-11-20'])
    assert build_research(ev, history, META, current)['counts_day'] is None
    assert build_research(ev, history, META, current, read_company_counts('2026-11-20', folder))['counts_day'] == '2026-11-20'


def test_publish_writes_one_file_and_the_guard_withholds_on_any_disagreement(tmp_path, capsys):
    site, current, history = site_of(tmp_path)
    assert publish_research(site, EVENTS, history, META, current, tmp_path / 'none') == []
    out = site / 'r' / 'summary.json'
    assert json.loads(out.read_text(encoding='utf-8'))['v'] == 1 and sorted(p.name for p in (site / 'r').iterdir()) == ['summary.json']
    # Each published file that disagrees with the document withholds it, and the old file is removed (never left from the day before).
    for name, change in (('summary.json', lambda d: dict(d, total=d['total'] + 1)), ('current.json', lambda d: dict(d, events=d['events'][:-1])),
                         ('current.json', lambda d: dict(d, snapshot_date='2026-11-19')), ('history.json', lambda d: dict(d, history=[dict(h, count=h['count'] + (h['date'] == '2026-11-02')) for h in d['history']]))):
        original = (site / name).read_text(encoding='utf-8')
        (site / name).write_text(json.dumps(change(json.loads(original))), encoding='utf-8')
        out.write_text('old', encoding='utf-8')
        assert publish_research(site, EVENTS, history, META, current, tmp_path / 'none') != [], name
        assert not out.exists(), name
        (site / name).write_text(original, encoding='utf-8')
    assert 'withheld' in capsys.readouterr().out
    assert publish_research(site, EVENTS, history, META, current, tmp_path / 'none') == [] and out.exists()


def test_a_category_that_differs_from_current_json_withholds(tmp_path):
    site, current, history = site_of(tmp_path)
    doc = json.loads(json.dumps(build_research(EVENTS, history, META, current)))
    assert differences(doc, site) == []
    wrong = json.loads(json.dumps(doc))
    wrong['categories'][0]['now'] += 1
    assert 'categories' in differences(wrong, site)
    wrong = json.loads(json.dumps(doc))
    wrong['companies']['top'][0]['register_total'] = 0
    assert 'denominator' in differences(wrong, site)
    wrong = json.loads(json.dumps(doc))
    wrong['groups']['no_group'] += 1
    assert 'groups' in differences(wrong, site)


def test_an_error_inside_the_module_never_fails_the_build(tmp_path, capsys):
    site, current, history = site_of(tmp_path)
    bad = [dict(h, count=h['count'] + 1) for h in history]       # day totals that the events cannot give
    assert publish_research(site, EVENTS, bad, META, current, tmp_path / 'none') == ['error']
    assert not (site / 'r' / 'summary.json').exists()
    assert publish_research(tmp_path / 'missing', EVENTS, history, META, current, tmp_path / 'none') == ['error']
    assert '::warning::Research page' in capsys.readouterr().out


def test_research_is_a_page_outside_the_menu_and_the_home_page_does_not_link_to_it():
    assert PAGES['research']['nav'] is None and PAGES['research']['file'] == 'research.html'
    out = render_pages(749)
    page = out['research.html']
    assert 'src="research.js"' in page and 'data-page="research"' in page and page.count('<h1') == 1 and 'aria-current' not in page
    assert 'research.html' not in out['index.html'] and 'research.html' not in out['trends.html'] and 'research.html' not in out['about.html']
    main = page[page.index('<main'):page.index('</main>')]
    assert 'research.html' not in out['professionals.html'] and 'href' not in main


# --- The words of the new strings, EN and FI, with real word boundaries.
BANNED_EN = [r'available', r'unavailable', r'availability', r'supply', r'supplied', r'in stock', r'out of stock', r'shortage ended', r'resolved', r'back on the market',
             r'safe', r'safer', r'substitute', r'worsening', r'improving', r'getting worse', r'getting better', r'worse', r'better', r'removed on', r'left the list on']
BANNED_FI = [r'saatavilla', r'saatavuus', r'varastossa', r'turvallinen', r'korvaava', r'parantunut', r'huonontunut', r'ratkennut', r'loppunut', r'paranemassa', r'pahenemassa', r'markkinoille']


def banned_in(text, words):
    return [w for w in words if re.search(rf'\b{w}\b', text, re.I)]


def new_lines(lang):
    i18n = (ROOT / 'site' / 'i18n.js').read_text(encoding='utf-8')
    en_part, fi_part = i18n.split('\n  fi: {', 1)
    part = en_part if lang == 'en' else fi_part
    lines = re.findall(r'^    ("?(?:rs[A-Za-z_-]*|title_research|desc_research)"?): (.+),\s*$', part, re.M)
    assert len(lines) == 49, len(lines)
    return lines


def test_the_new_strings_have_no_banned_word_in_english_or_finnish():
    for lang, words in (('en', BANNED_EN), ('fi', BANNED_FI)):
        for key, text in new_lines(lang):
            assert banned_in(text, words) == [], (lang, key, text)
    en, fi = dict(new_lines('en')), dict(new_lines('fi'))
    assert list(en) == list(fi) and all(fi.values())
    assert en['rsReview'] == '"Too few weeks of data to call a trend. Earliest useful review: about 1 Apr 2027."'
    assert en['rsNotListed'] == '"This does not show if the pharmacy has it."'


def test_the_word_scan_fails_on_available_and_worsening():
    assert banned_in('The medicine is available at your pharmacy.', BANNED_EN) == ['available']
    assert banned_in('Is it worsening?', BANNED_EN) == ['worsening']
    assert banned_in('It is back on the market. Not in stock. The shortage ended.', BANNED_EN) == ['in stock', 'shortage ended', 'back on the market']
    assert banned_in('Tämä lääke on saatavilla.', BANNED_FI) == ['saatavilla']
    assert banned_in('Packages found in the data. Safeguard.', BANNED_EN) == []     # a word boundary: "Safeguard" is not "safe"
    assert banned_in('Fimea lists 749 packages.', BANNED_EN) == []
