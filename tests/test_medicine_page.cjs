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

test('the parts come in order: package, status, timeline, advice, main action, alternatives, key facts, other actions, history, details', () => {
  for (const lang of ['en', 'fi']) {
    // A recent register date, so the page is not called old and has its pharmacy button.
    const html = page(lang, EVENT, GROUPS, {source_metadata: {register_date: day(0)}});
    assert.match(html, /<\/div><\/article><section class="panel timeline"/, 'the timeline comes right after the status box');
    const marks = ['class="med-head"', 'class="data-dated"', 'class="status-end"', 'class="status-line"', 'class="market-line"', 'id="tl-title"', 'id="what-title"', 'class="btn stock-btn"', 'id="pharm-btn"', 'class="stock-note"', 'id="impact-title"', 'class="top-dates', 'id="follow-btn"', 'id="copy-page"', 'class="ext-link"', 'id="history-slot"', 'class="panel det"', 'class="source-note"'];
    const at = marks.map(m => html.indexOf(m));
    assert.ok(at.every(x => x > 0), `${lang}: ${at}`);
    assert.deepEqual(at.slice().sort((a, b) => a - b), at, lang);
    for (const once of ['id="what-title"', 'id="pharm-btn"', 'id="follow-btn"', 'id="copy-page"']) assert.equal(html.split(once).length - 1, 1, `${lang}: ${once}`);
    const actions = html.match(/<section class="actions"[\s\S]*?<\/section>/)[0];
    assert.doesNotMatch(actions, /pharm-btn/);
    const advice = text(html.match(/<section class="panel what"[\s\S]*?<\/section>/)[0].split('<details')[0]);
    for (const part of lang === 'fi' ? ['Kysy apteekista, onko', 'ota heti yhteys apteekkiin tai lääkäriin', 'numeroon 112'] : ['Ask your pharmacy if', 'contact your pharmacy or doctor now', 'call 112']) assert.ok(advice.includes(part), part);
    assert.doesNotMatch(html, /<details[^>]* open/);
  }
});

test('the calendar of the package: its address, what it does not do, and what happens without a file', async () => {
  for (const [lang, words] of [['en', [/does not alert you when a date changes/, /does not mean that a pharmacy has the package/, /can see which package/]], ['fi', [/ei ilmoita, kun päivä muuttuu/, /ei tarkoita, että apteekissa on pakkausta/, /voivat nähdä, minkä pakkauksen/]]]) {
    const html = page(lang), part = html.match(/<details class="cal"[\s\S]*?<\/details>/)[0];
    for (const re of words) assert.match(text(part), re);
    assert.match(part, new RegExp(`href="webcal://[^"]*/c/${lang}/011111\\.ics"`));
  }
  const [ctx, get] = env('en');
  ctx.location = {search: '', protocol: 'https:', host: 'example.org', pathname: '/copy/medicine.html'};
  assert.equal(run(ctx, "calendarAddress('011111')"), 'https://example.org/copy/c/en/011111.ics');
  assert.equal(run(ctx, "calendarAddress('011111', 'webcal:')"), 'webcal://example.org/copy/c/en/011111.ics');
  const on = {}, box = get('cal'); box.dataset.number = '011111'; box.addEventListener = (type, f) => { on[type] = f; };
  get('cal-copy').addEventListener = (type, f) => { on.copy = f; };
  run(ctx, 'wireCalendar()');
  for (const [answer, ok] of [[() => Promise.resolve({ok: true}), true], [() => Promise.resolve({ok: false}), false], [() => Promise.reject(Error('network')), false]]) {
    let asked; ctx.fetch = (...args) => { asked = args; return answer(); };
    box.open = true; on.toggle(); await new Promise(r => setTimeout(r, 2));
    assert.deepEqual([asked[0], asked[1].method], ['c/en/011111.ics', 'HEAD']);
    assert.deepEqual([get('cal-body').hidden, get('cal-missing').hidden], [!ok, ok]);
  }
  on.copy();   // no clipboard here: the address is shown, to be copied by hand
  assert.equal(get('cal-status').textContent, 'https://example.org/copy/c/en/011111.ics');
});

