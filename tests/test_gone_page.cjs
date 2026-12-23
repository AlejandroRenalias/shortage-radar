// Medicines that are gone (site/gone.js): the checks of the file, the picture, the birth year, the list and the words.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');

class Node {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.own = ''; this.html = ''; this.className = ''; this.hidden = false; this.on = {}; this.value = ''; this.dataset = {}; this.clientWidth = 350; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  addEventListener(name, f) { this.on[name] = f; }
  appendChild(n) { this.kids.push(n); return n; }
  replaceChildren(...n) { this.kids = n; this.own = ''; }
  insertAdjacentHTML(at, html) { this.html += html; }
  getBoundingClientRect() { return {top: 100, left: 0}; }
  set innerHTML(v) { this.html = v; this.kids = []; this.own = ''; }
  get innerHTML() { return this.html; }
  set textContent(v) { this.kids = []; this.own = String(v); }
  get textContent() { return [this.own, ...this.kids.map(k => k.textContent)].filter(Boolean).join('|').replace(/\u00a0/g, ' '); }
  all() { return this.kids.flatMap(k => [k, ...k.all()]); }
  find(tag) { return this.all().filter(n => n.tag === tag); }
}
const medicine = (atc, first, last, more) => ({atc, fi: 'aine ' + atc, en: 'Substance ' + atc, names: ['Tuote ' + atc], first, last, settled: true, ...more});
// 1970 to 2026: 57 years with 200 medicines each.
const sample = () => ({v: 1, archive_start: '2024-11-18', snapshot_date: '2026-12-22', source_metadata: {}, generated_at: 'x', last_checked: null, day: '2026-12-22', years: {first: 1970, counts: Array(57).fill(200)}, medicines: [
  medicine('A', '1965-01-01', '2025-01-01'), medicine('B', '1969-01-01', '1999-05-01', {en: ''}), medicine('C', '1970-06-01', '2020-10-06', {settled: false}), medicine('D', '1980-01-01', '1990-01-01', {names: []}),
  medicine('E', '1985-03-01', '2004-01-01'), medicine('F', '1990-01-01', '2026-12-22'), medicine('G', '2001-01-01', '2003-01-01', {names: ['<b>x</b>', 'Toinen']})]});

async function open(file, {lang = 'en', typed = ''} = {}) {
  const elements = {}, get = id => elements[id] ||= new Node('div'), listeners = {};
  get('gn-none').hidden = get('gn-app').hidden = true; get('gn-year').value = typed;
  const document = {getElementById: get, createElement: t => new Node(t), documentElement: {dataset: {page: 'gone'}, classList: {remove() {}}}, querySelector: () => null, querySelectorAll: () => []};
  const env = vm.createContext({Intl, Date, URLSearchParams, document, location: {hash: '', pathname: '/gone.html', search: ''}, addEventListener: (name, f) => { listeners[name] = f; }, navigator: {language: lang}, localStorage: {getItem: () => lang, setItem() {}},
    fetch: url => url === 'gone.json' && file ? Promise.resolve({ok: true, json: () => Promise.resolve(structuredClone(file))}) : Promise.reject(Error(url))});
  vm.runInContext(['i18n.js', 'lib.js', 'research.js', 'gone.js'].map(read).join('\n'), env);
  await new Promise(resolve => setTimeout(resolve, 10));
  return {env, get, listeners, text: id => get(id).textContent, year: y => { get('gn-year').value = y; get('gn-year').on.input(); }, tap: y => get('gn-picture').on.click({clientY: 100 + y, clientX: 5}),
    rows: () => get('gn-list').find('li').map(li => li.textContent), run: code => vm.runInContext(code, env)};
}
const lines = (p, cls) => (p.get('gn-picture').innerHTML.match(new RegExp(`class="${cls}"[^>]* d="([^"]*)"`)) || ['', ''])[1].split('M').length - 1;

test('the page opens with every medicine as a line, the hint and the longest first', async () => {
  const p = await open(sample());
  assert.equal(p.get('gn-app').hidden, false); assert.equal(p.get('gn-none').hidden, true); assert.equal(p.get('loading').hidden, true);
  assert.equal(p.text('gn-lead'), '7 active ingredients once sold in Finland have no package on the market now.');
  assert.deepEqual([lines(p, 'gn-on'), lines(p, 'gn-off'), lines(p, 'gn-pick')], [7, 0, 0]);
  assert.match(p.text('gn-point'), /^One line for each/); assert.equal(p.text('gn-then'), ''); assert.equal(p.text('gn-list-title'), 'On the market the longest');
  // The one whose last day is not known comes last, with "gone by".
  assert.deepEqual(p.rows(), ['Substance A|Tuote A|1965 to 2025', 'Substance F|Tuote F|1990 to 2026', 'Aine B|Tuote B|1969 to 1999', 'Substance E|Tuote E|1985 to 2004', 'Substance D|1980 to 1990', 'Substance G|<b>x</b>, Toinen|2001 to 2003', 'Substance C|Tuote C|from 1970, gone by 2020']);
  assert.equal(p.get('gn-list').find('summary')[0].textContent, 'Show all 7'); assert.equal(p.get('gn-list').kids[0].kids.length, 5);
  assert.match(p.text('gn-source'), /Fimea.*22 Dec 2026/);
});

test('a line starts at the first day, ends at the last and never leaves the picture', async () => {
  const p = await open(sample()), d = p.get('gn-picture').innerHTML.match(/class="gn-on"[^>]* d="([^"]*)"/)[1];
  const ends = [...d.matchAll(/M([\d.]+) [\d.]+H([\d.]+)/g)].map(m => [Number(m[1]), Number(m[2])]);
  assert.equal(ends[0][0], 0); assert.equal(ends[5][1], 350); assert.ok(ends.every(([a, b]) => 0 <= a && a < b && b <= 350));
  assert.deepEqual([...p.get('gn-picture').innerHTML.matchAll(/<text[^>]*>(\d+)</g)].map(m => m[1]), ['1980', '2000', '2020']);
});

