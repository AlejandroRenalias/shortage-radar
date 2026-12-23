// The shortage list page (docs/DESIGN.md): a labelled search field, native filters, one table in place of the cards, no decoration.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const read = name => fs.readFileSync('site/' + name, 'utf8');

const day = n => new Date(Date.parse(new Intl.DateTimeFormat('en-CA', {timeZone: 'Europe/Helsinki'}).format(new Date())) + n * 86400000).toISOString().slice(0, 10);
const notice = (vnr, extra = {}) => ({NordicArticleNumber: vnr, name: 'Testol ' + vnr, medicine: 'Testol', strength: '5 mg', form: 'tabletti', atc: 'N02BE01', Company: 'Firma Oy',
  pack_label: {en: '30 tablets', fi: '30 tablettia'}, Valid: 'K', UnavailableFrom: day(-10), EndingDate: day(30), removed_on: null,
  substitution_group: '0042', impact: 'substitute', other_packages_count: 3, ...extra});

async function listPage(events, {lang = 'en', search = ''} = {}) {
  const elements = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', value: '', hidden: true, open: false, dataset: {}, className: '', parentElement: {hidden: false}, addEventListener() {}, setAttribute() {}};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {add() {}, remove() {}}}, querySelector: () => ({}), querySelectorAll: () => []};
  const ctx = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, clearTimeout, matchMedia: () => ({matches: false}), document, navigator: {language: lang},
    localStorage: {getItem: () => lang, setItem() {}}, fetch: () => Promise.resolve({ok: true, json: () => Promise.resolve({events, snapshot_date: day(0)})}),
    location: {search, href: 'http://x/shortages.html'}, history: {replaceState() {}}});
  vm.runInContext(['i18n.js', 'lib.js', 'words.js', 'shortages.js'].map(read).join('\n'), ctx);
  await new Promise(resolve => setTimeout(resolve, 20));
  return get('list').innerHTML.replace(/\u00a0/g, ' ');
}
const rows = html => html.split('<tr class="row ').slice(1);

test('the list is one table with column heads, and each row keeps the facts and links of a package', async () => {
  for (const [lang, heads] of [['en', ['Medicine', 'Status', 'Reported start', 'Company’s estimated end', 'Impact']], ['fi', ['Lääke', 'Tila', 'Ilmoitettu alkamispäivä', 'Yrityksen arvioima päättymispäivä', 'Vaihtomahdollisuus']]]) {
    const html = await listPage([notice('111111'), notice('222222', {EndingDate: ''})], {lang});
    assert.equal(html.match(/<table class="short-table">/g).length, 1);
    assert.deepEqual([...html.matchAll(/<th scope="col">([^<]*)<\/th>/g)].map(m => m[1]), heads);
    assert.equal(rows(html).length, 2);
    const row = rows(html)[0];
    assert.match(row, /<th scope="row" class="cell-med"><a class="row-name" href="medicine\.html\?vnr=111111">Testol 111111<\/a>/);
    assert.match(row, /<span class="row-spec"><span>5 mg<\/span> <span>30 tablet/);
    assert.match(row, /<a class="row-group" href="group\.html\?g=0042">/);
    assert.match(row, lang === 'en' ? /Reported shortage[\s\S]*10 days ago[\s\S]*Interchangeable package found in the data \(3\)/ : /Ilmoitettu häiriö[\s\S]*10 päivää sitten[\s\S]*Vaihtokelpoinen pakkaus löytyy aineistosta \(3\)/);
    assert.match(rows(html)[1], lang === 'en' ? /Not known/ : /Ei tiedossa/);
    assert.doesNotMatch(html, /<svg|<article|pkg-icon/, 'no pictograms or cards');
    assert.doesNotMatch(html, /not stock information|ei ole varastotieto/, 'the note is not repeated in rows');
  }
});

test('an upcoming notice labels its date as expected at every width, and a late one says so', async () => {
  const html = await listPage([notice('111111', {Valid: 'E', UnavailableFrom: day(-2)}), notice('222222', {EndingDate: day(-1)}), notice('333333', {atc: 'QN02', impact: 'vet', substitution_group: ''})]);
  const [soon, late, vet] = ['111111', '222222', '333333'].map(v => rows(html).find(r => r.includes('vnr=' + v)));
  assert.match(soon, /Reported as upcoming[\s\S]*<span class="cell-k cell-keep">Expected start<\/span>[\s\S]*The reported start date has passed/);
  assert.match(late, /<span class="cell-k">Reported start<\/span>/);
  assert.match(late, /<small class="late">(The estimate date has passed|Still listed after the company’s estimate)<\/small>/);
  assert.doesNotMatch(vet, /row-group/);
});

