// The page "Old box, new box" (site/compare.js): two boxes side by side and what differs. It never says that one can replace the other, that they are the same, or that the visitor can take one.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const NOT_BUILT = !process.env.REQUIRE_BUILD && !['boxes.json', 'compare.json', 'source.json'].every(f => fs.existsSync('site/' + f));
const meta = {snapshot_date: '2026-12-24', generated_at: '2026-12-24T06:00:00Z'};
const FORMS = [['tabletti, kalvopäällysteinen', 'Film-coated tablet'], ['tabletti', 'Tablet'], ['kapseli, kova', 'Hard capsule'], ['oraalisuspensio', 'Oral suspension'], ['depottabletti', 'Prolonged-release tablet'], ['', '']];
const [CAN, SWALLOW, NOT, LINE, SOME] = [1, 2, 3, 4, 6];
// [code, name, place of the form, strength, splitting, medicine, substances, strength signature]
const ROWS = [
  ['C10AA05', 'Atorvastatin ratiopharm', 0, '20 mg', CAN, 0, [['Atorvastatin calcium']], ['#mg', [20]]],
  ['C10AA05', 'Lipitor', 0, '20 mg', NOT, 0, [['Atorvastatin calcium trihydrate']], ['#mg', [20]]],
  ['C10AA05', 'Lipitor', 0, '40 mg', NOT, 0, [['Atorvastatin calcium trihydrate']], ['#mg', [40]]],
  ['C10AA05', 'Torvast', 0, '20 mg', CAN, 0, [['Atorvastatin calcium trihydrate']], ['#mg', [20]]],
  ['C10AA05', 'Atorva Drops', 3, '4 mg/ml', 0, 0, [['Atorvastatin calcium trihydrate']], ['#mg/ml', [4]]],
  ['B01AA03', 'Marevan', 1, '3 mg', CAN, 1, [['Warfarin sodium']], ['#mg', [3]]],
  ['B01AA03', 'Marevan Forte', 1, '5 mg', CAN, 1, [['Warfarin sodium']], ['#mg', [5]]],
  ['B01AA03', 'Warfarin Line', 1, '3 mg', LINE, 1, [['Warfarin sodium']], ['#mg', [3]]],
  ['B01AA03', 'Warfarin Unknown', 1, '3 mg', 0, 1, [['Warfarin sodium']], ['#mg', [3]]],
  ['B01AA03', 'Warfarin Unknown Two', 1, '3 mg', 0, 1, [['Warfarin sodium']], ['#mg', [3]]],
  ['B01AA03', 'Warfarin Swallow', 1, '3 mg', SWALLOW, 1, [['Warfarin sodium']], ['#mg', [3]]],
  ['B01AA03', 'Warfarin Twin', 1, '3 mg', CAN, 1, [['Warfarin sodium']], ['#mg', [3]]],
  ['B01AA03', 'Warfarin Micro', 1, '5000 mikrog', CAN, 1, [['Warfarin sodium']], ['#mg', [5]]],
  ['B01AA03', 'Warfarin Gram', 1, '5 mg', CAN, 1, [['Warfarin sodium']], ['#mg', [5]]],
  ['B01AA03', 'Warfarin Some', 1, '3 mg', SOME, 1, [['Warfarin sodium']], ['#mg', [3]]],
  ['B01AA03', 'Warfarin Small', 1, '500 mikrog', CAN, 1, [['Warfarin sodium']], ['#mg', [0.5]]],
  ['B01AA03', 'Warfarin Depot', 4, '5 mg', CAN, 1, [['Warfarin sodium']], ['#mg', [5]]],
  ['B01AA03', 'Warfarin Nothing', 1, '', CAN, 1, [['Warfarin sodium']], null],
  ['B01AA03', 'Warfarin Formless', 5, '3 mg', CAN, 1, [['Warfarin sodium']], ['#mg', [3]]],
  ['A10BD07', 'Janumet', 0, '50 mg / 1000 mg', 0, 2, [['Sitagliptin', 'Metformin hydrochloride']], ['#mg/#mg', [50, 1000]]],
  ['A10BD07', 'Janumet', 0, '50 mg / 850 mg', 0, 2, [['Sitagliptin', 'Metformin hydrochloride']], ['#mg/#mg', [50, 850]]],
  ['J01CA04', 'Amorion', 2, '500 mg', NOT, 3, [['Amoxicillin trihydrate']], ['#mg', [500]]],
  ['J01CA04', 'Amoxin', 2, '500 mg', 0, 3, [['Amoxicillin trihydrate']], ['#mg', [500]]],
  ['J01CA04', 'Amoxin', 2, '250 mg', 0, 3, [['Amoxicillin trihydrate']], ['#mg', [250]]],
  ['J01CA04', 'Amorion', 3, '50 mg/ml', 0, 3, [['Amoxicillin trihydrate']], ['#mg/ml', [50]]],
  ['J01CA04', 'Amorion', 3, '100 mg/ml', 0, 3, [['Amoxicillin trihydrate']], ['#mg/ml', [100]]],
  ['J01CA04', 'Amorion', 3, '250 mg/5 ml', 0, 3, [['Amoxicillin trihydrate']], ['#mg/#ml', [250, 5]]],
  ['C09AA04', 'Coversyl', 1, '5 mg', CAN, 4, [['Perindopril arginine']], ['#mg', [5]]],
  ['C09AA04', 'Perindopril Erb', 1, '4 mg', CAN, 4, [['Perindopril tert-butylamine']], ['#mg', [4]]],
  ['N02BA51', 'Combo', 1, '10 mg', CAN, 5, [['One', 'Two']], ['#mg', [10]]],
  ['N02BA51', 'Combo', 1, '20 mg', CAN, 5, [['One', 'Two']], ['#mg', [20]]],
  ['N02BA51', 'Combo', 1, '10 mg / 5 mg', CAN, 5, [['One', 'Two']], ['#mg/#mg', [10, 5]]],
  ['N02BA51', 'Combo', 1, '20 mg / 10 mg', CAN, 5, [['One', 'Two']], ['#mg/#mg', [20, 10]]],
  ['N02BA51', 'Combo', 1, '5 mg / 10 mg', CAN, 5, [['One', 'Two']], ['#mg/#mg', [5, 10]]],
  ['N02BA51', 'Combo Turned', 1, '5 mg / 10 mg', CAN, 5, [['Two', 'One']], ['#mg/#mg', [5, 10]]],
  ['J01CA04', 'Amoxi Vial', 3, '500 mg', 0, 3, [['Amoxicillin trihydrate']], ['#mg', [500]]],
  ['J01CA04', 'Amoxi Vial', 3, '1000 mg', 0, 3, [['Amoxicillin trihydrate']], ['#mg', [1000]]],
  ['N02BA51', 'Combo Three', 1, '10 mg', CAN, 5, [['One', 'Two', 'Menthol']], ['#mg', [10]]],
  ['J01CA04', 'Amoxi Tablet', 1, '500 mg', CAN, 3, [['Amoxicillin trihydrate']], ['#mg', [500]]],
  ['J01CA04', 'Amoxi Some', 1, '500 mg', SOME, 3, [['Amoxicillin trihydrate']], ['#mg', [500]]],
  ['C10AA05', 'Atorva Bare', 0, '', 0, 0, [['Atorvastatin calcium trihydrate']], null],
  ['C10AA05', 'Atorva Formless', 5, '20 mg', 0, 0, [['Atorvastatin calcium trihydrate']], ['#mg', [20]]],
  ['C10AA05', 'Atorva Some', 0, '20 mg', SOME, 0, [['Atorvastatin calcium trihydrate']], ['#mg', [20]]],
  ['C10AA05', 'Atorva Mixed', 0, '20 mg', SOME, 0, [['Atorvastatin calcium trihydrate'], ['Atorvastatin calcium']], ['#mg', [20]]],
  ['C10AA05', 'Atorva Mixed', 0, '40 mg', CAN, 0, [['Atorvastatin calcium trihydrate'], ['Atorvastatin calcium']], ['#mg', [40]]],
  ['X01XX01', 'Torn', 1, '10 mg', CAN, -1, [['One'], ['Two']], ['#mg', [10]]],
];
const UNITS = {'Warfarin Gram': 'g'};   // the register writes 0.005 g, and the page of the medicine has the spelling of the other packages
const PAGES = {C10AA05: ['atorvastatiini', 'atorvastatin'], B01AA03: ['varfariini', 'warfarin'], A10BD07: ['metformiini ja sitagliptiini', 'metformin and sitagliptin'], J01CA04: ['amoksisilliini', 'amoxicillin'], C09AA04: ['perindopriili', 'perindopril'], N02BA51: ['yksi ja kaksi', 'one and two'], X01XX01: ['repeytynyt', 'torn']};
function files() {
  const boxes = {v: 1, ...meta, forms: FORMS, pages: {}, unresolved: []}, compare = {v: 1, ...meta, substances: [], strengths: [], pages: {}};
  const place = (list, value) => { const at = list.findIndex(x => JSON.stringify(x) === JSON.stringify(value)); return at > -1 ? at : list.push(value) - 1; };
  for (const [atc, name, form, strength, split, medicine, substances, signature] of ROWS) {
    (boxes.pages[atc] ||= [...PAGES[atc], '', 0, {}, [], []])[5].push([name, form, strength, '0', [], {}, [split, medicine]]);
    (compare.pages[atc] ||= []).push([place(compare.substances, substances), signature ? place(compare.strengths, signature) : -1, UNITS[name] || (/^[\d.]+ (mg|g|mikrog)$/.exec(strength) || ['', ''])[1]]);
  }
  return {'boxes.json': boxes, 'compare.json': compare, 'source.json': {...meta, source_metadata: {register_date: '2026-12-24'}}};
}
const settle = async () => { for (let i = 0; i < 30; i++) await new Promise(resolve => setImmediate(resolve)); };
const id = (name, strength, form = '') => { const r = ROWS.find(x => x[1] === name && x[3] === strength && (!form || FORMS[x[2]][0] === form)); assert.ok(r, name + strength); return [r[0], r[1], r[3], FORMS[r[2]][0]].join('|'); };
const hash = (a, b) => '#' + new URLSearchParams({...(a && {old: a}), ...(b && {new: b})});

