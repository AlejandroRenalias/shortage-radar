"""The rules of checks/loading.py find a page that is wrong when a file does not arrive as it should, and nothing on a page that says so."""
import asyncio
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'checks'))
import loading

GOOD = ['Shortages', 'Burana 400 mg', 'Not a stock check.', '768 packages on 26 Dec 2026', 'Earlier: 1,146 packages', 'About']


def visit(lines, **more):
    return {'lines': lines, 'typed': [], 'expected': [], 'errors': [], 'saved': {}, 'soon': [], 'again': [], 'asked': False, 'medicines': {}, **more}


def rules(lines, kind='missing', file='current.json', good=GOOD, **more):
    return {rule for rule, *_ in loading.judge(visit(good), visit(lines, **more), loading.Fault(kind, file, (404, '', '')))}


@pytest.mark.parametrize('lines, rule', [
    (GOOD, None),
    ([x.replace('768', '701').replace('26 Dec', '3 Jan') for x in GOOD], None),  # a list of another day
    (['Shortages', 'The list did not load. Try again.', 'About'], None),
    (['Listat', 'Lista ei latautunut.', 'Tietoa'], None),
    (['Shortages', 'About'], 'silent'),
    ([*GOOD, 'We did not find this name.'], 'false-absence'),
    ([*GOOD, 'Not on Fimea’s list now.'], 'false-absence'),
    ([*GOOD, 'Ei ole nyt Fimean listalla.'], 'false-absence'),
    ([*GOOD, 'Not on Fimea’s list now. We cannot show the rest.'], None),
    ([*GOOD, 'Ei ole nyt Fimean listalla. Loppua ei voi nyt näyttää.'], None),
    ([*GOOD, 'Ei ole nyt Fimean listalla. Ei voida päätellä, oliko ilmoitus aikaisemmin.'], 'false-absence'),
    # The sentence of the safety rules behind a claim does not say that something did not load.
    ([*GOOD, 'Not on Fimea’s list now. This does not show if the pharmacy has it.'], 'false-absence'),
    ([*GOOD, 'Ei Fimean listalla nyt. Tämä ei kerro, onko sitä apteekissa.'], 'false-absence'),
    ([*GOOD, 'Ei Fimean saatavuushäiriölistalla 27.12.2026.'], 'false-absence'),
    ([*GOOD, '0 packages'], 'false-absence'),
    ([*GOOD, 'We did not find this name. Earlier lists did not load.'], None),
    ([*GOOD, 'NaN days'], 'not-a-value'), ([*GOOD, 'undefined'], 'not-a-value'),
    ([*GOOD, 'Loading the list'], 'still-loading'), ([*GOOD, 'Ladataan listaa'], 'still-loading'),
])
def test_what_a_page_says_without_a_file(lines, rule):
    assert rules(lines) == ({rule} if rule else set())


def test_a_claim_that_the_page_also_makes_when_all_is_well_is_not_a_finding():
    assert not rules([*GOOD, 'No match here.'], good=[*GOOD, 'No match for this name.'])


def test_a_message_does_not_excuse_a_claim_when_only_one_file_came():
    lines = [*GOOD, 'We did not find this number.', 'Name search is not available right now.']
    assert not rules(lines) and rules(lines, kind='dropped') == {'false-absence'}


def test_the_other_rules_of_a_visit():
    assert rules(GOOD, errors=['x is not defined']) == {'script-error'} and not rules(GOOD, file='assets/a.0123456789.js', errors=['x is not defined'])
    assert rules(GOOD, expected=['Burana 400'], typed=['']) == {'typed-text'} and not rules(GOOD, expected=['Burana 400'], typed=['Burana 400', ''])
    assert rules(GOOD[:-1], kind='slow') == {'slow-differs'}
    assert rules(GOOD[:-1], kind='slow', file='assets/a.0123456789.js', errors=['x is not defined']) == {'slow-differs', 'script-error'}


