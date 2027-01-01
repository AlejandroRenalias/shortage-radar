// Research: a menu of questions with one answer open at a time, from r/summary.json (scripts/research.py). Read only.
// Date moves are in a file of their own (r/date-moves.json): without it, or with one of another build, only that question is left out.
// So are the other packs after a new listing (r/next-listed.json).
// r/left-end.json adds the end date result to the week; without it the week says nothing about estimated end dates.
// So are the estimated end dates (r/end-dates.json says how many listings are not counted): a summary of an earlier build counted those too, and the texts of today would be wrong beside it.
// r/came-back.json adds to the returns how often a package that left was back within 30 days; without it that sentence is left out.
// Each file is checked field by field (shape, types, and that its numbers agree with each other); anything else shows the one
// neutral message. A question that the file does not answer (null) is not in the menu. Nothing is shown before the summary request has settled.
// Every text from the data is put in with textContent, never as HTML.
const isObject = x => !!x && typeof x === 'object' && !Array.isArray(x);
const sameKeys = (o, keys) => isObject(o) && Object.keys(o).length === keys.length && keys.every(k => k in o);
const isString = x => typeof x === 'string';
const isCount = x => Number.isInteger(x) && x >= 0;
const SHOWN = 5;           // rows of a list before "Show all"
const ONE_COLUMN = 899;    // up to this width the answer is under the menu
let data = null, ready = false, open = '';   // ready: the request has settled; data stays null when it could not be used

function realDate(x) {
  if (!isString(x) || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(x)) return false;
  const t = new Date(x + 'T00:00:00Z');
  return !Number.isNaN(t.getTime()) && t.toISOString().slice(0, 10) === x;
}
const sum = list => list.reduce((a, b) => a + b, 0);