async function open({lang = 'en', at = '', data = files()} = {}) {
  const elements = {}, requests = [], focused = [], windowHandlers = {}, map = new Map([['language', lang]]);
  const get = name => elements[name] ||= {id: name, textContent: '', innerHTML: '', hidden: false, value: '', dataset: {}, handlers: {}, addEventListener(type, fn) { (this.handlers[type] ||= []).push(fn); }, setAttribute() {}, focus() { focused.push(name); }, classList: {toggle() {}, add() {}, remove() {}}};
  const document = {title: '', getElementById: get, documentElement: {dataset: {page: 'compare'}, classList: {add() {}, remove() {}, toggle() {}}}, querySelector: () => null, querySelectorAll: () => [], addEventListener() {}};
  const location = {search: '', get hash() { return this.h; }, set hash(v) { this.h = v && !v.startsWith('#') ? '#' + v : v; (windowHandlers.hashchange || []).forEach(fn => fn()); }, h: at};
  const fetch = url => { requests.push(url); return Promise.resolve(data[url] ? {ok: true, json: () => Promise.resolve(structuredClone(data[url]))} : {ok: false, json: () => Promise.reject(Error(url))}); };
  const env = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, clearTimeout, document, fetch, location, navigator: {language: lang}, localStorage: {getItem: k => map.has(k) ? map.get(k) : null, setItem: (k, v) => map.set(k, v)}, window: {addEventListener: (type, fn) => (windowHandlers[type] ||= []).push(fn)}});
  vm.runInContext(['i18n.js', 'lib.js', 'boxes.js', 'compare.js'].map(read).join('\n'), env);
  await settle();
  const fire = async (name, type, event) => { for (const fn of get(name).handlers[type] || []) fn({preventDefault() {}, ...event}); await settle(); };
  const page = {env, get, requests, focused, location, title: () => get('cm-title').textContent, html: () => get('cm').innerHTML, t: vm.runInContext('copy', env)[lang],
    async type(side, value) { await fire('cm', 'input', {target: {id: `cm-${side}-q`, value, dataset: {side}}}); return get(`cm-${side}-found`).innerHTML; },
    async tap(dataset) { const button = {dataset}; await fire('cm', 'click', {target: {closest: s => s === 'button' ? button : null}}); },
    say: async next => { vm.runInContext(`setLanguage('${next}', cmRender)`, env); await settle(); }};
  return page;
}
const text = html => html.replace(/<span class="sr-only"[^>]*>[\s\S]*?<\/span>/g, ' ').replace(/<[^>]+>/g, ' ').replace(/\u00ad/g, '').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
// {key: {band, old, new, pills}} of the rows under the two boxes.
const table = html => Object.fromEntries([...html.matchAll(/<div role="row" class="cm-row( cm-band)?" data-row="(\w+)">([\s\S]*?)<\/div>\s*<\/div>(?=<div role="row"|<\/div>|$)/g)].map(([, band, key, body]) => {
  const cells = body.split('<div role="cell"').slice(1).map(cell => ({text: text(cell.replace(/^[^>]*>/, '').replace(/<small class="cm-what"[^>]*>[^<]*<\/small>/, '')), pill: /cm-pill/.test(cell) ? /stroke-dasharray/.test(cell) ? 'line' : 'plain' : ''}));
  return [key, {band: Boolean(band), old: cells[0].text, new: cells[1].text, pills: cells.map(c => c.pill).join()}];
}));
const both = async (a, b, lang = 'en') => { const page = await open({lang, at: hash(a, b)}); return {page, title: page.title(), html: page.html(), words: text(page.html()), rows: table(page.html())}; };
const ATORVA = id('Atorvastatin ratiopharm', '20 mg'), LIPITOR = id('Lipitor', '20 mg'), MAREVAN = id('Marevan', '3 mg'), FORTE = id('Marevan Forte', '5 mg');

