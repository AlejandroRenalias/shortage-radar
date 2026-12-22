// My medicines: the packages the visitor follows on this device (the "Follow" code in lib.js) and what changed on Fimea's list since the visitor last looked.
// Nothing leaves the device: the list is in localStorage and the only requests are the page's own data files (p/NN.json, the same files and the same rule as the medicine page).
// Every text that comes from a data file is put in with textContent / createTextNode, never as markup. The only innerHTML is the constant icon drawing (uiIcon).
let saved = {status: 'ok', items: [], pending: []};   // what is saved on this device: {status: 'ok' | 'corrupt' | 'blocked', items, pending}
let views = new Map();                                // vnr -> what its data file says now (view), or null (could not check); a vnr that is not in the map is still loading
let asking = false, failed = false, focusId = '', shownKey = '', run = 0;
let memory = null, unsaved = false;                  // changes found in this visit that could not be saved: shown anyway (memory), with a line saying so
const viewCache = new Map();

function node(tag, cls, ...kids) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  for (const kid of kids) if (kid !== null && kid !== undefined && kid !== false && kid !== '') n.appendChild(typeof kid === 'string' ? document.createTextNode(kid) : kid);
  return n;
}
function icon(name) { const n = node('span', 'my-icon'); n.setAttribute('aria-hidden', 'true'); n.innerHTML = uiIcon(name, 18); return n; }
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
// An answer older than the saved `seen` date of the package is not used (see fwFresh in lib.js): "could not check".
const viewOf = vnr => { if (!views.has(vnr)) return undefined; const item = saved.items.find(x => x.vnr === vnr), v = views.get(vnr); return item ? fwFresh(item, v) : v; };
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
function changesSection() {
  const t = copy[language], list = shownPending();
  if (!list.length) return null;
  const items = list.map(p => { const li = node('li', 'my-change'); li.appendChild(node('strong', '', nameOf(p.vnr))); li.appendChild(node('span', '', changeText(p))); return li; });
  const ul = node('ul', 'my-changes'); items.forEach(li => ul.appendChild(li));
  const section = node('section', 'panel my-changed');
  section.setAttribute('aria-labelledby', 'my-changed-title');
  section.appendChild(heading('h2', 'my-changed-title', t.myChangedTitle));
  section.appendChild(ul);
  if (list.some(p => p.kind === 'estimate')) section.appendChild(node('p', 'note', t.myChNote));
  if (unsaved) { const p = node('p', 'note my-unsaved', t.myUnsaved); p.setAttribute('role', 'status'); section.appendChild(p); }
  section.appendChild(control(t.mySeen, 'btn', 'my-seen', onSeen));
  return section;
}

