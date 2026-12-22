// The stress test: take companies away and see which medicines have no pack left. All of it is counted here from the packs of stress.json
// (scripts/stress.py); only the worst cases come ready, because finding them, and proving them, takes the build some seconds.
// The page also loads map.js, for its picture (the place of the squares, the lines and the names) and its small helpers.
const SX_STEP = 850, SX_SHOWN = 6, SX_COMPANIES = 10, SX_NAMES = 3, SX_COUNTS = ['atc', 'group'];
const SX_TODAY = -1, SX_OPEN = -2;   // sxState: every pack is on the shortage list even today; the data does not settle it
let sx = null, sxReady = false, sxCount = 'atc', sxMaker = false, sxAway = new Set(), sxWorstOf = 0, sxChosen = -1, sxFound = null, sxGrid = null, sxPlaying = false, sxFlash = null, sxTimer = 0;

// ---- The file
const SX_STATES = ['on the shortage list', 'left', 'not settled'];   // of a pack
function validStress(d) {
  const place = (x, table) => mapCount(x) && x < table.length, bit = x => x === 0 || x === 1, sorted = (rows, at) => rows.every((r, i) => !i || rows[i - 1][at] <= r[at]);
  if (!d || typeof d !== 'object' || d.v !== 2 || typeof d.generated_at !== 'string' || !d.generated_at || !mapDate(d.snapshot_date) || !mapCount(d.unplaced)) return false;
  if (!mapTexts(d.companies) || new Set(d.companies).size !== d.companies.length || !mapTexts(d.names)) return false;
  if (!Array.isArray(d.atc) || !d.atc.length || !d.atc.every(a => Array.isArray(a) && a.length === 6 && a.slice(0, 4).every(x => typeof x === 'string') && a[0] && MAP_LETTERS.includes(a[0][0]) && a[1] && a[2] && bit(a[4]) && bit(a[5]))) return false;
  if (!Array.isArray(d.groups) || !d.groups.length || !d.groups.every(g => Array.isArray(g) && g.length === 6 && typeof g[0] === 'string' && g[0] && place(g[1], d.atc) && typeof g[2] === 'string' && typeof g[3] === 'string' && bit(g[4]) && bit(g[5])) || !sorted(d.groups, 1)) return false;
  const company = x => x === null || place(x, d.companies);
  if (!Array.isArray(d.packs) || !d.packs.length || !d.packs.every(p => Array.isArray(p) && p.length === 7 && /^\d{6}$/.test(p[0]) && place(p[1], d.atc) && (p[2] === null || place(p[2], d.groups)) &&
    company(p[3]) && company(p[4]) && (p[3] === null) === (p[4] === null) && place(p[5], SX_STATES) && place(p[6], d.names)) || !sorted(d.packs, 1)) return false;
  return !!d.worst && SX_COUNTS.every(count => Array.isArray(d.worst[count]) && d.worst[count].length === 2 && d.worst[count].every(list => Array.isArray(list) && list.length > 0 &&
    list.every((w, i) => Array.isArray(w) && w.length === 2 && mapCount(w[0]) && Array.isArray(w[1]) && w[1].length === i + 1 && new Set(w[1]).size === i + 1 && w[1].every(c => place(c, d.companies)))));
}
// The medicines of each way to count: the companies known to have a pack left today, by seller and by maker, the trade names, and `open`: a pack could be
// left that the data does not settle, or without a company. `rows` are in the order of the picture.
function readStress(d) {
  const sets = {};
  for (const count of SX_COUNTS) {
    const rows = (count === 'atc' ? d.atc.map((a, i) => ({atc: i, critical: a[4], open: a[5]})) : d.groups.map(g => ({atc: g[1], strength: g[2], form: g[3], critical: g[4], open: g[5]})))
      .map(r => ({...r, by: [new Set(), new Set()], names: new Set(), all: new Set()}));
    for (const p of d.packs) {
      const at = count === 'atc' ? p[1] : p[2];
      if (at === null) continue;
      rows[at].all.add(p[6]);
      if (p[5] === 1) { rows[at].names.add(p[6]); if (p[3] !== null) { rows[at].by[0].add(p[3]); rows[at].by[1].add(p[4]); } }
    }
    const letters = {};
    rows.forEach((r, i) => { r.by = r.by.map(x => [...x]); const k = d.atc[r.atc][0][0]; (letters[k] = letters[k] || []).push(i); });
    sets[count] = {rows, letters};
  }
  return {...d, sets};
}