test('the key facts show the reported start, the company estimate, the VNR and the ATC code in the top card', () => {
  const top = page('fi').match(/<dl class="top-dates[^"]*">[\s\S]*?<\/dl>/)[0];
  assert.deepEqual([...top.matchAll(/<dt>([^<]*)<\/dt>/g)].map(m => m[1]), ['Ilmoitettu alkamispäivä', 'Yrityksen arvioima päättyminen', 'VNR', 'ATC']);
  assert.match(top, /<div class="fact-code"><dt>VNR<\/dt><dd>011111<\/dd><\/div><div class="fact-code"><dt>ATC<\/dt><dd>N02BE01<\/dd><\/div>/);
});

test('a narrow screen does not show the dates twice: with a start and an estimate the key facts keep only the codes there', () => {
  const dl = event => page('fi', event).match(/<dl class="top-dates[^"]*">[\s\S]*?<\/dl>/)[0];
  const timeline = event => text(page('fi', event).match(/<section class="panel timeline"[\s\S]*?<\/section>/)[0]);
  const fi = iso => iso.split('-').reverse().map(Number).join('.');
  for (const event of [EVENT, {...EVENT, removed_on: '2026-12-01'}]) {
    const html = dl(event);
    assert.match(html, /^<dl class="top-dates dates-in-timeline">/);
    assert.deepEqual([...html.matchAll(/<div class="([^"]*)"><dt>([^<]*)</g)].map(m => [m[1], m[2]]),
      [['date-cell', 'Ilmoitettu alkamispäivä'], ['date-cell', 'Yrityksen arvioima päättyminen'], ['fact-code', 'VNR'], ['fact-code', 'ATC']]);
    // What the narrow screen hides, the timeline above has: both dates.
    for (const date of [event.UnavailableFrom, event.EndingDate]) assert.ok(timeline(event).includes(fi(date)), date);
  }
  assert.ok(timeline(EVENT).includes('Tänään'));
  // Without an estimate (or a start) the timeline does not have all of them, so nothing is hidden.
  for (const change of [{EndingDate: ''}, {UnavailableFrom: ''}]) assert.match(dl({...EVENT, ...change, end_changes: []}), /^<dl class="top-dates">/);
  const css = fs.readFileSync('site/style.css', 'utf8');
  assert.match(css, /@media \(max-width:959px\)\{\s*\.top-dates\.dates-in-timeline\{[^}]*\}\s*\.top-dates\.dates-in-timeline>\.date-cell\{display:none\}/);
  assert.equal(css.split('date-cell').length - 1, 1, 'hidden only below the width that has the side column');
});

test('the status box states the estimate, and the page says once that it can change', () => {
  const box = (lang, change = {}) => text(page(lang, {...EVENT, ...change}).match(/<div class="status-box">[\s\S]*?<\/div>/)[0].replace(/<\/?span>/g, '')).trim();
  const date = iso => iso.split('-').reverse().map(Number).join('.');
  assert.ok(box('fi').startsWith(`Ilmoitettu häiriö Yrityksen arvioima päättyminen: ${date(day(30))} Samassa koossa: 1 vaihtopakkaus · Yhdeltä yritykseltä Fimean listalla on ilmoitus tämän pakkauksen saatavuushäiriöstä. Arvio voi muuttua.`), box('fi'));
  assert.match(box('en'), /^Reported shortage Company’s estimated end: .+ Fimea reports a shortage of this package\. The estimate can change\./);
  const none = box('en', {EndingDate: '', end_changes: []});
  assert.match(none, /The company has not given an end date\./);
  assert.doesNotMatch(none, /can change/);
  assert.match(box('en', {EndingDate: day(-3), last_seen: day(0)}), /Still listed|has passed/);
  // A notice that left the list: its last listing, no estimate.
  assert.doesNotMatch(box('en', {removed_on: '2026-12-01'}), /estimated end|can change/);
  assert.match(text(page('en')), /Data dated 30 Nov 2026/);
});

