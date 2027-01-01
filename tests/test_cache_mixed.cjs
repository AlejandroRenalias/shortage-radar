// A browser keeps a file for 10 minutes. A page must not show files of two builds together, and a script that fails must not leave "Loading".
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const read = name => fs.readFileSync('site/' + name, 'utf8');
// The scripts that a page loads before its own one (scripts/pages.py).
const NEEDS = {'patient.js': ['words.js', 'boxes.js'], 'shortages.js': ['words.js'], 'my.js': ['boxes.js'], 'stress.js': ['map.js'], 'briefing.js': ['research.js']};
function load(scripts, {search = '', page = '', files = {}, shared = s => s} = {}) {
  const elements = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', hidden: true, href: '', value: '', checked: false, open: false, clientWidth: 400, dataset: {}, parentElement: {},
    addEventListener() {}, setAttribute() {}, blur() {}, querySelectorAll: () => [], scrollIntoView() {}, appendChild() {}, replaceChildren() {}};
  const document = {getElementById: get, documentElement: {dataset: page ? {page} : {}, classList: {add() {}, remove() {}, toggle() {}}}, querySelector: () => ({}), querySelectorAll: () => []};
  const node = () => get("new" + Object.keys(elements).length);
  Object.assign(document, {createElement: node, createElementNS: node, createTextNode: node, addEventListener() {}});
  const fetch = url => url in files ? Promise.resolve({ok: true, json: () => Promise.resolve(structuredClone(files[url]))}) : Promise.reject(Error(url));
  const env = vm.createContext({Intl, Date, URLSearchParams, URL, setTimeout, clearTimeout, requestAnimationFrame: f => f(), addEventListener() {}, matchMedia: () => ({matches: false}), document,
    navigator: {language: 'en'}, localStorage: {getItem: () => null, setItem() {}}, fetch, location: {search, href: 'https://example.test/page' + search}, history: {replaceState() {}}, window: {addEventListener() {}}});
  vm.runInContext([read('i18n.js'), shared(read('lib.js'))].join('\n'), env);
  const run = () => vm.runInContext(scripts.flatMap(x => [...(NEEDS[x] || []), x]).map(read).join('\n'), env);
  return {env, get, document, run};
}
const settle = () => new Promise(resolve => setTimeout(resolve, 30));
async function open(script, options) {
  const page = load([script], options);
  page.run();
  await settle();
  return page;
}
const en = vm.runInContext('copy.en', load([]).env);
const fi = vm.runInContext('copy.fi', load([]).env);

// Two builds a day apart.
const NEW = '2026-12-02T05:00:00+00:00', OLD = '2026-12-01T05:00:00+00:00';
const meta = (stamp, day) => ({generated_at: stamp, snapshot_date: day, archive_start: '2026-11-01', last_checked: day, source_metadata: {}});
const notice = more => ({NordicArticleNumber: '408102', name: 'Lixiana', strength: '60 mg', Valid: 'K', removed_on: null, first_seen: '2026-11-01', last_seen: '2026-12-02',
  UnavailableFrom: '2026-11-01', EndingDate: '2027-01-01', DateOfTheNotification: '2026-10-01', Company: 'Co', impact: 'nogroup', ...more});
const summary = (stamp, day, total) => ({...meta(stamp, day), total, short_now: total, expected_soon: 0, company_count: 1, atc: {}, forms: {}, longest: [], newest: [], impact: {}});
const week = (stamp, to, count, fresh) => ({generated_at: stamp, from: '2026-11-23', to, days: 7, new: fresh, left: 41, count_from: 757, count_to: count});
const history = (stamp, day, count) => ({generated_at: stamp, history: [{date: '2026-11-25', count: 700, gap_days: 0}, {date: day, count, gap_days: 7}], max_gap_days: 14, end_changes: null, rss_counts: [], newly_critical: [], triage_counts: [], first_capture_count: 1});
const fresh = {summary: summary(NEW, '2026-12-02', 756), week: week(NEW, '2026-12-02', 756, 31), history: history(NEW, '2026-12-02', 756)};
const old = {summary: summary(OLD, '2026-11-30', 772), week: week(OLD, '2026-11-30', 772, 32), history: history(OLD, '2026-11-30', 772)};
const trendsFiles = (s, w, h) => ({'summary.json': s, 'week.json': w, 'history.json': h});

