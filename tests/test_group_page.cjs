const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const ctx = vm.createContext({Intl, Date, URLSearchParams});
vm.runInContext(read('i18n.js') + '\n' + read('lib.js') + '\n' + read('group.js'), ctx);
const run = code => vm.runInContext(code, ctx);

// Words the new texts of the group page must never use: they would say or suggest that a pharmacy has a package.
const BANNED_EN = [/\bavailab/i, /\bin stock\b/i, /\bout of stock\b/i, /\bsuppl(y|ied|ies|ier)/i, /shortage-free/i, /\bsafe/i, /\bfragile/i, /\brisk/i, /\bsubstitut/i];
const BANNED_FI = [/varastossa/i, /varasto(?!tarkistus)/i, /saatavilla/i, /saatavissa/i, /saatavuus(?!häiriö)/i, /toimitu/i, /toimitta/i, /toimitettavissa/i, /turvallinen/i, /turvallis/i, /turvaton/i, /korvaava/i, /korvike/i, /riski/i, /hauras/i, /loppunut/i];
const STOCK_EN = 'This is not a stock check. Ask your pharmacy.';
const STOCK_FI = 'Sivu ei näytä apteekkien varastotietoja. Kysy apteekista.';
// Every text of the group page, for the numbers that change its words (and a company name).
function groupTexts(lang) {
  const t = run(`copy.${lang}`), out = [];
  run(`language='${lang}'`);
  for (const key of Object.keys(t).filter(k => /^grp[A-Z]/.test(k) || k === 'title_group' || k === 'desc_group')) {
    const v = t[key];
    if (typeof v === 'string') { out.push([key, v]); continue; }
    const args = {grpSummary: [[0, 0, 0, '25 Nov 2026', '24 Nov 2026'], [1, 1, 1, '25 Nov 2026', ''], [7, 0, 0, '25 Nov 2026', '24 Nov 2026'], [2, 5, 3, '25 Nov 2026', '24 Nov 2026']], grpUnknown: [['25 Nov 2026']], grpCode: [['0733']], grpAltMany: [[2], [29]], grpAllFrom: [['Glenmark Pharmaceuticals Nordic AB']], grpCoverage: [['25 Nov 2026', '25 Nov 2026']]}[key];
    assert.ok(args, `${lang} ${key}: add sample arguments`);
    for (const a of args) out.push([key, v(...a)]);
  }
  return out;
}

test('the group page has the same text keys in English and Finnish, and the fixed lines say what they must', () => {
  const keys = lang => Object.keys(run(`copy.${lang}`)).filter(k => /^grp[A-Z]/.test(k) || /_group$/.test(k)).sort();
  assert.deepEqual(keys('en'), keys('fi'));
  assert.ok(keys('en').length >= 14);
  assert.equal(run('copy.en.grpStock'), STOCK_EN);
  assert.equal(run('copy.fi.grpStock'), STOCK_FI);
  assert.equal(run('copy.en.grpAlt0'), 'No other interchangeable package found in the data.');
  assert.equal(run('copy.en.grpAlt1'), 'Narrow group. 1 other interchangeable package found in the data.');
  assert.equal(run('copy.fi.grpAlt1'), 'Suppea ryhmä. Aineistosta löytyy yksi muu vaihtokelpoinen pakkaus.');
  assert.equal(run('copy.en.grpOnList'), 'On Fimea’s shortage list');
  assert.equal(run('copy.en.grpOffList'), 'Not on Fimea’s shortage list');
  assert.equal(run('copy.en.grpUnknown')('25 Nov 2026'), 'Fimea’s shortage list of 25 Nov 2026 has no package of this group. This does not show if the pharmacy has it.');
  assert.equal(run('copy.en.grpInvalid'), 'This link does not hold a valid group code. Check the link, or search the shortage list.');
  assert.equal(run('copy.en.grpCoverage')('25 Nov 2026', '24 Nov 2026'), 'Fimea shortage list of 25 Nov 2026. Register of 24 Nov 2026.');
  // No word that makes a dated list read as today's: "Today only", "now".
  for (const lang of ['en', 'fi']) for (const [key, v] of groupTexts(lang)) assert.doesNotMatch(v, /today only|now|vain tämä päivä|nyt/i, `${lang} ${key}: ${v}`);
});