test('the market line says what the register marks, dated when its date is not the data date, and the page says once that it does not show stock', () => {
  const line = (lang, state, extra = {}) => text(page(lang, EVENT, GROUPS, {market: state ? {'011111': state} : {}, ...extra}).match(/<span class="market-line">[\s\S]*?<\/span>/)[0]).trim();
  assert.equal(line('fi', 'yes'), 'Perusrekisteri 29.11.2026: merkitty kaupan olevaksi.');
  // One sentence for the whole page, in the status box, whatever the register says and also when there is no table.
  for (const [lang, sentence] of [['fi', 'Sivu ei näytä apteekkien varastotietoja.'], ['en', 'This does not show pharmacy stock.']]) {
    for (const event of [EVENT, {...EVENT, removed_on: '2026-12-01'}, {...EVENT, atc: 'QN02BE01', impact: 'vet'}]) {
      for (const state of ['yes', 'no', '']) {
        const html = page(lang, event, GROUPS, {market: state ? {'011111': state} : {}});
        assert.equal(html.split(sentence).length - 1, 1, `${lang} ${state}`);
        assert.ok(html.indexOf('class="status-box"') < html.indexOf(sentence) && html.indexOf(sentence) < html.indexOf('class="top-dates'), 'in the status box');
        assert.doesNotMatch(text(html), /ei ole varastotieto\.|This is not stock information/);
      }
    }
  }
  assert.equal(line('fi', 'no'), 'Perusrekisteri 29.11.2026: ei merkitty kaupan olevaksi.');
  assert.equal(line('fi', ''), 'Perusrekisteri 29.11.2026: aineisto ei kerro, onko pakkaus kaupan.');
  assert.equal(line('en', 'yes'), 'Marked on the market in the register of 29 Nov 2026.');
  assert.equal(line('en', ''), 'The register of 29 Nov 2026 does not tell whether this package is on the market.');
  const same = {source_metadata: {register_date: '2026-11-30'}};
  assert.equal(line('en', 'yes', same), 'Marked on the market in the register.');
  assert.doesNotMatch(panel(page('en', EVENT, GROUPS, same)), /Register of/);
  // The coming date on which the package leaves the market is a line of its own, only for a package that is on it; the market line and the safety sentence stay as they are.
  const leaves = (lang, state, date) => { const html = page(lang, EVENT, GROUPS, {market: {'011111': state}, leaves: {'011111': date}}), found = html.match(/<p class="status-line leaves-line">([^<]*)<\/p>/);
    assert.equal(text(html.match(/<p class="status-register">[\s\S]*?<\/p>/)[0]), text(page(lang, EVENT, GROUPS, {market: {'011111': state}}).match(/<p class="status-register">[\s\S]*?<\/p>/)[0])); return found && text(found[1]); };
  assert.equal(leaves('en', 'yes', '2027-01-01'), 'By Fimea’s register, this package leaves the market on 1 Jan 2027.');
  assert.equal(leaves('fi', 'yes', '2027-01-01'), 'Fimean rekisterin mukaan pakkaus poistuu kaupasta 1.1.2027.');
  assert.equal(leaves('en', 'no', '2027-01-01'), null); assert.equal(leaves('en', 'yes', 'soon'), null); assert.doesNotMatch(page('en'), /leaves-line/);
});

const ANSWERS = [
  ['same', {}, GROUPS, '1 samassa pakkauskokoluokassa (1 myyntiluvan haltija) · 1 muissa pakkauskokoluokissa', '1 in the same pack-size class (1 licence holder) · 1 in other pack-size classes'],
  ['same, a code missing', {other_packages_count: 3}, GROUPS, 'Ainakin 1 samassa pakkauskokoluokassa (1 myyntiluvan haltija) · ainakin 1 muissa pakkauskokoluokissa', 'At least 1 in the same pack-size class (1 licence holder) · at least 1 in other pack-size classes'],
  // The other packages have no code: none is confirmed in another class, so the line does not say "none".
  ['same, the others have no code', {other_packages_count: 2, same_size_alternatives: 1, other_size_alternatives: 0}, GROUPS,
    'Ainakin 1 samassa pakkauskokoluokassa (1 myyntiluvan haltija) · ei vahvistettua muuta pakkauskokoluokkaa', 'At least 1 in the same pack-size class (1 licence holder) · no other pack-size class is confirmed'],
  ['other only', {alternative_pack_size: 'other_size_only', same_size_alternatives: 0, other_size_alternatives: 2, same_size_holders: 0}, GROUPS,
    'Ei yhtään samassa pakkauskokoluokassa · 2 muissa pakkauskokoluokissa', 'None in the same pack-size class · 2 in other pack-size classes'],
  ['unknown', {alternative_pack_size: 'unknown', same_size_alternatives: null, other_size_alternatives: null, same_size_holders: null}, GROUPS,
    '2 vaihtokelpoisella pakkauksella ei ole ilmoitettua häiriötä. Aineisto ei kerro, mitkä pakkaukset ovat samaa pakkauskokoluokkaa. Kysy apteekista.', '2 interchangeable packages have no reported shortage. The data does not tell which packages are in the same pack-size class. Ask your pharmacy.'],
  ['unknown, no group', {alternative_pack_size: 'unknown', impact: 'nogroup', substitution_group: '', other_packages_count: 0}, {},
    'Aineisto ei kerro vaihtokelpoista pakkausta: tällä pakkauksella ei ole vaihtokelpoisuusryhmää. Kysy apteekista.', 'The data does not tell of an interchangeable package: this package has no substitution group. Ask your pharmacy.'],
  // Empty lists do not prove that no other package is marketed (one with no usable register flag is in neither), so both read the same.
  ...[['none, empty lists', {'0042': {available: [], short: []}}], ['none, others are short', {'0042': {available: [], short: GROUPS['0042'].short}}]].map(([name, groups]) => [name, {alternative_pack_size: 'none', impact: 'no_alternative', other_packages_count: 0}, groups,
    'Virallisessa aineistossa ei ole muuta kaupan olevaa vaihtokelpoista pakkausta, joka läpäisee häiriötarkistuksen: ei häiriömerkintää perusrekisterissä eikä ilmoitusta Fimean häiriötiedostossa. Tämä ei tarkoita, ettei hoitoa olisi. Kysy apteekista.',
    'The official data has no other interchangeable package on the market that passes the shortage check: no shortage flag in the basic register and no listing in Fimea’s shortage file. This does not mean there is no treatment. Ask your pharmacy.'])
];

