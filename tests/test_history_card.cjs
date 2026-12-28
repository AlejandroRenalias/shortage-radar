const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const plain = value => JSON.parse(JSON.stringify(value));

// A page environment: a fake document whose elements keep what the script writes, and a fetch the test controls.
function env(fetchImpl = () => new Promise(() => {})) {
  const elements = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', hidden: true, href: '', value: 'en', dataset: {}, addEventListener() {}, setAttribute() {}};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {remove() {}}}, querySelector: () => ({}), querySelectorAll: () => []};
  const ctx = vm.createContext({Intl, Date, URLSearchParams, matchMedia: () => ({matches: false}), document, navigator: {language: 'en'}, localStorage: {getItem: () => null, setItem() {}}, fetch: (...a) => fetchImpl(...a), location: {search: ''}});
  vm.runInContext(read('i18n.js') + '\n' + read('lib.js') + '\n' + read('medicine.js'), ctx);
  return [ctx, get];
}
const run = (ctx, code) => vm.runInContext(code, ctx);

// What the build writes for a package that was reported twice, with a gap, end date changes and a first capture in the archive.
const CARD = {notices: 2, first_seen: '2024-11-18', first_capture: 'archive',
  episodes: [{first_seen: '2024-11-18', last_seen: '2026-09-23', captures: 3}, {first_seen: '2026-10-19', last_seen: '2026-11-30', captures: 9}],
  times: 2, gaps: [{from: '2024-11-18', to: '2026-09-15', days: 666}], left: null,
  end: {changes: 3, later: 2, earlier: 1, max_later: 31, by_notice: [{notice: 'latest', changes: 3, later: 2, earlier: 1}], over_gap: [], estimate: '2027-01-12', current: true}};
// An end date that moved over the gap of that card.
const MOVE = {from: '2024-11-18', to: '2026-09-15', old: '2024-12-30', new: '2027-01-12', notice: 'latest'};
const COVER = {captures: 32, first: '2026-09-15', last: '2026-11-30', earlier: {captures: 1, first: '2024-11-18', last: '2024-11-18'}};
// `snap` is the data date; the coverage ends on it. `built` is the build time that the page's own file carries as generated_at.
const shardOf = (card = CARD, vnr = '437717', snap = '2026-11-30') => ({v: 1, archive_start: '2024-11-18', snapshot_date: snap, built: 'B1', max_gap_days: 14, coverage: {...COVER, last: snap}, packages: {[vnr]: card}});
// A card needs episodes inside the gap: the gap above lies inside the first episode (2024-11-18 to 2026-09-23).
const events = [{NordicArticleNumber: '437717', first_seen: '2024-11-18', last_seen: '2026-09-23', removed_on: '2026-10-06', EndingDate: '2024-12-30'}, {NordicArticleNumber: '437717', first_seen: '2026-10-19', last_seen: '2026-11-30', removed_on: null, EndingDate: '2027-01-12'}];
const pageOf = (ev = events, snap = '2026-11-30') => ({snapshot_date: snap, generated_at: 'B1', events: ev});

// The card's markup split into what is always visible and what sits in the closed disclosure.
const disclosure = html => (html.match(/<details class="hist-more">[\s\S]*?<\/details>/) || [''])[0];
const visible = html => html.replace(disclosure(html), '');
const mutate = (fn, card = CARD, shard) => { const d = plain(shard || shardOf(card)); fn(d, d.packages['437717']); return d; };

// ---- words

// Words the new texts must never use: they say or hint that a pharmacy has a package, or that a shortage is over. Real word boundaries.
const BANNED_EN = [String.raw`\bavailab\w*`, String.raw`\bin stock\b`, String.raw`\bsuppl(y|ied|ies|ier)\w*`, String.raw`\bshortage ended\b`, String.raw`\bresolved\b`, String.raw`\bback on the market\b`, String.raw`\bsafe\w*`, String.raw`\bfragile\b`, String.raw`\bsubstitut\w*`].map(p => new RegExp(p, 'i'));
const BANNED_FI = [String.raw`\bsaatavil\w*`, String.raw`\bsaatavuu\w*`, String.raw`\bvarastossa\b`, String.raw`\bvarasto\w*`, String.raw`\btoimitu\w*`, String.raw`\bturvall\w*`, String.raw`\bkorva\w*`, String.raw`\bratkenn\w*`, String.raw`\bhauras\b`, String.raw`\bloppu\w*`, String.raw`\btakaisin markkinoilla\b`].map(p => new RegExp(p, 'i'));
const violates = (text, list) => list.some(r => r.test(text));

// Every new text, for the numbers and flags that change its words.
function histTexts(ctx, lang) {
  const t = run(ctx, `copy.${lang}`), out = [];
  run(ctx, `language='${lang}'`);
  const args = {histTimes: [[1], [2], [14]], histEndNow: [['12 Jan 2027']], histEndLast: [['12 Jan 2027']], histEndNone: [['14'], ['14', true]], histEndNoneShort: [[false], [true]],
    histEndChanged: [...[[1, 1, 0, 1, '14'], [3, 2, 1, 31, '14'], [2, 0, 2, 0, '14'], [1, 1, 0, 28, '14', true], [1, 1, 0, 28, '14', true, '15 Sep 2026']].map(a => [...a, ...Array(7 - a.length).fill(''), 1, 'latest']), ...[[1, 'earlier'], [1, 'other'], [2, 'latest']].map(n => [3, 2, 1, 31, '14', false, '', ...n])], histLeftLatest: [['3 Oct 2026']], histEndShort: ['latest', 'earlier', 'other'].flatMap(n => [[3, 2, 1, '', n], [1, 1, 0, '', n], [1, 1, 0, '15 Sep 2026', n], [3, 2, 1, '', n, 2]]), histEndOverGap: ['latest', 'earlier', 'other'].map(n => ['31 Aug 2025', '18 Nov 2024', '31 Aug 2027', '15 Sep 2026', n]), histCoverShort: [[1, '15 Sep', '15 Sep 2026'], [32, '15 Sep', '30 Nov 2026']],
    histCover: [[1, '15 Sep 2026', '15 Sep 2026'], [32, '15 Sep 2026', '30 Nov 2026']], histSeen: [['18 Nov 2024 and 15 Sep–4 Dec 2026']], histNoData: [['18 Nov 2024', '15 Sep 2026']], histEarlier1: [['18 Nov 2024']], histEarlierN: [[3, '18 Nov 2024', '2 Dec 2024']]};
  for (const key of Object.keys(t).filter(k => /^hist[A-Z]/.test(k))) {
    if (typeof t[key] === 'string') { out.push([key, t[key]]); continue; }
    assert.ok(args[key], `${lang} ${key}: add sample arguments`);
    for (const a of args[key]) out.push([key, t[key](...a)]);
  }
  return out;
}

test('the history card has the same text keys in English and Finnish', () => {
  const [ctx] = env();
  const keys = lang => Object.keys(run(ctx, `copy.${lang}`)).filter(k => /^hist[A-Z]/.test(k)).sort();
  assert.deepEqual(keys('en'), keys('fi'));
  assert.ok(keys('en').length >= 20);
});

