// Shortages: the full list with search, filters and sort. Everything is kept in the address, so a search can be shared.
// With the impact filter set to no_alternative, the list shows one row for each medicine, which opens to its packages.
const PAGE_SIZE = 30;
let listBuild = null;   // current.json, for its build time
let rows = [], filters = parseFilters(location.search), visible = PAGE_SIZE, loaded = false, urlTimer;
// Earlier packages for a search the current list cannot answer: 'idle' until needed, then 'loading', 'ready', 'mixed' (another build) or 'error'.
let past = {state: 'idle', rows: []};
// The date a saved tile link was counted at, when the loaded capture has another date.
let savedAsof = '';
function readControls() {
  filters.q = $('search').value.trim().slice(0, 100);
  filters.impact = document.querySelector('input[name="impact"]:checked').value;
  filters.status = document.querySelector('input[name="status"]:checked').value;
  filters.group = $('f-group').value; filters.form = $('f-form').value; filters.company = $('f-company').value; filters.sort = $('sort').value;
}
function counts(key) { const map = new Map(); rows.forEach(e => { const k = key(e); if (k) map.set(k, (map.get(k) || 0) + 1); }); return map; }
function fillSelect(id, first, entries, value) {
  const el = $(id);
  el.innerHTML = `<option value="">${esc(first)}</option>` + entries.map(([v, label]) => `<option value="${esc(v)}">${esc(label)}</option>`).join('');
  el.value = entries.some(([v]) => v === value) ? value : '';
}
function fillFilters() {
  const t = copy[language], groups = counts(e => groupKey(e.atc)), forms = counts(e => formKind(e.form)), companies = counts(e => e.Company);
  fillSelect('f-group', t.anyGroup, [...groups].map(([k, n]) => [k, `${groupName(k === 'eye' ? 'S01' : k === 'ear' ? 'S02' : k)} (${numberText(n)})`]).sort((a, b) => a[1].localeCompare(b[1], language)), filters.group);
  fillSelect('f-form', t.anyForm, KINDS.filter(k => forms.has(k)).map(k => [k, `${kindLabel(k)} (${numberText(forms.get(k))})`]), filters.form);
  fillSelect('f-company', t.anyCompany, [...companies].map(([k]) => [k, k]).sort((a, b) => a[1].localeCompare(b[1], language)), filters.company);
}
function activeFilters() { return FILTER_KEYS.filter(k => filters[k]).length; }
function syncUrl() {
  try { const url = new URL(location.href); url.search = filtersToQuery(filters); history.replaceState(null, '', url); } catch (_) {}
}
// The packages of the list as one table (docs/DESIGN.md); on a narrow screen each row stacks. A cell label shows only when the rows are stacked,
// except "Expected start": the column head says "Reported start", so an upcoming notice keeps its own label on every width.
function listRow(e, now) {
  const t = copy[language], start = parsedDate(e.UnavailableFrom), end = parsedDate(e.EndingDate), status = statusOf(e, now);
  const late = status === 'now' && end && end.valueOf() < now;
  const spec = [strengthShown(e), packText(e)].filter(Boolean), kind = [formText(e.form), groupName(e.atc)].filter(Boolean);
  const startNote = !start ? '' : status === 'soon' ? (startPassed(e, now) ? t.startPassedShort : '') : t.daysAgo(daysBetween(start.valueOf(), now));
  const parts = list => list.map(x => `<span>${esc(x)}</span>`).join(' ');
  const cell = (name, label, value, note, keep) => `<td class="cell-date cell-${name}"><span class="cell-k${keep ? ' cell-keep' : ''}">${esc(label)}</span> <span class="cell-v">${esc(value)}</span>${note}</td>`;
  return `<tr class="row row-${status}"><th scope="row" class="cell-med"><a class="row-name" href="${esc(resultHref(e))}">${esc(e.name || t.unavailable)}</a>`
    + (spec.length ? `<span class="row-spec">${parts(spec)}</span>` : '') + (kind.length ? `<span class="row-kind">${parts(kind)}</span>` : '')
    + (e.substitution_group && !isVet(e) ? `<a class="row-group" href="group.html?g=${encodeURIComponent(e.substitution_group)}">${esc(t.grpPackages)}</a>` : '') + '</th>'
    + `<td class="cell-status"><span class="st ${{now: 'short', soon: 'soon'}[status] || 'ok'}">${esc(statusLabel(status))}</span></td>`
    + cell('start', status === 'soon' ? t.startsLabel : t.fromLabel, dateText(e.UnavailableFrom), startNote ? `<small>${esc(startNote)}</small>` : '', status === 'soon')
    + cell('end', t.backLabel, end ? dateText(e.EndingDate) : t.notKnown, late ? `<small class="late">${esc(lateText(e, t))}</small>` : '')
    + `<td class="cell-impact">${esc(impactLine(e))}</td></tr>`;
}
// In the default order the rows of one status follow each other, so each run gets a heading with the number of all its packages
// (`totals`, from the whole result, not only the rows shown). In any other order, and inside a medicine row, there are no headings.
function listBody(events, now, totals) {
  let last = '';
  return events.map(e => {
    const status = statusOf(e, now), head = totals && status !== last
      ? `<tr class="group-head group-${status}"><th scope="colgroup" colspan="5">${esc(statusLabel(status))} <span>${esc(copy[language].count(totals[status]))}</span></th></tr>` : '';
    last = status;
    return head + listRow(e, now);
  }).join('');
}
function statusTotals(events, now) {
  const totals = {};
  for (const e of events) totals[statusOf(e, now)] = (totals[statusOf(e, now)] || 0) + 1;
  return totals;
}
function listTable(events, now, totals) {
  const t = copy[language], heads = [t.colMedicine, t.filterStatus, t.fromLabel, t.backLabel, t.impactFilter];
  return `<table class="short-table"><thead><tr>${heads.map(h => `<th scope="col">${esc(h)}</th>`).join('')}</tr></thead>`
    + `<tbody>${listBody(events, now, totals)}</tbody></table>`;
}
// One row for a medicine without an interchangeable product: name and strengths, form, product names, and its packages inside.
function critRow(g, now) {
  const t = copy[language];
  return `<details class="crit-row"><summary><span class="crit-id"><h2 class="crit-name">${esc([g.medicine, g.strength].filter(Boolean).join(' '))}</h2>`
    + `<span class="crit-form">${esc(g.form)}</span><span class="crit-names">${esc(g.names.join(', '))}</span></span><span class="crit-count">${esc(t.critPackages(g.packages.length))}</span></summary>`
    + `<div class="crit-packages">${listTable(g.packages, now)}</div></details>`;
}
// Loads removed.json the first time a search finds nothing on the current list.
function loadPast() {
  if (past.state !== 'idle') return;
  past = {state: 'loading', rows: []};
  loadRemoved().then(d => { past = sameBuild(listBuild, d) ? {state: 'ready', rows: d.events || []} : {state: 'mixed', rows: []}; draw(); }).catch(() => { past = {state: 'error', rows: []}; draw(); });
}
// A browser can keep an older lib.js, without showListNote, and still get this script (the host serves a new file at the old address): the note
// above the cards is then shown or made here. With older texts too (no listNote) none is made, because the older cards explain themselves.
function noteAboveCards(listId, shown, passed) {
  if (typeof showListNote === 'function') return showListNote(listId, shown, passed);
  const t = copy[language];
  let note = $('list-note');
  if (!note) {
    if (!t.listNote) return;
    note = document.createElement('div');
    note.id = 'list-note';
    note.className = 'list-note';
    note.dataset.made = 'true';
    $(listId).parentNode.insertBefore(note, $(listId));
  }
  if (note.dataset.made) note.innerHTML = `<p><span>${esc(t.listNote)}</span> <a href="about.html#impact">${esc(t.impactLink)}</a></p>${passed ? `<p>${esc(t.startPassed)}</p>` : ''}`;
  else if ($('list-note-start')) $('list-note-start').hidden = !passed;
  note.hidden = !shown;
}
function draw() {
  // Nothing is answered before current.json is here: a miss now could be a package that is still loading.
  if (!loaded) return;
  const t = copy[language], now = listNow(filters), grouped = filters.impact === 'no_alternative';
  // A tile link states the date and scope it was counted at, and says when the loaded data has a different date than the link (newer or older).
  $('tile-note').hidden = !filters.asof;
  $('tile-note').textContent = filters.asof ? [savedAsof ? t.tileNoteChanged(dateText(savedAsof), dateText(filters.asof)) : '', t.tileNote(dateText(filters.asof), Number(filters.within) || 0)].filter(Boolean).join(' ') : '';
  const found = sortPackages(filterPackages(rows, filters, now), filters.sort, now);
  const fallback = !found.length && Boolean(filters.q) && !activeFilters();
  if (fallback) loadPast();
  const earlier = fallback && past.state === 'ready' ? pastMatches(past.rows, filters.q) : [];
  const items = earlier.length ? earlier : grouped ? groupByMedicine(found, language, filters.sort, now) : found;
  const root = document.documentElement.dataset;
  if (filters.q) root.searching = 'true'; else delete root.searching;
  $('result-count').textContent = earlier.length ? t.pastCount(earlier.length) : grouped ? t.critCount(found.length, items.length) : t.count(found.length);
  $('list').className = grouped && !earlier.length ? 'crit-list' : 'pkg-list';
  const status = fallback && past.state === 'loading' ? `<p class="state" role="status">${esc(t.pastLoading)}</p>` : fallback && (past.state === 'error' || past.state === 'mixed') ? `<p class="state">${esc(past.state === 'mixed' ? t.mixedBuild : t.pastError)}</p>` : '';
  // With a filter on, the search may match packages the filter hides: say so and offer to clear the filters, keeping the query.
  const limited = Boolean(filters.q) && activeFilters() > 0;
  const none = limited ? `<p class="state">${esc(t.emptyFilteredSearch)} <button type="button" class="btn-quiet" id="clear-inline">${esc(t.clearFilters)}</button></p>`
    : `<p class="state">${esc(filters.q ? t.empty : t.emptyFiltered)}</p>` + status;
  $('list').innerHTML = earlier.length ? `<p class="state past-note">${esc(t.pastNote)}</p>` + earlier.slice(0, visible).map(e => pastRow(e, 2)).join('')
    : !items.length ? none : grouped ? items.slice(0, visible).map(x => critRow(x, now)).join('') : listTable(items.slice(0, visible), now, filters.sort ? null : statusTotals(items, now));
  $('more').hidden = visible >= items.length;
  $('more').parentElement.hidden = items.length <= PAGE_SIZE;
  $('more-count').textContent = items.length > PAGE_SIZE ? t.moreCount(Math.min(visible, items.length), items.length) : '';
  const critical = rows.filter(e => impactOf(e) === 'no_alternative').length;
  $('crit-callout').hidden = grouped || !critical;
  $('crit-callout-text').textContent = t.critCallout(critical);
  $('crit-intro').hidden = !grouped;
  // What the rows' labels mean, once above the list; rows of earlier packages carry no such label and have their own note.
  const cards = !earlier.length && items.length > 0;
  noteAboveCards('list', cards, cards && found.some(e => startPassed(e, now)));
  const n = activeFilters();
  $('filters-count').textContent = n ? ` (${n})` : '';
  $('clear').hidden = !n && !filters.sort;
}
function render() {
  if (!loaded) return;
  fillFilters(); $('search').value = filters.q; $('sort').value = filters.sort;
  document.querySelector(`input[name="status"][value="${filters.status}"]`).checked = true;
  document.querySelector(`input[name="impact"][value="${filters.impact}"]`).checked = true;
  draw();
}
function changed(resetPage = true) { if (past.state === 'error') past = {state: 'idle', rows: []}; readControls(); if (resetPage) visible = PAGE_SIZE; draw(); clearTimeout(urlTimer); urlTimer = setTimeout(syncUrl, 300); }
$('finder').addEventListener('submit', e => e.preventDefault());
$('search').addEventListener('input', () => changed());
// A hand-picked status leaves the home tile's two-week window; the general 'Starting soon' filter stays available.
$('finder').addEventListener('change', e => { if (e.target.id !== 'search') { if (e.target.name === 'status') { delete filters.within; delete filters.asof; savedAsof = ''; } changed(); } });
function clearFilters() { filters = {q: filters.q, impact: '', status: '', group: '', form: '', company: '', sort: ''}; render(); syncUrl(); }
$('clear').addEventListener('click', clearFilters);
$('list').addEventListener('click', e => { if (e.target.id === 'clear-inline') clearFilters(); });
$('crit-show').addEventListener('click', e => { e.preventDefault(); filters.impact = 'no_alternative'; visible = PAGE_SIZE; render(); syncUrl(); });
$('more').addEventListener('click', () => { visible += PAGE_SIZE; draw(); });
$('copy-link').addEventListener('click', () => {
  syncUrl();
  const done = () => { $('copy-status').textContent = copy[language].linkCopied; setTimeout(() => { $('copy-status').textContent = ''; }, 2500); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(location.href).then(done, () => {});
});
// The filter panel starts open on wide screens and when a filter is set without a search. With a search on a phone it starts closed so the results
// stay in view; the summary shows how many filters are on, and the panel opens on tap.
$('filters').open = matchMedia('(min-width: 760px)').matches || (!filters.q && (FILTER_KEYS.some(k => filters[k]) || Boolean(filters.sort)));
start(render);
loadCurrent().then(d => { listBuild = d; rows = onePerVnr(relevant(d.events)); loaded = true; savedAsof = reconcileAsof(filters, d.snapshot_date); if (savedAsof) syncUrl(); renderChrome(d); render(); }).catch(showLoadError);
markReady();
