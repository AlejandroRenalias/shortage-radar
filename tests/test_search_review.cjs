// Full-site review fixes: whole strengths in the list search, English unit words, package-number misses and the order of the grouped view.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const read = name => fs.readFileSync('site/' + name, 'utf8');
function load(scripts = [], {search = '', fetch = () => new Promise(() => {}), page = ''} = {}) {
  const elements = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', hidden: true, href: '', value: '', checked: false, open: false, dataset: {}, parentElement: {}, addEventListener() {}, setAttribute() {}, blur() {}};
  const document = {getElementById: get, documentElement: {dataset: page ? {page} : {}, classList: {add() {}, remove() {}, toggle() {}}}, querySelector: () => ({}), querySelectorAll: () => []};
  const env = vm.createContext({Intl, Date, URLSearchParams, URL, setTimeout, clearTimeout, matchMedia: () => ({matches: false}), document, navigator: {language: 'en'}, localStorage: {getItem: () => null, setItem() {}},
    fetch, location: {search, href: 'https://example.test/page' + search}, history: {replaceState() {}}, window: {addEventListener() {}}});
  vm.runInContext(['i18n.js', 'lib.js', ...scripts].map(read).join('\n'), env);
  return [env, get];
}
const settle = () => new Promise(resolve => setTimeout(resolve, 20));
const serve = files => url => files[url] ? Promise.resolve({ok: true, json: () => Promise.resolve(files[url])}) : Promise.reject(Error(url));
const [lib] = load();
const found = (strengths, query) => strengths.filter(strength => lib.searchMatches({name: 'Medicine', strength, substances: 'Substance'}, query));

test('D1: "5 mg" and "5mg" find the whole number and unit only', () => {
  const strengths = ['5 mg', '25 mg', '75 mg', '0.5 mg', '2.5 mg', '8 mg / 2.5 mg', '5 mg/ml', '5 mg / 160 mg', '10 mg / 5 mg', '5 / 160 mg', '5 mg/g + 1 mg/g', '5 mikrog', '15 mg', ''];
  const want = ['5 mg', '5 mg / 160 mg', '10 mg / 5 mg', '5 / 160 mg'];
  for (const query of ['5 mg', '5mg', '5 MG', '5 mg']) assert.deepEqual(found(strengths, query), want, query);
  for (const query of ['5 mg.', '(5 mg)', '5 mg,']) assert.deepEqual(found(strengths, query), want, query);
  assert.deepEqual(found(['25 mg + 10 mg'], '5mg+10mg'), []);
  assert.deepEqual(found(strengths, '5 mg/ml'), ['5 mg/ml']);
  assert.deepEqual(found(strengths, '5mg/m'), ['5 mg/ml'], 'a unit still being typed');
  assert.deepEqual(found(strengths, '5 / 160 mg'), ['5 mg / 160 mg', '5 / 160 mg']);
  assert.deepEqual(found(strengths, 'medicine 5 mg'), want, 'with the name');
  assert.deepEqual(found(strengths, 'other 5 mg'), []);
});

test('D1: a decimal never matches inside a larger number', () => {
  const strengths = ['2.5 mg', '12.5 mg', '22.5 mg', '2.55 mg', '10 mg / 2.5 mg', '2.5 mg/ml'];
  for (const query of ['2,5', '2.5']) assert.deepEqual(found(strengths, query), ['2.5 mg', '10 mg / 2.5 mg', '2.5 mg/ml'], query);
  for (const query of ['2,5 mg', '2.5mg']) assert.deepEqual(found(strengths, query), ['2.5 mg', '10 mg / 2.5 mg'], query);
});

test('D1: element units, spaced thousands and the whole strength as written still match', () => {
  for (const strength of ['320 mg I/ml', '50 mg Fe / ml', '10 000 IU/ml', '1 g / 5 ml', '100 mikrog/tunti', '9.5 mg / 24 tuntia', '0.3 mg/annos', '5 %', '(2.5+5) mg/ml', '5/10/20 mg']) assert.deepEqual(found([strength], strength), [strength], strength);
  assert.deepEqual(found(['320 mg I/ml', '10 000 IU/ml'], '320 mg'), []);
  assert.deepEqual(found(['10 000 IU/ml'], '000 iu/ml'), []);
});

