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
  N06BA04: ['metyylifenidaatti', 'methylphenidate', '', 0, 0, [['Concerta', 0, '18 mg', '0'], ['Concerta', 0, '36 mg', '0'], ['Tuzulby', 0, '20 mg', '1', ['200001']]]],
  G03CA03: ['estradioli', 'estradiol', '', 0, 2, [['Estradot', 2, '25 mikrog/24 h', '0'], ['Estradot', 2, '50 mikrog/24 h', '1', ['200002']], ['Estrofem', 1, '1 mg', '2', ['200003']]]],
  B01AA03: ['varfariini', 'warfarin', '', 0, 0, [['Marevan', 1, '3 mg', '00'], ['Marevan Forte', 1, '5 mg', '0']]],
  H03AA01: ['levotyroksiini', 'levothyroxine', '', 0, 0, [['Thyroxin', 1, '100 mikrog', '00', [], {0: '2026-12-31', 1: '2027-01-31'}]]],
  D01AC01: ['klotrimatsoli', 'clotrimazole', '', 0, 0, [['Canesten', 3, '10 mg/g', '0']]],
  G01AF02: ['klotrimatsoli', 'clotrimazole', '', 0, 0, [['Canesten', 4, '500 mg', '0']]],
  J01CA04: ['amoksisilliini', 'amoxicillin', '', 0, 0, [['Amorion', 1, '500 mg', '000']]]}}, more);
const notice = (vnr, name, strength, atc, more = {}) => ({NordicArticleNumber: vnr, name, strength, atc, substances: '', Valid: 'K', UnavailableFrom: '2026-11-01', EndingDate: '2027-02-01', ...more});
const events = [notice('200001', 'Tuzulby', '20 mg', 'N06BA04', {substances: 'Methylphenidate'}), notice('200002', 'Estradot', '50 mikrog/24 h', 'G03CA03', {substances: 'Estradiol'}),
  notice('200003', 'Estrofem', '1 mg', 'G03CA03', {substances: 'Estradiol', Valid: 'E', UnavailableFrom: '2027-01-05'}), notice('200004', 'Synulox', '50 mg', 'QJ01CR02', {substances: 'Amoxicillin', impact: 'vet'})];
const names = {...meta, names: ['Concerta|18 mg|36 mg', 'Tuzulby|20 mg', 'Estradot|25 mikrog/24 h|50 mikrog/24 h', 'Estrofem|1 mg', 'Marevan|3 mg', 'Marevan Forte|5 mg', 'Thyroxin|100 mikrog', 'Canesten|10 mg/g|500 mg', 'Amorion|500 mg', 'Oldmed|5 mg'],
  substances: ['Methylphenidate', 'Estradiol', 'Warfarin', 'Amoxicillin', 'varfariini'], codes: Object.keys(boxes().pages), name_pages: [0, 0, 1, 1, 2, 2, 3, -1, 6, -1], substance_pages: [0, 1, 2, 6, 2]};
const FILES = () => ({'boxes.json': boxes(), 'current.json': {...meta, events, source_metadata: {}}, 'removed.json': {...meta, events: []}, 'names.json': names, 'summary.json': {...meta, short_now: 2, expected_soon: 1, impact: {}}});
const settle = async () => { for (let i = 0; i < 30; i++) await new Promise(resolve => setImmediate(resolve)); };

