// List prices on the medicine page (site/medicine.js): the price column, the same-size box, and when nothing is shown.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');

const NOW = Date.parse('2026-12-14T10:00:00Z');
function page(now = NOW, language = 'en') {
  class Clock extends Date { constructor(...a) { super(...(a.length ? a : [now])); } static now() { return now; } }
  const env = vm.createContext({Intl, Date: Clock, URLSearchParams, document: {documentElement: {dataset: {}}, getElementById: () => null}});
  vm.runInContext(['i18n.js', 'lib.js', 'medicine.js'].map(read).join('\n'), env);
  vm.runInContext(`language='${language}'`, env);
  return env;
}
const E = {NordicArticleNumber: '100001', name: 'Testol', strength: '5 mg', pack: '100 tabl', atc: 'N02BE01', impact: 'substitute', substitution_group: '0042',
  alternative_pack_size: 'same_size', same_size_alternatives: 2, other_size_alternatives: 1, same_size_holders: 1, other_packages_count: 3};
const pack = vnr => ({vnr, name: 'Testol ' + vnr, strength: '5 mg', pack: '100 tabl', company: 'Firma'});
const GROUPS = {'0042': {available: ['100002', '100003', '100004'].map(pack), short: [pack('100005')]}};
const CLASSES = {'100002': 'same', '100003': 'same', '100004': 'other', '100005': 'same'};
const PRICES = {'100001': 1815, '100002': 1799, '100003': 1849, '100004': 1883, '100005': 1500};
const data = (prices = PRICES, period = {from: '2026-12-01', to: '2026-12-14'}) => ({prices, price_period: period});

function markup(env, shard = data(), e = E) {
  env.__a = {shard, e, groups: GROUPS, classes: CLASSES};
  return vm.runInContext('impactMarkup(__a.e, __a.groups, {classes: __a.classes, price: priceData(__a.e, __a.shard)})', env).replace(/\u00a0/g, ' ');
}
const box = html => html.slice(0, html.indexOf('</section>'));
const cells = html => [...html.matchAll(/<td role="cell" class="alt-price[^"]*" data-price>(.*?)<\/td>/g)].map(m => m[1]);
const values = html => [...box(html).matchAll(/<dd[^>]*>(.*?)<\/dd>/g)].map(m => m[1]);

test('the box has this price and the range of the same-size packages without a reported shortage; the column has each price', () => {
  const html = markup(page());
  assert.deepEqual(values(html), ['€18.15', '€17.99–€18.49']);
  assert.match(box(html), /2 other packages of this size, no reported shortage/);
  assert.deepEqual(cells(html).sort(), ['€15.00', '€17.99', '€18.49', '€18.83']);
  assert.match(box(html), /1 Dec–14 Dec 2026/);
  assert.match(box(html), /CC BY 4\.0/);
  assert.doesNotMatch(html, /cheap|best|save/i);
  assert.equal(html.match(/price-note/g).length, 1);
});

test('Finnish form of a price and a range', () => {
  const html = markup(page(NOW, 'fi'));
  assert.deepEqual(values(html), ['18,15 €', '17,99–18,49 €']);
  assert.match(box(html), /1\.12\.–14\.12\.2026/);
});

test('nothing about prices after the period, before it, or without one', () => {
  for (const [now, shard] of [[Date.parse('2026-12-14T22:00:00Z'), data()], [Date.parse('2026-11-30T10:00:00Z'), data()], [NOW, data(PRICES, null)], [NOW, {}]]) {
    const html = markup(page(now), shard);
    assert.doesNotMatch(html, /price|€/);
  }
  assert.match(markup(page(Date.parse('2026-12-14T21:59:00Z'))), /€18\.15/);   // still 14 December in Helsinki
});

test('a self-care or unknown package (no entry) and a veterinary medicine show nothing', () => {
  const {'100001': _, ...others} = PRICES;
  assert.doesNotMatch(markup(page(), data(others)), /price|€/);
  const env = page();
  env.__a = {e: {...E, atc: 'QN02', impact: 'vet'}, shard: data()};
  assert.equal(vm.runInContext('priceData(__a.e, __a.shard)', env), null);
});

test('a missing price is a reason, never 0, and then no range is shown', () => {
  const html = markup(page(), data({...PRICES, '100003': null}));
  assert.deepEqual(values(html), ['€18.15', 'Range not shown: not every price is known']);
  assert.ok(cells(html).includes('Price not shown'));
  assert.deepEqual(values(markup(page(), data({...PRICES, '100001': null})))[0], 'Price not shown');
  const {'100002': _, ...without} = PRICES;   // a number that may not be named, such as one whose records disagree
  assert.deepEqual(values(markup(page(), data(without))), ['€18.15', 'Range not shown: not every price is known']);
  assert.doesNotMatch(markup(page(), data({...PRICES, '100001': null, '100003': null})), /€0|0\.00/);
});

test('one package in the range, and equal prices, give one price', () => {
  assert.deepEqual(values(markup(page(), data({...PRICES, '100002': 1849}))), ['€18.15', '€18.49']);
});

test('a page that stays open past the period drops every price', () => {
  const removed = [], classes = [];
  const env = page(Date.parse('2026-12-15T10:00:00Z'));
  env.__removed = removed;
  env.document.querySelectorAll = selector => selector === '[data-price]' ? [{remove: () => removed.push(1)}] : [{classList: {remove: c => classes.push(c)}}];
  env.__p = {price_period: {from: '2026-12-01', to: '2026-12-14'}};
  vm.runInContext('shard = __p; dropOldPrices()', env);
  assert.deepEqual([removed.length, classes], [1, ['has-price']]);
});
