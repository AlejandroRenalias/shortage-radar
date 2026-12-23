// Medicine boxes: the medicines that a visitor has added, one box for each name, with one square for each package (home page and My medicines).
// The names are saved on this device only (localStorage). boxes.json (scripts/boxes.py) is one file for every visitor, so no request tells which medicines somebody has.
// A box says how many packages are on Fimea's list. It never says that a package is available, or that one can replace another.
const BX_KEY = 'sr-names-v1', BX_MAX = 30, BX_ROWS = 8, BX_MANY = 24;
let bxDoc = null, bxState = 'idle', bxEvents = new Map(), bxOpen = '';   // bxState: 'idle', 'loading', 'ready' or 'failed'; bxEvents: {package number: notice}; bxOpen: the key of the open box

// ---- What is saved: {atc, name, strength}. An empty name is the whole substance, an empty strength every strength.
const bxText = (x, size) => typeof x === 'string' && x.length <= size;
const bxItem = x => fwObject(x) && /^[A-Z]\d\d(?:[A-Z](?:[A-Z](?:\d\d)?)?)?$/.test(x.atc) && bxText(x.name, 200) && bxText(x.strength, 200) ? {atc: x.atc, name: x.name, strength: x.strength} : null;
const bxKey = item => [item.atc, fold(item.name), normalizeStrength(item.strength)].join('|');
function bxParse(text) {
  if (text === null || text === undefined) return {status: 'ok', items: []};
  let d;
  try { d = JSON.parse(text); } catch (_) { return {status: 'corrupt', items: []}; }
  if (!fwObject(d) || d.v !== 1 || !Array.isArray(d.items)) return {status: 'corrupt', items: []};
  const seen = new Set();
  return {status: 'ok', items: d.items.map(bxItem).filter(x => x && !seen.has(bxKey(x)) && seen.add(bxKey(x))).slice(0, BX_MAX)};
}
function bxRead() {
  let text;
  try { text = localStorage.getItem(BX_KEY); } catch (_) { return {status: 'blocked', items: []}; }
  return bxParse(text);
}
// Reads the list again before each change, so a change of another tab is not lost. Returns '' or why nothing was saved: 'limit' or 'full'.
function bxWrite(change) {
  const now = bxRead(), items = now.status === 'blocked' ? null : change(now.items);
  if (!items) return 'full';
  if (items.length > BX_MAX) return 'limit';
  try { localStorage.setItem(BX_KEY, JSON.stringify({v: 1, items})); return ''; } catch (_) { return 'full'; }
}
// The newest is first: on a phone it is the box that the visitor sees after adding it.
const bxAdd = item => bxWrite(items => [bxItem(item), ...items.filter(x => bxKey(x) !== bxKey(item))]);
const bxRemove = key => bxWrite(items => items.filter(x => bxKey(x) !== key));

// ---- The file. A row that does not fit withholds all of it, so that no count is ever made from a part.
const bxRowValid = (r, forms) => Array.isArray(r) && [r[0], r[2], r[3]].every(x => typeof x === 'string') && r[0] !== '' && forms[r[1]] !== undefined && /^[012]+$/.test(r[3])
  && (r[4] || []).length === r[3].replace(/0/g, '').length && (r[4] || []).every(v => /^\d{6}$/.test(v)) && Object.entries(r[5] || {}).every(([i, day]) => Number(i) < r[3].length && fwDate(day));
const bxValid = d => fwObject(d) && d.v === 1 && Array.isArray(d.forms) && fwObject(d.pages) && Array.isArray(d.unresolved)
  && Object.values(d.pages).every(p => Array.isArray(p) && p[0] && p[1] && Array.isArray(p[5]) && p[5].length > 0 && p[5].every(r => bxRowValid(r, d.forms)));
// Loads boxes.json once, and again after a failure. `build` is the current.json of this visit: a file of another build is not used, because the two would not agree.
function bxLoad(build, done) {
  if (bxState === 'loading' || bxState === 'ready') return;
  bxState = 'loading';
  Promise.all([fetchJson('boxes.json'), build]).then(([d, current]) => {
    if (!bxValid(d) || !sameBuild(d, current)) throw Error('boxes.json');
    bxDoc = d; bxEvents = new Map(relevant(current.events || []).map(e => [packageNumber(e), e])); bxState = 'ready';
  }).catch(() => { bxState = 'failed'; }).then(done);
}

