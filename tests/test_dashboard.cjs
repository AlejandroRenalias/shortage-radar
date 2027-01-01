const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const shared = read('i18n.js') + '\n' + read('lib.js');
const context = vm.createContext({Intl, Date, URLSearchParams});
vm.runInContext(shared, context);
const setLanguage = (ctx, lang) => vm.runInContext(`language='${lang}'`, ctx);
const copy_fi = () => vm.runInContext('copy.fi', context);
const NOW = Date.UTC(2026, 10, 21);
const plain = value => JSON.parse(JSON.stringify(value));
const dict = (a, b) => Object.assign({}, a, b);
const nb = text => String(text).replace(/ /g, ' ');
const pages = JSON.parse(execFileSync('python', ['-c', "import json,sys;sys.path.insert(0,'scripts');from pages import render_pages;print(json.dumps(render_pages(749)))"], {encoding: 'utf8'}));
// A page environment with a fake document, for the scripts that draw into elements.
function pageEnv(scripts = ['trends.js'], fetchImpl = () => new Promise(() => {})) {
  const elements = {};
  const get = id => elements[id] ||= {textContent:'', innerHTML:'', hidden:true, href:'', value:'en', clientWidth:400, dataset:{}, addEventListener(){}, setAttribute(){}};
  const document = {getElementById:get, documentElement:{dataset:{},classList:{remove(){}}}, querySelector:()=>({}), querySelectorAll:()=>[]};
  // The limit of 20 seconds for words.json (patient.js) would end after the test that never answers it.
  const env = vm.createContext({setTimeout: (fn, ms, ...more) => ms === 20000 ? undefined : setTimeout(fn, ms, ...more), clearTimeout, Intl, Date, URLSearchParams, matchMedia: () => ({matches: false}), document, navigator:{language:'en'}, localStorage:{getItem:()=>null,setItem(){}}, fetch:(...args)=>fetchImpl(...args), location:{search:''}});
  vm.runInContext(shared + '\n' + scripts.map(read).join('\n'), env);
  return [env, get];
}

test('initial language is selected without inline scripts', () => {
  const script = read('language.js');
  // The one text in the page is the repair of a file that does not load (site/repair.js); it chooses no language.
  for (const html of Object.values(pages)) { const inline = [...html.matchAll(/<script>([^]*?)<\/script>/g)]; assert.equal(inline.length, 1); assert.doesNotMatch(inline[0][1], /setItem|\.lang = language|classList\.add/); }
  for (const [browser, saved, expected] of [['fi-FI', null, 'fi'], ['en-US', 'fi', 'fi'], ['fi-FI', 'en', 'en']]) {
    const classes = new Set();
    const document = {documentElement: {lang:'en', dataset:{}, classList: {add: name => classes.add(name)}}};
    vm.runInNewContext(script, {document, window:{addEventListener(){}}, navigator:{language:browser}, localStorage:{getItem:() => saved}});
    assert.equal(document.documentElement.lang, expected);
    assert.equal(classes.has('i18n-pending'), expected === 'fi');
  }
});

test('the home page no longer redirects ?q=: the patient search reads it itself', () => {
  const calls = [];
  const document = {documentElement: {lang:'en', dataset:{page:'index'}, classList: {add(){}}}};
  vm.runInNewContext(read('language.js'), {document, window:{addEventListener(){}}, navigator:{language:'en'}, localStorage:{getItem:() => null}, URLSearchParams, location:{search:'?q=Burana', replace:url => calls.push(url)}});
  assert.deepEqual(calls, []);
  assert.equal(vm.runInContext('queryFromUrl("?q=Burana")', context), 'Burana');
});

test('language follows the phone language list; a saved choice wins', () => {
  const detect = langs => vm.runInContext(`detectLanguage(${JSON.stringify({languages: langs, language: langs[0]})})`, context);
  assert.equal(detect(['fi-FI', 'en-US']), 'fi');
  assert.equal(detect(['en-US', 'fi']), 'en');
  assert.equal(detect(['sv-FI', 'fi']), 'fi');
  assert.equal(detect(['de-DE', 'fr']), 'en');
  assert.equal(vm.runInContext("detectLanguage({language: 'fi'})", context), 'fi');
  for (const [langs, saved, expected] of [[['fi-FI'], null, 'fi'], [['en-GB', 'fi'], null, 'en'], [['de', 'fi'], null, 'fi'], [['fi'], 'en', 'en'], [['en-US'], 'fi', 'fi']]) {
    const document = {documentElement: {lang:'en', dataset:{}, classList: {add(){}}}};
    vm.runInNewContext(read('language.js'), {document, window:{addEventListener(){}}, navigator:{languages: langs, language: langs[0]}, localStorage:{getItem:() => saved}});
    assert.equal(document.documentElement.lang, expected);
  }
});

const names = [
  {NordicArticleNumber:'036934', name:'Buranagel', strength:'50 mg/g', substances:'Ibuprofen', substance_fi:'ibuprofeeni', pack_label:{en:'50 g', fi:'50 g'}, UnavailableFrom:'2025-11-17', EndingDate:'2027-02-01'},
  {NordicArticleNumber:'068937', name:'Galantamin Orion', strength:'16 mg', substances:'Galantamine', substance_fi:'galantamiini', pack_label:{en:'28 capsules', fi:'28 kapselia'}, UnavailableFrom:'2024-06-20', EndingDate:''}
];
const gone = [
  {NordicArticleNumber:'124846', name:'Burana sitruuna', strength:'400 mg', substances:'Ibuprofen sodium dihydrate', substance_fi:'ibuprofeeni', pack_label:{en:'20 sachets', fi:'20 annospussia'}, last_seen:'2024-11-18', removed_on:'2026-09-15'},
  {NordicArticleNumber:'560833', name:'Elvanse', strength:'40 mg', substances:'Lisdexamfetamine', substance_fi:'lisdeksamfetamiini', pack_label:{en:'30 capsules', fi:'30 kapselia'}, last_seen:'2026-09-15', removed_on:'2026-09-23'},
  {NordicArticleNumber:'036934', name:'Buranagel', strength:'50 mg/g', substances:'Ibuprofen', last_seen:'2026-01-01', removed_on:'2026-02-01'}
];
// The name index of the register: names that were never on the list, and one name that is also on it.
// A trade name is "Name|strength|strength", as scripts/build.py writes it.
const index = {names: ['Burana|400 mg|600 mg', 'Burana Comp', 'Buranagel|50 mg/g', 'Lantus|100 U/ml', 'Panadol|125 mg|250 mg|500 mg', 'Panadol Forte|500 mg', 'Äkkiä'], substances: ['Hyoscyamine sulfate', 'Ibuprofen', 'Insulin glargine', 'Paracetamol', 'Galantamine', 'parasetamoli']};
function patientEnv() {
  const [env, get] = pageEnv(['words.js', 'boxes.js', 'patient.js']);
  vm.runInContext("snapshotDate='2026-11-25'", env);
  return [env, get];
}
const answer = (env, q, idx = index) => plain(vm.runInContext(`answerFor(${JSON.stringify(q)}, ${JSON.stringify(names)}, ${JSON.stringify(gone)}, ${JSON.stringify(idx)})`, env));

test('the patient search forgives typos and takes brand and substance names, English or Finnish', () => {
  const [env] = patientEnv();
  const states = q => answer(env, q).map(i => i.state + ':' + (i.e ? i.e.name : (i.labels || []).join('/')).replace(/ /g, ' '));
  assert.deepEqual(states('Burana'), ['shortage:Buranagel', 'notlisted:Burana sitruuna', 'registered:Burana', 'registered:Burana Comp']);
  // A typing mistake gets names to choose from and no card (see the regression tests below).
  assert.deepEqual(states('buranna').map(s => s.split(':')[0]), ['suggest'], 'one extra letter');
  assert.ok(states('buranna')[0].includes('Buranagel'));
  assert.ok(states('burnaa')[0].includes('Burana'), 'swapped letters');
  assert.deepEqual(states('galantamiini'), ['shortage:Galantamin Orion']);
  assert.deepEqual(states('galantamiin'), ['shortage:Galantamin Orion']);
  assert.deepEqual(states('galantamine'), ['shortage:Galantamin Orion']);
  assert.deepEqual(states('galantamiinni'), ['suggest:Galantamin Orion'], 'a typing mistake: a name to choose, no card');
  assert.deepEqual(states('ibuprofeeni').sort(), ['notlisted:Burana sitruuna', 'shortage:Buranagel']);
  assert.deepEqual(states('xqzvt'), ['notfound:']);
  assert.equal(vm.runInContext("fuzzyMatches({name:'Burana'}, 'bur')", env), false);
  assert.equal(vm.runInContext("editDistance('burana', 'buranna', 2)", env), 1);
  assert.deepEqual(answer(env, '  '), []);
});

test('a name that is in the register but never was short gets the "not on the list" answer, and only a name outside the register is "not found"', () => {
  const [env] = patientEnv();
  const states = (q, idx) => answer(env, q, idx).map(i => i.state + ':' + (i.e ? i.e.name : (i.labels || []).join('/')).replace(/ /g, ' '));
  assert.deepEqual(states('Panadol'), ['registered:Panadol', 'registered:Panadol Forte']);
  assert.deepEqual(states('Panadol 500 mg'), ['registered:Panadol 500 mg', 'registered:Panadol Forte 500 mg'], 'a label of the register is a name in the register');
  assert.deepEqual(states('lantus'), ['registered:Lantus']);
  assert.deepEqual(states('LANTUS'), ['registered:Lantus'], 'case');
  assert.deepEqual(states('akkia'), ['registered:Äkkiä'], 'accents');
  assert.deepEqual(states('lantas'), ['suggest:Lantus'], 'a typing mistake gets the name to choose, not a card');
  assert.deepEqual(states('panadool'), ['suggest:Panadol/Panadol Forte']);
  assert.deepEqual(states('Paracetamol'), ['registered:Paracetamol'], 'a substance of the register');
  assert.deepEqual(states('parasetamoli'), ['registered:Paracetamol', 'registered:parasetamoli']);
  assert.deepEqual(states('Nonexistium'), ['notfound:']);
  assert.deepEqual(states('Lantus', {names: [], substances: []}), ['notfound:'], 'an empty index finds nothing');
  assert.deepEqual(states('Lantus', null), ['unchecked:'], 'without the index nothing is claimed');
  // A name that has a card on the lists is not shown a second time as a register name.
  assert.deepEqual(states('buranagel'), ['shortage:Buranagel']);
  // A substance that has packages on the lists is never shown as "not on the list".
  assert.deepEqual(states('ibuprofen').filter(s => s.startsWith('registered')), []);
  assert.ok(states('ibuprofen').some(s => s.startsWith('shortage')));
  assert.deepEqual(states('galantamine'), ['shortage:Galantamin Orion']);
  // The index is compact and the search over the whole of it is fast.
  const big = {names: Array.from({length: 14000}, (_, i) => 'Name' + i + ' Pharma'), substances: Array.from({length: 6000}, (_, i) => 'Substance' + i)};
  const t0 = Date.now(); answer(env, 'Lantus', big); answer(env, 'nonexistium', big);
  // The limit is far above the normal 1.1-1.4 s, so a slow CI runner does not fail it; a large slowdown still does.
  assert.ok(Date.now() - t0 < 10000, 'two searches over 20 000 names took ' + (Date.now() - t0) + ' ms');
});

// ---- Review round 1: a typing mistake never hides a shortage, a strength is exact or nothing, a label of the register is never absent, and the cards show without names.json.
const row = (vnr, name, strength, extra = {}) => Object.assign({NordicArticleNumber: vnr, name, strength, substances: '', pack_label: {en: '28 tablets', fi: '28 tablettia'}, UnavailableFrom: '2025-01-01', EndingDate: '2027-01-01'}, extra);
const rnow = [row('022508', 'Yasmin', '0.03 mg / 3 mg', {substances: 'Drospirenone, Ethinylestradiol'}), row('022519', 'Yasmin', '0.03 mg / 3 mg', {substances: 'Drospirenone, Ethinylestradiol'}),
  row('036934', 'Buranagel', '50 mg/g', {substances: 'Ibuprofen'}), row('036945', 'Buranagel', '50 mg/g', {substances: 'Ibuprofen'}),
  row('068937', 'Galantamin Orion', '16 mg', {substances: 'Galantamine hydrobromide'}), row('192182', 'Galantamin Orion', '16 mg', {substances: 'Galantamine hydrobromide'}), row('050002', 'Galantamin Orion', '24 mg', {substances: 'Galantamine hydrobromide'})];
const rindex = {names: ['Panadol|125 mg|250 mg|500 mg', 'Yasmin|0.03 mg / 3 mg', 'Buranagel|50 mg/g', 'Galantamin Orion|16 mg|24 mg'], substances: ['Hyoscyamine sulfate', 'Ibuprofen']};
const rans = (env, q, idx = rindex) => plain(vm.runInContext(`answerFor(${JSON.stringify(q)}, ${JSON.stringify(rnow)}, [], ${JSON.stringify(idx)})`, env));
const rshow = items => items.map(i => i.state + ':' + (i.e ? `${i.e.name} ${i.e.strength || ''} ${i.e.NordicArticleNumber || ''}`.trim() : (i.labels || []).join('/'))).join(' | ').replace(/ /g, ' ');

test('a typing mistake never hides a shortage or leads to a "no shortage" card: "Yamin" offers Yasmin', () => {
  const [env] = patientEnv();
  const items = rans(env, 'Yamin');
  // "yamin" is inside "Hyoscyamine" but does not start it: no card for the substance, and no card at all for the typed text.
  assert.deepEqual(items.map(i => i.state), ['suggest']);
  assert.equal(items[0].labels[0], 'Yasmin');
  assert.equal(rans(env, 'hyoscyamine').map(i => i.state).join(), 'registered', 'the real name still has its card');
  assert.deepEqual(rans(env, 'yasmin').map(i => i.e.NordicArticleNumber), ['022508', '022519'], 'the right name shows both packages');
  // Typing mistakes of other names: names only, never a card, never "not on the list".
  for (const q of ['Yasmn', 'Burannagel', 'Galantaminn', 'Panadool']) assert.deepEqual(rans(env, q).map(i => i.state), ['suggest'], q);
  const html = vm.runInContext(`${JSON.stringify(items)}.map(cardMarkup).join('')`, env).replace(/<[^>]+>/g, ' ');
  assert.ok(html.includes('Did you mean:') && html.includes('Yasmin'));
  assert.doesNotMatch(html, /Not on Fimea|Fimea lists a shortage|did not find|available/);
});

test('a strength matches exactly or not at all: "Burannagel 5 mg" never shows 50 mg/g, "Galantaminn Orion 16 mg" never shows 24 mg', () => {
  const [env] = patientEnv();
  const bad = rans(env, 'Burannagel 5 mg');
  assert.deepEqual(bad.map(i => i.state), ['suggest']);
  assert.deepEqual(bad[0].labels, ['Buranagel'], 'the typed 5 mg is dropped, not changed into 50 mg/g');
  assert.deepEqual(rans(env, 'Burannagel 50 mg/g')[0].labels.map(x => x.replace(/ /g, ' ')), ['Buranagel 50 mg/g']);
  assert.deepEqual(rans(env, 'Galantaminn Orion 16 mg')[0].labels.map(x => x.replace(/ /g, ' ')), ['Galantamin Orion 16 mg'], 'a near name keeps only the strength that was typed');
  assert.equal(rshow(rans(env, 'Galantamin Orion 16 mg')), 'shortage:Galantamin Orion 16 mg 068937 | shortage:Galantamin Orion 16 mg 192182', 'both listed 16 mg packs, no 24 mg');
  assert.equal(rshow(rans(env, 'Buranagel 5 mg')).includes('shortage'), false, '5 mg is not 50 mg/g');
  assert.equal(rshow(rans(env, 'Buranagel 50')).includes('036934'), true, 'a number without a unit matches the first number');
  assert.equal(vm.runInContext("[strengthMatches('50 mg/g','5mg'), strengthMatches('2.5 mg','5'), strengthMatches('0.03 mg / 3 mg','0.03mg/3mg'), strengthMatches('100 U/ml','100u/ml'), strengthMatches('400 mg','400')]", env).join(), 'false,false,true,true,true');
  assert.equal(vm.runInContext("fuzzyMatches({name:'Buranagel', strength:'50 mg/g'}, 'burannagel 5 mg')", env), false);
  assert.equal(vm.runInContext("fuzzyMatches({name:'Buranagel', strength:'50 mg/g'}, 'burannagel 50 mg/g')", env), true);
});

test('a name with an extra word or a missing space gets "Did you mean", never "we did not find this name"', () => {
  const [env] = patientEnv();
  const idx = {names: ['Burana|400 mg|600 mg', 'Burana sitruuna|400 mg', 'Ventoline|0.1 mg/annos', 'Ventoline Evohaler|0.1 mg/annos', 'Thyroxin|100 mikrog', 'B12-Vitamiini|1 mg'], substances: ['Levothyroxine sodium']};
  const ask = q => plain(vm.runInContext(`answerFor(${JSON.stringify(q)}, [], [], ${JSON.stringify(idx)})`, env));
  const labels = q => { const items = ask(q); assert.deepEqual(items.map(i => i.state), ['suggest'], q); return items[0].labels.map(x => x.replace(/\u00a0/g, ' ')); };
  // The name exactly as typed comes first.
  assert.deepEqual(labels('burana 400mg tabletti'), ['Burana 400 mg', 'Burana sitruuna 400 mg']);
  assert.deepEqual(labels('Burana 400 mg depot tabletit'), ['Burana 400 mg', 'Burana sitruuna 400 mg']);
  assert.deepEqual(labels('burana600'), ['Burana 600 mg']);
  assert.deepEqual(labels('burana600mg'), ['Burana 600 mg']);
  assert.deepEqual(labels('Ventoline inhalaatiosumute'), ['Ventoline', 'Ventoline Evohaler']);
  assert.equal(labels('thyroxin 100 mikrogrammaa tabletti').length, 1);
  // The extra word may come first. A word that is inside many names ("Orion") or that starts a longer word ("Lääkehappi") offers none of them.
  idx.names.push('Galantamin Orion|16 mg', 'Lääkehappi Awo', 'Lasten Barn Multi-Tabs', 'Solu-Medrol|500 mg', 'A-Pen|500 mg');
  assert.deepEqual(labels('orion burana 400 mg'), ['Burana 400 mg', 'Burana sitruuna 400 mg']);
  assert.deepEqual(labels('lääke burana'), ['Burana', 'Burana sitruuna']);
  assert.deepEqual(labels('lasten burana'), ['Lasten Barn Multi-Tabs', 'Burana', 'Burana sitruuna']);
  assert.deepEqual(labels('ventolin suihke'), ['Ventoline', 'Ventoline Evohaler']);
  assert.deepEqual([labels('Solu-Medrol500 mg'), labels('A-Pen500mg')], [['Solu-Medrol 500 mg'], ['A-Pen 500 mg']]);
  // A strength that the name does not have is never offered, and a text that starts with no name of the register is still not found.
  assert.ok(!labels('burana800').some(x => x.includes('800')));
  for (const q of ['orion tabletti', 'xyzzy foo', 'abc 12']) assert.deepEqual(ask(q).map(i => i.state), ['notfound'], q);
  // "For" begins the Finnish name of formoterol, but a short word stands only for itself.
  idx.names.push('Formoterol Easyhaler|12 mikrog/annos');
  for (const q of ['medicine for snoring', 'for cancer', 'tablets for hiccups']) assert.deepEqual(ask(q).map(i => i.state), ['notfound'], q);
  assert.deepEqual(labels('lasten formoteroli'), ['Lasten Barn Multi-Tabs', 'Formoterol Easyhaler']);
  // The everyday name of levothyroxine finds it.
  assert.deepEqual(ask('tyroksiini').map(i => i.e.name), ['Levothyroxine sodium']);
});

test('vitamin D is found under both spellings of the register, whichever one is typed', () => {
  const [env] = patientEnv();
  const list = ['Calcium carbonate, Cholecalciferol concentrate (powder form)', 'Colecalciferol'].map((substances, i) => ({NordicArticleNumber: '00000' + (i + 1), name: 'Example ' + i, strength: '', substances}));
  const idx = {names: [], substances: ['Cholecalciferol', 'Colecalciferol']};
  for (const q of ['colecalciferol', 'cholecalciferol', 'cholecalciferoli', 'cholecalciferolum', 'colecalciferolia', 'kolekalsiferoli', 'kolekalsiferolia', 'd-vitamiini', 'D-vitamiinia'])
    assert.deepEqual(plain(vm.runInContext(`answerFor(${JSON.stringify(q)}, ${JSON.stringify(list)}, [], ${JSON.stringify(idx)})`, env)).map(i => i.state), ['shortage', 'shortage'], q);
});

test('one substance that the register writes in two ways is found under its Finnish name', () => {
  const [env] = patientEnv();
  for (const [q, ...substances] of [['glyseryylitrinitraatti', 'Glyceryl trinitrate', 'Glycerol trinitrate'], ['nitroglyseriinia', 'Glyceryl trinitrate', 'Glycerol trinitrate'],
    ['siprofloksasiini', 'Ciprofloxacin', 'Ciprifloxacin lactate'], ['skopolamiini', 'Scopolamine', 'Hyoscine hydrobromide'], ['simetikoni', 'Simethicone', 'Simeticone']]) {
    const list = substances.map((s, i) => ({NordicArticleNumber: '00000' + (i + 1), name: 'Example ' + i, strength: '', substances: s}));
    assert.deepEqual(plain(vm.runInContext(`answerFor(${JSON.stringify(q)}, ${JSON.stringify(list)}, [], ${JSON.stringify({names: [], substances})})`, env)).map(i => i.state), ['shortage', 'shortage'], q);
  }
  // Butylscopolamine is another medicine.
  assert.equal(vm.runInContext(`searchMatches({name: 'Buscopan', substances: 'Hyoscine butylbromide'}, 'skopolamiini')`, env), false);
});

test('the list search takes the form of the package beside the name', () => {
  const [env] = patientEnv();
  const row = {name: 'Quetiapine Teva', strength: '25 mg', substances: 'Quetiapine fumarate', substance_fi: 'ketiapiini', form: 'tabletti, kalvopäällysteinen', pack_label: {en: '100 tablets', fi: '100 tablettia'}};
  const hit = (q, e = row) => vm.runInContext(`searchMatches(${JSON.stringify(e)}, ${JSON.stringify(q)})`, env);
  for (const q of ['ketiapiini 25 mg tabletti', 'ketiapiini tabletit', 'quetiapine 25 mg tablets', 'Quetiapine Teva 25mg tabletteja']) assert.equal(hit(q), true, q);
  assert.equal(hit('quetiapine depottabletti'), false, 'another form of the same medicine');
  assert.equal(hit('ketiapiini tabletti', {...row, form: 'depottabletti', pack_label: null}), true, 'a compound word for the form');
  for (const q of ['ketiapiini kapseli', 'ketiapiini 50 mg tabletti', 'tabletti', 'tabletti kalvopäällysteinen', 'oksikodoni tabletti']) assert.equal(hit(q), false, q);
});

test('the list search takes a pack size and an everyday word for the form, and only of a package that has them', () => {
  const [env] = patientEnv(), hit = (q, e) => vm.runInContext(`searchMatches(${JSON.stringify(e)}, ${JSON.stringify(q)})`, env);
  const depot = {name: 'Ketipinor', strength: '200 mg', substances: 'Quetiapine', substance_fi: 'ketiapiini', form: 'depottabletti', form_names: ['depottabletti', 'Prolonged-release tablet'], pack_label: {en: '100 tablets', fi: '100 tablettia'}};
  for (const q of ['Ketipinor 200 mg 100 tablettia', 'Ketipinor 200 mg, 100 tablettia', 'Ketipinor 200 mg, Prolonged-release tablet, 100 tablets', 'ketipinor 200 mg 100 tabl.', 'ketipinor 200 mg 100', 'ketipinor 200 mg 100 kpl', 'Ketipinor slow release', 'ketiapiini 200 mg pitkävaikutteinen']) assert.equal(hit(q, depot), true, q);
  for (const q of ['Ketipinor 200 mg 10 tablettia', 'Ketipinor 200 mg 30', 'Ketipinor 200 mg 100 kapselia', 'Ketipinor 100 mg 100 tablettia', 'Ketipinor kynä', 'slow release', '100 tablettia']) assert.equal(hit(q, depot), false, q);
  assert.equal(hit('ketipinor slow release', {...depot, form: 'tabletti', form_names: ['tabletti', 'Tablet']}), false);
  const pens = {name: 'NovoRapid', strength: '100 U/ml', form: 'injektioneste, liuos, sylinteriampulli', form_names: ['injektioneste, liuos, sylinteriampulli', 'Solution for injection in cartridge'], pack_label: {en: '5 x 3 ml', fi: '5 x 3 ml'}};
  for (const q of ['NovoRapid 5 x 3 ml', 'novorapid 5x3ml', 'NovoRapid kynä', 'NovoRapid pen']) assert.equal(hit(q, pens), true, q);
  assert.equal(hit('NovoRapid 10 x 3 ml', pens), false);
  // A pack text that is not a count, as the row shows it: only the whole text of the package itself.
  const nuwiq = {name: 'Nuwiq', strength: '500 IU', substances: 'Simoctocog alfa', pack_label: {en: '500 IU + 2.5 ml', fi: '500 IU + 2,5 ml'}, pack: '500 IU + 2.5 ml'};
  for (const q of ['Nuwiq 500 IU + 2,5 ml', 'nuwiq 500 IU + 2.5 ml', 'Nuwiq 500IU+2,5ml', 'simoctocog 500 IU + 2,5 ml', 'Nuwiq 500 IU 500 IU + 2,5 ml']) assert.equal(hit(q, nuwiq), true, q);
  for (const q of ['Nuwiq 1000 IU + 2,5 ml', 'Nuwiq 500 IU + 5 ml', 'Nuwiq 500 IU + 2,5', 'Botox 500 IU + 2,5 ml', '500 IU + 2,5 ml', 'Nuwiq 250 IU 500 IU + 2,5 ml', 'Nuwiq 50 0 IU + 2,5 ml', 'Nuwiq 5 00 IU + 2,5 ml', 'Nuwiq 500 IU + 2,5 m l 5']) assert.equal(hit(q, nuwiq), false, q);
  assert.equal(hit('Nuwiq 1 000 IU + 2,5 ml', {...nuwiq, strength: '1000 IU', pack: '1000 IU + 2.5 ml', pack_label: undefined}), true);
  const botox = {name: 'Botox', strength: '100 Allergan-yksikköä', pack_label: {en: '100 U', fi: '100 U'}};
  assert.equal(hit('Botox 100 U', botox), true); assert.equal(hit('Botox 200 U', botox), false); assert.equal(hit('Botox 100 IU', botox), false); assert.equal(hit('Botox 5 x 100 U', botox), false); assert.equal(hit('Botox 5x 100 U', botox), false); assert.equal(hit('Botox 50 / 100 U', botox), false);
  // A comma before it, as in the texts of the site itself, "×" for "x", a size that begins with a bracket, and microlitres.
  for (const q of ['Botox, 100 U', 'Botox; 100 U', 'Botox , 100 U']) assert.equal(hit(q, botox), true, q);
  assert.equal(hit('Botox, 5 x 100 U', botox), false);
  const own = (text, q) => hit(q, {...botox, pack: text, pack_label: {en: text, fi: text}});
  assert.equal(own('2 x 100 mg', 'Botox 2 × 100 mg'), true); assert.equal(own('2 x 100 mg', 'Botox 2×100 mg'), true); assert.equal(own('2 x 100 mg', 'Botox 100 mg'), false);
  assert.equal(own('(500IU+500IU) +5 ml', 'Botox (500IU+500IU) +5 ml'), true); assert.equal(own('90 mikrol', 'Botox 90 mikrol'), true);
  // A number alone is not a pack size after a name, and the end of a longer size or strength is not the size.
  for (const q of ['Ketipinor 100', 'Ketipinor 10 x 100 tablets']) assert.equal(hit(q, {...depot, pack: '100'}), false, q);
  const vial = {name: 'Oxaliplatin Accord', strength: '5 mg/ml', form: 'infuusiokonsentraatti, liuosta varten', pack: '10 ml', pack_label: {en: '10 ml', fi: '10 ml'}};
  assert.equal(hit('Oxaliplatin Accord 10 ml', vial), true);
  for (const q of ['Oxaliplatin Accord 5 x 10 ml', 'Oxaliplatin Accord 5 mg / 10 ml']) assert.equal(hit(q, vial), false, q);
});

