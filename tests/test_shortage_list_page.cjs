// The shortage list page (docs/DESIGN.md): a labelled search field, native filters, one table in place of the cards, no decoration.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const read = name => fs.readFileSync('site/' + name, 'utf8');

const day = n => new Date(Date.parse(new Intl.DateTimeFormat('en-CA', {timeZone: 'Europe/Helsinki'}).format(new Date())) + n * 86400000).toISOString().slice(0, 10);
const notice = (vnr, extra = {}) => ({NordicArticleNumber: vnr, name: 'Testol ' + vnr, medicine: 'Testol', strength: '5 mg', form: 'tabletti', atc: 'N02BE01', Company: 'Firma Oy',
  pack_label: {en: '30 tablets', fi: '30 tablettia'}, Valid: 'K', UnavailableFrom: day(-10), EndingDate: day(30), removed_on: null,
  substitution_group: '0042', impact: 'substitute', other_packages_count: 3, ...extra});

async function listPage(events, {lang = 'en', search = '', removed = []} = {}) {
  const elements = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', value: '', hidden: true, open: false, dataset: {}, className: '', parentElement: {hidden: false}, addEventListener() {}, setAttribute() {}};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {add() {}, remove() {}}}, querySelector: () => ({}), querySelectorAll: () => []};
  const ctx = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, clearTimeout, matchMedia: () => ({matches: false}), document, navigator: {language: lang},
    localStorage: {getItem: () => lang, setItem() {}}, fetch: url => Promise.resolve({ok: true, json: () => Promise.resolve({events: url === 'removed.json' ? removed : events, snapshot_date: day(0)})}),
    location: {search, href: 'http://x/shortages.html'}, history: {replaceState() {}}});
  vm.runInContext(['i18n.js', 'lib.js', 'words.js', 'shortages.js'].map(read).join('\n'), ctx);
  await new Promise(resolve => setTimeout(resolve, 20));
  return get('list').innerHTML.replace(/\u00a0/g, ' ');
}
const rows = html => html.split('<tr class="row ').slice(1);

test('the list is one table with column heads, and each row keeps the facts and links of a package', async () => {
  for (const [lang, heads] of [['en', ['Medicine', 'Status', 'Reported start', 'Company’s estimated end', 'Impact']], ['fi', ['Lääke', 'Tila', 'Ilmoitettu alkamispäivä', 'Yrityksen arvioima päättymispäivä', 'Vaihtomahdollisuus']]]) {
    const html = await listPage([notice('111111'), notice('222222', {EndingDate: ''})], {lang});
    assert.equal(html.match(/<table class="short-table">/g).length, 1);
    assert.deepEqual([...html.matchAll(/<th scope="col">([^<]*)<\/th>/g)].map(m => m[1]), heads);
    assert.equal(rows(html).length, 2);
    const row = rows(html)[0];
    assert.match(row, /<th scope="row" class="cell-med"><a class="row-name" href="medicine\.html\?vnr=111111">Testol 111111<\/a>/);
    assert.match(row, /<span class="row-spec"><span>5 mg<\/span> <span>30 tablet/);
    assert.match(row, /<a class="row-group" href="group\.html\?g=0042">/);
    assert.match(row, lang === 'en' ? /Reported shortage[\s\S]*10 days ago[\s\S]*Interchangeable package found in the data \(3\)/ : /Ilmoitettu häiriö[\s\S]*10 päivää sitten[\s\S]*Vaihtokelpoinen pakkaus löytyy aineistosta \(3\)/);
    assert.match(rows(html)[1], lang === 'en' ? /Not known/ : /Ei tiedossa/);
    assert.doesNotMatch(html, /<svg|<article|pkg-icon/, 'no pictograms or cards');
    assert.doesNotMatch(html, /not stock information|ei ole varastotieto/, 'the note is not repeated in rows');
  }
});

