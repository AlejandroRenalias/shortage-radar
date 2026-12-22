// The daily briefing page (site/briefing.js): the checks of the file, the days, the lists and the texts.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');

class Node {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.own = ''; this.className = ''; this.hidden = false; this.on = {}; this.value = ''; this.open = false; }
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

async function open(file, {lang = 'en', hash = '', wide = false} = {}) {
  const elements = {}, moves = [];
  const get = id => elements[id] ||= new Node('div');
  get('bf-none').hidden = get('bf-app').hidden = true;
  const document = {getElementById: get, createElement: t => new Node(t), documentElement: {dataset: {page: 'briefing'}, classList: {remove() {}}}, querySelector: () => null, querySelectorAll: () => []};
  const listeners = {};
  const env = vm.createContext({Intl, Date, URLSearchParams, document, location: {hash, pathname: '/briefing.html', search: ''}, history: {replaceState: (a, b, url) => moves.push(url)},
    addEventListener: (name, f) => { listeners[name] = f; }, matchMedia: query => ({matches: wide && query.includes('min-width')}), navigator: {language: lang}, localStorage: {getItem: () => lang, setItem() {}},
    fetch: url => url === 'briefing.json' && file ? Promise.resolve({ok: true, json: () => Promise.resolve(structuredClone(file))}) : Promise.reject(Error(url))});
  vm.runInContext(['i18n.js', 'lib.js', 'research.js', 'briefing.js'].map(read).join('\n'), env);
  await new Promise(resolve => setTimeout(resolve, 10));
  const lists = () => get('bf-lists').kids.flatMap(column => column.kids);
  return {env, get, moves, listeners, lists, list: key => lists().find(n => n.attrs['data-list'] === key), choose(day) { get('bf-day').value = day; get('bf-day').on.change(); }, run: code => vm.runInContext(code, env)};
}

test('the newest day is open, with its total and the four lists in order', async () => {
  const p = await open(sample());
  assert.equal(p.get('bf-app').hidden, false); assert.equal(p.get('bf-none').hidden, true); assert.equal(p.get('loading').hidden, true); assert.equal(p.get('bf-quiet').hidden, true);
  assert.equal(p.get('bf-total').textContent, 'On the list: 774 packages, 5 more than on 21 Dec 2026.');
  assert.deepEqual(p.get('bf-day').find('option').map(o => [o.value, o.textContent])[0], ['2026-12-22', 'Tue 22 Dec 2026']); assert.equal(p.get('bf-day').value, '2026-12-22');
  assert.deepEqual(p.lists().map(n => n.find('h2')[0].textContent), ['No interchangeable package in the data any more 1', 'New on the list 7', 'Estimated end moved 2', 'Left the list 2']);
  assert.deepEqual(p.get('bf-lists').kids.map(column => column.kids.length), [2, 2]);
});

test('a row has the product, its pack and company, and the date of that day', async () => {
  const p = await open(sample()), rows = key => p.list(key).find('li').map(li => li.textContent);
  assert.equal(rows('lost')[0], 'Vildagliptin + Metformin 50 mg / 1000 mg Tablet 4'); assert.equal(p.list('lost').find('a')[0].attrs.href, 'medicine.html?vnr=050912');
  assert.match(p.list('lost').textContent, /does not mean that there is no treatment/);
  assert.equal(rows('new')[0], 'Tuote 200000 5 mg 30 tablets, Firma Oy 15 Feb 2027 starts 28 Dec 2026'); assert.equal(rows('new')[1], 'Tuote 200001 5 mg Tablet, 2 packs, Firma Oy 15 Jan 2027');
  assert.deepEqual(rows('moved'), ['Tuote 400000 5 mg 30 tablets, Firma Oy 30 Apr 2027 +61 days', 'Tuote 400001 5 mg 30 tablets, Firma Oy 1 Jan 2027 −1 day']);
  assert.equal(rows('left')[0], 'Tuote 300000 5 mg 30 tablets, Firma Oy 31 Dec 2026');
});

test('five rows show, the rest is behind "Show all" with the number of the heading', async () => {
  const p = await open(sample()), [first, rest] = p.list('new').find('ul');
  assert.equal(first.kids.length, 5); assert.equal(rest.kids.length, 1); assert.equal(p.list('new').byClass('rs-more')[0].find('summary')[0].textContent, 'Show all 7');
  assert.equal(p.list('moved').byClass('rs-more').length, 0);
});

