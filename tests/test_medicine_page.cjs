// The medicine page: the order of its parts, the one-line summary of the alternatives for each pack-size answer, the table split by pack size,
// the market line and the folded texts. The last test reads the built data and is skipped when it is not there.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');

function env(lang) {
  const elements = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', hidden: true, dataset: {}, addEventListener() {}, setAttribute() {}};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {remove() {}}}, querySelector: () => null, querySelectorAll: () => []};
  const ctx = vm.createContext({Intl, Date, URLSearchParams, matchMedia: () => ({matches: false}), document, navigator: {language: 'en'}, localStorage: {getItem: () => null, setItem() {}}, fetch: () => new Promise(() => {}), location: {search: ''}});
  vm.runInContext(['i18n.js', 'lib.js', 'medicine.js'].map(read).join('\n') + `\nlanguage='${lang}';`, ctx);
  return [ctx, get];
}
const run = (ctx, code) => vm.runInContext(code, ctx);
const text = html => html.replace(/<[^>]+>/g, ' ').replace(/[  ]/g, ' ').replace(/\s+/g, ' ');
// Counted from the Helsinki calendar day, as the page counts (todayUTC in site/lib.js): the UTC day differs for two or three hours each night.
const day = n => new Date(Date.parse(new Intl.DateTimeFormat('en-CA', {timeZone: 'Europe/Helsinki'}).format(new Date())) + n * 86400000).toISOString().slice(0, 10);

const EVENT = {NordicArticleNumber: '011111', name: 'Testol', strength: '5 mg', form: 'tabletti', atc: 'N02BE01', Company: 'Firma Oy', substitution_group: '0042', impact: 'substitute',
  Valid: 'K', UnavailableFrom: day(-10), EndingDate: day(30), first_seen: '2026-01-02', last_seen: '2026-11-30', removed_on: null, spans: [], gaps: [],
  other_packages_count: 2, alternative_pack_size: 'same_size', same_size_alternatives: 1, other_size_alternatives: 1, same_size_holders: 1,
  end_changes: [{date: day(10), seen: '2026-01-02'}, {date: day(30), seen: '2026-02-02'}]};
const item = (vnr, name, extra = {}) => ({vnr, name, strength: '5 mg', pack_label: {en: '30 tablets', fi: '30 tablettia'}, company: name + ' Oy', ...extra});
const GROUPS = {'0042': {available: [item('022222', 'Otherol'), item('033333', 'Bigol')], short: [item('044444', 'Shortol', {listed: true})]}};
const CLASSES = {'022222': 'same', '033333': 'other', '044444': 'same'};