test('no new English or Finnish text of the history card uses a word of the banned list', () => {
  const [ctx] = env();
  for (const [lang, list] of [['en', BANNED_EN], ['fi', BANNED_FI]]) {
    const texts = histTexts(ctx, lang);
    assert.ok(texts.length > 20);
    for (const [key, text] of texts) assert.equal(violates(text, list), false, `${lang} ${key}: ${text}`);
  }
});

test('the banned word guard fails on the words it is meant to catch, and not on a word that only contains one', () => {
  for (const w of ['available', 'Availability', 'unavailable data is available', 'supply', 'supplied', 'in stock', 'shortage ended', 'resolved', 'back on the market', 'safe', 'safely', 'fragile', 'substitute', 'Substitution']) assert.ok(violates(w, BANNED_EN), w);
  for (const w of ['saatavilla', 'saatavuus', 'varastossa', 'toimitus', 'turvallinen', 'korvaava', 'ratkennut', 'loppunut']) assert.ok(violates(w, BANNED_FI), w);
  for (const w of ['First capture without this package: 3 Oct 2026.', 'reported', 'listed', 'found in the data']) assert.equal(violates(w, BANNED_EN), false, w);
  // A raw pattern keeps its \b: a word that merely ends in a banned word is not caught by accident ("unsafe" has no boundary before "safe").
  assert.equal(violates('unsafe', BANNED_EN), false);
  assert.match(BANNED_EN[0].source, /^\\b/);
});

test('the fixed sentences say what they must', () => {
  const [ctx] = env();
  const en = run(ctx, 'copy.en');
  assert.equal(en.histTitle, 'History on Fimea’s list');
  assert.equal(en.histLeftNote, 'This does not show if the pharmacy has it.');
  assert.equal(en.histUnknown, 'The days between captures are not known.');
  assert.equal(en.histTimes(1), 'At least 1');
  assert.equal(en.histTimes(3), 'At least 3');
  assert.equal(en.histEarlier1('18 Nov 2024'), 'Earlier: one capture on 18 Nov 2024.');
  assert.equal(en.histCover(32, '15 Sep 2026', '30 Nov 2026'), 'Archive: 32 captures from 15 Sep 2026 to 30 Nov 2026.');
  assert.equal(en.histCoverShort(32, '15 Sep', '30 Nov 2026'), '32 captures, 15 Sep to 30 Nov 2026');
  assert.equal(run(ctx, "copy.fi.histCoverShort(32, '15.9.', '30.11.2026')"), '32 tilannekuvaa, 15.9.–30.11.2026');
  assert.equal(en.histEndShort(3, 2, 1, '', 'latest'), 'Changed 3 times (2 later, 1 earlier)');
  assert.equal(en.histEndNoneShort(false), 'No change seen');
  assert.equal(en.histEndNoneShort(true), 'No change seen in the same notice');
  assert.equal(en.histMore, 'About these numbers');
  assert.equal(run(ctx, 'copy.fi.histMore'), 'Tietoa luvuista');
  assert.equal(en.histLeftLatest('3 Oct 2026'), 'Not on the list in the latest capture (3 Oct 2026).');
  assert.match(en.histEndChanged(3, 2, 1, 31, '14', false, '', 1, 'latest'), /^The company’s estimate changed 3 times in the same notice: 2 later, 1 earlier\. Largest move to a later date: 31 days\. Only changes between captures at most 14 days apart are counted\. Between those captures, a changed start date is the same notice only if exactly one row with the same package, notification date and company left and exactly one arrived\. A new notification date or company is a new notice\.$/);
  for (const [, text] of histTexts(ctx, 'en')) assert.doesNotMatch(text, /\b(will|promise|guarantee|expect(ed)? to)\b/i);
});

// ---- the strict shard check

test('a whole card for the requested package is accepted', () => {
  const [ctx] = env();
  assert.equal(run(ctx, `validHistoryShard(${JSON.stringify(shardOf())}, '437717')`), true);
  const left = {...CARD, left: {last_seen: '2026-11-30'}, end: {...CARD.end, current: false}};
  assert.equal(run(ctx, `validHistoryShard(${JSON.stringify(mutate(() => {}, left, shardOf(left, '437717', '2026-12-01')))}, '437717')`), true);
  const one = {notices: 1, first_seen: '2026-11-30', first_capture: '', episodes: [{first_seen: '2026-11-30', last_seen: '2026-11-30', captures: 1}], times: 1, gaps: [], left: null, end: {changes: 0, later: 0, earlier: 0, max_later: 0, by_notice: [], over_gap: [], estimate: null, current: true}};
  assert.equal(run(ctx, `validHistoryShard(${JSON.stringify(shardOf(one))}, '437717')`), true);
});

