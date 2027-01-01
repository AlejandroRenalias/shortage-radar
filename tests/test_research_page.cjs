// The research page (site/research.js): the question menu, the checks of the file and the texts.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const ctx = vm.createContext({Intl, Date, URLSearchParams});
vm.runInContext(read('i18n.js') + '\n' + read('lib.js') + '\n' + read('research.js'), ctx);
const run = code => vm.runInContext(code, ctx);

// A small DOM: enough for the page, which builds its elements with createElement, textContent and setAttribute.
class Node {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.own = ''; this.className = ''; this.hidden = false; this.on = {}; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
  addEventListener(name, f) { this.on[name] = f; }
  appendChild(n) { this.kids.push(n); return n; }
  get children() { return this.kids; }
  insertBefore(n, next) { this.kids.splice(next ? this.kids.indexOf(next) : this.kids.length, 0, n); return n; }
  replaceChild(n, old) { this.kids.splice(this.kids.indexOf(old), 1, n); return old; }
  replaceChildren() { this.kids = []; this.own = ''; }
  contains(n) { return n === this || this.all().includes(n); }
  querySelectorAll() { return this.find('details').filter(n => n.open); }   // the page asks only for details[open]
  set textContent(v) { this.kids = []; this.own = String(v); }
  get textContent() { return this.own + this.kids.map(k => k.textContent).join(' '); }
  all() { return this.kids.flatMap(k => [k, ...k.all()]); }
  find(tag) { return this.all().filter(n => n.tag === tag); }
  byClass(c) { return this.all().filter(n => n.className.split(' ').includes(c)); }
}
const doc = {root: new Node('div'), createElement: t => new Node(t), getElementById: id => id === 'research' ? doc.root : doc.root.all().find(n => n.attrs.id === id) || null,
  querySelectorAll: selector => doc.root.byClass(selector.slice(1))};
ctx.document = doc;

const item = (vnr, extra) => Object.assign({vnr, name: {fi: 'Ketiapiini', en: 'Quetiapine'}, strength: '50 mg', form: 'depottabletti', packs: 1}, extra);
const rows = (n, extra) => Array.from({length: n}, (_, i) => item(String(100000 + i), extra));
function sample() {
  return {
    v: 2, archive_start: '2024-11-18', snapshot_date: '2026-12-05', source_metadata: {}, generated_at: '2026-12-05T05:00:00+00:00', last_checked: null, kanta: {version: '2026.024'},
    a: {count: 7, total: 40, rows: rows(7, {end: '2027-04-19'})},
    b: {n: 100, within: 54, within_after: 40, later: 40, later_listed: 25, earlier: 6, median_late: 35, from: '2026-09-15', to: '2026-11-21', first_capture: '2026-09-15', last_capture: '2026-12-05'},
    d: {first_capture: '2026-09-15', last_capture: '2026-12-05', median: 47, lower: 41, upper: 53, periods: 1200, ended: 545, listed_age: 94,
        groups: [{code: 'C', median: 43, lower: 33, upper: 59, periods: 169, listed: 82}, {code: 'J', median: 63, lower: 30, upper: 92, periods: 89, listed: 52}, {code: 'N', median: 56, lower: 41, upper: null, periods: 299, listed: 185}]},
    e: {count: 8, now: 6, median_away: 28, first_capture: '2026-09-15', last_capture: '2026-12-05', days: 81, unlisted: 1,
        rows: [item('400000', {times: 3, now: false, since: '2026-10-27'}), item('400001', {packs: 2, times: 2, now: true, since: '2026-12-04'}), ...rows(5, {times: 2, now: true, since: '2026-12-01'}).slice(0, 4)]},
    c: {from: '2026-11-28', to: '2026-12-05', days: 7, new: 3, left: 2, upcoming: 1, reached: 1, new_unlisted: 0, left_unlisted: 0,
        new_rows: [item('200000', {date: '2026-12-08', upcoming: true, no_other: true}), item('200001', {packs: 2, date: '2026-11-30', upcoming: false, no_other: false})],
        left_rows: [item('300000', {date: '2026-12-05', reached: true}), item('300001', {date: '2026-12-05', reached: false})]},
  };
}
const clone = x => JSON.parse(JSON.stringify(x));
const nb = s => s.replace(/ /g, ' ').replace(/\s+/g, ' ').trim();