// ---- The counting
const sxRows = () => sx.sets[sxCount].rows;
const sxOf = (row, maker = sxMaker) => row.by[maker ? 1 : 0];
const sxLeft = (row, away = sxAway) => sxOf(row).reduce((n, c) => n + (away.has(c) ? 0 : 1), 0);
const sxWorst = () => sx.worst[sxCount][sxMaker ? 1 : 0];
// 0: lost with these companies; SX_TODAY; SX_OPEN; else the number of companies that still have one. With three known companies it does not matter for the
// picture whether there are more.
function sxState(row, away) {
  const left = sxLeft(row, away);
  return row.open ? (left > 2 ? left : SX_OPEN) : sxOf(row).length ? left : SX_TODAY;
}
const sxNoneLeft = row => { const state = sxState(row); return state === 0 || state === SX_TODAY; };
function sxLost(away = sxAway, maker = sxMaker) {
  const out = [];
  sxRows().forEach((row, i) => { const by = sxOf(row, maker); if (!row.open && by.length && by.every(c => away.has(c))) out.push(i); });
  return out;
}
// How many medicines rest on each company alone, after the companies `away`.
function sxAlone(away = sxAway) {
  const alone = new Array(sx.companies.length).fill(0);
  for (const row of sxRows()) { const left = sxOf(row).filter(c => !away.has(c)); if (!row.open && left.length === 1) alone[left[0]]++; }
  return alone;
}
// The companies that have a pack left today; the others would change nothing.
function sxCompanies() {
  const found = new Set();
  for (const row of sxRows()) for (const c of sxOf(row)) found.add(c);
  return [...found];
}
// The mean number of medicines lost when k of the n companies are drawn by lot. It is exact: a medicine with m companies is lost in
// (k/n) x ((k-1)/(n-1)) x ... of the draws, m times.
function sxByLot(k, n) {
  let sum = 0;
  for (const row of sxRows()) {
    const by = sxOf(row);
    if (!by.length || row.open || by.length > k) continue;
    let share = 1;
    for (let i = 0; i < by.length; i++) share *= (k - i) / (n - i);
    sum += share;
  }
  return sum;
}