// ---- What a box holds
const bxRowsOf = item => bxDoc && bxDoc.pages[item.atc] ? bxDoc.pages[item.atc][5].filter(r => (!item.name || nameStarts(r[0], item.name)) && (!item.strength || normalizeStrength(r[2]) === normalizeStrength(item.strength))) : [];
// The packages of a box: how many there are, how many are on the list (`now`: have started), and the last date of leaving when every one of them leaves the market.
function bxFacts(item) {
  const rows = bxRowsOf(item), digits = rows.map(r => r[3]).join(''), days = rows.flatMap(r => Object.values(r[5] || {}));
  return {rows, digits, all: digits.length, on: digits.replace(/0/g, '').length, now: digits.replace(/[02]/g, '').length, leaves: days.length && days.length === digits.length ? days.sort().pop() : ''};
}
const bxCap = s => s.charAt(0).toLocaleUpperCase(language) + s.slice(1);
const bxSubstance = atc => { const p = bxDoc && bxDoc.pages[atc]; return p ? bxCap(language === 'fi' ? p[0] : p[1]) : ''; };
const bxTitle = item => item.name || bxSubstance(item.atc) || item.atc;
const bxForm = place => { const [fi, en] = bxDoc.forms[place]; return language === 'fi' || !en ? fi : en; };
// A few names are on two pages ("Canesten", a cream and a pessary). Their boxes also say the form.
const bxTwins = new WeakMap();
function bxTwin(item) {
  if (!item.name || !bxDoc) return false;
  let pages = bxTwins.get(bxDoc);
  if (!pages) {
    bxTwins.set(bxDoc, pages = new Map());
    for (const [atc, p] of Object.entries(bxDoc.pages)) for (const r of p[5]) { const name = fold(r[0]); if (!pages.has(name)) pages.set(name, new Set()); pages.get(name).add(atc); }
  }
  return [...(pages.get(fold(item.name)) || [])].some(atc => atc !== item.atc);
}
function bxSmall(item, rows) {
  const form = rows.length && bxTwin(item) ? bxCap(bxForm(rows[0][1])) : '', strength = item.strength ? strengthText({strength: item.strength}) : '';
  return [strength, form].filter(Boolean).join(', ');
}
// A name that the register data give to a listed package in two ways: whether it is on the list is not known.
const bxUnresolved = item => Boolean(item.name && bxDoc.unresolved.some(label => labelMatches(label, parseLabel(item.name))));
// The band of a box: [colour, words, date]. Red: on the list. Amber: on the list, starts later. Black: every package leaves the market. A box that is not on the list has no colour.
function bxBand(item, facts) {
  const t = copy[language];
  if (bxState !== 'ready') return ['unknown', bxState === 'failed' ? t.myUnchecked : t.ptLoading];
  if (bxUnresolved(item)) return ['unknown', t.myUnchecked];
  if (!facts.all) return ['unknown', t.bxNone];
  if (facts.now) return ['on', t.bxOn(numberText(facts.on), numberText(facts.all))];
  if (facts.on) return ['soon', t.bxSoon(numberText(facts.on), numberText(facts.all))];
  return facts.leaves ? ['go', t.myLeaves, facts.leaves] : ['off', t.bxNot];
}
const bxSquares = digits => `<span class="sp-squares${digits.length > BX_MANY ? ' bx-many' : ''}" aria-hidden="true">${[...digits].map(d => `<i class="mm-${['off', 'on', 'soon'][d]}"></i>`).join('')}</span>`;

