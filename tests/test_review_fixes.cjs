// Fixes from the full-site review: reported dates and status (C1), reasons per package (C2), no "only a doctor decides" (C3),
// listing periods (C4), what following and searching send (C5), package counts (C6) and two separate company counts (B5).
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const read = name => fs.readFileSync('site/' + name, 'utf8');
function env(script, lang = 'en') {
  const document = {getElementById: () => null, documentElement: {dataset: {}, classList: {add() {}, remove() {}}}, querySelector: () => null, querySelectorAll: () => []};
  const ctx = vm.createContext({Intl, Date, URLSearchParams, document, navigator: {language: 'en'}, localStorage: {getItem: () => null, setItem() {}}, fetch: () => new Promise(() => {}), location: {search: ''}});
  vm.runInContext([read('i18n.js'), read('lib.js'), script ? read(script) : ''].join('\n'), ctx);
  vm.runInContext(`language='${lang}'`, ctx);
  return ctx;
}
const copyOf = ctx => vm.runInContext('copy', ctx);
// A notice that the capture lists as not started (Valid E) with a reported start of 4 Dec.
const upcoming = {NordicArticleNumber: '131443', name: 'Aprepitant', Valid: 'E', UnavailableFrom: '2026-12-04', EndingDate: '2027-01-15', last_seen: '2026-12-01', atc: 'A04'};
const BEFORE = Date.UTC(2026, 11, 2), AFTER = Date.UTC(2026, 11, 5);

test('C1: an upcoming notice does not become a shortage when its reported start passes, and there is no countdown', () => {
  const ctx = env();
  assert.equal(ctx.statusOf(upcoming, AFTER), 'soon');
  for (const now of [BEFORE, AFTER]) {
    const card = ctx.pkgCard(upcoming, now), line = ctx.timelineMarkup(upcoming, false);
    assert.doesNotMatch(card, /Shortage now|Expected back|in \d+ days?|\d+ days? ago/);
    assert.doesNotMatch(line, /Starts (in|today)/);
    assert.match(card, /<dt>Company’s estimated end<\/dt>/);
    assert.match(card, /<dt>Expected start<\/dt>/);
  }
  assert.doesNotMatch(ctx.pkgCard(upcoming, BEFORE), /start date has passed/);
  // The card has the short label; the sentence about what it means is on the page, once.
  assert.match(ctx.pkgCard(upcoming, AFTER), /<small>The reported start date has passed<\/small>/);
  assert.doesNotMatch(ctx.pkgCard(upcoming, AFTER), /does not confirm/);
  const model = ctx.timelineModel(upcoming, AFTER);
  assert.equal(model.status, 'soon'); assert.equal(model.startPassed, true); assert.equal(model.daysSinceStart, null);
  // A notice that the capture lists as started is still a reported shortage.
  assert.equal(ctx.statusOf({...upcoming, Valid: 'K', UnavailableFrom: '2026-11-01'}, AFTER), 'now');
  for (const lang of ['en', 'fi']) assert.doesNotMatch(copyOf(env())[lang].medNow, /is short now|saatavuudessa on nyt/);
});

test('C1: the home card names an upcoming notice as upcoming and credits both dates to the report', () => {
  const ctx = env('patient.js');
  vm.runInContext("snapshotDate='2026-12-01'", ctx);
  const html = ctx.cardMarkup({state: 'shortage', e: {...upcoming, UnavailableFrom: '2099-01-01', EndingDate: '2099-02-01'}}, 0);
  assert.match(html, /Fimea lists an upcoming shortage\./);
  assert.match(html, /<dt>Expected start<\/dt>[\s\S]*<dt>Company’s estimated end<\/dt>/);
  const started = ctx.cardMarkup({state: 'shortage', e: {...upcoming, Valid: 'K', UnavailableFrom: '2026-01-01'}}, 0);
  assert.match(started, /Fimea lists a shortage\.[\s\S]*<dt>Reported start<\/dt>/);
});

test('C2: each other package states why it does not meet the check; none is called short too', () => {
  const item = (vnr, extra) => ({vnr, name: 'Medicine ' + vnr, strength: '80 mg', pack_label: {en: '2', fi: '2'}, company: 'X', ...extra});
  const groups = {'0042': {available: [], short: [item('000002', {listed: true}), item('000003', {listed: true, upcoming_start: '2026-12-04'}), item('000004', {listed: false})]}};
  const html = env('medicine.js').impactMarkup({NordicArticleNumber: '000001', atc: 'A04', substitution_group: '0042', impact: 'no_alternative', other_packages_count: 0}, groups);
  assert.doesNotMatch(html, /short too|>Short in the register</i);
  assert.deepEqual([...html.matchAll(/class="st (?:short|soon)">([^<]*)</g)].map(m => m[1]),
    ['On Fimea’s shortage list', 'Listed as upcoming, reported start 4 Dec 2026', 'Shortage flag in the register']);
  assert.doesNotMatch(env('medicine.js', 'fi').impactMarkup({NordicArticleNumber: '000001', atc: 'A04', substitution_group: '0042', impact: 'no_alternative'}, groups), /Saatavuushäiriö myös|muiden pakkausten saatavuudessa/);
});

