// Price per tablet or capsule on the medicine page (site/medicine.js): the price box only, from one value per package.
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
const E = {NordicArticleNumber: '100001', name: 'Testol', strength: '5 mg', pack: '98', pack_label: {en: '98 tablets', fi: '98 tablettia'}, atc: 'N02BE01', impact: 'substitute', substitution_group: '0042',
  alternative_pack_size: 'same_size', same_size_alternatives: 2, other_size_alternatives: 1, same_size_holders: 1, other_packages_count: 3};
const pack = vnr => ({vnr, name: 'Testol ' + vnr, strength: '5 mg', pack: '100', company: 'Firma'});
const GROUPS = {'0042': {available: ['100002', '100003', '100004'].map(pack), short: [pack('100005')]}};
const CLASSES = {'100002': 'same', '100003': 'same', '100004': 'other', '100005': 'same'};
const PRICES = {'100001': 814, '100002': 863, '100003': 5575, '100004': 1883, '100005': 1500};
// count, price in thousandths of a euro (list price / count, rounded), kind: made by the build, only read here
const UNITS = {'100001': [98, 83, 'tablet'], '100002': [100, 86, 'tablet'], '100003': [98, 569, 'tablet'], '100004': [100, 188, 'tablet'], '100005': [100, 150, 'tablet']};
const data = (units = UNITS, prices = PRICES, period = {from: '2026-12-01', to: '2026-12-14'}) => ({prices, units, price_period: period});

function markup(env, shard = data(), e = E) {
  env.__a = {shard, e, groups: GROUPS, classes: CLASSES};
  return vm.runInContext('[pricesMarkup, impactMarkup].map(part => part(__a.e, __a.groups, {classes: __a.classes, price: priceData(__a.e, __a.shard)})).join("")', env).replace(/ /g, ' ');
}
const box = html => html.slice(0, html.indexOf('</section>'));
const text = html => html.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ');
const units = html => [...box(html).matchAll(/<span class="price-unit">(.*?)<\/span>/g)].map(m => m[1]);
const counts = html => [...box(html).matchAll(/<span class="price-count">(.*?)<\/span>/g)].map(m => m[1]);

test('Finnish: the unit price of this package and of the range, and the count line when the counts differ', () => {
  const html = markup(page(NOW, 'fi'));
  assert.deepEqual(units(html), ['0,083 € / tabletti', '0,086–0,569 € / tabletti']);
  assert.deepEqual(counts(html), ['Pakkauksissa 98–100 tablettia']);
  assert.match(box(html), /Hinta tabletilta tai kapselilta, ei annokselta\./);
  assert.equal(text(box(html)).match(/ei annokselta/g).length, 1);
  assert.match(box(html), /listahinta|Listahinnat ajalle/);
  assert.equal(html.match(/price-note/g).length, 1);
});

test('English: per tablet, with the count line', () => {
  const html = markup(page());
  assert.deepEqual(units(html), ['€0.083 / tablet', '€0.086–€0.569 / tablet']);
  assert.deepEqual(counts(html), ['Packs of 98–100 tablets']);
  assert.match(box(html), /Price per tablet or capsule, not per dose\./);
  assert.equal(text(box(html)).match(/not per dose/g).length, 1);
});

test('capsule wording, Finnish and English', () => {
  const caps = Object.fromEntries(Object.entries(UNITS).map(([v, [n, m]]) => [v, [n, m, 'capsule']]));
  const fi = markup(page(NOW, 'fi'), data(caps), {...E, pack_label: {en: '98 capsules', fi: '98 kapselia'}});
  assert.deepEqual(units(fi), ['0,083 € / kapseli', '0,086–0,569 € / kapseli']);
  assert.deepEqual(counts(fi), ['Pakkauksissa 98–100 kapselia']);
  assert.match(box(fi), /Hinta tabletilta tai kapselilta, ei annokselta\./);
  const en = markup(page(), data(caps));
  assert.deepEqual(units(en), ['€0.083 / capsule', '€0.086–€0.569 / capsule']);
  assert.deepEqual(counts(en), ['Packs of 98–100 capsules']);
  assert.match(box(en), /Price per tablet or capsule, not per dose\./);
});

test('the count line counts the other packages only: the same packages as the euro and unit ranges beside it', () => {
  // this package has 98, the one other pack has 100 (like VNR 468028): the line must not say 98–100 under "1 other pack"
  const groups = {'0042': {available: [pack('100002')], short: []}};
  const env = page(NOW, 'fi');
  env.__a = {shard: data(), e: {...E, same_size_alternatives: 1}, groups, classes: {'100002': 'same'}};
  const html = vm.runInContext('[pricesMarkup, impactMarkup].map(part => part(__a.e, __a.groups, {classes: __a.classes, price: priceData(__a.e, __a.shard)})).join("")', env).replace(/\u00a0/g, ' ');
  assert.deepEqual(counts(html), []);
  assert.deepEqual(units(html), ['0,083 € / tabletti', '0,086 € / tabletti']);
  // the other packs differ among themselves: their counts, not this package's
  const wide = {...UNITS, '100002': [90, 86, 'tablet'], '100003': [100, 569, 'tablet']};
  assert.deepEqual(counts(markup(page(NOW, 'fi'), data(wide))), ['Pakkauksissa 90–100 tablettia']);
  const inside = {...UNITS, '100001': [50, 83, 'tablet'], '100002': [90, 86, 'tablet'], '100003': [100, 569, 'tablet']};
  assert.deepEqual(counts(markup(page(NOW, 'fi'), data(inside))), ['Pakkauksissa 90–100 tablettia']);
});

