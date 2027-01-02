// The search with everyday words on the home page: site/patient.js with a small words.json (scripts/word_groups.py).
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const BUILD = '2026-12-23T06:00:00Z';
// Without a build the tests of the built file are skipped, except where REQUIRE_BUILD is set (the CI job that builds the site).
const NOT_BUILT = !process.env.REQUIRE_BUILD && !fs.existsSync('site/words.json');
const plain = value => JSON.parse(JSON.stringify(value));
// A medicine can leave the market on any day, and the build then leaves it out, and a group without medicines too. So the tests of the built file read what a word means from all the hand-written groups, and ask
// for a medicine only where the file has it. That a group has each medicine with a package that counts is tested against the medicine pages and the register (tests/test_word_groups.py).
const SOURCE = JSON.parse(fs.readFileSync('data/word-groups.json', 'utf8')).groups, KNOWN = JSON.parse(fs.readFileSync('data/word-groups-known.json', 'utf8'));
// The built words with every hand-written group. One without medicines has no rows, which the pages do not accept in a file (wordValid): only for the functions that find a group.
function allWords() {
  const built = JSON.parse(read('words.json'));
  return {...built, groups: SOURCE.map(g => built.groups.find(x => x.id === g.id) || {id: g.id, fi: g.fi.title, en: g.en.title, fi_words: g.fi.words, en_words: g.en.words, rows: []})};
}
// Does the built file have a medicine in a group? One that it does not have must still be written for the group by hand, so a code that is taken out of a group is noticed.
function carries(built, id, code) {
  const there = Boolean(built.groups.find(g => g.id === id)?.rows.some(i => built.medicines[i][0] === code)), source = SOURCE.find(g => g.id === id), begins = codes => (codes || []).some(c => code.startsWith(c));
  assert.ok(there || (source.kind ? begins(source.codes) && !begins(source.not) : KNOWN[id]?.[code]?.length), `${code} is not a medicine of ${id}`);
  return there;
}
const rows = [['C07AB07', 'bisoprololi', 'Bisoprolol', '', 0, 7, 45], ['C09AA02', 'enalapriili', 'Enalapril', '', 0, 6, 29], ['C08CA01', 'amlodipiini', 'Amlodipine', '', 0, 0, 60],
  ['N05CJ01', 'daridoreksantti', 'Daridorexant', 'QUVIVIQ', 0, 1, 3], ['R01AX06', 'mupirosiini', 'mupirosiini', '', 1, 0, 1], ['C01BD01', 'amiodaroni', 'Amiodarone', '', 0, 0, 3]];
// `limits` as the build writes it: how many products and packages each entry of `names` has (limits_of in scripts/word_groups.py).
const limited = file => ({...file, limits: Object.fromEntries(Object.entries(file.names || {}).map(([i, parts]) => [i, [0, 1, 2].map(k => ((parts || [])[k] || []).length)]))});
const doc = (more = {}) => limited({v: 2, not_names: ['syöpä', 'syöpälääke'], names: {}, snapshot_date: '2026-12-23', generated_at: BUILD, medicines: rows, groups: [
  {id: 'blood-pressure', fi: 'Verenpainelääkkeet', en: 'Blood pressure medicines', fi_words: ['verenpaine', 'verenpainelääke', 'sydän'], en_words: ['blood pressure', 'heart'], rows: [2, 1, 0]},
  {id: 'sleep', fi: 'Unilääkkeet', en: 'Sleep medicines', fi_words: ['uni', 'unilääke', 'unettomuus', 'unettomuuteen'], en_words: ['sleeping pill', "can't sleep"], rows: [3]},
  {id: 'nose', fi: 'Lääkkeet tukkoiseen nenään', en: 'Blocked nose medicines', fi_words: ['nuha'], en_words: ['cold'], rows: [4]},
  {id: 'rhythm', fi: 'Lääkkeet sydämen rytmihäiriöihin', en: 'Medicines for an uneven heartbeat', fi_words: ['sydän'], en_words: ['heart'], rows: [5]}], ...more});
const listed = {NordicArticleNumber: '100001', name: 'Coldrex', strength: '500 mg', substances: 'Paracetamol', atc: 'N02BE51', UnavailableFrom: '2026-11-01', EndingDate: '2027-02-01', Valid: 'Kyllä'};
const names = {names: ['Burana|400 mg', 'Coldrex|500 mg'], substances: ['Ibuprofen']};

function page(files, lang = 'en') {
  const elements = {}, get = id => elements[id] ||= {textContent: '', innerHTML: '', hidden: true, value: '', dataset: {}, addEventListener() {}, setAttribute() {}, insertAdjacentHTML(where, html) { this.innerHTML = html + this.innerHTML; }};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {remove() {}}}, querySelector: () => ({}), querySelectorAll: () => []};
  const env = vm.createContext({Intl, Date, URLSearchParams, URL, setTimeout, clearTimeout, document, matchMedia: () => ({matches: false}), navigator: {language: lang}, localStorage: {getItem: () => lang, setItem() {}}, location: {search: ''},
    fetch: url => url in files ? Promise.resolve({ok: true, json: () => Promise.resolve(structuredClone(files[url]))}) : Promise.reject(Error(url))});
  vm.runInContext(read('i18n.js') + '\n' + read('lib.js') + '\n' + read('words.js') + '\n' + read('boxes.js') + '\n' + read('patient.js'), env);
  return [env, get];
}
async function search(text, {words = doc(), lang = 'en', current = [listed]} = {}) {
  const [env, get] = page(Object.assign({'names.json': names}, words && {'words.json': words}), lang);
  env.given = {generated_at: BUILD, rows: current};
  vm.runInContext("currentBuild = given; currentRows = relevant(given.rows); pastRows = []; snapshotDate = '2026-12-23';", env);
  env.text = text;
  vm.runInContext('readQuery(text, true)', env);
  for (let i = 0; i < 20; i++) await new Promise(resolve => setImmediate(resolve));
  return answerOf(get);
}
// The message for an emergency and the line under it stand above the answer, each in its own element.
const answerOf = get => get('urgent').innerHTML + get('urgent-note').innerHTML + get('pt-results').innerHTML;
const [env] = page({}), given = doc();
const found = (text, words = given) => { env.text = text; env.words = words; return plain(vm.runInContext('wordGroups(text, words).map(g => g.id)', env)); };
const near = (text, words = given) => { env.text = text; env.words = words; return plain(vm.runInContext('nearGroups(text, words).groups.map(g => g.id)', env)); };

const foundIn = (lang, text, words = given) => { vm.runInContext(`language = '${lang}'`, env); try { return found(text, words); } finally { vm.runInContext("language = 'en'", env); } };

test('a word finds its group as people write it', () => {
  for (const text of ['verenpaine', 'Verenpaine ', 'VERENPAINE', 'verenpainelääke', 'verenpainelaake', 'verenpainelääkkeet', 'verenpainelääkkeitä', 'verenpainelääkitys', 'verenpaine lääke', 'verenpaineeseen',
    'verenpainetta', 'blood pressure', 'blood-pressure', 'blood pressure medicine', 'blood pressure tablets', 'Blood pressure medicines', 'medicine for blood pressure', 'lääke verenpaineeseen', 'lääkkeet verenpaineeseen']) assert.deepEqual(found(text), ['blood-pressure'], text);
  for (const text of ['uni', 'unilääkkeen', 'unettomuuteen', 'sleeping pills', "can't sleep", 'can’t sleep', 'cant sleep']) assert.deepEqual(found(text), ['sleep'], text);
});

test('a longer or another word is not taken for a word of a group', () => {
  for (const text of ['', 'u', 'unimedic', 'coldrex', 'coldycin', 'nuhasuihke', 'verenpainemittari', 'matala verenpaine', 'keuhkoverenpaine', 'blood', 'pill', 'lääke', 'medicine', 'tabletti', 'unia']) assert.deepEqual(found(text), [], text);
  // "lääke" only in its own forms: a poisoning or an overdose is not a question about sleep.
  for (const text of ['unilääkemyrkytys', 'unilääkeyliannostus', 'unilääkeriippuvuus', 'verenpainelääkemittari']) assert.deepEqual([...found(text), ...near(text)], [], text);
  // A treatment with the medicine is the same question.
  for (const text of ['unilääkehoito', 'unilääkehoidon', 'unilääkehoitoon', 'uni lääkehoito', 'unilääkehoidolta', 'unilääkehoidoksi', 'unilääkehoitona', 'unilääkehoidoissa', 'unilääkehoitoni', 'unilääkitys', 'unilääkityksen', 'unilääkityksellä', 'unilääkitykseni', 'unilääkityksiin']) assert.deepEqual(found(text), ['sleep'], text);
  for (const text of ['unilääkehoitovirhe', 'unilääkehoitaja', 'unilääkitysvirhe']) assert.deepEqual([...found(text), ...near(text)], [], text);
  for (const text of ['unilääkettä', 'unilääkkeiden', 'unilääkkeitä', 'unilääkkeellä', 'unilääkkeeni', 'unilääket', 'unilääkeitä']) assert.deepEqual(found(text), ['sleep'], text);
});

test('a word that means another thing in the other language follows the language of the page', () => {
  const words = doc();
  words.groups[0].en_words.push('angina'); words.groups[0].fi_words.push('angina'); words.groups[2].fi_words.push('angina');
  assert.deepEqual(foundIn('en', 'angina', words), ['blood-pressure']);
  assert.deepEqual(foundIn('fi', 'angina', words), ['blood-pressure', 'nose']);
  for (const lang of ['fi', 'en']) assert.deepEqual([foundIn(lang, 'nuha', words), foundIn(lang, 'heart', words)], [['nose'], ['blood-pressure', 'rhythm']]);
});

test('no similar names are offered for a word that the site has no answer for', async () => {
  const like = {names: ['Syöpex|5 mg'], substances: []}, current = [{...listed, name: 'Syöpex'}];
  const [env, get] = page({'names.json': like, 'words.json': doc()});
  env.given = {generated_at: BUILD, rows: current};
  vm.runInContext("currentBuild = given; currentRows = relevant(given.rows); pastRows = []; snapshotDate = '2026-12-23';", env);
  const type = async text => { env.text = text; vm.runInContext('readQuery(text, true)', env); for (let i = 0; i < 20; i++) await new Promise(resolve => setImmediate(resolve)); return get('pt-results').innerHTML; };
  assert.match(await type('syöpix'), /Did you mean.*Syöpex/);
  for (const text of ['syöpä', 'Syöpä ', 'syöpään', 'syöpälääkkeet']) { const html = await type(text); assert.match(html, /We did not find this name/, text); assert.doesNotMatch(html, /Syöpex|Did you mean/, text); }
});

test('a name in the register that only has the word for an illness in it is no answer, and a name on the list is', async () => {
  const like = {names: [], substances: ['Feline leukemia virus, inactivated']}, words = doc({not_names: ['leukemia', 'leukaemia']});
  const type = async (text, current) => {
    const [env, get] = page({'names.json': like, 'words.json': words});
    env.given = {generated_at: BUILD, rows: current};
    vm.runInContext("currentBuild = given; currentRows = relevant(given.rows); pastRows = []; snapshotDate = '2026-12-23';", env);
    // The files are loaded with the first text.
    for (env.text of ['coldrex', text]) { vm.runInContext('readQuery(text, true)', env); for (let i = 0; i < 20; i++) await new Promise(resolve => setImmediate(resolve)); }
    return get('pt-results').innerHTML;
  };
  assert.match(await type('leukemia', [listed]), /We did not find this name/);
  assert.doesNotMatch(await type('leukemia', [listed]), /Feline/);
  // The whole name still finds it.
  assert.match(await type('feline leukemia', [listed]), /Feline leukemia virus/);
  const notice = {...listed, name: 'Leukemia Test', NordicArticleNumber: '100003'};
  const html = await type('leukemia', [notice]);
  assert.match(html, /Leukemia Test/);
  assert.doesNotMatch(html, /Feline/);
});

test('a medicine that is called just what was typed is in view, and so is a name that a notice may be about', async () => {
  const words = doc();
  words.groups[1].fi_words.push('kihomato');
  const kihomato = {...listed, name: 'Kihomato', strength: '', NordicArticleNumber: '100002'}, one = await search('Kihomato', {words, current: [kihomato]});
  assert.match(one, /Sleep medicines.*<details class="rs-more pt-named" open><summary>1 medicine name matches this word\. It is on the shortage list\./);
  assert.match(await search('cold'), /<details class="rs-more pt-named"><summary>/);
  const unsure = await search('Kihomato', {words, current: [{...listed, unresolved_search: [{name: 'Kihomato', strength: ''}]}]});
  assert.match(unsure, /^<article class="pt-card pt-notfound"><p class="pt-state">We could not confirm whether the reported shortage matches this name\..*Sleep medicines/);
});

test('a word of several groups gives a choice, and each title opens its own group', async () => {
  assert.deepEqual(found('heart'), ['blood-pressure', 'rhythm']);
  const html = await search('heart');
  assert.match(html, /Which medicines do you mean\?/);
  assert.match(html, /data-pt-query="Blood pressure medicines"/);
  assert.match(html, /data-pt-query="Medicines for an uneven heartbeat"/);
  assert.doesNotMatch(html, /pt-group/);
  for (const g of doc().groups) for (const title of [g.fi, g.en]) assert.deepEqual(found(title), [g.id], title);
});

test('the medicines with most packages on the list come first, and the others are under a fold', async () => {
  const html = await search('blood pressure'), at = text => html.indexOf(text);
  assert.match(html, /2 of 3 have a package on Fimea’s shortage list now\./);
  assert.ok(at('Bisoprolol') < at('Enalapril') && at('Enalapril') < at('The other medicine') && at('The other medicine') < at('Amlodipine'));
  assert.match(html, /<a class="rs-name" href="substance\.html\?atc=C07AB07"><span>Bisoprolol<\/span><\/a><span class="rs-val">7 of 45<\/span>/);
  assert.match(html, /0 of 60/);
});

test('every group says that it shows neither stock nor what can replace what', async () => {
  for (const [text, lang, note] of [['blood pressure', 'en', /This does not show if the pharmacy has it, or if one medicine can replace another\. Ask your pharmacy\./], ['nuha', 'fi', /Tämä ei kerro, onko lääkettä apteekissa tai voiko lääkkeen vaihtaa toiseen\. Kysy apteekista\./]]) {
    const html = await search(text, {lang});
    assert.match(html, note);
    assert.match(html, lang === 'fi' ? /Puuttuuko lääkkeesi\? Hae sen nimellä\./ : /Is your medicine missing\? Search by its name\./);
    assert.doesNotMatch(html, /\bavailable\b|saatavilla/i);
  }
});

test('more than seven rows are cut to six and "Show all"', async () => {
  const many = Array.from({length: 9}, (_, i) => [`C07AB0${i}`, `aine ${i}`, `Substance ${i}`, '', 0, 9 - i, 20]), words = doc();
  const html = n => search('blood pressure', {words: {...words, medicines: many, groups: [{...words.groups[0], rows: many.slice(0, n).map((_, i) => i)}]}});
  const all = await html(9), seven = await html(7);
  assert.match(all, /Substance 5<.*<summary>Show all 9<\/summary>.*Substance 6</);
  assert.match(all, /All 9 have a package/);
  assert.doesNotMatch(seven, /<summary>/);
});

test('a group with nothing on the list says so and shows its medicines', async () => {
  const html = await search('cold', {current: []});
  assert.match(html, /This medicine has no package on Fimea’s shortage list now\./);
  assert.match(html, /<span lang="fi">Mupirosiini<\/span>/);
});

test('a medicine whose name begins with the word stays, under a fold', async () => {
  const html = await search('cold');
  assert.match(html, /Blocked nose medicines.*<details class="rs-more pt-named"><summary>1 medicine name matches this word\. It is on the shortage list\.<\/summary>.*Coldrex.*<\/details><p class="pt-source">/);
  assert.equal(html.split('pt-source').length, 2);
  assert.match(await search('cold', {current: []}), /<summary>1 medicine name matches this word\.<\/summary>/);
  assert.doesNotMatch(await search('coldrex'), /pt-group|pt-named/);
});

test('a word that is not finished or mistyped is offered', async () => {
  assert.deepEqual(near('verenpain'), ['blood-pressure']);
  assert.deepEqual(near('verenpiane'), ['blood-pressure']);
  assert.deepEqual(near('unettomu'), ['sleep']);
  assert.deepEqual(near('haert'), ['blood-pressure', 'rhythm']);
  assert.deepEqual(near('sleping pills'), ['sleep']);
  assert.deepEqual(near('blood presure'), ['blood-pressure']);
  for (const text of ['ver', 'unet', 'medi', 'bleeding', 'zzzzzz']) assert.deepEqual(near(text), [], text);
  assert.match(await search('verenpain', {lang: 'fi'}), /Tarkoititko:.*data-pt-query="Verenpainelääkkeet"/);
});

test('without the words, or with words of another build, the search answers names only', async () => {
  for (const words of [null, doc({generated_at: 'another'}), doc({v: 1}), doc({not_names: undefined}), doc({medicines: rows.map((m, i) => i ? m : [...m.slice(0, 5), 5, 3])})]) {
    assert.match(await search('blood pressure', {words}), /Search by illness does not work now\..*We did not find this name/);
    assert.match(await search('coldrex', {words}), /Search by illness does not work now\..*Coldrex/);
  }
  assert.doesNotMatch(await search('coldrex'), /Search by illness/);
  assert.doesNotMatch(await search('zzzzzz'), /Search by illness/);
});

