// The medicine map: one square for each medicine pack of map.json (scripts/medicine_map.py), coloured by what the shortage list said on a saved day.
// The file is checked field by field; anything else shows the one neutral message. Everything that the picture shows is on the page in words too:
// the count, the groups, and the packs of a substance that is chosen on the map or found by its name.
const MAP_LETTERS = 'ABCDGHJLMNPRSV', MAP_STEP = 140, MAP_SHOWN = 5, MAP_MIN_PACKS = 8;
let map = null, mapReady = false, mapDay = 0, mapChosen = -1, mapFound = null, mapGrid = null, mapPlaying = false, mapFlash = null;

const mapCount = x => Number.isSafeInteger(x) && x >= 0;
const mapDate = x => typeof x === 'string' && parsedDate(x) !== null && parsedDate(x).toISOString().slice(0, 10) === x;
const mapTexts = (rows, n) => Array.isArray(rows) && rows.length > 0 && rows.every(r => n ? Array.isArray(r) && r.length === n && r.every(x => typeof x === 'string') : typeof r === 'string');
function validMap(d) {
  if (!d || typeof d !== 'object' || d.v !== 1 || typeof d.generated_at !== 'string' || !d.generated_at || !mapCount(d.unplaced)) return false;
  if (!Array.isArray(d.days) || d.days.length < 2 || !d.days.every((x, i) => mapDate(x) && (!i || x > d.days[i - 1])) || d.days[d.days.length - 1] !== d.snapshot_date) return false;
  if (!mapTexts(d.atc, 4) || !d.atc.every(a => MAP_LETTERS.includes(a[0][0]) && a[0] && a[1] && a[2]) || !mapTexts(d.names) || !mapTexts(d.strengths) || !mapTexts(d.labels, 2)) return false;
  if (!Array.isArray(d.packs) || !d.packs.length) return false;
  const place = (x, table) => mapCount(x) && x < table.length;
  let last = 0;
  return d.packs.every(p => {
    if (!Array.isArray(p) || p.length !== 6 || !/^\d{6}$/.test(p[0]) || !place(p[1], d.atc) || p[1] < last || !place(p[2], d.names) || !place(p[3], d.strengths) || !place(p[4], d.labels)) return false;
    last = p[1];
    const s = p[5];
    if (!Array.isArray(s) || s.length % 3) return false;
    for (let i = 0; i < s.length; i += 3) if (!mapCount(s[i]) || !mapCount(s[i + 1]) || s[i] >= s[i + 1] || s[i + 1] > d.days.length || (i && s[i] < s[i - 2]) || ![1, 2].includes(s[i + 2])) return false;
    return true;
  });
}
// The status of each pack on each day (0 not on the list, 1 started, 2 not started yet), and the packs of each substance and letter.
function readMap(d) {
  const packs = d.packs, days = d.days.length, status = packs.map(p => {
    const row = new Uint8Array(days);
    for (let i = 0; i < p[5].length; i += 3) row.fill(p[5][i + 2], p[5][i], p[5][i + 1]);
    return row;
  });
  const members = d.atc.map(() => []), letters = {};
  packs.forEach((p, i) => { members[p[1]].push(i); const letter = d.atc[p[1]][0][0]; (letters[letter] = letters[letter] || []).push(i); });
  return {...d, status, members, letters};
}
const mapListed = (list, day = mapDay) => list.reduce((n, i) => n + (map.status[i][day] > 0), 0);
const mapCap = s => s.charAt(0).toLocaleUpperCase() + s.slice(1);
const mapSubstance = a => mapCap(map.atc[a][language === 'fi' ? 1 : 2]);
const mapPackName = i => nameWithStrength({name: map.names[map.packs[i][2]], strength: map.strengths[map.packs[i][3]], pack_label: {en: mapPackLabel(i), fi: mapPackLabel(i)}});
const mapPackLabel = i => { const [en, fi] = map.labels[map.packs[i][4]]; return packText({pack_label: {en, fi}}); };

