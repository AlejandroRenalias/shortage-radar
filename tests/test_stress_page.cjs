// The stress test (site/stress.js): the checks of the file, the counting (also against the worst cases that the build proved), and the words.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const plain = x => JSON.parse(JSON.stringify(x));
const nb = s => s.replace(/[\u00a0\u202f]/g, ' ').replace(/\s+/g, ' ').trim();

class Node {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.kids = []; this.own = ''; this.className = ''; this.hidden = false; this.on = {}; this.value = ''; this.clientWidth = 0; this.style = {}; this.innerHTML = ''; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  addEventListener(name, f) { this.on[name] = f; }
  appendChild(n) { this.kids.push(n); return n; }
  replaceChildren() { this.kids = []; this.own = ''; }
  set textContent(v) { this.kids = []; this.own = String(v); }
  get textContent() { return this.own + this.kids.map(k => k.textContent).join(' '); }
  all() { return this.kids.flatMap(k => [k, ...k.all()]); }
  find(tag) { return this.all().filter(n => n.tag === tag); }
  querySelectorAll(what) { const name = what.slice(1, -1); return this.all().filter(n => name in n.attrs); }
}
// Omeprazole: A alone (critical). Levodopa: B and C. Quetiapine: B, and the importer D with the product of B. Warfarin: no pack left today.
// Sertraline is open: C, and a pack without a company.
const sample = () => ({
  v: 2, archive_start: '2024-11-18', snapshot_date: '2026-12-22', source_metadata: {}, generated_at: 'x', last_checked: null, kanta: {version: '2026.025', valid_from: '2026-12-15', valid_to: '2026-12-31'},
  companies: ['A Oy', 'B Oy', 'C Oy', 'D Oy'],
  atc: [['A02BC01', 'omepratsoli', 'Omeprazole', '', 1, 0], ['B01AA03', 'varfariini', 'Warfarin', '', 0, 0], ['N04BA02', 'levodopa ja estäjä', 'levodopa ja estäjä', 'Carbidopa Levodopa', 0, 0], ['N05AH04', 'ketiapiini', 'Quetiapine', '', 0, 0], ['N06AB06', 'sertraliini', 'Sertraline', '', 0, 1]],
  groups: [['0100', 0, '20 mg', 'enterokapseli, kova', 1, 0], ['0200', 3, '25 mg', 'tabletti', 0, 0]],
  names: ['Losec', 'Marevan', 'Kardopal', 'Seroquel', 'Zoloft'],
  packs: [['000001', 0, 0, 0, 0, 1, 0], ['000002', 1, null, 0, 0, 0, 1], ['000003', 2, null, 1, 1, 1, 2], ['000004', 2, null, 2, 2, 1, 2], ['000005', 3, 1, 1, 1, 1, 3], ['000006', 3, 1, 3, 1, 1, 3], ['000007', 4, null, 2, 2, 1, 4], ['000008', 4, null, null, null, 1, 4]],
  unplaced: 1,
  worst: {atc: [[[1, [0]], [1, [0, 1]], [2, [0, 1, 2]], [3, [0, 1, 2, 3]]], [[1, [0]], [2, [0, 1]], [3, [0, 1, 2]]]], group: [[[1, [0]], [1, [0, 1]], [2, [0, 1, 3]]], [[1, [0]], [2, [0, 1]]]]},
});
async function open(file, lang = 'en', hash = '') {
  const nodes = {}, get = id => nodes[id] || (nodes[id] = new Node('div'));
  get('sx-app').hidden = true; get('sx-none').hidden = true;
  const env = vm.createContext({Intl, Date, URLSearchParams, location: {hash, pathname: '/stress.html', search: ''}, addEventListener() {}, performance: {now: () => 0}, matchMedia: () => ({matches: true}), clearTimeout() {},
    frames: [], requestAnimationFrame: f => env.frames.push(f), moves: [], history: {replaceState: (a, b, to) => env.moves.push(to)},
    fetch: () => file === 'reject' ? Promise.reject(Error('network')) : Promise.resolve({ok: file !== 'missing', json: () => Promise.resolve(file)}),
    document: {createElement: t => new Node(t), getElementById: get, documentElement: {dataset: {}}}});
  vm.runInContext(['i18n.js', 'lib.js', 'map.js', 'stress.js'].map(read).join('\n'), env);
  vm.runInContext(`language = '${lang}'; renderChrome = () => {}; loadStress()`, env);
  await new Promise(r => setTimeout(r, 5));
  const text = id => nb(get(id).textContent), run = code => vm.runInContext(code, env);
  const tick = (name, on = true) => { const box = get('sx-companies').find('li').find(l => nb(l.textContent).startsWith(name)).find('input')[0]; box.checked = on; box.on.change(); };
  return {env, get, text, run, tick, rows: id => get(id).find('li').map(l => nb(l.textContent))};
}