test('words without the products that count, or with products that cannot be read, are not used', async () => {
  const faults = [undefined, null, [], 'x', {99: [['Zyban'], []]}, {x: [['Zyban'], []]}, {0: []}, {0: [[]]}, {0: [[], []]}, {0: ['Zyban', []]}, {0: [[1], []]}, {0: [[''], []]}, {0: [[], [], [], []]}, {0: null}];
  for (const names of faults) assert.match(await search('blood pressure', {words: doc({names})}), /Search by illness does not work now\./, JSON.stringify(names));
  for (const names of [{}, {0: [['Zyban'], []]}, {0: [[], ['Zyban']]}, {0: [[], [], ['100001']]}]) assert.match(await search('blood pressure', {words: doc({names})}), /Blood pressure medicines/, JSON.stringify(names));
});

test('words in which a needed limit is missing are not used', async () => {
  const words = doc({names: {0: [['Zyban'], []], 1: [[], ['Zyban'], ['100001', '100002']]}}), {limits, ...without} = words;
  assert.match(await search('blood pressure', {words}), /Blood pressure medicines/);
  for (const names of [{}, {0: words.names[0]}, {1: words.names[1]}, {...words.names, 1: [[], ['Zyban']]}, {...words.names, 1: [[], ['Zyban'], ['100001']]}, {...words.names, 1: [[], [], ['100001', '100002']]}, {...words.names, 2: [['Zyban'], []]}]) {
    assert.match(await search('blood pressure', {words: {...words, names}}), /Search by illness does not work now\./, JSON.stringify(names));
  }
  // Without the count nobody can tell what is missing.
  for (const file of [without, ...[null, [], {}, 'x', {0: 1, 1: 3}].map(x => ({...words, limits: x}))]) assert.match(await search('blood pressure', {words: file}), /Search by illness does not work now\./, JSON.stringify(file.limits));
});

test('the built words without their limits put no medicine on the shortage list', {skip: NOT_BUILT}, async () => {
  const built = {...JSON.parse(read('words.json')), generated_at: BUILD}, left = {...LIST[0], NordicArticleNumber: '087733', name: 'Alluzience', strength: '200 Speywood-yksikköä/ml', atc: 'M03AX01', substances: 'Clostridium botulinum toxin type A haemagglutinin complex'};
  const shown = async words => (await listFor('?q=migraine', {words, list: [left]})).vnrs;
  assert.deepEqual([await shown(built), await shown({...built, names: {}})], [[], []]);
});

test('the built words are valid, and are not without the products that count', {skip: NOT_BUILT}, () => {
  env.words = JSON.parse(read('words.json'));
  assert.ok(Object.keys(env.words.names).length > 50);
  assert.deepEqual(plain(vm.runInContext('[wordValid(words), wordValid({...words, names: undefined}), wordValid({...words, names: {}})]', env)), [true, false, false]);
});

test('words that did not load are asked for again at the next search', async () => {
  const [env, get] = page({'names.json': names}), load = vm.runInContext('fetch', env);
  let asked = 0;
  env.fetch = url => url === 'words.json' ? ++asked === 1 ? Promise.reject(Error(url)) : Promise.resolve({ok: true, json: () => Promise.resolve(doc())}) : load(url);
  env.given = {generated_at: BUILD, rows: [listed]};
  vm.runInContext("currentBuild = given; currentRows = relevant(given.rows); pastRows = []; snapshotDate = '2026-12-23';", env);
  const type = async () => { vm.runInContext("readQuery('blood pressure', true)", env); for (let i = 0; i < 20; i++) await new Promise(resolve => setImmediate(resolve)); return get('pt-results').innerHTML; };
  assert.match(await type(), /Search by illness does not work now/);
  assert.match(await type(), /<h2 id="pt-group-title">Blood pressure medicines/);
  await type();
  assert.equal(asked, 2);
});

test('the near groups leave at least three near names', () => {
  env.names = ['a', 'b', 'c', 'd', 'e'];
  env.many = {begins: false, groups: [1, 2, 3, 4].map(i => ({fi: `${i}`, en: `${i}`}))};
  assert.deepEqual(plain(vm.runInContext('suggestedLabels(names, many)', env)), ['a', 'b', 'c', '1', '2', '3', '4']);
  assert.deepEqual(plain(vm.runInContext('suggestedLabels(names, {begins: true, groups: []})', env)), ['a', 'b', 'c', 'd', 'e']);
});

test('two medicines with the same name have what tells them apart', async () => {
  const words = doc(), twins = [['D06BB03', 'asikloviiri', 'Aciclovir', '', 0, 1, 4, ['emulsiovoide', 'cream', 0]], ['J05AB01', 'asikloviiri', 'Aciclovir', '', 0, 0, 24, ['tabletti', 'tablet', 1]], ['A06AB02', 'bisakodyyli', 'Bisacodyl', 'Toilax', 0, 0, 3, ['enterotabletti', 'gastro-resistant tablet', 1]]];
  const given = {...words, medicines: twins, groups: [{...words.groups[0], rows: [0, 1, 2]}]};
  const en = await search('blood pressure', {words: given}), fi = await search('verenpaine', {words: given, lang: 'fi'});
  for (const text of ['Aciclovir</span> (cream)', 'Aciclovir</span> (tablet and others)', 'Bisacodyl</span> (Toilax, gastro-resistant tablet and others)']) assert.ok(en.includes(text), text);
  for (const text of ['Asikloviiri</span> (emulsiovoide)', 'Asikloviiri</span> (tabletti ym.)']) assert.ok(fi.includes(text), text);
});

test('medicine cards do not wait for the words, and "not found" does', async () => {
  const [env, get] = page({'names.json': names}), load = vm.runInContext('fetch', env);
  let settle;
  env.fetch = url => url === 'words.json' ? new Promise(resolve => { settle = () => resolve({ok: true, json: () => Promise.resolve(doc())}); }) : load(url);
  env.given = {generated_at: BUILD, rows: [listed]};
  vm.runInContext("currentBuild = given; currentRows = relevant(given.rows); pastRows = []; snapshotDate = '2026-12-23';", env);
  const type = async text => { env.text = text; vm.runInContext('readQuery(text, true)', env); for (let i = 0; i < 20; i++) await new Promise(resolve => setImmediate(resolve)); return get('pt-results').innerHTML; };
  assert.match(await type('coldrex'), /Coldrex/);
  assert.match(await type('123456'), /pt-notfound/);
  assert.equal(await type('blood pressure'), '');
  assert.equal(get('loading').hidden, false);
  settle();
  for (let i = 0; i < 20; i++) await new Promise(resolve => setImmediate(resolve));
  assert.match(get('pt-results').innerHTML, /Blood pressure medicines/);
  assert.equal(get('loading').hidden, true);
});

// ---- the home page when the words are not read: names that have the letters of an illness ("Muut migreenilääkkeet", the substance "herpesvirus", Kipurgesic Vet) are not the answer to it
const HOME = {names: {generated_at: BUILD, names: ['Burana|400 mg', 'Buranagel|50 mg/g', 'Kipurgesic Vet|5 mg', 'Famvir|125 mg'], substances: ['Ibuprofen', 'Muut migreenilääkkeet'], codes: ['N02CX'], name_pages: [-1, -1, -1, -1], substance_pages: [-1, 0], animals: [2]},
  boxes: {v: 1, snapshot_date: '2026-12-23', generated_at: BUILD, forms: [['tabletti', 'tablet']], unresolved: [], pages: {N02CX: ['muut migreenilääkkeet', 'other migraine preparations', '', 0, [], [['Feverfew', 0, '100 mg', '0']], []],
    M01AE01: ['ibuprofeeni', 'ibuprofen', '', 0, [], [['Burana', 0, '400 mg', '0']], []], M02AA13: ['ibuprofeeni', 'ibuprofen', '', 0, [], [['Buranagel', 0, '50 mg/g', '1', ['600002']]], []]}},
  events: [{...listed, NordicArticleNumber: '600001', name: 'Purevax RCPCh', strength: '', atc: 'QI06AJ03', impact: 'vet', substances: 'Feline rhinotracheitis virus, herpesvirus 1'}, {...listed, NordicArticleNumber: '600002', name: 'Buranagel', strength: '50 mg/g', atc: 'M02AA13', substances: 'Ibuprofen'}],
  words: (more = {}) => doc({medicines: [['N02CC01', 'sumatriptaani', 'Sumatriptan', '', 0, 3, 28], ['J05AB09', 'famsikloviiri', 'Famciclovir', '', 0, 1, 2]], groups: [{id: 'migraine', fi: 'Migreenilääkkeet', en: 'Migraine medicines', fi_words: ['migreeni'], en_words: ['migraine'], rows: [0]},
    {id: 'herpes', fi: 'Lääkkeet herpekseen', en: 'Herpes medicines', fi_words: ['herpes'], en_words: ['herpes'], rows: [1]}, {id: 'pain', fi: 'Kipulääkkeet', en: 'Pain medicines', fi_words: ['kipu'], en_words: ['pain'], rows: [0]}], ...more})};
const HOME_BAD = {'no file': null, 'another build': HOME.words({generated_at: '2026-12-22T06:00:00Z'}), 'another format': HOME.words({v: 1})};
// `type` searches for a text; `files` can be changed between two searches, also to a promise; `writes` counts how often the whole answer was written.
async function homePage({words = HOME.words(), lang = 'en'} = {}) {
  const current = {snapshot_date: '2026-12-23', generated_at: BUILD, source_metadata: {}, events: HOME.events}, files = {'names.json': HOME.names, 'boxes.json': HOME.boxes, 'current.json': current, 'words.json': words}, [env, get] = page({}, lang);
  let asked = 0, writes = 0, html = '';
  Object.defineProperty(get('pt-results'), 'innerHTML', {get: () => html, set: value => { html = value; writes++; }});
  Object.assign(get('pt-results'), {insertAdjacentHTML: (where, value) => { assert.equal(where, 'afterbegin'); html = value + html; }, firstElementChild: {remove: () => { html = html.replace(/^<p class="pt-note">[^<]*<\/p>/, ''); }}});
  env.fetch = url => { if (url === 'words.json') asked++; return Promise.resolve(files[url]).then(file => { if (!file) throw Error(url); return {ok: true, json: () => Promise.resolve(structuredClone(file))}; }); };
  env.given = current;
  vm.runInContext("currentBuild = given; currentRows = relevant(given.events); pastRows = []; snapshotDate = '2026-12-23';", env);
  const shown = async () => { for (let i = 0; i < 40; i++) await new Promise(resolve => setImmediate(resolve)); return {html, loading: !get('loading').hidden, asked, writes}; };
  return {env, files, shown, type: text => { env.text = text; vm.runInContext('readQuery(text, true)', env); return shown(); }};
}
const HOME_NOTE = {fi: '<p class="pt-note">Haku sairauden nimellä ei toimi nyt.</p>', en: '<p class="pt-note">Search by illness does not work now.</p>'};
const HOME_LOADING = {fi: '<p class="pt-note">Ladataan listaa…</p>', en: '<p class="pt-note">Loading the list…</p>'};
const HOME_SEARCHES = [['migreeni', {fi: /Muut migreenilääkkeet Tabletti Ei listalla/, en: /Other migraine preparations Tablet Not on the list/}, {fi: /Migreenilääkkeet<\/h2>/, en: /Migraine medicines<\/h2>/}, true],
  ['herpes', {fi: /Purevax RCPCh/, en: /Purevax RCPCh/}, {fi: /Lääkkeet herpekseen<\/h2>/, en: /Herpes medicines<\/h2>/}, true],
  ['Purevax RCPCh', {fi: /Purevax RCPCh/, en: /Purevax RCPCh/}, null, false],
  ['kipu', {fi: /Kipurgesic Vet/, en: /Kipurgesic Vet/}, {fi: /Kipulääkkeet<\/h2>/, en: /Pain medicines<\/h2>/}, true],
  ['Burana', {fi: /Burana Tabletti Ei listalla Buranagel Tabletti Listalla/, en: /Burana Tablet Not on the list Buranagel Tablet On the list/}, null, false]];
const flat = html => html.replace(/<(?!\/h2>)[^>]*>/g, ' ').replace(/\u00ad/g, '').replace(/\s+/g, ' ');

for (const lang of ['fi', 'en']) for (const [query, names, group, waits] of HOME_SEARCHES) {
  test(`${lang}: the home page says for "${query}" that search by illness does not work now when the words failed, above the names that match`, async () => {
    const read = await (await homePage({lang})).type(query);
    assert.ok(!read.html.includes(HOME_NOTE[lang]) && !read.loading);
    if (group) assert.match(read.html, group[lang]);
    for (const [why, words] of Object.entries(HOME_BAD)) {
      const {html, loading} = await (await homePage({lang, words})).type(query);
      assert.ok(html.startsWith(HOME_NOTE[lang]), `${why}: ${html.slice(0, 200)}`);
      assert.match(flat(html), names[lang], why);
      assert.equal(html.split(HOME_NOTE[lang]).length, 2, why);
      assert.equal(loading, false, why);
      // The answer for a medicine that is found is the same as with the words.
      if (!group) assert.equal(html, HOME_NOTE[lang] + read.html, why);
    }
  });

  test(`${lang}: the home page ${waits ? 'says that the list is loading above' : 'shows'} the names that match "${query}" while the words load`, async () => {
    let open;
    const gate = new Promise(resolve => { open = resolve; }), page = await homePage({lang, words: gate.then(() => HOME.words())}), {html, loading} = await page.type(query);
    assert.match(flat(html), names[lang]);
    // In the answer, which a screen reader is told of, and not beside it.
    assert.equal(html.startsWith(HOME_LOADING[lang]), waits);
    assert.equal(loading, false);
    assert.ok(!html.includes(HOME_NOTE[lang]));
    open();
    const read = await page.shown();
    assert.ok(!read.html.includes(HOME_LOADING[lang]) && !read.loading);
    if (group) assert.match(read.html, group[lang]); else assert.equal(read.html, html);
  });
}

test('the home page says that the list is loading above boxes only when none of their packages is on the list', async () => {
  for (const lang of ['fi', 'en']) for (const [square, waits] of [['0', true], ['1', false], ['2', false]]) {
    // By name "statin" is only an old product that left the market; the box is of a substance that has the letters in its name.
    const page = await homePage({lang, words: new Promise(() => {})});
    page.files['names.json'] = {...HOME.names, names: ['Statin'], name_pages: [-1], animals: [], names_left: {'2005-12-31': [0]}, substances: ['Rosuvastatin'], codes: ['C10AA07'], substance_pages: [0]};
    page.files['boxes.json'] = {...HOME.boxes, pages: {C10AA07: ['rosuvastatin', 'rosuvastatin', '', 0, [], [['Crestor', 0, '5 mg', '0'], ['Rosuvastatin Sandoz', 0, '10 mg', square, square === '0' ? [] : ['600009']]], []]}};
    const {html, loading} = await page.type('statin');
    assert.match(flat(html), /Rosuvastatin/, lang);
    assert.equal(html.startsWith(HOME_LOADING[lang]), waits, `${lang} ${square}: ${html.slice(0, 200)}`);
    assert.equal(loading, false);
  }
});

test('the line that the list is loading gives way to the note, or goes, without writing the answer again', async () => {
  for (const lang of ['fi', 'en']) for (const failed of [true, false]) {
    let settle;
    const page = await homePage({lang, words: new Promise((resolve, reject) => { settle = () => failed ? reject(Error('words.json')) : resolve(HOME.words()); })}), before = await page.type('famvir');
    assert.ok(before.html.startsWith(HOME_LOADING[lang]), before.html.slice(0, 200));
    settle();
    const after = await page.shown();
    assert.deepEqual([after.html, after.writes], [(failed ? HOME_NOTE[lang] : '') + before.html.slice(HOME_LOADING[lang].length), before.writes]);
  }
});

test('the home page tells both that search by illness does not work and that the name search is limited', async () => {
  const page = await homePage({words: null});
  page.files['names.json'] = null;
  const {html} = await page.type('Purevax');
  assert.ok(html.startsWith(HOME_NOTE.en));
  assert.match(html, /Name search is limited now[\s\S]*Purevax RCPCh/);
});

test('without the name index the home page says that the list is loading while the words load, and then shows the group', async () => {
  for (const [query, before, after] of [['migraine', /Other migraine preparations/, /Migraine medicines/], ['pain', /We could not check this name now/, /Pain medicines/]]) {
    let open;
    const page = await homePage({words: new Promise(resolve => { open = () => resolve(HOME.words()); })});
    page.files['names.json'] = null;
    const {html, loading} = await page.type(query);
    assert.ok(html.startsWith(HOME_LOADING.en) && !loading, query);
    assert.match(html, /Name search is limited now/);
    assert.match(html, before);
    open();
    const read = (await page.shown()).html;
    assert.match(read, /^<section class="pt-group"/);
    assert.match(read, after);
  }
});

test('every search of the home page has the note when the words failed: a name that is not found, a package number and an ATC code', async () => {
  for (const lang of ['fi', 'en']) for (const query of ['zzzzzz', '036935', 'N02CC99', 'famvir', 'buranna']) {
    const {html} = await (await homePage({lang, words: null})).type(query), {html: read} = await (await homePage({lang})).type(query);
    assert.equal(html, HOME_NOTE[lang] + read, query);
  }
});

test('a package number has its answer while the words load, without a word about them', async () => {
  for (const lang of ['fi', 'en']) for (const query of ['036935', '600002']) {
    const {html, loading} = await (await homePage({lang, words: new Promise(() => {})})).type(query);
    assert.equal(html, (await (await homePage({lang})).type(query)).html, query);
    assert.ok(html && !loading, query);
  }
});

test('after a failure the note of the home page stays while the next search asks for the words again', async () => {
  let open;
  const page = await homePage({words: null}), gate = new Promise(resolve => { open = resolve; });
  assert.ok((await page.type('zzzzzz')).html.startsWith(HOME_NOTE.en));
  page.files['words.json'] = gate.then(() => HOME.words());
  for (const query of ['zzzzzy', 'migreeni']) {
    const again = await page.type(query);
    assert.ok(again.html.startsWith(HOME_NOTE.en), query);
    assert.equal(again.loading, false, query);
  }
  open();
  const read = await page.shown();
  assert.match(read.html, /^<section class="pt-group"[\s\S]*Migraine medicines/);
  assert.equal(read.asked, 2);
});