test('the list search finds a package by the whole title of its medicine page', () => {
  const [env] = patientEnv(), hit = (q, e) => vm.runInContext(`searchMatches(${JSON.stringify(e)}, ${JSON.stringify(q)})`, env);
  const factor = {name: 'Nuwiq', strength: '500 IU', substances: 'Simoctocog alfa', atc: 'B02BD02', page_names: ['hyytymistekijä VIII', 'Coagulation factor VIII']};
  for (const q of ['Hyytymistekijä VIII', 'hyytymistekijä  viii ', 'Coagulation factor VIII', 'nuwiq']) assert.equal(hit(q, factor), true, q);
  // Not a part of it, and nothing for a package without a page.
  for (const q of ['Coagulation factor', 'factor VIII', 'Coagulation factor VIII 1000 IU', 'Coagulation factor VIII + 500 IU', 'Coagulation factor VIIIa 500 IU', 'Coagulation factor VIII Refacto']) assert.equal(hit(q, factor), false, q);
  assert.equal(hit('Coagulation factor VIII', {...factor, page_names: undefined}), false);
  // A strength or the name after the title counts when the package has it.
  for (const q of ['Coagulation factor VIII 500 IU', 'coagulation factor viii, 500 IU', 'Hyytymistekijä VIII Nuwiq 500 IU']) assert.equal(hit(q, factor), true, q);
  const three = {name: 'Efavirenz/Emtricitabine/Tenofovir disoproxil Zentiva', strength: '600 mg / 200 mg / 245 mg', page_names: ['efavirentsi, emtrisitabiini ja tenofoviiri', 'Efavirenz + Emtricitabine + Tenofovir']};
  assert.equal(hit('Efavirenz + Emtricitabine + Tenofovir 600 mg / 200 mg / 245 mg', three), true); assert.equal(hit('Efavirenz + Emtricitabine + Tenofovir 300 mg', three), false);
  // A number alone after the title is a whole number: not the start of a longer one, and not that of a package number.
  const apixaban = {name: 'Apixaban Krka', strength: '2.5 mg', NordicArticleNumber: '506263', page_names: ['apiksabaani', 'Apixaban']};
  for (const [q, e] of [['Coagulation factor VIII 5', factor], ['Coagulation factor VIII 50', factor], ['Apixaban 5', apixaban], ['Apixaban 50', apixaban]]) assert.equal(hit(q, e), false, q);
  for (const [q, e] of [['Coagulation factor VIII 500', factor], ['Apiksabaani 2,5', apixaban], ['Apixaban 506263', apixaban], ['Coagulation factor VIII nuw', factor]]) assert.equal(hit(q, e), true, q);
  const prasugrel = {name: 'Prasugrel Stada', substances: 'Prasugrel', page_names: ['prasugreeli', 'Prasugrel', 'Efient']};
  assert.equal(hit('Prasugrel (Efient)', prasugrel), true); assert.equal(hit('Prasugrel (Plavix)', prasugrel), false); assert.equal(hit('Efient', prasugrel), false);
});

test('an everyday word stands for every form that it means, and for no other', () => {
  const [env] = patientEnv(), said = (form, word) => vm.runInContext(`formSaid(fold(${JSON.stringify(form)}), ${JSON.stringify(word)})`, env);
  for (const word of ['pills', 'pilleriä', 'tabs']) for (const [form, n] of [['resoribletti', 1], ['tabletti, kalvopäällysteinen', 1], ['emätinpuikko, tabletti', 0], ['inhalaatiojauhe, kapseli, kova', 0], ['geeli', 0]]) assert.equal(said(form, word), n, `${word}: ${form}`);
  for (const [form, n] of [['inhalaatiosumute, suspensio', 1], ['inhalaationeste, liuos', 2], ['sumutinliuos', 0]]) assert.equal(said(form, 'inhaler'), n, form);
  for (const [form, n] of [['injektioneste, liuos, esitäytetty kynä', 1], ['injektioneste, liuos, esitäytetty injektori', 1], ['injektioneste, liuos, sylinteriampulli', 2], ['injektioneste, liuos', 0]]) assert.equal(said(form, 'kynä'), n, form);
  assert.equal(said('depotlaastari', 'slow release'), 0);
});

test('"yksikköä" in a typed strength finds each kind of unit, and "U" and "IU" are not one', () => {
  const [env] = patientEnv(), fits = (have, typed) => vm.runInContext(`strengthMatches(${JSON.stringify(have)}, normalizeStrength(${JSON.stringify(typed)}))`, env);
  for (const typed of ['100 yksikköä/ml', '100yksikköä / ml', '100 yks/ml', '100 yks./ml', '100 units/ml', '100 unit/ml']) {
    assert.equal(fits('100 U/ml', typed), true, typed); assert.equal(fits('100 IU/ml', typed), true, typed);
    for (const other of ['200 U/ml', '1000 U/ml', '100 U', '100 mg/ml', '100 U/ml + 50 mikrog/ml']) assert.equal(fits(other, typed), false, `${typed}: ${other}`);
  }
  assert.equal(fits('100 U/ml + 50 mikrog/ml', '100 yksikköä/ml + 50 mikrog/ml'), true);
  for (const have of ['100 Allergan-yksikköä', '100 yksikköä', '100 U', '100 KY']) assert.equal(fits(have, '100 yksikköä'), true, have);
  for (const [have, typed, same] of [['100 yksikköä', '100 U', true], ['100 IU', '100 U', false], ['100 Allergan-yksikköä', '100 U', false], ['100 U', '100 IU', false], ['100 U', '100 KY', false], ['100 Speywood-yksikköä', '100 Allergan-yksikköä', false], ['100 mikrog', '100 yksikköä', false]]) assert.equal(fits(have, typed), same, `${typed}: ${have}`);
  for (const [have, typed] of [['1 milj. IU', '1 milj. yksikköä'], ['1 milj. IU', '1 miljoona yksikköä'], ['3500 anti-Xa IU', '3500 anti-Xa yksikköä'], ['10000 IU anti-Xa/ml', '10000 yksikköä/ml'], ['10000 IU anti-Xa/ml', '10000 yksikköä anti-Xa/ml'], ['1440 ELISA U', '1440 yksikköä'], ['1000 IU FVIII / 2400 IU VWF', '1000 yksikköä FVIII / 2400 yksikköä VWF'], ['(300 IU + 150 IU) / 0.48 ml', '(300 yksikköä + 150 yksikköä) / 0,48 ml']]) assert.equal(fits(have, typed), true, typed);
  // A million is not lost.
  for (const [have, typed] of [['1 milj. IU', '1 yksikköä'], ['1 IU', '1 milj. yksikköä'], ['1 MIU', '1 yksikköä'], ['1 KIU', '1 yksikköä']]) assert.equal(fits(have, typed), false, `${typed}: ${have}`);
  // A last zero is no other number; a number with three decimals can be thousands.
  assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(['2.10 mg', '2,1 mg', '10,000 IU', '2.05 mg', '20 mg', '1.00 mg'].map(normalizeStrength))", env)), ['2.1mg', '2.1mg', '10.000iu', '2.05mg', '20mg', '1mg']);
  // The boxes stay apart: the units of two medicines with botulinum toxin are not the same.
  assert.equal(vm.runInContext("new Set(['100 U', '100 yksikköä', '100 Allergan-yksikköä', '100 IU'].map(normalizeStrength)).size", env), 4);
  const pen = {name: 'Humalog', strength: '100 U/ml', substances: 'Insulin lispro', substance_fi: 'lisproinsuliini', atc: 'A10AB04', Company: 'Lilly', NordicArticleNumber: '1', form: 'injektioneste, liuos'};
  const hit = (q, e) => vm.runInContext(`searchMatches(${JSON.stringify(e)}, ${JSON.stringify(q)})`, env);
  for (const q of ['Humalog 100 yksikköä/ml', 'Humalog 100 yks/ml', 'humalog 100 units/ml', 'Humalog 100 U/ml']) assert.equal(hit(q, pen), true, q);
  for (const q of ['100 yksikköä/ml', '100 units/ml']) assert.equal(hit(q, pen), true, q);
  for (const q of ['200 yksikköä/ml', '00 yksikköä/ml', 'yksikköä', 'yksikköä/ml']) assert.equal(hit(q, pen), false, q);
  for (const q of ['Haemate 1000 yks', 'Haemate 1000 units']) assert.equal(hit(q, {...pen, name: 'Haemate', strength: '1000 IU FVIII / 2400 IU VWF'}), true, q);
  for (const q of ['Humalog 200 yksikköä/ml', 'Humalog 10 yksikköä/ml', 'Humalog 100 IU/ml']) assert.equal(hit(q, pen), false, q);
});

test('a pack size is told from a strength', () => {
  const [env] = patientEnv(), pack = q => { const p = vm.runInContext(`typedPack(${JSON.stringify(q)})`, env); return p && [p.text, p.said, p.volume]; };
  assert.deepEqual(pack('Ketipinor 200 mg 100 tablettia'), ['Ketipinor 200 mg tablettia', '100 tablettia', '']);
  assert.deepEqual(pack('Burana 400 mg, 30 kpl'), ['Burana 400 mg', '30 kpl', '']);
  assert.deepEqual(pack('Burana 400 mg 30'), ['Burana 400 mg', '30', '']);
  assert.deepEqual(pack('Klexane 10 x 0,4 ml'), ['Klexane', '10 x 0,4 ml', 'ml']);
  assert.deepEqual(pack('Fucidin 15 g'), ['Fucidin', '15 g', 'g']);
  for (const q of ['Burana 400 mg', 'Panadol 500', 'Panadol 24 mg/ml', 'Panacod 500 mg / 30 mg', 'Mircera 75 mikrog / 0,3 ml', 'Octreotide 10 mg + 2 ml', 'Avamys 27,5 mikrog/annos', 'B12', 'Creon 10 000', '371305']) assert.equal(pack(q), null, q);
});

test('a label that is in the register is never called absent: "Panadol 500 mg" has its card, a strength it lacks gets "Did you mean"', () => {
  const [env] = patientEnv();
  assert.equal(rshow(rans(env, 'Panadol 500 mg')), 'registered:Panadol 500 mg');
  assert.equal(rshow(rans(env, 'Panadol 500mg')), 'registered:Panadol 500 mg');
  assert.equal(rshow(rans(env, 'panadol 125')), 'registered:Panadol 125 mg');
  const lacks = rans(env, 'Panadol 999 mg');
  assert.deepEqual(lacks.map(i => i.state), ['suggest']);
  assert.deepEqual(lacks[0].labels.map(x => x.replace(/ /g, ' ')), ['Panadol 125 mg', 'Panadol 250 mg', 'Panadol 500 mg']);
  for (const lang of ['en', 'fi']) {
    setLanguage(env, lang);
    const html = vm.runInContext(`answerFor('Panadol 500 mg', [], [], ${JSON.stringify(rindex)}).concat(answerFor('Panadol 999 mg', [], [], ${JSON.stringify(rindex)})).map(cardMarkup).join('')`, env);
    assert.doesNotMatch(html, /did not find|Emme löytäneet|not in Fimea|ei ole Fimean/);
  }
  setLanguage(env, 'en');
  assert.deepEqual(rans(env, 'Nonexistium 5 mg').map(i => i.state), ['notfound'], 'only a name that is nowhere is not found');
});

test('without names.json the shortage cards still show, with a note that name search is limited; a later success clears it', async () => {
  let fail = true;
  const [env, get] = pageEnv(['words.js', 'boxes.js', 'patient.js'], url => url === 'boxes.json' ? Promise.reject(Error('boxes.json')) : url === 'names.json' ? (fail ? Promise.resolve({ok: false, status: 503, json: () => Promise.reject(Error('503'))}) : Promise.resolve({ok: true, json: () => Promise.resolve(rindex)})) : new Promise(() => {}));
  vm.runInContext(`snapshotDate='2026-11-25'; currentRows=${JSON.stringify(rnow)}; pastRows=[]; query='buranagel'; ensureNames();`, env);
  await new Promise(r => setTimeout(r, 20));
  let html = get('pt-results').innerHTML.replace(/<[^>]+>/g, ' ').replace(/ /g, ' ');
  assert.ok(html.includes('Fimea lists a shortage.') && html.includes('Buranagel 50 mg/g'), 'shortage cards without the index');
  assert.ok(html.includes('Name search is limited now. Some names may be missing.'));
  // A name that only the index could place is neither "not on the list" nor "not in the register".
  vm.runInContext("query='lantus'; render();", env);
  html = get('pt-results').innerHTML.replace(/<[^>]+>/g, ' ').replace(/ /g, ' ');
  assert.ok(html.includes('We could not check this name now.') && !/did not find|Not on Fimea/.test(html));
  // The visitor searches again and the index loads: the note and the stale error go.
  fail = false; get('load-error').hidden = false;
  vm.runInContext("readQuery('buranagel', true)", env);
  await new Promise(r => setTimeout(r, 20));
  html = get('pt-results').innerHTML.replace(/<[^>]+>/g, ' ').replace(/ /g, ' ');
  assert.ok(html.includes('Fimea lists a shortage.') && !html.includes('limited'));
  assert.equal(get('load-error').hidden, true);
  setLanguage(env, 'fi');
  vm.runInContext("registerNames=null; namesStarted=false; namesFailed=true; render();", env);
  assert.ok(get('pt-results').innerHTML.includes('Nimihaku on nyt rajallinen. Kaikkia nimiä ei ehkä löydy.'));
});

// ---- Review round 3: strength text is one form whatever the spacing, case or unit; a word from the middle of a name gives names only; a register entry with any strength text is found.
test('"Buranagel 50mg/g" and "Yasmin 0.03mg/3mg" show their shortage cards and never a "not on the list" card', () => {
  const [env] = patientEnv();
  for (const q of ['Buranagel 50mg/g', 'BURANAGEL   50 MG/G', 'buranagel 50 mg / g']) assert.equal(rshow(rans(env, q)), 'shortage:Buranagel 50 mg/g 036934 | shortage:Buranagel 50 mg/g 036945', q);
  for (const q of ['Yasmin 0.03mg/3mg', 'yasmin 0,03 mg/3 mg', 'YASMIN  0.03  MG / 3  MG']) assert.equal(rshow(rans(env, q)), 'shortage:Yasmin 0.03 mg / 3 mg 022508 | shortage:Yasmin 0.03 mg / 3 mg 022519', q);
  assert.equal(vm.runInContext("[normalizeStrength('50 mg/g'), normalizeStrength('50MG / G'), normalizeStrength('0,03 mg / 3 mg'), normalizeStrength('0.03mg/3mg'), normalizeStrength('0.3 mg/annos'), normalizeStrength('10 µg'), normalizeStrength('10 mcg'), normalizeStrength('D6, 12, 30'), normalizeStrength('D6,12,30')].join('|')", env), '50mg/g|50mg/g|0.03mg/3mg|0.03mg/3mg|0.3mg/annos|10mikrog|10mikrog|d6.12.30|d6.12.30');
});

test('a word from the middle of a name gives suggestions only: "Asmin" shows no shortage, past or "not on the list" card', () => {
  const [env] = patientEnv();
  const rows = rnow.concat([row('600001', 'Tasminetta', '10 mg')]), gonePast = [Object.assign(row('004000', 'Yasmin', '0.03 mg / 3 mg'), {last_seen: '2024-01-01', removed_on: '2024-02-01'})];
  const idx = {names: rindex.names.concat(['Tasminetta|10 mg', 'Yasminelle|3 mg']), substances: rindex.substances};
  for (const q of ['Asmin', 'asmin', 'minetta', 'oscyamine', 'amin']) {
    const items = plain(vm.runInContext(`answerFor(${JSON.stringify(q)}, ${JSON.stringify(rows)}, ${JSON.stringify(gonePast)}, ${JSON.stringify(idx)})`, env));
    assert.ok(items.every(i => i.state === 'suggest' || i.state === 'notfound'), `${q}: ${items.map(i => i.state)}`);
  }
  const asmin = plain(vm.runInContext(`answerFor('Asmin', ${JSON.stringify(rows)}, ${JSON.stringify(gonePast)}, ${JSON.stringify(idx)})`, env));
  assert.deepEqual(asmin.map(i => i.state), ['suggest']);
  assert.ok(asmin[0].labels.includes('Yasmin'), 'the near name is offered');
  // The same package number still finds a package by its number.
  assert.equal(rans(env, '022508').map(i => i.state).join(), 'shortage');
});

test('a register entry with any strength text is found: "Epipen Auto-Injector 0.3 mg/annos", a homeopathic "D6, 12, 30"', () => {
  const [env] = patientEnv();
  const idx = {names: ['Epipen Auto-Injector|0.15 mg/annos|0.3 mg/annos', 'Aethusa Cynapium Dcg|D6, 12, 30, 200, M, CM, LM I-VI, C6-10000'], substances: []};
  for (const q of ['Epipen Auto-Injector 0.3 mg/annos', 'Epipen Auto-Injector 0.3mg/annos', 'EPIPEN   AUTO-INJECTOR   0,3   MG/ANNOS']) assert.equal(rshow(rans(env, q, idx)), 'registered:Epipen Auto-Injector 0.3 mg/dose', q);  // the English page writes the Finnish unit word "annos" as "dose"
  assert.equal(rshow(rans(env, 'Aethusa Cynapium Dcg D6,12,30,200,M,CM,LMI-VI,C6-10000', idx)).startsWith('registered:Aethusa Cynapium Dcg'), true);
  for (const lang of ['en', 'fi']) {
    setLanguage(env, lang);
    const html = vm.runInContext(`answerFor('Epipen Auto-Injector 0.3 mg/annos', [], [], ${JSON.stringify(idx)}).map(cardMarkup).join('')`, env);
    assert.doesNotMatch(html, /did not find|Emme löytäneet/);
    assert.match(html, /Epipen Auto-Injector/);
  }
  setLanguage(env, 'en');
});

test('a package on the list now is never also shown as past, and a past package shows once', () => {
  const [env] = patientEnv();
  assert.deepEqual(answer(env, 'buranagel').map(i => i.state), ['shortage']);
  assert.equal(answer(env, 'elvanse').length, 1);
});

test('cards have exactly three states with the agreed sentences, the data date and no stock or substitute claims', () => {
  const [env] = patientEnv();
  const card = (q, lang) => { setLanguage(env, lang); return vm.runInContext(`resultsMarkup(answerFor(${JSON.stringify(q)}, ${JSON.stringify(names)}, ${JSON.stringify(gone)}, ${JSON.stringify(index)}))`, env); };
  const text = html => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
  const short = text(card('galantamiini', 'en')), shortFi = text(card('galantamiini', 'fi'));
  for (const piece of ['Fimea lists a shortage.', 'Galantamin Orion 16 mg', '28 capsules', 'Reported start 20 Jun 2024', 'Company’s estimated end Not known', 'Ask your pharmacy.', 'Source: Fimea, updated 25 Nov 2026']) assert.ok(short.includes(piece), piece);
  for (const piece of ['Pakkauksesta on ilmoitus Fimean saatavuushäiriölistalla.', 'Ilmoitettu alkamispäivä 20.6.2024', 'Yrityksen arvioima päättymispäivä', 'Kysy apteekista.', 'Lähde: Fimea, päivitetty 25.11.2026']) assert.ok(shortFi.includes(piece), piece);
  assert.ok(text(card('buranagel', 'en')).includes('Company’s estimated end 1 Feb 2027'));
  const past = text(card('elvanse', 'en')), pastFi = text(card('elvanse', 'fi'));
  for (const piece of ['Not on Fimea’s list now.', 'Elvanse 40 mg', '30 capsules', 'Earlier on the list. Last seen on 15 Sep 2026.', 'This does not show if the pharmacy has it.', 'Source: Fimea, updated 25 Nov 2026']) assert.ok(past.includes(piece), piece);
  for (const piece of ['Ei Fimean listalla nyt.', 'Tämä ei kerro, onko lääkettä apteekissa.', 'Lähde: Fimea, päivitetty 25.11.2026']) assert.ok(pastFi.includes(piece), piece);
  const none = text(card('xqzvt', 'en')), noneFi = text(card('xqzvt', 'fi'));
  assert.ok(none.includes('We did not find this name in Fimea’s medicine register. This does not show if the medicine is available. Check the name on the box or ask your pharmacy. Source: Fimea, updated 25 Nov 2026'));
  assert.ok(noneFi.includes('Emme löytäneet tätä nimeä Fimean lääkerekisteristä. Tämä ei kerro, onko lääke saatavilla. Katso nimi pakkauksesta tai kysy apteekista. Lähde: Fimea, päivitetty 25.11.2026'));
  // A name that is in the register but has no shortage: the "not on the list" card, never "not found" or "unavailable".
  const never = text(card('panadol', 'en')), neverFi = text(card('panadol', 'fi'));
  // The shared sentence and the source come first, then each name with its own status.
  assert.match(never, /This does not show if the pharmacy has it\. Panadol Not on Fimea’s list now\. .*Source: Fimea, updated 25 Nov 2026 ?$/);
  assert.match(neverFi, /Tämä ei kerro, onko lääkettä apteekissa\. Panadol Ei Fimean listalla nyt\. .*Lähde: Fimea, päivitetty 25\.11\.2026 ?$/);
  for (const html of [never, neverFi]) assert.doesNotMatch(html, /did not find|Emme löytäneet|Earlier on the list|Oli aiemmin/);
  vm.runInContext("snapshotDate='2026-01-02'", env);
  assert.ok(text(card('xqzvt', 'en')).includes('updated 2 Jan 2026'));
  // A name that left the list carries the one line that leaving the list does not show that supply returned; it is the only allowed use of the word.
  assert.ok(past.includes('Leaving the list does not show that supply returned.'));
  assert.ok(pastFi.includes('Listalta poistuminen ei osoita, että saatavuus on palautunut.'));
  for (const html of [short, shortFi, none, noneFi, never, neverFi]) assert.ok(!/supply returned|saatavuus on palautunut/.test(html), 'only a name that left the list says it');
  const withoutLeftLine = html => html.replace('Leaving the list does not show that supply returned.', '').replace('Listalta poistuminen ei osoita, että saatavuus on palautunut.', '');
  for (const html of [short, shortFi, past, pastFi, none, noneFi, never, neverFi].map(withoutLeftLine)) assert.doesNotMatch(html, /interchangeable|vaihtokelp|other package|toinen pakkaus|in stock|supply returned|stop taking|lopeta|change your medicine/i);
});

test('translations have matching keys and nonempty Finnish values', () => {
  const translations = vm.runInContext('copy', context);
  assert.deepEqual(Object.keys(translations.fi).sort(), Object.keys(translations.en).sort());
  for (const lang of ['en', 'fi']) for (const [key, value] of Object.entries(translations[lang])) {
    const rendered = typeof value === 'function' ? value(2, 'x', '3') : value;
    assert.ok(typeof rendered === 'string' && rendered.trim(), key);
    assert.doesNotMatch(rendered, /→/, key);
  }
});

