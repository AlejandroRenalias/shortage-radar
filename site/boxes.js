// Medicine boxes: the medicines that a visitor has added, one box for each name, with one square for each package (home page and My medicines).
// The names are saved on this device only (localStorage). boxes.json (scripts/boxes.py) is one file for every visitor, so no request tells which medicines somebody has.
// A box says how many packages are on Fimea's list. It never says that a package is available, or that one can replace another.
const BX_KEY = 'sr-names-v1', BX_MAX = 30, BX_ROWS = 8, BX_MANY = 24, BX_WAIT = 3000, BX_PAGES = 12;
let bxDoc = null, bxState = 'idle', bxEvents = new Map(), bxOpen = '';   // bxState: 'idle', 'loading', 'slow' (still loading after BX_WAIT ms: nothing waits for it any more), 'ready' or 'failed'; bxEvents: {package number: notice}; bxOpen: the key of the open box

// ---- What is saved: {atc, name, strength}. An empty name is the whole substance, an empty strength every strength. A substance also has `title`, its Finnish and English name, for a visit
// in which the file does not load. `form`, [Finnish, English], is there only when the visitor chose one of several forms; a box without it has every form. One that is there and cannot be read is a fault of the whole entry: as a box of every form it would answer another question.
const bxText = (x, size) => typeof x === 'string' && x.length <= size;
function bxItem(x) {
  if (!(fwObject(x) && /^[A-Z]\d\d(?:[A-Z](?:[A-Z](?:\d\d)?)?)?$/.test(x.atc) && bxText(x.name, 200) && bxText(x.strength, 200))) return null;
  const titled = !x.name && Array.isArray(x.title) && x.title.length === 2 && x.title.every(name => bxText(name, 300) && name);
  const formed = Array.isArray(x.form) && x.form.length === 2 && x.form.every(form => bxText(form, 300)) && formKey(x.form);
  if (!formed && x.form !== undefined) return null;
  return Object.assign({atc: x.atc, name: x.name, strength: x.strength}, titled && {title: [...x.title]}, formed && {form: [...x.form]});
}
// The form is known by its Finnish text, which is of the register: the English name is of scripts/form_names.py, and can be new or another one at the next visit.
// Two Finnish spellings can be one form (`form_key` in scripts/substances.py): with the file it is the spelling that the page of the box has, so a box saved with the other one is the same box.
function bxKey(item) {
  let form = item.form;
  if (form && bxDoc && bxDoc.pages[item.atc]) {
    const key = formKey(bxFormNow(form)), row = bxDoc.pages[item.atc][5].find(r => formKey(bxDoc.forms[r[1]]) === key);
    if (row) form = bxDoc.forms[row[1]];
  }
  return [item.atc, fold(item.name), normalizeStrength(item.strength), ...(form ? [fold(form[0] || form[1])] : [])].join('|');
}
// status: 'corrupt' when nothing could be read, 'part' when an entry is left out because it could not be read.
function bxParse(text) {
  if (text === null || text === undefined) return {status: 'ok', items: []};
  let d;
  try { d = JSON.parse(text); } catch (_) { return {status: 'corrupt', items: []}; }
  if (!fwObject(d) || d.v !== 1 || !Array.isArray(d.items)) return {status: 'corrupt', items: []};
  const seen = new Set(), read = d.items.map(bxItem), bad = read.filter(x => !x).length;
  return {status: !bad ? 'ok' : bad < read.length ? 'part' : 'corrupt', items: read.filter(x => x && !seen.has(bxKey(x)) && seen.add(bxKey(x))).slice(0, BX_MAX)};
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
// The newest is first: on a phone it is the box that the visitor sees after adding it. A form that is not known is not saved.
const bxAdd = item => bxWrite(items => [bxItem(Object.assign({}, item, item.form && !formKey(item.form) && {form: undefined}, bxDoc && bxDoc.pages[item.atc] && {title: bxDoc.pages[item.atc].slice(0, 2)})), ...items.filter(x => bxKey(x) !== bxKey(item))]);
const bxRemove = key => bxWrite(items => items.filter(x => bxKey(x) !== key));

// ---- The file. A row that does not fit withholds all of it, so that no count is ever made from a part.
const bxRowValid = (r, forms) => Array.isArray(r) && [r[0], r[2], r[3]].every(x => typeof x === 'string') && r[0] !== '' && forms[r[1]] !== undefined && /^[012]+$/.test(r[3])
  && (r[4] || []).length === r[3].replace(/0/g, '').length && (r[4] || []).every(v => /^\d{6}$/.test(v)) && Object.entries(r[5] || {}).every(([i, day]) => Number(i) < r[3].length && fwDate(day));
const bxValid = d => fwObject(d) && d.v === 1 && Array.isArray(d.forms) && fwObject(d.pages) && Array.isArray(d.unresolved)
  && Object.values(d.pages).every(p => Array.isArray(p) && p[0] && p[1] && Array.isArray(p[4]) && p[4].every(r => Array.isArray(r) && [r[0], r[2]].every(x => typeof x === 'string') && d.forms[r[1]] !== undefined && Number.isInteger(r[3]) && r[3] > 0 && (r[4] === undefined || Array.isArray(r[4]) && r[4].every(s => typeof s === 'string' && s !== ''))) && Array.isArray(p[5]) && p[5].length > 0 && p[5].every(r => bxRowValid(r, d.forms))
    && Array.isArray(p[6]) && p[6].every(code => typeof code === 'string'));
// Loads boxes.json once, and again after a failure. `build` is the current.json of this visit: a file of another build is not used, because the two would not agree.
function bxLoad(build, done) {
  if (bxState !== 'idle' && bxState !== 'failed') return;
  bxState = 'loading';
  const timer = setTimeout(() => { if (bxState === 'loading') { bxState = 'slow'; done(); } }, BX_WAIT);
  Promise.all([fetchJson('boxes.json'), build]).then(([d, current]) => {
    if (!bxValid(d) || !sameBuild(d, current)) throw Error('boxes.json');
    bxDoc = d; bxEvents = new Map(onePerVnr(relevant(current.events || []), packageNumber).map(e => [packageNumber(e), e])); bxState = 'ready';
  }).catch(() => { bxState = 'failed'; }).then(() => { clearTimeout(timer); done(); });
}

// ---- What a box holds
// The form of a saved box as the file names it now.
const bxFormNow = form => bxDoc && form[0] && bxDoc.forms.find(f => fold(f[0]) === fold(form[0])) || form;
// A box of one form also has the packages whose form the register does not settle: without them it could say "Not on the list" while one of its packages is on it. The open box says which they are.
function bxRowsOf(item) {
  const form = item.form && formKey(bxFormNow(item.form)), page = bxDoc && bxDoc.pages[item.atc];
  return page ? page[5].filter(r => (!item.name || nameStarts(r[0], item.name)) && (!item.strength || normalizeStrength(r[2]) === normalizeStrength(item.strength)) && (!form || ['', form].includes(formKey(bxDoc.forms[r[1]])))) : [];
}
// The packages of a box: how many there are, how many are on the list (`now`: have started), and the last date of leaving when every one of them leaves the market.
function bxFacts(item) {
  const rows = bxRowsOf(item), digits = rows.map(r => r[3]).join(''), days = rows.flatMap(r => Object.values(r[5] || {}));
  return {rows, digits, all: digits.length, on: digits.replace(/0/g, '').length, now: digits.replace(/[02]/g, '').length, leaves: days.length && days.length === digits.length ? days.sort().pop() : ''};
}
const bxCap = s => s.charAt(0).toLocaleUpperCase(language) + s.slice(1);
const bxSubstance = atc => { const p = bxDoc && bxDoc.pages[atc]; return p ? bxCap(language === 'fi' ? p[0] : p[1]) : ''; };
const bxTitle = item => item.name || bxSubstance(item.atc) || (item.title ? bxCap(item.title[language === 'fi' ? 0 : 1]) : item.atc);
// What the file says once for each name: the codes of the pages with a trade name, and of the pages with a substance name (Finnish or English).
const bxTables = new WeakMap();
function bxTable() {
  let table = bxTables.get(bxDoc);
  if (table) return table;
  bxTables.set(bxDoc, table = {trade: new Map(), substance: new Map()});
  const put = (map, name, atc) => { const key = fold(name); if (!map.has(key)) map.set(key, new Set()); map.get(key).add(atc); };
  for (const [atc, p] of Object.entries(bxDoc.pages)) { put(table.substance, p[0], atc); put(table.substance, p[1], atc); for (const r of p[5]) put(table.trade, r[0], atc); }
  return table;
}
// The other pages with the same name, or with the same substance: diclofenac is a tablet, a gel and eye drops, each on its own page. No box of one of them speaks for the others.
function bxSisters(item) {
  if (!bxDoc || !bxDoc.pages[item.atc]) return [];
  const {trade, substance} = bxTable(), page = bxDoc.pages[item.atc];
  const codes = item.name ? [...(trade.get(fold(item.name)) || [])] : [...page[6], ...substance.get(fold(page[0])), ...substance.get(fold(page[1]))];
  return [...new Set(codes)].filter(atc => atc !== item.atc && bxDoc.pages[atc]);
}
// The forms of some rows, [Finnish, English], each once.
const bxForms = rows => [...new Map(rows.map(r => [formKey(bxDoc.forms[r[1]]), bxDoc.forms[r[1]]])).values()];
// The forms of a box: those of its packages, and then the known ones that only its unclear packages have. Without the last, a box of one form would count them as its own.
function bxFormsOf(item) {
  const forms = bxForms(bxRowsOf(item)), keys = new Set(forms.map(formKey));
  return [...forms, ...bxForms(bxUnclearRows(item)).filter(form => formKey(form) && !keys.has(formKey(form)))];
}
// Under the name: the strength of the box, and its form, or how many forms it has. With sisters it also has what tells it from them: the first of its forms, the one trade name of the page, or its
// strengths when the form is the same too.
// Each part is [text, form]: `form` is the one that the text names and that is marked as Finnish when it has no English name (formHtml in lib.js).
function bxParts(item, rows) {
  const t = copy[language], sisters = rows.length ? bxSisters(item) : [], all = item.form ? [bxFormNow(item.form)] : bxFormsOf(item), known = all.filter(formKey), forms = known.length ? known : all, brand = sisters.length && !item.name && bxDoc.pages[item.atc][2], parts = [[item.strength ? strengthText({strength: item.strength}) : ''], [brand || '']];
  if (forms.length > 1) parts.push(sisters.length && !brand ? [t.ptWordOthers(formName(forms[0])), forms[0]] : [t.bxForms(numberText(forms.length))]);
  else if (forms.length) parts.push([formName(forms[0]), forms[0]]);
  // A form that is not known can be one of the others, so it is not counted with them.
  if (forms.length < all.length) parts.push([t.formUnknown]);
  if (sisters.length && item.name && !item.strength) {
    const strengths = [...new Set(rows.map(r => r[2]).filter(Boolean))], first = atc => bxForms(bxRowsOf({atc, name: item.name, strength: ''}))[0];
    if (strengths.length === 1 && sisters.some(atc => formKey(first(atc)) === formKey(forms[0]))) parts.push([strengthText({strength: strengths[0]})]);
  }
  return parts.filter(([text]) => text);
}
const bxSmall = (item, rows) => bxParts(item, rows).map(([text]) => text).join(', ');
const bxSmallHtml = (item, rows) => bxParts(item, rows).map(([text, form]) => form && formLang(form) ? esc(text).replace(esc(formName(form)), () => formHtml(form)) : esc(language === 'fi' ? hyphenated(text) : text)).join(', ');
// The whole name of a box for a screen reader: two boxes can differ in the strength or the form only.
const bxLabel = item => [bxTitle(item), bxSmall(item, bxRowsOf(item))].filter(Boolean).join(', ');
// A name that the register data give to a listed package in two ways: whether it is on the list is not known.
const bxUnresolved = item => Boolean(item.name && bxDoc.unresolved.some(label => labelMatches(label, parseLabel(item.name))));
// What is said when a box is added or removed: its name, with the strength and the form that the visitor chose.
const bxSaid = item => [bxTitle(item), item.strength ? strengthText({strength: item.strength}) : '', item.form ? formName(bxFormNow(item.form)) : ''].filter(Boolean).join(', ');
// The packages of a box with unclear register data: they have no square and no row, so nothing is said of them but their number. One whose strength or form is not known can be of any box of its name,
// and one whose strength the page writes in several ways (r[4]) of a box of each.
function bxUnclearRows(item) {
  const page = bxDoc && bxDoc.pages[item.atc], form = item.form && formKey(bxFormNow(item.form));
  return page ? page[4].filter(r => (!item.name || unclearNamed(r[0], item.name)) && (!item.strength || !r[2] || [r[2], ...(r[4] || [])].some(s => normalizeStrength(s) === normalizeStrength(item.strength))) && (!form || ['', form].includes(formKey(bxDoc.forms[r[1]])))) : [];
}
const bxUnclear = item => bxUnclearRows(item).reduce((n, r) => n + r[3], 0);
// The band of a box: [colour, words, date]. Red: on the list. Amber: on the list, starts later. Black: every package leaves the market. A box that is not on the list has no colour.
// An unclear package can stay on the market, and one without a number cannot be found on the list: the band then speaks for the others only, and says so.
function bxBand(item, facts) {
  const t = copy[language];
  if (bxState !== 'ready') return ['unknown', bxState === 'failed' ? t.myUnchecked : t.ptLoading];
  if (bxUnresolved(item)) return ['unknown', t.myUnchecked];
  const unclear = bxUnclear(item);
  if (!facts.all) return ['unknown', unclear ? t.bxOnlyUnclear(unclear) : t.bxNone];
  if (facts.now) return ['on', t.bxOn(numberText(facts.on), numberText(facts.all))];
  if (facts.on) return ['soon', t.bxSoon(numberText(facts.on), numberText(facts.all))];
  return unclear ? ['off', t.bxNotUnclear(unclear)] : facts.leaves ? ['go', t.myLeaves, facts.leaves] : ['off', t.bxNot];
}
const bxSquares = digits => `<span class="sp-squares${digits.length > BX_MANY ? ' bx-many' : ''}" aria-hidden="true">${[...digits].map(d => `<i class="mm-${['off', 'on', 'soon'][d]}"></i>`).join('')}</span>`;

// ---- An open box: one line for each strength, with the dates of the packages on the list
// The dates of some notices in words, as {soon, text}: one date, or the first and the last of several; estimates that have passed are apart from the others. A package that leaves the market has that date in place of the estimate (endShown in lib.js).
// Dates of different kinds are of different packages, so each then says of how many: "reported start 4 Jan" above "estimated end 15 Jan" is not one shortage of eleven days. So does the date of leaving the market when other packages of the line (`all`: how many it has) stay.
// `estimate`: the text has an estimated end.
function bxDates(numbers, all) {
  const t = copy[language], found = new Map();
  for (const e of numbers.map(v => bxEvents.get(v)).filter(Boolean)) {
    const soon = statusOf(e) === 'soon', last = endShown(e, t.sbEnd), [label, day] = soon ? [t.sbStarts, e.UnavailableFrom] : [last.label, last.exit ? e.market_exit : e.EndingDate];
    const known = parsedDate(day), ahead = known ? known.valueOf() - todayUTC() : 1, key = `${soon ? 1 : ''}|${soon || last.exit || ahead > 0 ? '' : ahead ? 'sbPassed' : 'sbToday'}|${last.exit && !soon ? 1 : ''}|${label}`;
    if (!found.has(key)) found.set(key, {days: new Set(), events: new Set()});
    found.get(key).days.add(known ? day : ''); found.get(key).events.add(e);
  }
  return [...found].map(([key, {days, events}]) => {
    const [soon, note, exit, one] = key.split('|'), label = one === t.leavesLabel && events.size > 1 && events.size < all && t.bxLeave || one, part = (found.size > 1 || exit && events.size < all) && t.bxPart ? `${t.bxPart(events.size)}: ${label.charAt(0).toLowerCase()}${label.slice(1)}` : bxCap(label);
    const known = [...days].filter(Boolean).sort(), span = [...new Set([known[0], known[known.length - 1]])].filter(Boolean).map(dateText);
    return {soon: Boolean(soon), estimate: !soon && !exit && known.length > 0, text: `${part}${part.includes(':') ? ' ' : ': '}${[span.join(' – '), days.has('') ? t.notKnown : ''].filter(Boolean).join(', ')}${note && t[note] ? ` (${t[note]})` : ''}`};
  });
}
// Two Finnish texts can have one English name ("injektio/infuusioneste", "injektio-/infuusioneste"): they are one form, here as in the count of the forms.
function bxLines(item, facts) {
  const lines = new Map();
  for (const r of facts.rows) {
    const key = formKey(bxDoc.forms[r[1]]) + '|' + r[2], line = lines.get(key) || {form: r[1], strength: r[2], digits: '', numbers: [], names: new Set()};
    line.digits += r[3]; line.numbers.push(...(r[4] || [])); line.names.add(r[0]); lines.set(key, line);
  }
  return [...lines.values()];
}
// `form`: the one form that the page opens, when the box or its lines have several.
function bxHref(item, strength, form = item.form && bxFormNow(item.form)) {
  const from = new URLSearchParams(Object.assign({}, item.name && {name: item.name}, strength && {strength}, form && formKey(form) && {form: formKey(form)})).toString();
  return `substance.html?atc=${encodeURIComponent(item.atc)}${from ? `#${from}` : ''}`;
}
function bxLine(item, line, forms) {
  const t = copy[language], form = bxDoc.forms[line.form], on = line.digits.replace(/0/g, '').length, [name] = line.names, dates = bxDates(line.numbers, line.digits.length);
  // The link has said the form to a screen reader.
  const other = line.names.size === 1 && item.name && fold(name) !== fold(item.name) ? esc(name) : '', small = [other, forms ? `<span aria-hidden="true">${other ? ', ' : ''}${formHtml(form)}</span>` : ''].join('');
  return `<li><a href="${esc(bxHref(item, line.strength, forms ? form : undefined))}">${esc(line.strength ? strengthText({strength: line.strength}) : t.sbNoStrength)}${forms ? `<span class="sr-only">, ${formHtml(form, formName(form))}</span>` : ''}</a>${bxSquares(line.digits)}<span class="sp-n">${esc(t.mmOf(numberText(on), numberText(line.digits.length)))}<span class="sr-only"> ${esc(t.sbOnList)}</span></span>`
    + `${small ? `<small>${small}</small>` : ''}${dates.map(x => `<small class="bx-date${x.soon ? ' bx-soon' : ''}">${esc(x.text)}</small>`).join('')}</li>`;
}
// Strengths with a package on the list come first; those after the eighth are behind "Show all". `id`: the id of the box. Its sheet and the button in it have their own ids after it, so the focus can come back after a redraw.
function bxSheet(item, facts, saved, id) {
  const t = copy[language], lines = bxLines(item, facts), forms = new Set(lines.map(x => formKey(bxDoc.forms[x.form]))).size > 1 || !item.form && bxFormsOf(item).filter(formKey).length > 1, key = esc(bxKey(item));
  const many = lines.length > BX_ROWS + 1, sorted = many ? [...lines.filter(x => /[12]/.test(x.digits)), ...lines.filter(x => !/[12]/.test(x.digits))] : lines, first = many ? Math.max(BX_ROWS, lines.filter(x => /[12]/.test(x.digits)).length) : lines.length;
  const list = part => `<ul class="bx-lines">${part.map(line => bxLine(item, line, forms)).join('')}</ul>`, unclear = bxUnclear(item);
  return `<div class="my-sheet bx-sheet" id="${id}-sheet">${list(sorted.slice(0, first))}${first < lines.length ? `<details class="rs-more"><summary>${esc(t.rsShowAll(numberText(lines.length)))}</summary>${list(sorted.slice(first))}</details>` : ''}`
    + (t.endNote && lines.some(line => bxDates(line.numbers, line.digits.length).some(x => x.estimate)) ? `<p class="bx-note">${esc(t.endNote)}</p>` : '')
    + (unclear ? `<p>${esc(t.sbUnclear(unclear))}</p>` : '')
    + `<div class="my-acts">${saved ? `<button type="button" class="my-act" id="${id}-act" data-bx-remove="${key}" aria-label="${esc(`${t.bxRemove}: ${bxLabel(item)}`)}">${esc(t.bxRemove)}</button>` : `<button type="button" class="my-act" id="${id}-act" data-bx-add="${key}" aria-label="${esc(`${t.bxAdd}: ${bxLabel(item)}`)}">${esc(t.bxAdd)}</button>`}`
    + `${facts.all ? `<a class="my-act" href="${esc(bxHref(item, ''))}">${esc(t.ptPacksOf(bxSubstance(item.atc)))}</a>` : ''}</div></div>`;
}
// Brings an opened box into view: first what it opened, then the box itself, which stays in view when both do not fit.
function bxShow(box) { for (const el of [box && box.nextElementSibling, box]) if (el && el.scrollIntoView) el.scrollIntoView({block: 'nearest'}); }
function bxBox(item, i, prefix, saved) {
  const facts = bxFacts(item), [color, words, date] = bxBand(item, facts), key = bxKey(item), open = bxOpen === key, id = `${prefix}-${i}`, title = bxTitle(item), small = bxSmallHtml(item, facts.rows);
  const p = bxDoc && !item.name && bxDoc.pages[item.atc], mark = p && language !== 'fi' && p[3] === 1 ? ' lang="fi"' : p && language === 'fi' && p[3] === 2 ? ' lang="en"' : '';
  return `<li><button type="button" class="my-box bx-box my-${color}" id="${id}" data-bx-open="${esc(key)}" aria-expanded="${open}"><span class="my-what"><b${/[^\s/-]{12}/.test(title) ? ' class="my-long"' : ''}${mark}>${nameHtml(item.name || language !== 'fi' || mark ? title : hyphenated(title))}</b>${small ? `<span>${small}</span>` : ''}${bxSquares(facts.digits)}</span>`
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
const bxCovers = (box, item) => box.atc === item.atc && (!box.name || (item.name && nameStarts(item.name, box.name))) && (!box.strength || normalizeStrength(box.strength) === normalizeStrength(item.strength)) && (!box.form || Boolean(item.form) && formKey(bxFormNow(box.form)) === formKey(bxFormNow(item.form)));
const bxSize = code => bxFacts({atc: code, name: '', strength: ''}).all;
// The pages of a typed substance, with the most packages first: the page that the name index opens (`substance`), those named just so, and their sisters.
function bxPagesOf(typed, substance) {
  const {substance: named} = bxTable(), own = [...new Set([...(substance ? [substance.atc] : []), ...(substance ? named.get(fold(substance.name)) || [] : []), ...(named.get(typed) || [])])].filter(atc => bxDoc.pages[atc]);
  return [...new Set(own.flatMap(atc => [atc, ...bxSisters({atc, name: ''})]))].sort((x, y) => bxSize(y) - bxSize(x));
}
// The pages with the typed word inside the name of the substance ("tyroksiini", levotyroksiininatrium), or with another name of it ("nitroglyseriini"), and their sisters. Medicines of several substances
// are shown only when no single one has the word. A comma in an English name says nothing ("Cholera vaccine, inactivated"). A word that is in too many names says little.
function bxPagesWith(typed) {
  if (typed.length < 5 || /\d/.test(typed)) return [];
  const terms = termsFor(typed).filter(x => x.length >= 5), mixed = ([, p]) => / ja | \+ |,/.test(p[0]) || p[1].includes(' + '), all = Object.entries(bxDoc.pages);
  const found = starts => { const pages = all.filter(([, p]) => [p[0], p[1]].map(fold).some(name => terms.some(x => starts ? startsWord(name, x) : name.includes(x)))), single = pages.filter(x => !mixed(x)); return (single.length ? single : pages).map(([atc]) => atc); };
  const inside = typed.length >= 6 ? found(false) : [], pages = inside.length && inside.length <= BX_PAGES ? inside : found(true);
  return pages.length > BX_PAGES ? [] : [...new Set(pages.flatMap(atc => [atc, ...bxSisters({atc, name: ''})]))].sort((x, y) => bxSize(y) - bxSize(x));
}
// The boxes for a typed text: [{item, exact}]. First the substance with that name, one box for each of its pages, then the names that are the typed text, then the substances with the typed word
// in their name, and then the others, those on the list first. `listed` are the listed packages that the search found by another word, as their substance.
function bxFind(text, substance, listed) {
  if (bxState !== 'ready') return [];
  const parsed = parseLabel(text), typed = parsed.words.join(' '), found = [], fits = strengths => [...new Map(strengths.filter(x => x && strengthMatches(x, parsed.strength)).map(x => [normalizeStrength(x), x])).values()];
  // No second box for the same packages: a shorter name holds the longer ones, and a trade name that all packages of a substance have is that substance.
  const same = (box, item) => bxCovers(box, item) && (box.name || bxFacts(box).all === bxFacts(item).all);
  const add = (item, exact) => { if (bxRowsOf(item).length && !found.some(x => same(x.item, item))) found.push({item, exact}); };
  // A typed strength can be that of several ("2.5" of 2.5 mg / 850 mg and 2.5 mg / 1000 mg): each has its box.
  const addPages = (pages, exact) => { for (const atc of pages) for (const strength of parsed.strength ? fits(bxRowsOf({atc, name: '', strength: ''}).map(r => r[2])) : ['']) add({atc, name: '', strength}, exact); };
  const own = bxPagesOf(typed, substance);
  addPages(own, true);
  const names = candidates(bxNames(bxDoc), parsed).map(e => ({e, m: labelMatch(e, parsed)})).filter(x => x.m).flatMap(({e, m}) => { const all = parsed.strength ? fits(e.strengths) : []; return (all.length ? all : [m.strength]).map(strength => ({atc: e.atc, name: e.name, strength})); });
  for (const e of listed) { const page = bxDoc.pages[e.atc], row = page && page[5].find(r => (r[4] || []).includes(packageNumber(e))); if (row) names.push({atc: e.atc, name: row[0], strength: parsed.strength ? row[2] : ''}); }
  // A medicine that is called just what was typed needs no substance beside it ("Thyroxin", levothyroxine).
  if (!own.length && !names.some(item => fold(item.name) === typed)) addPages(bxPagesWith(typed), false);
  // The shorter name first, so that "Marevan" also holds "Marevan Forte" and there is one box for both.
  names.sort((x, y) => x.name.length - y.name.length).forEach(item => add(item, fold(item.name) === typed));
  const rank = x => x.exact ? 0 : !x.item.name ? 1 : bxFacts(x.item).on ? 2 : 3;
  // "100 yksikköä" fits "100 Allergan-yksikköä" too: the strength that is just what was typed comes first.
  const other = x => normalizeStrength(x.item.strength) === parsed.strength ? 0 : 1;
  return found.map(x => [rank(x), x]).sort((x, y) => x[0] - y[0] || other(x[1]) - other(y[1]) || (x[0] > 1 ? x[1].item.name.localeCompare(y[1].item.name, language) : 0)).map(x => x[1]);
}
// The boxes of bxFind for the forms that a text also asks for (`fits`: whether a form is one of them): one box for each form, so that each opens its own packages. A box with one form needs no `form`.
function bxOfForms(found, fits) {
  return found.flatMap(x => { const forms = bxFormsOf(x.item); return forms.filter(fits).map(form => ({...x, item: forms.length > 1 ? {...x.item, form: [...form]} : x.item})); });
}
// The box for one package, by its number or by the row of the register that its data file has (followPack in lib.js). When the name and strength have several forms, it is of the form of the package
// (`form`: [Finnish, English] of its data file, or the Finnish text of its notice), or of every form when that is not known.
function bxForPackage(e) {
  if (bxState !== 'ready' || !e || !bxDoc.pages[e.atc]) return null;
  const rows = bxDoc.pages[e.atc][5], same = rows.filter(r => r[0] === e.name && normalizeStrength(r[2]) === normalizeStrength(e.strength)), isForm = form => Array.isArray(e.form) ? formKey(form) === formKey(e.form) : fold(form[0]) === fold(e.form), own = rows.find(r => (r[4] || []).includes(e.NordicArticleNumber));
  const row = own || same.find(r => isForm(bxDoc.forms[r[1]])), any = row || same[0];
  // Its own file can write the strength in another way (1500 mg, 1.5 g): the box is then of the name with every strength.
  const item = any ? {atc: e.atc, name: any[0], strength: any[2]} : rows.some(r => r[0] === e.name) ? {atc: e.atc, name: e.name, strength: ''} : null;
  return row && formKey(bxDoc.forms[row[1]]) && bxFormsOf(item).length > 1 ? {...item, form: [...bxDoc.forms[row[1]]]} : item;
}