test('the note of the home page comes and goes without writing the answer again, so an opened fold stays open', async () => {
  let fail, open;
  const failed = new Promise((_, reject) => { fail = reject; }), page = await homePage({words: failed}), before = await page.type('Burana');
  assert.ok(before.html && !before.html.includes(HOME_NOTE.en));
  fail(Error('words.json'));
  const after = await page.shown();
  assert.deepEqual([after.html, after.writes], [HOME_NOTE.en + before.html, before.writes]);
  page.files['words.json'] = new Promise(resolve => { open = () => resolve(HOME.words()); });
  const again = await page.type('Burana');
  assert.deepEqual([again.html, again.writes], [after.html, before.writes]);
  open();
  const read = await page.shown();
  assert.deepEqual([read.html, read.writes, read.asked], [before.html, before.writes, 2]);
  // Another answer is written as a whole, with and without the note.
  assert.match((await page.type('migreeni')).html, /^<section class="pt-group"/);
  assert.equal((await page.type('Burana')).html, before.html);
});

test('with the i18n.js of an earlier build the note of the home page still has a text', async () => {
  for (const lang of ['fi', 'en']) {
    const page = await homePage({lang, words: null});
    vm.runInContext("for (const texts of Object.values(copy)) delete texts.wordsDown", page.env);
    const {html} = await page.type('Burana');
    assert.match(html, lang === 'fi' ? /^<p class="pt-note">Haku sairauden nimellä ei toimi nyt\. / : /^<p class="pt-note">Search by illness does not work now\. /);
    assert.doesNotMatch(html, /undefined/);
  }
});

test('the built file passes the checks of the page', {skip: NOT_BUILT}, () => {
  const [env] = page({}), built = JSON.parse(read('words.json'));
  env.words = built;
  assert.equal(vm.runInContext('wordValid(words)', env), true);
  for (const g of built.groups) for (const lang of ['fi', 'en']) {
    for (const title of [g.fi, g.en]) assert.deepEqual(foundIn(lang, title, built), [g.id], title);
    for (const word of g[`${lang}_words`]) assert.ok(foundIn(lang, word, built).includes(g.id), `${g.id}: ${word}`);
  }
});

// Words that stand for something else than the word they are near to, or for a possible emergency: neither a list nor a guess.
test('the built file does not answer or guess for these words', {skip: NOT_BUILT}, () => {
  const built = allWords();
  for (const text of ['bleeding', 'verenvuoto', 'haava', 'ruusu', 'silmäkipu', 'raskaus', 'huimaus', 'dizzy', 'rintakipu', 'chest pain', 'heart attack', 'stroke', 'aivohalvaus', 'sydäninfarkti', 'tajuton', 'unconscious', 'seizure', 'kouristus', 'tukehtuminen',
    'myrkytys', 'poisoning', 'overdose', 'itsemurha', 'suicide', 'medicine', 'medicines', 'lääke', 'lääkkeet', 'tabletti', 'matala verenpaine', 'keuhkoverenpaine', 'syöpä', 'cancer']) {
    assert.deepEqual([...found(text, built), ...near(text, built)], [], text);
  }
});

test('shortness of breath leads to the medicines for asthma and COPD and to no others, in the built file', {skip: NOT_BUILT}, () => {
  const built = allWords();
  for (const text of ['hengenahdistus', 'hengenahdistusta', 'shortness of breath', 'cant breathe']) for (const lang of ['fi', 'en']) assert.deepEqual(foundIn(lang, text, built), ['asthma-copd'], text);
});

test('a severe allergic reaction leads to the adrenaline that is carried along and to nothing else, in the built file', {skip: NOT_BUILT}, () => {
  const built = allWords(), g = built.groups.find(x => x.id === 'adrenaline-carry');
  for (const text of ['anafylaksia', 'anaphylaxis', 'allergic reaction', 'allerginen reaktio']) for (const lang of ['fi', 'en']) assert.deepEqual(foundIn(lang, text, built), ['adrenaline-carry'], text);
  assert.equal(g.rows.length, carries(built, 'adrenaline-carry', 'C01CA24') ? 1 : 0);
  for (const i of g.rows) assert.deepEqual(built.names[i][0], ['EURneffy', 'Epipen', 'Jext']);
});

test('a row names the product of which only the prescription packages count', async () => {
  for (const [lang, text] of [['fi', 'Vain, Muu; Vain: vain reseptipakkaukset'], ['en', 'Vain, Muu; Vain: prescription packages only']]) {
    const words = doc({medicines: [['N02BE01', 'Parasetamoli', 'Paracetamol', 'Vain, Muu', 0, 0, 2, ['Vain: vain reseptipakkaukset', 'Vain: prescription packages only', 0]]], groups: [{id: 'joints', fi: 'Nivelet', en: 'Joints', fi_words: ['nivelrikko'], en_words: ['osteoarthritis'], rows: [0]}]});
    assert.ok((await search('nivelrikko', {words, lang})).includes(`(${text})`), lang);
  }
});

test('the strengths in brackets have a decimal comma in Finnish', async () => {
  const words = doc({medicines: [['N05AF01', 'flupentiksoli', 'Flupentixol', '0.5 mg, 1 mg', 0, 1, 2]], groups: [{id: 'mood', fi: 'Masennuslääkkeet', en: 'Depression medicines', fi_words: ['masennus'], en_words: ['depression'], rows: [0]}]});
  assert.match(await search('masennus', {words, lang: 'fi'}), /Flupentiksoli<\/span> \(0,5\u00a0mg, 1\u00a0mg\)/);
  assert.match(await search('depression', {words}), /Flupentixol<\/span> \(0\.5\u00a0mg, 1\u00a0mg\)/);
});

test('the answers for constipation and enemas have the warning about belly pain above the list, and no other group has it', async () => {
  const words = doc({medicines: [['A06AD15', 'makrogoli', 'Macrogol', '', 0, 1, 2]], groups: [{id: 'constipation', fi: 'Ummetuslääkkeet', en: 'Constipation medicines', fi_words: ['ummetus', 'kova vatsa'], en_words: ['constipation'], rows: [0]}, {id: 'other', fi: 'Muut lääkkeet', en: 'Other medicines', fi_words: ['muu'], en_words: ['other'], rows: [0]}]});
  const fi = 'Voimakas tai äkillinen vatsakipu? Älä ota ummetuslääkettä. Ota yhteys terveydenhuoltoon. Hätätilanteessa soita numeroon 112.', en = 'Strong or sudden belly pain? Do not take a laxative. Contact health care. In an emergency, call 112.';
  for (const [lang, text, warning] of [['fi', 'ummetus', fi], ['fi', 'kova vatsa', fi], ['en', 'constipation', en]]) {
    const html = await search(text, {words, lang});
    assert.ok(html.includes(warning), text);
    assert.ok(html.indexOf(warning) < html.indexOf('rs-rows'), text);
  }
  words.groups.push({id: 'enema', fi: 'Peräruiskeet ummetukseen', en: 'Enemas for constipation', fi_words: ['peräruiske'], en_words: ['enema'], rows: [0]});
  assert.ok((await search('enema', {words, lang: 'en'})).includes(en));
  assert.doesNotMatch(await search('other', {words}), /belly pain/);
});

// Who types a condition must never get the medicines for its opposite, by any word of the two groups, with or without a word around it, on a page in either language.
const OPPOSITES = [['underactive-thyroid', 'overactive-thyroid'], ['low-blood-sugar', 'high-blood-sugar'], ['constipation', 'diarrhoea'], ['birth-control', 'infertility']];
// A part of the body or a kind of substance is not a condition: such a word shows the titles of exactly these groups to choose from, and no medicine. Any other word that leads to an opposite is a fault.
const CHOICES = [[['stomach-acid', 'constipation', 'diarrhoea', 'nausea'], ['vatsa', 'vatsalääke', 'stomach', 'stomach medicine', 'tummy', 'belly']], [['birth-control', 'menopause'], ['hormoni', 'hormoneja', 'hormone']]];
const medicinesOf = (lang, text, words) => new Set(foundIn(lang, text, words).flatMap(id => words.groups.find(g => g.id === id).rows).map(i => words.medicines[i][0]));
test('opposite conditions have no medicine in common', {skip: NOT_BUILT}, () => {
  const built = allWords(), group = id => built.groups.find(g => g.id === id) || assert.fail(`no group ${id}`);
  const typed = g => [g.fi, g.en, ...[...g.fi_words, ...g.en_words].filter(w => !CHOICES.some(([, words]) => words.includes(w))).flatMap(w => [w, `${w} lääke`, `${w} medicine`, `medicine for ${w}`])];
  for (const lang of ['fi', 'en']) for (const [ids, words] of CHOICES) for (const text of words) assert.deepEqual(foundIn(lang, text, built), ids, `${lang} "${text}"`);
  for (const pair of OPPOSITES) for (const [one, other] of [pair, [...pair].reverse()]) {
    const wrong = new Set(group(other).rows.map(i => built.medicines[i][0]));
    for (const lang of ['fi', 'en']) for (const text of typed(group(one))) {
      const codes = medicinesOf(lang, text, built);
      assert.ok(foundIn(lang, text, built).length, `${lang} "${text}" finds nothing`);
      assert.deepEqual([...codes].filter(code => wrong.has(code)), [], `${lang} "${text}" gives medicines of ${other}`);
    }
  }
});

test('"angina" is chest pain: it gives no antibiotics in either language', {skip: NOT_BUILT}, () => {
  const built = allWords();
  for (const lang of ['fi', 'en']) for (const text of ['angina', 'Angina', 'anginan', 'anginaan', 'anginaa', 'anginalääke', 'lääke anginaan', 'angina medicine', 'medicine for angina', 'angina pectoris']) {
    assert.deepEqual(foundIn(lang, text, built), ['angina'], `${lang} "${text}"`);
    assert.deepEqual([...medicinesOf(lang, text, built)].filter(code => code.startsWith('J01')), [], `${lang} "${text}"`);
  }
  assert.deepEqual(near('angin', built), ['angina']);
  for (const text of ['rasitusrintakipu', 'rasitusrintakivun', 'rasitusrintakipuun', 'rasitusrintakipulääke']) assert.deepEqual(foundIn('fi', text, built), ['angina'], text);
  // Chest pain alone can be an emergency.
  for (const text of ['rintakipu', 'rintakivun']) assert.deepEqual(foundIn('fi', text, built), [], text);
});

// A word for a way of taking a medicine gives only the medicines that are taken that way: no tablets for eye drops.
test('"eye drops" gives eye medicines only, and "nasal spray" medicines for the nose, with the sprays for other illnesses under their own title', {skip: NOT_BUILT}, () => {
  const built = allWords();
  const eye = ['silmätipat', 'silmätippa', 'silmätippoja', 'silmätippoihin', 'silmätippojen', 'silmätippalääke', 'eye drops', 'eyedrops', 'eyedrop', 'eye drops medicine'];
  const nose = ['nenäsuihke', 'nenäsuihkeet', 'nenäsuihketta', 'nenäsumute', 'nenäsumutteen', 'nenäsumutteet', 'nenäsumutteita', 'nenätipat', 'nenätippa', 'nenätippoja', 'nuhasuihke', 'nose spray', 'nose sprays', 'nasal spray', 'nasal sprays', 'nosespray', 'nasalspray'];
  // The sprays for other illnesses, each by its code. Adrenaline (EURneffy) is not one of them.
  const other = ['H01CA02', 'J07BB03', 'N02CC01', 'N02CC03', 'N05CD08', 'N06AX27', 'V03AB15'];
  assert.deepEqual(foundIn('fi', 'nenäsumutteet muihin sairauksiin', built), ['other-nasal-sprays']);
  assert.deepEqual([...medicinesOf('fi', 'nenäsumutteet muihin sairauksiin', built)].sort(), other.filter(code => carries(built, 'other-nasal-sprays', code)));
  for (const [texts, code] of [[eye, /^S0[13]/], [nose, new RegExp(`^R01A|^(?:${other.join('|')})$`)]]) for (const lang of ['fi', 'en']) for (const text of texts) {
    const codes = medicinesOf(lang, text, built);
    assert.ok(foundIn(lang, text, built).length, `${lang} "${text}" finds nothing`);
    assert.deepEqual([...codes].filter(c => !code.test(c)), [], `${lang} "${text}"`);
  }
  // The same for a word that is almost finished, which offers five groups at most.
  for (const [text, ids] of [['silmätip', ['allergy-eyes', 'glaucoma-drops', 'eye-infection', 'dry-eyes', 'other-eye-drops']], ['nenäsuih', ['allergy-nose', 'nose-spray', 'other-nasal-sprays']], ['nasal spra', ['allergy-nose', 'nose-spray', 'other-nasal-sprays']]]) assert.deepEqual(near(text, built).sort(), [...ids].sort(), text);
  // The allergy medicines still have the tablets, the eye drops and the nasal sprays.
  for (const [lang, text] of [['fi', 'allergia'], ['en', 'allergy']]) assert.deepEqual(foundIn(lang, text, built), ['allergy'], text);
  for (const code of ['R06AE07', 'S01GX08', 'R01AD09']) carries(built, 'allergy', code);
});

// Quetiapine, flupentixol and sulpiride are antipsychotics that are approved for depression too: they are medicines for the illness, not antidepressants.
test('a word for antidepressants gives no antipsychotics, and the word for depression keeps quetiapine', {skip: NOT_BUILT}, () => {
  const built = allWords();
  for (const lang of ['fi', 'en']) {
    for (const text of ['masennuslääke', 'Masennuslääkkeet', 'masennuslääkkeen', 'masennuslääkkeitä', 'masennuslääkitys', 'masennus lääke', 'masennus lääkkeet', 'mielialalääke', 'mielialalääkkeet', 'antidepressant', 'antidepressants', 'anti-depressant', 'anti depressants', 'antidepressant tablets', 'antidepresant', 'antidepressent']) {
      const codes = [...medicinesOf(lang, text, built)];
      assert.deepEqual(foundIn(lang, text, built), ['antidepressant'], `${lang} "${text}"`);
      assert.deepEqual(codes.filter(code => !code.startsWith('N06A')), [], `${lang} "${text}"`);
    }
    for (const text of ['masennus', 'masennukseen', 'masennuksen', 'lääkkeet masennukseen', 'depression', 'depression medicine', 'medicine for depression']) {
      assert.deepEqual(foundIn(lang, text, built), ['depression'], `${lang} "${text}"`);
    }
  }
  carries(built, 'antidepressant', 'N06AB10');
  for (const code of ['N05AH04', 'N06AB10']) carries(built, 'depression', code);
});

// Hives are not every allergy: a word for hives gives the medicines whose section 4.1 names urticaria, and a word for allergy gives neither omalizumab nor dupilumab.
const HIVES = {fi: ['nokkosihottuma', 'Nokkosihottumaan', 'nokkosihottuman', 'nokkosihottumalääke', 'lääke nokkosihottumaan', 'nokkosrokko', 'nokkosrokon', 'nokkosrokkoon', 'urtikaria', 'urtikarian', 'Lääkkeet nokkosihottumaan', 'hives', 'urticaria'],
  en: ['hives', 'Hives', 'hives medicine', 'medicine for hives', 'hives tablets', 'nettle rash', 'urticaria', 'Medicines for hives', 'nokkosihottuma']};
const ALLERGY = {fi: ['allergia', 'allergiaan', 'allergialääke', 'heinänuha', 'heinänuhaan', 'siitepölyallergia', 'allerginen nuha', 'eläinallergia', 'allergy', 'hay fever'],
  en: ['allergy', 'allergies', 'allergic', 'medicine for allergy', 'hay fever', 'hayfever', 'pollen allergy', 'allergia', 'heinänuha']};
// The longer names of the illness, as the package leaflets and people write them. They are for the medicines for hives in both languages of the page.
const HIVES_LONG = ['krooninen urtikaria', 'Krooninen Urtikaria', 'kroonisen urtikarian', 'krooniseen urtikariaan', 'kroonista urtikariaa', 'kroonisesta urtikariasta', 'krooninen nokkosihottuma', 'kroonisen nokkosihottuman', 'krooniseen nokkosihottumaan',
  'kroonista nokkosihottumaa', 'kroonisesta nokkosihottumasta', 'krooninen nokkosrokko', 'kroonisen nokkosrokon', 'krooniseen nokkosrokkoon', 'kroonista nokkosrokkoa', 'krooninen spontaani urtikaria', 'kroonisen spontaanin urtikarian', 'krooniseen spontaaniin urtikariaan', 'kroonista spontaania urtikariaa',
  'krooninen spontaani nokkosihottuma', 'krooniseen spontaaniin nokkosihottumaan', 'krooninen idiopaattinen urtikaria', 'lääke krooniseen urtikariaan', 'lääkkeet krooniseen nokkosihottumaan', 'kroonisen nokkosihottuman lääke', 'krooninen nokkosihottuma lääkkeet', 'krooninen nokkosihottumalääke',
  'krooninen spontaani nokkosrokko', 'krooniseen spontaaniin nokkosrokkoon', 'krooninen idiopaattinen nokkosihottuma', 'kroonisen idiopaattisen nokkosihottuman', 'spontaani nokkosihottuma', 'spontaaniin nokkosihottumaan', 'kroonisesta nokkosrokosta', 'kroonisesta spontaanista urtikariasta', 'kroonisesta spontaanista nokkosihottumasta', 'idiopathic urticaria',
  'chronic urticaria', 'Chronic Urticaria', 'chronic spontaneous urticaria', 'chronic idiopathic urticaria', 'spontaneous urticaria', 'chronic hives', 'chronic spontaneous hives', 'hives rash', 'urticaria rash', 'chronic hives medicine', 'medicine for chronic hives', 'medicine for chronic urticaria', 'chronic urticaria tablets'];