test('a unit range never prints the same value twice', () => {
  const same = {...UNITS, '100002': [100, 1000, 'tablet'], '100003': [100, 1000, 'tablet']};
  assert.deepEqual(units(markup(page(NOW, 'fi'), data(same)))[1], '1,00 € / tabletti');
  assert.deepEqual(units(markup(page(), data(same)))[1], '€1.00 / tablet');
  const one = {...UNITS, '100002': [100, 86, 'tablet'], '100003': [100, 86, 'tablet']};
  assert.deepEqual(units(markup(page(NOW, 'fi'), data(one)))[1], '0,086 € / tabletti');
});

test('a range with one count has no count line', () => {
  const same = Object.fromEntries(Object.entries(UNITS).map(([v, [n, m, k]]) => [v, [98, m, k]]));
  const html = markup(page(), data(same));
  assert.equal(units(html).length, 2);
  assert.deepEqual(counts(html), []);
});

test('the range shows a unit range only when every package in it has a safe count', () => {
  const {'100003': _, ...missing} = UNITS;
  const html = markup(page(), data(missing));
  assert.deepEqual(units(html), ['€0.083 / tablet']);      // this package keeps its own
  assert.deepEqual(counts(html), []);
  assert.match(box(html), /€8\.14/);
  assert.match(box(html), /€8\.63–€55\.75/);
  // another kind in the range: capsules and tablets are not one range
  assert.deepEqual(units(markup(page(), data({...UNITS, '100003': [98, 569, 'capsule']}))), ['€0.083 / tablet']);
});

test('without a count for this package, the price shows alone and the range can still show', () => {
  const {'100001': _, ...noOwn} = UNITS;
  const html = markup(page(), data(noOwn));
  assert.deepEqual(units(html), ['€0.086–€0.569 / tablet']);
  assert.deepEqual(counts(html), ['Packs of 98–100 tablets']);
});

test('no unit price without a count, without a price, or for a bad entry', () => {
  for (const bad of [{}, undefined, null, {'100001': [0, 5, 'tablet']}, {'100001': [98, 0, 'tablet']}, {'100001': [98, 5, 'liquid']}, {'100001': [98.5, 5, 'tablet']}, {'100001': 'x'}]) {
    const html = markup(page(), {...data(bad), units: bad});
    assert.doesNotMatch(box(html), /price-unit|price-count|Price per/);
  }
  // an entry of a package without a list price is never shown
  assert.deepEqual(units(markup(page(), data(UNITS, {...PRICES, '100001': null}))), ['€0.086–€0.569 / tablet']);
});

test('a unit price is never a ranking, a saving or a per-strength figure', () => {
  for (const language of ['en', 'fi']) {
    const html = text(markup(page(NOW, language)));
    assert.doesNotMatch(html, /cheap|cheapest|best|save|saving|halvin|edullisin|säästä|per mg|per day|\/ mg|\/ päivä/i);
  }
});

test('the box and the range read one value per package: the places agree', () => {
  const env = page();
  const html = markup(env, data({...UNITS, '100002': [100, 86, 'tablet'], '100003': [98, 569, 'tablet'], '100004': [100, 188, 'tablet']}));
  const own = env.__a.shard.units['100001'];
  assert.equal(units(html)[0], `€${(own[1] / 1000).toFixed(3)} / tablet`);
  const rangeOthers = ['100002', '100003'].map(v => env.__a.shard.units[v][1]);   // the same-size ones with no reported shortage
  assert.equal(units(html)[1], `€${(Math.min(...rangeOthers) / 1000).toFixed(3)}–€${(Math.max(...rangeOthers) / 1000).toFixed(3)} / tablet`);
});

test('from 1 EUR a unit price has two decimals', () => {
  const html = markup(page(NOW, 'fi'), data({...UNITS, '100001': [1, 1250, 'tablet']}));
  assert.equal(units(html)[0], '1,25 € / tabletti');
});

test('the price and the unit price go together when the period ends, at midnight in Helsinki', () => {
  const during = Date.parse('2026-12-14T21:59:00Z');   // still 14 December in Helsinki
  assert.match(markup(page(during)), /€0\.083 \/ tablet/);
  for (const language of ['en', 'fi']) {
    const html = markup(page(Date.parse('2026-12-14T22:00:00Z'), language));
    assert.doesNotMatch(html, /price|€|\/ tablet|Hinta/i);
  }
  // in summer time the period ends at 21:00 UTC
  const summer = data(UNITS, PRICES, {from: '2026-07-01', to: '2026-07-14'});
  assert.match(markup(page(Date.parse('2026-07-14T20:59:00Z')), summer), /€0\.083 \/ tablet/);
  assert.doesNotMatch(markup(page(Date.parse('2026-07-14T21:00:00Z')), summer), /€|\/ tablet/);
});

test('a page open past the period removes the whole box, with its unit price', () => {
  const removed = [];
  const env = page(Date.parse('2026-12-15T10:00:00Z'));
  env.document.querySelectorAll = selector => selector === '[data-price]' ? [{remove: () => removed.push(1)}] : [];
  env.__p = {price_period: {from: '2026-12-01', to: '2026-12-14'}};
  vm.runInContext('shard = __p; dropOldPrices()', env);
  assert.equal(removed.length, 1);
  assert.match(markup(page(), data()).slice(0, 60), /^<section class="panel price-box" data-price/);   // the box is one element that carries the marker
});
