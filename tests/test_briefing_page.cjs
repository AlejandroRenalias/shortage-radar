// The daily briefing page (site/briefing.js): the checks of the file, the days, the lists and the texts.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');

class Node {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.own = ''; this.className = ''; this.hidden = false; this.on = {}; this.value = ''; this.open = false; this.dataset = {}; }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === 'value') this.value = String(v); }
  addEventListener(name, f) { this.on[name] = f; }
  appendChild(n) { this.kids.push(n); return n; }
  replaceChildren(...n) { this.kids = n; this.own = ''; }
  set textContent(v) { this.kids = []; this.own = String(v); }
  get textContent() { return [this.own, ...this.kids.map(k => k.textContent)].filter(Boolean).join(' ').replace(/\u00a0/g, ' '); }
  all() { return this.kids.flatMap(k => [k, ...k.all()]); }
  find(tag) { return this.all().filter(n => n.tag === tag); }
  byClass(c) { return this.all().filter(n => n.className.split(' ').includes(c)); }
}
const product = (vnr, more) => ({vnr, name: 'Tuote ' + vnr, strength: '5 mg', form: 'tabletti', pack: {en: '30 tablets', fi: '30 tablettia'}, company: 'Firma Oy', packs: 1, ...more});
const many = (n, more) => Array.from({length: n}, (_, i) => product(String(100000 + i), more));
const sample = () => ({v: 1, archive_start: '2024-11-18', snapshot_date: '2026-12-22', source_metadata: {}, generated_at: 'x', last_checked: null, month: null, leaving: null, days: [
  {date: '2026-12-22', after: '2026-12-21', before: 769, listed: 774, left: [product('300000', {end: '2026-12-31'}), product('300001', {end: '2026-12-21'})],
    lost: [{vnr: '050912', name: {fi: 'Vildagliptiini + metformiini', en: 'Vildagliptin + Metformin'}, strength: '50 mg / 1000 mg', form: 'tabletti', packs: 4}],
    new: [product('200000', {start: '2026-12-28', end: '2027-02-15'}), product('200001', {start: '2026-12-22', end: '2027-01-15', packs: 2, pack: null}), ...many(4, {start: '2026-12-01', end: '2027-01-10'})],
    moved: [product('400000', {was: '2027-02-28', end: '2027-04-30', days: 61}), product('400001', {was: '2027-01-02', end: '2027-01-01', days: -1})]},
  {date: '2026-12-21', after: '2026-12-19', before: 769, listed: 769, lost: [], new: [], moved: [], left: []},
  {date: '2026-12-19', after: '2026-12-18', before: 770, listed: 769, lost: [], new: [], moved: [], left: [product('300002', {end: '2027-01-31', name: ''})]}]});

async function open(file, {lang = 'en', hash = '', now = '2026-12-30T10:00:00Z'} = {}) {
  const elements = {}, moves = [];
  const get = id => elements[id] ||= new Node('div');
  get('bf-none').hidden = get('bf-app').hidden = true;
  const document = {getElementById: get, createElement: t => new Node(t), documentElement: {dataset: {page: 'briefing'}, classList: {remove() {}}}, querySelector: () => null, querySelectorAll: () => []};
  const listeners = {};
  class Clock extends Date { constructor(...a) { super(...(a.length ? a : [now])); } }
  const env = vm.createContext({Intl, Date: Clock, URLSearchParams, document, location: {hash, pathname: '/briefing.html', search: ''}, history: {replaceState: (a, b, url) => moves.push(url)},
    addEventListener: (name, f) => { listeners[name] = f; }, navigator: {language: lang}, localStorage: {getItem: () => lang, setItem() {}},
    fetch: url => url === 'briefing.json' && file ? Promise.resolve({ok: true, json: () => Promise.resolve(structuredClone(file))}) : Promise.reject(Error(url))});
  vm.runInContext(['i18n.js', 'lib.js', 'research.js', 'briefing.js'].map(read).join('\n'), env);
  await new Promise(resolve => setTimeout(resolve, 10));
  const lists = () => get('bf-lists').kids.flatMap(column => column.kids);
  return {env, get, moves, listeners, lists, list: key => lists().find(n => n.attrs['data-list'] === key), press: (id, times = 1) => { for (let i = 0; i < times; i++) get(id).on.click(); }, off: () => ['bf-prev', 'bf-next'].map(id => get(id).attrs['aria-disabled']), run: code => vm.runInContext(code, env)};
}