// [name, strength, code]: the second list has the strengths whose section 4.1 names asthma and nasal polyps, and not urticaria.
const HIVES_ONLY = [['Xolair', '150 mg', 'R03DX05'], ['Xolair', '300 mg', 'R03DX05'], ['Omlyclo', '150 mg', 'R03DX05'], ['Omlyclo', '300 mg', 'R03DX05'], ['Dupixent', '200 mg', 'D11AH05'], ['Dupixent', '300 mg', 'D11AH05']];
const NOT_HIVES = [['Xolair', '75 mg', 'R03DX05'], ['Omlyclo', '75 mg', 'R03DX05']];
test('a word for hives finds Xolair, Omlyclo and Dupixent in the strengths approved for it, and a word for allergy does not', {skip: NOT_BUILT}, () => {
  const [env] = page({}), built = allWords();
  env.words = built;
  const has = (ids, [name, strength, atc]) => { env.ids = ids; env.e = {name, strength, atc}; return vm.runInContext('words.groups.some(g => ids.includes(g.id) && wordHas(g, words, e))', env); };
  for (const lang of ['fi', 'en']) {
    for (const text of [...HIVES[lang], ...HIVES_LONG]) {
      const ids = foundIn(lang, text, built);
      assert.deepEqual(ids, ['hives'], `${lang} "${text}"`);
      for (const product of HIVES_ONLY) assert.equal(has(ids, product), carries(built, 'hives', product[2]), `${lang} "${text}" does not find ${product}`);
      for (const product of NOT_HIVES) assert.ok(!has(ids, product), `${lang} "${text}" finds ${product}`);
      assert.equal(has(ids, ['Zyrtec', '10 mg', 'R06AE07']), carries(built, 'hives', 'R06AE07'), `${lang} "${text}" does not find cetirizine`);
    }
    for (const text of ALLERGY[lang]) {
      const ids = foundIn(lang, text, built);
      assert.deepEqual(ids, ['allergy'], `${lang} "${text}"`);
      for (const product of [...HIVES_ONLY, ...NOT_HIVES]) assert.ok(!has(ids, product), `${lang} "${text}" finds ${product}`);
      assert.equal(has(ids, ['Zyrtec', '10 mg', 'R06AE07']), carries(built, 'allergy', 'R06AE07'), `${lang} "${text}" does not find cetirizine`);
    }
  }
});

test('the home page and the shortage list show the medicines for hives, in Finnish and English', {skip: NOT_BUILT}, async () => {
  const built = {...JSON.parse(read('words.json')), generated_at: BUILD, snapshot_date: '2026-12-23'};
  const list = [['400001', 'Omlyclo', '150 mg', 'R03DX05'], ['400002', 'Omlyclo', '75 mg', 'R03DX05'], ['400003', 'Dupixent', '300 mg', 'D11AH05'], ['400004', 'Zyrtec', '10 mg', 'R06AE07']]
    .map(([NordicArticleNumber, name, strength, atc]) => ({NordicArticleNumber, name, strength, atc, Valid: 'T', UnavailableFrom: '2027-01-04', EndingDate: '2027-02-01', removed_on: null}));
  // The medicines of the list that the built file has in the group now.
  const counted = (id, ...numbers) => list.filter(e => numbers.includes(e.NordicArticleNumber) && carries(built, id, e.atc)).map(e => e.NordicArticleNumber);
  for (const [lang, hives, allergy, medicines] of [['fi', 'nokkosihottuma', 'allergia', ['Omalitsumabi', 'Dupilumabi']], ['en', 'hives', 'allergy', ['Omalizumab', 'Dupilumab']], ['en', 'urticaria', 'hay fever', ['Omalizumab', 'Dupilumab']],
    ['fi', 'krooninen urtikaria', 'allergia', ['Omalitsumabi', 'Dupilumabi']], ['fi', 'krooniseen nokkosihottumaan', 'allergia', ['Omalitsumabi', 'Dupilumabi']], ['en', 'chronic spontaneous urticaria', 'allergy', ['Omalizumab', 'Dupilumab']], ['en', 'hives rash', 'allergy', ['Omalizumab', 'Dupilumab']]]) {
    const [yes, no] = [await search(hives, {words: built, lang}), await search(allergy, {words: built, lang})];
    for (const [i, name] of medicines.entries()) assert.deepEqual([yes.includes(name), no.includes(name)], [carries(built, 'hives', ['R03DX05', 'D11AH05'][i]), false], `${lang} ${name}`);
    const rows = async text => (await listFor(`?q=${encodeURIComponent(text)}`, {words: built, lang, list})).vnrs;
    assert.deepEqual([await rows(hives), await rows(allergy)], [counted('hives', '400001', '400003', '400004'), counted('allergy', '400004')], lang);
  }
});

// A word for gout or osteoarthritis gives the products whose section 4.1 names the illness, in both languages: [name, strength, code, form].
const GOUT = {words: {fi: ['kihti', 'kihdin', 'kihtiin', 'kihtilääke', 'lääke kihtiin', 'gout'], en: ['gout', 'Gout', 'gout medicine', 'medicine for gout', 'kihti']},
  has: [['Burana', '400 mg', 'M01AE01', '117655'], ['Pronaxen', '250 mg', 'M01AE02', '049155'], ['Burana', '600 mg', 'M01AE01'], ['Keto', '100 mg', 'M01AE03'], ['Naprometin', '500 mg', 'M01AE02'], ['Solu-Medrol', '125 mg', 'H02AB04'], ['Ilaris', '150 mg/ml', 'L04AC08'], ['Zyloric', '100 mg', 'M04AA01']],
  not: [['Burana', '400 mg', 'M01AE01', '436162'], ['Ibuprofen Sandoz', '600 mg', 'M01AE01'], ['Pronaxen', '250 mg', 'M01AE02', '101993'], ['Medrol', '4 mg', 'H02AB04'], ['Voltaren', '50 mg', 'M01AB05']]};
const OSTEOARTHRITIS = {words: {fi: ['nivelrikko', 'nivelrikkoon', 'nivelrikkolääke', 'lääke nivelrikkoon', 'osteoarthritis'], en: ['osteoarthritis', 'osteoarthritis medicine', 'medicine for osteoarthritis', 'worn joints', 'nivelrikko']},
  has: [['Panadol Forte', '1000 mg', 'N02BE01', '383992'], ['Burana', '600 mg', 'M01AE01'], ['Ibuprofen Sandoz', '600 mg', 'M01AE01'], ['Keto', '100 mg', 'M01AE03'], ['Para-Tabs', '500 mg', 'N02BE01'], ['Dexavit', '4 mg/ml', 'H02AB02'], ['Voltaren Forte', '23.2 mg/g', 'M02AA15']],
  not: [['Burana', '400 mg', 'M01AE01', '436162'], ['Panadol', '500 mg', 'N02BE01'], ['Panadol Forte', '1000 mg', 'N02BE01', '519580'], ['Pamol', '1000 mg', 'N02BE01'], ['Voltaren', '50 mg', 'M01AB05'], ['Buranagel', '50 mg/g', 'M02AA13'], ['Diclofenac ratiopharm', '23.2 mg/g', 'M02AA15'], ['Dexalcex', '4 mg/ml', 'H02AB02']]};
test('a word for gout or osteoarthritis finds the products whose text names it, on both pages and in both languages', {skip: NOT_BUILT}, async () => {
  const built = {...JSON.parse(read('words.json')), generated_at: BUILD, snapshot_date: '2026-12-23'}, every = allWords();
  for (const [id, {words, has, not}] of [['gout', GOUT], ['joints', OSTEOARTHRITIS]]) {
    const list = [...has, ...not].map(([name, strength, atc, number], i) => ({NordicArticleNumber: number || String(410001 + i), name, strength, atc, Valid: 'T', UnavailableFrom: '2027-01-04', EndingDate: '2027-02-01', removed_on: null}));
    for (const lang of ['fi', 'en']) for (const text of words[lang]) {
      assert.deepEqual(foundIn(lang, text, every), [id], `${lang} "${text}"`);
      assert.deepEqual((await listFor(`?q=${encodeURIComponent(text)}`, {words: built, lang, list})).vnrs, list.slice(0, has.length).filter(e => carries(built, id, e.atc)).map(e => e.NordicArticleNumber).sort(), `${lang} "${text}"`);
    }
  }
  // The names of the medicines, each with its code.
  const named = {M01AE01: ['Ibuprofeeni', 'Ibuprofen'], M01AE02: ['Naprokseeni', 'Naproxen'], M01AE03: ['Ketoprofeeni', 'Ketoprofen'], H02AB04: ['Metyyliprednisoloni', 'Methylprednisolone'], L04AC08: ['Kanakinumabi', 'Canakinumab'],
    N02BE01: ['Parasetamoli', 'Paracetamol'], H02AB02: ['Deksametasoni', 'Dexamethasone']};
  for (const [id, fi, en, codes] of [['gout', 'kihti', 'gout', ['M01AE01', 'M01AE02', 'M01AE03', 'H02AB04', 'L04AC08']], ['joints', 'nivelrikko', 'osteoarthritis', ['M01AE01', 'M01AE03', 'N02BE01', 'H02AB02']]]) {
    for (const [i, [lang, text]] of [['fi', fi], ['en', en]].entries()) {
      const html = await search(text, {words: built, lang});
      for (const code of codes) if (carries(built, id, code)) assert.ok(html.includes(named[code][i]), `${lang} "${text}" does not show ${named[code][i]}`);
    }
  }
});

// What a word must find, by the language of the page: a word of one kind of medicine does not give the others.
test('the built file answers these words with the right groups', {skip: NOT_BUILT}, () => {
  const built = allWords();
  for (const [lang, text, ids] of [['fi', 'kilpirauhasen vajaatoiminta', ['underactive-thyroid']], ['fi', 'kilpirauhasen liikatoiminta', ['overactive-thyroid']], ['en', 'thyroid', ['thyroid']], ['fi', 'matala verensokeri', ['low-blood-sugar']],
    ['en', 'high blood sugar', ['high-blood-sugar']], ['fi', 'angiina', ['throat-infection']], ['fi', 'paine', ['blood-pressure', 'glaucoma']], ['fi', 'biologinen lääke', ['biological']], ['fi', 'influenssarokote', ['flu-vaccine']],
    ['fi', 'rokote', ['vaccine']], ['fi', 'rautatabletti', ['iron']], ['en', 'afib', ['arrhythmia', 'atrial-fibrillation']], ['fi', 'beetasalpaajat', ['beta-blocker']], ['fi', 'kortisonivoide', ['steroid-cream']],
    ['fi', 'kova vatsa', ['constipation']], ['fi', 'kovaan vatsaan', ['constipation']], ['fi', 'oksennustauti', ['nausea']], ['fi', 'oksennustaudin', ['nausea']], ['en', 'nail infection', ['nail-fungus']], ['fi', 'verenpainelääkehoito', ['blood-pressure']],
    ['en', 'headache', ['headache', 'migraine']], ['fi', 'päänsärky', ['headache', 'migraine']], ['en', 'toothache', ['toothache']], ['fi', 'hammassärkyyn', ['toothache']], ['en', 'period pains', ['period-pain']], ['fi', 'kuukautiskipuihin', ['period-pain']],
    ['en', 'pain gel', ['pain-gel']], ['fi', 'kylmägeeli', ['pain-gel']], ['fi', 'hammaskipuun', ['toothache']], ['fi', 'kuukautissärky', ['period-pain']], ['fi', 'antikoagulantit', ['anticoagulant']], ['fi', 'kipuvoide', ['pain-gel']], ['en', 'anticoagulants', ['anticoagulant']], ['fi', 'hyytymisenestolääkkeet', ['anticoagulant']], ['en', 'blood thinner', ['blood-thinner']], ['fi', 'särkylääke', ['pain']], ['en', 'back pain', ['back-pain']],
    ['en', 'lower back pain', ['back-pain']], ['fi', 'selkäkipuun', ['back-pain']], ['fi', 'selkäsärky', ['back-pain']], ['fi', 'selkäkipulääke', ['back-pain']], ['fi', 'noidannuoli', ['back-pain']], ['en', 'sore muscles', ['muscle-pain']], ['fi', 'lihassärkyyn', ['muscle-pain']], ['fi', 'lihaskivut', ['muscle-pain']],
    ['en', 'joint pain', ['joint-pain', 'joints', 'rheumatism']], ['fi', 'nivelkipuun', ['joint-pain', 'joints', 'rheumatism']], ['en', 'pain patch', ['pain-patch']], ['en', 'pain patches', ['pain-patch']], ['fi', 'kipulaastarit', ['pain-patch']], ['fi', 'kipulaastaria', ['pain-patch']], ['fi', 'särkylaastari', ['pain-patch']],
    ['fi', 'noidannuolta', ['back-pain']], ['en', 'pain in my back', ['back-pain']], ['fi', 'lihaskivuista', ['muscle-pain']], ['en', 'muscular pain', ['muscle-pain']], ['en', 'joint aches', ['joint-pain', 'joints', 'rheumatism']], ['fi', 'nivelkivusta', ['joint-pain', 'joints', 'rheumatism']],
    ['fi', 'kipulaastareihin', ['pain-patch']], ['en', 'pain relief patches', ['pain-patch']], ['en', 'strong pain patch', ['pain-patch']],
    ['en', 'neck pain', ['neck-pain']], ['fi', 'niskakipuun', ['neck-pain']], ['fi', 'niska-hartiakipu', ['neck-pain']], ['en', 'shoulder pain', ['shoulder-pain']], ['fi', 'olkapääkipu', ['shoulder-pain']], ['fi', 'hartiasärky', ['shoulder-pain']],
    ['en', 'sciatica', ['nerve-pain', 'sciatica']], ['fi', 'iskias', ['nerve-pain', 'sciatica']], ['en', 'pneumonia', ['pneumonia']], ['fi', 'keuhkokuumeeseen', ['pneumonia']], ['en', 'sinus infection', ['sinus-infection']], ['fi', 'poskiontelotulehdus', ['sinus-infection']],
    ['en', 'ear infection', ['ear-canal-infection', 'ear-infection']], ['fi', 'korvatulehdus', ['ear-canal-infection', 'ear-infection']], ['fi', 'välikorvatulehdus', ['ear-infection']], ['fi', 'korvatipat', ['ear']], ['fi', 'nielutulehdus', ['sore-throat', 'throat-infection']], ['en', 'strep throat', ['throat-infection']],
    ['en', 'inhaler', ['inhaler']], ['en', 'inhalers', ['inhaler']], ['fi', 'astmapiippu', ['inhaler']], ['fi', 'inhalaattorit', ['inhaler']], ['en', 'asthma', ['asthma-copd']], ['en', 'nicotine patches', ['nicotine-patch']], ['fi', 'nikotiinilaastari', ['nicotine-patch']], ['en', 'nicotine gum', ['nicotine-gum']], ['fi', 'nikotiinipurkka', ['nicotine-gum']],
    ['fi', 'nikotiinikorvaushoito', ['nicotine-replacement']], ['en', "athlete's foot", ['foot-fungus']], ['fi', 'jalkasieneen', ['foot-fungus']], ['fi', 'kynsisieni', ['nail-fungus']], ['en', 'fungal infection', ['fungus']], ['en', 'the pill', ['contraceptive-pill']], ['en', 'birth control pills', ['contraceptive-pill']], ['fi', 'e-pillerit', ['contraceptive-pill']], ['en', 'birth control', ['birth-control']],
    ['en', 'contraceptive tablets', ['contraceptive-pill']], ['fi', 'ehkäisytabletti', ['contraceptive-pill']], ['en', 'hay fever tablets', ['allergy-tablet']], ['fi', 'allergiapilleri', ['allergy-tablet']], ['en', 'progesterone only pill', ['minipill']], ['en', 'progesterone-only pill', ['minipill']], ['fi', 'mini pilleri', ['minipill']],
    ['fi', 'ulkokorvatulehdus', ['ear-canal-infection']], ['fi', 'ulkokorvan tulehdus', ['ear-canal-infection']], ['fi', 'estrogeenilaastari', ['hormone-patch']], ['fi', 'malarian ehkäisy', ['malaria-prevention']], ['en', 'mania', ['mania']], ['fi', 'maniaan', ['mania']], ['en', 'bipolar', ['bipolar']],
    ['fi', 'minipilleri', ['minipill']], ['fi', 'kierukka', ['hormonal-coil']], ['en', 'iud', ['hormonal-coil']], ['fi', 'ehkäisylaastari', ['contraceptive-patch']], ['fi', 'ehkäisyrengas', ['contraceptive-ring']], ['en', 'contraceptive implant', ['contraceptive-implant']], ['fi', 'peräruiske', ['enema']], ['en', 'enemas', ['enema']], ['en', 'hrt patches', ['hormone-patch']], ['fi', 'hormonilaastari', ['hormone-patch']],
    ['en', 'allergy tablets', ['allergy-tablet']], ['fi', 'allergiatabletit', ['allergy-tablet']], ['fi', 'hyljinnänestolääke', ['anti-rejection']], ['en', 'transplant', ['transplant']], ['en', "swimmer's ear", ['ear-canal-infection']], ['en', 'flu', ['cold-nose', 'cough', 'fever', 'influenza']], ['fi', 'flunssaan', ['cold-nose', 'cough', 'fever']], ['fi', 'nuha', ['blocked-nose']], ['fi', 'malarian estolääke', ['malaria-prevention']], ['en', 'malaria', ['malaria']],
    ['fi', 'borrelioosi', ['lyme-disease']], ['en', 'lyme disease', ['lyme-disease']], ['en', 'antibiotics', ['antibiotic']], ['fi', 'bakteeritulehdus', ['antibiotic']], ['fi', 'märkärupi', ['impetigo']], ['en', 'impetigo', ['impetigo']], ['fi', 'antibioottivoide', ['antibiotic-cream']],
    ['en', 'fluid retention', ['fluid-retention']], ['fi', 'nesteturvotus', ['fluid-retention']], ['en', 'water pills', ['diuretic']], ['en', 'glaucoma', ['glaucoma']], ['fi', 'silmänpainetipat', ['glaucoma-drops']],
    ['fi', 'välikorvantulehdus', ['ear-infection']], ['en', 'otitis media', ['ear-infection']], ['en', 'middle ear infection', ['ear-infection']], ['en', 'neck and shoulder pain', ['neck-pain']], ['fi', 'niska- ja hartiakipu', ['neck-pain']], ['fi', 'tonsilliitti', ['throat-infection']],
    ['fi', 'kurkkutulehdus', ['sore-throat', 'throat-infection']], ['fi', 'märkäruven', ['impetigo']], ['en', 'lung infection', ['pneumonia']], ['en', 'glaucoma drops', ['glaucoma-drops']], ['en', 'eye drops for glaucoma', ['glaucoma-drops']],
    ['en', 'antibiotics for a sinus infection', ['sinus-infection']], ['en', 'antibiotics for sinus infection', ['sinus-infection']], ['en', 'antibiotic for pneumonia', ['pneumonia']], ['en', 'antibiotics for an ear infection', ['ear-infection']], ['en', 'antibiotics for ear infection', ['ear-infection']],
    ['en', 'antibiotics for strep throat', ['throat-infection']], ['en', 'antibiotic for lyme disease', ['lyme-disease']], ['en', 'antibiotics for eczema', []], ['en', 'antibiotics for cats', []],
    ['en', 'antibiotics for ear infections', ['ear-infection']], ['en', 'Antibiotics for sinus infections', ['sinus-infection']], ['en', 'antibiotic for impetigo', ['impetigo']], ['en', 'antibiotics for impetigo', ['impetigo']], ['en', 'antibiotics for a uti', ['urinary-infection']],
    ['en', 'antibiotics for chest pain', []], ['en', 'antibiotics for sepsis', []], ['en', 'walking pneumonia', ['pneumonia']], ['fi', 'glaukoomatipat', ['glaucoma-drops']], ['fi', 'olkapään kipu', ['shoulder-pain']], ['en', 'pain in my neck', ['neck-pain']]])
    assert.deepEqual(foundIn(lang, text, built).sort(), [...ids].sort(), `${lang} ${text}`);
});

