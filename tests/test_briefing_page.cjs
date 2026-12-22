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
const sample = () => ({v: 1, archive_start: '2024-11-18', snapshot_date: '2026-12-22', source_metadata: {}, generated_at: 'x', last_checked: null, days: [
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
