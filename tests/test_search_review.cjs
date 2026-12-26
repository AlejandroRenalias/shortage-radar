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

test('D1: a number in the query never starts inside a longer number; "5 mg" and "5mg" are the same', () => {
  const strengths = ['5 mg', '25 mg', '75 mg', '0.5 mg', '2.5 mg', '8 mg / 2.5 mg', '5 mg/ml', '5 mg / 160 mg', '10 mg / 5 mg', '5 / 160 mg', '(2.5+5) mg/ml', '5 mikrog', '15 mg', ''];
  const want = ['5 mg', '5 mg/ml', '5 mg / 160 mg', '10 mg / 5 mg', '5 / 160 mg', '(2.5+5) mg/ml'];
  for (const query of ['5 mg', '5mg', '5 MG', '5 mg', 'medicine 5 mg']) assert.deepEqual(found(strengths, query), want, query);
  for (const query of ['2,5 mg', '2.5mg', '2,5']) assert.deepEqual(found(['2.5 mg', '12.5 mg', '22.5 mg', '10 mg / 2.5 mg'], query), ['2.5 mg', '10 mg / 2.5 mg'], query);
});

test('D1: a unit never turns into another unit', () => {
  assert.deepEqual(found(['1 g', '1 mg', '1 mikrog', '1 GBq', '21 g', '1 mg / 5 g'], '1 g'), ['1 g']);
  assert.deepEqual(found(['5 ml', '10 mg / 5 ml', '5 mikrog'], '5 mg'), []);
});

test('D1: nothing else is stricter than the text search: a denominator or a partial strength still matches', () => {
  for (const [strength, query] of [['100 mg/ml', '100 mg'], ['5 mikrog/tunti', '5 mikrog'], ['100 mg/ml', 'medicine 100 mg'], ['5 mikrog/tunti', 'medicine 5 mikr'], ['5 mg', 'medicine 5 m'], ['320 mg I/ml', '320 mg'], ['2.55 mg', '2,5']]) assert.deepEqual(found([strength], query), [strength], query);
});

test('D1: a partly typed thousands number and "anti-Xa IU" still match', () => {
  assert.deepEqual(found(['100 000 IU/ml', '100\u00a0000 IU/ml'], 'medicine 100'), ['100 000 IU/ml', '100\u00a0000 IU/ml']);
  assert.deepEqual(found(['4500 anti-Xa IU'], '4500 IU'), ['4500 anti-Xa IU']);
  assert.deepEqual(found(['14500 anti-Xa IU'], '4500 IU'), []);
});

test('D1: spaced thousands match however they are written', () => {
  for (const stored of ['100 000 IU/ml', '100 000 IU/ml']) for (const query of ['100 000 IU/ml', '100 000 IU/ml', '100  000 IU/ml', '100000 IU/ml', 'medicine 100 000']) assert.deepEqual(found([stored], query), [stored], query);
  assert.deepEqual(found(['100 000 IU/ml'], '000 IU'), []);
});

const UNIT_STRENGTHS = ['160 mikrog/annos', '9.5 mg / 24 tuntia', '25 mikrog/tunti', '1 mg / 1 vuorokausi', '2 mg / vuorokautta', '100 yksikköä', '1 yksikkö/ml', '100 Allergan-yksikköä', '200 Speywood-yksikköä/ml', '50 mikrog / 5 annosta', '10 mg / 16 h', '5 µg', '1 mikrogrammaa/2 ml',
  '27.5 mikrog/suihke', '160 mikrog / 4.5 mikrog / inhalaatio', '125 mikrog + 50 mikrog /painallus', '5 mg / pumpun painallus', '2.2 mg/pumpun käyttökerta', '2.5 mg/tippa', '25 mikrogrammaa / annos', '10 mikrog/ vapautunut annos', '20 mikrog / 80 mikrol', '500 mikromol/ml', '10 000 solua / mikrolitra', '0.23 x 10E6 elinkykyisiä CD34+ -soluja/ml', '2 x 10exp13 vektorigenomia/ml', '1 x 10exp13 genomikopiota/ml', '3x10exp11 viruspartikkelia/ml', '10-70 solupalloa/cm2', '200 milj. mikropalloa', '3 milj.IU/0.5 ml', '2 miljoonaa KY', '1 miljoona KY', '1400 anti-hepariini KY/ml', '1.5 % glukoosi, 1.25 mmol/l kalsium', '4 mmol/l kalium', '1.2 mmol/l fosfaatti', '25 mg ja 100 mg'];