test('the first view tells how many medicines rest on one company, in both languages', async () => {
  for (const [lang, when, scale] of [['en', 'of 5 medicines rest on one company alone.', '4 of 4 companies'], ['fi', 'lääke on vain yhden yrityksen varassa. Kaikkiaan niitä on 5.', '4/4 yritystä']]) {
    const p = await open(sample(), lang);
    assert.deepEqual([p.get('sx-app').hidden, p.get('sx-none').hidden, p.get('loading').hidden], [false, true, true]);
    assert.equal(p.text('sx-n'), '1'); assert.equal(p.text('sx-when'), when); assert.equal(p.text('sx-last'), scale);
    assert.equal(p.text('sx-away'), ''); assert.equal(p.get('sx-clear').hidden, true);
  }
});

test('a company that is ticked goes away, and one that comes back changes everything back', async () => {
  const p = await open(sample());
  assert.deepEqual(p.rows('sx-companies'), ['A Oy 1', 'B Oy 0', 'C Oy 0', 'D Oy 0']);
  p.tick('B Oy');
  assert.equal(p.text('sx-n'), '0'); assert.deepEqual(p.rows('sx-companies'), ['A Oy 1', 'B Oy Taken away', 'C Oy 1', 'D Oy 1']);
  assert.match(p.text('sx-list'), /Nothing would be left without a pack\./);
  p.tick('C Oy');
  assert.equal(p.text('sx-n'), '1'); assert.equal(p.text('sx-when'), 'medicine would have no pack left without these 2 companies.');
  assert.equal(p.text('sx-away'), 'Taken away: B Oy, C Oy.');
  assert.deepEqual(p.rows('sx-list'), ['Levodopa ja estäjä N04BA02: Kardopal']);
  assert.equal(p.get('sx-list').find('a')[0].attrs.href, 'map.html#N04BA02'); assert.equal(p.get('sx-list').find('a')[0].attrs.lang, 'fi');
  assert.match(p.text('sx-list'), /No pack left does not mean that there is no treatment\./);
  assert.equal(p.env.moves.at(-1), '#away=B+Oy&away=C+Oy');
  p.get('sx-clear').on.click();
  assert.equal(p.text('sx-n'), '1'); assert.equal(p.text('sx-away'), ''); assert.equal(p.env.moves.at(-1), '/stress.html');
  assert.deepEqual(p.rows('sx-companies'), ['A Oy 1', 'B Oy 0', 'C Oy 0', 'D Oy 0']);
});

test('a medicine with no pack left today is told apart, and a pack without a company always stays', async () => {
  const p = await open(sample());
  assert.match(p.text('sx-list'), /^No pack left even today 1 medicine\. No pack left does not mean/); assert.deepEqual(p.rows('sx-list'), ['Warfarin B01AA03: Marevan']);
  ['A Oy', 'B Oy', 'C Oy', 'D Oy'].forEach(name => p.tick(name));
  assert.equal(p.text('sx-n'), '3'); assert.match(p.text('sx-list'), /^What would be lost 3 medicines\. EU critical medicines first: 1\. No pack left even today: 1\. Not known: 1\. /);
  assert.deepEqual(p.rows('sx-list').map(r => r.split(' ')[0]), ['Omeprazole', 'Levodopa', 'Quetiapine']);
  // The table counts both: those lost and those without a pack today.
  assert.match(p.text('sx-groups-note'), /^4 medicines with no pack left, 0 on one company\. Not known: 1\.$/);
});

