const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const ctx = vm.createContext({Intl, Date, URLSearchParams});
vm.runInContext(read('i18n.js') + '\n' + read('lib.js') + '\n' + read('research.js'), ctx);
const run = code => vm.runInContext(code, ctx);

// A small DOM: enough for the page, which builds its elements with createElement(NS), textContent and setAttribute.
class Node {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.own = ''; this.className = ''; this.hidden = false; this.style = {}; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
  appendChild(n) { this.kids.push(n); return n; }
  replaceChildren() { this.kids = []; this.own = ''; }
  set textContent(v) { this.kids = []; this.own = String(v); }
  get textContent() { return this.own + this.kids.map(k => k.textContent).join(''); }
  all() { return this.kids.flatMap(k => [k, ...k.all()]); }
  find(tag) { return this.all().filter(n => n.tag === tag); }
}
const doc = {title: '', root: new Node('div'), createElement: t => new Node(t), createElementNS: (ns, t) => new Node(t), getElementById: () => doc.root};
ctx.document = doc;

const DAYS = ['2024-11-18', '2026-09-15', '2026-09-16', '2026-09-17'], COUNTS = [670, 700, 710, 720];
const TOP = [['N', 300], ['L', 200], ['C', 100], ['G', 60], ['J', 30], ['A', 20], ['B', 6], ['D', 4]];
function sample() {
  return {
    v: 1, archive_start: DAYS[0], snapshot_date: DAYS[3], source_metadata: {}, generated_at: '2026-09-17T05:00:00+00:00', last_checked: null,
    archive: {captures: 4, first: DAYS[0], last: DAYS[3]},
    trend: {max_gap_days: 14, days: DAYS.map((date, i) => ({date, count: COUNTS[i]})), gaps: [{from: DAYS[0], to: DAYS[1], days: 666}], run: {first: DAYS[1], last: DAYS[3], days: 2, captures: 3}},
    categories: TOP.map(([code, now], i) => ({code, now, series: i < 6 ? COUNTS.map(total => Math.floor(now * total / 720)) : null})),
    companies: {count: 30, top: [{company: 'Acme Oy', listed: 50, register_total: 200}, {company: 'Beta Oy', listed: 40, register_total: null}], top_packages: 90},
    groups: {in_groups: 600, no_group: 120, count: 400, top_packages: 80, single: 250}, counts_day: DAYS[3],
  };
}
const clone = x => JSON.parse(JSON.stringify(x));
const nb = s => s.replace(/ /g, ' ').replace(/\s+/g, ' ').trim();

// The loading flow: one request, answered by a script.
async function flow(answer, lang = 'en') {
  const pending = {};
  doc.root = new Node('div'); doc.root.textContent = 'LOADING';
  ctx.fetch = url => new Promise((resolve, reject) => { pending[url] = {resolve, reject}; });
  run(`language='${lang}'; data=null; ready=false; renderChrome = () => {}`);
  run('loadResearch()');
  const before = doc.root.textContent;
  if (answer === 'reject') pending['r/summary.json'].reject(new Error('network'));
  else if (answer === 'status') pending['r/summary.json'].resolve({ok: false});
  else if (answer === 'syntax') pending['r/summary.json'].resolve({ok: true, json: () => Promise.reject(new SyntaxError('x'))});
  else pending['r/summary.json'].resolve({ok: true, json: () => Promise.resolve(answer)});
  await new Promise(r => setTimeout(r, 5));
  return {before, requests: Object.keys(pending), root: doc.root, text: nb(doc.root.textContent)};
}
const UNAVAILABLE = /Research counts cannot be shown now/;

test('a valid file renders three answers, each with the archive line directly under it, after one request', async () => {
  const f = await flow(sample());
  assert.deepEqual(f.requests, ['r/summary.json']);
  assert.equal(f.before, 'LOADING');                                  // nothing is drawn before the request settles
  const cards = f.root.find('section');
  assert.equal(cards.length, 3);
  for (const c of cards) {
    const last = c.kids[c.kids.length - 1];
    assert.equal(last.className, 'rs-archive note');
    assert.equal(nb(last.textContent), 'Archive: 4 captures from 18 Nov 2024 to 17 Sep 2026.');
    assert.equal(c.kids[0].tag, 'h2');
  }
  assert.equal(f.root.find('p').filter(p => /^Archive:/.test(p.textContent)).length, 3);
  // The Finnish page says the same under every answer.
  run("language='fi'; render()");
  assert.equal(doc.root.find('p').filter(p => /^Arkisto: 4 tallennusta ajalta 18\.11\.2024–17\.9\.2026\.$/.test(nb(p.textContent))).length, 3);
});