test('one short line for each answer of alternative_pack_size', () => {
  for (const [name, change, groups, fi, en] of ANSWERS) {
    for (const [lang, want] of [['fi', fi], ['en', en]]) assert.equal(summary(page(lang, {...EVENT, ...change}, groups)), want, `${name} ${lang}`);
  }
});

test('the table is split by pack size; a row without a known class is never under "other pack sizes"', () => {
  const html = page('fi');
  assert.deepEqual(sections(html), [{title: 'Sama pakkauskokoluokka', rows: ['Otherol 5 mg', 'Shortol 5 mg']}, {title: 'Muut pakkauskokoluokat', rows: ['Bigol 5 mg']}]);
  // That one class can hold slightly different sizes is said in view, right under the heading, and not again under "Lue lisää".
  assert.match(panel(html), /<h3>Sama pakkauskokoluokka<\/h3><p class="alt-note">Samaan luokkaan voi kuulua hieman eri kokoja, esimerkiksi 28 ja 30 kappaleen pakkaus\.<\/p>/);
  assert.match(panel(html), /<h3>Muut pakkauskokoluokat<\/h3><p class="alt-note">Kysy farmaseutilta, sopiiko muu pakkauskoko reseptiisi\.<\/p>/);
  // What the check means: for all rows, or only for the rows without a reported shortage when one row is listed.
  assert.ok(text(panel(html)).includes('Ne 2 pakkausta, joiden kohdalla lukee ”Ei ilmoitettua häiriötä”'));
  const clear = panel(page('en', EVENT, {'0042': {available: GROUPS['0042'].available, short: []}}));
  // A listed row that is only inside a fold still scopes the sentence to the rows without a reported shortage.
  const full = {'0042': {available: Array.from({length: 5}, (_, i) => item(String(200000 + i), 'F' + i)), short: GROUPS['0042'].short}};
  assert.ok(text(panel(page('en', EVENT, full, {pack_sizes: {}}))).includes('The 5 packages with “No reported shortage” are marked on the market'));
  assert.doesNotMatch(text(panel(page('en', EVENT, full, {pack_sizes: {}}))), /All 5 are/);
  assert.ok(text(clear).includes('All 2 are marked on the market and have no reported shortage or shortage flag in the data. This does not confirm pharmacy stock or suitability for your prescription.'));
  assert.match(panel(html), /<th role="columnheader" scope="col">Apteekki\.fi<\/th><\/tr>/);
  assert.match(panel(html), /<span>Tarkista saatavuus<\/span><svg/);
  assert.equal(panel(html).split('Samaan luokkaan').length - 1, 1);
  assert.ok(text(panel(html)).includes('Muu pakkauskoko ei tarkoita, ettei lääkettä voisi vaihtaa.'));
  assert.ok(text(panel(html)).includes('Perusrekisteri 29.11.2026.'));
  // Status for each row; only a package without a reported shortage has the Apteekki.fi link.
  const rows = panel(html).match(/<tr role="row"><td[\s\S]*?<\/tr>/g);
  assert.deepEqual(rows.map(r => [text(r.match(/class="alt-state">[\s\S]*?<\/td>/)[0].replace(/^[^>]*>/, '')).trim(), r.includes('stock-link')]),
    [['Ei ilmoitettua häiriötä', true], ['Fimean saatavuushäiriölistalla', false], ['Ei ilmoitettua häiriötä', true]]);
  for (const classes of [{}, {'022222': 'same'}, {'022222': 'x'}]) {
    const found = sections(page('fi', EVENT, GROUPS, {pack_sizes: {'011111': classes}}));
    assert.equal(found.some(s => s.title === 'Muut pakkauskokoluokat'), false);
    assert.equal(found.find(s => s.title === 'Pakkauskokoluokka ei selviä aineistosta').rows.length, classes['022222'] === 'same' ? 2 : 3);
  }
  // A data file without the new fields still shows the page.
  assert.equal(sections(page('fi', EVENT, GROUPS, {pack_sizes: undefined, market: undefined}))[0].rows.length, 3);
});