test('anything but a whole, consistent answer is refused', () => {
  const [ctx] = env();
  const ok = mutated => run(ctx, `validHistoryShard(${JSON.stringify(mutated)}, '437717')`);
  const bad = {
    'another version': d => { d.v = 2; },
    'extra field of the file': d => { d.extra = 1; },
    'missing field of the file': d => { delete d.coverage; },
    'extra field of the card': (d, c) => { c.extra = 1; },
    'missing field of the card': (d, c) => { delete c.gaps; },
    'a field that was removed from the card': (d, c) => { c.longest = 5; },
    'left with the removed fields': (d, c) => { c.episodes[1].last_seen = '2026-11-20'; c.left = {on: '2026-11-24', last_seen: '2026-11-20', after_gap: false}; c.end.current = false; },
    'count as text': (d, c) => { c.times = '2'; },
    'negative count': (d, c) => { c.end.later = -1; c.end.changes = 0; c.end.earlier = 1; },
    'date that does not exist': (d, c) => { c.first_seen = '2024-02-30'; c.episodes[0].first_seen = '2024-02-30'; },
    'date in the wrong form': (d, c) => { c.episodes[1].last_seen = '30.11.2026'; },
    'times differ from the episodes': (d, c) => { c.times = 3; },
    'first date differs from the first episode': (d, c) => { c.first_seen = '2024-11-19'; },
    'episodes overlap': (d, c) => { c.episodes[1].first_seen = '2026-09-23'; },
    'episode of one capture with two dates': (d, c) => { c.episodes[1].captures = 1; },
    'episode of many captures with one date': (d, c) => { c.episodes[1].first_seen = c.episodes[1].last_seen; },
    'episode runs past the data date': (d, c) => { c.episodes[1].last_seen = '2026-12-05'; },
    'gap shorter than the limit': (d, c) => { c.gaps[0] = {from: '2026-11-20', to: '2026-11-30', days: 10}; },
    'gap days do not match its dates': (d, c) => { c.gaps[0].days = 500; },
    'gap outside every episode': (d, c) => { c.gaps[0] = {from: '2026-10-01', to: '2026-10-18', days: 17}; },
    'left though the last capture lists it': (d, c) => { c.left = {last_seen: '2026-11-30'}; },
    'current but not in the last capture': (d, c) => { c.episodes[1].last_seen = '2026-11-20'; c.episodes[1].captures = 5; },
    'left date differs from the last listing': (d, c) => { c.episodes[1].last_seen = '2026-11-20'; c.episodes[1].captures = 5; c.left = {last_seen: '2026-11-21'}; c.end.current = false; },
    'later and earlier do not add up': (d, c) => { c.end.changes = 5; },
    'largest move without a later change': (d, c) => { c.end.later = 0; c.end.earlier = 3; },
    'current flag differs from left': (d, c) => { c.end.current = false; },
    'estimate not a date': (d, c) => { c.end.estimate = 'soon'; },
    'changes by notice missing': (d, c) => { delete c.end.by_notice; },
    'changes by notice not a list': (d, c) => { c.end.by_notice = {}; },
    'changes of a notice left out': (d, c) => { c.end.by_notice = []; },
    'changes by notice that are not all of them': (d, c) => { c.end.by_notice[0] = {notice: 'latest', changes: 2, later: 1, earlier: 1}; },
    'changes of an unknown notice': (d, c) => { c.end.by_notice[0].notice = 'mine'; },
    'changes of a notice with an extra field': (d, c) => { c.end.by_notice[0].days = 3; },
    'two latest notices': (d, c) => { c.end.by_notice = [{notice: 'latest', changes: 2, later: 1, earlier: 1}, {notice: 'latest', changes: 1, later: 1, earlier: 0}]; },
    'a notice without a change': (d, c) => { c.end.by_notice.push({notice: 'earlier', changes: 0, later: 0, earlier: 0}); },
    'more notices with changes than notices': (d, c) => { c.end.by_notice = [{notice: 'latest', changes: 1, later: 1, earlier: 0}, {notice: 'earlier', changes: 1, later: 1, earlier: 0}, {notice: 'earlier', changes: 1, later: 0, earlier: 1}]; },
    'later changes without a largest move': (d, c) => { c.end.max_later = 0; },
    'largest move as text': (d, c) => { c.end.max_later = '31'; },
    'changes of two notices that add up only together': (d, c) => { c.end.by_notice = [{notice: 'latest', changes: 2, later: 2, earlier: 1}, {notice: 'earlier', changes: 1, later: 0, earlier: 0}]; },
    'move of the latest notice, which has no counted change, does not end at its estimate': (d, c) => { c.end.by_notice[0].notice = 'earlier'; c.end.over_gap = [{...MOVE, new: '2027-01-13'}]; },
    'changes of a notice that do not add up': (d, c) => { c.end.by_notice[0] = {notice: 'latest', changes: 3, later: 2, earlier: 0}; },
    'moves over a gap missing': (d, c) => { delete c.end.over_gap; },
    'moves over a gap not a list': (d, c) => { c.end.over_gap = {}; },
    'move over a gap that the card does not have': (d, c) => { c.end.over_gap = [{...MOVE, from: '2024-11-19'}]; },
    'move that ends on another day than the gap': (d, c) => { c.end.over_gap = [{...MOVE, to: '2026-09-16'}]; },
    'move over a gap to a date that does not exist': (d, c) => { c.end.over_gap = [{...MOVE, new: '2027-02-30'}]; },
    'move over a gap with an extra field': (d, c) => { c.end.over_gap = [{...MOVE, days: 666}]; },
    'move over a gap to the same date': (d, c) => { c.end.over_gap = [{...MOVE, new: MOVE.old}]; },
    'move over a gap from a date that does not exist': (d, c) => { c.end.over_gap = [{...MOVE, old: '2024-02-30'}]; },
    'move over a gap of an unknown notice': (d, c) => { c.end.over_gap = [{...MOVE, notice: 'mine'}]; },
    'only move of the latest notice does not end at its estimate': (d, c) => { Object.assign(c.end, {changes: 0, later: 0, earlier: 0, max_later: 0, by_notice: [], over_gap: [{...MOVE, new: '2027-01-13'}]}); },
    'withheld package': (d) => { d.packages['437717'] = {withheld: 'dates'}; },
    'requested package missing': (d) => { d.packages = {}; },
    'other package under the shard': (d) => { d.packages['437718'] = d.packages['437717']; },
    'package of another shard': (d) => { d.packages['437701'] = d.packages['437717']; },
    'packages as a list': (d) => { d.packages = [d.packages['437717']]; },
    'coverage count zero': (d) => { d.coverage.captures = 0; },
    'earlier run not before the latest': (d) => { d.coverage.earlier.last = '2026-09-15'; },
    'limit not a count': (d) => { d.max_gap_days = '14'; },
    'data date before the archive start': (d) => { d.snapshot_date = '2024-01-01'; },
    'first capture kind unknown': (d, c) => { c.first_capture = 'all'; },
    'card as text': (d) => { d.packages['437717'] = 'ok'; },
    'no build time': (d) => { delete d.built; },
    'empty build time': (d) => { d.built = ''; },
    'episode of 999 captures in 76 days': (d, c) => { c.episodes[1].captures = 999; },
    'episodes hold more captures than the archive': (d, c) => { c.episodes[1].captures = 40; },
    'first capture marked archive for another date': (d, c) => { c.first_seen = '2026-10-06'; c.episodes[0].first_seen = '2026-10-06'; c.gaps = []; },
    'first capture marked series for another date': (d, c) => { c.first_capture = 'series'; },
    'first capture of the series not marked': (d, c) => { c.times = 1; c.episodes = [c.episodes[1]]; c.first_seen = '2026-09-15'; c.episodes[0].first_seen = '2026-09-15'; c.episodes[0].captures = 30; c.gaps = []; },
    'coverage ends before the data date': (d) => { d.coverage.last = '2026-11-20'; },
    'earlier run does not start at the archive start': (d) => { d.coverage.earlier.first = '2024-11-19'; d.coverage.earlier.last = '2024-11-19'; },
  };
  assert.equal(ok(shardOf()), true);
  for (const [name, fn] of Object.entries(bad)) assert.equal(ok(mutate(fn)), false, name);
  for (const x of [null, [], 'x', 3, {}]) assert.equal(run(ctx, `validHistoryShard(${JSON.stringify(x)}, '437717')`), false);
  // The card must also be the page's own notices: another count of notices, another first date, or a different present state is refused.
  run(ctx, "vnr = '437717'");
  const agrees = (c, page, h = shardOf()) => run(ctx, `agrees(${JSON.stringify(c)}, ${JSON.stringify(page)}, ${JSON.stringify(h)})`);
  assert.equal(agrees(CARD, pageOf()), true);
  assert.equal(agrees(CARD, pageOf(events.slice(1))), false);
  assert.equal(agrees(CARD, pageOf([{...events[0], first_seen: '2024-11-19'}, events[1]])), false);
  assert.equal(agrees(CARD, pageOf([events[0], {...events[1], removed_on: '2026-12-01'}])), false);
  assert.equal(agrees(CARD, pageOf([events[0], {...events[1], NordicArticleNumber: '111111'}])), false);
  // Same build, same estimate: another build time, another data date or another last estimate shows no card.
  assert.equal(agrees(CARD, {...pageOf(), generated_at: 'B0'}), false);
  assert.equal(agrees(CARD, {...pageOf(), generated_at: undefined}), false);
  assert.equal(agrees(CARD, pageOf(events, '2026-11-25')), false);
  assert.equal(agrees(CARD, pageOf([events[0], {...events[1], EndingDate: '2027-01-13'}])), false);
  assert.equal(agrees({...CARD, end: {...CARD.end, estimate: '2026-11-30'}}, pageOf()), false);
});