// ---- Checks of the file
const ROW = ['vnr', 'name', 'strength', 'form', 'packs'];
function validRows(rows, extra, test) {
  return Array.isArray(rows) && rows.every(r => sameKeys(r, [...ROW, ...extra]) && isString(r.vnr) && /^[0-9]{6}$/.test(r.vnr)
    && sameKeys(r.name, ['fi', 'en']) && isString(r.name.fi) && r.name.fi !== '' && isString(r.name.en) && r.name.en !== ''
    && isString(r.strength) && r.strength !== '' && isString(r.form) && Number.isInteger(r.packs) && r.packs >= 1 && test(r));
}
function validA(a) {
  return sameKeys(a, ['count', 'total', 'rows']) && isCount(a.count) && isCount(a.total) && a.count <= a.total
    && validRows(a.rows, ['end'], r => realDate(r.end)) && a.rows.length === a.count;
}
function validB(b) {
  const counts = ['n', 'within', 'within_after', 'later', 'later_listed', 'earlier'];
  return sameKeys(b, [...counts, 'median_late', 'from', 'to', 'first_capture', 'last_capture']) && counts.every(k => isCount(b[k])) && b.n > 0
    && b.within + b.later + b.earlier === b.n && b.within_after <= b.within && b.later_listed <= b.later
    && (b.later ? isCount(b.median_late) : b.median_late === null) && ['from', 'to', 'first_capture', 'last_capture'].every(k => realDate(b[k]));
}
function validC(c) {
  return sameKeys(c, ['from', 'to', 'days', 'new', 'left', 'upcoming', 'reached', 'new_rows', 'left_rows', 'new_unlisted', 'left_unlisted']) && realDate(c.from) && realDate(c.to) && c.from < c.to
    && ['days', 'new', 'left', 'upcoming', 'reached', 'new_unlisted', 'left_unlisted'].every(k => isCount(c[k])) && c.upcoming <= c.new && c.reached <= c.left
    && validRows(c.new_rows, ['date', 'upcoming', 'no_other'], r => realDate(r.date) && typeof r.upcoming === 'boolean' && typeof r.no_other === 'boolean')
    && validRows(c.left_rows, ['date', 'reached'], r => realDate(r.date) && typeof r.reached === 'boolean')
    && sum(c.new_rows.map(r => r.packs)) + c.new_unlisted === c.new && sum(c.left_rows.map(r => r.packs)) + c.left_unlisted === c.left;
}
const maybeDays = x => x === null || isCount(x);
function validD(d) {
  return sameKeys(d, ['first_capture', 'last_capture', 'median', 'lower', 'upper', 'periods', 'ended', 'listed_age', 'groups']) && realDate(d.first_capture) && realDate(d.last_capture)
    && isCount(d.median) && d.median > 0 && maybeDays(d.lower) && maybeDays(d.upper) && isCount(d.periods) && isCount(d.ended) && d.ended <= d.periods && maybeDays(d.listed_age)
    && Array.isArray(d.groups) && d.groups.every((g, i) => sameKeys(g, ['code', 'median', 'lower', 'upper', 'periods', 'listed']) && isString(g.code) && /^[A-PR-Z]$/.test(g.code)
      && (i === 0 || d.groups[i - 1].code < g.code) && isCount(g.median) && g.median > 0 && maybeDays(g.lower) && maybeDays(g.upper) && isCount(g.periods) && isCount(g.listed) && g.listed <= g.periods);
}
function validE(e) {
  return sameKeys(e, ['count', 'now', 'median_away', 'first_capture', 'last_capture', 'days', 'rows', 'unlisted']) && isCount(e.count) && isCount(e.now) && e.now <= e.count && maybeDays(e.median_away)
    && realDate(e.first_capture) && realDate(e.last_capture) && isCount(e.days) && isCount(e.unlisted)
    && validRows(e.rows, ['times', 'now', 'since'], r => Number.isInteger(r.times) && r.times >= 2 && typeof r.now === 'boolean' && realDate(r.since)) && sum(e.rows.map(r => r.packs)) + e.unlisted === e.count;
}
// Why there are no figures of the date moves: the key of the sentence. 'stale' is decided here, when the page is read.
const NO_MOVES = {history: 'rsFNoHistory', gap: 'rsFNoGap', start: 'rsFNoStart', few: 'rsFNoFew', stale: 'rsFNoStale'};
// The newest capture is not current: the shortage file or the last check is stale by the rule of the page banner (lib.js, renderChrome).
const staleList = d => staleSources(d.source_metadata).some(x => x.file === 'shortages') || (freshnessInfo(d).stale && !(d.last_checked && d.snapshot_date > d.last_checked));
const noMoves = f => f.reason || (staleList(data) ? 'stale' : '');
function validF(f) {
  if (isObject(f) && 'reason' in f) return sameKeys(f, ['reason']) && f.reason !== 'stale' && Object.keys(NO_MOVES).includes(f.reason);
  const counts = ['days', 'listed', 'moved', 'later', 'earlier', 'both', 'moves_later', 'moves_earlier'];
  return sameKeys(f, [...counts, 'from', 'to', 'bands', 'median_later', 'median_earlier']) && counts.every(k => isCount(f[k])) && ['from', 'to'].every(k => realDate(f[k]))
    && f.days > 0 && Date.parse(f.to) - Date.parse(f.from) === f.days * 86400000 && f.listed > 0 && f.later + f.earlier + f.both === f.moved && f.moved <= f.listed
    && Array.isArray(f.bands) && f.bands.length === 4 && f.bands.every(isCount) && sum(f.bands) === f.moves_later
    && (f.moves_later ? isCount(f.median_later) : f.median_later === null) && (f.moves_earlier ? isCount(f.median_earlier) : f.median_earlier === null);
}
function validG(g) {
  const counts = ['cases', 'none', 'some', 'all', 'no_other', 'packs', 'packs_listed', 'days'], days = ['first_capture', 'from', 'to', 'last_capture'];
  return sameKeys(g, [...counts, ...days]) && counts.every(k => isCount(g[k])) && days.every(k => realDate(g[k])) && g.cases > 0 && g.days === 30
    && g.none + g.some + g.all === g.cases && g.packs >= g.cases && g.packs_listed >= g.some + g.all && g.packs_listed <= g.packs
    && g.first_capture < g.from && g.from <= g.to && Date.parse(g.last_capture) - Date.parse(g.to) >= g.days * 86400000;
}
function validBack(b) {
  const counts = ['left', 'back', 'days'], days = ['first_capture', 'from', 'to', 'last_capture'];
  return sameKeys(b, [...counts, ...days]) && counts.every(k => isCount(b[k])) && days.every(k => realDate(b[k])) && b.left > 0 && b.back <= b.left && b.days === 30
    && b.first_capture < b.from && b.from <= b.to && Date.parse(b.last_capture) - Date.parse(b.to) >= b.days * 86400000;
}
function validData(d) {
  if (!sameKeys(d, ['v', 'archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked', 'kanta', 'a', 'b', 'c', 'd', 'e'])) return false;
  if (d.v !== 2 || !realDate(d.archive_start) || !realDate(d.snapshot_date) || !isObject(d.source_metadata) || !isString(d.generated_at) || !(d.last_checked === null || realDate(d.last_checked))) return false;
  if (d.a === null ? d.kanta !== null : !(sameKeys(d.kanta, ['version']) && isString(d.kanta.version))) return false;
  const tests = {a: validA, b: validB, c: validC, d: validD, e: validE};
  return Object.entries(tests).every(([k, test]) => d[k] === null || test(d[k])) && Object.keys(tests).some(k => d[k] !== null);
}