test('no new English or Finnish text of the group page uses a word that says or hints that a pharmacy has a package', () => {
  for (const [lang, banned, stock] of [['en', BANNED_EN, STOCK_EN], ['fi', BANNED_FI, STOCK_FI]]) {
    const texts = groupTexts(lang);
    assert.ok(texts.length > 15);
    for (const [key, text] of texts) {
      // The one sentence that names stock is the fixed line; "stock" is allowed nowhere else.
      const rest = text.split(stock).join('').replace(/ \| (Saatavuustutka|Shortage Radar)$/, '');  // the site's name is not new text
      for (const word of banned) assert.doesNotMatch(rest, word, `${lang} ${key}: ${text}`);
      if (lang === 'en') assert.doesNotMatch(rest, /\bstock\b/i, `${lang} ${key}: ${text}`);
      if (lang === 'fi') assert.doesNotMatch(rest, /varasto/i, `${lang} ${key}: ${text}`);
    }
  }
});

test('the banned word lists catch what they are meant to catch', () => {
  for (const w of ['available', 'Availability', 'in stock', 'out of stock', 'supply', 'supplied', 'shortage-free', 'safe', 'fragile', 'substitute', 'risky']) assert.ok(BANNED_EN.some(r => r.test(w)), w);
  for (const w of ['varastossa', 'saatavilla', 'toimitus', 'turvallinen', 'korvaava', 'saatavuus', 'varasto']) assert.ok(BANNED_FI.some(r => r.test(w)), w);
  // The site's own word for a shortage and the fixed line are fine.
  assert.ok(!BANNED_FI.some(r => r.test('saatavuushäiriölistalla')) && !BANNED_FI.some(r => r.test('varastotarkistus')));
});

// The rendered page, from a group of the build's data shape.
const pack = (vnr, name, listed, extra = {}) => Object.assign({vnr, name, strength: '20 mg', pack_label: {en: '30 capsules', fi: '30 kapselia'}, company: 'Firma Oy', listed, alt: !listed, link: listed ? vnr : ''}, extra);
const GROUP = (alternatives, companies, packages) => ({heading: {substance: 'Isotretinoin', strength: '20 mg', form: 'kapseli, pehmeä'}, counts: {listed: packages.filter(p => p.listed).length, alternatives, companies: companies.length}, alt_companies: companies, packages});
const META = {snapshot_date: '2026-11-25', source_metadata: {register_date: '2026-11-24'}};
function page(group, lang = 'en', g = '0733') {
  const root = {innerHTML: ''};
  ctx.document = {title: '', getElementById: () => root};
  run(`language='${lang}'; code='${g}'; ready=true; shard=${JSON.stringify(Object.assign({v: 1, groups: group ? {[g]: group} : {}}, META))}`);
  run('render()');
  return {html: root.innerHTML, title: ctx.document.title};
}
const nb = html => html.replace(/ /g, ' ');
const text = html => nb(html).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

test('a group whose only other packages have records that disagree says that it is not known, with no number', () => {
  const group = GROUP(null, [], [pack('100001', 'Alfa', true)]);
  for (const lang of ['en', 'fi']) {
    const {html} = page(group, lang);
    assert.ok(html.includes(run(`copy.${lang}.grpAltUnknown`)), lang);
    assert.doesNotMatch(html, lang === 'fi' ? /Aineistosta (ei löydy|löytyy)/ : /found in the data/, lang);
    assert.doesNotMatch(html, /null|NaN|undefined/, lang);
  }
});

