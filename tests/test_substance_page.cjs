// The page of all packages of one medicine (site/substance.js): the checks of the file, the words, the squares and lines, and the links to the page.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const words = html => html.replace(/<[^>]+>/g, ' ').replace(/[\u00a0\u202f]/g, ' ').replace(/\s+/g, ' ').trim();

const pack = (vnr, more) => ({vnr, name: 'Ketipinor', label: ['100 tablets', '100 tablettia'], runs: [], ...more});
const listed = (vnr, more) => pack(vnr, {runs: [0, 3, 1], page: 1, on: 1, start: '2026-11-01', end: '2027-01-31', ...more});
const page = more => ({fi: 'ketiapiini', en: 'Quetiapine', finnish: 0, brand: '', forms: [
  {fi: 'depottabletti', en: 'Prolonged-release tablet', strengths: [{strength: '50 mg', packs: [listed('000001', {alone: '2026-11-17'}), listed('000002', {alone: '2026-11-17', name: 'Seroquel Prolong'})]}, {strength: '200 mg', packs: [listed('000003'), pack('000004', {leaves: '2027-02-01'})]}]},
  {fi: 'uusi muoto', en: '', strengths: [{strength: '', packs: [pack('000005', {runs: [1, 2, 1]}), pack('000006', {runs: [2, 3, 2], on: 2, start: '2027-01-10', end: ''})]}]}], ...more});
const sample = (more, code = 'N05AH04') => ({v: 1, archive_start: '2024-11-18', snapshot_date: '2026-12-22', source_metadata: {register_date: '2026-12-22'}, generated_at: 'x', last_checked: null, days: ['2026-12-01', '2026-12-05', '2026-12-22'], pages: {[code]: page(more)}});
const env = (lang = 'en') => {
  const context = vm.createContext({Intl, Date, URLSearchParams, document: {getElementById: () => null, documentElement: {dataset: {}}}});
  vm.runInContext(['i18n.js', 'lib.js', 'substance.js'].map(read).join('\n'), context);
  vm.runInContext(`language = '${lang}'; todayUTC = () => Date.UTC(2026, 11, 22)`, context);
  return context;
};
function draw(file, {lang = 'en', code = 'N05AH04', vnr = '', box = {name: '', strength: ''}} = {}) {
  const e = env(lang); e.file = file; e.box = box;
  return vm.runInContext(`sbVnr = '${vnr}'; sbBox = box; sbValid(file, '${code}') ? (file.pages['${code}'] ? sbMarkup(file, file.pages['${code}']) : sbShortMarkup(file)) : sbShortMarkup(null)`, e);
}
const valid = (file, code = 'N05AH04') => { const e = env(); e.file = file; return vm.runInContext(`sbValid(file, '${code}')`, e); };

test('the page says the name, how many packages are on the list, and that this is not stock, in both languages', () => {
  const en = words(draw(sample())), fi = words(draw(sample(), {lang: 'fi'}));
  assert.match(en, /^Quetiapine 4 of 6 packages are on Fimea’s shortage list now\. Not on the list does not mean that a pharmacy has it\./);
  assert.match(fi, /^Ketiapiini 6 pakkauksesta 4 on nyt Fimean saatavuushäiriölistalla\. Listalta puuttuvaa pakkausta ei välttämättä ole apteekissa\./);
  assert.match(en, /Packages are not always interchangeable, even when the strength and form are the same\. Ask your pharmacist\./); assert.match(fi, /Pakkaukset eivät aina ole keskenään vaihtokelpoisia, vaikka vahvuus ja lääkemuoto olisivat samat\./);
  assert.doesNotMatch(en, /[^t] available|in stock/i);
});

test('a visitor who came from a name sees that name under the heading, with its own count, and its packages first', () => {
  const html = draw(sample(), {box: {name: 'Seroquel Prolong', strength: '50 mg'}}), plain = draw(sample());
  assert.match(words(html), /^Quetiapine 4 of 6 packages are on Fimea’s shortage list now\. Seroquel Prolong : on the list Not on the list does not mean/);
  assert.match(words(draw(sample(), {box: {name: 'seroquel prolong', strength: ''}, lang: 'fi'})), /listalla Listalta puuttuvaa/);
  // The strength of the box is open, with the packages of that name first; without a name nothing is open and the order is that of the file.
  const opened = html => html.split('<details').slice(1).filter(x => /^[^>]* open/.test(x)).map(words);
  assert.equal(opened(plain).length, 0); assert.equal(opened(html).length, 1);
  assert.ok(opened(html)[0].indexOf('Seroquel Prolong') < opened(html)[0].indexOf('Ketipinor'), opened(html)[0]);
  // A name that no package has, or that all of them have, gets no line.
  for (const name of ['Nosuch', 'Seroq']) assert.equal(words(draw(sample(), {box: {name, strength: ''}})).split('Not on the list')[0], words(plain).split('Not on the list')[0], name);
  assert.doesNotMatch(draw(sample(), {box: {name: '<b>x', strength: '<i>'}}), /<b>x|<i>/);
});

test('the count is a whole sentence for every number of packages', () => {
  const say = (lang, on, all) => vm.runInContext(`copy.${lang}.sbCount(${on}, ${all}, true) + ' ' + copy.${lang}.sbCountText(${on}, ${all})`, env());
  const list = 'Fimea’s shortage list now.', lista = 'nyt Fimean saatavuushäiriölistalla.';
  assert.deepEqual([[0, 1], [1, 1], [0, 2], [1, 2], [2, 2], [0, 5], [1, 5], [3, 5], [5, 5]].map(x => say('en', ...x)), [`The only package is not on ${list}`, `The only package is on ${list}`, `Neither package is on ${list}`, `1 of 2 packages is on ${list}`,
    `Both packages are on ${list}`, `None of the 5 packages is on ${list}`, `1 of 5 packages is on ${list}`, `3 of 5 packages are on ${list}`, `All 5 packages are on ${list}`]);
  assert.deepEqual([[0, 1], [1, 1], [0, 2], [1, 2], [2, 2], [0, 5], [3, 5], [5, 5]].map(x => say('fi', ...x)), [`Ainoa pakkaus ei ole ${lista}`, `Ainoa pakkaus on ${lista}`, `Kumpikaan pakkaus ei ole ${lista}`, `2 pakkauksesta 1 on ${lista}`,
    `Molemmat pakkaukset ovat ${lista}`, `Mikään 5 pakkauksesta ei ole ${lista}`, `5 pakkauksesta 3 on ${lista}`, `Kaikki 5 pakkausta ovat ${lista}`]);
});

test('a page is called complete only when it is', () => {
  const one = {forms: [{fi: 'x', en: 'X', strengths: [{strength: '1 mg', packs: [pack('000001')]}]}]}, also = [{atc: 'X01AA01', brand: 'Ketigel', form: {fi: '', en: ''}, strengths: []}];
  assert.match(words(draw(sample(one))), /The only package is not on/);
  for (const more of [{unclear: 2}, {also}]) assert.match(words(draw(sample({...one, ...more}))), /^Quetiapine 1 package is not on Fimea’s shortage list now\./);
  assert.match(words(draw(sample({unclear: 2}))), /Not counted: 2 packages whose data in Fimea’s register is unclear or has no package number\./); assert.match(words(draw(sample({unclear: 1}), {lang: 'fi'})), /Ei mukana: 1 pakkaus, jonka tiedot Fimean rekisterissä ovat epäselvät/);
  assert.doesNotMatch(words(draw(sample())), /Not counted|Not shown/);
});