// ---- the page

function ready(ctx, {card = CARD, v = '437717', shard = pageOf()} = {}) {
  run(ctx, `vnr = ${JSON.stringify(v)}; shard = ${JSON.stringify(shard)}; historyShard = null; historySettled = false; language = 'en'`);
}

test('nothing is shown before the request settles, and a failure shows no card and no number', async () => {
  for (const [name, answer] of [['404', () => Promise.resolve({ok: false, status: 404, json: () => Promise.reject(Error('x'))})], ['network error', () => Promise.reject(Error('offline'))],
    ['not JSON', () => Promise.resolve({ok: true, json: () => Promise.reject(Error('bad'))})], ['wrong shape', () => Promise.resolve({ok: true, json: () => Promise.resolve({v: 1, packages: {'437717': {times: 99}}})})],
    ['withheld', () => Promise.resolve({ok: true, json: () => Promise.resolve(mutate(d => { d.packages['437717'] = {withheld: 'dates'}; }))})],
    ['other package', () => Promise.resolve({ok: true, json: () => Promise.resolve(shardOf(CARD, '111117'))})]]) {
    const [ctx, get] = env(answer);
    ready(ctx);
    run(ctx, "$('history-slot')"); get('history-slot').innerHTML = '';
    const done = run(ctx, "loadHistory('437717')");
    assert.equal(get('history-slot').innerHTML, '', `${name}: nothing before it settles`);
    await done;
    assert.equal(get('history-slot').innerHTML, '', `${name}: no card`);
    assert.equal(run(ctx, 'historyShard'), null, name);
    assert.equal(run(ctx, 'historySettled'), true);
  }
});

test('a pending request keeps the slot empty even when the page data is there', () => {
  const [ctx, get] = env();
  ready(ctx);
  run(ctx, "fillHistory()");
  assert.equal(get('history-slot').innerHTML, '');
});

