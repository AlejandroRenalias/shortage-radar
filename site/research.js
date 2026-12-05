// Research: three calm answers from the counts of r/summary.json (scripts/research.py). Read only; no medicine is ranked.
// One request. The file is checked field by field (shape, types, and that its numbers agree with each other); anything else shows the one neutral message.
// Nothing is shown before the request has settled. Every text from the data is put in with textContent, never as HTML.
const isObject = x => !!x && typeof x === 'object' && !Array.isArray(x);
const sameKeys = (o, keys) => isObject(o) && Object.keys(o).length === keys.length && keys.every(k => k in o);
const isString = x => typeof x === 'string';
const isCount = x => Number.isInteger(x) && x >= 0;
const isArrayOf = (x, test) => Array.isArray(x) && x.every(test);
const SVG_NS = 'http://www.w3.org/2000/svg';
const REVIEW_BELOW_DAYS = 120;   // the review line shows while the latest run of captures is shorter than this
const TOP_SERIES = 6, TOP_GROUPS = 10;
let data = null, ready = false;   // ready: the request has settled; data stays null when it could not be used

function realDate(x) {
  if (!isString(x) || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(x)) return false;
  const t = new Date(x + 'T00:00:00Z');
  return !Number.isNaN(t.getTime()) && t.toISOString().slice(0, 10) === x;
}
const dayNumber = x => Date.parse(x + 'T00:00:00Z') / 86400000;
const sum = list => list.reduce((a, b) => a + b, 0);

// The runs of captures and the stretches between them, from the capture days and the limit: the page counts these again and wants the file to say the same.
function runsOf(days, maxGap) {
  const runs = [], gaps = [];
  days.forEach((d, i) => {
    if (i && dayNumber(d) - dayNumber(days[i - 1]) <= maxGap) runs[runs.length - 1].push(d);
    else { if (i) gaps.push({from: days[i - 1], to: d, days: dayNumber(d) - dayNumber(days[i - 1])}); runs.push([d]); }
  });
  return {runs, gaps};
}
function validCategories(list, last, totals) {
  if (!isArrayOf(list, c => sameKeys(c, ['code', 'now', 'series']) && isString(c.code) && /^[A-Z-]$/.test(c.code) && Number.isInteger(c.now) && c.now >= 1)) return false;
  if (new Set(list.map(c => c.code)).size !== list.length || sum(list.map(c => c.now)) !== last.count) return false;
  return list.every((c, i) => (i === 0 || list[i - 1].now > c.now || (list[i - 1].now === c.now && list[i - 1].code < c.code))
    && (i < TOP_SERIES ? Array.isArray(c.series) && c.series.length === last.length && c.series.every((v, k) => isCount(v) && v <= totals[k]) && c.series[c.series.length - 1] === c.now : c.series === null))
    // On every capture day the shown categories add up to at most the total of that day.
    && totals.every((t, k) => sum(list.slice(0, TOP_SERIES).map(c => c.series[k])) <= t);
}
function validCompanies(c, last) {
  if (!sameKeys(c, ['count', 'top', 'top_packages']) || !isCount(c.count) || !isCount(c.top_packages) || !Array.isArray(c.top) || c.top.length > 10 || c.count < c.top.length) return false;
  const ok = c.top.every((r, i) => sameKeys(r, ['company', 'listed', 'register_total']) && isString(r.company) && r.company !== '' && Number.isInteger(r.listed) && r.listed >= 1
    && (r.register_total === null || (Number.isInteger(r.register_total) && r.register_total >= r.listed)) && (i === 0 || c.top[i - 1].listed >= r.listed));
  return ok && sum(c.top.map(r => r.listed)) === c.top_packages && c.top_packages <= last.count;
}
function validGroups(g, last) {
  // `unknown` (packages that are not in the register) is there only when there is one.
  const keys = ['in_groups', 'no_group', 'count', 'top_packages', 'single', ...('unknown' in g ? ['unknown'] : [])];
  return sameKeys(g, keys) && Object.values(g).every(isCount) && g.in_groups + g.no_group + (g.unknown || 0) === last.count
    && g.top_packages <= g.in_groups && g.single <= g.count && g.count <= g.in_groups && (g.count > 0 || g.in_groups === 0);
}
function validData(d) {
  if (!sameKeys(d, ['v', 'archive_start', 'snapshot_date', 'source_metadata', 'generated_at', 'last_checked', 'archive', 'trend', 'categories', 'companies', 'groups', 'counts_day'])) return false;
  if (d.v !== 1 || !realDate(d.archive_start) || !realDate(d.snapshot_date) || !isObject(d.source_metadata) || !isString(d.generated_at) || !(d.last_checked === null || realDate(d.last_checked))) return false;
  const a = d.archive, t = d.trend;
  if (!sameKeys(a, ['captures', 'first', 'last']) || !Number.isInteger(a.captures) || a.captures < 1 || a.first !== d.archive_start || a.last !== d.snapshot_date || a.first > a.last) return false;
  if (!sameKeys(t, ['max_gap_days', 'days', 'gaps', 'run']) || !Number.isInteger(t.max_gap_days) || t.max_gap_days < 1 || t.max_gap_days > 366) return false;
  if (!isArrayOf(t.days, x => sameKeys(x, ['date', 'count']) && realDate(x.date) && isCount(x.count)) || t.days.length !== a.captures) return false;
  const days = t.days.map(x => x.date);
  if (days[0] !== a.first || days[days.length - 1] !== a.last || days.some((x, i) => i && x <= days[i - 1])) return false;
  const found = runsOf(days, t.max_gap_days), lastRun = found.runs[found.runs.length - 1];
  if (JSON.stringify(t.gaps) !== JSON.stringify(found.gaps) || !sameKeys(t.run, ['first', 'last', 'days', 'captures'])) return false;
  if (t.run.first !== lastRun[0] || t.run.last !== lastRun[lastRun.length - 1] || t.run.captures !== lastRun.length || t.run.days !== dayNumber(t.run.last) - dayNumber(t.run.first)) return false;
  const last = {count: t.days[t.days.length - 1].count, length: t.days.length};
  if (!validCategories(d.categories, last, t.days.map(x => x.count)) || !validCompanies(d.companies, last) || !validGroups(d.groups, last)) return false;
  const anyTotal = d.companies.top.some(r => r.register_total !== null);
  return d.counts_day === (anyTotal ? d.snapshot_date : null);
}