// ---- What the page must never say
const NEVER = {en: /interchangeable|substitut|equivalent|identical|same (medicine|box|tablet|thing)|you can (take|use) (it|the|this)|safe to|no differences?\b(?!, but)|available|in stock/i,
  fi: /vaihtokelpoi|korvaa(?!\b.*ei)|samanlai|sama (lääke|pakkaus|tabletti)|samat pakkaukset|voit (ottaa|käyttää) (uutta|sitä|tätä)|turvalli|saatavilla|varastossa/i};
const allowed = {en: s => s.replace('This does not mean that you can take the new one.', '').replace('This does not show if one can replace the other.', ''), fi: s => s.replace('Se ei tarkoita, että voit käyttää uutta pakkausta.', '').replace('Tämä ei kerro, voiko toisen vaihtaa toiseen.', '')};
test('no pair of boxes, in either language, gets words that sound like permission', async () => {
  for (const lang of ['en', 'fi']) {
    const page = await open({lang});
    for (const a of ROWS) for (const b of ROWS) {
      page.location.hash = hash(id(a[1], a[3], FORMS[a[2]][0]), id(b[1], b[3], FORMS[b[2]][0]));
      const said = allowed[lang](page.title() + ' ' + text(page.html()));
      assert.doesNotMatch(said, NEVER[lang], `${a[1]} ${a[3]} / ${b[1]} ${b[3]}`);
      assert.ok(said.includes(page.t.cmAskFirst), 'the pharmacist is always named');
      assert.doesNotMatch(page.html(), /undefined|NaN|\[object|=\s*<\/|>=</);
    }
  }
});

test('Atorvastatin ratiopharm 20 mg and Lipitor 20 mg: do not split the new tablet', async () => {
  for (const [lang, title, can, not] of [['en', 'Do not split the new tablet', 'Can be split', 'Must not be split Do not crush it either'], ['fi', 'Älä jaa uutta tablettia', 'Voidaan jakaa', 'Ei saa jakaa Älä myöskään murskaa']]) {
    const x = await both(ATORVA, LIPITOR, lang);
    assert.equal(x.title, title);
    assert.deepEqual(x.rows.split, {band: true, old: can, new: not, pills: 'line,plain'});
    assert.deepEqual([x.rows.strength.band, x.rows.strength.old, x.rows.strength.new], [false, '20 mg', '20 mg']);
    // The register names two forms of the ingredient. Both are shown in full, and it is not called another ingredient.
    assert.deepEqual(x.rows.ingredient, {band: false, old: 'Atorvastatin calcium', new: 'Atorvastatin calcium trihydrate', pills: ','});
    assert.ok(x.words.includes(x.page.t.cmWritten) && !x.words.includes(x.page.t.cmIngredientDiffers));
    assert.equal(x.rows.form, undefined, 'the form is a row only when it differs or is not known');
    assert.ok(x.words.includes(lang === 'en' ? 'From Fimea’s register, 24 Dec 2026' : 'Fimean rekisteristä, 24.12.2026'));
  }
  // The other way round nothing tells the visitor that the new tablet can be split now.
  const back = await both(LIPITOR, ATORVA);
  assert.equal(back.title, 'Splitting is different');
});

test('Marevan 3 mg and Marevan Forte 5 mg: the new tablet is stronger, and weaker the other way round', async () => {
  for (const [lang, up, down, name] of [['en', 'The new tablet is stronger', 'The new tablet is weaker', 'Warfarin sodium'], ['fi', 'Uusi tabletti on vahvempi', 'Uusi tabletti on miedompi', 'Varfariini Warfarin sodium']]) {
    const x = await both(MAREVAN, FORTE, lang);
    assert.equal(x.title, up);
    assert.deepEqual(x.rows, {ingredient: {band: false, old: name, new: name, pills: ','}, strength: {band: true, old: '3 mg', new: '5 mg', pills: ','}, split: {band: false, old: lang === 'en' ? 'Can be split' : 'Voidaan jakaa', new: lang === 'en' ? 'Can be split' : 'Voidaan jakaa', pills: ','}});
    assert.equal((await both(FORTE, MAREVAN, lang)).title, down);
  }
});

test('boxes with different ingredients: that is the heading, and the strengths are shown without a verdict', async () => {
  for (const [lang, title] of [['en', 'The active ingredient is different'], ['fi', 'Vaikuttava aine on eri']]) {
    const x = await both(MAREVAN, LIPITOR, lang);
    assert.equal(x.title, title);
    assert.equal(x.rows.ingredient.band, true);
    assert.deepEqual([x.rows.strength.band, x.rows.strength.old, x.rows.strength.new], [false, '3 mg', '20 mg']);
    assert.ok(x.words.includes(x.page.t.cmApart));
    assert.ok(![x.page.t.cmStronger_tablet, x.page.t.cmWeaker_tablet, x.page.t.cmStrengthDiffers].some(s => (x.title + x.words).includes(s)));
    // A second difference is not hidden by the first.
    assert.ok(x.words.includes(x.page.t.cmDoNotSplit));
    // The same number of two ingredients does not look like the same strength.
    assert.ok((await both(id('Combo', '20 mg'), LIPITOR, lang)).words.includes(x.page.t.cmApart));
  }
  assert.equal((await both(id('Torn', '10 mg'), MAREVAN)).title, 'It is not known if the active ingredient is different');
});

test('splitting not known on one side: unknown stays unknown, in a dark band, and on both sides it is plain', async () => {
  for (const [lang, unknown, title] of [['en', 'Not known, ask your pharmacist', 'It is not known if the new tablet can be split'], ['fi', 'Ei tiedossa, kysy apteekista', 'Ei tiedetä, voiko uuden tabletin jakaa']]) {
    const x = await both(MAREVAN, id('Warfarin Unknown', '3 mg'), lang);
    assert.equal(x.title, title);
    assert.equal(x.rows.split.new, unknown); assert.equal(x.rows.split.band, true); assert.equal(x.rows.split.pills, 'line,', 'no picture stands for unknown');
    const two = await both(id('Warfarin Unknown', '3 mg'), id('Warfarin Unknown Two', '3 mg'), lang);
    assert.deepEqual(two.rows.split, {band: false, old: unknown, new: unknown, pills: ','});
    assert.equal(two.title, two.page.t.cmAskTitle);
    assert.ok(two.words.includes(two.page.t.cmSomeUnknown));
  }
  // A new tablet that must not be split says so, whatever is known of the old one.
  assert.equal((await both(id('Warfarin Unknown', '3 mg'), id('Warfarin Line', '3 mg'))).title, 'Do not split the new tablet');
  assert.equal((await both(id('Warfarin Unknown', '3 mg'), MAREVAN)).title, 'It is not known if the old tablet can be split');
});

test('a score line that must not be used, and splitting only for swallowing, are told apart from "can be split"', async () => {
  const line = await both(MAREVAN, id('Warfarin Line', '3 mg'));
  assert.equal(line.title, 'Do not split the new tablet');
  // The register says "nor crushed" of the tablets without a line only.
  assert.ok(!line.words.includes('crush'));
  assert.equal(line.rows.split.new, 'Must not be split There is a line on it, but do not split it');
  const swallow = await both(MAREVAN, id('Warfarin Swallow', '3 mg'));
  assert.equal(swallow.title, 'The new tablet is not meant to be split into doses');
  assert.deepEqual(swallow.rows.split, {band: true, old: 'Can be split', new: 'Only to make swallowing easier', pills: 'line,'});
});

test('nothing in the rows differs: the heading sends to the pharmacist and the text says that it is no permission', async () => {
  for (const [lang, title] of [['en', 'Ask your pharmacist about the new box'], ['fi', 'Kysy uudesta pakkauksesta apteekista']]) {
    const x = await both(MAREVAN, id('Warfarin Twin', '3 mg'), lang);
    assert.equal(x.title, title);
    assert.ok(Object.values(x.rows).every(r => !r.band));
    assert.ok(x.words.includes(x.page.t.cmNoDiff) && !x.words.includes(x.page.t.cmTwice));
    const twice = await both(MAREVAN, MAREVAN, lang);
    assert.equal(twice.title, title);
    assert.ok(twice.words.includes(twice.page.t.cmTwice));
  }
});

test('a combination strength is shown on both sides and never called stronger or weaker', async () => {
  for (const [lang, title] of [['en', 'The strength is different'], ['fi', 'Vahvuus on eri']]) {
    const x = await both(id('Janumet', '50 mg / 850 mg'), id('Janumet', '50 mg / 1000 mg'), lang);
    assert.equal(x.title, title);
    assert.deepEqual([x.rows.strength.band, x.rows.strength.old, x.rows.strength.new], [true, '50 mg / 850 mg', '50 mg / 1000 mg']);
  }
});

test('stronger and weaker need the same ingredient with its salt, one substance, the same form and one amount in the same unit', async () => {
  const title = async (a, b) => (await both(a, b)).title;
  // 5 mg of one salt of perindopril is about 4 mg of the other.
  assert.equal(await title(id('Coversyl', '5 mg'), id('Perindopril Erb', '4 mg')), 'The strength on the box is different');
  assert.equal(await title(id('Combo', '10 mg'), id('Combo', '20 mg')), 'The strength is different');
  assert.equal(await title(MAREVAN, id('Warfarin Depot', '5 mg')), 'The strength is different');
  assert.equal(await title(MAREVAN, id('Warfarin Small', '500 mikrog')), 'The strength is different');
  assert.equal(await title(MAREVAN, id('Warfarin Nothing', '')), 'It is not known if the strength is different');
  // One strength in two units is no difference.
  const micro = await both(FORTE, id('Warfarin Micro', '5000 mikrog'));
  assert.equal(micro.rows.strength.band, false); assert.equal(micro.title, 'Ask your pharmacist about the new box');
});

test('another form is a row of its own and stands before splitting', async () => {
  for (const [lang, title, form] of [['en', 'The form is different', 'Prolonged-release tablet'], ['fi', 'Lääkemuoto on eri', 'Depottabletti']]) {
    const x = await both(FORTE, id('Warfarin Depot', '5 mg'), lang);
    assert.equal(x.title, title);
    assert.deepEqual([x.rows.form.band, x.rows.form.new], [true, form]);
  }
  const unknown = await both(MAREVAN, id('Warfarin Formless', '3 mg'));
  assert.equal(unknown.title, 'It is not known if the form is different');
  assert.deepEqual([unknown.rows.form.band, unknown.rows.form.new], [true, 'Not known, ask your pharmacist']);
});

test('capsules and liquids: no splitting row, except that "must not be split" is never left out', async () => {
  for (const lang of ['en', 'fi']) {
    const liquid = await both(id('Amorion', '50 mg/ml'), id('Amorion', '100 mg/ml'), lang);
    assert.equal(liquid.rows.split, undefined); assert.equal(liquid.title, liquid.page.t.cmStrengthDiffers);
    const ways = await both(id('Amorion', '50 mg/ml'), id('Amorion', '250 mg/5 ml'), lang);
    assert.equal(ways.title, ways.page.t.cmStrengthHalf, 'two ways to write a strength may be one strength');
    const capsules = await both(id('Amoxin', '500 mg'), id('Amorion', '500 mg'), lang);
    assert.deepEqual(capsules.rows.split, {band: true, old: capsules.page.t.cmNoTablet, new: capsules.page.t.cmNotCrush, pills: ','});
    assert.equal(capsules.title, capsules.page.t.cmDoNotCrush);
    assert.equal((await both(id('Amoxin', '500 mg'), id('Amoxin', '500 mg'), lang)).rows.split, undefined);
  }
  assert.equal((await both(id('Amoxin', '250 mg'), id('Amoxin', '500 mg'))).title, 'The new capsule is stronger');
  const tablet = await both(MAREVAN, id('Amoxin', '500 mg'));
  assert.equal(tablet.rows.split.new, 'Not a tablet, ask your pharmacist');
});

test('a wrong or an old address: the box is not shown, and the visitor is asked to choose it again', async () => {
  for (const lang of ['en', 'fi']) {
    const page = await open({lang, at: hash('C10AA05|Lipitor|999 mg|tabletti, kalvopäällysteinen', MAREVAN)});
    assert.equal(page.title(), page.t.cmTitle);
    assert.ok(text(page.html()).includes(page.t.cmGone) && text(page.html()).includes('Marevan'));
    assert.ok(!page.html().includes('999 mg') && Object.keys(table(page.html())).length === 0);
    for (const at of ['#old=%E0%A4%A&new=x', '#old=<img src=x onerror=alert(1)>', '#' + 'x'.repeat(5000), '#old=__proto__|a|b|c&new=constructor|a|b|c']) {
      const bad = await open({lang, at});
      assert.equal(bad.title(), bad.t.cmTitle, at.slice(0, 30)); assert.doesNotMatch(bad.html(), /<img/);
    }
  }
});

test('data that does not load, or is of another build, gives no comparison', async () => {
  for (const lang of ['en', 'fi']) for (const change of [d => delete d['boxes.json'], d => delete d['compare.json'], d => delete d['source.json'], d => { d['compare.json'].generated_at = 'other'; }, d => { d['source.json'].generated_at = 'other'; }, d => { d['compare.json'].pages.B01AA03.pop(); }, d => { d['compare.json'].substances = []; }, d => { delete d['boxes.json'].pages.B01AA03[5][0][6]; }]) {
    const data = files(); change(data);
    const page = await open({lang, at: hash(MAREVAN, FORTE), data});
    assert.equal(page.title(), page.t.cmTitle);
    assert.equal(text(page.html()), page.t.cmDown);
  }
});

test('the visitor chooses each box by name, strength and form, and the strength is never taken from the name', async () => {
  const page = await open();
  const found = await page.type('old', 'marevan');
  assert.match(text(found), /Marevan 3 mg Tablet Marevan Forte 5 mg Tablet/);
  // One hit is not chosen by itself either.
  const one = await page.type('old', 'coversyl');
  assert.match(text(one), /Coversyl 5 mg Tablet/); assert.equal(page.location.hash, '');
  assert.match(text(await page.type('old', 'marevan 5 mg')), /^Marevan Forte 5 mg Tablet$/);
  assert.match(text(await page.type('old', 'varfariini')), /Marevan 3 mg/);
  await page.tap({side: 'old', pick: MAREVAN});
  assert.equal(page.location.hash, hash(MAREVAN)); assert.equal(page.focused.at(-1), 'cm-new-q');
  await page.tap({side: 'new', pick: FORTE});
  assert.equal(page.title(), 'The new tablet is stronger'); assert.equal(page.focused.at(-1), 'cm-title');
  await page.tap({side: 'new', change: '1'});
  assert.equal(page.location.hash, hash(MAREVAN)); assert.equal(page.title(), 'Old box, new box');
  // Every request is one file for every visitor.
  assert.deepEqual([...new Set(page.requests)].sort(), ['boxes.json', 'compare.json', 'source.json']);
});

test('a name that is not there, an empty text, HTML and a very long text', async () => {
  for (const lang of ['en', 'fi']) {
    const page = await open({lang});
    assert.equal(text(await page.type('old', 'zzzzzz')), page.t.cmNone);
    assert.equal(await page.type('old', '   '), '');
    assert.doesNotMatch(await page.type('old', '<img src=x>'), /<img/);
    assert.equal(text(await page.type('old', 'x'.repeat(3000))), page.t.cmNone);
  }
});

test('the box that the home page opened from fills the field of the old box, and nothing is chosen', async () => {
  const page = await open({at: '#' + new URLSearchParams({find: 'Marevan 3 mg'})});
  assert.match(page.html(), /id="cm-old-q"[^>]*value="Marevan 3 mg"/);
  assert.match(page.html(), /data-side="old" data-pick="B01AA03\|Marevan\|3 mg\|tabletti"/);
  assert.equal(page.title(), 'Old box, new box');
});

test('a change of language keeps the two boxes and the typed text', async () => {
  const page = await open({at: hash(MAREVAN, FORTE)});
  await page.say('fi');
  assert.equal(page.title(), 'Uusi tabletti on vahvempi');
  const other = await open();
  await other.type('old', 'lipitor'); await other.say('fi');
  assert.match(other.html(), /value="lipitor"/); assert.ok(other.html().includes('Lipitor'));
});

test('the row says in words that it differs, for a visitor who does not see the band', async () => {
  const {html, page} = await both(MAREVAN, FORTE);
  assert.match(html, new RegExp(`role="rowheader"[^>]*>${page.t.cmStrength}, ${page.t.cmDiffers}<`));
  assert.match(html, new RegExp(`role="rowheader"[^>]*>${page.t.cmIngredient}<`));
});

test('the built data: the two pairs of the issue, and no pair of a medicine is judged across salts', {skip: NOT_BUILT}, async () => {
  const data = Object.fromEntries(['boxes.json', 'compare.json', 'source.json'].map(f => [f, JSON.parse(read(f))]));
  const page = await open({data});
  const film = 'tabletti, kalvopäällysteinen';
  page.location.hash = hash(`C10AA05|Atorvastatin ratiopharm|20 mg|${film}`, `C10AA05|Lipitor|20 mg|${film}`);
  assert.equal(page.title(), 'Do not split the new tablet');
  page.location.hash = hash('B01AA03|Marevan|3 mg|tabletti', 'B01AA03|Marevan Forte|5 mg|tabletti');
  assert.equal(page.title(), 'The new tablet is stronger');
  // Every row of the file has an address of its own.
  assert.equal(vm.runInContext('new Set(cmRows.map(cmId)).size === cmRows.length', page.env), true);
  const judged = vm.runInContext(`cmRows.filter(x => x.form[0].includes('tabletti')).flatMap((x, i, all) => all.filter(y => y.atc === x.atc && y !== x).map(y => [x, y, cmCompare(x, y)])).filter(([, , c]) => ['stronger', 'weaker'].includes(c.strength))`, page.env);
  assert.ok(judged.length > 1000);
  for (const [x, y] of judged) assert.ok(JSON.stringify(x.substances) === JSON.stringify(y.substances) && x.substances.length === 1 && x.substances[0].length === 1 && (x.form[0] === y.form[0] || x.form[1] === y.form[1]), x.name + y.name);
});

test('a strength without a name is not answered with "no box", and what is not found is also said to a screen reader', async () => {
  for (const lang of ['en', 'fi']) {
    const page = await open({lang});
    assert.equal(await page.type('old', '20 mg'), '');
    assert.equal(page.get('cm-old-said').textContent, '');
    await page.type('old', 'zzzz');
    assert.equal(page.get('cm-old-said').textContent, page.t.cmNone);
    await page.type('old', 'marevan');
    assert.equal(page.get('cm-old-said').textContent, page.t.cmCount(2));
  }
});

test('the amounts of a combination are no ratio, and another order of them is not sure', async () => {
  const title = async (a, b, lang) => (await both(a, b, lang)).title;
  for (const [lang, differs, unsure] of [['en', 'The strength is different', 'It is not known if the strength is different'], ['fi', 'Vahvuus on eri', 'Ei tiedetä, onko vahvuus eri']]) {
    assert.equal(await title(id('Combo', '10 mg / 5 mg'), id('Combo', '20 mg / 10 mg'), lang), differs);
    assert.equal(await title(id('Combo', '10 mg / 5 mg'), id('Combo', '5 mg / 10 mg'), lang), differs, 'one maker writes the amounts in one order');
    assert.equal(await title(id('Combo', '10 mg / 5 mg'), id('Combo Turned', '5 mg / 10 mg'), lang), unsure);
    assert.equal(await title(id('Amoxi Vial', '500 mg'), id('Amoxi Vial', '1000 mg'), lang), differs, 'the amount of a vial is not how strong the medicine is');
  }
});

test('what surely differs stands before what is not known', async () => {
  const x = await both(id('Amoxin', '500 mg'), id('Amorion', '50 mg/ml'));
  assert.equal(x.title, 'The form is different');
  assert.ok(x.words.includes('It is not known if the strength is different.'));
  assert.match(x.html, /role="rowheader"[^>]*>Strength, not known if different</);
});

test('a tablet that must not be crushed says so, and an unknown capsule is not known, not different', async () => {
  for (const lang of ['en', 'fi']) {
    const tablet = await both(MAREVAN, LIPITOR, lang);
    assert.ok(tablet.rows.split.new.includes(tablet.page.t.cmNorCrush));
    const back = await both(id('Amorion', '500 mg'), id('Amoxin', '500 mg'), lang);
    assert.equal(back.title, back.page.t.cmSplitHalfOther);
    assert.ok(!back.words.includes(back.page.t.cmNoDiff) && back.html.includes(`${back.page.t.cmSplit}, ${back.page.t.cmHalf}<`));
  }
});

test('a wrong strength or a form word finds the boxes of the name, and the page says that the rest was not found', async () => {
  for (const lang of ['en', 'fi']) {
    const page = await open({lang});
    for (const typed of ['lipitor 15 mg', 'Lipitor tabletti', 'lipitor zzz 20 mg']) {
      const found = await page.type('old', typed);
      assert.equal([...found.matchAll(/data-pick="([^"|]*)\|Lipitor/g)].length, 2, typed);
      assert.ok(text(found).startsWith(page.t.cmPartly(typed.split(' ')[0])), typed);
      assert.ok(page.get('cm-old-said').textContent.startsWith(page.t.cmPartly(typed.split(' ')[0])));
    }
    assert.ok(!text(await page.type('old', 'lipitor 20 mg')).includes(page.t.cmPartly('lipitor')));
    assert.doesNotMatch(await page.type('old', '<b>marevan</b> x'), /<b>marevan/);
  }
});