test('D6: a page script that fails to start does not mark the page ready, so the load error can show', () => {
  // An older shared script without a function that the page script calls.
  const page = load(['medicine.js'], {page: 'medicine', search: '?vnr=408102', shared: s => s.replace('const followBuild =', 'const olderName =')});
  assert.throws(page.run, /followBuild is not defined/);
  assert.equal(page.document.documentElement.dataset.appReady, undefined);
});

test('D6: shared set-up alone does not mark a page ready', () => {
  const page = load([]);
  vm.runInContext('start()', page.env);
  assert.equal(page.document.documentElement.dataset.appReady, undefined);
});

test('D6: every page script marks its page ready when it starts', async () => {
  for (const [script, name] of [['patient.js', 'index'], ['home.js', 'professionals'], ['shortages.js', 'shortages'], ['trends.js', 'trends'], ['medicine.js', 'medicine'], ['medicines.js', 'medicines'],
    ['group.js', 'group'], ['substance.js', 'substance'], ['my.js', 'my'], ['research.js', 'research'], ['map.js', 'map'], ['stress.js', 'stress'], ['briefing.js', 'briefing'], ['about.js', 'about'], ['critical.js', 'critical'], ['common.js', '404']]) {
    const page = load([script], {page: name});
    const get = page.document.getElementById;
    if (script === 'critical.js') page.document.getElementById = id => id === 'eu-q' ? null : get(id);
    page.run(); await settle();
    assert.equal(page.document.documentElement.dataset.appReady, 'true', script);
  }
});

test('D5: data files are asked from the host again, not only from the browser cache', () => {
  const calls = [];
  const page = load([]);
  page.env.fetch = (...args) => { calls.push(args); return new Promise(() => {}); };
  vm.runInContext("fetchJson('week.json')", page.env);
  assert.equal(calls[0][1].cache, 'no-cache');
});

test('D5: trends with an older week.json shows no count of it', async () => {
  const {get} = await open('trends.js', {page: 'trends', files: trendsFiles(fresh.summary, old.week, fresh.history)});
  assert.equal(get('week-facts').innerHTML, '');
  assert.equal(get('week-window').textContent, en.mixedBuild);
  assert.match(get('chart').innerHTML, /<svg/);
});

test('D5: trends with an older summary.json shows neither the newer week nor the newer chart beside it', async () => {
  const {get} = await open('trends.js', {page: 'trends', files: trendsFiles(old.summary, fresh.week, fresh.history)});
  assert.equal(get('week-facts').innerHTML, '');
  assert.equal(get('chart').innerHTML, '');
  for (const id of ['week-window', 'history-note', 'end-changes-note', 'new-crit-method']) assert.equal(get(id).textContent, en.mixedBuild, id);
});

test('D5: a week.json or history.json saved before they had a build time is not combined either', async () => {
  const bare = ({generated_at, ...rest}) => rest;
  const {get} = await open('trends.js', {page: 'trends', files: trendsFiles(fresh.summary, bare(fresh.week), bare(fresh.history))});
  assert.equal(get('week-facts').innerHTML, '');
  assert.equal(get('chart').innerHTML, '');
});

