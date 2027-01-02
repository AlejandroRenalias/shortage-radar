// The medicine page: the order of its parts, the large date, the line of dates, how the estimate has moved, the one-line summary of the alternatives for each pack-size answer, the table split by pack size,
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
  Valid: 'K', UnavailableFrom: day(-10), EndingDate: day(30), first_seen: '2026-01-02', first_seen_after: '2025-12-30', last_seen: '2026-11-30', removed_on: null, spans: [], gaps: [],
  other_packages_count: 2, alternative_pack_size: 'same_size', same_size_alternatives: 1, other_size_alternatives: 1, same_size_holders: 1,
  end_changes: [{date: day(10), seen: '2026-01-02'}, {date: day(30), seen: '2026-02-02'}]};
const item = (vnr, name, extra = {}) => ({vnr, name, strength: '5 mg', pack_label: {en: '30 tablets', fi: '30 tablettia'}, company: name + ' Oy', ...extra});
const GROUPS = {'0042': {available: [item('022222', 'Otherol'), item('033333', 'Bigol')], short: [item('044444', 'Shortol', {listed: true})]}};
const CLASSES = {'022222': 'same', '033333': 'other', '044444': 'same'};

function page(lang, event = EVENT, groups = GROUPS, shard = {}) {
  const [ctx, get] = env(lang);
  ctx.data = {events: [event], groups, snapshot_date: '2026-11-30', generated_at: 'x', max_gap_days: 14, market: {'011111': 'yes'}, pack_sizes: {'011111': CLASSES},
    source_metadata: {register_date: '2026-11-29', kanta: {used: true, version: '2026.024', valid_from: '2026-12-01', valid_to: '2026-12-14'}}, ...shard};
  run(ctx, `vnr='${event.NordicArticleNumber}'; shard=data; render()`);
  return get('medicine').innerHTML;
}
const panel = html => html.match(/<section class="panel impact-panel"[\s\S]*?<\/section>/)[0];
const summary = html => text(panel(html).match(/<p class="impact [\s\S]*?<\/p>/)[0]).trim();
// The panel's text before anything folded.
const sections = html => panel(html).split('<h3>').slice(1).map(part => ({title: part.split('</h3>')[0], rows: [...part.split('<p class="alt-stock">')[0].matchAll(/<td role="cell" class="alt-pack"><strong>([^<]*)</g)].map(m => m[1].replace(/ /g, ' '))}));

test('the parts come in order: package, follow, date, line of dates, estimates, advice, main action, other packages, splitting, the list, closed rows', () => {
  for (const lang of ['en', 'fi']) {
    // A recent register date, so the page is not called old and has its pharmacy button; today is inside the period of the prices.
    const html = page(lang, EVENT, GROUPS, {source_metadata: {register_date: day(0)}, splitting: {'011111': 1}, prices: {'011111': 500, '022222': 600}, price_period: {from: day(-1), to: day(1)}});
    const marks = ['class="data-dated"', 'class="med-head"', 'id="follow-btn"', 'class="hero-status"', 'class="hero-date"', 'class="hero-says"', 'class="trk', 'id="story-title"', 'id="what-title"', 'class="btn stock-btn"', 'id="pharm-btn"', 'class="stock-note"', 'class="no-stock"', 'id="others-title"', 'href="#packages"', 'class="what-split"', 'id="packages"', 'class="alt-own', 'id="price-title"', 'id="det-title"', 'id="history-slot"', 'id="cal"', 'id="copy-page"', 'class="ext-link"', 'class="source-note"'];
    const at = marks.map(m => html.indexOf(m));
    assert.ok(at.every(x => x > 0), `${lang}: ${at}`);
    assert.deepEqual(at.slice().sort((a, b) => a - b), at, lang);
    for (const once of ['id="what-title"', 'id="pharm-btn"', 'id="follow-btn"', 'id="copy-page"']) assert.equal(html.split(once).length - 1, 1, `${lang}: ${once}`);
    const advice = text(html.match(/<section class="panel what"[\s\S]*?<\/section>/)[0].split('<details')[0]);
    for (const part of lang === 'fi' ? ['Kysy apteekista, onko', 'ota heti yhteys apteekkiin tai lääkäriin', 'numeroon 112'] : ['Ask your pharmacy if', 'contact your pharmacy or doctor now', 'call 112']) assert.ok(advice.includes(part), part);
    assert.doesNotMatch(html, /<details[^>]* open/);
    // The page's security rules allow no inline styles.
    assert.doesNotMatch(html, / style="/);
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

const hero = html => html.match(/<section class="med-hero[\s\S]*?<\/section>/)[0];
const opens = html => [...hero(html).matchAll(/<p class="hero-(date|says)[^"]*">([\s\S]*?)<\/p>/g)].map(m => text(m[2]).trim());
const short = (lang, iso) => lang === 'fi' ? iso.split('-').reverse().map(Number).join('.') : new Intl.DateTimeFormat('en-GB', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'}).format(Date.parse(iso)).replace('Sept', 'Sep');
const long = (lang, iso) => new Intl.DateTimeFormat(lang === 'fi' ? 'fi-FI' : 'en-GB', {day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'}).format(Date.parse(iso));

test('the card has the date that matters for each kind of notice, and says what it is', () => {
  const at = day(30), says = (change, lang = 'en') => opens(page(lang, {...EVENT, ...change}));
  assert.deepEqual(says({}), [long('en', at), 'Company’s latest estimated end. The estimate can change. It does not mean that a pharmacy has the package then.']);
  assert.deepEqual(says({}, 'fi'), [long('fi', at), 'Yrityksen viimeisin arvio päättymisestä. Arvio voi muuttua. Se ei tarkoita, että pakkausta on silloin apteekissa.']);
  // "Latest" only when there was another one.
  assert.equal(says({end_changes: [{date: at, seen: '2026-01-02'}]})[1], 'Company’s estimated end. The estimate can change. It does not mean that a pharmacy has the package then.');
  // Past, with no claim that supply returned.
  assert.match(says({EndingDate: day(-3), last_seen: day(0)})[1], /^Company’s latest estimated end\. 3 days past the estimate\. (Still listed after the company’s estimate|The estimate date has passed)\. The estimate can change\. It does not mean that a pharmacy has the package then\.$/);
  // Today: the day itself is not a promise.
  assert.match(says({EndingDate: day(0), last_seen: day(0)})[1], /^Company’s latest estimated end\. The estimated day is today\. It is not confirmed\. The estimate can change\./);
  assert.deepEqual(says({EndingDate: '', end_changes: []}), ['The company has not given an end date.']);
  // Under a date that is not the estimate, the estimate is named with its own date.
  const named = `Company’s estimated end: ${short('en', at)}. The estimate can change.`;
  assert.deepEqual(says({Valid: 'E', UnavailableFrom: day(5)}), [long('en', day(5)), `Reported start. Fimea’s list reports an upcoming shortage of this package. ${named} It does not mean that a pharmacy has the package then.`]);
  // An upcoming shortage of a package that leaves before the estimated end: the start is the large date, and the estimate is no return.
  assert.ok(says({Valid: 'E', UnavailableFrom: day(5), market_exit: day(14)})[1].endsWith(`A later estimated end does not mean that the package comes back. ${named}`));
  // The estimate is today and the package leaves tomorrow: the estimate is still not confirmed.
  assert.match(says({EndingDate: day(0), last_seen: day(0), market_exit: day(1)})[1], /The estimated day is today\. It is not confirmed\./);
  assert.match(says({market_exit: day(-1), market_left: false})[1], /^This is the day in Fimea’s register\. The data does not confirm yet that the package has left the market\. /);
  assert.match(says({Valid: 'E', UnavailableFrom: day(-5)})[1], /The reported start date has passed\. The data does not confirm that the shortage has started\./);
  assert.match(says({Valid: 'E', UnavailableFrom: day(-5), EndingDate: day(-2)})[1], /Company’s estimated end: [^.]*\. The estimate date has passed\. /);
  assert.deepEqual(says({market_exit: day(20)}), [long('en', day(20)), `The day this package leaves the market, by Fimea’s register. A later estimated end does not mean that the package comes back. ${named}`]);
  assert.match(says({market_exit: day(31)})[1], /Company’s estimated end: [^.]*\. The estimate can change\. It does not mean that a pharmacy has the package then\.$/, 'the estimate is the last day before the leaving');
  assert.deepEqual(says({market_exit: day(-20), market_left: true}), [long('en', day(-20)), `The day this package left the market, by Fimea’s register. A later estimated end does not mean that the package comes back. ${named}`]);
  // The date of leaving has its name above it, so that it is not read as the day the package comes back. No other date has such a line.
  const above = (change, lang = 'en') => (hero(page(lang, {...EVENT, ...change})).match(/<p class="hero-kind">([^<]*)<\/p><p class="hero-date">/) || [])[1];
  assert.deepEqual([above({market_exit: day(20)}), above({market_exit: day(-20), market_left: true}), above({market_exit: day(20)}, 'fi'), above({}), above({market_exit: day(60)})], ['Leaves the market', 'Left the market', 'Poistuu kaupasta', undefined, undefined]);
  assert.equal(says({market_exit: day(60)})[0], long('en', at), 'on the market after the estimate: the estimate stays');
  // Off the list: the last listing, and nothing about the estimate.
  assert.deepEqual(says({removed_on: '2026-12-01'}), ['30 November 2026', 'This package was last listed on 30 Nov 2026. Leaving the list does not show that supply returned.']);
  // Without an estimate the page says so also under another date.
  for (const change of [{Valid: 'E', UnavailableFrom: day(5)}, {market_exit: day(20)}, {removed_on: '2026-12-01'}]) assert.match(says({...change, EndingDate: '', end_changes: []})[1], /The company has not given an end date\.$/);
  // The date of the notice, only when there is one.
  assert.match(page('en', {...EVENT, Updated: '2026-11-29'}), /<p class="hero-updated">Notice updated 29 Nov 2026<\/p>/);
  assert.doesNotMatch(hero(page('en')), /hero-updated|undefined/);
});

const track = html => { const m = html.match(/<ol class="trk([^"]*)">([\s\S]*?)<\/ol>/); return m && {middle: m[1].trim(), points: [...m[2].matchAll(/<li class="trk-(\w+)[^"]*">([\s\S]*?)<\/li>/g)].map(x => ({key: x[1], words: text(x[2]).trim(), solid: (x[2].match(/is-solid/g) || []).length}))}; };

test('a medicine for animals says so under its name', () => {
  for (const [lang, words] of [['en', 'Veterinary medicines'], ['fi', 'Eläinlääkkeet']]) {
    const top = html => text(html.match(/<p class="pkg-kind">[\s\S]*?<\/p>/)[0]);
    assert.ok(top(page(lang, {...EVENT, atc: 'QN02BE01', impact: 'vet'})).includes(words), lang); assert.ok(!top(page(lang)).includes(words), lang);
  }
});

test('the line has the start, today and the estimated end in the order of time; only confirmed time is solid', () => {
  const of = (change, lang = 'en') => track(page(lang, {...EVENT, ...change})), keys = x => x.points.map(p => p.key);
  const now = of({UnavailableFrom: day(-30)});
  assert.deepEqual(now.points.map(p => p.words), [`Reported start ${short('en', day(-30))}`, `Today ${short('en', day(0))}`, `Estimated end ${short('en', day(30))}`]);
  assert.equal(now.middle, 'trk-5');
  assert.deepEqual(now.points.map(p => p.solid), [1, 1, 0], 'solid up to today, dashed after it');
  // Near an end the words keep their room.
  assert.equal(of({UnavailableFrom: day(-1)}).middle, 'trk-2'); assert.equal(of({EndingDate: day(1), UnavailableFrom: day(-300)}).middle, 'trk-8');
  const soon = of({Valid: 'E', UnavailableFrom: day(15)});
  assert.deepEqual(keys(soon), ['today', 'start', 'end']); assert.deepEqual(soon.points.map(p => p.solid), [0, 0, 0], 'an upcoming shortage is not confirmed');
  assert.deepEqual(keys(of({EndingDate: day(-3)})), ['start', 'end', 'today']);
  // An estimate or a start that is today is one point, with the line up to it solid.
  const due = of({EndingDate: day(0)}); assert.deepEqual(keys(due), ['start', 'end']); assert.deepEqual(due.points.map(p => p.solid), [1, 1]); assert.match(due.points[1].words, /^Estimated end · Today /);
  assert.deepEqual(keys(of({UnavailableFrom: day(0)})), ['start', 'end']);
  // With only two points both stay, so that the start is still on the page.
  assert.deepEqual(keys(of({UnavailableFrom: day(0), EndingDate: '', end_changes: []})), ['start', 'today']);
  assert.deepEqual(keys(of({EndingDate: '', end_changes: []})), ['start', 'today']);
  assert.equal(of({UnavailableFrom: '', EndingDate: '', end_changes: []}), null);
  const left = of({removed_on: '2026-12-01', UnavailableFrom: '2026-10-01', EndingDate: '2026-12-20'});
  assert.deepEqual(left.points.map(p => p.words), ['Reported start 1 Oct 2026', 'Last listed 30 Nov 2026', 'Estimated end 20 Dec 2026']);
});

test('the other packages stand beside a card with bars, and under it when the card is short; splitting is always under it', () => {
  const place = (change, shard = {}) => { const html = page('en', {...EVENT, ...change}, GROUPS, {splitting: {'011111': 1}, ...shard}), under = html.indexOf('<div class="med-more">'), at = mark => html.indexOf(mark) > under ? 'under' : 'beside'; return [at('id="others-title"'), at('class="what-split"')]; };
  assert.deepEqual(place({}), ['beside', 'under']); assert.deepEqual(place({end_changes: EVENT.end_changes.slice(1)}), ['under', 'under']);
});

const story = html => (html.match(/<(section|div) class="story[\s\S]*?<\/\1>/) || [''])[0];
const bars = html => [...story(html).matchAll(/<li class="story-row([^"]*)">([\s\S]*?)<\/li>/g)].map(m => ({kind: m[1].trim(), words: text(m[2]).trim(), width: Number(m[2].match(/class="story-bar" width="([\d.]+)%"/)[1])}));
const items = html => [...story(html).matchAll(/<li class="story-item([^"]*)">([\s\S]*?)<\/li>/g)].map(m => ({kind: m[1].trim(), words: text(m[2]).trim()}));

test('the bars run from the reported start to each estimate on one scale; the list has the same dates, the latest first', () => {
  const event = {...EVENT, UnavailableFrom: day(-50), end_changes: [{date: day(0), seen: day(-50)}, {date: day(25), seen: day(-20)}, {date: day(50), seen: day(-3)}], EndingDate: day(50)};
  const html = page('en', event);
  assert.deepEqual(bars(html).map(r => [r.kind, r.width]), [['', 50], ['', 75], ['is-last is-now', 100]]);
  assert.deepEqual([...story(html).matchAll(/class="story-first" x1="([\d.]+)%" x2="([\d.]+)%"/g)].map(m => [m[1], m[2]]), [['50', '50'], ['50', '50'], ['50', '50']], 'one line at the end of the first estimate');
  assert.match(bars(html)[0].words, new RegExp(`^First estimate seen .* ${short('en', day(0))}$`)); assert.match(bars(html)[1].words, /^Revised seen /); assert.match(bars(html)[2].words, /^Latest seen /);
  assert.deepEqual(items(html).map(r => r.words.split(' · ')[0]), [`${short('en', day(50))} Latest estimate`, `${short('en', day(25))} Previous estimate`, `${short('en', day(0))} First estimate`, `${short('en', day(-50))} Reported start`]);
  assert.match(text(story(html)), /^ ?The estimate moved twice The latest estimate is 25 days later than the previous one\./);
  assert.match(text(story(html)), /The thin line marks the first of these estimates\./);
  assert.match(text(story(html)), /The dashed line above shows the time still ahead\./);
  assert.equal(bars(page('en', {...event, Valid: 'E', UnavailableFrom: day(5)}))[2].kind, 'is-last is-soon');
  assert.match(text(story(page('fi', event))), /Arvio on siirtynyt kahdesti Viimeisin arvio on 25 päivää myöhempi kuin edellinen\./);
  // Moved to an earlier day; one day; a past estimate has no time ahead.
  const back = page('en', {...event, end_changes: [{date: day(-1), seen: day(-20)}, {date: day(-2), seen: day(-10)}], EndingDate: day(-2)});
  assert.match(text(story(back)), /The estimate moved once The latest estimate is 1 day earlier than the previous one\./); assert.doesNotMatch(story(back), /still ahead/);
  // The company took its estimate back: no line is the present one, and nothing is called the latest.
  const gone = page('en', {...event, EndingDate: '', end_changes: [...event.end_changes, {date: '', seen: day(-2)}]});
  assert.deepEqual(bars(gone).map(r => r.kind), ['', '', '']); assert.match(text(story(gone)), /^ ?Earlier estimates /); assert.doesNotMatch(text(story(gone)), /Latest|latest|Previous/);
  // An estimate before the reported start still has a bar to see.
  assert.equal(bars(page('en', {...event, UnavailableFrom: day(10)}))[0].width, 1);
});

test('a package that leaves the market before its estimated end: the lines end with the date of leaving, and no estimate looks like a return', () => {
  const of = (change, lang = 'en') => page(lang, {...EVENT, market_exit: day(14), ...change}), html = of({});
  assert.deepEqual(track(html).points.map(p => p.words).slice(1), [`Today ${short('en', day(0))}`, `Leaves the market ${short('en', day(14))}`]);
  assert.deepEqual(items(html).map(r => r.kind), ['is-last is-now', '', '', 'is-start']); assert.equal(items(html)[0].words, `${short('en', day(14))} Leaves the market`);
  assert.deepEqual(bars(html).map(r => r.kind), ['', '']);
  const gone = of({market_exit: day(-5), market_left: true}, 'fi');
  assert.match(track(gone).points.map(p => p.words).join(), /Poistui kaupasta/); assert.match(items(gone)[0].words, /Poistui kaupasta$/);
  // A day of leaving that has passed without the register saying so has a neutral name, and no dashed line is promised.
  const due = of({market_exit: day(-1)}); assert.equal(track(due).points[1].words, `Day of leaving the market ${short('en', day(-1))}`); assert.match(due, /hero-kind">Day of leaving the market</);
  assert.match(text(story(html)), /still ahead/); assert.doesNotMatch(text(story(due)), /still ahead/);
  const soon = of({Valid: 'E', UnavailableFrom: day(5)}); assert.deepEqual(track(soon).points.map(p => p.key), ['today', 'start', 'end']); assert.equal(track(soon).points[2].words, `Leaves the market ${short('en', day(14))}`);
  assert.deepEqual(items(soon).map(r => r.kind), ['is-last is-soon', '', '', 'is-start']);
  // It stays on the market until after the estimate, or it is off the list: as before.
  for (const change of [{market_exit: day(60)}, {removed_on: '2026-12-01'}]) assert.doesNotMatch(track(of(change)).points.map(p => p.words).join() + items(of(change)).map(r => r.words).join(), /market/);
});

test('where nobody looked, the page does not say that it knows every move or the first estimate', () => {
  const gap = {from: day(-300), to: day(-100), days: 200}, event = {...EVENT, UnavailableFrom: day(-310), gaps: [gap], end_changes: [{date: day(-250), seen: day(-300)}, {date: day(30), seen: day(-100)}]};
  assert.match(text(story(page('en', event))), /The estimate moved at least once/);
  assert.ok(text(story(page('en', event))).includes(`Not observed between ${short('en', gap.from)} and ${short('en', gap.to)}.`));
  const early = page('en', {...event, gaps: [], listed_at_first_capture: true});
  assert.match(text(story(early)), /The estimate moved at least once/); assert.match(bars(early)[0].words, /^First recorded seen /); assert.doesNotMatch(story(early), /First estimate/);
  // First seen after a stretch without captures; a file that does not tell the limit; and the limit itself, which is still short.
  const two = change => page('en', {...EVENT, ...change});
  for (const html of [two({first_seen_after: '2025-06-01'}), two({first_seen_after: null}), page('en', EVENT, GROUPS, {max_gap_days: undefined})]) { assert.match(story(html), /moved at least once/); assert.match(bars(html)[0].words, /^First recorded/); }
  assert.match(story(two({first_seen_after: '2025-12-19'})), /The estimate moved once/); assert.match(story(two({first_seen_after: '2025-12-18'})), /moved at least once/);
  // Taken back and given again with the same date is a change; what a wide screen shows nowhere else stays in the list.
  const again = two({end_changes: [{date: day(30), seen: '2026-01-02'}, {date: '', seen: '2026-02-02'}, {date: day(30), seen: '2026-03-02'}]});
  assert.doesNotMatch(story(again), /We have not seen the estimate change/);
  assert.match(two({EndingDate: '', end_changes: [{date: day(30), seen: '2026-01-02'}, {date: '', seen: '2026-02-02'}]}), /story-list is-only/); assert.match(two({UnavailableFrom: ''}), /story-list is-only/); assert.doesNotMatch(two({}), /is-only/);
  // An upcoming notice whose start has passed: the dashed line is not only time ahead.
  assert.doesNotMatch(story(two({Valid: 'E', UnavailableFrom: day(-5)})), /still ahead/); assert.match(story(two({Valid: 'E', UnavailableFrom: day(5)})), /still ahead/);
  // One estimate: what we saw, not that the company never changed it. No bars, and the list has the two dates.
  const one = page('en', {...EVENT, end_changes: EVENT.end_changes.slice(1)});
  assert.equal(bars(one).length, 0); assert.match(text(story(one)), /We have not seen the estimate change\./); assert.equal(items(one).length, 2);
  // Off the list: the last estimate, not a current one.
  const left = page('en', {...EVENT, removed_on: '2026-12-01'});
  assert.deepEqual(bars(left).map(r => r.kind), ['', 'is-last']); assert.match(bars(left)[1].words, /^Last estimate/); assert.doesNotMatch(story(left), /still ahead/);
});

test('beside the card one sentence tells of the other packages and leads to the list; without a list the whole answer stands there', () => {
  const side = (change = {}, groups = GROUPS, shard = {}, lang = 'en') => text((page(lang, {...EVENT, ...change}, groups, shard).match(/<section class="panel others"[\s\S]*?<\/section>/) || [''])[0]).trim();
  assert.equal(side(), 'Other packages 1 in this pack-size class has no reported shortage. Compare packages');
  assert.equal(side({}, GROUPS, {}, 'fi'), 'Muut pakkaukset 1 pakkauksella tässä pakkauskokoluokassa ei ole ilmoitettua häiriötä. Vertaa pakkauksia');
  assert.match(side({other_packages_count: 3}), /At least 1 in this pack-size class/);
  assert.match(side({}, GROUPS, {prices: {'011111': 500}, price_period: {from: day(-1), to: day(1)}}), /Compare packages and prices$/);
  assert.match(side({alternative_pack_size: 'other_size_only', same_size_alternatives: 0, other_size_alternatives: 2}), /None in the same pack-size class · 2 in other/);
  assert.match(side({impact: 'no_alternative', alternative_pack_size: 'none', other_packages_count: 0}, {'0042': {available: [], short: GROUPS['0042'].short}}), /passes the shortage check\. This does not mean there is no treatment\./);
  const alone = page('en', {...EVENT, impact: 'nogroup', substitution_group: '', alternative_pack_size: 'unknown', other_packages_count: 0}, {});
  assert.doesNotMatch(alone, /href="#packages"|class="panel others"/); assert.equal(alone.split('id="packages"').length - 1, 1);
});

test('this package stands above the others with its own state and price', () => {
  const own = (change = {}, shard = {}) => (page('en', {...EVENT, ...change}, GROUPS, shard).match(/<div class="alt-own[\s\S]*?<\/div>/) || [''])[0];
  assert.match(own(), /^<div class="alt-own is-short">/);
  assert.match(text(own()), /Testol 5 mg .*This package.*Reported shortage/);
  assert.doesNotMatch(own(), /€/);
  assert.match(own({Valid: 'E', UnavailableFrom: day(5)}), /is-soon[\s\S]*Reported as upcoming/);
  assert.match(own({}, {prices: {'011111': 500}, price_period: {from: day(-1), to: day(1)}}), /<span class="alt-price" data-price>€5\.00<\/span>/);
  assert.equal((page('en', {...EVENT, impact: 'nogroup', substitution_group: '', alternative_pack_size: 'unknown'}, {}).match(/alt-own/) || []).length, 0, 'nothing to compare with');
});

test('the market line says what the register marks: under the date unless it is on the market, then in the details; the page says once that it does not show stock', () => {
  const line = (lang, state, extra = {}) => text(page(lang, EVENT, GROUPS, {market: state ? {'011111': state} : {}, ...extra}).match(/<(span|p) class="(?:note |hero-line )?market-line">[\s\S]*?<\/\1>/)[0]).trim();
  assert.equal(line('fi', 'yes'), 'Perusrekisteri 29.11.2026: merkitty kaupan olevaksi.');
  for (const state of ['yes', 'no', '']) assert.equal(hero(page('en', EVENT, GROUPS, {market: {'011111': state}})).includes('market-line'), state !== 'yes', state);
  // One sentence for the whole page, with the advice, whatever the register says and also when there is no table.
  for (const [lang, sentence] of [['fi', 'Saatavuustutka ei näytä apteekkien varastotietoja.'], ['en', 'Shortage Radar does not show pharmacy stock.']]) {
    for (const event of [EVENT, {...EVENT, removed_on: '2026-12-01'}, {...EVENT, atc: 'QN02BE01', impact: 'vet'}]) {
      for (const state of ['yes', 'no', '']) {
        const html = page(lang, event, GROUPS, {market: state ? {'011111': state} : {}});
        assert.equal(html.split(sentence).length - 1, 1, `${lang} ${state}`);
        assert.match(html, new RegExp(`<p class="stock-note">[^<]*<span class="no-stock">${sentence}</span></p>`), 'with the advice');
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
  const leaves = (lang, state, date) => (opened => opened && text(opened[1]))(hero(page(lang, EVENT, GROUPS, {market: {'011111': state}, leaves: {'011111': date}})).match(/<p class="hero-line">([^<]*)<\/p>/));
  assert.equal(leaves('en', 'yes', '2027-01-01'), 'By Fimea’s register, this package leaves the market on 1 Jan 2027.');
  assert.equal(leaves('fi', 'yes', '2027-01-01'), 'Fimean rekisterin mukaan pakkaus poistuu kaupasta 1.1.2027.');
  assert.equal(leaves('en', 'no', '2027-01-01'), null); assert.equal(leaves('en', 'yes', 'soon'), null);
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

test('a long name in a row breaks after a slash, and a strength does not', () => {
  const html = page('en', {...EVENT, name: 'Amlo/Valsa <b>', strength: '10 mg/5 ml'}, {'0042': {available: [item('022222', 'Testo/Sterol')], short: []}});
  assert.match(html, /<strong>Testo\/<wbr>Sterol/); assert.match(html, /<strong>Amlo\/<wbr>Valsa &lt;b&gt;/);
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

test('an ended package has no alternatives', () => {
  const left = page('fi', {...EVENT, removed_on: '2026-12-01'});
  assert.doesNotMatch(left, /impact-panel|price-title/);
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
    const html = soft(page(lang, {...EVENT, form}, GROUPS, {forms})), top = html.match(/<p class="pkg-kind"><span>([\s\S]*?)<\/span><\/p>/)[1], button = html.match(/<small id="follow-form" class="sr-only">([\s\S]*?)<\/small>/)[1];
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

test('the advice says whether the tablet can be split, with the source, and nothing without an answer', () => {
  const row = (lang, n) => { const found = page(lang, EVENT, GROUPS, n === undefined ? {} : {splitting: {'011111': n}}).match(/<div class="what-split">[\s\S]*?<\/div>/); return found && text(found[0]).trim(); };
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