test('medicines of one code have their names above their forms, and the one that the visitor came from is first', () => {
  const form = (vnr, of) => ({fi: 'geeli', en: 'Gel', of, strengths: [{strength: '1 mg', packs: [pack(vnr)]}]}), {of, ...plain} = form('000002');
  const forms = [form('000001', 'Dorzolamide + Timolol'), plain, form('000003', 'Kabiven')], heads = html => [...html.matchAll(/<h([23])[^>]*>(.*?)<\/h/g)].map(m => m[1] + ' ' + words(m[2]));
  assert.deepEqual(heads(draw(sample({forms}))), ['2 Dorzolamide + Timolol', '3 Gel', '3 Gel', '2 Kabiven', '3 Gel']);
  assert.deepEqual(heads(draw(sample({forms}), {vnr: '000003', lang: 'fi'})).slice(0, 3), ['2 Kabiven', '3 Geeli', '2 Dorzolamide + Timolol']);
  assert.match(draw(sample({forms}), {lang: 'fi'}), /<h2 class="sp-of"><span lang="en">Dorzolamide/);
  // The heading of the page has already said the name in English; the Finnish name of the code can have one substance of two.
  const single = sample({en: 'Hydrocortisone + Dexpanthenol', fi: 'hydrokortisoni', forms: [form('000001', 'Hydrocortisone + Dexpanthenol')]});
  assert.deepEqual(heads(draw(single)), ['2 Gel']); assert.deepEqual(heads(draw(single, {lang: 'fi'})), ['2 Hydrocortisone + Dexpanthenol', '3 Geeli']);
  // Below another medicine the same name is said again, or its packages would read as those of the medicine above; that is so too when the visitor came from the other one.
  assert.deepEqual(heads(draw(sample({en: 'Kabiven', forms}))).slice(-2), ['2 Kabiven', '3 Gel']);
  assert.deepEqual(heads(draw(sample({en: 'Dorzolamide + Timolol', forms}), {vnr: '000003'})), ['2 Kabiven', '3 Gel', '2 Dorzolamide + Timolol', '3 Gel', '3 Gel']);
});

test('a strength has one square for each package and its count, and opens for the package of the address', () => {
  const html = draw(sample(), {vnr: '000004'}), rows = html.split('<details').slice(1);
  assert.deepEqual(rows.map(r => (r.match(/mm-(on|soon|off)/g) || []).join(' ')), ['mm-on mm-on', 'mm-on mm-off', 'mm-off mm-soon']);
  assert.deepEqual(rows.map(r => words('<x' + r.split('</summary>')[0])), ['50 mg 2 of 2 on the list', '200 mg 1 of 2 on the list', 'Packages 1 of 2 on the list']);
  assert.deepEqual(rows.map(r => / open>/.test(r.split('<summary>')[0])), [false, true, false]);
  assert.doesNotMatch(draw(sample()), /<details[^>]* open/);
  // A medicine with one row needs no tap.
  assert.match(draw(sample({forms: page().forms.slice(1)})), /<details class="sp-strength" open>/);
});

test('a package has its estimate, its days on the list in words, and a link only when it has a page', () => {
  const html = draw(sample()), rows = html.split('<li').slice(1).map(r => '<li' + r.split('</li>')[0]);
  assert.match(words(rows[0]), /^Ketipinor 100 tablets Follow Prolonged-release tablet estimated end 31 Jan 2027$/); assert.equal(html.match(/>Package and its estimated end</g).length, 2, 'said once for each strength with an estimate'); assert.match(rows[0], /href="medicine\.html\?vnr=000001"/); assert.match(rows[0], /aria-label="on the list at least since 1 Dec 2026"/);
  assert.match(words(rows[3]), /^Ketipinor 100 tablets VNR 000004 leaves the market 1 Feb 2027 Follow Prolonged-release tablet not on the list$/); assert.doesNotMatch(rows[3], /<a /); assert.match(rows[3], /aria-label="not on the list on these days"/);
  // Also from a package that has had another number.
  const old = sample(); old.pages.N05AH04.forms[0].strengths[1].packs[1].old = ['999999'];
  assert.deepEqual([...draw(old, {vnr: '999999'}).matchAll(/<details[^>]*>/g)].map(m => / open/.test(m[0])), [false, true, false]);
  assert.match(rows[4], /aria-label="on the list on 5 Dec 2026"/); assert.match(rows[4], /<rect class="sp-now" x="181\.8" y="0" width="772\.7"/);
  assert.match(words(rows[5]), /reported start 10 Jan 2027$/); assert.match(rows[5], /class="sp-soon"/);
  assert.match(words(draw(sample({forms: [{fi: 'x', en: 'X', strengths: [{strength: '1 mg', packs: [listed('000001', {end: '2026-12-01'}), listed('000002', {end: ''})]}]}]}))), /1 Dec 2026 estimate has passed .* estimated end Not known/i);
});

test('the date before is crossed out, and the older ones open with a tap', () => {
  const show = (was, lang) => draw(sample({forms: [{fi: 'x', en: 'X', strengths: [{strength: '1 mg', packs: [listed('000001', {was})]}]}]}), {lang}), row = html => html.match(/<p class="sp-date">.*?<\/p>/)[0];
  assert.match(words(row(show(['2026-12-31']))), /^earlier date 31 Dec estimated end 31 Jan 2027$/); assert.doesNotMatch(row(show(['2026-12-31'])), /<button/);
  const three = row(show(['2025-10-31', '2026-11-30', '2026-12-31']));
  assert.match(three, /<span class="sp-older" hidden><s>.*31 Oct 2025<\/s> <s>.*30.Nov<\/s> <\/span><s>.*31.Dec<\/s>/); assert.match(three, /<button type="button" class="sp-moved" aria-expanded="false" data-n="3">moved 3 times<\/button>/);
  assert.match(words(row(show(['2026-11-30', '2026-12-31'], 'fi'))), /^siirtynyt 2 kertaa .* 31\.12\. arvioitu päättyminen 31\.1\.2027$/);
  assert.match(words(show(['2026-12-31'])), /Red: on the shortage list\. Lines and moved dates: since 1 Dec 2026\./);
  // Only an ongoing shortage with an estimate has them, each a date.
  for (const more of [{was: []}, {was: ['x']}, {was: '2026-12-31'}, {was: ['2026-12-31'], end: ''}, {was: ['2026-12-31'], on: 2, runs: [0, 3, 2]}]) { const file = sample(); Object.assign(file.pages.N05AH04.forms[0].strengths[0].packs[0], more); assert.equal(valid(file), false, JSON.stringify(more)); }
});

