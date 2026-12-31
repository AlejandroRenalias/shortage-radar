// "Show at the pharmacy" on the medicine page: the fields, missing fields, a long name, Finnish first, closing, and when there is no button.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const plain = value => JSON.parse(JSON.stringify(value));
const tick = () => new Promise(done => setImmediate(done));

// A small page: elements that keep children, text and listeners, and a history whose back() sends popstate.
// innerHTML is only recorded, so text of the view is found only when it went in with textContent.
function env({lang = 'en', files = {}} = {}) {
  let focused = null;
  const element = tag => ({tag, children: [], textContent: '', innerHTML: '', className: '', hidden: true, dataset: {}, attrs: {}, listeners: {}, open: false,
    classList: {add() {}, remove() {}},
    append(...nodes) { nodes.forEach(n => { n.parent = this; this.children.push(n); }); },
    remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); },
    setAttribute(k, v) { this.attrs[k] = v; },
    addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
    emit(type, event = {}) { (this.listeners[type] || []).forEach(fn => fn(event)); },
    focus() { focused = this; },
    showModal() { this.open = true; },
    close() { this.open = false; this.emit('close'); }});
  const byId = {}, classes = new Set(), body = element('body'), windowListeners = {};
  const document = {body, createElement: element, getElementById: id => byId[id] ||= element(id), querySelector: () => null, querySelectorAll: () => [],
    documentElement: {dataset: {page: 'medicine'}, classList: {add: c => classes.add(c), remove: c => classes.delete(c)}}};
  const entries = [null];
  const history = {pushState: state => entries.push(state), back() { entries.pop(); setImmediate(() => (windowListeners.popstate || []).forEach(fn => fn({}))); }};
  const ctx = vm.createContext({Intl, Date, URLSearchParams, setTimeout, document, history, location: {search: '?vnr=437717'}, navigator: {language: lang},
    localStorage: {getItem: () => null, setItem() {}}, window: {addEventListener: (type, fn) => (windowListeners[type] ||= []).push(fn)},
    fetch: url => url in files ? Promise.resolve({ok: true, json: () => Promise.resolve(files[url])}) : Promise.resolve({ok: false})});
  vm.runInContext([read('i18n.js'), read('lib.js'), `language='${lang}';`, read('medicine.js')].join('\n'), ctx);
  return {byId, body, classes, entries, run: code => vm.runInContext(code, ctx), focused: () => focused};
}
const all = node => [node, ...node.children.flatMap(all)];
const texts = node => all(node).map(n => n.textContent).filter(Boolean);
const byClass = (node, name) => all(node).find(n => n.className.split(' ').includes(name));

const today = new Date().toISOString().slice(0, 10);
const LONG = 'Amoxicillin/Clavulanic Acid Extraordinarilylongunbrokenmedicinenamewithoutanyspaces Orifarm';
const NOTICE = {NordicArticleNumber: '437717', name: LONG, strength: '2.5 mg', form: 'tabletti, kalvopäällysteinen', pack: '98 fol', pack_label: {en: '98 tablets', fi: '98 tablettia'},
  substances: 'Amoxicillin', Company: 'Oy Yritys Ab', Valid: 'K', UnavailableFrom: '2026-01-05', EndingDate: '2027-01-12', first_seen: today, last_seen: today, removed_on: null, atc: 'J01'};
const shardOf = (extra = {}) => ({snapshot_date: today, generated_at: 'B1', last_checked: today, source_metadata: {}, events: [NOTICE], groups: {}, ...extra});
const modelCode = (e = NOTICE) => `pharmacyModel(${JSON.stringify(e)}, 'now', '2026-12-01')`;
const model = (page, e) => plain(page.run(modelCode(e)));

test('the view has the fields the page has, in order, and the VNR', () => {
  const m = model(env());
  assert.deepEqual(m.fields.map(f => f.id), ['name', 'vnr', 'strength', 'form', 'pack', 'substance', 'company']);
  const values = Object.fromEntries(m.fields.map(f => [f.id, f.value.map(x => x.text.replace(/ /g, ' '))]));
  assert.deepEqual(values, {name: [LONG], strength: ['2,5 mg'], form: ['tabletti, kalvopäällysteinen', 'Tablet'], pack: ['98 tablettia', '98 tablets'],
    substance: ['Amoxicillin'], vnr: ['437717'], company: ['Oy Yritys Ab']});
});