// ---- Where the squares are. A generalised Hilbert curve visits every cell of the picture, and packs that follow each other in the file are
// neighbours on it, so that a substance, and a group of substances, is one connected area.
function mapCurve(w, h) {
  const out = [], sign = Math.sign, half = x => Math.floor(x / 2);
  (function go(x, y, ax, ay, bx, by) {
    const wide = Math.abs(ax + ay), high = Math.abs(bx + by), dax = sign(ax), day = sign(ay), dbx = sign(bx), dby = sign(by);
    if (high === 1) { for (let i = 0; i < wide; i++) { out.push([x, y]); x += dax; y += day; } return; }
    if (wide === 1) { for (let i = 0; i < high; i++) { out.push([x, y]); x += dbx; y += dby; } return; }
    let ax2 = half(ax), ay2 = half(ay), bx2 = half(bx), by2 = half(by);
    if (2 * wide > 3 * high) {
      if (Math.abs(ax2 + ay2) % 2 && wide > 2) { ax2 += dax; ay2 += day; }
      go(x, y, ax2, ay2, bx, by);
      go(x + ax2, y + ay2, ax - ax2, ay - ay2, bx, by);
    } else {
      if (Math.abs(bx2 + by2) % 2 && high > 2) { bx2 += dbx; by2 += dby; }
      go(x, y, bx2, by2, ax2, ay2);
      go(x + bx2, y + by2, ax, ay, bx - bx2, by - by2);
      go(x + (ax - dax) + (bx2 - dbx), y + (ay - day) + (by2 - dby), -bx2, -by2, -(ax - ax2), -(ay - ay2));
    }
  })(0, 0, ...(w >= h ? [w, 0, 0, h] : [0, h, w, 0]));
  return out;
}
// The free rectangle of w x h cells nearest to the middle of an area of cells, or null.
function mapRoom(cells, w, h, columns) {
  const has = new Set(cells.map(([x, y]) => y * columns + x));
  let mx = 0, my = 0;
  for (const [x, y] of cells) { mx += x; my += y; }
  mx = mx / cells.length - (w - 1) / 2; my = my / cells.length - (h - 1) / 2;
  const byMiddle = cells.map(([x, y]) => [(x - mx) ** 2 + (y - my) ** 2, x, y]).sort((a, b) => a[0] - b[0]);
  for (const [, x, y] of byMiddle) {
    if (x + w > columns) continue;
    let free = true;
    for (let v = 0; v < h && free; v++) for (let u = 0; u < w; u++) if (!has.has((y + v) * columns + x + u)) { free = false; break; }
    if (free) return [x, y];
  }
  return null;
}
// The whole picture for a width: the cell of each pack, and for each letter the room of its name. The name has cells of its own, inside the area of
// its letter, so that it never covers a pack. `sizes` gives the names from the longest to the shortest form, in pixels.
function mapLayout(letters, total, width, ratio, sizes) {
  const keys = Object.keys(letters), wanted = {};
  keys.forEach(k => { wanted[k] = 0; });
  let all = total;
  for (;;) {
    let columns = Math.round(Math.sqrt(all / ratio)); columns += columns % 2;
    let lines = Math.ceil(all / columns); lines += lines % 2;
    const side = width / columns, room = k => { const s = sizes[k][wanted[k]]; return s ? [Math.ceil((s.width + 6) / side), Math.ceil((s.height + 4) / side)] : [0, 0]; };
    // Smaller squares leave a name more of them to take: the picture grows until there are cells for every pack and every name.
    const need = keys.reduce((n, k) => n + room(k)[0] * room(k)[1], total);
    if (need > columns * lines) { all = Math.max(need, all + columns); continue; }
    const curve = mapCurve(columns, lines), cell = [], owner = new Array(columns * lines).fill(''), names = {};
    let at = 0, failed = false;
    for (const k of keys) {
      const [w, h] = room(k), area = curve.slice(at, at + letters[k].length + w * h), free = w ? mapRoom(area, w, h, columns) : null;
      if (w && !free) { wanted[k]++; failed = true; break; }   // try the shorter form of this name, and in the end none
      if (free) names[k] = {x: free[0], y: free[1], w, h, form: wanted[k]};
      let next = 0;
      for (const [x, y] of area) {
        owner[y * columns + x] = k;
        if (free && x >= free[0] && x < free[0] + w && y >= free[1] && y < free[1] + h) continue;
        cell[letters[k][next++]] = [x, y];
      }
      at += area.length;
    }
    if (failed) { all = total; continue; }
    const pack = new Int32Array(columns * lines).fill(-1);
    cell.forEach(([x, y], i) => { pack[y * columns + x] = i; });
    // Lines at the end that no pack reached are not drawn.
    while (lines > 1 && !owner.slice((lines - 1) * columns, lines * columns).some(Boolean)) lines--;
    return {columns, lines, side, cell, pack, owner, names};
  }
}

