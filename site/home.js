// For professionals: one sentence on today's situation, a search, the counts, the impact triage, the newest packages, the week and a list of forms.
let data, week = null, weekFailed = false;
function started(rows, now) { return rows.filter(e => parsedDate(e.UnavailableFrom) && parsedDate(e.UnavailableFrom).valueOf() <= now); }
// Counts for the form shelf, from the raw form text counted at build time.
function shelfCounts(forms) {
  const counts = Object.fromEntries(KINDS.map(k => [k, 0]));
  for (const [form, n] of Object.entries(forms || {})) counts[formKind(form)] += n;
  return counts;
}
function shelfMarkup(forms) {
  const t = copy[language], counts = shelfCounts(forms);
  return KINDS.filter(k => counts[k] > 0).map(k => `<li><a class="shelf-tile" href="shortages.html?form=${k}"><span class="shelf-name">${esc(t['shelf_' + k])}</span><span class="shelf-count">${numberText(counts[k])}</span></a></li>`).join('');
}
// The week's counts are shown only beside the summary of the same build.
function weekShown() { return week && data && sameBuild(week, data) ? week : null; }
function factsMarkup() {
  const t = copy[language], now = todayUTC(), oldest = started(data.longest, now)[0], shown = weekShown();
  const facts = shown
    ? [[t.factNew, numberText(shown.new), t.factNewNote], [t.factLeft, numberText(shown.left), typeof leftNote === 'function' ? leftNote(shown, t.factLeftNote) : t.factLeftNote]]
    : [[t.factTotal, numberText(data.total), t.factTotalNote], [t.factCompanies, numberText(data.company_count), t.factCompaniesNote]];
  if (oldest) facts.push([t.factLongest, t.days(daysBetween(parsedDate(oldest.UnavailableFrom).valueOf(), now)), t.factLongestNote(nameWithStrength(oldest), dateText(oldest.UnavailableFrom))]);
  return facts.map(([label, value, note]) => `<div class="fact"><dt>${esc(label)}</dt><dd class="fact-num">${esc(value)}</dd><dd class="fact-note">${esc(note)}</dd></div>`).join('');
}
// Counts by impact level: from summary.json once it is loaded, else from the numbers built into the page.
function impactCounts() {
  if (data && data.impact) return Object.fromEntries(IMPACT_LEVELS.map(k => [k, impactCount(data.impact, k)]));
  const raw = ($('triage') && $('triage').dataset.impact) || '';
  return Object.fromEntries(raw.split(',').filter(Boolean).map(pair => { const [key, n] = pair.split(':'); return [key, Number(n) || 0]; }));
}
function triageMarkup(counts) {
  const t = copy[language], levels = ['substitute', 'no_alternative', 'nogroup'], total = levels.reduce((sum, k) => sum + impactCount(counts, k), 0) || 1;
  return levels.map(k => `<li><a class="tri tri-${k}" href="shortages.html?impact=${k}"><span class="tri-num">${numberText(impactCount(counts, k))}</span><span class="tri-text"><strong>${esc(t['impact_' + k])}</strong><span>${esc(t['triageNote_' + k])}</span></span><svg class="tri-bar" viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true" focusable="false"><rect class="track" width="100" height="6"/><rect class="part" width="${(100 * impactCount(counts, k) / total).toFixed(2)}" height="6"/></svg>${uiIcon('chevron', 20).replace('class="uicon"', 'class="uicon pro-go"')}</a></li>`).join('');
}
function renderHome() {
  const t = copy[language], hero = $('hero-line'), now = todayUTC();
  const n = data ? data.short_now : Number(hero.dataset.count), soon = data ? data.expected_soon : Number(hero.dataset.soon);
  if (Number.isFinite(n)) hero.textContent = t.heroLine(n, soon || 0);
  $('hero-label').textContent = t.heroReading;
  const counts = impactCounts();
  // The status strip: the same numbers as the headline and the triage, each linking to its list view.
  const asof = (data && data.snapshot_date) || $('strip-asof').dataset.asof;
  if (asof) $('strip-asof').textContent = t.stripAsOf(dateText(asof));
  // The links carry the data date, so each list opens exactly the packages its number counts, whatever the visitor's clock says.
  if (data && data.snapshot_date) {
    const q = `&asof=${data.snapshot_date}`;
    $('strip-now-link').href = `shortages.html?status=now${q}`;
    $('strip-soon-link').href = `shortages.html?status=soon&within=${SOON_DAYS}${q}`;
    $('strip-sub-link').href = `shortages.html?impact=substitute${q}`;
  }
  if (Number.isFinite(n)) $('strip-now-num').textContent = numberText(n);
  if (Number.isFinite(n)) $('strip-soon-num').textContent = numberText(soon || 0);
  $('strip-sub').hidden = !Number.isFinite(counts.substitute);
  if (Number.isFinite(counts.substitute)) {
    $('strip-sub-num').textContent = numberText(counts.substitute);
    $('hero-answer').textContent = t.heroAnswer(counts.substitute);
    $('triage-list').innerHTML = triageMarkup(counts);
    $('triage-vet').textContent = t.triageVet(counts.vet || 0);
    $('triage-vet').parentElement.hidden = !counts.vet;
  }
  $('shelf').innerHTML = data ? shelfMarkup(data.forms) : '';
  const newest = data ? sortPackages(data.newest, '', now).slice(0, 3) : [];
  $('newest').innerHTML = newest.length ? listTable(newest, now, null, false) : '';
  noteAboveCards('newest', newest.length > 0, newest.some(e => startPassed(e, now)));
  $('facts').innerHTML = data ? factsMarkup() : '';
  const shown = weekShown();
  $('facts-since').textContent = shown ? t.factsSince(dateText(shown.from)) : data && week ? t.mixedBuild : data && weekFailed ? t.weekError || '' : '';
  $('facts-title').textContent = shown ? t.factsTitle : t.factsToday;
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
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'professionals') {
  start(renderHome);
  loadSummary().then(d => { data = d; renderChrome(d); renderHome(); }).catch(showLoadError);
  fetchJson('week.json').then(w => { if (!weekValid(w)) throw Error('week.json'); week = w; }).catch(() => { weekFailed = true; })
    .then(renderHome).catch(() => {});   // a summary.json that cannot be drawn has its own message by then
  markReady();
}