test('a medicine that the data does not settle is not lost, not on one company and not on the shortage list', async () => {
  // Quetiapine as in a register a few days older than the list: flagged short there, and not on the list. Omeprazole: a pack without a number.
  const file = sample(); file.packs[4][5] = file.packs[5][5] = 2; file.atc[3][5] = 1; file.atc[0][5] = 1; file.groups[0][5] = 1;
  for (const [lang, quetiapine, omeprazole, none, listed] of [
    ['en', 'Quetiapine: not known. The data does not tell whether a pack is left, or from which company.', 'Omeprazole: packs left from 1 company: A Oy. The data about its other packs is not complete.', /Nothing would be left without a pack\. No pack left even today: 1\. Not known: 2\./, /shortage list/],
    ['fi', 'Ketiapiini: ei tiedossa. Tiedot eivät kerro, onko pakkausta jäljellä tai miltä yritykseltä.', 'Omepratsoli: pakkauksia on jäljellä yhdeltä yritykseltä: A Oy. Sen muiden pakkausten tiedot ovat puutteelliset.', /Mikään ei jäisi ilman pakkausta\. Jo tänään ilman pakkausta: 1\. Ei tiedossa: 2\./, /häiriölista/]]) {
    const p = await open(file, lang), search = text => { p.get('sx-q').on.input({target: {value: text}}); return p.text('sx-point'); };
    assert.equal(search('seroquel'), quetiapine); assert.equal(p.text('sx-found'), quetiapine); assert.doesNotMatch(p.text('sx-point'), listed); assert.equal(search('losec'), omeprazole); search('');
    assert.equal(p.text('sx-n'), '0'); assert.deepEqual(plain(p.run('sxRows().map(r => sxState(r))')), [-2, -1, 2, -2, -2]);
    assert.deepEqual(p.rows('sx-companies').map(r => r.split(' ').at(-1)), ['0', '0', '0']);   // D has no pack that is known to be left
    p.tick('A Oy');
    assert.equal(p.text('sx-n'), '0'); assert.match(p.text('sx-list'), none); assert.doesNotMatch(p.rows('sx-list').join(), /Omep/);
    assert.match(p.text('sx-groups-note'), lang === 'en' ? /Not known: 3\.$/ : /Ei tiedossa: 3\.$/);
  }
  // Three known companies are three or more, whatever else there is.
  const many = sample(); many.atc[4][5] = 1; many.packs.splice(6, 1, ['000007', 4, null, 0, 0, 1, 4], ['000017', 4, null, 1, 1, 1, 4], ['000027', 4, null, 2, 2, 1, 4]);
  const p = await open(many); assert.equal(p.run('sxState(sxRows()[4])'), 3); p.tick('A Oy'); assert.equal(p.run('sxState(sxRows()[4])'), -2);
});

test('counting by group or by the maker of the product changes the numbers, and a worst case stays one of as many companies', async () => {
  const p = await open(sample());
  p.tick('B Oy'); assert.equal(p.text('sx-n'), '0');
  p.get('sx-maker').on.change({target: {checked: true}});
  assert.equal(p.text('sx-n'), '1'); assert.deepEqual(p.rows('sx-list'), ['Quetiapine N05AH04: Seroquel']);
  assert.deepEqual(p.rows('sx-companies'), ['B Oy Taken away', 'A Oy 1', 'C Oy 1']);
  p.get('sx-k').on.input({target: {value: '2'}});
  assert.equal(p.text('sx-n'), '2'); assert.equal(p.env.moves.at(-1), '#worst=2&imports=maker'); assert.equal(p.get('sx-k').attrs['aria-valuetext'], 'Worst case with 2 companies: 2 medicines with no pack left');
  p.get('sx-count-group').on.change(); p.get('sx-maker').on.change({target: {checked: false}});
  assert.equal(p.env.moves.at(-1), '#worst=2&count=group'); assert.equal(p.text('sx-n'), '1'); assert.equal(p.text('sx-when'), 'group of interchangeable packs would have no pack left without these 2 companies.');
  assert.deepEqual(p.rows('sx-list'), ['Omeprazole 20 mg Gastro-resistant capsule Losec']);
  assert.match(p.text('sx-second'), /^Of the 1 group of interchangeable packs with packs from two or more companies, 1 have only the product of one company/);
});