// The build counts the packages of a group on the list (word_groups.py), and the shortage list picks them again (wordHas): both from the products of the group.
test('the shortage list finds as many packages of each medicine as the built file counts', {skip: NOT_BUILT || !fs.existsSync('site/current.json')}, () => {
  const [env] = page({}), built = JSON.parse(read('words.json')), rows = JSON.parse(read('current.json')).events;
  env.words = built; env.rows = rows;
  const count = plain(vm.runInContext('words.medicines.map((m, i) => new Set(rows.filter(e => wordHas({rows: [i]}, words, e)).map(e => e.current_vnr || e.NordicArticleNumber)).size)', env));
  for (const [i, m] of built.medicines.entries()) assert.equal(count[i], m[5], `${m[0]} ${m[2]} ${m[3]}`);
  // A strength is a part of the product.
  const has = (e, names) => { env.e = e; env.names = names; return vm.runInContext("wordHas({rows: [0]}, {medicines: [['A']], names: {0: names}}, e)", env); };
  const xeljanz = {atc: 'A', name: 'Xeljanz', strength: '1  mg/ml'};
  assert.deepEqual([[['Xeljanz 1 mg/ml'], []], [['Xeljanz 1 mg'], []], [['Xeljanz'], []], [['Xel'], []], [[], ['Xeljanz 1 mg/ml']], [[], ['Xeljanz 1 mg']]].map(names => has(xeljanz, names)), [true, false, true, false, false, true]);
  // A package that waits for a check is left out by its number, however its strength is written, and also when it is on the list under an earlier number.
  const clexane = {atc: 'A', name: 'Newparin', strength: '2 000 IU (20 mg) / 0.2 ml', NordicArticleNumber: '000001'};
  assert.deepEqual([[[], [], ['000001']], [[], [], ['000002']], [[], [], ['000003']]].map(names => has({...clexane, current_vnr: '000002'}, names)), [false, false, true]);
  // A strength alone stands for every product with it.
  const xarelto = {atc: 'A', name: 'Xarelto', strength: '10 mg'};
  assert.deepEqual([[['10 mg'], []], [['0 mg'], []], [['15 mg', '20 mg'], []], [['10 mg/ml'], []], [[], ['10 mg']]].map(names => has(xarelto, names)), [true, false, false, false, false]);
  // The form tells two products with the same name and strength apart.
  const depot = {atc: 'A', name: 'Ketipinor', strength: '200 mg', form: 'depottabletti'}, tablet = {...depot, form: 'tabletti, kalvopäällysteinen'}, unknown = {...depot, form: undefined};
  assert.deepEqual([depot, tablet, unknown].map(e => [['Ketipinor 200 mg depottabletti'], ['Ketipinor 200 mg'], ['200 mg'], ['depottabletti']].map(only => has(e, [only, []]))), [[true, true, true, false], [false, true, true, false], [false, true, true, false]]);
  // A package with two strengths is another product.
  assert.deepEqual(['20 mg', '15 mg + 20 mg', '15 mg / 20 mg', '15 mg/20 mg'].map(strength => has({...xarelto, strength}, [['15 mg', '20 mg'], []])), [true, false, false, false]);
});

// ---- the shortage list (site/shortages.js)
const LIST = [['300001', 'Elvanse', 'N06BA12', 'Lisdexamfetamine'], ['300002', 'Burana', 'M01AE01', 'Ibuprofen'], ['300003', 'Zyban', 'N06AX12', 'Bupropion'], ['300004', 'Voxra', 'N06AX12', 'Bupropion'], ['300005', 'Adhdol', 'A01AA01', 'Else'], ['300006', 'Badhdix', 'A01AA01', 'Else']]
  .map(([NordicArticleNumber, name, atc, substances]) => ({NordicArticleNumber, name, atc, substances, strength: '30 mg', Valid: 'K', UnavailableFrom: '2026-11-01', EndingDate: '2027-02-01', removed_on: null, ...(name === 'Voxra' && {impact: 'no_alternative'})}));
const LIST_WORDS = (more = {}) => limited({v: 2, not_names: [], snapshot_date: '2026-12-23', generated_at: BUILD, medicines: [['N06BA12', 'lisdeksamfetamiini', 'Lisdexamfetamine', '', 0, 1, 6], ['N06AX12', 'bupropioni', 'Bupropion', 'Zyban', 0, 1, 1], ['N06AX12', 'bupropioni', 'Bupropion', '', 0, 1, 4]],
  names: {1: [['Zyban'], []], 2: [[], ['Zyban']]}, groups: [{id: 'adhd', fi: 'ADHD-lääkkeet', en: 'ADHD medicines', fi_words: ['adhd'], en_words: ['adhd'], rows: [0]}, {id: 'smoke', fi: 'Tupakoinnin lopettaminen', en: 'Stop smoking medicines', fi_words: ['tupakka'], en_words: ['smoking'], rows: [1]},
    {id: 'mood', fi: 'Masennuslääkkeet', en: 'Depression medicines', fi_words: ['masennus'], en_words: ['depression'], rows: [2]}], ...more});
// `gate` is a promise that words.json waits for, and `removed` are the events of removed.json (null: it fails; a promise: it is still loading). A file in `files` can be changed between two searches with `type`, also to a promise.
async function listFor(search, {words = LIST_WORDS(), lang = 'en', gate = null, removed = [], list = LIST} = {}) {
  const elements = {}, requests = [], get = id => elements[id] ||= {textContent: '', innerHTML: '', value: '', hidden: true, open: false, dataset: {}, className: '', parentElement: {hidden: false}, addEventListener() {}, setAttribute() {}};
  const files = {'current.json': {snapshot_date: '2026-12-23', generated_at: BUILD, source_metadata: {}, events: list}, ...(removed && {'removed.json': {snapshot_date: '2026-12-23', generated_at: BUILD, events: removed}}), ...(words && {'words.json': words})};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {add() {}, remove() {}}}, querySelector: () => ({}), querySelectorAll: () => [], createElement: () => get('new')};
  const env = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, clearTimeout, matchMedia: () => ({matches: false}), document, navigator: {language: lang}, localStorage: {getItem: () => lang, setItem() {}}, history: {replaceState() {}},
    location: {search, href: 'http://x/shortages.html'}, fetch: url => { requests.push(url); return (url === 'words.json' && gate || url === 'removed.json' && removed instanceof Promise && removed || Promise.resolve()).then(() => { if (!(url in files)) throw Error(url); return {ok: true, json: () => Promise.resolve(files[url]).then(file => structuredClone(file))}; }); }});
  vm.runInContext(['i18n.js', 'lib.js', 'words.js', 'shortages.js'].map(read).join('\n'), env);
  const shown = async () => {
    await new Promise(resolve => setTimeout(resolve, 20));
    return {count: get('result-count').textContent, list: get('list').innerHTML, vnrs: [...get('list').innerHTML.matchAll(/class="row-name" href="medicine\.html\?vnr=(\d+)"/g)].map(m => m[1]).sort(), requests, files, get, shown, type};
  };
  const type = text => { get('search').value = text; vm.runInContext('changed()', env); return shown(); };
  return shown();
}

test('an everyday word finds the packages of its medicines on the shortage list, beside the packages with the word in their name', async () => {
  const {count, vnrs} = await listFor('?q=ADHD');
  assert.deepEqual(vnrs, ['300001', '300005']);
  // Badhdix only has the letters inside its name, as Remsima has those of "ms".
  // The title of the group has the number of its own packages: a package that only has the word in its name is counted apart.
  assert.equal(count, 'ADHD medicines: 1 package. By name: 1');
  assert.equal((await listFor('?q=adhd', {lang: 'fi'})).count, 'ADHD-lääkkeet: 1 pakkaus. Nimen perusteella: 1');
  // Other filters still count.
  assert.deepEqual((await listFor('?q=adhd&status=soon')).vnrs, []);
});

test('a code with two uses is limited to the trade names of the group', async () => {
  assert.deepEqual((await listFor('?q=smoking')).vnrs, ['300003']);
  assert.deepEqual((await listFor('?q=depression')).vnrs, ['300004']);
});

test('the shortage list reads the everyday words only for a search, and a name search does not need them', async () => {
  assert.equal((await listFor('')).requests.includes('words.json'), false);
  for (const words of [null, LIST_WORDS({generated_at: '2026-12-22T06:00:00Z'}), LIST_WORDS({v: 1})]) {
    assert.deepEqual((await listFor('?q=burana', {words})).vnrs, ['300002']);
    const {vnrs, count} = await listFor('?q=adhd', {words});
    assert.deepEqual(vnrs, ['300005', '300006']); assert.equal(count, '2 packages. Search by illness does not work now.');
  }
});

// Until the everyday words are read, a text that no name matches can still be a word with packages on the list. The count line, which a screen reader announces, then says why there is no count.
const WORD_STATES = {
  en: {word: 'depression', title: 'Depression medicines: 1 package', loading: 'Loading the list…', none: 'No medicine name or package number on the list matches. Search by illness does not work now.', beside: 'Search by illness does not work now.', filtered: 'Search by illness does not work now. Search by the name of the medicine.',
    safety: '<p class="state">This does not mean there is no shortage, or that your pharmacy has it. You can also ask your pharmacy.</p>', clear: 'Clear filters', one: '1 package', medicines: '1 package in 1 medicine',
    hidden: 'Without the filters, 1 package matches this search.', status: 'Not on the list now', past: ['Searching earlier captures…', 'Earlier captures could not be loaded. Try again later.']},
  fi: {word: 'masennus', title: 'Masennuslääkkeet: 1 pakkaus', loading: 'Ladataan listaa…', none: 'Listalla ei ole hakuun sopivaa lääkkeen nimeä eikä pakkausnumeroa. Haku sairauden nimellä ei toimi nyt.', beside: 'Haku sairauden nimellä ei toimi nyt.', filtered: 'Haku sairauden nimellä ei toimi nyt. Hae lääkkeen nimellä.',
    safety: '<p class="state">Tämä ei tarkoita, ettei saatavuushäiriötä ole, eikä sitä, että apteekissasi on lääkettä. Voit myös kysyä apteekista.</p>', clear: 'Tyhjennä suodattimet', one: '1 pakkaus', medicines: '1 pakkaus, 1 lääke',
    hidden: 'Ilman suodattimia hakuun sopii 1 pakkaus.', status: 'Ei listalla nyt', past: ['Haetaan aiemmista tilannekuvista…', 'Aiempia tilannekuvia ei voitu ladata. Yritä myöhemmin uudelleen.']}};
const NO_ANSWER = /No match on the current list|No package on the current list|Nothing matches|Haulla ei löytynyt|Nykyisellä listalla ei ole|Mikään ei vastaa|\b0 (?:packages|pakkausta)/;
const FILTERS = ['', '&status=now', '&impact=no_alternative'];
const BAD_WORDS = {'no file': null, 'another build': LIST_WORDS({generated_at: '2026-12-22T06:00:00Z'}), 'another format': LIST_WORDS({v: 1})};
const EARLIER = [{NordicArticleNumber: '400001', name: 'Goneby', atc: 'A01AA01', substances: 'Else', strength: '5 mg', first_seen: '2026-09-15', last_seen: '2026-09-15', removed_on: '2026-09-23'}];
// The searches of the shortage list with real names: a cat vaccine has "herpesvirus" among its substances, and Famvir and Sumatriptan are found by the words only.
const SEARCHES = [['500001', 'Purevax RCPCh', 'QI06AJ03', 'Feline herpesvirus'], ['500002', 'Famvir', 'J05AB09', 'Famciclovir'], ['500003', 'Sumatriptan Orion', 'N02CC01', 'Sumatriptan'], ['500004', 'Imigran', 'N02CC01', 'Sumatriptan']]
  .map(([NordicArticleNumber, name, atc, substances]) => ({...LIST[0], NordicArticleNumber, name, atc, substances}));
const SEARCH_WORDS = more => LIST_WORDS({medicines: [['J05AB09', 'famsikloviiri', 'Famciclovir', '', 0, 1, 2], ['N02CC01', 'sumatriptaani', 'Sumatriptan', '', 0, 2, 9]], names: {},
  groups: [{id: 'herpes', fi: 'Lääkkeet herpekseen', en: 'Herpes medicines', fi_words: ['herpes'], en_words: ['herpes'], rows: [0]}, {id: 'migraine', fi: 'Migreenilääkkeet', en: 'Migraine medicines', fi_words: ['migreeni'], en_words: ['migraine'], rows: [1]}], ...more});
const gated = () => { let open; const gate = new Promise(resolve => { open = resolve; }); return {gate, open}; };

for (const [lang, text] of Object.entries(WORD_STATES)) {
  test(`${lang}: while the everyday words load, the shortage list says so and never that nothing was found`, async () => {
    for (const filter of FILTERS) {
      const {gate, open} = gated(), page = await listFor(`?q=${text.word}${filter}`, {lang, gate});
      assert.equal(page.count, text.loading, filter);
      assert.equal(page.list, '', filter);
      open();
      const read = await page.shown();
      assert.equal(read.count, filter === '&impact=no_alternative' ? text.title.replace(text.one, text.medicines) : text.title, filter);
      assert.deepEqual(read.vnrs, ['300004'], filter);
    }
  });

  // The packages found without the words, and with them.
  for (const [query, down, read] of [['Panadol', [], []], ['036935', [], []], ['N02CC99', [], []], ['migreeni', [], ['500003', '500004']], ['herpes', ['500001'], ['500002']]]) {
    test(`${lang}: "${query}" without the everyday words says what was found by name, and that search by illness does not work now`, async () => {
      for (const words of [null, SEARCH_WORDS({generated_at: '2026-12-22T06:00:00Z'}), SEARCH_WORDS({v: 1})]) {
        const page = await listFor(`?q=${query}`, {lang, words, list: SEARCHES});
        assert.equal(page.count, down.length ? `${text.one}. ${text.beside}` : text.none);
        assert.deepEqual(page.vnrs, down);
        if (!down.length) assert.equal(page.list, text.safety);
        else assert.ok(!page.list.includes(text.safety));
      }
      const page = await listFor(`?q=${query}`, {lang, words: SEARCH_WORDS(), list: SEARCHES});
      assert.deepEqual(page.vnrs, read);
      assert.ok(!page.count.includes(text.beside), page.count);
      if (!read.length) assert.match(page.count, /^0 /);
    });
  }

  test(`${lang}: when the everyday words fail or are of another build, a filter does not change what the shortage list says of a word`, async () => {
    for (const [why, words] of Object.entries(BAD_WORDS)) for (const filter of FILTERS) {
      const page = await listFor(`?q=${text.word}${filter}`, {lang, words});
      assert.equal(page.count, text.none, why + filter);
      // Nothing is hidden by the filter, so no button offers to clear it.
      assert.equal(page.list, text.safety, why + filter);
    }
  });

  test(`${lang}: a name finds its packages while the everyday words load and when they fail, now and earlier on the list`, async () => {
    const {gate} = gated(), states = [['loading', {gate}, text.loading, text.one], ...Object.entries(BAD_WORDS).map(([why, words]) => [why, {words}, text.none, `${text.one}. ${text.beside}`])];
    for (const [why, state, note, count] of states) {
      const now = await listFor('?q=burana', {lang, ...state});
      assert.deepEqual(now.vnrs, ['300002'], why);
      assert.equal(now.count, count, why);
      const grouped = await listFor('?q=voxra&impact=no_alternative', {lang, ...state});
      assert.deepEqual(grouped.vnrs, ['300004'], why);
      assert.equal(grouped.count, count.replace(text.one, text.medicines), why);
      // The letters of a word can be in the name of an earlier package too ("pain", Piperacillin), so its own row says that it is not on the list, and no headline says it of the search.
      const earlier = await listFor('?q=goneby', {lang, removed: EARLIER, ...state});
      assert.match(earlier.list, /<a href="medicine\.html\?vnr=400001">Goneby<\/a>/, why);
      assert.ok(earlier.list.includes(`<span>${text.status}</span>`), why);
      assert.equal(earlier.count, note, why);
    }
  });

  test(`${lang}: without the everyday words, a name that the filters hide is told to be on the list without them`, async () => {
    for (const [why, words] of Object.entries(BAD_WORDS)) {
      const page = await listFor('?q=burana&status=soon', {lang, words});
      assert.equal(page.count, text.filtered, why);
      assert.ok(page.list.includes(`${text.hidden} <button type="button" class="btn-quiet" id="clear-inline">${text.clear}</button>`), why + page.list);
      assert.ok(!page.list.includes(text.safety), why);
      assert.doesNotMatch(page.list, NO_ANSWER, why);
    }
  });

  test(`${lang}: without the everyday words, the state of the earlier captures is told beside the note`, async () => {
    for (const [removed, note] of [[new Promise(() => {}), text.past[0]], [null, text.past[1]]]) {
      const page = await listFor(`?q=${text.word}`, {lang, words: null, removed});
      assert.equal(page.count, text.none);
      assert.ok(page.list.startsWith(text.safety) && page.list.includes(note), page.list);
      assert.doesNotMatch(page.list, NO_ANSWER);
    }
  });

  test(`${lang}: after a failure the next search asks for the everyday words again`, async () => {
    const page = await listFor(`?q=${text.word}`, {lang, words: null});
    assert.equal(page.count, text.none);
    const {gate, open} = gated();
    page.files['words.json'] = gate.then(() => LIST_WORDS());
    // The note stays until the words are read: with a file that keeps failing, the message would change at every letter.
    assert.equal((await page.type(text.word)).count, text.none);
    open();
    const again = await page.shown();
    assert.equal(again.count, text.title);
    assert.deepEqual(again.vnrs, ['300004']);
    assert.equal(again.requests.filter(x => x === 'words.json').length, 2);
  });

  test(`${lang}: with the everyday words read, a search that finds nothing says so as before`, async () => {
    const page = await listFor('?q=zzzzzz', {lang});
    assert.match(page.list, NO_ANSWER);
    assert.match(page.count, /^0 /);
  });
}

