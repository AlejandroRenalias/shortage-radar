// Medicines that are gone: the active substances of which no package is on the market any more, from gone.json (scripts/gone.py), in one picture and one list.
// The page also loads research.js, for its checks and its rows with "Show all".
// The file is checked field by field; anything else shows the one neutral message. Every text from the data is put in with textContent.
const GN_SHOWN = 5;   // rows of the list before "Show all"
let gn = null, gnReady = false, gnYear = 0, gnPick = -1, gnPlaces = null;

// ---- The file
function validGone(d) {
  const medicine = m => sameKeys(m, ['atc', 'fi', 'en', 'names', 'first', 'last', 'settled']) && isString(m.atc) && isString(m.fi) && m.fi !== '' && isString(m.en)
    && Array.isArray(m.names) && m.names.every(isString) && realDate(m.first) && realDate(m.last) && m.first < m.last && m.last <= d.day && typeof m.settled === 'boolean';
  return isObject(d) && d.v === 1 && isString(d.generated_at) && isObject(d.source_metadata) && realDate(d.day) && Array.isArray(d.medicines) && d.medicines.length > 0 && d.medicines.every(medicine)
    && sameKeys(d.years, ['first', 'counts']) && Number.isInteger(d.years.first) && Array.isArray(d.years.counts) && d.years.counts.every(isCount)
    && d.years.first + d.years.counts.length - 1 === Number(d.day.slice(0, 4)) && d.years.counts.every((n, i) => d.medicines.filter(m => gnThere(m, d.years.first + i)).length <= n);
}
const gnFrom = m => Number(m.first.slice(0, 4)), gnTo = m => Number(m.last.slice(0, 4));
const gnThere = (m, year) => gnFrom(m) <= year && year <= gnTo(m);

// ---- The words
const gnName = m => { const name = (language === 'en' && m.en) || m.fi; return name[0].toUpperCase() + name.slice(1); };
// Without an English name the Finnish one is shown, marked as Finnish for a screen reader.
const gnLang = m => language === 'en' && !m.en ? {lang: 'fi'} : null;
const gnDates = m => copy[language][m.settled ? 'gnSpan' : 'gnBy'](String(gnFrom(m)), String(gnTo(m)));

// ---- The picture: one line for each medicine, from its first day to its last, in the order of the first day
const gnShown = () => gn.medicines.map((m, i) => i).filter(i => !gnYear || gnThere(gn.medicines[i], gnYear));
function drawGone() {
  const width = $('gn-picture').clientWidth;
  if (!width) return;
  const start = Date.UTC(gnFrom(gn.medicines[0]), 0, 1), end = Date.parse(gn.day), x = day => (day - start) / (end - start) * width;
  const pitch = width < 600 ? 4 / 3 : 5 / 3, height = Math.ceil(gn.medicines.length * pitch), thick = pitch * .6, step = width < 600 ? 20 : 10;
  gnPlaces = y => Math.min(gn.medicines.length - 1, Math.max(0, Math.floor(y / pitch)));
  const line = (i, more = 0) => `M${x(Date.parse(gn.medicines[i].first)).toFixed(1)} ${((i + .5) * pitch).toFixed(2)}H${Math.max(x(Date.parse(gn.medicines[i].last)), x(Date.parse(gn.medicines[i].first)) + 1 + more).toFixed(1)}`;
  const on = new Set(gnShown()), lines = wanted => gn.medicines.map((m, i) => on.has(i) === wanted ? line(i) : '').join('');
  let years = '';
  for (let year = Math.ceil(gnFrom(gn.medicines[0]) / step) * step; Date.UTC(year, 0, 1) < end; year += step) {
    const at = x(Date.UTC(year, 0, 1));
    years += `<path class="gn-grid" d="M${at.toFixed(1)} 0V${height}"/><text x="${at.toFixed(1)}" y="${height + 22}" text-anchor="middle">${year}</text>`;
  }
  $('gn-picture').innerHTML = `<svg viewBox="0 0 ${width} ${height + 28}" role="img" aria-label="${esc(copy[language].gnPicture)}">${years}<path class="gn-off" stroke-width="${thick}" d="${lines(false)}"/><path class="gn-on" stroke-width="${thick}" d="${lines(true)}"/>${gnPick < 0 ? '' : `<path class="gn-pick" d="${line(gnPick, 3)}"/>`}</svg>`;
}
function drawGnPoint() {
  const box = $('gn-point'), m = gn.medicines[gnPick], t = copy[language];
  if (!m) { box.textContent = t.gnHint; return; }
  box.replaceChildren(el('b', null, gnName(m), gnLang(m)), el('span', null, `${m.names.length ? ` (${m.names.join(', ')})` : ''}, ${gnDates(m)}`));
}