// Small element helpers: text goes in with textContent only.
function el(tag, cls, text, attrs) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = text;
  if (attrs) for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
  return n;
}
function add(parent, ...kids) { kids.forEach(k => { if (k) parent.appendChild(k); }); return parent; }
function svgEl(tag, attrs) {
  const n = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, String(v));
  return n;
}
function card(id, title) {
  const s = el('section', 'panel rs-card', null, {'aria-labelledby': id});
  return add(s, el('h2', null, title, {id}));
}
// The line under every answer: how much archive stands behind it.
const archiveLine = d => el('p', 'rs-archive note', copy[language].rsArchive(d.archive.captures, dateText(d.archive.first), dateText(d.archive.last)));
function categoryName(code) {
  const t = copy[language];
  return `${code} · ${t['rsAtc_' + code] || t.rsAtcUnknown}`;
}
// A line chart of counts for the capture days of `list` ({date, count}); the line stops at a gap longer than `maxGap`. 0 is the bottom of the scale,
// unless `opts.own` is set: then the lowest count of the list is the bottom, so the line uses the whole height.
// The height of the latest point is set as `data-end-y` on the svg, so a caller can put a dot there.
function lineChart(list, maxGap, opts) {
  const w = opts.width, h = opts.height, pad = opts.pad, counts = list.map(x => x.count);
  const low = opts.own ? Math.min(...counts) : 0, top = Math.max(low + 1, ...counts);
  const segments = runsOf(list.map(x => x.date), maxGap).runs.map(r => list.filter(x => r.includes(x.date)));
  const gapWidth = opts.gap, room = w - 2 * pad - gapWidth * (segments.length - 1);
  const spans = segments.map(s => Math.max(1, dayNumber(s[s.length - 1].date) - dayNumber(s[0].date))), whole = sum(spans);
  const y = n => h - pad - (h - 2 * pad) * (n - low) / (top - low);
  const svg = svgEl('svg', {viewBox: `0 0 ${w} ${h}`, class: opts.cls, preserveAspectRatio: opts.par || 'none'});
  let x0 = pad, end = null;
  segments.forEach((s, i) => {
    const width = room * spans[i] / whole, x = p => s.length === 1 ? x0 + width / 2 : x0 + width * (dayNumber(p.date) - dayNumber(s[0].date)) / (dayNumber(s[s.length - 1].date) - dayNumber(s[0].date));
    if (s.length > 1) add(svg, svgEl('polyline', {points: s.map(p => `${x(p).toFixed(1)},${y(p.count).toFixed(1)}`).join(' '), fill: 'none', stroke: '#0c5159', 'stroke-width': opts.stroke, 'vector-effect': 'non-scaling-stroke'}));
    else add(svg, svgEl('circle', {cx: x(s[0]).toFixed(1), cy: y(s[0].count).toFixed(1), r: opts.stroke + 0.5, fill: '#0c5159'}));
    end = {x: x(s[s.length - 1]), y: y(s[s.length - 1].count)};
    x0 += width;
    if (i < segments.length - 1) { add(svg, svgEl('rect', {x: x0, y: pad, width: gapWidth, height: h - 2 * pad, fill: '#e7decb'})); x0 += gapWidth; }
  });
  if (end) svg.setAttribute('data-end-y', end.y.toFixed(1));
  return svg;
}
function tableOf(head, rows) {
  const table = el('table'), tr = el('tr');
  head.forEach(x => add(tr, el('th', null, x, {scope: 'col'})));
  add(table, add(el('thead'), tr), add(el('tbody'), ...rows.map(r => add(el('tr'), ...r.map(c => el('td', null, c))))));
  return table;
}
function tableFold(summary, table) {
  return add(el('details', 'data-table'), el('summary', null, summary), add(el('div', 'rs-table', null, {tabindex: '0'}), table));
}