// A page with one strength of two packages, as sbSync and sbFollowTap see it.
function followPage({items = [], shard, storage = {}}) {
  const e = env(), store = new Map([['sr-follow-v1', JSON.stringify({v: 1, items, pending: []})]]), button = (vnrs, name, form) => ({dataset: {vnrs, name}, attrs: {}, firstElementChild: {textContent: ''}, lastElementChild: {textContent: form}, get textContent() { return this.firstElementChild.textContent; }, setAttribute(k, v) { this.attrs[k] = v; }});
  const buttons = [button('000001 999999', 'Ketipinor, 100 tablets', 'Prolonged-re\u00adlease tablet'), button('000002', 'Seroquel, 60 tablets', 'Film-coated tablet')], lines = [{innerHTML: ''}, {innerHTML: ''}, {innerHTML: ''}], strength = {querySelectorAll: q => q === '.sp-say' ? lines : buttons};
  const say = {get innerHTML() { return lines.map(x => x.innerHTML).join(''); }};
  e.localStorage = {getItem: k => { if (storage.blocked) throw new Error('blocked'); return store.get(k) ?? null; }, setItem: (k, v) => { if (storage.full) throw new Error('full'); store.set(k, v); }};
  e.document.getElementById = id => id === 'substance' ? {querySelectorAll: q => q === '.sp-follow' ? buttons : [strength]} : null;
  e.requests = []; e.fetch = url => { e.requests.push(url); const body = url === 'source.json' ? {generated_at: 'B1'} : shard; return Promise.resolve({ok: !!body, status: body ? 200 : 404, json: () => Promise.resolve(body)}); };
  return {e, buttons, lines, say, saved: () => JSON.parse(store.get('sr-follow-v1')), sync: () => vm.runInContext('sbSync()', e), tap: vnrs => vm.runInContext(`Promise.resolve(sbFollowTap(${JSON.stringify(vnrs)}))`, e)};
}
const PACKS = {v: 1, snapshot_date: '2026-12-22', generated_at: 'B1', events: [], packs: {'000001': ['Ketipinor', '25 mg', '100 tablets', '100 tablettia', 'N05AH04', '', 0, '']}};

test('a package is followed from its row, also one that was never on the list, and a second tap stops', async () => {
  const p = followPage({shard: PACKS});
  p.sync(); assert.deepEqual(p.buttons.map(b => [b.textContent, b.attrs['aria-pressed'], b.attrs['aria-label']]), [['Follow', 'false', 'Follow Prolonged-release tablet: Ketipinor, 100 tablets'], ['Follow', 'false', 'Follow Film-coated tablet: Seroquel, 60 tablets']]); assert.equal(p.say.innerHTML, '');
  assert.deepEqual(p.e.requests, [], 'nothing is loaded before a tap');
  await p.tap(['000001', '999999']);
  const [{since, ...item}] = p.saved().items; assert.deepEqual(item, {vnr: '000001', listed: false, end: null, seen: '2026-12-22', alone: null, leaves: null, gone: false});
  assert.deepEqual(p.e.requests.sort(), ['p/01.json', 'source.json']);
  assert.deepEqual(p.buttons.map(b => [b.textContent, b.attrs['aria-pressed'], b.attrs['aria-label']]), [['Following', 'true', 'Following Prolonged-release tablet: Ketipinor, 100 tablets'], ['Follow', 'false', 'Follow Film-coated tablet: Seroquel, 60 tablets']]); assert.match(p.say.innerHTML, /^<a href="my\.html">My medicines<\/a> Saved in this browser, no account\./);
  await p.tap(['000001', '999999']); assert.deepEqual(p.saved().items, []); assert.equal(p.say.innerHTML, '');
  // One that is followed by its earlier number is the same package.
  const old = followPage({items: [{...item, since, vnr: '999999'}]}); old.sync(); assert.equal(old.buttons[0].textContent, 'Following'); await old.tap(['000001', '999999']); assert.deepEqual(old.saved().items, []);
});

test('a tap that cannot follow says why, and saves nothing', async () => {
  for (const [shard, why] of [[undefined, /could not be checked/], [{...PACKS, generated_at: 'B0'}, /could not be checked/], [{...PACKS, packs: {}}, /could not be checked/]]) {
    const p = followPage({shard}); await p.tap(['000001']); assert.deepEqual(p.saved().items, []); assert.match(p.say.innerHTML, why); assert.equal(p.buttons[0].textContent, 'Follow');
  }
  const full = followPage({shard: PACKS, storage: {full: true}}); await full.tap(['000001']); assert.match(full.say.innerHTML, /Could not save on this device/);
  const fifty = Array.from({length: 50}, (_, i) => ({vnr: String(200000 + i), listed: false, end: null, seen: '2026-12-01', since: '2026-12-01'}));
  const limit = followPage({shard: PACKS, items: fifty}); await limit.tap(['000001']); assert.match(limit.say.innerHTML, /up to 50 packages/); assert.equal(limit.saved().items.length, 50);
  const blocked = followPage({shard: PACKS, storage: {blocked: true}}); blocked.sync(); assert.ok(blocked.buttons.every(b => b.disabled)); assert.match(blocked.say.innerHTML, /does not let the site save a list/);
});

test('a second tap while the file loads does not undo the first, and nothing else can', async () => {
  const p = followPage({shard: PACKS}); let arrive; const now = p.e.fetch, wait = new Promise(r => { arrive = r; }); p.e.fetch = url => wait.then(() => now(url));
  const first = p.tap(['000001', '999999']); assert.deepEqual(p.buttons.map(b => b.attrs['aria-busy']), ['true', 'false']);
  const other = p.tap(['000002']), again = p.tap(['000001', '999999']); assert.deepEqual(p.buttons.map(b => b.attrs['aria-busy']), ['true', 'true']);
  arrive(); await Promise.all([first, other, again]); assert.deepEqual(p.saved().items.map(x => x.vnr), ['000001']); assert.deepEqual(p.buttons.map(b => b.attrs['aria-busy']), ['false', 'false']);
});

test('the line about following stands in the row that was tapped, else under the rows', async () => {
  const where = p => p.lines.map(x => x.innerHTML !== ''), p = followPage({shard: PACKS});
  await p.tap(['000001', '999999']); assert.deepEqual(where(p), [true, false, false]);
  await p.tap(['000002']); assert.deepEqual(where(p), [false, true, false]); assert.match(p.lines[1].innerHTML, /could not be checked/);
  const later = followPage({shard: PACKS, items: p.saved().items}); later.sync(); assert.deepEqual(where(later), [false, false, true]);
});

test('a tap after a failed one asks again', async () => {
  const p = followPage({shard: PACKS}), online = p.e.fetch; p.e.fetch = () => Promise.reject(new Error('offline'));
  await p.tap(['000001']); assert.deepEqual(p.saved().items, []); p.e.fetch = online; await p.tap(['000001']); assert.equal(p.saved().items.length, 1);
});