// ---- Drawing
const mapNameLines = k => {
  const lines = copy[language]['mmShort_' + k].split('|');
  return [[...lines, null], lines, [lines[0].replace(/,$/, '')]];   // null stands for the numbers of the day
};
const mapGroupNumbers = k => copy[language].mmOf(numberText(mapListed(map.letters[k])), numberText(map.letters[k].length));
const mapFont = bold => `${bold ? 700 : 500} 16px Figtree, system-ui, sans-serif`;
function layoutMap() {
  const canvas = $('mm-canvas'), width = $('mm-map').clientWidth, pen = canvas.getContext && canvas.getContext('2d');
  if (!pen || !width) return;
  const sizes = {};
  for (const k of Object.keys(map.letters)) {
    sizes[k] = mapNameLines(k).map(lines => {
      const wide = lines.map(line => { pen.font = mapFont(line !== null); return pen.measureText(line === null ? copy[language].mmOf(numberText(map.letters[k].length), numberText(map.letters[k].length)) : line).width; });
      return {width: Math.max(...wide), height: 19 * lines.length};
    });
  }
  mapGrid = mapLayout(map.letters, map.packs.length, width, width < 600 ? 1.55 : 0.56, sizes);
  const scale = Math.min(window.devicePixelRatio || 1, 3), height = mapGrid.lines * mapGrid.side;
  canvas.width = Math.round(width * scale); canvas.height = Math.round(height * scale);
  canvas.style.height = height + 'px';
  mapGrid.pen = pen; mapGrid.scale = scale;
  drawMap();
}
// A line where two neighbours differ. `key` names what a cell belongs to, null for nothing.
function mapLines({pen, columns, lines, side}, key, width, stroke) {
  pen.strokeStyle = stroke; pen.lineWidth = width; pen.beginPath();
  for (let y = 0; y < lines; y++) for (let x = 0; x < columns; x++) {
    const here = key(x, y);
    if (x + 1 < columns) { const next = key(x + 1, y); if (here !== next && here !== null && next !== null) { pen.moveTo((x + 1) * side, y * side); pen.lineTo((x + 1) * side, (y + 1) * side); } }
    if (y + 1 < lines) { const next = key(x, y + 1); if (here !== next && here !== null && next !== null) { pen.moveTo(x * side, (y + 1) * side); pen.lineTo((x + 1) * side, (y + 1) * side); } }
  }
  pen.stroke();
}
// The names of the main groups, each in its own room. `numbers` gives the line under a name.
function mapNames({pen, side, names}, numbers, ink, muted) {
  for (const k of Object.keys(names)) {
    const room = names[k], text = mapNameLines(k)[room.form], middle = (room.x + room.w / 2) * side, top = (room.y + room.h / 2) * side - 19 * (text.length - 1) / 2;
    pen.textAlign = 'center'; pen.textBaseline = 'middle';
    text.forEach((line, i) => { pen.font = mapFont(line !== null); pen.fillStyle = line === null ? muted : ink; pen.fillText(line === null ? numbers(k) : line, middle, top + 19 * i); });
  }
}
// The outline of some squares, on a light rim so that it shows on every colour.
function mapOutline({pen, side, cell}, list, paper, accent) {
  const inside = new Set(list.map(i => cell[i].join())), same = (x, y) => inside.has([x, y].join());
  for (const [width, stroke] of [[5, paper], [3, accent]]) {
    pen.strokeStyle = stroke; pen.lineWidth = width; pen.beginPath();
    for (const i of list) {
      const [x, y] = cell[i], l = x * side, t = y * side, r = l + side, b = t + side;
      if (!same(x - 1, y)) { pen.moveTo(l, t); pen.lineTo(l, b); }
      if (!same(x + 1, y)) { pen.moveTo(r, t); pen.lineTo(r, b); }
      if (!same(x, y - 1)) { pen.moveTo(l, t); pen.lineTo(r, t); }
      if (!same(x, y + 1)) { pen.moveTo(l, b); pen.lineTo(r, b); }
    }
    pen.stroke();
  }
}
function drawMap() {
  if (!mapGrid || !mapGrid.pen) return;
  const {pen, scale, columns, lines, side, cell, pack, owner} = mapGrid, style = getComputedStyle($('mm-map')), color = name => style.getPropertyValue(name).trim();
  const paper = color('--paper'), ink = color('--ink'), red = color('--red'), soon = color('--soon-mark'), tones = [color('--mm-a'), color('--mm-b')];
  const gap = side > 5 ? 0.8 : 0.5, box = side - gap, rim = Math.max(1, side * 0.24);
  pen.setTransform(scale, 0, 0, scale, 0, 0);
  pen.globalAlpha = 1; pen.fillStyle = paper; pen.fillRect(0, 0, columns * side, lines * side);
  cell.forEach(([x, y], i) => {
    const state = map.status[i][mapDay], tone = tones[MAP_LETTERS.indexOf(map.atc[map.packs[i][1]][0][0]) % 2], left = x * side + gap / 2, top = y * side + gap / 2;
    pen.globalAlpha = mapFound && !mapFound.has(i) ? 0.3 : 1;
    pen.fillStyle = state === 1 ? red : state === 2 ? soon : tone; pen.fillRect(left, top, box, box);
    // Reported as upcoming: an outlined square, so that colour is not the only sign.
    if (state === 2) { pen.fillStyle = paper; pen.fillRect(left + rim, top + rim, box - 2 * rim, box - 2 * rim); }
  });
  pen.globalAlpha = 1;
  // Thin lines between related groups of substances (ATC level 3), strong ones between the main groups.
  const code = (x, y) => { const i = pack[y * columns + x]; return i < 0 ? null : map.atc[map.packs[i][1]][0]; };
  mapLines(mapGrid, (x, y) => { const c = code(x, y); return c && c.slice(0, 4); }, 0.8, 'rgba(38,33,25,.28)');
  mapLines(mapGrid, (x, y) => owner[y * columns + x], 2, ink);
  mapNames(mapGrid, mapGroupNumbers, ink, color('--muted'));
  if (mapChosen >= 0) mapOutline(mapGrid, map.members[mapChosen], paper, color('--link'));
  // Packs that have just come on the list show large for a moment while the days run.
  if (mapFlash) {
    pen.fillStyle = red; pen.globalAlpha = 0.55 * mapFlash.left;
    const grow = Math.max(3, side * 0.7);
    for (const i of mapFlash.packs) { const [x, y] = cell[i]; pen.fillRect(x * side - grow, y * side - grow, side + 2 * grow, side + 2 * grow); }
    pen.globalAlpha = 1;
  }
}
function packAt(event, grid = mapGrid, canvas = $('mm-canvas')) {
  if (!grid) return -1;
  const frame = canvas.getBoundingClientRect(), side = frame.width / grid.columns, x = Math.floor((event.clientX - frame.left) / side), y = Math.floor((event.clientY - frame.top) / side);
  return x >= 0 && y >= 0 && x < grid.columns && y < grid.lines ? grid.pack[y * grid.columns + x] : -1;
}