test('a bad shape, a number that disagrees with another, or a failed request shows only the neutral message', async () => {
  const mutations = {
    version: d => { d.v = 2; }, extra_key: d => { d.extra = 1; }, missing_key: d => { delete d.groups; }, array: () => [], null_file: () => null,
    bad_date: d => { d.archive_start = '2026-02-31'; d.archive.first = '2026-02-31'; }, first_differs: d => { d.archive.first = DAYS[1]; },
    captures: d => { d.archive.captures = 5; }, last_day: d => { d.archive.last = DAYS[2]; },
    day_count_string: d => { d.trend.days[2].count = '710'; }, negative: d => { d.trend.days[2].count = -1; }, unordered: d => { d.trend.days[1].date = '2026-09-18'; },
    gap_missing: d => { d.trend.gaps = []; }, gap_wrong_days: d => { d.trend.gaps[0].days = 665; }, run_wrong: d => { d.trend.run.days = 3; },
    limit_changed: d => { d.trend.max_gap_days = 1000; }, cat_sum: d => { d.categories[0].now += 1; }, cat_order: d => { d.categories.reverse(); },
    cat_series_len: d => { d.categories[0].series.pop(); }, cat_series_last: d => { d.categories[1].series[3] += 1; }, cat_lower: d => { d.categories[0].code = 'n'; },
    cat_hist_big: d => { d.categories[0].series[0] = 9999; }, cat_hist_negative: d => { d.categories[0].series[1] = -1; }, cat_hist_float: d => { d.categories[0].series[1] = 1.5; },
    cat_day_sum: d => { d.categories[0].series[0] = 400; d.categories[1].series[0] = 400; },
    cat_series_late: d => { d.categories[7].series = [1, 1, 1, 4]; },
    co_total_low: d => { d.companies.top[0].register_total = 10; }, co_sum: d => { d.companies.top_packages = 91; }, co_empty_name: d => { d.companies.top[0].company = ''; },
    co_unsorted: d => { d.companies.top.reverse(); }, gr_sum: d => { d.groups.no_group += 1; }, gr_more: d => { d.groups.count = 601; },
    counts_day_wrong: d => { d.counts_day = DAYS[2]; }, counts_day_missing: d => { d.counts_day = null; },
  };
  for (const [name, mutate] of Object.entries(mutations)) {
    const d = clone(sample()), changed = mutate(d), file = changed === undefined ? d : changed;
    const f = await flow(file);
    assert.match(f.text, UNAVAILABLE, name);
    assert.equal(f.root.find('section').length + f.root.find('h2').length, 0, name);
  }
  for (const a of ['reject', 'status', 'syntax']) {
    const f = await flow(a);
    assert.match(f.text, UNAVAILABLE, a);
    assert.equal(f.root.find('section').length, 0, a);
  }
  assert.match((await flow('reject', 'fi')).text, /Tutkimuslukuja ei voi nyt näyttää\./);
  // The valid sample still passes after all those (the checks are not too strict).
  assert.equal((await flow(sample())).root.find('section').length, 3);
});

test('text from the file is put in as text: no element is made from it, and the page never writes HTML', async () => {
  const d = sample(), evil = '<img src=x onerror=alert(1)> & "Co"';
  d.companies.top[0].company = evil;
  const f = await flow(d);
  assert.ok(f.root.find('span').some(s => s.textContent === evil));
  assert.equal(f.root.find('img').length, 0);
  assert.doesNotMatch(read('research.js'), /innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function/);
  assert.equal(f.root.find('a').length, 0);                        // no link: no package, medicine or group is named
});

