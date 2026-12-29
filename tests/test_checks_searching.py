"""checks/searching.py and checks/agreeing.py read a page as a visitor does, and find an answer that is wrong."""
import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'checks'))
import agreeing
import searching


@pytest.mark.parametrize('number, text, there', [
    ('5', 'Burana 5 mg', True), ('5', '3 mg / 5 ml', True), ('5', 'Burana 25 mg', False), ('5', '0.5 mg', False), ('5', '5,5 mg', False), ('5', '5 000 IU', False), ('5', '1 005 mg', False),
    ('0,5', 'Risperidon 0.5 mg', True), ('0.5', '10.5 mg', False), ('1 000', '1000 IU', True), ('100', '100. Other', True),
])
def test_a_number_that_is_not_part_of_a_longer_one(number, text, there):
    assert bool(searching.whole(number).search(text)) is there


@pytest.mark.parametrize('text, listed', [
    ('Burana\n2 of 6 on the list', True), ('Burana\n0 of 6 on the list', False), ('Reported shortage', True), ('Not on the list', False), ('Listalla', True), ('Ei listalla', False), ('3/12 listalla', True), ('0/12 listalla', False),
])
def test_an_answer_that_says_that_a_package_is_listed(text, listed):
    assert bool(searching.LISTED.search(text)) is listed


def test_the_ways_to_write_a_number():
    assert [searching.as_written('012345', i) for i in range(5)] == ['01 23 45', '012 345', 'Vnr 012345', 'VNR: 012345', '01 23 45']
    assert searching.shown_in({'rows': [{'links': ['medicine.html?vnr=012345', 'substance.html?atc=A01&vnr=543210', 'about.html']}]}) == {'012345', '543210'}


def test_the_strengths_that_only_old_products_have():
    form = lambda *rows: {'forms': [{'strengths': [{'strength': strength, 'packs': [{'name': name, 'on': on}]} for name, strength, on in rows]}]}
    pages = {'M03AX01': form(('Botox', '100 Allergan-yksikköä', 1), ('Botox', '2.5 mg', 0)), 'N02CC01': form(('Imigran', '20 mg', 0)), 'B01AC06': form(('Botox Cardio', '5 mg', 0))}
    assert searching.old_strengths(['BOTOX|100 Allergan-yksikköä|100 U|2,5mg|2.50 mg|0.0025 g|5 mg', 'Imigran|25 mg', 'Oldmed|5 mg'], pages) == ['BOTOX 100 U', 'BOTOX 0.0025 g', 'BOTOX 5 mg']


def test_the_order_that_the_rows_are_in():
    rows = [{'cells': [['Burana', '3.1.2026', '1.2.2026']]}, {'cells': [['Aspirin', '2.2.2026', None]]}, {'cells': [['Codeine', '1.12.2026', '3.1.2026'], ['Codeine', '5.12.2026', '4.1.2026']]}]
    assert searching.seen_order(rows, 1) == {1}
    assert searching.seen_order(rows[:1] * 3, -1) == {'name'}  # a column with one date for all of them shows no order


# ---- In a browser: a small site of four packages. Only their form tells the last two apart.
MEDICINES = [{'NordicArticleNumber': '012345', 'name': 'Buranaxin', 'strength': '25 mg', 'atc': 'M01AE01', 'start': '3.12.2026', 'end': '9.1.2027', 'form': 'tabletti', 'pack_label': {'fi': '30 kpl', 'en': '30 pcs'}},
             {'NordicArticleNumber': '543210', 'name': 'Aspirexin', 'strength': '5 mg', 'atc': 'N02BA01', 'start': '2.12.2026', 'end': '3.2.2027', 'form': 'tabletti', 'pack_label': {'fi': '98 kpl', 'en': '98 pcs'}},
             {'NordicArticleNumber': '222222', 'name': 'Codexiline', 'strength': '40 mg', 'atc': 'R05DA04', 'start': '1.12.2026', 'end': '1.2.2027', 'form': 'tabletti', 'pack_label': {'fi': '28 kpl', 'en': '28 pcs'}},
             {'NordicArticleNumber': '333333', 'name': 'Codexiline', 'strength': '40 mg', 'atc': 'R05DA04', 'start': '4.12.2026', 'end': '4.2.2027', 'form': 'liuos', 'pack_label': {'fi': '28 kpl', 'en': '28 pcs'}}]
