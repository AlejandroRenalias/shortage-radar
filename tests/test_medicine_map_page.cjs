// The medicine map (site/map.js): the checks of the file, the place of the squares, and the words.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const plain = x => JSON.parse(JSON.stringify(x));
const nb = s => s.replace(/[\u00a0\u202f]/g, ' ').replace(/\s+/g, ' ').trim();

class Node {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.own = ''; this.className = ''; this.hidden = false; this.on = {}; this.value = ''; this.clientWidth = 0; this.style = {}; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  addEventListener(name, f) { this.on[name] = f; }
  appendChild(n) { this.kids.push(n); return n; }
  replaceChildren() { this.kids = []; this.own = ''; }
  set textContent(v) { this.kids = []; this.own = String(v); }
  get textContent() { return this.own + this.kids.map(k => k.textContent).join(' '); }
  all() { return this.kids.flatMap(k => [k, ...k.all()]); }
  find(tag) { return this.all().filter(n => n.tag === tag); }
}
const sample = () => ({
  v: 1, archive_start: '2024-11-18', snapshot_date: '2026-12-21', source_metadata: {}, generated_at: 'x', last_checked: null,
  days: ['2026-12-01', '2026-12-05', '2026-12-21'],
  atc: [['A02BC01', 'omepratsoli', 'Omeprazole', ''], ['N04BA02', 'levodopa ja estäjä', 'levodopa ja estäjä', 'Carbidopa Levodopa'], ['N05AH04', 'ketiapiini', 'Quetiapine', '']],
  names: ['Losec', 'Kardopal', 'Ketipinor', 'Seroquel'], strengths: ['20 mg', '', '25 mg'], labels: [['28 capsules', '28 kapselia'], ['', ''], ['100 tablets', '100 tablettia']],
  packs: [['000001', 0, 0, 0, 0, []], ['000002', 1, 1, 1, 1, [0, 1, 1]], ['000003', 2, 2, 2, 2, [0, 2, 1, 2, 3, 2]], ['000004', 2, 3, 2, 2, [1, 3, 1]], ['000005', 2, 3, 2, 2, []]],
  unplaced: 4,
});
async function open(file, lang = 'en', hash = '') {
  const nodes = {}, get = id => nodes[id] || (nodes[id] = new Node('div'));
  get('mm-app').hidden = true; get('mm-none').hidden = true;
  const env = vm.createContext({Intl, Date, URLSearchParams, location: {hash, pathname: '/map.html', search: ''}, addEventListener() {}, performance: {now: () => 0}, matchMedia: () => ({matches: true}),
    frames: [], requestAnimationFrame: f => env.frames.push(f), moves: [], history: {replaceState: (a, b, to) => env.moves.push(to)},
    fetch: () => file === 'reject' ? Promise.reject(Error('network')) : Promise.resolve({ok: file !== 'missing', json: () => Promise.resolve(file)}),
    document: {createElement: t => new Node(t), getElementById: get, documentElement: {dataset: {}}}});
  vm.runInContext(['i18n.js', 'lib.js', 'map.js'].map(read).join('\n'), env);
  vm.runInContext(`language = '${lang}'; renderChrome = () => {}; loadMap()`, env);
  await new Promise(r => setTimeout(r, 5));
  const text = id => nb(get(id).textContent);
  return {env, get, text, run: code => vm.runInContext(code, env)};
}

test('the map says the count, the day and the groups in both languages', async () => {
  for (const [lang, when, groups] of [['en', 'packs on the list on 21 Dec 2026. 1 of them start later.', /Nervous system medicines 2 4/], ['fi', 'pakkausta listalla 21.12.2026. Niistä 1 alkaa myöhemmin.', /Hermoston lääkkeet 2 4/]]) {
    const p = await open(sample(), lang);
    assert.equal(p.get('mm-app').hidden, false); assert.equal(p.get('mm-none').hidden, true); assert.equal(p.get('loading').hidden, true);
    assert.equal(p.text('mm-n'), '2'); assert.equal(p.text('mm-when'), when); assert.match(p.text('mm-groups'), groups);
    assert.match(p.get('mm-canvas').attrs['aria-label'], /5.*2.*(21 Dec 2026|21\.12\.2026)/);
  }
});

