// My medicines: the packages the visitor follows on this device (the "Follow" code in lib.js) and what changed on Fimea's list since the visitor last looked, and the names that were added
// on the home page (boxes.js).
// Nothing leaves the device: the lists are in localStorage and the only requests are the page's own data files (p/NN.json, the same files and the same rule as the medicine page; for the names
// boxes.json and current.json, which are the same for every visitor).
// Each package is a box with its date on a coloured band; a tap opens what changed and what else is known. Every text that comes from a data file is put in with textContent /
// createTextNode, never as markup. The boxes of the names come from boxes.js, which escapes every text.
let saved = {status: 'ok', items: [], pending: []};   // what is saved on this device: {status: 'ok' | 'corrupt' | 'blocked', items, pending}
let views = new Map();                                // vnr -> what its data file says now (view), or null (could not check); a vnr that is not in the map is still loading
let names = [], namesStatus = 'ok';                   // the names that were added on the home page, and whether the saved text could be read
let asking = false, failed = false, focusId = '', shownKey = '', run = 0, opened = '';   // opened: the number of the package whose box is open
let memory = null, unsaved = false, opening = false; // opening: the box with focusId was opened just now. Changes found in this visit that could not be saved: shown anyway (memory), with a line saying so
const viewCache = new Map();

function node(tag, cls, ...kids) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  for (const kid of kids) if (kid !== null && kid !== undefined && kid !== false && kid !== '') n.appendChild(typeof kid === 'string' ? document.createTextNode(kid) : kid);
  return n;
}
function control(label, cls, id, onClick) {
  const b = node('button', cls, label);
  b.setAttribute('type', 'button');
  if (id) b.setAttribute('id', id);
  b.addEventListener('click', onClick);
  return b;
}
function heading(tag, id, text) { const h = node(tag, '', text); h.setAttribute('id', id); h.setAttribute('tabindex', '-1'); return h; }
function link(href, text, cls) { const a = node('a', cls, text); a.setAttribute('href', href); return a; }

// What the visitor sees for one package: its name and facts from the data file when it could be read, else its number.
// An answer older than the saved `seen` date of the package, or than a change that waits to be read, is not used (see fwFresh in lib.js): "could not check".
const viewOf = vnr => { if (!views.has(vnr)) return undefined; const item = saved.items.find(x => x.vnr === vnr), v = views.get(vnr); return item ? fwFresh(item, v, shownPending()) : v; };
const shownPending = () => memory || saved.pending;
const eventOf = vnr => { const v = viewOf(vnr); return v && v.found ? v.event : null; };
// The register's row of a package that was never on the list (followPack in lib.js), in the fields of a notice.
const packOf = vnr => { const v = viewOf(vnr); return v && v.pack ? {name: v.pack.name, strength: v.pack.strength, pack_label: v.pack.label, atc: v.pack.atc} : null; };
const factsOf = vnr => eventOf(vnr) || packOf(vnr);
const nameOf = vnr => { const e = factsOf(vnr); return (e && nameWithStrength(e)) || (e && e.name) || copy[language].myPackage(vnr); };
const endText = d => d ? dateText(d) : copy[language].myNoEstimate;

