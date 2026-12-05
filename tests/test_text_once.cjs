// The rule of docs/DESIGN.md: a text that many cards or rows would share is written once on the page. A card carries only the facts
// that differ from package to package. These tests count the shared sentences on pages that hold many cards or rows.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const read = name => fs.readFileSync('site/' + name, 'utf8');

function env(files, lang, current = null) {
  const elements = {};
  const get = id => elements[id] ||= {id, value: '', textContent: '', innerHTML: '', hidden: true, open: false, dataset: {}, className: '', parentElement: {hidden: false},
    addEventListener() {}, setAttribute() {}, querySelector: () => ({})};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {add() {}, remove() {}, toggle() {}}}, querySelector: () => ({}), querySelectorAll: () => []};
  const fetch = url => url === 'current.json' && current ? Promise.resolve({ok: true, json: () => Promise.resolve(current)}) : new Promise(() => {});
  const ctx = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, clearTimeout, matchMedia: () => ({matches: false}), document, navigator: {language: 'en'},
    localStorage: {getItem: () => lang, setItem() {}}, fetch, location: {search: '', href: 'http://x/shortages.html'}, history: {replaceState() {}}});
  vm.runInContext(['i18n.js', 'lib.js', ...files].map(read).join('\n'), ctx);
  return [ctx, get];
}
const run = (ctx, code) => vm.runInContext(code, ctx);
const count = (hay, needle) => hay.split(needle).length - 1;
const text = html => html.replace(/<[^>]+>/g, ' ').replace(/ /g, ' ').replace(/\s+/g, ' ');
// Counted from the Helsinki calendar day, as the page counts (todayUTC in site/lib.js): the UTC day differs for two or three hours each night.
const day = n => new Date(Date.parse(new Intl.DateTimeFormat('en-CA', {timeZone: 'Europe/Helsinki'}).format(new Date())) + n * 86400000).toISOString().slice(0, 10);
const notice = (vnr, extra = {}) => ({NordicArticleNumber: vnr, name: 'Testol ' + vnr, strength: '5 mg', form: 'tabletti', atc: 'N02BE01', Company: 'Firma Oy',
  pack_label: {en: '30 tablets', fi: '30 tablettia'}, Valid: 'K', UnavailableFrom: day(-10), EndingDate: day(30), first_seen: '2026-01-02', last_seen: day(0), removed_on: null,
  substitution_group: '0042', impact: 'substitute', other_packages_count: 3, spans: [], gaps: [], ...extra});
const PASSED = {Valid: 'E', UnavailableFrom: day(-3)};
const MIXED = [notice('111111'), notice('222222'), notice('333333', {impact: 'no_alternative', other_packages_count: 0}),
  notice('444444', {impact: 'nogroup', substitution_group: '', other_packages_count: 0}), notice('555555', {atc: 'QN02', impact: 'vet'})];

const STATEMENTS = {
  en: ['This list is not stock information: ask your pharmacy.', 'The number in brackets counts packages of the same substitution group', 'have no shortage flag in the basic register and that are not listed in Fimea’s shortage file', 'this does not mean there is no treatment',
    'talk to your pharmacist or doctor before your medicine runs out', 'For a veterinary medicine, ask your veterinarian or pharmacy.'],
  fi: ['Lista ei ole varastotieto: kysy apteekista.', 'Suluissa on niiden saman vaihtokelpoisuusryhmän pakkausten määrä', 'ei ole häiriömerkintää perusrekisterissä ja joista ei ole ilmoitusta Fimean häiriötiedostossa', 'se ei tarkoita, ettei hoitoa olisi',
    'kysy apteekista tai lääkäriltä, ennen kuin lääkkeesi loppuu', 'Eläinlääkkeestä kysy eläinlääkäriltä tai apteekista.']
};

test('a card is facts only: its alternatives line is one short line in every level and language', () => {
  for (const lang of ['en', 'fi']) {
    const [ctx] = env([], lang);
    for (const e of MIXED.concat(notice('666666', PASSED))) {
      ctx.e = e;
      const html = run(ctx, 'pkgCard(e)'), line = html.match(/<p class="impact [^"]*">([^<]*)<\/p>/)[1];
      assert.ok(line.length <= 60, `${lang}: ${line}`);
      assert.doesNotMatch(text(html), /apteek|pharmacist|pharmacy|veterinarian|hoitoa|treatment|does not confirm|ei vahvista/i, `${lang} ${e.NordicArticleNumber}`);
    }
  }
});