// ---- The words
const sxThing = n => copy[language]['sxThing_' + sxCount](n);
const sxMany = n => `${numberText(n)} ${sxThing(n)}`;
const sxSubstance = a => mapCap(sx.atc[a][language === 'fi' ? 1 : 2]);
const sxName = row => [sxSubstance(row.atc), row.strength].filter(Boolean).join(' ');
// Under ten, one decimal: the average of few is not nothing.
const sxMean = x => x > 0 && x < 9.95 ? new Intl.NumberFormat(language === 'fi' ? 'fi-FI' : 'en-GB', {minimumFractionDigits: 1, maximumFractionDigits: 1}).format(x) : numberText(Math.round(x));
const sxList = (names, most, more) => names.length > most + 1 ? more(names.slice(0, most).join(', '), numberText(names.length - most)) : names.join(', ');
const sxCompanyNames = list => list.map(c => sx.companies[c]).sort((a, b) => a.localeCompare(b));
function sxNameEl(tag, row) {
  const e = mapEl(tag, null, sxName(row));
  if (language !== 'fi' && sx.atc[row.atc][3]) e.setAttribute('lang', 'fi');   // no one English name: the register's Finnish name
  return e;
}
function drawSxCount() {
  const t = copy[language], rows = sxRows(), gone = sxLost().length, state = rows.map(r => sxState(r)), number = x => state.filter(y => y === x).length, one = number(1), k = sxAway.size, n = sxCompanies().length;
  $('sx-n').textContent = numberText(k ? gone : one);
  $('sx-when').textContent = k ? t.sxGone(sxThing(gone), numberText(k)) : t.sxBase(sxThing(one), numberText(rows.length), sxThing(rows.length));
  $('sx-last').textContent = t.sxOfAll(numberText(sxWorst().length), numberText(n));
  $('sx-k').value = String(Math.min(k, sxWorst().length));
  $('sx-k').setAttribute('aria-valuetext', k ? (sxWorstOf ? t.sxSliderWorst : t.sxSliderOwn)(numberText(k), numberText(gone), sxThing(gone)) : t.sxNobody);
  $('sx-canvas').setAttribute('aria-label', t.sxPicture(numberText(rows.length), sxThing(2), numberText(gone + number(SX_TODAY)), numberText(one), numberText(number(SX_OPEN))));
  $('sx-away').textContent = k ? t.sxAway(sxCompanyNames([...sxAway]).join(', ')) : '';
  // What each of them would take away alone: together they take more, when a medicine has packs from several of them and from no other company.
  const first = sxAlone(new Set()), alone = [...sxAway].reduce((sum, c) => sum + first[c], 0);
  $('sx-together').textContent = k > 1 && gone > alone ? t.sxTogether(numberText(alone), numberText(gone)) : '';
  const other = sxLost(sxAway, true).length;
  $('sx-imports').textContent = k && !sxMaker && other !== gone ? t.sxImports(numberText(other), sxThing(other)) : '';
  $('sx-clear').hidden = !k;
}
function drawSxHint() {
  const t = copy[language], row = sxRows()[sxChosen];
  if (!row) { $('sx-point').textContent = t.sxHint; return; }
  $('sx-point').textContent = sxSay(row);
}
// What is known of the packs of a medicine, without its name.
function sxTell(row) {
  const t = copy[language], names = sxCompanyNames(sxOf(row).filter(c => !sxAway.has(c))), left = names.length ? t.sxPoint(numberText(names.length), sxList(names, 6, t.sxPointMore)) : '';
  if (row.open) return left ? `${left} ${t.sxPointRest}` : t.sxPointOpen;
  return left || (sxOf(row).length ? t.sxPointGone : t.sxPointToday);
}
const sxSay = row => `${sxName(row)}: ${sxTell(row)}`;
function sxMedicineRow(row) {
  const t = copy[language], what = mapEl('div', 'rs-what'), title = sxNameEl('a', row), names = [...(row.names.size ? row.names : row.all)].map(i => sx.names[i]);
  title.setAttribute('href', 'map.html#' + sx.atc[row.atc][0]);
  what.appendChild(title);
  if (row.form) what.appendChild(mapEl('span', 'rs-meta', formText(row.form)));
  // The code tells two medicines of one substance apart (bisacodyl as tablets and as suppositories).
  what.appendChild(mapEl('span', 'rs-meta', [row.form ? '' : sx.atc[row.atc][0], sxList([...new Set(names)], SX_NAMES, t.sxMoreNames)].filter(Boolean).join(': ')));
  return mapEl('li', null, null, what);
}
function drawSxList() {
  const t = copy[language], rows = sxRows(), today = rows.filter(r => sxState(r) === SX_TODAY), open = rows.filter(r => r.open && !sxLeft(r)).length, k = sxAway.size, gone = k ? sxLost().map(i => rows[i]) : today, critical = gone.filter(r => r.critical);
  const part = (title, list) => list.length ? [mapEl('h3', null, title(numberText(list.length))), ...longList(list.map(sxMedicineRow), SX_SHOWN)] : [];
  fillMap('sx-list', mapEl('h2', null, k ? t.sxListGone : t.sxListToday),
    mapEl('p', null, k ? (gone.length ? t.sxListGoneNote(sxMany(gone.length)) : t.sxListNone) : t.sxListTodayNote(sxMany(gone.length))),
    k && today.length ? mapEl('p', 'note', t.sxListTodayToo(numberText(today.length))) : null, open ? mapEl('p', 'note', t.sxListOpen(numberText(open))) : null, mapEl('p', 'note', t.sxNotTreatment),
    ...part(t.sxEuList, critical), ...part(critical.length ? t.sxOthers : t.sxAllOfThem, gone.filter(r => !r.critical)));
}
function drawSxGroups() {
  const t = copy[language], {rows, letters} = sx.sets[sxCount], gone = list => list.filter(i => sxNoneLeft(rows[i])).length, one = list => list.filter(i => sxState(rows[i]) === 1).length, all = rows.map((_, i) => i);
  $('sx-groups-note').textContent = t.sxGroupsNote(sxMany(gone(all)), numberText(one(all)), numberText(rows.filter(r => sxState(r) === SX_OPEN).length));
  fillMap('sx-groups', ...Object.keys(letters).map(k => {
    const head = mapEl('th', null, t['group_' + k]);
    head.setAttribute('scope', 'row');
    return mapEl('tr', null, null, head, ...[gone(letters[k]), one(letters[k]), letters[k].length].map(n => mapEl('td', 'pg-n', numberText(n))));
  }));
}
function drawSxSecond() {
  const rows = sxRows().filter(r => !r.open && sxOf(r, false).length > 1), same = rows.filter(r => sxOf(r, true).length === 1);
  $('sx-second').textContent = copy[language].sxSecond(numberText(rows.length), sxThing(rows.length), numberText(same.length));
}
// The companies: those that are away when the list is drawn, then those that most medicines rest on today. The order stays when companies go and come
// back, so that no row moves under the finger. A company that is away stays in the list also when it has no pack in this way to count.
function drawSxCompanies() {
  const t = copy[language], first = sxAlone(new Set()), wanted = sxFound ? sxFound.companies : null;
  const list = [...new Set([...sxCompanies(), ...sxAway])].filter(c => !wanted || wanted.has(c)).sort((a, b) => sxAway.has(b) - sxAway.has(a) || first[b] - first[a] || sx.companies[a].localeCompare(sx.companies[b]));
  $('sx-companies-note').textContent = t.sxCompaniesNote(sxThing(2));
  $('sx-found').textContent = !sxFound ? '' : sxFound.text;
  fillMap('sx-companies', ...(list.length ? longList(list.map(c => {
    const box = mapEl('input'), label = mapEl('label', null, null, box, mapEl('span', null, sx.companies[c])), value = mapEl('span', 'rs-val');
    box.setAttribute('type', 'checkbox'); box.setAttribute('data-company', String(c));
    label.setAttribute('translate', 'no');
    box.addEventListener('change', () => { const away = new Set(sxAway); if (box.checked) away.add(c); else away.delete(c); stopStress(); setAway(away); });
    value.setAttribute('data-alone', String(c));
    return mapEl('li', null, null, label, value);
  }), SX_COMPANIES) : []));
  drawSxMedicines(); markSxCompanies();
}
// The medicines that the search found, in words: what a square tells to a pointer, for the keyboard and for a screen reader.
function drawSxMedicines() {
  const rows = sxRows(), list = sxFound ? [...sxFound.medicines] : [];
  fillMap('sx-medicines', ...(list.length ? longList(list.map(i => {
    const what = mapEl('div', 'rs-what'), button = sxNameEl('button', rows[i]), tell = mapEl('span', 'rs-meta');
    button.setAttribute('type', 'button'); button.setAttribute('class', 'mm-sub'); button.setAttribute('data-medicine', String(i)); tell.setAttribute('data-tell', String(i));
    button.addEventListener('click', () => { sxChosen = i === sxChosen ? -1 : i; markSxMedicines(); drawSxHint(); drawStress(); });
    what.appendChild(button);
    what.appendChild(mapEl('span', 'rs-meta', [rows[i].form ? formText(rows[i].form) : '', sx.atc[rows[i].atc][0]].filter(Boolean).join(', ')));
    what.appendChild(tell);
    return mapEl('li', null, null, what);
  }), SX_SHOWN) : []));
  markSxMedicines();
}
function markSxMedicines() {
  const rows = sxRows(), box = $('sx-medicines');
  for (const e of box.querySelectorAll('[data-medicine]')) e.setAttribute('aria-pressed', String(Number(e.getAttribute('data-medicine')) === sxChosen));
  for (const e of box.querySelectorAll('[data-tell]')) e.textContent = mapCap(sxTell(rows[Number(e.getAttribute('data-tell'))]));
}
function markSxCompanies() {
  const alone = sxAlone(), box = $('sx-companies');
  for (const e of box.querySelectorAll('[data-company]')) e.checked = sxAway.has(Number(e.getAttribute('data-company')));
  for (const e of box.querySelectorAll('[data-alone]')) { const c = Number(e.getAttribute('data-alone')); e.textContent = sxAway.has(c) ? copy[language].sxIsAway : numberText(alone[c]); }
}