test('packages with the same name and pack size are told apart by the number on the box', () => {
  const html = draw(sample({forms: [{fi: 'x', en: 'X', strengths: [{strength: '1 mg', packs: [listed('000001'), listed('000002'), listed('000003', {name: 'Other'})]}, {strength: '2 mg', packs: [listed('000004')]}]}]}));
  assert.deepEqual(html.match(/VNR \d{6}(?=<)/g), ['VNR 000001', 'VNR 000002']); assert.deepEqual(html.replace(/\u00a0/g, ' ').match(/data-name="[^"]*"/g), ['Ketipinor 1 mg, 100 tablets, VNR 000001', 'Ketipinor 1 mg, 100 tablets, VNR 000002', 'Other 1 mg, 100 tablets', 'Ketipinor 2 mg, 100 tablets'].map(x => `data-name="${x}"`));
});

test('the days on the list are said as they were seen', () => {
  const say = (lang, runs) => vm.runInContext(`sbLine({runs: ${JSON.stringify(runs)}}, ['2026-12-01', '2026-12-05', '2026-12-09', '2026-12-22'])`, env(lang)).match(/aria-label="([^"]*)"/)[1];
  // The last day named is the last one on the list, not the first one off it; the first capture can only say "at least".
  assert.deepEqual([[0, 1, 1], [1, 3, 1], [0, 2, 1], [0, 4, 1], [2, 4, 1]].map(r => say('en', r)), ['on the list at least on 1 Dec 2026', 'on the list from 5 Dec 2026 to 9 Dec 2026', 'on the list at least from 1 Dec 2026 to 5 Dec 2026', 'on the list at least since 1 Dec 2026', 'on the list since 9 Dec 2026']);
  assert.deepEqual([[0, 1, 1], [1, 3, 1], [0, 2, 1], [1, 2, 1]].map(r => say('fi', r)), ['listalla ainakin 1.12.2026', 'listalla 5.12.2026 alkaen, viimeksi 9.12.2026', 'listalla ainakin 1.12.2026 alkaen, viimeksi 5.12.2026', 'listalla 5.12.2026']);
});

test('the day since which no interchangeable package is outside the list is said once, with names when it is not true for all', () => {
  assert.equal(draw(sample()).match(/No interchangeable package outside the list since 17 Nov 2026\./g).length, 1);
  const one = sample(); delete one.pages.N05AH04.forms[0].strengths[0].packs[1].alone;
  const now = sample(); now.pages.N05AH04.forms[0].strengths[0].packs.forEach(p => { p.alone = ''; }); assert.match(draw(now), />No interchangeable package outside the list\.</);
  assert.match(draw(one), /Ketipinor: No interchangeable package outside the list since 17 Nov 2026\./);
});

test('a form without an English name is shown in Finnish and marked so', () => {
  assert.match(draw(sample()), /<h2><span lang="fi">Uusi muoto<\/span><\/h2>/); assert.match(draw(sample(), {lang: 'fi'}), /<h2><span>Uusi muoto<\/span><\/h2>/);
  assert.match(draw(sample({finnish: 1, en: 'yhdistelmä', brand: 'Kombi'})), /<h1><span lang="fi">Yhdistelmä<\/span> \(Kombi\)<\/h1>/);
  // The register has no Finnish name for some codes.
  const english = sample({fi: 'Sodium chloride', en: 'Sodium chloride', english: 1}); assert.match(draw(english, {lang: 'fi'}), /<h1><span lang="en">Sodium chloride<\/span><\/h1>/); assert.match(draw(english), /<h1><span>Sodium chloride<\/span><\/h1>/);
});

test('the end of a medicine is told with its date, before and after it', () => {
  const ahead = words(draw(sample({ends: '2027-02-01'}))), after = draw(sample({forms: [], ends: '2026-12-01', gone: [pack('000009', {leaves: '2026-12-01'})]}));
  assert.match(ahead, /Leaves the market on 1 Feb 2027 .* no package with this active ingredient is on the market from this date\. .* ask your doctor or pharmacist in good time\./);
  assert.match(words(after), /^Quetiapine By Fimea’s register, no package with this active ingredient is on the market now\. .*Left the market on 1 Dec 2026 If you use/); assert.equal(words(after).match(/is on the market now/g).length, 1); assert.doesNotMatch(after, /One square is one package/);
  assert.match(words(draw(sample({unnumbered: 3, gone: [pack('000009', {leaves: '2026-12-01'})]}))), /Left the market in the last year 1 Ketipinor 100 tablets 1 Dec 2026 .*Not shown: 3 old register entries without a package number\./);
  assert.match(words(draw(sample({unnumbered: 1}), {lang: 'fi'})), /Ei näytetä: 1 vanha rekisterimerkintä ilman pakkausnumeroa\./);
  // While a package is still there the date is a coming one, also on the day itself. Without a page of the whole substance the text is only about these packages.
  assert.match(words(draw(sample({ends: '2026-12-22'}))), /Leaves the market on 22 Dec 2026/);
  assert.match(words(draw(sample({forms: [], gone: [pack('000009', {leaves: '2026-12-01'})]}))), /^Quetiapine By Fimea’s register, none of these packages is on the market now\./);
});

test('a package that left the market and is still on the list says so, and the end of the medicine stays', () => {
  const both = [listed('000001', {leaves: '2026-12-20', left: 1}), listed('000002', {leaves: '2026-12-21', left: 1})], forms = packs => [{fi: 'x', en: 'X', strengths: [{strength: '1 mg', packs}]}];
  const en = words(draw(sample({forms: forms(both), ends: '2026-12-21'}))), fi = words(draw(sample({forms: forms(both), ends: '2026-12-21'}), {lang: 'fi'}));
  assert.match(en, /^Quetiapine Both packages are on Fimea’s shortage list now\. .* Left the market on 21 Dec 2026 By Fimea’s register, no package with this active ingredient is on the market now\. If you use this medicine, ask your doctor or pharmacist\. X/);
  assert.match(en, /left the market 20 Dec 2026/); assert.match(fi, /poistunut kaupasta 20\.12\.2026/); assert.match(fi, /Poistui kaupasta 21\.12\.2026/); assert.doesNotMatch(en, /leaves the market/i);
  // One of the packages is still on the market: the date is a coming one.
  assert.match(words(draw(sample({forms: forms([both[0], listed('000002', {leaves: '2027-01-01'})]), ends: '2027-01-01'}))), /Leaves the market on 1 Jan 2027 .* left the market 20 Dec 2026 .* leaves the market 1 Jan 2027/);
  for (const bad of [{left: 1}, {left: true, leaves: '2026-12-20'}]) assert.equal(valid(sample({forms: forms([listed('000001', bad)])})), false);
});

test('packages with unclear data are told also when no other package is on the market', () => {
  const none = {forms: [], unclear: 2, unnumbered: 5, gone: [pack('000009', {leaves: '2026-08-31'})]}, en = words(draw(sample(none)));
  assert.match(en, /^Quetiapine By Fimea’s register, none of these packages is on the market now\. Not counted: 2 packages whose data in Fimea’s register is unclear or has no package number\. Left the market in the last year/);
  assert.match(en, /Not shown: 5 old register entries without a package number\./); assert.equal(en.match(/Not counted/g).length, 1);
});