test('a whole answer shows the card once, in the page language; a language change redraws it from the same answer', async () => {
  const [ctx, get] = env(() => Promise.resolve({ok: true, json: () => Promise.resolve(shardOf())}));
  ready(ctx);
  await run(ctx, "loadHistory('437717')");
  let html = get('history-slot').innerHTML;
  assert.match(html, /<h2 id="hist-title">History on Fimea’s list<\/h2>/);
  const seen = visible(html), more = disclosure(html);
  assert.match(seen, /<dt class="hist-k">First seen on the list<\/dt><dd class="hist-v">18 Nov 2024<\/dd>/);
  assert.match(seen, /<dt class="hist-k">Observed listing periods<\/dt><dd class="hist-v">At least 2<\/dd>/);
  assert.match(seen, /<dt class="hist-k">Last listing<\/dt><dd class="hist-v">30 Nov 2026<\/dd>/);
  assert.doesNotMatch(seen, /Not on the list in the latest capture|pharmacy/, 'a package that is on the list says nothing about leaving');
  assert.match(seen, /<dt class="hist-k">Company’s estimated end date<\/dt><dd class="hist-v">Estimate now: 12 Jan 2027<\/dd><dd class="hist-n">Changed 3 times \(2 later, 1 earlier\)<\/dd>/);
  assert.match(seen, /<p class="hist-cover">32 captures, 15 Sep to 30 Nov 2026<\/p>/);
  assert.equal((seen.match(/class="hist-fact"/g) || []).length, 4, 'three facts and the estimate');
  // When it was seen, in plain words, once, with the stretch without captures.
  assert.match(seen, /<p class="hist-seen">Seen on the list: 18 Nov 2024, 15 Sep–23 Sep 2026 and 19 Oct–30 Nov 2026\. There is no data between 18 Nov 2024 and 15 Sep 2026\.<\/p>/);
  assert.doesNotMatch(html, /Not observed/);
  assert.doesNotMatch(seen, /counted only when|Already on the list|Only changes|Earlier: one capture|unknown time/, 'every explanation is in the disclosure');
  assert.match(more, /^<details class="hist-more"><summary>About these numbers<\/summary>/);
  assert.doesNotMatch(more, /<details[^>]* open/, 'closed by default');
  for (const part of ['Already on the list in the first capture of the archive. When that listing began is unknown.', 'A new period is counted only when the package is listed again after a capture without it. This is not a count of company reports.',
    'The company’s estimate changed 3 times in the same notice: 2 later, 1 earlier. Largest move to a later date: 31 days. Only changes between captures at most 14 days apart are counted. Between those captures, a changed start date is the same notice only if exactly one row with the same package, notification date and company left and exactly one arrived. A new notification date or company is a new notice.',
    'Archive: 32 captures from 15 Sep 2026 to 30 Nov 2026. Earlier: one capture on 18 Nov 2024. The days between captures are not known.']) assert.ok(more.includes(part), part);
  assert.equal((html.match(/<h[1-6]/g) || []).length, 1, 'one heading, level 2');
  assert.equal((html.match(/<summary/g) || []).length, 2, 'the folded card and one disclosure of explanations');
  assert.match(html, /<details class="hist-fold"><summary><h2 id="hist-title">/);
  assert.doesNotMatch(html, /<details[^>]* open/, 'the card is closed by default');
  assert.match(html, /aria-labelledby="hist-title"/);
  run(ctx, "language = 'fi'; fillHistory()");
  html = get('history-slot').innerHTML;
  assert.match(html, /<h2 id="hist-title">Historia Fimean listalla<\/h2>/);
  assert.match(visible(html), /Havaitut listausjaksot<\/dt><dd class="hist-v">Vähintään 2</); assert.match(visible(html), /32 tilannekuvaa, 15\.9\.–30\.11\.2026/); assert.match(html, /<summary>Tietoa luvuista<\/summary>/);
  assert.match(disclosure(html), /Arkisto: 32 tilannekuvaa ajalta 15\.9\.2026–30\.11\.2026\. Aiemmin: yksi tilannekuva 18\.11\.2024\./);
  assert.doesNotMatch(html, /undefined|NaN|\[object/);
});

test('a card of another build than the page data shows nothing', async () => {
  const [ctx, get] = env(() => Promise.resolve({ok: true, json: () => Promise.resolve(shardOf())}));
  ready(ctx, {shard: pageOf(events.slice(1))});
  await run(ctx, "loadHistory('437717')");
  assert.equal(get('history-slot').innerHTML, '');
});

test('a package that is not in the latest capture says its last listing and the latest capture, and that this does not show if the pharmacy has it', async () => {
  const left = {...CARD, left: {last_seen: '2026-11-30'}, end: {...CARD.end, current: false}};
  const shard = shardOf(left, '437717', '2026-12-01');
  const [ctx, get] = env(() => Promise.resolve({ok: true, json: () => Promise.resolve(shard)}));
  ready(ctx, {shard: pageOf([events[0], {...events[1], removed_on: '2026-12-01'}], '2026-12-01')});
  await run(ctx, "loadHistory('437717')");
  const html = get('history-slot').innerHTML;
  const seen = visible(html);
  assert.match(seen, /<dt class="hist-k">Last listing<\/dt><dd class="hist-v">30 Nov 2026<\/dd>/);
  assert.match(seen, /<p class="hist-pharm">This does not show if the pharmacy has it\.<\/p>/, 'always visible, never inside the disclosure');
  assert.doesNotMatch(disclosure(html), /pharmacy has it/);
  assert.match(html, /<\/details><\/details><p class="hist-pharm">Not on the list in the latest capture \(1 Dec 2026\)\.<\/p><p class="hist-pharm">This does not show if the pharmacy has it\.<\/p><\/section>$/, 'outside the folded card too');
  assert.doesNotMatch(html, /First capture without|Left the list|spanning|Longest/);
  assert.match(html, /Last estimate: 12 Jan 2027/);
  // A later data date moves only the latest-capture date; the last listing stays.
  const later = {...left, left: {last_seen: '2026-11-30'}};
  run(ctx, 'shard = ' + JSON.stringify(pageOf([events[0], {...events[1], removed_on: '2026-12-20'}], '2026-12-20')) + '; historyShard = ' + JSON.stringify(shardOf(later, '437717', '2026-12-20')) + '; language = "en"; fillHistory()');
  assert.match(get('history-slot').innerHTML, /<dd class="hist-v">30 Nov 2026<\/dd>/);
  assert.match(get('history-slot').innerHTML, /Not on the list in the latest capture \(20 Dec 2026\)\./);
});

test('one capture, no end date change and no gap: short lines, no invented number', async () => {
  const one = {notices: 1, first_seen: '2026-11-30', first_capture: '', episodes: [{first_seen: '2026-11-30', last_seen: '2026-11-30', captures: 1}], times: 1, gaps: [], left: null, end: {changes: 0, later: 0, earlier: 0, max_later: 0, by_notice: [], over_gap: [], estimate: '2027-01-01', current: true}};
  const [ctx, get] = env(() => Promise.resolve({ok: true, json: () => Promise.resolve(shardOf(one))}));
  ready(ctx, {shard: pageOf([{NordicArticleNumber: '437717', first_seen: '2026-11-30', last_seen: '2026-11-30', removed_on: null, EndingDate: '2027-01-01'}])});
  await run(ctx, "loadHistory('437717')");
  const html = get('history-slot').innerHTML;
  assert.match(visible(html), /At least 1/); assert.doesNotMatch(html, /one capture only|Longest|spanning/); assert.match(visible(html), /<dd class="hist-n">No change seen<\/dd>/);
  assert.match(disclosure(html), /No change seen in the same notice between captures at most 14 days apart\./);
  assert.doesNotMatch(html, /This is the first capture|Not observed|Left the list/);
  assert.doesNotMatch(visible(html), /pharmacy/, 'still on the list');
});

test('an end date that moved over a gap is told with both dates, never as "No change seen"', async () => {
  const card = async (end, lang = 'en', cover = {}) => {
    const c = {...CARD, end: {...CARD.end, ...end}}, d = shardOf(c);
    assert.equal(c.notices, 2);
    Object.assign(d.coverage, cover);
    const [ctx, get] = env(() => Promise.resolve({ok: true, json: () => Promise.resolve(d)}));
    ready(ctx);
    run(ctx, `language='${lang}'`);
    await run(ctx, "loadHistory('437717')");
    if (c.end.over_gap.length) {
      assert.doesNotMatch(get('history-slot').innerHTML, /No change seen|ei havaittu/, 'the explanations do not say it either');
      assert.match(disclosure(get('history-slot').innerHTML), /Only changes between captures at most 14 days apart are counted\. Between those|Vain enintään 14 päivän välein otettujen tilannekuvien väliset muutokset lasketaan\. Näiden/);
    }
    return visible(get('history-slot').innerHTML).match(/<dl class="hist-facts hist-est">.*?<\/dl>/)[0].replace(/<dt.*?<\/dt>/, '').replace(/<\/dd>/g, '\n').replace(/<[^>]*>/g, '').trim().split('\n');
  };
  const none = {changes: 0, later: 0, earlier: 0, max_later: 0, by_notice: []};
  const en = 'On 18 Nov 2024 the estimate was 30 Dec 2024, and on 15 Sep 2026 it was 12 Jan 2027. We have no data in between, so we do not know when or how often it moved.';
  assert.deepEqual(await card({...none, over_gap: [MOVE]}), ['Estimate now: 12 Jan 2027', en]);
  assert.deepEqual(await card({...none, over_gap: [MOVE]}, 'fi'), ['Arvio nyt: 12.1.2027', 'Tilannekuvassa 18.11.2024 arvio oli 30.12.2024, ja tilannekuvassa 15.9.2026 se oli 12.1.2027. Väliltä ei ole tietoa, joten emme tiedä, milloin tai kuinka monta kertaa se siirtyi.']);
  // With counted changes as well: they came after the gap when a single capture lies before it. With more captures there, that is not certain and not said.
  assert.deepEqual(await card({over_gap: [MOVE]}), ['Estimate now: 12 Jan 2027', 'Changed 3 times since 15 Sep 2026 (2 later, 1 earlier)', en]);
  assert.deepEqual(await card({over_gap: [MOVE]}, 'fi'), ['Arvio nyt: 12.1.2027', 'Muuttui 3 kertaa 15.9.2026 jälkeen (2 myöhemmäksi, 1 aikaisemmaksi)', 'Tilannekuvassa 18.11.2024 arvio oli 30.12.2024, ja tilannekuvassa 15.9.2026 se oli 12.1.2027. Väliltä ei ole tietoa, joten emme tiedä, milloin tai kuinka monta kertaa se siirtyi.']);
  assert.equal((await card({over_gap: [MOVE]}, 'en', {earlier: {captures: 2, first: '2024-11-18', last: '2024-11-25'}}))[1], 'Changed 3 times (2 later, 1 earlier)');
  // A move of a notice that is not the one of the estimate above it says so.
  const other = (notice, lang) => card({...none, over_gap: [{...MOVE, new: '2026-12-31', notice}]}, lang).then(lines => lines[1]);
  assert.match(await other('earlier'), /^In an earlier notice: on 18 Nov 2024 the estimate was 30 Dec 2024, and on 15 Sep 2026 it was 31 Dec 2026\./);
  assert.match(await other('other'), /^In another notice: on 18 Nov 2024 the estimate was 30 Dec 2024/);
  assert.match(await other('earlier', 'fi'), /^Aiemmassa ilmoituksessa: tilannekuvassa 18\.11\.2024 arvio oli 30\.12\.2024, ja tilannekuvassa 15\.9\.2026 se oli 31\.12\.2026\./);
  assert.match(await other('other', 'fi'), /^Toisessa ilmoituksessa: tilannekuvassa 18\.11\.2024 arvio oli 30\.12\.2024/);
  // Without a move over a gap there are two notices, which can have end dates of their own: the words say that they are about one notice.
  assert.deepEqual(await card(none), ['Estimate now: 12 Jan 2027', 'No change seen in the same notice']);
  assert.deepEqual(await card(none, 'fi'), ['Arvio nyt: 12.1.2027', 'Samassa ilmoituksessa ei havaittu muutosta']);
  assert.deepEqual(await card({}), ['Estimate now: 12 Jan 2027', 'Changed 3 times (2 later, 1 earlier)']);
});

test('the explanation of the counted changes does not call one of them the largest when the date also moved over a gap', () => {
  const [ctx] = env();
  const more = (end, lang, earlier) => {
    const c = {...CARD, end: {...CARD.end, ...end}}, d = shardOf(c);
    if (earlier) d.coverage.earlier = earlier;
    return disclosure(run(ctx, `language='${lang}'; historyMarkup(${JSON.stringify(c)}, ${JSON.stringify(d)}, null)`));
  };
  // The date moved by 743 days over the gap (MOVE), and by at most 31 days after it.
  assert.match(more({over_gap: [MOVE]}, 'en'), /changed 3 times in the same notice since 15 Sep 2026: 2 later, 1 earlier\. Largest counted move to a later date: 31 days\. Only changes between captures at most 14 days apart are counted\./);
  assert.match(more({over_gap: [MOVE]}, 'fi'), /muuttui 3 kertaa samassa ilmoituksessa 15\.9\.2026 jälkeen: 2 myöhemmäksi, 1 aikaisemmaksi\. Suurin laskettu siirto myöhempään päivään: 31 päivää\./);
  assert.match(more({over_gap: [MOVE]}, 'en', {captures: 2, first: '2024-11-18', last: '2024-11-25'}), /changed 3 times in the same notice: 2 later, 1 earlier\. Largest counted move/);
  assert.match(more({}, 'en'), /changed 3 times in the same notice: 2 later, 1 earlier\. Largest move to a later date: 31 days\./);
});

test('a change of a notice that is not the one of the estimate above says whose it is', () => {
  const [ctx] = env();
  const by = (...list) => ({by_notice: list.map(([notice, later, earlier]) => ({notice, changes: later + earlier, later, earlier}))});
  const card = (end, lang) => {
    const c = {...CARD, end: {...CARD.end, ...end}}, d = shardOf(c);
    assert.equal(run(ctx, `validHistoryShard(${JSON.stringify(d)}, '437717')`), true);
    const html = run(ctx, `language='${lang}'; historyMarkup(${JSON.stringify(c)}, ${JSON.stringify(d)}, null)`);
    return [[...visible(html).match(/<dl class="hist-facts hist-est">.*?<\/dl>/)[0].matchAll(/<dd class="hist-n">(.*?)<\/dd>/g)].map(m => m[1]), (disclosure(html).match(/<p>([^<]*(?:changed|muuttui) 3[^<.]*)/) || [])[1]];
  };
  // Only an earlier notice changed: 'Changed 3 times' under the estimate of today would be about that estimate.
  assert.deepEqual(card(by(['earlier', 2, 1]), 'en'), [['In an earlier notice: changed 3 times (2 later, 1 earlier)'], 'The company’s estimate changed 3 times in an earlier notice: 2 later, 1 earlier']);
  assert.deepEqual(card(by(['earlier', 2, 1]), 'fi'), [['Aiemmassa ilmoituksessa: muuttui 3 kertaa (2 myöhemmäksi, 1 aikaisemmaksi)'], 'Yrityksen arvio muuttui 3 kertaa aiemmassa ilmoituksessa: 2 myöhemmäksi, 1 aikaisemmaksi']);
  assert.deepEqual(card(by(['other', 2, 1]), 'en'), [['In another notice: changed 3 times (2 later, 1 earlier)'], 'The company’s estimate changed 3 times in another notice: 2 later, 1 earlier']);
  assert.deepEqual(card(by(['other', 2, 1]), 'fi'), [['Toisessa ilmoituksessa: muuttui 3 kertaa (2 myöhemmäksi, 1 aikaisemmaksi)'], 'Yrityksen arvio muuttui 3 kertaa toisessa ilmoituksessa: 2 myöhemmäksi, 1 aikaisemmaksi']);
  // Both changed: a line for each, so that the first number is about the estimate above it.
  assert.deepEqual(card(by(['latest', 1, 0], ['earlier', 1, 1]), 'en'), [['Changed 1 time (1 later, 0 earlier)', 'In an earlier notice: changed 2 times (1 later, 1 earlier)'], 'The company’s estimate changed 3 times in 2 notices: 2 later, 1 earlier']);
  // Two earlier notices have one line together, not two that say the same.
  const several = {...CARD, notices: 2, end: {...CARD.end, ...by(['earlier', 1, 0], ['earlier', 1, 1])}};
  const lines = lang => [...visible(run(ctx, `language='${lang}'; historyMarkup(${JSON.stringify(several)}, ${JSON.stringify(shardOf(several))}, null)`)).matchAll(/<dd class="hist-n">([^<]*(?:changed|muuttui)[^<]*)<\/dd>/g)].map(m => m[1]);
  assert.deepEqual(lines('en'), ['In 2 earlier notices: changed 3 times (2 later, 1 earlier)']);
  assert.deepEqual(lines('fi'), ['2 aiemmassa ilmoituksessa: muuttui 3 kertaa (2 myöhemmäksi, 1 aikaisemmaksi)']);
  assert.deepEqual(card(by(['latest', 1, 0], ['earlier', 1, 1]), 'fi'), [['Muuttui 1 kerran (1 myöhemmäksi, 0 aikaisemmaksi)', 'Aiemmassa ilmoituksessa: muuttui 2 kertaa (1 myöhemmäksi, 1 aikaisemmaksi)'], 'Yrityksen arvio muuttui 3 kertaa 2 ilmoituksessa: 2 myöhemmäksi, 1 aikaisemmaksi']);
});

test('a move over a gap is told also when the package has no estimate now', () => {
  const [ctx] = env();
  const c = {...CARD, end: {changes: 0, later: 0, earlier: 0, max_later: 0, by_notice: [], over_gap: [{...MOVE, new: '2026-12-31', notice: 'earlier'}], estimate: null, current: true}};
  const row = lang => (visible(run(ctx, `language='${lang}'; historyMarkup(${JSON.stringify(c)}, ${JSON.stringify(shardOf(c))}, null)`)).match(/<dl class="hist-facts hist-est">.*?<\/dl>/) || [''])[0];
  assert.ok(row('en').includes(run(ctx, 'copy.en.tlNoEnd')) && /In an earlier notice/.test(row('en')));
  assert.ok(row('fi').includes(run(ctx, 'copy.fi.tlNoEnd')) && /Aiemmassa ilmoituksessa/.test(row('fi')));
});

test('a package that left the list says so, with the date of the latest capture, without opening the history; once, in both languages', async () => {
  const left = {...CARD, left: {last_seen: '2026-11-30'}, end: {...CARD.end, current: false}};
  for (const [lang, sentence] of [['en', 'Not on the list in the latest capture (1 Dec 2026).'], ['fi', 'Ei listalla viimeisimmässä tilannekuvassa (1.12.2026).']]) {
    const [ctx, get] = env(() => Promise.resolve({ok: true, json: () => Promise.resolve(shardOf(left, '437717', '2026-12-01'))}));
    ready(ctx, {shard: pageOf([events[0], {...events[1], removed_on: '2026-12-01'}], '2026-12-01')});
    run(ctx, `language='${lang}'`);
    await run(ctx, "loadHistory('437717')");
    const html = get('history-slot').innerHTML, folded = html.slice(html.indexOf('<details class="hist-fold">'), html.lastIndexOf('</details>'));
    assert.ok(folded.length > 0 && html.includes(sentence), `${lang}: ${html}`);
    assert.ok(!folded.includes(sentence), `${lang}: outside the closed history`);
    assert.equal(html.split(sentence).length - 1, 1, `${lang}: said once`);
  }
});

test('the medicine page puts the timeline first, then the advice, the alternatives and the card slot, once', () => {
  const [ctx, get] = env();
  ready(ctx);
  run(ctx, "shard.events = [{NordicArticleNumber:'437717', name:'Vaxigrip', UnavailableFrom:'2026-10-19', EndingDate:'2027-01-12', first_seen:'2026-10-19', last_seen:'2026-11-30', removed_on:null, spans:[], gaps:[], Company:'X', atc:'J07BB02'}]; shard.groups = {}; render()");
  const html = get('medicine').innerHTML;
  const at = s => html.indexOf(s);
  assert.ok(at('id="impact-title"') > 0 && at('id="impact-title"') < at('class="top-dates'), 'the alternatives before the key facts');
  assert.ok(at('id="tl-title"') > 0 && at('id="tl-title"') < at('id="what-title"') && at('id="what-title"') < at('id="impact-title"') && at('class="top-dates') < at('id="history-slot"'));
  assert.equal((html.match(/id="what-title"/g) || []).length, 1, 'the advice is said once');
  assert.equal((html.match(/id="history-slot"/g) || []).length, 1);
  assert.equal(get('history-slot').innerHTML, '', 'no card before the request has settled');
});

// ---- the review's four cases, through the page: stale shard, changed estimate only, captures 999, wrong first_capture, and a valid card

async function shown(h, page) {
  const [ctx, get] = env(() => Promise.resolve({ok: true, json: () => Promise.resolve(h)}));
  ready(ctx, {shard: page});
  await run(ctx, "loadHistory('437717')");
  return get('history-slot').innerHTML;
}

test('a valid card of the same build shows', async () => {
  assert.match(await shown(shardOf(), pageOf()), /<h2 id="hist-title">/);
});

test('a shard of another build than the page data shows no card (27 captures against 32)', async () => {
  const stale = {...shardOf(), built: 'B0', coverage: {...COVER, captures: 27}};
  assert.equal(await shown(stale, pageOf()), '');
  assert.equal(await shown(shardOf(), {...pageOf(), generated_at: 'B2'}), '');
  assert.equal(await shown(shardOf(), {...pageOf(), generated_at: undefined}), '');
});

// A package that was listed under an older number first (522222) and is listed under its current one (437717) now. Each number has its own data file, with the notices of the other as linked_events.
const ALIAS = {package_vnr: '437717', package_aliases: ['522222']};
const [before, after] = [{...events[0], ...ALIAS, NordicArticleNumber: '522222'}, {...events[1], ...ALIAS}];
test('a package with an older number shows one and the same history under both numbers', async () => {
  const pages = {'437717': {...pageOf([after]), linked_events: [before]}, '522222': {...pageOf([before]), linked_events: [after]}}, seen = [];
  for (const [v, shard] of Object.entries(pages)) {
    const [ctx, get] = env(() => Promise.resolve({ok: true, json: () => Promise.resolve(shardOf(CARD, v))}));
    ready(ctx, {v, shard});
    await run(ctx, `loadHistory('${v}')`);
    seen.push(get('history-slot').innerHTML);
    assert.match(seen.at(-1), /First seen on the list<\/dt><dd class="hist-v">18 Nov 2024</, v);
    assert.doesNotMatch(seen.at(-1), /hist-pharm/, 'the package is on the list: nothing about leaving');
    // A card of the notices of one number alone, as an older build wrote it, is not the history of the package.
    assert.equal(run(ctx, `agrees(${JSON.stringify({...CARD, notices: 1})}, shard, historyShard)`), false);
  }
  assert.equal(seen[0], seen[1]);
});
test('without a card, a notice under the older number still tells of the first capture', async () => {
  const [ctx, get] = env(() => Promise.resolve({ok: false, status: 503, json: () => Promise.reject(Error('503'))}));
  ready(ctx, {shard: {...pageOf([after]), linked_events: [{...before, last_seen: '2024-11-18', listed_at_first_capture: true}]}});
  await run(ctx, "loadHistory('437717')");
  assert.match(get('history-slot').innerHTML, /Seen on the list: 18 Nov 2024 and 19 Oct–30 Nov 2026\./);
  assert.match(get('history-slot').innerHTML, /Already on the list in the first capture of the archive\./);
});

test('a card whose only difference is its estimate shows no card', async () => {
  const changed = mutate((d, c) => { c.end.estimate = '2026-11-30'; });
  assert.equal(await shown(changed, pageOf()), '');
});

test('999 captures in a 76-day interval and a wrong first_capture show no card', async () => {
  assert.equal(await shown(mutate((d, c) => { c.episodes[1].captures = 999; }), pageOf()), '');
  assert.equal(await shown(mutate((d, c) => { c.first_capture = ''; }), pageOf()), '');
  assert.equal(await shown(mutate((d, c) => { c.first_capture = 'series'; }), pageOf()), '');
});

test('the card has no stretch line, no removal day and no first-absence wording in either language', () => {
  const [ctx] = env();
  for (const lang of ['en', 'fi']) {
    const keys = Object.keys(run(ctx, `copy.${lang}`)).filter(k => /^hist/.test(k));
    for (const gone of ['histLLongest', 'histLongest', 'histLongest0', 'histLongestNote']) assert.equal(keys.includes(gone), false, `${lang} ${gone}`);
    for (const [key, text] of histTexts(ctx, lang)) assert.doesNotMatch(text, /\bup to\b|spanning|kattamana|First capture without|Ensimmäinen kaappaus ilman|Left the list|Poistui|days since then|jälkeisistä/i, `${lang} ${key}: ${text}`);
  }
  for (const lang of ['en', 'fi']) assert.equal('histLeft' in run(ctx, `copy.${lang}`), false, `${lang}: the sentence that the Last listing row replaces`);
  assert.equal(run(ctx, "copy.fi.histLeftLatest('30.11.2026')"), 'Ei listalla viimeisimmässä tilannekuvassa (30.11.2026).');
  const note = 'Between those captures, a changed start date is the same notice only if exactly one row with the same package, notification date and company left and exactly one arrived. A new notification date or company is a new notice.', noteFi = 'Näiden tilannekuvien välillä muutettu alkamispäivä on sama ilmoitus vain, jos täsmälleen yksi saman pakkauksen, ilmoituspäivän ja yrityksen rivi jäi pois ja täsmälleen yksi tuli tilalle. Uusi ilmoituspäivä tai yritys tarkoittaa uutta ilmoitusta.';
  assert.equal(run(ctx, "copy.en.histEndNone('14')"), `No change seen in the same notice between captures at most 14 days apart. ${note}`);
  assert.equal(run(ctx, "copy.fi.histEndNone('14')"), `Samassa ilmoituksessa ei havaittu muutosta enintään 14 päivän välein otettujen tilannekuvien välillä. ${noteFi}`);
  assert.equal(run(ctx, "copy.fi.histEndChanged(3, 2, 1, 31, '14', false, '', 1, 'latest')"), `Yrityksen arvio muuttui 3 kertaa samassa ilmoituksessa: 2 myöhemmäksi, 1 aikaisemmaksi. Suurin siirto myöhempään päivään: 31 päivää. Vain enintään 14 päivän välein otettujen tilannekuvien väliset muutokset lasketaan. ${noteFi}`);
  assert.ok(run(ctx, "copy.en.histEndChanged(1, 1, 0, 5, '14', false, '', 1, 'latest')").endsWith(note) && run(ctx, "copy.en.histEndChanged(2, 0, 2, 0, '14', false, '', 1, 'latest')").endsWith(note));
  assert.equal(run(ctx, 'copy.en.histFirstArchive'), 'Already on the list in the first capture of the archive. When that listing began is unknown.');
  assert.equal(run(ctx, 'copy.fi.histFirstArchive'), 'Jo listalla arkiston ensimmäisessä tilannekuvassa. Listauksen alkamisajankohta ei ole tiedossa.');
});

test('without a usable card, a notice with a gap or one that left still says when it was seen, inside "History"', async () => {
  const gap = {NordicArticleNumber: '437717', first_seen: '2024-11-18', last_seen: '2026-11-30', removed_on: null, Valid: 'K', UnavailableFrom: '2024-11-01',
    spans: [{first_seen: '2024-11-18', last_seen: '2024-11-18'}, {first_seen: '2026-09-15', last_seen: '2026-11-30'}], gaps: [{from: '2024-11-18', to: '2026-09-15', days: 666}]};
  const [ctx, get] = env(() => Promise.resolve({ok: false, status: 404, json: () => Promise.reject(Error('404'))}));
  ready(ctx, {shard: pageOf([gap])});
  run(ctx, "language = 'fi'");
  await run(ctx, "loadHistory('437717')");
  const html = get('history-slot').innerHTML;
  assert.match(html, /<h2 id="hist-title">Historia Fimean listalla<\/h2>/);
  assert.match(html, /<p class="hist-seen">Nähty listalla 18\.11\.2024 ja 15\.9\.–30\.11\.2026\. Päivien 18\.11\.2024 ja 15\.9\.2026 väliltä ei ole tietoa\.<\/p>/);
  assert.doesNotMatch(html, /hist-fact|<details[^>]* open/, 'no numbers from a card that could not be used');
  // A notice that left after a stretch without captures: that stretch has no data either.
  const left = {...gap, spans: [{first_seen: '2026-09-15', last_seen: '2026-10-20'}], gaps: [], last_seen: '2026-10-20', removed_on: '2026-11-30', removed_after_gap: true};
  const [other, slot] = env(() => Promise.resolve({ok: false, status: 404, json: () => Promise.reject(Error('404'))}));
  ready(other, {shard: pageOf([left])});
  await run(other, "loadHistory('437717')");
  assert.match(slot('history-slot').innerHTML, /Seen on the list: 15 Sep–20 Oct 2026\. There is no data between 20 Oct 2026 and 30 Nov 2026\./);
});

test('a failed history file keeps the first-capture caveat: the listing may have begun before the first capture', async () => {
  const fail = () => Promise.resolve({ok: false, status: 503, json: () => Promise.reject(Error('503'))});
  const caveat = {en: 'Already on the list in the first capture of the archive. When that listing began is unknown.', fi: 'Jo listalla arkiston ensimmäisessä tilannekuvassa. Listauksen alkamisajankohta ei ole tiedossa.'};
  const shownFor = async (events, lang) => {
    const [ctx, get] = env(fail);
    ready(ctx, {shard: pageOf(events)});
    run(ctx, `language='${lang}'`);
    await run(ctx, "loadHistory('437717')");
    assert.equal(run(ctx, 'historyShard'), null);
    return get('history-slot').innerHTML;
  };
  const base = {NordicArticleNumber: '437717', Valid: 'K', UnavailableFrom: '2024-09-02', gaps: []};
  // Listed in the first capture only, then gone (as VNR 094000).
  const left = {...base, first_seen: '2024-11-18', last_seen: '2024-11-18', removed_on: '2026-09-15', removed_after_gap: true, listed_at_first_capture: true, spans: [{first_seen: '2024-11-18', last_seen: '2024-11-18'}]};
  for (const lang of ['en', 'fi']) {
    const html = await shownFor([left], lang);
    assert.equal(html.split(caveat[lang]).length - 1, 1, `${lang}: ${html}`);
    assert.match(html, /<h2 id="hist-title">/);
    assert.doesNotMatch(html, /hist-fact/, 'no numbers from a file that failed');
  }
  // The flag alone is enough, also for a notice with no gap that is still listed.
  const plain = {...base, first_seen: '2026-11-01', last_seen: '2026-11-30', removed_on: null, listed_at_first_capture: true, spans: [{first_seen: '2026-11-01', last_seen: '2026-11-30'}]};
  assert.ok((await shownFor([plain], 'en')).includes(caveat.en));
  // An older notice of the package carries the flag: the caveat stays, and the first capture is named with the current notice's captures.
  const current = {...base, first_seen: '2026-11-01', last_seen: '2026-11-30', removed_on: null, listed_at_first_capture: false, spans: [{first_seen: '2026-11-01', last_seen: '2026-11-30'}]};
  const html = await shownFor([left, current], 'en');
  assert.ok(html.includes(caveat.en), html);
  assert.match(html, /Seen on the list: 18 Nov 2024 and 1 Nov–30 Nov 2026\. There is no data between 18 Nov 2024 and 15 Sep 2026\./);
  // No notice with the flag, no gap, still listed: nothing, as before.
  assert.equal(await shownFor([current], 'en'), '');
});