// ---- The chart: the worst case and the average by lot, for 0 to 20 companies, and the visitor's own choice
function drawSxChart() {
  const t = copy[language], worst = sxWorst(), n = sxCompanies().length, last = worst.length, own = sxAway.size && !sxWorstOf && sxAway.size <= last ? sxAway.size : 0, k = Math.min(sxAway.size, last) || Math.min(10, last);
  const lot = Array.from({length: last + 1}, (_, i) => sxByLot(i, n)), most = [0, ...worst.map(w => w[0])], width = Math.max(260, Math.min(($('sx-chart').clientWidth || 400) - 1, 1200));
  $('sx-chart-text').textContent = t.sxChartText(numberText(k), numberText(n), sxThing(2), sxMean(lot[k]), numberText(most[k]));
  const left = 46, right = width - 8, top = 34, bottom = 256, step = [10, 20, 50, 100, 200, 500].find(s => most[last] / s <= 4) || 1000, hi = Math.ceil(most[last] / step) * step || step;
  const x = i => left + (right - left) * i / last, y = v => bottom - (bottom - top) * v / hi, at = (i, v) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`;
  let grid = '', marks = '';
  for (let v = 0; v <= hi; v += step) grid += `<path d="M${left} ${y(v).toFixed(1)}H${right}" stroke="#d3c8b0" fill="none"/><text x="0" y="${(y(v) + 5).toFixed(1)}" font-size="16" fill="#575042">${numberText(v)}</text>`;
  for (let i = 0; i <= last; i += last > 10 ? 5 : 1) grid += `<text x="${x(i).toFixed(1)}" y="${bottom + 26}" font-size="16" fill="#575042" text-anchor="${i === last ? 'end' : 'middle'}">${numberText(i)}</text>`;
  const point = (i, v, name, text) => `<g><circle cx="${x(i).toFixed(1)}" cy="${y(v).toFixed(1)}" r="11" fill="transparent"/><title>${esc(t.sxPointChart(numberText(i), name, text))}</title></g>`;
  for (let i = 1; i <= last; i++) marks += `<circle cx="${x(i).toFixed(1)}" cy="${y(most[i]).toFixed(1)}" r="${sxWorstOf === i ? 7 : 3.2}" fill="${sxWorstOf === i ? '#fbf7ee' : '#0c5159'}" stroke="#0c5159" stroke-width="${sxWorstOf === i ? 3 : 1}"/>${point(i, lot[i], t.sxLineChance, sxMean(lot[i]))}${point(i, most[i], t.sxLineWorst, numberText(most[i]))}`;
  // A label has a rim in the colour of the panel, so that a line behind it does not cross its letters.
  const name = (at, v, text, anchor, up) => `<text x="${at.toFixed(1)}" y="${(y(v) - up).toFixed(1)}" font-size="16" fill="#262119" stroke="#fbf7ee" stroke-width="5" paint-order="stroke" text-anchor="${anchor}">${esc(text)}</text>`;
  let mine = '';
  if (own) {
    const v = sxLost().length, text = `${t.sxLineOwn} ${numberText(v)}`, beside = x(own) + 14 + text.length * 8.5 <= right;
    mine = `<path d="M${x(own).toFixed(1)} ${(y(v) - 7).toFixed(1)}l7 7-7 7-7-7z" fill="#262119"/>${point(own, v, t.sxLineOwn, numberText(v))}${beside ? name(x(own) + 14, v, text, 'start', -5) : name(x(own), v, text, 'end', -26)}`;
  }
  $('sx-chart').innerHTML = `<svg viewBox="0 0 ${width} ${bottom + 58}" role="img" aria-label="${esc(t.sxChartLabel(sxThing(2), numberText(last), numberText(most[last]), sxMean(lot[last])))}">${grid}` +
    `<polyline points="${lot.map((v, i) => at(i, v)).join(' ')}" fill="none" stroke="#575042" stroke-width="2" stroke-dasharray="5 5"/><polyline points="${most.map((v, i) => at(i, v)).join(' ')}" fill="none" stroke="#0c5159" stroke-width="2.5"/>${marks}` +
    `${name(right, most[last], `${t.sxLineWorst} ${numberText(most[last])}`, 'end', 14)}${name(right, lot[last], `${t.sxLineChance} ${sxMean(lot[last])}`, 'end', 12)}${mine}<text x="${((left + right) / 2).toFixed(1)}" y="${bottom + 52}" font-size="16" fill="#575042" text-anchor="middle">${esc(t.sxAxis)}</text></svg>`;
  $('sx-table').innerHTML = `<table class="tr-table"><thead><tr><th scope="col">${esc(t.sxAxis)}</th><th scope="col" class="pg-n">${esc(t.sxLineWorst)}</th><th scope="col" class="pg-n">${esc(t.sxLineChance)}</th></tr></thead><tbody>${worst.map((w, i) => `<tr><th scope="row">${numberText(i + 1)}</th><td class="pg-n">${numberText(w[0])}</td><td class="pg-n">${sxMean(lot[i + 1])}</td></tr>`).join('')}</tbody></table>`;
}

// ---- The picture
function layoutStress() {
  const canvas = $('sx-canvas'), width = $('sx-map').clientWidth, pen = canvas.getContext && canvas.getContext('2d');
  if (!pen || !width) return;
  const {rows, letters} = sx.sets[sxCount], sizes = {};
  for (const k of Object.keys(letters)) {
    const all = numberText(letters[k].length);
    sizes[k] = mapNameLines(k).map(lines => ({width: Math.max(...lines.map(line => { pen.font = mapFont(line !== null); return pen.measureText(line === null ? copy[language].mmOf(all, all) : line).width; })), height: 19 * lines.length}));
  }
  sxGrid = mapLayout(letters, rows.length, width, width < 600 ? 1.35 : 0.46, sizes);
  const scale = Math.min(window.devicePixelRatio || 1, 3), height = sxGrid.lines * sxGrid.side;
  canvas.width = Math.round(width * scale); canvas.height = Math.round(height * scale);
  canvas.style.height = height + 'px';
  sxGrid.pen = pen; sxGrid.scale = scale;
  drawStress();
}
function drawStress() {
  if (!sxGrid || !sxGrid.pen) return;
  const {pen, scale, columns, lines, side, cell, pack, owner} = sxGrid, {rows, letters} = sx.sets[sxCount], style = getComputedStyle($('sx-map')), color = name => style.getPropertyValue(name).trim();
  const paper = color('--paper'), ink = color('--ink'), red = color('--red'), tones = [null, color('--sx-1'), color('--sx-2'), color('--sx-3')], gap = side > 12 ? 1.6 : 1, box = side - gap, rim = Math.max(1.5, side * 0.2);
  pen.setTransform(scale, 0, 0, scale, 0, 0);
  pen.globalAlpha = 1; pen.fillStyle = paper; pen.fillRect(0, 0, columns * side, lines * side);
  cell.forEach(([x, y], i) => {
    const state = sxState(rows[i]), l = x * side + gap / 2, t = y * side + gap / 2;
    pen.globalAlpha = sxFound && sxFound.medicines.size && !sxFound.medicines.has(i) ? 0.3 : 1;
    pen.fillStyle = state === SX_OPEN ? tones[3] : state < 1 ? red : tones[Math.min(state, 3)]; pen.fillRect(l, t, box, box);
    // Without a pack already today: an outlined square, so that the loss itself stands apart. Not known: a thin outline with a dot.
    const edge = state === SX_TODAY ? rim : state === SX_OPEN ? 1 : 0, dot = Math.max(2, box * 0.3);
    if (edge) { pen.fillStyle = paper; pen.fillRect(l + edge, t + edge, box - 2 * edge, box - 2 * edge); }
    if (state === SX_OPEN) { pen.fillStyle = tones[3]; pen.fillRect(l + (box - dot) / 2, t + (box - dot) / 2, dot, dot); }
  });
  pen.globalAlpha = 1;
  mapLines(sxGrid, (x, y) => owner[y * columns + x], 2, ink);
  mapNames(sxGrid, k => copy[language].mmOf(numberText(letters[k].filter(i => sxNoneLeft(rows[i])).length), numberText(letters[k].length)), ink, color('--muted'));
  if (sxChosen >= 0) mapOutline(sxGrid, [sxChosen], paper, color('--link'));
  // The medicines that have just lost their last pack show large for a moment while the companies go.
  if (sxFlash) {
    pen.fillStyle = red; pen.globalAlpha = 0.5 * sxFlash.left;
    const grow = Math.max(3, side * 0.45);
    for (const i of sxFlash.rows) { const [x, y] = cell[i]; pen.fillRect(x * side - grow, y * side - grow, side + 2 * grow, side + 2 * grow); }
    pen.globalAlpha = 1;
  }
}

// ---- What the visitor does
function drawStressAll() { drawSxCount(); drawSxHint(); markSxCompanies(); markSxMedicines(); drawSxList(); drawSxGroups(); drawSxChart(); drawStress(); }
// `worst` is the number of companies when the set is the worst case of that many, else 0.
function setAway(away, worst = 0, flash = false) {
  const before = flash ? new Set(sxLost()) : null;
  sxAway = away; sxWorstOf = worst;
  if (flash) sxFlash = {left: 1, rows: sxLost().filter(i => !before.has(i))};
  drawStressAll(); writeStress();
}
const setWorst = (k, flash) => setAway(new Set(k ? sxWorst()[k - 1][1] : []), k, flash);
// The state in the address, so that a view can be shared: #away=KRKA&away=SANDOZ&count=group&imports=maker, and #worst=5 for a worst case, which is that of
// the day it is opened. A company that the file does not have is left out.
function writeStress() {
  const q = new URLSearchParams();
  if (sxWorstOf) q.set('worst', String(sxWorstOf)); else sxCompanyNames([...sxAway]).forEach(name => q.append('away', name));
  if (sxCount !== 'atc') q.set('count', sxCount);
  if (sxMaker) q.set('imports', 'maker');
  const text = q.toString();
  try { history.replaceState(null, '', text ? '#' + text : location.pathname + location.search); } catch (_) {}
}
function readAddress() {
  const q = new URLSearchParams(location.hash.slice(1)), k = Number(q.get('worst'));
  sxCount = q.get('count') === 'group' ? 'group' : 'atc'; sxMaker = q.get('imports') === 'maker';
  sxWorstOf = Number.isInteger(k) && k > 0 && k <= sxWorst().length ? k : 0;
  sxAway = new Set(sxWorstOf ? sxWorst()[k - 1][1] : q.getAll('away').map(name => sx.companies.indexOf(name)).filter(c => c >= 0));
}
// Another way to count: a worst case stays a worst case of as many companies, or of the most that are proven, and a choice of companies stays that choice.
function changeCount() {
  sxChosen = -1; $('sx-q').value = ''; sxFound = null; sxFlash = null;
  if (sxWorstOf) { sxWorstOf = Math.min(sxWorstOf, sxWorst().length); sxAway = new Set(sxWorst()[sxWorstOf - 1][1]); }
  renderStress(); writeStress();
}
function searchStress(text) {
  const t = copy[language], words = fold(text).split(/\s+/).filter(Boolean);
  sxFound = null; sxChosen = -1;
  if (words.join('').length >= 2) {
    const has = hay => words.every(w => startsWord(hay, w)), rows = sxRows(), companies = new Set(sxCompanies().filter(c => has(fold(sx.companies[c])))), medicines = new Set();
    if (companies.size) sxFound = {companies, medicines, text: t.sxFoundCompanies(numberText(companies.size))};
    else {
      const holders = new Set();
      rows.forEach((r, i) => { if (has(fold([...sx.atc[r.atc].slice(0, 4), r.strength || '', ...[...r.all].map(n => sx.names[n])].join(' ')))) { medicines.add(i); sxOf(r).forEach(c => holders.add(c)); } });
      if (medicines.size === 1) sxChosen = [...medicines][0];
      sxFound = {companies: holders, medicines, text: !medicines.size ? t.sxFoundNone : medicines.size === 1 ? rows[sxChosen].open && !holders.size ? sxSay(rows[sxChosen]) : t.sxFoundMedicine(sxName(rows[sxChosen]), numberText(holders.size)) + (rows[sxChosen].open ? ' ' + t.sxPointRest : '') : t.sxFoundMedicines(numberText(medicines.size), numberText(holders.size))};
    }
  }
  drawSxCompanies(); drawSxHint(); drawStress();
}
function stopStress() { sxPlaying = false; sxFlash = null; clearTimeout(sxTimer); $('sx-play').textContent = copy[language].sxPlay; }
function playStress() {
  if (sxPlaying) { stopStress(); drawSxCompanies(); drawStress(); return; }
  sxPlaying = true; $('sx-play').textContent = copy[language].sxPause;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches, last = sxWorst().length;
  if (!sxWorstOf || sxWorstOf === last) setWorst(0);
  let since = performance.now(), before = since;
  const frame = now => {
    if (!sxPlaying) return;
    if (sxFlash) { sxFlash.left -= (now - before) / 500; if (sxFlash.left <= 0) sxFlash = null; }
    before = now;
    if (sxWorstOf === last) { if (!sxFlash) { stopStress(); drawSxCompanies(); drawStress(); return; } drawStress(); }
    else if (now - since >= SX_STEP) { since = now; setWorst(sxWorstOf + 1, !still); }
    else if (sxFlash) drawStress();
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}
function wireStress() {
  $('sx-play').addEventListener('click', playStress);
  $('sx-k').addEventListener('input', e => { stopStress(); setWorst(Number(e.target.value)); });
  $('sx-k').addEventListener('change', drawSxCompanies);
  $('sx-clear').addEventListener('click', () => { stopStress(); setAway(new Set()); });
  $('sx-q').addEventListener('input', e => searchStress(e.target.value));
  SX_COUNTS.forEach(count => $('sx-count-' + count).addEventListener('change', () => { stopStress(); sxCount = count; changeCount(); }));
  $('sx-maker').addEventListener('change', e => { stopStress(); sxMaker = e.target.checked; changeCount(); });
  const canvas = $('sx-canvas');
  canvas.addEventListener('click', e => { const i = packAt(e, sxGrid, canvas); if (i >= 0) { sxChosen = i === sxChosen ? -1 : i; markSxMedicines(); drawSxHint(); drawStress(); } });
  canvas.addEventListener('pointermove', e => { const i = e.pointerType === 'mouse' ? packAt(e, sxGrid, canvas) : -1; if (i < 0) drawSxHint(); else $('sx-point').textContent = sxSay(sxRows()[i]); });
  canvas.addEventListener('pointerleave', drawSxHint);
  let width = 0;
  addEventListener('resize', () => { const now = $('sx-map').clientWidth; if (now !== width) { width = now; layoutStress(); drawSxChart(); } });
  addEventListener('hashchange', () => { stopStress(); readAddress(); sxChosen = -1; sxFound = null; $('sx-q').value = ''; renderStress(); });
}
function renderStress() {
  if (!sxReady) return;
  $('loading').hidden = true;
  $('sx-none').hidden = !!sx; $('sx-app').hidden = !sx;
  if (!sx) return;
  const t = copy[language], register = sx.source_metadata && sx.source_metadata.register_date;
  $('sx-play').textContent = sxPlaying ? t.sxPause : t.sxPlay;
  $('sx-k').max = String(sxWorst().length); $('sx-first').textContent = t.sxNobody;
  SX_COUNTS.forEach(count => { $('sx-count-' + count).checked = count === sxCount; }); $('sx-maker').checked = sxMaker;
  $('sx-scope').textContent = t.sxScope(numberText(sx.packs.length), numberText(new Set(sx.packs.map(p => p[3]).filter(c => c !== null)).size), dateText(sx.snapshot_date), mapDate(register) ? dateText(register) : '');
  $('sx-unknown').textContent = t.sxUnknown(numberText(sxRows().filter(r => r.open).length), numberText(sx.unplaced));
  $('sx-source').textContent = `${t.rsSource} ${t.rsSourceKela} ${t.rsSourceChanged(dateText(sx.snapshot_date))}`;
  if (sxFound) { searchStress($('sx-q').value); } else drawSxCompanies();   // the line of the search is in the language of the page
  drawSxSecond(); drawSxCount(); drawSxHint(); drawSxList(); drawSxGroups(); drawSxChart(); layoutStress();
}
function loadStress() {
  fetchJson('stress.json').then(d => {
    if (validStress(d)) {
      sx = readStress(d); readAddress();
      try { renderChrome(d); } catch (_) {}
      wireStress();
    }
  }).catch(() => { sx = null; }).then(() => {
    sxReady = true; renderStress();
    if (sx && document.fonts && document.fonts.load) Promise.all([document.fonts.load(mapFont(true)), document.fonts.load(mapFont(false))]).then(layoutStress, () => {});
  });
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'stress') {
  start(renderStress);
  loadStress();
  markReady();
}