test('a long section folds after five rows', () => {
  const many = {'0042': {available: Array.from({length: 9}, (_, i) => item(String(100000 + i), 'N' + i)), short: []}};
  const html = panel(page('en', EVENT, many, {pack_sizes: {}}));
  assert.match(html, /<details class="alts-more"><summary>Show 4 other packages<\/summary>/);
  assert.equal((html.split('<details class="alts-more">')[0].match(/class="alt-pack"/g) || []).length, 5);
  const classes = Object.fromEntries(many['0042'].available.map(p => [p.vnr, 'same']));
  assert.match(panel(page('en', EVENT, many, {pack_sizes: {'011111': classes}})), /<summary>Show 4 other packages in this class<\/summary>/);
  assert.match(html, /<p class="group-link"><a href="group\.html\?g=0042">View all packages in this group<\/a>/);
});

test('after "Show 2 other packages" expands two Fimea-listed rows, the sentence still names only the rows without a reported shortage', () => {
  const groups = {'0042': {available: Array.from({length: 5}, (_, i) => item(String(200000 + i), 'F' + i)), short: [item('044444', 'Shortol', {listed: true}), item('055555', 'Shortwo', {listed: true})]}};
  const en = panel(page('en', EVENT, groups, {pack_sizes: {}}));
  assert.match(en, /<details class="alts-more"><summary>Show 2 other packages<\/summary>/);
  assert.ok(text(en).includes('The 5 packages with “No reported shortage” are marked on the market and have no shortage flag in the data.'));
  assert.doesNotMatch(text(en), /All 5|All 7/);
  const fi = panel(page('fi', EVENT, groups, {pack_sizes: {}}));
  assert.match(fi, /<summary>Näytä 2 muuta pakkausta<\/summary>/);
  assert.ok(text(fi).includes('Ne 5 pakkausta, joiden kohdalla lukee ”Ei ilmoitettua häiriötä”, on merkitty kaupan oleviksi'));
  assert.doesNotMatch(text(fi), /Kaikki/);
  // The folded rows are in the table: the two Fimea-listed ones carry their reason.
  assert.equal((text(fi).match(/Fimean saatavuushäiriölistalla/g) || []).length, 2);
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
  assert.match(left, /class="btn stock-btn"/);
});

test('a matched package with an unresolved group makes no substitution claim', () => {
  const ambiguous = {...EVENT, impact: 'unknown', substitution_group: null, alternative_pack_size: 'unknown'};
  for (const [lang, message] of [
    ['en', 'The register data does not establish a substitution group for this package.'],
    ['fi', 'Pakkauksen vaihtokelpoisuusryhmää ei voida vahvistaa rekisteriaineistosta.'],
  ]) {
    const [ctx] = env(lang);
    const html = page(lang, ambiguous, {}, {market: {}, source_metadata: {register_date: '2026-11-30'}});
    assert.ok(text(panel(html)).includes(message));
    assert.ok(text(html).includes(run(ctx, "copy[language].mktUnknown('')")));
    assert.doesNotMatch(panel(html), /group\.html|<table/);
  }
});

