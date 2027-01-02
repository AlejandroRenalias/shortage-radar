// The layout of the search results, the medicine page and the group page: every safety, not-a-stock-check, source, date and privacy sentence
// of the earlier layout still renders, word for word, for listed, upcoming, left and not-listed packages. The sentences are written out here
// on purpose, so a change of wording or a lost line fails.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');

function env(scripts, lang) {
  const elements = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', hidden: true, dataset: {}, addEventListener() {}, setAttribute() {}};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {remove() {}}}, querySelector: () => null, querySelectorAll: () => []};
  const ctx = vm.createContext({Intl, Date, URLSearchParams, matchMedia: () => ({matches: false}), document, navigator: {language: 'en'}, localStorage: {getItem: () => null, setItem() {}}, fetch: () => new Promise(() => {}), location: {search: ''}});
  vm.runInContext(['i18n.js', 'lib.js', ...scripts].map(read).join('\n') + `\nlanguage='${lang}';`, ctx);
  return [ctx, get];
}
const run = (ctx, code) => vm.runInContext(code, ctx);
const text = html => html.replace(/<[^>]+>/g, ' ').replace(/[  ]/g, ' ').replace(/\s+/g, ' ');
const has = (html, sentences, label) => { for (const s of sentences) assert.ok(text(html).includes(s), `${label}: ${s}\n${text(html)}`); };

// Counted from the Helsinki calendar day, as the page counts (todayUTC in site/lib.js): the UTC day differs for two or three hours each night.
const day = n => new Date(Date.parse(new Intl.DateTimeFormat('en-CA', {timeZone: 'Europe/Helsinki'}).format(new Date())) + n * 86400000).toISOString().slice(0, 10);
const base = {NordicArticleNumber: '111111', name: 'Testol', strength: '5 mg', form: 'tabletti', atc: 'N02', Company: 'Firma Oy', substitution_group: '0042', impact: 'substitute',
  first_seen: '2026-01-02', last_seen: '2026-11-30', removed_on: null, spans: [], gaps: []};
const LISTED = {...base, Valid: 'K', UnavailableFrom: day(-10), EndingDate: day(30)};
const UPCOMING = {...base, Valid: 'E', UnavailableFrom: day(-5), EndingDate: day(30)};
const LEFT = {...base, Valid: 'K', UnavailableFrom: '2026-01-02', EndingDate: '2027-02-01', removed_on: '2026-12-01'};

const SEARCH = {
  en: {listed: ['Fimea lists a shortage.', 'Reported start', 'Company’s estimated end', 'Ask your pharmacy.', 'Source: Fimea, updated 30 Nov 2026'],
    upcoming: ['Fimea lists an upcoming shortage.', 'Expected start', 'Company’s estimated end', 'The reported start date has passed. The data does not confirm that the shortage has started.', 'Ask your pharmacy.', 'Source: Fimea, updated 30 Nov 2026'],
    left: ['Not on Fimea’s list now.', 'Earlier on the list. Last seen on 30 Nov 2026.', 'A past listing does not show whether a medicine is available now.', 'This does not show if the pharmacy has it.', 'Source: Fimea, updated 30 Nov 2026'],
    never: ['Not on Fimea’s list now.', 'This does not show if the pharmacy has it.', 'Source: Fimea, updated 30 Nov 2026']},
  fi: {listed: ['Pakkauksesta on ilmoitus Fimean saatavuushäiriölistalla.', 'Ilmoitettu alkamispäivä', 'Yrityksen arvioima päättymispäivä', 'Kysy apteekista.', 'Lähde: Fimea, päivitetty 30.11.2026'],
    upcoming: ['Fimea listaa tulevan saatavuushäiriön.', 'Ilmoitettu alkamispäivä on ohi. Aineisto ei vahvista, että häiriö on alkanut.', 'Kysy apteekista.', 'Lähde: Fimea, päivitetty 30.11.2026'],
    left: ['Ei Fimean listalla nyt.', 'Oli aiemmin listalla. Viimeksi nähty 30.11.2026.', 'Aiempi listaus ei kerro, onko lääke nyt saatavilla.', 'Tämä ei kerro, onko lääkettä apteekissa.', 'Lähde: Fimea, päivitetty 30.11.2026'],
    never: ['Ei Fimean listalla nyt.', 'Tämä ei kerro, onko lääkettä apteekissa.', 'Lähde: Fimea, päivitetty 30.11.2026']}
};
const ITEMS = {listed: {state: 'shortage', e: LISTED}, upcoming: {state: 'shortage', e: UPCOMING}, left: {state: 'notlisted', e: LEFT}, never: {state: 'registered', e: {name: 'Panadol'}}};