// ---- Elements: text goes in with textContent only.
function el(tag, cls, text, attrs) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = text;
  if (attrs) for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
  return n;
}
function add(parent, ...kids) { kids.forEach(k => { if (k) parent.appendChild(k); }); return parent; }
// "5.12." in Finnish and "5 Dec" in English; the year is written only when it is not the year of the data.
function shortDate(s, year = data.snapshot_date.slice(0, 4)) {
  if (s.slice(0, 4) !== year) return dateText(s);
  const [, m, d] = s.split('-').map(Number);
  return language === 'fi' ? `${d}.${m}.` : dateText(s).slice(0, -5);
}
const percent = (k, n) => copy[language].rsPercent(numberText(Math.round(100 * k / n)));

// One row of a list: the medicine (a link to one of its packages), what tells it apart, and one value on the right.
function row(r, facts, value) {
  const name = nameWithStrength({name: r.name[language], strength: r.strength, pack: ''});
  const link = el('a', 'rs-name', name, {href: `medicine.html?vnr=${r.vnr}`});
  const meta = el('span', 'rs-meta', [r.form ? formText(r.form) : '', ...facts].filter(Boolean).join(', '));
  return add(el('li'), add(el('div', 'rs-what'), link, meta), el('span', 'rs-val', value));
}
// A list under its two column names: the first rows, and the rest behind "Show all".
function rowList(head, rows, showAll) {
  const t = copy[language];
  if (!rows.length) return add(el('div'), el('p', 'rs-none', t.rsNone));
  const list = items => add(el('ul', 'rs-rows'), ...items);
  const more = rows.length > SHOWN ? add(el('details', 'rs-more'), el('summary', null, showAll), list(rows.slice(SHOWN))) : null;
  return add(el('div'), add(el('p', 'rs-lh'), el('span', null, head[0]), el('span', null, head[1])), list(rows.slice(0, SHOWN)), more);
}
const method = parts => add(el('details', 'rs-how'), el('summary', null, copy[language].rsHow), ...parts.map(text => el('p', null, text)));

// The packages that have no row because their strength is not known.
const unlisted = k => k ? el('p', 'rs-counts', copy[language].rsCUnlisted(numberText(k))) : null;