test('no new text promises stock, calls a package available, or says another size cannot be substituted', () => {
  const keys = ['mktYes', 'mktNo', 'mktUnknown', 'altSameCount', 'altOtherCount', 'altCheckedAll', 'altCheckedSome', 'sizeOtherAsk', 'checkStock', 'altSumNone', 'altSumUnknown', 'altSumNogroup', 'altSumNoRegister', 'sizeSame', 'sizeOther', 'sizeUnknown', 'sizeOtherNote', 'altNoReport', 'altRegisterDate', 'noStock', 'sizeSameNote'];
  for (const lang of ['en', 'fi']) {
    const [ctx] = env(lang), t = run(ctx, 'copy[language]');
    const all = keys.map(k => typeof t[k] === 'function' ? t[k](2, 1, 1, false) : t[k]).join(' ');
    assert.doesNotMatch(all, /\bavailab|\bin stock\b|\bout of stock\b|\bsaatavilla\b|\bsaatavissa\b|\bvarastossa\b|\bnot (be )?(interchangeable|substitutable)\b|ei ole vaihtokelpoinen|ei voi vaihtaa/i, lang);
  }
});

test('every line style that the timeline draws is named under it, and no other', () => {
  const keyOf = html => [...(html.match(/<ul class="tl-key">[\s\S]*?<\/ul>/) || [''])[0].matchAll(/<li>([^<]*)<\/li>/g)].map(m => m[1]);
  assert.deepEqual(keyOf(page('fi')), ['Yhtenäinen viiva: ilmoitettu jakso tähän asti.', 'Katkoviiva: aika yrityksen arvioon asti.']);
  const gap = {from: day(-8), to: day(-4), days: 4};
  assert.deepEqual(keyOf(page('fi', {...EVENT, gaps: [gap]})), ['Katkoviiva: aika yrityksen arvioon asti.', 'Pisteviiva: tältä ajalta ei ole tietoa.']);
  assert.deepEqual(keyOf(page('en', {...EVENT, Valid: 'E', UnavailableFrom: day(5)})), ['Dashed line: reported time that the data does not confirm yet.']);
  assert.deepEqual(keyOf(page('en', {...EVENT, EndingDate: day(-3), last_seen: day(0)})), ['Solid line: the reported period so far.', 'Dark line: time after the estimate date.']);
  // A notice that left the list is drawn as of its last capture, so that day counts from today, as the start does: a fixed day comes to precede the start.
  const gone = {...EVENT, last_seen: day(-1), removed_on: day(0)};
  assert.deepEqual(keyOf(page('en', gone))[0], 'Solid line: the reported period.');
  // The medicine page says when the notice was seen inside "History", not under the timeline.
  const left = page('fi', gone).match(/<section class="panel timeline"[\s\S]*?<\/section>/)[0];
  assert.doesNotMatch(left, /tilannekuv|Ei havaintoja/);
});