test('another day changes every number, and the slider says the day', async () => {
  const p = await open(sample());
  p.get('mm-day').on.input({target: {value: '0'}});
  assert.equal(p.text('mm-when'), 'packs on the list on 1 Dec 2026. 0 of them start later.');
  assert.equal(p.get('mm-day').attrs['aria-valuetext'], '1 Dec 2026, 2 packs on the list');
  p.get('mm-day').on.input({target: {value: '1'}});
  assert.match(p.text('mm-groups-when'), /5 Dec 2026/); assert.match(p.text('mm-groups'), /Nervous system medicines 2 4/);
});

test('a chosen substance lists its packs: those on the list first, with links only to packs that have a page', async () => {
  const p = await open(sample(), 'en', '#n05ah04'), panel = p.get('mm-panel');
  assert.match(p.text('mm-panel'), /^Quetiapine 2 of 3 packs on the list on 21 Dec 2026\. The same active substance does not mean that packs are interchangeable\./);
  assert.match(p.text('mm-point'), /^Quetiapine: 2 of 3 packs on the list/);
  assert.deepEqual(panel.find('a').map(a => a.attrs.href), ['medicine.html?vnr=000004', 'medicine.html?vnr=000003']);
  assert.deepEqual(panel.find('li').map(l => nb(l.textContent)), ['Seroquel 25 mg 100 tablets Reported shortage', 'Ketipinor 25 mg 100 tablets Reported as upcoming', 'Seroquel 25 mg 100 tablets Not on the list']);
  assert.doesNotMatch(p.text('mm-panel'), /available/);
  panel.find('button')[0].on.click();
  assert.deepEqual(plain(p.env.moves), ['/map.html']); assert.equal(p.run('mapChosen'), -1);
});

test('the search finds by the start of a word in either language, by trade name and by number', async () => {
  const p = await open(sample()), search = text => { p.get('mm-q').on.input({target: {value: text}}); return [p.run('mapChosen'), p.text('mm-found-text')]; };
  assert.deepEqual(search('quetia'), [2, 'Packs found: 3.']); assert.deepEqual(search('KETIAPIINI'), [2, 'Packs found: 3.']);
  assert.deepEqual(search('seroquel'), [2, 'Packs found: 2.']); assert.deepEqual(search('000002'), [1, 'Packs found: 1.']);
  assert.deepEqual(search('carbi'), [1, 'Packs found: 1.']); assert.deepEqual(search('prazole'), [-1, 'Nothing on the map has that name.']);
  assert.deepEqual(search('k'), [-1, '']); assert.deepEqual(search(''), [-1, '']);
  assert.deepEqual(search('ke lo'), [-1, 'Nothing on the map has that name.']);
  // Two substances: they are named, and none is chosen for the visitor.
  p.run("map.names[0] = 'Ketolosec'");
  assert.deepEqual(search('ket'), [-1, 'Packs found: 4. Active substances: 2. Choose one.']);
  assert.deepEqual(p.get('mm-found').find('button').map(b => b.textContent), ['Quetiapine', 'Omeprazole']);
});

test('a substance without an English name shows the Finnish one, marked as Finnish', async () => {
  const name = async lang => (await open(sample(), lang, '#N04BA02')).get('mm-panel').find('h2')[0];
  const en = await name('en'), fi = await name('fi');
  assert.equal(en.textContent, 'Levodopa ja estäjä'); assert.equal(en.attrs.lang, 'fi'); assert.equal(fi.attrs.lang, undefined);
});

test('play starts from the first day, runs to the last one and stops', async () => {
  const p = await open(sample());
  p.get('mm-play').on.click();
  assert.equal(p.run('mapDay'), 0); assert.equal(p.text('mm-play'), 'Pause');
  for (let now = 0; p.env.frames.length && now < 10000; now += 100) p.env.frames.shift()(now);
  assert.equal(p.run('mapDay'), 2); assert.equal(p.text('mm-play'), 'Play'); assert.equal(p.env.frames.length, 0);
  p.get('mm-play').on.click(); p.get('mm-day').on.input({target: {value: '1'}});
  assert.equal(p.text('mm-play'), 'Play'); p.env.frames.shift()(9999); assert.equal(p.run('mapDay'), 1);
});