test('the trend chart is drawn in pieces: no line crosses a gap; the review line shows while the latest run is short and hides at 120 days', async () => {
  const d = sample();
  let f = await flow(d);
  const svg = f.root.find('svg').find(s => s.getAttribute('class') === 'rs-line');
  assert.equal(svg.find('polyline').length, 1);                    // two runs: one capture before the gap (a dot) and a run of three (a line)
  assert.equal(svg.find('circle').length, 1);
  assert.equal(svg.find('rect').length, 1);                        // the gap, drawn as a band
  assert.equal(svg.getAttribute('role'), 'img');
  assert.match(svg.getAttribute('aria-label'), /Gaps are not drawn\./);
  assert.match(f.text, /No captures between the days 18 Nov 2024 and 15 Sep 2026 \(666 days\)\./);
  assert.match(f.text, /Too few weeks of data to call a trend\. Earliest useful review: about 1 Apr 2027\./);
  assert.equal(f.root.find('details').length, 2);                  // a table for the categories and one for the trend
  assert.ok(f.root.find('table').every(t => t.find('th').every(h => h.getAttribute('scope') === 'col')));
  // A run of 119 days still shows the line; 120 days and longer hides it. Nothing else in the file decides it.
  for (const [runDays, shown] of [[119, true], [120, false], [300, false], [0, true], [40, true]]) {
    // A run of captures 10 days apart (never a gap), starting 1 Jan 2026, and one old capture before a long gap.
    const at = n => new Date(Date.parse('2026-01-01') + n * 864e5).toISOString().slice(0, 10);
    const offsets = []; for (let n = 0; n < runDays; n += 10) offsets.push(n); offsets.push(runDays);
    const x = clone(d), days = ['2024-11-18', ...offsets.map(at)], lastDay = days[days.length - 1];
    x.trend.days = days.map((date, i) => ({date, count: i === days.length - 1 ? 720 : 700}));
    x.archive = {captures: days.length, first: '2024-11-18', last: lastDay}; x.snapshot_date = lastDay; x.counts_day = lastDay;
    x.trend.gaps = [{from: '2024-11-18', to: '2026-01-01', days: 409}];
    x.trend.run = {first: '2026-01-01', last: lastDay, days: runDays, captures: days.length - 1};
    x.categories = [{code: 'N', now: 720, series: x.trend.days.map(y => y.count)}];
    x.companies = {count: 1, top: [{company: 'Acme Oy', listed: 5, register_total: 9}], top_packages: 5};
    x.groups = {in_groups: 700, no_group: 20, count: 10, top_packages: 5, single: 2};
    const g = await flow(x);
    assert.equal(g.root.find('section').length, 3, String(runDays));
    assert.equal(/Earliest useful review/.test(g.text), shown, String(runDays));
  }
});

// A file with a capture every day from 8 Oct to 5 Dec 2026 (59 captures). The latest capture is 5 Dec, so the 8-week comparison uses 10 Oct.
// Each top category has a count that changes in a straight line from its 10 Oct value to its latest value; the total rises by one each day.
const dn = s => Date.parse(s + 'T00:00:00Z') / 864e5;
const iso = n => new Date(n * 864e5).toISOString().slice(0, 10);
const MIX = [['N', 175, 191], ['C', 91, 93], ['L', 94, 93], ['J', 53, 53], ['G', 60, 51], ['A', 55, 48]];
const REST = [['B', 47], ['D', 47], ['H', 47], ['M', 47], ['R', 41]];
function mixFile(days) {
  const total = s => 700 + dn(s) - dn('2026-10-08'), last = days[days.length - 1];
  const at = (start, now, s) => Math.round(start + (now - start) * Math.min(Math.max(dn(s) - dn('2026-10-10'), 0), 56) / 56);
  const gaps = [];
  for (let i = 1; i < days.length; i++) if (dn(days[i]) - dn(days[i - 1]) > 14) gaps.push({from: days[i - 1], to: days[i], days: dn(days[i]) - dn(days[i - 1])});
  const runFirst = gaps.length ? gaps[gaps.length - 1].to : days[0];
  const categories = [...MIX.map(([code, start, now]) => ({code, now, series: days.map(s => at(start, now, s))})), ...REST.map(([code, now]) => ({code, now, series: null}))];
  return {
    v: 1, archive_start: days[0], snapshot_date: last, source_metadata: {}, generated_at: '2026-12-05T05:00:00+00:00', last_checked: null,
    archive: {captures: days.length, first: days[0], last},
    trend: {max_gap_days: 14, days: days.map(s => ({date: s, count: total(s)})), gaps, run: {first: runFirst, last, days: dn(last) - dn(runFirst), captures: days.filter(s => s >= runFirst).length}},
    categories, companies: {count: 30, top: [{company: 'Acme Oy', listed: 50, register_total: 200}, {company: 'Beta Oy', listed: 40, register_total: null}], top_packages: 90},
    groups: {in_groups: 600, no_group: 158, count: 400, top_packages: 80, single: 250}, counts_day: last,
  };
}
const every = (from, to) => Array.from({length: dn(to) - dn(from) + 1}, (_, k) => iso(dn(from) + k));
const FULL = every('2026-10-08', '2026-12-05');
const rowsOf = f => f.root.find('li').filter(li => li.className === 'rs-cat');
const lines = f => f.root.find('svg').filter(s => s.getAttribute('class') === 'rs-line-svg');