def test_the_answer_to_a_search():
    def answer(kind, medicines=(), lines=GOOD, asked=True, of_all=('medicine.html?vnr=1', 'medicine.html?vnr=2'), name='Ibumax', **more):
        good = visit([*GOOD, 'Panadol Extra'], asked=asked, medicines=dict.fromkeys(of_all, 'Panadol Extra'))
        return {rule for rule, *_ in loading.judge(good, visit([*lines, 'Panadol Extra'], asked=asked, medicines=dict.fromkeys(medicines, name), **more), loading.Fault(kind, 'words.json'))}
    more = ['medicine.html?vnr=1', 'medicine.html?vnr=3']
    assert answer('without names', more) == {'adds-a-medicine'} and not answer('without names', more[:1]) and not answer('without names', more, asked=False) and not answer('older', more)
    assert not answer('missing', more, lines=['Shortages', 'The list did not load.', 'About'])
    # Another form of answer: it links the packages, and the whole one only names the medicine.
    assert not answer('missing', ['medicine.html?vnr=3'], of_all=(), name='Panadol Extra 500 mg') and answer('missing', ['medicine.html?vnr=3'], of_all=()) == {'adds-a-medicine'}
    # An answer that changes when the file comes, with and without a word about loading. A word about loading that stays belongs to something else.
    assert answer('slow', lines=[*GOOD, 'Loading the news'], soon=['14 packages', 'Loading the news']) >= {'answers-too-soon'}
    assert not answer('slow', soon=['14 packages. Loading the list…', 'Shortages'])   # the word stands behind a count that can be a part of the answer
    assert answer('slow', soon=['14 packages', 'Shortages']) == {'answers-too-soon'} and not answer('slow', soon=['14 packages', 'Loading more']) and not answer('slow', soon=GOOD[:2])
    assert answer('slow', again=['768 packages']) == {'announced-again'} and not answer('missing', again=['768 packages'])


def test_a_word_for_an_illness_comes_from_the_data(tmp_path, capsys):
    def words(medicines, *groups, **more):
        groups = [{'fi_words': fi, 'en_words': en, 'rows': rows} for fi, en, rows in groups]
        (tmp_path / 'words.json').write_text(json.dumps({'medicines': [[code] for code in medicines], 'groups': groups, 'names': {}, **more}), encoding='utf-8')
        return loading.everyday_words(tmp_path)

    (tmp_path / 'current.json').write_text(json.dumps({'events': [{'name': 'Achesol', 'atc': 'A1'}, {'name': 'Other', 'atc': 'A2'}, {'atc': 'A1'}]}), encoding='utf-8')
    assert words(['A1', 'A2', 'A3'], (['suu'], ['mouth'], [0, 2]), (['särky'], ['pain', 'aches'], [0, 1, 2])) == ['aches', 'särky'] and '::warning::' in capsys.readouterr().out
    # The two groups of which most listed medicines have an exception come along (A3 is not listed): there the answer is most likely another one without `names`.
    groups = [(['särky'], ['aches'], [0, 3, 3, 3]), (['silmä'], ['eye'], [0, 1, 2, 2]), (['suu', 'suun'], ['mouth'], [0, 1, 1, 1]), (['iho'], ['skin'], [0, 1, 1])]
    assert words(['A1', 'A2', 'A3', 'A2'], *groups, names={'1': [['Other'], []], '2': [['Third'], []]}) == ['aches', 'särky', 'suu', 'iho'] and '::warning::' not in capsys.readouterr().out
    with pytest.raises(loading.known.Unreadable, match='no part `names`'):
        (tmp_path / 'words.json').write_text((tmp_path / 'words.json').read_text(encoding='utf-8').replace('"names"', '"products"'), encoding='utf-8')
        loading.everyday_words(tmp_path)
    with pytest.raises(loading.known.Unreadable, match='no word leads'):
        words([], (['särky'], ['pain'], []))
    (tmp_path / 'words.json').unlink()
    with pytest.raises(loading.known.Unreadable, match='no script asks for it'):
        loading.everyday_words(tmp_path)
    (tmp_path / 'assets').mkdir()
    (tmp_path / 'assets/words.0123456789.js').write_text("fetch('words.json')", encoding='utf-8')
    assert loading.everyday_words(tmp_path) == [] and '::warning::' in capsys.readouterr().out