const weeks = days => Math.max(1, Math.round(days / 7));
// Whole weeks that a claim of "at least" can stand on: never more than the days say (96 days are 13 weeks, not 14; 6 days are no week).
const fullWeeks = days => Math.floor(days / 7);
// A lower limit as a length: in whole weeks from 7 days on, in days below that ("at least 6 days", never "at least 1 week").
const atLeast = (days, long) => copy[language].rsAtLeast(days < 7 ? copy[language].rsDays(days) : long ? copy[language].rsWeeksLong(fullWeeks(days)) : copy[language].rsWeeks(numberText(fullWeeks(days))));
// The range of a median in weeks, "6–8 wk" (or "6–8 weeks" when `long`); "at least ..." where the upper limit is not known; '' where the lower limit is not known.
const range = (lower, upper, long) => lower === null ? '' : upper === null ? atLeast(lower, long) : weeks(lower) === weeks(upper) ? ''
  : (long ? copy[language].rsWeeksLong : copy[language].rsWeeks)(`${numberText(weeks(lower))}–${numberText(weeks(upper))}`);

// ---- The questions, in menu order. A further question is one more entry here and one more key in the file.
const QUESTIONS = [
  {key: 'a', id: 'no-other-pack', text: 'rsA', value: a => numberText(a.count), body(a) {
    const t = copy[language];
    const rows = a.rows.map(r => row(r, [t.rsPacksListed(numberText(r.packs))], shortDate(r.end)));
    return [el('p', 'rs-answer', t.rsAAnswer(numberText(a.count), numberText(a.total))), el('p', 'rs-counts', t.rsAShort),
      rowList([t.rsMedicine, t.rsAEnd], rows, t.rsShowAll(numberText(rows.length))), method([t.rsAHow, t.rsAOrder])];
  }},
  {key: 'g', id: 'other-packs-next', text: 'rsG', value: g => percent(g.none, g.cases), menuText: g => copy[language].rsGMenu(numberText(g.days)), body(g) {
    const t = copy[language], n = numberText, year = g.last_capture.slice(0, 4);
    const outcome = (label, k, fact) => add(el('li'), add(el('div', 'rs-what'), el('span', 'rs-label', label), fact ? el('span', 'rs-meta', fact) : null),
      el('span', 'rs-val', t.rsBValue(percent(k, g.cases), n(k))));
    return [el('p', 'rs-answer', t.rsGAnswer(n(g.cases), n(g.none), percent(g.none, g.cases), n(g.days))), el('p', 'rs-warn', t.rsGWarn), el('p', 'rs-counts', t.rsGShort),
      add(el('div'), add(el('p', 'rs-lh'), el('span', null, t.rsGWhat), el('span', null, t.rsGCases)),
        add(el('ul', 'rs-rows'), outcome(t.rsGNone, g.none), outcome(t.rsGSome, g.some, t.rsGSomeFact), outcome(t.rsGAll, g.all))),
      el('p', 'rs-counts rs-after', t.rsGPacks(n(g.packs_listed), n(g.packs), percent(g.packs_listed, g.packs))),
      g.no_other ? el('p', 'rs-counts', t.rsGNoOther(n(g.no_other))) : null,
      method([t.rsGHow, t.rsGWindow(shortDate(g.first_capture, year), dateText(g.last_capture), shortDate(g.from, year), dateText(g.to))])];
  }},
  {key: 'b', id: 'end-dates', text: 'rsB', mark: 'rsBMark', value: b => percent(b.within, b.n), body(b) {
    const t = copy[language], n = numberText, year = b.last_capture.slice(0, 4);
    const outcome = (label, k, fact) => add(el('li'), add(el('div', 'rs-what'), el('span', 'rs-label', label), fact ? el('span', 'rs-meta', fact) : null),
      el('span', 'rs-val', t.rsBValue(percent(k, b.n), n(k))));
    const rows = add(el('ul', 'rs-rows'), outcome(t.rsBWithin, b.within, t.rsBWithinFact(n(b.within_after))),
      outcome(t.rsBLater, b.later, b.later ? t.rsBLaterFact(n(b.later_listed), n(b.median_late)) : ''), outcome(t.rsBEarlier, b.earlier, ''));
    return [el('p', 'rs-warn', t.rsBNotProof), el('p', 'rs-answer', t.rsBAnswer(percent(b.within, b.n))),
      el('p', 'rs-counts', t.rsBShort(n(b.n), shortDate(b.from, year), dateText(b.to))),
      b.uncertain ? el('p', 'rs-counts', t.rsBUncertain(b.uncertain)) : null, rows,
      method([t.rsBHow, t.rsBWindow(dateText(b.first_capture), dateText(b.last_capture))])];
  }},
  {key: 'f', id: 'date-moves', text: 'rsF', value: f => noMoves(f) ? '–' : percent(f.moved, f.listed), menuText: f => noMoves(f) ? copy[language].rsFNoMenu : copy[language].rsFMenu(numberText(f.days)), body(f) {
    if (noMoves(f)) return [el('p', 'rs-warn', copy[language][NO_MOVES[noMoves(f)]])];
    const t = copy[language], n = numberText, year = f.to.slice(0, 4), from = shortDate(f.from, year);
    const line = (label, fact, k) => add(el('li'), add(el('div', 'rs-what'), el('span', 'rs-label', label), fact ? el('span', 'rs-meta', fact) : null), el('span', 'rs-val', n(k)));
    const table = (head, rows) => add(el('div'), add(el('p', 'rs-lh'), el('span', null, head[0]), el('span', null, head[1])), add(el('ul', 'rs-rows'), ...rows));
    const medians = [f.moves_later ? t.rsFMedianLater(n(f.median_later), n(f.moves_later)) : '', f.moves_earlier ? t.rsFMedianEarlier(n(f.median_earlier), n(f.moves_earlier)) : ''].filter(Boolean).join(' ');
    return [el('p', 'rs-answer', t.rsFAnswer(from, n(f.listed), n(f.moved), percent(f.moved, f.listed), n(f.days), shortDate(f.to, year))),
      table([t.rsFDirection, t.rsFNotices], [line(t.rsFLater, t.rsFLaterFact, f.later), line(t.rsFEarlier, t.rsFEarlierFact, f.earlier), line(t.rsFBoth, t.rsFBothFact, f.both)]),
      f.moves_later ? table([t.rsFHowFar, t.rsFMoves], [t.rsFBand1, t.rsFBand2, t.rsFBand3, t.rsFBand4].map((label, i) => line(label, '', f.bands[i]))) : null,
      medians ? el('p', 'rs-counts rs-after', medians) : null, el('p', medians ? 'rs-counts rs-warn' : 'rs-counts rs-warn rs-after', t.rsFCounted(from)),
      el('p', 'rs-counts rs-warn', t.rsFMissed), el('p', 'rs-counts rs-warn', t.rsFStock),
      method([t.rsFHow, t.rsFTrends])];
  }},
  {key: 'c', id: 'this-week', text: 'rsC', value: c => `${numberText(c.new)} / ${numberText(c.left)}`, body(c) {
    const t = copy[language], n = numberText;
    const newRows = c.new_rows.map(r => row(r, [r.packs > 1 ? t.rsPacks(n(r.packs)) : '', r.no_other ? t.rsNoOther : ''],
      (r.upcoming ? t.rsStarts : t.rsStarted)(shortDate(r.date))));
    // The end date result comes from r/left-end.json: without it the rows and the counts say nothing about the estimated end date.
    const ends = c.end ? {on_end: t.rsOnEnd, off_by_end: t.rsOffByEnd, unknown: t.rsEndUnknown} : null;
    const leftRows = (c.end ? c.end.rows : c.left_rows).map(r => row(r, [r.packs > 1 ? t.rsPacks(n(r.packs)) : '', ends ? ends[r.end] : ''], shortDate(r.date)));
    return [el('p', 'rs-answer', t.rsCAnswer(n(c.new), n(c.left), shortDate(c.from), dateText(c.to))), el('p', 'rs-counts', t.rsCShort),
      el('h3', null, t.rsCNew), rowList([t.rsMedicine, t.rsCStart], newRows, t.rsShowRows(n(newRows.length))), unlisted(c.new_unlisted),
      el('h3', null, t.rsCLeft), rowList([t.rsMedicine, t.rsCGone], leftRows, t.rsShowRows(n(leftRows.length))), unlisted(c.left_unlisted),
      method([t.rsCHow(dateText(c.from), n(c.days)), t.rsCNewRows(n(c.upcoming), n(c.new)), c.end ? t.rsCEndRows(n(c.end.on), n(c.end.off), n(c.end.unknown), n(c.left)) : ''].filter(Boolean))];
  }},
  {key: 'd', id: 'how-long', text: 'rsD', mark: 'rsDMark', value: d => copy[language].rsWeeks(numberText(weeks(d.median))), body(d) {
    const t = copy[language], n = numberText;
    const items = d.groups.map(g => {
      const span = range(g.lower, g.upper);
      return add(el('li'), add(el('div', 'rs-what'), el('span', 'rs-label', groupName(g.code)),
        el('span', 'rs-meta', [t.rsDFacts(n(g.periods), n(g.listed)), span ? t.rsDRange(span) : ''].filter(Boolean).join(', '))), el('span', 'rs-val', t.rsWeeks(n(weeks(g.median)))));
    });
    const span = range(d.lower, d.upper, true);
    return [el('p', 'rs-answer', t.rsDAnswer(n(weeks(d.median)), span)), d.listed_age === null ? null : el('p', 'rs-answer', t.rsDAge(atLeast(d.listed_age, true))),
      el('p', 'rs-counts', t.rsDShort), el('p', 'rs-warn', t.rsDApprox),
      d.groups.length ? add(el('div'), add(el('p', 'rs-lh'), el('span', null, t.rsDGroup), el('span', null, t.rsDMedian)), add(el('ul', 'rs-rows'), ...items)) : null,
      method([t.rsDHow(n(d.periods), n(d.ended), n(d.periods - d.ended)), t.rsDWindow(dateText(d.first_capture), dateText(d.last_capture))])];
  }},
  {key: 'e', id: 'come-back', text: 'rsE', mark: null, markText: e => copy[language].rsEMark(numberText(e.days)), value: e => numberText(e.count), body(e) {
    const t = copy[language], n = numberText;
    const rows = e.rows.map(r => row(r, [r.packs > 1 ? t.rsPacks(n(r.packs)) : '', r.now ? t.rsOnListNow : t.rsNotOnListNow], t.rsETimes(n(r.times))));
    // From r/came-back.json: without it nothing is said about it.
    const b = e.back, year = e.last_capture.slice(0, 4);
    return [el('p', 'rs-answer', t.rsEAnswer(n(e.count), n(e.now))), el('p', 'rs-counts', t.rsEShort),
      el('p', 'rs-warn', t.rsEArchive(n(e.days), dateText(e.first_capture), dateText(e.last_capture))),
      b ? el('p', 'rs-answer', t.rsEBack(n(b.left), n(b.back), percent(b.back, b.left), n(b.days), shortDate(b.from, year), dateText(b.to))) : null,
      b ? el('p', 'rs-warn', t.rsEBackWarn) : null,
      rowList([t.rsMedicine, t.rsEPeriods], rows, t.rsShowRows(n(rows.length))), unlisted(e.unlisted),
      method([t.rsEHow, e.median_away === null ? '' : t.rsEAway(n(e.median_away)), b ? t.rsEBackHow(n(b.days)) : ''].filter(Boolean))];
  }}
];