// `moves` is the answer for r/date-moves.json: its content, nothing for a file that is not there, or 'held' for no answer yet (`pending`).
// `next` is the same for r/next-listed.json, and `back` for r/came-back.json.
// `dates` is the same for r/end-dates.json, but nothing stands for a good file that counts every listing, and 'none' for a file that is not there.
async function flow(answer, lang = 'en', moves, end, next, back, dates) {
  const pending = {};
  if (dates === undefined) dates = {v: 1, generated_at: answer.generated_at, uncertain: answer.b ? 0 : null};
  doc.root = new Node('div'); doc.root.textContent = 'LOADING';
  ctx.fetch = url => new Promise((resolve, reject) => { pending[url] = {resolve, reject}; });
  run(`language='${lang}'; data=null; ready=false; open=''; renderChrome = () => {}`);
  run('loadResearch()');
  const before = doc.root.textContent;
  if (moves === 'held') {} else if (moves) pending['r/date-moves.json'].resolve({ok: true, json: () => Promise.resolve(moves)});
  else pending['r/date-moves.json'].resolve({ok: false});
  if (end === 'held') {} else if (end) pending['r/left-end.json'].resolve({ok: true, json: () => Promise.resolve(end)});
  else pending['r/left-end.json'].resolve({ok: false});
  if (next === 'held') {} else if (next) pending['r/next-listed.json'].resolve({ok: true, json: () => Promise.resolve(next)});
  else pending['r/next-listed.json'].resolve({ok: false});
  if (back === 'held') {} else if (back) pending['r/came-back.json'].resolve({ok: true, json: () => Promise.resolve(back)});
  else pending['r/came-back.json'].resolve({ok: false});
  if (dates === 'held') {} else if (dates !== 'none') pending['r/end-dates.json'].resolve({ok: true, json: () => Promise.resolve(dates)});
  else pending['r/end-dates.json'].resolve({ok: false});
  if (answer === 'reject') pending['r/summary.json'].reject(new Error('network'));
  else if (answer === 'status') pending['r/summary.json'].resolve({ok: false});
  else pending['r/summary.json'].resolve({ok: true, json: () => Promise.resolve(answer)});
  await new Promise(r => setTimeout(r, 5));
  return {before, pending, requests: Object.keys(pending), root: doc.root, text: nb(doc.root.textContent)};
}
const buttons = () => doc.root.byClass('rs-q');
const panels = () => doc.root.byClass('rs-panel');
const state = () => [buttons().map(b => b.attrs['aria-expanded']).join(), panels().map(p => p.hidden).join()];

test('the menu has a real button for each question, and one answer is open at a time', async () => {
  const f = await flow(sample());
  assert.deepEqual(f.requests.sort(), ['r/came-back.json', 'r/date-moves.json', 'r/end-dates.json', 'r/left-end.json', 'r/next-listed.json', 'r/summary.json']);
  assert.equal(f.before, 'LOADING');
  assert.equal(buttons().length, 5);
  for (const [i, b] of buttons().entries()) {
    assert.equal(b.tag, 'button');
    assert.equal(b.attrs.type, 'button');
    const panel = panels()[i];
    assert.equal(b.attrs['aria-controls'], panel.attrs.id);
    assert.equal(panel.attrs['aria-labelledby'], panel.kids[0].attrs.id);
    assert.equal(panel.kids[0].tag, 'h2');
  }
  assert.equal(f.root.find('nav')[0].attrs['aria-label'], 'Questions');
  assert.deepEqual(state(), ['true,false,false,false,false', 'false,true,true,true,true']);
  buttons()[2].on.click();
  assert.deepEqual(state(), ['false,false,true,false,false', 'true,true,false,true,true']);
  buttons()[2].on.click();                                              // the open one stays open
  assert.deepEqual(state(), ['false,false,true,false,false', 'true,true,false,true,true']);
  buttons()[3].on.click();
  assert.deepEqual(state(), ['false,false,false,true,false', 'true,true,true,false,true']);
  // The open question stays open when the language changes.
  run("language='fi'; render()");
  assert.deepEqual(state(), ['false,false,false,true,false', 'true,true,true,false,true']);
  assert.deepEqual(doc.root.byClass('rs-qn').map(n => nb(n.textContent)), ['7', '54 %', '3 / 2', '7 vk', '8']);
});

test('the address can name the question to open', async () => {
  ctx.location = {hash: '#end-dates'};
  await flow(sample());
  assert.deepEqual(state(), ['false,true,false,false,false', 'true,false,true,true,true']);
  ctx.location = {hash: '#come-back'};
  await flow(sample());
  assert.deepEqual(state(), ['false,false,false,false,true', 'true,true,true,true,false']);
  ctx.location = {hash: '#nothing'};
  await flow(sample());
  assert.deepEqual(state(), ['true,false,false,false,false', 'false,true,true,true,true']);
  delete ctx.location;
});

test('a question that the file does not answer is not in the menu, and no placeholder stands for it', async () => {
  const d = sample(); d.a = null; d.kanta = null;
  let f = await flow(d);
  assert.equal(buttons().length, 4);
  assert.deepEqual(state(), ['true,false,false,false', 'false,true,true,true']);
  assert.doesNotMatch(f.text, /no other pack outside|Kela/);
  assert.equal(buttons().length, 4);
  d.b = null; d.d = null;
  f = await flow(d);
  assert.equal(buttons().length, 2);
  assert.doesNotMatch(f.text, /How long until a package leaves the list/);
  d.c = null; d.e = null;
  f = await flow(d);
  assert.match(f.text, /The answers cannot be shown now/);
});