test('categories: each row has its count, its change over 8 weeks with the old value, and a small line with its own scale', async () => {
  const f = await flow(mixFile(FULL));
  assert.equal(rowsOf(f).length, 6);
  assert.match(f.text, /8 weeks: 10 Oct – 5 Dec\. Each row has its own scale\./);
  assert.match(f.text, /N · Nervous system191 listed now↑ \+16 in 8 weeks10 Oct: 175/);
  assert.match(f.text, /C · Cardiovascular system93 listed now↑ \+2 in 8 weeks10 Oct: 91/);
  assert.match(f.text, /L · Cancer and immune system medicines93 listed now↓ −1 in 8 weeks10 Oct: 94/);
  assert.match(f.text, /J · Anti-infectives for systemic use53 listed nowno change in 8 weeks10 Oct: 53/);
  assert.match(f.text, /G · Genito-urinary system and sex hormones51 listed now↓ −9 in 8 weeks10 Oct: 60/);
  assert.match(f.text, /A · Alimentary tract and metabolism48 listed now↓ −7 in 8 weeks10 Oct: 55/);
  assert.match(f.text, /Other categories: B 47, D 47, H 47, M 47, R 41\./);
  // Direction colour: red-brown for more, green-grey for fewer, muted for none.
  const spans = f.root.find('span').filter(s => /rs-cat-delta/.test(s.className));
  assert.deepEqual(spans.map(s => s.className).sort(), ['rs-cat-delta rs-down', 'rs-cat-delta rs-down', 'rs-cat-delta rs-down', 'rs-cat-delta rs-flat', 'rs-cat-delta rs-up', 'rs-cat-delta rs-up']);
  // One line per row, a dot on the latest capture, and the start and end values written at its ends.
  assert.equal(lines(f).length, 6);
  for (const s of lines(f)) {
    assert.equal(s.find('polyline').length, 1);
    assert.equal(s.getAttribute('role'), 'img');
  }
  const dots = f.root.find('span').filter(s => s.className === 'rs-dot');
  assert.equal(dots.length, 6);
  assert.ok(dots.every(d => /^\d+\.\d{2}%$/.test(d.style.top)));
  assert.match(f.text, /175191/);
});

test('each row line uses its own scale: the first capture of the window sits at the bottom and the latest at the top, with the dot on the latest', async () => {
  const f = await flow(mixFile(FULL));
  const n = lines(f)[0];                                            // N: 175 on 10 Oct, 191 on 5 Dec
  const pts = n.find('polyline')[0].getAttribute('points').split(' ').map(p => p.split(',').map(Number));
  assert.equal(pts.length, 57);                                     // the window runs from 10 Oct to 5 Dec: 57 captures
  assert.equal(pts[0][1], 42);                                      // the bottom of the drawing (48 - 6)
  assert.equal(pts[pts.length - 1][1], 6);                          // the top of the drawing
  assert.equal(n.getAttribute('data-end-y'), '6.0');                 // the dot of N sits at the top
  assert.equal(lines(f).filter(x => x !== n).length, 5);
});

test('no 8-week comparison: a gap since 8 weeks ago, or no capture within 3 days of it, shows no change and no invented line', async () => {
  // A gap of 18 days starts before 10 Oct: the 10 Oct capture is not connected to the latest run, so no change is shown.
  const gapped = FULL.filter(s => s < '2026-10-20' || s > '2026-11-05');
  const f = await flow(mixFile(gapped));
  assert.equal(rowsOf(f).length, 6);
  assert.equal((f.text.match(/No 8-week comparison/g) || []).length, 6);
  assert.equal(lines(f).length, 0);
  assert.match(f.text, /8 weeks: no capture from about 8 weeks ago\. Each row has its own scale\./);
  assert.doesNotMatch(f.text, /in 8 weeks|10 Oct: /);
  // The nearest capture is 4 days from 10 Oct (6 Oct and 14 Oct): outside the 3-day tolerance, so no comparison.
  const near = await flow(mixFile(['2026-10-06', ...every('2026-10-14', '2026-12-05')]));
  assert.equal((near.text.match(/No 8-week comparison/g) || []).length, 6);
  assert.equal(lines(near).length, 0);
  // The old sample (captures in September only) has no capture near 8 weeks ago either.
  const old = await flow(sample());
  assert.equal((old.text.match(/No 8-week comparison/g) || []).length, 6);
});

