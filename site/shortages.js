// Shortages: the full list with search, filters and sort. Everything is kept in the address, so a search can be shared.
// With the impact filter set to no_alternative, the list shows one row for each medicine, which opens to its packages.
const PAGE_SIZE = 30;
let listBuild = null;   // current.json, for its build time
let rows = [], filters = parseFilters(location.search), visible = PAGE_SIZE, loaded = false, urlTimer;
// Earlier packages for a search the current list cannot answer: 'idle' until needed, then 'loading', 'ready', 'mixed' (another build) or 'error'.
let past = {state: 'idle', rows: []};
// Whether the rows carry the same-size label and the filter shows: the build used Kanta, and this page has the filter (an older kept page does not).
let sizes = false;
// The date a saved tile link was counted at, when the loaded capture has another date.
let savedAsof = '';
// `el`: the control that was changed. Before the data is here the other controls do not show the filters of the address yet, so only this one is read and the others stay.
function readControls(el) {
  if (!loaded) {
    const key = el === $('search') ? 'q' : {'f-group': 'group', 'f-form': 'form', 'f-company': 'company'}[el.id] || el.id || el.name;
    if (key in filters) filters[key] = el.value.trim().slice(0, 100);
    return;
  }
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
// One row for a medicine without an interchangeable product: name and strengths, form, product names, and its packages inside.
function critRow(g, now) {
  const t = copy[language];
  return `<details class="crit-row"><summary><span class="crit-id"><h2 class="crit-name">${esc([g.medicine, g.strength].filter(Boolean).join(' '))}</h2>`
    + `<span class="crit-form">${esc(g.form)}</span><span class="crit-names">${esc(g.names.join(', '))}</span></span><span class="crit-count">${esc(t.critPackages(g.packages.length))}</span></summary>`
    + `<div class="crit-packages">${listTable(g.packages, now, null, true, sizes)}</div></details>`;
}
// Loads removed.json the first time a search finds nothing on the current list.
function loadPast() {
  if (past.state !== 'idle') return;
  past = {state: 'loading', rows: []};
  loadRemoved().then(d => { past = sameBuild(listBuild, d) ? {state: 'ready', rows: d.events || []} : {state: 'mixed', rows: []}; draw(); }).catch(() => { past = {state: 'error', rows: []}; draw(); });
}
// The everyday words load with the first search. A word like "ADHD" then finds the packages of its medicines, beside those that have the word in their own data. Without the file, or
// with one of another build, the search reads the packages only, and says so.
let words = null, wordsState = 'idle';   // 'idle', 'loading', 'ready' or 'failed'
// Only the waiting has a limit, not the request. The reason for the value is in patient.js.
const WORDS_WAIT = 20000;
let wordsSlow = false;
let wordsFailed = false;   // whether they failed once: the page then says so until they are read, and not "loading" again at every letter of the next search
function loadWords() {
  if (wordsState === 'loading' || wordsState === 'ready') return;
  wordsState = 'loading';
  const timer = setTimeout(() => { wordsSlow = true; draw(); }, WORDS_WAIT);
  fetchJson('words.json').then(d => { if (!wordValid(d) || !sameBuild(listBuild, d)) throw Error('words.json'); words = d; wordsState = 'ready'; }).catch(() => { wordsState = 'failed'; wordsFailed = true; }).then(() => { clearTimeout(timer); wordsSlow = false; draw(); });
}
// Whether a package has the typed text as its name. Until the words are read, packages that were found in another way can be a part of the answer only ("herpes", a cat vaccine against a herpesvirus).
const namedAsTyped = (found, text) => { const {words: typed, strength} = parseLabel(text); return Boolean(numberTyped(text) || strength) || found.some(e => nameStarts(e.name, typed.join(' '))); };
const inWords = (e, groups) => groups.some(g => wordHas(g, words, e));
// The packages of the medicines behind the word, and those with a word in their name that begins with it ("flu", Fluoxetine). The letters inside other words ("ms", Remsima) say nothing here.
function wordRowsOf(rows, groups) { return groups.length ? rows.filter(e => inWords(e, groups) || startsWord(fold(e.name), fold(filters.q.trim()))) : rows; }
// How many packages were found. With an everyday word the title of its group has the number of its own packages only.
function countText(found, groups) {
  const t = copy[language], own = groups.length ? found.filter(e => inWords(e, groups)).length : 0, rest = found.length - own;
  return groups.length ? [`${groups.map(groupTitle).join(', ')}: ${t.count(own)}`, rest ? t.wordNamed(rest) : ''].filter(Boolean).join('. ') : t.count(found.length);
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
// The same-size filter: links that keep the other filters, with the counts of ongoing notices of human medicines. The links stay in the page,
// so the focus stays on the one that was chosen.
function drawSizeFilter() {
  const box = $('size-filter');
  if (!box) return;
  box.hidden = !sizes;
  $('size-note').hidden = !sizes;
  const note = $('list-note-text'), key = sizes ? 'listNoteSizes' : 'listNote';
  if (note && note.dataset) { note.dataset.i18n = key; note.textContent = copy[language][key]; }
  if (!sizes) return;
  const found = new Map();
  rows.forEach(e => { const c = e.Valid === 'K' ? sizeClass(e) : null; if (c) found.set(c.key, (found.get(c.key) || 0) + 1); });
  document.querySelectorAll('#size-filter a').forEach(a => {
    const value = a.dataset.size, t = copy[language], label = t['sizeFilter_' + (value || 'all')];
    a.textContent = value ? `${label} (${numberText(found.get(value) || 0)})` : label;
    const query = filtersToQuery({...filters, size: value});
    a.setAttribute('href', 'shortages.html' + (query ? '?' + query : ''));
    if (value === (filters.size || '')) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
  });
}
let countKey = null;   // the search and the count line that were written last: a screen reader hears the line again only for another search or another text
let listHtml = null;   // what the list shows: the same list is not drawn again, so a row that is open stays open when only the line above it changes
function draw() {
  // Nothing else is answered before current.json is here: a miss now could be a package that is still loading.
  // The short head of a search is there from the first letter, so nothing moves up when the data comes, and a message is on the first screen of a phone.
  const root = document.documentElement.dataset;
  if (filters.q) root.searching = 'true'; else delete root.searching;
  if (!loaded) { drawAlarm(urgentOf(filters.q || '')); return; }
  // Without the data a shared size filter is dropped: an empty or unfiltered-looking answer would be wrong.
  if (!sizes) delete filters.size;
  const t = copy[language], now = listNow(filters), grouped = filters.impact === 'no_alternative';
  // A tile link states the date and scope it was counted at, and says when the loaded data has a different date than the link (newer or older).
  $('tile-note').hidden = !filters.asof;
  $('tile-note').textContent = filters.asof ? [savedAsof ? t.tileNoteChanged(dateText(savedAsof), dateText(filters.asof)) : '', t.tileNote(dateText(filters.asof), Number(filters.within) || 0)].filter(Boolean).join(' ') : '';
  if (filters.q && wordsState === 'idle') loadWords();
  const find = groups => sortPackages(filterPackages(wordRowsOf(rows, groups), groups.length ? {...filters, q: ''} : filters, now), filters.sort, now);
  let groups = filters.q ? wordGroups(filters.q, words) : [], found = find(groups);
  // A text that finds nothing can be a mistyped word of an emergency. It then has the same medicines as without the mistake.
  const alarm = filters.q && !found.length && !groups.length && (words || wordsFailed) ? nearUrgent(filters.q, false) : urgentOf(filters.q || '');
  if (!groups.length) { groups = alarmGroups(words, alarm); if (groups.length) found = find(groups); }
  // "Insuliinisokki" begins like insulin, which must not stand under advice for low blood sugar: only the medicines of the group, no package found by the text.
  if (alarm === 'sugar' && !groups.length) found = [];
  // Before the everyday words are read, a search that finds no package by name has no answer yet: the text can be a word like "migraine", with packages on the list.
  // The count line then says that they are loading. When they failed it says that beside the count, or what was not found, also above earlier packages with the letters of the word in their names.
  // After WORDS_WAIT the page says the same as when they failed, but for a text that can be a mistyped word of an emergency: it has its message when the words are read or have failed.
  const late = wordsFailed || (wordsSlow && (urgentOf(filters.q || '') || !nearUrgent(filters.q || '', false)));
  const missed = Boolean(filters.q) && !found.length, loading = Boolean(filters.q) && !words && !late, waiting = missed && loading, down = Boolean(filters.q) && !words && late;
  const part = loading && !missed && !namedAsTyped(found, filters.q.trim());
  const fallback = missed && !activeFilters() && alarm !== 'sugar';
  if (fallback) loadPast();
  const earlier = fallback && past.state === 'ready' ? pastMatches(past.rows, filters.q) : [];
  const items = earlier.length ? earlier : grouped ? groupByMedicine(found, language, filters.sort, now) : found;
  // With a filter on, the search may match packages the filter hides: say so and offer to clear the filters, keeping the query.
  const limited = Boolean(filters.q) && activeFilters() > 0;
  // Without the words, a filter that hides packages found by name is told with their number (an older i18n.js has none of these texts).
  const hidden = down && missed && limited ? filterPackages(rows, {q: filters.q}, now).length : 0;
  const counted = earlier.length ? t.pastCount(earlier.length) : grouped ? (groups.length ? `${groups.map(groupTitle).join(', ')}: ` : '') + t.critCount(found.length, items.length) : countText(found, groups);
  const line = waiting ? t.ptLoading : part ? `${counted}. ${t.ptLoading}` : !down ? counted : !missed ? [counted, t.wordsDown].filter(Boolean).join('. ') : hidden || !t.noNameOnList ? t.ptWordsDown : `${t.noNameOnList} ${t.wordsDown}`, key = `${filtersToQuery(filters)} ${line}`;
  if (key !== countKey) { countKey = key; $('result-count').textContent = line; }
  $('list').className = grouped && !earlier.length ? 'crit-list' : 'pkg-list';
  const status = fallback && past.state === 'loading' ? `<p class="state" role="status">${esc(t.pastLoading)}</p>` : fallback && (past.state === 'error' || past.state === 'mixed') ? `<p class="state">${esc(past.state === 'mixed' ? t.mixedBuild : t.pastError)}</p>` : '';
  const clearButton = limited ? ` <button type="button" class="btn-quiet" id="clear-inline">${esc(t.clearFilters)}</button>` : '';
  const none = waiting ? '' : hidden ? `<p class="state" role="status">${t.withoutFilters ? esc(t.withoutFilters(hidden)) : ''}${clearButton}</p>` : down ? (t.noNameNote ? `<p class="state">${esc(t.noNameNote)}</p>` : '') + status : limited ? `<p class="state">${esc(t.emptyFilteredSearch)}${clearButton}</p>`
    : `<p class="state">${esc(filters.q ? t.empty : t.emptyFiltered)}</p>` + status;
  drawAlarm(alarm, groups.length > 0);
  // The count line cannot say of the typed text that it is not on the list now, because it can be a word with packages on it ("pain"). So the earlier packages have a line of their own.
  const were = down && earlier.length && t.earlierMatches ? `<p class="state past-note" role="status">${esc(t.earlierMatches(earlier.length))}</p>` : '';
  const html = careNote(groups) + (earlier.length ? `${were}<p class="state past-note">${esc(t.pastNote)}</p><p class="state past-note">${esc(t.mdLeftNote)}</p>` + earlier.slice(0, visible).map(e => pastRow(e, 2)).join('')
    : !items.length ? none : grouped ? items.slice(0, visible).map(x => critRow(x, now)).join('') : listTable(items.slice(0, visible), now, filters.sort ? null : statusTotals(items, now), true, sizes));
  if (html !== listHtml) $('list').innerHTML = listHtml = html;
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
  drawSizeFilter();
  const n = activeFilters();
  $('filters-count').textContent = n ? ` (${n})` : '';
  $('clear').hidden = !n && !filters.sort;
}
function render() {
  if (!loaded) { draw(); return; }
  fillFilters(); $('search').value = filters.q; $('sort').value = filters.sort;
  document.querySelector(`input[name="status"][value="${filters.status}"]`).checked = true;
  document.querySelector(`input[name="impact"][value="${filters.impact}"]`).checked = true;
  draw();
}
function changed(el, resetPage = true) { if (past.state === 'error') past = {state: 'idle', rows: []}; if (wordsState === 'failed') wordsState = 'idle'; readControls(el); if (resetPage) visible = PAGE_SIZE; draw(); clearTimeout(urlTimer); urlTimer = setTimeout(syncUrl, 300); }
$('finder').addEventListener('submit', e => e.preventDefault());
$('search').addEventListener('input', () => changed($('search')));
// A hand-picked status leaves the home tile's two-week window; the general 'Starting soon' filter stays available.
$('finder').addEventListener('change', e => { if (e.target.id !== 'search') { if (e.target.name === 'status') { delete filters.within; delete filters.asof; savedAsof = ''; } changed(e.target); } });
function clearFilters() { filters = {q: filters.q, impact: '', status: '', group: '', form: '', company: '', sort: ''}; render(); syncUrl(); }
$('clear').addEventListener('click', clearFilters);
$('list').addEventListener('click', e => { if (e.target.id === 'clear-inline') clearFilters(); });
$('crit-show').addEventListener('click', e => { e.preventDefault(); filters.impact = 'no_alternative'; visible = PAGE_SIZE; render(); syncUrl(); });
$('size-filter')?.addEventListener('click', e => {
  const a = e.target.closest('a');
  // A modified click opens the link in a new tab or window, as any link does.
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  filters.size = a.dataset.size; visible = PAGE_SIZE; draw(); syncUrl();
});
$('more').addEventListener('click', () => { visible += PAGE_SIZE; draw(); });
$('copy-link').addEventListener('click', () => {
  syncUrl();
  const done = () => { $('copy-status').textContent = copy[language].linkCopied; setTimeout(() => { $('copy-status').textContent = ''; }, 2500); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(location.href).then(done, () => {});
});
// The filter panel starts open on wide screens and when a filter is set without a search. With a search on a phone it starts closed so the results
// stay in view; the summary shows how many filters are on, and the panel opens on tap.
$('filters').open = matchMedia('(min-width: 760px)').matches || (!filters.q && (FILTER_KEYS.some(k => k !== 'size' && filters[k]) || Boolean(filters.sort)));
start(render);
loadCurrent().then(d => { listBuild = d; rows = onePerVnr(relevant(d.events)); sizes = Boolean($('size-filter')) && sizesKnown(d.source_metadata); loaded = true; savedAsof = reconcileAsof(filters, d.snapshot_date); if (savedAsof) syncUrl(); renderChrome(d); render(); }).catch(showLoadError);
markReady();