test('the list note of the pages with cards holds each safety statement once, in the same words as the copy file', () => {
  const code = "import json,sys;sys.path.insert(0,'scripts');from pages import render_pages;p=render_pages(5,{'substitute':2,'no_alternative':1,'nogroup':1,'vet':1},None,0,'2026-11-24');print(json.dumps([p['shortages.html'],p['professionals.html']]))";
  const pages = JSON.parse(execFileSync('python', ['-c', code], {encoding: 'utf8', maxBuffer: 64 * 1024 * 1024}));
  const [ctx] = env([], 'en');
  for (const html of pages) {
    assert.equal(count(html, 'id="list-note"'), 1);
    assert.ok(html.indexOf('id="list-note"') < html.search(/id="(list|newest)"/), 'above the cards');
    assert.match(html, /<div class="list-note" id="list-note" hidden>/);
    assert.match(html, /<a href="about\.html#impact" data-i18n="impactLink">/);
    for (const s of STATEMENTS.en) assert.equal(count(html.slice(html.indexOf('id="list-note"'), html.search(/id="(list|newest)"/)), s), 1, s);
  }
  for (const lang of ['en', 'fi']) for (const s of STATEMENTS[lang]) assert.equal(count(run(ctx, `copy.${lang}.listNote`), s), 1, `${lang}: ${s}`);
});

async function listPage(events, lang = 'en') {
  const [ctx, get] = env(['shortages.js'], lang, {events, snapshot_date: day(0), generated_at: 'x', source_metadata: {}});
  await new Promise(resolve => setTimeout(resolve, 20));
  return [ctx, get];
}

test('the shortage list shows the note with its cards, and the passed-start sentence only when a card needs it', async () => {
  const [, get] = await listPage(MIXED);
  assert.equal(get('list-note').hidden, false);
  assert.equal(get('list-note-start').hidden, true);
  assert.equal(count(get('list').innerHTML, '<tr class="row '), MIXED.length);
  const [, withPassed] = await listPage([notice('111111'), notice('222222', PASSED), notice('333333', PASSED)]);
  assert.equal(withPassed('list-note-start').hidden, false);
  assert.doesNotMatch(withPassed('list').innerHTML, /does not confirm/);
  const [, empty] = await listPage([]);
  assert.equal(empty('list-note').hidden, true);
});

// A browser can keep an older page, without the note, and still get the new scripts: the host serves a new file at the old address.
// `cached` names what the browser still has from before: `lib` (no showListNote), `texts` (no listNote). `html: 'new'` has the note in the page.
function oldPage(files, current, cached = {}) {
  const elements = {}, inserted = [];
  const make = id => ({id, value: '', textContent: '', innerHTML: '', hidden: true, open: false, dataset: {}, className: '', parentElement: {hidden: false}, addEventListener() {}, setAttribute() {}, querySelector: () => ({}),
    parentNode: {insertBefore(node, before) { elements[node.id] = node; inserted.push([node.id, before.id]); }}});
  const get = id => elements[id] || (id.startsWith('list-note') && cached.html !== 'new' ? null : (elements[id] = make(id)));
  const source = name => {
    let code = read(name);
    if (name === 'lib.js' && cached.lib) {
      const from = code.indexOf('// The one note above'), to = code.indexOf('// ---- Timeline model');
      assert.ok(from > 0 && to > from);
      code = code.slice(0, from) + code.slice(to);
      assert.doesNotMatch(code, /showListNote/);
    }
    if (name === 'i18n.js' && cached.texts) {
      code = code.replace(/^ {4}listNote: .*$/gm, '');
      assert.doesNotMatch(code, /listNote:/);
    }
    return code;
  };
  const document = {getElementById: get, createElement: () => make(''), documentElement: {dataset: {}, classList: {add() {}, remove() {}, toggle() {}}}, querySelector: () => ({}), querySelectorAll: () => []};
  const fetch = url => url === 'current.json' && current ? Promise.resolve({ok: true, json: () => Promise.resolve(current)}) : new Promise(() => {});
  const ctx = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, clearTimeout, matchMedia: () => ({matches: false}), document, navigator: {language: 'en'},
    localStorage: {getItem: () => 'en', setItem() {}}, fetch, location: {search: '', href: 'http://x/shortages.html'}, history: {replaceState() {}}});
  vm.runInContext(['i18n.js', 'lib.js', ...files].map(source).join('\n'), ctx);
  return [ctx, get, inserted];
}