test('search results keep every sentence, link only where a medicine page exists, and say the shared sentence once', () => {
  for (const lang of ['en', 'fi']) {
    const [ctx] = env(['words.js', 'boxes.js', 'patient.js'], lang);
    run(ctx, "snapshotDate='2026-11-30'");
    ctx.items = ITEMS;
    for (const state of Object.keys(ITEMS)) {
      const html = run(ctx, `resultsMarkup([items.${state}])`);
      has(html, SEARCH[lang][state], `${lang} ${state}`);
      assert.equal(html.includes('href="medicine.html?vnr=111111"'), state !== 'never', `${lang} ${state}`);
      assert.equal(html.includes(run(ctx, 'copy[language].ptOpen')), state === 'listed' || state === 'upcoming');
    }
    // A name without a package number is not a link, and no row of this answer gets a green "all clear".
    const many = run(ctx, 'resultsMarkup([items.left, items.never, items.never])');
    assert.equal((many.match(/<a /g) || []).length, 1);
    assert.equal(text(many).split(SEARCH[lang].never[1]).length - 1, 1, 'the shared sentence once');
    assert.equal(text(many).split(SEARCH[lang].never[2]).length - 1, 1, 'the source once');
    assert.equal((many.match(/class="pt-tag"/g) || []).length, 3, 'each name keeps its own status');
    // Rows are text only: no icon, no filled button; the upcoming status has its own class (its own colour).
    const rows = run(ctx, 'resultsMarkup([items.listed, items.upcoming, items.left, items.never])');
    assert.doesNotMatch(rows, /<svg|class="btn[ "]/);
    assert.equal((rows.match(/pt-shortage pt-upcoming/g) || []).length, 1);
  }
});

const MEDICINE = {
  en: {all: ['Saved in this browser, no account. The browser requests public package data based on your list.', 'Do not stop or change your medicine, or start a different product you have at home, without asking a pharmacist or doctor first.', 'Reported start'],
    current: ['Our reading of Fimea’s basic register, not Fimea’s statement. “On the market” is not a pharmacy stock check.', 'The pharmacist checks which one fits you.', 'Substitution group 0042.'],
    listed: ['Company’s estimated end. An estimated end can change. It does not mean that a pharmacy has the package then.', 'Estimated end'], upcoming: ['Company’s estimated end', 'The reported start date has passed. The data does not confirm that the shortage has started.'], left: ['Estimated end', '1 Dec 2026']},
  fi: {all: ['Seurantalista tallentuu tähän selaimeen. Et tarvitse tiliä. Jos seuraat, selain pyytää sivuston palvelimelta julkisia pakkaustietotiedostoja listasi perusteella.', 'Älä lopeta tai vaihda lääkettäsi äläkä ota käyttöön kotona olevaa toista valmistetta kysymättä ensin farmaseutilta tai lääkäriltä.', 'Ilmoitettu alkamispäivä'],
    current: ['Oma tulkintamme Fimean perusrekisteristä, ei Fimean kannanotto. Kaupan oleminen ei kerro apteekin varastosta.'],
    listed: ['Yrityksen arvioima päättyminen. Arvioitu päättyminen voi muuttua. Se ei tarkoita, että pakkausta on silloin apteekissa.', 'Arvioitu loppu'], upcoming: ['Yrityksen arvioima päättyminen', 'Ilmoitettu alkamispäivä on ohi. Aineisto ei vahvista, että häiriö on alkanut.'], left: ['Arvioitu loppu', '1.12.2026']}
};