test('the address opens the same view, and what it does not know is left out', async () => {
  const view = async hash => { const p = await open(sample(), 'en', hash); return [plain(p.run('[...sxAway]')).sort(), p.run('sxWorstOf'), p.run('sxCount'), p.run('sxMaker')]; };
  assert.deepEqual(await view('#away=B+Oy&away=C+Oy'), [[1, 2], 0, 'atc', false]);
  assert.deepEqual(await view('#worst=2&count=group&imports=maker'), [[0, 1], 2, 'group', true]);
  // A company without a pack in this way to count is still in the list, and can come back.
  const p = await open(sample(), 'en', '#count=group&away=C+Oy');
  assert.deepEqual(p.rows('sx-companies'), ['C Oy Taken away', 'A Oy 1', 'B Oy 0', 'D Oy 0']); p.tick('C Oy', false); assert.equal(p.text('sx-away'), '');
  assert.deepEqual(await view('#away=Nobody&worst=99&count=x'), [[], 0, 'atc', false]);
  assert.deepEqual(await view('#worst=-1&away=D%20Oy'), [[3], 0, 'atc', false]);
});

test('the folds: the way to count is open when the address changes it, and the chart is drawn again when its fold opens', async () => {
  for (const [hash, open_] of [['', undefined], ['#away=B+Oy', undefined], ['#count=group', true], ['#imports=maker', true]]) assert.equal((await open(sample(), 'en', hash)).get('sx-settings').open, open_, hash);
  const p = await open(sample()); assert.match(p.get('sx-chart').innerHTML, /viewBox="0 0 399 /);
  p.get('sx-chart').clientWidth = 343; p.get('sx-chart-fold').on.toggle(); assert.match(p.get('sx-chart').innerHTML, /viewBox="0 0 342 /);
});

test('many companies that are away are named in one short line', async () => {
  const file = sample(); file.companies.push('E Oy', 'F Oy'); file.packs.splice(1, 0, ['000011', 0, 0, 4, 4, 1, 0], ['000012', 0, 0, 5, 5, 1, 0]);
  const p = await open(file); ['A Oy', 'B Oy', 'C Oy', 'D Oy'].forEach(name => p.tick(name)); assert.equal(p.text('sx-away'), 'Taken away: A Oy, B Oy, C Oy, D Oy.');
  p.tick('E Oy'); assert.equal(p.text('sx-away'), 'Taken away: A Oy, B Oy, C Oy and 2 more.');
});

test('a proof that ends early shortens every way to show the worst case', async () => {
  const p = await open(sample(), 'en', '#worst=4');
  p.get('sx-count-group').on.change();
  assert.deepEqual([p.run('sxWorstOf'), plain(p.run('[...sxAway].sort()')), p.get('sx-k').value, p.get('sx-k').max, p.env.moves.at(-1)], [3, [0, 1, 3], '3', '3', '#worst=3&count=group']);
  p.get('sx-play').on.click();   // at the last one: from the start
  for (let now = 0; p.env.frames.length && now < 20000; now += 100) p.env.frames.shift()(now);
  assert.equal(p.run('sxWorstOf'), 3);
});

test('what a square tells is also in a list of buttons, and follows the companies that are away', async () => {
  const p = await open(sample()), find = text => p.get('sx-q').on.input({target: {value: text}});
  assert.deepEqual(p.rows('sx-medicines'), []);
  find('se'); assert.deepEqual(p.rows('sx-medicines'), ['Quetiapine N05AH04 Packs left from 2 companies: B Oy, D Oy.', 'Sertraline N06AB06 Packs left from 1 company: C Oy. The data about its other packs is not complete.']);
  const [first, second] = p.get('sx-medicines').find('button');
  assert.deepEqual([first.attrs['aria-pressed'], first.attrs.type], ['false', 'button']);
  first.on.click(); assert.deepEqual([first.attrs['aria-pressed'], second.attrs['aria-pressed'], p.run('sxChosen')], ['true', 'false', 3]); assert.match(p.text('sx-point'), /^Quetiapine: packs left from 2/);
  p.tick('B Oy'); assert.equal(p.get('sx-medicines').find('button')[0], first); assert.match(p.rows('sx-medicines')[0], /Packs left from 1 company: D Oy\.$/);
  p.tick('D Oy'); assert.match(p.rows('sx-medicines')[0], /No pack left\.$/);
  first.on.click(); assert.equal(first.attrs['aria-pressed'], 'false'); find(''); assert.deepEqual(p.rows('sx-medicines'), []);
});

test('the search finds a company, or a medicine by any of its names, and says which companies have it', async () => {
  const p = await open(sample()), search = text => { p.get('sx-q').on.input({target: {value: text}}); return [p.text('sx-found'), p.rows('sx-companies').map(r => r.slice(0, 4))]; };
  assert.deepEqual(search('d oy'), ['Companies found: 1.', ['D Oy']]);
  for (const text of ['quetia', 'KETIAPIINI', 'seroq', 'n05ah04']) assert.deepEqual(search(text), ['Quetiapine: packs left from 2 companies: B Oy, D Oy.', ['B Oy', 'D Oy']], text);
  assert.deepEqual(p.rows('sx-medicines'), []);   // one medicine is told in the line of the search alone
  assert.equal(p.text('sx-point'), 'Quetiapine: packs left from 2 companies: B Oy, D Oy.');
  assert.deepEqual(search('carbidopa'), ['Levodopa ja estäjä: packs left from 2 companies: B Oy, C Oy.', ['B Oy', 'C Oy']]);
  assert.deepEqual(search('warfarin'), ['Warfarin: every pack on the market is on the shortage list today.', []]); assert.equal(p.text('sx-point'), 'Warfarin: every pack on the market is on the shortage list today.');
  assert.equal(search('zoloft')[0], 'Sertraline: packs left from 1 company: C Oy. The data about its other packs is not complete.');
  p.tick('C Oy'); assert.equal(p.text('sx-found'), 'Sertraline: not known. The data does not tell whether a pack is left, or from which company.'); p.tick('C Oy', false);
  assert.deepEqual(search('se'), ['Medicines found: 2. Companies known to have packs of them left today: 3.', ['B Oy', 'C Oy', 'D Oy']]);
  assert.deepEqual(search('prazole'), ['No company or medicine here has that name.', []]);
  assert.equal(p.text('sx-companies-note'), '');   // nothing to tick
  assert.equal(search('')[0], ''); assert.equal(p.rows('sx-companies').length, 4); assert.match(p.text('sx-companies-note'), /^Tick a company/);
});

test('the average by lot is the mean of every possible draw', async () => {
  const p = await open(sample()), n = 4;
  for (const maker of [false, true]) for (const count of ['atc', 'group']) {
    p.run(`sxCount = '${count}'; sxMaker = ${maker}`);
    for (let k = 0; k <= n; k++) {
      const draws = Array.from({length: 2 ** n}, (_, bits) => [0, 1, 2, 3].filter(i => bits >> i & 1)).filter(d => d.length === k);
      const mean = draws.reduce((sum, d) => sum + p.run(`sxLost(new Set([${d}])).length`), 0) / draws.length;
      assert.ok(Math.abs(p.run(`sxByLot(${k}, ${n})`) - mean) < 1e-9, `${count} ${maker} ${k}`);
    }
  }
});

test('play takes the companies away one by one, and stops at the last or when the visitor does something', async () => {
  const p = await open(sample());
  p.get('sx-play').on.click();
  assert.equal(p.text('sx-play'), 'Pause'); assert.equal(p.run('sxWorstOf'), 0);
  const seen = [];
  for (let now = 0; p.env.frames.length && now < 20000; now += 100) { p.env.frames.shift()(now); if (seen.at(-1) !== p.text('sx-n')) seen.push(p.text('sx-n')); }
  assert.equal(p.run('sxWorstOf'), 4); assert.deepEqual(seen, ['1', '2', '3']); assert.equal(p.text('sx-play'), 'Play the worst case'); assert.equal(p.env.frames.length, 0);
  p.get('sx-play').on.click(); p.tick('D Oy');
  assert.equal(p.text('sx-play'), 'Play the worst case'); p.env.frames.shift()(9999); assert.equal(p.env.frames.length, 0); assert.deepEqual(plain(p.run('[...sxAway]')), [3]);
});

test('the chart has the same numbers as its table, and the words of a choice', async () => {
  const p = await open(sample());
  assert.match(nb(p.text('sx-chart-text')), /^If 4 of the 4 companies were picked by lot, 3\.0 medicines would have no pack left on average\. In the worst case it is 3\.$/);
  const cells = [...p.get('sx-table').innerHTML.matchAll(/<td class="pg-n">([^<]*)<\/td>/g)].map(m => m[1]);
  assert.deepEqual(cells.filter((_, i) => i % 2 === 0), ['1', '1', '2', '3']);
  assert.doesNotMatch(p.get('sx-chart').innerHTML, /Your choice/);
  p.tick('B Oy'); assert.match(p.get('sx-chart').innerHTML, /Your choice 0/); assert.doesNotMatch(p.get('sx-chart').innerHTML, /NaN|undefined/);
});

test('a file that is missing or not as expected shows one message and no number', async () => {
  const change = f => { const d = sample(); f(d); return d; };
  const bad = {v: d => { d.v = 1; }, open: d => { d.atc[4].pop(); }, opened: d => { d.groups[0][5] = 2; }, state: d => { d.packs[0][5] = 3; }, day: d => { d.snapshot_date = '2026-13-01'; }, twice: d => { d.companies[1] = 'A Oy'; }, atc: d => { d.atc[0][1] = ''; }, vet: d => { d.atc[4][0] = 'QN05AH04'; }, mark: d => { d.atc[0][4] = 2; },
    group: d => { d.groups[0][1] = 9; }, order: d => { d.groups.reverse(); }, number: d => { d.packs[0][0] = '12'; }, company: d => { d.packs[0][3] = 4; }, half: d => { d.packs[0][4] = null; }, left: d => { d.packs[0][5] = true; },
    name: d => { d.packs[0][6] = 5; }, unsorted: d => { d.packs.reverse(); }, none: d => { d.packs = []; }, worst: d => { delete d.worst; }, many: d => { d.worst.atc[0][1][1] = [0]; }, same: d => { d.worst.atc[0][1][1] = [0, 0]; }, unproven: d => { d.worst.group[1] = []; }};
  for (const [name, file] of [['reject', 'reject'], ['missing', 'missing'], ['null', null], ...Object.entries(bad).map(([k, f]) => [k, change(f)])]) {
    const p = await open(file);
    assert.deepEqual([p.get('sx-app').hidden, p.get('sx-none').hidden, p.get('loading').hidden, p.text('sx-n')], [true, false, true, ''], name);
  }
});

test('the page counts the same as the build for every worst case of the built file', {skip: !fs.existsSync('site/stress.json') && 'no build'}, async () => {
  const file = JSON.parse(read('stress.json')), p = await open(file);
  assert.equal(p.get('sx-app').hidden, false);
  for (const count of ['atc', 'group']) for (const maker of [0, 1]) {
    p.run(`sxCount = '${count}'; sxMaker = ${!!maker}`);
    const found = p.run('sxWorst().map(w => sxLost(new Set(w[1])).length)');
    assert.deepEqual(plain(found), file.worst[count][maker].map(w => w[0]), `${count} ${maker}`);
    // No company that the page offers can make a worst case worse by a swap with one of its own.
    const swaps = p.run('(() => { let worse = 0; for (const [n, away] of sxWorst().slice(0, 6)) for (const out of away) for (const c of sxCompanies()) if (!away.includes(c) && sxLost(new Set([...away.filter(x => x !== out), c])).length > n) worse++; return worse; })()');
    assert.equal(swaps, 0);
  }
});

test('the strength of a group has English words on the English page, and the Finnish page keeps the words of the register', async () => {
  for (const [lang, name] of [['en', 'Quetiapine 27.5 microg/spray'], ['fi', 'Ketiapiini 27.5 mikrog/suihke']]) {
    const file = sample(); file.groups[1][2] = '27.5 mikrog/suihke';
    const p = await open(file, lang);
    p.run("sxCount = 'group'");
    assert.equal(nb(p.run("sxName({atc: 3, strength: '27.5 mikrog/suihke'})")), name);
    p.run(`searchStress('${name.split(' ').slice(1).join(' ')}')`);
    assert.equal(p.run('sxFound.medicines.size'), 1, 'the strength is found as it is shown');
  }
});