// ---- A year: what was on the market then, and what of it is gone
function drawGnYear() {
  const t = copy[language], first = gn.years.first, n = gnYear ? gn.years.counts[gnYear - first] : 0;
  const typed = $('gn-year').value.trim(), early = /^\d{4}$/.test(typed) && Number(typed) >= 1900 && Number(typed) < first;
  $('gn-then').textContent = gnYear ? t.gnThen(String(gnYear), numberText(n), numberText(gnShown().length)) : early ? t.gnEarly(String(first)) : '';
}
function readGnYear() {
  const typed = $('gn-year').value.trim(), year = /^\d{4}$/.test(typed) ? Number(typed) : 0;
  const known = year >= gn.years.first && year < gn.years.first + gn.years.counts.length ? year : 0;
  if (known !== gnYear) { gnYear = known; gnPick = -1; drawGone(); drawGnPoint(); drawGnList(); }
  drawGnYear();
}

// ---- The list, the longest on the market first
function gnRow(m) {
  const start = Date.UTC(gnFrom(gn.medicines[0]), 0, 1), end = Date.parse(gn.day), x = day => (Date.parse(day) - start) / (end - start) * 1000;
  const bar = `<svg class="gn-bar" viewBox="0 0 1000 6" preserveAspectRatio="none" aria-hidden="true" focusable="false"><path d="M${x(m.first).toFixed(0)} 3H${Math.max(x(m.last), x(m.first) + 4).toFixed(0)}"/></svg>`;
  const row = add(el('li'), add(el('div', 'rs-what'), el('span', 'rs-name', gnName(m), gnLang(m)), el('span', 'rs-meta', m.names.join(', '))), el('span', 'rs-val', gnDates(m)));
  row.insertAdjacentHTML('beforeend', bar);
  return row;
}
function drawGnList() {
  const t = copy[language], days = m => Date.parse(m.last) - Date.parse(m.first);
  // A medicine without a settled last day is not among the longest: how long it was there is not known.
  const rows = gnShown().map(i => gn.medicines[i]).sort((a, b) => b.settled - a.settled || days(b) - days(a)).map(gnRow), list = found => add(el('ul', 'rs-rows'), ...found);
  $('gn-list-title').textContent = gnYear ? t.gnFromYear(String(gnYear)) : t.gnLongest;
  $('gn-list').replaceChildren(list(rows.slice(0, GN_SHOWN)), ...(rows.length > GN_SHOWN ? [add(el('details', 'rs-more'), el('summary', null, t.rsShowAll(numberText(rows.length))), list(rows.slice(GN_SHOWN)))] : []));
}

function renderGone() {
  if (!gnReady) return;
  $('loading').hidden = true; $('gn-none').hidden = !!gn; $('gn-app').hidden = !gn;
  if (!gn) return;
  const t = copy[language];
  $('gn-lead').textContent = t.gnLeadCount(numberText(gn.medicines.length));
  $('gn-source').textContent = t.gnSource(dateText(gn.day));
  drawGone(); drawGnPoint(); drawGnYear(); drawGnList();
}
function wireGone() {
  $('gn-year').addEventListener('input', readGnYear);
  $('gn-picture').addEventListener('click', e => {
    const at = gnPlaces ? gnPlaces(e.clientY - $('gn-picture').getBoundingClientRect().top) : -1;
    // With a year chosen, the nearest of its lines.
    const found = gnShown().reduce((best, i) => best < 0 || Math.abs(i - at) < Math.abs(best - at) ? i : best, -1);
    gnPick = found === gnPick ? -1 : found; drawGone(); drawGnPoint();
  });
  let width = $('gn-picture').clientWidth;
  addEventListener('resize', () => { const now = $('gn-picture').clientWidth; if (now !== width) { width = now; drawGone(); } });
}
function loadGone() {
  fetchJson('gone.json').then(d => {
    if (!validGone(d)) return;
    gn = d;
    try { renderChrome(d); } catch (_) {}
    wireGone();
  }).catch(() => { gn = null; }).then(() => {
    gnReady = true; renderGone();
    if (gn && $('gn-year').value) readGnYear();   // a value that the browser kept
  });
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'gone') {
  start(renderGone);
  loadGone();
  markReady();
}