test('the answers: first five rows, the rest behind Show all, a note of what is counted, and links to the packages', async () => {
  const f = await flow(sample());
  const [a, b, c, dd, ee] = panels();
  const lists = a.byClass('rs-rows');
  assert.deepEqual(lists.map(l => l.kids.length), [5, 2]);
  assert.equal(a.byClass('rs-more')[0].kids[0].textContent, 'Show all 7');
  assert.equal(a.byClass('rs-name')[0].attrs.href, 'medicine.html?vnr=100000');
  assert.match(nb(a.textContent), /For 7 of the 40 medicines with an ongoing shortage/);
  assert.match(nb(a.textContent), /This does not mean that no pharmacy has it/);
  assert.match(nb(a.textContent), /19 Apr 2027/);
  assert.match(nb(b.textContent), /Of the listings counted, 54% left the list within 2 weeks of the first estimated end date that the archive shows, before or after it\./);
  // The rule comes before the figure, and the title does not promise to measure whether the dates hold.
  assert.ok(nb(b.textContent).indexOf('Fimea removes a notice automatically after its estimated end date') < nb(b.textContent).indexOf('54%'));
  assert.match(nb(b.textContent), /How long after the estimated end date do notices leave the list\?/);
  assert.doesNotMatch(nb(b.textContent), /hold\?/);
  assert.match(nb(b.textContent), /Fimea removes a notice automatically after its estimated end date\. Leaving the list does not prove that the medicine is available again\./);
  assert.match(nb(b.textContent), /at least 40 of these left only after the date had passed/);
  assert.equal(b.find('a').length, 0);                                  // totals only: nothing is named
  assert.match(nb(c.textContent), /3 packages were new on the list and 2 left it/);
  assert.match(nb(c.textContent), /starts 8 Dec/);
  assert.match(nb(c.textContent), /no other pack found outside the list/);
  assert.doesNotMatch(nb(c.textContent), /estimated end date/);
  assert.match(nb(c.textContent), /Leaving the list does not prove that supply returned/);
  assert.doesNotMatch(nb(c.textContent), /does not give their strength/);
  for (const p of panels()) assert.equal(p.byClass('rs-how').length, 1);
  // D: the median in weeks with its range, the ongoing shortages said to be included, the groups in the order of the file, none of them ranked or linked.
  assert.match(nb(dd.textContent), /In half of the shortages, the package leaves the list within about 7 weeks of the reported start \(95% range: 6–8 weeks\)/);
  assert.match(nb(dd.textContent), /half of them have lasted at least 13 weeks so far/);
  // Leaving the list is all that the captures show: the word "ended" in the method is explained so.
  assert.doesNotMatch(nb(dd.textContent), /shortages end|still going/i); assert.match(nb(dd.textContent), /An ended shortage here means that the package left the list/); assert.match(nb(dd.textContent), /Leaving the list does not prove that the medicine is available again/);
  assert.match(nb(dd.textContent), /Shortages that are still on the list are included as still running/);
  assert.match(nb(dd.textContent), /Approximate/);
  assert.match(nb(dd.textContent), /not by length/);
  assert.deepEqual(dd.byClass('rs-label').map(n => n.textContent), ['Heart and blood pressure medicines', 'Medicines for infections', 'Nervous system medicines']);
  assert.deepEqual(dd.byClass('rs-val').map(n => n.textContent), ['6 wk', '9 wk', '8 wk']);
  assert.match(nb(dd.byClass('rs-meta')[2].textContent), /299 shortages, 185 still on the list, range at least 5 wk/);
  assert.equal(dd.find('a').length, 0);
  // E: how many days the archive covers, a return is more than 7 days away, rows with their periods.
  assert.match(nb(ee.textContent), /8 packages have been off the list for more than 7 days and then come back; 6 of them are on the list now/);
  assert.match(nb(ee.textContent), /Short archive: 81 days, an early figure/);
  assert.match(nb(ee.textContent), /The archive covers 81 days \(15 Sep 2026 to 5 Dec 2026\)/);
  assert.match(nb(ee.textContent), /within 7 days is one period, not two/);
  assert.match(nb(ee.textContent), /3 periods/);
  assert.match(nb(ee.textContent), /not on the list now/);
  assert.match(nb(ee.textContent), /their strength: 1\./);
  assert.equal(ee.byClass('rs-rows')[0].kids.length, 5);
  assert.match(f.text, /Kela, Pharmaceutical Database \(CC BY 4\.0\)\..*Data date 5 Dec 2026\./);
});

test('a bad file or a failed request shows only the neutral message', async () => {
  const mutations = {
    version: d => { d.v = 1; }, extra: d => { d.extra = 1; }, missing: d => { delete d.b; }, nothing: d => { d.a = d.b = d.c = d.d = d.e = d.kanta = null; },
    a_count: d => { d.a.count = 8; }, a_total: d => { d.a.total = 3; }, a_kanta: d => { d.kanta = null; }, vnr: d => { d.a.rows[0].vnr = '1"><'; }, a_end: d => { d.a.rows[0].end = 'soon'; },
    a_name: d => { d.a.rows[0].name.en = ''; }, b_sum: d => { d.b.within += 1; }, b_after: d => { d.b.within_after = 55; }, b_median: d => { d.b.median_late = null; },
    b_company: d => { d.b.companies = []; }, c_sum: d => { d.c.new = 4; }, c_left: d => { d.c.left_rows.pop(); }, c_flag: d => { d.c.new_rows[0].upcoming = 'yes'; }, c_order: d => { d.c.to = d.c.from; },
    d_range: d => { d.d.ended = 2000; }, d_order: d => { d.d.groups.reverse(); }, d_group: d => { d.d.groups[0].code = 'Q'; }, e_sum: d => { d.e.unlisted = 0; }, e_times: d => { d.e.rows[0].times = 1; }, e_now: d => { d.e.now = 9; },
    no_strength: d => { d.a.rows[0].strength = ''; }, c_unlisted: d => { d.c.new_unlisted = 1; },
  };
  for (const [name, mutate] of Object.entries(mutations)) {
    const d = clone(sample()); mutate(d);
    const f = await flow(d);
    assert.match(f.text, /The answers cannot be shown now/, name);
    assert.equal(buttons().length, 0, name);
  }
  for (const a of ['reject', 'status']) assert.match((await flow(a)).text, /The answers cannot be shown now/);
  assert.match((await flow('reject', 'fi')).text, /Vastauksia ei voi nyt näyttää/);
  await flow(sample());
  assert.equal(buttons().length, 5);
});