test('D2: a strength as the page shows it, in English or Finnish, is the same strength', () => {
  const normalize = vm.runInContext('normalizeStrength', lib);
  for (const lang of ['en', 'fi']) {
    vm.runInContext(`language='${lang}'`, lib);
    for (const raw of UNIT_STRENGTHS) {
      const shown = lib.strengthText({strength: raw});
      // Also without a space ("2.2mg/pumpactuation"), when two words of a strength stand together.
      for (const typed of [shown, shown.replace(/\s+/g, ''), raw.replace(/\s+/g, '')]) assert.equal(normalize(typed), normalize(raw), `${lang} ${typed}`);
    }
  }
  vm.runInContext("language='en'", lib);
});

test('D2: the English suggestion opens its card instead of coming back', () => {
  const [env] = load(['words.js', 'boxes.js', 'patient.js']);
  env.rows = UNIT_STRENGTHS.map((strength, i) => ({NordicArticleNumber: String(100000 + i), name: `Product${String.fromCharCode(97 + i % 26, 97 + Math.floor(i / 26))}`, strength}));
  env.index = {names: [], substances: []};
  for (const row of env.rows) {
    env.q = `${row.name} ${env.strengthText(row)}`;
    assert.deepEqual(Array.from(vm.runInContext('answerFor(q, rows, [], index).map(x => x.state)', env)), ['shortage'], env.q);
  }
});

const CURRENT = {events: [{NordicArticleNumber: '111111', name: 'Listed', strength: '1 mg', Valid: 'K'}], snapshot_date: '2026-11-21', generated_at: 'x'};
const PAGE_FILES = {'current.json': CURRENT, 'names.json': {names: [], substances: []}};
async function home(search, files) {
  const [env, get] = load(['words.js', 'boxes.js', 'patient.js'], {search, page: 'index', fetch: serve(files)});
  await settle();
  return [env, get('pt-results').innerHTML, vm.runInContext('copy.en', env)];
}

test('D3: a package-number miss says nothing about the register', async () => {
  const [env, html, t] = await home('?q=033118', {...PAGE_FILES, 'removed.json': {events: [], generated_at: 'x'}});
  assert.ok(!html.includes(t.ptNotFound), html);
  assert.ok(t.ptVnrNotFound && html.includes(t.ptVnrNotFound), html);
  for (const lang of ['en', 'fi']) for (const key of ['ptVnrNotFound', 'ptVnrUnchecked', 'ptVnrNext']) assert.ok(vm.runInContext(`copy.${lang}.${key}`, env), `${lang} ${key}`);
});

