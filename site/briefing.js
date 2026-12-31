// The daily briefing: what changed on the shortage list in one capture, from briefing.json (scripts/briefing.py). The page opens on the newest day;
// #2026-12-18 in the address opens that day. The page also loads research.js, for its checks and its rows with "Show all".
// The file is checked field by field; anything else shows the one neutral message. Every text from the data is put in with textContent.
const BF_SHOWN = 3;   // rows of a list before "Show all"
const BF_LAST = 6;    // more of them when they are the last packages of their substance
let bf = null, bfReady = false, bfDate = '';

// ---- The file
const bfPack = p => p === null || (sameKeys(p, ['fi', 'en']) && isString(p.fi) && isString(p.en));
function validBfRows(rows, extra, test) {
  return Array.isArray(rows) && rows.every(r => sameKeys(r, ['vnr', 'name', 'strength', 'form', 'pack', 'company', 'packs', ...extra]) && /^\d{6}$/.test(r.vnr) && isString(r.name) && isString(r.strength)
    && isString(r.form) && bfPack(r.pack) && isString(r.company) && Number.isInteger(r.packs) && r.packs >= 1 && test(r));
}
const bfCount = rows => sum(rows.map(r => r.packs));
function validBfDay(d) {
  return sameKeys(d, ['date', 'after', 'listed', 'before', 'lost', 'new', 'moved', 'left']) && realDate(d.date) && realDate(d.after) && d.after < d.date && isCount(d.listed) && isCount(d.before)
    && validBfRows(d.new, ['start', 'end'], r => realDate(r.start) && realDate(r.end)) && validBfRows(d.left, ['end'], r => realDate(r.end))
    && validBfRows(d.moved, ['was', 'end', 'days'], r => realDate(r.was) && realDate(r.end) && r.days !== 0 && Date.parse(r.end) - Date.parse(r.was) === r.days * 86400000)
    && Array.isArray(d.lost) && d.lost.every(r => sameKeys(r, ['vnr', 'name', 'strength', 'form', 'packs']) && /^\d{6}$/.test(r.vnr) && sameKeys(r.name, ['fi', 'en']) && isString(r.name.fi) && isString(r.name.en)
      && isString(r.strength) && isString(r.form) && Number.isInteger(r.packs) && r.packs >= 1)
    && d.before + bfCount(d.new) - bfCount(d.left) === d.listed;
}
// The two blocks of the newest day. `null` is a block that the build could not make or that has nothing to show; one that does not fit, or is not in the file, did not load, and the page says so.
const BF_STATES = ['same', 'later', 'earlier', 'renewed', 'left'];
function validBfMonth(m) {
  const later = r => realDate(r.end) && r.days === (Date.parse(r.end) - Date.parse(m.end)) / 86400000;
  return sameKeys(m, ['end', 'from', ...BF_STATES]) && realDate(m.end) && realDate(m.from) && m.from < m.end && validBfRows(m.same, [], () => true) && validBfRows(m.later, ['end', 'days'], r => later(r) && r.days > 0)
    && validBfRows(m.earlier, ['end', 'days'], r => later(r) && r.days < 0) && validBfRows(m.renewed, ['end'], r => realDate(r.end)) && validBfRows(m.left, ['on'], r => realDate(r.on))
    && BF_STATES.some(name => m[name].length);
}
function validBfLeaving(x) {
  const rows = (list, fits) => Array.isArray(list) && list.every(r => sameKeys(r, ['vnr', 'name', 'strength', 'form', 'pack', 'substance', 'packs', 'exit', 'end', 'last', 'page', 'atc']) && isString(r.atc) && /^\d{6}$/.test(r.vnr) && isString(r.name)
    && isString(r.strength) && isString(r.form) && bfPack(r.pack) && sameKeys(r.substance, ['fi', 'en']) && isString(r.substance.fi) && isString(r.substance.en) && Number.isInteger(r.packs) && r.packs >= 1
    && realDate(r.exit) && fits(r.exit) && (r.end === null || (realDate(r.end) && r.end >= r.exit)) && typeof r.last === 'boolean' && typeof r.page === 'boolean');
  return sameKeys(x, ['until', 'since', 'day', 'ahead', 'past']) && [x.until, x.since, x.day].every(realDate) && rows(x.ahead, day => x.day <= day && day <= x.until) && rows(x.past, day => x.since < day && day <= x.day);
}
function validBriefing(d) {
  return isObject(d) && d.v === 1 && isString(d.generated_at) && realDate(d.snapshot_date) && isObject(d.source_metadata) && Array.isArray(d.days) && d.days.length > 0 && d.days.every(validBfDay)
    && d.days[0].date === d.snapshot_date && d.days.every((x, i) => !i || d.days[i - 1].after === x.date);
}