// Every pair of rows of one medicine: a dark band always has its words, and "no difference" never stands with a band.
test('the built data: no pair of one medicine has a band without words', {skip: NOT_BUILT}, async () => {
  const page = await open({data: Object.fromEntries(['boxes.json', 'compare.json', 'source.json'].map(f => [f, JSON.parse(read(f))]))});
  const [pairs, bad] = vm.runInContext(`(() => {
    const groups = {}, bad = []; let pairs = 0;
    for (const x of cmRows) if (x.medicine >= 0) (groups[x.medicine] ||= []).push(x);
    for (const g of Object.values(groups)) for (const a of g) for (const b of g) {
      const c = cmCompare(a, b), says = cmSays(a, b, c).map(x => x.row), bands = Object.keys(c).filter(k => c[k] && !['same', 'unknown', 'apart'].includes(c[k])); pairs++;
      // The names of one ingredient have a sentence of their own (cmWritten).
      if (bands.some(k => !says.includes(k) && !(k === 'ingredient' && c[k] === 'written')) || says.some(k => !bands.includes(k))) bad.push(cmId(a) + ' > ' + cmId(b));
    }
    return [pairs, bad.slice(0, 5)];
  })()`, page.env);
  assert.ok(pairs > 10000); assert.deepEqual([...bad], []);
});