test('a capture 2 days from 8 weeks ago is used: the comparison and the old value name that capture day', async () => {
  const f = await flow(mixFile(every('2026-10-12', '2026-12-05')));   // 12 Oct is 2 days after 10 Oct
  assert.match(f.text, /8 weeks: 12 Oct – 5 Dec\./);
  assert.match(f.text, /N · Nervous system191 listed now↑ \+15 in 8 weeks12 Oct: 176/);   // 175 + 16 × 2/56 rounds to 176
});

test('the category card in Finnish: the period line, the change words with the old value, and the safety sentence', async () => {
  const f = await flow(mixFile(FULL), 'fi');
  assert.match(f.text, /8 viikkoa: 10\.10\.–5\.12\. Jokaisella rivillä on oma asteikko\./);
  assert.match(f.text, /N · Hermosto191 listalla nyt↑ \+16 kahdeksassa viikossa10\.10\.: 175/);
  assert.match(f.text, /J · Infektiolääkkeet systeemiseen käyttöön53 listalla nytei muutosta kahdeksassa viikossa10\.10\.: 53/);
  assert.match(f.text, /Erotus kahden tallennuspäivän välillä, ei ennuste\. Pienempi määrä ei osoita, että saatavuus on palautunut\./);
  assert.match(f.text, /Ryhmät noudattavat ATC-koodin ensimmäistä kirjainta\./);
});

test('categories: the top six have a small line and a table column, the rest are one plain line; counts only, no verdict', async () => {
  const f = await flow(mixFile(FULL));
  const table = f.root.find('table')[0];
  assert.deepEqual(table.find('th').map(h => h.textContent), ['Date', 'All packages', 'N', 'C', 'L', 'J', 'G', 'A']);
  assert.equal(table.find('tr').length, 1 + 59);
});

test('concentration: a company ratio only with a total; otherwise the count and "total not known"; groups are numbers only; the stock line is there', async () => {
  const f = await flow(sample());
  const items = f.root.find('li').filter(li => li.className === '' && li.kids.length === 2).map(li => nb(li.textContent));
  assert.deepEqual(items, ['Acme Oy50 on the list; 200 marked as marketed in the register', 'Beta Oy40 listed, total not known']);
  assert.match(f.text, /The 2 companies with the most packages hold 90 of the 720 packages on the list now\. 30 companies have at least one\./);
  assert.match(f.text, /600 packages on the list belong to 400 substitution groups\. The 10 largest groups hold 80 of them\. 250 groups have one package on the list\. 120 packages have no group\./);
  assert.match(f.text, /This does not show if the pharmacy has it\./);
  assert.doesNotMatch(f.text, /\b0 of\b|NaN|undefined|null/);
  const none = sample(); none.companies.top[0].register_total = null; none.counts_day = null;
  const g = await flow(none);
  assert.doesNotMatch(g.text, /marked as marketed in the register/);
  assert.equal((g.text.match(/total not known/g) || []).length, 2);
});

test('the sentence about the largest groups never says more groups than there are, and is left out with no group', async () => {
  const one = sample(); one.groups = {in_groups: 9, no_group: 711, count: 1, top_packages: 9, single: 0};
  const f = await flow(one);
  assert.match(f.text, /9 packages on the list belong to 1 substitution groups\. The 1 largest groups hold 9 of them\./);
  assert.doesNotMatch(f.text, /The 10 largest/);
  assert.match((await flow(sample())).text, /The 10 largest groups hold 80 of them\./);
  const none = sample(); none.groups = {in_groups: 0, no_group: 720, count: 0, top_packages: 0, single: 0};
  const g = await flow(none);
  assert.doesNotMatch(g.text, /largest groups|substitution groups/);
  assert.match(g.text, /Spread over groups/);
  assert.equal(g.root.find('section').length, 3);
});

test('Finnish gap text names the two capture days and does not claim the days themselves are empty', async () => {
  const fi = await flow(sample(), 'fi');
  assert.match(fi.text, /Ei tallennuksia päivien 18\.11\.2024 ja 15\.9\.2026 välissä \(666 päivää\)\./);
  assert.doesNotMatch(fi.text, /Ei tallennuksia ajalta/);
});