test('an upcoming notice labels its date as expected at every width, and a late one says so', async () => {
  const html = await listPage([notice('111111', {Valid: 'E', UnavailableFrom: day(-2)}), notice('222222', {EndingDate: day(-1)}), notice('333333', {atc: 'QN02', impact: 'vet', substitution_group: ''})]);
  const [soon, late, vet] = ['111111', '222222', '333333'].map(v => rows(html).find(r => r.includes('vnr=' + v)));
  assert.match(soon, /Reported as upcoming[\s\S]*<span class="cell-k cell-keep">Expected start<\/span>[\s\S]*The reported start date has passed/);
  assert.match(late, /<span class="cell-k">Reported start<\/span>/);
  assert.match(late, /<small class="late">(The estimate date has passed|Still listed after the company’s estimate)<\/small>/);
  assert.doesNotMatch(vet, /row-group/);
});

test('a medicine without an interchangeable package opens to a table of its packages, without pictograms', async () => {
  const html = await listPage([notice('111111', {impact: 'no_alternative', other_packages_count: 0})], {search: '?impact=no_alternative'});
  assert.match(html, /<details class="crit-row"><summary><span class="crit-id"><h2 class="crit-name">Testol 5 mg<\/h2>/);
  assert.match(html, /<div class="crit-packages"><table class="short-table">/);
  assert.match(html, /No interchangeable package found in the data/);
  assert.doesNotMatch(html, /<svg/);
});