async function home({files = {}, saved, follow, search = '', lang = 'en', blocked = false, full = false, later = {}} = {}) {
  const elements = {}, requests = [], focused = [], addresses = [], windowHandlers = {}, map = new Map([['language', lang]]);
  if (saved !== undefined) map.set(KEY, typeof saved === 'string' ? saved : JSON.stringify({v: 1, items: saved}));
  if (follow) map.set(FOLLOW, JSON.stringify(follow));
  const get = id => elements[id] ||= {id, textContent: '', innerHTML: '', hidden: id !== 'pt-page', value: '', dataset: {}, handlers: {}, addEventListener(type, fn) { (this.handlers[type] ||= []).push(fn); }, setAttribute() {}, scrollIntoView() {}, blur() {},
    focus() { focused.push(id); }, classList: {on: new Set(), toggle(name, on) { if (on) this.on.add(name); else this.on.delete(name); }, add() {}, remove() {}}};
  const document = {title: '', getElementById: get, documentElement: {dataset: {page: 'index'}, classList: {add() {}, remove() {}, toggle() {}}}, querySelector: () => ({}), querySelectorAll: () => [], createElement: () => get('new'), addEventListener() {}};
  const store = {getItem(k) { if (blocked) throw Error('SecurityError'); return map.has(k) ? map.get(k) : null; }, setItem(k, v) { if (blocked || full) throw Error('QuotaExceededError'); map.set(k, String(v)); }, removeItem(k) { map.delete(k); }};
  const all = {...FILES(), ...files};
  const fetch = url => { requests.push(url); const body = () => all[url] ? {ok: true, status: 200, json: () => Promise.resolve(structuredClone(all[url]))} : {ok: false, status: 404, json: () => Promise.reject(Error(url))}; return (later[url] || Promise.resolve()).then(body); };
  const env = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, clearTimeout, document, fetch, localStorage: store, navigator: {language: lang}, matchMedia: () => ({matches: false}), window: {addEventListener: (type, fn) => (windowHandlers[type] ||= []).push(fn)},
    location: {search, href: 'https://example.test/' + search}, history: {replaceState: (a, b, url) => addresses.push(String(url))}});
  vm.runInContext(['i18n.js', 'lib.js', 'words.js', 'boxes.js', 'patient.js'].map(read).join('\n'), env);
  await settle();
  const fire = (id, type, event = {}) => { for (const fn of get(id).handlers[type] || []) fn({preventDefault() {}, ...event}); };
  return {env, get, requests, focused, addresses, map, settle, fireWindow: (type, e) => (windowHandlers[type] || []).forEach(fn => fn(e)),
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
  assert.deepEqual(shown(await page.add('Estradot')), [['Estradot', '01', 'on', '1 of 2 on the list']]);
  assert.deepEqual(shown(await page.add('concerta')), [['Concerta', '00', 'off', 'Not on the list'], ['Estradot', '01', 'on', '1 of 2 on the list']]);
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
  assert.deepEqual(shown(html), [['Estradot', '01', 'on', '1 of 2 on the list']]);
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
  assert.deepEqual(shown(page.get('pt-results').innerHTML), [['Estradot', '01', 'on', '1 of 2 on the list']]);
  assert.equal(page.saved(), undefined);
});

test('with a typed strength the box has that strength only', async () => {
  const page = await home();
  assert.deepEqual(shown(await page.add('estradot 50')), [['Estradot 50 microg/24 hours', '1', 'on', 'On the list']]);
  assert.deepEqual(shown(await page.add('concerta 18 mg')).slice(0, 1), [['Concerta 18 mg', '0', 'off', 'Not on the list']]);
  assert.deepEqual(page.saved(), ['N06BA04|Concerta|18 mg', 'G03CA03|Estradot|50 mikrog/24 h']);
});

test('a name also holds the longer names that begin with it, and never another name', async () => {
  const page = await home();
  assert.deepEqual(shown(await page.add('marevan')), [['Marevan', '000', 'off', 'Not on the list']]);
  assert.deepEqual(shown(await page.add('marevan forte')).slice(0, 1), [['Marevan Forte', '0', 'off', 'Not on the list']]);
  vm.runInContext('this.has = nameStarts', page.env);
  for (const [name, head, expected] of [['Marevan Forte', 'Marevan', true], ['Marevan', 'Marevan Forte', false], ['Buranagel', 'Burana', false], ['Burana-C', 'Burana', true], ['Ibuprofen Orion', 'ibuprofen', true]]) assert.equal(Boolean(page.env.has(name, head)), expected, `${name} / ${head}`);
});

