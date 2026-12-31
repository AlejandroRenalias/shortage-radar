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
  return vm.runInContext('[pricesMarkup, impactMarkup].map(part => part(__a.e, __a.groups, {classes: __a.classes, price: priceData(__a.e, __a.shard)})).join("")', env).replace(/\u00a0/g, ' ');
}
const box = html => html.slice(0, html.indexOf('</section>'));
const cells = html => [...html.matchAll(/<td role="cell" class="alt-price[^"]*" data-price>(.*?)<\/td>/g)].map(m => m[1]);
const values = html => [...box(html).matchAll(/<dd[^>]*>(.*?)<\/dd>/g)].map(m => m[1]);

test('the box has this price and the range of the same-size packages without a reported shortage; the column has each price', () => {
  const html = markup(page());
  assert.deepEqual(values(html), ['€18.15', '€17.99–€18.49']);
  assert.match(box(html), /2 other packages in the same pack-size class, no reported shortage/);
  assert.deepEqual(cells(html).sort(), ['€15.00', '€17.99', '€18.49', '€18.83']);
  assert.match(box(html), /1 Dec–14 Dec 2026/);
  assert.match(box(html), /CC BY 4\.0/);
  assert.doesNotMatch(html, /cheap|best|save/i);
  assert.equal(html.match(/price-note/g).length, 1);
});

test('with the dispensing fee, the price and the range have a smaller line with it, in both languages', () => {
  const lines = html => values(html).map(v => v.replace(/<[^>]+>/g, '|').replace(/\|+/g, '|'));
  const shard = more => ({...data(), dispensing_fee: 246, ...more}), html = markup(page(), shard());
  assert.deepEqual(lines(html), ['€18.15|€20.61 with dispensing fee|', '€17.99–€18.49|€20.45–€20.95 with dispensing fee|']);
  assert.match(box(html), /List prices for 1 Dec–14 Dec 2026, before reimbursement\. The pharmacy price can differ\. A price does not show pharmacy stock\./);
  assert.deepEqual(lines(markup(page(NOW, 'fi'), shard())), ['18,15 €|20,61 € toimitusmaksun kanssa|', '17,99–18,49 €|20,45–20,95 € toimitusmaksun kanssa|']);
  // The table keeps the list prices, and a fee that is not known, or a price that is not, gives no line.
  assert.deepEqual(cells(html).sort(), ['€15.00', '€17.99', '€18.49', '€18.83']);
  for (const fee of [null, 0, '246', -1, 2.5, undefined]) assert.deepEqual(values(markup(page(), shard({dispensing_fee: fee}))), ['€18.15', '€17.99–€18.49'], String(fee));
  assert.deepEqual(values(markup(page(), shard({prices: {...PRICES, '100001': null, '100003': null}}))), ['Price not shown', 'Range not shown: not every price is known']);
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

test('the box names the pack-size class as the alternatives section does, never one size', () => {
  for (const [language, title, rows, note] of [
    ['en', 'List prices in the same pack-size class', /2 other packages in the same pack-size class/, 'A class can include slightly different sizes, such as packs of 28 and 30.'],
    ['fi', 'Listahinnat samassa pakkauskokoluokassa', /2 muuta pakkausta samassa pakkauskokoluokassa/, 'Samaan luokkaan voi kuulua hieman eri kokoja, esimerkiksi 28 ja 30 kappaleen pakkaus.']]) {
    const text = box(markup(page(NOW, language))).replace(/\u00ad/g, '');   // the Finnish heading may break inside the long word
    assert.ok(text.includes(`<h2 id="price-title">${title}</h2>`));
    assert.match(text, rows);
    assert.ok(text.includes(note));
    assert.doesNotMatch(text, /this size|samankokoi|samassa koossa/);
  }
  assert.match(box(markup(page(NOW, 'fi'), data(), E)), /2 muuta pakkausta/);
  const one = page(NOW, 'fi');
  one.__a = {shard: data(), e: E, groups: GROUPS, classes: {'100002': 'same'}};
  assert.match(vm.runInContext('[pricesMarkup, impactMarkup].map(part => part(__a.e, __a.groups, {classes: __a.classes, price: priceData(__a.e, __a.shard)})).join("")', one), /1 muu pakkaus samassa pakkauskokoluokassa/);
});

// The medicine page boots as in a browser, with a clock and timers that the test moves: an open tab must lose its prices at midnight in Helsinki,
// without any event, within a second or two.
test('a tab left open drops every price at midnight in Helsinki, in any time zone, also after sleep', async () => {
  const zone = process.env.TZ;
  try {
    for (const tz of ['Europe/Helsinki', 'America/Los_Angeles', 'Asia/Tokyo']) {
      process.env.TZ = tz;
      let now = Date.parse('2026-12-14T21:59:55Z');   // 23:59:55 in Helsinki
      const timers = [];
      let removed = 0;
      class Clock extends Date { constructor(...a) { super(...(a.length ? a : [now])); } static now() { return now; } }
      const node = {remove: () => removed++, classList: {remove() {}}, textContent: ''};
      const env = vm.createContext({Intl, Date: Clock, URLSearchParams, Promise, console,
        setInterval: (fn, ms) => timers.push({fn, ms}), setTimeout: () => 0,
        location: {search: ''}, window: {addEventListener() {}},
        document: {documentElement: {dataset: {page: 'medicine'}}, getElementById: () => null, querySelectorAll: () => [node]},
        vnrFromSearch: () => '', validVnr: () => false, start: () => {}, followBuild: () => new Promise(() => {}), fetchJson: () => new Promise(() => {}),
        markReady: () => {}, fetch: () => new Promise(() => {})});
      vm.runInContext(['i18n.js', 'lib.js'].map(read).join('\n'), env);
      Object.assign(env, {vnrFromSearch: () => '', validVnr: () => false, start: () => {}, followBuild: () => new Promise(() => {}), fetchJson: () => new Promise(() => {}), markReady: () => {}});
      vm.runInContext(read('medicine.js'), env);
      env.__p = {price_period: {from: '2026-12-01', to: '2026-12-14'}};
      vm.runInContext('shard = __p', env);
      const tick = () => timers.filter(t => t.ms <= 2000).forEach(t => t.fn());
      assert.ok(timers.some(t => t.ms <= 2000), 'a check at least every two seconds');
      tick(); assert.equal(removed, 0, tz + ' before midnight');
      now = Date.parse('2026-12-14T22:00:01Z'); tick();
      assert.ok(removed > 0, tz + ' after midnight');
      removed = 0;
      now = Date.parse('2026-12-16T06:00:00Z'); tick();   // the computer slept past the deadline
      assert.ok(removed > 0, tz + ' after sleep');
    }
  } finally {
    if (zone === undefined) delete process.env.TZ; else process.env.TZ = zone;
  }
});

// The medicine page with a clock and timers that the test moves, drawn by render(); `prices()` says whether a price is on screen.
function openPage(start, period) {
  let now = start, shown = false, nextId = 1;
  const timers = new Map(), listeners = [], add = (fn, ms, every) => { timers.set(nextId, {fn, at: now + ms, every}); return nextId++; };
  class Clock extends Date { constructor(...a) { super(...(a.length ? a : [now])); } static now() { return now; } }
  const node = () => ({textContent: '', dataset: {}, addEventListener() {}, setAttribute() {}});
  const nodes = {}, root = Object.defineProperty(node(), 'innerHTML', {set: v => { shown = v.includes('data-price'); }});
  const env = vm.createContext({Intl, Date: Clock, URLSearchParams, location: {search: ''}, navigator: {}, localStorage: {getItem: () => null}, fetch: () => new Promise(() => {}),
    setTimeout: (fn, ms) => add(fn, Math.max(ms, 1)), setInterval: (fn, ms) => add(fn, ms, ms), clearTimeout: id => timers.delete(id),
    window: {addEventListener: (type, fn) => listeners.push({type, fn})},
    document: {documentElement: {dataset: {page: 'medicine'}}, getElementById: id => id === 'medicine' ? root : nodes[id] ||= node(), querySelector: () => null,
      querySelectorAll: selector => selector === '[data-price]' && shown ? [{remove: () => { shown = false; }}] : []}});
  vm.runInContext(['i18n.js', 'lib.js'].map(read).join('\n'), env);
  env.start = () => {};
  vm.runInContext(read('medicine.js'), env);
  env.__p = {events: [{...E, Valid: 'K', Company: 'Firma', UnavailableFrom: '2026-11-01', EndingDate: '', spans: [], gaps: [], end_changes: []}], groups: GROUPS,
    pack_sizes: {'100001': CLASSES}, prices: PRICES, price_period: period, snapshot_date: period.from, source_metadata: {}, generated_at: 'x'};
  vm.runInContext("language='en'; vnr='100001'; shard=__p; render()", env);
  return {
    prices: () => shown,
    until(time) {
      for (;;) {
        const [id, t] = [...timers].filter(([, t]) => t.at <= time).sort((a, b) => a[1].at - b[1].at)[0] || [];
        if (!id) break;
        now = Math.max(now, t.at);
        if (t.every) t.at = now + t.every; else timers.delete(id);
        t.fn();
      }
      now = time;
    },
    jump(time, event) { now = time; listeners.filter(l => l.type === event).forEach(l => l.fn({})); },   // no timer has fired
  };
}

test('prices are on screen up to Helsinki midnight and not after it, in any time zone, winter or summer time', () => {
  const zone = process.env.TZ;
  try {
    for (const tz of ['Europe/Helsinki', 'America/Los_Angeles', 'Asia/Tokyo']) {
      process.env.TZ = tz;
      for (const [period, midnight] of [[{from: '2026-12-01', to: '2026-12-14'}, '2026-12-14T22:00:00Z'], [{from: '2026-10-01', to: '2026-10-14'}, '2026-10-14T21:00:00Z']]) {
        const end = Date.parse(midnight), tab = openPage(end - 4500, period);
        assert.equal(tab.prices(), true);
        tab.until(end - 1);
        assert.equal(tab.prices(), true, `${tz} ${period.to} 23:59:59.999`);
        tab.until(end + 1);
        assert.equal(tab.prices(), false, `${tz} ${period.to} 00:00:00.001`);
      }
    }
  } finally {
    if (zone === undefined) delete process.env.TZ; else process.env.TZ = zone;
  }
});

test('after a clock jump past midnight, returning to the tab or the next check drops the prices at once', () => {
  const period = {from: '2026-12-01', to: '2026-12-14'}, start = Date.parse('2026-12-14T10:00:00Z'), later = Date.parse('2026-12-15T06:00:00Z');
  for (const event of ['focus', 'pageshow', 'visibilitychange']) {
    const tab = openPage(start, period);
    tab.jump(later, event);
    assert.equal(tab.prices(), false, event);
  }
  const awake = openPage(start, period);   // the computer wakes and sends no event
  awake.jump(later, 'none');
  awake.until(later + 1000);
  assert.equal(awake.prices(), false);
});