test('the built pages carry the same English text as the copy file, so a string is changed in one place', () => {
  const en = vm.runInContext('copy.en', context);
  const decode = s => s.replace(/&amp;/g, '&').replace(/&#x27;/g, "'").replace(/&quot;/g, '"');
  let checked = 0;
  for (const [file, html] of Object.entries(pages)) {
    for (const [, key, text] of html.matchAll(/data-i18n="(\w+)"[^>]*>([^<]*)</g)) {
      assert.equal(typeof en[key], 'string', `${file}: unknown key ${key}`);
      assert.equal(decode(text), en[key], `${file}: ${key}`);
      checked++;
    }
    for (const [, pairs] of html.matchAll(/data-i18n-attr="([^"]+)"/g)) for (const pair of pairs.split(';')) assert.equal(typeof en[pair.split('=')[1]], 'string', `${file}: ${pair}`);
  }
  assert.ok(checked > 80);
  assert.match(pages['professionals.html'], new RegExp(en.heroLine(749, 0).replace('.', '\\.')));
  assert.equal(en.heroLine(714, 43), 'Fimea’s list: 714 packages with a reported shortage now, 43 more expected to start within 2 weeks.');
  assert.equal(en.heroLine(1, 0), 'Fimea’s list: 1 package with a reported shortage now.');
  assert.equal(copy_fi().heroLine(714, 43), 'Fimean listalla: 714 pakkauksella saatavuushäiriö nyt, 43 lisää alkamassa 2 viikon kuluessa.');
  assert.equal(en.sourceNoteEnded('1 Nov 2026', '2 Nov 2026'), 'Source: Fimea shortage file. From our captures: last seen in the capture of 1 Nov 2026, absent on 2 Nov 2026. From the company: the start and end dates.');
  assert.doesNotMatch(copy_fi().listIntro + copy_fi().trendsIntro, /puutteelli|listaa/);
  assert.match(copy_fi().impactCaveat1, /kaupan/);
  for (const lang of ['en', 'fi']) assert.doesNotMatch(vm.runInContext(`copy.${lang}`, context).heroAnswer(537), /pharmacy can usually|apteekki voi yleensä|not flagged short/);
  assert.equal(en.heroAnswer(537), 'Of all packages on Fimea’s list, including any that start after 2 weeks: for 537, the check found another package of the group that the register marks as on the market and not short, and that is not on the shortage list.');
  assert.match(pages['professionals.html'], /hero-answer[^>]*><\/p>|not on the shortage list/);
  assert.doesNotMatch(copy_fi().impactCaveat1, /markkinoilla/);
});

test('no label is all capitals, no numbered markers, no middle-dot strings or arrows in the copy', () => {
  const copy = vm.runInContext('copy', context);
  for (const lang of ['en', 'fi']) for (const [key, value] of Object.entries(copy[lang])) {
    const text = typeof value === 'function' ? value(2, 'x', '3') : value;
    assert.doesNotMatch(text, /^[A-ZÄÖÅ0-9 /·]{6,}$/, key);
    assert.doesNotMatch(text, /\s·\s/, key);
  }
  for (const html of Object.values(pages)) { assert.doesNotMatch(html, /class="kicker"|class="eyebrow"/); assert.doesNotMatch(html, />\s*0\d\s*\/</); }
});

test('veterinary and missing medicine groups have clear labels', () => {
  assert.equal(context.groupName('QN02', 'en'), 'Veterinary medicines');
  assert.equal(context.groupName('QN02', 'fi'), 'Eläinlääkkeet');
  assert.equal(context.groupName('', 'en'), 'Group not listed');
});
test('common forms are understandable and unrecognised forms have a fallback', () => {
  setLanguage(context, 'en');
  for (const form of ['depottabletti', 'injektiokuiva-aine', 'infuusiokonsentraatti', 'depotkapseli', 'depotlaastari', 'jauhe oraaliliuosta varten', 'emulsiovoide', 'purutabletti']) {
    assert.notEqual(context.formText(form), 'Other form', form);
  }
  assert.equal(context.formText('unrecognised form'), 'Other form');
  assert.equal(context.formText(''), '');
});

test('every form falls into one of the twelve pictograms, and each pictogram is drawn', () => {
  const expected = {'tabletti':'tablet', 'purutabletti':'tablet', 'tabletti, kalvopäällysteinen':'tablet', 'depottabletti':'tablet', 'kapseli, kova':'capsule', 'depotkapseli, kova':'capsule', 'silmätipat, liuos':'drops', 'korvatipat, liuos':'drops', 'oraaliliuos':'liquid', 'oraalisuspensio':'liquid',
    'shampoo':'liquid', 'injektioneste, liuos':'injection', 'infuusiokonsentraatti, liuosta varten':'injection', 'injektiokuiva-aine ja liuotin, liuosta varten':'injection', 'emulsiovoide':'tube', 'geeli':'tube', 'depotlaastari':'patch', 'jauhe oraaliliuosta varten':'powder', 'rakeet':'powder',
    'inhalaatiojauhe, kapseli, kova':'inhaler', 'inhalaatiosumute, liuos':'inhaler', 'nenäsumute, liuos':'spray', 'transdermaalisumute, liuos':'spray', 'sumute iholle, liuos':'spray',
    'peräpuikko':'suppository', 'depotlääkevalmiste, kohtuun':'other', 'implantaatti silmän lasiaiseen, asetin':'other', 'implantaatti':'other', '':'other'};
  for (const [form, kind] of Object.entries(expected)) assert.equal(context.formKind(form), kind, form);
  const kinds = Array.from(vm.runInContext('KINDS', context));
  assert.equal(kinds.length, 12);
  for (const kind of kinds) { assert.match(context.formIcon(kind), /<svg class="ficon"[^>]*aria-hidden="true"/); assert.notEqual(context.kindLabel(kind), undefined); }
  assert.ok(vm.runInContext("KINDS.every(k => copy.fi['kind_' + k] && copy.en['kind_' + k] && copy.fi['shelf_' + k] && copy.en['shelf_' + k])", context));
});

test('dates use fixed abbreviations and Finnish numeric format', () => {
  assert.equal(context.dateText('2026-09-21'), '21 Sep 2026');
  // A day that does not exist is no date: a browser alone reads 30 February as 2 March.
  for (const day of ['2027-02-30', '2027-13-01', '2026-02-29']) assert.equal(context.dateText(day), '—', day);
  assert.equal(context.dateText('2028-02-29'), '29 Feb 2028');
  setLanguage(context, 'fi');
  assert.equal(context.dateText('2026-09-21'), '21.9.2026');
  assert.equal(context.timestampText('2026-11-21T00:30:00Z'), '21.11.2026 klo 2.30 Suomen aikaa');
  setLanguage(context, 'en');
  assert.equal(context.timestampText('2026-07-21T00:30:00Z'), '21 Jul 2026, 03:30 Helsinki time');
});

test('cards link to the medicine page, with labelled dates and a structured name, strength, pack, form and group', () => {
  setLanguage(context, 'fi');
  assert.equal(vm.runInContext('copy.fi.count(1)', context), '1 pakkaus');
  assert.equal(vm.runInContext('copy.fi.count(2)', context), '2 pakkausta');
  assert.equal(context.formText('resoribletti'), 'Kielen alle liukeneva tabletti');
  assert.equal(context.formText('peräruiskeliuos'), 'Peräruiske');
  assert.equal(context.groupName('B01', 'fi'), 'Veren ja verenkierron lääkkeet');
  const html = context.pkgCard({name:'Test', NordicArticleNumber:'123456', UnavailableFrom:'2026-11-06', EndingDate:'2026-12-01', atc:'B01', form:'tabletti', strength:'5 mg', pack_label:{en:'30 tablets', fi:'30 tablettia'}}, NOW);
  assert.match(html, /<a href="medicine\.html\?vnr=123456">Test<\/a>/);
  assert.match(html, /Ilmoitettu häiriö/);
  assert.match(html, /<dt>Ilmoitettu alkamispäivä<\/dt><dd>6\.11\.2026<small>15 päivää sitten<\/small>/);
  assert.match(html, /<dt>Yrityksen arvioima päättymispäivä<\/dt><dd>1\.12\.2026<\/dd>/);
  assert.match(nb(html), /<p class="form pkg-spec"><span>5 mg<\/span> <span>30 tablettia<\/span><\/p>/);
  assert.match(html, /<span>Tabletti<\/span><span>Veren ja verenkierron lääkkeet<\/span>/);
  assert.doesNotMatch(html, / · /);
  setLanguage(context, 'en');
  assert.match(context.pkgCard({name:'Test', UnavailableFrom:'2026-12-01', atc:'B01'}, NOW), /Reported as upcoming[\s\S]*<dt>Expected start<\/dt><dd>1 Dec 2026<\/dd>/);
  assert.match(context.pkgCard({name:'Test', UnavailableFrom:'2026-10-01', EndingDate:'2026-11-01', last_seen:'2026-11-20', atc:'B01'}, NOW), /<small class="late">Still listed after the company’s estimate<\/small>/);
  // No capture after the estimate: the badge says only that the date has passed, in both languages.
  const unseen = {name:'Test', UnavailableFrom:'2026-10-01', EndingDate:'2026-11-25', last_seen:'2026-11-24', atc:'B01'}, laterNow = Date.UTC(2026, 10, 29);
  assert.match(context.pkgCard(unseen, laterNow), /<small class="late">The estimate date has passed<\/small>/); assert.doesNotMatch(context.pkgCard(unseen, laterNow), /Still listed/);
  assert.match(context.pkgCard({...unseen, last_seen:'2026-11-25'}, laterNow), /The estimate date has passed/);
  setLanguage(context, 'fi');
  assert.match(context.pkgCard(unseen, laterNow), /<small class="late">Arviopäivä on ohi<\/small>/); assert.doesNotMatch(context.pkgCard(unseen, laterNow), /Yhä listalla/);
  setLanguage(context, 'en');
  assert.match(context.pkgCard({name:'T', atc:'Q02'}, NOW), /<p class="impact impact-vet">Veterinary<\/p>/);
  assert.match(context.pkgCard({name:'T', atc:'Q02', removed_on:'2026-11-10'}, NOW), /<span class="vet">Veterinary<\/span>/);
});

test('Finnish substance aliases and diacritics match English records', () => {
  for (const [query, substance] of [['parasetamoli','paracetamol'], ['ibuprofeeni','ibuprofen'], ['insuliini','insulin']]) {
    assert.ok(context.searchMatches({substances: substance}, query));
  }
  assert.ok(context.searchMatches({name:'Äänekoski'}, 'aanekoski'));
  for (const query of ['parasetam', 'parasetamolia', 'parasetamolit']) assert.ok(context.searchMatches({substances:'paracetamol'},query));
  assert.equal(context.searchMatches({substances:'acetylsalicylic acid'},'as'),false);
  assert.ok(vm.runInContext('Object.keys(aliases).length >= 60', context));
});

test('search finds packages by the Finnish substance name of the register (substance_fi), with Finnish endings', () => {
  const galantamin = {name:'Galantamin Orion', substances:'Galantamine hydrobromide', substance_fi:'galantamiini', atc:'N06DA04'};
  const methyl = {name:'Solu-Medrol', substances:'Methylprednisolone sodium succinate', substance_fi:'metyyliprednisoloni', atc:'H02AB04'};
  const plain = {name:'Prednisolon Orion', substances:'Prednisolone', substance_fi:'prednisoloni', atc:'H02AB06'};
  for (const query of ['galantamiini', 'Galantamiini', 'galantam', 'galantamiinia', 'galantamiinin', 'galantamiinilla', 'galantamiinit', 'galantamiini orion']) assert.ok(context.searchMatches(galantamin, query), query);
  for (const query of ['metyyliprednisoloni', 'metyyliprednisolonin']) { assert.ok(context.searchMatches(methyl, query), query); assert.equal(context.searchMatches(plain, query), false, query); }
  assert.ok(context.searchMatches(Object.assign({strength:'8 mg'}, galantamin), 'galantamiini 8 mg'));
  assert.equal(context.searchMatches(Object.assign({strength:'16 mg'}, galantamin), 'galantamiini 8 mg'), false);
  // Another substance, nonsense and short pieces do not match.
  for (const query of ['tadalafiili', 'galantamiinivalmisteet', 'galantamiini8', 'galantamiinxyz', 'galantamiinix', 'xyzqwerty']) assert.equal(context.searchMatches(galantamin, query), false, query);
  // The word list is the only addition: a package without it behaves as before.
  assert.equal(context.searchMatches({name:'Galantamin Orion', substances:'Galantamine hydrobromide'}, 'galantamiini'), false);
  // "glargiini" is not an ATC name of the register, so it is an alias.
  assert.ok(context.searchMatches({substances:'Insulin glargine'}, 'glargiini'));
  assert.equal(context.searchMatches({substances:'Insulin lispro', substance_fi:'insuliini'}, 'glargiini'), false);
  // The specific alias wins over the general one; the general word still finds both.
  const glargine = {name:'Semglee', substances:'Insulin glargine'}, lispro = {name:'Insulin Lispro Sanofi', substances:'Insulin lispro'};
  // The new aliases take Finnish endings only, and a bad tail finds nothing (not the generic insulin).
  for (const query of ['glargiinin', 'glarg', 'glargininsuliini', 'glargininsuliinia']) assert.ok(context.searchMatches(glargine, query), query);
  for (const query of ['glargiinxyz', 'glargiini8', 'insuliiniglargiinxyz', 'insuliiniglargiini8']) for (const row of [glargine, lispro]) assert.equal(context.searchMatches(row, query), false, query);
  // Real rows of the 24 Nov 2026 build: similar names of other substances do not find them.
  const clobex = {NordicArticleNumber:'066578', name:'Clobex', substances:'Clobetasol propionate', substance_fi:'klobetasoli'}, rimapen = {NordicArticleNumber:'490441', name:'Rimapen', substances:'Rifampicin', substance_fi:'rifampisiini'};
  assert.ok(context.searchMatches(clobex, 'klobetasoli') && context.searchMatches(rimapen, 'rifampisiini'));
  for (const [row, query] of [[clobex, 'klobetasoni'], [rimapen, 'rifamysiini']]) assert.equal(context.searchMatches(row, query), false, query);
  for (const query of ['insuliiniglargiini', 'insuliiniglargiinin', 'glargiini']) { assert.ok(context.searchMatches(glargine, query), query); assert.equal(context.searchMatches(lispro, query), false, query); }
  for (const query of ['insuliini', 'insuliinin']) for (const row of [glargine, lispro]) assert.ok(context.searchMatches(row, query), query);
  // Mirena: found by its substance in both languages; the class label of its ATC code ("progesteroni") is not an ingredient.
  const mirena = {NordicArticleNumber:'370212', name:'Mirena', substances:'Levonorgestrel', substance_fi:'levonorgestreeli'};
  for (const query of ['levonorgestrel', 'levonorgestreeli']) assert.ok(context.searchMatches(mirena, query), query);
  assert.equal(context.searchMatches(mirena, 'progesteroni'), false);
  // Real row: Gastrografin has no Finnish name in the index, so the name of another contrast agent does not find it.
  const gastrografin = {NordicArticleNumber:'027102', name:'Gastrografin', substances:'Sodium amidotrizoate, Meglumine amidotrizoate'};
  assert.equal(context.searchMatches(gastrografin, 'gadopenteettihappo'), false);
  // Real rows: a class word is not an ingredient (Movicol and Moxalole have no "elektrolyytit" in their substances).
  const movicol = {name:'Movicol', substances:'Macrogol 3350, Sodium chloride, Sodium hydrogen carbonate, Potassium chloride'};
  assert.equal(context.searchMatches(movicol, 'elektrolyytit'), false);
});

test('freshness uses the successful check date and distinguishes a build-only fallback', () => {
  setLanguage(context, 'en');
  const today = Date.UTC(2026, 10, 21);
  const recent = context.freshnessInfo({last_checked:'2026-11-18', generated_at:'2026-11-21T12:00:00Z'}, today, today);
  assert.equal(recent.text, 'Checked by Shortage Radar: 18 Nov 2026');
  assert.equal(recent.stale, false);
  assert.equal(context.freshnessInfo({last_checked:'2026-11-17'}, today, today).stale, true);
  const fallback = context.freshnessInfo({last_checked:null, generated_at:'2026-11-17T00:00:00Z'}, today, today);
  assert.match(fallback.text, /^Checked by Shortage Radar: unknown\. Page built: 17 Nov 2026/);
  assert.equal(fallback.stale, true);
  assert.equal(context.freshnessInfo({}, today, today).text, '');
});

test('without the dates of the data the page says that it cannot tell how recent the data is', () => {
  const [env, get] = pageEnv(['home.js']), today = new Date().toISOString().slice(0, 10);
  get('stale'); get('stale-text'); get('source-times').textContent = 'as built';
  // `{}` is what the pages use when the file did not load.
  for (const file of [{}, {snapshot_date: today, last_checked: today}, {last_checked: today, source_metadata: {}}]) {
    env.renderChrome(file);
    assert.equal(get('stale').hidden, false, JSON.stringify(file));
    assert.equal(get('stale-text').textContent, 'The dates of the data could not be loaded, so we cannot say how recent it is.');
  }
  env.renderChrome({snapshot_date: today, last_checked: today, source_metadata: {}});
  assert.equal(get('stale').hidden, true);
  // The dates in the page stay when no date came.
  get('source-times').textContent = 'as built'; env.renderChrome({});
  assert.equal(get('source-times').textContent, 'as built');
});

test('the stale-data warning is shown on every page that loads data', () => {
  const [env, get] = pageEnv(['home.js']);
  get('stale'); get('stale-text'); get('source-times');
  env.renderChrome({snapshot_date:'2026-11-01', last_checked:'2026-11-01', generated_at:'2026-11-01T00:00:00Z', source_metadata:{}});
  assert.equal(get('stale').hidden, false);
  assert.match(get('stale-text').textContent, /more than 3 days ago/);
  assert.doesNotMatch(get('source-times').textContent, /\.\./);
  const today = new Date().toISOString().slice(0, 10);
  env.renderChrome({snapshot_date:today, last_checked:today, source_metadata:{}});
  assert.equal(get('stale').hidden, true);
  for (const html of Object.entries(pages).filter(([f]) => f !== '404.html')) assert.match(html[1], /id="stale"/);
});

const DAY = 86400000;
const httpDate = daysAgo => new Date(Date.now() - daysAgo * DAY).toUTCString();

test('a source file is stale only when its date is more than 2 days old, counted in Helsinki days', () => {
  const today = Date.UTC(2026, 10, 23);
  const stale = (meta) => plain(context.staleSources(meta, today));
  // Fimea changed the file on a Saturday: on Monday it is exactly two days old, so no banner.
  assert.deepEqual(stale({shortages_last_modified:'Sat, 21 Nov 2026 10:00:00 GMT', register_date:'2026-11-21'}), []);
  assert.deepEqual(stale({shortages_last_modified:'Fri, 20 Nov 2026 10:00:00 GMT'}), [{file:'shortages', date:'2026-11-20'}]);
  // 22:30 GMT on the 20th is already the 21st in Helsinki.
  assert.deepEqual(stale({shortages_last_modified:'Fri, 20 Nov 2026 22:30:00 GMT'}), []);
  assert.deepEqual(stale({register_date:'2026-11-20'}), [{file:'register', date:'2026-11-20'}]);
  assert.deepEqual(stale({shortages_last_modified:'Fri, 20 Nov 2026 10:00:00 GMT', register_date:'2026-11-10'}).map(x => x.file), ['shortages', 'register']);
  // An unknown date is not stale.
  assert.deepEqual(stale({}), []);
  assert.deepEqual(stale({shortages_last_modified:'garbage', register_date:'x'}), []);
  assert.equal(vm.runInContext('STALE_DAYS', context), 2);
});

test('the stale-file banner names the file and its date, in English and Finnish', () => {
  const [env, get] = pageEnv(['home.js']);
  get('stale'); get('stale-text'); get('source-times');
  const today = new Date().toISOString().slice(0, 10);
  const fresh = {snapshot_date:today, last_checked:today, generated_at:new Date().toISOString()};
  env.renderChrome(dict(fresh, {source_metadata:{shortages_last_modified:httpDate(0), register_date:today}}));
  assert.equal(get('stale').hidden, true);
  const old = {shortages_last_modified:'Fri, 06 Nov 2026 10:00:00 GMT', register_date:today};
  env.renderChrome(dict(fresh, {source_metadata:old}));
  assert.equal(get('stale').hidden, false);
  assert.equal(get('stale-text').textContent, 'Fimea’s shortage file has not changed since 6 Nov 2026, more than 2 days ago. The list may be out of date.');
  env.renderChrome(dict(fresh, {source_metadata:{shortages_last_modified:httpDate(0), register_date:'2026-11-05'}}));
  assert.equal(get('stale-text').textContent, 'Fimea’s basic register is dated 5 Nov 2026, more than 2 days ago. Information on interchangeable packages may be out of date.');
  env.renderChrome(dict(fresh, {source_metadata:{shortages_last_modified:'Fri, 06 Nov 2026 10:00:00 GMT', register_date:'2026-11-05'}}));
  assert.match(get('stale-text').textContent, /shortage file.*register/);
  // Switching the language redraws the banner and the footer line without a new load.
  vm.runInContext("setLanguage('fi', null)", env);
  assert.equal(get('stale-text').textContent, 'Fimean saatavuushäiriötiedosto on muuttunut viimeksi 6.11.2026, yli 2 päivää sitten. Lista voi olla vanhentunut. Fimean perusrekisterin päiväys on 5.11.2026, yli 2 päivää sitten. Tiedot vaihtokelpoisista valmisteista voivat olla vanhentuneita.');
});

// A direct link to an EU critical medicines page: the page's own script runs against a fake document, and source.json is what the build wrote next to it.
async function directLink(script, meta) {
  const elements = {};
  const get = id => elements[id] ||= {textContent:'', innerHTML:'', hidden:true, href:'', value:'', options:[], children:[], clientWidth:400, dataset:{}, open:false, addEventListener(){}, setAttribute(){}, append(){}, replaceChildren(){}, focus(){}, scrollIntoView(){}, classList:{toggle(){}, add(){}, remove(){}}};
  const requested = [];
  const document = {getElementById:get, documentElement:{dataset:{page:'critical'},classList:{remove(){}}}, querySelector:()=>({}), querySelectorAll:()=>[], createElement:()=>get('x' + Math.random()), addEventListener(){}};
  const env = vm.createContext({Intl, Date, URLSearchParams, matchMedia:() => ({matches:false}), document, navigator:{language:'en'}, localStorage:{getItem:()=>null,setItem(){}},
    fetch:url => { requested.push(url); return Promise.resolve({ok:true, json:() => Promise.resolve(meta)}); }, location:{search:''}});
  vm.runInContext(shared + '\n' + read(script), env);
  await new Promise(resolve => setTimeout(resolve, 20));
  return [get, requested];
}

test('the stale warning also shows on the EU critical medicines page, a code page and the methods page, from the same build’s source.json', async () => {
  const meta = {snapshot_date:'2026-11-23', last_checked:'2026-11-23', generated_at:new Date().toISOString(), source_metadata:{shortages_last_modified:'Fri, 20 Nov 2026 09:00:00 GMT', register_date:'2026-11-19'}};
  // Every EU page (the list, a code page, the methods page) loads critical.js; without a filter on the page it only swaps the language-dependent attributes.
  for (const script of ['critical.js']) {
    const [get, requested] = await directLink(script, meta);
    assert.deepEqual(requested, ['source.json'], script);
    assert.equal(get('stale').hidden, false, script);
    assert.match(get('stale-text').textContent, /shortage file has not changed since 20 Nov 2026.*register is dated 19 Nov 2026/, script);
  }
  const fresh = JSON.parse(JSON.stringify(meta)); fresh.source_metadata = {shortages_last_modified:new Date().toUTCString(), register_date:new Date().toISOString().slice(0, 10)}; fresh.last_checked = fresh.snapshot_date = new Date().toISOString().slice(0, 10);
  const [get] = await directLink('critical.js', fresh);
  assert.equal(get('stale').hidden, true);
  // The built EU pages carry the banner element, and load the one script.
  const out = JSON.parse(execFileSync('python', ['-c', "import json,sys;sys.path.insert(0,'scripts');sys.path.insert(0,'tests');import test_critical as t;from critical_pages import render_critical;e,p,d=t.fixture();m=t.matches_of(e,p,d);import critical as C;r=C.current_rows(e,m);print(json.dumps(render_critical({'eu':t.EU,'rows':r,'counts':C.counts(r),'history':C.history(e,m,[]),'archive_start':'2026-09-15','snapshot_date':'2026-11-23','source_metadata':t.SOURCES})))"], {encoding:'utf8', maxBuffer:256*1024*1024}));
  const names = Object.keys(out);
  assert.ok(names.includes('critical.html') && names.includes('critical-methods.html') && names.some(n => /^critical-[A-Z0-9]+\.html$/.test(n)));
  for (const name of names) {
    assert.match(out[name], /id="stale"/, name);
    assert.match(out[name], /src="assets\/critical\.[0-9a-f]{10}\.js"/, name);
  }
});

test('the home page shows when Fimea’s file changed and when Shortage Radar checked, next to the headline', () => {
  const [env, get] = pageEnv(['home.js']);
  get('hero-fresh'); get('hero-file'); get('hero-checked'); get('source-times'); get('stale'); get('stale-text');
  const meta = {snapshot_date:'2026-11-23', last_checked:'2026-11-23', generated_at:'2026-11-23T05:00:00Z', source_metadata:{shortages_last_modified:'Sun, 22 Nov 2026 23:20:01 GMT', register_date:'2026-11-23', register_last_modified:'Mon, 23 Nov 2026 00:31:00 GMT'}};
  env.renderChrome(meta);
  assert.equal(get('hero-fresh').hidden, false);
  assert.equal(get('hero-file').textContent, 'Fimea file modified 23 Nov 2026');
  assert.equal(get('hero-checked').textContent, 'Checked 23 Nov 2026');
  assert.match(get('source-times').textContent, /Fimea file last modified: 23 Nov 2026, 01:20 Helsinki time/);
  vm.runInContext("setLanguage('fi', null)", env);
  assert.equal(get('hero-file').textContent, 'Fimean tiedosto muokattu 23.11.2026');
  assert.equal(get('hero-checked').textContent, 'Tarkistettu 23.11.2026');
  // No file time: the line says so instead of showing nothing, and a failed check date is never replaced by the build time.
  env.renderChrome({snapshot_date:'2026-11-23', last_checked:null, generated_at:'2026-11-23T05:00:00Z', source_metadata:{}});
  assert.equal(get('hero-file').textContent, 'Fimean tiedosto muokattu ei tiedossa');
  assert.match(get('hero-checked').textContent, /^Saatavuustutka tarkisti: ei tiedossa\. Sivu koostettu: /);
  assert.match(pages['professionals.html'], /id="hero-fresh"[^>]* hidden/);
  assert.ok(pages['professionals.html'].indexOf('id="hero-line"') < pages['professionals.html'].indexOf('id="hero-fresh"') && pages['professionals.html'].indexOf('id="hero-fresh"') < pages['professionals.html'].indexOf('id="hero-label"'));
});

const homeWith = (impact, soon = 42) => JSON.parse(execFileSync('python', ['-c', `import json,sys;sys.path.insert(0,'scripts');from pages import render_pages;print(json.dumps(render_pages(714, ${impact}, None, ${soon}, '2026-11-24')['professionals.html']))`], {encoding: 'utf8'}));

test('the home status strip shows the headline counts and the interchangeable count, each linking to its list view', () => {
  const html = homeWith("{'substitute': 539, 'no_alternative': 61, 'nogroup': 117, 'vet': 39}");
  const strip = html.match(/<ul class="strip"[\s\S]*?<\/ul>/)[0];
  assert.match(strip, /href="shortages\.html\?status=now&asof=2026-11-24"[^>]*><span class="strip-num" id="strip-now-num">714<\/span><span class="strip-label" data-i18n="stripNow">Short now</);
  assert.match(strip, /href="shortages\.html\?status=soon&within=14&asof=2026-11-24"[^>]*><span class="strip-num" id="strip-soon-num">42<\/span>/);
  assert.match(strip, /href="shortages\.html\?impact=substitute&asof=2026-11-24"[^>]*><span class="strip-num" id="strip-sub-num">539<\/span>/);
  assert.doesNotMatch(strip, /<li hidden/);
  // Without impact data the third tile is hidden instead of showing a made-up 0.
  assert.match(homeWith('None').match(/<li[^>]*id="strip-sub"/)[0], / hidden/);
  assert.doesNotMatch(html, /eu-hero-art/);
  // The strip sits between the headline and the search, and makes no claim about stock.
  assert.ok(html.indexOf('id="hero-line"') < html.indexOf('role="search"') && html.indexOf('role="search"') < html.indexOf('class="strip"'));
  for (const lang of ['en', 'fi']) {
    const t = vm.runInContext(`copy.${lang}`, context);
    for (const key of ['homeNotes', 'heroReading', 'heroSub', 'triageVetNote', 'triageHint', 'impactLink', 'hint'])
      assert.ok(t[key] && t[key].length > 5, `${lang} dropdown ${key}`);
    for (const key of ['stripNow', 'stripSoon', 'stripSub', 'stripLabel']) assert.equal(typeof t[key], 'string', `${lang} ${key}`);
    assert.doesNotMatch([t.stripNow, t.stripSoon, t.stripSub].join(' '), /in stock|available at|varastossa|saatavilla/i);
  }
  const css = fs.readFileSync('site/style.css', 'utf8');
  assert.match(css, /\.strip li\{[^}]*animation:strip-in/);
  assert.match(css, /@media \(prefers-reduced-motion:reduce\)\{\*,\*::before,\*::after\{animation:none!important/);
});

test('the home status strip is filled from the same data as the headline and the triage, in both languages', () => {
  const [env, get] = pageEnv(['home.js']);
  for (const id of ['hero-line', 'hero-label', 'hero-answer', 'triage-list', 'triage-vet', 'shelf', 'newest', 'facts', 'facts-since', 'facts-title', 'strip-now-num', 'strip-soon-num', 'strip-sub-num', 'strip-sub', 'strip-now-link', 'strip-soon-link', 'strip-sub-link', 'strip-asof']) get(id);
  get('triage-vet').parentElement = {hidden: false};
  vm.runInContext("data = {snapshot_date: '2026-11-24', short_now: 714, expected_soon: 42, impact: {substitute: 539, no_alternative: 61, nogroup: 117, vet: 39}, forms: {}, newest: [], longest: [], total: 756, company_count: 10}", env);
  for (const lang of ['en', 'fi']) {
    vm.runInContext(`language='${lang}'`, env);
    env.renderHome();
    assert.equal(get('strip-now-num').textContent, vm.runInContext('numberText(714)', env));
    assert.equal(get('strip-soon-num').textContent, vm.runInContext('numberText(42)', env));
    assert.equal(get('strip-sub-num').textContent, vm.runInContext('numberText(539)', env));
    assert.equal(get('strip-sub').hidden, false);
    assert.equal(get('strip-now-link').href, 'shortages.html?status=now&asof=2026-11-24');
    assert.equal(get('strip-soon-link').href, 'shortages.html?status=soon&within=14&asof=2026-11-24');
    assert.equal(get('strip-sub-link').href, 'shortages.html?impact=substitute&asof=2026-11-24');
    assert.ok(get('hero-line').textContent.includes('714') && get('hero-line').textContent.includes('42'));
    assert.ok(get('hero-answer').textContent.includes('539'));
  }
  vm.runInContext("data = {short_now: 3, expected_soon: 0, impact: null, forms: {}, newest: [], longest: [], total: 3, company_count: 1}", env);
  env.renderHome();
  assert.equal(get('strip-now-num').textContent, '3');
  assert.equal(get('strip-soon-num').textContent, '0');
});

test('each chart point has the same date, count and source in the table on phones and desktop', () => {
  const [env, get] = pageEnv();
  const history = [
    {date:'2024-11-18',count:670,imported:true},
    {date:'2026-12-14',count:755,imported:false},
    {date:'2026-12-15',count:753,imported:false}
  ];
  for (const lang of ['en', 'fi']) {
    vm.runInContext(`language='${lang}'`, env);
    env.drawTable(history);
    const rows = [...get('chart-table').innerHTML.matchAll(/<td>([^<]+)<\/td><td>(\d+)<\/td><td>([^<]+)<\/td>/g)]
      .map(m => m.slice(1)).reverse();
    assert.deepEqual(rows.map(row => Number(row[1])), history.map(h => h.count));
    for (const width of [245, 275, 652]) {
      env.drawChart(history, 14, width);
      const points = [...get('chart').innerHTML.matchAll(/<title>([^:]+): (\d+) [^(]+\(([^)]+)\)<\/title>/g)];
      assert.deepEqual(points.map(m => m.slice(1)), rows);
      const chart = get('chart').innerHTML;
      const dates = [...chart.matchAll(/<text x="([\d.]+)" y="(\d+)"[^>]*>([^<]+)<\/text>/g)]
        .filter(m => rows.some(row => row[0] === m[3]));
      assert.deepEqual(dates.map(m => m[3]), rows.map(row => row[0]));
      assert.ok(dates.every(m => Number(m[2]) >= 236 + 20));
      if (width < 300) assert.notEqual(dates[1][2], dates[2][2]);
    }
  }
});

test('daily captures keep every point apart at any width, and the latest count sits above the last points', () => {
  const [env, get] = pageEnv();
  const start = Date.parse('2026-11-01');
  const history = [{date:'2024-11-18',count:670,imported:true}]
    .concat(Array.from({length:31}, (_, i) => ({date:new Date(start + i * 86400000).toISOString().slice(0, 10), count:740 + (i % 5), imported:false})));
  for (const width of [300, 1200]) {
    env.drawChart(history, 14, width);
    const chart = get('chart').innerHTML;
    const circles = [...chart.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"/g)].map(m => m.slice(1).map(Number));
    assert.equal(circles.length, history.length);
    const daily = circles.slice(1);
    // No two neighbouring points of the run overlap, and all have one size: a narrow chart scrolls instead of squeezing the days.
    assert.ok(daily.every((c, i) => i === 0 || c[0] - daily[i - 1][0] >= c[2] + daily[i - 1][2]));
    assert.deepEqual([...new Set(circles.map(c => c[2]))], [3.2]);
    const label = chart.match(/<text x="[\d.]+" y="([\d.]+)"[^>]*text-anchor="end">Latest <tspan/);
    assert.ok(label && Number(label[1]) < Math.min(...daily.map(c => c[1] - c[2])));
  }
});

test('a long history scrolls sideways beside a fixed value axis, from the latest capture, with the Mondays named', () => {
  const [env, get] = pageEnv();
  // The last capture is today's: the page writes the year behind a day that is more than half a year away, and then fewer days fit.
  const start = Math.floor(Date.now() / 86400000) * 86400000 - 99 * 86400000;
  const history = [{date:'2024-11-18',count:670,imported:true}]
    .concat(Array.from({length:100}, (_, i) => ({date:new Date(start + i * 86400000).toISOString().slice(0, 10), count:740 + (i % 5), imported:false})));
  const plotWidth = () => Number(get('chart').innerHTML.match(/<svg width="([\d.]+)" height="\d+" role="img"/)[1]);
  env.drawChart(history, 14, 320);
  let chart = get('chart').innerHTML;
  const [axis, plot] = chart.split('id="chart-scroll"');
  // The numbers of the value axis are outside the box that scrolls, and the box can be reached with the keyboard and has a name.
  assert.match(axis, />650<\/text>/);
  assert.doesNotMatch(plot, />650<\/text>/);
  assert.match(plot, /^ role="group" aria-labelledby="chart-title" tabindex="0">/);
  assert.match(chart, /<p class="tr-notes"><span>Scroll the chart sideways to see earlier dates\.<\/span>/);
  assert.ok(plotWidth() > 100 * 9);
  // About a month of days fits in the part of a phone chart that is seen at once.
  const days = [...plot.matchAll(/<circle cx="([\d.]+)"/g)].map(m => Number(m[1])).filter(x => x > plotWidth() - (320 - 46));
  assert.ok(days.length >= 25 && days.length <= 35, `${days.length} days`);
  // Every named week is a Monday, and no two dates on a line touch.
  const texts = [...plot.matchAll(/<text x="([\d.]+)" y="266"[^>]*?( text-anchor="(\w+)")?>([^<]+)<\/text>/g)].map(m => ({x:Number(m[1]), anchor:m[3] || 'start', text:m[4], width:m[4].length * 8}));
  const weeks = texts.filter(m => m.anchor === 'middle');
  assert.ok(weeks.length >= 8);
  const mondays = new Set(history.filter(h => new Date(h.date).getUTCDay() === 1).map(h => env.nearDate(h.date)));
  assert.ok(weeks.every(m => mondays.has(m.text)));
  const spans = texts.map(m => m.anchor === 'middle' ? [m.x - m.width / 2, m.x + m.width / 2] : m.anchor === 'end' ? [m.x - m.width, m.x] : [m.x, m.x + m.width]).sort((a, b) => a[0] - b[0]);
  assert.ok(spans.every((s, i) => i === 0 || s[0] >= spans[i - 1][1]));
  // The latest capture is in view first; a second drawing keeps the place, counted from the latest day.
  const box = get('chart-scroll');
  Object.assign(box, {scrollWidth:1000, clientWidth:274, scrollLeft:726});
  env.drawChart(history, 14, 320);
  assert.equal(box.scrollLeft, 726);
  box.scrollLeft = 400;
  env.drawChart(history, 14, 320);
  assert.equal(box.scrollLeft, 400);
  // A history that fits has nothing to scroll: no note and no extra stop for the keyboard.
  env.drawChart(history.slice(-20), 14, 1200);
  chart = get('chart').innerHTML;
  assert.equal(plotWidth(), 1200 - 46);
  assert.doesNotMatch(chart, /tabindex|sideways/);
  vm.runInContext("language='fi'", env);
  env.drawChart(history, 14, 320);
  assert.match(get('chart').innerHTML, /Vieritä kaaviota sivusuunnassa, niin näet aiemmat päivät\./);
});

test('one sentence above the chart compares the latest count with the capture about three months earlier, in both directions', () => {
  const [env, get] = pageEnv();
  const sentence = history => { env.drawChart(history, 14, 320); return nb((get('chart').innerHTML.match(/^<p class="tr-change">([^<]+)<\/p>/) || [])[1] || ''); };
  const now = {date:'2026-12-23',count:777}, near = {date:'2026-12-01',count:900};
  // 24 Sep is 90 days before 23 Dec, and 25 Sep is only 89: the last capture that is old enough is taken, never a later or a lower one.
  const at = (date, count) => [{date:'2024-11-18',count:670}, {date:'2026-09-15',count:600}, {date,count}, {date:'2026-09-25',count:500}, near, now];
  assert.equal(sentence(at('2026-09-23', 737)), '777 packages on 23 Dec 2026, 40 more than on 23 Sep 2026.');
  assert.equal(sentence(at('2026-09-24', 780)), '777 packages on 23 Dec 2026, 3 fewer than on 24 Sep 2026.');
  assert.equal(sentence(at('2026-09-24', 777)), '777 packages on 23 Dec 2026, the same number as on 24 Sep 2026.');
  // Nothing is said without a capture near that day: 104 days is the limit.
  assert.match(sentence([{date:'2026-09-10',count:700}, near, now]), /77 more than on 10 Sep 2026/);
  assert.equal(sentence([{date:'2026-09-09',count:700}, near, now]), '');
  assert.equal(sentence([near, now]), '');
  vm.runInContext("language='fi'", env);
  assert.equal(sentence(at('2026-09-23', 737)), 'Listalla oli 23.12.2026 yhteensä 777 pakkausta, 40 enemmän kuin 23.9.2026.');
  assert.equal(sentence(at('2026-09-24', 780)), 'Listalla oli 23.12.2026 yhteensä 777 pakkausta, 3 vähemmän kuin 24.9.2026.');
  assert.equal(sentence(at('2026-09-24', 777)), 'Listalla oli 23.12.2026 yhteensä 777 pakkausta, yhtä monta kuin 24.9.2026.');
});

test('history and end-date rendering uses translated dates and states one dated fact', () => {
  const [env, get] = pageEnv();
  const history = [{date:'2024-11-18',count:670,imported:true},{date:'2026-11-21',count:751,imported:false}];
  const changes = {current:700,changed:37,from:'2026-09-15',to:'2026-11-21',max_gap_days:14};
  env.drawChart(history,14); env.drawEndChanges(changes);
  assert.match(get('chart').innerHTML, /18 Nov 2024/);
  assert.doesNotMatch(get('chart').innerHTML, /2024-11-18/);
  assert.match(get('chart').innerHTML, /no captures, 733 days/);
  assert.equal(get('end-changes-text').textContent, '37 of the 700 notices on the list changed the estimated end date in our captures from 15 Sep 2026 to 21 Nov 2026.');
  assert.match(get('end-changes-note').textContent, /at most 14 days after the capture before it\. A change across a longer gap is not counted/);
  assert.doesNotMatch(get('end-changes-text').textContent + get('end-changes-note').textContent, /%|share|past the estimate|delay/i);
  assert.match(get('chart').innerHTML, /font-size="16"[^>]*>650<\/text>/);
  assert.deepEqual([...new Set([...get('chart').innerHTML.matchAll(/<text [^>]*font-size="(\d+)"/g)].map(m => m[1]))], ['16']);
  assert.match(get('chart').innerHTML, />Latest <tspan font-weight="600">751<\/tspan><\/text>/);
  // The gap is hatched, named inside the band and on the time axis by a break mark at each side.
  assert.match(get('chart').innerHTML, /fill="url\(#tr-hatch\)"/);
  assert.match(get('chart').innerHTML, /text-anchor="middle">733 d<\/text>/);
  assert.equal((get('chart').innerHTML.match(/<path d="(M[^"]+)" stroke="#575042" stroke-width="1.5"/)[1].match(/M/g) || []).length, 2);
  assert.match(get('chart').innerHTML, /Hatched area: no captures, 733 days\./);
  assert.doesNotMatch(get('chart').innerHTML, /Grey area|#e7decb/);
  assert.match(get('chart').innerHTML, /The vertical axis starts at 650\./);
  assert.match(get('chart').innerHTML, /<p class="tr-notes">.*automatically after its estimated end date.*without supply having returned\./);
  env.drawTable(history);
  assert.match(get('chart-table').innerHTML, /<td>21 Nov 2026<\/td><td>751<\/td><td>saved by this project<\/td>/);
  vm.runInContext("language='fi'",env);
  env.drawChart(history,14); env.drawEndChanges(changes);
  assert.match(get('chart').innerHTML, /18\.11\.2024/);
  assert.match(get('chart').innerHTML, /ei tilannekuvia/);
  assert.match(get('chart').innerHTML, />Viimeisin <tspan font-weight="600">751<\/tspan><\/text>/);
  assert.match(get('chart').innerHTML, />733 pv<\/text>/);
  assert.match(get('chart').innerHTML, /Viivoitettu alue: ei tilannekuvia, 733 päivää\./);
  assert.equal(get('end-changes-text').textContent, 'Listalla olevista 700 ilmoituksesta 37 ilmoituksen arvioidun päättymispäivän havaittiin muuttuneen tilannekuvissamme 15.9.2026–21.11.2026.');
  assert.match(get('end-changes-note').textContent, /enintään 14 päivää aiemmin\. Pidemmän aukon yli tapahtunutta muutosta ei lasketa/);
  env.drawEndChanges(null);
  assert.equal(get('end-changes-text').textContent, '');
  env.drawDates({snapshot_date:'2026-11-21',last_checked:'2026-11-20',archive_start:'2024-11-18'});
  assert.equal(get('data-date').textContent, 'Aineisto 21.11.2026');
});

test('pack sizes use the unit and the form is named on its own line', () => {
  setLanguage(context, 'en');
  const tablets = {name:'T', form:'tabletti, kalvopäällysteinen', pack:'98', pack_label:{en:'98 tablets', fi:'98 tablettia'}, atc:'N02'};
  assert.match(context.pkgCard(tablets, NOW), /<p class="form pkg-spec"><span>98\u00a0tablets<\/span><\/p>/);
  assert.match(context.pkgCard({...tablets, form:'injektioneste, liuos', pack:'5 ml', pack_label:{en:'5 ml', fi:'5 ml'}}, 0), /<p class="form pkg-spec"><span>5\u00a0ml<\/span><\/p><p class="pkg-kind"><span>Injection<\/span>/);
  assert.match(context.pkgCard({...tablets, form:'purutabletti', pack_label:{en:'30 tablets', fi:'30 tablettia'}}, 0), /<span>Chewable tablet<\/span>/);
  assert.match(context.pkgCard({...tablets, pack_label:undefined}, 0), /<span>98<\/span>/);
  setLanguage(context, 'fi');
  assert.match(context.pkgCard(tablets, 0), /<span>98\u00a0tablettia<\/span>/);
  setLanguage(context, 'en');
});

test('what to do names the pharmacy and points to Fimea without contact data', () => {
  const copy = vm.runInContext('copy', context);
  assert.match(copy.en.whatText, /^Ask your pharmacy if /);
  assert.match(copy.fi.whatText, /^Kysy apteekista, /);
  assert.equal(copy.en.moreInfo('Example Oy'), 'For more about this package, contact the company (Example Oy).');
  assert.equal(copy.en.moreInfoUrl, 'https://fimea.fi/en/databases_and_registers/shortages');
  assert.equal(copy.fi.moreInfoUrl, 'https://fimea.fi/laakehaut_ja_luettelot/saatavuushairio-uusi');
  assert.doesNotMatch(context.pkgCard({name:'T', atc:'N02', Company:'Example Oy', contact:'CONTACT-PLACEHOLDER'}, 0), /CONTACT-PLACEHOLDER/);
});

test('the q parameter and filters are read from the address and written back', () => {
  const queryFromUrl = search => vm.runInContext('queryFromUrl', context)(search);
  assert.equal(queryFromUrl('?q=599361'), '599361');
  assert.equal(queryFromUrl('?x=1'), '');
  assert.equal(queryFromUrl('?q=%20Burana%20'), 'Burana');
  assert.ok(context.searchMatches({NordicArticleNumber:'599361', name:'Other'}, queryFromUrl('?q=599361')));
  const f = context.parseFilters('?q=burana&status=soon&group=N&form=tablet&company=Orion%20Corporation&sort=name');
  assert.deepEqual({...f}, {q:'burana', impact:'', status:'soon', group:'N', form:'tablet', company:'Orion Corporation', sort:'name'});
  assert.equal(context.filtersToQuery(f), 'q=burana&status=soon&group=N&form=tablet&company=Orion+Corporation&sort=name');
  assert.deepEqual({...context.parseFilters('?status=bogus&form=bogus&sort=bogus&impact=bogus')}, {q:'', impact:'', status:'', group:'', form:'', company:'', sort:''});
  assert.equal(context.filtersToQuery(context.parseFilters('')), '');
});

test('the default order lists current shortages newest first, then those starting soon, soonest first', () => {
  const rows = [
    {name:'Old', UnavailableFrom:'2025-01-01'}, {name:'Soon later', UnavailableFrom:'2026-12-05'}, {name:'New', UnavailableFrom:'2026-11-20'},
    {name:'Soon first', UnavailableFrom:'2026-11-25'}, {name:'Mid', UnavailableFrom:'2026-06-01'}];
  const order = (sort) => Array.from(context.sortPackages(rows, sort, NOW, 'en')).map(e => e.name);
  assert.deepEqual(order(''), ['New', 'Mid', 'Old', 'Soon first', 'Soon later']);
  assert.deepEqual(order('longest'), ['Old', 'Mid', 'New', 'Soon first', 'Soon later']);
  assert.deepEqual(order('name'), ['Mid', 'New', 'Old', 'Soon first', 'Soon later']);
  assert.deepEqual(order('end'), order('end').slice().sort(), 'a missing end date sorts last without throwing');
});

test('filters combine status, group, form and company with the search', () => {
  const rows = [
    {name:'Burana', UnavailableFrom:'2026-10-01', atc:'M01AE01', form:'tabletti, kalvopäällysteinen', Company:'Orion'},
    {name:'Burana gel', UnavailableFrom:'2026-12-01', atc:'M02AA13', form:'geeli', Company:'Orion'},
    {name:'Eye', UnavailableFrom:'2026-10-02', atc:'S01XA', form:'silmätipat, liuos', Company:'Santen'}];
  const run = f => Array.from(context.filterPackages(rows, {q:'', status:'', group:'', form:'', company:'', ...f}, NOW)).map(e => e.name);
  assert.deepEqual(run({}), ['Burana', 'Burana gel', 'Eye']);
  assert.deepEqual(run({status:'soon'}), ['Burana gel']);
  assert.deepEqual(run({status:'now'}), ['Burana', 'Eye']);
  assert.deepEqual(run({group:'M'}), ['Burana', 'Burana gel']);
  assert.deepEqual(run({group:'eye'}), ['Eye']);
  assert.deepEqual(run({form:'tube'}), ['Burana gel']);
  assert.deepEqual(run({company:'Santen'}), ['Eye']);
  assert.deepEqual(run({q:'burana', company:'Orion', status:'now'}), ['Burana']);
});

test('the timeline model places the start, today and the estimate, and reports a late estimate', () => {
  const e = {UnavailableFrom:'2026-11-01', EndingDate:'2026-12-01', end_changes:[{seen:'2026-11-05', date:'2026-11-15'}, {seen:'2026-11-14', date:'2026-12-01'}]};
  const model = context.timelineModel(e, NOW);
  assert.equal(model.status, 'now');
  assert.equal(model.late, false);
  assert.deepEqual(Array.from(model.order), ['start', 'today', 'end']);
  assert.equal(model.daysSinceStart, 20);
  assert.equal(model.daysToEstimate, 10);
  assert.deepEqual(plain(model.earlier.map(x => [x.date, x.seen])), [['2026-11-15', '2026-11-05']]);
  assert.equal(model.currentSeen, '2026-11-14');
  const pos = Object.fromEntries(model.marks.map(m => [m.key, m.pos]));
  assert.equal(pos.start, 0); assert.equal(pos.end, 1); assert.ok(pos.today > 0 && pos.today < 1);
  const late = context.timelineModel({UnavailableFrom:'2026-10-01', EndingDate:'2026-11-11'}, NOW);
  assert.equal(late.late, true); assert.equal(late.daysPastEstimate, 10); assert.equal(late.daysToEstimate, null);
  assert.deepEqual(Array.from(late.order), ['start', 'end', 'today']);
  const soon = context.timelineModel({UnavailableFrom:'2026-11-25', EndingDate:'2026-12-25'}, NOW);
  assert.equal(soon.status, 'soon'); assert.equal(soon.startPassed, false); assert.deepEqual(Array.from(soon.order), ['today', 'start', 'end']);
  const open = context.timelineModel({UnavailableFrom:'2026-11-01'}, NOW);
  assert.equal(open.hasEnd, false); assert.deepEqual(Array.from(open.order), ['start', 'today']);
});

test('this week summary and how-we-count note state their window and counts', () => {
  const [env, get] = pageEnv();
  const week = {from:'2026-11-13', to:'2026-11-21', days:8, new:77, left:70, count_from:751, count_to:758};
  env.drawWeek(week);
  assert.equal(get('week').hidden, false);
  const facts = get('week-facts').innerHTML;
  assert.match(facts, /<dt>New on the list<\/dt><dd class="fact-num">77<\/dd>/);
  assert.match(facts, /<dt>Left the list<\/dt><dd class="fact-num">70<\/dd>/);
  assert.match(facts, /<dd class="fact-num">758<\/dd><dd class="fact-note">758 now, 751 on 13 Nov 2026<\/dd>/);
  assert.match(facts, /New records listed since 13 Nov 2026, including any that left again\./);
  assert.match(get('week-window').textContent, /capture of 13 Nov 2026, 8 days earlier/);
  assert.doesNotMatch(facts, /estimated end date/);
  env.drawWeek({...week, left_on_end: 60});
  assert.match(get('week-facts').innerHTML, /This does not show that supply returned\. 60 of them were still listed on the estimated end date\./);
  assert.equal(get('feed-link').href, 'feed.xml');
  env.drawWeek(null);
  assert.equal(get('week').hidden, true);
  vm.runInContext("language='fi'", env);
  env.drawWeek(week);
  assert.equal(get('feed-link').href, 'feed-fi.xml');
  assert.match(get('week-facts').innerHTML, /Uudet listalla/);
  assert.match(get('week-facts').innerHTML, /myös ne, jotka ehtivät poistua uudelleen/);
});

test('strength is part of the label, with a Finnish decimal comma', () => {
  const apixaban = {name:'Apixaban Sandoz', strength:'2.5 mg', form:'tabletti, kalvopäällysteinen', pack_label:{en:'60 tablets', fi:'60 tablettia'}, UnavailableFrom:'2026-11-06', atc:'B01'};
  setLanguage(context, 'en');
  assert.deepEqual(plain(context.formAndPack(apixaban)).map(nb), ['2.5 mg', '60 tablets']);
  assert.match(nb(context.pkgCard(apixaban, NOW)), /<span>2\.5 mg<\/span> <span>60 tablets<\/span>/);
  assert.deepEqual(plain(context.formAndPack({form:'injektioneste, liuos', strength:'10 mg/ml', pack:'5 ml'})).map(nb), ['Injection', '10 mg/ml', '5 ml']);
  setLanguage(context, 'fi');
  assert.match(nb(context.pkgCard(apixaban, NOW)), /<span>2,5 mg<\/span> <span>60 tablettia<\/span>/);
  assert.equal(nb(context.nameWithStrength(apixaban)), 'Apixaban Sandoz 2,5 mg');
  setLanguage(context, 'en');
  assert.equal(nb(context.nameWithStrength(apixaban)), 'Apixaban Sandoz 2.5 mg');
  assert.equal(context.nameWithStrength({name:'Burana 400 mg', strength:'400 mg'}), 'Burana 400 mg');
  assert.equal(context.nameWithStrength({name:'Burana'}), 'Burana');
});

test('search finds a package by strength with comma and point folded', () => {
  const two = {name:'Apixaban Sandoz', strength:'2.5 mg', substances:'apixaban', Company:'Sandoz', NordicArticleNumber:'584836'};
  const five = {name:'Apixaban Sandoz', strength:'5 mg', substances:'apixaban', Company:'Sandoz', NordicArticleNumber:'572154'};
  const hits = query => [two, five].filter(e => context.searchMatches(e, query)).map(e => e.strength);
  assert.deepEqual(hits('apixaban 5 mg'), ['5 mg']);
  assert.deepEqual(hits('apixaban 5mg'), ['5 mg']);
  assert.deepEqual(hits('apixaban 2,5'), ['2.5 mg']);
  assert.deepEqual(hits('apiksabaani 2,5 mg'), ['2.5 mg']);
  assert.deepEqual(hits('apixaban 2,'), ['2.5 mg']);
  assert.deepEqual(hits('apixaban sandoz'), ['2.5 mg', '5 mg']);
  assert.deepEqual(hits('apixaban 50 mg'), []);
  assert.deepEqual(hits('584836'), ['2.5 mg']);
});

test('strength is not repeated, never breaks between number and unit, and translates unit words in English only', () => {
  const octreotide = {name:'Octreotide ratiopharm', strength:'10 mg', form:'injektiokuiva-aine', pack:'10 mg + 2 ml', pack_label:{en:'10 mg + 2 ml', fi:'10 mg + 2 ml'}, UnavailableFrom:'2026-11-06', atc:'H01'};
  for (const lang of ['en', 'fi']) {
    setLanguage(context, lang);
    assert.deepEqual(plain(context.formAndPack(octreotide)).filter(Boolean).map(nb), [context.formText(octreotide.form), '10 mg + 2 ml']);
    assert.equal(context.nameWithStrength(octreotide), 'Octreotide ratiopharm');
    // The English pack label has the unit translated, and that of an earlier build has not.
    for (const en of ['10 microg + 0.5 ml', '10 mikrog + 0.5 ml']) assert.equal(context.nameWithStrength({name:'Act-Hib', strength:'10 mikrog', pack_label:{en, fi:'10 mikrog + 0,5 ml'}}), 'Act-Hib');
    assert.equal(nb(context.nameWithStrength({name:'Mircera', strength:'75 mikrog / 0.3 ml', pack_label:{en:'75 microg', fi:'75 mikrog'}})), lang === 'en' ? 'Mircera 75 microg / 0.3 ml' : 'Mircera 75 mikrog / 0,3 ml');
  }
  setLanguage(context, 'en');
  for (const [raw, en] of [['20 mikrog / 24 tuntia', '20 microg / 24 hours'], ['5 mikrog/tunti', '5 microg/hour'], ['24 h', '24 hours'], ['200 Speywood-yksikköä/ml', '200 Speywood-units/ml'], ['3 mg / vuorokausi', '3 mg / day'],
    ['27.5 mikrog/suihke', '27.5 microg/spray'], ['160 mikrog / 4.5 mikrog / inhalaatio', '160 microg / 4.5 microg / inhalation'], ['125 mikrog + 50 mikrog /painallus', '125 microg + 50 microg /actuation'], ['5 mg / pumpun painallus', '5 mg / pump actuation'], ['2.2 mg/pumpun käyttökerta', '2.2 mg/pump actuation'], ['2.5 mg/tippa', '2.5 mg/drop'], ['25 mikrogrammaa / annos', '25 microg / dose'], ['10 mikrog/ vapautunut annos', '10 microg/ delivered dose'], ['20 mikrog / 80 mikrol', '20 microg / 80 microl'], ['500 mikromol/ml', '500 micromol/ml'], ['10 000 solua / mikrolitra', '10 000 cells / microlitre'], ['0.23 x 10E6 elinkykyisiä CD34+ -soluja/ml', '0.23 x 10E6 viable CD34+ -cells/ml'], ['2 x 10exp13 vektorigenomia/ml', '2 x 10exp13 vector genomes/ml'], ['1 x 10exp13 genomikopiota/ml', '1 x 10exp13 genome copies/ml'], ['3x10exp11 viruspartikkelia/ml', '3x10exp11 viral particles/ml'], ['10-70 solupalloa/cm2', '10-70 spheroids/cm2'], ['200 milj. mikropalloa', '200 million microspheres'], ['3 milj.IU/0.5 ml', '3 million IU/0.5 ml'], ['2 miljoonaa KY', '2 million IU'], ['1 miljoona KY', '1 million IU'], ['1400 anti-hepariini KY/ml', '1400 anti-heparin IU/ml'], ['1.5 % glukoosi, 1.25 mmol/l kalsium', '1.5 % glucose, 1.25 mmol/l calcium'], ['4 mmol/l kalium', '4 mmol/l potassium'], ['1.2 mmol/l fosfaatti', '1.2 mmol/l phosphate'], ['25 mg ja 100 mg', '25 mg and 100 mg']]) {
    setLanguage(context, 'en');
    assert.equal(nb(context.strengthText({strength:raw})), en, raw);
    setLanguage(context, 'fi');
    assert.equal(nb(context.strengthText({strength:raw})), raw.replace(/(\d)\.(?=\d)/g, '$1,'), raw);
  }
  setLanguage(context, 'en');
});

test('the empty result does not read as "no problem", and the placeholder finds results', () => {
  const copy = vm.runInContext('copy', context);
  assert.equal(copy.en.empty, 'No match on the current list for this search. This does not mean there is no shortage, or that your pharmacy has it. Try the name on your box, or the substance name in English (for example galantamine). You can also ask your pharmacy.');
  assert.match(copy.fi.empty, /^Haulla ei löytynyt mitään nykyiseltä listalta\. Se ei tarkoita, ettei saatavuushäiriötä ole/);
  for (const lang of ['en', 'fi']) assert.match(copy[lang].empty, /galantamine/);
  assert.match(copy.en.placeholder, /Burana or ibuprofen/);
  assert.match(copy.fi.placeholder, /Burana tai ibuprofeeni/);
  assert.ok(context.searchMatches({name:'Buranagel', substances:'Ibuprofen'}, 'burana'));
  assert.ok(context.searchMatches({name:'Buranagel', substances:'Ibuprofen'}, 'ibuprofeeni'));
});

test('the citation names the data date and the access date', () => {
  const copy = vm.runInContext('copy', context);
  for (const lang of ['en', 'fi']) {
    const text = copy[lang].citation('21 Nov 2026', '22 Nov 2026');
    assert.match(text, /shortage-radar\.pages\.dev\//);
    assert.match(text, /21 Nov 2026/);
    assert.match(text, /22 Nov 2026/);
  }
  assert.match(copy.en.citation('a', 'b'), /accessed b/);
});

test('the pages keep the head tags, the one search, the report link and the citation box', () => {
  const home = pages['professionals.html'], list = pages['shortages.html'], trends = pages['trends.html'], about = pages['about.html'];
  for (const html of Object.values(pages)) assert.doesNotMatch(html, /hreflang/);
  assert.match(home, /<html lang="en"/);
  assert.match(home, /og:locale" content="en_GB"/);
  assert.match(home, /og:image:alt/);
  assert.equal((list.match(/id="search"/g) || []).length, 1);
  assert.match(list, /id="result-count" aria-live="polite" aria-atomic="true"/);
  assert.match(about, /issues\/new\?template=data-problem\.yml/);
  assert.match(about, /id="citation"/); assert.match(trends, /id="cite-box"/);
  // The table scrolls inside its box, so the box takes the keyboard focus and has a name.
  assert.match(trends, /<summary id="chart-table-title"[^>]*>[^<]+<\/summary><div id="chart-table" role="region" aria-labelledby="chart-table-title" tabindex="0">/);
  assert.ok(fs.existsSync('.github/ISSUE_TEMPLATE/data-problem.yml'));
  assert.ok(fs.existsSync('site/sitemap.xml'));
  assert.match(about, /id="what-to-do"/); assert.match(about, /id="privacy"/); assert.match(about, /id="licence"/);
  assert.doesNotMatch(Object.values(pages).join(''), /https?:\/\/(?!shortage-radar\.pages\.dev|fimea|(?:www\.)?ema\.europa|creativecommons|web\.archive|github)/);
});

test('every current card carries one short alternatives line, and no explanation, in both languages', () => {
  const record = {name:'Test', UnavailableFrom:'2026-11-06', EndingDate:'2026-12-01', atc:'N02'};
  const cases = [
    [{substitution_group:'0042', other_packages_count:5}, 'substitute', {en:'Interchangeable package found in the data (5)', fi:'Vaihtokelpoinen pakkaus löytyy aineistosta (5)'}],
    [{substitution_group:'0042', other_packages_count:1}, 'substitute', {en:'Interchangeable package found in the data (1)', fi:'Vaihtokelpoinen pakkaus löytyy aineistosta (1)'}],
    [{substitution_group:'0042', other_packages_count:0}, 'no_alternative', {en:'No interchangeable package found in the data', fi:'Aineistosta ei löydy vaihtokelpoista pakkausta'}],
    [{other_packages_count:0}, 'nogroup', {en:'No substitution group', fi:'Ei vaihtokelpoisuusryhmää'}],
    [{atc:'QN02', substitution_group:'0042', other_packages_count:3}, 'vet', {en:'Veterinary', fi:'Eläinlääke'}],
  ];
  for (const lang of ['en', 'fi']) {
    setLanguage(context, lang);
    for (const [extra, level, text] of cases) {
      const html = context.pkgCard({...record, ...extra}, NOW);
      assert.equal(context.impactOf({...record, ...extra}), level);
      assert.equal((html.match(/class="impact /g) || []).length, 1);
      assert.ok(html.includes(`<p class="impact impact-${level}">${text[lang]}</p>`), `${lang} ${level}`);
      // The explanation of a label belongs to the page, once (.list-note), never to a card.
      for (const key of ['impactCard_', 'impactText_']) {
        const long = vm.runInContext(`copy.${lang}['${key}${level}']`, context);
        if (long) assert.ok(!html.includes(typeof long === 'function' ? long(extra.other_packages_count || 0) : long), `${lang} ${level} ${key}`);
      }
    }
    // The level built into the data wins; a package that left the list has no label.
    assert.equal(context.impactOf({...record, impact:'no_alternative', other_packages_count:4, substitution_group:'1'}), 'no_alternative');
    // A file saved before the rename still reads: the old name is the new level.
    assert.equal(context.impactOf({...record, impact:'critical', other_packages_count:4, substitution_group:'1'}), 'no_alternative');
    assert.doesNotMatch(context.pkgCard({...record, removed_on:'2026-11-10'}, NOW), /class="impact /);
  }
  setLanguage(context, 'en');
});

test('the critical wording never says that no medicine or treatment exists, and uses no alarm words', () => {
  const copy = vm.runInContext('copy', context);
  const keys = Object.keys(copy.en).filter(k => /impact|crit|triage|altShort|newCrit/i.test(k));
  for (const lang of ['en', 'fi']) for (const key of keys) {
    const value = copy[lang][key], text = typeof value === 'function' ? value(2, 'x') : value;
    assert.doesNotMatch(text, /no (medicine|treatment) (is )?available|no treatment exists|urgent|danger|warning|alarm|critical/i, `${lang} ${key}`);
    assert.doesNotMatch(text, /ei (ole )?(lääkettä|hoitoa) saatavilla|kiireellinen|vaara|hälytys|kriittinen/i, `${lang} ${key}`);
  }
  // The About text says plainly that the label is not about treatment existing.
  assert.match(copy.en.aboutImpact_critical, /does not mean that there is no treatment/); assert.match(copy.fi.aboutImpact_critical, /ei tarkoita, ettei hoitoa olisi/);
});

test('critical rows group by medicine and form, with strengths side by side', () => {
  setLanguage(context, 'en');
  const p = (vnr, name, strength, medicine, form = 'injektiokuiva-aine ja liuotin, depotsuspensiota varten') => ({NordicArticleNumber:vnr, name, strength, medicine, form, impact:'no_alternative'});
  const rows = [p('1', 'Octreotide ratiopharm', '20 mg', 'Octreotide'), p('2', 'Octreotide ratiopharm', '10 mg', 'Octreotide'), p('3', 'Octreotide ratiopharm', '30 mg', 'Octreotide'),
    p('4', 'Biquetan', '200 mg', 'Quetiapine', 'depottabletti'), p('5', 'Ketipinor', '400 mg', 'Quetiapine', 'depottabletti'), p('6', 'Seroquel Prolong', '200 mg', 'Quetiapine', 'depottabletti'),
    p('7', 'Moviprep', '', '', 'jauhe oraaliliuosta varten')];
  const groups = Array.from(context.groupByMedicine(rows, 'en')).map(plain);
  assert.deepEqual(groups.map(g => [g.medicine, nb(g.strength), g.packages.length]), [['Moviprep', '', 1], ['Octreotide', '10/20/30 mg', 3], ['Quetiapine', '200/400 mg', 3]]);
  assert.deepEqual(groups[2].names, ['Biquetan', 'Ketipinor', 'Seroquel Prolong']);
  // The same substance in another form is another row, and prolonged-release tablets are not ordinary tablets.
  assert.equal(groups[2].form, 'Prolonged-release tablet');
  assert.equal(context.groupByMedicine([...rows, p('8', 'Quetiapin tablet', '25 mg', 'Quetiapine', 'tabletti, kalvopäällysteinen')], 'en').length, 4);
  assert.equal(context.groupByMedicine([...rows, p('8', 'Ketipinor', '50 mg', 'Quetiapine', 'depottabletti')], 'en').length, 3);
  assert.equal(context.groupByMedicine([...rows, p('8', 'Quetiapin solution', '25 mg/ml', 'Quetiapine', 'oraaliliuos')], 'en').length, 4);
  assert.equal(nb(context.mergedStrengths(['25 mg/ml', '200 mg'])), '25 mg/ml, 200 mg');
  setLanguage(context, 'fi');
  assert.equal(nb(context.mergedStrengths(['2,5 mg', '10 mg'])), '2,5 mg, 10 mg');
  assert.equal(nb(context.mergedStrengths(['2 g', '1 g'])), '1 g, 2 g', 'never "1/2 g", which reads as a half');
  setLanguage(context, 'en');
});

test('modified-release and similar forms are named exactly in both languages, and the form filter still groups them', () => {
  const cases = [
    ['depottabletti', 'Prolonged-release tablet', 'Depottabletti', 'tablet'],
    ['depotkapseli, kova', 'Prolonged-release capsule', 'Depotkapseli', 'capsule'],
    ['säädellysti vapauttava tabletti', 'Modified-release tablet', 'Säädellysti vapauttava tabletti', 'tablet'],
    ['säädellysti vapauttava kapseli, kova', 'Modified-release capsule', 'Säädellysti vapauttava kapseli', 'capsule'],
    ['enterotabletti', 'Gastro-resistant tablet', 'Enterotabletti', 'tablet'],
    ['enterokapseli, kova', 'Gastro-resistant capsule', 'Enterokapseli', 'capsule'],
    ['tabletti, suussa hajoava', 'Orally disintegrating tablet', 'Suussa hajoava tabletti', 'tablet'],
    ['dispergoituva tabletti', 'Dispersible tablet', 'Dispergoituva tabletti', 'tablet'],
    ['poretabletti', 'Effervescent tablet', 'Poretabletti', 'tablet'],
    ['imeskelytabletti, puristettu', 'Lozenge', 'Imeskelytabletti', 'tablet'],
    ['injektiokuiva-aine ja liuotin, depotsuspensiota varten', 'Prolonged-release injection', 'Depotinjektio', 'injection'],
    ['Injektioneste, depotsuspensio, esitäytetty ruisku', 'Prolonged-release injection', 'Depotinjektio', 'injection'],
    ['tabletti, kalvopäällysteinen', 'Tablet', 'Tabletti', 'tablet'],
    ['purutabletti', 'Chewable tablet', 'Purutabletti', 'tablet'],
  ];
  for (const [form, en, fi, kind] of cases) {
    setLanguage(context, 'en'); assert.equal(context.formText(form), en, form);
    setLanguage(context, 'fi'); assert.equal(context.formText(form), fi, form);
    assert.equal(context.formKind(form), kind, form);
  }
  setLanguage(context, 'en');
  assert.match(context.pkgCard({name:'Quetiapin Hexal', strength:'200 mg', form:'depottabletti', atc:'N05AH04', UnavailableFrom:'2026-11-01'}, NOW), /<p class="pkg-kind"><span>Prolonged-release tablet<\/span>/);
});

test('the impact filter is kept in the address and narrows the list', () => {
  const f = context.parseFilters('?impact=critical&q=quetiapine');
  assert.equal(f.impact, 'no_alternative');  // an old link with ?impact=critical keeps working
  assert.equal(context.parseFilters('?impact=no_alternative').impact, 'no_alternative');
  assert.equal(context.filtersToQuery(f), 'q=quetiapine&impact=no_alternative');
  for (const level of ['substitute', 'no_alternative', 'nogroup', 'vet']) assert.equal(context.parseFilters('?impact=' + level).impact, level);
  const rows = [{name:'A', impact:'substitute'}, {name:'B', impact:'no_alternative'}, {name:'C', impact:'nogroup'}, {name:'D', atc:'QA01'}];
  const run = impact => Array.from(context.filterPackages(rows, {q:'', impact, status:'', group:'', form:'', company:''}, NOW)).map(e => e.name);
  assert.deepEqual(run('no_alternative'), ['B']); assert.deepEqual(run('vet'), ['D']); assert.deepEqual(run(''), ['A', 'B', 'C', 'D']);
  const list = pages['shortages.html'];
  for (const level of ['', 'no_alternative', 'substitute', 'nogroup', 'vet']) assert.match(list, new RegExp(`name="impact" value="${level}"`));
  assert.ok(list.indexOf('name="status"') < list.indexOf('name="impact"'), 'status is the first filter, then impact');
  assert.match(list, /href="shortages\.html\?impact=no_alternative" id="crit-show"/);
});

test('home leads with the triage: words and numbers, each part one tap from the filtered list', () => {
  const html = JSON.parse(execFileSync('python', ['-c', "import json,sys;sys.path.insert(0,'scripts');from pages import render_pages;print(json.dumps(render_pages(749, {'substitute':531,'no_alternative':60,'nogroup':119,'vet':39})['professionals.html']))"], {encoding: 'utf8'}));
  assert.ok(html.indexOf('id="q"') < html.indexOf('id="triage"'), 'the search is on the first screen of a phone, ahead of the triage');
  for (const [level, n] of [['substitute', '531'], ['no_alternative', '60'], ['nogroup', '119']]) assert.match(html, new RegExp(`href="shortages\\.html\\?impact=${level}"[^>]*>.*?<span class="tri-num">${n}</span>`));
  assert.match(html, /for 531, the check found another package of the group that the register marks as on the market and not short, and that is not on the shortage list\./);
  assert.match(html, /href="shortages\.html\?impact=vet" id="triage-vet">Also on the list: 39 veterinary medicine packages/);
  // Each row carries its share of the human packages as a bar; the widths follow the human counts only.
  assert.match(html, /<svg class="tri-bar"[^>]*aria-hidden="true"/);
  assert.match(html, /class="part" width="8\.45"/);
});

test('the advice opens with the ask, and the explanations under a label do not repeat it', () => {
  const copy = vm.runInContext('copy', context);
  for (const lang of ['en', 'fi']) {
    assert.match(copy[lang].impactCard_nogroup, lang === 'en' ? /Ask your pharmacist\.$/ : /Kysy apteekista\.$/);
    // The explanation under the label does not repeat the label's own advice.
    for (const level of ['substitute', 'no_alternative', 'nogroup', 'vet']) assert.doesNotMatch(copy[lang]['impactText_' + level], /^(Ask your|Talk to your|Kysy )/);
  }
  // "What to do" is the first thing under the status, so it opens with the ask; the Finnish pages (laake/) put their own ask before whatTextRest.
  assert.doesNotMatch(copy.en.whatTextRest, /Ask your pharmacy/); assert.doesNotMatch(copy.fi.whatTextRest, /Kysy apteekista/);
  assert.match(copy.en.whatText, /^Ask your pharmacy if /); assert.match(copy.fi.whatText, /^Kysy apteekista, /);
  setLanguage(context, 'en');
  for (const lang of ['en', 'fi']) for (const key of Object.keys(copy[lang])) assert.doesNotMatch(key, /^(delay|how(Text|First|NoEstimate|Start|End|Changed|Gap)|byCompany)/, `${lang} ${key} was removed with the delay share and the company ranking`);
});

test('veterinary packages are told to ask the veterinarian or pharmacy, not given human advice', () => {
  const copy = vm.runInContext('copy', context);
  assert.match(copy.en.whatTextVet, /^Ask your veterinarian or pharmacy\./);
  assert.match(copy.fi.whatTextVet, /^Kysy eläinlääkäriltä tai apteekista\./);
  for (const text of [copy.en.whatTextVet, copy.fi.whatTextVet]) assert.doesNotMatch(text, /pharmacist or doctor|farmaseutilta tai lääkäriltä/);
  const [env] = pageEnv(['medicine.js']);
  vm.runInContext("language='en'", env);
  assert.equal(env.isVet({atc:'QN02'}), true); assert.equal(env.isVet({atc:'N02'}), false);
  const vet = env.whatMarkup({atc:'QN02BA', Company:'Vet Oy', other_packages_count:3}, 'now');
  assert.match(vet, /Ask your veterinarian or pharmacy/); assert.doesNotMatch(vet, /pharmacist or doctor|substitution group/);
  const human = env.whatMarkup({atc:'N02BA', Company:'Oy', other_packages_count:3}, 'now');
  assert.match(human, /<p>Ask your pharmacy /);
  assert.match(human, /<p>Ask your pharmacy [^<]*Do not stop or change your medicine/);
  assert.match(env.whatMarkup({atc:'N02BA', Company:'Oy', other_packages_count:0}, 'left'), /<p>Ask your pharmacy /);
  // "Ask your veterinarian" is said once on the page, under "What to do"; the alternatives line says why there is no table.
  const vetImpact = env.impactMarkup({atc:'QN02BA', NordicArticleNumber:'123456'}, {});
  assert.match(vetImpact, /Substitution groups are for human medicines/); assert.doesNotMatch(vetImpact, /Ask your veterinarian|Substitution group /);
});

test('an ended record names the capture it was last seen in and the capture it was absent in, not the file date', () => {
  const [env] = pageEnv(['medicine.js']);
  vm.runInContext("language='en'", env);
  const ended = {last_seen: '2026-11-10', removed_on: '2026-11-12'};
  assert.match(env.sourceLine(ended, true, '2026-11-23'), /From our captures: last seen in the capture of 10 Nov 2026, absent on 12 Nov 2026\./);
  assert.doesNotMatch(env.sourceLine(ended, true, '2026-11-23'), /23 Nov/);
  assert.match(env.sourceLine({last_seen: '2026-11-23', removed_on: null}, false, '2026-11-23'), /data of 23 Nov 2026/);
});

test('the medicine page shows the impact label with the other packages of the group, so it can be checked', () => {
  const [env] = pageEnv(['medicine.js']);
  vm.runInContext("language='en'", env);
  const groups = {'1299': {available: [], short: [
    {vnr:'147881', name:'Quetiapin Hexal', strength:'200 mg', pack_label:{en:'120 tablets', fi:'120 tablettia'}, company:'Hexal A/S', listed:true},
    {vnr:'386574', name:'Ketipinor', strength:'200 mg', pack_label:{en:'100 tablets', fi:'100 tablettia'}, company:'Orion Corporation', listed:true}]},
    '0381': {available: [{vnr:'567362', name:'Seronil', strength:'20 mg', pack_label:{en:'30 capsules', fi:'30 kapselia'}, company:'Orion Corporation'}, {vnr:'138828', name:'Self', strength:'20 mg', pack_label:{en:'30', fi:'30'}, company:'X'}], short: []}};
  const critical = env.impactMarkup({NordicArticleNumber:'147881', atc:'N05AH04', substitution_group:'1299', other_packages_count:0, impact:'no_alternative'}, groups);
  assert.match(critical, /No interchangeable package found in the data: no other package in its substitution group meets the check \(on the market and not short in the register, and not on the shortage list\)\. This does not mean there is no treatment\. Talk to your pharmacist or doctor before your medicine runs out\./);
  assert.match(critical, /The official data has no other interchangeable package on the market that passes the shortage check: no shortage flag in the basic register and no listing in Fimea’s shortage file\./);
  assert.match(critical, /<strong>Ketipinor 200&nbsp;mg|<strong>Ketipinor 200\u00a0mg/); assert.match(critical, /Orion Corporation/); assert.match(critical, /<span class="st short">On Fimea’s shortage list<\/span>/, 'each row states its own reason');
  assert.doesNotMatch(critical, /Quetiapin Hexal/, 'the package itself is not its own alternative');
  assert.match(critical, /Substitution group 1299\./); assert.match(critical, /href="about\.html#impact"/);
  const substitute = env.impactMarkup({NordicArticleNumber:'138828', atc:'N06AB03', substitution_group:'0381', other_packages_count:1, impact:'substitute'}, groups);
  assert.match(substitute, /Other packages in its substitution group meet the check \(1\): the register marks them as on the market and not short, and they are not on the shortage list\. Ask your pharmacy if one is in stock\./);
  assert.match(substitute, /Packages in one group can differ in device, pack size or other ingredients\. The pharmacist checks which one fits you\./);
  assert.match(substitute, /Our reading of Fimea’s basic register, not Fimea’s statement\./);
  assert.match(substitute, /Seronil 20.mg<\/strong><span>30\u00a0capsules<\/span><\/td><td role="cell" class="alt-holder">Orion Corporation<\/td>/);
  assert.doesNotMatch(substitute, /<strong>Self/);
  const alone = env.impactMarkup({NordicArticleNumber:'111111', atc:'N01', substitution_group:'9999', other_packages_count:0, impact:'no_alternative'}, groups);
  // No row at all: a marketed package can still be missing from both lists (no usable register flag), so the sentence stays qualified.
  assert.match(alone, /no other interchangeable package on the market that passes the shortage check/); assert.doesNotMatch(alone, /package on the market\. /);
  const nogroup = env.impactMarkup({NordicArticleNumber:'111111', atc:'L01', impact:'nogroup'}, groups);
  assert.match(nogroup, /No substitution group\. Ask your pharmacist\./); assert.doesNotMatch(nogroup, /Substitution group \d/);
});

test('the medicine page opens the right package from a feed link and shows a helpful state for an unknown number', () => {
  const [env] = pageEnv(['medicine.js']);
  const shard = {snapshot_date:'2026-11-22', events:[{NordicArticleNumber:'599361', name:'Rivastor', UnavailableFrom:'2026-11-01'}, {NordicArticleNumber:'111111', name:'Gone', removed_on:'2026-11-10', last_seen:'2026-11-09'}, {NordicArticleNumber:'111111', name:'Gone earlier', removed_on:'2026-05-10', last_seen:'2026-05-09'}]};
  assert.equal(env.vnrFromSearch('?vnr=599361'), '599361');
  assert.equal(env.vnrFromSearch('?vnr=%20599361%20'), '599361');
  assert.equal(env.vnrFromSearch(''), '');
  const found = env.lookup('599361', shard);
  assert.equal(found.state, 'now'); assert.equal(found.events[0].name, 'Rivastor');
  assert.equal(env.lookup('abc', shard).state, 'missing');
  assert.equal(env.lookup('', shard).state, 'missing');
  const left = env.lookup('111111', shard);
  assert.equal(left.state, 'left'); assert.equal(left.events[0].name, 'Gone');
  assert.equal(env.lookup('222222', shard).state, 'missing');
  for (const lang of ['en', 'fi']) { const copy = vm.runInContext(`copy.${lang}`, env); assert.match(copy.nfText('222222'), /222222/); assert.ok(copy.nfNone && copy.nfSearch); }
  // Feed entries link to the medicine page by VNR, and the page reads that number.
  assert.match(fs.readFileSync('scripts/changes.py', 'utf8'), /page_url\("medicine\.html"\)\}\?vnr=\{e\['NordicArticleNumber'\]\}/);
});

test('a package that left the list shows when it was listed, not days until the estimate', () => {
  const [env] = pageEnv(['medicine.js']);
  vm.runInContext("language='en'", env);
  const gone = {NordicArticleNumber:'111111', name:'Regiocit', UnavailableFrom:'2026-11-01', EndingDate:'2026-12-20', first_seen:'2026-11-03', last_seen:'2026-11-18', removed_on:'2026-11-19', listed_at_first_capture:false, end_changes:[{seen:'2026-11-03', date:'2026-12-20'}]};
  const html = env.timelineMarkup(gone, true);
  assert.match(html, /Last listed/); assert.match(html, /Not on the list on 19 Nov 2026/);
  assert.match(html, /On the list in our captures from 3 Nov 2026 to 18 Nov 2026\./);
  assert.doesNotMatch(html, /until the estimate|so far|Today/);
  assert.match(env.timelineMarkup({...gone, listed_at_first_capture:true}, true), /Already on the list in our first capture on 3 Nov 2026; last listed 18 Nov 2026\./);
  const hero = env.heroMarkup(gone, 'left');
  assert.match(hero, /<p class="hero-status">No longer on the list<\/p>/); assert.match(hero, /<p class="hero-date">18 November 2026<\/p>/); assert.match(hero, /last listed on 18 Nov 2026/);
  assert.doesNotMatch(hero, /from now|estimate can change/);
  vm.runInContext("language='fi'", env);
  assert.match(env.timelineMarkup(gone, true), /Listalla tilannekuvissamme 3\.11\.2026–18\.11\.2026\./);
});

test('a notice seen on both sides of a long gap says it was not observed in between', () => {
  const [env] = pageEnv(['medicine.js']);
  vm.runInContext("language='en'", env);
  const now = env.todayUTC(), day = n => new Date(now + n * 86400000).toISOString().slice(0, 10);
  const spans = [{first_seen:'2024-11-18', last_seen:'2024-11-18'}, {first_seen:'2026-09-15', last_seen:'2026-11-23'}];
  const e = {NordicArticleNumber:'114636', UnavailableFrom:day(-100), EndingDate:day(100), first_seen:'2024-11-18', last_seen:'2026-11-23', removed_on:null, listed_at_first_capture:true, spans, gaps:[{from:'2024-11-18', to:'2026-09-15', days:666}]};
  for (const archive of [false, true]) {
    const html = env.timelineMarkup(e, archive);
    assert.match(html, /Not observed between 18 Nov 2024 and 15 Sep 2026\./);
    assert.match(html, /On the list in our capture of 15 Sep 2026|On the list in our captures from 15 Sep 2026 to 23 Nov 2026\./);
    assert.doesNotMatch(html, /from 18 Nov 2024 to 23 Nov 2026/);
  }
  assert.doesNotMatch(env.timelineMarkup({...e, gaps:[], spans:[spans[1]], listed_at_first_capture:false}, false), /Not observed/);
  vm.runInContext("language='fi'", env);
  assert.match(env.timelineMarkup(e, false), /Ei havaintoja välillä 18\.11\.2024–15\.9\.2026\./);
  const gone = {...e, removed_on:'2026-12-01', last_seen:'2024-11-18', spans:[spans[0]], gaps:[], removed_after_gap:true};
  vm.runInContext("language='en'", env);
  assert.match(env.timelineMarkup({...gone, removed_on:'2026-09-15'}, true), /Not observed between 18 Nov 2024 and 15 Sep 2026\./);
});

test('the line from the reported start to today is hatched when a gap lies inside it, and the count says what it counts', () => {
  const [env] = pageEnv(['medicine.js']);
  vm.runInContext("language='en'", env);
  const now = env.todayUTC(), day = n => new Date(now + n * 86400000).toISOString().slice(0, 10);
  const base = {NordicArticleNumber:'114636', UnavailableFrom:day(-1028), EndingDate:day(100), first_seen:'2024-11-18', last_seen:day(0), removed_on:null};
  const gap = {from:'2024-11-18', to:'2026-09-15', days:666};
  const hatched = env.timelineMarkup({...base, gaps:[gap]}, false);
  assert.match(hatched, /tl-today seg-unknown/); assert.doesNotMatch(hatched, /seg-done|seg-now/);
  assert.match(hatched, /Days since the reported start: 1,028/); assert.doesNotMatch(hatched, /so far/);
  const solid = env.timelineMarkup({...base, gaps:[]}, false);
  assert.match(solid, /seg-done seg-now/); assert.doesNotMatch(solid, /seg-unknown/);
  // A gap that ended before the reported start does not touch the stretch.
  assert.match(env.timelineMarkup({...base, UnavailableFrom:'2026-10-01', gaps:[gap]}, false), /seg-done/);
  vm.runInContext("language='fi'", env);
  assert.match(env.timelineMarkup({...base, gaps:[gap]}, false), /Päiviä ilmoitetusta alkamispäivästä: 1\s?028/);
  assert.match(fs.readFileSync(require('node:path').join(__dirname, '../site/style.css'), 'utf8'), /\.seg-unknown\)::before\{background:repeating-linear-gradient/);
});

test('every stretch of the timeline line is hatched when a gap overlaps it, including an estimated end inside a gap', () => {
  const [env] = pageEnv(['medicine.js']);
  vm.runInContext("language='en'", env);
  const now = env.todayUTC(), day = n => new Date(now + n * 86400000).toISOString().slice(0, 10);
  // Reported start before the gap, estimated end inside it, today after it: start -> end -> today. Both stretches touch the gap.
  const e = {NordicArticleNumber:'1', UnavailableFrom:day(-300), EndingDate:day(-150), first_seen:day(-300), last_seen:day(0), removed_on:null, gaps:[{from:day(-200), to:day(-100), days:100}]};
  const html = env.timelineMarkup(e, false);
  assert.match(html, /tl-end seg-unknown/); assert.match(html, /tl-today seg-unknown/); assert.doesNotMatch(html, /seg-over|seg-done/);
  // The gap lies between the reported start and the estimate only: the stretch after the estimate is known and stays solid.
  const early = env.timelineMarkup({...e, gaps:[{from:day(-290), to:day(-200), days:90}]}, false);
  assert.match(early, /tl-end seg-unknown/); assert.match(early, /tl-today seg-over/);
  // The gap lies after the estimate only: the first stretch is solid, the overrun is hatched.
  const late = env.timelineMarkup({...e, gaps:[{from:day(-100), to:day(-50), days:50}]}, false);
  assert.match(late, /tl-end seg-done/); assert.match(late, /tl-today seg-unknown/);
  // A gap that ends before the reported start touches no stretch.
  assert.doesNotMatch(env.timelineMarkup({...e, gaps:[{from:day(-500), to:day(-400), days:100}]}, false), /seg-unknown/);
  // The future stretch stays dashed, not hatched.
  const ahead = env.timelineMarkup({UnavailableFrom:day(-100), EndingDate:day(50), gaps:[{from:day(-60), to:day(-30), days:30}]}, false);
  assert.match(ahead, /tl-today seg-unknown/); assert.match(ahead, /tl-end seg-ahead/);
});

test('no text calls a reported start a "longest running" or "so far" listing', () => {
  const copy = vm.runInContext('copy', context);
  for (const lang of ['en', 'fi']) {
    const t = copy[lang];
    assert.equal(t.longestTitle, lang === 'en' ? 'Earliest reported starts' : 'Varhaisimmat ilmoitetut alkamispäivät');
    for (const key of ['longestTitle', 'longestNote', 'sortLongest', 'factLongest', 'tlDuration']) {
      const text = typeof t[key] === 'function' ? t[key](3, '1 Jan 2026') : t[key];
      assert.doesNotMatch(text, /longest running|so far|pisimpään|tähän mennessä/i, key);
    }
  }
});

test('the timeline is one track in time order with evenly spaced markers and the right connectors', () => {
  const [env] = pageEnv(['medicine.js']);
  vm.runInContext("language='en'", env);
  const now = env.todayUTC(), day = n => new Date(now + n * 86400000).toISOString().slice(0, 10);
  const order = html => Array.from(html.matchAll(/class="tl-item tl-(\w+)/g)).map(m => m[1]);
  const late = env.timelineMarkup({UnavailableFrom:day(-40), EndingDate:day(-5), last_seen:day(-1)}, false);
  assert.deepEqual(order(late), ['start', 'end', 'today']);
  assert.match(late, /tl-end seg-done seg-late is-late/); assert.match(late, /tl-today seg-over/); assert.match(late, /Still listed after the company’s estimate/); assert.doesNotMatch(late, /<svg/);
  const unseen = env.timelineMarkup({UnavailableFrom:day(-40), EndingDate:day(-5), last_seen:day(-6)}, false);
  assert.match(unseen, /is-late/); assert.match(unseen, /The estimate date has passed/); assert.doesNotMatch(unseen, /Still listed after/);
  const ongoing = env.timelineMarkup({UnavailableFrom:day(-10), EndingDate:day(20)}, false);
  assert.deepEqual(order(ongoing), ['start', 'today', 'end']); assert.match(ongoing, /tl-end seg-ahead/);
  const soon = env.timelineMarkup({UnavailableFrom:day(5), EndingDate:day(30)}, false);
  assert.deepEqual(order(soon), ['today', 'start', 'end']); assert.equal((soon.match(/seg-ahead/g) || []).length, 2);
  assert.match(env.timelineMarkup({UnavailableFrom:day(-10)}, false), /tl-count-2/);
});

test('the form shelf counts packages by form and links to the list filtered by that form', () => {
  const [env] = pageEnv(['home.js']);
  vm.runInContext("language='en'", env);
  // Long tile words carry soft hyphens, so they break only at a hyphen in a narrow tile.
  const raw = env.shelfMarkup({'tabletti, kalvopäällysteinen':5, 'tabletti':3, 'silmätipat, liuos':2, 'nenäsumute, liuos':4, 'inhalaatiojauhe':1});
  assert.match(raw, /In\u00adhal\u00aders/);
  const html = raw.replace(/\u00ad/g, '');
  assert.match(html, /href="shortages\.html\?form=tablet">[\s\S]*?<span class="shelf-name">Tablets<\/span><span class="shelf-count">8<\/span>/);
  assert.match(html, /form=spray[\s\S]*?Sprays[\s\S]*?4/); assert.match(html, /form=inhaler[\s\S]*?Inhalers/); assert.match(html, /form=drops/);
  assert.doesNotMatch(html, /form=capsule/);
  assert.equal((html.match(/<li>/g) || []).length, 4);
  const copy = vm.runInContext('copy', env);
  for (const lang of ['en', 'fi']) for (const kind of ['injection', 'inhaler', 'suppository']) assert.match(copy[lang]['shelf_' + kind], /\u00ad/, `${lang} ${kind}`);
  assert.match(fs.readFileSync('site/style.css', 'utf8'), /\.shelf-name\{[^}]*overflow-wrap:normal[^}]*hyphens:auto/);
});

test('page numbers for a long list: seven slots at most, the current page and the ends always show', () => {
  const nums = (current, pages) => plain(context.pageNumbers(current, pages));
  assert.deepEqual(nums(1, 1), [1]);
  assert.deepEqual(nums(2, 5), [1, 2, 3, 4, 5]);
  assert.deepEqual(nums(4, 7), [1, 2, 3, 4, 5, 6, 7]);
  assert.deepEqual(nums(1, 11), [1, 2, 3, 4, 5, '…', 11]);
  assert.deepEqual(nums(4, 11), [1, 2, 3, 4, 5, '…', 11]);
  assert.deepEqual(nums(6, 11), [1, '…', 5, 6, 7, '…', 11]);
  assert.deepEqual(nums(8, 11), [1, '…', 7, 8, 9, 10, 11]);
  assert.deepEqual(nums(11, 11), [1, '…', 7, 8, 9, 10, 11]);
  for (let pages = 1; pages <= 30; pages++) for (let current = 1; current <= pages; current++) {
    const list = nums(current, pages);
    assert.ok(list.length <= 7 && list.includes(current) && list.includes(1) && list.includes(pages), `${current}/${pages}`);
  }
  assert.equal(vm.runInContext("pageCount", context)(0, 12), 1); assert.equal(vm.runInContext("pageCount", context)(12, 12), 1); assert.equal(vm.runInContext("pageCount", context)(13, 12), 2); assert.equal(vm.runInContext("pageCount", context)(123, 12), 11);
  assert.equal(vm.runInContext("clampPage", context)(0, 5), 1); assert.equal(vm.runInContext("clampPage", context)(9, 5), 5); assert.equal(vm.runInContext("clampPage", context)(NaN, 5), 1); assert.equal(vm.runInContext("clampPage", context)(3, 5), 3);
});

test('the list page number in the address: parse, clamp and build', () => {
  const from = (search, pages) => vm.runInContext('pageFromUrl', context)(search, pages);
  const to = (search, page) => vm.runInContext('pageToUrl', context)(search, page);
  assert.equal(from('?page=3', 11), 3);
  assert.equal(from('', 11), 1);
  assert.equal(from('?page=3'), 3);
  for (const bad of ['?page=', '?page=abc', '?page=0', '?page=-2', '?page=2.5', '?page=1e3', '?page=%20', '?page=3x']) assert.equal(from(bad, 11), 1, bad);
  assert.equal(from('?page=99', 11), 11);
  assert.equal(from('?page=99999999999999999999', 11), 1);
  assert.equal(from('?page=4', 1), 1);
  assert.equal(to('', 3), '?page=3');
  assert.equal(to('?page=3', 1), '');
  assert.equal(to('?page=3', 5), '?page=5');
  assert.equal(to('?x=1&page=3', 1), '?x=1');
  assert.equal(to('?x=1', 2), '?x=1&page=2');
  assert.equal(from(to('?x=1', 7), 11), 7);
});

test('the list search, filters and page share one address: parse, build and bad values', () => {
  const allowed = {match: ['exact', 'route-mismatch', 'ingredient-mismatch', 'unmatched'], status: ['ongoing', 'upcoming']};
  const from = search => plain(vm.runInContext('listFromUrl', context)(search, allowed));
  const to = (search, state) => vm.runInContext('listToUrl', context)(search, state);
  assert.deepEqual(from(''), {q: '', match: '', status: '', page: 1});
  assert.deepEqual(from('?q=hep&match=route-mismatch&status=ongoing&page=2'), {q: 'hep', match: 'route-mismatch', status: 'ongoing', page: 2});
  assert.deepEqual(from('?match=bogus&status=x&page=abc'), {q: '', match: '', status: '', page: 1});
  assert.deepEqual(from('?match=&status=&q=%20%20'), {q: '', match: '', status: '', page: 1});
  assert.equal(from('?q=' + 'a'.repeat(300)).q.length, 100);
  assert.equal(to('', {q: '', match: '', status: '', page: 1}), '');
  assert.equal(to('', {q: 'hep', match: 'route-mismatch', status: '', page: 2}), '?q=hep&match=route-mismatch&page=2');
  assert.equal(to('?match=exact&page=4&x=1', {q: '', match: '', status: 'upcoming', page: 1}), '?x=1&status=upcoming');
  assert.equal(to('', {q: 'a b&c', match: '', status: '', page: 1}), '?q=a+b%26c');
  const state = {q: 'a b&c', match: 'exact', status: 'ongoing', page: 3};
  assert.deepEqual(from(to('', state)), state);
});

// ---- Search finds past shortages: the list falls back to the removed events when the current list has no match.
const REMOVED = [
  {NordicArticleNumber:'560833', name:'Elvanse', strength:'40 mg', form:'kapseli, kova', pack_label:{en:'30 capsules', fi:'30 kapselia'}, substances:'Lisdexamfetamine dimesylate', atc:'N06BA12', Company:'Takeda', first_seen:'2026-09-15', last_seen:'2026-09-15', removed_on:'2026-09-23'},
  {NordicArticleNumber:'510642', name:'Ozempic', strength:'0.25 mg', form:'injektioneste, liuos', pack_label:{en:'1.5 ml', fi:'1,5 ml'}, substances:'Semaglutide', atc:'A10BJ06', Company:'Novo Nordisk', first_seen:'2024-11-18', last_seen:'2024-11-18', removed_on:'2026-09-15', removed_after_gap:true},
  {NordicArticleNumber:'427014', name:'Paramax Comp', strength:'500 mg', form:'tabletti', substances:'Paracetamol, Metoclopramide', atc:'N02', Company:'Sanofi', first_seen:'2026-09-23', last_seen:'2026-09-23', removed_on:'2026-10-06', gaps:[{from:'2026-09-23', to:'2026-10-20', days:27}]},
  {NordicArticleNumber:'141019', name:'Ibutabs', strength:'200 mg', form:'tabletti', substances:'Ibuprofen', atc:'M01AE01', Company:'Orion', first_seen:'2024-11-18', last_seen:'2024-11-18', removed_on:'2026-09-15', removed_after_gap:true}
];
const CURRENT = [{NordicArticleNumber:'100001', name:'Buranagel', strength:'50 mg/g', substances:'Ibuprofen', atc:'M02AA13', form:'geeli', Company:'Orion', UnavailableFrom:'2026-02-02', EndingDate:'2027-02-01', removed_on:null}];
// Everyday words that loaded, without a group: "nothing found" is an answer only once they are read.
const NO_WORDS = {v: 2, not_names: [], names: {}, limits: {}, medicines: [], groups: []};
// Runs shortages.js against a fake page with the given search; fetch serves current.json, removed.json and words.json and records what was asked for.
async function listPage(search, {removed = {events: REMOVED}, failRemoved = false, lang = 'en', gate = null, after = null, words = NO_WORDS} = {}) {
  const elements = {}, requested = [];
  const get = id => elements[id] ||= {textContent:'', innerHTML:'', hidden:false, value:'', parentElement:{hidden:false}, dataset:{}, handlers:{}, addEventListener(type, fn){ this.handlers[type] = fn; }, setAttribute(){}, open:false};
  const files = {'current.json': {events: CURRENT, snapshot_date:'2026-11-21'}, 'removed.json': removed, 'words.json': words};
  const fetch = url => { requested.push(url); return failRemoved && url === 'removed.json' ? Promise.reject(Error(url)) : (url === 'current.json' && gate ? gate : Promise.resolve()).then(() => ({ok:true, json:() => Promise.resolve(files[url])})); };
  const root = {dataset:{}, classList:{remove(){}}};
  const document = {getElementById:get, documentElement:root, querySelector:() => ({checked:false, value:''}), querySelectorAll:() => []};
  const env = vm.createContext({Intl, Date, URLSearchParams, matchMedia:() => ({matches:false}), document, navigator:{language:lang}, localStorage:{getItem:() => lang, setItem(){}}, fetch, location:{search}, history:{replaceState(){}}, URL, setTimeout, clearTimeout});
  vm.runInContext(shared + '\n' + read('words.js') + '\n' + read('shortages.js'), env);
  const settle = async () => { for (let i = 0; i < 8; i++) await new Promise(resolve => setTimeout(resolve, 0)); };
  await settle();
  if (after) { await after(get); await settle(); }
  return {settle, list:get('list').innerHTML, count:get('result-count').textContent, requested, root, get};
}

test('the shortage list has the warning about belly pain above the packages for constipation only', async () => {
  const words = {v:2, not_names:[], names: {}, limits: {}, medicines:[['M02AA13', 'ibuprofeeni', 'Ibuprofen', '', 0, 1, 1]], groups:[{id:'constipation', fi:'Ummetuslääkkeet', en:'Constipation medicines', fi_words:['ummetus'], en_words:['constipation'], rows:[0]}, {id:'other', fi:'Muut', en:'Other medicines', fi_words:['muu'], en_words:['other'], rows:[0]}]};
  for (const [search, lang, warning] of [['?q=constipation', 'en', /^<p class="care-note">Strong or sudden belly pain\?/], ['?q=ummetus', 'fi', /^<p class="care-note">Voimakas tai äkillinen vatsakipu\?/]]) {
    const page = await listPage(search, {words, lang});
    assert.match(page.list, warning);
    assert.match(page.list, /Buranagel/);
  }
  for (const search of ['?q=other', '?q=buranagel', '']) assert.doesNotMatch((await listPage(search, {words})).list, /belly pain/);
});

test('the shortage list answers an emergency with 112, and stomach pain with a line above the usual answer', async () => {
  const words = {v:2, not_names:[], medicines:[['M02AA13', 'ibuprofeeni', 'Ibuprofen', '', 0, 1, 1]], groups:[{id:'other', fi:'Muut', en:'Other medicines', fi_words:['muu'], en_words:['other'], rows:[0]}]};
  for (const [q, lang, start] of [['chest pain', 'en', 'Call 112 now'], ['heart atack', 'en', 'Call 112 now'], ['storke', 'en', 'Call 112 now'], ['strok', 'en', 'Call 112 now'], ['child is seizing', 'en', 'Call 112 now'], ['rintakipu', 'fi', 'Soita heti 112'], ['aivohalvaus&impact=no_alternative', 'fi', 'Soita heti 112'],
    ['suicide', 'en', 'Are you thinking about suicide'], ['overdose', 'en', 'Unconscious, trouble breathing or a seizure? Call 112 now.'], ['myrkytys', 'fi', 'Tajuttomuus, hengitysvaikeus tai kouristelu? Soita heti 112.']]) {
    const page = await listPage(`?q=${q}`, {words, lang});
    assert.ok(page.get('urgent').innerHTML.startsWith(`<p class="care-note"><b>${start}`), q);
    assert.equal(page.root.dataset.urgent, 'true', q);
  }
  const pain = await listPage('?q=vatsakipu', {words, lang:'fi'});
  assert.match(pain.get('urgent').innerHTML, /^<p class="care-note">Voimakas tai äkillinen kipu\?/);
  assert.match(pain.list, /class="state"/); assert.equal(pain.root.dataset.urgent, undefined);
  // "Strome" begins the name of a medicine that this page does not know.
  for (const q of ['?q=buranagel', '?q=strome', '?q=other', '']) { const page = await listPage(q, {words}); assert.equal(page.get('urgent').innerHTML, '', q); assert.equal(page.root.dataset.urgent, undefined, q); }
  // The style sheet hides everything else under the search.
  assert.ok(read('style.css').includes('html[data-urgent] .results>:not(#urgent):not(.urgent-name),html[data-urgent] #load-error{display:none}'));
});

test('the shortage list has 112 above the medicines for asthma and COPD when the text says shortness of breath', async () => {
  const words = {v:2, not_names:[], names:{}, limits: {}, medicines:[['M02AA13', 'ibuprofeeni', 'Ibuprofen', '', 0, 1, 1]], groups:[{id:'asthma-copd', fi:'Astmalääkkeet', en:'Asthma medicines', fi_words:['astma'], en_words:['asthma'], rows:[0]}]};
  const page = await listPage('?q=shortness of breath', {words});
  assert.match(page.get('urgent').innerHTML, /^<p class="care-note"><b>Sudden or severe shortness of breath\? Call 112 now\./); assert.match(page.get('urgent-note').innerHTML, /only medicines for asthma and COPD/);
  // The same with a typing mistake.
  const typo = await listPage('?q=shortnes of breath', {words}); assert.match(typo.list, /Buranagel/); assert.match(typo.get('urgent-note').innerHTML, /asthma and COPD/);
  assert.match(page.list, /Buranagel/); assert.equal(page.root.dataset.urgent, undefined);
  assert.equal((await listPage('?q=asthma', {words})).get('urgent').innerHTML, '');
});

test('the shortage list has 112 above the adrenaline pens when the text says a severe allergic reaction', async () => {
  const words = {v:2, not_names:[], names:{}, limits: {}, medicines:[['M02AA13', 'ibuprofeeni', 'Ibuprofen', '', 0, 1, 1]], groups:[{id:'adrenaline-carry', fi:'Kynät', en:'Pens', fi_words:[], en_words:[], rows:[0]}]};
  for (const q of ['anaphylaxis', 'anaphilaxis']) {
    const page = await listPage(`?q=${q}`, {words});
    assert.match(page.get('urgent').innerHTML, /^<p class="care-note"><b>Severe allergic reaction\? Call 112 now\.<\/b> If the person has an adrenaline pen/);
    assert.match(page.get('urgent-note').innerHTML, /only adrenaline pens/); assert.match(page.list, /Buranagel/); assert.equal(page.root.dataset.urgent, undefined);
  }
});

test('a search on the shortage list has its short head before the data is there, so a message is not under the screen of a phone', async () => {
  const down = await listPage('?q=chest pain', {gate:Promise.reject(Error('current.json'))});
  assert.equal(down.root.dataset.searching, 'true');
  assert.equal((await listPage('', {gate:Promise.reject(Error('current.json'))})).root.dataset.searching, undefined);
});

test('the message for an emergency on the shortage list needs no data and goes with the next search', async () => {
  const words = {v:2, not_names:[], medicines:[['M02AA13', 'ibuprofeeni', 'Ibuprofen', '', 0, 1, 1]], groups:[{id:'other', fi:'Muut', en:'Other medicines', fi_words:['muu'], en_words:['other'], rows:[0]}]};
  const down = await listPage('?q=chest pain', {words, gate:Promise.reject(Error('current.json'))});
  assert.match(down.get('urgent').innerHTML, /Call 112 now/); assert.equal(down.root.dataset.urgent, 'true');
  const next = await listPage('?q=chest pain', {words, after:get => { assert.match(get('urgent').innerHTML, /Call 112 now/); get('search').value = 'buranagel'; get('search').handlers.input(); }});
  assert.equal(next.get('urgent').innerHTML, ''); assert.equal(next.root.dataset.urgent, undefined); assert.match(next.list, /Buranagel/);
});

test('a past package shows when it was last seen in a capture, never as supply returned, and links to its archived page', () => {
  setLanguage(context, 'en');
  const elvanse = context.pastRow(REMOVED[0]);
  assert.match(elvanse, /<a href="medicine\.html\?vnr=560833">Elvanse<\/a>/);
  assert.match(nb(elvanse), /<span>40 mg<\/span> <span>30 capsules<\/span>/);
  assert.match(elvanse, /Earlier on the list: last seen 15 Sep 2026 \(capture\)/);
  assert.match(elvanse, /Not on the list in the capture of 23 Sep 2026/);
  assert.doesNotMatch(elvanse, /class="impact|Shortage now|Starting soon|See the archived page/);   // the name is the link
  setLanguage(context, 'fi');
  assert.match(context.pastRow(REMOVED[0]), /Aiemmin listalla: viimeksi nähty 15\.9\.2026 \(tilannekuva\)/);
  setLanguage(context, 'en');
});

test('gaps between captures are shown as not observed, also for a removal after a long gap', () => {
  setLanguage(context, 'en');
  assert.deepEqual(plain(context.pastNotes(REMOVED[1])), ['Earlier on the list: last seen 18 Nov 2024 (capture)', 'Not observed between 18 Nov 2024 and 15 Sep 2026.']);
  const inside = plain(context.pastNotes(REMOVED[2]));
  assert.ok(inside.includes('Not observed between 23 Sep 2026 and 20 Oct 2026.'), inside.join('|'));
  // A removal one capture after the last sighting is the date of a capture, not a gap.
  assert.ok(!plain(context.pastNotes(REMOVED[0])).some(x => /Not observed/.test(x)));
  assert.equal(plain(context.pastNotes({...REMOVED[0], leaves: '2027-01-15'})).at(-1), 'Leaves the market on 15 Jan 2027');
  assert.equal(plain(context.pastNotes({...REMOVED[0], left_market: '2026-12-01', leaves: '2026-12-01'})).at(-1), 'Not on the market since 1 Dec 2026.');
  setLanguage(context, 'fi');
  assert.ok(plain(context.pastNotes(REMOVED[1])).includes('Ei havaintoja välillä 18.11.2024–15.9.2026.'));
  setLanguage(context, 'en');
});

test('Finnish and English names find past packages (Elvanse, Ozempic, parasetamoli, ibuprofeeni)', () => {
  const names = q => context.pastMatches(REMOVED, q).map(e => e.name);
  assert.deepEqual(names('elvanse'), ['Elvanse']);
  assert.deepEqual(names('Ozempic'), ['Ozempic']);
  assert.deepEqual(names('semaglutide'), ['Ozempic']);
  assert.deepEqual(names('parasetamoli'), ['Paramax Comp']);
  assert.deepEqual(names('ibuprofeeni'), ['Ibutabs']);
  assert.deepEqual(names('560833'), ['Elvanse']);
  assert.deepEqual(names('nosuchmedicine'), []);
});

test('the earlier packages are read only when the current list has no match', async () => {
  const hit = await listPage('?q=burana');
  assert.deepEqual(hit.requested, ['current.json', 'words.json']);
  assert.match(hit.list, /Buranagel/);
  assert.equal(hit.count, '1 package');
  const miss = await listPage('?q=elvanse');
  assert.deepEqual(miss.requested, ['current.json', 'words.json', 'removed.json']);
  assert.match(miss.list, /Elvanse[\s\S]*Earlier on the list: last seen 15 Sep 2026 \(capture\)/);
  assert.equal(miss.count, 'Not on the list now. 1 package was on it earlier.');
  // Packages that left the list carry the line that leaving the list does not show that supply returned; a current match does not need it.
  assert.match(miss.list, /Leaving the list does not show that supply returned\./);
  assert.doesNotMatch(hit.list, /Leaving the list does not show/);
  assert.equal(miss.root.dataset.searching, 'true');
  const none = await listPage('?q=');
  assert.deepEqual(none.requested, ['current.json']);
  assert.equal(none.root.dataset.searching, undefined);
});

test('Finnish names fall back to earlier packages in Finnish', async () => {
  const page = await listPage('?q=parasetamoli', {lang:'fi'});
  assert.match(page.list, /Paramax Comp/);
  assert.match(page.list, /Listalta poistuminen ei osoita, että saatavuus on palautunut\./);
  assert.equal(page.count, 'Ei listalla nyt. 1 pakkaus oli listalla aiemmin.');
  const ibu = await listPage('?q=ibuprofeeni', {lang:'fi'});
  assert.match(ibu.list, /Buranagel/);
  assert.deepEqual(ibu.requested, ['current.json', 'words.json']);
});

test('the empty state keeps "not on the list" apart from "not available" and survives a failed load', async () => {
  const none = await listPage('?q=zzzz');
  assert.match(none.list, /No match on the current list for this search\. This does not mean there is no shortage, or that your pharmacy has it\./);
  assert.doesNotMatch(none.list, /Not on the list/);
  assert.equal(none.count, '0 packages');
  assert.doesNotMatch(none.list, /Earlier on the list/);
  const failed = await listPage('?q=elvanse', {failRemoved:true});
  assert.match(failed.list, /No match on the current list for this search\./);
  assert.match(failed.list, /Earlier captures could not be loaded/);
  assert.equal(failed.requested.filter(x => x === 'removed.json').length, 1);
  // A file without its list is no file either.
  const listless = await listPage('?q=elvanse', {removed:{}});
  assert.match(listless.list, /Earlier captures could not be loaded/);
});

test('the wording about earlier listings never says supply returned or the medicine is available', () => {
  const copy = vm.runInContext('copy', context);
  for (const lang of ['en', 'fi']) {
    const text = ['pastCount', 'pastLast', 'pastGone', 'pastStatus', 'pastOpen', 'pastNote', 'pastLoading', 'pastError'].map(k => { const v = copy[lang][k]; return typeof v === 'function' ? v(2) : v; });
    for (const line of text) assert.doesNotMatch(line, /returned|back in|restored|resolved|ended|palannut|palautunut|ratkennut|päättynyt|ei enää/i, `${lang}: ${line}`);
    assert.match(copy[lang].pastNote, lang === 'en' ? /does not show whether a medicine is available now/ : /ei kerro, onko lääke nyt saatavilla/);
    // "Not on the list" says where the package is; it never claims anything about the pharmacy shelf.
    assert.doesNotMatch(copy[lang].pastStatus, /availab|saatavil/i);
  }
});

test('a result carries its short alternatives line, and the compact phone rules hide the intro and the callout while searching', () => {
  setLanguage(context, 'en');
  const html = context.pkgCard({name:'Test', UnavailableFrom:'2026-11-06', EndingDate:'2026-12-01', atc:'N02', substitution_group:'42', other_packages_count:0}, NOW);
  assert.match(html, /<p class="impact impact-no_alternative">No interchangeable package found in the data<\/p>/);
  const css = read('style.css');
  for (const selector of ['html[data-searching] .page-head .lead', 'html[data-searching] #search-hint', 'html[data-searching] .crit-callout']) assert.ok(css.includes(selector), selector);
  assert.match(css, /@media \(max-width:719px\)\{\s*html\[data-searching\] \.page-head\{/);
});

test('nothing is answered, and the archive is not read, while current.json is still loading; early input is kept', async () => {
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  const early = await listPage('', {gate, after: async get => { get('search').value = 'ibuprofeeni'; get('search').handlers.input(); }});
  assert.deepEqual(early.requested, ['current.json']);
  assert.doesNotMatch(early.list, /Not on the list|No match on the current list|Ibutabs|Earlier on the list|Buranagel/);
  assert.equal(early.count, '');
  release();
  await early.settle();
  assert.deepEqual(early.requested, ['current.json', 'words.json']);
  assert.match(early.get('list').innerHTML, /Buranagel/);
  assert.doesNotMatch(early.get('list').innerHTML, /Ibutabs|Earlier on the list/);
  assert.equal(early.get('search').value, 'ibuprofeeni');
});

test('a search that a filter limits says so, keeps the query and offers to clear the filters (?q=burana&status=soon)', async () => {
  const page = await listPage('?q=burana&status=soon');
  assert.match(page.list, /No package on the current list matches this search with these filters\./);
  assert.match(page.list, /id="clear-inline">Clear filters</);
  assert.doesNotMatch(page.list, /No match on the current list for this search\./);
  assert.deepEqual(page.requested, ['current.json', 'words.json']);
  assert.equal(page.get('search').value, 'burana');
  const fi = await listPage('?q=burana&status=soon', {lang:'fi'});
  assert.match(fi.list, /Nykyisellä listalla ei ole tähän hakuun sopivaa pakkausta näillä suodattimilla\./);
  assert.match(fi.list, /Tyhjennä suodattimet/);
  // Without a filter the old messages stay.
  assert.match((await listPage('?q=zzzz')).list, /No match on the current list for this search\./);
  assert.match((await listPage('?status=soon')).list, /Nothing matches these filters/);
});

test('the filter panel starts closed on a phone while a search is on, and open without a search, on a wide screen', async () => {
  const withSearch = await listPage('?q=burana&status=now');
  assert.equal(withSearch.get('filters').open, false);
  assert.match(withSearch.get('filters-count').textContent, /\(1\)/);
  assert.equal((await listPage('?status=now')).get('filters').open, true);
  assert.equal((await listPage('?q=burana')).get('filters').open, false);
});

test('the safety wording: one label for an interchangeable package, no "usually", no vague "early", and the new advice lines', () => {
  const copy = vm.runInContext('copy', context);
  for (const lang of ['en', 'fi']) {
    for (const [key, value] of Object.entries(copy[lang])) {
      if (key.startsWith('whatText')) continue;
      const rendered = typeof value === 'function' ? value(2, 'x', '3') : value;
      assert.doesNotMatch(rendered, /Substitute usually|Pharmacy can usually|usually offer|usually change|pharmacist or doctor early|early about these|yleensä saatavilla|apteekki voi yleensä|hyvissä ajoin|Not on the list\. That does not guarantee|Ei listalla\. Se ei takaa|interchangeable product on the market|Interchangeable package on the market|Can the pharmacy give a substitute|Voiko apteekki vaihtaa|Vaihtokelpoinen pakkaus kaupan|Ei vaihtokelpoista valmistetta kaupan/, `${lang} ${key}`);
    }
    // One label for the level, in the home triage, the filter, the list chip and the About page.
    const label = copy[lang].impactChip_substitute;
    assert.equal(copy[lang].impact_substitute, label, lang);
    assert.ok(copy[lang].aboutImpact_substitute.startsWith(label + ':'), lang);
  }
  assert.equal(copy.en.impactChip_substitute, 'Interchangeable package found in the data');
  assert.equal(copy.fi.impactChip_substitute, 'Vaihtokelpoinen pakkaus löytyy aineistosta');
  const home = pages['professionals.html'], about = pages['about.html'], list = pages['shortages.html'];
  for (const html of [home, about, list]) assert.doesNotMatch(html, /Substitute usually|usually offer|usually change|pharmacist or doctor early|short now\./);
  assert.match(home, /data-i18n="impact_substitute">Interchangeable package found in the data</);
  assert.match(list, /data-i18n="impact_substitute">Interchangeable package found in the data</);
  assert.match(about, /Interchangeable package found in the data: another package in the same substitution group meets the check\./);
  assert.match(about, /Talk to your pharmacist or doctor before your medicine runs out\./);
  assert.match(about, /So Cloudflare \(main address\) or GitHub \(copy\) receives the usual technical data of each page request, such as your IP address\./);
  assert.match(copy.fi.privacyText, /Siksi Cloudflare \(pääosoite\) tai GitHub \(kopio\) saa jokaisesta sivupyynnöstä tavanomaiset tekniset tiedot, kuten IP-osoitteesi\./);
  assert.doesNotMatch(copy.en.privacyText + copy.fi.privacyText, /Nothing is sent to anyone|Mitään ei lähetetä kenellekään/);
  // The advice on a medicine page: do not stop, change or start another product; the urgency line.
  // The short advice in view, and the longer one, folded under it on the medicine page.
  assert.match(copy.en.whatText, /Do not stop or change your medicine without asking a pharmacist or doctor\./);
  assert.match(copy.fi.whatText, /Älä lopeta tai vaihda lääkettäsi kysymättä ensin farmaseutilta tai lääkäriltä\./);
  for (const key of ['whatTextRest']) {
    assert.match(copy.en[key], /Do not stop or change your medicine, or start a different product you have at home, without asking a pharmacist or doctor first\./);
    assert.match(copy.fi[key], /Älä lopeta tai vaihda lääkettäsi äläkä ota käyttöön kotona olevaa toista valmistetta kysymättä ensin farmaseutilta tai lääkäriltä\./);
    assert.doesNotMatch(copy.en[key], /Do not stop taking a medicine/);
  }
  assert.equal(copy.en.whatUrgent, 'If you are about to run out, contact your pharmacy or doctor now. In an emergency, call 112.');
  assert.match(copy.fi.whatUrgent, /ota heti yhteys apteekkiin tai lääkäriin\. Hätätilanteessa soita numeroon 112\.$/);
  assert.equal(copy.en.desc_index, 'Is your medicine on Fimea’s shortage list? See the reported start and the company’s estimated end.');
  assert.match(copy.fi.desc_index, /^Onko lääkkeelläsi saatavuushäiriö\?/);
  assert.match(pages['index.html'], /name="description" content="Is your medicine on Fimea’s shortage list\?/);
  const [env] = pageEnv(['medicine.js']);
  vm.runInContext("language='en'", env);
  assert.match(env.whatMarkup({atc:'N02', NordicArticleNumber:'1'}, 'now'), /In an emergency, call 112\./);
  assert.doesNotMatch(env.whatMarkup({atc:'QN02', NordicArticleNumber:'1'}, 'now'), /call 112/);
  // The Trends event is a change the captures show, not a package that "went short": it also happens when a package leaves the market or the register marks it short.
  for (const lang of ['en', 'fi']) assert.doesNotMatch(copy[lang].newCritIntro, /went short|saatavuudessa alkoi häiriö/, lang);
  assert.match(copy.en.newCritIntro, /^Days when the captures first show a substitution group with no other package that qualified in those captures\. A package did not qualify when it was on that capture’s shortage list or its market end date had passed\./);
  assert.doesNotMatch(copy.en.newCritIntro + copy.fi.newCritIntro, /marks it as short|merkitsee sen häiriölliseksi/);
  assert.match(copy.fi.newCritIntro, /^Päivät, jolloin tilannekuvat näyttävät ensimmäisen kerran .* tarkistuksen täyttävää pakkausta\./);
  // The check names the register's shortage flag, in both languages, where the label is explained.
  for (const key of ['impactAbout', 'aboutImpact_substitute', 'aboutImpact_critical']) {
    assert.match(copy.en[key], /not short/, key);
    assert.match(copy.fi[key], /häiriöllisek|häiriötä|saatavuushäiriöstä/, key);
  }
  // Two packages of one group, both on the market and both on the shortage list (Atrovent Eco 121099 and 574917): the check finds no OTHER package, and says only that.
  const [atro] = pageEnv(['medicine.js']);
  const atroGroups = {'0777': {available: [], short: [{vnr:'574917', name:'Atrovent Eco', strength:'0.25 mg/ml', pack_label:{en:'20 vials', fi:'20 ampullia'}, company:'Boehringer', listed:true}, {vnr:'121099', name:'Atrovent Eco', strength:'0.25 mg/ml', pack_label:{en:'20 vials', fi:'20 ampullia'}, company:'Boehringer', listed:true}]}};
  const atroPkg = {NordicArticleNumber:'121099', atc:'R03BB01', substitution_group:'0777', other_packages_count:0, impact:'no_alternative'};
  for (const lang of ['en', 'fi']) {
    vm.runInContext(`language='${lang}'`, atro);
    const html = atro.impactMarkup(atroPkg, atroGroups);
    assert.doesNotMatch(html, /interchangeable product on the market|vaihtokelpoista valmistetta kaupan|Can the pharmacy give a substitute|Voiko apteekki vaihtaa/, lang);
    assert.match(html, lang === 'en' ? /No interchangeable package found in the data/ : /Aineistosta ei löydy vaihtokelpoista pakkausta/, lang);
    assert.match(html, lang === 'en' ? /no other package in its substitution group meets the check \(on the market and not short in the register, and not on the shortage list\)/ : /mikään ryhmän muu pakkaus ei täytä tarkistusta/, lang);
    assert.match(html, lang === 'en' ? /<h2 id="impact-title">Interchangeable packages in the data<\/h2>/ : /<h2 id="impact-title">Vaihtokelpoiset pakkaukset aineistossa<\/h2>/, lang);
    assert.match(html, /Atrovent Eco/);
    assert.match(html, lang === 'en' ? /<span class="st short">On Fimea’s shortage list<\/span>/ : /<span class="st short">Fimean saatavuushäiriölistalla<\/span>/, lang);
  }
  vm.runInContext("language='en'", atro);
  assert.match(pages['professionals.html'], /<h2 id="triage-title" data-i18n="impactQuestion">Interchangeable packages in the data<\/h2>/);
});

test('the card line states only what the register shows, in both languages', () => {
  const copy = vm.runInContext('copy', context);
  assert.equal(copy.en.impactChip_substitute, 'Interchangeable package found in the data');
  assert.equal(copy.fi.impactChip_substitute, 'Vaihtokelpoinen pakkaus löytyy aineistosta');
  for (const lang of ['en', 'fi']) for (const level of ['substitute', 'no_alternative', 'nogroup', 'vet']) {
    assert.doesNotMatch(copy[lang]['impactChip_' + level], /usually|yleensä|available|saatavilla|substitute|can give/i, `${lang} ${level}`);
    setLanguage(context, lang);
    const html = context.pkgCard({name:'T', UnavailableFrom:'2026-11-06', atc: level === 'vet' ? 'QN02' : 'N02', substitution_group: level === 'nogroup' ? '' : '42', other_packages_count: level === 'substitute' ? 2 : 0}, NOW);
    assert.ok(html.includes(`<p class="impact impact-${level}">${copy[lang]['impactChip_' + level]}${level === 'substitute' ? ' (2)' : ''}</p>`), `${lang} ${level}`);
  }
  setLanguage(context, 'en');
});

// ---- Medicine pages (site/medicines.js): one page for a verified group, each package apart.
const mdEvent = (vnr, extra = {}) => ({NordicArticleNumber: vnr, name: 'Burana', strength: '400 mg', Company: 'Orion', UnavailableFrom: '2026-11-01', EndingDate: '2026-12-20', DateOfTheNotification: '2026-10-30', first_seen: '2026-11-03', last_seen: '2026-11-24', removed_on: null, listed_at_first_capture: false, end_changes: [{seen: '2026-11-03', date: '2026-12-20'}], pack_label: {en: `pack ${vnr}`, fi: `pakkaus ${vnr}`}, ...extra});
const mdPage = {id: 'm0123456789ab', snapshot_date: '2026-11-24', medicine: {name: 'Burana', strength: '400 mg', substances: ['Ibuprofen'], form: 'tabletti, kalvopäällysteinen', routes: ['Suun kautta'], atc: 'M01AE01', container: '', unit_size: '', device: ''},
  packages: [{vnr: '111111', events: [mdEvent('111111'), mdEvent('111111', {removed_on: '2026-10-01', last_seen: '2026-09-30', first_seen: '2026-09-01'})]}, {vnr: '222222', events: [mdEvent('222222', {removed_on: '2026-11-10', last_seen: '2026-11-09'})]}]};

test('a medicine page shows each package apart, with what Fimea says and our reading in separate blocks', () => {
  const [env, get] = pageEnv(['medicines.js']);
  for (const lang of ['en', 'fi']) {
    vm.runInContext(`language='${lang}'; page = ${JSON.stringify(mdPage)}`, env);
    env.render();
    const html = get('medicines').innerHTML, t = vm.runInContext(`copy.${lang}`, env);
    assert.equal((html.match(/class="panel med-pkg /g) || []).length, 2, 'one panel for each package');
    assert.equal((html.match(new RegExp(`<h4>${t.mdFimea}</h4>`, 'g')) || []).length, 2);
    assert.equal((html.match(new RegExp(`<h4>${t.mdOurs}</h4>`, 'g')) || []).length, 2);
    assert.match(html, /<h1 class="md-title">Burana 400.mg<\/h1>/); assert.match(html, /Ibuprofen/);
    for (const vnr of ['111111', '222222']) assert.match(html, new RegExp(String.raw`href="medicine\.html\?vnr=${vnr}"`), 'each package keeps its package page');
    // A package with a current and an ended notice keeps both; the ended package says when it was last listed, not that supply returned.
    assert.equal((html.match(/<details class="md-more">/g) || []).length, 1);
    assert.match(html, lang === 'en' ? /last listed on 9 Nov 2026/ : /viimeksi listalla 9\.11\.2026/);
    assert.match(html, new RegExp(t.mdReading.slice(0, 30)));
  }
});

test('a medicine page makes no substitute, stock or group claim and shows no Fimea substitution code', () => {
  const [env, get] = pageEnv(['medicines.js']);
  const withCode = JSON.parse(JSON.stringify(mdPage));
  withCode.packages[0].events[0].substitution_group = '1299';
  vm.runInContext(`language='en'; page = ${JSON.stringify(withCode)}`, env);
  env.render();
  const html = get('medicines').innerHTML;
  assert.doesNotMatch(html, /1299|Substitution group|substitution group|interchangeable|suitable|alternative|other packages|on the market|available/i);
  assert.doesNotMatch(html, /class="alts"|impact/);
  // The only words about replacing or stock are the denial in the note.
  const text = html.replace(/<[^>]+>/g, ' ');
  assert.equal((text.match(/replace|in stock/gi) || []).length, 2);
  for (const lang of ['en', 'fi']) {
    const copy = vm.runInContext(`copy.${lang}`, context);
    for (const [key, value] of Object.entries(copy)) if (key.startsWith('md') && typeof value === 'string' && key !== 'mdReading') assert.doesNotMatch(value, /replace|stock|interchang|suitable|alternative|substitut|korvaa|vaihto|saatavilla|sopiva/i, key);
  }
});

test('an unknown medicine address shows a helpful state, and the copy of both languages has the same keys', () => {
  const [env, get] = pageEnv(['medicines.js']);
  assert.equal(env.idFromSearch('?id=%20m0123456789ab%20'), 'm0123456789ab');
  assert.equal(env.validId('m0123456789ab'), true); assert.equal(env.validId('../x'), false); assert.equal(env.validId('0123456789ab'), false);
  vm.runInContext("language='fi'; page = {missing: true}", env);
  env.render();
  assert.match(get('medicines').innerHTML, /Lääkettä ei löytynyt/); assert.match(get('medicines').innerHTML, /action="shortages\.html"/);
  // A well-formed address whose file did not come: the page cannot tell an old address from a file that did not load, so it does not say that there is no such medicine.
  for (const [lang, both] of [['en', /The address may be old, or the page’s data did not load\./], ['fi', /Osoite voi olla vanha, tai sivun tiedot eivät latautuneet\./]]) {
    vm.runInContext(`language='${lang}'; medicineId = 'm0123456789ab'`, env);
    env.render();
    const html = get('medicines').innerHTML;
    assert.match(html, both); assert.match(html, /action="shortages\.html"/);
    assert.doesNotMatch(html, /could not find|does not match|ei löytynyt|ei vastaa/, lang);
  }
  const en = Object.keys(vm.runInContext('copy.en', context)).filter(k => /^md|_medicines$/.test(k)), fi = Object.keys(vm.runInContext('copy.fi', context)).filter(k => /^md|_medicines$/.test(k));
  assert.deepEqual(en, fi); assert.equal(en.length, 32);
});

test('search results open the medicine page when the build made one, else the package page; past shortages keep working', () => {
  const [env] = pageEnv(['words.js', 'shortages.js']);
  vm.runInContext("language='en'", env);
  const paged = mdEvent('111111', {medicine_page: 'm0123456789ab'}), plain = mdEvent('333333');
  const now = Date.UTC(2026, 10, 24);
  assert.match(env.pkgCard(paged, now, 2, true), /href="medicines\.html\?id=m0123456789ab&amp;vnr=111111"/);
  assert.match(env.pkgCard(plain, now, 2, true), /href="medicine\.html\?vnr=333333"/);
  // Cards outside the search lists, and a bad id, keep the package page.
  assert.match(env.pkgCard(paged, now, 2), /href="medicine\.html\?vnr=111111"/);
  assert.match(env.pkgCard(mdEvent('111111', {medicine_page: '"><script>'}), now, 2, true), /href="medicine\.html\?vnr=111111"/);
  const gone = mdEvent('111111', {removed_on: '2026-11-10', last_seen: '2026-11-09', medicine_page: 'm0123456789ab'});
  assert.match(env.pastRow(gone), /href="medicines\.html\?id=m0123456789ab&amp;vnr=111111"/); assert.match(env.pastRow(mdEvent('333333', {removed_on: '2026-11-10'})), /href="medicine\.html\?vnr=333333"/);
  assert.equal(env.pastMatches([gone], 'burana').length, 1);
});

const dateText = (lang, iso) => { const [y, m, d] = iso.split('-').map(Number); return lang === 'fi' ? `${d}.${m}.${y}` : `${d} Nov ${y}`; };
test('a notice that left the list is not the package leaving it: the wording says notice, in English and Finnish', () => {
  const [env, get] = pageEnv(['medicines.js']);
  // The package is still listed under an updated notice (vnr_listed_at_removal), the older notice is gone.
  const pkg = {vnr: '168299', events: [mdEvent('168299', {first_seen: '2026-11-24', UnavailableFrom: '2026-11-20'}), mdEvent('168299', {removed_on: '2026-11-24', last_seen: '2026-11-23', first_seen: '2026-11-03', vnr_listed_at_removal: true})]};
  for (const lang of ['en', 'fi']) {
    vm.runInContext(`language='${lang}'; page = ${JSON.stringify({...mdPage, packages: [pkg]})}`, env);
    env.render();
    const html = get('medicines').innerHTML, t = vm.runInContext(`copy.${lang}`, env);
    const older = html.slice(html.indexOf('<details class="md-more">'));
    assert.ok(older.includes(t.mdLeftText(dateText(lang, '2026-11-23'))), 'status line speaks of the notice');
    assert.ok(older.includes(t.mdLastListed) && older.includes(t.mdGone(dateText(lang, '2026-11-24'))), 'timeline speaks of the notice');
    assert.match(older, lang === 'en' ? /This notice was on the list in our captures from 3 Nov 2026 to 23 Nov 2026\./ : /Ilmoitus oli listalla tilannekuvissamme 3\.11\.2026–23\.11\.2026\./);
    assert.doesNotMatch(older, /This package was last listed|Pakkaus oli viimeksi listalla|No longer on the list|Ei enää listalla/);
  }
  // The package-level tab names the notice too, and the package page's own wording is not changed.
  vm.runInContext("language='en'", env);
  assert.match(env.timelineMarkup(pkg.events[1], true), /Last listed/); assert.doesNotMatch(env.timelineMarkup(pkg.events[1], true), /Notice last listed/);
  // A gap in the captures keeps its wording and the removal time stays unknown.
  const gap = mdEvent('171603', {removed_on: '2026-09-15', last_seen: '2024-11-18', first_seen: '2024-11-03', removed_after_gap: true, gaps: []});
  vm.runInContext(`page = ${JSON.stringify({...mdPage, packages: [{vnr: '171603', events: [gap]}]})}`, env);
  env.render();
  const html = get('medicines').innerHTML;
  assert.match(html, /Not observed between 18 Nov 2024 and 15 Sep 2026\./);
  assert.match(html, /last seen in the capture of 18 Nov 2024, not on the list in the next capture, 15 Sep 2026, and no captures between\. When it left the list is not known/);
  assert.doesNotMatch(html, /absent on 15 Sep 2026/);
});

test('a notice that left names its own captures; current notices share the one source line of the page', () => {
  const [env, get] = pageEnv(['medicines.js']);
  vm.runInContext("language='en'", env);
  const ended = mdEvent('222222', {removed_on: '2026-11-10', last_seen: '2026-11-09'});
  vm.runInContext(`page = ${JSON.stringify(mdPage)}`, env);
  assert.match(env.noticeSource(ended, '2026-11-24'), /last seen in the capture of 9 Nov 2026, absent on 10 Nov 2026/);
  assert.doesNotMatch(env.noticeSource(ended, '2026-11-24'), /24 Nov/);
  assert.equal(env.noticeSource(mdEvent('111111')), '');
  vm.runInContext("language='fi'", env);
  assert.match(env.noticeSource({...ended, removed_after_gap: true}, '2026-11-24'), /ei listalla seuraavassa tilannekuvassa 10\.11\.2026.*ei ole tiedossa/);
  vm.runInContext("language='en'", env); env.render();
  const html = get('medicines').innerHTML;
  assert.match(html, /The latest file we hold is of 24 Nov 2026; each notice names its own captures/);
  const left = mdPage.packages.flatMap(p => p.events).filter(e => e.removed_on).length;
  assert.equal((html.match(/class="note md-notice-source"/g) || []).length, left, 'a source line only where the captures differ');
  assert.equal((html.match(/Leaving the list does not show that supply returned\./g) || []).length, left ? 1 : 0, 'said once for all notices that left');
  assert.equal((html.match(/The company reports the start and end dates\./g) || []).length, 1);
});

test('a search result opens its own package on the medicine page, and falls back to the package page', async () => {
  const [env, get] = pageEnv(['medicines.js']);
  vm.runInContext("language='en'", env);
  assert.equal(env.vnrFromSearch('?id=m0123456789ab&vnr=222222'), '222222'); assert.equal(env.vnrFromSearch('?id=m0123456789ab'), '');
  assert.equal(env.packageUrlWhenAbsent(mdPage, '222222'), ''); assert.equal(env.packageUrlWhenAbsent(mdPage, ''), '');
  assert.equal(env.packageUrlWhenAbsent(mdPage, '999999'), 'medicine.html?vnr=999999');
  assert.equal(env.packageUrlWhenAbsent({missing: true}, '222222'), 'medicine.html?vnr=222222');
  assert.equal(env.packageUrlWhenAbsent({missing: true}, ''), '', 'no VNR: the not-found state');
  // The scroll is deferred: it waits for the fonts and a frame, runs once, and any reader input cancels it for good.
  const run = async (input) => {
    const scrolled = [], listeners = {}, frames = [];
    let fontsReady; const fonts = {ready: new Promise(resolve => { fontsReady = resolve; })};
    vm.runInContext('scrolled = false', env);
    env.window = {addEventListener: (name, fn) => { (listeners[name] ||= []).push(fn); }, removeEventListener: (name, fn) => { listeners[name] = (listeners[name] || []).filter(x => x !== fn); }};
    env.document.fonts = fonts; env.requestAnimationFrame = fn => frames.push(fn);
    get('pk-222222').scrollIntoView = () => scrolled.push('pk-222222');
    vm.runInContext(`selectedVnr='222222'; page = ${JSON.stringify(mdPage)}`, env);
    env.render(); env.render();
    assert.deepEqual(scrolled, [], 'nothing scrolls before the layout is ready');
    if (input) for (const fn of listeners[input] || []) fn();
    fontsReady(); await fonts.ready; await Promise.resolve();
    frames.splice(0).forEach(fn => fn());
    await new Promise(resolve => setTimeout(resolve, 600));   // no later timer scrolls again
    frames.splice(0).forEach(fn => fn());
    return {scrolled, left: Object.values(listeners).flat().length};
  };
  assert.deepEqual(await run(null), {scrolled: ['pk-222222'], left: 0}, 'one scroll, and its input listeners are removed');
  for (const input of ['wheel', 'touchstart', 'keydown', 'pointerdown']) assert.deepEqual((await run(input)).scrolled, [], `${input} from the reader cancels the scroll`);
  const html = get('medicines').innerHTML;
  assert.match(html, /is-selected" aria-labelledby="pk-222222"/); assert.doesNotMatch(html, /is-selected" aria-labelledby="pk-111111"/);
  assert.match(html, /<h3 id="pk-222222" class="med-pkg-name">pack 222222 <span class="md-vnr">VNR 222222<\/span><\/h3>/);
});

test('Home and Trends read the old count key in files saved before the rename, and an explicit new value wins', () => {
  const [home] = pageEnv(['home.js']);
  // The real summary.json before the rename: only `critical`.
  vm.runInContext("data = {impact: {substitute: 539, critical: 61, nogroup: 117, vet: 39}}", home);
  const legacy = home.impactCounts();
  assert.equal(legacy.no_alternative, 61); assert.equal(legacy.substitute, 539);
  assert.match(home.triageMarkup(legacy), /impact=no_alternative"[^>]*>.*?<span class="tri-num">61<\/span>/);
  // Both keys: the new one is read, even when it is 0.
  vm.runInContext("data = {impact: {substitute: 5, no_alternative: 0, critical: 61, nogroup: 1, vet: 0}}", home);
  assert.equal(home.impactCounts().no_alternative, 0);
  vm.runInContext("data = {impact: {substitute: 5, no_alternative: 7, critical: 7, nogroup: 1, vet: 0}}", home);
  assert.equal(home.impactCounts().no_alternative, 7);
  // Raw legacy counts (older HTML with the new script): the number, the share and the bar all use the old key.
  const raw = home.triageMarkup({substitute: 531, critical: 61, nogroup: 117});
  assert.match(raw, /impact=no_alternative"[^>]*>.*?<span class="tri-num">61<\/span>/);
  assert.match(raw, /impact=no_alternative".*?class="part" width="8.60"/);
  const [trends, get] = pageEnv(['trends.js']);
  const history = [{date:'2026-11-23', gap_days:1}, {date:'2026-11-24', gap_days:1}];
  const row = (date, extra) => Object.assign({date, register_date: date, total: 9, substitute: 1, nogroup: 2, vet: 3}, extra);
  trends.drawCritical({history, max_gap_days: 14, newly_critical: [], triage_counts: [row('2026-11-24', {critical: 61}), row('2026-11-23', {no_alternative: 0, critical: 60})]});
  const table = get('triage-record').innerHTML;
  assert.match(table, /<td>24 Nov 2026<\/td><td>1<\/td><td>61<\/td><td>2<\/td><td>3<\/td>/);
  assert.match(table, /<td>23 Nov 2026<\/td><td>1<\/td><td>0<\/td><td>2<\/td><td>3<\/td>/);
  // A label without a number in the file is not known: no 0. Without the counts the page says that they did not load.
  trends.drawCritical({history, max_gap_days: 14, newly_critical: [], triage_counts: [row('2026-11-24', {substitute: undefined, no_alternative: 0}), row('2026-11-23', {})]});
  assert.match(get('triage-record').innerHTML, /<td>24 Nov 2026<\/td><td>—<\/td><td>0<\/td><td>2<\/td><td>3<\/td>/);
  assert.match(get('triage-record').innerHTML, /<td>23 Nov 2026<\/td><td>1<\/td><td>—<\/td><td>2<\/td><td>3<\/td>/);
  trends.drawCritical({history, max_gap_days: 14, newly_critical: []});
  assert.match(get('triage-record').innerHTML, /History could not be loaded/);
  trends.drawCritical({history, max_gap_days: 14, newly_critical: [], triage_counts: []});
  assert.equal(get('triage-record').innerHTML, '');
});

test('Trends says that the history could not be loaded, never "none" or 0, when the newly critical groups are missing', () => {
  const [env, get] = pageEnv(['trends.js']), history = [{date: '2026-11-23', gap_days: 1}, {date: '2026-11-24', gap_days: 1}];
  for (const [lang, error, none] of [['en', 'History could not be loaded.', /No changes found|\b0\b/], ['fi', 'Historiaa ei voitu ladata.', /ei löytynyt muutoksia|\b0\b/]]) {
    vm.runInContext(`language='${lang}'`, env);
    for (const newly_critical of [undefined, null, {}]) {
      env.drawCritical({history, max_gap_days: 14, newly_critical});
      const said = get('new-crit-list').innerHTML + get('new-crit-method').textContent;
      assert.equal(said, error); assert.doesNotMatch(said, none);
    }
    // An empty list is known: there were none.
    env.drawCritical({history, max_gap_days: 14, newly_critical: []});
    assert.ok(get('new-crit-list').innerHTML.includes(vm.runInContext(`copy.${lang}.newCritNone`, env))); assert.match(get('new-crit-method').textContent, /0/);
    // The whole file missing.
    get('new-crit-method').textContent = '';
    vm.runInContext("historyData = undefined; historyFailed = true; drawDates({snapshot_date: '2026-11-24', source_metadata: {}})", env);
    assert.equal(get('new-crit-method').textContent, error);
  }
});

test('the About page explains every impact label that the list can show', () => {
  // The link "What the impact label means" stands beside the label.
  const copy = vm.runInContext('copy', context), key = level => 'aboutImpact_' + (level === 'no_alternative' ? 'critical' : level);
  for (const chip of Object.keys(copy.en).filter(k => k.startsWith('impactChip_'))) {
    const level = chip.slice('impactChip_'.length);
    assert.ok(pages['about.html'].includes(`data-i18n="${key(level)}"`), level);
    // The text begins with the label; "Eläinlääke" is in the plural there.
    for (const lang of ['en', 'fi']) assert.ok(copy[lang][key(level)].startsWith(level === 'vet' ? copy[lang][chip].slice(0, 8) : copy[lang][chip]), `${lang} ${level}`);
  }
});

test('the About page and the footer feedback link exist in English and Finnish', () => {
  const copy = vm.runInContext('copy', context);
  for (const lang of ['en', 'fi']) for (const key of ['aboutShortTitle', 'aboutNot1', 'aboutNot2', 'aboutNot3', 'aboutSrcFimea', 'aboutSrcEma', 'aboutSrcChanged', 'aboutLimTitle', 'feedbackTitle', 'feedbackLink', 'footerFeedback']) assert.ok(copy[lang][key], lang + ' ' + key);
  assert.match(copy.en.aboutNot1, /unavailable everywhere/); assert.match(copy.fi.aboutNot1, /ei tarkoita, ettei lääke ole saatavilla missään/);
  assert.match(copy.en.aboutNot2, /not necessarily available/); assert.match(copy.fi.aboutNot2, /ei tarkoita, että se on saatavilla/);
  assert.match(copy.en.aboutNot3, /not medical advice/); assert.match(copy.fi.aboutNot3, /ei lääketieteellinen neuvo/);
  for (const html of Object.values(pages)) assert.match(html, /href="\/?about\.html#feedback" data-i18n="footerFeedback"/);
  assert.match(pages['about.html'], /id="feedback"/);
});

test('PR C wording: the new texts are in both languages and the old phrases are gone', () => {
  const copy = vm.runInContext('copy', context);
  const both = JSON.stringify([copy.en, copy.fi, copy.en.fileChanged('D'), copy.fi.fileChanged('D')]);
  assert.equal(copy.en.starts, 'Shortage expected to start on');
  assert.equal(copy.en.reported, 'Notification date');
  assert.equal(copy.en.fileChanged('D'), 'Fimea file last modified: D');
  assert.equal(copy.fi.fileChanged('D'), 'Fimean tiedosto viimeksi muokattu: D');
  assert.equal(copy.en.late, 'Still listed after the company’s estimate');
  assert.equal(copy.fi.late, 'Yhä listalla yrityksen arvion jälkeen');
  for (const key of ['help', 'aboutIntro']) {
    assert.match(copy.en[key], /^A reported shortage means a company has told Fimea it cannot supply a package normally for a period\. Your pharmacy may still have some\. Ask your pharmacy what is available\.$/);
    assert.match(copy.fi[key], /^Ilmoitettu saatavuushäiriö tarkoittaa, että yritys on kertonut Fimealle/);
  }
  assert.match(copy.en.aboutLim5, /Ask a pharmacist or doctor before you take a different package or medicine\.$/);
  assert.match(copy.fi.aboutLim5, /Kysy farmaseutilta tai lääkäriltä, ennen kuin otat toisen pakkauksen tai toisen lääkkeen\.$/);
  assert.doesNotMatch(both, /becomes? unavailable|Fimea file changed|tiedosto muuttui|Later than estimated|Report date|decides what you take|for a while|vähään aikaan|häiriöiseksi|suosittele/);
});

// The EU pages hold both languages; critical.js swaps option labels, attributes, SVG titles and the document title when the language changes, without a reload.
test('critical.js swaps the language-dependent attributes and texts of the EU pages', async () => {
  const mk = (dataset, attrs = {}) => ({dataset, textContent: dataset.en, attrs, getAttribute(n) { return n in this.dataset_attr ? this.dataset_attr[n] : null; }, dataset_attr: attrs, setAttribute(n, v) { this.set = Object.assign(this.set || {}, {[n]: v}); }});
  const option = mk({en: 'All matches', fi: 'Kaikki täsmäykset'});
  const input = {dataset: {euAttr: 'placeholder'}, value: '', addEventListener() {}, options: [], set: {}, setAttribute(n, v) { this.set[n] = v; }, getAttribute(n) { return {'data-en-placeholder': 'Name', 'data-fi-placeholder': 'Nimi'}[n] ?? null; }};
  const head = {dataset: {titleEn: 'English title', titleFi: 'Suomenkielinen otsikko', descEn: 'English description', descFi: 'Suomenkielinen kuvaus'}};
  const meta = {content: ''};
  const shown = {textContent: ''}, pager = {hidden: true, replaceChildren() {}, append() {}, addEventListener() {}};
  const elements = {'eu-q': input, 'eu-shown': shown, 'eu-pager': pager};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', hidden: true, href: '', value: '', options: [], dataset: {}, open: false, addEventListener() {}, setAttribute() {}, classList: {toggle() {}, add() {}, remove() {}}, replaceChildren() {}, append() {}};
  const document = {title: '', getElementById: get, documentElement: {dataset: {page: 'critical'}, classList: {remove() {}}},
    querySelector: sel => sel === '[data-title-en]' ? head : sel === 'meta[name="description"]' ? meta : null,
    querySelectorAll: sel => sel === '[data-en][data-fi]' ? [option] : sel === '[data-eu-attr]' ? [input] : [],
    createElement: () => ({dataset: {}, setAttribute() {}, append() {}}), addEventListener() {}};
  const env = vm.createContext({Intl, Date, URLSearchParams, matchMedia: () => ({matches: false}), document, navigator: {language: 'en'}, localStorage: {getItem: () => null, setItem() {}},
    fetch: () => Promise.resolve({ok: true, json: () => Promise.resolve({})}), location: {search: '', pathname: '/critical.html', hash: ''}, history: {replaceState() {}}});
  vm.runInContext(shared + ';' + read('critical.js'), env);
  assert.equal(document.title, 'English title'); assert.equal(meta.content, 'English description'); assert.equal(option.textContent, 'All matches'); assert.equal(input.set.placeholder, 'Name');
  vm.runInContext("language = 'fi'; applyEuLanguage()", env);
  assert.equal(document.title, 'Suomenkielinen otsikko'); assert.equal(meta.content, 'Suomenkielinen kuvaus'); assert.equal(option.textContent, 'Kaikki täsmäykset'); assert.equal(input.set.placeholder, 'Nimi');
  vm.runInContext("language = 'en'; applyEuLanguage()", env);
  assert.equal(document.title, 'English title'); assert.equal(option.textContent, 'All matches'); assert.equal(input.set.placeholder, 'Name');
  // The count line and the page buttons follow the language too.
  assert.equal(vm.runInContext("EU_COPY.en.showing(1, 12, 18, 18)", env), 'Showing 1–12 of 18.');
  assert.equal(vm.runInContext("EU_COPY.fi.showing(1, 12, 5, 18)", env), 'Näytetään 1–12 / 5 (18 yhteensä).');
  assert.deepEqual(Object.keys(plain(vm.runInContext('EU_COPY.en', env))).sort(), Object.keys(plain(vm.runInContext('EU_COPY.fi', env))).sort());
});

test('the EU critical medicines search finds a row by its verified Finnish substance word, as the main list does', () => {
  const row = {substances: 'Desmopressin acetate desmo 0.1 mg', substance_fi: 'desmopressiini'};
  const hit = q => vm.runInContext(`searchMatches(${JSON.stringify(row)}, ${JSON.stringify(q)})`, context);
  assert.equal(hit('desmopressiini'), true); assert.equal(hit('desmopressiinia'), true); assert.equal(hit('desmo'), true);
  assert.equal(hit('parasetamoli'), false);   // no inferred names: a Finnish word without a verified pair finds nothing here
  assert.equal(vm.runInContext(`searchMatches({substances: 'x', substance_fi: ''}, 'desmopressiini')`, context), false);
});

test('each home tile count equals the number of rows its link shows, on the real 24 Nov capture, even when the browser date is later', () => {
  // Real capture rows (data/snapshots/2026-11-24.txt) plus notices that have not started: on day 14, day 15 and day 40 after the data date, and one whose reported start has passed.
  const script = `
import csv, json, sys
sys.path.insert(0, 'scripts')
from pages import render_pages
from slices import summary
rows = list(csv.DictReader(open('data/snapshots/2026-11-24.txt', encoding='utf-8'), delimiter=';'))
current = [{'NordicArticleNumber': r['NordicArticleNumber'], 'UnavailableFrom': r['UnavailableFrom'], 'Valid': r['Valid'], 'Company': r['Company'], 'impact': 'substitute' if i % 3 == 0 else 'nogroup'} for i, r in enumerate(rows)]
for vnr, start in (('900014', '2026-12-08'), ('900015', '2026-12-09'), ('900040', '2027-01-03'), ('900020', '2026-11-20')):
    current.append({'NordicArticleNumber': vnr, 'UnavailableFrom': start, 'Valid': 'E', 'Company': 'X', 'impact': 'substitute'})
meta = {'archive_start': '2026-11-21', 'snapshot_date': '2026-11-24', 'source_metadata': {}, 'generated_at': 'x', 'last_checked': None}
s = summary(current, meta)
html = render_pages(s['short_now'], s['impact'], None, s['expected_soon'], s['snapshot_date'])['professionals.html']
print(json.dumps({'rows': current, 'summary': {k: s[k] for k in ('total', 'short_now', 'expected_soon', 'expected_later', 'impact')}, 'html': html}))`;
  const out = JSON.parse(execFileSync('python', ['-c', script], {encoding: 'utf8', maxBuffer: 1 << 26}));
  const s = out.summary;
  assert.ok(s.expected_soon > 0 && s.short_now > 100);
  assert.ok(s.expected_later >= 2); // the day-15 and day-40 notices, and any real one that far out
  assert.equal(s.short_now + s.expected_soon + s.expected_later, s.total);
  // Day 14 is in the two-week count, day 15 is not. A notice that has not started stays in it after its reported start.
  const inWindow = out.rows.filter(r => (r.UnavailableFrom > '2026-11-24' || r.Valid === 'E') && r.UnavailableFrom <= '2026-12-08').length;
  assert.equal(s.expected_soon, inWindow);
  assert.ok(out.rows.some(r => r.NordicArticleNumber === '900014') && inWindow > 0);
  // The browser clock is two days after the data date.
  const later = vm.createContext({Intl, Date: class extends Date { constructor(...a) { super(...(a.length ? a : ['2026-11-26T12:00:00Z'])); } static now() { return Date.parse('2026-11-26T12:00:00Z'); } }, URLSearchParams});
  vm.runInContext(shared, later);
  const tiles = {};
  for (const [, key, href, num] of out.html.matchAll(/<a class="strip-tile strip-(\w+)" id="[^"]+" href="([^"]+)"><span class="strip-num" id="[^"]+">([\d,]+)</g)) tiles[key] = {href, num: Number(num.replace(/,/g, ''))};
  assert.deepEqual(Object.keys(tiles).sort(), ['now', 'soon', 'sub']);
  const shown = href => {
    const f = later.parseFilters('?' + href.split('?')[1]);
    const now = later.listNow(f);
    assert.equal(now, Date.UTC(2026, 10, 24));
    return Array.from(later.filterPackages(out.rows, f, now)).length;
  };
  assert.equal(tiles.now.num, shown(tiles.now.href));
  assert.equal(tiles.soon.num, shown(tiles.soon.href));
  assert.equal(tiles.sub.num, shown(tiles.sub.href));
  assert.equal(tiles.sub.num, s.impact.substitute);
  // Without the data date the later browser clock would move rows between the statuses: that is why the link carries it.
  const loose = later.parseFilters('?status=soon');
  assert.notEqual(Array.from(later.filterPackages(out.rows, loose, later.listNow(loose))).length, tiles.soon.num);
  // The general upcoming filter stays available: with no window it also lists the notices beyond day 14.
  const general = later.parseFilters('?status=soon&asof=2026-11-24');
  assert.equal(general.within, undefined);
  assert.equal(Array.from(later.filterPackages(out.rows, general, later.listNow(general))).length, tiles.soon.num + s.expected_later);
  // The window and the data date survive in the shared address.
  assert.equal(later.filtersToQuery(later.parseFilters('?status=soon&within=14&asof=2026-11-24')), 'status=soon&asof=2026-11-24&within=14');
});

test('the third strip tile stays hidden when impact data is missing, also when summary.json fails to load', () => {
  const html = homeWith('None');
  assert.match(html, /id="triage"[^>]*data-impact=""/);
  assert.match(html.match(/<li[^>]*id="strip-sub"/)[0], / hidden/);
  const [env, get] = pageEnv(['home.js']);
  for (const id of ['hero-line', 'hero-label', 'hero-answer', 'triage-list', 'triage-vet', 'shelf', 'newest', 'facts', 'facts-since', 'facts-title', 'strip-now-num', 'strip-soon-num', 'strip-sub-num', 'strip-sub', 'strip-now-link', 'strip-soon-link', 'strip-sub-link', 'triage']) get(id);
  get('triage-vet').parentElement = {hidden: false};
  get('triage').dataset.impact = '';   // the built page had no impact data; data stays null because the file did not load
  get('hero-line').dataset.count = '714'; get('hero-line').dataset.soon = '42';
  env.renderHome();
  assert.equal(get('strip-sub').hidden, true);
  assert.equal(get('strip-now-num').textContent, '714');
  // A measured zero is shown: the built page carries 0 for the level.
  get('triage').dataset.impact = 'substitute:0,no_alternative:3,nogroup:1,vet:0';
  env.renderHome();
  assert.equal(get('strip-sub').hidden, false);
  assert.equal(get('strip-sub-num').textContent, '0');
});

test('the strip names its unit', () => {
  for (const lang of ['en', 'fi']) {
    const t = vm.runInContext(`copy.${lang}`, context);
    assert.doesNotMatch(t.stripLabel, /Fimea|Fimean/);
    assert.match(t.stripSubNote, lang === 'en' ? /not the alternatives/ : /ei vaihtoehtoja/);
    assert.match(t.stripSubNote, lang === 'en' ? /short now or expected to start/ : /nyt tai joiden häiriön odotetaan alkavan/);
    assert.doesNotMatch([t.stripSub, t.stripSubNote].join(' '), /in stock|pharmacy has|varastossa|apteekissa on/i);
  }
});

test('a saved tile link uses the loaded capture date, explains it, and a generic status drops the tile date', () => {
  const f = context.parseFilters('?status=soon&within=14&asof=2026-11-24');
  assert.equal(context.reconcileAsof(f, '2026-11-24'), '');
  assert.equal(f.asof, '2026-11-24');
  // A newer capture is loaded: the saved date is replaced and handed back for the note; the two-week scope stays.
  assert.equal(context.reconcileAsof(f, '2026-11-26'), '2026-11-24');
  assert.equal(f.asof, '2026-11-26'); assert.equal(f.within, '14');
  // Three packages that started on the 26th are ongoing at the new date, not upcoming.
  const rows = [{UnavailableFrom: '2026-11-26'}, {UnavailableFrom: '2026-11-27'}, {UnavailableFrom: '2026-12-10'}, {UnavailableFrom: '2026-12-11'}];
  const shown = Array.from(context.filterPackages(rows, f, context.listNow(f))).map(e => e.UnavailableFrom);
  assert.deepEqual(shown, ['2026-11-27', '2026-12-10']);
  assert.equal(context.reconcileAsof(context.parseFilters('?status=now'), '2026-11-26'), '');
  // Older loaded data than the link: the note is still shown, with both dates.
  const older = context.parseFilters('?status=soon&within=14&asof=2026-11-26');
  assert.equal(context.reconcileAsof(older, '2026-11-24'), '2026-11-26'); assert.equal(older.asof, '2026-11-24');
  // The note names the date, the scope and the change, in both languages.
  for (const [lang, saved] of [['en', /saved from a different data date: 24 Nov 2026\. .*data of 26 Nov 2026/], ['fi', /eri päivän tiedoilla: 24\.11\.2026\. .*tiedot 26\.11\.2026/]]) {
    setLanguage(context, lang);
    const t = vm.runInContext(`copy.${lang}`, context);
    for (const [a, b] of [['2026-11-24', '2026-11-26'], ['2026-11-26', '2026-11-24']]) {
      const note = t.tileNoteChanged(vm.runInContext(`dateText('${a}')`, context), vm.runInContext(`dateText('${b}')`, context));
      // The note claims no direction: the loaded data can be older than the link, so "newer" must not appear.
      assert.doesNotMatch(note, /newer|uudemp/i);
    }
    assert.match(t.tileNoteChanged(vm.runInContext(`dateText('2026-11-24')`, context), vm.runInContext(`dateText('2026-11-26')`, context)), saved);
    assert.match(t.tileNote('X', 14), lang === 'en' ? /had not started, with a reported start up to 2 weeks after that date/ : /ei ollut alkanut ja joiden ilmoitettu alkamispäivä on enintään 2 viikkoa/);
    assert.equal(t.tileNote('X', 0), lang === 'en' ? 'Counted as of X.' : 'Laskettu tilanteessa X.');
  }
  setLanguage(context, 'en');
  const js = read('shortages.js');
  assert.match(js, /savedAsof = reconcileAsof\(filters, d\.snapshot_date\)/);
  // Picking a status by hand clears both hidden tile parameters; search and sort leave them alone.
  assert.match(js, /e\.target\.name === 'status'\) \{ delete filters\.within; delete filters\.asof;/);
  assert.match(vm.runInContext("(n=>copy.en.tileNote(n))", context)('1 Jan 2026'), /Counted as of 1 Jan 2026\./);
});

test('the third count is named as all listed notices, including starts after two weeks, in both languages', () => {
  for (const lang of ['en', 'fi']) {
    const t = vm.runInContext(`copy.${lang}`, context);
    assert.match(t.heroAnswer(540), lang === 'en' ? /Of all packages on Fimea’s list, including any that start after 2 weeks: for 540,/ : /Fimean listan kaikista pakkauksista, myös niistä, joiden häiriö alkaa yli 2 viikon kuluttua: 540 /);
    assert.doesNotMatch(t.heroAnswer(540), /of them|Niistä/);
    assert.match(t.stripSubNote, lang === 'en' ? /including any that start after 2 weeks/ : /yli 2 viikon kuluttua alkavat/);
    assert.match(t.stripAsOf('X'), lang === 'en' ? /up to 14 days after that date/ : /enintään 14 päivää/);
  }
  const html = homeWith("{'substitute': 539, 'no_alternative': 61, 'nogroup': 117, 'vet': 39}");
  assert.match(html, /id="strip-asof" data-asof="2026-11-24">Counts are as of 24 Nov 2026\./);
});

test('the home status line shows the numbers of summary.json, in English and Finnish', () => {
  const [env, get] = pageEnv(['words.js', 'boxes.js', 'patient.js']);
  vm.runInContext(`summary=${JSON.stringify({short_now: 736, expected_soon: 36})}; renderExtra();`, env);
  assert.equal(withoutTags(get('pt-count').innerHTML), 'Fimea’s list: 736 packages with a reported shortage now, 36 more expected to start within 2 weeks.');
  // The two numbers are marked in the sentence, each with the word after it; the words are those of the string.
  assert.deepEqual([...get('pt-count').innerHTML.matchAll(/<b class="(\w+)">([^<]+)<\/b>/g)].map(m => [m[1], m[2]]), [['short', '736 packages'], ['soon', '36 more']]);
  vm.runInContext("language='fi'; renderExtra();", env);
  assert.match(withoutTags(get('pt-count').innerHTML), /736 pakkauksella.*36 lisää/);
});

test('home status numbers equal summary.json when it is built', { skip: !fs.existsSync('site/summary.json') }, () => {
  const s = JSON.parse(fs.readFileSync('site/summary.json', 'utf8'));
  const [env, get] = pageEnv(['words.js', 'boxes.js', 'patient.js']);
  vm.runInContext(`summary=${JSON.stringify(s)}; renderExtra();`, env);
  assert.ok(withoutTags(get('pt-count').innerHTML).includes(numberOf(s.short_now)) && (!s.expected_soon || withoutTags(get('pt-count').innerHTML).includes(numberOf(s.expected_soon))));
  const html = fs.readFileSync('site/index.html', 'utf8');
  assert.ok(html.includes('<p class="pt-count" id="pt-count"></p>'), 'the built home page carries no count');
});
function numberOf(n) { return new Intl.NumberFormat('en-GB').format(n); }
function withoutTags(html) { return html.replace(/<[^>]+>/g, ''); }
// The home page's own start-up (patient.js with data-page="index"), with the JSON files answered by `fetchImpl`.
function indexEnv(fetchImpl) {
  const elements = {};
  const get = id => elements[id] ||= {textContent:'', innerHTML:'', hidden:true, href:'', value:'', clientWidth:400, dataset:{}, addEventListener(){}, setAttribute(){}, scrollIntoView(){}, classList:{toggle(){}}};
  const document = {getElementById:get, documentElement:{dataset:{page:'index'}, classList:{remove(){}, add(){}}}, querySelector:()=>({}), querySelectorAll:()=>[]};
  const env = vm.createContext({Intl, Date, URLSearchParams, matchMedia: () => ({matches: false}), window: {addEventListener() {}}, document, navigator:{language:'en'}, localStorage:{getItem:()=>null,setItem(){}}, fetch:(url)=>fetchImpl(url), location:{search:'', href:'https://example.test/index.html'}, history:{replaceState(){}}});
  vm.runInContext(shared + '\n' + read('words.js') + '\n' + read('boxes.js') + '\n' + read('patient.js'), env);
  return [env, get];
}
const settle = async () => { for (let i = 0; i < 50; i++) await new Promise(resolve => setImmediate(resolve)); };
const reply = (body, ok = true) => Promise.resolve({ok, json: () => Promise.resolve(body)});

test('the home status card is filled from summary.json, and the numbers equal the file', { skip: !fs.existsSync('site/summary.json') }, async () => {
  const fromSite = url => fs.existsSync('site/' + url) ? reply(JSON.parse(fs.readFileSync('site/' + url, 'utf8'))) : reply(null, false);
  const [env, get] = indexEnv(fromSite);
  assert.equal(get('pt-count').innerHTML, '', 'the card is empty before the data loads');
  assert.equal(get('pt-status').hidden, true, 'the card is hidden before the data loads');
  await settle();
  const s = JSON.parse(fs.readFileSync('site/summary.json', 'utf8'));
  const expected = `Fimea’s list: ${numberOf(s.short_now)} ${s.short_now === 1 ? 'package' : 'packages'} with a reported shortage now${s.expected_soon ? `, ${numberOf(s.expected_soon)} more expected to start within 2 weeks` : ''}.`;
  assert.equal(withoutTags(get('pt-count').innerHTML), expected);
  assert.equal(get('pt-status').hidden, false);
});

test('with current.json and summary.json both failing, the status card shows no count and is hidden', async () => {
  const failing = url => url === 'current.json' || url === 'summary.json' ? reply(null, false) : reply({events: [], snapshot_date: '2026-11-30', last_checked: '2026-11-30', source_metadata: {}, names: [], substances: []});
  const [env, get] = indexEnv(failing);
  await settle();
  assert.equal(get('pt-count').innerHTML, '');
  assert.equal(get('pt-status').hidden, true);
  assert.equal(get('load-error').hidden, false);
});

test('a search hides the extra home content and the answer cards still draw', async () => {
  const [env, get] = pageEnv(['words.js', 'boxes.js', 'patient.js']);
  const section = {classList: {on: false, toggle(name, on) { this.on = on; }}};
  get('pt-page'); Object.assign(get('pt-page'), section);
  vm.runInContext(`snapshotDate='2026-11-25'; currentRows=${JSON.stringify(names)}; pastRows=[]; registerNames=${JSON.stringify(index)}; query='buranagel'; render();`, env);
  assert.equal(get('pt-page').classList.on, true);
  assert.ok(get('pt-results').innerHTML.includes('Fimea lists a shortage.') && get('pt-results').innerHTML.replace(/[  ]/g, ' ').includes('Buranagel 50 mg/g'));
  vm.runInContext("query=''; render();", env);
  assert.equal(get('pt-page').classList.on, false);
  assert.equal(get('pt-results').innerHTML, '');
  const css = read('style.css');
  assert.match(css, /\.pt-searching \.pt-extra\{display:none\}/);
});

test('a strength that is in the name is not added again in English words', () => {
  const e = {name: 'Bicavera 1.5 % Glukoosi, 1.25 Mmol/L Kalsium', strength: '1.5 % glukoosi, 1.25 mmol/l kalsium', pack_label: {en: '', fi: ''}};
  setLanguage(context, 'en');
  assert.equal(context.nameWithStrength(e), e.name);
});

test('the list search finds a strength as the page shows it in English, and in the words of the register', () => {
  setLanguage(context, 'en');
  for (const strength of ['1.53 mg/suihke', '50 mikrog/annos', '3 milj.IU', '800 IU/tippa', '25 mg ja 100 mg', '25 mikrog / 24 tuntia']) {
    const e = {name: 'Product', strength, substances: '', atc: '', Company: '', NordicArticleNumber: '', substance_fi: ''}, shown = context.strengthText(e);
    for (const typed of [shown, `Product ${shown}`, `Product ${shown.replace(/(\d)\s/g, '$1')}`, `Product ${strength}`]) assert.equal(context.searchMatches(e, typed), true, typed);
    assert.equal(context.searchMatches(e, 'Product 7 mg/spray'), false);
  }
});

test('a strength that the pack text starts with is not repeated in English words', () => {
  setLanguage(context, 'en');
  const e = {name: 'Kolistimetatnatrium Noridem', strength: '2 milj. IU', pack_label: {en: '2 milj. IU', fi: '2 milj. IU'}};
  assert.equal(context.nameWithStrength(e), e.name);
});