test('the form is the exact one in English too, and Fimea’s Finnish words stay alone when it has no English name', () => {
  const form = (own, row) => { const p = env(); p.run(`shard = ${JSON.stringify(shardOf({forms: {'437717': row}}))}; vnr = '437717'`); return model(p, {...NOTICE, form: own}).fields.find(f => f.id === 'form').value.map(x => x.text); };
  assert.deepEqual(form('tabletti, kalvopäällysteinen', ['tabletti, kalvopäällysteinen', 'Film-coated tablet']), ['tabletti, kalvopäällysteinen', 'Film-coated tablet']);
  assert.deepEqual(form('depotlääkevalmiste, kohtuun', ['depotlääkevalmiste, kohtuun', 'Intrauterine delivery system']), ['depotlääkevalmiste, kohtuun', 'Intrauterine delivery system']);
  assert.deepEqual(form('paikallisantiseptiliuos', ['paikallisantiseptiliuos', '']), ['paikallisantiseptiliuos']);
});

test('a second line is shown when more than the decimal mark differs', () => {
  const values = strength => model(env(), {...NOTICE, strength}).fields.find(f => f.id === 'strength').value.map(x => x.text.replace(/ /g, ' '));
  assert.deepEqual(values('10 mg / 12.5 mg'), ['10 mg / 12,5 mg']);
  assert.deepEqual(values('2.5 mikrog/annos'), ['2,5 mikrog/annos', '2.5 microg/dose']);
});

test('a field the data does not have is left out', () => {
  assert.deepEqual(model(env(), {NordicArticleNumber: '437717', name: 'X', Valid: 'K', UnavailableFrom: '2026-01-05'}).fields.map(f => f.id), ['name', 'vnr']);
  assert.deepEqual(model(env(), {NordicArticleNumber: '437717', Valid: 'K'}).fields.map(f => f.id), ['vnr']);
});

test('Finnish is first, with the visitor’s language under it only when it is not Finnish', () => {
  const en = env(), m = model(en);
  for (const lines of [m.title, m.close, m.status, m.note, ...m.fields.map(f => f.label)]) assert.deepEqual(lines.map(x => x.lang), ['fi', 'en']);
  assert.equal(m.status[0].text, 'Fimean listalla on ilmoitus tämän pakkauksen saatavuushäiriöstä. Fimean saatavuushäiriötiedosto, aineisto 1.12.2026.');
  assert.equal(m.status[1].text, 'Fimea reports a shortage of this package. Fimea shortage file, data of 1 Dec 2026.');
  assert.deepEqual(m.note.map(x => x.text), ['Tämä ei kerro, onko apteekilla sitä.', 'This does not show if the pharmacy has it.']);
  assert.equal(en.run('language'), 'en');
  const fi = model(env({lang: 'fi'}));
  for (const lines of [fi.title, fi.close, fi.status, fi.note, ...fi.fields.flatMap(f => [f.label, f.value])]) assert.deepEqual(lines.map(x => x.lang), ['fi']);
});

test('the view shows text as text and a long name whole, locks the page and opens with focus on Close', () => {
  const page = env(), name = '<img src=x> ' + LONG;
  page.run(`openPharmacy(${modelCode({...NOTICE, name})})`);
  const dialog = page.body.children[0];
  assert.equal(dialog.open, true);
  assert.ok(texts(dialog).includes(name));
  assert.ok(all(dialog).every(n => n.innerHTML === ''));
  assert.equal(page.focused(), byClass(dialog, 'pharm-close'));
  assert.ok(page.classes.has('pharm-open'));
  assert.deepEqual(plain(page.entries), [null, {pharmacy: true}]);
  assert.match(read('style.css'), /\.pharm-body\{[^}]*overflow-wrap:anywhere/);
  assert.match(read('style.css'), /\.pharm\{[^}]*overflow:auto/);
});