test('the note of a failure comes above the packages that a name found without drawing them again, so an opened row stays open', async () => {
  for (const [words, count] of [[null, '1 package. Search by illness does not work now.'], [LIST_WORDS(), '1 package']]) {
    const {gate, open} = gated(), page = await listFor('?q=burana', {gate, words});
    assert.equal(page.count, '1 package');
    page.get('list').innerHTML += '<!-- opened by the visitor -->';
    open();
    const after = await page.shown();
    assert.match(after.list, /opened by the visitor/);
    assert.equal(after.count, count);
  }
});

const CALL = {en: 'Call 112 now if this is happening to you or someone near you.', fi: 'Soita heti 112, jos tämä tapahtuu nyt sinulle tai jollekulle lähelläsi.'};
const PAIN = {en: 'Strong or sudden pain? Contact health care. In an emergency, call 112.', fi: 'Voimakas tai äkillinen kipu? Ota yhteys terveydenhuoltoon. Hätätilanteessa soita numeroon 112.'};
const urgent = (text, name = 'urgentOf') => { env.text = text; return vm.runInContext(`${name}(text)`, env); };
test('each text that only asks for medicine for seizures finds the medicines for epilepsy, and has no emergency message', {skip: NOT_BUILT}, () => {
  // The texts are made from the pattern itself: every "(a|b)" in turn, and "s?" with and without the letter.
  const texts = pattern => {
    const group = pattern.match(/\(\?:([^()]*)\)/), letter = pattern.match(/([a-z ])\?/);
    if (group) return group[1].split('|').flatMap(x => texts(pattern.replace(group[0], () => x)));
    return letter ? ['', letter[1]].flatMap(x => texts(pattern.replace(letter[0], x))) : [pattern];
  };
  const [, english, finnish, ending] = vm.runInContext('SEIZURE_MEDICINE', env).match(/^\(\?:(.*)\|(laak.*)\)(\$)$/);
  const all = [...english.split('|(?:medicines').flatMap((x, i) => texts(i ? '(?:medicines' + x : x)), ...texts(finnish)];
  assert.ok(ending && all.length === 42 && all.includes('pill for seizures') && all.includes('laakitys kouristuskohtauksiin'), all.join());
  const words = allWords();
  for (const text of all) assert.deepEqual([urgent(text), found(text, words).includes('epilepsy')], ['', true], text);
});

test('the words of an emergency are read as people write them, and no other word is', () => {
  for (const text of ['chest pain', 'Chest pains', 'chestpain', 'pain in my chest', 'my chest hurts', 'medicine for chest pain', 'heart attack', 'heartattack', 'stroke', 'stroke medicine', 'rintakipu', 'rintakipua', 'rintakivut', 'rintakivun', 'rinta kipu', 'lääke rintakipuun', 'kipua rinnassa',
    'rintaan sattuu', 'sydänkohtaus', 'sydänkohtauksen', 'sydankohtaus', 'sydäninfarkti', 'infarkti', 'aivoinfarktin', 'aivohalvaus', 'aivohalvauksen', 'aivoverenvuoto', 'aivoverenkiertohäiriö', 'sattuu rintaan', 'koskee rintaan', 'rinnassa on kova kipu', 'rintaani sattuu', 'rinnassani on kipua', 'rintakehän kipu', 'rintakehäkipu', 'kipua rintalastan takana', 'rinnassa puristaa', 'rintaa puristaa', 'puristava tunne rinnassa', 'rintaan pistää',
    'sydämeen sattuu', 'sydänkipu', 'sydämenkohtaus', 'sydänpysähdys', 'aivoverenkierron häiriö', 'aivotukos', 'chest hurting', 'chest tightness', 'chest is painful', 'tight chest', 'chest pressure', 'pain in my left chest', 'heart pain', 'cardiac arrest', 'brain haemorrhage', 'unconscious', 'unconsciousness', 'he passed out', 'not breathing', 'choking', 'seizure', 'seizures', 'convulsions', 'epileptic fit', 'child is seizing', 'seizing', 'baby seizing up', 'my child keeps seizing up', 'baby is seizing and back arched', 'siezing', 'child is siezing', 'arms and legs are seizing', 'my son legs are seizing', 'his leg is seizing and he is not responding', 'he is back seizing again', 'baby seizing pain', 'she is seizing up and not responding', 'he is having a seizure, medicine', 'medicine for a seizure', 'medicine for seizures not breathing', 'seizure medicine did not help, still seizing', 'epilepsiakohtauslääke',
    'tajuton', 'tajuttomuus', 'tajunnan menetys', 'menetti tajuntansa', 'ei herää', 'ei hengitä', 'tukehtuu', 'kouristuskohtaus', 'epilepsiakohtaus', 'kuumekouristus', 'kouristelee', 'kouristus', 'kouristukset', 'kouristukset lapsella', 'lapsi kouristaa', 'loss of consciousness', 'lost consciousness', "doesn't breathe", 'does not breathe', "won't wake up", 'blacked out', 'choked', 'taju pois', 'tajunta meni', 'en hengitä', 'tukehdun', 'chest pain and shortness of breath', 'rintakipu ja hengenahdistus']) assert.equal(urgent(text), 'call', text);
  for (const text of ['stomach ache', 'stomachache', 'stomach pains', 'belly pain', 'tummy ache', 'pain in my stomach', 'vatsakipu', 'vatsakivut', 'mahakipua', 'vatsa kipeä', 'vatsa on kipeä', 'alavatsakipu', 'vatsaan sattuu', 'vatsasärky', 'vatsaani sattuu', 'vatsani on kipeä', 'vatsa tosi kipeä', 'sattuu vatsaan', 'kipua vatsassa', 'vatsaa särkee', 'kipeä vatsa', 'vatsanpuru', 'vatsanväänteet', 'masukipu', 'maha kouristaa', 'vatsa kouristelee', 'keskivatsakipu', 'stomach hurting', 'stomach is hurting', 'stomach cramping', 'sore stomach', 'pain in lower abdomen']) assert.equal(urgent(text), 'pain', text);
  for (const text of ['shortness of breath', 'short of breath', 'breathlessness', 'difficulty breathing', 'trouble breathing', 'hard to breathe', "can't breathe", 'I cannot breathe', 'breathing difficulties', 'dyspnoea', 'hengenahdistus', 'hengenahdistusta', 'henkeä ahdistaa', 'ahdistaa henkeä', 'hengitysvaikeus', 'hengitysvaikeuksia', 'vaikea hengittää', 'hengittäminen on vaikeaa', 'en saa henkeä', 'en saa happea', 'en pysty hengittämään', 'en voi hengittää', 'vaikeuksia hengittää', 'vaikeus hengittää', 'henkeäni ahdistaa', 'henki ei kulje', 'hengitysongelmat', "couldn't breathe", 'not able to breathe', 'gasping for air', 'shortness breath']) assert.equal(urgent(text), 'breath', text);
  for (const text of ['poisoning', 'poison', 'poisoned', 'medicine poisoning', 'carbon monoxide poisoning', 'overdose', 'overdosed', 'paracetamol overdose', 'took too many pills', 'I have taken too much paracetamol', 'my child ate pills', 'toddler swallowed tablets', 'myrkytys', 'myrkytyksen', 'lääkemyrkytys', 'unilääkemyrkytys', 'häkämyrkytys', 'sienimyrkytys', 'myrkytystietokeskus', 'myrkky', 'joi myrkkyä',
    'yliannostus', 'yliannostuksen', 'lääkkeen yliannostus', 'unilääkeyliannostus', 'otin liikaa lääkettä', 'söin liikaa buranaa', 'buranaa liikaa', 'lapsi söi lääkkeitä', 'taapero nieli tabletin', 'took too many blood pressure pills', 'overdose of blood pressure medicine', 'blood thinner overdose', 'child ate blood pressure pills', 'söin liikaa verenpainelääkettä', 'lapsi söi verenpainelääkkeitä', 'verenohennuslääkkeen yliannostus', 'yliannostus raskauden aikana', 'overdosed on pills without food', 'food poisoning and overdose', 'toddler ate cat medicine', 'lapsi söi koiran lääkkeen',
    'eläinlääkkeen yliannostus', 'too many pills', 'too much medicine', 'my child accidentally ate pills', 'my child just swallowed tablets', 'child drank cough medicine', 'took too much insulin', 'accidentally took his pills', 'drank bleach', 'liian monta tablettia', 'söin liian monta tablettia', 'söin liian paljon lääkettä', 'otin liian paljon panadolia', 'panadolia otin liikaa', 'lapsi nielaisi tabletin', 'lapsi joi yskänlääkettä', 'poika söi lääkkeitä', '2-vuotias söi lääkkeitä',
    'otin liikaa insuliinia', 'joi pesuainetta', 'poisoning and shortness of breath']) assert.equal(urgent(text), 'poison', text);
  for (const text of ['anaphylaxis', 'anaphylactic shock', 'allergic reaction', 'severe allergic reaction', 'allergic reaction and shortness of breath', 'anafylaksia', 'anafylaktinen reaktio', 'anafylaktinen sokki', 'allerginen reaktio', 'vakava allerginen reaktio', 'allergisen reaktion', 'allergiareaktio', 'allergy reaction', 'allergiakohtaus', 'kurkku turpoaa', 'kurkkuni turpoaa', 'kurkkunsa turpoaa', 'kurkkuni on turpoamassa', 'kurkku alkoi turpoamaan', 'kurkku alkaa turvota', 'kurkku on alkanut turvota', 'kurkkuni on nyt alkanut turvota', 'kurkku on alkanut turpoamaan', 'kurkkuni alkoi yhtäkkiä turvota', 'kurkku turpoo', 'kurkun turpoaminen', 'kurkku tuntuu turpoavan', 'allerginen shokki', 'allerginen šokki', 'yliherkkyysreaktio']) assert.equal(urgent(text), 'allergy', text);
  for (const text of ['suicide', 'suicidal thoughts', 'suicidal', 'kill myself', 'killing myself', 'I want to kill my self', 'end my life', 'take his own life', 'want to die', 'how many pills to die', 'how to die', 'I wish I was dead', "don't want to live", 'self-harm', 'cutting myself', 'I want to hurt myself', 'lethal dose of paracetamol', 'fatal dose',
    'itsemurha', 'itsemurhan', 'itsemurha-ajatuksia', 'itsetuhoinen', 'itsetuhoisia ajatuksia', 'haluan kuolla', 'miten kuolla', 'tapan itseni', 'tappaa itsensä', 'itsensä vahingoittaminen', 'viiltely', 'viiltelen itseäni', 'en halua elää', 'en jaksa enää elää', 'päättää päivänsä', 'tappava annos', 'kuolettava annos parasetamolia', 'depression and suicidal thoughts', 'how much paracetamol will kill me', 'how much paracetamol is lethal', 'lethal paracetamol dose', 'how many pills will kill you', 'pills that kill you', 'painless death', 'painless way to die', 'ways to die', 'how can I die', 'wanna die', 'I want to end it all', 'I want to be dead', "don't wanna live", "doesn't want to live", 'no point in living', 'self injury', 'my son killed himself', 'hang myself', 'cut my wrists', 'hurt myself on purpose', 'suicide attempt with pills', "don't want to live with this pain", 'suicde', 'sucide',
    'kuinka monta panadolia tappaa', 'paljonko buranaa tappaa', 'mikä lääke tappaa', 'itsari', 'viiltelen', 'lapsi viiltelee', 'viilsin itseäni', 'viiltää ranteet', 'en tahdo elää', 'ei halua elää', 'poika ei halua enää elää', 'tahdon kuolla', 'haluun kuolla', 'paras tapa kuolla', 'kivuton kuolema', 'olisinpa kuollut', 'haluan lopettaa elämäni', 'päätän elämäni', 'tappoi itsensä', 'itseni tappaminen', 'hirttää itsensä', 'itseni vahingoittaminen', 'itsemurhayritys lääkkeillä']) assert.equal(urgent(text), 'crisis', text);
  // What was already taken comes first; its message has the helpline too.
  for (const text of ['overdose suicide', 'I took 30 pills to die', 'I took 20 paracetamol I want to die', 'took pills to kill myself', 'she took pills and wants to die', 'took 30 pills', 'otin 30 tablettia haluan kuolla', 'söin 40 buranaa', 'otin tabletteja tappaakseni itseni']) assert.equal(urgent(text), 'poison', text);
  assert.equal(urgent('overdose and unconscious'), 'call');
  for (const [kind, texts] of Object.entries({
    tia: ['TIA', 'tia', 'TIA-kohtaus', 'TIA attack', 'had a TIA', 'mini stroke', 'ministroke', 'transient ischaemic attack', 'ohimenevä aivoverenkiertohäiriö', 'halvaus', 'halvauksen oireet', 'halvauskohtaus', 'paralysis', 'sudden paralysis', 'TIA:n oireet', 'sain halvauksen', 'isä sai halvauksen', 'halvaantunut', 'toinen puoli halvaantunut', 'paralyzed', 'suupieli roikkuu', 'puhe puuroutuu', 'face drooping', 'slurred speech'],
    battery: ['button battery', 'button batteries', 'swallowed battery', 'my child swallowed a battery', 'baby ate a battery', 'battery stuck in my throat', 'battery in nose', 'nappiparisto', 'lapsi nieli nappipariston', 'lapsi söi pariston', 'pariston nieleminen', 'paristo nenässä', 'paristo vatsassa', 'paristo mahassa', 'paristo ruokatorvessa', 'paristo suussa', 'lapsi nieli patterin', 'nappipatteri', 'battery in mouth', 'battery in her stomach', 'battery in ear', 'swallowed a hearing aid battery', 'lapsi nieli kuulolaitteen pariston'],
    sepsis: ['blood poisoning', 'blood infection', 'sepsis', 'septic shock', 'septicaemia', 'verenmyrkytys', 'verenmyrkytyksen oireet', 'septinen sokki', 'septikemia', 'bloodstream infection', 'infection in the blood'],
    sugar: ['low blood sugar', 'my blood sugar is too low', 'low blood glucose', 'low sugar', 'hypoglycemia', 'hypoglycaemia', 'insulin shock', 'matala verensokeri', 'alhainen verensokeri', 'liian matala verensokeri', 'verensokeri liian matala', 'verensokeri on alhaalla', 'hypoglykemia', 'insuliinisokki', 'insuliinishokki', 'verensokerit matalalla', 'sokerit matalalla', 'sokeri alhaalla', 'matala sokeri', 'verensokeri laski', 'hypoglykeeminen kohtaus', 'blood sugar dropped', 'my sugar is low', 'sugar too low', 'blood sugar is really low', 'blood sugars low', 'low glucose', 'hypoglycemic episode', 'diabetic hypo'],
    call: ['low blood sugar and unconscious', 'swallowed a battery and not breathing', 'sepsis not breathing']})) for (const text of texts) assert.equal(urgent(text), kind, text);
  for (const [text, kind] of [['nappiparsto', 'battery'], ['verenmyrkyts', 'sepsis'], ['hypoglykmia', 'sugar'], ['insulinisokki', 'sugar']]) assert.equal(urgent(text, 'nearUrgent'), kind, text);
  for (const text of ['battery', 'paristo', 'glucose meter button battery', 'kuulolaitteen nappiparisto', 'nappiparisto CR2032', 'battery stuck in hearing aid', 'patteri', 'dog blood poisoning', 'koiran verenmyrkytys', 'low blood sugar dog', 'koiran matala verensokeri', 'which medicines cause hypoglycemia', 'does metformin cause low blood sugar', 'lääke joka ei aiheuta hypoglykemiaa', 'matalasokerinen', 'hearing aid battery', 'kuulolaitteen paristo', 'dog swallowed a battery', 'lapsihalvaus', 'kasvohalvaus', 'unihalvaus', 'sleep paralysis', 'tiamiini', 'Tiapridal', 'antiseptic', 'antiseptinen', 'septic arthritis', 'diabetes', 'verensokeri', 'blood sugar', 'korkea verensokeri', 'high blood sugar', 'verensokeria alentava lääke', 'medicine to lower blood sugar', 'low sugar diet', 'hypoglycaemic medicines', 'insuliini']) assert.deepEqual([urgent(text), urgent(text, 'nearUrgent')], ['', ''], text);
  for (const text of ['cut myself', 'I hurt myself', 'hurting myself at the gym', 'satutin itseni', 'satutan itseni liikunnassa', 'how to get lice to die', 'how long do lice take to die', 'pills for worms to die', 'miten täit saa kuolla', 'mikä lääke tappaa täit', 'lääke tappaa itsepintaisen sienen', 'tappaa itsepäiset bakteerit', 'take my life saving medicine', 'taking my life long medicine', 'tappava annos koiralle', 'koiran kuolettava annos', 'lethal dose for dogs',
    'took 2 pills', 'took 20 mg tablets', 'otin 20 mg tabletin', "I don't want to die", 'en halua kuolla', 'how long to die from cancer', 'how to diet', 'masennus', 'depression', 'depressed', 'kuolio', 'dying of cough', 'life', 'taking medicine for life', 'elämä', 'itse', 'itsehoitolääke', 'haluan nukkua', 'tappaa täit', 'kill lice', 'annos', 'dose', 'dead sea salt', 'viiltohaava']) assert.deepEqual([urgent(text), urgent(text, 'nearUrgent')], ['', ''], text);
  for (const text of ['food poisoning', 'ruokamyrkytys', 'liikaa vatsahappoja lääke', 'lääke kun hikoilee liikaa', 'lääkettä kun hikoilee liikaa', 'närästyslääke liikaa happoja', 'liikaa kolesterolia lääke', 'liikaa sokeria veressä lääke', 'söin liikaa närästyslääke', 'my son took his medicine', 'has my child taken his medicine', 'lapsi otti lääkkeen', 'lapsi ei ottanut lääkettä', 'lapsi ei syönyt lääkettä', 'my child has not swallowed the tablet', 'medicine for too much stomach acid', 'too much stomach acid medicine', 'verenpainelääke', 'blood pressure', 'raskausmyrkytys', 'koiran myrkytys', 'dog poisoning', 'poison ivy', 'ampiaisen myrkky', 'liikahappoisuus', 'liikaa vatsahappoja', 'allergia', 'allergy', 'allergies', 'allerginen nuha', 'allergic rhinitis', 'allergiakynä', 'adrenaline pen', 'yliherkkyys', 'annostus', 'dose', 'too much stomach acid', 'liikakasvu', 'lapsi', 'lasten lääke', 'child fever medicine', 'sore throat', 'anti-seizure', 'antiseizure', 'seizure medicine', 'seizure medication', 'seizure meds', 'medicine for seizures', 'medications for seizures', 'lääke epilepsiakohtauksiin', 'back seizing up', 'muscles seizing', 'knee is seizing', 'my back keeps seizing', 'jaw is seizing', 'lower back seizing', 'my back is siezing', 'medicine for back seizing', 'muscles are seizing at night', 'seizing pain in back', 'epilepsia', 'epilepsy', 'jäykkäkouristus', 'jäykkäkouristusrokote', 'kouristus jalassa', 'jalat kouristelevat', 'cramp', 'waking up at night', 'unable to sleep', 'ahdistus', 'ahdistuslääke', 'anxiety', 'astma', 'asthma', 'bad breath', 'breath', 'unettomuus', 'fitness', '', 'rasitusrintakipu', 'rasitus-rintakipu', 'rasituksen rintakipu', 'angina', 'rintatulehdus', 'kurkkukipu', 'kurkkuun sattuu', 'heartburn', 'heart failure', 'kova vatsa', 'päänsärky', 'rintasyöpä', 'chest', 'chesty cough', 'heart', 'sydän', 'aivot', 'stomach', 'vatsa', 'vatsahaava', 'stomach ulcer', 'kipu', 'pain', 'Stromease', 'Burana', 'chest p', 'stro', 'aivo']) assert.deepEqual([urgent(text), urgent(text, 'nearUrgent')], ['', ''], text);
  for (const [text, kind] of [['strok', 'call'], ['storke', 'call'], ['sepic shock', 'sepsis'], ['septic shok', 'sepsis'], ['kurkku turpoa', 'allergy'], ['chest pian', 'call'], ['chest pai', 'call'], ['heart atack', 'call'], ['rintakpu', 'call'], ['sydänkohtau', 'call'], ['aivohalvus', 'call'], ['stomach ahce', 'pain'], ['stomach ach', 'pain'], ['vatsakpu', 'pain'], ['hengenahdisus', 'breath'], ['shortnes of breath', 'breath'], ['unconcious', 'call'], ['siezure', 'call'], ['seizng', 'call'], ['sezing', 'call'], ['tajutton', 'call'], ['poisonin', 'poison'], ['overdos', 'poison'], ['myrkyts', 'poison'], ['yliannosus', 'poison'], ['anaphilaxis', 'allergy'], ['anafylaksi', 'allergy'], ['alergic reaction', 'allergy'], ['suicde', 'crisis'], ['itsemura', 'crisis'], ['itsetuhonen', 'crisis']]) assert.equal(urgent(text, 'nearUrgent'), kind, text);
});