// ---- The words
function mapEl(tag, cls, text, ...kids) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== null && text !== undefined) e.textContent = text;
  kids.forEach(k => { if (k) e.appendChild(k); });
  return e;
}
function fillMap(id, ...kids) { const e = $(id); e.replaceChildren(); kids.forEach(k => { if (k) e.appendChild(k); }); }
// The name of a substance. Without one English name the register's Finnish name is shown, and marked as Finnish.
function substanceEl(tag, a) {
  const e = mapEl(tag, null, mapSubstance(a));
  if (language !== 'fi' && map.atc[a][3]) e.setAttribute('lang', 'fi');
  return e;
}
function substanceRow(a) {
  const t = copy[language], members = map.members[a], button = substanceEl('button', a);
  button.setAttribute('type', 'button'); button.className = 'mm-sub';
  button.addEventListener('click', () => chooseSubstance(a, true));
  return mapEl('li', null, null, button, mapEl('span', 'rs-val', t.mmOf(numberText(mapListed(members)), numberText(members.length))));
}
function packRow(i) {
  const t = copy[language], state = map.status[i][mapDay], name = mapPackName(i), label = mapPackLabel(i), what = mapEl('div', 'rs-what');
  // The site has a page for each package that has been on the list.
  const title = mapEl(map.packs[i][5].length ? 'a' : 'span', 'mm-pack', name);
  if (map.packs[i][5].length) title.setAttribute('href', `medicine.html?vnr=${map.packs[i][0]}`);
  what.appendChild(title);
  if (label) what.appendChild(mapEl('span', 'rs-meta', label));
  return mapEl('li', null, null, what, state ? mapEl('span', state === 1 ? 'st short' : 'st soon', state === 1 ? t.statusNow : t.statusSoon) : mapEl('span', 'rs-val', t.mmNotOn));
}
function longList(rows, shown = MAP_SHOWN) {
  const list = mapEl('ul', 'rs-rows', null, ...rows.slice(0, shown)), rest = rows.slice(shown);
  if (!rest.length) return [list];
  return [list, mapEl('details', 'rs-more', null, mapEl('summary', null, copy[language].rsShowAll(numberText(rows.length))), mapEl('ul', 'rs-rows', null, ...rest))];
}
function drawCount() {
  const t = copy[language], all = map.packs.map((_, i) => i), date = dateText(map.days[mapDay]), n = mapListed(all), later = all.reduce((k, i) => k + (map.status[i][mapDay] === 2), 0);
  $('mm-n').textContent = numberText(n);
  $('mm-when').textContent = t.mmWhen(date, numberText(later));
  $('mm-day').setAttribute('aria-valuetext', `${date}, ${t.mmListed(numberText(n))}`);
  $('mm-canvas').setAttribute('aria-label', t.mmPicture(numberText(all.length), numberText(n), date));
}
function drawPanel() {
  const t = copy[language], date = dateText(map.days[mapDay]);
  if (mapChosen >= 0) {
    const members = map.members[mapChosen], rank = i => map.status[i][mapDay] || 3, clear = mapEl('button', 'btn-quiet', t.mmClear);
    clear.setAttribute('type', 'button');
    clear.addEventListener('click', () => { $('mm-q').value = ''; mapFound = null; chooseSubstance(-1, true); drawFound(); });
    fillMap('mm-panel', substanceEl('h2', mapChosen), mapEl('p', null, t.mmOnDay(numberText(mapListed(members)), numberText(members.length), date)), mapEl('p', 'note', t.mmNotSame),
      ...longList([...members].sort((a, b) => rank(a) - rank(b) || a - b).map(packRow)), clear);
    return;
  }
  const dense = map.members.map((members, a) => [a, mapListed(members), members.length]).filter(x => x[2] >= MAP_MIN_PACKS && x[1]).sort((a, b) => b[1] / b[2] - a[1] / a[2] || b[1] - a[1]).slice(0, MAP_SHOWN);
  fillMap('mm-panel', mapEl('h2', null, t.mmDense), mapEl('p', 'note', t.mmDenseNote(MAP_MIN_PACKS, date)), mapEl('ul', 'rs-rows', null, ...dense.map(x => substanceRow(x[0]))));
}
function drawGroups() {
  $('mm-groups-when').textContent = copy[language].mmGroupsNote(dateText(map.days[mapDay]));
  fillMap('mm-groups', ...Object.keys(map.letters).map(k => {
    const cells = [mapEl('th', null, copy[language]['group_' + k]), mapEl('td', 'pg-n', numberText(mapListed(map.letters[k]))), mapEl('td', 'pg-n', numberText(map.letters[k].length))];
    cells[0].setAttribute('scope', 'row');
    return mapEl('tr', null, null, ...cells);
  }));
}
function drawFound() {
  const t = copy[language], box = $('mm-found'), status = $('mm-found-text');
  box.replaceChildren();
  if (!mapFound) { status.textContent = ''; return; }
  const found = new Map();
  for (const i of mapFound) found.set(map.packs[i][1], (found.get(map.packs[i][1]) || 0) + 1);
  const substances = [...found.keys()].sort((a, b) => found.get(b) - found.get(a) || a - b);   // most packs first
  status.textContent = mapFound.size ? t.mmFound(numberText(mapFound.size), substances.length) : t.mmFoundNone;
  if (substances.length > 1) longList(substances.map(substanceRow)).forEach(e => box.appendChild(e));
}
// The line under the picture: what is chosen, so that a tap has its answer where the finger is, else what a tap does.
function drawHint() {
  const t = copy[language], members = map.members[mapChosen];
  $('mm-point').textContent = members ? t.mmChosen(mapSubstance(mapChosen), numberText(mapListed(members)), numberText(members.length)) : t.mmHint;
}
function drawDay() { drawHint(); drawCount(); drawPanel(); drawGroups(); drawMap(); }
function drawStatic() {
  const t = copy[language], last = map.days.length - 1;
  $('mm-first').textContent = dateText(map.days[0]); $('mm-last').textContent = dateText(map.days[last]);
  $('mm-play').textContent = mapPlaying ? t.mmPause : t.mmPlay;
  $('mm-scope').textContent = t.mmScope(numberText(map.packs.length));
  $('mm-days').textContent = t.mmDays(numberText(map.days.length), dateText(map.days[0]), dateText(map.days[last]));
  $('mm-left-out').textContent = map.unplaced ? t.mmLeftOut(numberText(map.unplaced)) : '';
  $('mm-source').textContent = `${t.rsSource} ${t.rsSourceChanged(dateText(map.snapshot_date))}`;
}