test('a week.json or history.json without one of its parts shows no number, and the page says that it did not load', async () => {
  const without = (d, key) => Object.fromEntries(Object.entries(d).filter(([k]) => k !== key));
  for (const key of ['from', 'days', 'new', 'left', 'count_from', 'count_to']) {
    const files = trendsFiles(fresh.summary, without(fresh.week, key), fresh.history), {get} = await open('trends.js', {page: 'trends', files});
    assert.deepEqual([get('week').hidden, get('week-window').textContent, get('week-facts').innerHTML], [false, en.weekError, ''], key);
    assert.match(get('chart').innerHTML, /<svg/);
    const pros = await open('home.js', {page: 'professionals', files});
    assert.ok(!/NaN|undefined/.test(pros.get('facts').innerHTML) && pros.get('facts').innerHTML.includes(en.factTotal), key);
    assert.equal(pros.get('facts-since').textContent, en.weekError, key);
  }
  for (const key of ['history', 'max_gap_days', 'first_capture_count']) {
    const {get} = await open('trends.js', {page: 'trends', files: trendsFiles(fresh.summary, fresh.week, without(fresh.history, key))});
    assert.equal(get('chart').innerHTML, '', key);
    for (const id of ['history-note', 'end-changes-note', 'new-crit-method']) assert.equal(get(id).textContent, en.historyError, `${key} ${id}`);
  }
  // A count below zero is no count either, and the changed end dates have a note of their own: the rest of the history stays.
  for (const change of [{history: [{date: '2026-12-02', count: -1, gap_days: 0}]}, {first_capture_count: -1}]) assert.equal((await open('trends.js', {page: 'trends', files: trendsFiles(fresh.summary, fresh.week, {...fresh.history, ...change})})).get('chart').innerHTML, '');
  const whole = {current: 5, changed: 2, from: '2026-11-25', to: '2026-12-02', max_gap_days: 14};
  for (const changes of [{current: 3}, ...Object.keys(whole).map(key => without(whole, key)), {...whole, changed: 6}, undefined]) {
    const page = await open('trends.js', {page: 'trends', files: trendsFiles(fresh.summary, fresh.week, {...fresh.history, end_changes: changes})});
    assert.deepEqual([page.get('end-changes-text').textContent, page.get('end-changes-note').textContent], ['', en.historyError]);
    assert.match(page.get('chart').innerHTML, /<svg/);
  }
  const shown = await open('trends.js', {page: 'trends', files: trendsFiles(fresh.summary, fresh.week, {...fresh.history, end_changes: whole})});
  assert.match(shown.get('end-changes-text').textContent, /^2 of the 5 /);
  // A broken summary.json is not a script error of its own when the week comes after it.
  const lost = [], note = error => lost.push(error.message);
  process.on('unhandledRejection', note);
  await open('home.js', {page: 'professionals', files: trendsFiles(without(fresh.summary, 'newest'), fresh.week, fresh.history)});
  await new Promise(resolve => setTimeout(resolve, 20));
  process.off('unhandledRejection', note);
  assert.deepEqual(lost, []);
  // No capture to compare with is no fault: the page has no week then.
  const {get} = await open('trends.js', {page: 'trends', files: trendsFiles(fresh.summary, null, fresh.history)});
  assert.deepEqual([get('week').hidden, get('week-window').textContent], [true, '']);
  assert.equal((await open('home.js', {page: 'professionals', files: trendsFiles(fresh.summary, null, fresh.history)})).get('facts-since').textContent, '');
});

test('D5: the week panel closes with the count of week.json itself, and files of one build show everything', async () => {
  const {get} = await open('trends.js', {page: 'trends', files: trendsFiles({...fresh.summary, total: 999}, fresh.week, fresh.history)});
  assert.ok(get('week-facts').innerHTML.includes(en.weekTotalNote('756', '757', '23 Nov 2026')), get('week-facts').innerHTML);
  assert.ok(!get('week-facts').innerHTML.includes('999'));
  assert.match(get('chart').innerHTML, /<svg/);
  for (const id of ['week-window', 'history-note', 'new-crit-method']) assert.notEqual(get(id).textContent, en.mixedBuild, id);
});

test('D5: the professional page shows no week counts of another build', async () => {
  for (const w of [old.week, fresh.week]) {
    const mixed = w === old.week;
    const pros = load(['home.js'], {page: 'professionals', files: {'summary.json': fresh.summary, 'week.json': w}});
    pros.get('hero-line').dataset = {count: '1', soon: '0'};
    pros.run(); await settle();
    assert.equal(pros.get('facts').innerHTML.includes('31'), !mixed);
    assert.equal(pros.get('facts').innerHTML.includes('32'), false);
    assert.equal(pros.get('facts-since').textContent === en.mixedBuild, mixed);
  }
});

test('the packages that left on their estimated end date are named under "Left the list"', async () => {
  const open_ = async (scripts, options) => { const page = load(scripts, options); if (options.page === 'professionals') page.get('hero-line').dataset = {count: '1', soon: '0'}; page.run(); await settle(); return page; };
  const lists = {'current.json': {...meta(NEW, '2026-12-02'), events: []}, 'removed.json': {...meta(NEW, '2026-12-02'), events: []}};
  // An older week file has no such number, and a number above the total is not shown.
  for (const [value, text] of [[30, '30 of them were still listed'], [1, '1 of them was still listed'], [0, ''], [undefined, ''], [42, ''], ['30', '']]) {
    const files = {'summary.json': fresh.summary, 'week.json': {...fresh.week, left_on_end: value}, ...lists};
    const pros = await open_(['home.js'], {page: 'professionals', files});
    for (const shown of [pros.get('facts').innerHTML]) {
      assert.ok(shown.includes('This does not show that supply returned.'), shown);
      assert.equal(shown.includes('estimated end date'), text !== '', `${value}: ${shown}`);
      assert.ok(shown.includes(text));
    }
  }
});

