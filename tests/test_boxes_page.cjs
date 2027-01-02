// The boxes of the medicines that a visitor adds on the home page (site/boxes.js, site/patient.js), with a small boxes.json (scripts/boxes.py), and the same names on the other pages.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const BUILD = '2026-12-23T06:00:00Z', DAY = '2026-12-23', KEY = 'sr-names-v1', FOLLOW = 'sr-follow-v1';
// Without a build the tests of the built file are skipped, except where REQUIRE_BUILD is set (the CI job that builds the site).
const NOT_BUILT = !process.env.REQUIRE_BUILD && !['boxes.json', 'current.json', 'names.json'].every(f => fs.existsSync('site/' + f));
const meta = {snapshot_date: DAY, generated_at: BUILD};
const boxes = (more = {}) => Object.assign({v: 1, ...meta, forms: [['depottitabletti', 'prolonged-release tablet'], ['tabletti', 'tablet'], ['laastari', 'transdermal patch'], ['emulsiovoide', 'cream'], ['emätinpuikko', 'pessary']], unresolved: [], pages: {
  N06BA04: ['metyylifenidaatti', 'methylphenidate', '', 0, [], [['Concerta', 0, '18 mg', '0'], ['Concerta', 0, '36 mg', '0'], ['Tuzulby', 0, '20 mg', '1', ['200001']]], []],
  G03CA03: ['estradioli', 'estradiol', '', 0, [['Estradot', 2, '', 2]], [['Estradot', 2, '25 mikrog/24 h', '0'], ['Estradot', 2, '50 mikrog/24 h', '1', ['200002']], ['Estrofem', 1, '1 mg', '2', ['200003']]], []],
  B01AA03: ['varfariini', 'warfarin', '', 0, [], [['Marevan', 1, '3 mg', '00'], ['Marevan Forte', 1, '5 mg', '0']], []],
  H03AA01: ['levotyroksiini', 'levothyroxine', '', 0, [], [['Thyroxin', 1, '100 mikrog', '00', [], {0: '2026-12-31', 1: '2027-01-31'}]], []],
  D01AC01: ['klotrimatsoli', 'clotrimazole', '', 0, [], [['Canesten', 3, '10 mg/g', '0']], []],
  G01AF02: ['klotrimatsoli', 'clotrimazole', '', 0, [], [['Canesten', 4, '500 mg', '0']], []],
  J01CA04: ['amoksisilliini', 'amoxicillin', '', 0, [], [['Amorion', 1, '500 mg', '000']], []]}}, more);
const notice = (vnr, name, strength, atc, more = {}) => ({NordicArticleNumber: vnr, name, strength, atc, substances: '', Valid: 'K', UnavailableFrom: '2026-11-01', EndingDate: '2027-02-01', ...more});
const events = [notice('200001', 'Tuzulby', '20 mg', 'N06BA04', {substances: 'Methylphenidate'}), notice('200002', 'Estradot', '50 mikrog/24 h', 'G03CA03', {substances: 'Estradiol'}),
  notice('200003', 'Estrofem', '1 mg', 'G03CA03', {substances: 'Estradiol', Valid: 'E', UnavailableFrom: '2027-01-05'}), notice('200004', 'Synulox', '50 mg', 'QJ01CR02', {substances: 'Amoxicillin', impact: 'vet'})];
const names = {...meta, names: ['Concerta|18 mg|36 mg', 'Tuzulby|20 mg', 'Estradot|25 mikrog/24 h|50 mikrog/24 h', 'Estrofem|1 mg', 'Marevan|3 mg', 'Marevan Forte|5 mg', 'Thyroxin|100 mikrog', 'Canesten|10 mg/g|500 mg', 'Amorion|500 mg', 'Oldmed|5 mg'],
  substances: ['Methylphenidate', 'Estradiol', 'Warfarin', 'Amoxicillin', 'varfariini'], codes: Object.keys(boxes().pages), name_pages: [0, 0, 1, 1, 2, 2, 3, -1, 6, -1], substance_pages: [0, 1, 2, 6, 2]};
const FILES = () => ({'boxes.json': boxes(), 'current.json': {...meta, events, source_metadata: {}}, 'removed.json': {...meta, events: []}, 'names.json': names, 'summary.json': {...meta, short_now: 2, expected_soon: 1, impact: {}}});
const settle = async () => { for (let i = 0; i < 30; i++) await new Promise(resolve => setImmediate(resolve)); };

async function home({files = {}, saved, follow, search = '', lang = 'en', blocked = false, full = false, later = {}, touch = false} = {}) {
  const elements = {}, requests = [], writes = [], timers = [], focused = [], blurred = [], scrolled = [], tops = {}, addresses = [], windowHandlers = {}, map = new Map([['language', lang]]);
  if (saved !== undefined) map.set(KEY, typeof saved === 'string' ? saved : JSON.stringify({v: 1, items: saved}));
  if (follow) map.set(FOLLOW, JSON.stringify(follow));
  const get = id => elements[id] ||= {id, textContent: '', html: '', get innerHTML() { return this.html; }, set innerHTML(v) { this.html = v; writes.push(id); }, hidden: id !== 'pt-page', value: '', dataset: {}, handlers: {}, addEventListener(type, fn) { (this.handlers[type] ||= []).push(fn); }, setAttribute() {}, scrollIntoView() { scrolled.push(id); }, getBoundingClientRect: () => ({top: tops[id] || 0}), blur() { blurred.push(id); },
    focus() { focused.push(id); document.activeElement = this; }, classList: {on: new Set(), toggle(name, on) { if (on) this.on.add(name); else this.on.delete(name); }, add() {}, remove() {}}};
  const document = {title: '', getElementById: get, documentElement: {dataset: {page: 'index'}, classList: {add() {}, remove() {}, toggle() {}}}, querySelector: () => ({}), querySelectorAll: () => [], createElement: () => get('new'), addEventListener() {}};
  const store = {getItem(k) { if (blocked) throw Error('SecurityError'); return map.has(k) ? map.get(k) : null; }, setItem(k, v) { if (blocked || full) throw Error('QuotaExceededError'); map.set(k, String(v)); }, removeItem(k) { map.delete(k); }};
  const all = {...FILES(), ...files};
  const fetch = url => { requests.push(url); const body = () => all[url] ? {ok: true, status: 200, json: () => Promise.resolve(structuredClone(all[url]))} : {ok: false, status: 404, json: () => Promise.reject(Error(url))}; return (later[url] || Promise.resolve()).then(body); };
  // The wait of 3 seconds for boxes.json ends only when a test says so.
  const later3 = (fn, ms) => ms === 3000 ? timers.push(fn) : setTimeout(fn, ms);
  const env = vm.createContext({Intl, Date, URL, URLSearchParams, innerHeight: 800, setTimeout: later3, clearTimeout, document, fetch, localStorage: store, navigator: {language: lang}, matchMedia: query => ({matches: touch && query === '(pointer: coarse)'}), window: {addEventListener: (type, fn) => (windowHandlers[type] ||= []).push(fn)},
    location: {search, href: 'https://example.test/' + search}, history: {replaceState: (a, b, url) => addresses.push(String(url))}});
  vm.runInContext(['i18n.js', 'lib.js', 'words.js', 'boxes.js', 'patient.js'].map(read).join('\n'), env);
  await settle();
  const fire = (id, type, event = {}) => { for (const fn of get(id).handlers[type] || []) fn({preventDefault() {}, ...event}); };
  return {env, get, requests, writes, focused, blurred, scrolled, tops, addresses, map, settle, document, fire, async threeSeconds() { timers.splice(0).forEach(fn => fn()); await settle(); }, fireWindow: (type, e) => (windowHandlers[type] || []).forEach(fn => fn(e)),
    saved: () => { const text = map.get(KEY); return text === undefined ? undefined : JSON.parse(text).items.map(x => [x.atc, x.name, x.strength].join('|')); },
    // Types a text without pressing Add, as the 350 ms delay of the field does.
    async type(text) { get('q').value = text; env.typed = text; vm.runInContext('readQuery(typed, false)', env); await settle(); return get('pt-results').innerHTML; },
    async add(text) { get('q').value = text; fire('pt-form', 'submit'); await settle(); return get('pt-boxes').innerHTML; },
    async tap(id, dataset, buttonId = 'x') { const button = {id: buttonId, dataset}; fire(id, 'click', {target: {closest: selector => selector === 'button' ? button : null}}); await settle(); }};
}
const text = html => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
// [name and small text, squares, band] of each box in some markup.
const shown = html => [...html.matchAll(/<(button|a)\b[^>]*class="my-box bx-box my-(\w+)"[\s\S]*?<\/\1>/g)].map(([m, , color]) => [text(m.slice(0, m.indexOf('sp-squares') < 0 ? m.indexOf('my-band') : m.indexOf('<span class="sp-squares')).replace(/<[^>]*$/, '')),
  [...m.matchAll(/<i class="mm-(\w+)">/g)].map(x => ({off: 0, on: 1, soon: 2})[x[1]]).join(''), color, text(m.slice(m.indexOf('<span class="my-band"')))]);
const NOTE = 'Not on the list does not mean that a pharmacy has it.';

test('a name is added with the Add button and stays as a box: a square for each package and how many are on the list', async () => {
  const page = await home();
  assert.equal(page.get('pt-boxes').hidden, true);
  assert.deepEqual(shown(await page.add('Estradot')), [['Estradot Transdermal patch', '01', 'on', '1 of 2 on the list']]);
  assert.deepEqual(shown(await page.add('concerta')), [['Concerta Prolonged-release tablet', '00', 'off', 'Not on the list'], ['Estradot Transdermal patch', '01', 'on', '1 of 2 on the list']]);
  assert.deepEqual(page.saved(), ['N06BA04|Concerta|', 'G03CA03|Estradot|']);
  assert.equal(page.get('pt-boxes').hidden, false);
  // The field is empty for the next name, the answer is gone, and the name is said to a screen reader.
  assert.equal(page.get('q').value, ''); assert.equal(page.get('pt-results').innerHTML, ''); assert.equal(page.get('pt-said').textContent, 'Concerta was added.');
  assert.ok(!page.addresses.at(-1).includes('q='));
  const html = page.get('pt-boxes').innerHTML;
  assert.equal(html.split(NOTE).length - 1, 1, 'the note is there once');
  assert.ok(html.includes('Saved on this device only.'));
  assert.doesNotMatch(html, /available|in stock|green/i);
  // Adding a name again does not make a second box.
  await page.add('Estradot');
  assert.deepEqual(page.saved(), ['G03CA03|Estradot|', 'N06BA04|Concerta|']);
});

test('an answer says which file did not load, and a package number does not wait for the boxes', async () => {
  for (const [lang, boxesDown, pastDown] of [['en', 'The package data could not be loaded, so this answer shows less than usual.', 'Earlier captures could not be loaded. Try again later.'],
    ['fi', 'Pakkaustietoja ei voitu ladata, joten tässä vastauksessa on tavallista vähemmän tietoa.', 'Aiempia tilannekuvia ei voitu ladata. Yritä myöhemmin uudelleen.']]) {
    const said = async (files, typed = 'Estradot') => { const html = await (await home({files: {...FILES(), ...files}, lang})).type(typed); return [html.includes(boxesDown), html.includes(pastDown)]; };
    assert.deepEqual(await said({}), [false, false]);
    assert.deepEqual(await said({'boxes.json': {}}), [true, false]);
    assert.deepEqual(await said({'removed.json': {}}), [false, true]);
    assert.deepEqual(await said({'boxes.json': {}, 'removed.json': {}}, '200001'), [false, false]);
  }
});

test('no request tells which names were added', async () => {
  const page = await home({saved: [{atc: 'N06BA04', name: 'Concerta', strength: ''}]});
  await page.add('Estradot');
  assert.deepEqual([...new Set(page.requests)].sort(), ['boxes.json', 'current.json', 'names.json', 'removed.json', 'summary.json', 'words.json']);
  // What follows # in a link is not sent to the host either.
  await page.tap('pt-boxes', {bxOpen: 'N06BA04|concerta|'});
  const hrefs = [...page.get('pt-boxes').innerHTML.matchAll(/href="([^"]*)"/g)].map(m => m[1].replace(/&amp;/g, '&'));
  assert.ok(hrefs.length && hrefs.every(h => !h.split('#')[0].includes('Concerta') && new URLSearchParams(h.split('#')[1]).get('name') === 'Concerta'), hrefs.join(' '));
});

test('a typed name is answered with its box before it is added, with a line for each strength', async () => {
  const page = await home(), html = await page.type('Estradot');
  assert.deepEqual(shown(html), [['Estradot Transdermal patch', '01', 'on', '1 of 2 on the list']]);
  assert.match(text(html), /25 microg\/24 hours 0 of 1 on the list 50 microg\/24 hours 1 of 1 on the list Estimated end: 1 Feb 2027/);
  assert.match(html, /data-bx-add="G03CA03\|estradot\|"/);
  assert.ok(html.includes(NOTE));
  assert.equal(page.saved(), undefined, 'typing saves nothing');
  await page.tap('pt-results', {bxAdd: 'G03CA03|estradot|'});
  assert.deepEqual(page.saved(), ['G03CA03|Estradot|']);
  assert.ok(page.focused.includes('pt-mine-0'));
});