SCRIPT = """
const lang = localStorage.getItem('language'), fi = lang === 'fi', $ = id => document.getElementById(id), rows = ROWS, plain = x => x.toLowerCase().replace(/vnr|[\\s:.]/g, '');
document.documentElement.lang = lang;
const status = r => r.vnr === '012345' ? (fi ? 'Listalla' : 'On the list') : fi ? 'Häiriö tulossa' : 'Shortage coming', about = fi ? 'Ei kerro apteekin varastosta.' : 'This is not a stock check.';
const date = x => { const [d, m, y] = x.split('.'); return fi ? x : `${d} ${'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[m - 1]} ${y}`; };
const day = x => x.split('.').reverse().map(n => n.padStart(2, '0')).join('-');
const matches = (r, q) => q.split(/\\s+/).every(w => (r.name + ' ' + r.strength + ' ' + r.form + ' ' + r.pack).toLowerCase().split(/\\s+/).some(x => x.startsWith(w))) || plain(r.name + r.strength).startsWith(plain(q)) || q.replace(/\\D/g, '') === r.vnr || q.toLowerCase() === r.title.toLowerCase();
const home = q => {
  const hit = rows.find(r => matches(r, q.toLowerCase())) || rows.find(r => q === `${r.name} 99 U`);
  if (hit) return `<article><h2>${hit.name}</h2><p>${status(hit)}</p><p>${date(hit.start)}</p><p>${date(hit.end)}</p><p>${about}</p></article>`;
  const near = rows.find(r => q.length > 4 && r.name.toLowerCase().startsWith(q.slice(0, 3).toLowerCase()));
  return near ? `<p>Did you mean</p><ul><li><button data-pt-query="${near.name}">${near.name}</button></li></ul>` : `<p>${fi ? 'Emme löytäneet nimeä.' : 'We did not find this name.'}</p>`;
};
const list = (q, sort) => '<table><tr><th>Name</th><th>Status</th><th>Start</th><th>End</th></tr>' + rows.filter(r => !q || matches(r, q.toLowerCase())).sort((a, b) => sort === 'name' ? a.name.localeCompare(b.name) : day(a[sort]).localeCompare(day(b[sort]))).map(r =>
  `<tr><td><a href="medicine.html?vnr=${r.vnr}">${r.name}</a><p class="row-spec"><span>${r.strength}</span> <span>${r.pack}</span></p><p class="row-form">${r.form}</p></td><td>${status(r)}</td><td>${date(r.start)}</td><td>${date(r.end)}</td></tr>`).join('') + '</table>';
const page = document.documentElement.dataset.page;
if (page === 'index') { $('q').oninput = () => { $('pt-results').innerHTML = home($('q').value.trim()); }; $('pt-results').onclick = e => { if (e.target.dataset.ptQuery) $('pt-results').innerHTML = home($('q').value = e.target.dataset.ptQuery); }; }
if (page === 'shortages') { const show = () => { $('list').innerHTML = list($('q').value.trim(), $('sort').value); }; $('q').oninput = $('sort').onchange = show; show(); }
if (page === 'medicine') { const r = rows.find(x => location.search.endsWith(x.vnr)); $('at').innerHTML = `<h1>${r.name}</h1><p>${status(r)}</p><p>${date(r.start)}</p><p>${date(r.end)}</p><p>${about}</p>`; }
if (page === 'my') $('mine').innerHTML = JSON.parse(localStorage.getItem('FOLLOW_KEY') || '{"items": []}').items.map(i => rows.find(r => r.vnr === i.vnr)).map(r => `<li><a href="medicine.html?vnr=${r.vnr}">Followed: ${r.name}</a> ${r.form}</li>`).join('');
document.documentElement.dataset.appReady = 'true';
"""
BODIES = {'index': '<input id="q"><div id="pt-results"></div>', 'medicine': '<div id="at"></div>', 'about': '<p>About</p>', 'my': '<ul id="mine"></ul>',
          'shortages': '<input id="q"><select id="sort"><option value="start">Start</option><option value="end">End</option><option value="name">Name</option></select><div id="list"></div>'}