// What the page must say of a pair, computed here from the files alone and not with the functions of the page.
test('the built data: splitting, certainty and the words for a box of which some packages must not be split are as the files say', {skip: NOT_BUILT}, async () => {
  const data = Object.fromEntries(['boxes.json', 'compare.json', 'source.json'].map(f => [f, JSON.parse(read(f))])), page = await open({data});
  const facts = Object.fromEntries(Object.entries(data['boxes.json'].pages).flatMap(([atc, p]) => p[5].map((r, i) => [[atc, r[0], r[2], data['boxes.json'].forms[r[1]][0]].join('|'), {split: r[6][0], tablet: /tabletti(?!en|a)/.test(data['boxes.json'].forms[r[1]][0]), unit: data['compare.json'].pages[atc][i][2]}])));
  page.env.see = [];
  vm.runInContext(`(() => { const groups = {}; for (const x of cmRows) if (x.medicine >= 0) (groups[x.medicine] ||= []).push(x);
    for (const g of Object.values(groups)) for (const a of g) for (const b of g) { const {title, html} = cmResult(a, b); see.push([cmId(a), cmId(b), title, html]); } })()`, page.env);
  const t = page.t, seen = {never: 0, some: 0, stronger: 0, unsure: 0}, bad = [];
  for (const [a, b, title, html] of page.env.see) {
    const [x, y] = [facts[a], facts[b]], words = title + ' ' + html.slice(0, html.indexOf('class="cm-boxes"')), must = (ok, what) => { if (!ok) bad.push(`${what}: ${a} > ${b}`); };
    const rows = [...html.matchAll(/class="cm-row( cm-band)?" data-row="(\w+)"><span[^>]*>([^<]*)</g)].map(m => ({key: m[2], band: Boolean(m[1]), unsure: m[3].includes(t.cmHalf)}));
    // The new box must not be split, and nothing says that of the old one.
    if ([1, 2].includes(x.split) && x.tablet && [3, 4, 5].includes(y.split)) { seen.never++; must(rows.some(r => r.key === 'split' && r.band) && [t.cmDoNotSplit, t.cmDoNotCrush, t.cmDoNotCrushTablet].some(s => words.includes(s)), 'must not be split'); }
    if (y.split === 6) { seen.some++; must(words.includes(t.cmSomeNewTablet) || words.includes(t.cmSomeNewOther), 'some packages'); must(html.includes(t.cmSomeNot), 'some packages in the row'); }
    if (/stronger|weaker/.test(title)) { seen.stronger++; must(x.unit && x.unit === y.unit, 'unit'); }
    // A difference that is only possible never stands above a sure one. Names of the ingredient that are not known are said first of all.
    const list = rows.filter(r => r.band && r.key !== 'ingredient' && !(r.key === 'split' && [t.cmDoNotSplit, t.cmDoNotCrush, t.cmDoNotCrushTablet, t.cmSwallowNew].some(s => words.includes(s)))), first = list.findIndex(r => r.unsure);
    if (first > -1) { seen.unsure++; must(list.slice(first).every(r => r.unsure), 'order'); }
  }
  assert.ok(Object.values(seen).every(n => n > 100), JSON.stringify(seen)); assert.deepEqual(bad.slice(0, 5), []);
});