test('unclear packages are told at the top of the page, and beside a name that is not on the list', () => {
  const forms = [{fi: 'x', en: 'X', strengths: [{strength: '1 mg', packs: [pack('000001', {name: 'Differin'}), pack('000002', {name: 'Other'}), listed('000003', {name: 'Listed'})]}]}];
  const more = {forms, unclear: 3, unclear_of: [['Differin', 'x', 'X', '1 mg', 1], ['Listed', '', '', '', 2]]}, say = (name, lang = 'en', extra = more) => words(draw(sample(extra), {lang, box: {name, strength: ''}}));
  assert.match(say('Differin'), /^Quetiapine 1 of 3 packages is on Fimea’s shortage list now\. Differin : not on the list, 1 package unclear Not on the list does not mean that a pharmacy has it\. The estimate can change\. It does not mean that a pharmacy has the package then\. Not counted: 3 packages whose data/);
  assert.match(say('Differin', 'fi'), /Differin : ei listalla, 1 pakkaus epäselvä Listalta puuttuvaa pakkausta ei välttämättä ole apteekissa\. Arvio voi muuttua\. Se ei tarkoita, että pakkausta on silloin apteekissa\. Ei mukana: 3 pakkausta/);
  // A name without an unclear package, and one that is on the list, keep their words. Each page says it once.
  assert.match(say('Other'), /Other : not on the list Not on the list does/); assert.match(say('Listed'), /Listed : on the list Not on the list does/);
  assert.equal(say('Differin').match(/Not counted/g).length, 1);
  assert.match(say('Differin', 'en', {...more, unclear_of: [['Differin', '', '', '', 2], ['Differin Forte', '', '', '', 1]]}), /not on the list, 3 packages unclear/);
  assert.match(say('Differin', 'en', {...more, unclear_of: [['Adaferin / Differin', '', '', '', 3]]}), /not on the list, 3 packages unclear/);
  for (const bad of [{}, [['Differin', 1]], [['Differin', 'x', 'X', '1 mg', 0]], [['Differin', 'x', 'X', null, 1]]]) assert.equal(valid(sample({...more, unclear_of: bad})), false);
});

test('the other pages of the same substance are linked by trade name or form', () => {
  const html = draw(sample({also: [{atc: 'X01AA01', brand: 'Ketigel', form: {fi: '', en: ''}, strengths: []}, {atc: 'X02AA01', brand: '', form: {fi: 'geeli', en: 'Gel'}, strengths: ['1 mg/g', '5 mg/g']}, {atc: 'X03AA01', brand: '', form: {fi: 'geeli', en: 'Gel'}, strengths: ['1 mg', '2 mg', '3 mg', '4 mg']}, {atc: 'X04AA01', brand: 'Dalacin', form: {fi: 'geeli', en: 'Gel'}, strengths: ['2 %']}]}));
  assert.match(words(html), /Dalacin, Gel, 2 %/);
  assert.match(html, /<a href="substance\.html\?atc=X01AA01">Ketigel<\/a>/); assert.match(html, /<a href="substance\.html\?atc=X02AA01">Gel/); assert.match(words(html), /Gel, 1 mg\/g, 5 mg\/g/); assert.match(words(html), /Gel, 1 mg – 4 mg/);
});

test('text of the register is never markup', () => {
  const bad = '<img src=x onerror=alert(1)>';
  const html = draw(sample({en: bad, brand: bad, forms: [{fi: bad, en: '', strengths: [{strength: bad, packs: [listed('000001', {name: bad, label: [bad, bad]})]}]}], also: [{atc: bad, brand: bad, form: {fi: '', en: ''}, strengths: []}, {atc: bad, brand: '', form: {fi: bad, en: ''}, strengths: [bad]}]}));
  assert.doesNotMatch(draw(sample({forms: [{...page().forms[0], of: bad}]})), /<img/);
  assert.doesNotMatch(html, /<img/);
});

test('a file that is not as expected withholds the page, and a code without a page says only that', () => {
  assert.equal(valid(sample()), true); assert.equal(valid(sample(), 'N05AH03'), true);
  const strength = d => d.pages.N05AH04.forms[0].strengths[0];
  for (const change of [d => { d.v = 2; }, d => { d.days = []; }, d => { d.days[2] = '2026-12-21'; }, d => { d.pages = []; }, d => { d.pages.N05AH04.fi = ''; }, d => { strength(d).packs = []; }, d => { strength(d).packs[0].on = 2; }, d => { delete strength(d).packs[0].on; },
    d => { strength(d).packs[0].runs = [0, 4, 1]; }, d => { strength(d).packs[0].runs = [1, 1, 1]; }, d => { strength(d).packs[0].end = 'soon'; }, d => { strength(d).packs[0].vnr = 'x'; }, d => { d.pages.N05AH04.ends = 'x'; }, d => { d.pages.N05AH04.gone = []; },
    d => { d.pages.N05AH04.forms = []; }, d => { d.pages.N05AH04.also = [{atc: 'X'}]; }, d => { d.pages.N05AH04.unclear = 0; }, d => { d.pages.N05AH04.unnumbered = '2'; }, d => { d.pages.N05AH04.forms[0].of = 0; }]) {
    const file = sample(); change(file); assert.equal(valid(file), false, String(change)); assert.match(words(draw(file)), /^The page could not be loaded The packages cannot be shown now/);
  }
  for (const file of [null, [], 'x', {}]) assert.equal(valid(file), false);
  assert.match(words(draw(sample(), {code: 'N05AH03'})), /^No page for this medicine There is no page for this code\. This says nothing about shortages, or about whether the medicine is on the market\./);
  const codes = env(); for (const [code, ok] of [['N05AH04', true], ['A07CA', true], ['R05X', true], ['V03', true], ['N05AH0', false], ['../x', false], ['', false]]) assert.equal(vm.runInContext(`sbValidCode('${code}')`, codes), ok, code);
});

// ---- The links to the page
const index = {names: ['Burana|400 mg', 'Lantus|100 U/ml', 'Panadol|500 mg', 'Panadol Duo'], substances: ['Ibuprofen', 'Paracetamol'], codes: ['M01AE01', 'M02AA13', 'N02BE01'], name_pages: [0, -1, 2, -1], substance_pages: [0, 2]};
function search(q, names, lang = 'en', others = [], past = []) {
  const nodes = {}, get = id => nodes[id] || (nodes[id] = {hidden: true, innerHTML: '', value: '', dataset: {}, addEventListener() {}, classList: {toggle() {}}});
  const context = vm.createContext({Intl, Date, URLSearchParams, URL, setTimeout, clearTimeout, console, document: {getElementById: get, documentElement: {dataset: {}}}});
  vm.runInContext(['i18n.js', 'lib.js', 'follow.js', 'words.js', 'boxes.js', 'patient.js'].filter(f => fs.existsSync('site/' + f)).map(read).join('\n'), context);
  const row = {NordicArticleNumber: '036934', Valid: 'K', name: 'Buranagel', strength: '50 mg/g', substances: 'Ibuprofen', atc: 'M02AA13', pack_label: {en: '50 g', fi: '50 g'}, UnavailableFrom: '2025-11-17', EndingDate: '2027-02-01'};
  Object.assign(context, {rows: [row, ...others.map(more => ({...row, ...more}))], index: names, past});
  vm.runInContext(`language = '${lang}'; snapshotDate = '2026-12-22'; currentRows = rows; pastRows = past; registerNames = index; query = ${JSON.stringify(q)}; followBadge = () => {}; render()`, context);
  return get('pt-results').innerHTML;
}

