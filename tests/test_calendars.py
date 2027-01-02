"""The calendar files of the packages (scripts/calendars.py)."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import calendars
from calendars import TEXTS, calendar, fold, publish_calendars, standing_notice

DAY, BUILT = '2026-12-21', '2026-12-21T07:30:05.123456+02:00'


def notice(vnr='000001', **change):
    return dict({'NordicArticleNumber': vnr, 'Valid': 'K', 'name': 'Ketipinor', 'strength': '2.5 mg', 'pack': '100', 'pack_label': {'en': '100 tablets', 'fi': '100 tablettia'},
                 'UnavailableFrom': '2026-11-01', 'EndingDate': '2027-01-31', 'DateOfTheNotification': '2026-10-30', 'Company': 'A', 'removed_on': None, 'last_seen': DAY}, **change)


def read(text):
    """[{property: value}] of the calendar and of each event, unfolded and unescaped."""
    assert text.endswith('\r\n') and '\n' not in text.replace('\r\n', '')
    parts, now = [{}], 0
    for line in text.replace('\r\n ', '').split('\r\n')[:-1]:
        key, value = line.split(':', 1)
        if line == 'BEGIN:VEVENT':
            parts.append({})
            now = len(parts) - 1
        elif line == 'END:VEVENT':
            now = 0
        else:
            assert key not in parts[now] or key in ('BEGIN', 'END'), key
            parts[now][key] = re.sub(r'\\(.)', lambda m: '\n' if m[1] == 'n' else m[1], value)
    return parts


def test_a_package_on_the_list_has_its_start_and_its_estimated_end():
    head, start, end = read(calendar('000001', notice(), DAY, 'en', BUILT))
    assert head['X-WR-CALNAME'] == head['NAME'] == 'Shortage: Ketipinor 2.5 mg, 100 tablets' and 'does not show pharmacy stock' in head['X-WR-CALDESC']
    assert (start['UID'], start['DTSTART;VALUE=DATE'], start['DTEND;VALUE=DATE']) == ('000001-start@shortage-radar.pages.dev', '20261101', '20261102')
    assert (end['UID'], end['DTSTART;VALUE=DATE'], end['DTEND;VALUE=DATE']) == ('000001-end@shortage-radar.pages.dev', '20270131', '20270201')
    assert end['SUMMARY'] == 'Company’s estimated end of shortage: Ketipinor 2.5 mg, 100 tablets'
    assert 'it can change. It does not mean that a pharmacy has the package on this day. Ask your pharmacy.' in end['DESCRIPTION']
    assert 'From Fimea’s list of 21 Dec 2026.' in end['DESCRIPTION'] and end['URL'].endswith('/medicine.html?vnr=000001') and end['TRANSP'] == 'TRANSPARENT'
    fi = read(calendar('000001', notice(), DAY, 'fi', BUILT))
    assert fi[2]['SUMMARY'] == 'Yrityksen arvio häiriön päättymisestä: Ketipinor 2,5 mg, 100 tablettia' and 'Fimean listalta 21.12.2026' in fi[2]['DESCRIPTION']


def test_the_day_moves_and_keeps_its_identity():
    one, two = (read(calendar('000001', notice(EndingDate=d), DAY, 'en', BUILT))[2] for d in ('2027-01-31', '2027-03-01'))
    assert one['UID'] == two['UID'] and one['DTSTART;VALUE=DATE'] != two['DTSTART;VALUE=DATE']


def test_a_second_list_of_the_day_is_a_newer_revision():
    first, second = (read(calendar('000001', notice(), DAY, 'en', built)) for built in (BUILT, '2026-12-21T14:00:00+00:00'))
    assert [(e['DTSTAMP'], e['LAST-MODIFIED']) for e in first[1:]] == [('20261221T053005Z',) * 2] * 2 and second[1]['DTSTAMP'] == '20261221T140000Z'
    # A calendar to read is not a scheduling message: with a METHOD every event would need an organizer.
    assert 'METHOD' not in first[0] and 'ORGANIZER' not in first[1]


def test_a_date_that_is_missing_or_unreadable_gives_no_day():
    for bad in ('', None, '2027-02-30', 'soon'):
        assert [e['UID'].split('@')[0] for e in read(calendar('000001', notice(EndingDate=bad), DAY, 'en', BUILT))[1:]] == ['000001-start']


def test_an_estimate_that_has_passed_says_that_the_package_was_still_listed():
    end = read(calendar('000001', notice(EndingDate='2026-12-20'), DAY, 'en', BUILT))[2]
    assert end['DESCRIPTION'].startswith('This day has passed, and the package was still on the list on 21 Dec 2026.')
    assert 'can change' in read(calendar('000001', notice(EndingDate=DAY), DAY, 'en', BUILT))[2]['DESCRIPTION']


def test_a_package_that_leaves_the_market_first_has_that_day_and_no_end_of_the_shortage():
    def of(lang='en', day=DAY, **change):
        return read(calendar('000001', notice(**{'market_exit': '2027-01-15', 'market_left': False, **change}), day, lang, BUILT))[1:]
    start, leaves = of()
    assert (leaves['UID'], leaves['DTSTART;VALUE=DATE'], leaves['SUMMARY']) == ('000001-exit@shortage-radar.pages.dev', '20270115', 'Day of leaving the market: Ketipinor 2.5 mg, 100 tablets')
    assert leaves['DESCRIPTION'].startswith('The day this package leaves the market, by Fimea’s register. A later estimated end does not mean that the package comes back. Company’s estimated end: 31 Jan 2027. The estimate can change. Ask your pharmacy.')
    assert of('fi')[1]['SUMMARY'].startswith('Poistumispäivä kaupasta: ') and 'Yrityksen arvioima päättyminen: 31.1.2027.' in of('fi')[1]['DESCRIPTION']
    # The day has passed: it is not told as if the package has left until the register says so.
    assert of(day='2027-01-16')[1]['DESCRIPTION'].startswith('This is the day in Fimea’s register. The data does not confirm yet')
    assert of(day='2027-01-16', market_left=True)[1]['DESCRIPTION'].startswith('The day this package left the market')
    # The end is the last day on the market, or there is none: nothing is said of a later end.
    for end in ('2027-01-14', '', None, '2027-02-30', 'soon'):
        (only,) = [e for e in of(EndingDate=end) if '-start@' not in e['UID']]
        assert '-exit@' in only['UID'] and 'estimated end' not in only['DESCRIPTION']
    # It stays on the market after the estimate: the estimate is the day, as before.
    assert [e['UID'].split('@')[0] for e in of(market_exit='2027-02-02')] == ['000001-start', '000001-end']


def test_a_package_that_left_has_only_that_day_and_no_promise():
    gone = notice(removed_on='2026-12-05', last_seen='2026-12-04')
    parts = read(calendar('000001', gone, DAY, 'en', BUILT))
    assert len(parts) == 2 and parts[1]['UID'].startswith('000001-left@') and parts[1]['DTSTART;VALUE=DATE'] == '20261205'
    assert 'This does not mean that a pharmacy has it. Ask your pharmacy.' in parts[1]['DESCRIPTION']
    late = read(calendar('000001', dict(gone, removed_after_gap=True), DAY, 'en', BUILT))[1]['DESCRIPTION']
    assert late.startswith('The package left the list after 4 Dec 2026 and by this day.')


def test_the_notice_is_the_one_of_the_medicine_page():
    old, first, second = notice(removed_on='2026-12-01'), notice(Valid='K', DateOfTheNotification='2026-10-01'), notice(Valid='E', DateOfTheNotification='2026-12-01')
    assert standing_notice([old, second, first]) is first
    a, b = notice(removed_on='2026-12-01', last_seen='2026-11-30'), notice(removed_on='2026-10-01', last_seen='2026-09-30')
    assert standing_notice([b, a]) is a


def test_the_day_of_the_list_and_of_the_last_check_are_told_apart():
    """The list keeps its day while Fimea has no new one, so only the day of the check can tell that the calendar stopped."""
    said = lambda lang, checked: read(calendar('000001', notice(), DAY, lang, BUILT, checked))[1]['DESCRIPTION'].split('\n')[2]
    assert said('en', '2026-12-28') == ('From Fimea’s list of 21 Dec 2026. Shortage Radar last checked for a new list on 28 Dec 2026. '
                                        'If that check was more than a week ago, these dates may be out of date.')
    assert said('fi', '2026-12-28') == ('Tiedot ovat Fimean listalta 21.12.2026. Saatavuustutka tarkisti viimeksi 28.12.2026, onko uutta listaa. '
                                        'Jos tarkistuksesta on yli viikko, nämä päivät voivat olla vanhentuneita.')
    # Without the day of the check, or with one before the list, an old list has two possible reasons.
    for checked in (None, '', '2026-12-20', 'soon'):
        assert said('en', checked) == 'From Fimea’s list of 21 Dec 2026. If this date is old, Fimea may not have a newer list, or your calendar may have stopped updating.'
        assert said('fi', checked) == 'Tiedot ovat Fimean listalta 21.12.2026. Jos päivä on vanha, Fimealla ei ehkä ole uudempaa listaa tai kalenterisi ei ehkä enää päivity.'
    assert '28 Dec 2026' in said('en', '2026-12-28') and said('en', DAY).count('21 Dec 2026') == 2


def test_the_day_of_the_check_changes_nothing_else(tmp_path):
    one, two = (read(calendar('000001', notice(), DAY, 'en', BUILT, checked)) for checked in ('2026-12-28', '2026-12-29'))
    assert [dict(e, DESCRIPTION='') for e in one[1:]] == [dict(e, DESCRIPTION='') for e in two[1:]] and one[0] == two[0]
    site = shards(tmp_path, [notice()])
    publish_calendars(site, {'generated_at': BUILT, 'last_checked': '2026-12-28'})
    assert '28 Dec 2026' in read((site / 'c/en/000001.ics').read_bytes().decode('utf-8'))[1]['DESCRIPTION']


def test_lines_are_folded_by_bytes_and_text_cannot_break_out():
    line = 'SUMMARY:' + 'ä€x' * 60
    folded = fold(line)
    assert all(len(part.encode('utf-8')) <= 75 for part in folded.split('\r\n')) and folded.replace('\r\n ', '') == line
    evil = read(calendar('000001', notice(name='A;B,C\\D\nEND:VEVENT'), DAY, 'en', BUILT))
    assert len(evil) == 3 and evil[1]['SUMMARY'].startswith('Reported start of shortage: A;B,C\\D\nEND:VEVENT')


def test_no_text_says_available_or_loses_a_language():
    assert list(TEXTS['en']) == list(TEXTS['fi']) and not any(re.search(r'\bavailable\b', t) for t in TEXTS['en'].values())
    assert not any('saatavilla' in t for t in TEXTS['fi'].values())


def shards(tmp_path, events, built=BUILT, day=DAY):
    (tmp_path / 'p').mkdir(exist_ok=True)
    for n in range(100):
        (tmp_path / f'p/{n:02}.json').write_text(json.dumps({'generated_at': built, 'snapshot_date': day, 'events': events if n == 1 else []}), encoding='utf-8')
    return tmp_path


def test_every_number_of_a_package_has_a_file_in_both_languages(tmp_path):
    site = shards(tmp_path, [notice('000009', package_vnr='000001', package_aliases=['000009', '000008']), notice('12')])
    (site / 'c/fi').mkdir(parents=True)
    (site / 'c/fi/777777.ics').write_text('old', encoding='utf-8')
    assert publish_calendars(site, {'generated_at': BUILT}) == 6
    assert sorted(p.relative_to(site / 'c').as_posix() for p in site.glob('c/*/*')) == [f'{lang}/00000{n}.ics' for lang in ('en', 'fi') for n in (1, 8, 9)]
    # An address keeps the number that it was subscribed with.
    assert 'UID:000008-end@' in (site / 'c/en/000008.ics').read_text(encoding='utf-8')


def test_an_error_leaves_no_file_and_never_stops_the_build(tmp_path, capsys, monkeypatch):
    site = shards(tmp_path, [notice()])
    assert publish_calendars(site, {'generated_at': BUILT}) == 2
    assert publish_calendars(site, {'generated_at': 'another build'}) == 0 and not list(site.glob('c/*/*.ics'))
    assert publish_calendars(site, {'generated_at': BUILT}) == 2
    # Without one of the files the packages of it would have no calendar, and nothing would say so.
    (site / 'p/57.json').rename(site / 'kept.json')
    assert publish_calendars(site, {'generated_at': BUILT}) == 0 and not list(site.glob('c/*/*.ics'))
    (site / 'kept.json').rename(site / 'p/57.json')
    assert publish_calendars(site, {'generated_at': BUILT}) == 2
    monkeypatch.setattr(calendars, 'calendar', lambda *a: 1 / 0)
    assert publish_calendars(site, {'generated_at': BUILT}) == 0 and not list(site.glob('c/*/*.ics'))
    assert publish_calendars(tmp_path / 'nothing', {'generated_at': BUILT}) == 0
    assert capsys.readouterr().out.count('::warning::Calendars not built') == 4


def test_the_built_files_cover_every_package_of_the_medicine_page():
    site = ROOT / 'site'
    if not (site / 'c/en').is_dir():
        pytest.skip('no build')
    for path in (site / 'p').glob('*.json'):
        for e in json.loads(path.read_text(encoding='utf-8'))['events']:
            for lang in ('en', 'fi'):
                assert (site / f"c/{lang}/{e.get('package_vnr', e['NordicArticleNumber'])}.ics").exists(), e['NordicArticleNumber']