test('an at-least claim never says more than the days: weeks rounded down, days below one week', async () => {
  assert.deepEqual([0, 1, 6, 7, 13, 96, 97, 98, 99, 104].map(days => run(`fullWeeks(${days})`)), [0, 0, 0, 1, 1, 13, 13, 14, 14, 14]);
  const open = {en: ['at least 0 days', 'at least 1 day', 'at least 6 days', 'at least 1 wk', 'at least 1 wk', 'at least 13 wk', 'at least 13 wk', 'at least 14 wk', 'at least 14 wk'],
                fi: ['vähintään 0 päivää', 'vähintään 1 päivä', 'vähintään 6 päivää', 'vähintään 1 vk', 'vähintään 1 vk', 'vähintään 13 vk', 'vähintään 13 vk', 'vähintään 14 vk', 'vähintään 14 vk']};
  for (const lang of ['en', 'fi']) {
    run(`language='${lang}'`);
    assert.deepEqual([0, 1, 6, 7, 13, 96, 97, 98, 99].map(days => run(`range(${days}, null)`)), open[lang], lang);
  }
  run("language='en'");
});

test('the age of the shortages on the list now and an open range of a group: days below a week, whole weeks from a week on, in both languages', async () => {
  const age = {en: {0: '0 days', 1: '1 day', 6: '6 days', 7: '1 week', 13: '1 week', 96: '13 weeks', 97: '13 weeks', 98: '14 weeks', 99: '14 weeks'},
               fi: {0: '0 päivää', 1: '1 päivä', 6: '6 päivää', 7: '1 viikko', 13: '1 viikko', 96: '13 viikkoa', 97: '13 viikkoa', 98: '14 viikkoa', 99: '14 viikkoa'}};
  const meta = {en: {0: 'at least 0 days', 1: 'at least 1 day', 6: 'at least 6 days', 7: 'at least 1 wk', 13: 'at least 1 wk'}, fi: {0: 'vähintään 0 päivää', 1: 'vähintään 1 päivä', 6: 'vähintään 6 päivää', 7: 'vähintään 1 vk', 13: 'vähintään 1 vk'}};
  for (const lang of ['en', 'fi']) {
    for (const days of Object.keys(age[lang])) {
      const d = sample(); d.d.listed_age = Number(days); d.d.groups[2].lower = Number(days); d.d.groups[2].upper = null;
      if (Number(days) > d.d.groups[2].median) d.d.groups[2].median = Number(days);
      await flow(d, lang);
      const text = nb(panels()[3].textContent);
      assert.ok(text.includes(lang === 'en' ? `have lasted at least ${age[lang][days]} so far.` : `on kestänyt jo vähintään ${age[lang][days]}.`), `${lang} age ${days}: ${text.slice(0, 400)}`);
      if (meta[lang][days]) assert.ok(nb(panels()[3].byClass('rs-meta')[2].textContent).endsWith((lang === 'en' ? 'range ' : 'vaihteluväli ') + meta[lang][days]), `${lang} range ${days}`);
      assert.doesNotMatch(text, /shorter|longer|lyhyempi, koska|\(pidempi\)/);
    }
  }
  // A closed range keeps its units, in the answer and in the rows.
  await flow(sample());
  assert.match(nb(panels()[3].textContent), /\(95% range: 6–8 weeks\)/);
  assert.match(nb(panels()[3].byClass('rs-meta')[0].textContent), /range 5–8 wk$/);
  await flow(sample(), 'fi');
  assert.match(nb(panels()[3].textContent), /\(95 %:n vaihteluväli: 6–8 viikkoa\)/);
  assert.match(nb(panels()[4].textContent), /pisimmän poissaolon mediaani, mitattuna tilannekuvien välillä: 28 päivää/);
});

test('packages of unknown strength have no row and are said in a line under the list', async () => {
  const d = sample(); d.c.new = 5; d.c.new_unlisted = 2;
  await flow(d);
  assert.match(nb(panels()[2].textContent), /their strength: 2\./);
});

test('text from the file is put in as text, and the page never writes HTML', async () => {
  const d = sample(), evil = '<img src=x onerror=alert(1)>';
  d.a.rows[0].name.en = evil;
  const f = await flow(d);
  assert.ok(f.root.find('a').some(a => a.textContent.startsWith(evil)));
  assert.equal(f.root.find('img').length, 0);
  assert.doesNotMatch(read('research.js'), /innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function/);
});