test('on a phone the first list with something in it is open, on a wide screen all are, and the choice of the reader stays', async () => {
  const p = await open(sample()), opened = q => q.lists().filter(n => n.open).map(n => n.attrs['data-list']);
  assert.deepEqual(opened(p), ['lost']); assert.deepEqual(opened(await open(sample(), {wide: true})), ['lost', 'new', 'moved', 'left']);
  assert.deepEqual(opened(await open(sample(), {hash: '#2026-12-19'})), ['left']);
  const box = p.list('left'); box.open = true; box.on.toggle(); const lost = p.list('lost'); lost.open = false; lost.on.toggle();
  p.choose('2026-12-19'); assert.deepEqual(opened(p), ['left']);
  p.choose('2026-12-22'); assert.deepEqual(opened(p), ['left']);
});

test('a day without changes says so, and a list without rows cannot be opened', async () => {
  const p = await open(sample()); p.choose('2026-12-21');
  assert.equal(p.get('bf-quiet').hidden, false); assert.equal(p.get('bf-total').textContent, 'On the list: 769 packages, as many as on 19 Dec 2026.');
  assert.deepEqual(p.lists().map(n => [n.tag, n.className, n.byClass('bf-n')[0].textContent]), Array(4).fill(['div', 'bf-zero', '0']));
  p.choose('2026-12-19'); assert.equal(p.get('bf-quiet').hidden, true); assert.equal(p.get('bf-total').textContent, 'On the list: 769 packages, 1 fewer than on 18 Dec 2026.');
  assert.match(p.lists()[3].textContent, /VNR 300002 5 mg/);
});

test('the address names the day; a day that is not in the file is the newest one', async () => {
  const p = await open(sample(), {hash: '#2026-12-19'});
  assert.equal(p.get('bf-day').value, '2026-12-19'); p.choose('2026-12-21'); p.choose('2026-12-22'); assert.deepEqual(p.moves, ['#2026-12-21', '/briefing.html']);
  p.env.location.hash = '#2026-12-19'; p.listeners.hashchange(); assert.equal(p.get('bf-day').value, '2026-12-19');
  for (const hash of ['#2020-01-01', '#<b>', '']) assert.equal((await open(sample(), {hash})).get('bf-day').value, '2026-12-22', hash);
});

test('the page is in Finnish too', async () => {
  const p = await open(sample(), {lang: 'fi'});
  assert.equal(p.get('bf-total').textContent, 'Listalla 774 pakkausta, 5 enemmän kuin 21.12.2026.'); assert.equal(p.get('bf-day').find('option')[0].textContent, 'ti 22.12.2026');
  assert.deepEqual(p.lists().map(n => n.find('h2')[0].textContent), ['Aineistosta ei enää löydy vaihtokelpoista pakkausta 1', 'Uudet listalla 7', 'Arvioitu päättyminen siirtyi 2', 'Poistuneet listalta 2']);
  assert.match(p.list('lost').textContent, /Vildagliptiini \+ metformiini 50 mg \/ 1000 mg/); assert.match(p.list('moved').textContent, /\+61 päivää/); assert.match(p.list('new').textContent, /alkaa 28\.12\.2026/);
});

test('a file that is missing or not as expected shows the one neutral message', async () => {
  const wrong = [d => { d.v = 2; }, d => { d.days = []; }, d => { d.snapshot_date = '2026-12-21'; }, d => { d.days[0].listed = 775; }, d => { d.days.splice(1, 1); }, d => { d.days[0].new[0].vnr = '<b>'; }, d => { d.days[0].new[0].end = 'soon'; },
    d => { d.days[0].moved[0].days = 60; }, d => { d.days[0].left[0].packs = 0; }, d => { d.days[0].lost[0].name = 'x'; }, d => { d.days[0].extra = 1; }, d => { d.days[0].new[0].pack = {en: '1'}; }];
  for (const change of [null, ...wrong]) {
    let file = null;
    if (change) { file = sample(); change(file); }
    const p = await open(file);
    assert.equal(p.get('bf-none').hidden, false, String(change)); assert.equal(p.get('bf-app').hidden, true, String(change)); assert.equal(p.get('loading').hidden, true);
  }
});

test('the built file passes the checks of the page', {skip: !fs.existsSync('site/briefing.json')}, async () => {
  const p = await open(JSON.parse(read('briefing.json')));
  assert.equal(p.get('bf-app').hidden, false);
  for (const o of p.get('bf-day').find('option')) { p.choose(o.value); assert.equal(p.lists().length, 4); }
});
