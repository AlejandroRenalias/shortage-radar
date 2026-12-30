"""The data of the daily briefing (scripts/briefing.py), its page and its texts."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import briefing
from briefing import build_briefing, day_pairs, differences, publish_briefing
from build import critical_events, end_date_changes, events
from changes import day_events, week_events
from pages import PAGES, render_pages

META = {'archive_start': '2026-12-01', 'snapshot_date': '2026-12-04', 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None}


def notice(vnr, end='2027-01-01', start='2026-11-01', notified='2026-10-20', company='Firma'):
    return {'NordicArticleNumber': vnr, 'Valid': 'K', 'UnavailableFrom': start, 'EndingDate': end, 'DateOfTheNotification': notified, 'Updated': notified, 'Company': company}


def captures(**days):
    """captures(d1=[...], d4=[...]): the captures of 1 and 4 December."""
    return [(f'2026-12-{int(name[1:]):02}', rows) for name, rows in days.items()]


def register_pack(vnr, market='1', **more):
    return dict({'vnr': vnr, 'old': set(), 'market': market, 'entry': '', 'exit': ''}, **more)


def made(snapshots, members=None, labels=None, products=None):
    """(the document, the events, the history), as build.py makes them; `labels` are the impact labels of the listed packages."""
    es, history = events(snapshots)
    for e in es:
        e.update(dict({'name': 'Tuote', 'strength': '5 mg', 'form': 'tabletti', 'substances': 'Testine', 'pack_label': {'en': '30 tablets', 'fi': '30 tablettia'}}, **(products or {}).get(e['NordicArticleNumber'], {})))
        if not e['removed_on']:
            e['impact'] = (labels or {}).get(e['NordicArticleNumber'], 'nogroup')
    known = {e['NordicArticleNumber']: e for e in es}
    critical = critical_events([*snapshots, snapshots[-1]], members or {}, known)
    meta = dict(META, archive_start=history[0]['date'], snapshot_date=history[-1]['date'])
    return build_briefing(es, history, snapshots, meta, critical, {}, end_date_changes), es, history


def numbers(doc, name):
    return [[r['vnr'] for r in d[name]] for d in doc['days']]


# ---- Which days
def test_the_days_are_the_captures_of_two_weeks_newest_first():
    snapshots = [(f'2026-12-{day:02}', [notice('000001')]) for day in (1, 5, 6, 7, 15, 20)]
    history = events(snapshots)[1]
    assert [(a['date'], b['date']) for a, b in day_pairs(history)] == [('2026-12-15', '2026-12-20'), ('2026-12-07', '2026-12-15'), ('2026-12-06', '2026-12-07')]


def test_nothing_older_than_a_long_gap_is_shown():
    far = [('2026-11-01', [notice('000001')]), ('2026-12-01', [notice('000002')])]
    assert day_pairs(events(far)[1]) == [] and day_pairs(events(far[:1])[1]) == []
    assert [b['date'] for _, b in day_pairs(events([*far, ('2026-12-02', [notice('000002')])])[1])] == ['2026-12-02']


# ---- New and left
def test_new_and_left_are_those_of_that_day_only():
    doc, es, _ = made(captures(d1=[notice('000001'), notice('000002')], d2=[notice('000002'), notice('000003')], d4=[notice('000002'), notice('000003'), notice('000001')]),
                      products={v: {'name': f'Tuote {v}'} for v in ('000001', '000002', '000003')})
    assert [d['date'] for d in doc['days']] == ['2026-12-04', '2026-12-02'] and [d['after'] for d in doc['days']] == ['2026-12-02', '2026-12-01']
    assert numbers(doc, 'new') == [['000001'], ['000003']] and numbers(doc, 'left') == [[], ['000001']]
    assert [(d['before'], d['listed']) for d in doc['days']] == [(2, 3), (2, 2)]


def test_the_days_of_a_week_are_the_events_of_the_week():
    snapshots = [('2026-12-01', [notice('000001')]), ('2026-12-05', [notice('000002')]), ('2026-12-08', [notice('000002'), notice('000003')])]
    es, history = events(snapshots)
    _, new, left = week_events(es, snapshots, history)
    days = [day_events(es, snapshots, a, b) for a, b in (('2026-12-01', '2026-12-05'), ('2026-12-05', '2026-12-08'))]
    assert [e for d in days for e in d[0]] == new and [e for d in days for e in d[1]] == left


def test_a_changed_notice_of_a_listed_package_is_not_new_and_has_not_left_or_moved():
    doc, _, _ = made(captures(d1=[notice('000001')], d2=[notice('000001', end='2027-06-01', notified='2026-12-02')]))
    assert all(doc['days'][0][name] == [] for name in ('new', 'moved', 'left', 'lost'))


def test_a_package_with_two_notices_is_one_package():
    two = [notice('000001'), notice('000001', notified='2026-11-20', end='2027-03-01')]
    doc, _, _ = made(captures(d1=[notice('000002')], d2=[notice('000002'), *two], d3=[notice('000002')]))
    assert [[r['packs'] for r in d['new']] for d in doc['days']] == [[], [1]] and [[r['packs'] for r in d['left']] for d in doc['days']] == [[1], []]


def test_the_dates_are_those_of_that_day_not_of_today():
    doc, _, _ = made(captures(d1=[notice('000009')], d2=[notice('000009'), notice('000001', start='2026-12-20', end='2027-01-10')], d3=[notice('000009'), notice('000001', start='2026-12-22', end='2027-02-10')],
                              d4=[notice('000009')]))
    newest, moved, first = doc['days']
    assert (first['new'][0]['start'], first['new'][0]['end']) == ('2026-12-20', '2027-01-10')
    assert [(r['was'], r['end'], r['days']) for r in moved['moved']] == [('2027-01-10', '2027-02-10', 31)]
    assert newest['left'][0]['end'] == '2027-02-10'


# ---- Rows
def test_packages_of_one_product_with_the_same_dates_share_a_row():
    listed = [notice('000001'), notice('000002'), notice('000003', end='2027-03-01'), notice('000004', company='Toinen'), notice('000005'), notice('000006')]
    doc, _, _ = made(captures(d1=[notice('000009')], d2=[notice('000009'), *listed]), products={'000005': {'strength': '10 mg'}, '000006': {'name': None}, '000009': {'name': None}})
    rows = doc['days'][0]['new']
    assert sum(r['packs'] for r in rows) == 6 and [(r['vnr'], r['packs'], r['pack'] is None) for r in rows if r['packs'] > 1] == [('000001', 2, True)]
    assert rows[0]['vnr'] == '000003' and [r['name'] for r in rows if r['vnr'] == '000006'] == ['']


def test_the_order_of_the_notices_does_not_change_the_rows():
    def shown(turn):
        kept, gone = [notice('000001'), notice('000002')], [notice('000003'), notice('000004')]
        moved, new = [notice('000001', end='2027-02-01'), notice('000002', end='2027-02-01')], [notice('000005'), notice('000006')]
        doc = made(captures(d3=turn(kept + gone), d4=turn(moved + new)))[0]
        return doc['days'], doc['month']
    assert shown(list) == shown(lambda rows: rows[::-1])
    assert [shown(list)[0][0][name][0]['vnr'] for name in ('new', 'moved', 'left')] == ['000005', '000001', '000003']


def test_moves_go_from_the_longest_delay_to_the_earliest_date():
    before = [notice('000001', end='2027-01-10'), notice('000002', end='2027-01-10'), notice('000003', end='2027-01-10')]
    after = [notice('000001', end='2027-01-01'), notice('000002', end='2027-01-15'), notice('000003', end='2027-04-10')]
    doc, _, _ = made(captures(d1=before, d2=after))
    assert [(r['vnr'], r['days']) for r in doc['days'][0]['moved']] == [('000003', 90), ('000002', 5), ('000001', -9)]


# ---- Groups without another package
MEMBERS = {'0100': [register_pack('000001'), register_pack('000002')]}


def test_a_group_that_loses_its_last_other_package_is_on_that_day():
    snapshots = captures(d1=[notice('000001')], d2=[notice('000001'), notice('000002')], d3=[notice('000001'), notice('000002')])
    doc, _, _ = made(snapshots, MEMBERS, {'000001': 'no_alternative', '000002': 'no_alternative'})
    assert numbers(doc, 'lost') == [[], ['000001']]
    assert doc['days'][1]['lost'] == [{'vnr': '000001', 'name': {'fi': 'Tuote', 'en': 'Testine'}, 'strength': '5 mg', 'form': 'tabletti', 'packs': 2}]


def test_the_newest_day_shows_a_group_before_the_next_capture_but_only_with_the_label_of_the_list():
    snapshots = captures(d1=[notice('000001')], d2=[notice('000001'), notice('000002')])
    assert critical_events(snapshots, MEMBERS, {}) == []
    assert numbers(made(snapshots, MEMBERS, {'000001': 'no_alternative', '000002': 'no_alternative'})[0], 'lost') == [['000001']]
    for other in ('substitute', 'unknown'):
        assert numbers(made(snapshots, MEMBERS, {'000001': 'no_alternative', '000002': other})[0], 'lost') == [[]], other


def test_a_group_that_was_back_in_the_next_capture_is_not_shown():
    snapshots = captures(d1=[notice('000001')], d2=[notice('000001'), notice('000002')], d3=[notice('000001')])
    assert numbers(made(snapshots, MEMBERS, {'000001': 'substitute'})[0], 'lost') == [[], []]


# ---- The two blocks of the newest day
def test_the_month_block_has_rows_with_the_date_that_the_page_shows():
    first = [notice(f'00000{i}', end='2026-12-31') for i in (1, 2, 3, 4)]
    now = [notice('000001', end='2026-12-31'), notice('000002', end='2027-01-31'), notice('000003', end='2027-12-31')]
    doc, _, _ = made([('2026-12-04', first), ('2026-12-18', now)])
    month = doc['month']
    assert (month['end'], month['from']) == ('2026-12-31', '2026-12-04') and [(r['vnr'], r['end'], r['days']) for r in month['later']] == [('000003', '2027-12-31', 365), ('000002', '2027-01-31', 31)]
    assert [(r['vnr'], r['on']) for r in month['left']] == [('000004', '2026-12-18')] and [r['vnr'] for r in month['same']] == ['000001'] and month['earlier'] == month['renewed'] == []
    assert made(captures(d1=[notice('000001')], d2=[notice('000001')]))[0]['month'] is None


# ---- The checks before the file is written
@pytest.fixture
def ready(tmp_path):
    snapshots = captures(d1=[notice('000001'), notice('000003')], d2=[notice('000001'), notice('000003')], d4=[notice('000001', end='2027-02-01'), notice('000002')])
    _, es, history = made(snapshots, MEMBERS, {'000001': 'no_alternative', '000002': 'no_alternative'})
    known = {e['NordicArticleNumber']: e for e in es}
    critical = critical_events([*snapshots, snapshots[-1]], MEMBERS, known)

    def publish(current=None, meta=META, es=es, critical=critical):
        listed = [{'NordicArticleNumber': v, 'impact': 'no_alternative'} for v in ('000001', '000002')] if current is None else current
        (tmp_path / 'current.json').write_text(json.dumps(dict(META, events=listed)), encoding='utf-8')
        return publish_briefing(tmp_path, es, history, snapshots, meta, critical, None, end_date_changes)
    publish.out = tmp_path / 'briefing.json'
    return publish


def test_the_file_is_written_when_it_agrees_with_the_published_list(ready, tmp_path, capsys):
    assert ready() == []
    doc = json.loads(ready.out.read_text(encoding='utf-8'))
    assert [d['date'] for d in doc['days']] == ['2026-12-04', '2026-12-02'] and not list(tmp_path.glob('*.tmp'))
    assert 'without Finnish substance names' in capsys.readouterr().out
    newest, older = doc['days']
    row = newest['new'][0]
    for days, why in (([], 'empty'), ([older], 'newest'), ([dict(newest, new=[])], 'counts'), ([dict(newest, new=[dict(row, vnr='000009')])], 'listed'), ([dict(newest, left=[dict(newest['left'][0], vnr='000001')])], 'listed'),
                      ([dict(newest, lost=[dict(newest['lost'][0], vnr='000009')])], 'lost'), ([newest, dict(older, date='2026-12-03')], 'days')):
        assert why in differences({**doc, 'days': days}, tmp_path), why
    month = {'end': '2026-12-31', 'from': '2026-12-01', **{name: [] for name in ('same', 'later', 'earlier', 'renewed', 'left')}}
    for extra, why in (({'month': dict(month, same=[row])}, []), ({'month': dict(month, left=[row])}, ['month']), ({'month': dict(month, later=[dict(row, vnr='000009')])}, ['month']),
                       ({'leaving': {'ahead': [{'end': None}], 'past': []}}, []), ({'leaving': {'ahead': [], 'past': [{'end': '2029-01-01'}]}}, ['leaving'])):
        assert differences({**doc, **extra}, tmp_path) == why


@pytest.mark.parametrize('current, why', [([{'NordicArticleNumber': '000001', 'impact': 'no_alternative'}], 'newest'),
                                          ([{'NordicArticleNumber': '000001', 'impact': 'substitute'}, {'NordicArticleNumber': '000002', 'impact': 'substitute'}], 'lost')])
def test_a_difference_from_the_published_list_withholds_the_file(ready, capsys, current, why):
    ready.out.write_text('old')
    assert why in ready(current) and not ready.out.exists()
    assert f'::warning::Daily briefing withheld (' in capsys.readouterr().out


def test_an_error_or_a_difference_in_a_block_of_the_newest_day_leaves_out_the_block_only(ready, capsys, monkeypatch):
    monkeypatch.setattr('briefing.month_end', lambda *_: 1 / 0)
    assert ready() == [] and json.loads(ready.out.read_text(encoding='utf-8'))['month'] is None
    assert 'Daily briefing without month: ZeroDivisionError' in capsys.readouterr().out
    row = {'vnr': '000001', 'end': '2029-01-01'}
    monkeypatch.setattr('briefing.month_end', lambda *_: None)
    monkeypatch.setattr('briefing.month_rows', lambda _: {'end': '2026-12-31', 'from': '2026-12-01', **{name: [row] if name == 'left' else [] for name in ('same', 'later', 'earlier', 'renewed', 'left')}})
    assert ready() == [] and json.loads(ready.out.read_text(encoding='utf-8'))['month'] is None
    assert 'Daily briefing without month: it differs from the list' in capsys.readouterr().out


def test_another_build_or_an_error_withholds_the_file_and_never_stops_the_build(ready, capsys):
    assert ready(meta=dict(META, generated_at='y')) == ['meta'] and not ready.out.exists()
    assert ready(es=[{}]) == ['error'] and not ready.out.exists()
    assert 'Daily briefing error: KeyError' in capsys.readouterr().out


def test_the_built_file_agrees_with_the_other_files_of_the_build():
    site = ROOT / 'site'
    if not (site / 'briefing.json').exists() or not (site / 'data.json').exists():
        pytest.skip('no build')
    doc, data = (json.loads((site / name).read_text(encoding='utf-8')) for name in ('briefing.json', 'data.json'))
    if doc['generated_at'] != data['generated_at']:
        pytest.skip('files of two builds')
    assert differences(doc, site) == []
    counts = {h['date']: h['count'] for h in data['history']}
    assert all(counts[d['date']] == d['listed'] and counts[d['after']] == d['before'] for d in doc['days'])
    # The packages of the month's last day are those that had it on the first capture of the month.
    if doc['month']:
        events = {(e['NordicArticleNumber'], c['date']) for e in data['events'] for c in e['end_changes'] if c['seen'] <= doc['month']['from']}
        assert all((r['vnr'], doc['month']['end']) in events for name in ('same', 'later', 'earlier', 'left') for r in doc['month'][name])
    # A package listed under an old number has its number of now in the row.
    listed = {e[key] for e in data['events'] if not e['removed_on'] for key in ('NordicArticleNumber', 'current_vnr') if key in e}
    assert not doc['leaving'] or all(r['vnr'] in listed for r in doc['leaving']['ahead'] if r['end'])
    # The older days have the groups of the Trends page, the same number for each day.
    trends = [c['date'] for c in data['newly_critical']]
    assert all(len(d['lost']) == trends.count(d['date']) for d in doc['days'][1:])


# ---- Page and words
def test_the_briefing_is_in_the_menu_and_two_pages_link_to_it():
    assert PAGES['briefing']['nav'] == 'navBriefing'
    out = render_pages(749)
    page = out['briefing.html']
    assert 'src="assets/research.' in page and 'src="assets/briefing.' in page and page.index('assets/research.') < page.index('assets/briefing.')
    assert 'data-page="briefing"' in page and page.count('<h1') == 1 and '<noscript>' in page
    assert all(f'<button type="button" id="{key}" aria-label="{label}"' in page for key, label in (('bf-prev', 'The day before'), ('bf-next', 'The day after')))
    linked = {name for name, html in out.items() if 'href="briefing.html"' in html[html.index('<main'):html.index('</main>')]}
    assert linked == {'trends.html', 'professionals.html'}


def strings(lang):
    part = (ROOT / 'site/i18n.js').read_text(encoding='utf-8').split('\n  fi: {', 1)[lang == 'fi']
    return dict(re.findall(r'^    (bf[A-Za-z_]+): (.+),\s*$', part, re.M))


def test_both_languages_have_the_same_strings_and_the_safety_sentences():
    en, fi = strings('en'), strings('fi')
    assert list(en) == list(fi) and len(en) > 20
    assert 'does not show that supply returned' in en['bfSafety'] and 'does not show pharmacy stock' in en['bfSafety'] and 'does not mean that there is no treatment' in en['bfLostNote']
    assert 'ei osoita, että saatavuus on palautunut' in fi['bfSafety'] and 'ei näytä apteekkien varastoja' in fi['bfSafety'] and 'ei tarkoita, ettei hoitoa ole' in fi['bfLostNote']
    assert 'in the data' in en['bfLost'] and 'Aineistosta' in fi['bfLost']
    # That another package takes the place of one that leaves is not known, so it is not said.
    assert 'replace' not in en['bfLeavingNote'] and 'korvata' not in fi['bfLeavingNote'] and 'ask your pharmacist' in en['bfLeavingNote'] and 'kysy apteekista' in fi['bfLeavingNote'] and 'does not mean that there is no treatment' in en['bfHowLeaving'] and 'can still be short' in en['bfHowMonth']
    page = render_pages(749)['briefing.html']
    shown = [key for key in en if f'data-i18n="{key}"' in page]
    assert shown == ['bfTitle', 'bfSafety', 'bfUnavailable', 'bfQuiet', 'bfHowDays', 'bfHowMoved', 'bfHowLost', 'bfHowMonth', 'bfHowLeaving'] and all(en[key].strip('"') in page for key in shown)