function page(lang, event = EVENT, groups = GROUPS, shard = {}) {
  const [ctx, get] = env(lang);
  ctx.data = {events: [event], groups, snapshot_date: '2026-11-30', generated_at: 'x', market: {'011111': 'yes'}, pack_sizes: {'011111': CLASSES},
    source_metadata: {register_date: '2026-11-29', kanta: {used: true, version: '2026.024', valid_from: '2026-12-01', valid_to: '2026-12-14'}}, ...shard};
  run(ctx, `vnr='${event.NordicArticleNumber}'; shard=data; render()`);
  return get('medicine').innerHTML;
}
const panel = html => html.match(/<section class="panel impact-panel"[\s\S]*?<\/section>/)[0];
const summary = html => text(panel(html).match(/<p class="impact [\s\S]*?<\/p>/)[0]).trim();
// The panel's text before anything folded.
const sections = html => panel(html).split('<h3>').slice(1).map(part => ({title: part.split('</h3>')[0], rows: [...part.split('<p class="alt-stock">')[0].matchAll(/<td role="cell" class="alt-pack"><strong>([^<]*)</g)].map(m => m[1].replace(/ /g, ' '))}));

test('the parts come in order: package and key facts, alternatives, timeline, services, actions, advice, history, details', () => {
  for (const lang of ['en', 'fi']) {
    const html = page(lang);
    const marks = ['class="status-line"', 'class="market-line"', 'class="top-dates"', 'id="impact-title"', 'id="tl-title"', 'class="vnr-links"', 'class="panel actions"', 'id="what-title"', 'id="history-slot"', 'class="panel det"', 'class="source-note"'];
    const at = marks.map(m => html.indexOf(m));
    assert.ok(at.every(x => x > 0), `${lang}: ${at}`);
    assert.deepEqual(at.slice().sort((a, b) => a - b), at, lang);
    assert.doesNotMatch(html, /<details[^>]* open/);
  }
});

test('the key facts show the reported start, the company estimate, the VNR and the ATC code in the top card', () => {
  const top = page('fi').match(/<dl class="top-dates">[\s\S]*?<\/dl>/)[0];
  assert.deepEqual([...top.matchAll(/<dt>([^<]*)<\/dt>/g)].map(m => m[1]), ['Ilmoitettu alkamispäivä', 'Yrityksen arvioima päättyminen', 'VNR', 'ATC']);
  assert.match(top, /<div class="fact-code"><dt>VNR<\/dt><dd>011111<\/dd><\/div><div class="fact-code"><dt>ATC<\/dt><dd>N02BE01<\/dd><\/div>/);
});

test('the market line says what the register marks, dated, and the page says once that it does not show stock', () => {
  const line = (lang, state) => text(page(lang, EVENT, GROUPS, {market: state ? {'011111': state} : {}}).match(/<p class="market-line">[\s\S]*?<\/p>/)[0]).trim();
  assert.equal(line('fi', 'yes'), 'Perusrekisteri 29.11.2026: merkitty kaupan olevaksi.');
  // One sentence for the whole page, in the status box, whatever the register says and also when there is no table.
  for (const [lang, sentence] of [['fi', 'Sivu ei näytä apteekkien varastotietoja.'], ['en', 'This page does not show pharmacy stock.']]) {
    for (const event of [EVENT, {...EVENT, removed_on: '2026-12-01'}, {...EVENT, atc: 'QN02BE01', impact: 'vet'}]) {
      for (const state of ['yes', 'no', '']) {
        const html = page(lang, event, GROUPS, {market: state ? {'011111': state} : {}});
        assert.equal(html.split(sentence).length - 1, 1, `${lang} ${state}`);
        assert.ok(html.indexOf('class="status-box"') < html.indexOf(sentence) && html.indexOf(sentence) < html.indexOf('class="top-dates"'), 'in the status box');
        assert.doesNotMatch(text(html), /ei ole varastotieto\.|This is not stock information/);
      }
    }
  }
  assert.equal(line('fi', 'no'), 'Perusrekisteri 29.11.2026: ei merkitty kaupan olevaksi.');
  assert.equal(line('fi', ''), 'Perusrekisteri 29.11.2026: aineisto ei kerro, onko pakkaus kaupan.');
  assert.equal(line('en', 'yes'), 'Register of 29 Nov 2026: marked as on the market.');
  assert.equal(line('en', ''), 'Register of 29 Nov 2026: the data does not tell whether the package is on the market.');
});

const ANSWERS = [
  ['same', {}, GROUPS, 'Sama pakkauskoko: 1 pakkaus ilman ilmoitettua häiriötä (1 myyntiluvan haltija). Muita kokoja: 1. Kysy apteekista.', 'Same pack size: 1 package with no reported shortage (1 licence holder). Other sizes: 1. Ask your pharmacy.'],
  ['same, a code missing', {other_packages_count: 3}, GROUPS, 'Sama pakkauskoko: ainakin 1 pakkaus ilman ilmoitettua häiriötä (1 myyntiluvan haltija). Muita kokoja: 1. Kysy apteekista.', 'Same pack size: at least 1 package with no reported shortage (1 licence holder). Other sizes: 1. Ask your pharmacy.'],
  ['other only', {alternative_pack_size: 'other_size_only', same_size_alternatives: 0, other_size_alternatives: 2, same_size_holders: 0}, GROUPS,
    'Vain muita pakkauskokoja: 2 pakkausta ilman ilmoitettua häiriötä. Kysy apteekista.', 'Only other pack sizes: 2 packages with no reported shortage. Ask your pharmacy.'],
  ['unknown', {alternative_pack_size: 'unknown', same_size_alternatives: null, other_size_alternatives: null, same_size_holders: null}, GROUPS,
    'Aineisto ei kerro, mitkä pakkaukset ovat samaa kokoa. Vaihtokelpoisia pakkauksia ilman ilmoitettua häiriötä: 2. Kysy apteekista.', 'The data does not tell which packages are the same size. Interchangeable packages with no reported shortage: 2. Ask your pharmacy.'],
  ['unknown, no group', {alternative_pack_size: 'unknown', impact: 'nogroup', substitution_group: '', other_packages_count: 0}, {},
    'Aineisto ei kerro vaihtokelpoista pakkausta: tällä pakkauksella ei ole vaihtokelpoisuusryhmää. Kysy apteekista.', 'The data does not tell of an interchangeable package: this package has no substitution group. Ask your pharmacy.'],
  ['none, no other package on the market', {alternative_pack_size: 'none', impact: 'no_alternative', other_packages_count: 0}, {'0042': {available: [], short: []}},
    'Virallisessa aineistossa ei ole muuta kaupan olevaa vaihtokelpoista pakkausta. Tämä ei tarkoita, ettei hoitoa olisi. Kysy apteekista.', 'The official data has no other interchangeable package on the market. This does not mean there is no treatment. Ask your pharmacy.'],
  ['none, others are short', {alternative_pack_size: 'none', impact: 'no_alternative', other_packages_count: 0}, {'0042': {available: [], short: GROUPS['0042'].short}},
    'Virallisessa aineistossa ei ole muuta kaupan olevaa vaihtokelpoista pakkausta, jolla ei ole ilmoitettua häiriötä. Tämä ei tarkoita, ettei hoitoa olisi. Kysy apteekista.', 'The official data has no other interchangeable package on the market without a reported shortage. This does not mean there is no treatment. Ask your pharmacy.']
];

test('one short line for each answer of alternative_pack_size', () => {
  for (const [name, change, groups, fi, en] of ANSWERS) {
    for (const [lang, want] of [['fi', fi], ['en', en]]) assert.equal(summary(page(lang, {...EVENT, ...change}, groups)), want, `${name} ${lang}`);
  }
});

test('the table is split by pack size; a row without a known class is never under "other pack sizes"', () => {
  const html = page('fi');
  assert.deepEqual(sections(html), [{title: 'Sama pakkauskoko', rows: ['Otherol 5 mg', 'Shortol 5 mg']}, {title: 'Muut pakkauskoot', rows: ['Bigol 5 mg']}]);
  assert.ok(text(panel(html)).includes('Muu pakkauskoko ei tarkoita, ettei lääkettä voisi vaihtaa.'));
  assert.ok(text(panel(html)).includes('Perusrekisteri 29.11.2026.'));
  // The ask is said once in the panel, by the line above the table.
  assert.equal(text(panel(html).split('<details class="read-more">')[0]).split('Kysy apteekista').length - 1, 1);
  // Status for each row; only a package without a reported shortage has the Apteekki.fi link.
  const rows = panel(html).match(/<tr role="row"><td[\s\S]*?<\/tr>/g);
  assert.deepEqual(rows.map(r => [text(r.match(/class="alt-state">[\s\S]*?<\/td>/)[0].replace(/^[^>]*>/, '')).trim(), r.includes('stock-link')]),
    [['Ei ilmoitettua häiriötä', true], ['Fimean saatavuushäiriölistalla', false], ['Ei ilmoitettua häiriötä', true]]);
  for (const classes of [{}, {'022222': 'same'}, {'022222': 'x'}]) {
    const found = sections(page('fi', EVENT, GROUPS, {pack_sizes: {'011111': classes}}));
    assert.equal(found.some(s => s.title === 'Muut pakkauskoot'), false);
    assert.equal(found.find(s => s.title === 'Pakkauskoon vastaavuus ei selviä aineistosta').rows.length, classes['022222'] === 'same' ? 2 : 3);
  }
  // A data file without the new fields still shows the page.
  assert.equal(sections(page('fi', EVENT, GROUPS, {pack_sizes: undefined, market: undefined}))[0].rows.length, 3);
});

test('a long section folds after six rows', () => {
  const many = {'0042': {available: Array.from({length: 9}, (_, i) => item(String(100000 + i), 'N' + i)), short: []}};
  const html = panel(page('en', EVENT, many, {pack_sizes: {}}));
  assert.match(html, /<details class="alts-more"><summary>Show all 9<\/summary>/);
  assert.equal((html.split('<details class="alts-more">')[0].match(/class="alt-pack"/g) || []).length, 6);
});

test('the methods are folded, with the Kela credit only when Kanta was used', () => {
  const folded = html => (panel(html).match(/<details class="read-more">[\s\S]*<\/details>/) || [''])[0];
  const html = page('fi');
  assert.ok(text(folded(html)).includes('Pakkauskokoluokat: Lääketietokanta, Kela (julkaisu 2026.024, voimassa 1.12.2026–14.12.2026), CC BY 4.0.'));
  assert.ok(text(folded(html)).includes('Vaihtokelpoisuusryhmä 0042.'));
  assert.doesNotMatch(folded(page('fi', EVENT, GROUPS, {source_metadata: {kanta: {used: false}}})), /Kela \(julkaisu/);
});

test('the earlier estimates are folded with their number, and an ended package has no alternatives', () => {
  assert.match(page('fi'), /<details class="tl-earlier read-more"><summary>Aiemmat arviot \(1\)<\/summary>/);
  const left = page('fi', {...EVENT, removed_on: '2026-12-01'});
  assert.doesNotMatch(left, /impact-panel/);
  assert.match(left, /class="vnr-links"/);
});

test('no new text promises stock, calls a package available, or says another size cannot be substituted', () => {
  const keys = ['mktYes', 'mktNo', 'mktUnknown', 'altSumSame', 'altSumOther', 'altSumNone', 'altSumUnknown', 'altSumNogroup', 'altSumNoRegister', 'sizeSame', 'sizeOther', 'sizeUnknown', 'sizeOtherNote', 'altNoReport', 'altRegisterDate', 'noStock', 'sizeClassNote'];
  for (const lang of ['en', 'fi']) {
    const [ctx] = env(lang), t = run(ctx, 'copy[language]');
    const all = keys.map(k => typeof t[k] === 'function' ? t[k](2, 1, 1, false) : t[k]).join(' ');
    assert.doesNotMatch(all, /\bavailab|\bin stock\b|\bout of stock\b|\bsaatavilla\b|\bsaatavissa\b|\bvarastossa\b|\bnot (be )?(interchangeable|substitutable)\b|ei ole vaihtokelpoinen|ei voi vaihtaa/i, lang);
  }
});

const built = fs.existsSync('site/p') && fs.existsSync('site/current.json');
test('built data: for every listed package the table rows under each pack size agree with the published counts', {skip: !built && 'site/p is not built'}, () => {
  const [ctx, get] = env('fi');
  const current = JSON.parse(read('current.json')).events;
  const shards = new Map();
  let compared = 0;
  for (const e of current) {
    const v = e.NordicArticleNumber, name = v.slice(-2);
    if (!shards.has(name)) shards.set(name, JSON.parse(read(`p/${name}.json`)));
    ctx.data = shards.get(name);
    run(ctx, `vnr='${v}'; shard=data; render()`);
    const found = run(ctx, 'lookup(vnr, shard)');
    if (found.events[0].alternative_pack_size !== 'same_size' && found.events[0].alternative_pack_size !== 'other_size_only') continue;
    const html = panel(get('medicine').innerHTML), of = {same: 0, other: 0};
    for (const part of html.split('<h3>').slice(1)) {
      const key = part.startsWith('Sama pakkauskoko<') ? 'same' : part.startsWith('Muut pakkauskoot<') ? 'other' : '';
      if (key) of[key] += (part.match(/class="stock-link"/g) || []).length;
    }
    assert.deepEqual([of.same, of.other], [found.events[0].same_size_alternatives, found.events[0].other_size_alternatives], v);
    compared++;
  }
  assert.ok(compared > 400, `${compared} packages`);
});