const shard = (stamp, day, events) => ({...meta(stamp, day), events, groups: {}});
const left = notice({removed_on: '2026-11-09', last_seen: '2026-11-08'});
const medicine = (p, source) => open('medicine.js', {page: 'medicine', search: '?vnr=408102', files: {'p/02.json': p, ...(source ? {'source.json': source} : {})}});

test('D5: the medicine page shows no status from a p/NN.json of another build', async () => {
  const {get} = await medicine(shard(OLD, '2026-11-30', [left]), meta(NEW, '2026-12-02'));
  const html = get('medicine').innerHTML;
  assert.ok(html.includes(en.mixedBuild) && html.includes(en.myUnchecked), html);
  for (const text of ['Lixiana', en.medLeft, en.statusNow, 'hero-status', 'follow-btn']) assert.ok(!html.includes(text), text);
});

test('the page of a substance shows no package from a file of another build, and shows the page of one build or without source.json', async () => {
  const pack = {vnr: '000001', name: 'Oxynorm', label: ['28', '28'], runs: []}, page = {fi: 'oksikodoni', en: 'Oxycodone', brand: '', forms: [{fi: 'kapseli', en: 'Capsule', strengths: [{strength: '5 mg', packs: [pack]}]}]};
  const file = (stamp, day) => ({v: 1, ...meta(stamp, day), days: [day], pages: {N02AA05: page}});
  const shown = async (shard, source) => (await open('substance.js', {page: 'substance', search: '?atc=N02AA05&vnr=000001', files: {'a/N02.json': shard, ...(source ? {'source.json': source} : {})}})).get('substance').innerHTML;
  for (const [x, y] of [[OLD, NEW], [NEW, OLD]]) {
    const html = await shown(file(x, '2026-12-02'), meta(y, '2026-12-02'));
    assert.ok(html.includes(en.mixedBuild) && html.includes(en.myUnchecked), html);
    for (const text of ['Oxynorm', 'Oxycodone', en.sbNot, 'sp-follow']) assert.ok(!html.includes(text), text);
  }
  for (const source of [meta(NEW, '2026-12-02'), null]) {
    const html = await shown(file(NEW, '2026-12-02'), source);
    assert.ok(html.includes('Oxynorm') && !html.includes(en.mixedBuild), html);
  }
});

test('the page of a group shows no package from a file of another build, and shows the page of one build or without source.json', async () => {
  const pack = (vnr, listed) => ({vnr, name: 'Oxynorm', strength: '5 mg', pack_label: {en: '28', fi: '28'}, company: 'Co', listed, alt: !listed, link: ''});
  const group = {heading: {substance: 'Oxycodone', strength: '5 mg', form: 'kapseli'}, counts: {listed: 1, alternatives: 1, companies: 1}, alt_companies: ['Co'], packages: [pack('000001', true), pack('000002', false)]};
  const file = (stamp, groups = {'0733': group}) => ({v: 1, ...meta(stamp, '2026-12-02'), groups});
  const shown = async (shard, source) => (await open('group.js', {page: 'group', search: '?g=0733', files: {'g/33.json': shard, ...(source ? {'source.json': source} : {})}})).get('group').innerHTML;
  // A file without the group would say that no package of it is on the list.
  for (const shard of [file(OLD), file(OLD, {}), {...file(OLD), generated_at: undefined}]) for (const [x, y] of [[shard, NEW], [{...shard, generated_at: shard.generated_at && NEW}, OLD]]) {
    const html = await shown(x, meta(y, '2026-12-02'));
    assert.ok(html.includes(en.mixedBuild) && html.includes(en.myUnchecked), html);
    for (const text of ['Oxynorm', 'Oxycodone', en.grpOffList, en.grpOnList, 'no package of this group', 'grp-row']) assert.ok(!html.includes(text), text);
  }
  for (const source of [meta(NEW, '2026-12-02'), null]) {
    const html = await shown(file(NEW), source);
    assert.ok(html.includes('Oxynorm') && !html.includes(en.mixedBuild), html);
  }
});