test('the medicine page keeps every sentence for a listed, upcoming and left package', () => {
  for (const lang of ['en', 'fi']) {
    for (const [state, event] of [['listed', LISTED], ['upcoming', UPCOMING], ['left', LEFT]]) {
      const [ctx, get] = env(['medicine.js'], lang);
      ctx.event = event;
      run(ctx, "vnr='111111'; shard={events:[event], groups:{}, snapshot_date:'2026-11-30', generated_at:'x', source_metadata:{}}; render()");
      const html = get('medicine').innerHTML, t = run(ctx, 'copy[language]');
      const expected = MEDICINE[lang].all.concat(state === 'left' ? [] : MEDICINE[lang].current, MEDICINE[lang][state]);
      has(html, expected, `${lang} ${state}`);
      for (const s of [state === 'listed' ? t.statusNow : run(ctx, 'statusText(event, lookup(vnr, shard).state)'), t.whatUrgent, run(ctx, "sourceLine(event, lookup(vnr, shard).state === 'left', '2026-11-30')"), t.sourceLink]) assert.ok(html.includes(run(ctx, 'esc')(s)), `${lang} ${state}: ${s}`);
      if (state !== 'left') assert.ok(html.includes(run(ctx, 'esc')(t.impactText_substitute)) && html.indexOf('class="group-link"><a href="group.html?g=') > 0);
      assert.doesNotMatch(html, /<details[^>]* open/);
    }
    // A past estimate is said with the date that the page opens with.
    const [ctx] = env(['medicine.js'], lang);
    ctx.event = {...LISTED, EndingDate: day(-3), last_seen: day(-1)};
    const top = run(ctx, "heroMarkup(event, 'now')");
    has(top, [run(ctx, 'copy[language].tlPast(3)').replace(/[  ]/g, ' '), run(ctx, 'copy[language].late')], lang);
  }
});

const GROUP_LINES = {
  en: ['On Fimea’s shortage list of 25 Nov 2026', '(register of 24 Nov 2026)', 'This is not a stock check. Ask your pharmacy.', 'Fimea shortage list of 25 Nov 2026. Register of 24 Nov 2026.', 'On Fimea’s shortage list', 'Not on Fimea’s shortage list'],
  fi: ['Fimean 25.11.2026 päivätyllä saatavuushäiriölistalla', '(rekisteri 24.11.2026)', 'Sivu ei näytä apteekkien varastotietoja. Kysy apteekista.', 'Fimean saatavuushäiriölista 25.11.2026. Rekisteri 24.11.2026.', 'Fimean saatavuushäiriölistalla', 'Ei Fimean saatavuushäiriölistalla']
};

test('the group page keeps its dates, its one stock line and the narrow-group warnings, with neutral marks', () => {
  const pack = (vnr, listed) => ({vnr, name: 'Testol', strength: '5 mg', pack_label: {en: '30', fi: '30'}, company: 'Firma Oy', listed, alt: !listed, link: vnr});
  for (const lang of ['en', 'fi']) {
    const [ctx] = env(['group.js'], lang);
    for (const n of [0, 1, 4]) {
      ctx.g = {heading: {substance: 'Testol', strength: '5 mg', form: 'tabletti'}, counts: {listed: 1, alternatives: n, companies: n ? 1 : 0}, alt_companies: n ? ['Firma Oy'] : [], packages: [pack('111111', true), pack('222222', false)]};
      const html = run(ctx, "code='0042'; foundMarkup(g, {snapshot_date:'2026-11-25', source_metadata:{register_date:'2026-11-24'}})");
      has(html, GROUP_LINES[lang], `${lang} ${n}`);
      assert.equal(text(html).split(GROUP_LINES[lang][2]).length - 1, 1, 'once, at the top');
      if (n < 2) has(html, [run(ctx, `copy[language].grpAlt${n}`)], `${lang} ${n}`);
      if (n) has(html, [run(ctx, "copy[language].grpAllFrom('Firma Oy')")], `${lang} ${n}`);
    }
  }
  assert.doesNotMatch(read('style.css').match(/\.grp-off\{[^}]*\}|\.pt-tag\{[^}]*\}|\.grp-mark\{[^}]*\}/g).join(''), /--ok|--green|--sub/);
});