test('old markup with new scripts: the shortage list makes the missing note and shows the cards', async () => {
  const [ctx, get, inserted] = oldPage(['shortages.js'], {events: [notice('111111'), notice('222222', PASSED)], snapshot_date: day(0), generated_at: 'x', source_metadata: {}});
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(count(get('list').innerHTML, '<tr class="row '), 2);
  assert.deepEqual(inserted, [['list-note', 'list']], 'made once, above the list');
  const note = get('list-note');
  assert.equal(note.hidden, false);
  assert.equal(note.className, 'list-note');
  for (const s of STATEMENTS.en) assert.ok(note.innerHTML.includes(s), s);
  assert.ok(note.innerHTML.includes('href="about.html#impact"') && note.innerHTML.includes('does not confirm that the shortage has started'));
  // Another draw and another language reuse it.
  run(ctx, "language='fi'; draw()");
  assert.equal(inserted.length, 1);
  for (const s of STATEMENTS.fi) assert.ok(note.innerHTML.includes(s), s);
});

test('old markup with new scripts: the professional page makes the missing note above its cards', () => {
  const [ctx, get, inserted] = oldPage(['home.js']);
  run(ctx, `data = {newest: [${JSON.stringify(notice('111111'))}], longest: [], forms: {}, short_now: 1, expected_soon: 0, impact: null, total: 1, company_count: 1, snapshot_date: '${day(0)}'}; renderHome()`);
  assert.equal(count(get('newest').innerHTML, '<article class="pkg'), 1);
  assert.deepEqual(inserted, [['list-note', 'newest']]);
  assert.equal(get('list-note').hidden, false);
  assert.doesNotMatch(get('list-note').innerHTML, /does not confirm/);
  assert.notEqual(get('facts').innerHTML, '', 'the rest of the page is still drawn');
});

// The page scripts must work with any mix: a kept lib.js without showListNote, with or without the new texts, on an old or a new page.
const PROS = `data = {newest: [${JSON.stringify(notice('111111', PASSED))}], longest: [], forms: {}, short_now: 1, expected_soon: 0, impact: null, total: 1, company_count: 1, snapshot_date: '${day(0)}'}; renderHome()`;
const LIST = () => ({events: [notice('111111'), notice('222222', PASSED)], snapshot_date: day(0), generated_at: 'x', source_metadata: {}});
async function drawn(script, cached) {
  const [ctx, get, inserted] = oldPage([script], script === 'shortages.js' ? LIST() : null, cached);
  if (script === 'home.js') run(ctx, PROS);
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(run(ctx, 'typeof showListNote'), cached.lib ? 'undefined' : 'function');
  // The shortage list draws table rows, the professional page draws cards.
  return [get, inserted, script === 'shortages.js' ? 'list' : 'newest', script === 'shortages.js' ? 2 : 1, script === 'shortages.js' ? '<tr class="row ' : '<article class="pkg'];
}

test('old page, kept lib.js and new page scripts: the cards show and the script makes the note itself', async () => {
  for (const script of ['shortages.js', 'home.js']) {
    const [get, inserted, list, cards, mark] = await drawn(script, {lib: true});
    assert.equal(count(get(list).innerHTML, mark), cards, script);
    assert.deepEqual(inserted, [['list-note', list]], script);
    assert.equal(get('list-note').hidden, false);
    for (const s of STATEMENTS.en) assert.ok(get('list-note').innerHTML.includes(s), `${script}: ${s}`);
    assert.ok(get('list-note').innerHTML.includes('does not confirm that the shortage has started'), script);
  }
});