@pytest.mark.parametrize('kind, path, applies', [('missing', 'a.json', True), ('missing', 'b.json', False), ('dropped', 'a.json', False), ('dropped', 'p/01.json', True), ('dropped', 'assets/a.js', False)])
def test_the_files_that_a_fault_is_about(kind, path, applies):
    assert loading.Fault(kind, 'a.json').applies('http://127.0.0.1/', f'http://127.0.0.1/{path}') is applies


def older(now, missing=('Shortages', 'Earlier lists did not load.', *GOOD[1:4], 'About'), saved=None, data=('current.json', 'removed.json'), whole=GOOD):
    good = visit(list(whole))
    return {rule for rule, *_ in loading.judge_older(good, visit(GOOD, saved={'follow': 'new'}), visit(now, saved=saved or {'follow': 'new'}), missing and visit(list(missing)), list(data))}


def test_a_file_of_an_older_build():
    assert not older(GOOD)
    mixed = [*GOOD[:4], 'Earlier: Aspirin', 'About']
    assert older(mixed) == {'mixed-builds'} and not older(mixed, data=['current.json'])
    assert not older(['Shortages', 'Earlier lists did not load.', *GOOD[1:4], 'About'])  # the same as without the file
    assert older(GOOD, saved={'follow': 'old'}) == {'older-is-saved'} and older(mixed, missing=None, saved={'follow': 'old'}) == {'older-is-saved'}
    # A line for a screen reader, which is there on a slow machine only, does not tell two builds apart. Every other sentence does.
    without = ['Shortages', 'Earlier lists are not shown.', *GOOD[1:4], 'About']
    for spoken in loading.SPOKEN:
        assert not older([*without, spoken], missing=without) and not older(without, missing=[*without, spoken]) and not older([*GOOD, spoken])
        assert not older(GOOD, whole=[*GOOD, spoken]) and older(mixed, whole=[*GOOD, spoken]) == {'mixed-builds'}
        assert older([*mixed, spoken]) == {'mixed-builds'}
        # Nor does it make a small file, of which half of the page is, the main one.
        assert older(['Current notice', 'Stale history', spoken], missing=['Current notice'], whole=['Current notice', 'Fresh history', spoken]) == {'mixed-builds'}
    script = (loading.ROOT / 'site/i18n.js').read_text(encoding='utf-8')
    assert re.findall(r'ptLoaded: "([^"]*)"', script) == list(loading.SPOKEN)


# ---- In a browser: a small page with one data file
PAGE = '''<!doctype html><html lang="en"><head><title>A page</title></head><body><main><input id="q"><p id="a">Loading</p><p id="b"></p></main><script>
const show = () => fetch('current.json').then(r => r.json()).then(d => { RIGHT }, () => { WRONG });
show().finally(() => document.documentElement.dataset.appReady = 'true');
</script></body></html>'''
SHOWS = "a.textContent = d.events.length + ' packages'; b.textContent = d.names.join('. ') + '.';"


@pytest.mark.parametrize('right, wrong, found', [
    (SHOWS, "a.textContent = 'The list did not load.'", {}),
    (SHOWS, "a.textContent = '0 packages'", {'missing': {'false-absence', 'silent'}}),
    (SHOWS, "a.textContent = ''", {'missing': {'silent'}}),
    (SHOWS, '', {'missing': {'still-loading', 'silent'}}),
    (SHOWS + "q.value = '';", "a.textContent = 'The list did not load.'", {'slow': {'typed-text'}}),
    (SHOWS + "b.textContent += (q.value ? ' You typed.' : '')", "a.textContent = 'The list did not load.'", {'slow': {'slow-differs'}}),
])
def test_a_page_in_a_browser(tmp_path, right, wrong, found):
    if os.environ.get('REQUIRE_BROWSER'):
        from playwright import async_api
    else:
        async_api = pytest.importorskip('playwright.async_api')
    (tmp_path / 'index.html').write_text(PAGE.replace('RIGHT', right).replace('WRONG', wrong), encoding='utf-8')
    (tmp_path / 'current.json').write_text(json.dumps({'events': [1, 2, 3], 'names': ['Burana', 'Panadol', 'Aspirin']}), encoding='utf-8')

    async def run():
        async with async_api.async_playwright() as playwright:
            browser, server = await playwright.chromium.launch(), loading.check_pages.serve(tmp_path)
            try:
                visitor = loading.Browser(browser, f'http://127.0.0.1:{server.server_port}/', datetime(2026, 12, 27, 12, tzinfo=timezone.utc))
                good, out = await visitor.visit('index.html', 'en', {}), {}
                assert '3 packages' in good['lines'] and 'current.json' in good['files'] and good['typed'] == [loading.PROBE] == good['expected'] or 'q.value = ' in right
                for fault in (loading.Fault('missing', 'current.json', (404, 'text/html', 'x')), loading.Fault('slow', 'current.json')):
                    bad = {rule for rule, *_ in loading.judge(good, await visitor.visit('index.html', 'en', {}, [fault]), fault)}
                    out |= {fault.kind: bad} if bad else {}
                return out
            finally:
                server.shutdown()
                await browser.close()
    assert asyncio.run(run()) == found