// ---- One day
const bfLocale = () => language === 'fi' ? 'fi-FI' : 'en-GB';
const bfDayText = s => `${new Intl.DateTimeFormat(bfLocale(), {weekday: 'short', timeZone: 'UTC'}).format(parsedDate(s))} ${dateText(s)}`;
const bfShort = s => new Intl.DateTimeFormat(bfLocale(), {day: 'numeric', month: language === 'fi' ? 'numeric' : 'short', timeZone: 'UTC'}).format(parsedDate(s));
const bfAt = () => Math.max(0, bf.days.findIndex(d => d.date === bfDate));
const bfLong = s => language === 'fi' ? bfShort(s) : new Intl.DateTimeFormat('en-GB', {day: 'numeric', month: 'long', timeZone: 'UTC'}).format(parsedDate(s));
// One row: the product (a link to one of its packages, or to the page of its substance), its pack size and company, and a date on the right with a few words under it.
function bfRow(r, facts, value, under) {
  const name = isString(r.name) ? r.name : r.name[language];
  const to = r.page !== false ? `medicine.html?vnr=${r.vnr}` : r.atc ? `substance.html?atc=${r.atc}&vnr=${r.vnr}` : '';
  const link = el(to ? 'a' : 'span', 'rs-name', nameWithStrength({name: name || `VNR ${r.vnr}`, strength: r.strength, pack: ''}), to ? {href: to} : null);
  const right = el('span', 'rs-val', value);
  if (under) add(right, el('small', null, under));
  return add(el('li'), add(el('div', 'rs-what'), link, el('span', 'rs-meta', facts.filter(Boolean).join(', '))), right);
}
const bfFacts = r => [packText({pack_label: r.pack}) || formText(r.form), r.packs > 1 ? copy[language].rsPacks(numberText(r.packs)) : '', r.company];
// The lists of a day under the first one, in the order of the page.
const BF_LISTS = [
  {key: 'new', title: 'factNew', head: 'bfEnd', row: (r, d) => bfRow(r, bfFacts(r), dateText(r.end), r.start > d.date ? copy[language].bfStarts(bfShort(r.start)) : '')},
  {key: 'moved', title: 'bfMoved', head: 'bfNewEnd', row: r => bfRow(r, bfFacts(r), dateText(r.end), copy[language].bfShift(r.days, numberText(Math.abs(r.days))))},
  {key: 'left', title: 'factLeft', head: 'bfLastEnd', row: r => bfRow(r, bfFacts(r), dateText(r.end))}];