test('the newest day is open: its change is the heading, then the total and the lists in order', async () => {
  const p = await open(sample());
  assert.equal(p.get('bf-app').hidden, false); assert.equal(p.get('bf-none').hidden, true); assert.equal(p.get('loading').hidden, true); assert.equal(p.get('bf-quiet').hidden, true);
  assert.equal(p.get('bf-day').textContent, 'Tue 22 Dec 2026'); assert.equal(p.get('bf-step').dataset.ready, 'true');
  assert.equal(p.get('bf-headline').textContent, '5 more packages on the shortage list'); assert.equal(p.get('bf-total').textContent, '774 packages in all. The number on 21 Dec 2026 was 769.');
  assert.deepEqual(p.lists().map(n => n.find('h2')[0].textContent), ['No interchangeable package in the data any more', 'New on the list 7', 'Estimated end moved 2', 'Left the list 2']);
  assert.deepEqual(p.get('bf-lists').kids.map(column => column.kids.length), [2, 2]);
});

test('only the day of the reader is called today', async () => {
  for (const [now, text] of [['2026-12-22T10:00:00Z', 'Tue 22 Dec 2026, today'], ['2026-12-21T22:30:00Z', 'Tue 22 Dec 2026, today'], ['2026-12-22T22:30:00Z', 'Tue 22 Dec 2026']]) assert.equal((await open(sample(), {now})).get('bf-day').textContent, text, now);
});

test('a row has the product, its pack and company, and the date of that day', async () => {
  const p = await open(sample()), rows = key => p.list(key).find('li').map(li => li.textContent);
  assert.equal(rows('lost')[0], 'Vildagliptin + Metformin 50 mg / 1000 mg Tablet, 4 packages on the list'); assert.equal(p.list('lost').find('a')[0].attrs.href, 'medicine.html?vnr=050912');
  assert.match(p.list('lost').textContent, /does not mean that there is no treatment/);
  assert.equal(rows('new')[0], 'Tuote 200000 5 mg 30 tablets, Firma Oy 15 Feb 2027 starts 28 Dec'); assert.equal(rows('new')[1], 'Tuote 200001 5 mg Tablet, 2 packs, Firma Oy 15 Jan 2027');
  assert.deepEqual(rows('moved'), ['Tuote 400000 5 mg 30 tablets, Firma Oy 30 Apr 2027 +61 days', 'Tuote 400001 5 mg 30 tablets, Firma Oy 1 Jan 2027 −1 day']);
  assert.equal(rows('left')[0], 'Tuote 300000 5 mg 30 tablets, Firma Oy 31 Dec 2026');
});

test('three rows show, the rest is behind "Show all" with the number of the heading', async () => {
  const p = await open(sample()), [first, rest] = p.list('new').find('ul');
  assert.equal(first.kids.length, 3); assert.equal(rest.kids.length, 3); assert.equal(p.list('new').byClass('rs-more')[0].find('summary')[0].textContent, 'Show all 7');
  assert.equal(p.list('moved').byClass('rs-more').length, 0);
});

test('the arrows go one saved day back or on and stop at both ends', async () => {
  const p = await open(sample()), day = () => p.get('bf-day').textContent;
  assert.deepEqual(p.off(), ['false', 'true']); p.press('bf-next'); assert.equal(day(), 'Tue 22 Dec 2026');
  p.press('bf-prev'); assert.equal(day(), 'Mon 21 Dec 2026'); assert.deepEqual(p.off(), ['false', 'false']);
  p.press('bf-prev', 3); assert.equal(day(), 'Sat 19 Dec 2026'); assert.deepEqual(p.off(), ['true', 'false']);
  p.press('bf-next', 2); assert.equal(day(), 'Tue 22 Dec 2026'); assert.deepEqual(p.moves, ['#2026-12-21', '#2026-12-19', '#2026-12-21', '/briefing.html']);
});