test('a link with a name answers it and saves nothing', async () => {
  const page = await home({search: '?q=Estradot'});
  assert.deepEqual(shown(page.get('pt-results').innerHTML), [['Estradot Transdermal patch', '01', 'on', '1 of 2 on the list']]);
  assert.equal(page.saved(), undefined);
});

test('with a typed strength the box has that strength only', async () => {
  const page = await home();
  assert.deepEqual(shown(await page.add('estradot 50')), [['Estradot 50 microg/24 hours, Transdermal patch', '1', 'on', 'On the list']]);
  assert.deepEqual(shown(await page.add('concerta 18 mg')).slice(0, 1), [['Concerta 18 mg, Prolonged-release tablet', '0', 'off', 'Not on the list']]);
  assert.deepEqual(page.saved(), ['N06BA04|Concerta|18 mg', 'G03CA03|Estradot|50 mikrog/24 h']);
});

test('a name also holds the longer names that begin with it, and never another name', async () => {
  const page = await home();
  assert.deepEqual(shown(await page.add('marevan')), [['Marevan Tablet', '000', 'off', 'Not on the list']]);
  assert.deepEqual(shown(await page.add('marevan forte')).slice(0, 1), [['Marevan Forte Tablet', '0', 'off', 'Not on the list']]);
  vm.runInContext('this.has = nameStarts', page.env);
  for (const [name, head, expected] of [['Marevan Forte', 'Marevan', true], ['Marevan', 'Marevan Forte', false], ['Buranagel', 'Burana', false], ['Burana-C', 'Burana', true], ['Ibuprofen Orion', 'ibuprofen', true]]) assert.equal(Boolean(page.env.has(name, head)), expected, `${name} / ${head}`);
});

test('a substance is a box too, and its packages that start later or leave the market are told apart from those on the list', async () => {
  const page = await home();
  assert.deepEqual(shown(await page.add('estradiol')), [['Estradiol 2 forms', '012', 'on', '2 of 3 on the list']]);
  assert.deepEqual(shown(await page.add('estrofem')).slice(0, 1), [['Estrofem Tablet', '2', 'soon', 'Shortage coming']]);
  const [[name, squares, color, words]] = shown(await page.add('thyroxin'));
  assert.deepEqual([name, squares, color], ['Thyroxin Tablet', '00', 'go']);
  assert.match(words, /^leaves the market 31 Jan/, 'the date on which the last package leaves');
  await page.tap('pt-boxes', {bxOpen: 'G03CA03||'});
  assert.match(text(page.get('pt-boxes').innerHTML), /1 mg , Tablet 1 of 1 on the list Tablet Reported start: 5 Jan 2027/);
  assert.ok(text(page.get('pt-boxes').innerHTML).includes(vm.runInContext('copy.en.sbUnclear(2)', page.env)), 'the packages with unclear register data are named');
});

test('a closed box with unclear packages never speaks for them', async () => {
  const pages = (unclear, leaves) => ({...boxes().pages, N06BA04: ['metyylifenidaatti', 'methylphenidate', '', 0, unclear, [['Concerta', 0, '18 mg', '0', ...(leaves ? [[], {0: '2027-01-31'}] : [])], ['Tuzulby', 0, '20 mg', '1', ['200001']]], []]});
  const band = async (unclear, name, {leaves = false, lang = 'en'} = {}) => shown(await (await home({lang, files: {'boxes.json': boxes({pages: pages(unclear, leaves)})}})).add(name))[0].slice(2);
  assert.deepEqual(await band([['Concerta', 0, '', 1]], 'concerta'), ['off', 'Not on the list, 1 package unclear']);
  assert.deepEqual(await band([['Concerta', 0, '', 2]], 'concerta'), ['off', 'Not on the list, 2 packages unclear']);
  assert.deepEqual(await band([['Concerta', 0, '', 1]], 'concerta', {lang: 'fi'}), ['off', 'Ei listalla, 1 pakkaus epäselvä']);
  assert.deepEqual(await band([['Concerta', 0, '', 2]], 'concerta', {lang: 'fi'}), ['off', 'Ei listalla, 2 pakkausta epäselviä']);
  // An unclear package can stay on the market, so the box does not say that the medicine leaves it.
  assert.equal((await band([], 'concerta', {leaves: true}))[0], 'go'); assert.deepEqual(await band([['Concerta', 0, '', 1]], 'concerta', {leaves: true}), ['off', 'Not on the list, 1 package unclear']);
  // The unclear package of another name says nothing about this one, and a listed package is said as before.
  assert.deepEqual(await band([['Tuzulby', 0, '', 1]], 'concerta'), ['off', 'Not on the list']); assert.deepEqual(await band([['Tuzulby', 0, '', 1]], 'tuzulby'), ['on', 'On the list']);
  // A box of one strength or form has the unclear packages of its own, and those whose strength or form is not known.
  const count = async (rows, item) => { const page = await home({files: {'boxes.json': boxes({pages: pages(rows)})}}); await page.add('concerta'); page.env.item = item; return vm.runInContext('bxUnclear(item)', page.env); };
  const box = {atc: 'N06BA04', name: 'Concerta', strength: '18 mg'}, rows = [['Concerta', 0, '18 mg', 1], ['Concerta', 0, '36 mg', 3], ['Concerta', 1, '', 5]];
  assert.equal(await count(rows, box), 6); assert.equal(await count(rows, {...box, strength: ''}), 9); assert.equal(await count(rows, {...box, form: ['depottabletti', 'prolonged-release tablet']}), 1);
  assert.equal(await count([['Concerta', 0, '36 mg', 1]], box), 0);
  // One of an unknown form can be in the row of each spelling of its strength, and the whole name has it once.
  const spelled = [['Concerta', 2, '36 mg', 1, ['18 mg']]];
  assert.equal(await count(spelled, box), 1); assert.equal(await count(spelled, {...box, strength: '36 mg'}), 1); assert.equal(await count(spelled, {...box, strength: ''}), 1); assert.equal(await count(spelled, {...box, strength: '54 mg'}), 0);
  // A package whose records have two names is of both.
  assert.equal(await count([['Aaa / Concerta', 0, '18 mg', 1]], box), 1); assert.equal(await count([['Aaa Concerta', 0, '18 mg', 1]], box), 0);
  // A box with no other package says how many are unclear, not that there are none.
  for (const [lang, n, said] of [['en', 1, '1 package, its data unclear'], ['en', 2, '2 packages, their data unclear'], ['fi', 1, '1 pakkaus, tiedot epäselvät'], ['fi', 2, '2 pakkausta, tiedot epäselvät']]) {
    const page = await home({lang, files: {'boxes.json': boxes({pages: pages([['Onlyone', 0, '', n]])})}}); await page.add('concerta');
    page.env.item = {atc: 'N06BA04', name: 'Onlyone', strength: ''};
    assert.deepEqual([...vm.runInContext('bxBand(item, {all: 0, now: 0, on: 0})', page.env)], ['unknown', said]);
  }
});

test('several names: the visitor chooses, and nothing is added by guess', async () => {
  const page = await home();
  await page.add('est');
  const html = page.get('pt-results').innerHTML;
  assert.deepEqual(shown(html).map(x => x[0]), ['Estradot Transdermal patch', 'Estrofem Tablet']);
  assert.ok(html.includes('Tap your medicine, then “Add”.'));
  assert.equal(page.saved(), undefined);
});

test('one name on two pages says its form, and is one box for each', async () => {
  const page = await home();
  await page.add('canesten');
  assert.deepEqual(shown(page.get('pt-results').innerHTML).map(x => x[0]).sort(), ['Canesten Cream', 'Canesten Pessary']);
  assert.equal(page.saved(), undefined);
});

// ---- What Add saves without a question
const withPages = pages => ({'boxes.json': boxes({pages: {...boxes().pages, ...pages}})});
test('a substance with several pages has a box for each, with what tells them apart, and Add asks which', async () => {
  const files = withPages({M02AA15: ['diklofenaakki', 'diclofenac', '', 0, [], [['Gelmed', 3, '10 mg/g', '000']], ['M01AB05', 'S01BC03']], M01AB05: ['diklofenaakki', 'diclofenac', '', 0, [], [['Tabmed', 1, '50 mg', '0'], ['Tabmed', 0, '75 mg', '0']], ['M02AA15', 'S01BC03']],
    S01BC03: ['diklofenaakki', 'diclofenac', 'Dropmed', 0, [], [['Dropmed', 3, '1 mg/ml', '1', ['200001']]], ['M02AA15', 'M01AB05']]});
  files['names.json'] = {...names, substances: [...names.substances, 'Diclofenac'], codes: [...names.codes, 'M02AA15'], substance_pages: [...names.substance_pages, names.codes.length]};
  const page = await home({files});
  await page.add('diclofenac');
  assert.equal(page.saved(), undefined);
  assert.deepEqual(shown(page.get('pt-results').innerHTML), [['Diclofenac Cream', '000', 'off', 'Not on the list'], ['Diclofenac Tablet and others', '00', 'off', 'Not on the list'], ['Diclofenac Dropmed, Cream', '1', 'on', 'On the list']]);
  await page.tap('pt-results', {bxAdd: 'M02AA15||'});
  assert.deepEqual(shown(page.get('pt-boxes').innerHTML), [['Diclofenac Cream', '000', 'off', 'Not on the list']], 'the saved box also says which one it is');
});

test('two pages with the same name and no other tie are also apart', async () => {
  const page = await home({files: withPages({B01AA99: ['varfariini', 'warfarin', '', 0, [], [['Othermed', 3, '1 mg/g', '1', ['200001']]], []]})});
  await page.add('warfarin');
  assert.equal(page.saved(), undefined);
  assert.deepEqual(shown(page.get('pt-results').innerHTML).map(x => x[0]), ['Warfarin Tablet', 'Warfarin Cream']);
});