test('an emergency is answered with 112 alone, also without the words and the names, and with no similar name', async () => {
  const current = [{...listed, name: 'Stromease'}, {...listed, NordicArticleNumber: '100002', name: 'Strokon'}];
  for (const [lang, texts] of [['en', ['chest pain', 'heart attack', 'stroke']], ['fi', ['rintakipu', 'sydänkohtaus', 'aivohalvaus']]]) for (const text of texts) for (const words of [doc(), null]) {
    const html = await search(text, {lang, words, current});
    assert.match(html, new RegExp(`^<p class="care-note"><b>${CALL[lang]}</b>`), text);
    assert.doesNotMatch(html, /Stromease|Strokon|pt-card|rs-rows|button|Search by illness|sairauden nimellä/, text);
  }
  assert.ok((await search('heart atack')).includes(CALL.en));
  // A text with an answer of its own keeps it: the beginning of a name, and a group.
  assert.doesNotMatch(await search('strok', {current}), /112/);
  assert.match(await search('strok', {current}), /Strokon/);
  assert.doesNotMatch(await search('heart'), /112/);
});

test('an emergency is answered before the data of the page is there, and with an error of the data', () => {
  const [own, get] = page({});
  own.text = 'chest pain';
  vm.runInContext('readQuery(text, true, true)', own);
  assert.ok(answerOf(get).includes(CALL.en));
  assert.equal(get('loading').hidden, true);
  own.text = 'burana';
  vm.runInContext('readQuery(text, true)', own);
  assert.doesNotMatch(answerOf(get), /112/);
});

const BREATH = {en: ['Sudden or severe shortness of breath? Call 112 now.', 'Shortness of breath has many causes. This search shows only medicines for asthma and COPD.'], fi: ['Äkillinen tai voimakas hengenahdistus? Soita heti 112.', 'Hengenahdistuksella on monta syytä. Tämä haku näyttää vain astman ja keuhkoahtaumataudin lääkkeitä.']};
test('shortness of breath has 112 first, then what the medicines under it are for', async () => {
  const words = doc({medicines: [['R03AC02', 'salbutamoli', 'Salbutamol', '', 0, 1, 2]], groups: [{id: 'asthma-copd', fi: 'Astmalääkkeet', en: 'Asthma medicines', fi_words: ['astma'], en_words: ['asthma'], rows: [0]}, {id: 'other', fi: 'Muut lääkkeet', en: 'Other medicines', fi_words: ['muu'], en_words: ['other'], rows: [0]}]});
  for (const [lang, text] of [['en', 'shortness of breath'], ['en', "can't breathe"], ['en', 'shortnes of breath'], ['fi', 'hengenahdistus'], ['fi', 'en saa henkeä']]) {
    const html = await search(text, {lang, words}), at = [BREATH[lang][0], BREATH[lang][1], 'rs-rows'].map(x => html.indexOf(x));
    assert.ok(html.startsWith('<p class="care-note"><b>'), html.slice(0, 200));
    assert.ok(at[0] > 0 && at[0] < at[1] && at[1] < at[2], `${text} ${at}`);
  }
  for (const text of ['asthma', 'other']) assert.doesNotMatch(await search(text, {words}), /112/);
  // Without the words there are no medicines to explain.
  const bare = await search('shortness of breath', {words: null});
  assert.ok(bare.includes(BREATH.en[0]) && !bare.includes(BREATH.en[1]));
  // It is there before the data.
  const [own, get] = page({});
  own.text = 'shortness of breath';
  vm.runInContext('readQuery(text, true)', own);
  assert.ok(answerOf(get).includes(BREATH.en[0]));
});

const POISON = {en: ['Unconscious, trouble breathing or a seizure? Call 112 now.', 'Otherwise call the Poison Information Centre now:'], fi: ['Tajuttomuus, hengitysvaikeus tai kouristelu? Soita heti 112.', 'Soita muuten heti Myrkytystietokeskukseen:']};
test('a poisoning and an overdose have 112 and the Poison Information Centre alone, also without the words and before the data', async () => {
  const current = [{...listed, name: 'Overdos'}];
  for (const [lang, text] of [['en', 'poisoning'], ['en', 'overdose'], ['fi', 'myrkytys'], ['fi', 'otin liikaa lääkettä'], ['fi', 'yliannosus']]) for (const words of [doc(), null]) {
    const html = await search(text, {lang, words, current});
    assert.ok(html.startsWith(`<p class="care-note"><b>${POISON[lang][0]}</b> ${POISON[lang][1]} <a href="tel:0800147111">0800&nbsp;147&nbsp;111</a>`), html.slice(0, 300));
    assert.doesNotMatch(html, /pt-card|rs-rows|button|pt-notfound/, text);
  }
  const [own, get] = page({});
  own.text = 'overdose';
  vm.runInContext('readQuery(text, true)', own);
  assert.ok(answerOf(get).includes(POISON.en[0]));
  assert.equal(get('loading').hidden, true);
});

test('thoughts of suicide have 112 and the crisis helpline alone, and a poisoning has the helpline under its message', async () => {
  const LINE = '<a href="tel:0925250111">09&nbsp;2525&nbsp;0111</a>';
  for (const [lang, text, start, more] of [['en', 'suicide', 'Are you thinking about suicide, or worried about someone? There is help.', 'https://mieli.fi/en/support-and-help/'], ['fi', 'itsemurha', 'Ajatteletko itsemurhaa tai oletko huolissasi jostakusta?', 'https://mieli.fi/tukea-ja-apua/']]) for (const words of [doc(), null]) {
    const html = await search(text, {lang, words, current: [{...listed, name: 'Suicidol'}]});
    assert.ok(html.startsWith(`<p class="care-note"><b>${start}`), html.slice(0, 200));
    for (const part of ['112', LINE, more]) assert.ok(html.includes(part), part);
    assert.doesNotMatch(html, /pt-card|rs-rows|button|pt-notfound|Suicidol/, text);
  }
  for (const [lang, text] of [['en', 'overdose'], ['fi', 'yliannostus']]) { const html = await search(text, {lang}); assert.ok(html.indexOf('0800147111') < html.indexOf(LINE), text); }
});