test('a second notice of the same package has no impact line: the alternatives panel states the impact once, in both languages', () => {
  const later = {...EVENT, Valid: 'E', UnavailableFrom: day(20), EndingDate: day(60), first_seen: '2026-11-20', start_changes: [], end_changes: []};
  for (const lang of ['en', 'fi']) {
    const alone = page(lang), both = page(lang, EVENT, GROUPS, {events: [EVENT, later]});
    const others = both.split('<div class="pkg-list">')[1].split('</section>')[0];
    assert.match(others, /<article class="pkg /, lang);
    assert.doesNotMatch(others, /class="impact /, lang);
    assert.equal(panel(both), panel(alone), lang);
  }
});

test('a package without a known pack size counts only the alternatives that are not marked unconfirmed, in the summary and the table', () => {
  const unknown = {...EVENT, alternative_pack_size: 'unknown', same_size_alternatives: null, other_size_alternatives: null, same_size_holders: null, other_packages_count: 2};
  const groups = {'0042': {available: [item('022222', 'Otherol'), item('033333', 'Bigol')], short: [item('044444', 'Shortol', {listed: true})]}};
  for (const lang of ['en', 'fi']) {
    // Control: nothing unconfirmed, both packages are counted and listed.
    const control = page(lang, unknown, groups, {pack_sizes: {'011111': {}}});
    assert.match(summary(control), lang === 'fi' ? /^2 vaihtokelpoisella/ : /^2 interchangeable packages have no reported shortage/, lang);
    assert.match(panel(control), /Otherol/, lang);
    // Otherol is not confirmed: the build does not count it, and the page does not list it. Bigol is still listed.
    const near = page(lang, {...unknown, other_packages_count: 1}, groups, {pack_sizes: {'011111': {'022222': 'unconfirmed'}}});
    assert.match(summary(near), lang === 'fi' ? /^1 vaihtokelpoisella/ : /^1 interchangeable package has no reported shortage/, lang);
    assert.doesNotMatch(panel(near), /Otherol/, lang);
    assert.match(panel(near), /Bigol/, lang);
  }
});

// The same confirmed count in the one-line summary, the folded "Read more" text and the table, when no pack size is known.
test('with no pack-size code, the Read more count agrees with the summary and the table', () => {
  const unknown = {...EVENT, alternative_pack_size: 'unknown', same_size_alternatives: null, other_size_alternatives: null, same_size_holders: null, other_packages_count: 3};
  const groups = {'0042': {available: [item('022222', 'Otherol'), item('033333', 'Bigol'), item('055555', 'Thirdol')], short: [item('044444', 'Shortol', {listed: true})]}};
  const folded = (lang, html) => {
    const part = panel(html).match(/<details class="read-more">[\s\S]*?<\/details>/)[0];
    const n = part.match(lang === 'fi' ? /tarkistuksen \((\d+)\)/ : /meet the check \((\d+)\)/);
    return n && Number(n[1]);
  };
  // The packages with a stock link: the listed short package (Shortol) has a row too, but it is not one of the counted alternatives.
  const rowCount = html => (panel(html).match(/class="stock-link"/g) || []).length;
  for (const lang of ['en', 'fi']) {
    // Pack-size code of 077493 missing: 011111's group has 3 available packages, one of them (Otherol) unconfirmed, so the build counts 2.
    const html = page(lang, {...unknown, other_packages_count: 2}, groups, {pack_sizes: {'011111': {'022222': 'unconfirmed'}}});
    const count = Number(summary(html).match(/^\d+/)[0]);
    assert.equal(count, 2, lang);
    assert.equal(rowCount(html), count, `${lang}: table rows`);
    assert.equal(folded(lang, html), count, `${lang}: Read more`);
    assert.doesNotMatch(panel(html), /Otherol/, lang);
    // Control: nothing unconfirmed, all three count everywhere.
    const all = page(lang, unknown, groups, {pack_sizes: {'011111': {}}});
    assert.equal(Number(summary(all).match(/^\d+/)[0]), 3, lang);
    assert.equal(rowCount(all), 3, lang);
    assert.equal(folded(lang, all), 3, lang);
  }
});

test('when every other package found has records that disagree, the page says that nothing is confirmed, and not that the group is unknown or that there is none', () => {
  const disputed = {...EVENT, impact: 'unknown', alternative_pack_size: 'unknown', same_size_alternatives: null, other_size_alternatives: null, same_size_holders: null, other_packages_count: null};
  for (const lang of ['en', 'fi']) {
    const html = panel(page(lang, disputed, {'0042': {available: [], short: []}}));
    assert.match(html, lang === 'fi' ? /Mahdollinen vastaava pakkaus on vahvistamatta/ : /A possible match remains unverified/, lang);
    assert.match(html, lang === 'fi' ? /aineisto ei vahvista sitä/ : /the data does not confirm it/, lang);
    assert.doesNotMatch(html, /Substitution group unknown|does not establish|Vaihtokelpoisuusryhmä ei ole tiedossa|ei voida vahvistaa rekisteri|No interchangeable package found|Aineistosta ei löydy/, lang);
    // Without a group the text is about the group, as before.
    assert.match(panel(page(lang, {...disputed, substitution_group: null}, {})), lang === 'fi' ? /vaihtokelpoisuusryhmää ei voida vahvistaa/ : /does not establish a substitution group/, lang);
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
      const key = part.startsWith('Sama pakkauskokoluokka<') ? 'same' : part.startsWith('Muut pakkauskokoluokat<') ? 'other' : '';
      if (key) of[key] += (part.match(/class="stock-link"/g) || []).length;
    }
    assert.deepEqual([of.same, of.other], [found.events[0].same_size_alternatives, found.events[0].other_size_alternatives], v);
    compared++;
  }
  assert.ok(compared > 400, `${compared} packages`);
});

// ---- the form in the details and in the view for the pharmacy: that of the top of the page
for (const lang of ['en', 'fi']) test(`the details say the exact form (${lang})`, () => {
  const rows = (form, row) => [...page(lang, {...EVENT, form}, GROUPS, {forms: {'011111': row}}).replace(/\u00ad/g, '').match(/<dl class="details">([\s\S]*?)<\/dl>/)[1].matchAll(/<dt>([^<]*)<\/dt><dd>([\s\S]*?)<\/dd>/g)].filter(m => /^(?:Form|Lääkemuoto)/.test(m[1])).map(m => m[2]);
  const film = ['tabletti, kalvopäällysteinen', 'Film-coated tablet'];
  assert.deepEqual(rows(film[0], film), lang === 'fi' ? ['Tabletti, kalvopäällysteinen'] : ['Film-coated tablet', `<span lang="fi">${film[0]}</span>`]);
  // A notice can end in a space: the same words do not stand twice.
  assert.equal(rows(`${film[0]} `, film).length, lang === 'fi' ? 1 : 2);
  assert.deepEqual(rows('uusi muoto', ['uusi muoto', '']), lang === 'fi' ? ['Uusi muoto'] : ['<span lang="fi">Uusi muoto</span>']);
});

// ---- the form at the top of the page: the words of the follow button
for (const lang of ['en', 'fi']) test(`the top of the page says the same form as the follow button (${lang})`, () => {
  const film = ['tabletti, kalvopäällysteinen', 'Film-coated tablet'], other = lang === 'fi' ? 'Lääkemuoto ei tiedossa' : 'Form not known', soft = html => html.replace(/\u00ad/g, '');
  const says = (form, forms) => {
    const html = soft(page(lang, {...EVENT, form}, GROUPS, {forms})), top = html.match(/<p class="pkg-kind"><span>([\s\S]*?)<\/span> <span>[^<]*<\/span><\/p>/)[1], button = html.match(/<small id="follow-form">([\s\S]*?)<\/small>/)[1];
    assert.equal(button.split(', VNR')[0], top);
    return top;
  };
  // Another package has the same name, strength, form and pack size, so the button has the number too.
  assert.equal(says(film[0], {'011111': [...film, 1]}), lang === 'fi' ? 'Tabletti, kalvopäällysteinen' : 'Film-coated tablet');
  assert.equal(says('tabletti', {'011111': ['tabletti', 'Tablet']}), lang === 'fi' ? 'Tabletti' : 'Tablet');
  // A form without an English name is marked as Finnish, one that is not known is said to be so, and a file of an earlier build has the form of the notice only.
  assert.equal(says('uusi muoto', {'011111': ['uusi muoto', '']}), lang === 'fi' ? 'Uusi muoto' : '<span lang="fi">Uusi muoto</span>');
  assert.equal(says('', {'011111': ['', '', 1]}), other);
  assert.equal(says(film[0], undefined), lang === 'fi' ? 'Tabletti, kalvopäällysteinen' : '<span lang="fi">Tabletti, kalvopäällysteinen</span>');
  assert.doesNotMatch(page(lang, {...EVENT, form: '<img src=x>'}, GROUPS, {forms: {'011111': ['<img src=x>', '<img src=x>']}}), /<img src=x/);
});

test('the key facts say whether the tablet can be split, with the source, and nothing without an answer', () => {
  const row = (lang, n) => { const found = page(lang, EVENT, GROUPS, n === undefined ? {} : {splitting: {'011111': n}}).match(/<div class="fact-split">[\s\S]*?<\/div>/); return found && text(found[0]).trim(); };
  const source = 'From Fimea’s register. Read the leaflet in the package too.';
  assert.equal(row('en', 0), `Splitting Not known. Ask your pharmacist. ${source}`);
  const crush = 'If crushing is not mentioned, the register does not say whether it is allowed.';
  assert.equal(row('en', 1), `Splitting Can be split into equal doses ${source} ${crush}`);
  assert.equal(row('en', 2), `Splitting Only to make swallowing easier, not into equal doses ${source} ${crush}`);
  assert.equal(row('en', 4), `Splitting Has a line, but must not be split ${source} ${crush}`);
  assert.equal(row('en', 3), `Splitting Must not be split or crushed ${source} If you cannot swallow it whole, ask your pharmacist.`);
  assert.equal(row('fi', 3), 'Jakaminen Ei saa jakaa eikä murskata Fimean perusrekisteristä. Lue myös pakkausseloste. Jos et pysty nielemään lääkettä kokonaisena, kysy apteekista.');
  for (const odd of [undefined, null, 7, '1', 'toString']) assert.equal(row('en', odd), null, String(odd));
});