// ---- An open box: one line for each strength, with the dates of the packages on the list
// The dates of some notices in words: one date, or the first and the last of several. A package that leaves the market has that date in place of the estimate (endShown in lib.js).
function bxDates(numbers) {
  const t = copy[language], found = new Map();
  for (const e of numbers.map(v => bxEvents.get(v)).filter(Boolean)) {
    const soon = statusOf(e) === 'soon', last = endShown(e, t.sbEnd), [label, day] = soon ? [t.sbStarts, e.UnavailableFrom] : [last.label, last.exit ? e.market_exit : e.EndingDate];
    if (!found.has(label)) found.set(label, new Set());
    found.get(label).add(parsedDate(day) ? day : '');
  }
  return [...found].map(([label, days]) => {
    const known = [...days].filter(Boolean).sort(), span = [...new Set([known[0], known[known.length - 1]])].filter(Boolean).map(dateText);
    return `${bxCap(label)}: ${[span.join(' – '), days.has('') ? t.notKnown : ''].filter(Boolean).join(', ')}`;
  });
}
function bxLines(item, facts) {
  const lines = new Map();
  for (const r of facts.rows) {
    const key = r[1] + '|' + r[2], line = lines.get(key) || {form: r[1], strength: r[2], digits: '', numbers: [], names: new Set()};
    line.digits += r[3]; line.numbers.push(...(r[4] || [])); line.names.add(r[0]); lines.set(key, line);
  }
  return [...lines.values()];
}
const bxHref = (item, strength) => `substance.html?atc=${encodeURIComponent(item.atc)}${item.name || strength ? '#' + new URLSearchParams(Object.assign({}, item.name && {name: item.name}, strength && {strength})) : ''}`;
function bxLine(item, line, forms) {
  const t = copy[language], on = line.digits.replace(/0/g, '').length, [name] = line.names, dates = bxDates(line.numbers);
  const small = [line.names.size === 1 && item.name && fold(name) !== fold(item.name) ? name : '', forms ? bxCap(bxForm(line.form)) : ''].filter(Boolean).join(', ');
  return `<li><a href="${esc(bxHref(item, line.strength))}">${esc(line.strength ? strengthText({strength: line.strength}) : t.sbNoStrength)}</a>${bxSquares(line.digits)}<span class="sp-n">${esc(t.mmOf(numberText(on), numberText(line.digits.length)))}<span class="sr-only"> ${esc(t.sbOnList)}</span></span>`
    + `${small ? `<small>${esc(small)}</small>` : ''}${dates.map(x => `<small class="bx-date">${esc(x)}</small>`).join('')}</li>`;
}
function bxSheet(item, facts, saved, id) {
  const t = copy[language], lines = bxLines(item, facts), forms = new Set(lines.map(x => x.form)).size > 1, key = esc(bxKey(item)), page = bxDoc && bxDoc.pages[item.atc];
  const shown = lines.length > BX_ROWS + 1 ? [...lines.filter(x => /[12]/.test(x.digits)), ...lines.filter(x => !/[12]/.test(x.digits))].slice(0, BX_ROWS) : lines;
  return `<div class="my-sheet bx-sheet" id="${id}-sheet"><ul class="bx-lines">${shown.map(line => bxLine(item, line, forms)).join('')}</ul>`
    + (page && page[4] && !item.name ? `<p>${esc(t.sbUnclear(page[4]))}</p>` : '')
    + `<div class="my-acts">${saved ? `<button type="button" class="my-act" data-bx-remove="${key}" aria-label="${esc(`${t.bxRemove}: ${bxTitle(item)}`)}">${esc(t.bxRemove)}</button>` : `<button type="button" class="my-act" data-bx-add="${key}" aria-label="${esc(`${t.bxAdd}: ${bxTitle(item)}`)}">${esc(t.bxAdd)}</button>`}`
    + `${facts.all ? `<a class="my-act" href="${esc(bxHref(item, ''))}">${esc(t.ptPacksOf(bxSubstance(item.atc)))}</a>` : ''}</div></div>`;
}
function bxBox(item, i, prefix, saved) {
  const facts = bxFacts(item), [color, words, date] = bxBand(item, facts), key = bxKey(item), open = bxOpen === key, id = `${prefix}-${i}`, title = bxTitle(item), small = bxSmall(item, facts.rows);
  const p = bxDoc && !item.name && bxDoc.pages[item.atc], mark = p && language !== 'fi' && p[3] === 1 ? ' lang="fi"' : p && language === 'fi' && p[3] === 2 ? ' lang="en"' : '';
  return `<li><button type="button" class="my-box bx-box my-${color}" id="${id}" data-bx-open="${esc(key)}" aria-expanded="${open}"><span class="my-what"><b${/[^\s/-]{12}/.test(title) ? ' class="my-long"' : ''}${mark}>${nameHtml(title)}</b>${small ? `<span>${esc(small)}</span>` : ''}${bxSquares(facts.digits)}</span>`
    + `<span class="my-band"><span>${esc(words)}</span>${date ? `<strong>${esc(nearDate(date))}</strong>` : ''}</span></button>${open ? bxSheet(item, facts, saved, id) : ''}</li>`;
}
// `prefix` begins the ids of the boxes. `saved`: whether an item is on the list of this device.
const bxBoxes = (items, prefix, saved) => items.map((item, i) => bxBox(item, i, prefix, saved(item))).join('');
// The same boxes at the end of a list that is built from elements (My medicines). Every text of the file and of this device is escaped above.
const bxPut = (list, items, prefix) => list.insertAdjacentHTML('beforeend', bxBoxes(items, prefix, () => true));