// ---- What the visitor does
function setDay(day, flash) {
  const before = mapDay;
  mapDay = day; $('mm-day').value = String(day);
  if (flash) mapFlash = {left: 1, packs: map.packs.map((_, i) => i).filter(i => map.status[i][day] === 1 && !map.status[i][before])};
  drawDay();
}
// The substance in the address (#N05AH04), so that a view can be shared: -1 for none.
const mapFromAddress = () => { const code = location.hash.slice(1).toUpperCase(); return map.atc.findIndex(a => a[0] === code); };
function chooseSubstance(a, write) {
  mapChosen = a;
  if (write) { try { history.replaceState(null, '', a < 0 ? location.pathname + location.search : '#' + map.atc[a][0]); } catch (_) {} }
  drawHint(); drawPanel(); drawMap();
}
function searchMap(text) {
  const words = fold(text).split(/\s+/).filter(Boolean), typed = words.join(' ');
  mapFound = null;
  if (typed.length >= 2) {
    // Every word starts a word of the substance (English or Finnish) or of the trade name; a package number is matched whole.
    const substance = map.atc.map(a => fold(a.join(' ')));
    mapFound = new Set();
    map.packs.forEach((p, i) => { const hay = `${substance[p[1]]} ${fold(map.names[p[2]])}`; if (p[0] === typed || words.every(w => startsWord(hay, w))) mapFound.add(i); });
  }
  const substances = mapFound ? new Set([...mapFound].map(i => map.packs[i][1])) : new Set();
  chooseSubstance(substances.size === 1 ? [...substances][0] : -1, true);
  if (mapFound && !mapFound.size) { drawFound(); mapFound = null; drawMap(); } else drawFound();
}
function stopMap() { mapPlaying = false; mapFlash = null; $('mm-play').textContent = copy[language].mmPlay; }
function playMap() {
  if (mapPlaying) { stopMap(); drawMap(); return; }
  mapPlaying = true; $('mm-play').textContent = copy[language].mmPause;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (mapDay === map.days.length - 1) setDay(0);
  // A step lasts as long as the time between the two saved lists, so that a gap in the archive does not look like a sudden change.
  const wait = () => Math.min(900, MAP_STEP * (Date.parse(map.days[mapDay + 1]) - Date.parse(map.days[mapDay])) / 86400000);
  let since = performance.now(), before = since;
  const frame = now => {
    if (!mapPlaying) return;
    if (mapFlash) { mapFlash.left -= (now - before) / 450; if (mapFlash.left <= 0) mapFlash = null; }
    before = now;
    if (mapDay === map.days.length - 1) { if (!mapFlash) { stopMap(); drawMap(); return; } drawMap(); }
    else if (now - since >= wait()) { since = now; setDay(mapDay + 1, !still); }
    else if (mapFlash) drawMap();
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}
function wireMap() {
  $('mm-day').addEventListener('input', e => { stopMap(); setDay(Number(e.target.value)); });
  $('mm-play').addEventListener('click', playMap);
  $('mm-q').addEventListener('input', e => searchMap(e.target.value));
  $('mm-canvas').addEventListener('click', e => { const i = packAt(e); if (i >= 0) { $('mm-q').value = ''; mapFound = null; drawFound(); chooseSubstance(map.packs[i][1] === mapChosen ? -1 : map.packs[i][1], true); } });
  $('mm-canvas').addEventListener('pointermove', e => {
    const i = e.pointerType === 'mouse' ? packAt(e) : -1;
    if (i < 0) { drawHint(); return; }
    const t = copy[language], state = map.status[i][mapDay];
    $('mm-point').textContent = `${[mapPackName(i), mapPackLabel(i)].filter(Boolean).join(', ')}: ${state === 1 ? t.statusNow : state === 2 ? t.statusSoon : t.mmNotOn}`;
  });
  $('mm-canvas').addEventListener('pointerleave', drawHint);
  let width = 0;
  addEventListener('resize', () => { const now = $('mm-map').clientWidth; if (now !== width) { width = now; layoutMap(); } });
  addEventListener('hashchange', () => { mapFound = null; $('mm-q').value = ''; drawFound(); chooseSubstance(mapFromAddress(), false); });
}
function renderMap() {
  if (!mapReady) return;
  $('loading').hidden = true;
  $('mm-none').hidden = !!map; $('mm-app').hidden = !map;
  if (!map) return;
  drawStatic(); drawFound(); drawHint(); drawCount(); drawPanel(); drawGroups(); layoutMap();
}
function loadMap() {
  fetchJson('map.json').then(d => {
    if (validMap(d)) {
      map = readMap(d); mapDay = map.days.length - 1; mapChosen = mapFromAddress();
      $('mm-day').max = String(mapDay); $('mm-day').value = String(mapDay);
      try { renderChrome(d); } catch (_) {}
      wireMap();
    }
  }).catch(() => { map = null; }).then(() => {
    mapReady = true; renderMap();
    // The names are measured in the site's own font.
    if (map && document.fonts && document.fonts.load) Promise.all([document.fonts.load(mapFont(true)), document.fonts.load(mapFont(false))]).then(layoutMap, () => {});
  });
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'map') {
  start(renderMap);
  loadMap();
  markReady();
}