for (const lang of ['en', 'fi']) test(`a strength that no package has now is not said to be off the list, and the packages of the name stand beside it (${lang})`, async () => {
  // Estradot has 25 and 50 mikrog/24 h now, with one on the list. "50 U" is only on an old product. Marevan has nothing on the list.
  const files = {'names.json': {...names, names: names.names.map(row => row.replace(/^Estradot\|/, 'Estradot|50 U|').replace(/^Marevan\|/, 'Marevan|9 mg|')), names_old: {2: [0], 4: [0]}}};
  const said = lang === 'fi' ? 'Nimellä Estradot ei ole nyt kaupan pakkausta, jonka vahvuus on kirjoitettu näin.' : 'No Estradot package on the market now has its strength written this way.';
  const absent = lang === 'fi' ? 'Ei Fimean listalla nyt.' : 'Not on Fimea’s list now.', band = lang === 'fi' ? /1\/2 listalla/ : /1 of 2 on the list/;
  for (const typed of ['Estradot 50 U', 'estradot 50u']) {
    const page = await home({files, lang}), html = await page.type(typed);
    assert.ok(text(html).includes(said), text(html)); assert.ok(!text(html).includes(absent)); assert.equal(shown(html).length, 1); assert.match(shown(html)[0][3], band);
    assert.ok(html.indexOf(said) < html.indexOf('my-boxes'));
    // It is not what was typed, so it is a choice.
    await page.add(typed); assert.equal(page.saved(), undefined);
  }
  // With the form too it says the same, and does not show the listed package as if it had the typed strength.
  const formed = await (await home({files, lang})).type(lang === 'fi' ? 'Estradot 50 U laastari' : 'Estradot 50 U transdermal patch');
  assert.ok(text(formed).includes(said)); assert.match(shown(formed)[0][3], band);
  // A strength of today is answered as before.
  const now = await (await home({files, lang})).type('Estradot 50 mikrog/24 h'); assert.ok(!text(now).includes(said)); assert.equal(shown(now).length, 1);
  // Without the boxes the listed package has its card.
  const down = text(await (await home({files: {...files, 'boxes.json': undefined}, lang})).type('Estradot 50 U'));
  assert.ok(down.includes(said) && !down.includes(absent)); assert.match(down, lang === 'fi' ? /Fimean listalla on saatavuushäiriö|häiriö/i : /Fimea lists a shortage\./);
  // An older package that left the list does not hide the listed one either.
  const past = {...files, 'removed.json': {...meta, events: [notice('200009', 'Estradot', '50 U', 'G03CA03', {removed_on: '2026-11-01', last_seen: '2026-10-31'})]}};
  const both = await (await home({files: past, lang})).type('Estradot 50 U'), folded = html => text(html.replace(/<details[\s\S]*?<\/details>/g, ''));
  assert.match(shown(both)[0][3], band); assert.ok(folded(both).includes(said)); assert.match(folded(both), /2026/);
  // With a date of leaving the market the notice of the package is the answer, before the box, and there is no hint that it is another spelling.
  past['removed.json'].events[0].left_market = '2026-11-15';
  const gone = await (await home({files: past, lang})).type('Estradot 50 U');
  assert.ok(!text(gone).includes(said)); assert.match(folded(gone), lang === 'fi' ? /Poistunut kaupasta 15\.11\.2026/ : /Not on the market since 15 Nov 2026/); assert.match(shown(gone)[0][3], band);
  // A longer name that has the strength now is the answer: Marevan Forte is in the box of Marevan too.
  const longer = {'names.json': {...names, names: [...names.names], names_old: {4: [1]}}};
  longer['names.json'].names[4] = 'Marevan|3 mg|5 mg';
  const forte = await (await home({files: longer, lang})).type('Marevan 5 mg');
  assert.ok(!/kirjoitettu näin|written this way/.test(text(forte))); assert.match(shown(forte)[0][0], /^Marevan Forte/);
  // A longer name of another medicine is not the answer for the shorter one: both are there.
  const apart = {...longer, 'boxes.json': boxes()}; apart['names.json'] = {...longer['names.json'], name_pages: [0, 0, 1, 1, 2, 3, 3, -1, 6, -1]};
  assert.match(text(await (await home({files: apart, lang})).type('Marevan 5 mg')), /kirjoitettu näin|written this way/);
  // Also when an earlier package of the longer name left the list.
  const again = await (await home({files: {...longer, 'removed.json': {...meta, events: [notice('200010', 'Marevan Forte', '5 mg', 'B01AA03', {removed_on: '2026-11-01', last_seen: '2026-10-31'})]}}, lang})).type('Marevan 5 mg');
  assert.ok(!/kirjoitettu näin|written this way/.test(text(again))); assert.match(shown(again)[0][0], /^Marevan Forte/);
  // The beginning of two names, one of which has a listed package with the typed strength: that package comes first, and the sentence last.
  const begun = {'names.json': {...names, names: names.names.map(row => row.replace(/^Estradot\|/, 'Estradot|1 mg|')), names_old: {2: [0]}}, 'boxes.json': undefined};
  const beside = text(await (await home({files: begun, lang})).type('Estr 1 mg'));
  assert.ok(beside.includes(said) && beside.includes('Estrofem 1 mg') && beside.indexOf('Estrofem 1 mg') < beside.indexOf(said), beside);
  assert.ok(beside.indexOf(said) < beside.lastIndexOf('Estradot 50'), beside);
  // Without the boxes and without a listed package the answer still says that it is not about a pharmacy, and links to the packages.
  const alone = await (await home({files: {...files, 'boxes.json': undefined}, lang})).type('Marevan 9 mg');
  assert.ok(text(alone).includes(lang === 'fi' ? 'Tämä ei kerro, onko lääkettä apteekissa.' : 'This does not show if the pharmacy has it.') && /substance\.html\?atc=B01AA03/.test(alone), text(alone));
  // A name with nothing on the list has its box too.
  assert.equal(shown(await (await home({files, lang})).type('Marevan 9 mg')).length, 1);
});

test('Add never saves a medicine with another name than the typed one', async () => {
  const more = {N03AB05: ['fosfenytoiini', 'fosphenytoin', '', 0, [], [['Pro-Oldmed', 1, '75 mg', '0']], []], N05AA01: ['toinen', 'another', '', 0, [], [['Oldname Plus', 1, '5 mg', '0'], ['Cardio Aspi', 1, '5 mg', '0']], []]};
  const files = {...withPages(more), 'names.json': {...names, names: [...names.names, 'Oldname|5 mg'], name_pages: [...names.name_pages, -1]}};
  for (const [typed, box] of [['Oldmed', 'Pro-Oldmed'], ['Oldname', 'Oldname Plus'], ['Aspi', 'Cardio Aspi']]) {
    const page = await home({files});
    await page.add(typed);
    assert.equal(page.saved(), undefined, typed);
    assert.deepEqual(shown(page.get('pt-results').innerHTML).map(x => x[0]), [`${box} Tablet`], typed);
    assert.ok(page.get('pt-results').innerHTML.includes('Tap your medicine, then “Add”.'), typed);
  }
  // The beginning of the only name is enough, once the everyday words are read and it is none of them.
  const page = await home({files: {...files, 'words.json': {v: 2, not_names: [], names: {}, limits: {}, ...meta, medicines: [], groups: []}}});
  await page.add('Tuzu');
  assert.deepEqual(page.saved(), ['N06BA04|Tuzulby|']);
});

test('a strength that several packages begin with is a choice, and each has its box', async () => {
  const page = await home({files: withPages({A10BD11: ['linagliptiini ja metformiini', 'linagliptin and metformin', '', 0, [], [['Twomed', 1, '2.5 mg / 850 mg', '0'], ['Twomed', 1, '2.5 mg / 1000 mg', '0']], []]})});
  await page.add('twomed 2.5');
  assert.equal(page.saved(), undefined);
  assert.deepEqual(shown(page.get('pt-results').innerHTML).map(x => x[0]), ['Twomed 2.5 mg / 850 mg, Tablet', 'Twomed 2.5 mg / 1000 mg, Tablet']);
});

test('a word inside the name of a substance offers that substance, and Add asks', async () => {
  const page = await home({files: withPages({H03AA01: ['levotyroksiininatrium', 'levothyroxine', '', 0, [], [['Thyroxin', 1, '100 mikrog', '00'], ['Other', 1, '100 mikrog', '0']], []]})});
  await page.add('tyroksiini');
  assert.equal(page.saved(), undefined);
  assert.equal(shown(page.get('pt-results').innerHTML)[0][0], 'Levothyroxine Tablet');
  // The trade name itself is not replaced by the substance that has the same letters.
  await page.add('thyroxin');
  assert.deepEqual(page.saved(), ['H03AA01|Thyroxin|']);
});

test('a comma in the English name does not make a substance a combination', async () => {
  const page = await home({files: withPages({A12AA04: ['kalsiumkarbonaatti', 'calcium carbonate', '', 0, [], [['Yksi', 1, '500 mg', '0'], ['Toinen', 1, '500 mg', '0']], []], A12AX: ['Kalsiumin yhdistelmävalmisteet', 'Calcium, combinations with vitamin D', '', 0, [], [['Kolmas', 1, '500 mg', '0'], ['Neljäs', 1, '500 mg', '0']], []],
    A12AA20: ['kalsium ja sinkki', 'calcium and zinc', '', 0, [], [['Viides', 1, '500 mg', '0'], ['Kuudes', 1, '500 mg', '0']], []]})});
  await page.add('kalsium');
  assert.deepEqual(shown(page.get('pt-results').innerHTML).map(x => x[0].split(' Tablet')[0].split(',')[0]).sort(), ['Calcium', 'Calcium carbonate']);
});

test('an everyday word is not a medicine: Add says to type a name', async () => {
  const page = await home({files: {'words.json': {v: 2, not_names: [], ...meta, medicines: [['B01AA03', 'varfariini', 'warfarin', '', 0, 0, 3]], names: {}, limits: {}, groups: [{id: 'blood', fi: 'Verenohennuslääkkeet', en: 'Blood thinners', fi_words: ['verenohennus'], en_words: ['blood thinner'], rows: [0]}]}}});
  await page.add('blood thinner');
  assert.match(text(page.get('pt-results').innerHTML), /^To add a medicine, type its name\. Blood thinners/);
  assert.equal(page.saved(), undefined);
});

test('a name that left the market stands above the boxes, and the other names are folded under them', async () => {
  const files = {...withPages({N03AB05: ['fosfenytoiini', 'fosphenytoin', '', 0, [], [['Pro-Oldmed', 1, '75 mg', '0']], []]}), 'names.json': {...names, names: [...names.names, 'Oldmed Forte|5 mg'], name_pages: [...names.name_pages, -1]}};
  const html = await (await home({files})).type('Oldmed'), first = html.indexOf('>Oldmed<'), box = html.indexOf('my-boxes'), fold = html.indexOf('Other names (1)'), forte = html.indexOf('Oldmed Forte');
  assert.ok(first > 0 && first < box && box < fold && fold < forte, [first, box, fold, forte].join());
  // Beside a substance with the typed word in its name the old product is one of the other names: "Insulin" was one, and insulin is still sold.
  files['boxes.json'].pages.A10AE04 = ['glargininsuliini', 'insulin oldmed', '', 0, [], [['Lantmed', 1, '100 U/ml', '0']], []];
  const beside = await (await home({files})).type('Oldmed');
  assert.ok(beside.indexOf('my-boxes') < beside.indexOf('>Oldmed<') && beside.includes('Other names (2)'));
  const ids = [...html.matchAll(/ id="([^"]+)"/g)].map(x => x[1]);
  assert.equal(new Set(ids).size, ids.length, ids.join());
});

test('an earlier package of a name that has a box stands under the boxes, in the open', async () => {
  const gone = {...notice('200009', 'Tuzulby', '5 mg', 'N06BA04'), removed_on: '2026-12-01', last_seen: '2026-11-30', leaves: '2026-11-17', left_market: '2026-11-17'};
  const html = await (await home({files: {'removed.json': {...meta, events: [gone]}}})).type('Tuzulby'), old = html.indexOf('Not on the market since');
  assert.ok(html.indexOf('my-boxes') > 0 && old > html.indexOf('my-boxes') && old > html.indexOf(NOTE) && !html.includes('<details class="rs-more pt-named">'), text(html));
  const ids = [...html.matchAll(/ id="([^"]+)"/g)].map(x => x[1]);
  assert.equal(new Set(ids).size, ids.length, ids.join());
});

// ---- An open box
test('an open box shows eight strengths and folds the others, says when an estimate has passed, and counts the unclear packages of its name', async () => {
  const rows = Array.from({length: 13}, (_, i) => ['Manymed', 1, `${i + 1} mg`, i === 12 ? '1' : '0', ...(i === 12 ? [['200001']] : [])]);
  const page = await home({files: {...withPages({H03AA02: ['monilääke', 'manymedine', '', 0, [['Manymed', 1, '', 1], ['Another', 1, '', 4]], rows, []]}), 'current.json': {...meta, source_metadata: {}, events: [notice('200001', 'Manymed', '13 mg', 'H03AA02', {EndingDate: '2026-12-01'})]}}});
  const html = await page.type('Manymed'), [open, folded] = html.split('<details'), lines = x => (x.match(/<li><a href/g) || []).length;
  assert.deepEqual([lines(open), lines(folded)], [8, 5]);
  assert.match(folded, /<summary>Show all 13<\/summary>/);
  assert.match(text(open), /13 mg 1 of 1 on the list Estimated end: 1 Dec 2026 \(estimate has passed\)/);
  assert.ok(text(html).includes(vm.runInContext('copy.en.sbUnclear(1)', page.env)));
});