// What may need an action stands first, on a panel, and only on a day that has it: the groups without an interchangeable package in the data any more.
function bfLost(d) {
  const t = copy[language];
  return d.lost.length ? add(el('section', 'pg-panel', null, {'data-list': 'lost'}), el('h2', null, t.bfLost), el('p', 'note', t.bfLostNote),
    add(el('ul', 'rs-rows'), ...d.lost.map(r => bfRow(r, [formText(r.form), t.bfOnList(r.packs, numberText(r.packs))], '')))) : null;
}
function bfList(list, d) {
  const t = copy[language], n = bfCount(d[list.key]), title = add(el('h2'), el('span', null, t[list.title]), el('span', 'bf-n', numberText(n)));
  if (!n) return add(el('section', 'bf-zero', null, {'data-list': list.key}), title);
  const rows = d[list.key].map(r => list.row(r, d));
  return add(el('section', null, null, {'data-list': list.key}), title, add(el('p', 'rs-lh'), el('span', null, t.thMedicine), el('span', null, t[list.head])), add(el('ul', 'rs-rows'), ...rows.slice(0, BF_SHOWN)),
    rows.length > BF_SHOWN ? add(el('details', 'rs-more'), el('summary', null, t.rsShowAll(numberText(n))), add(el('ul', 'rs-rows'), ...rows.slice(BF_SHOWN))) : null);
}
// The parts of a list: the line above its rows, the rows, and "Show all" with what it opens.
const bfHead = (left, right) => add(el('p', 'rs-lh'), el('span', null, left), el('span', null, right));
const bfRows = rows => add(el('ul', 'rs-rows'), ...rows);
const bfMore = (n, ...inside) => add(el('details', 'rs-more'), el('summary', null, copy[language].rsShowAll(numberText(n))), ...inside);
// What happened to the shortages that were estimated to end on the last day of the month: one square for each package, and a line for each answer
// that opens its packages.
const BF_STATE_ROWS = {
  same: {row: r => bfRow(r, bfFacts(r), '')},
  later: {head: 'bfNewEnd', row: r => bfRow(r, bfFacts(r), dateText(r.end), copy[language].bfShift(r.days, numberText(Math.abs(r.days))))},
  renewed: {head: 'bfNewEnd', row: r => bfRow(r, bfFacts(r), dateText(r.end))},
  left: {head: 'factLeft', row: r => bfRow(r, bfFacts(r), dateText(r.on))}};