test('a birth year shows what was on the market then, in the picture and in the list', async () => {
  const p = await open(sample()); p.year('1985');
  assert.equal(p.text('gn-then'), 'By the register, 200 active ingredients were on the market in 1985. 5 of them are gone.');
  assert.deepEqual([lines(p, 'gn-on'), lines(p, 'gn-off')], [5, 2]); assert.equal(p.text('gn-list-title'), 'On the market in 1985, now gone');
  assert.deepEqual(p.rows().map(r => r.split('|')[0]), ['Substance A', 'Aine B', 'Substance E', 'Substance D', 'Substance C']);
  // The first and the last year of a medicine count, the years outside them do not.
  p.year('1990'); assert.equal(p.rows().length, 6); p.year('1991'); assert.equal(p.rows().length, 5); p.year('2026'); assert.deepEqual(p.rows().map(r => r.split('|')[0]), ['Substance F']);
  p.year('198'); assert.equal(p.text('gn-then'), ''); assert.equal(p.rows().length, 7); assert.equal(lines(p, 'gn-off'), 0);
});

test('a year without enough data says so, and other text says nothing', async () => {
  const p = await open(sample());
  for (const [typed, text] of [['1969', 'The register has few medicines from before 1970. Try a later year.'], ['1900', 'The register has few medicines from before 1970. Try a later year.'], ['1899', ''], ['2027', ''], ['abcd', ''], ['19 5', ''], [' 1970 ', 'By the register, 200 active ingredients were on the market in 1970. 3 of them are gone.']]) {
    p.year(typed); assert.equal(p.text('gn-then'), text, typed); assert.equal(p.rows().length, typed.trim() === '1970' ? 3 : 7, typed);
  }
});

test('a year that the browser kept is read when the page opens', async () => {
  const p = await open(sample(), {typed: '2002'});
  assert.match(p.text('gn-then'), /in 2002\. 5 of them/);
});

test('a tap names the nearest line, of the chosen year when there is one, and a second tap clears it', async () => {
  const p = await open(sample());
  p.tap(0.5); assert.equal(p.text('gn-point'), 'Substance A| (Tuote A), 1965 to 2025'); assert.equal(lines(p, 'gn-pick'), 1);
  p.tap(0.5); assert.match(p.text('gn-point'), /^One line/); assert.equal(lines(p, 'gn-pick'), 0);
  p.tap(4.5); assert.equal(p.text('gn-point'), 'Substance D|, 1980 to 1990');
  p.tap(500); assert.equal(p.text('gn-point'), 'Substance G| (<b>x</b>, Toinen), 2001 to 2003');
  p.year('1975'); assert.match(p.text('gn-point'), /^One line/); p.tap(500); assert.match(p.text('gn-point'), /^Substance C.*from 1970, gone by 2020$/);
  assert.ok(!p.get('gn-picture').innerHTML.includes('<b>'));
});

test('Finnish: the names of the classification, and a Finnish name on the English page is marked', async () => {
  const fi = await open(sample(), {lang: 'fi'}); fi.year('1985');
  assert.equal(fi.text('gn-lead'), '7 vaikuttavaa ainetta on poistunut Suomen markkinoilta kokonaan.');
  assert.equal(fi.text('gn-then'), 'Rekisterin mukaan vuonna 1985 kaupan oli 200 vaikuttavaa ainetta. Niistä 5 on poistunut.');
  assert.equal(fi.rows()[0], 'Aine A|Tuote A|1965–2025'); assert.equal(fi.rows().at(-1), 'Aine C|Tuote C|vuodesta 1970, poistunut viimeistään 2020');
  assert.ok(fi.get('gn-list').find('span').every(n => !n.attrs.lang));
  const en = await open(sample());
  assert.deepEqual(en.get('gn-list').find('span').filter(n => n.attrs.lang).map(n => [n.textContent, n.attrs.lang]), [['Aine B', 'fi']]);
});

test('a file that does not fit shows the one neutral message', async () => {
  const wrong = [d => { d.v = 2; }, d => { d.day = '2026-13-01'; }, d => { d.medicines = []; }, d => { d.medicines[0].last = '2027-01-01'; }, d => { d.medicines[0].first = '2026-01-01'; }, d => { d.medicines[0].names = 'x'; }, d => { delete d.medicines[1].settled; },
    d => { d.medicines[1].fi = ''; }, d => { d.years.counts.pop(); }, d => { d.years.counts[15] = 4; }, d => { d.years.first = null; }, d => { d.source_metadata = null; }];
  for (const change of [null, ...wrong]) {
    const file = sample(); if (change) change(file);
    const p = await open(change ? file : null);
    assert.deepEqual([p.get('gn-app').hidden, p.get('gn-none').hidden, p.get('loading').hidden], [true, false, true], String(change));
  }
});

test('the built file passes the checks of the page', {skip: !fs.existsSync('site/gone.json') && 'no build'}, async () => {
  const file = JSON.parse(read('gone.json')), p = await open(file);
  assert.equal(p.get('gn-app').hidden, false); assert.equal(p.rows().length, file.medicines.length);
  for (const y of [1968, 1985, 2000, 2026]) { p.year(String(y)); const n = file.medicines.filter(m => Number(m.first.slice(0, 4)) <= y && y <= Number(m.last.slice(0, 4))).length; assert.equal(p.rows().length, n); assert.match(p.text('gn-then'), new RegExp(`\\b${n} of them`)); }
});