test('a grouped search at phone width keeps dates, their notes, the medicine group and the group link visible', async () => {
  const events = [notice('111111', {impact: 'no_alternative', other_packages_count: 0, EndingDate: day(-1)})];
  const grouped = await listPage(events, {search: '?q=testol&impact=no_alternative'});
  for (const part of ['class="row-kind"', 'class="row-group"', 'class="cell-date cell-start"', '<small>', '<small class="late">']) assert.ok(grouped.includes(part), part);
  // In the view by medicine the table sits inside an opened row, never directly in #list; in the plain list it is the direct child.
  assert.match(grouped, /^<details class="crit-row">/);
  assert.match(await listPage(events, {search: '?q=testol'}), /^<table class="short-table">/);
  // So every rule that hides one of these fields (or a part of one) must be limited to that direct child.
  const css = read('style.css').replace(/\/\*[\s\S]*?\*\//g, '');
  const hiding = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter(m => /display:\s*none/.test(m[2]))
    .map(m => m[1].trim()).filter(s => s.includes('"shortages"') && /\.(row-kind|row-group|cell-date|cell-v|late)\b/.test(s));
  assert.deepEqual(hiding, ['html[data-searching][data-page="shortages"] #list>.short-table :is(.row-kind,.row-group,.cell-date)']);
  assert.match(css, /html\[data-searching\]\[data-page="shortages"\] #copy-link\{display:none\}/);
});

// ---- the form of the package on every row, and its number when another package has the same name, strength, pack size and form (`form_names` of the notices, substances.follow_forms)
const DEPOT = ['depottabletti', 'Prolonged-release tablet'], FILM = ['tabletti, kalvopäällysteinen', 'Film-coated tablet'], SYRINGE = ['injektioneste, liuos, esitäytetty ruisku', 'Solution for injection in pre-filled syringe'];
const P100 = {en: '100 tablets', fi: '100 tablettia'};
const ALIKE = [notice('386574', {name: 'Ketipinor', strength: '200 mg', form: DEPOT[0], form_names: DEPOT, pack_label: P100}), notice('010168', {name: 'Atarax', strength: '25 mg', form: FILM[0], form_names: [...FILM, 1], pack_label: P100}),
  notice('507464', {name: 'Omlyclo', strength: '150 mg', form: SYRINGE[0], form_names: [...SYRINGE, 1], pack_label: {en: '1 ml', fi: '1 ml'}, Valid: 'E', UnavailableFrom: day(5)}), notice('067587', {name: 'Atarax', strength: '25 mg', form: FILM[0], form_names: [...FILM, 1], pack_label: P100})];
const SAID = {
  en: {'386574': 'Prolonged-release tablet', '010168': 'Film-coated tablet, VNR 010168', '507464': 'Solution for injection in pre-filled syringe, VNR 507464', '067587': 'Film-coated tablet, VNR 067587'},
  fi: {'386574': 'Depottabletti', '010168': 'Tabletti, kalvopäällysteinen, VNR 010168', '507464': 'Injektioneste, liuos, esitäytetty ruisku, VNR 507464', '067587': 'Tabletti, kalvopäällysteinen, VNR 067587'}};
const UNKNOWN = {en: 'Form not known', fi: 'Lääkemuoto ei tiedossa'};
const rowOf = (html, vnr) => rows(html).find(r => r.includes(`vnr=${vnr}"`));
// The words of the form line of a row, as they are read: without tags, soft hyphens and no-break spaces.
const formLine = row => { const m = row.match(/<(span|p) class="row-form">([\s\S]*?)<\/\1>(?=<(?:span class="row-kind"|a |\/th|ul ))/); return m && m[2].replace(/<[^>]*>/g, '').replace(/\u00ad/g, '').replace(/\u00a0/g, ' '); };

for (const lang of ['en', 'fi']) {
  test(`every row says the form of its package, and the number when another package looks the same (${lang})`, async () => {
    for (const search of ['', '?impact=substitute', '?sort=name']) {
      const html = await listPage(ALIKE, {lang, search});
      for (const [vnr, said] of Object.entries(SAID[lang])) assert.equal(formLine(rowOf(html, vnr)), said, vnr);
    }
    for (const [q, vnr] of [['ketipinor', '386574'], ['omlyclo', '507464']]) assert.equal(formLine(rowOf(await listPage(ALIKE, {lang, search: `?q=${q}`}), vnr)), SAID[lang][vnr]);
    // The packages inside a row of the view by medicine are rows too.
    const grouped = await listPage(ALIKE.map(e => ({...e, impact: 'no_alternative', other_packages_count: 0})), {lang, search: '?impact=no_alternative'});
    for (const [vnr, said] of Object.entries(SAID[lang])) assert.equal(formLine(rowOf(grouped, vnr)), said, vnr);
  });

  test(`a row says that a form is not known, never guesses one, and then has the number (${lang})`, async () => {
    const html = await listPage([notice('111111', {form: '', form_names: ['', '', 1]}), notice('222222', {form: 'depottabletti'}), notice('333333', {form: ''}), notice('444444', {form: 'x', form_names: 'x'})], {lang});
    assert.equal(formLine(rowOf(html, '111111')), `${UNKNOWN[lang]}, VNR 111111`);
    // Data of an earlier build have no names of the form: the row has the words of the notice, and the number, because nobody has looked for another such package.
    assert.equal(formLine(rowOf(html, '222222')), 'Depottabletti, VNR 222222');
    assert.equal(formLine(rowOf(html, '333333')), `${UNKNOWN[lang]}, VNR 333333`);
    assert.equal(formLine(rowOf(html, '444444')), 'X, VNR 444444');
  });

  test(`a form without an English name is marked as Finnish on a row of the English list only (${lang})`, async () => {
    const html = await listPage([notice('111111', {form: 'paikallisantiseptiliuos', form_names: ['paikallisantiseptiliuos', '']}), ALIKE[0]], {lang});
    assert.equal(formLine(rowOf(html, '111111')), 'Paikallisantiseptiliuos');
    assert.equal(/<span lang="fi">Paikallis/.test(rowOf(html, '111111').replace(/\u00ad/g, '')), lang === 'en');
    assert.doesNotMatch(rowOf(html, '386574'), /lang=/);
  });

  test(`an earlier package that a search shows says its form too (${lang})`, async () => {
    const gone = {...ALIKE[1], removed_on: day(-3), last_seen: day(-4)}, html = await listPage([notice('111111')], {lang, search: '?q=atarax', removed: [gone]});
    assert.match(html, /class="pkg pkg-past"/);
    assert.equal(formLine(html), SAID[lang]['010168']);
  });

  test(`the words of the form that a row shows find that row (${lang})`, async () => {
    const [film, depot, syringe, hard, gel] = lang === 'fi' ? ['tabletti, kalvopäällysteinen', 'depottabletti', 'Injektioneste, liuos, esitäytetty ruisku', 'Kapseli, kova', 'Geeli'] : ['Film-coated tablet', 'Prolonged-release tablet', 'Solution for injection in pre-filled syringe', 'Hard capsule', 'Gel'];
    const events = [...ALIKE, notice('111111', {name: 'Reagila', strength: '6 mg', form: 'kapseli, kova', form_names: ['kapseli, kova', 'Hard capsule']}), notice('222222', {name: 'Voltaren', strength: '10 mg/g', form: 'geeli', form_names: ['geeli', 'Gel'], pack_label: {en: '100 g', fi: '100 g'}})];
    const both = ['010168', '067587'], cases = [[`Atarax 25 mg ${film}`, both], [`ketipinor ${depot}`, ['386574']], ['Atarax Film-coated', both], ['atarax kalvopäällysteinen', both],
      // The short words of a form count beside a longer one of it, or as its whole name.
      [`Omlyclo ${syringe}`, ['507464']], [`Reagila ${hard}`, ['111111']], [`voltaren ${gel}`, ['222222']],
      // The number as the row writes it.
      ['VNR 010168', ['010168']], ['vnr010168', ['010168']], ['010168', ['010168']],
      // Another form, a short word alone, and the word for a form without a name find nothing.
      [`ketipinor ${film}`, []], [`atarax ${hard}`, []], ['atarax in', []], ['atarax kova', []], [hard, []], ['VNR 010169', []]];
    for (const [q, found] of cases) {
      const html = await listPage(events, {lang, search: `?q=${encodeURIComponent(q)}`});
      assert.deepEqual([...html.matchAll(/class="row-name" href="medicine\.html\?vnr=(\d+)"/g)].map(m => m[1]).sort(), found, q);
    }
  });

  test(`HTML in the form of a notice is text (${lang})`, async () => {
    const bad = '<img src=x onerror=alert(1)>', html = await listPage([notice('111111', {form: bad, form_names: [bad, bad]}), notice('222222', {form: bad})], {lang});
    assert.doesNotMatch(html, /<img/);
  });
}

test('the form stays on the rows of a search on a phone, and is as large as the other text of a row', () => {
  const css = read('style.css').replace(/\/\*[\s\S]*?\*\//g, ''), rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(m => [m[1].trim(), m[2]]);
  // No rule hides the line or gives it a size of its own: it has that of the table, as the strength and the pack size above it.
  assert.deepEqual(rules.filter(([selector, body]) => /\.row-form\b/.test(selector) && /display:\s*none|visibility|font(?:-size)?:/.test(body)), []);
  assert.ok(rules.some(([selector, body]) => /\.row-form\b/.test(selector) && /display:\s*block/.test(body)), 'the form has its own line');
});

test('the search field is labelled and rectangular, and the filters are native controls', () => {
  const code = "import sys;sys.path.insert(0,'scripts');from pages import shortages;sys.stdout.reconfigure(encoding='utf-8');print(shortages())";
  const html = execFileSync('python', ['-c', code], {encoding: 'utf8'});
  assert.match(html, /<label class="search-label" for="search" data-i18n="searchLabel">Search shortages<\/label>\s*<input id="search" type="search"/);
  assert.doesNotMatch(html, /searchrow|class="seg|sr-only|<svg/);
  assert.equal(html.match(/type="radio"/g).length, 8);
  assert.equal(html.match(/<select /g).length, 4);
});

test('the page has its own scoped styles, and they hold no banned style', () => {
  const css = read('style.css').replace(/\r/g, '');
  const from = css.indexOf('/* ---- Shortage list page'), to = css.indexOf('/* ---- Medicine page');
  assert.ok(from > 0 && to > from);
  const block = css.slice(from, to);
  for (const line of block.split('\n').filter(l => /\{/.test(l) && !l.startsWith('/*') && !l.trim().startsWith('@media'))) assert.match(line.trim(), /^html((\[data-searching\])?\[data-page="shortages"\]|:is\(\[data-page="shortages"\],\[data-page="professionals"\]\))/, line);   // the table rows are shared with the professional page
  const report = execFileSync('python', ['-c', "import sys;sys.path.insert(0,'scripts');import check_design as c;css=open('site/style.css',encoding='utf-8').read();print(len(c.violations(css[css.index('/* ---- Shortage list page'):css.index('/* ---- Medicine page')])))"], {encoding: 'utf8'});
  assert.equal(report.trim(), '0');
  // The old list styles are gone, not only overridden.
  assert.doesNotMatch(css, /\.filter-grid\{[^}]*mint|\.seg span|\.crit-row\{[^}]*border-left/);
});
