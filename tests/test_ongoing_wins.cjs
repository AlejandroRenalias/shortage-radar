// An ongoing notice stands for its package even when a newer upcoming notice of the same VNR exists (review of the two-notices fix, fixture VNR 068937).
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const read = name => fs.readFileSync('site/' + name, 'utf8');
const VNR = '068937';
// The real notice of the capture of 2 Dec 2026, and the reviewer's newer upcoming one.
function notices() {
  const [head, ...lines] = fs.readFileSync('data/snapshots/2026-12-02.txt', 'utf8').replace(/^﻿/, '').trim().split(/\r?\n/);
  const cells = line => line.replace(/^"|"$/g, '').split(/"?;"?/);
  const row = cells(lines.find(line => line.replace(/^"/, '').startsWith(VNR)));
  const ongoing = {...Object.fromEntries(cells(head).map((k, i) => [k, row[i]])), name: 'Galantamin Orion', atc: 'N06DA04', first_seen: '2026-12-02', last_seen: '2026-12-03'};
  const upcoming = {...ongoing, Valid: 'E', UnavailableFrom: '2026-12-10', EndingDate: '2026-12-31', DateOfTheNotification: '2026-12-02', Company: 'Review Fixture Oy', first_seen: '2026-12-03'};
  assert.equal(ongoing.Valid, 'K'); assert.equal(ongoing.EndingDate, '2027-02-15');
  return [ongoing, upcoming];
}
function load(scripts, search = '', events = []) {
  const elements = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', hidden: true, href: '', value: '', checked: false, open: false, dataset: {}, parentElement: {}, addEventListener() {}, setAttribute() {}, blur() {}};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {add() {}, remove() {}, toggle() {}}}, querySelector: () => ({}), querySelectorAll: () => []};
  const env = vm.createContext({Intl, Date, URLSearchParams, URL, setTimeout, clearTimeout, matchMedia: () => ({matches: false}), document, navigator: {language: 'en'}, localStorage: {getItem: () => null, setItem() {}},
    // The everyday words are read, without a group: "0 packages" is an answer only then.
    fetch: url => Promise.resolve({ok: true, json: () => Promise.resolve(url === 'words.json' ? {v: 2, not_names: [], names: {}, limits: {}, medicines: [], groups: []} : {events, snapshot_date: '2026-12-03'})}), location: {search, href: 'https://example.test/page' + search}, history: {replaceState() {}}, window: {addEventListener() {}}});
  vm.runInContext(['i18n.js', 'lib.js', ...scripts].map(read).join('\n'), env);
  return [env, get];
}

test('the current list keeps the package, with the ongoing estimate; the upcoming filter does not take it', async () => {
  for (const events of [notices(), notices().reverse()]) {
    for (const [status, count] of [['', '1 package'], ['now', '1 package'], ['soon', '0 packages']]) {
      const [, get] = load(['words.js', 'shortages.js'], `?q=${VNR}&asof=2026-12-03${status ? '&status=' + status : ''}`, events);
      await new Promise(resolve => setTimeout(resolve, 20));
      assert.equal(get('result-count').textContent, count, status);
      if (count === '1 package') { assert.match(get('list').innerHTML, /15 Feb 2027/); assert.doesNotMatch(get('list').innerHTML, /31 Dec 2026/); }
    }
  }
});

test('the package page and the history card check use the ongoing notice; the other keeps its estimate', () => {
  const [env] = load([]);
  for (const events of [notices(), notices().reverse()]) {
    const found = env.lookup(VNR, {events});
    assert.equal(found.state, 'now');
    assert.deepEqual(Array.from(found.events, e => e.EndingDate), ['2027-02-15', '2026-12-31']);
    assert.equal(env.onePerVnr(events)[0].EndingDate, '2027-02-15');
  }
  const page = {events: notices(), generated_at: 'x', snapshot_date: '2026-12-03'};
  const card = {notices: 2, first_seen: '2026-12-02', episodes: [{last_seen: '2026-12-03'}], left: null, end: {estimate: '2027-02-15'}};
  const [medicine] = load(['medicine.js']);
  vm.runInContext(`vnr = '${VNR}'`, medicine);
  assert.equal(medicine.agrees(card, page, {built: 'x', snapshot_date: '2026-12-03'}), true);
  assert.equal(medicine.agrees({...card, end: {estimate: '2026-12-31'}}, page, {built: 'x', snapshot_date: '2026-12-03'}), false);
});

test('the home search gives one card for the package, with the ongoing status and estimate, in either notice order', () => {
  for (const events of [notices(), notices().reverse()]) {
    const [env] = load(['words.js', 'boxes.js', 'patient.js'], '', events);
    for (const query of [VNR, 'Galantamin Orion']) {
      const items = env.answerFor(query, events, [], null);
      assert.deepEqual(Array.from(items, i => [i.state, i.e.NordicArticleNumber, i.e.EndingDate]), [['shortage', VNR, '2027-02-15']], query);
      assert.doesNotMatch(items.map((item, i) => env.cardMarkup(item, i)).join(''), /31 Dec 2026/);
    }
  }
});

for (const [current, old, name, start, end, reported, historical] of [
  ['421130', '522103', 'Estradot', '2026-05-04', '2026-12-23', '2026-05-04', true],
  ['518479', '541749', 'Olanzapine Viatris', '2026-08-29', '2027-08-30', '2026-04-01', false]
]) {
  test(name + ': a current or old number finds the ongoing notice under the old number', () => {
    const active = {NordicArticleNumber: old, package_vnr: current, package_aliases: [old], name,
      Valid: 'K', UnavailableFrom: start, EndingDate: end, DateOfTheNotification: reported};
    const past = historical ? [{...active, NordicArticleNumber: current, UnavailableFrom: '2026-11-05',
      EndingDate: '2026-12-02', DateOfTheNotification: '2026-11-05', removed_on: '2026-12-03'}] : [];
    const [env] = load(['words.js', 'boxes.js', 'patient.js']);
    for (const vnr of [current, old]) {
      const items = env.answerFor(vnr, [active], past, null);
      assert.deepEqual(Array.from(items, item => [item.state, item.e?.NordicArticleNumber, item.e?.EndingDate]),
        [['shortage', old, end]], vnr);
      const found = env.lookup(vnr, {events: vnr === current ? past : [active], linked_events: vnr === current ? [active] : past});
      assert.equal(found.state, 'now', vnr);
      assert.equal(found.events[0], active);
    }
  });
}