test('D5: the medicine page of one build shows its status; without source.json there is nothing to compare with', async () => {
  for (const source of [meta(NEW, '2026-12-02'), null]) {
    const {get} = await medicine(shard(NEW, '2026-12-02', [notice()]), source);
    const html = get('medicine').innerHTML;
    assert.ok(html.includes(en.statusNow) && !html.includes(en.mixedBuild), html);
  }
});

const listFile = (stamp, events) => ({...meta(stamp, '2026-12-02'), events});

test('D5: the home search answers with no card when its lists are from different builds', async () => {
  const gone = notice({NordicArticleNumber: '111111', name: 'Goneby', removed_on: '2026-11-09', last_seen: '2026-11-08'});
  const search = async (current, removed, q) => (await open('patient.js', {page: 'index', search: '?q=' + q,
    files: {'summary.json': fresh.summary, 'week.json': fresh.week, 'current.json': current, 'removed.json': removed, 'names.json': {names: [], substances: []}}})).get('pt-results').innerHTML;
  for (const [current, removed] of [[listFile(OLD, [notice()]), listFile(NEW, [gone])], [listFile(NEW, [notice()]), listFile(OLD, [gone])], [listFile(OLD, [notice()]), listFile(OLD, [gone])]]) {
    const html = await search(current, removed, 'lixiana');
    assert.ok(html.includes(en.mixedBuild) && !html.includes(en.ptShortage), html);
  }
  const same = await search(listFile(NEW, [notice()]), listFile(NEW, [gone]), 'lixiana');
  assert.ok(same.includes(en.ptShortage) && !same.includes(en.mixedBuild), same);
});

test('D5: the shortage list shows no "earlier on the list" row from another build', async () => {
  const gone = notice({NordicArticleNumber: '111111', name: 'Goneby', removed_on: '2026-11-09', last_seen: '2026-11-08'});
  for (const stamp of [OLD, NEW]) {
    const page = load(['shortages.js'], {search: '?q=goneby', files: {'current.json': listFile(NEW, []), 'removed.json': listFile(stamp, [gone])}});
    page.env.document.querySelector = () => ({checked: false});
    page.run(); await settle();
    const html = page.get('list').innerHTML;
    assert.equal(html.includes('Goneby'), stamp === NEW, html);
    assert.equal(html.includes(en.mixedBuild), stamp === OLD, html);
  }
});

test('D6: with an older lib.js kept by the browser, the home search shows the load error and not "Loading"', async () => {
  const older = s => s.replace('const sameBuild =', 'const notYet =').replace('function markReady()', 'function notYetReady()');
  const page = load(['patient.js'], {page: 'index', search: '?q=lixiana', shared: older,
    files: {'summary.json': fresh.summary, 'week.json': fresh.week, 'current.json': listFile(NEW, [notice()]), 'removed.json': listFile(NEW, []), 'names.json': {names: [], substances: []}}});
  assert.throws(page.run, /markReady is not defined/);
  page.get('loading').hidden = false;
  await settle();
  assert.equal(page.get('load-error').hidden, false);
  assert.equal(page.get('loading').hidden, true);
  assert.equal(page.get('pt-results').innerHTML, '');
});

test('without the places for the boxes in the page, the scripts of the home page still answer the search', async () => {
  const page = load(['patient.js'], {page: 'index', search: '?q=lixiana',
    files: {'summary.json': fresh.summary, 'week.json': fresh.week, 'current.json': listFile(NEW, [notice()]), 'removed.json': listFile(NEW, []), 'names.json': {names: [], substances: []}}});
  const get = page.document.getElementById;
  page.document.getElementById = id => ['pt-boxes', 'pt-said'].includes(id) ? null : get(id);
  page.get('loading').hidden = false;
  page.run(); await settle();
  assert.equal(page.document.documentElement.dataset.appReady, 'true');
  assert.ok(page.get('pt-results').innerHTML.includes(en.ptShortage), page.get('pt-results').innerHTML);
  assert.equal(page.get('loading').hidden, true);
  assert.equal(page.get('load-error').hidden, true);
});

test('the new text is in English and Finnish', () => {
  assert.ok(en.mixedBuild && fi.mixedBuild && en.mixedBuild !== fi.mixedBuild);
});