function cardStatus(item) {
  const t = copy[language], v = viewOf(item.vnr);
  if (v === undefined) return ['unknown', 'my-wait', t.myLoading, ''];
  if (v === null) return ['unknown', 'my-unknown', t.myUnchecked, ''];
  if (!v.found) return ['unknown', 'my-unknown', t.myNotFound, ''];
  return v.listed ? ['now', 'my-on', t.myOn, t.myEnd(v.end ? dateText(v.end) : t.notKnown)] : ['ended', 'my-off', (v.event ? t.myOff : t.myNever)(dateText(v.date)), leftEnd(item.vnr, v.date)];
}
// The date of leaving the market, when the register has one.
function marketLine(vnr) {
  const t = copy[language], v = viewOf(vnr);
  return v && v.leaves ? v.gone ? t.myGone(dateText(v.leaves)) : t.myChLeaves('', dateText(v.leaves)) : '';
}
// A package that was on the list has its own page; one that never was opens the page of its medicine.
function pageOf(vnr) {
  const pack = packOf(vnr);
  return eventOf(vnr) ? `medicine.html?vnr=${encodeURIComponent(vnr)}` : pack ? `substance.html?atc=${encodeURIComponent(pack.atc)}&vnr=${encodeURIComponent(vnr)}` : '';
}
function card(item) {
  const t = copy[language], e = factsOf(item.vnr), [ic, cls, line, end] = cardStatus(item);
  const li = node('li', 'panel my-card');
  const name = nameOf(item.vnr);
  const title = node('h3', 'my-name');
  title.appendChild(e ? link(pageOf(item.vnr), name) : document.createTextNode(name));
  li.appendChild(title);
  const spec = e ? [packText(e), e.Company].filter(Boolean) : [];
  if (spec.length) { const p = node('p', 'my-spec'); spec.forEach(x => p.appendChild(node('span', '', x))); li.appendChild(p); }
  const status = node('p', `my-status ${cls}`, icon(ic), node('span', '', line));
  li.appendChild(status);
  for (const line of [end, marketLine(item.vnr)]) if (line) li.appendChild(node('p', 'my-end', line));
  li.appendChild(node('p', 'my-since', t.mySince(dateText(item.since))));
  const un = control(t.myUnfollow, 'btn-quiet my-unfollow', '', () => onUnfollow(item.vnr));
  un.setAttribute('aria-label', t.myUnfollowLabel(name));
  li.appendChild(un);
  return li;
}
function listSection() {
  const t = copy[language], section = node('section', 'my-list-block');
  section.setAttribute('aria-labelledby', 'my-list-title');
  section.appendChild(heading('h2', 'my-list-title', t.myListTitle));
  const ul = node('ul', 'my-list'); saved.items.forEach(item => ul.appendChild(card(item)));
  section.appendChild(ul);
  return section;
}
function emptySection() {
  const t = copy[language], section = node('section', 'panel my-empty');
  section.setAttribute('aria-labelledby', 'my-empty-title');
  section.appendChild(heading('h2', 'my-empty-title', t.myEmptyTitle));
  section.appendChild(node('p', '', t.myEmptyIntro));
  const ol = node('ol', 'my-steps'); [t.myStep1, t.myStep2, t.myStep3].forEach(x => ol.appendChild(node('li', '', x)));
  section.appendChild(ol);
  section.appendChild(link('index.html', t.myEmptyLink, 'btn'));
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
  if (!saved.items.length && saved.status !== 'corrupt') return foot;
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
  root.textContent = '';
  const parts = [];
  if (saved.status === 'blocked') parts.push(blockedSection());
  else {
    if (saved.status === 'corrupt') parts.push(node('p', 'state my-corrupt', t.myCorrupt));
    // The limit that every package and change shares is written once, above them.
    if (saved.items.length) parts.push(node('p', 'note my-nostock', t.myNoStock), changesSection(), listSection()); else parts.push(emptySection());
    parts.push(footSection());
  }
  parts.filter(Boolean).forEach(p => root.appendChild(p));
  const loading = $('loading'); if (loading) loading.hidden = true;
  const target = focusId && $(focusId); focusId = '';
  if (target && target.focus) target.focus();
}

// ---- Actions. Each one reads the list again, changes it and writes it (updateFollow), so a change made in another tab is not lost.
function sync() { saved = readFollow(); shownKey = followText(saved.items, saved.pending) + saved.status; render(); }
function afterWrite(result, focus) {
  failed = !result.ok && result.status !== 'blocked';
  if (result.ok) { memory = null; unsaved = false; }
  focusId = focus || ''; sync();
}
function onSeen() { afterWrite(markSeen(memory), 'my-changed-title'); }
function onUnfollow(vnr) {
  const result = updateFollow(({items, pending}) => ({items: items.filter(x => x.vnr !== vnr), pending: pending.filter(x => x.vnr !== vnr)}));
  afterWrite(result, result.items.length > 0 ? 'my-list-title' : 'my-empty-title');
}
function onRemoveAll() {
  asking = false;
  let ok = true;
  try { localStorage.removeItem(FOLLOW_KEY); } catch (_) { ok = false; }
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
// Re-reads the list. A change from another tab, or the window getting focus again, redraws only when the saved list is different from what is shown.
function refresh() {
  const next = readFollow();
  if (followText(next.items, next.pending) + next.status === shownKey) return;
  memory = null; unsaved = false;
  sync(); check();
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'my') {
  saved = readFollow(); shownKey = followText(saved.items, saved.pending) + saved.status;
  start(render);
  check();
  loadSource().then(renderChrome).catch(() => {});
  window.addEventListener('storage', e => { if (e.key === null || e.key === FOLLOW_KEY) refresh(); });
  window.addEventListener('focus', refresh);
  markReady();
}