// ---- The two blocks of the newest day
const going = (vnr, more) => ({vnr, name: 'Tuote ' + vnr, strength: '5 mg', form: 'tabletti', pack: {en: '30 tablets', fi: '30 tablettia'}, substance: {fi: 'testiini', en: 'Testine'}, packs: 1, exit: '2026-12-31', end: null, last: false, page: true, atc: '', ...more});
const full = () => ({...sample(),
  month: {end: '2026-12-31', from: '2026-12-01', same: many(14).map((r, i) => ({...r, packs: i ? 1 : 3, pack: i ? r.pack : null})), later: [product('500000', {end: '2027-12-31', days: 365}), product('500001', {end: '2027-01-31', days: 31})], earlier: [],
    renewed: [product('500002', {end: '2027-06-01'})], left: [product('500003', {on: '2026-12-16'}), product('500004', {on: '2026-12-10'})]},
  leaving: {day: '2026-12-22', until: '2027-01-05', since: '2026-12-15', ahead: [going('600000', {last: true, page: false}), going('600001', {last: true, exit: '2027-01-01', end: '2027-01-31'}), ...['02', '03', '04', '05'].map(n => going('6000' + n, {exit: '2027-01-02'}))],
    past: [going('600010', {exit: '2026-12-16'})]}});

test('the month block has a square for each package and a line for each answer that opens its packages', async () => {
  const p = await open(full()), block = p.list('month'), states = block.byClass('bf-state');
  assert.equal(block.find('h2')[0].textContent, 'What happened to the 31 December dates?'); assert.match(block.textContent, /On 1 December, 21 packages had 31 December as the estimated end/);
  assert.deepEqual(block.byClass('bf-squares')[0].kids.map(i => i.className), [...Array(16).fill('bf-same'), 'bf-later', 'bf-later', 'bf-renewed', 'bf-left', 'bf-left']); assert.equal(block.byClass('bf-squares')[0].attrs['aria-hidden'], 'true');
  assert.deepEqual(states.map(s => s.find('summary')[0].textContent), ['16 still have 31 December', '2 have a later date now', '1 has another notice now', '2 are no longer on the list']);
  assert.equal(states[0].find('ul')[0].kids.length, 10); assert.equal(states[0].byClass('rs-more')[0].find('summary')[0].textContent, 'Show all 16');
  assert.match(states[1].find('li')[0].textContent, /Tuote 500000 5 mg 30 tablets, Firma Oy 31 Dec 2027 \+365 days/); assert.match(states[3].find('li')[0].textContent, /16 Dec 2026$/);
});

test('the packages that leave the market: the last of their substance are open, one without a page has no link', async () => {
  const p = await open(full()), block = p.list('leaving'), [first, rest] = block.find('ul');
  assert.equal(block.find('h2')[0].textContent, 'Leaving the market by 5 January 6'); assert.equal(first.kids.length, 2); assert.equal(rest.kids.length, 4);
  assert.equal(block.byClass('rs-lh')[0].textContent, 'Last packages of the active ingredient Date in the register');
  assert.deepEqual(first.kids.map(li => [li.textContent, li.find('a').length]), [['Tuote 600000 5 mg 30 tablets, Testine 31 Dec 2026', 0], ['Tuote 600001 5 mg 30 tablets, Testine, shortage estimated to end 31 Jan 2027 1 Jan 2027', 1]]);
  assert.equal(block.byClass('bf-gone')[0].find('summary')[0].textContent, 'Left the market after 15 December 1'); assert.match(block.textContent, /ask your pharmacist in good time/);
  const other = full(); other.leaving.ahead[0].atc = 'A10AE05';
  assert.deepEqual((await open(other)).list('leaving').find('ul')[0].kids.map(li => li.find('a')[0].attrs.href), ['substance.html?atc=A10AE05&vnr=600000', 'medicine.html?vnr=600001'], 'a package without a page of its own opens that of its substance');
  const file = full(); file.leaving.ahead.forEach(r => { r.last = false; }); file.leaving.past = [];
  const q = (await open(file)).list('leaving'); assert.equal(q.byClass('rs-lh')[0].textContent, 'Medicine Date in the register'); assert.equal(q.find('ul')[0].kids.length, 3); assert.equal(q.byClass('bf-gone').length, 0);
});