test('dates of different packages in one line say of how many packages they are, and an estimated end is never a promise', async () => {
  const line = async (digits, all, lang = 'en') => {
    const numbers = all.map(([vnr]) => vnr), page = await home({lang, files: {...withPages({J07BC20: ['rokote', 'vaccine', '', 0, [], [['Mixmed', 1, '1 ml', digits, numbers]], []]}), 'current.json': {...meta, source_metadata: {}, events: all.flatMap(([vnr, ...notices]) => notices.map(more => notice(vnr, 'Mixmed', '1 ml', 'J07BC20', more)))}}});
    vm.runInContext('todayUTC = () => Date.UTC(2027, 0, 2)', page.env);
    const html = await page.type('Mixmed');
    return {dates: [...html.matchAll(/<small class="bx-date[^"]*">([^<]*)<\/small>/g)].map(x => x[1].replace(/[\u00a0\u202f]/g, ' ')), note: html.split(vm.runInContext('copy[language].endNote', page.env)).length - 1};
  };
  const soon = ['300001', {Valid: 'E', UnavailableFrom: '2027-01-04', EndingDate: '2027-03-01'}], now = ['300002', {EndingDate: '2027-01-15'}], leaving = ['300003', {EndingDate: '2027-01-31', market_exit: '2027-01-15', market_left: false}], today = ['300004', {EndingDate: '2027-01-02'}];
  assert.deepEqual(await line('21000', [soon, now]), {dates: ['1 listed package: reported start 4 Jan 2027', '1 listed package: estimated end 15 Jan 2027'], note: 1});
  assert.deepEqual(await line('11', [leaving, now]), {dates: ['1 listed package: leaves the market 15 Jan 2027', '1 listed package: estimated end 15 Jan 2027'], note: 1});
  assert.deepEqual((await line('110', [leaving, ['300005', leaving[1]]])).dates, ['2 listed packages: leave the market 15 Jan 2027']);
  // A package with an ongoing and an upcoming notice counts once, as ongoing, whatever the order of the notices.
  for (const both of [[now[1], soon[1]], [soon[1], now[1]]]) assert.deepEqual((await line('112', [now, ['300006', ...both], soon])).dates, ['2 listed packages: estimated end 15 Jan 2027', '1 listed package: reported start 4 Jan 2027']);
  // The other packages of the line stay on the market, or there are none.
  assert.deepEqual(await line('100', [leaving]), {dates: ['1 listed package: leaves the market 15 Jan 2027'], note: 0});
  assert.deepEqual(await line('1', [leaving]), {dates: ['Leaves the market: 15 Jan 2027'], note: 0});
  assert.deepEqual(await line('1', [now]), {dates: ['Estimated end: 15 Jan 2027'], note: 1});
  assert.deepEqual(await line('1', [today]), {dates: ['Estimated end: 2 Jan 2027 (today, not confirmed)'], note: 1});
  assert.deepEqual(await line('21', [soon, today], 'fi'), {dates: ['1 listattu pakkaus: ilmoitettu alku 4.1.2027', '1 listattu pakkaus: arvioitu päättyminen 2.1.2027 (tänään, ei vahvistettu)'], note: 1});
  assert.deepEqual(await line('2', [soon]), {dates: ['Reported start: 4 Jan 2027'], note: 0});
});

test('an opened box is brought into view with its lines, the box last', async () => {
  const page = await home({saved: [{atc: 'B01AA03', name: 'Marevan', strength: ''}]});
  page.get('pt-mine-0').nextElementSibling = {scrollIntoView() { page.scrolled.push('sheet'); }};
  await page.tap('pt-boxes', {bxOpen: 'B01AA03|marevan|'}, 'pt-mine-0');
  assert.deepEqual(page.scrolled, ['sheet', 'pt-mine-0']);
  await page.tap('pt-boxes', {bxOpen: 'B01AA03|marevan|'}, 'pt-mine-0');
  assert.equal(page.scrolled.length, 2, 'closing it does not scroll');
});

test('more boxes than fit: the button stands under them and shows the rest', async () => {
  const pages = Object.fromEntries(Array.from({length: 15}, (_, i) => [`N05AH${String(i + 10)}`, ['aine' + i, 'thing' + i, '', 0, [], [[`Seriesmed ${String.fromCharCode(65 + i)}`, 1, '5 mg', '0']], []]]));
  const page = await home({files: withPages(pages)}), html = await page.type('Seriesmed'), n = shown(html).length;
  assert.ok(n < 15 && html.indexOf('data-bx-more') > html.lastIndexOf('my-box ') && html.indexOf('data-bx-more') < html.indexOf('pt-source'));
  assert.equal(page.get('pt-more-row').hidden, true);
  await page.tap('pt-results', {bxMore: String(n)});
  assert.ok(shown(page.get('pt-results').innerHTML).length > n);
  assert.equal(page.focused.at(-1), `pt-box-${n}`);
});

test('the answer comes into view only when it begins outside the upper half of the screen', async () => {
  const page = await home();
  await page.add('est');
  assert.deepEqual(page.scrolled, []);
  page.tops['pt-results'] = 700;
  await page.add('estr');
  assert.deepEqual(page.scrolled, ['pt-results']);
});

test('adding moves the focus to the new box, and adding and removing are said', async () => {
  const page = await home();
  await page.add('concerta');
  assert.equal(page.focused.at(-1), 'pt-mine-0');
  assert.equal(page.get('pt-said').textContent, 'Concerta was added.');
  await page.tap('pt-boxes', {bxRemove: 'N06BA04|concerta|'});
  assert.equal(page.get('pt-said').textContent, 'Concerta was removed.');
});

test('long Finnish substance names can break between syllables; trade names and English names are left alone', async () => {
  const pages = withPages({H03AA01: ['levotyroksiininatrium', 'levothyroxine sodium', '', 0, [], [['Thyroxinlongname', 1, '100 mikrog', '00'], ['Other', 1, '100 mikrog', '0']], []]}), saved = [{atc: 'H03AA01', name: '', strength: ''}, {atc: 'H03AA01', name: 'Thyroxinlongname', strength: ''}];
  const fi = (await home({files: pages, saved, lang: 'fi'})).get('pt-boxes').innerHTML, en = (await home({files: pages, saved})).get('pt-boxes').innerHTML;
  assert.ok(fi.includes('Le\u00advo\u00adty\u00adrok\u00adsii\u00adni\u00adnat\u00adrium'), fi);
  assert.ok(fi.includes('>Thyroxinlongname<') && !en.includes('\u00ad'));
  assert.ok(fi.includes('aria-label="Poista: Levotyroksiininatrium"') || !fi.includes('aria-label'), 'a label has the plain name');
});

test('people come before animals, and an animal medicine cannot be added', async () => {
  const page = await home(), html = await page.type('amoxicillin');
  assert.deepEqual(shown(html).map(x => x[0]), ['Amoxicillin Tablet']);
  assert.ok(html.indexOf('Synulox') > html.indexOf('</ul>'), 'the animal medicine is after the boxes');
  assert.match(html, /<details[^>]*><summary>Other names \(1\)<\/summary>/);
  await page.add('synulox');
  assert.ok(page.get('pt-results').innerHTML.includes('This one cannot be added.'));
  assert.equal(page.saved(), undefined);
});

test('a name that is not on the market is not added and keeps its own answer', async () => {
  const page = await home();
  await page.add('oldmed');
  assert.equal(page.saved(), undefined);
  assert.match(page.get('pt-results').innerHTML, /Oldmed/);
  await page.add('zzzzzz');
  assert.equal(page.saved(), undefined);
  assert.doesNotMatch(page.get('pt-results').innerHTML, /bx-box/);
});

test('a package number adds the name and strength of that package', async () => {
  const page = await home();
  assert.deepEqual(shown(await page.add('200002')), [['Estradot 50 microg/24 hours, Transdermal patch', '1', 'on', 'On the list']]);
  // The file of a package can write the strength in another way (1500 mg, 1.5 g): its box is of the name.
  const env = page.env;
  assert.equal(vm.runInContext(`JSON.stringify(bxForPackage({atc: 'B01AA03', name: 'Marevan', strength: '0.003 g'}))`, env), JSON.stringify({atc: 'B01AA03', name: 'Marevan', strength: ''}));
  assert.equal(vm.runInContext(`bxForPackage({atc: 'B01AA03', name: 'Unknown', strength: '3 mg'})`, env), null);
});

test('a box is removed', async () => {
  const page = await home({saved: [{atc: 'N06BA04', name: 'Concerta', strength: ''}, {atc: 'B01AA03', name: 'Marevan', strength: ''}]});
  await page.tap('pt-boxes', {bxOpen: 'N06BA04|concerta|'}, 'pt-mine-0');
  assert.match(page.get('pt-boxes').innerHTML, /aria-expanded="true"[\s\S]*data-bx-remove="N06BA04\|concerta\|"/);
  await page.tap('pt-boxes', {bxRemove: 'N06BA04|concerta|'});
  assert.deepEqual(page.saved(), ['B01AA03|Marevan|']);
  assert.equal(page.focused.at(-1), 'pt-mine-0');
  await page.tap('pt-boxes', {bxRemove: 'B01AA03|marevan|'});
  assert.deepEqual(page.saved(), []);
  assert.equal(page.get('pt-boxes').hidden, true);
  assert.equal(page.focused.at(-1), 'pt-question');
});

test('at most 30 names are saved, and the reason is said', async () => {
  const saved = Array.from({length: 30}, (_, i) => ({atc: 'N06BA04', name: 'Name ' + i, strength: ''})), page = await home({saved});
  await page.add('Estradot');
  assert.equal(page.saved().length, 30);
  // One of the boxes has to go first, so the visitor is back at them.
  assert.ok(page.get('pt-boxes').innerHTML.includes('You can add up to 30 medicines. Remove one first.'));
  assert.equal(shown(page.get('pt-boxes').innerHTML).length, 30);
  assert.equal(page.get('q').value, '');
});

test('storage that is blocked or full: the answer is there, nothing is saved and the reason is said', async () => {
  for (const how of [{blocked: true}, {full: true}]) {
    const page = await home(how);
    await page.add('Estradot');
    const html = page.get('pt-results').innerHTML;
    assert.ok(html.includes(vm.runInContext('esc(copy.en.followFull)', page.env)), html);
    assert.equal(shown(html).length, 1);
    assert.equal(page.saved(), undefined);
  }
});

test('saved text that is not a list of names shows no box; entries that do not fit are left out', async () => {
  for (const saved of ['{', '[]', '{"v":2,"items":[]}', 'null']) assert.equal((await home({saved})).get('pt-boxes').hidden, true, saved);
  const page = await home({saved: JSON.stringify({v: 1, items: [null, {atc: '../x', name: 'a', strength: ''}, {atc: 'N06BA04', name: 5, strength: ''}, {atc: 'N06BA04', name: 'Concerta', strength: ''}, {atc: 'N06BA04', name: 'concerta', strength: ''}]})});
  assert.deepEqual(shown(page.get('pt-boxes').innerHTML), [['Concerta Prolonged-release tablet', '00', 'off', 'Not on the list']]);
});

test('a saved name that has no package now says so, and does not say "not on the list"', async () => {
  const page = await home({saved: [{atc: 'N06BA04', name: 'Gonemed', strength: ''}, {atc: 'V99XX99', name: '', strength: ''}]});
  assert.deepEqual(shown(page.get('pt-boxes').innerHTML), [['Gonemed', '', 'unknown', 'No packages in the data now'], ['V99XX99', '', 'unknown', 'No packages in the data now']]);
});

test('without a boxes.json of this build, or with a wrong row in it, no box makes a claim and the search keeps its cards', async () => {
  const wrong = boxes(); wrong.pages.G03CA03[5][1][3] = '11';   // two listed packages, one number
  for (const file of [undefined, {...boxes(), generated_at: '2026-12-22T06:00:00Z'}, {...boxes(), v: 2}, wrong]) {
    const page = await home({files: {'boxes.json': file}, saved: [{atc: 'G03CA03', name: 'Estradot', strength: ''}]});
    assert.deepEqual(shown(page.get('pt-boxes').innerHTML), [['Estradot', '', 'unknown', 'Could not check now']]);
    const html = await page.type('Estradot');
    assert.match(html, /Fimea lists a shortage\./);
    assert.doesNotMatch(html, /bx-box/);
    const asked = page.requests.filter(x => x === 'boxes.json').length;
    await page.add('Estrofem');
    assert.deepEqual(page.saved(), ['G03CA03|Estradot|'], 'nothing new is saved');
    // The reason is that the file could not be used, and nothing is said about the medicine. Add asks for the file once more; typing does not.
    assert.match(page.get('pt-results').innerHTML, /This could not be added now\. Reload the page and try again\./);
    assert.doesNotMatch(page.get('pt-results').innerHTML, /cannot be added/);
    assert.equal(page.requests.filter(x => x === 'boxes.json').length, asked + 1);
    await page.type('Estr'); await page.type('Estrad');
    assert.equal(page.requests.filter(x => x === 'boxes.json').length, asked + 1);
  }
});

test('a search does not wait for a slow boxes.json longer than 3 seconds, and shows the boxes when it comes', async () => {
  let release; const page = await home({later: {'boxes.json': new Promise(resolve => { release = resolve; })}});
  assert.equal(await page.type('Estradot'), '');
  assert.equal(page.get('loading').hidden, false);
  await page.threeSeconds();
  assert.match(page.get('pt-results').innerHTML, /Fimea lists a shortage\./);
  assert.equal(page.get('loading').hidden, true);
  release(); await page.settle();
  assert.deepEqual(shown(page.get('pt-results').innerHTML), [['Estradot Transdermal patch', '01', 'on', '1 of 2 on the list']]);
});

test('a saved substance keeps its name when boxes.json does not load', async () => {
  const page = await home(); await page.add('warfarin');
  const text = page.map.get(KEY); assert.deepEqual(JSON.parse(text).items, [{atc: 'B01AA03', name: '', strength: '', title: ['varfariini', 'warfarin']}]);
  for (const [lang, name] of [['en', 'Warfarin'], ['fi', 'Varfariini']]) assert.equal(shown((await home({saved: text, lang, files: {'boxes.json': undefined}})).get('pt-boxes').innerHTML)[0][0], name);
  // A title that does not fit is left out, and the box stays.
  for (const title of ['x', ['a'], [1, 2], ['', '']]) assert.equal(shown((await home({saved: [{atc: 'B01AA03', name: '', strength: '', title}], files: {'boxes.json': undefined}})).get('pt-boxes').innerHTML)[0][0], 'B01AA03');
});

test('a name that the register gives to a listed package in two ways is not said to be off the list', async () => {
  const page = await home({files: {'boxes.json': boxes({unresolved: [{name: 'Marevan', strength: '3 mg'}]})}, saved: [{atc: 'B01AA03', name: 'Marevan', strength: ''}]});
  assert.deepEqual(shown(page.get('pt-boxes').innerHTML), [['Marevan Tablet', '000', 'unknown', 'Could not check now']]);
});

test('Add before the files are here adds the name when they come; typing on cancels it', async () => {
  for (const cancel of [false, true]) {
    let release; const gate = new Promise(resolve => { release = resolve; });
    const page = await home({later: {'boxes.json': gate}});
    await page.add('Estradot');
    assert.equal(page.saved(), undefined);
    assert.equal(page.get('loading').hidden, false);
    // The first new letter cancels it, before the delay of the field is over.
    if (cancel) { page.get('q').value = 'Estradot 25'; page.fire('q', 'input'); }
    release(); await page.settle();
    assert.deepEqual(page.saved(), cancel ? undefined : ['G03CA03|Estradot|']);
  }
});

test('the packages followed before keep their boxes on the home page, and open My medicines', async () => {
  const follow = {v: 1, items: [{vnr: '200002', listed: true, end: '2027-02-01', seen: DAY, since: DAY}], pending: []};
  const page = await home({follow, saved: [{atc: 'N06BA04', name: 'Concerta', strength: ''}]}), html = page.get('pt-boxes').innerHTML;
  assert.equal(shown(html).length, 2);
  assert.match(html, /<a class="my-box bx-box[^"]*" href="my\.html">/);
  assert.ok(page.map.get(FOLLOW).includes('200002'));
});

test('a package that is followed after the page opened is checked when the visitor comes back', async () => {
  const pack = {snapshot_date: DAY, generated_at: BUILD, source_metadata: {}, groups: {}, events: [{...events[1], first_seen: '2026-11-01', last_seen: DAY, removed_on: null, pack_label: {en: '24 patches', fi: '24 laastaria'}}]};
  const page = await home({files: {'p/02.json': pack, 'source.json': {...meta, source_metadata: {}}}});
  page.map.set(FOLLOW, JSON.stringify({v: 1, items: [{vnr: '200002', listed: true, end: '2027-02-01', seen: DAY, since: DAY}], pending: []}));
  page.fireWindow('pageshow', {persisted: true}); await page.settle();
  assert.match(text(page.get('pt-boxes').innerHTML), /Estradot .*24 patches/);
  assert.doesNotMatch(page.get('pt-boxes').innerHTML, /Loading/);
});

test('coming back to the window changes no markup and leaves the focus alone; a real change gives the focus back to its box', async () => {
  const page = await home({saved: [{atc: 'N06BA04', name: 'Concerta', strength: ''}]});
  const inBoxes = {id: 'pt-mine-0', closest: () => page.get('pt-boxes')}; page.document.activeElement = inBoxes; page.writes.length = 0;
  page.fireWindow('focus', {}); await page.settle();
  assert.deepEqual(page.writes.filter(id => ['pt-boxes', 'pt-results'].includes(id)), []);
  assert.equal(page.document.activeElement, inBoxes);
  // A redraw takes the element away: a browser then gives the focus to the body.
  const box = page.get('pt-boxes'), write = Object.getOwnPropertyDescriptor(box, 'innerHTML').set;
  Object.defineProperty(box, 'innerHTML', {get() { return this.html; }, set(v) { write.call(this, v); page.document.activeElement = {id: ''}; }});
  page.map.set(KEY, JSON.stringify({v: 1, items: [{atc: 'N06BA04', name: 'Concerta', strength: ''}, {atc: 'B01AA03', name: 'Marevan', strength: ''}]}));
  page.fireWindow('storage', {key: KEY}); await page.settle();
  assert.equal(page.focused.at(-1), 'pt-mine-0');
});

test('another tab changes the list: the boxes follow', async () => {
  const page = await home();
  page.map.set(KEY, JSON.stringify({v: 1, items: [{atc: 'B01AA03', name: 'Marevan', strength: ''}]}));
  page.fireWindow('storage', {key: KEY}); await page.settle();
  assert.deepEqual(shown(page.get('pt-boxes').innerHTML), [['Marevan Tablet', '000', 'off', 'Not on the list']]);
});

test('hostile text in the file, in the saved list and in the notices is shown as text', async () => {
  const bad = '<img src=x onerror=alert(1)>"\'&', file = boxes();
  file.pages.N06BA04 = [bad, bad, '', 0, 0, [[bad, 0, bad, '1', ['200001']]]]; file.forms[0] = [bad, bad];
  const page = await home({files: {'boxes.json': file}, saved: [{atc: 'N06BA04', name: bad, strength: ''}, {atc: 'N06BA04', name: '', strength: bad}, {atc: 'N06BA04', name: '', strength: ''}]});
  for (const item of ['N06BA04||', vm.runInContext('bxKey(bxRead().items[0])', page.env), vm.runInContext('bxKey(bxRead().items[1])', page.env)]) {
    page.env.key = item; vm.runInContext('bxOpen = key; render()', page.env);
    const html = page.get('pt-boxes').innerHTML;
    assert.ok(html.includes('&lt;img'), 'the text is there');
    assert.doesNotMatch(html, /<img/);
    // The quotes of the text end no attribute: each tag has only the attributes that the page writes.
    for (const [tag] of html.matchAll(/<[a-z][^>]*>/g)) assert.doesNotMatch(tag.replace(/"[^"]*"/g, ''), /onerror|'/, tag);
  }
});

test('the texts are in Finnish too', async () => {
  const page = await home({lang: 'fi'});
  assert.deepEqual(shown(await page.add('Estradot')), [['Estradot Laastari', '01', 'on', '1/2 listalla']]);
  assert.deepEqual(shown(await page.add('varfariini')).slice(0, 1), [['Varfariini Tabletti', '000', 'off', 'Ei listalla']]);
  assert.match(page.get('pt-boxes').innerHTML, /Tallennettu vain tälle laitteelle\./);
});

// ---- one name and strength in several forms: the box says so, and a typed form leads to the packages of that form only

const KETIPINOR = {...FILES(), 'boxes.json': boxes({forms: [['depottabletti', 'Prolonged-release tablet'], ['tabletti, kalvopäällysteinen', 'Film-coated tablet'], ['', '']], pages: {
  N05AH04: ['ketiapiini', 'Quetiapine', '', 0, [], [['Ketipinor', 0, '200 mg', '1', ['386574']], ['Ketipinor', 1, '200 mg', '0'], ['Ketipinor', 1, '25 mg', '00'], ['Seroquel Prolong', 0, '200 mg', '0']], []],
  B02BD06: ['tekijä', 'Factor', '', 0, [], [['Haemate', 2, '500 IU', '0']], []]}}),
  'current.json': {...meta, events: [notice('386574', 'Ketipinor', '200 mg', 'N05AH04', {substances: 'Quetiapine', substance_fi: 'ketiapiini', form: 'depottabletti'})], source_metadata: {}},
  'names.json': {...meta, names: ['Ketipinor|25 mg|200 mg', 'Seroquel Prolong|200 mg', 'Haemate|500 IU'], substances: ['Quetiapine', 'ketiapiini'], codes: ['N05AH04', 'B02BD06'], name_pages: [0, 0, 1], substance_pages: [0, 0]},
  'words.json': {v: 2, not_names: [], names: {}, limits: {}, ...meta, medicines: [], groups: []}};
const ket = more => home({files: KETIPINOR, ...more}), KET200 = {atc: 'N05AH04', name: 'Ketipinor', strength: '200 mg'}, softless = html => html.replace(/\u00ad/g, '').replace(/\u00a0/g, ' ');
const hashOf = html => [...html.matchAll(/<li><a href="([^"]*)"/g)].map(m => Object.fromEntries(new URLSearchParams(m[1].replace(/&amp;/g, '&').split('#')[1])));
const IN = {
  en: {two: '2 forms', depot: 'Prolonged-release tablet', film: 'Film-coated tablet', unknown: 'Form not known', on: 'On the list', off: 'Not on the list', half: '1 of 2 on the list', add: 'Add', remove: 'Remove', typed: ['Ketipinor 200 mg prolonged-release tablet', 'ketipinor prolonged-release 200 mg', 'Ketipinor 200 mg depottabletti'], other: ['ketipinor 200 mg film-coated tablet', 'Ketipinor 200 mg, Film-coated tablet'], both: 'ketipinor 200 mg tablets', none: 'ketipinor 200 mg capsule', mean: 'Did you mean'},
  fi: {two: '2 lääkemuotoa', depot: 'Depottabletti', film: 'Tabletti, kalvopäällysteinen', unknown: 'Lääkemuoto ei tiedossa', on: 'Listalla', off: 'Ei listalla', half: '1/2 listalla', add: 'Lisää', remove: 'Poista', typed: ['Ketipinor 200 mg depottabletti', 'ketipinor depottabletit 200 mg', 'Ketipinor 200 mg prolonged-release tablet'], other: ['ketipinor 200 mg kalvopäällysteinen', 'Ketipinor 200 mg, Tabletti, kalvopäällysteinen'], both: 'ketipinor 200 mg tabletti', none: 'ketipinor 200 mg kapseli', mean: 'Tarkoititko'}};

for (const lang of ['en', 'fi']) {
  const w = IN[lang];
  test(`a box says its form, or how many forms it covers, also to a screen reader (${lang})`, async () => {
    const page = await ket({lang, saved: [KET200, {atc: 'N05AH04', name: 'Ketipinor', strength: '25 mg'}, {atc: 'N05AH04', name: '', strength: ''}, {atc: 'B02BD06', name: 'Haemate', strength: ''}]});
    assert.deepEqual(shown(softless(page.get('pt-boxes').innerHTML)).map(x => x[0]), [`Ketipinor 200 mg, ${w.two}`, `Ketipinor 25 mg, ${w.film}`, `${lang === 'fi' ? 'Ketiapiini' : 'Quetiapine'} ${w.two}`, `Haemate ${w.unknown}`]);
    await page.tap('pt-boxes', {bxOpen: 'N05AH04|ketipinor|200mg'}, 'pt-mine-0');
    const html = softless(page.get('pt-boxes').innerHTML), sheet = html.slice(html.indexOf('bx-sheet'), html.indexOf('my-acts'));
    assert.ok(html.includes(`aria-label="${w.remove}: Ketipinor, 200 mg, ${w.two}"`), html);
    // A line for each form, and each opens its own.
    assert.ok(text('<x ' + sheet).includes(w.depot) && text('<x ' + sheet).includes(w.film));
    assert.deepEqual(hashOf(sheet).map(x => [x.name, x.strength, x.form]), [['Ketipinor', '200 mg', 'prolonged-release tablet'], ['Ketipinor', '200 mg', 'film-coated tablet']]);
    // The name of a link is the strength and the form: two links with the same name would go to different places.
    assert.deepEqual([...sheet.matchAll(/<li><a [^>]*>([\s\S]*?)<\/a>/g)].map(m => text(m[1])), [`200 mg , ${w.depot}`, `200 mg , ${w.film}`]);
  });

  test(`a typed form finds the packages of that form, and the box is of that form when it is added (${lang})`, async () => {
    for (const typed of w.typed) {
      const page = await ket({lang}), html = softless(await page.type(typed));
      assert.deepEqual(shown(html), [[`Ketipinor 200 mg, ${w.depot}`, '1', 'on', w.on]], typed);
      assert.deepEqual(hashOf(html).map(x => [x.name, x.strength, x.form]), [['Ketipinor', '200 mg', 'prolonged-release tablet']], typed);
      assert.ok(html.includes(`aria-label="${w.add}: Ketipinor, 200 mg, ${w.depot}"`), typed);
      await page.add(typed);
      assert.deepEqual(JSON.parse(page.map.get(KEY)).items, [{...KET200, form: ['depottabletti', 'Prolonged-release tablet']}], typed);
      assert.ok(page.get('pt-said').textContent.includes(w.depot) && page.get('pt-said').textContent.includes('200'), page.get('pt-said').textContent);
      assert.deepEqual(shown(softless(page.get('pt-boxes').innerHTML)), [[`Ketipinor 200 mg, ${w.depot}`, '1', 'on', w.on]]);
    }
    for (const typed of w.other) assert.deepEqual(shown(softless(await (await ket({lang})).type(typed))), [[`Ketipinor 200 mg, ${w.film}`, '0', 'off', w.off]], typed);
    // The word for the form without a strength, and with the name of the substance.
    assert.deepEqual(shown(softless(await (await ket({lang})).type(`ketipinor ${w.depot}`))).map(x => x[0]), [`Ketipinor ${w.depot}`]);
    assert.deepEqual(shown(softless(await (await ket({lang})).type(`${lang === 'fi' ? 'ketiapiini' : 'quetiapine'} 200 mg ${w.depot}`))).map(x => x.slice(0, 2)).slice(0, 1), [[`${lang === 'fi' ? 'Ketiapiini' : 'Quetiapine'} 200 mg, ${w.depot}`, '10']]);
  });

  test(`a typed form stays when the other form of the medicine has unclear packages only (${lang})`, async () => {
    const d = KETIPINOR['boxes.json'], page5 = [['Ketipinor', 0, '200 mg', '0']], files = unclear => ({...KETIPINOR, 'boxes.json': {...d, pages: {...d.pages, N05AH04: ['ketiapiini', 'Quetiapine', '', 0, unclear, page5, []]}}});
    for (const [unclear, form, band] of [[[['Ketipinor', 1, '200 mg', 2]], true, w.off], [[['Ketipinor', 2, '200 mg', 2]], false, null], [[['Ketipinor', 1, '25 mg', 2]], false, w.off], [[['Seroquel', 1, '200 mg', 2]], false, w.off], [[], false, w.off]]) {
      const page = await ket({lang, files: files(unclear)}), [[, , color, words]] = shown(softless(await page.type(w.typed[0])));
      assert.equal(color, 'off'); if (band) assert.equal(words, band, JSON.stringify(unclear)); else assert.match(words, /2/);
      await page.add(w.typed[0]);
      assert.deepEqual(JSON.parse(page.map.get(KEY)).items, [form ? {...KET200, form: ['depottabletti', 'Prolonged-release tablet']} : KET200], JSON.stringify(unclear));
      // The box of one package, as the page of followed packages adds it.
      assert.equal(vm.runInContext(`Boolean(bxForPackage({atc: 'N05AH04', name: 'Ketipinor', strength: '200 mg', form: ['depottabletti', 'Prolonged-release tablet']}).form)`, page.env), form);
    }
  });

  test(`a form that only unclear packages have is named and can be chosen (${lang})`, async () => {
    const d = KETIPINOR['boxes.json'], files = {...KETIPINOR, 'boxes.json': {...d, pages: {...d.pages, N05AH04: ['ketiapiini', 'Quetiapine', '', 0, [['Ketipinor', 0, '200 mg', 2]], [['Ketipinor', 1, '200 mg', '0']], []]}}};
    const only = vm.runInContext('copy', (await home()).env)[lang].bxOnlyUnclear(2), unclear = vm.runInContext('copy', (await home()).env)[lang].bxNotUnclear(2);
    // The typed word fits both forms: each has its box, and nothing is added without a choice.
    const page = await ket({lang, files});
    assert.deepEqual(shown(softless(await page.type(w.both))), [[`Ketipinor 200 mg, ${w.film}`, '0', 'off', w.off], [`Ketipinor 200 mg, ${w.depot}`, '', 'unknown', only]]);
    await page.add(w.both); assert.equal(page.saved(), undefined);
    assert.deepEqual(shown(softless(await (await ket({lang, files})).type(w.typed[0]))), [[`Ketipinor 200 mg, ${w.depot}`, '', 'unknown', only]]);
    // The box of every form and that of one form do not have the same label.
    const both = await ket({lang, files, saved: [KET200, {...KET200, form: ['tabletti, kalvopäällysteinen', 'Film-coated tablet']}]});
    assert.deepEqual(shown(softless(both.get('pt-boxes').innerHTML)), [[`Ketipinor 200 mg, ${w.two}`, '0', 'off', unclear], [`Ketipinor 200 mg, ${w.film}`, '0', 'off', w.off]]);
    // The open box of every form says which form its line is of.
    await both.tap('pt-boxes', {bxOpen: 'N05AH04|ketipinor|200mg'}, 'pt-mine-0');
    assert.deepEqual(hashOf(softless(both.get('pt-boxes').innerHTML)).map(x => x.form), ['film-coated tablet']);
  });

  test(`a word that fits several forms gives a box for each, and nothing is added without a choice (${lang})`, async () => {
    const page = await ket({lang}), html = softless(await page.type(w.both));
    // The form that begins with the word is first ("tabletti" is also in "depottabletti").
    assert.deepEqual(shown(html).map(x => x[0]), [`Ketipinor 200 mg, ${w.film}`, `Ketipinor 200 mg, ${w.depot}`]);
    await page.add(w.both); assert.equal(page.saved(), undefined);
    // A form that the medicine does not have is not answered with another one.
    const none = await (await ket({lang})).type(w.none); assert.deepEqual(shown(none), []); assert.ok(none.includes(w.mean) && none.includes('Ketipinor'), none);
  });

  test(`a pack size in the text shows all pack sizes and says so, with the forms that the text allows (${lang})`, async () => {
    const said = {en: 'All pack sizes are shown, not only “100 tablettia”.', fi: 'Näytämme kaikki pakkauskoot, emme vain kokoa ”100 tablettia”.'}[lang];
    const two = softless(await (await ket({lang})).type('Ketipinor 200 mg 100 tablettia'));
    assert.deepEqual(shown(two).map(x => x[0]), [`Ketipinor 200 mg, ${w.film}`, `Ketipinor 200 mg, ${w.depot}`]); assert.ok(two.includes(said), two);
    const one = softless(await (await ket({lang})).type('Ketipinor 200 mg, Depottabletti, 100 tablettia'));
    assert.deepEqual(shown(one).map(x => x[0]), [`Ketipinor 200 mg, ${w.depot}`]); assert.ok(one.includes(said));
    assert.deepEqual(shown(softless(await (await ket({lang})).type('Ketipinor 200 mg 100'))).map(x => x[0]), [`Ketipinor 200 mg, ${w.two}`]);
    // Without a pack size nothing is said, and a text of the page cannot be markup.
    assert.ok(!softless(await (await ket({lang})).type('Ketipinor 200 mg')).includes(said.slice(0, 12)));
    // "5 ml" is not a pack of tablets.
    assert.deepEqual(shown(await (await ket({lang})).type('Ketipinor 5 ml')), []);
  });

  test(`a number that can be a strength or a pack size gives both, and nothing is added without a choice (${lang})`, async () => {
    const files = {...KETIPINOR, 'boxes.json': boxes({forms: [['depottabletti', 'Prolonged-release tablet'], ['tabletti, kalvopäällysteinen', 'Film-coated tablet']], pages: {N05AH04: ['ketiapiini', 'Quetiapine', '', 0, [], [['Ketipinor', 0, '200 mg', '1', ['386574']], ['Ketipinor', 1, '100 mg', '0'], ['Ketipinor', 1, '25 mg', '00']], []]}}),
      'names.json': {...meta, names: ['Ketipinor|25 mg|100 mg|200 mg'], substances: ['Quetiapine', 'ketiapiini'], codes: ['N05AH04'], name_pages: [0], substance_pages: [0, 0]}};
    const titles = async typed => shown(softless(await (await home({files, lang})).type(typed))).map(x => x[0]), both = {en: 'can be a strength or a pack size', fi: 'voi olla vahvuus tai pakkauskoko'}[lang];
    // The listed prolonged-release tablets of 200 mg are not left out.
    for (const typed of ['Ketipinor 100 pills', 'Ketipinor 100 tablets', 'Ketipinor 100 tabl']) {
      const page = await home({files, lang}), html = softless(await page.type(typed)), found = shown(html).map(x => x[0]);
      assert.equal(found[0], `Ketipinor 100 mg, ${w.film}`, typed); assert.deepEqual(found.slice(1).sort(), [`Ketipinor ${w.depot}`, `Ketipinor ${w.film}`].sort(), typed); assert.ok(html.includes(both), typed);
      await page.add(typed); assert.equal(page.saved(), undefined, typed);
    }
    // The Finnish words tell the two apart.
    assert.deepEqual((await titles('Ketipinor 100 tablettia')).sort(), [`Ketipinor ${w.depot}`, `Ketipinor ${w.film}`].sort());
    assert.deepEqual((await titles('Ketipinor 100 pilleriä')).sort(), [`Ketipinor ${w.depot}`, `Ketipinor ${w.film}`].sort());
    assert.deepEqual(await titles('Ketipinor 100 tabletti'), [`Ketipinor 100 mg, ${w.film}`]);
  });

  test(`an everyday word for a form is read, and several forms are a choice (${lang})`, async () => {
    for (const typed of ['Ketipinor slow release', 'ketipinor 200 mg pitkävaikutteinen', 'Ketipinor XR']) assert.deepEqual(shown(softless(await (await ket({lang})).type(typed))).map(x => x[0].split(', ').at(-1).replace('Ketipinor ', '')), [w.depot], typed);
    const pen = ['injektioneste, liuos, esitäytetty kynä', 'Solution for injection in pre-filled pen'], cartridge = ['injektioneste, liuos, sylinteriampulli', 'Solution for injection in cartridge'], vial = ['injektioneste, liuos', 'Solution for injection'];
    const files = {...KETIPINOR, 'boxes.json': boxes({forms: [cartridge, pen, vial], pages: {A10AB05: ['aspartinsuliini', 'Insulin aspart', '', 0, [], [['NovoRapid Penfill', 0, '100 U/ml', '0'], ['NovoRapid FlexPen', 1, '100 U/ml', '0'], ['NovoRapid', 2, '100 U/ml', '0']], []]}}),
      'names.json': {...meta, names: ['NovoRapid|100 U/ml', 'NovoRapid FlexPen|100 U/ml', 'NovoRapid Penfill|100 U/ml'], substances: ['Insulin aspart'], codes: ['A10AB05'], name_pages: [0, 0, 0], substance_pages: [0]}, 'current.json': {...meta, events: [], source_metadata: {}}};
    const i = lang === 'fi' ? 0 : 1, big = x => x[0].toUpperCase() + x.slice(1);
    // "Pen" also begins "Penfill", which is a cartridge: the pens come first, and nothing is added without a choice.
    // The strength as it stands on the box, and with the form.
    assert.match(shown(softless(await (await home({files, lang})).type('NovoRapid 100 yksikköä/ml')))[0][0], /^NovoRapid 100 U\/ml/);
    assert.deepEqual(shown(softless(await (await home({files, lang})).type('NovoRapid 100 yksikköä/ml kynä'))).map(x => x[0]), [`NovoRapid 100 U/ml, ${big(pen[i])}`, `NovoRapid 100 U/ml, ${big(cartridge[i])}`]);
    // The unit that was typed comes before another one.
    const toxin = {...KETIPINOR, 'boxes.json': boxes({forms: [pen], pages: {M03AX01: ['botuliinitoksiini', 'Botulinum toxin', '', 0, [], [['Botox', 0, '100 Allergan-yksikköä', '1', ['010101']], ['Xeomin', 0, '100 yksikköä', '0']], []]}}),
      'names.json': {...meta, names: ['Botox|100 Allergan-yksikköä', 'Xeomin|100 yksikköä'], substances: ['Botulinum toxin', 'botuliinitoksiini'], codes: ['M03AX01'], name_pages: [0, 0], substance_pages: [0, 0]}};
    const units = shown(softless(await (await home({files: toxin, lang})).type('botuliinitoksiini 100 yksikköä'))).map(x => x[0]);
    assert.equal(units.length, 2); assert.doesNotMatch(units[0], /Allergan/); assert.match(units[1], /Allergan/);
    for (const typed of ['NovoRapid kynä', 'NovoRapid pen']) {
      const page = await home({files, lang});
      assert.deepEqual(shown(softless(await page.type(typed))).map(x => x[0]), [`NovoRapid ${big(pen[i])}`, `NovoRapid ${big(cartridge[i])}`], typed);
      await page.add(typed); assert.equal(page.saved(), undefined, typed);
    }
    assert.deepEqual(shown(softless(await (await home({files, lang})).type('NovoRapid FlexPen'))).map(x => x[0]), [`NovoRapid FlexPen ${big(pen[i])}`]);
    const near = await (await home({files, lang})).type('Novorapd kynä'); assert.deepEqual(shown(near), []); assert.deepEqual(near.match(/data-pt-query="([^"]*)"/g), ['data-pt-query="NovoRapid kynä"']);
  });

  test(`a mistyped name keeps its strength, form and pack size in "Did you mean" (${lang})`, async () => {
    const near = async typed => [...(await (await ket({lang})).type(typed)).matchAll(/data-pt-query="([^"]*)"/g)].map(m => m[1].replace(/\u00a0/g, ' '));
    assert.deepEqual(await near('Ketipinr 200 mg depottabletti'), ['Ketipinor 200 mg depottabletti']);
    assert.deepEqual(await near('Ketipinr slow release'), ['Ketipinor slow release']);
    assert.deepEqual(await near('Ketipinr 200 mg 100 tablettia'), ['Ketipinor 200 mg 100 tablettia']);
    // A form that the medicine does not have with that strength is not offered.
    assert.deepEqual(await near('Ketipinr 25 mg depottabletti'), ['Ketipinor 25 mg']);
    // A text that can be a mistyped word of an emergency gets no names of medicines.
    assert.deepEqual(await near('strok pill'), []);
    // Nor does another word that is only near a name.
    for (const typed of ['ketomino pill', 'ketomino tablets']) assert.deepEqual(await near(typed), [], typed);
  });

  test(`without the boxes a typed form still finds only the notices of that form (${lang})`, async () => {
    const files = {...KETIPINOR, 'boxes.json': undefined}, html = await (await home({files, lang})).type(w.typed[0]);
    assert.match(html, /href="medicine\.html\?vnr=386574"/);
    assert.doesNotMatch(await (await home({files, lang})).type(w.other[0]), /vnr=386574/);
  });

  test(`the cards of the search say the form, and the number when another package looks the same (${lang})`, async () => {
    const label = ['100 tablets', '100 tablettia'], pack_label = {en: label[0], fi: label[1]}, depot = ['depottabletti', 'Prolonged-release tablet'], film = ['tabletti, kalvopäällysteinen', 'Film-coated tablet'], size = label[lang === 'fi' ? 1 : 0];
    const ketipinor = notice('386574', 'Ketipinor', '200 mg', 'N05AH04', {form: depot[0], form_names: depot, pack_label}), atarax = notice('010168', 'Atarax', '25 mg', 'N05BB01', {form: film[0], form_names: [...film, 1], pack_label});
    const past = {...notice('111111', 'Ketipinor', '300 mg', 'N05AH04', {form: depot[0], form_names: depot, pack_label}), removed_on: '2026-12-01', last_seen: '2026-11-30'};
    const packs = {v: 1, ...meta, events: [], groups: {}}, row = (name, strength, atc) => [name, strength, ...label, atc, '', 0, ''];
    const files = {...KETIPINOR, 'current.json': {...meta, events: [ketipinor, atarax], source_metadata: {}}, 'removed.json': {...meta, events: [past]},
      'p/96.json': {...packs, packs: {'180996': row('Ketipinor', '200 mg', 'N05AH04')}, forms: {'180996': film}}, 'p/87.json': {...packs, packs: {'067587': row('Atarax', '25 mg', 'N05BB01')}, forms: {'067587': [...film, 1]}},
      'p/55.json': {...packs, packs: {'555555': row('Ketipinor', '200 mg', 'N05AH04')}, forms: {'555555': ['', '', 1]}}, 'p/66.json': {...packs, packs: {'666666': row('Ketipinor', '200 mg', 'N05AH04')}}};
    // The name, then what stands between it and the status.
    const head = html => { const m = softless(html).match(/<h2 class="pt-name" id="[^"]*">([^<]*)<\/h2>([\s\S]*?)<p class="pt-(?:sign|tag)/); return m && [m[1], ...[...m[2].matchAll(/<p [^>]*>([\s\S]*?)<\/p>/g)].map(x => x[1].replace(/<[^>]*>/g, ''))]; };
    const search = async (q, more = {}) => { const page = await home({files: {...files, ...more}, lang}); await page.type(q); await page.settle(); return page.get('pt-results').innerHTML; };
    const said = {'386574': ['Ketipinor 200 mg', size, w.depot], '180996': ['Ketipinor 200 mg', size, w.film], '010168': ['Atarax 25 mg', size, `${w.film}, VNR 010168`], '067587': ['Atarax 25 mg', size, `${w.film}, VNR 067587`],
      '111111': ['Ketipinor 300 mg', size, w.depot], '555555': ['Ketipinor 200 mg', size, `${w.unknown}, VNR 555555`], '666666': ['Ketipinor 200 mg', size, `${w.unknown}, VNR 666666`]};
    for (const [vnr, words] of Object.entries(said)) assert.deepEqual(head(await search(vnr)), words, vnr);
    // By name, when the boxes did not load.
    assert.deepEqual(head(await search('ketipinor 200 mg', {'boxes.json': undefined})), said['386574']);
    // A card is named by the medicine and the form, and so is its link.
    const card = await search('386574'), id = card.match(/<article [^>]*aria-labelledby="([^"]*)"/)[1].split(' ');
    assert.equal(id.map(x => text(softless(card).match(new RegExp(`id="${x}"[^>]*>([\\s\\S]*?)</(?:h2|p)>`))[1])).join(' '), `Ketipinor 200 mg ${w.depot}`);
    assert.ok(card.includes(`aria-describedby="${id.join(' ')}"`));
  });

  test(`a form without an English name is marked as Finnish in the boxes and the cards of the English page only (${lang})`, async () => {
    const forms = [['paikallisantiseptiliuos', ''], ['geeli', 'Gel'], ['depottabletti', 'Prolonged-release tablet'], ['', '']], finnish = 'Paikallisantiseptiliuos';
    const files = {...KETIPINOR, 'boxes.json': boxes({forms, pages: {D08AG02: ['povidonijodi', 'Povidone-iodine', '', 0, [], [['Betadine', 0, '100 mg/ml', '0'], ['Betadine', 1, '100 mg/ml', '0'], ['Jodi', 0, '10 mg/ml', '1', ['200001']], ['Outo', 3, '1 mg/ml', '0']], []],
      G01AX11: ['povidonijodi', 'Povidone-iodine', '', 0, [], [['Betadine', 0, '200 mg', '0'], ['Betadine', 2, '200 mg', '0']], []]}}),
      'current.json': {...meta, events: [notice('200001', 'Jodi', '10 mg/ml', 'D08AG02', {form: forms[0][0], form_names: forms[0], pack_label: {en: '1 l', fi: '1 l'}})], source_metadata: {}}};
    const saved = [{atc: 'D08AG02', name: 'Jodi', strength: ''}, {atc: 'D08AG02', name: 'Betadine', strength: '100 mg/ml', form: forms[0]}, {atc: 'G01AX11', name: 'Betadine', strength: ''}, {atc: 'D08AG02', name: 'Outo', strength: ''}, {atc: 'D08AG02', name: '', strength: ''}];
    const page = await home({files, lang, saved}), marked = html => [...softless(html).matchAll(/<span lang="fi">([^<]*)<\/span>/g)].map(m => m[1]), boxesNow = () => page.get('pt-boxes').innerHTML;
    const small = [...softless(boxesNow()).matchAll(/<\/b><span>([\s\S]*?)<\/span><span class="sp-squares/g)].map(m => m[1]), mark = lang === 'en' ? `<span lang="fi">${finnish}</span>` : finnish;
    assert.deepEqual(small.slice(0, 4), [mark, `100 mg/ml, ${mark}`, `${lang === 'en' ? `${mark} and others` : `${finnish} ym.`}, 200 mg`, w.unknown]);
    assert.ok(small.every(html => html.split(finnish).length === html.split(mark).length), small.join('\n'));
    // An open box has the form twice in a line: in the link for a screen reader, and under it for the eye.
    await page.tap('pt-boxes', {bxOpen: 'G01AX11|betadine|'}, 'pt-mine-2');
    const sheet = boxesNow().slice(boxesNow().indexOf('bx-sheet')), first = sheet.slice(sheet.indexOf('<li>'), sheet.indexOf('</li>'));
    assert.deepEqual(marked(first), lang === 'en' ? [finnish, finnish] : []);
    assert.equal(text(softless(first)).split(finnish).length, 3);
    assert.equal(marked(sheet.slice(sheet.indexOf('</li>') + 5, sheet.indexOf('</ul>'))).length, 0, 'a form with an English name has no mark');
    assert.doesNotMatch(first.match(/<span class="sr-only">[\s\S]*?<\/span>/)[0], /\u00ad/);
    // The card of a package number.
    await page.type('200001'); assert.deepEqual(marked(page.get('pt-results').innerHTML), lang === 'en' ? [finnish] : []);
  });

  test(`a package number adds the box of its own form (${lang})`, async () => {
    const page = await ket({lang}), html = softless(await page.add('386574'));
    assert.deepEqual(shown(html), [[`Ketipinor 200 mg, ${w.depot}`, '1', 'on', w.on]]);
    // One that was never on the list has its form in its own file. Without a known form the box has every form of the name and strength.
    for (const [forms, box] of [[{'180996': ['tabletti, kalvopäällysteinen', 'Film-coated tablet']}, w.film], [{'180996': ['', '', 1]}, w.two], [undefined, w.two]]) {
      const files = {...KETIPINOR, 'p/96.json': {v: 1, ...meta, events: [], groups: {}, packs: {'180996': ['Ketipinor', '200 mg', '100 tablets', '100 tablettia', 'N05AH04', '', 0, '']}, forms}};
      const other = await home({files, lang}); await other.type('180996'); await other.settle();
      assert.equal(shown(softless(await other.add('180996')))[0][0], `Ketipinor 200 mg, ${box}`);
    }
  });
}

test('what is added keeps the form apart, and boxes that were saved before are as they were', async () => {
  // The text as it is on a device from before the forms were shown.
  const before = '{"v":1,"items":[{"atc":"N05AH04","name":"Ketipinor","strength":"200 mg"},{"atc":"N05AH04","name":"","strength":"","title":["ketiapiini","Quetiapine"]}]}', page = await ket({saved: before});
  assert.equal(page.map.get(KEY), before);
  assert.deepEqual(shown(page.get('pt-boxes').innerHTML), [['Ketipinor 200 mg, 2 forms', '10', 'on', '1 of 2 on the list'], ['Quetiapine 2 forms', '10000', 'on', '1 of 5 on the list']]);
  await page.add('Ketipinor 200 mg prolonged-release tablet');
  assert.deepEqual(JSON.parse(page.map.get(KEY)).items, [{...KET200, form: ['depottabletti', 'Prolonged-release tablet']}, ...JSON.parse(before).items]);
  // Taking one of them away leaves the other.
  await page.tap('pt-boxes', {bxRemove: 'N05AH04|ketipinor|200mg|depottabletti'});
  assert.deepEqual(JSON.parse(page.map.get(KEY)).items, JSON.parse(before).items);
});

test('a word of the name that is also in the name of a form stays with the name, and a form with a slash is read', async () => {
  const forms = [['injektio-/infuusioneste, liuos', 'Solution for injection/infusion'], ['injektioneste, liuos, esitäytetty kynä', 'Solution for injection in pre-filled pen'], ['lääkelaastari', 'Medicated plaster'], ['kapseli, pehmeä', 'Soft capsule'], ['geeli', 'Gel'], ['tabletti, kalvopäällysteinen + tabletti', '']];
  const files = {...KETIPINOR, 'boxes.json': boxes({forms, pages: {N04BC07: ['apomorfiini', 'Apomorphine', '', 0, [], [['Apogo Pen', 0, '10 mg/ml', '0'], ['Apogo Pen', 1, '10 mg/ml', '0']], []], G04CB02: ['dutasteridi', 'Dutasteride', '', 0, [], [['Dutasteride Medical', 3, '0.5 mg', '0']], []], M02AA13: ['ibuprofeeni', 'Ibuprofen', '', 0, [], [['Buranagel', 4, '50 mg/g', '0']], []], N03AX25: ['kenobamaatti', 'Cenobamate', '', 0, [], [['Ontozry', 5, '25 mg + 12.5 mg', '0']], []]}}),
    'names.json': {...meta, names: ['Apogo Pen|10 mg/ml', 'Dutasteride Medical|0.5 mg', 'Buranagel|50 mg/g', 'Ontozry|25 mg + 12.5 mg'], substances: [], codes: ['N04BC07', 'G04CB02', 'M02AA13', 'N03AX25'], name_pages: [0, 1, 2, 3], substance_pages: []}};
  for (const [lang, typed, box] of [['fi', 'Apogo Pen 10 mg/ml Injektio-/infuusioneste, liuos', 'Apogo Pen 10 mg/ml, Injektio-/infuusioneste, liuos'], ['en', 'Apogo Pen 10 mg/ml Solution for injection/infusion', 'Apogo Pen 10 mg/ml, Solution for injection/infusion'], ['en', 'Buranagel 50 mg/g Gel', 'Buranagel 50 mg/g, Gel'],
    ['fi', 'Ontozry 25 mg + 12,5 mg Tabletti, kalvopäällysteinen + tabletti', 'Ontozry 25 mg + 12,5 mg, Tabletti, kalvopäällysteinen + tabletti'],
    ['en', 'apogo pen 10 mg/ml solution for injection in pre-filled pen', 'Apogo Pen 10 mg/ml, Solution for injection in pre-filled pen'], ['en', 'Dutasteride Medical 0.5 mg Soft capsule', 'Dutasteride Medical 0.5 mg, Soft capsule'], ['fi', 'dutasteride medical 0,5 mg kapseli, pehmeä', 'Dutasteride Medical 0,5 mg, Kapseli, pehmeä']])
    assert.deepEqual(shown(softless(await (await home({files, lang})).type(typed))).map(x => x[0]).slice(0, 1), [box], typed);
});

const COMPOUND = (() => {
  const forms = [['oraaliliuos', 'Oral solution'], ['kapseli, kova', 'Hard capsule'], ['enterokapseli, kova', 'Gastro-resistant hard capsule'], ['jauhe oraalisuspensiota varten', 'Powder for oral suspension'], ['tabletti', 'Tablet'], ['depottabletti', 'Prolonged-release tablet']];
  return {...KETIPINOR, 'boxes.json': boxes({forms, pages: {N02AA05: ['oksikodoni', 'Oxycodone', '', 0, [], [['Oxynorm', 0, '10 mg/ml', '0'], ['Oxynorm', 1, '5 mg', '0'], ['Oxynorm', 5, '5 mg', '0']], []], N06AX21: ['duloksetiini', 'Duloxetine', '', 0, [], [['Loxentia', 2, '30 mg', '0']], []],
    J01CA04: ['amoksisilliini', 'Amoxicillin', '', 0, [], [['Amorion', 3, '50 mg/ml', '0'], ['Amorion', 4, '500 mg', '0']], []]}}),
  'names.json': {...meta, names: ['Oxynorm|10 mg/ml|5 mg', 'Loxentia|30 mg', 'Amorion|50 mg/ml|500 mg'], substances: ['Oxycodone', 'oksikodoni', 'Duloxetine', 'duloksetiini'], codes: ['N02AA05', 'N06AX21', 'J01CA04'], name_pages: [0, 1, 2], substance_pages: [0, 0, 1, 1]}};
})();
for (const lang of ['en', 'fi']) test(`a compound word for a form is not answered with another form that begins the same way (${lang})`, async () => {
  const other = {en: ['Oral solution', 'Powder for oral suspension', 'Prolonged-release tablet'], fi: ['Oraaliliuos', 'Jauhe oraalisuspensiota varten', 'Depottabletti']}[lang];
  for (const typed of ['oksikodoni oraalisuspensio', 'Oxynorm oraalisuspensio', 'duloksetiini enterotabletti', 'Loxentia 30 mg enterotabletti', 'Amorion oraaliliuos']) {
    const page = await home({files: COMPOUND, lang}); assert.deepEqual(shown(await page.type(typed)), [], typed);
    await page.add(typed); assert.equal(page.saved(), undefined, typed);
  }
  // The form itself, in other cases too, and a powder for the suspension that was typed.
  for (const [typed, box] of [['oxynorm oraaliliuosta', `Oxynorm ${other[0]}`], ['Amorion oraalisuspensio', `Amorion ${other[1]}`], ['Oxynorm depottabletteja', `Oxynorm ${other[2]}`]]) {
    const page = await home({files: COMPOUND, lang}); assert.deepEqual(shown(softless(await page.type(typed))).map(x => x[0]), [box], typed);
  }
  // A word that is only a part of the word for the only form ("tabletti", a prolonged-release tablet) is answered, and added only by a choice.
  for (const [typed, saved] of [['Oxynorm 5 mg depottabletti', 1], ['Oxynorm 5 mg kapseli', 1], ['Amorion 500 mg tabletti', 1]]) {
    const page = await home({files: COMPOUND, lang}); await page.add(typed); assert.equal((page.saved() || []).length, saved, typed);
  }
  const files = {...COMPOUND, 'boxes.json': {...COMPOUND['boxes.json'], pages: {...COMPOUND['boxes.json'].pages, N02AA05: ['oksikodoni', 'Oxycodone', '', 0, [], [['Oxynorm', 0, '10 mg/ml', '0'], ['Oxynorm', 5, '5 mg', '0']], []]}}};
  const page = await home({files, lang}); assert.deepEqual(shown(softless(await page.type('Oxynorm tabletti'))).map(x => x[0]), [`Oxynorm ${other[2]}`]);
  await page.add('Oxynorm tabletti'); assert.equal(page.saved(), undefined);
});

for (const lang of ['en', 'fi']) test(`a box of one form also counts the packages whose form is not known (${lang})`, async () => {
  // The register gives the form of a listed package in two ways: the box does not say "Not on the list" without it.
  const w = IN[lang], forms = KETIPINOR['boxes.json'].forms, files = {...KETIPINOR, 'boxes.json': {...KETIPINOR['boxes.json'], pages: {N05AH04: ['ketiapiini', 'Quetiapine', '', 0, [], [['Ketipinor', 0, '200 mg', '0'], ['Ketipinor', 1, '200 mg', '0'], ['Ketipinor', 2, '200 mg', '1', ['386574']]], []]}}};
  assert.deepEqual(forms[2], ['', '']);
  const page = await home({files, lang}), html = softless(await page.type(w.typed[0]));
  assert.deepEqual(shown(html), [[`Ketipinor 200 mg, ${w.depot}`, '01', 'on', w.half]]);
  const lines = [...html.matchAll(/<li><a [\s\S]*?<\/li>/g)].map(m => text(m[0]));
  assert.equal(lines.length, 2); assert.ok(lines.some(x => x.includes(w.unknown)), lines.join('\n'));
  // Without a form the box says that one of them is not known: it can be one of the others.
  const all = await home({files, lang, saved: [KET200]});
  assert.deepEqual(shown(softless(all.get('pt-boxes').innerHTML)).map(x => x[0]), [`Ketipinor 200 mg, ${w.two}, ${w.unknown}`]);
});

for (const lang of ['en', 'fi']) test(`a saved box keeps its packages when the English name of its form is new or another one (${lang})`, async () => {
  const w = IN[lang], now = KETIPINOR['boxes.json'].forms;
  for (const [saved, forms] of [[['depottabletti', 'Prolonged-release tablet'], [['depottabletti', 'Extended-release tablet'], ...now.slice(1)]], [['depottabletti', ''], now], [['depottabletti', 'Prolonged-release tablet'], [['depottabletti', ''], ...now.slice(1)]]]) {
    const page = await home({files: {...KETIPINOR, 'boxes.json': {...KETIPINOR['boxes.json'], forms}}, lang, saved: [{...KET200, form: saved}]}), name = lang === 'fi' ? w.depot : forms[0][1] || 'Depottabletti';
    assert.deepEqual(shown(softless(page.get('pt-boxes').innerHTML)), [[`Ketipinor 200 mg, ${name}`, '1', 'on', w.on]]);
    // It is the same box when it is searched again, so it is not added a second time.
    await page.add('Ketipinor 200 mg depottabletti'); assert.equal(page.saved().length, 1);
  }
});

for (const lang of ['en', 'fi']) test(`a saved box with another spelling of its form is the same box, with all its packages (${lang})`, async () => {
  const solution = ['injektio-/infuusiokuiva-aine ja liuotin, liuosta varten', 'Powder and solvent for solution for injection/infusion'], old = ['injektio/infuusiokuiva-aine ja liuotin, liuosta varten', solution[1]], tablet = ['tabletti', 'Tablet'];
  const pages = {B01AD02: ['alteplaasi', 'Alteplase', '', 0, [], [['Actilyse', 0, '50 mg', '001', ['200001']], ['Actilyse', 1, '50 mg', '0']], []]}, names = {...meta, names: ['Actilyse|50 mg'], substances: ['Alteplase', 'alteplaasi'], codes: ['B01AD02'], name_pages: [0], substance_pages: [0, 0]};
  // The old spelling is on no page any more, or only on the page of another substance.
  for (const forms of [[solution, tablet], [solution, tablet, old]]) {
    const page = await home({files: {...KETIPINOR, 'boxes.json': boxes({forms, pages}), 'names.json': names}, lang, saved: [{atc: 'B01AD02', name: 'Actilyse', strength: '', form: old}]});
    assert.deepEqual(shown(softless(page.get('pt-boxes').innerHTML)).map(x => x[1]), ['001']);
    await page.add(`Actilyse ${lang === 'fi' ? solution[0] : solution[1]}`); assert.equal(page.saved().length, 1);
    await page.add(`Actilyse ${lang === 'fi' ? tablet[0] : tablet[1]}`); assert.equal(page.saved().length, 2, 'another form is another box');
  }
});

for (const lang of ['en', 'fi']) test(`a form is found by each of its spellings in the register (${lang})`, async () => {
  const hyphen = ['injektio-/infuusioneste, liuos', 'Solution for injection/infusion'], plain = ['injektio/infuusioneste, liuos', hyphen[1]], only = ['injektioneste, liuos', 'Solution for injection'];
  // The page of ondansetron has the first spelling for all its packages; the other one is on another page.
  const files = {...KETIPINOR, 'boxes.json': boxes({forms: [hyphen, only, plain], pages: {A04AA01: ['ondansetroni', 'Ondansetron', '', 0, [], [['Zofran', 0, '2 mg/ml', '01', ['200001']], ['Zofran', 1, '2 mg/ml', '0']], []], M03AC11: ['sisatrakuuri', 'Cisatracurium', '', 0, [], [['Nimbex', 2, '2 mg/ml', '0']], []]}}),
    'names.json': {...meta, names: ['Zofran|2 mg/ml', 'Nimbex|2 mg/ml'], substances: ['Ondansetron', 'ondansetroni'], codes: ['A04AA01', 'M03AC11'], name_pages: [0, 1], substance_pages: [0, 0]}};
  for (const typed of [`Zofran ${plain[0]}`, `Zofran ${hyphen[0]}`]) {
    const page = await home({files, lang});
    assert.deepEqual(shown(softless(await page.type(typed))), [[`Zofran ${lang === 'fi' ? 'Injektio-/infuusioneste, liuos' : hyphen[1]}`, '01', 'on', lang === 'fi' ? '1/2 listalla' : '1 of 2 on the list']], typed);
    await page.add(typed); assert.equal(page.saved().length, 1, typed);
  }
});

test('forms with one English name are one line of an open box, with all their packages', async () => {
  const forms = [['injektio/infuusioneste, liuos', 'Solution for injection/infusion'], ['injektio-/infuusioneste, liuos', 'Solution for injection/infusion'], ['injektioneste, liuos', 'Solution for injection']];
  const files = {...KETIPINOR, 'boxes.json': boxes({forms, pages: {A04AA01: ['ondansetroni', 'Ondansetron', '', 0, [], [['Zofran', 0, '2 mg/ml', '00'], ['Zofran', 1, '2 mg/ml', '01', ['200001']], ['Zofran', 2, '2 mg/ml', '0']], []]}})};
  const page = await home({files, saved: [{atc: 'A04AA01', name: 'Zofran', strength: ''}]}); await page.tap('pt-boxes', {bxOpen: 'A04AA01|zofran|'}, 'pt-mine-0');
  const lines = [...page.get('pt-boxes').innerHTML.matchAll(/<li><a [\s\S]*?<\/li>/g)].map(m => text(m[0]).replace(/\u00a0/g, ' '));
  assert.equal(lines.length, 2, lines.join('\n'));
  assert.match(lines[0], /injection\/infusion.*1 of 4/); assert.match(lines[1], /injection .*0 of 1/);
});

test('a saved box with a form that cannot be read is no box of all forms', async () => {
  for (const form of ['x', '', null, 0, [], ['a'], ['bad'], [1, 2], ['', ''], {}, ['a'.repeat(400), '']]) {
    const page = await ket({saved: [{...KET200, form}, {atc: 'N05AH04', name: 'Ketipinor', strength: '300 mg'}]}), names = shown(page.get('pt-boxes').innerHTML).map(x => x[0]);
    assert.ok(names.length === 1 && names[0].startsWith('Ketipinor 300 mg'), JSON.stringify([form, names]));
  }
  // A medicine is saved without a form that is not known, as a box of all forms.
  const added = await ket(); added.env.item = {...KET200, form: ['', '']}; vm.runInContext('bxAdd(item)', added.env);
  assert.deepEqual(JSON.parse(added.map.get(KEY)).items, [KET200]);
  // The form of a box can leave the market: the box keeps its form and says that it has no package.
  const gone = await ket({saved: [{...KET200, form: ['kapseli', 'Capsule']}]});
  assert.deepEqual(shown(gone.get('pt-boxes').innerHTML), [['Ketipinor 200 mg, Capsule', '', 'unknown', 'No packages in the data now']]);
});

test('in the built file every listed package for people is found by its name, and its box says that it is on the list', {skip: NOT_BUILT && 'the site is not built'}, async () => {
  const built = f => JSON.parse(read(f)), page = await home({files: {'boxes.json': built('boxes.json'), 'current.json': built('current.json'), 'names.json': built('names.json'), 'removed.json': built('removed.json'), 'summary.json': built('summary.json')}});
  const {env} = page, listedNow = built('current.json').events.filter(e => e.impact !== 'vet' && !/^Q/.test(e.atc || ''));
  assert.equal(vm.runInContext("bxLoad(loadCurrent(), render); 1", env), 1); await page.settle();
  assert.equal(vm.runInContext('bxState', env), 'ready');
  const bad = [];
  for (const e of listedNow) {
    env.e = e;
    const own = vm.runInContext("(() => { const item = bxForPackage({...e, NordicArticleNumber: packageNumber(e)}); if (!item) return 'no box'; const whole = {...item, strength: ''}; return bxFind(item.name, null, []).some(x => bxCovers(x.item, whole)) && bxFacts(whole).on > 0 && bxFacts(item).on > 0 ? '' : 'not on the list'; })()", env);
    if (own) bad.push(`${e.NordicArticleNumber} ${e.name}: ${own}`);
  }
  assert.ok(listedNow.length > 100);
  assert.deepEqual(bad, []);
});

test('Enter closes the keyboard of a touch screen, and leaves the focus in the field with a real keyboard', async () => {
  for (const [touch, blurred] of [[true, ['q']], [false, []]]) {
    const page = await home({touch});
    await page.add('zzzz');
    assert.deepEqual(page.blurred, blurred);
  }
});