test('a name that was never on the list opens the page of its packages, only when there is one', () => {
  const html = search('panadol', index);
  assert.match(html, /href="substance\.html\?atc=N02BE01"/); assert.equal(html.match(/substance\.html/g).length, 1); assert.match(words(html), /Panadol Duo/);
  assert.doesNotMatch(search('lantus', index), /substance\.html/);
});

test('one link above the results opens all packages of the medicine of the cards, and never another one', () => {
  const html = search('buranagel', index);
  assert.match(html, /<p class="pt-all"><a href="substance\.html\?atc=M02AA13&(amp;)?vnr=036934">All packages of this medicine<\/a><\/p>/); assert.match(words(search('buranagel', index, 'fi')), /Lääkkeen kaikki pakkaukset/);
  assert.ok(html.indexOf('pt-all') < html.indexOf('Buranagel'));
  // Cards of two medicines, or a medicine without a page: no link.
  assert.doesNotMatch(search('buranagel', index, 'en', [{NordicArticleNumber: '000002', atc: 'M01AE01'}]), /pt-all/);
  assert.doesNotMatch(search('buranagel', {...index, codes: ['M01AE01', 'X01AA01', 'N02BE01']}), /pt-all/);
});

test('the typed name of a substance has the link to its page by its name, also in a Finnish case form, and never as "not on the list" beside its listed packages', () => {
  const names = {...index, names: [...index.names, 'Warfarin Orion|5 mg'], name_pages: [...index.name_pages, 3], codes: [...index.codes, 'B01AA03'], substances: [...index.substances, 'varfariini', 'ibuprofeeni'], substance_pages: [...index.substance_pages, 3, 0]};
  assert.match(search('Ibuprofen', names), /<p class="pt-all"><a href="substance\.html\?atc=M01AE01">Packages: Ibuprofen<\/a><\/p>/);
  for (const q of ['ibuprofeeni', 'ibuprofeenia', 'ibuprofeenin']) assert.match(search(q, names, 'fi'), /<p class="pt-all"><a href="substance\.html\?atc=M01AE01">Pakkaukset: ibuprofeeni<\/a><\/p>/, q);
  const listed = search('varfariini', names, 'fi', [{NordicArticleNumber: '000002', name: 'Marevan', strength: '3 mg', substances: 'Warfarin sodium', atc: 'B01AA03'}]);
  assert.match(listed, /Pakkaukset: varfariini/); assert.match(listed, /medicine\.html\?vnr=000002/); assert.doesNotMatch(listed, /vnr=036934/);
  // One name that is not on the list has the link in its own row, and the start of a name is not the name.
  assert.equal(search('varfariini', names, 'fi').match(/substance\.html\?atc=B01AA03/g).length, 1);
  assert.doesNotMatch(search('ibuprof', names), /Packages:/);
});

test('a substance has one row for each page, and a page with listed packages never has the row "not on the list"', () => {
  const names = {names: [], name_pages: [], substances: ['Aclidinium', 'Aclidinium + Formoterol', 'Aclidinium bromide', 'Aclidinium x'], codes: ['R03AL05', 'R03BB05'], substance_pages: [1, 0, 1, -1]};
  const rows = (q, more) => [...search(q, names, 'en', [{NordicArticleNumber: '000002', name: 'Eklira', substances: 'Other', atc: 'R03AL05', ...more}]).matchAll(/<h2 class="pt-name"[^>]*>(.*?)<\/h2><p class="pt-tag">(.*?)<\/p>/g)].map(m => [m[1], m[2]]);
  assert.deepEqual(rows('aclid'), [['Aclidinium', 'Not on Fimea’s list now.'], ['Aclidinium + Formoterol', 'See which packages are on Fimea’s list.'], ['Aclidinium x', 'Not on Fimea’s list now.']]);
  assert.deepEqual(rows('aclidinium bromide').map(r => r[0]), ['Aclidinium bromide']);
  assert.match(search('aclidinium + formoterol', names, 'en', [{NordicArticleNumber: '000002', name: 'Eklira', substances: 'Other', atc: 'R03AL05'}]), /medicine\.html\?vnr=000002/);
});

test('a name says when its last package leaves the market, and a name of animal medicines that their shortages can be missing', () => {
  const html = words(search('panadol', {...index, leaving: {2: '2027-01-01'}, animals: [3]}));
  assert.match(html, /Panadol Not on Fimea’s list now\. Leaves the market on 1 Jan 2027 Panadol Duo/);
  assert.equal(html.match(/Shortages of animal medicines do not have to be reported, so the list can miss them\./g).length, 1);
  assert.doesNotMatch(words(search('panadol', index)), /animal medicines|Leaves the market/);
});

test('a name with no package on the market says that instead of "not on the list", and what to do is said once', () => {
  const ask = /If you use this medicine, ask your doctor or pharmacist\./g, askAll = /If a medicine you use is not on the market, ask your doctor or pharmacist\./g, count = (html, re) => (html.match(re) || []).length;
  const one = search('panadol', {...index, names_left: {'2021-04-09': [2]}}), html = words(one);
  assert.match(html, /Panadol Not on the market since 9 Apr 2021\. If you use this medicine, ask your doctor or pharmacist\. Panadol Duo Not on Fimea’s list now\./);
  assert.match(one, /<p class="pt-tag pt-left">Not on the market/); assert.equal(count(html, askAll), 0); assert.equal(count(html, /This does not show if the pharmacy has it\./g), 1);
  const both = words(search('panadol', {...index, names_left: {'2021-04-09': [2], '': [3]}}));
  assert.match(both, /Panadol Not on the market since 9 Apr 2021\. Panadol Duo Not on the market now\./); assert.equal(count(both, askAll), 1); assert.equal(count(both, ask), 0); assert.doesNotMatch(both, /Not on Fimea’s list now/);
  // A name of animal medicines has no advice for people, and an index of an earlier build says what it said.
  const animal = words(search('panadol duo', {...index, names_left: {'': [3]}, animals: [3]})); assert.match(animal, /Not on the market now\./); assert.equal(count(animal, ask) + count(animal, askAll), 0);
  assert.doesNotMatch(words(search('panadol', index)), /market/);
  assert.match(words(search('panadol', {...index, names_left: {'2021-04-09': [2]}}, 'fi')), /Panadol Poistunut kaupasta 9\.4\.2021\. Jos käytät tätä lääkettä, kysy lääkäriltä tai apteekista\./);
  assert.match(words(search('panadol', {...index, names_left: {'': [2, 3]}}, 'fi')), /Jos käyttämäsi lääke ei ole kaupan, kysy lääkäriltä tai apteekista\. Panadol Ei kaupan nyt\. Panadol Duo Ei kaupan nyt\./);
});