// Opens one question: its button says so (aria-expanded) and its panel is the only one shown.
function show(id) {
  open = id;
  document.querySelectorAll('.rs-q').forEach(b => b.setAttribute('aria-expanded', String(b.getAttribute('data-q') === id)));
  document.querySelectorAll('.rs-panel').forEach(p => { p.hidden = p.getAttribute('data-q') !== id; });
}
function choose(id) {
  show(id);
  try { history.replaceState(null, '', '#' + id); } catch (_) {}
  // On a narrow screen the answer is below the menu: bring it into view. The focus stays on the button.
  const panel = $('rs-panel-' + id);
  if (panel && panel.scrollIntoView && typeof matchMedia === 'function' && matchMedia(`(max-width:${ONE_COLUMN}px)`).matches) panel.scrollIntoView({block: 'start'});
}
const fromAddress = () => (typeof location !== 'undefined' && location.hash || '').slice(1);

// The menu item and the panel of one question.
function question(q) {
  const t = copy[language], found = data[q.key];
  const button = el('button', 'rs-q', null, {type: 'button', 'data-q': q.id, 'aria-controls': 'rs-panel-' + q.id});
  add(button, el('span', 'rs-ql', t[q.text + 'Title']), add(el('span', 'rs-qv'), el('span', 'rs-qn', q.value(found)), el('span', 'rs-qs', q.menuText ? q.menuText(found) : t[q.text + 'Menu'])));
  button.addEventListener('click', () => choose(q.id));
  const panel = el('section', 'rs-panel', null, {id: 'rs-panel-' + q.id, 'data-q': q.id, 'aria-labelledby': 'rs-title-' + q.id});
  const mark = q.markText ? q.markText(found) : q.mark ? t[q.mark] : null;
  add(panel, el('h2', null, t[q.text + 'Title'], {id: 'rs-title-' + q.id}), mark ? el('p', 'rs-mark', mark) : null, ...q.body(found));
  return {item: add(el('li'), button), panel};
}