test('no list row is styled under 16px, and the open question and the focus are visible', () => {
  const css = read('style.css').split('\n').filter(l => /\.rs[-{ >]/.test(l)).join('\n');
  for (const [, px] of css.matchAll(/font-size:(\d+(?:\.\d+)?)px/g)) assert.ok(Number(px) >= 16, px);
  assert.doesNotMatch(css, /font-size:\.\d/);
  assert.match(css, /\.rs-q\[aria-expanded="true"\]\{[^}]*outline/);
  assert.match(css, /\.rs-q:focus-visible\{outline:3px/);
});

const moves = {from: '2026-11-05', to: '2026-12-05', days: 30, listed: 746, moved: 271, later: 209, earlier: 41, both: 21,
  moves_later: 263, moves_earlier: 72, bands: [60, 53, 109, 41], median_later: 31, median_earlier: 18};
const day = ago => new Date(Date.now() - ago * 86400000).toISOString().slice(0, 10);
// A summary checked today, and a date-moves file of the same build.
const fresh = more => Object.assign(sample(), {last_checked: day(0)}, more);
const movesFile = (f, d) => ({v: 1, generated_at: d.generated_at, f});
const ids = () => buttons().map(b => b.attrs['data-q']);
const WITH_MOVES = ['no-other-pack', 'end-dates', 'date-moves', 'this-week', 'how-long', 'come-back'];
const WITHOUT = WITH_MOVES.filter(id => id !== 'date-moves');

test('end date moves: the numbers, what was counted and its limits, in both languages', async () => {
  for (const [lang, expected] of [['en', [/On 5 Nov, 746 notices were on the list\. 271 of them \(36%\) got a new estimated end date within 30 days, by 5 Dec\./, /do not say whether the current estimate will hold/,
    /Saved captures can miss moves: .*moved back between two captures.*a later row counts as a new notice/, /does not show pharmacy stock/,
    /15–30 days.*31–90 days.*Over 90 days/, /At least half of the moves to a later date were 31 days or less/]],
    ['fi', [/Listalla 5\.11\. oli 746 ilmoitusta\. Niistä 271 \(36 %\) sai uuden arvioidun päättymispäivän 30 päivässä, 5\.12\. mennessä\./, /eivät kerro, pitääkö nykyinen arvio/,
      /Tilannekuvista voi jäädä siirtoja näkemättä: .*myöhempi rivi lasketaan uudeksi ilmoitukseksi/, /ei näytä apteekkien varastotietoja/, /31–90 päivää.*Yli 90 päivää/, /Vähintään puolet siirroista myöhemmäksi/]]]) {
    const d = fresh();
    await flow(d, lang, movesFile(moves, d));
    assert.deepEqual(ids(), WITH_MOVES);
    const panel = panels()[2], text = nb(panel.textContent);
    for (const re of expected) assert.match(text, re);
    assert.doesNotMatch(text, /continuous|yhtäjaksoi|3 months|3 kuukautta|lower limit|alaraja/);
    assert.deepEqual(panel.byClass('rs-val').map(n => n.textContent), ['209', '41', '21', '60', '53', '109', '41']);
    assert.equal(panel.byClass('rs-warn').length, 3);
  }
  const d = fresh();
  await flow(d, 'en', movesFile({...moves, from: '2026-11-03', days: 32}, d));
  assert.match(nb(panels()[2].textContent), /On 3 Nov, 746 notices .* within 32 days, by 5 Dec\./);
  assert.match(nb(buttons()[2].textContent), /got a new date in 32 days/);
  run("language='en'");
});

test('end date moves: without figures the question stays and says why, in both languages', async () => {
  const old = new Date(Date.now() - 4 * 86400000).toUTCString();
  const cases = [
    [fresh(), {reason: 'history'}, /do not yet cover about 30 days/, /eivät vielä kata noin 30 päivää/],
    [fresh(), {reason: 'gap'}, /gap of more than 14 days between saved captures/, /tilannekuvien väli on yli 14 päivää/],
    [fresh(), {reason: 'start'}, /close enough to the start of the comparison/, /vertailun alun läheltä/],
    [fresh(), {reason: 'few'}, /fewer than 50 notices/, /vertailun alussa listalla oli alle 50 ilmoitusta/],
    [fresh({source_metadata: {shortages_last_modified: old}}), moves, /not up to date/, /eivät ole ajan tasalla/],
    [fresh({last_checked: day(5), snapshot_date: day(6)}), moves, /not up to date/, /eivät ole ajan tasalla/],
  ];
  for (const [d, f, en, fi] of cases) {
    for (const [lang, re] of [['en', en], ['fi', fi]]) {
      await flow(d, lang, movesFile(f, d));
      assert.deepEqual(ids(), WITH_MOVES);
      assert.match(nb(panels()[2].textContent), re);
      assert.equal(panels()[2].byClass('rs-val').length, 0);
      assert.match(nb(buttons()[2].textContent), lang === 'en' ? /– no figures now/ : /– ei lukuja nyt/);
    }
  }
  run("language='en'");
});

test('end date moves: an old capture of an unchanged file that was checked now is not stale', async () => {
  const d = fresh({snapshot_date: '2026-12-05', source_metadata: {shortages_last_modified: new Date().toUTCString()}});
  await flow(d, 'en', movesFile(moves, d));
  assert.match(nb(panels()[2].textContent), /271 of them/);
});

test('end date moves: without a usable file of the same build the other five questions are shown', async () => {
  const d = fresh();
  for (const file of [undefined, {...movesFile(moves, d), generated_at: 'other'}, movesFile(null, d),
    ...[{moved: 272}, {bands: [60, 53, 109, 42]}, {median_earlier: null}, {from: '2026-11-06'}, {days: 29}, {listed: 0}].map(change => movesFile({...moves, ...change}, d)),
    movesFile({reason: 'stale'}, d), movesFile({reason: 'other'}, d)]) {
    await flow(d, 'en', file);
    assert.deepEqual(ids(), WITHOUT, JSON.stringify(file));
  }
});

test('end date moves: a pending, slow or failing file never holds back the other five questions', async () => {
  const settle = () => new Promise(r => setTimeout(r, 5));
  for (const lang of ['fi', 'en']) {
    const d = fresh();
    for (const end of [h => h.resolve({ok: true, json: () => Promise.resolve(movesFile(moves, d))}),
      h => h.resolve({ok: false}), h => h.reject(new Error('network')), h => h.resolve({ok: true, json: () => Promise.reject(new Error('bad'))})]) {
      const f = await flow(d, lang, 'held');
      assert.deepEqual(ids(), WITHOUT);
      buttons()[2].on.click();
      const shown = [...buttons(), ...panels()];
      const slow = f.pending['r/date-moves.json'];
      end(slow);
      await settle();
      const added = ids().includes('date-moves');
      assert.deepEqual(ids(), added ? WITH_MOVES : WITHOUT);
      assert.deepEqual(panels().map(p => p.attrs['data-q']), ids());
      // What was drawn stays, and what was open stays open.
      assert.deepEqual([...buttons(), ...panels()].filter(n => n.attrs['data-q'] !== 'date-moves'), shown);
      assert.deepEqual(panels().filter(p => !p.hidden).map(p => p.attrs['data-q']), ['this-week']);
    }
  }
  run("language='en'");
});

test('end date moves: a file that arrives late opens the question that the address asks for', async () => {
  const d = fresh();
  ctx.location = {hash: '#date-moves'};
  try {
    const f = await flow(d, 'en', 'held');
    f.pending['r/date-moves.json'].resolve({ok: true, json: () => Promise.resolve(movesFile(moves, d))});
    await new Promise(r => setTimeout(r, 5));
    assert.deepEqual(panels().filter(p => !p.hidden).map(p => p.attrs['data-q']), ['date-moves']);
  } finally { delete ctx.location; }
});

// r/next-listed.json: what the list did with the other packs after a new listing.
const following = {cases: 317, none: 249, some: 64, all: 4, no_other: 19, packs: 1870, packs_listed: 87, days: 30,
  from: '2026-09-23', to: '2026-11-05', first_capture: '2026-09-15', last_capture: '2026-12-05'};
const nextFile = (g, d) => ({v: 1, generated_at: d.generated_at, g});
const ALL = ['no-other-pack', 'other-packs-next', ...WITH_MOVES.slice(1)];

test('other packs next: the numbers, what they are not, and what was counted, in both languages', async () => {
  for (const [lang, values, expected] of [
    ['en', ['79% (249)', '20% (64)', '1% (4)'], [/After 249 of 317 new listings \(79%\), none of the other packs of the same Fimea substitution group went on the list within 30 days\./,
      /A pack that is not on the list is not necessarily available\..*It is not a forecast/, /87 of 1,870 \(5%\) went on the list/, /19 new listings whose group had no other pack/,
      /Captures from 15 Sep to 5 Dec 2026, new listings from 23 Sep to 5 Nov 2026/]],
    ['fi', ['79 % (249)', '20 % (64)', '1 % (4)'], [/Laskettuja uusia häiriöitä on 317\. Niistä 249 \(79 %\)/, /ei välttämättä ole saatavilla\..*eivät ole ennuste/, /87\/1 870 \(5 %\)/, /Luvuista puuttuu 19 uutta häiriötä/]]]) {
    const d = fresh();
    await flow(d, lang, movesFile(moves, d), undefined, nextFile(following, d));
    assert.deepEqual(ids(), ALL);
    const panel = panels()[1], text = nb(panel.textContent);
    for (const re of expected) assert.match(text, re);
    assert.deepEqual(panel.byClass('rs-val').map(n => nb(n.textContent)), values);
    assert.equal(panel.byClass('rs-warn').length, 1);
  }
  const d = fresh();
  await flow(d, 'en', undefined, undefined, nextFile({...following, no_other: 0}, d));
  assert.doesNotMatch(nb(panels()[1].textContent), /no other pack to follow/);
});

test('other packs next: without a usable file of the same build the other questions are shown', async () => {
  const d = fresh();
  for (const file of [undefined, {...nextFile(following, d), generated_at: 'other'}, {...nextFile(following, d), v: 2}, nextFile(null, d),
    ...[{cases: 318}, {packs: 316}, {packs_listed: 67}, {packs_listed: 1871}, {days: 31}, {to: '2026-11-06'}, {from: '2026-09-15'}, {last_capture: '2026-12-06'}, {extra: 1}]
      .map(change => nextFile({...following, ...change}, d))]) {
    await flow(d, 'en', movesFile(moves, d), undefined, file);
    assert.deepEqual(ids(), WITH_MOVES, JSON.stringify(file));
  }
});

test('other packs next and end date moves: late files in either order take their place and close nothing', async () => {
  const settle = () => new Promise(r => setTimeout(r, 5));
  for (const order of [['r/next-listed.json', 'r/date-moves.json'], ['r/date-moves.json', 'r/next-listed.json']]) {
    const d = fresh(), files = {'r/next-listed.json': nextFile(following, d), 'r/date-moves.json': movesFile(moves, d)};
    const f = await flow(d, 'en', 'held', undefined, 'held');
    assert.deepEqual(ids(), WITHOUT);
    buttons()[2].on.click();
    for (const name of order) { f.pending[name].resolve({ok: true, json: () => Promise.resolve(files[name])}); await settle(); }
    assert.deepEqual(ids(), ALL);
    assert.deepEqual(panels().map(p => p.attrs['data-q']), ALL);
    assert.deepEqual(panels().filter(p => !p.hidden).map(p => p.attrs['data-q']), ['this-week']);
  }
});

// r/left-end.json: whether the packages that left were on the list on their estimated end date.
const endFile = (d, extra, more) => Object.assign({v: 1, generated_at: d.generated_at, end: Object.assign({on: 1, off: 0, unknown: 1,
  rows: [item('300000', {date: '2026-12-05', end: 'on_end'}), item('300001', {date: '2026-12-05', end: 'unknown'})]}, more)}, extra);
const week = () => panels().find(p => p.attrs['data-q'] === 'this-week');

test('the week says whether each package was on the list on its estimated end date, from a file of its own', async () => {
  for (const [lang, expected] of [['en', [/still on the list on its last seen estimated end date/, /on the list on its last seen estimated end date: cannot tell/,
    /each of the 2 that left: still on the list 1, already off it 0, cannot tell 1\./]],
    ['fi', [/vielä listalla viimeksi nähdyn päättymisarvion päivänä/, /ei voida päätellä/, /vielä listalla 1, jo poistunut 0, ei voida päätellä 1\./]]]) {
    const d = sample();
    await flow(d, lang, undefined, endFile(d));
    for (const re of expected) assert.match(nb(week().textContent), re);
    assert.equal(buttons().length, 5);
  }
  run("language='en'");
});

test('without a usable end date file of the same build the five answers stay and say nothing about the estimated end date', async () => {
  const d = sample();
  for (const file of [undefined, endFile(d, {generated_at: 'other'}), endFile(d, {}, {on: 2}), endFile(d, {}, {rows: []}), endFile(d, {v: 2}), endFile(d, {end: null})]) {
    await flow(d, 'en', undefined, file);
    assert.equal(buttons().length, 5);
    assert.doesNotMatch(nb(week().textContent), /estimated end date/);
  }
});

test('an end date file that arrives late redraws the week in its place and keeps what is open', async () => {
  const d = sample();
  const f = await flow(d, 'en', undefined, 'held');
  buttons()[2].on.click();
  const order = panels().map(p => p.attrs['data-q']);
  f.pending['r/left-end.json'].resolve({ok: true, json: () => Promise.resolve(endFile(d))});
  await new Promise(r => setTimeout(r, 5));
  assert.deepEqual(panels().map(p => p.attrs['data-q']), order);
  assert.deepEqual(panels().filter(p => !p.hidden).map(p => p.attrs['data-q']), ['this-week']);
  assert.match(nb(week().textContent), /still on the list on its last seen estimated end date/);
});

test('an end date file that arrives late closes no open list or method and moves no focus', async () => {
  const d = sample(), many = rows(7, {date: '2026-12-05', reached: true});
  d.c.left = d.c.reached = 7; d.c.left_rows = many;
  const file = endFile(d, {}, {on: 7, unknown: 0, rows: many.map(({reached, ...r}) => ({...r, end: 'on_end'}))});
  for (const lang of ['en', 'fi']) {
    for (const use of [p => { p.byClass('rs-more')[0].open = true; }, p => { p.byClass('rs-how')[0].open = true; }, p => { doc.activeElement = p.find('summary')[0]; }]) {
      const f = await flow(d, lang, undefined, 'held');
      buttons()[2].on.click();
      const panel = week();
      use(panel);
      f.pending['r/left-end.json'].resolve({ok: true, json: () => Promise.resolve(file)});
      await new Promise(r => setTimeout(r, 5));
      assert.equal(week(), panel);
      delete doc.activeElement;
    }
    // A panel that is not in use gets the result.
    const f = await flow(d, lang, undefined, 'held');
    const panel = week();
    f.pending['r/left-end.json'].resolve({ok: true, json: () => Promise.resolve(file)});
    await new Promise(r => setTimeout(r, 5));
    assert.notEqual(week(), panel);
  }
  run("language='en'");
});

// r/came-back.json: how often a package that left the list was on it again within 30 days.
const returned = {left: 474, back: 54, days: 30, from: '2026-09-23', to: '2026-11-05', first_capture: '2026-09-15', last_capture: '2026-12-05'};
const backFile = (b, d) => ({v: 1, generated_at: d.generated_at, back: b});
const returns = () => panels().find(p => p.attrs['data-q'] === 'come-back');

test('the returns say how often a package that left was back, and that off the list is not available', async () => {
  for (const [lang, expected] of [
    ['en', [/From 23 Sep to 5 Nov 2026, packages left the list 474 times\. In 54 of those cases \(11%\) the package was back on the list within 30 days\./,
      /does not mean that the package is available/, /Absences of 7 days or less count here too/]],
    ['fi', [/Pakkauksia poistui listalta 474 kertaa aikavälillä 23\.9\.–5\.11\.2026\. Näistä 54 kertaa \(11 %\)/, /ei tarkoita, että pakkausta on saatavilla/, /enintään 7 päivän poissaolot ovat mukana/]]]) {
    const d = sample();
    await flow(d, lang, undefined, undefined, undefined, backFile(returned, d));
    for (const re of expected) assert.match(nb(returns().textContent), re);
    assert.equal(buttons().length, 5);
  }
  run("language='en'");
});

test('without a usable file of the same build the returns say nothing about 30 days', async () => {
  const d = sample();
  for (const file of [undefined, backFile(null, d), {...backFile(returned, d), generated_at: 'other'}, {...backFile(returned, d), v: 2},
    ...[{left: 0, back: 0}, {back: 475}, {days: 31}, {to: '2026-11-06'}, {from: '2026-09-15'}, {last_capture: '2026-12-06'}, {extra: 1}].map(change => backFile({...returned, ...change}, d))]) {
    await flow(d, 'en', undefined, undefined, undefined, file);
    assert.equal(buttons().length, 5);
    assert.doesNotMatch(nb(returns().textContent), /30 days|left the list/, JSON.stringify(file));
  }
  const none = sample();
  none.e = null;
  await flow(none, 'en', undefined, undefined, undefined, backFile(returned, none));
  assert.equal(returns(), undefined);
});

test('a file on the returns that arrives late is added in place, but not to a panel in use', async () => {
  for (const inUse of [false, true]) {
    const d = sample(), f = await flow(d, 'en', undefined, undefined, undefined, 'held');
    buttons()[4].on.click();
    if (inUse) returns().byClass('rs-how')[0].open = true;
    f.pending['r/came-back.json'].resolve({ok: true, json: () => Promise.resolve(backFile(returned, d))});
    await new Promise(r => setTimeout(r, 5));
    assert.equal(/474/.test(returns().textContent), !inUse);
    assert.deepEqual(panels().filter(p => !p.hidden).map(p => p.attrs['data-q']), ['come-back']);
  }
});

// r/end-dates.json: how many listings are in none of the groups of the estimated end dates.
test('the end dates say how many listings are not counted, and every share stays one of those that are', async () => {
  const file = (d, uncertain, extra) => ({v: 1, generated_at: d.generated_at, uncertain, ...extra});
  const f0 = () => nb(doc.root.textContent).trim();
  const values = () => panels()[1].byClass('rs-val').map(n => nb(n.textContent));
  for (const [lang, shares, many, one, how] of [
    ['en', ['54% (54)', '40% (40)', '6% (6)'], /1,028 more listings are not counted\. No list was saved on some days, so we cannot tell if they left within 2 weeks of the date or not\./, /One more listing is not counted/, /It is counted only when all those days belong to the same group\./],
    ['fi', ['54 % (54)', '40 % (40)', '6 % (6)'], /Laskusta puuttuu 1 028 jaksoa\. Kaikilta päiviltä ei ole tallennettua listaa/, /Laskusta puuttuu yksi jakso\./, /kun kaikki nämä päivät kuuluvat samaan ryhmään\./]]) {
    const d = sample(), not = /not counted|Laskusta puuttuu/;
    await flow(d, lang, undefined, undefined, undefined, undefined, file(d, 1028));
    assert.match(nb(panels()[1].textContent), many); assert.match(nb(panels()[1].textContent), how); assert.deepEqual(values(), shares);
    await flow(d, lang, undefined, undefined, undefined, undefined, file(d, 1));
    assert.match(nb(panels()[1].textContent), one);
    await flow(d, lang, undefined, undefined, undefined, undefined, file(d, 0));
    assert.equal(buttons().length, 5); assert.doesNotMatch(nb(panels()[1].textContent), not); assert.deepEqual(values(), shares);
    // The summary of an earlier build counted the uncertain ones too, and has no such file beside it: the question is left out, and the others stay.
    for (const other of ['none', file(d, null), file(d, -1), file(d, 3, {generated_at: 'other'}), file(d, 3, {v: 2}), file(d, 3, {extra: 1})]) {
      await flow(d, lang, undefined, undefined, undefined, undefined, other);
      assert.equal(buttons().length, 4); assert.ok(panels().every(p => p.attrs.id !== 'rs-panel-end-dates'));
    }
    // The only answered question: the neutral message until its file is there.
    const only = {...d, kanta: null, a: null, c: null, d: null, e: null};
    await flow(only, lang, undefined, undefined, undefined, undefined, 'none');
    assert.equal(buttons().length, 0); assert.equal(f0(), run('copy[language].rsUnavailable'));
    const late = await flow(only, lang, undefined, undefined, undefined, undefined, 'held');
    late.pending['r/end-dates.json'].resolve({ok: true, json: () => Promise.resolve(file(d, 1))});
    await new Promise(r => setTimeout(r, 5));
    assert.equal(buttons().length, 1); assert.match(nb(panels()[0].textContent), one);
    // A file that comes late puts its question in its place, and a question that the summary does not answer stays out.
    const f = await flow(d, lang, undefined, undefined, undefined, undefined, 'held');
    assert.equal(buttons().length, 4);
    f.pending['r/end-dates.json'].resolve({ok: true, json: () => Promise.resolve(file(d, 1028))});
    await new Promise(r => setTimeout(r, 5));
    assert.match(nb(panels()[1].textContent), many); assert.deepEqual(values(), shares);
    await flow({...d, b: null}, lang, undefined, undefined, undefined, undefined, file(d, null));
    assert.equal(buttons().length, 4);
  }
  run("language='en'");
});