test('a substance and a package that left the list say it too, and a page with listed packages is still named first', () => {
  const names = {names: [], name_pages: [], substances: ['Ranitidine'], codes: ['A02BA02'], substance_pages: [0], substances_left: {'2021-04-09': [0]}};
  assert.match(words(search('ranitidine', names)), /Ranitidine Not on the market since 9 Apr 2021\./);
  assert.match(words(search('ranitidine', names, 'en', [{NordicArticleNumber: '000002', name: 'Eklira', substances: 'Other', atc: 'A02BA02'}])), /^(?!.*Not on the market).*$/);
  const past = {NordicArticleNumber: '000009', name: 'Yaz', strength: '1 mg', last_seen: '2026-12-15', removed_on: '2026-12-16', left_market: '2026-12-15'};
  const row = words(search('yaz', names, 'en', [], [past]));
  assert.match(row, /Yaz 1 mg .*Not on the market since 15 Dec 2026\. Earlier on the list\. Last seen on 15 Dec 2026\. .*If you use this medicine, ask your doctor or pharmacist\./); assert.match(row, /Leaving the list does not show that supply returned\./); assert.doesNotMatch(row, /Not on Fimea/);
  assert.match(words(search('yaz', names, 'en', [], [{...past, left_market: undefined}])), /Yaz 1 mg .*Not on Fimea’s list now\. Earlier on the list/);
  assert.match(words(search('yaz', names, 'en', [], [{...past, left_market: undefined, leaves: '2027-01-15'}])), /Yaz 1 mg .*Not on Fimea’s list now\. Leaves the market on 15 Jan 2027 Earlier on the list/);
});

test('a card and a row have the date of leaving the market in place of an estimated end that has no day on the market after it', () => {
  // The page reads the clock: dates far ahead are still to come on every day that the test runs.
  const card = more => words(search('buranagel', index, 'en', [{NordicArticleNumber: '000002', name: 'Buranagel Forte', EndingDate: '2099-02-01', ...more}])).replace(/^.*Buranagel Forte/, '');
  assert.match(card({market_exit: '2099-01-15', market_left: false}), /Leaves the market 15 Jan 2099/); assert.doesNotMatch(card({market_exit: '2099-01-15', market_left: false}), /estimated end|1 Feb 2099/);
  assert.match(card({market_exit: '2099-02-02', market_left: false}), /Leaves the market 2 Feb 2099/);
  assert.match(card({market_exit: '2099-02-03', market_left: false}), /estimated end 1 Feb 2099/);
  assert.match(card({market_exit: '2026-12-01', market_left: false}), /Day of leaving the market 1 Dec 2026/, 'a day that has passed, not confirmed by the register');
  assert.match(card({market_exit: '2026-12-01', market_left: true}), /Left the market 1 Dec 2026/);
  const e = env(); e.row = {...listed('000001'), NordicArticleNumber: '000001', Valid: 'K', UnavailableFrom: '2026-11-01', EndingDate: '2026-12-01', market_exit: '2026-12-02', market_left: true};
  for (const [name, row] of [['pkgCard', 'pkgCard(row)'], ['listRow', 'listRow(row)']]) { const html = words(vm.runInContext(row, e)); assert.match(html, /Left the market 2 Dec 2026/, name); assert.doesNotMatch(html, /1 Dec 2026|estimated end|estimate/i, name); }
});

test('the search works with an index of an earlier build, without links to the page', () => {
  for (const q of ['panadol', 'ibuprofen']) { const html = search(q, {names: index.names, substances: index.substances}); assert.ok(html.length > 50, q); assert.doesNotMatch(html, /substance\.html/); }
});

test('the follow button of a row says the form, and its label has the text of the button in one piece and then the name, the strength and the pack size, in both languages', () => {
  const say = {en: ['Follow', 'Following', ['Ketipinor 50 mg, 100 tablets', 'Ketipinor, 100 tablets, VNR 000007'], 'Prolonged-release tablet', 'Uusi muoto', 'Form not known'], fi: ['Seuraa', 'Seuraat', ['Ketipinor 50 mg, 100 tablettia', 'Ketipinor, 100 tablettia, VNR 000007'], 'Depottabletti', 'Uusi muoto', 'Lääkemuoto ei tiedossa']};
  const file = sample(); file.pages.N05AH04.forms.push({fi: '', en: '', strengths: [{strength: '', packs: [pack('000007')]}]});
  for (const [lang, [follow, following, names, depot, own, unknown]] of Object.entries(say)) {
    const clean = s => s.replace(/\u00a0/g, ' ').replace(/\u00ad/g, ''), html = clean(draw(file, {lang})), buttons = html.match(/<button[^>]*class="sp-follow"[\s\S]*?<\/button>/g);
    assert.deepEqual([buttons[0], buttons.at(-1)].map(b => b.match(/data-name="([^"]*)"/)[1]), names);
    assert.deepEqual([buttons[0], buttons[4]].map(words), [`${follow} ${depot}`, `${follow} ${own}`]);
    // Every button of the page, before and after a tap: what it shows is the beginning of its label (WCAG 2.5.3, Label in Name).
    const e = env(lang), store = new Map(), all = [...draw(file, {lang}).matchAll(/<button[^>]*class="sp-follow"[^>]*data-vnrs="([^"]*)" data-name="([^"]*)"><span>([^<]*)<\/span><small[^>]*>([^<]*)<\/small><\/button>/g)].map(([, vnrs, name, word, form]) => ({dataset: {vnrs, name}, firstElementChild: {textContent: word}, lastElementChild: {textContent: form}, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }}));
    assert.equal(all.length, buttons.length);
    e.localStorage = {getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, v)};
    e.document.getElementById = id => id === 'substance' ? {querySelectorAll: q => q === '.sp-follow' ? all : []} : null;
    for (const [word, items] of [[follow, []], [following, all.map(b => ({vnr: b.dataset.vnrs.split(' ')[0], listed: false, end: null, seen: '2026-12-22', since: '2026-12-22'}))]]) {
      store.set('sr-follow-v1', JSON.stringify({v: 1, items, pending: []})); vm.runInContext('sbSync()', e);
      const labels = all.map(b => clean(b.attrs['aria-label']));
      all.forEach((b, i) => assert.ok(labels[i].startsWith(clean(`${b.firstElementChild.textContent} ${b.lastElementChild.textContent}: `)), labels[i]));
      assert.deepEqual([labels[0], labels.at(-1)], [`${word} ${depot}: ${names[0]}`, `${word} ${unknown}: ${names[1]}`]);
      assert.equal(new Set(labels).size, labels.length, 'no two buttons have the same label');
    }
    // A Finnish form without an English name is marked as Finnish.
    assert.equal(/<small lang="fi">Uusi muoto/.test(buttons[4]), lang === 'en');
    assert.ok(clean(draw(file, {lang})).includes(`<h2><span>${lang === 'fi' ? 'Lääkemuoto ei tiedossa' : 'Form not known'}</span></h2>`));
  }
});