for (const [way, act] of [
  ['the Close button, tapped twice', (page, dialog) => { const b = byClass(dialog, 'pharm-close'); b.emit('click'); b.emit('click'); }],
  ['Escape', (page, dialog) => { dialog.emit('keydown', {key: 'Escape', preventDefault() {}}); dialog.emit('cancel', {preventDefault() {}}); }],
  ['browser Back', page => page.run('history.back()')],
  ['the browser closing the dialog', (page, dialog) => dialog.close()]
]) test(`closing by ${way} removes the view, unlocks the page and gives focus back`, async () => {
  const page = env();
  page.run("window.addEventListener('popstate', removePharmacy)");
  page.run(`openPharmacy(${modelCode()})`);
  act(page, page.body.children[0]);
  await tick(); await tick();
  assert.equal(page.body.children.length, 0);
  assert.ok(!page.classes.has('pharm-open'));
  assert.deepEqual(page.entries, [null]);   // one step back only, so the page itself is not left
  assert.equal(page.focused(), page.byId['pharm-btn']);
});

async function drawn(files) {
  const page = env({files});
  for (let i = 0; i < 5; i++) await tick();
  return page;
}
const html = page => (page.byId.medicine || {}).innerHTML || '';

test('the page has the button under the advice, and the button opens the view once', async () => {
  const page = await drawn({'p/17.json': shardOf(), 'source.json': {generated_at: 'B1'}});
  assert.match(html(page), /id="pharm-btn"[^>]*>[\s\S]*?Show at the pharmacy/);
  assert.ok(html(page).indexOf('id="what-title"') < html(page).indexOf('id="pharm-btn"') && html(page).indexOf('id="pharm-btn"') < html(page).indexOf('id="impact-title"'));
  page.byId['pharm-btn'].emit('click');
  page.byId['pharm-btn'].emit('click');
  assert.equal(page.body.children.length, 1);
  assert.ok(texts(page.body.children[0]).includes('437717'));
});

test('no button when the package data is missing, from another build, without the package, or old', async () => {
  const source = {generated_at: 'B1'};
  const cases = {
    'not loaded': {'source.json': source},
    'another build': {'p/17.json': shardOf({generated_at: 'B0'}), 'source.json': source},
    'no such package': {'p/17.json': shardOf({events: []}), 'source.json': source},
    'old source file': {'p/17.json': shardOf({source_metadata: {shortages_last_modified: 'Sun, 01 Nov 2026 10:00:00 GMT'}}), 'source.json': source},
    'old check': {'p/17.json': shardOf({last_checked: '2026-01-01', snapshot_date: '2026-01-01'}), 'source.json': source}
  };
  for (const [name, files] of Object.entries(cases)) assert.doesNotMatch(html(await drawn(files)), /pharm-btn/, name);
});

// Words that would say or hint that a pharmacy has a package, or give advice. "saatavuushäiriö" is part of the name of Fimea's file.
const BANNED = {
  en: [/\bavailab/i, /\bin stock\b/i, /\bout of stock\b/i, /\bsuppl(y|ied|ies|ier)/i, /\bsafe/i, /\bsubstitut/i, /\breplace/i, /\bshould\b/i, /\bask\b/i],
  fi: [/varasto/i, /saatavilla/i, /saatavissa/i, /saatavuus(?!häiriö)/i, /toimit/i, /turvalli/i, /korvaa/i, /korvike/i, /vaihtokelpoi/i, /loppunut/i, /kannattaa/i, /kysy/i]
};
test('the new texts exist in both languages and have no banned word', () => {
  const page = env();
  const keys = lang => Object.keys(page.run(`copy.${lang}`)).filter(k => /^pharm[A-Z]/.test(k)).sort();
  assert.deepEqual(plain(keys('en')), plain(keys('fi')));
  assert.equal(keys('en').length, 6);
  for (const lang of ['en', 'fi']) for (const key of keys(lang)) {
    const value = page.run(`copy.${lang}.${key}`), text = typeof value === 'function' ? value('1 Dec 2026') : value;
    for (const word of BANNED[lang]) assert.doesNotMatch(text, word, `${lang} ${key}`);
  }
});