// ---- Which boxes a typed text means
const bxIndexes = new WeakMap();
// The names of the file, once for each page that has them, grouped by the first letters of their words (groupByStart in patient.js).
function bxNames(doc) {
  let names = bxIndexes.get(doc);
  if (names) return names;
  const rows = new Map();
  for (const [atc, p] of Object.entries(doc.pages)) for (const r of p[5]) {
    const key = atc + '|' + r[0];
    if (!rows.has(key)) rows.set(key, {atc, name: r[0], strengths: []});
    rows.get(key).strengths.push(r[2]);
  }
  bxIndexes.set(doc, names = groupByStart([...rows.values()]));
  return names;
}
const bxCovers = (box, item) => box.atc === item.atc && (!box.name || (item.name && nameStarts(item.name, box.name))) && (!box.strength || normalizeStrength(box.strength) === normalizeStrength(item.strength));
// The boxes for a typed text: [{item, exact}]. First the substance with that name, then the names that are the typed text, then the others, those on the list first.
// `listed` are the listed packages that the search found by another word, as their substance.
function bxFind(text, substance, listed) {
  if (bxState !== 'ready') return [];
  const parsed = parseLabel(text), typed = parsed.words.join(' '), found = [], strengthsOf = item => [...new Map(bxRowsOf(item).filter(r => r[2] && strengthMatches(r[2], parsed.strength)).map(r => [normalizeStrength(r[2]), r[2]])).values()];
  const add = (item, exact) => { if (bxRowsOf(item).length && !found.some(x => bxCovers(x.item, item) && x.item.name)) found.push({item, exact}); };
  if (substance) for (const strength of parsed.strength ? strengthsOf({atc: substance.atc, name: '', strength: ''}) : ['']) add({atc: substance.atc, name: '', strength}, true);
  const names = candidates(bxNames(bxDoc), parsed).map(e => ({e, m: labelMatch(e, parsed)})).filter(x => x.m).map(({e, m}) => ({atc: e.atc, name: e.name, strength: m.strength}));
  for (const e of listed) { const page = bxDoc.pages[e.atc], row = page && page[5].find(r => (r[4] || []).includes(packageNumber(e))); if (row) names.push({atc: e.atc, name: row[0], strength: parsed.strength ? row[2] : ''}); }
  // The shorter name first, so that "Marevan" also holds "Marevan Forte" and there is one box for both.
  names.sort((x, y) => x.name.length - y.name.length).forEach(item => add(item, fold(item.name) === typed));
  const rank = x => x.exact ? 0 : bxFacts(x.item).on ? 1 : 2;
  return found.map(x => [rank(x), x]).sort((x, y) => x[0] - y[0] || (x[0] ? x[1].item.name.localeCompare(y[1].item.name, language) : 0)).map(x => x[1]);
}
// The box for one package, by its number or by the row of the register that its data file has (followPack in lib.js).
function bxForPackage(e) {
  if (bxState !== 'ready' || !e || !bxDoc.pages[e.atc]) return null;
  const rows = bxDoc.pages[e.atc][5], row = rows.find(r => (r[4] || []).includes(e.NordicArticleNumber)) || rows.find(r => r[0] === e.name && normalizeStrength(r[2]) === normalizeStrength(e.strength));
  return row ? {atc: e.atc, name: row[0], strength: row[2]} : null;
}