BF_STATE_ROWS.earlier = BF_STATE_ROWS.later;
function bfMonth(m) {
  const t = copy[language], found = BF_STATES.filter(name => m[name].length), end = bfLong(m.end), total = sum(found.map(name => bfCount(m[name])));
  const squares = add(el('div', 'bf-squares', null, {'aria-hidden': 'true'}), ...found.flatMap(name => Array.from({length: bfCount(m[name])}, () => el('i', 'bf-' + name))));
  return add(el('section', 'pg-panel bf-month', null, {'data-list': 'month'}), el('h2', null, t.bfMonth(end)), el('p', null, t.bfMonthLead(bfLong(m.from), total, numberText(total), end)), squares, ...found.map(name => {
    const n = bfCount(m[name]), kind = BF_STATE_ROWS[name], rows = m[name].map(kind.row);
    return add(el('details', 'bf-state', null, {'data-state': name}), add(el('summary'), el('i', 'bf-' + name), el('b', null, numberText(n)), el('span', null, t['bfSt_' + name](n, end))),
      kind.head ? bfHead(t.thMedicine, t[kind.head]) : null, bfRows(rows.slice(0, 10)), rows.length > 10 ? bfMore(n, bfRows(rows.slice(10))) : null);
  }));
}
// The packages that leave the market soon, the last ones of their substance first, and those that have just left.
const bfLeavingRow = r => bfRow(r, [packText({pack_label: r.pack}) || formText(r.form), r.packs > 1 ? copy[language].rsPacks(numberText(r.packs)) : '', r.substance[language], r.end ? copy[language].bfLeavingEnd(dateText(r.end)) : ''], dateText(r.exit));
function bfLeavingLists(list) {
  const t = copy[language], last = list.filter(r => r.last), other = list.filter(r => !r.last), shown = last.length ? Math.min(last.length, BF_LAST) : BF_SHOWN;
  const block = (rows, title) => rows.length ? [bfHead(title, t.bfLeavingDate), bfRows(rows.map(bfLeavingRow))] : [];
  if (!last.length) return [...block(other.slice(0, shown), t.thMedicine), other.length > shown ? bfMore(bfCount(list), bfRows(other.slice(shown).map(bfLeavingRow))) : null];
  return [...block(last.slice(0, shown), t.bfLeavingLast), list.length > shown ? bfMore(bfCount(list), last.length > shown ? bfRows(last.slice(shown).map(bfLeavingRow)) : null, ...block(other, t.bfLeavingOther)) : null];
}
function bfLeaving(x) {
  const t = copy[language], title = (tag, text, n) => add(el(tag), el('span', null, text), el('span', 'bf-n', numberText(n)));
  if (!x.ahead.length && !x.past.length) return null;
  return add(el('section', null, null, {'data-list': 'leaving'}), title('h2', t.bfLeaving(bfLong(x.until)), bfCount(x.ahead)), ...bfLeavingLists(x.ahead),
    x.past.length ? add(el('details', 'bf-gone'), title('summary', t.bfGone(bfLong(x.since)), bfCount(x.past)), ...bfLeavingLists(x.past)) : null, el('p', 'note', t.bfLeavingNote));
}
function renderBfDay() {
  const t = copy[language], at = bfAt(), d = bf.days[at], change = d.listed - d.before, size = Math.abs(change);
  $('bf-day').textContent = d.date === helsinkiDay(new Date()) ? t.bfToday(bfDayText(d.date)) : bfDayText(d.date);
  // aria-disabled and not disabled: a button that is switched off by its own press would drop the keyboard's place on the page.
  $('bf-prev').setAttribute('aria-disabled', String(at === bf.days.length - 1)); $('bf-next').setAttribute('aria-disabled', String(!at));
  $('bf-headline').textContent = change ? t[change > 0 ? 'bfMore' : 'bfFewer'](size, numberText(size)) : t.bfSame;
  $('bf-total').textContent = t.bfTotal(d.listed, numberText(d.listed), numberText(d.before), dateText(d.after));
  $('bf-quiet').hidden = d.lost.length + BF_LISTS.reduce((n, list) => n + d[list.key].length, 0) > 0;
  // The newest day has two blocks more: what happened to the dates at the end of the month, and what leaves the market.
  const more = at ? [] : [bf.month && bfMonth(bf.month), bf.leaving && bfLeaving(bf.leaving)].filter(Boolean), lists = BF_LISTS.map(list => bfList(list, d));
  $('bf-lists').replaceChildren(add(el('div'), !at && bf.lostPart && t.bfPartDown ? el('p', 'note', t.bfPartDown) : null, bfLost(d), ...(more.length ? more : lists.splice(0, 1))), add(el('div'), ...lists));
}
function renderBriefing() {
  if (!bfReady) return;
  $('loading').hidden = true; $('bf-none').hidden = !!bf; $('bf-app').hidden = $('bf-total').hidden = $('bf-step').hidden = !bf;
  if (!bf) return;
  $('bf-step').dataset.ready = 'true';
  $('bf-source').textContent = `${copy[language].rsSource} ${copy[language].rsSourceChanged(dateText(bf.snapshot_date))}`;
  renderBfDay();
}
function readBfAddress() {
  const wanted = (location.hash || '').slice(1);
  bfDate = bf.days.some(d => d.date === wanted) ? wanted : bf.days[0].date;
}
function chooseBfDay(day) {
  bfDate = day;
  try { history.replaceState(null, '', bfDate === bf.days[0].date ? location.pathname + location.search : '#' + bfDate); } catch (_) {}
  renderBfDay();
}
function loadBriefing() {
  fetchJson('briefing.json').then(d => {
    if (!validBriefing(d)) return;
    // The days are shown without a block that did not load.
    const month = validBfMonth(d.month), leaving = validBfLeaving(d.leaving);
    bf = Object.assign({}, d, {month: month ? d.month : null, leaving: leaving ? d.leaving : null, lostPart: !(month || d.month === null) || !(leaving || d.leaving === null)}); readBfAddress();
    try { renderChrome(d); } catch (_) {}
    for (const [id, step] of [['bf-prev', 1], ['bf-next', -1]]) $(id).addEventListener('click', () => { const day = bf.days[bfAt() + step]; if (day) chooseBfDay(day.date); });
    addEventListener('hashchange', () => { readBfAddress(); renderBriefing(); });
  }).catch(() => { bf = null; }).then(() => { bfReady = true; renderBriefing(); });
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'briefing') {
  start(renderBriefing);
  loadBriefing();
  markReady();
}