// Read from the data file of this visit, so only a package that is not listed now has it. `date` is the data date of the change or the card:
// a change that another tab saved from newer data gets no sentence from the older notice of this visit.
const leftEnd = (vnr, date) => { const v = viewOf(vnr); return v && v.found && v.event && !v.listed && v.date === date ? endDateText(v.event) : ''; };
function changeText(p) {
  const t = copy[language], day = dateText(p.date), or = d => d ? dateText(d) : '';
  return {entered: () => t.myChEntered(day), left: () => [t.myChLeft(day), leftEnd(p.vnr, p.date)].filter(Boolean).join(' '), estimate: () => t.myChEstimate(endText(p.from), endText(p.to)),
    alone: () => t.myChAlone(day), other: () => t.myChOther(day), leaves: () => t.myChLeaves(or(p.from), or(p.to)), gone: () => t.myGone(or(p.to))}[p.kind]();
}
const pendingOf = vnr => shownPending().filter(p => p.vnr === vnr);
// The date that the visitor saw before `date`, when the saved change of that kind is the one to `date`; and how it is shown.
const before = (vnr, kind, date) => (pendingOf(vnr).find(p => p.kind === kind && p.to === date) || {}).from;
const struck = date => date ? node('s', '', node('span', 'sr-only', `${copy[language].sbEarlier} `), shownDate(date)) : null;
// The band of a box (followBand in lib.js), with the date that the visitor saw before the one on it.
function band(vnr) {
  const v = viewOf(vnr), [color, words, date, kind] = followBand(v);
  return [color, words, date, kind ? before(vnr, kind, kind === 'leaves' ? v.leaves : v.end) : undefined];
}
// The name, what the name does not say yet of the strength (nameWithStrength), the form, the pack size, and the package number when another package has all of them (followForm in lib.js).
function nameParts(vnr) {
  const e = factsOf(vnr), v = viewOf(vnr), all = nameOf(vnr), name = (e && e.name) || all;
  return [name, all.startsWith(name) ? all.slice(name.length).trim() : '', ...(e ? [formNode(v.form), packText(e), v.twin ? copy[language].mdVnr(vnr) : ''] : [])];
}
// Long Finnish form names can break between syllables. A form without an English name is marked as Finnish.
function formNode(form) { const n = node('span', '', formBroken(form)); if (formLang(form)) n.setAttribute('lang', formLang(form)); return n; }
// A name may break after a slash, as in nameHtml (lib.js). A word that would not fit the box at the normal size is a little smaller.
const nameNode = name => node('b', /[^\s/-]{12}/.test(name) ? 'my-long' : '', ...name.split(/(?<=\/)/).flatMap((x, i) => i ? [node('wbr'), x] : [x]));
const shownDate = d => parsedDate(d) ? nearDate(d) : d;
function box(item) {
  const t = copy[language], [color, words, date, was] = band(item.vnr), v = viewOf(item.vnr), [name, ...small] = nameParts(item.vnr), isOpen = opened === item.vnr, id = `my-box-${item.vnr}`;
  const b = control('', `my-box my-${color}`, id, () => { opened = isOpen ? '' : item.vnr; opening = !isOpen; focusId = id; render(); });
  b.setAttribute('aria-expanded', String(isOpen));
  // A package on the list that also leaves the market has both dates: the band is of the shortage, or of the leaving when that comes before the estimated end (followBand).
  const old = struck(v && before(item.vnr, 'leaves', v.leaves)), leaves = v && v.listed && v.leaves && !(color === 'on' && followBand(v)[3] === 'leaves') ? node('span', 'my-goes', `${v.gone ? t.myLeft : t.myLeaves} `, old, old ? ' ' : '', shownDate(v.leaves)) : null;
  b.appendChild(node('span', 'my-what', pendingOf(item.vnr).length ? node('span', 'my-new', t.myNew) : null, nameNode(name), ...small.filter(Boolean).map(x => typeof x === 'string' ? node('span', '', x) : x), leaves));
  b.appendChild(node('span', 'my-band', node('span', '', words), struck(was), date ? node('strong', '', shownDate(date)) : null));
  return b;
}
// A package that was on the list has its own page; one that never was opens the page of its medicine.
function pageOf(vnr) {
  const pack = packOf(vnr);
  return eventOf(vnr) ? `medicine.html?vnr=${encodeURIComponent(vnr)}` : pack ? `substance.html?atc=${encodeURIComponent(pack.atc)}&vnr=${encodeURIComponent(vnr)}` : '';
}
// What a tap opens: the changes in words first, then what they and the box do not say.
function sheet(item) {
  const t = copy[language], v = viewOf(item.vnr), e = factsOf(item.vnr), pack = v && v.pack, news = pendingOf(item.vnr), told = kind => news.some(p => p.kind === kind), lines = news.map(changeText);
  if (v && v.found) {
    if (v.listed && !told('entered')) lines.push(t.myOn);
    if (v.listed && (statusOf(v.event) === 'soon' || followBand(v)[3] === 'leaves') && !told('estimate')) lines.push([t.myEnd(v.end ? dateText(v.end) : t.notKnown), v.end && followBand(v)[3] === 'leaves' && t.endNote].filter(Boolean).join('. '));
    if (!v.listed && !told('left')) lines.push([(v.event ? t.myOff : t.myNever)(dateText(v.date)), leftEnd(item.vnr, v.date)].filter(Boolean).join(' '));
    if (v.alone && !told('alone')) lines.push(t.sbAloneNow);
    if (pack && pack.ended) lines.push(`${t.sbEndedText} ${t.sbEndedAsk}`); else if (pack && pack.ends && v.leaves) lines.push(t.myEnds(dateText(pack.ends)));
  }
  const spec = e ? [formName(v.form), packText(e), e.Company, t.mdVnr(item.vnr)].filter(Boolean).join(', ') : '', un = control(t.myUnfollow, 'my-act', `my-stop-${item.vnr}`, () => onUnfollow(item.vnr));
  const open = e ? link(pageOf(item.vnr), t.myOpen, 'my-act') : null; if (open) open.setAttribute('id', `my-page-${item.vnr}`);
  un.setAttribute('aria-label', t.myUnfollowLabel(e ? packageSpec(e, v, item.vnr) : nameOf(item.vnr)));
  return node('div', 'my-sheet', node('h2', '', nameOf(item.vnr)), spec ? node('p', 'my-spec', spec) : null, ...lines.map(x => node('p', '', x.endsWith('.') ? x : `${x}.`)), node('div', 'my-acts', open, un));
}
// The changed packages come first, then the names and the other packages. An open box is followed by its sheet, which the grid puts under the whole row.
function boxes() {
  const ul = node('ul', 'my-boxes'), fresh = item => pendingOf(item.vnr).length > 0;
  ul.setAttribute('role', 'list');
  const add = items => { for (const item of items) ul.appendChild(node('li', '', box(item), opened === item.vnr ? sheet(item) : null)); };
  add(saved.items.filter(fresh));
  if (names.length) { bxPut(ul, names, 'my-name'); ul.addEventListener('click', onName); }
  add(saved.items.filter(x => !fresh(x)));
  return ul;
}
function onName(e) {
  const button = e.target.closest('button'), data = button ? button.dataset : {};
  if (data.bxOpen) { opening = bxOpen !== data.bxOpen; bxOpen = opening ? data.bxOpen : ''; focusId = button.id; render(); }
  if (data.bxRemove) { failed = Boolean(bxRemove(data.bxRemove)); bxOpen = ''; focusId = 'my-title'; sync(); }
}
function seenSection() {
  const t = copy[language], list = shownPending();
  if (!list.length) return null;
  const section = node('div', 'my-ack', control(t.mySeen, 'btn', 'my-seen', onSeen));
  if (list.some(p => p.kind === 'estimate')) section.appendChild(node('p', 'note', t.myChNote));
  if (unsaved) { const p = node('p', 'note my-unsaved', t.myUnsaved); p.setAttribute('role', 'status'); section.appendChild(p); }
  return section;
}
// The heading says how many of the followed packages have changed, and of how many when no names are among the boxes: a change of a name is not looked for. The limit that they all share is written once, under it.
function head() {
  const t = copy[language], title = $('my-title'), lead = $('my-lead'), n = new Set(shownPending().map(p => p.vnr)).size, some = saved.status === 'ok' && saved.items.length + names.length > 0;
  if (title) title.textContent = some && n ? t.myHead(n, names.length ? 0 : saved.items.length) : t.myTitle;
  if (lead) { lead.textContent = some ? t.sbNote : t.myLead; lead.className = some ? 'note' : 'lead'; }
}
function emptySection() {
  const t = copy[language], section = node('section', 'panel my-empty');
  section.setAttribute('aria-labelledby', 'my-empty-title');
  section.appendChild(heading('h2', 'my-empty-title', t.myEmptyTitle));
  section.appendChild(link('index.html', t.ptLabel, 'btn'));
  section.appendChild(node('p', 'note', t.myEmptyIntro));
  return section;
}
function blockedSection() {
  const t = copy[language], section = node('section', 'panel my-empty');
  section.setAttribute('aria-labelledby', 'my-empty-title');
  section.appendChild(heading('h2', 'my-empty-title', t.myListTitle));
  section.appendChild(node('p', '', t.myBlocked));
  section.appendChild(link('index.html', t.myEmptyLink, 'btn'));
  return section;
}
// The small print at the bottom: where the list is kept, and "Remove all" with a question on the page (no browser dialog).
function footSection() {
  const t = copy[language], foot = node('section', 'my-foot');
  foot.appendChild(node('p', 'note my-storage', t.myStorage));
  if (failed) { const p = node('p', 'note my-failed', t.followFull); p.setAttribute('role', 'alert'); foot.appendChild(p); }
  if (!saved.items.length && !names.length && ![saved.status, namesStatus].includes('corrupt')) return foot;
  if (asking) {
    const box = node('div', 'my-confirm');
    box.setAttribute('role', 'group'); box.setAttribute('aria-labelledby', 'my-ask');
    const ask = node('p', '', t.myRemoveAsk); ask.setAttribute('id', 'my-ask');
    box.appendChild(ask);
    box.appendChild(control(t.myRemoveYes, 'btn', 'my-remove-yes', onRemoveAll));
    box.appendChild(control(t.myRemoveNo, 'btn-quiet', 'my-remove-no', () => { asking = false; focusId = 'my-remove-all'; render(); }));
    foot.appendChild(box);
  } else foot.appendChild(control(t.myRemoveAll, 'btn-quiet my-remove', 'my-remove-all', () => { asking = true; focusId = 'my-remove-yes'; render(); }));
  return foot;
}