test('0 alternatives, exactly 1, many, and all from one company each get their own label', () => {
  const zero = page(GROUP(0, [], [pack('1', 'A', true), pack('2', 'A', true)])).html;
  assert.match(text(zero), /No other interchangeable package found in the data\./);
  assert.doesNotMatch(zero, /All from/);
  const one = page(GROUP(1, ['Teva B.V.'], [pack('1', 'A', true), pack('2', 'B', false)])).html;
  assert.match(text(one), /Narrow group\. 1 other interchangeable package found in the data\./);
  assert.doesNotMatch(text(one), /1 other package listed/);
  assert.match(text(one), /All from Teva B\.V\./);
  const many = page(GROUP(4, ['Glenmark', 'Orion'], [pack('1', 'A', true), pack('2', 'B', false), pack('3', 'B', false), pack('4', 'B', false), pack('5', 'B', false)])).html;
  // Two or more: the count is said once, in the summary (checked below).
  assert.equal((text(many).match(/other interchangeable packages found in the data/g) || []).length, 1);
  assert.doesNotMatch(many, /All from|grp-alt/);
  const same = page(GROUP(4, ['Glenmark'], [pack('1', 'A', true), pack('2', 'B', false)])).html;
  assert.match(text(same), /All from Glenmark/);
  assert.match(text(many), /On Fimea’s shortage list of 25 Nov 2026: 1 package of this group\. 4 other interchangeable packages found in the data \(register of 24 Nov 2026\), from 2 companies\./);
  assert.doesNotMatch(text(many), /on the market/);
  assert.equal(run('copy.en.grpSummary')(2, 0, 0, '25 Nov 2026', '24 Nov 2026'), 'On Fimea’s shortage list of 25 Nov 2026: 2 packages of this group. 0 other interchangeable packages found in the data (register of 24 Nov 2026).');
  assert.equal(run('copy.fi.grpSummary')(2, 5, 3, '25.11.2026', '24.11.2026'), 'Fimean 25.11.2026 päivätyllä saatavuushäiriölistalla: ryhmästä 2 pakkausta. Aineistosta löytyy 5 muuta vaihtokelpoista pakkausta (rekisteri 24.11.2026), 3 yritykseltä.');
});