test('a substance is a box too, and its packages that start later or leave the market are told apart from those on the list', async () => {
  const page = await home();
  assert.deepEqual(shown(await page.add('estradiol')), [['Estradiol', '012', 'on', '2 of 3 on the list']]);
  assert.deepEqual(shown(await page.add('estrofem')).slice(0, 1), [['Estrofem', '2', 'soon', 'Starts later']]);
  const [[name, squares, color, words]] = shown(await page.add('thyroxin'));
  assert.deepEqual([name, squares, color], ['Thyroxin', '00', 'go']);
  assert.match(words, /^leaves the market 31 Jan/, 'the date on which the last package leaves');
  await page.tap('pt-boxes', {bxOpen: 'G03CA03||'});
  assert.match(text(page.get('pt-boxes').innerHTML), /1 mg 1 of 1 on the list Tablet Reported start: 5 Jan 2027/);
  assert.ok(text(page.get('pt-boxes').innerHTML).includes(vm.runInContext('copy.en.sbUnclear(2)', page.env)), 'the packages with unclear register data are named');
});

test('several names: the visitor chooses, and nothing is added by guess', async () => {
  const page = await home();
  await page.add('est');
  const html = page.get('pt-results').innerHTML;
  assert.deepEqual(shown(html).map(x => x[0]), ['Estradot', 'Estrofem']);
  assert.ok(html.includes('Tap your medicine, then “Add”.'));
  assert.equal(page.saved(), undefined);
});

test('one name on two pages says its form, and is one box for each', async () => {
  const page = await home();
  await page.add('canesten');
  assert.deepEqual(shown(page.get('pt-results').innerHTML).map(x => x[0]).sort(), ['Canesten Cream', 'Canesten Pessary']);
  assert.equal(page.saved(), undefined);
});

test('people come before animals, and an animal medicine cannot be added', async () => {
  const page = await home(), html = await page.type('amoxicillin');
  assert.deepEqual(shown(html).map(x => x[0]), ['Amoxicillin']);
  assert.ok(html.indexOf('Synulox') > html.indexOf('</ul>'), 'the animal medicine is after the boxes');
  assert.match(html, /<details[^>]*><summary>Other names \(1\)<\/summary>/);
  await page.add('synulox');
  assert.ok(page.get('pt-results').innerHTML.includes('Only medicines for people that are on the market can be added.'));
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
  assert.deepEqual(shown(await page.add('200002')), [['Estradot 50 microg/24 hours', '1', 'on', 'On the list']]);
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
  assert.ok(page.get('pt-results').innerHTML.includes('You can add up to 30 medicines. Remove one first.'));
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
  assert.deepEqual(shown(page.get('pt-boxes').innerHTML), [['Concerta', '00', 'off', 'Not on the list']]);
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
    await page.add('Estradot');
    assert.deepEqual(page.saved(), ['G03CA03|Estradot|'], 'nothing new is saved');
  }
});

test('a name that the register gives to a listed package in two ways is not said to be off the list', async () => {
  const page = await home({files: {'boxes.json': boxes({unresolved: [{name: 'Marevan', strength: '3 mg'}]})}, saved: [{atc: 'B01AA03', name: 'Marevan', strength: ''}]});
  assert.deepEqual(shown(page.get('pt-boxes').innerHTML), [['Marevan', '000', 'unknown', 'Could not check now']]);
});

test('Add before the files are here adds the name when they come; typing on cancels it', async () => {
  for (const cancel of [false, true]) {
    let release; const gate = new Promise(resolve => { release = resolve; });
    const page = await home({later: {'boxes.json': gate}});
    await page.add('Estradot');
    assert.equal(page.saved(), undefined);
    assert.equal(page.get('loading').hidden, false);
    if (cancel) await page.type('Estradot 25');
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

test('another tab changes the list: the boxes follow', async () => {
  const page = await home();
  page.map.set(KEY, JSON.stringify({v: 1, items: [{atc: 'B01AA03', name: 'Marevan', strength: ''}]}));
  page.fireWindow('storage', {key: KEY}); await page.settle();
  assert.deepEqual(shown(page.get('pt-boxes').innerHTML), [['Marevan', '000', 'off', 'Not on the list']]);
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
  assert.deepEqual(shown(await page.add('Estradot')), [['Estradot', '01', 'on', '1/2 listalla']]);
  assert.deepEqual(shown(await page.add('varfariini')).slice(0, 1), [['Varfariini', '000', 'off', 'Ei listalla']]);
  assert.match(page.get('pt-boxes').innerHTML, /Tallennettu vain tälle laitteelle\./);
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