test('C3: no "only a doctor decides", no two-tablet example, ask the pharmacist or prescriber', () => {
  const copy = copyOf(env()), about = require('node:child_process').execFileSync('python', ['-c',
    "import sys;sys.path.insert(0,'scripts');from pages import render_pages;sys.stdout.buffer.write(render_pages(1)['about.html'].encode('utf-8'))"], {encoding: 'utf8'});
  for (const lang of ['en', 'fi']) for (const key of ['impactText_no_alternative', 'impactText_nogroup', 'aboutImpact_nogroup', 'impactCaveat3']) {
    assert.doesNotMatch(copy[lang][key], /doctor’s decision|päättää lääkäri|10 mg|cannot change|ei voi itse/, `${lang} ${key}`);
    assert.match(copy[lang][key], lang === 'en' ? /pharmacist/i : /apteek/i, `${lang} ${key}`);
  }
  assert.doesNotMatch(about, /doctor’s decision|two 10 mg tablets|pharmacy cannot change the medicine/);
  assert.match(about, /ask your pharmacist or prescriber what options are possible/);
});

test('C4: the history counts observed listing periods, not company reports', () => {
  const copy = copyOf(env());
  assert.equal(copy.en.histLTimes, 'Observed listing periods');
  assert.equal(copy.fi.histLTimes, 'Havaitut listausjaksot');
  assert.equal(copy.en.histTimes(2), 'At least 2');
  assert.match(copy.en.histTimesNote, /not a count of company reports/);
});

test('C5: following and searching say what the browser asks the site host for', () => {
  const copy = copyOf(env());
  for (const key of ['followNote', 'privacyText', 'myEmptyIntro']) {
    assert.match(copy.en[key], /browser/, key); assert.match(copy.en[key], /public package data/, key);
    assert.match(copy.fi[key], /selai/, key); assert.match(copy.fi[key], /pakkaustietotiedostoja/, key);
  }
  assert.match(copy.en.privacyText, /search link[^.]*contains the search text/);
  assert.match(copy.fi.privacyText, /hakulinkki sisältää hakutekstin/);
});

test('C6: the veterinary count is a count of packages', () => {
  const copy = copyOf(env());
  assert.equal(copy.en.triageVet(39), 'Also on the list: 39 veterinary medicine packages.');
  assert.equal(copy.en.triageVet(1), 'Also on the list: 1 veterinary medicine package.');
  assert.equal(copy.fi.triageVet(39), 'Listalla on lisäksi 39 eläinlääkepakkausta.');
  assert.equal(copy.fi.triageVet(1), 'Listalla on lisäksi 1 eläinlääkepakkaus.');
});

test('B5: the company row gives two separate counts, never one as a share of the other', () => {
  const copy = copyOf(env());
  assert.equal(copy.en.rsConOf('65', '352'), '65 on the list; 352 marked as marketed in the register');
  assert.doesNotMatch(copy.fi.rsConOf('65', '352'), /\/|pakkauksesta/);
  assert.match(copy.en.rsConNote, /not a share/);
});

test('no countdown for a past estimate: every past, today, future and missing date, for started (K) and upcoming (E) notices', () => {
  const NOW = Date.UTC(2026, 11, 17), day = {past: '2026-12-16', today: '2026-12-17', future: '2026-12-18', none: ''};
  for (const lang of ['en', 'fi']) {
    const ctx = env(null, lang), t = copyOf(ctx)[lang];
    for (const Valid of ['K', 'E']) for (const start of ['past', 'today', 'future']) for (const end of ['past', 'today', 'future', 'none']) {
      const e = {NordicArticleNumber: '010550', Valid, UnavailableFrom: day[start], EndingDate: day[end], last_seen: '2026-12-02'};
      const where = `${lang} ${Valid} start ${start} end ${end}`, model = ctx.timelineModel(e, NOW);
      assert.equal(model.daysToEstimate, {past: null, today: 0, future: 1, none: null}[end], where);
      assert.ok(model.daysPastEstimate === null || model.daysPastEstimate > 0, where);
      // The page's clock is fixed at NOW for the markup.
      vm.runInContext(`todayUTC = () => ${NOW}`, ctx);
      const html = ctx.timelineMarkup(e, false);
      assert.doesNotMatch(html, /[-−]\d+ (days?|päivä)/, where);
      assert.equal(html.includes(t.tlRemaining(0)) || html.includes(t.tlRemaining(1)), end === 'today' || end === 'future', where);
      if (end === 'past' && model.status === 'soon') {
        assert.ok(html.includes(`<small>${t.estimatePassed}</small>`), where);
        assert.doesNotMatch(html, /seg-over|late-flag|is-late/, where);
        assert.ok(!html.includes(t.late), where);
      }
      if (end !== 'past') assert.ok(!html.includes(t.estimatePassed), where);
    }
  }
});