test('heading levels: h2 for each answer, h3 only inside the last one, nothing deeper; the page title h1 is in the static page', async () => {
  const f = await flow(sample());
  assert.deepEqual(f.root.find('h2').map(h => h.textContent), ['Which categories have the most packages on the list?', 'How many packages were on the list on each capture day?', 'How are the packages on the list spread over companies and groups?']);
  assert.equal(f.root.find('h3').length, 2);
  assert.equal(['h1', 'h4', 'h5', 'h6'].reduce((n, t) => n + f.root.find(t).length, 0), 0);
  assert.ok(f.root.find('section').every(s => s.getAttribute('aria-labelledby') === s.kids[0].getAttribute('id')));
  assert.ok(f.root.find('div').filter(d => d.className === 'rs-table').every(d => d.getAttribute('tabindex') === '0'));
});

// Words the page may never use (whole words, any case); a negative test shows the list catches them.
const BANNED = [/\bavailable\b/i, /\bunavailable\b/i, /\bavailability\b/i, /\bsupply\b/i, /\bin stock\b/i, /\bshortage ended\b/i, /\bresolved\b/i, /\bback on the market\b/i, /\bsafe\b/i, /\bsubstitute\b/i,
  /\bworsening\b/i, /\bimproving\b/i, /\bgetting (worse|better)\b/i, /\bworse\b/i, /\bbetter\b/i, /\bsame day\b/i, /\bremoved on\b/i, /\bleft the list on\b/i];
const BANNED_FI = [/\bsaatavilla\b/i, /\bsaatavuus\b/i, /\bvarastossa\b/i, /\bturvallinen\b/i, /\bkorvaava\b/i, /\bparantunut\b/i, /\bhuonontunut\b/i, /\bparanemassa\b/i, /\bsaman päivän\b/i, /\bpahenemassa\b/i, /\bratkennut\b/i];
// The one exception: the safety sentence of the category card ("a smaller count does not show that supply returned") is kept word for word, as on the other pages.
const SAFETY = [
  'A smaller count does not show that supply returned.',
  'Pienempi määrä ei osoita, että saatavuus on palautunut.',
];
const withoutSafety = text => SAFETY.reduce((t, s) => t.split(s).join(''), text);
test('the rendered page has no banned word in English or Finnish, and no ranking of medicines', async () => {
  for (const [lang, words] of [['en', BANNED], ['fi', BANNED_FI]]) {
    const f = await flow(mixFile(FULL), lang);
    assert.ok(f.text.length > 800);
    const text = withoutSafety(f.text);
    for (const w of words) assert.doesNotMatch(text, w, `${lang} ${w}`);
    for (const label of f.root.all().map(n => n.getAttribute('aria-label')).filter(Boolean)) for (const w of words) assert.doesNotMatch(label, w, `${lang} ${w}`);
    assert.doesNotMatch(f.text, /top 10|ten most|medicines? (with|that)/i);
  }
  // Every key of the page, with sample arguments, in both languages.
  for (const lang of ['en', 'fi']) for (const [k, v] of Object.entries(run(`copy.${lang}`)).filter(([k]) => /^rs|_research$/.test(k))) {
    const text = withoutSafety(typeof v === 'function' ? v('1', '2', '3', '4', '5', '6') : v);
    for (const w of lang === 'en' ? BANNED : BANNED_FI) assert.doesNotMatch(text, w, `${lang} ${k}`);
  }
});
test('the banned word list fails on available and worsening and passes plain counts', () => {
  assert.ok(BANNED.some(r => r.test('The medicine is available.')));
  assert.ok(BANNED.some(r => r.test('Is it worsening or improving?')));
  assert.ok(BANNED.some(r => r.test('It is back on the market.')));
  assert.ok(!BANNED.some(r => r.test('Packages found in the data: 720 listed now.')));
  assert.ok(BANNED_FI.some(r => r.test('Lääke on saatavilla.')));
});
test('the page has the same keys in English and Finnish', () => {
  const keys = lang => Object.keys(run(`copy.${lang}`)).filter(k => /^rs|_research$/.test(k)).sort();
  assert.deepEqual(keys('en'), keys('fi'));
  assert.equal(keys('en').length, 57);
});

test('packages that are not in the register are a count of their own, never part of "no group"', async () => {
  const x = sample();
  x.groups = {in_groups: 600, no_group: 119, count: 400, top_packages: 80, single: 250, unknown: 1};
  assert.match((await flow(x)).text, /119 packages have no group\..*Packages not found in the medicine register: 1\. Their group is not known\./);
  x.groups.no_group = 120;   // the unknown package counted twice
  assert.match((await flow(x)).text, UNAVAILABLE);
});