def make(folder, mistakes):
    (folder / 'a').mkdir()
    (folder / 'current.json').write_text(json.dumps({'snapshot_date': '2026-12-26', 'events': MEDICINES}), encoding='utf-8')
    (folder / 'removed.json').write_text('{"events": []}', encoding='utf-8')
    (folder / 'names.json').write_text(json.dumps({'names': ['Buranaxin|25 mg|99 U']}), encoding='utf-8')
    (folder / 'words.json').write_text(json.dumps({'fi': 'tabletti', 'en': 'tablet'}), encoding='utf-8')
    titles = {'M01AE01': {'fi': 'ibuprofeeni', 'en': 'Ibuprofen', 'forms': [{'strengths': [{'strength': '25 mg', 'packs': [{'name': 'Buranaxin', 'on': 1}]}]}]}, 'N02BA01': {'fi': 'asetyylisalisyylihappo', 'en': 'Acetylsalicylic acid'}, 'R05DA04': {'fi': 'kodeiini', 'en': 'Codeine'}}
    (folder / 'a/01.json').write_text(json.dumps({'pages': titles}), encoding='utf-8')
    rows = "[" + ', '.join(f"{{vnr: '{e['NordicArticleNumber']}', name: '{e['name']}', strength: '{e['strength']}', form: '{e['form']}' === 'liuos' ? (fi ? 'Liuos' : 'Solution') : fi ? 'Tabletti' : 'Tablet', pack: '{e['pack_label']['en']}', start: '{e['start']}', end: '{e['end']}', title: fi ? '{titles[e['atc']]['fi']}' : '{titles[e['atc']]['en']}'}}" for e in MEDICINES) + ']'
    script = SCRIPT
    for right, wrong in mistakes:
        assert right in script
        script = script.replace(right, wrong)
    script = script.replace('ROWS', rows).replace('FOLLOW_KEY', searching.check_pages.FOLLOW_KEY)
    for name, body in BODIES.items():
        (folder / f'{name}.html').write_text(f'<!doctype html><html lang="en" data-page="{name}"><head><meta charset="utf-8"><title>A page</title></head><body><main>{body}</main><script>{script}</script></body></html>', encoding='utf-8')