test('a package number that is on no list has the row of its package, also when it is typed as on the box', async () => {
  const shard = packs => ({events: [], snapshot_date: '2026-11-21', generated_at: 'x', packs});
  const files = {...PAGE_FILES, 'removed.json': {events: [], generated_at: 'x'}, 'p/05.json': shard({'371305': ['Adempas', '1.5 mg', '42 tablets', '42 tablettia', 'C02KX05', '2027-01-01', 0, '']}), 'p/18.json': shard({})};
  for (const q of ['371305', '37 13 05', '37-13-05', 'Vnr 371305', 'VNR: 37 13 05', 'vnr371305']) {
    const [, html, t] = await home('?q=' + encodeURIComponent(q), files);
    assert.ok(html.includes('href="substance.html?atc=C02KX05&vnr=371305"') && html.includes('Adempas') && html.includes(t.ptNotListed) && html.includes(t.ptNotListedNote) && /Leaves the market on 1.Jan.2027/.test(html), `${q}: ${html}`);
    assert.ok(!html.includes(t.ptVnrNotFound), q);
  }
  // A package that has left the market says so instead of "not on the list".
  const [, gone, words] = await home('?q=371305', {...files, 'p/05.json': shard({'371305': ['Adempas', '1.5 mg', '42 tablets', '42 tablettia', 'C02KX05', '2026-11-01', 1, '']})});
  assert.ok(/Not on the market since 1.Nov.2026\./.test(gone) && gone.includes(words.sbEndedAsk) && !gone.includes(words.ptNotListed) && !/Leaves the market|Left the market/.test(gone), gone);
  // A number that the file does not have, and a file of another build: nothing is said about the package.
  for (const [q, more] of [['033118', {}], ['371305', {'p/05.json': {...files['p/05.json'], generated_at: 'y'}}]]) {
    const [, html, t] = await home('?q=' + q, {...files, ...more});
    assert.ok(html.includes(t.ptVnrNotFound) && !html.includes('Adempas'), html);
  }
  for (const q of ['3713', '3713055', '100 mg 5 ml']) assert.ok(!(await home('?q=' + encodeURIComponent(q), files))[1].includes('Adempas'), q);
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

test('a possible name of a listed package cannot produce a false absence', () => {
  const [env] = load(['words.js', 'boxes.js', 'patient.js']);
  env.rows = [
    {NordicArticleNumber: '018486', Valid: 'K', strength: '100 mg', substitution_group: null,
      unresolved_search: ['AuditFormerBrand', 'Topimax'].map(name => ({name, strength: '100 mg'}))},
    {NordicArticleNumber: '111111', Valid: 'K', name: 'Topimax', strength: '100 mg'},
  ];
  env.past = [{NordicArticleNumber: '222222', name: 'AuditFormerBrand', strength: '100 mg', removed_on: '2026-12-01'}];
  env.index = {names: ['Topimax|100 mg', 'AuditFormerBrand|100 mg', 'Panadol|500 mg'], substances: []};
  const render = (q) => {
    env.q = q;
    return vm.runInContext('resultsMarkup(answerFor(q, rows, past, index))', env);
  };
  for (const [lang, message] of [
    ['en', 'We could not confirm whether the reported shortage matches this name.'],
    ['fi', 'Emme voineet varmistaa, koskeeko ilmoitettu saatavuushäiriö tätä nimeä.'],
  ]) {
    vm.runInContext('language=' + JSON.stringify(lang), env);
    const t = vm.runInContext('copy[language]', env);
    for (const name of ['Topimax', 'AuditFormerBrand']) {
      const html = render(name + ' 100 mg');
      assert.ok(html.includes(message), html);
      assert.ok(!html.includes(t.ptNotListed), html);
      assert.doesNotMatch(html, /medicine\.html\?vnr=018486/);
    }
    assert.match(render('Topimax 100 mg'), /medicine\.html\?vnr=111111/);
    assert.match(render('018486'), /medicine\.html\?vnr=018486/);
    assert.ok(render('Panadol 500 mg').includes(t.ptNotListed));
  }
});

const medicine = (vnr, name, from, end) => ({NordicArticleNumber: vnr, name, medicine: name, strength: '1 mg', form: 'tabletti', atc: 'N01', impact: 'no_alternative', UnavailableFrom: from, EndingDate: end, removed_on: null});
const GROUPS = [medicine('1', 'Alpha', '2026-05-01', '2027-03-01'), medicine('2', 'Beta', '2026-03-01', ''), medicine('3', 'Gamma', '2026-04-01', '2027-04-01'), medicine('4', 'Gamma', '2026-01-01', '2026-12-03'), medicine('5', 'Delta', '2026-02-01', '2027-01-01')];
test('D4: the grouped view is ordered by the best package of each medicine for the chosen date sort', async () => {
  const want = {'': 'Alpha Beta Delta Gamma', name: 'Alpha Beta Delta Gamma', end: 'Gamma Delta Alpha Beta', longest: 'Gamma Delta Beta Alpha'};
  for (const [sort, order] of Object.entries(want)) {
    const [, get] = load(['words.js', 'shortages.js'], {search: '?impact=no_alternative' + (sort ? '&sort=' + sort : ''), fetch: serve({'current.json': {events: GROUPS, snapshot_date: '2026-11-21'}})});
    await settle();
    assert.equal([...get('list').innerHTML.matchAll(/class="crit-name">(\w+)/g)].map(m => m[1]).join(' '), order, sort || 'default');
  }
});

test('D4: "Current first" puts medicines with a current shortage before those with only upcoming ones', async () => {
  const rows = [medicine('1', 'Alpha', '2099-01-01', ''), medicine('2', 'Beta', '2026-03-01', ''), medicine('3', 'Delta', '2099-01-01', ''), medicine('4', 'Gamma', '2099-01-01', ''), medicine('5', 'Gamma', '2026-01-01', '')];
  for (const [sort, order] of [['', 'Beta Gamma Alpha Delta'], ['name', 'Alpha Beta Delta Gamma']]) {
    const [, get] = load(['words.js', 'shortages.js'], {search: '?impact=no_alternative' + (sort ? '&sort=' + sort : ''), fetch: serve({'current.json': {events: rows, snapshot_date: '2026-11-21'}})});
    await settle();
    assert.equal([...get('list').innerHTML.matchAll(/class="crit-name">(\w+)/g)].map(m => m[1]).join(' '), order, sort || 'default');
  }
});
