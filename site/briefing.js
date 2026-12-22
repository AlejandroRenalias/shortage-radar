// The daily briefing: what changed on the shortage list in one capture, from briefing.json (scripts/briefing.py). The page opens on the newest day;
// #2026-12-18 in the address opens that day. The page also loads research.js, for its checks and its rows with "Show all".
// The file is checked field by field; anything else shows the one neutral message. Every text from the data is put in with textContent.
const BF_WIDE = 900;   // from this width every list starts open
let bf = null, bfReady = false, bfDate = '', bfOpen = null;   // bfOpen: the lists that are open; null until a day is shown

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
function validBriefing(d) {
  return isObject(d) && d.v === 1 && isString(d.generated_at) && realDate(d.snapshot_date) && isObject(d.source_metadata) && Array.isArray(d.days) && d.days.length > 0 && d.days.every(validBfDay)
    && d.days[0].date === d.snapshot_date && d.days.every((x, i) => !i || d.days[i - 1].after === x.date);
}

// ---- One day
const bfLocale = () => language === 'fi' ? 'fi-FI' : 'en-GB';
const bfDayText = s => `${new Intl.DateTimeFormat(bfLocale(), {weekday: 'short', timeZone: 'UTC'}).format(parsedDate(s))} ${dateText(s)}`;
const bfDay = () => bf.days.find(d => d.date === bfDate) || bf.days[0];
// One row: the product (a link to one of its packages), its pack size and company, and a date on the right with a few words under it.
function bfRow(r, facts, value, under) {
  const name = isString(r.name) ? r.name : r.name[language];
  const link = el('a', 'rs-name', nameWithStrength({name: name || `VNR ${r.vnr}`, strength: r.strength, pack: ''}), {href: `medicine.html?vnr=${r.vnr}`});
  const right = el('span', 'rs-val', value);
  if (under) add(right, el('small', null, under));
  return add(el('li'), add(el('div', 'rs-what'), link, el('span', 'rs-meta', facts.filter(Boolean).join(', '))), right);
}
const bfFacts = r => [(r.pack && r.pack[language]) || formText(r.form), r.packs > 1 ? copy[language].rsPacks(numberText(r.packs)) : '', r.company];
// The four lists, in the order of the page: what may need an action first. The first two are the left column of a wide screen.
const BF_LISTS = [
  {key: 'lost', title: 'bfLost', note: 'bfLostNote', head: 'bfOnList', count: d => d.lost.length, row: r => bfRow(r, [formText(r.form)], numberText(r.packs))},
  {key: 'new', title: 'factNew', head: 'bfEnd', count: d => bfCount(d.new), row: (r, d) => bfRow(r, bfFacts(r), dateText(r.end), r.start > d.date ? copy[language].bfStarts(dateText(r.start)) : '')},
  {key: 'moved', title: 'bfMoved', head: 'bfNewEnd', count: d => bfCount(d.moved),
    row: r => bfRow(r, bfFacts(r), dateText(r.end), copy[language].bfShift(r.days, numberText(Math.abs(r.days))))},
  {key: 'left', title: 'factLeft', head: 'bfLastEnd', count: d => bfCount(d.left), row: r => bfRow(r, bfFacts(r), dateText(r.end))}];
function bfList(list, d) {
  const t = copy[language], n = list.count(d), title = add(el('h2'), el('span', null, t[list.title]), el('span', 'bf-n', numberText(n)));
  if (!n) return add(el('div', 'bf-zero'), title);
  const box = el('details', null, null, {'data-list': list.key});
  box.open = bfOpen.has(list.key);
  box.addEventListener('toggle', () => { if (box.open) bfOpen.add(list.key); else bfOpen.delete(list.key); });
  const rows = d[list.key].map(r => list.row(r, d));
  const all = rows.length > SHOWN ? add(el('details', 'rs-more'), el('summary', null, t.rsShowAll(numberText(n))), add(el('ul', 'rs-rows'), ...rows.slice(SHOWN))) : null;
  return add(box, add(el('summary'), title), list.note ? el('p', 'note', t[list.note]) : null, add(el('p', 'rs-lh'), el('span', null, t.thMedicine), el('span', null, t[list.head])),
    add(el('ul', 'rs-rows'), ...rows.slice(0, SHOWN)), all);
}
function renderBfDay() {
  const t = copy[language], d = bfDay(), change = d.listed - d.before;
  // The first list with something in it starts open; on a wide screen all do. After that the reader's own choice stays from day to day.
  if (!bfOpen) {
    const filled = BF_LISTS.filter(list => list.count(d)).map(list => list.key);
    bfOpen = new Set(typeof matchMedia === 'function' && matchMedia(`(min-width:${BF_WIDE}px)`).matches ? BF_LISTS.map(list => list.key) : filled.slice(0, 1));
  }
  $('bf-total').textContent = `${t.bfTotal(d.listed, numberText(d.listed))} ${t[change > 0 ? 'bfMore' : change < 0 ? 'bfFewer' : 'bfSame'](numberText(Math.abs(change)), dateText(d.after))}`;
  $('bf-quiet').hidden = BF_LISTS.some(list => list.count(d));
  $('bf-lists').replaceChildren(...[BF_LISTS.slice(0, 2), BF_LISTS.slice(2)].map(lists => add(el('div', 'pg-folds'), ...lists.map(list => bfList(list, d)))));
}
function renderBriefing() {
  if (!bfReady) return;
  $('loading').hidden = true; $('bf-none').hidden = !!bf; $('bf-app').hidden = !bf;
  if (!bf) return;
  const t = copy[language];
  $('bf-day').replaceChildren(...bf.days.map(d => el('option', null, bfDayText(d.date), {value: d.date})));
  $('bf-day').value = bfDay().date;
  $('bf-source').textContent = `${t.rsSource} ${t.rsSourceChanged(dateText(bf.snapshot_date))}`;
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
    bf = d; readBfAddress();
    try { renderChrome(d); } catch (_) {}
    $('bf-day').addEventListener('change', () => chooseBfDay($('bf-day').value));
    addEventListener('hashchange', () => { readBfAddress(); renderBriefing(); });
  }).catch(() => { bf = null; }).then(() => { bfReady = true; renderBriefing(); });
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'briefing') {
  start(renderBriefing);
  loadBriefing();
  markReady();
}