SEARCHING = {
    'the space between name and strength': ([("|| plain(r.name + r.strength).startsWith(plain(q)) ", ''), ('q.length > 4', 'q.length > 4 && !/[0-9]/.test(q)')], 'index.html a-listed-package-is-found'),
    'an old strength': ([(' || rows.find(r => q === `${r.name} 99 U`)', '')], 'index.html an-old-strength-hides-no-package'),
    'a strength in the list': ([("r.name + ' ' + r.strength + ' ' + r.form", "r.name + ' ' + r.form")], 'shortages.html a-listed-package-is-found'),
    'a number with spaces': ([("q.replace(/\\D/g, '') === r.vnr", 'q === r.vnr')], 'index.html a-number-is-read-as-it-is-written'),
    'a title': ([('|| q.toLowerCase() === r.title.toLowerCase()', '')], 'index.html a-page-is-found-by-its-title'),
    'an offered name': ([('data-pt-query="${near.name}"', 'data-pt-query="Qz${near.name}"')], 'index.html an-offered-name-has-an-answer'),
    'a part of a number': ([('x.startsWith(w)', 'x.includes(w)')], 'shortages.html a-number-is-not-part-of-a-longer-one'),
    'a strength that nothing has': ([("r.name + ' ' + r.strength + ' ' + r.form", "r.name + ' ' + r.form")], 'shortages.html a-number-is-found'),
    'an order': ([("sort === 'name' ?", 'true ?')], 'shortages.html a-chosen-order-is-seen'),
    'a pack size in the list': ([(" + ' ' + r.pack", '')], 'shortages.html a-listed-package-is-found'),
    'two rows that leave the form out': ([('<p class="row-form">${r.form}</p>', '<p class="row-form">Medicine</p>')], 'shortages.html two-packages-can-be-told-apart'),
    'rows whose form cannot be read': ([('row-form', 'row-other')], 'shortages.html two-packages-can-be-told-apart'),
    'two rows that say the same': ([('${r.name}</a>', 'Buranaxin</a>'), ('<span>${r.strength}</span>', '<span>10 mg</span>'), (' <span>${r.pack}</span>', ' <span>28 pcs</span>')], 'shortages.html two-packages-can-be-told-apart'),
    'the safety wording': ([("'We did not find this name.'", "'Not on the list.'")], 'index.html not-listed-is-not-available'),
}
AGREEING = {
    'a Finnish word in an answer': ([('<p>${about}</p></article>', '<p>${about}</p><p>tabletti</p></article>')], 'index.html marked-language'),
    'a Finnish word in the answer to a name': ([('<p>${about}</p></article>', '<p>${about}</p>${/[a-z]/i.test(q) ? "<p>tabletti</p>" : ""}</article>')], 'index.html marked-language'),
    'a Finnish word in the list': ([('<p class="row-form">${r.form}</p>', '<p class="row-form">tabletti</p>')], 'shortages.html marked-language'),
    'two followed packages that say the same': ([('</a> ${r.form}</li>', '</a></li>')], 'my.html two-items-can-be-told-apart'),
    'another status': ([('<h1>${r.name}</h1><p>${status(r)}</p>', '<h1>${r.name}</h1><p>${status(rows[0])}</p>')], 'medicine.html the-status-is-the-same-everywhere'),
    'no status': ([('<h2>${hit.name}</h2><p>${status(hit)}</p>', '<h2>${hit.name}</h2>')], 'index.html the-status-is-the-same-everywhere'),
    'another date': ([('<p>${date(r.end)}</p>', '')], 'medicine.html the-dates-are-the-same-everywhere'),
    'a number of packages': ([('<h1>${r.name}</h1>', '<h1>${r.name}</h1><p>3 packages have no reported shortage.</p><ul><li><span>No reported shortage</span></li><li><span>No reported shortage</span></li></ul>')], 'medicine.html a-count-agrees-with-its-rows'),
}


@pytest.mark.parametrize('check, mistakes, found', [
    (searching, [], None), *((searching, *case) for case in SEARCHING.values()), (agreeing, [], None), *((agreeing, *case) for case in AGREEING.values()),
], ids=['a right site', *SEARCHING, 'pages that agree', *AGREEING])
def test_a_small_site(tmp_path, monkeypatch, check, mistakes, found):
    monkeypatch.setattr(agreeing.rendered, 'LEAST_WORDS', 1)
    if os.environ.get('REQUIRE_BROWSER'):
        import playwright  # noqa: F401
    else:
        pytest.importorskip('playwright')
    make(tmp_path, mistakes)
    result = asyncio.run(check.run(tmp_path))
    assert (found in {f'{f.file} {f.rule}' for f in result}) if found else not result, result


def test_a_page_that_cannot_be_read_stops_the_check(tmp_path):
    """A check that reads nothing would find nothing, for ever."""
    if not os.environ.get('REQUIRE_BROWSER'):
        pytest.importorskip('playwright')
    make(tmp_path, [('medicine.html?vnr=${r.vnr}', 'medicine.html?package=${r.vnr}')])
    with pytest.raises(searching.known.Unreadable, match='rows can be read'):
        asyncio.run(searching.run(tmp_path))