// Short day for the category card: "10.10." in Finnish, "10 Oct" in English.
function shortDate(s) {
  const d = parsedDate(s);
  if (!d) return '—';
  return language === 'fi' ? `${d.getUTCDate()}.${d.getUTCMonth() + 1}.` : `${d.getUTCDate()} ${months[d.getUTCMonth()]}`;
}
// The index of the capture for the 8-week comparison: the capture nearest 8 weeks before the latest one, when it is within 3 days of that day
// and no gap lies between it and the latest capture. -1 when there is no such capture: then no change is shown and nothing is estimated.
const MIX_DAYS = 56, MIX_TOLERANCE_DAYS = 3;
function baseIndex(d) {
  const days = d.trend.days, target = dayNumber(days[days.length - 1].date) - MIX_DAYS;
  let best = -1;
  days.forEach((x, i) => {
    const off = Math.abs(dayNumber(x.date) - target);
    if (off <= MIX_TOLERANCE_DAYS && (best < 0 || off < Math.abs(dayNumber(days[best].date) - target))) best = i;
  });
  return best >= 0 && days[best].date >= d.trend.run.first ? best : -1;
}
function categoriesCard(d) {
  const t = copy[language], n = numberText, top = d.categories.slice(0, TOP_SERIES), rest = d.categories.slice(TOP_SERIES), days = d.trend.days;
  const base = baseIndex(d), from = base < 0 ? null : days[base].date, latest = days[days.length - 1].date;
  const c = card('rs-cat-title', t.rsCatTitle), list = el('ul', 'rs-cats');
  add(c, el('p', 'note rs-period', from ? t.rsCatLead(shortDate(from), shortDate(latest)) : t.rsCatLeadNone));
  top.forEach(cat => {
    const name = categoryName(cat.code), row = add(el('li', 'rs-cat'), el('div', 'rs-cat-name', name), el('p', 'rs-cat-now', t.rsCatNow(n(cat.now))));
    if (base < 0) { add(row, el('p', 'rs-cat-change rs-flat', t.rsCatNoBase)); add(list, row); return; }
    const old = cat.series[base], diff = cat.now - old, way = diff > 0 ? 'rs-up' : diff < 0 ? 'rs-down' : 'rs-flat';
    const delta = diff > 0 ? t.rsCatUp(n(diff)) : diff < 0 ? t.rsCatDown(n(-diff)) : t.rsCatSame;
    add(row, add(el('div', 'rs-cat-change'), el('span', `rs-cat-delta ${way}`, delta), el('span', 'rs-cat-old', `${shortDate(from)}: ${n(old)}`)));
    // The line of this row only: its own scale, the count on the first day at the left and on the latest day at the right, and a dot on the latest day.
    const mine = days.slice(base).map((x, k) => ({date: x.date, count: cat.series[base + k]}));
    const chart = lineChart(mine, d.trend.max_gap_days, {width: 600, height: 48, pad: 6, gap: 10, stroke: 2, cls: 'rs-line-svg', own: true});
    chart.setAttribute('role', 'img');
    chart.setAttribute('aria-label', t.rsCatSpark(name, dateText(from), dateText(latest), n(old), n(cat.now)));
    // The dot sits on the latest point: its height in the drawing (48 units) as a share of the height, its place at the right edge (6 of 600 units).
    const dot = el('span', 'rs-dot');
    dot.style.top = `${(Number(chart.getAttribute('data-end-y')) / 48 * 100).toFixed(2)}%`;
    add(row, add(el('div', 'rs-cat-line'), el('span', 'rs-end', n(old)), add(el('div', 'rs-cat-plot'), chart, dot), el('span', 'rs-end rs-end-last', n(cat.now))));
    add(list, row);
  });
  add(c, list);
  if (rest.length) add(c, el('p', 'note', t.rsCatOthers(rest.map(x => `${x.code} ${n(x.now)}`).join(', '))));
  const rows = days.map((x, i) => [dateText(x.date), n(x.count), ...top.map(cat => n(cat.series[i]))]);
  add(c, el('p', 'note rs-safety', `${t.rsCatSafety} ${t.rsCatAtc}`), tableFold(t.rsCatTable, tableOf([t.rsThDate, t.rsThAll, ...top.map(x => x.code)], rows)), archiveLine(d));
  return c;
}
function trendCard(d) {
  const t = copy[language], n = numberText, days = d.trend.days, last = days[days.length - 1];
  const c = card('rs-trend-title', t.rsTrendTitle);
  const chart = lineChart(days, d.trend.max_gap_days, {width: 400, height: 140, pad: 10, gap: 18, stroke: 1.5, cls: 'rs-line'});
  chart.setAttribute('role', 'img');
  chart.setAttribute('aria-label', t.rsTrendChart(dateText(d.archive.first), dateText(d.archive.last), n(days.length), n(last.count)));
  add(c, el('p', 'note', t.rsTrendLead(n(d.trend.max_gap_days))), add(el('div', 'rs-chart'), chart));
  d.trend.gaps.forEach(g => add(c, el('p', 'note rs-gap', t.rsGapNote(dateText(g.from), dateText(g.to), n(g.days)))));
  if (d.trend.run.days < REVIEW_BELOW_DAYS) add(c, el('p', 'rs-review', t.rsReview));
  add(c, tableFold(t.rsTrendTable, tableOf([t.rsThDate, t.rsThAll], days.map(x => [dateText(x.date), n(x.count)]))), archiveLine(d));
  return c;
}
function concentrationCard(d) {
  const t = copy[language], n = numberText, last = d.trend.days[d.trend.days.length - 1].count, co = d.companies, g = d.groups;
  const c = card('rs-con-title', t.rsConTitle), list = el('ol', 'rs-companies');
  co.top.forEach(r => add(list, add(el('li'), el('span', 'rs-co-name', r.company), el('span', 'rs-co-n', r.register_total === null ? t.rsConOnly(n(r.listed)) : t.rsConOf(n(r.listed), n(r.register_total))))));
  // The largest groups: at most ten, and never more than there are. With no group the sentence is left out.
  add(c, el('h3', null, t.rsConCompanies), list, el('p', null, t.rsConShare(n(co.top.length), n(co.top_packages), n(last), n(co.count))), el('p', 'note', t.rsConNote),
    el('h3', null, t.rsGroupsTitle), g.count > 0 ? el('p', null, t.rsGroupsText(n(g.in_groups), n(g.count), n(Math.min(g.count, TOP_GROUPS)), n(g.top_packages), n(g.single), n(g.no_group))) : null,
    g.unknown ? el('p', null, t.rsGroupsUnknown(n(g.unknown))) : null,
    el('p', 'note', t.rsNotListed), archiveLine(d));
  return c;
}
function render() {
  const t = copy[language], root = $('research');
  if (!ready || !root) return;
  root.replaceChildren();
  if (!data) { root.appendChild(el('p', 'state', t.rsUnavailable)); return; }
  add(root, categoriesCard(data), trendCard(data), concentrationCard(data));
}
function loadResearch() {
  fetchJson('r/summary.json').then(d => {
    // The same small file carries the source dates for the page chrome, but only a file that passes every check is used at all.
    data = validData(d) ? d : null;
    if (data) { try { renderChrome(d); } catch (_) {} }
    ready = true; render();
  }, () => { ready = true; render(); });
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'research') {
  start(render);
  loadResearch();
  markReady();
}