LATE = '''<!doctype html><html lang="en"><head><title>A page</title></head><body><main><input id="q"><p id="a" aria-live="polite"></p></main><footer>About</footer><script src="a.js"></script></body></html>'''


@pytest.mark.parametrize('script, found', [
    ("a.textContent = '3 packages';", []),
    ("a.textContent = '3 packages'; q.value = '';", ['typed-text']),
    ("a.textContent = '3 packages'; q.oninput = () => { a.textContent = '3 packages with ' + q.value; };", ['slow-differs']),  # what was typed before is never answered
])
def test_a_script_that_comes_late(tmp_path, script, found):
    if os.environ.get('REQUIRE_BROWSER'):
        from playwright import async_api
    else:
        async_api = pytest.importorskip('playwright.async_api')
    (tmp_path / 'index.html').write_text(LATE, encoding='utf-8')
    (tmp_path / 'a.js').write_text(f"{script} document.documentElement.dataset.appReady = 'true';", encoding='utf-8')

    async def run():
        async with async_api.async_playwright() as playwright:
            browser, server, fault = await playwright.chromium.launch(), loading.check_pages.serve(tmp_path), loading.Fault('slow', 'a.js')
            try:
                visitor = loading.Browser(browser, f'http://127.0.0.1:{server.server_port}/', datetime(2026, 12, 27, 12, tzinfo=timezone.utc))
                good, late = await visitor.visit('index.html', 'en', {}), await visitor.visit('index.html', 'en', {}, [fault])
                assert late['expected'] == [loading.PROBE] and '3 packages' in late['lines']
                return [rule for rule, *_ in loading.judge(good, late, fault)]
            finally:
                server.shutdown()
                await browser.close()
    assert asyncio.run(run()) == found


@pytest.mark.parametrize('made_by_the_script', [False, True])
def test_the_words_that_are_read_out_again(tmp_path, made_by_the_script):
    if os.environ.get('REQUIRE_BROWSER'):
        from playwright import async_api
    else:
        async_api = pytest.importorskip('playwright.async_api')
    page = PAGE.replace('<p id="b"></p>', '<div id="at"></div>' if made_by_the_script else '<p id="b" role="status">Burana. Panadol.</p>').replace('RIGHT', SHOWS).replace('WRONG', '')
    if made_by_the_script:
        page = page.replace('const show', "addEventListener('load', () => { at.innerHTML = '<div><p id=b role=status>Burana. Panadol.</p></div>'; }); const show")
    (tmp_path / 'index.html').write_text(page, encoding='utf-8')
    (tmp_path / 'current.json').write_text(json.dumps({'events': [1], 'names': ['Burana', 'Panadol']}), encoding='utf-8')

    async def run():
        async with async_api.async_playwright() as playwright:
            browser, server = await playwright.chromium.launch(), loading.check_pages.serve(tmp_path)
            try:
                visitor = loading.Browser(browser, f'http://127.0.0.1:{server.server_port}/', datetime(2026, 12, 27, 12, tzinfo=timezone.utc))
                return (await visitor.visit('index.html', 'en', {}, [loading.Fault('slow', 'current.json')]))['again']
            finally:
                server.shutdown()
                await browser.close()
    assert asyncio.run(run()) == ['Burana. Panadol.']


def test_the_known_faults_need_the_whole_check(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['loading.py', '--only', 'my.html', '--add-known'])
    with pytest.raises(SystemExit, match='leave --only out'):
        loading.main()