function render() {
  const root = $('my'), t = copy[language];
  if (!root) return;
  // What had the focus keeps it, also when the data files arrive or another tab changes the list.
  const active = document.activeElement; if (!focusId && active && active.id && root.contains(active)) focusId = active.id;
  root.textContent = '';
  head();
  const parts = [];
  if (saved.status === 'blocked') parts.push(blockedSection());
  else {
    if (saved.status === 'corrupt') parts.push(node('p', 'state my-corrupt', t.myCorrupt));
    if (namesStatus === 'corrupt') parts.push(node('p', 'state my-corrupt', t.myNamesCorrupt));
    if (namesStatus === 'part') parts.push(node('p', 'state my-corrupt', t.myNamesPart));
    if (saved.items.length || names.length) parts.push(boxes(), seenSection(), node('p', 'my-more', link('index.html', t.ptLabel, 'my-act'))); else parts.push(emptySection());
    parts.push(footSection());
  }
  parts.filter(Boolean).forEach(p => root.appendChild(p));
  const loading = $('loading'); if (loading) loading.hidden = true;
  const target = focusId && $(focusId); focusId = '';
  if (target && target.focus) target.focus();
  if (opening) bxShow(target);
  opening = false;
}

// ---- Actions. Each one reads the list again, changes it and writes it (updateFollow), so a change made in another tab is not lost.
const savedKey = (list, added) => followText(list.items, list.pending) + list.status + JSON.stringify(added);
// The names are read again with the file: two of them can then be one box (bxKey in boxes.js).
function read() { saved = readFollow(); ({items: names, status: namesStatus} = bxRead()); shownKey = savedKey(saved, names); if (names.length && bxState === 'idle') bxLoad(loadCurrent(), () => { names = bxRead().items; shownKey = savedKey(saved, names); render(); }); }
function sync() { read(); render(); }
function afterWrite(result, focus) {
  failed = !result.ok && result.status !== 'blocked';
  if (result.ok) { memory = null; unsaved = false; }
  focusId = focus || ''; sync();
}
function onSeen() { afterWrite(markSeen(memory), 'my-title'); }
function onUnfollow(vnr) {
  const result = updateFollow(({items, pending}) => ({items: items.filter(x => x.vnr !== vnr), pending: pending.filter(x => x.vnr !== vnr)}));
  afterWrite(result, result.items.length + names.length > 0 ? 'my-title' : 'my-empty-title');
}
function onRemoveAll() {
  asking = false;
  let ok = true;
  try { localStorage.removeItem(FOLLOW_KEY); localStorage.removeItem(BX_KEY); } catch (_) { ok = false; }
  failed = !ok; if (ok) { memory = null; unsaved = false; }
  focusId = 'my-empty-title'; sync();
}