const UNIT_STRENGTHS = ['160 mikrog/annos', '9.5 mg / 24 tuntia', '25 mikrog/tunti', '1 mg / 1 vuorokausi', '2 mg / vuorokautta', '100 yksikköä', '1 yksikkö/ml', '100 Allergan-yksikköä', '200 Speywood-yksikköä/ml', '50 mikrog / 5 annosta', '10 mg / 16 h', '5 µg', '1 mikrogrammaa/2 ml'];
test('D2: a strength as the page shows it, in English or Finnish, is the same strength', () => {
  const normalize = vm.runInContext('normalizeStrength', lib);
  for (const lang of ['en', 'fi']) {
    vm.runInContext(`language='${lang}'`, lib);
    for (const raw of UNIT_STRENGTHS) assert.equal(normalize(lib.strengthText({strength: raw})), normalize(raw), `${lang} ${raw}`);
  }
  vm.runInContext("language='en'", lib);
});

test('D2: the English suggestion opens its card instead of coming back', () => {
  const [env] = load(['patient.js']);
  env.rows = UNIT_STRENGTHS.map((strength, i) => ({NordicArticleNumber: String(100000 + i), name: `Product${'abcdefghijklm'[i]}`, strength}));
  env.index = {names: [], substances: []};
  for (const row of env.rows) {
    env.q = `${row.name} ${env.strengthText(row)}`;
    assert.deepEqual(Array.from(vm.runInContext('answerFor(q, rows, [], index).map(x => x.state)', env)), ['shortage'], env.q);
  }
});

const CURRENT = {events: [{NordicArticleNumber: '111111', name: 'Listed', strength: '1 mg', Valid: 'K'}], snapshot_date: '2026-11-21', generated_at: 'x'};
const PAGE_FILES = {'current.json': CURRENT, 'names.json': {names: [], substances: []}};
async function home(search, files) {
  const [env, get] = load(['patient.js'], {search, page: 'index', fetch: serve(files)});
  await settle();
  return [env, get('pt-results').innerHTML, vm.runInContext('copy.en', env)];
}

test('D3: a package-number miss says nothing about the register', async () => {
  const [env, html, t] = await home('?q=033118', {...PAGE_FILES, 'removed.json': {events: []}});
  assert.ok(!html.includes(t.ptNotFound), html);
  assert.ok(t.ptVnrNotFound && html.includes(t.ptVnrNotFound), html);
  for (const lang of ['en', 'fi']) for (const key of ['ptVnrNotFound', 'ptVnrUnchecked', 'ptVnrNext']) assert.ok(vm.runInContext(`copy.${lang}.${key}`, env), `${lang} ${key}`);
});

test('D3: when the earlier lists do not load, a package number "could not be checked"', async () => {
  const [, html, t] = await home('?q=093260', PAGE_FILES);
  assert.ok(t.ptVnrUnchecked && html.includes(t.ptVnrUnchecked), html);
  assert.ok(!html.includes(t.ptNotFound) && !html.includes(t.ptVnrNotFound));
});

test('D3: a listed package number keeps its card when the earlier lists do not load', async () => {
  const [, html, t] = await home('?q=111111', PAGE_FILES);
  assert.ok(html.includes(t.ptShortage), html);
});

const medicine = (vnr, name, from, end) => ({NordicArticleNumber: vnr, name, medicine: name, strength: '1 mg', form: 'tabletti', atc: 'N01', impact: 'no_alternative', UnavailableFrom: from, EndingDate: end, removed_on: null});
const GROUPS = [medicine('1', 'Alpha', '2026-05-01', '2027-03-01'), medicine('2', 'Beta', '2026-03-01', ''), medicine('3', 'Gamma', '2026-04-01', '2027-04-01'), medicine('4', 'Gamma', '2026-01-01', '2026-12-03'), medicine('5', 'Delta', '2026-02-01', '2027-01-01')];
test('D4: the grouped view is ordered by the best package of each medicine for the chosen date sort', async () => {
  const want = {'': 'Alpha Beta Delta Gamma', name: 'Alpha Beta Delta Gamma', end: 'Gamma Delta Alpha Beta', longest: 'Gamma Delta Beta Alpha'};
  for (const [sort, order] of Object.entries(want)) {
    const [, get] = load(['shortages.js'], {search: '?impact=no_alternative' + (sort ? '&sort=' + sort : ''), fetch: serve({'current.json': {events: GROUPS, snapshot_date: '2026-11-21'}})});
    await settle();
    assert.equal([...get('list').innerHTML.matchAll(/class="crit-name">(\w+)/g)].map(m => m[1]).join(' '), order, sort || 'default');
  }
});
