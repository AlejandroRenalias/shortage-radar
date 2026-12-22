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
function draw(file, {lang = 'en', code = 'N05AH04', vnr = ''} = {}) {
  const e = env(lang); e.file = file;
  return vm.runInContext(`sbVnr = '${vnr}'; sbValid(file, '${code}') ? (file.pages['${code}'] ? sbMarkup(file, file.pages['${code}']) : sbShortMarkup(file)) : sbShortMarkup(null)`, e);
}
const valid = (file, code = 'N05AH04') => { const e = env(); e.file = file; return vm.runInContext(`sbValid(file, '${code}')`, e); };

test('the page says the name, how many packages are on the list, and that this is not stock, in both languages', () => {
  const en = words(draw(sample())), fi = words(draw(sample(), {lang: 'fi'}));
  assert.match(en, /^Quetiapine 4 of 6 packages are on Fimea’s shortage list now\. Not on the list does not mean that a pharmacy has it\./);
  assert.match(fi, /^Ketiapiini 6 pakkauksesta 4 on nyt Fimean saatavuushäiriölistalla\. Listalta puuttuvaa pakkausta ei välttämättä ole apteekissa\./);
  assert.match(en, /Packages are not always interchangeable, even when the strength and form are the same\. Ask your pharmacist\./); assert.match(fi, /Pakkaukset eivät aina ole keskenään vaihtokelpoisia, vaikka vahvuus ja lääkemuoto olisivat samat\./);
  assert.doesNotMatch(en, /[^t] available|in stock/i);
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
  assert.match(words(rows[0]), /^Ketipinor 100 tablets 31 Jan 2027 estimated end$/); assert.match(rows[0], /href="medicine\.html\?vnr=000001"/); assert.match(rows[0], /aria-label="on the list at least since 1 Dec 2026"/);
  assert.match(words(rows[3]), /^Ketipinor 100 tablets leaves the market 1 Feb 2027 not on the list$/); assert.doesNotMatch(rows[3], /<a /); assert.match(rows[3], /aria-label="not on the list on these days"/);
  // Also from a package that has had another number.
  const old = sample(); old.pages.N05AH04.forms[0].strengths[1].packs[1].old = ['999999'];
  assert.deepEqual([...draw(old, {vnr: '999999'}).matchAll(/<details[^>]*>/g)].map(m => / open/.test(m[0])), [false, true, false]);
  assert.match(rows[4], /aria-label="on the list on 5 Dec 2026"/); assert.match(rows[4], /<rect class="sp-now" x="181\.8" y="0" width="772\.7"/);
  assert.match(words(rows[5]), /10 Jan 2027 reported start$/); assert.match(rows[5], /class="sp-soon"/);
  assert.match(words(draw(sample({forms: [{fi: 'x', en: 'X', strengths: [{strength: '1 mg', packs: [listed('000001', {end: '2026-12-01'}), listed('000002', {end: ''})]}]}]}))), /1 Dec 2026 estimate has passed .* Not known estimated end/i);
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
function search(q, names, lang = 'en', others = []) {
  const nodes = {}, get = id => nodes[id] || (nodes[id] = {hidden: true, innerHTML: '', value: '', dataset: {}, addEventListener() {}, classList: {toggle() {}}});
  const context = vm.createContext({Intl, Date, URLSearchParams, URL, setTimeout, clearTimeout, console, document: {getElementById: get, documentElement: {dataset: {}}}});
  vm.runInContext(['i18n.js', 'lib.js', 'follow.js', 'patient.js'].filter(f => fs.existsSync('site/' + f)).map(read).join('\n'), context);
  const row = {NordicArticleNumber: '036934', Valid: 'K', name: 'Buranagel', strength: '50 mg/g', substances: 'Ibuprofen', atc: 'M02AA13', pack_label: {en: '50 g', fi: '50 g'}, UnavailableFrom: '2025-11-17', EndingDate: '2027-02-01'};
  Object.assign(context, {rows: [row, ...others.map(more => ({...row, ...more}))], index: names});
  vm.runInContext(`language = '${lang}'; snapshotDate = '2026-12-22'; currentRows = rows; pastRows = []; registerNames = index; query = ${JSON.stringify(q)}; followBadge = () => {}; render()`, context);
  return get('pt-results').innerHTML;
}

test('a name that was never on the list opens the page of its packages, only when there is one', () => {
  const html = search('panadol', index);
  assert.match(html, /href="substance\.html\?atc=N02BE01"/); assert.equal(html.match(/substance\.html/g).length, 1); assert.match(words(html), /Panadol Duo/);
  assert.doesNotMatch(search('lantus', index), /substance\.html/);
});

test('one link above the results opens all packages of the medicine of the cards, and never another one', () => {
  const html = search('ibuprofen', index);
  assert.match(html, /<p class="pt-all"><a href="substance\.html\?atc=M02AA13&(amp;)?vnr=036934">All packages of this medicine<\/a><\/p>/); assert.match(words(search('ibuprofen', index, 'fi')), /Lääkkeen kaikki pakkaukset/);
  assert.ok(html.indexOf('pt-all') < html.indexOf('Buranagel'));
  // Cards of two medicines, or a medicine without a page: no link.
  assert.doesNotMatch(search('ibuprofen', index, 'en', [{NordicArticleNumber: '000002', name: 'Ibumax', atc: 'M01AE01'}]), /pt-all/);
  assert.doesNotMatch(search('ibuprofen', {...index, codes: ['M01AE01', 'X01AA01', 'N02BE01']}), /pt-all/);
});

test('the search works with an index of an earlier build, without links to the page', () => {
  for (const q of ['panadol', 'ibuprofen']) { const html = search(q, {names: index.names, substances: index.substances}); assert.ok(html.length > 50, q); assert.doesNotMatch(html, /substance\.html/); }
});