// The date moves of a file of the same build as the summary, else null.
const movesOf = (m, d) => sameKeys(m, ['v', 'generated_at', 'f']) && m.v === 1 && m.generated_at === d.generated_at && m.f !== null && validF(m.f) ? m.f : null;
// The other packs after a new listing, of a file of the same build as the summary, else null.
const nextOf = (m, d) => sameKeys(m, ['v', 'generated_at', 'g']) && m.v === 1 && m.generated_at === d.generated_at && validG(m.g) && m.g.last_capture === d.snapshot_date ? m.g : null;
// The end date result of the week (scripts/research.py) from a file of the same build as the summary, else null.
function endOf(file, d) {
  const c = d.c, m = file && file.end;
  return c && sameKeys(file, ['v', 'generated_at', 'end']) && file.v === 1 && file.generated_at === d.generated_at && sameKeys(m, ['on', 'off', 'unknown', 'rows'])
    && ['on', 'off', 'unknown'].every(k => isCount(m[k])) && m.on + m.off + m.unknown === c.left
    && validRows(m.rows, ['date', 'end'], r => realDate(r.date) && ['on_end', 'off_by_end', 'unknown'].includes(r.end))
    && sum(m.rows.map(r => r.packs)) + c.left_unlisted === c.left ? m : null;
}
// How many listings are not counted in the estimated end dates, of a file of the same build as the summary, else null.
const uncertainOf = (m, d) => sameKeys(m, ['v', 'generated_at', 'uncertain']) && m.v === 1 && m.generated_at === d.generated_at && isCount(m.uncertain) ? m.uncertain : null;
// How often a package that left was back, of a file of the same build as the summary, else null.
const backOf = (m, d) => sameKeys(m, ['v', 'generated_at', 'back']) && m.v === 1 && m.generated_at === d.generated_at && validBack(m.back) && m.back.last_capture === d.snapshot_date ? m.back : null;
// Puts a question whose file came late into a page that is already shown. The others stay as they are: what is open and where the focus is.
function addLate(key) {
  const answered = QUESTIONS.filter(q => data[q.key]);
  if (answered.length === 1) { render(); return; }   // no question was shown before it
  const at = answered.findIndex(q => q.key === key);
  const next = answered[at + 1], {item, panel} = question(answered[at]);
  const menu = document.querySelectorAll('.rs-menu')[0], panels = document.querySelectorAll('.rs-panels')[0];
  menu.insertBefore(item, next ? menu.children[at] : null);
  panels.insertBefore(panel, next ? panels.children[at] : null);
  show(fromAddress() === answered[at].id ? answered[at].id : open);
}
// Draws the panel of a question again in its place, once a file that adds to it has arrived. A panel that the reader is using (focus inside it, or a list
// or the method opened) is left as it is, without the addition, so that nothing closes and the focus does not move.
function redraw(key) {
  const answered = QUESTIONS.filter(q => data[q.key]), at = answered.findIndex(q => q.key === key);
  const panels = document.querySelectorAll('.rs-panels')[0], old = panels.children[at];
  if (old.contains(document.activeElement) || old.querySelectorAll('details[open]').length) return;
  panels.replaceChild(question(answered[at]).panel, old);
  show(open);
}
function render() {
  const t = copy[language], root = $('research');
  if (!ready || !root) return;
  root.replaceChildren();
  const answered = data ? QUESTIONS.filter(q => data[q.key]) : [];
  if (!answered.length) { root.appendChild(el('p', 'state', t.rsUnavailable)); return; }
  if (!answered.some(q => q.id === open)) open = (answered.find(q => q.id === fromAddress()) || answered[0]).id;
  const menu = el('ul', 'rs-menu'), panels = el('div', 'rs-panels');
  answered.forEach(q => {
    const {item, panel} = question(q);
    add(menu, item);
    add(panels, panel);
  });
  add(root, add(el('div', 'rs-split'), add(el('nav', null, null, {'aria-label': t.rsMenuLabel}), menu), panels),
    el('p', 'rs-source note', [t.rsSource, data.kanta ? t.rsSourceKela : '', t.rsSourceChanged(dateText(data.snapshot_date))].filter(Boolean).join(' ')));
  show(open);
}
function loadResearch() {
  // The page is drawn as soon as the summary has settled. The questions with a file of their own never hold it back.
  let moves = null, next = null, end = null, back = null, dates = null;
  const withEnd = d => { const found = endOf(end, d); return found ? {...d.c, end: found} : d.c; };
  const withBack = d => { const found = d.e && backOf(back, d); return found ? {...d.e, back: found} : d.e; };
  const withUncertain = d => { const found = d.b && uncertainOf(dates, d); return isCount(found) ? {...d.b, uncertain: found} : null; };
  let summary = null;
  fetchJson('r/end-dates.json').then(m => {
    dates = m;
    if (data && (data.b = withUncertain(summary))) addLate('b');
  }).catch(() => {});
  fetchJson('r/left-end.json').then(m => {
    end = m;
    if (data && data.c && (data.c = withEnd(data)).end) redraw('c');
  }).catch(() => {});
  fetchJson('r/came-back.json').then(m => {
    back = m;
    if (data && data.e && (data.e = withBack(data)).back) redraw('e');
  }).catch(() => {});
  fetchJson('r/date-moves.json').then(m => {
    moves = m;
    if (data && (data.f = movesOf(m, data))) addLate('f');
  }).catch(() => {});
  fetchJson('r/next-listed.json').then(m => {
    next = m;
    if (data && (data.g = nextOf(m, data))) addLate('g');
  }).catch(() => {});
  fetchJson('r/summary.json').then(d => {
    // The same small file carries the source dates for the page chrome, but only a file that passes every check is used at all.
    summary = d;
    data = validData(d) ? {...d, b: withUncertain(d), c: withEnd(d), e: withBack(d), f: movesOf(moves, d), g: nextOf(next, d)} : null;
    if (data) { try { renderChrome(d); } catch (_) {} }
    ready = true; render();
  }, () => { ready = true; render(); });
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'research') {
  start(render);
  if (typeof addEventListener === 'function') addEventListener('hashchange', () => { if (data && QUESTIONS.some(q => q.id === fromAddress() && data[q.key])) show(fromAddress()); });
  loadResearch();
  markReady();
}