test('a medicine without an interchangeable package opens to a table of its packages, without pictograms', async () => {
  const html = await listPage([notice('111111', {impact: 'no_alternative', other_packages_count: 0})], {search: '?impact=no_alternative'});
  assert.match(html, /<details class="crit-row"><summary><span class="crit-id"><h2 class="crit-name">Testol 5 mg<\/h2>/);
  assert.match(html, /<div class="crit-packages"><table class="short-table">/);
  assert.match(html, /No interchangeable package found in the data/);
  assert.doesNotMatch(html, /<svg/);
});

test('a grouped search at phone width keeps dates, their notes, the medicine group and the group link visible', async () => {
  const events = [notice('111111', {impact: 'no_alternative', other_packages_count: 0, EndingDate: day(-1)})];
  const grouped = await listPage(events, {search: '?q=testol&impact=no_alternative'});
  for (const part of ['class="row-kind"', 'class="row-group"', 'class="cell-date cell-start"', '<small>', '<small class="late">']) assert.ok(grouped.includes(part), part);
  // In the view by medicine the table sits inside an opened row, never directly in #list; in the plain list it is the direct child.
  assert.match(grouped, /^<details class="crit-row">/);
  assert.match(await listPage(events, {search: '?q=testol'}), /^<table class="short-table">/);
  // So every rule that hides one of these fields (or a part of one) must be limited to that direct child.
  const css = read('style.css').replace(/\/\*[\s\S]*?\*\//g, '');
  const hiding = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter(m => /display:\s*none/.test(m[2]))
    .map(m => m[1].trim()).filter(s => s.includes('"shortages"') && /\.(row-kind|row-group|cell-date|cell-v|late)\b/.test(s));
  assert.deepEqual(hiding, ['html[data-searching][data-page="shortages"] #list>.short-table :is(.row-kind,.row-group,.cell-date)']);
  assert.match(css, /html\[data-searching\]\[data-page="shortages"\] #copy-link\{display:none\}/);
});

test('the search field is labelled and rectangular, and the filters are native controls', () => {
  const code = "import sys;sys.path.insert(0,'scripts');from pages import shortages;sys.stdout.reconfigure(encoding='utf-8');print(shortages())";
  const html = execFileSync('python', ['-c', code], {encoding: 'utf8'});
  assert.match(html, /<label class="search-label" for="search" data-i18n="searchLabel">Search shortages<\/label>\s*<input id="search" type="search"/);
  assert.doesNotMatch(html, /searchrow|class="seg|sr-only|<svg/);
  assert.equal(html.match(/type="radio"/g).length, 8);
  assert.equal(html.match(/<select /g).length, 4);
});

test('the page has its own scoped styles, and they hold no banned style', () => {
  const css = read('style.css').replace(/\r/g, '');
  const from = css.indexOf('/* ---- Shortage list page'), to = css.indexOf('/* ---- Medicine page');
  assert.ok(from > 0 && to > from);
  const block = css.slice(from, to);
  for (const line of block.split('\n').filter(l => /\{/.test(l) && !l.startsWith('/*') && !l.trim().startsWith('@media'))) assert.match(line.trim(), /^html((\[data-searching\])?\[data-page="shortages"\]|:is\(\[data-page="shortages"\],\[data-page="professionals"\]\))/, line);   // the table rows are shared with the professional page
  const report = execFileSync('python', ['-c', "import sys;sys.path.insert(0,'scripts');import check_design as c;css=open('site/style.css',encoding='utf-8').read();print(len(c.violations(css[css.index('/* ---- Shortage list page'):css.index('/* ---- Medicine page')])))"], {encoding: 'utf8'});
  assert.equal(report.trim(), '0');
  // The old list styles are gone, not only overridden.
  assert.doesNotMatch(css, /\.filter-grid\{[^}]*mint|\.seg span|\.crit-row\{[^}]*border-left/);
});