test('a box is called stronger only when the register writes both in one unit, also when the page of the medicine shows one spelling', async () => {
  assert.equal((await both(MAREVAN, FORTE)).title, 'The new tablet is stronger');
  for (const [a, b] of [[MAREVAN, id('Warfarin Gram', '5 mg')], [id('Warfarin Gram', '5 mg'), MAREVAN]]) assert.equal((await both(a, b)).title, 'The strength is different');
});

test('a box of which some packages must not be split says so above the rows, also when nothing differs', async () => {
  const some = id('Warfarin Some', '3 mg'), above = x => x.html.slice(0, x.html.indexOf('class="cm-boxes"'));
  for (const [lang, words] of [['en', 'In some packages the new tablet must not be split'], ['fi', 'Joissakin pakkauksissa uutta tablettia ei saa jakaa']]) {
    assert.equal((await both(MAREVAN, some, lang)).title, words);
    const twice = await both(some, some, lang);
    assert.ok(above(twice).indexOf(words) < above(twice).indexOf(twice.page.t.cmNoDiff.slice(0, 20)) && above(twice).includes(words));
  }
});

test('the Finnish page shows every active substance of the register, in the order of the amounts', async () => {
  const x = await both(id('Janumet', '50 mg / 850 mg'), id('Janumet', '50 mg / 1000 mg'), 'fi');
  assert.equal(x.rows.ingredient.old, 'Sitagliptin + Metformin hydrochloride');
  assert.match(x.html, /<span lang="en">Sitagliptin \+ Metformin hydrochloride<\/span>/);
  assert.equal((await both(MAREVAN, FORTE, 'fi')).rows.ingredient.new, 'Varfariini Warfarin sodium');
});