// ---- Loading and keeping up with other tabs. One request for each distinct data file. A file that cannot be used gives "Could not check now" and no change.
function check() {
  const mine = ++run, vnrs = saved.items.map(x => x.vnr);
  if (!vnrs.length || saved.status !== 'ok') return Promise.resolve();
  return loadFollowViews(vnrs, viewCache).then(map => {
    if (mine !== run) return;
    views = map;
    const r = storeChanges(map);
    memory = r.unsaved ? r.shown : null; unsaved = r.unsaved;
    sync();
  });
}
// Re-reads the list. A change from another tab, or the window getting focus again, redraws only when the saved list is different from what is shown. The data files are asked only for a
// package that is new here: with two tabs of different builds each comparison would otherwise answer the other one, without end.
function refresh() {
  const next = readFollow();
  if (savedKey(next, bxRead().items) === shownKey) return;
  memory = null; unsaved = false;
  sync();
  if (saved.items.some(x => !views.has(x.vnr))) check();
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'my') {
  read();
  start(render);
  check();
  loadSource().then(renderChrome).catch(() => renderChrome({}));
  window.addEventListener('storage', e => { if (e.key === null || e.key === FOLLOW_KEY || e.key === BX_KEY) refresh(); });
  window.addEventListener('focus', refresh);
  markReady();
}