test('a file that is missing or not as expected shows one message and no number', async () => {
  const change = f => { const d = sample(); f(d); return d; };
  const bad = {v: d => { d.v = 2; }, day: d => { d.days[1] = '2026-13-01'; }, order: d => { d.days.reverse(); }, last: d => { d.snapshot_date = '2026-12-22'; }, atc: d => { d.atc[0] = ['A02BC01', '', 'x', '']; },
    vet: d => { d.atc[2][0] = 'QN05AH04'; }, number: d => { d.packs[0][0] = '12'; }, place: d => { d.packs[0][2] = 9; }, unsorted: d => { d.packs[0][1] = 2; }, span: d => { d.packs[2][5] = [0, 4, 1]; },
    overlap: d => { d.packs[2][5] = [0, 2, 1, 1, 3, 2]; }, state: d => { d.packs[2][5] = [0, 1, 3]; }, half: d => { d.packs[2][5] = [0, 1]; }, none: d => { d.packs = []; }, left: d => { delete d.unplaced; }, label: d => { d.labels[0] = ['x']; }};
  for (const [name, file] of [['reject', 'reject'], ['missing', 'missing'], ['null', null], ...Object.entries(bad).map(([k, f]) => [k, change(f)])]) {
    const p = await open(file);
    assert.deepEqual([p.get('mm-app').hidden, p.get('mm-none').hidden, p.get('loading').hidden, p.text('mm-n')], [true, false, true, ''], name);
  }
});

test('every pack has a cell of its own, a letter is one connected area, and a name never covers a pack', async () => {
  const p = await open(sample());
  const counts = {A: 739, B: 792, C: 1082, D: 244, G: 489, H: 226, J: 702, L: 1261, M: 390, N: 2022, P: 40, R: 489, S: 202, V: 256};
  for (const [width, ratio] of [[1100, 0.56], [720, 0.56], [358, 1.55], [328, 1.55]]) {
    const letters = {}; let total = 0;
    for (const [k, n] of Object.entries(counts)) { letters[k] = Array.from({length: n}, () => total++); }
    const sizes = Object.fromEntries(Object.keys(counts).map(k => [k, [{width: 120, height: 57}, {width: 100, height: 38}, {width: 70, height: 19}]]));
    p.env.args = {letters, total, width, ratio, sizes};
    const g = plain(p.run('(() => { const g = mapLayout(args.letters, args.total, args.width, args.ratio, args.sizes); return {...g, pack: [...g.pack]}; })()'));
    assert.equal(g.cell.length, total); assert.equal(new Set(g.cell.map(c => c.join())).size, total);
    assert.ok(g.cell.every(([x, y]) => x >= 0 && y >= 0 && x < g.columns && y < g.lines)); assert.ok(Math.abs(g.columns * g.side - width) < 1e-6);
    assert.ok(Object.keys(g.names).length >= 8, String(width));
    for (const [k, r] of Object.entries(g.names)) {
      assert.ok(r.w * g.side >= sizes[k][r.form].width && r.h * g.side >= sizes[k][r.form].height);
      for (let y = r.y; y < r.y + r.h; y++) for (let x = r.x; x < r.x + r.w; x++) { assert.equal(g.pack[y * g.columns + x], -1); assert.equal(g.owner[y * g.columns + x], k); }
    }
    for (const k of Object.keys(counts)) {
      const mine = new Set(g.owner.flatMap((o, i) => o === k ? [i] : [])), queue = [[...mine][0]], seen = new Set(queue);
      while (queue.length) { const i = queue.pop(), x = i % g.columns; for (const j of [x ? i - 1 : -1, x + 1 < g.columns ? i + 1 : -1, i - g.columns, i + g.columns]) if (mine.has(j) && !seen.has(j)) { seen.add(j); queue.push(j); } }
      assert.equal(seen.size, mine.size, `${k} at ${width}`);
    }
  }
});