test('the two blocks stand on the newest day only, before its lists', async () => {
  const p = await open(full()), order = () => p.lists().map(n => n.attrs['data-list']);
  assert.deepEqual(order(), ['lost', 'month', 'leaving', 'new', 'moved', 'left']); p.press('bf-prev'); assert.deepEqual(order(), ['new', 'moved', 'left']);
  const none = full(); none.month = none.leaving = null; assert.deepEqual((await open(none)).lists().map(n => n.attrs['data-list']), ['lost', 'new', 'moved', 'left']);
  const fi = await open(full(), {lang: 'fi'}); assert.equal(fi.list('month').find('h2')[0].textContent, 'Mitä tapahtui 31.12. päättymisarvioille?'); assert.equal(fi.list('leaving').find('h2')[0].textContent, 'Poistuu kaupasta viimeistään 5.1. 6');
  assert.deepEqual(fi.list('month').byClass('bf-state').map(s => s.find('summary')[0].textContent), ['16 pakkauksella arvio on yhä 31.12.', '2 pakkauksella arvio on siirtynyt myöhemmäksi', '1 pakkauksesta on nyt toinen ilmoitus', '2 pakkausta ei ole enää listalla']);
  // On the date itself a package that the register still has on the market is one that leaves.
  const today = full(); today.leaving.ahead[0].exit = '2026-12-22'; assert.equal((await open(today)).list('leaving').find('ul')[0].kids.length, 2);
});

const PART = 'A part of this page could not be loaded.';
test('a block that is not as expected, or not in the file, is left out; the day stays and says that a part did not load', async () => {
  for (const change of [d => { d.month.later[0].days = 364; }, d => { d.month.extra = 1; }, d => { d.month.left[0].on = ''; }, d => { d.month.same = d.month.later = d.month.renewed = d.month.left = []; }, d => { d.leaving.ahead[0].exit = '2026-12-21'; },
    d => { d.leaving.past[0].exit = '2026-12-15'; }, d => { d.leaving.ahead[1].end = '2026-12-31'; }, d => { d.leaving.ahead[0].last = 1; }, d => { d.leaving.ahead[0].atc = null; }, d => { d.leaving.ahead[0].substance = 'x'; }, d => { delete d.month; }, d => { delete d.leaving; }]) {
    const file = full(); change(file); const p = await open(file), block = String(change).includes('d.month') ? 'month' : 'leaving';
    assert.equal(p.lists()[0].textContent, PART, String(change));
    assert.deepEqual(p.lists().slice(1).map(n => n.attrs['data-list']), ['lost', 'month', 'leaving', 'new', 'moved', 'left'].filter(x => x !== block), String(change)); assert.equal(p.get('bf-none').hidden, true);
    // An earlier day never has the two blocks, so nothing is missing there.
    p.press('bf-prev'); assert.ok(!p.get('bf-lists').textContent.includes(PART));
  }
  // `null` is a block with nothing to show.
  for (const key of ['month', 'leaving']) { const file = full(); file[key] = null; assert.ok(!(await open(file)).get('bf-lists').textContent.includes(PART), key); }
});