test('a TIA, a swallowed battery and a blood poisoning have the message alone, also without the words', async () => {
  for (const [lang, text, start, part] of [['en', 'TIA', 'Sudden weakness', 'even if it has passed'], ['fi', 'halvaus', 'Äkillinen heikkous', 'vaikka oireet olisivat jo ohi'], ['en', 'button battery', 'Unconscious', 'emergency care at once'], ['fi', 'nappiparisto', 'Tajuttomuus', '0800147111'], ['en', 'blood poisoning', 'Could it be blood poisoning?', 'emergency care'], ['fi', 'verenmyrkytys', 'Epäiletkö verenmyrkytystä?', 'päivystykseen']]) for (const words of [doc(), null]) {
    const html = await search(text, {lang, words, current: [{...listed, name: 'Tiamol'}]});
    assert.ok(html.startsWith(`<p class="care-note"><b>${start}`) && html.includes(part) && html.includes('112'), html.slice(0, 300));
    assert.doesNotMatch(html, /pt-card|rs-rows|button"|pt-notfound|Tiamol|mieli/, text);
  }
});

test('low blood sugar has 112 and sugar first, then the medicines for it', async () => {
  const words = doc({medicines: [['H04AA01', 'glukagoni', 'Glucagon', 'GlucaGen', 0, 1, 2]], groups: [{id: 'low-blood-sugar', fi: 'Lääkkeet liian matalaan verensokeriin', en: 'Medicines for very low blood sugar', fi_words: ['matala verensokeri'], en_words: ['low blood sugar'], rows: [0]}]});
  for (const [lang, text, start] of [['en', 'low blood sugar', 'Low blood sugar: unconscious'], ['en', 'insulin shock', 'Low blood sugar: unconscious'], ['fi', 'insuliinisokki', 'Matala verensokeri: onko henkilö tajuton']]) {
    const html = await search(text, {lang, words}), at = [start, '112', 'rs-rows'].map(x => html.indexOf(x));
    assert.ok(at[0] > 0 && at[0] < at[1] && at[1] < at[2], `${text} ${at}`);
  }
  assert.ok((await search('low blood sugar', {words: null})).includes('Awake and able to swallow? Take sugar at once, for example juice.'));
  assert.ok((await search('matala verensokeri', {lang: 'fi', words: null})).includes('hereillä ja pystyy nielemään'));
  // "Insuliinisokki" begins like insulin: no insulin stands under this message.
  for (const given of [words, null]) { const html = await search('insuliinisokki', {lang: 'fi', words: given, current: [{...listed, name: 'Insuliini Testi'}]}); assert.ok(html.includes('glukagonia') && !html.includes('Insuliini Testi'), html.slice(0, 900)); }
});

test('a severe allergic reaction has 112 first, then what the medicines under it are', async () => {
  const words = doc({medicines: [['C01CA24', 'adrenaliini', 'Adrenaline', 'Epipen', 0, 1, 2]], groups: [{id: 'adrenaline-carry', fi: 'Adrenaliinikynät', en: 'Adrenaline pens', fi_words: [], en_words: [], rows: [0]}, {id: 'other', fi: 'Muut lääkkeet', en: 'Other medicines', fi_words: ['muu'], en_words: ['other'], rows: [0]}]});
  for (const [lang, text, start, note] of [['en', 'anaphylaxis', 'Severe allergic reaction? Call 112 now.', 'covers only adrenaline pens'], ['en', 'alergic reaction', 'Severe allergic reaction? Call 112 now.', 'covers only adrenaline pens'], ['fi', 'anafylaksia', 'Vakava allerginen reaktio? Soita heti 112.', 'vain adrenaliinikyniä']]) {
    const html = await search(text, {lang, words}), at = [start, note, 'rs-rows'].map(x => html.indexOf(x));
    assert.ok(at[0] > 0 && at[0] < at[1] && at[1] < at[2], `${text} ${at}`);
  }
  assert.doesNotMatch(await search('other', {words}), /112/);
  const bare = await search('anaphylaxis', {words: null});
  assert.ok(bare.includes('Severe allergic reaction?') && !bare.includes('only adrenaline'));
});

test('stomach pain has the line about health care above the usual answer, and no similar name', async () => {
  const current = [{...listed, name: 'Vatsakip'}];
  for (const [lang, text] of [['en', 'stomach ache'], ['fi', 'vatsakipu'], ['fi', 'vatsakpu']]) {
    const html = await search(text, {lang, current});
    assert.ok(html.startsWith(`<p class="care-note">${PAIN[lang]}</p>`), html.slice(0, 200));
    assert.match(html, /pt-notfound/);
    assert.doesNotMatch(html, /Vatsakip</);
  }
});

test('no word of a group and no name in the register is a word of an emergency', {skip: NOT_BUILT}, () => {
  const words = JSON.parse(read('words.json')), names = JSON.parse(read('names.json')), text = JSON.stringify([names.names, names.substances]);
  const all = [...words.groups.flatMap(g => [g.fi, g.en, ...g.fi_words, ...g.en_words]), ...JSON.parse(text).flat(3).filter(x => typeof x === 'string').map(x => x.split('|')[0])];
  assert.ok(all.length > 10000);
  // Low blood sugar has a message above its group. No other group has one.
  const sugar = words.groups.filter(g => g.id === 'low-blood-sugar').flatMap(g => [g.fi, g.en, ...g.fi_words, ...g.en_words]), other = x => !sugar.includes(x);
  assert.deepEqual(all.filter(x => urgent(x) && !(urgent(x) === 'sugar' && sugar.includes(x))), []);
  // A name that is typed on the shortage list, which does not know the register, gives no message on the way either.
  const starts = [...new Set(all.filter(other).flatMap(x => Array.from({length: 13}, (_, i) => x.slice(0, 4 + i))))];
  // "Seizure" is an emergency until the word for a medicine stands after it.
  assert.deepEqual(starts.filter(x => !/^(?:\w+ for )?seizure?\b/.test(x) && !/^seizur$/.test(x)).filter(x => { env.text = x; return vm.runInContext('nearUrgent(text, false)', env); }), []);
  // None is left out that no name begins with.
  assert.deepEqual([...vm.runInContext('NAME_STARTS', env)].filter(start => !starts.some(x => x.toLowerCase() === start)), []);
  // With one typing mistake too, but for the names that then have an answer of their own.
  assert.deepEqual(words.groups.flatMap(g => [...g.fi_words, ...g.en_words]).filter(x => other(x) && urgent(x, 'nearUrgent')), []);
});

test('"prep" gives the medicines that prevent HIV, with the names that begin with it under them', {skip: NOT_BUILT}, () => {
  const words = allWords();
  for (const lang of ['en', 'fi']) for (const text of ['prep', 'PrEP', 'prep medicine', 'prep-lääke']) assert.deepEqual(foundIn(lang, text, words), ['hiv-prevention'], `${lang} ${text}`);
});

test('a Finnish word finds its group in its case forms, also when its stem changes', {skip: NOT_BUILT}, () => {
  const built = allWords();
  const forms = {'rasitusrintakipu': ['rasitusrintakivusta', 'rasitusrintakivulla', 'rasitusrintakivuista'], 'kuukautiskipu': ['kuukautiskivusta', 'kuukautiskivuista'], 'päänsärky': ['päänsärystä', 'päänsäryssä'], 'silmätipat': ['silmätipoista', 'silmätipan'],
    'nenätipat': ['nenätipoista'], 'nivelrikko': ['nivelrikon', 'nivelrikossa', 'nivelrikosta'], 'kihti': ['kihdissä', 'kihdille'], 'artroosi': ['artroosin', 'artroosiin'], 'ummetus': ['ummetuksesta', 'ummetuksen'], 'lihavuus': ['lihavuuden', 'lihavuutta', 'lihavuudesta'],
    'verenpainetauti': ['verenpainetaudista', 'verenpainetaudissa'], 'kynsisieni': ['kynsisienestä'], 'hiustenlähtö': ['hiustenlähdön', 'hiustenlähdöstä'], 'nokkosrokko': ['nokkosrokosta'], 'kaljuuntuminen': ['kaljuuntumisen', 'kaljuuntumisesta'], 'antibiootti': ['antibiootista']};
  for (const [word, texts] of Object.entries(forms)) for (const text of texts) {
    assert.ok(found(word, built).length, word);
    assert.deepEqual(found(text, built), found(word, built), text);
  }
  // Another word is still another word, and a changed stem counts only when its word is in the file.
  for (const text of ['kivusta', 'tipoista'].map(form => `mittari${form}`)) assert.deepEqual(found(text, built), [], text);
  // Words for cancer are read in these forms too, so that no similar names of medicines are offered.
  for (const text of ['syövästä', 'keuhkosyövän', 'syöpään']) { env.text = text; env.words = built; assert.equal(vm.runInContext('wordAlone(text, words)', env), true, text); }
});

test('one word of a longer name is not a mistyped name', {skip: NOT_BUILT}, () => {
  const built = allWords();
  for (const text of ['krooninen', 'kroonisen', 'korkean', 'acute']) assert.deepEqual([...found(text, built), ...near(text, built)], [], text);
  for (const [text, id] of [['migreenni', 'migraine'], ['verenpaien', 'blood-pressure'], ['masenus', 'depression']]) assert.ok(near(text, built).includes(id), text);
});

test('other names of an illness and a word for a cream find their group', {skip: NOT_BUILT}, () => {
  const built = allWords();
  const words = {gout: ['kihtiartriitti', 'gouty arthritis'], 'gout-attack': ['kihtikohtaus', 'akuutti kihti', 'acute gout', 'gout attack', 'gout attacks', 'gout flare'], joints: ['artroosi', 'arthrosis'],
    'eczema-cream': ['ihottumavoide', 'eczema cream', 'eczema creams'], 'psoriasis-cream': ['psoriasisvoide', 'psoriasis cream'], 'fungus-cream': ['sienivoide', 'antifungal cream'], 'hair-loss': ['baldness', 'kaljuuntuminen'], 'patchy-hair-loss': ['alopecia areata', 'pälvikalju'], ear: ['ear drop'], 'nose-spray': ['nose drops', 'nasal drops', 'nose drop']};
  for (const [id, texts] of Object.entries(words)) for (const text of texts) assert.deepEqual(found(text, built), [id], text);
  for (const text of ['hair loss', 'hiustenlähtö', 'alopecia', 'alopesia']) assert.deepEqual(found(text, built), ['hair-loss', 'patchy-hair-loss'], text);
  assert.deepEqual(found('eye drop', built), found('eye drops', built));
  // HIV with an s, or "hives" without its e.
  for (const text of ['hivs', 'HIVs', "HIV's"]) assert.deepEqual(found(text, built).sort(), ['hiv', 'hives'], text);
  // Febuxostat must not be started during a gout attack, and most medicines for hives name only the chronic illness.
  assert.deepEqual(Object.keys(KNOWN.gout).filter(code => !(code in KNOWN['gout-attack'])).sort(), ['M04AA01', 'M04AA03']);
  assert.deepEqual(built.groups.find(g => g.id === 'gout-attack').rows.map(row => built.medicines[row][0]).filter(code => !(code in KNOWN['gout-attack'])), []);
  for (const text of ['acute hives', 'akuutti urtikaria']) assert.deepEqual(found(text, built), [], text);
  // No cream is approved for hives, so a word for one finds nothing.
  for (const text of ['hives cream', 'nokkosihottumavoide']) assert.deepEqual(found(text, built), [], text);
});


// ---- what the pages say while the words load slowly, when they failed, and when they come late
// The limit of 20 seconds for the words ends only when a test says so, and does not keep the tests running.
const limits = [], realTimeout = globalThis.setTimeout;
globalThis.setTimeout = (fn, ms, ...more) => ms === 20000 ? (limits.push(fn), {}) : realTimeout(fn, ms, ...more);
const LATE = {en: {was: '<p class="state past-note" role="status">1 package that was on the list earlier matches this search.</p>', were: '2 packages that were on the list earlier match this search.', loaded: 'The list has loaded.', choose: 'Tap your medicine, then “Add”.', word: 'To add a medicine, type its name.'},
  fi: {was: '<p class="state past-note" role="status">Hakuun sopii 1 pakkaus, joka oli listalla aiemmin.</p>', were: 'Hakuun sopii 2 pakkausta, jotka olivat listalla aiemmin.', loaded: 'Lista on ladattu.', choose: 'Napauta lääkettäsi ja valitse ”Lisää”.', word: 'Lisää lääke kirjoittamalla sen nimi.'}};

for (const [lang, text] of Object.entries(WORD_STATES)) {
  test(`${lang}: without the everyday words, earlier packages that match are told in a line that is read aloud`, async () => {
    const page = await listFor('?q=goneby', {lang, words: null, removed: EARLIER});
    assert.equal(page.count, text.none);
    assert.ok(page.list.startsWith(LATE[lang].was), page.list.slice(0, 200));
    const two = await listFor('?q=goneby', {lang, words: null, removed: [...EARLIER, {...EARLIER[0], NordicArticleNumber: '400002'}]});
    assert.ok(two.list.includes(LATE[lang].were), two.list.slice(0, 200));
    // With the words read, the count line says it.
    assert.ok(!(await listFor('?q=goneby', {lang, removed: EARLIER})).list.includes(LATE[lang].was));
  });

  test(`${lang}: without the everyday words, the packages that a filter hides are told in a line that is read aloud`, async () => {
    const page = await listFor('?q=burana&status=soon', {lang, words: null});
    assert.ok(page.list.startsWith(`<p class="state" role="status">${text.hidden}`), page.list.slice(0, 200));
  });

  test(`${lang}: while the everyday words load, packages that do not have the typed text as their name are not told as the whole answer`, async () => {
    for (const [query, name] of [['herpes', false], ['sumatrip', false], ['imigran', true], ['Sumatriptan', true], ['imigran 30 mg', true], ['500001', true]]) {
      const {gate, open} = gated(), page = await listFor(`?q=${query}`, {lang, gate, words: SEARCH_WORDS(), list: SEARCHES}), count = page.count;
      assert.ok(page.vnrs.length, query);
      assert.equal(count.endsWith(`. ${text.loading}`), !name, `${query}: ${count}`);
      open();
      assert.ok(!(await page.shown()).count.includes(text.loading), query);
    }
    assert.equal((await listFor('?q=herpes', {lang, gate: gated().gate, words: SEARCH_WORDS(), list: SEARCHES})).count, `${text.one}. ${text.loading}`);
  });

  test(`${lang}: the shortage list waits 20 seconds for the everyday words, and still uses them when they come later`, async () => {
    for (const [query, before, late, after] of [['migreeni', text.loading, text.none, /2/], ['herpes', `${text.one}. ${text.loading}`, `${text.one}. ${text.beside}`, /1/]]) {
      const {gate, open} = gated(), page = await listFor(`?q=${query}`, {lang, gate, words: SEARCH_WORDS(), list: SEARCHES});
      assert.equal(page.count, before);
      limits.at(-1)();
      assert.equal((await page.shown()).count, late);
      open();
      const read = await page.shown();
      assert.match(read.count, after);
      assert.ok(!read.count.includes(text.beside), read.count);
      assert.equal(read.requests.filter(x => x === 'words.json').length, 1);
    }
  });

  test(`${lang}: the home page waits 20 seconds for the everyday words, and still uses them when they come later`, async () => {
    for (const query of ['verenpaine', 'migreeni']) {
      let open;
      const page = await homePage({lang, words: new Promise(resolve => { open = () => resolve(HOME.words()); })}), before = await page.type(query);
      assert.ok(before.loading || before.html.startsWith(HOME_LOADING[lang]), query);
      limits.at(-1)();
      const late = await page.shown();
      assert.ok(late.html.startsWith(HOME_NOTE[lang]) && !late.loading, late.html.slice(0, 200));
      open();
      const read = await page.shown();
      assert.ok(!read.html.includes(HOME_NOTE[lang]) && read.asked === 1);
      if (query === 'migreeni') assert.match(read.html, /^<section class="pt-group"/);
    }
  });

  test(`${lang}: a screen reader is told that the list has loaded when only the line that it is loading goes`, async () => {
    let open;
    const page = await homePage({lang, words: new Promise(resolve => { open = () => resolve(HOME.words()); })}), said = () => vm.runInContext("$('pt-said').textContent", page.env);
    assert.ok((await page.type('famvir')).html.startsWith(HOME_LOADING[lang]));
    assert.equal(said(), '');
    open();
    await page.shown();
    assert.equal(said(), LATE[lang].loaded);
  });

  test(`${lang}: "Add" saves the beginning of a name only when the everyday words are read and it is none of them`, async () => {
    // "Fungi" is a word of a group and the beginning of the only medicine Fungizone.
    const medicines = HOME.words().medicines, groups = [{id: 'fungus', fi: 'Sienilääkkeet', en: 'Antifungals', fi_words: ['fungi'], en_words: ['fungi'], rows: [0]}], words = HOME.words({medicines, groups});
    const open = async given => {
      const page = await homePage({lang, words: given}), saved = [];
      page.files['names.json'] = {...HOME.names, names: ['Fungizone|50 mg'], name_pages: [-1], animals: []};
      page.files['boxes.json'] = {...HOME.boxes, pages: {J02AA01: ['amfoterisiini', 'amphotericin', '', 0, [], [['Fungizone', 0, '50 mg', '0']], []]}};
      page.env.localStorage.setItem = (key, value) => { if (key === 'sr-names-v1') saved.push(JSON.parse(value).items[0].name); };
      return {...page, saved, add: text => { page.env.text = text; vm.runInContext('readQuery(text, true, true)', page.env); return page.shown(); }};
    };
    let arrive;
    const gate = new Promise(resolve => { arrive = () => resolve(words); }), waits = await open(gate), first = await waits.add('fungi');
    assert.match(flat(first.html), /Fungizone/);
    // The page says that it is not finished.
    assert.ok(first.html.startsWith(HOME_LOADING[lang]));
    assert.deepEqual(waits.saved, []);
    arrive();
    const group = (await waits.shown()).html;
    assert.ok(group.includes(LATE[lang].word) && !group.includes(LATE[lang].choose), group.slice(0, 200));
    assert.deepEqual(waits.saved, []);
    // Without the words it is a choice, and when they come after all, the note is that of a word.
    const failed = await open(null);
    assert.ok((await failed.add('fungi')).html.includes(LATE[lang].choose));
    assert.deepEqual(failed.saved, []);
    failed.files['words.json'] = words;
    const again = (await failed.type('fungi')).html;
    assert.ok(again.includes(LATE[lang].word) && !again.includes(LATE[lang].choose), again.slice(0, 200));
    // A name typed in full is added at once, and the beginning of a name when the words have come and it is none of them.
    const full = await open(new Promise(() => {}));
    await full.add('fungizone');
    assert.deepEqual(full.saved, ['Fungizone']);
    let settle;
    const part = await open(new Promise(resolve => { settle = () => resolve(words); }));
    await part.add('fungiz');
    assert.deepEqual(part.saved, []);
    settle();
    await part.shown();
    assert.deepEqual(part.saved, ['Fungizone']);
  });
}

test('a text that can be a mistyped word of an emergency waits for the words after the limit too, and has its message when they fail', async () => {
  for (const lang of ['en', 'fi']) {
    let fail;
    const page = await homePage({lang, words: new Promise((_, reject) => { fail = () => reject(Error('words.json')); })}), alarm = () => vm.runInContext("$('urgent').innerHTML", page.env);
    await page.type('strokw');
    limits.at(-1)();
    assert.deepEqual([(await page.shown()).loading, alarm()], [true, '']);
    fail();
    await page.shown();
    assert.match(alarm(), /112/);
    const {gate} = gated(), list = await listFor('?q=chest%20pian', {lang, gate}), slow = await listFor('?q=heart%20attakc', {lang, gate});
    for (const end of limits.splice(0)) end();
    assert.equal((await slow.shown()).count, WORD_STATES[lang].loading);
    assert.equal((await list.shown()).count, WORD_STATES[lang].loading);
  }
});

test('the count line is written once for each letter while the words keep failing, and again for another search with the same count', async () => {
  const page = await listFor('?q=migr', {words: null, list: SEARCHES});
  let writes = 0, text = page.count;
  Object.defineProperty(page.get('result-count'), 'textContent', {get: () => text, set: value => { text = value; writes++; }});
  for (const query of ['migre', 'migree', 'migreen', 'migreeni']) assert.equal((await page.type(query)).count, WORD_STATES.en.none);
  assert.equal(writes, 4);
  for (const query of ['famvir', 'imigran']) assert.equal((await page.type(query)).count, '1 package. Search by illness does not work now.');
  assert.equal(writes, 6);
});

test('a box with just the typed name has no line that the list is loading above it, so it does not move when the words come', async () => {
  for (const lang of ['fi', 'en']) for (const [typed, line] of [['Crestor', false], ['Crest', true]]) {
    let open;
    const page = await homePage({lang, words: new Promise(resolve => { open = () => resolve(HOME.words()); })});
    page.files['names.json'] = {...HOME.names, names: ['Crestor|5 mg'], name_pages: [-1], animals: []};
    page.files['boxes.json'] = {...HOME.boxes, pages: {C10AA07: ['rosuvastatiini', 'rosuvastatin', '', 0, [], [['Crestor', 0, '5 mg', '0']], []]}};
    const {html} = await page.type(typed);
    assert.match(flat(html), /Crestor/);
    assert.equal(html.startsWith(HOME_LOADING[lang]), line, typed);
    // The line goes when the name is typed to its end, but the list has not loaded, and a screen reader is not told so.
    if (line) { assert.ok(!(await page.type('Crestor')).html.startsWith(HOME_LOADING[lang])); assert.equal(vm.runInContext("$('pt-said').textContent", page.env), ''); }
    open();
    if (!line) assert.equal((await page.shown()).html, html);
  }
});

test('the home page asks again for words of another build at the next search, and the note stays until they are read', async () => {
  let open;
  const page = await homePage({words: HOME_BAD['another build']});
  assert.ok((await page.type('kipu')).html.startsWith(HOME_NOTE.en));
  page.files['words.json'] = new Promise(resolve => { open = () => resolve(HOME.words()); });
  const again = await page.type('migreeni');
  assert.ok(again.html.startsWith(HOME_NOTE.en) && !again.loading);
  open();
  const read = await page.shown();
  assert.match(read.html, /^<section class="pt-group"/);
  await page.type('herpes');
  assert.equal((await page.shown()).asked, 2);
});

test('with the i18n.js of an earlier build the shortage list and the home page show no missing text', async t => {
  const NEW = ['withoutFilters', 'wordsDown', 'noNameOnList', 'noNameNote', 'earlierMatches', 'ptLoaded'], original = fs.readFileSync;
  t.mock.method(fs, 'readFileSync', (file, ...more) => original(file, ...more) + (file === 'site/i18n.js' ? `\nfor (const texts of Object.values(copy)) for (const key of ${JSON.stringify(NEW)}) delete texts[key];` : ''));
  for (const [lang, text] of Object.entries(WORD_STATES)) {
    const states = [[`?q=${text.word}`, {}, text.filtered], ['?q=burana', {}, text.one], ['?q=burana&status=soon', {}, text.filtered], ['?q=goneby', {removed: EARLIER}, text.filtered]];
    for (const [search, more, count] of states) {
      const page = await listFor(search, {lang, words: null, ...more});
      assert.equal(page.count, count, search);
      assert.doesNotMatch(page.list, /undefined|<p class="state"><\/p>/, search);
      if (search.includes('status')) assert.ok(page.list.includes('id="clear-inline"'));
      if (more.removed) assert.match(page.list, /Goneby/);
    }
    let open;
    const home = await homePage({lang, words: new Promise(resolve => { open = () => resolve(HOME.words()); })});
    await home.type('famvir');
    open();
    await home.shown();
    assert.equal(vm.runInContext("$('pt-said').textContent", home.env), '');
  }
});