// ---- One medicine that the register writes in two ways, often two salts
const order = html => [...html.matchAll(/data-row="(\w+)"/g)].map(m => m[1]);
const bands = html => [...html.matchAll(/cm-band" data-row="(\w+)"/g)].map(m => m[1]);
test('one medicine that is written in two ways: the first dark band is what the heading names, and the names stand lower down and plain', async () => {
  for (const [lang, title] of [['en', 'Do not split the new tablet'], ['fi', 'Älä jaa uutta tablettia']]) {
    const x = await both(ATORVA, LIPITOR, lang), t = x.page.t;
    assert.equal(x.title, title);
    assert.deepEqual(bands(x.html), ['split']);
    assert.deepEqual(order(x.html), ['strength', 'split', 'ingredient']);
    assert.deepEqual(x.rows.ingredient, {band: false, old: 'Atorvastatin calcium', new: 'Atorvastatin calcium trihydrate', pills: ','});
    // The sentence about the strength stays, under the boxes and not over them. A visitor who does not see the page hears that the names differ.
    assert.ok(x.words.indexOf(t.cmWritten) > x.words.indexOf('Atorvastatin calcium trihydrate'));
    assert.equal(x.words.split(t.cmWritten).length, 2);
    assert.match(x.html, new RegExp(`role="rowheader"[^>]*>${t.cmIngredient}, ${t.cmWrittenRow}<`));
    assert.ok(!x.words.includes(t.cmNoDiff) && x.words.includes(t.cmAskFirst));
  }
  // Another strength: that is the heading and the first band, and no box is called stronger.
  const other = await both(ATORVA, id('Lipitor', '40 mg'));
  assert.equal(other.title, 'The strength on the box is different');
  assert.deepEqual(bands(other.html), ['strength', 'split']);
  // The strength is not sure and the form surely differs: the form is the heading, so its band is the first one.
  const drops = await both(ATORVA, id('Atorva Drops', '4 mg/ml'));
  assert.equal(drops.title, 'The form is different');
  assert.equal(bands(drops.html)[0], 'form'); assert.equal(order(drops.html).at(-1), 'ingredient');
});

test('when the names are the only difference, they are the heading and the dark band', async () => {
  for (const [lang, title] of [['en', 'The name of the active ingredient is different'], ['fi', 'Vaikuttavan aineen nimi on eri']]) {
    const x = await both(ATORVA, id('Torvast', '20 mg'), lang), t = x.page.t;
    assert.equal(x.title, title);
    assert.deepEqual(bands(x.html), ['ingredient']); assert.equal(order(x.html)[0], 'ingredient');
    assert.ok(x.words.includes(t.cmWritten) && !x.words.includes(t.cmNoDiff));
  }
});

test('two different ingredients keep their heading and their dark band at the top', async () => {
  for (const lang of ['en', 'fi']) {
    const x = await both(ATORVA, MAREVAN, lang);
    assert.equal(x.title, x.page.t.cmIngredientDiffers);
    assert.equal(bands(x.html)[0], 'ingredient'); assert.equal(order(x.html)[0], 'ingredient');
    assert.ok(!x.words.includes(x.page.t.cmWritten));
  }
});

test('the built data: every pair that is written in two ways names a difference, bands it first and calls no box stronger', {skip: NOT_BUILT}, async () => {
  const page = await open({data: Object.fromEntries(['boxes.json', 'compare.json', 'source.json'].map(f => [f, JSON.parse(read(f))]))});
  const [pairs, alone, bad] = vm.runInContext(`(() => {
    const groups = {}, bad = []; let pairs = 0, alone = 0;
    for (const x of cmRows) if (x.medicine >= 0) (groups[x.medicine] ||= []).push(x);
    for (const g of Object.values(groups)) for (const a of g) for (const b of g) {
      const c = cmCompare(a, b); if (c.ingredient !== 'written') continue;
      if (a.substances.some(x => b.substances.some(y => [...x].sort().join() === [...y].sort().join()))) bad.push('shared name ' + cmId(a) + ' > ' + cmId(b));
      const says = cmSays(a, b, c), {title, html} = cmResult(a, b), rows = [...html.matchAll(/class="cm-row( cm-band)?" data-row="(\\w+)"/g)], first = rows.find(r => r[1]); pairs++;
      const only = says[0].row === 'ingredient'; alone += only;
      // The names stand behind only a difference that is sure.
      const sure = Object.entries(c).some(([k, v]) => k !== 'ingredient' && v && !['same', 'unknown', 'apart', 'half', 'unsure'].includes(v)) || says.some(s => s.row === 'split' && !s.unknown);
      if (only === sure) bad.push('order ' + cmId(a) + ' > ' + cmId(b));
      const fits = first && first[2] === says[0].row && title === says[0].text && rows[only ? 0 : rows.length - 1][2] === 'ingredient' && Boolean(rows.find(r => r[2] === 'ingredient')[1]) === only;
      if (!fits || ['stronger', 'weaker'].includes(c.strength) || html.split(copy[language].cmWritten).length !== 2 || html.includes(copy[language].cmNoDiff)) bad.push(cmId(a) + ' > ' + cmId(b));
    }
    return [pairs, alone, bad.slice(0, 5)];
  })()`, page.env);
  assert.ok(pairs > 1000 && alone > 100); assert.deepEqual([...bad], []);
});

test('an address with the other spelling of a form finds its box, and never a box of another form', async () => {
  const data = files();
  // Two Finnish spellings of one form: the page of the medicine has the first one, another page the second.
  data['boxes.json'].forms[1] = ['tabletti', 'Tablet']; data['boxes.json'].forms.push(['tabletit', 'Tablet']);
  const page = await open({data, at: hash('B01AA03|Marevan|3 mg|tabletit', FORTE)});
  assert.equal(page.title(), 'The new tablet is stronger');
  const other = await open({at: hash('B01AA03|Marevan|3 mg|depottabletti', FORTE)});
  assert.equal(other.title(), other.t.cmTitle); assert.ok(text(other.html()).includes(other.t.cmGone));
});

test('the text on two names of an ingredient never says that they are one or only spelling', async () => {
  for (const [lang, never] of [['en', /two ways|spelling|same/i], ['fi', /kahdella tavalla|kirjoitusasu|sama/i]]) {
    const x = await both(ATORVA, id('Torvast', '20 mg'), lang), t = x.page.t;
    for (const s of [t.cmWritten, t.cmWrittenTitle, t.cmWrittenRow]) assert.doesNotMatch(s, never);
  }
});

test('another number of active ingredients is the heading and the first dark band', async () => {
  for (const [lang, title] of [['en', 'The register lists a different number of active ingredients'], ['fi', 'Rekisterissä on eri määrä vaikuttavia aineita']]) {
    const x = await both(id('Combo', '10 mg'), id('Combo Three', '10 mg'), lang);
    assert.equal(x.title, title);
    assert.equal(order(x.html)[0], 'ingredient'); assert.equal(bands(x.html)[0], 'ingredient');
    assert.ok(!x.words.includes(x.page.t.cmNoDiff));
  }
});

test('a tablet beside a capsule or a liquid: each dark splitting band has its words, and "not a tablet" alone is no band', async () => {
  const title = async (a, b) => { const x = await both(a, b); return [x.rows.split.band, x.words.includes('Splitting is different.'), x.title]; };
  assert.deepEqual(await title(id('Amorion', '500 mg'), id('Amoxi Tablet', '500 mg')), [true, true, 'The form is different']);
  assert.deepEqual(await title(id('Amoxin', '500 mg'), id('Amoxi Tablet', '500 mg')), [false, false, 'The form is different']);
  assert.deepEqual(await title(id('Amoxi Tablet', '500 mg'), id('Amorion', '50 mg/ml')), [false, false, 'The form is different']);
});

test('one package of several that must not be split is said, and the splitting stays not known', async () => {
  for (const lang of ['en', 'fi']) {
    const x = await both(id('Amoxi Tablet', '500 mg'), id('Amoxi Some', '500 mg'), lang), t = x.page.t;
    assert.equal(x.title, t.cmSomeNewTablet);
    assert.equal(x.rows.split.new, `${t.cmUnknown} ${t.cmSomeNot}`); assert.equal(x.rows.split.pills, 'line,');
  }
});

test('the title of the browser tab says what the page shows', async () => {
  const page = await open({at: hash(MAREVAN, FORTE)}), tab = () => vm.runInContext('document.title', page.env);
  assert.equal(tab(), 'The new tablet is stronger: Marevan, Marevan Forte | Shortage Radar');
  await page.tap({side: 'new', change: '1'});
  assert.equal(tab(), page.t.title_compare);
  await page.tap({side: 'new', pick: FORTE}); await page.say('fi');
  assert.equal(tab(), 'Uusi tabletti on vahvempi: Marevan, Marevan Forte | Saatavuustutka');
});

test('two names of the ingredient are a sure difference: they are the heading and the first dark band before what is not known', async () => {
  for (const [lang, title] of [['en', 'The name of the active ingredient is different'], ['fi', 'Vaikuttavan aineen nimi on eri']]) {
    // [the new box, what is not known: its rows keep their dark bands and their sentences, after the names]
    for (const [box, unknown, says] of [[id('Atorva Bare', ''), ['strength', 'split'], ['cmStrengthHalf', 'cmSplitHalfNew']], [id('Atorva Formless', '20 mg'), ['form', 'split'], ['cmFormHalf', 'cmSplitHalfOther']], [id('Atorva Some', '20 mg'), ['split'], ['cmSomeNewTablet', 'cmSomeNot']]]) {
      const x = await both(ATORVA, box, lang), t = x.page.t;
      assert.equal(x.title, title, box);
      assert.deepEqual(bands(x.html), ['ingredient', ...unknown], box); assert.equal(order(x.html)[0], 'ingredient');
      for (const key of says) assert.ok(x.words.includes(t[key]), box + key);
      assert.ok(x.words.includes(t.cmWritten) && !x.words.includes(t.cmNoDiff));
      // A box whose form is not known is not called "not a tablet".
      if (unknown[0] === 'form') assert.equal(x.rows.split.new, t.cmUnknown);
    }
  }
});

test('a box with several names of its ingredient, one of them also of the other box: it is not known if the names differ', async () => {
  const mixed = id('Atorva Mixed', '20 mg'), more = id('Atorva Mixed', '40 mg');
  for (const lang of ['en', 'fi']) {
    // [the pair, the heading, the dark bands from the top]
    for (const [a, b, title, rows] of [[ATORVA, mixed, 'cmSomeNewTablet', ['split', 'ingredient']], [ATORVA, more, 'cmStrengthWritten', ['strength', 'ingredient']], [mixed, mixed, 'cmIngredientHalf', ['ingredient']]]) {
      const x = await both(a, b, lang), t = x.page.t;
      assert.equal(x.title, t[title], a + b);
      assert.deepEqual(bands(x.html), rows, a + b);
      assert.ok(!x.words.includes(t.cmWritten) && !x.words.includes(t.cmWrittenTitle) && (x.title + x.words).includes(t.cmIngredientHalf), a + b);
    }
  }
});

test('a tablet of a form without a kind is never called "not a tablet"', async () => {
  const data = files();
  data['boxes.json'].forms[1] = ['dispergoituvat tabletit annostelulaitteeseen', 'Dispersible tablets for dose dispenser'];
  const page = await open({data, at: hash('B01AA03|Marevan|3 mg|dispergoituvat tabletit annostelulaitteeseen', FORTE)});
  assert.ok(!text(page.html()).includes(page.t.cmNoTablet));
});