test('a day without changes says so, and a list without rows is a line with 0', async () => {
  const p = await open(sample()); p.press('bf-prev');
  assert.equal(p.get('bf-quiet').hidden, false); assert.equal(p.get('bf-headline').textContent, 'The number of packages on the shortage list did not change');
  assert.deepEqual(p.lists().map(n => [n.attrs['data-list'], n.className, n.byClass('bf-n')[0].textContent, n.find('li').length]), ['new', 'moved', 'left'].map(key => [key, 'bf-zero', '0', 0]));
  p.press('bf-prev'); assert.equal(p.get('bf-quiet').hidden, true); assert.equal(p.get('bf-headline').textContent, '1 fewer package on the shortage list');
  assert.match(p.list('left').textContent, /VNR 300002 5 mg/); assert.equal(p.list('lost'), undefined);
});

test('the address names the day; a day that is not in the file is the newest one', async () => {
  const p = await open(sample(), {hash: '#2026-12-19'}), day = q => q.get('bf-day').textContent;
  assert.equal(day(p), 'Sat 19 Dec 2026'); p.env.location.hash = '#2026-12-21'; p.listeners.hashchange(); assert.equal(day(p), 'Mon 21 Dec 2026');
  for (const hash of ['#2020-01-01', '#<b>', '']) assert.equal(day(await open(sample(), {hash})), 'Tue 22 Dec 2026', hash);
});

test('the page is in Finnish too', async () => {
  const p = await open(sample(), {lang: 'fi'});
  assert.equal(p.get('bf-headline').textContent, 'Fimean listalla 5 pakkausta enemmän'); assert.equal(p.get('bf-total').textContent, 'Yhteensä 774 pakkausta. Määrä 21.12.2026 oli 769.'); assert.equal(p.get('bf-day').textContent, 'ti 22.12.2026');
  assert.deepEqual(p.lists().map(n => n.find('h2')[0].textContent), ['Aineistosta ei enää löydy vaihtokelpoista pakkausta', 'Uudet listalla 7', 'Arvioitu päättyminen siirtyi 2', 'Poistuneet listalta 2']);
  assert.match(p.list('lost').textContent, /Vildagliptiini \+ metformiini 50 mg \/ 1000 mg Tabletti, 4 pakkausta listalla/); assert.match(p.list('moved').textContent, /\+61 päivää/); assert.match(p.list('new').textContent, /alkaa 28\.12\./);
  p.press('bf-prev', 2); assert.equal(p.get('bf-headline').textContent, 'Fimean listalla 1 pakkaus vähemmän');
});

test('a file that is missing or not as expected shows the one neutral message', async () => {
  const wrong = [d => { d.v = 2; }, d => { d.days = []; }, d => { d.snapshot_date = '2026-12-21'; }, d => { d.days[0].listed = 775; }, d => { d.days.splice(1, 1); }, d => { d.days[0].new[0].vnr = '<b>'; }, d => { d.days[0].new[0].end = 'soon'; },
    d => { d.days[0].moved[0].days = 60; }, d => { d.days[0].left[0].packs = 0; }, d => { d.days[0].lost[0].name = 'x'; }, d => { d.days[0].extra = 1; }, d => { d.days[0].new[0].pack = {en: '1'}; }];
  for (const change of [null, ...wrong]) {
    let file = null;
    if (change) { file = sample(); change(file); }
    const p = await open(file);
    assert.equal(p.get('bf-none').hidden, false, String(change)); assert.equal(p.get('bf-app').hidden, true, String(change)); assert.equal(p.get('bf-step').hidden, true); assert.equal(p.get('bf-headline').textContent, ''); assert.equal(p.get('loading').hidden, true);
  }
});

test('the built file passes the checks of the page', {skip: !fs.existsSync('site/briefing.json')}, async () => {
  const p = await open(JSON.parse(read('briefing.json')));
  assert.equal(p.get('bf-app').hidden, false);
  for (let i = 1; p.get('bf-prev').attrs['aria-disabled'] === 'false'; i++) { assert.ok(i < 20 && p.lists().length >= 3); p.press('bf-prev'); }
});