test('old page, kept lib.js and kept texts: the cards show, and no empty note is made', async () => {
  for (const script of ['shortages.js', 'home.js']) {
    const [get, inserted, list, cards, mark] = await drawn(script, {lib: true, texts: true});
    assert.equal(count(get(list).innerHTML, mark), cards, script);
    assert.deepEqual(inserted, [], script);
  }
});

test('new page and kept lib.js: the note of the page is shown, with the passed-start line only when needed', async () => {
  for (const texts of [false, true]) {
    for (const script of ['shortages.js', 'home.js']) {
      const [get, inserted, list, cards, mark] = await drawn(script, {lib: true, texts, html: 'new'});
      assert.equal(count(get(list).innerHTML, mark), cards, script);
      assert.deepEqual(inserted, [], script);
      assert.equal(get('list-note').hidden, false, script);
      assert.equal(get('list-note-start').hidden, false, script);
      assert.equal(get('list-note').innerHTML, '', 'the page\u2019s own words are left alone');
    }
  }
});

test('search results ask the pharmacy, give the source and speak of past listings once, however many rows', () => {
  for (const lang of ['en', 'fi']) {
    const [ctx] = env(['patient.js'], lang);
    run(ctx, `snapshotDate='${day(0)}'`);
    ctx.items = [notice('111111'), notice('222222', PASSED), notice('333333', PASSED)].map(e => ({state: 'shortage', e}))
      .concat(['444444', '555555'].map(v => ({state: 'notlisted', e: notice(v, {removed_on: day(-1), last_seen: day(-2)})})));
    const html = text(run(ctx, 'resultsMarkup(items)')), t = run(ctx, 'copy[language]');
    for (const sentence of [t.ptShortageNext, t.startPassed, t.pastNote, t.ptNotListedNote, t.ptSource(run(ctx, `dateText('${day(0)}')`))]) assert.equal(count(html, sentence), 1, `${lang}: ${sentence}`);
    assert.equal(count(html, t.ptOpen), 3, 'every shortage card keeps its way on');
    assert.equal(count(html, t.ptNotListed), 2, 'every row keeps its own status');
    assert.ok(html.indexOf(t.ptShortageNext) < html.indexOf(t.ptShortage), 'the ask comes before the cards');
    assert.equal(run(ctx, 'resultsMarkup([])'), '');
  }
});

test('a medicine page says what its notices share once, above the packages', () => {
  const left = {removed_on: day(-1), last_seen: day(-2)};
  for (const lang of ['en', 'fi']) {
    const [ctx] = env(['medicines.js'], lang);
    ctx.packages = [{vnr: '111111', events: [notice('111111', PASSED), notice('111111', left)]}, {vnr: '222222', events: [notice('222222', PASSED), notice('222222', left)]}];
    const t = run(ctx, 'copy[language]');
    const html = text(run(ctx, 'sharedNotes(packages) + packages.map(packageMarkup).join("")'));
    assert.equal(count(html, t.mdLeftNote), 1, lang);
    assert.equal(count(html, t.startPassed + ' '), 1, lang);
    assert.doesNotMatch(html, lang === 'en' ? /From the company|Source: Fimea/ : /Yritykseltä|Lähde: Fimea/);
  }
});

test('a Finnish medicine page says the passed-start sentence once, with a short label on each notice', () => {
  const code = [
    "import sys;sys.path.insert(0,'scripts');import pilot_pages as p",
    "e={'NordicArticleNumber':'111111','name':'X','strength':'5 mg','form':'tabletti','pack_label':{'fi':'30','en':'30'},'substances':'x','Company':'Oy','Valid':'E','UnavailableFrom':'2026-11-01','EndingDate':'2026-12-30'}",
    "sys.stdout.reconfigure(encoding='utf-8');print(p.listed_body({'name':'X'},[e,{**e,'NordicArticleNumber':'222222'}],'2026-11-24'))"
  ].join('\n');
  const html = execFileSync('python', ['-c', code], {encoding: 'utf8'});
  assert.equal(count(html, 'Aineisto ei vahvista, että häiriö on alkanut.'), 1);
  assert.equal(count(html, '<p class="note">Ilmoitettu alkamispäivä on ohi</p>'), 2);
});