test('a visitor who came from one form sees that form first and only it open, in both languages', () => {
  const two = sample({forms: [{fi: 'tabletti, kalvopäällysteinen', en: 'Film-coated tablet', strengths: [{strength: '200 mg', packs: [pack('180996')]}]}, {fi: 'depottabletti', en: 'Prolonged-release tablet', strengths: [{strength: '200 mg', packs: [listed('386574')]}]}]});
  for (const lang of ['en', 'fi']) {
    const at = (form, more) => { const rows = draw(two, {lang, box: {name: 'Ketipinor', strength: '200 mg', form, ...more}}).split('<section class="sp-form"').slice(1); return rows.map(r => [r.match(/data-vnrs="(\d+)/)[1], / open>/.test(r)]); };
    assert.deepEqual(at('prolonged-release tablet'), [['386574', true], ['180996', false]]);
    assert.deepEqual(at('film-coated tablet'), [['180996', true], ['386574', false]]);
    assert.deepEqual(at('prolonged-release tablet', {name: '', strength: ''}), [['386574', true], ['180996', false]]);
    // Without a form, or with one that the page does not have, both are open as before.
    for (const form of [undefined, '', 'capsule']) assert.deepEqual(at(form), [['180996', true], ['386574', true]]);
  }
});

for (const lang of ['en', 'fi']) test(`a package whose size is not known has its number, also when its form is known (${lang})`, () => {
  const file = sample(), rows = file.pages.N05AH04.forms[0].strengths[0].packs;
  rows[0].label = ['', ''];
  const html = draw(file, {lang}), row = html.split('<li class="sp-pack">').find(x => x.includes(`data-vnrs="${rows[0].vnr}`));
  assert.ok(row.includes(`<small class="sp-vnr">VNR ${rows[0].vnr}</small>`), row);
});

for (const lang of ['en', 'fi']) test(`a link with a form that its medicine does not have opens the medicine, whatever its form (${lang})`, () => {
  const file = sample({forms: [{fi: 'rakeet', en: 'Granules', strengths: [{strength: '10 mg', packs: [{...pack('000001'), name: 'Nexium'}]}]}, {fi: 'enterorakeet', en: 'Gastro-resistant granules', strengths: [{strength: '10 mg', packs: [{...pack('000002'), name: 'Other'}]}]}]});
  const open = box => draw(file, {lang, box}).split('<section class="sp-form"').slice(1).filter(r => / open>/.test(r)).map(r => r.match(/data-vnrs="(\d+)/)[1]);
  assert.deepEqual(open({name: 'Nexium', strength: '', form: 'gastro-resistant granules'}), ['000001']);
  assert.deepEqual(open({name: 'Nexium', strength: '', form: 'granules'}), ['000001']);
  assert.deepEqual(open({name: '', strength: '', form: 'gastro-resistant granules'}), ['000002']);
});

test('splitting is one line for a strength when all its packages agree, else a line in each row, and the source is there once', () => {
  const tablets = (...splits) => ({forms: [{fi: 'tabletti', en: 'Tablet', strengths: [{strength: '1 mg', packs: splits.map((split, i) => pack(`00000${i + 1}`, split === undefined ? {} : {split}))}]}]});
  const lines = html => [...html.matchAll(/<p class="sp-split">([^<]*)<\/p>/g)].map(m => m[1]), source = /Splitting: From Fimea’s register\./g;
  const same = draw(sample(tablets(1, 1))), mixed = draw(sample(tablets(3, 0, undefined))), none = draw(sample(tablets(undefined, undefined)));
  assert.deepEqual(lines(same), ['Splitting: Can be split into equal doses']);
  assert.ok(same.indexOf('sp-split') < same.indexOf('sp-pack'));
  assert.deepEqual(lines(mixed), ['Splitting: Must not be split or crushed', 'Splitting: Not known. Ask your pharmacist.', 'Splitting: Ask your pharmacist.']);
  assert.deepEqual(lines(none), []);
  assert.deepEqual([same, mixed, none].map(html => (html.match(source) || []).length), [1, 1, 0]);
  assert.deepEqual([same, mixed].map(html => [/If you cannot swallow it whole/, /If crushing is not mentioned/].map(x => x.test(html))), [[false, true], [true, false]]);
  for (const odd of [5, -1, '1', null]) assert.equal(valid(sample(tablets(odd))), false, String(odd));
});

test('an address without a code says that the page did not load when the source file has no date', async () => {
  for (const [file, title] of [[{}, 'The page could not be loaded'], [null, 'The page could not be loaded'], [{snapshot_date: '2026-12-22', source_metadata: {}}, 'TITLE']]) {
    const root = {innerHTML: '', querySelectorAll: () => [], addEventListener() {}}, document = {title: '', documentElement: {dataset: {page: 'substance'}, classList: {add() {}, remove() {}}}, getElementById: id => id === 'substance' ? root : null, querySelector: () => null, querySelectorAll: () => [], addEventListener() {}};
    const e = vm.createContext({Intl, Date, URLSearchParams, document, window: {addEventListener() {}}, location: {search: '?atc=zz', hash: ''}, localStorage: {getItem: () => 'en', setItem() {}}, navigator: {language: 'en'},
      fetch: url => Promise.resolve({ok: url === 'source.json', json: () => Promise.resolve(file)})});
    vm.runInContext(['i18n.js', 'lib.js', 'substance.js'].map(read).join('\n'), e);
    await new Promise(resolve => setTimeout(resolve, 10));
    assert.match(words(root.innerHTML), new RegExp('^' + (title === 'TITLE' ? vm.runInContext('copy.en.sbNfTitle', e) : title)), JSON.stringify(file));
  }
});

test('a listed package that leaves the market before its estimated end has the date of leaving in bold, and not the estimate', () => {
  const show = (more, lang) => draw(sample({forms: [{fi: 'x', en: 'X', strengths: [{strength: '1 mg', packs: [listed('000001', more)]}]}]}), {lang}), row = html => html.slice(html.indexOf('<li class="sp-pack">'));
  const leaving = show({leaves: '2027-01-15', was: ['2027-01-04']});
  assert.match(row(leaving), /<p class="sp-date"><b class="sp-exit">leaves the market 15.Jan.2027<\/b><\/p>/);
  assert.doesNotMatch(row(leaving), /<s>|sp-moved|31.Jan|estimated end|sp-leaves/); assert.doesNotMatch(leaving, /Package and its estimated end|The estimate can change/);
  assert.match(row(show({leaves: '2026-12-20', left: 1})), /<b class="sp-exit">left the market 20.Dec(.2026)?<\/b>/);
  // On the market after the estimate: the estimate stays the date, as in endShown.
  const later = show({leaves: '2027-02-15'});
  assert.match(row(later), /<b>31.Jan.2027<\/b>/); assert.match(row(later), /sp-leaves">leaves the market 15.Feb.2027/); assert.match(words(later), /The estimate can change\./);
  assert.match(row(show({end: '2026-12-22'})), /<b>22.Dec(.2026)?<\/b> today, not confirmed/);
  assert.match(row(show({end: '2026-12-21'})), /<b>21.Dec(.2026)?<\/b> estimate has passed/);
});