test('rows: name, strength, pack, company, VNR, a plain mark, listed first; only a package with a page links to it', () => {
  const html = nb(page(GROUP(1, ['Teva'], [pack('034370', 'Isotretinoin Orifarm', true), pack('048600', 'Other', false)])).html);
  const rows = html.split('<li class="grp-row').slice(1);
  assert.equal(rows.length, 2);
  assert.match(rows[0], /On Fimea’s shortage list/);
  assert.match(rows[0], /Isotretinoin Orifarm 20 mg/);
  assert.match(rows[0], /30 capsules/);
  assert.match(rows[0], /Firma Oy/);
  assert.match(rows[0], /^[^<]*<a class="grp-open" href="medicine\.html\?vnr=034370">[\s\S]*<\/a><\/li>/, 'the whole row is the link');
  assert.match(rows[0], /034370<\/p>/);
  assert.match(rows[1], /Not on Fimea’s shortage list/);
  // A package without a page: no link to a page, only its link to Apteekki.fi.
  assert.doesNotMatch(rows[1], /grp-open|href="medicine/);
  assert.deepEqual(rows[1].match(/href="[^"]*"/g), ['href="https://www.apteekki.fi/laakehaku.html?ehto=048600"']);
  assert.match(rows[1], /048600/);
});

test('the page has one h1 then h2 only, the code is small text, the stock line is said once, and no row needs a wide table', () => {
  const shot = page(GROUP(0, [], [pack('1', 'A', true)])), html = nb(shot.html), title = nb(shot.title);
  assert.equal((html.match(/<h1/g) || []).length, 1);
  assert.equal((html.match(/<h2/g) || []).length, 1);
  assert.doesNotMatch(html, /<h[3-6]|<table/);
  assert.match(html, /<h1 class="grp-title">Isotretinoin 20 mg, capsule<\/h1><p class="grp-code">Group 0733<\/p>/);
  assert.match(text(html), /This is not a stock check\. Ask your pharmacy\./);
  assert.match(text(html), /Fimea shortage list of 25 Nov 2026\. Register of 24 Nov 2026\./);
  // The stock line is at the top, right after the summary, and only there.
  assert.ok(html.indexOf('grp-summary') < html.indexOf('grp-stock-top') && html.indexOf('grp-stock-top') < html.indexOf('grp-alt'));
  assert.equal((html.match(/Ask your pharmacy/g) || []).length, 1);
  assert.equal(title, 'Isotretinoin 20 mg, capsule | Shortage Radar');
  const fi = page(GROUP(0, [], [pack('1', 'A', true)]), 'fi');
  assert.match(text(fi.html), /Ryhmä 0733/);
  assert.match(text(fi.html), /Sivu ei näytä apteekkien varastotietoja\. Kysy apteekista\./);
  assert.match(text(fi.html), /Fimean saatavuushäiriölista 25\.11\.2026\. Rekisteri 24\.11\.2026\./);
});

test('a long group shows every listed package and the first others, the rest opens on request', () => {
  const packages = [pack('1', 'A', true), pack('2', 'A', true)].concat(Array.from({length: 24}, (_, i) => pack(String(100 + i), 'B', false)));
  const html = page(GROUP(24, ['X', 'Y'], packages)).html;
  assert.equal((html.match(/<li class="grp-row/g) || []).length, 26);
  const [shown, rest] = html.split('<details');
  assert.equal((shown.match(/<li class="grp-row/g) || []).length, 2 + 8);
  assert.match(rest, /Show all 26/);
});

test('a well-formed code that is not in the data gets a dated answer; an invalid address gets a check-the-link message and no shortage claim', () => {
  const absent = page(null, 'en', '9999').html;
  assert.match(text(absent), /Fimea’s shortage list of 25 Nov 2026 has no package of this group\. This does not show if the pharmacy has it\./);
  assert.match(absent, /<h1 class="grp-title">Group 9999<\/h1>/);
  assert.match(text(page(null, 'fi', '9999').html), /Fimean 25\.11\.2026 päivätyllä saatavuushäiriölistalla ei ole yhtään tämän ryhmän pakkausta\./);
  const long = '0052' + '1'.repeat(500);
  for (const g of ['abc', '', long, '<script>alert(1)</script>', '00 52', '052']) {
    for (const lang of ['en', 'fi']) {
      const html = page(null, lang, g).html;
      assert.doesNotMatch(text(html), /no package of this group|ei ole yhtään|is listed/i, `${lang} ${g}`);
      assert.match(text(html), lang === 'en' ? /Check the link, or search the shortage list\./ : /Tarkista linkki tai hae saatavuushäiriölistalta\./);
      assert.doesNotMatch(html, /grp-row|grp-alt|Narrow group|other interchangeable|<script>/);
      assert.equal((html.match(/<h1/g) || []).length, 1);
    }
  }
  // The address is read as typed: an empty value, a long one and script characters are not group codes.
  for (const [search, valid] of [['?g=', false], ['?g=0052' + '1'.repeat(500), false], ['?g=%3Cscript%3E', false], ['?g=0052', true], ['', false]]) assert.equal(run(`validCode(codeFromSearch(${JSON.stringify(search)}))`), valid, search);
});

// The loading flow, with the requests (the group's file, and source.json with the build that it must be of) answered by a script.
const FOUND = GROUP(1, ['Teva'], [pack('1', 'A', true), pack('2', 'B', false)]);
const SHARD = groups => Object.assign({v: 1, groups}, META);
function flow({shardAnswer, sourceAnswer = 'fail', lang = 'en', g = '0733', during}) {
  const root = {innerHTML: 'LOADING'}, pending = {};
  ctx.document = {title: '', getElementById: () => root};
  ctx.fetch = url => new Promise((resolve, reject) => { pending[url] = {resolve, reject}; });
  run(`language='${lang}'; code='${g}'; ready=false; mixed=false; shard=null; sourcePromise=null; renderChrome = () => {}`);
  run('loadGroup()');
  const answer = (url, a) => { if (a === 'fail') pending[url].resolve({ok: false}); else if (a === 'syntax') pending[url].resolve({ok: true, json: () => Promise.reject(new SyntaxError('x'))}); else pending[url].resolve({ok: true, json: () => Promise.resolve(a)}); };
  const settle = () => new Promise(r => setTimeout(r, 5));
  return {root, pending, answer, settle, async run() {
    if (during) await during(root);                    // the request is still pending
    const ok = g.length === 4 && /^[0-9]+$/.test(g);
    if (ok) answer('source.json', sourceAnswer);
    answer(ok ? `g/${g.slice(-2)}.json` : 'source.json', shardAnswer);
    await settle();
    return text(root.innerHTML);
  }};
}
const ABSENT_EN = /has no package of this group/, WITHHELD_EN = /We cannot show this group page now\./;

test('nothing is rendered until the files have arrived; a language switch meanwhile shows no result', async () => {
  const seen = [];
  const f = flow({shardAnswer: SHARD({'0733': FOUND}), during: async root => { seen.push(root.innerHTML); run("language='fi'; render()"); seen.push(root.innerHTML); run("language='en'"); }});
  assert.match(await f.run(), /1 package of this group/);
  assert.deepEqual(seen, ['LOADING', 'LOADING']);
  assert.deepEqual(Object.keys(f.pending), ['g/33.json', 'source.json']);
});

test('a usable file: a found group shows its rows, a withheld entry the neutral message, a code that is not in it the dated absence answer', async () => {
  assert.match(await flow({shardAnswer: SHARD({'0733': FOUND})}).run(), /On Fimea’s shortage list of 25 Nov 2026: 1 package of this group/);
  const withheld = await flow({shardAnswer: SHARD({'0733': {withheld: 'count'}})}).run();
  assert.match(withheld, WITHHELD_EN);
  assert.doesNotMatch(withheld, ABSENT_EN);
  assert.doesNotMatch(withheld, /Isotretinoin|VNR/);       // a withheld group has no rows
  assert.match(await flow({shardAnswer: SHARD({'0733': {withheld: 'count'}}), lang: 'fi'}).run(), /Tätä ryhmäsivua ei voi nyt näyttää\./);
  assert.match(await flow({shardAnswer: SHARD({'1033': FOUND})}).run(), ABSENT_EN);      // another group of the same file
  assert.match(await flow({shardAnswer: SHARD({'0001': FOUND})}).run(), WITHHELD_EN);      // a group of another file: the file is unusable
  assert.match(await flow({shardAnswer: SHARD({})}).run(), ABSENT_EN);
});

test('a missing, unreadable or wrongly shaped file gives the neutral message, never an absence claim', async () => {
  const bad = ['fail', 'syntax', {}, [], null, 'x', 7, {v: 1, snapshot_date: '2026-11-25'}, {v: 2, snapshot_date: '2026-11-25', groups: {}}, {v: 1, groups: {}}, {v: 1, snapshot_date: 5, groups: {}},
    {v: 1, snapshot_date: '2026-11-25', groups: []}, {v: 1, snapshot_date: '2026-11-25', groups: null}, SHARD({'0733': 5}), SHARD({'0733': {withheld: 5}}), SHARD({'0733': {withheld: 'a', extra: 1}}),
    SHARD({'0733': {heading: {}, counts: {}, alt_companies: [], packages: 'x'}}), SHARD({'0733': {}}), SHARD({'0733': FOUND, '0001': 'x'})];
  for (const answer of bad) {
    const out = await flow({shardAnswer: answer}).run();
    assert.match(out, WITHHELD_EN, JSON.stringify(answer));
    assert.doesNotMatch(out, ABSENT_EN, JSON.stringify(answer));
    assert.doesNotMatch(out, /Isotretinoin/, JSON.stringify(answer));
  }
});

test('malformed page shapes are unreadable: neutral message, no absence claim, no guessed row status', async () => {
  const entry = () => JSON.parse(JSON.stringify(FOUND));
  const without = (o, k) => { const c = JSON.parse(JSON.stringify(o)); delete c[k]; return c; };
  const cases = [
    ['unrelated 0101 entry with empty fields under g/01.json for 0001', '0001', SHARD({'0101': {heading: {}, counts: {}, alt_companies: [], packages: []}})],
    ['only entry keyed 0002 in g/01.json', '0001', SHARD({'0002': entry()})],
    ['extra field on a page', '0733', SHARD({'0733': Object.assign(entry(), {extra: 1})})],
    ['extra field on a row', '0733', SHARD({'0733': Object.assign(entry(), {packages: entry().packages.map(p => Object.assign(p, {extra: 1}))})})],
    ['row missing the listed flag', '0733', SHARD({'0733': Object.assign(entry(), {packages: entry().packages.map(p => without(p, 'listed'))})})],
    ['row missing alt', '0733', SHARD({'0733': Object.assign(entry(), {packages: entry().packages.map(p => without(p, 'alt'))})})],
    ['row with a text flag', '0733', SHARD({'0733': Object.assign(entry(), {packages: entry().packages.map(p => Object.assign(p, {listed: 'yes'}))})})],
    ['row missing link', '0733', SHARD({'0733': Object.assign(entry(), {packages: entry().packages.map(p => without(p, 'link'))})})],
    ['page missing heading', '0733', SHARD({'0733': without(entry(), 'heading')})],
    ['counts not numbers', '0733', SHARD({'0733': Object.assign(entry(), {counts: {listed: '1', alternatives: 1, companies: 1}})})],
    ['not-a-date', '0733', Object.assign(SHARD({'0733': entry()}), {snapshot_date: 'not-a-date'})],
    ['impossible date', '0733', Object.assign(SHARD({'0733': entry()}), {snapshot_date: '2026-13-45'})],
    ['empty withheld reason', '0733', SHARD({'0733': {withheld: ''}})],
  ];
  for (const [name, g, answer] of cases) {
    const out = await flow({shardAnswer: answer, g}).run();
    assert.match(out, WITHHELD_EN, name);
    assert.doesNotMatch(out, ABSENT_EN, name);
    assert.doesNotMatch(out, /Not on Fimea’s shortage list|On Fimea’s shortage list of/, name);
  }
  // A well-formed shard that lacks the code keeps the dated absence answer, also with other groups of the same file.
  assert.match(await flow({shardAnswer: SHARD({'0101': entry()}), g: '0001'}).run(), ABSENT_EN);
  assert.match(await flow({shardAnswer: SHARD({'0733': {withheld: 'count'}}), g: '0733'}).run(), WITHHELD_EN);
});

test('an invalid address, including non-ASCII digits, still gets the check-the-link message from the small source file', async () => {
  for (const g of ['abc', '', '٠٠٣٣', '０７３３', '07 3']) {
    const f = flow({g, shardAnswer: SHARD({})});
    const out = await f.run();
    assert.match(out, /Check the link, or search the shortage list\./, g);
    assert.deepEqual(Object.keys(f.pending), ['source.json'], g);
  }
  // A source file without its date is no file: the page says that it did not load, like without the file.
  for (const answer of [{}, [], {source_metadata: {}}]) {
    const f = flow({g: 'abc', shardAnswer: answer}), parts = {'load-error': {hidden: true}, loading: {hidden: false}};
    ctx.document.getElementById = id => parts[id] || f.root;
    assert.equal(await f.run(), 'LOADING', JSON.stringify(answer));
    assert.deepEqual([parts['load-error'].hidden, parts.loading.hidden], [false, true], JSON.stringify(answer));
  }
  assert.equal(run("validCode('0733')"), true);
  assert.equal(run("validCode('٠٠٣٣')"), false);
});

test('every text the rendered page shows passes the banned-word check in both languages', () => {
  const packages = [pack('1', 'A', true), pack('2', 'B', false)];
  for (const [lang, banned, stock] of [['en', BANNED_EN, STOCK_EN], ['fi', BANNED_FI, STOCK_FI]]) {
    for (const group of [GROUP(0, [], packages), GROUP(1, ['Teva'], packages), GROUP(5, ['A', 'B'], packages), null]) {
      const shown = text(page(group, lang).html).split(stock).join('').replace(/Not medical advice\./, '');
      for (const word of banned) assert.doesNotMatch(shown, word, `${lang}: ${shown}`);
    }
  }
});

test('the medicine page and the shortage list link to the group page, and the page is not in the main menu', () => {
  run("language='en'");
  const card = run('pkgCard')({NordicArticleNumber: '034370', name: 'X', UnavailableFrom: '2026-11-01', substitution_group: '0733', impact: 'no_alternative', form: 'kapseli', atc: 'D10'}, Date.UTC(2026, 10, 25), 3, true, true);
  assert.match(card, /<a href="group\.html\?g=0733">Packages of this group<\/a>/);
  assert.doesNotMatch(run('pkgCard')({NordicArticleNumber: '034370', name: 'X', UnavailableFrom: '2026-11-01', substitution_group: '0733', impact: 'no_alternative', form: 'kapseli', atc: 'D10'}, Date.UTC(2026, 10, 25)), /group\.html/);
  assert.doesNotMatch(run('pkgCard')({NordicArticleNumber: '1', name: 'X', UnavailableFrom: '2026-11-01', substitution_group: '', form: 'kapseli', atc: 'D10'}, Date.UTC(2026, 10, 25), 3, true, true), /group\.html/);
  assert.doesNotMatch(run('pkgCard')({NordicArticleNumber: '1', name: 'X', UnavailableFrom: '2026-11-01', substitution_group: '0733', form: 'injektio', atc: 'QJ01'}, Date.UTC(2026, 10, 25), 3, true, true), /group\.html/);
  assert.match(read('medicine.js'), /group\.html\?g=\$\{encodeURIComponent\(code\)\}/);
  const pages = JSON.parse(execFileSync('python', ['-c', "import json,sys;sys.path.insert(0,'scripts');from pages import render_pages;print(json.dumps(render_pages(749)))"], {encoding: 'utf8'}));
  const nav = pages['group.html'].match(/<nav class="nav"[\s\S]*?<\/nav>/)[0];
  assert.equal((nav.match(/<a /g) || []).length, 6);
  assert.doesNotMatch(nav, /group\.html/);
  assert.match(pages['group.html'], /<script src="assets\/group\.[0-9a-f]{10}\.js" defer><\/script>/);
  assert.doesNotMatch(pages['index.html'] + pages['shortages.html'], /href="group\.html/);
});
