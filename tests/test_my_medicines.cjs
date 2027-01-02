// My medicines: the list a visitor keeps on this device (site/lib.js "Follow", site/my.js, the Follow button in site/medicine.js, the badge in site/patient.js).
// Runs the real scripts in a small fake page: a fake DOM that records what is written, a fake localStorage that can be blocked or full, and a fake fetch.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');
const plain = value => JSON.parse(JSON.stringify(value));
const KEY = 'sr-follow-v1';

// ---- fake page

class Text { constructor(t) { this.nodeType = 3; this.data = String(t); } get textContent() { return this.data; } }
class El {
  constructor(tag, doc) { this.tagName = tag.toUpperCase(); this.doc = doc; this.children = []; this.attrs = {}; this.className = ''; this.listeners = {}; this._text = ''; this.hidden = false; this.disabled = false; this.dataset = {}; this.value = ''; }
  appendChild(c) { this.children.push(c); return c; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  set textContent(v) { this.children = []; this._text = String(v); }
  get innerHTML() { return ''; }
  set innerHTML(v) { this.doc.htmlWrites.push(String(v)); }
  insertAdjacentHTML(where, v) { this.doc.nameBoxes.push(String(v)); }   // only boxes.js uses it (bxPut)
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  click() { if (this.disabled) return; for (const fn of this.listeners.click || []) fn({target: this}); }
  focus() { this.doc.activeElement = this; }
  get id() { return this.attrs.id || ''; }
  contains(other) { return this.all(e => e === other).length > 0; }
  walk(fn) { fn(this); for (const c of this.children) if (c instanceof El) c.walk(fn); }
  all(pred) { const out = []; this.walk(e => pred(e) && out.push(e)); return out; }
}
function makePage({page, storage, files = {}, today = null}) {
  const doc = {htmlWrites: [], nameBoxes: [], activeElement: null, title: '', roots: {}};
  doc.createElement = tag => new El(tag, doc);
  doc.createTextNode = t => new Text(t);
  doc.getElementById = id => { if (doc.roots[id]) return doc.roots[id]; for (const r of Object.values(doc.roots)) { const hit = r.all(e => e.attrs.id === id)[0]; if (hit) return hit; } return null; };
  doc.documentElement = {dataset: {page}, classList: {remove() {}}, lang: ''};
  doc.querySelector = () => null; doc.querySelectorAll = () => [];
  const add = (id, props = {}) => { const e = new El('div', doc); e.attrs.id = id; Object.assign(e, props); doc.roots[id] = e; return e; };
  const requests = [], windowListeners = {};
  const fetchImpl = url => {
    requests.push(url);
    const f = typeof files === 'function' ? files(url) : files[url];
    if (f === 'network') return Promise.reject(new TypeError('network'));
    if (f && f.later) return f.later.then(body => ({ok: true, status: 200, json: () => Promise.resolve(JSON.parse(JSON.stringify(body)))}));
    if (!f) return Promise.resolve({ok: false, status: 404, json: () => Promise.reject(new Error('404'))});
    return Promise.resolve({ok: true, status: 200, json: () => Promise.resolve(JSON.parse(JSON.stringify(f)))});
  };
  const window = {addEventListener: (type, fn) => (windowListeners[type] ||= []).push(fn)};
  const ctx = vm.createContext({Intl, Date, URLSearchParams, JSON, Promise, setTimeout, clearTimeout, document: doc, window, navigator: {language: 'en'}, localStorage: storage, fetch: fetchImpl, location: {search: '', href: 'http://x/', origin: 'http://x', pathname: '/'},
    history: {replaceState() {}}, matchMedia: () => ({matches: false}), confirm: () => { throw new Error('confirm() must not be used'); }, alert: () => { throw new Error('alert() must not be used'); }});
  return {doc, ctx, add, requests, windowListeners, fire: (type, e = {}) => (windowListeners[type] || []).forEach(fn => fn(e)), run: code => vm.runInContext(code, ctx)};
}
function storageOf(map = new Map(), opts = {}) {
  return {map, opts, getItem(k) { if (opts.blocked) throw new Error('SecurityError'); return map.has(k) ? map.get(k) : null; },
    setItem(k, v) { if (opts.blocked || opts.full) throw new Error('QuotaExceededError'); map.set(k, String(v)); }, removeItem(k) { if (opts.blocked) throw new Error('SecurityError'); map.delete(k); }};
}
const settle = async () => { for (let i = 0; i < 8; i++) await new Promise(r => setImmediate(r)); };
const load = (page, scripts) => page.run(scripts.map(read).join('\n'));
const myPage = async (opts = {}) => {
  const storage = opts.storage || storageOf();
  const page = makePage({page: 'my', storage, files: opts.files || {}});
  for (const id of ['my', 'loading', 'my-title', 'my-lead']) page.add(id);
  load(page, ['i18n.js', 'lib.js', 'boxes.js', 'my.js']);
  page.run(`todayUTC = () => Date.UTC(2026, 11, 2); language = '${opts.language || 'en'}'; render()`);
  await settle();
  return page;
};
// What the page shows before any tap: the heading, the line under it, the boxes and the rest.
const faceOf = page => ['my-title', 'my-lead', 'my'].map(id => page.doc.roots[id].textContent).join('\n');
const boxesOf = page => page.doc.roots.my.all(e => /^my-box /.test(e.className));
const boxOf = (page, vnr) => page.doc.getElementById(`my-box-${vnr}`);
const sheetOf = page => page.doc.roots.my.all(e => e.className === 'my-sheet')[0];
// Reads the sheet of each package with `read`, one open box at a time, and leaves the page as it was.
const inSheets = (page, read) => {
  const focus = page.doc.activeElement, open = page.run('opened'), out = boxesOf(page).map(b => b.attrs.id.slice(-6)).map(vnr => { page.run(`opened = '${vnr}'; render()`); return read(sheetOf(page)); });
  page.run(`opened = '${open}'; render()`); page.doc.activeElement = focus;
  return out;
};
const textOf = page => [faceOf(page), ...inSheets(page, sheet => sheet.textContent)].join('\n');
const stopIn = sheet => sheet.all(e => e.tagName === 'BUTTON' && e.textContent === 'Stop following');
const stops = page => inSheets(page, sheet => stopIn(sheet).length).reduce((a, b) => a + b, 0);
const stopFollowing = (page, vnr) => { boxOf(page, vnr).click(); stopIn(sheetOf(page))[0].click(); };
const linksOf = page => inSheets(page, sheet => sheet.all(e => e.tagName === 'A').map(e => e.attrs.href)).flat();
const button = (page, id) => page.doc.getElementById(id);
const buttonsWith = (page, text) => page.doc.roots.my.all(e => e.tagName === 'BUTTON' && e.textContent === text);

// ---- data

const DAY1 = '2026-12-01';
const ev = (vnr, over = {}) => ({NordicArticleNumber: vnr, Valid: 'K', name: 'Medicine ' + vnr, strength: '10 mg', Company: 'Company ' + vnr, pack_label: {en: '30 tablets', fi: '30 tablettia'}, UnavailableFrom: '2026-01-01', EndingDate: '2027-01-31', removed_on: null, last_seen: DAY1, ...over});
const TABLET = ['tabletti', 'Tablet'], shardOf = (events, date = DAY1) => ({snapshot_date: date, generated_at: 'B1', source_metadata: {}, events, groups: {}, forms: Object.fromEntries(events.map(e => [e.NordicArticleNumber, TABLET]))});
const item = (vnr, over = {}) => ({vnr, listed: true, end: '2027-01-31', seen: '2026-11-20', since: '2026-11-20', ...over});
const stored = (items, pending = []) => JSON.stringify({v: 1, items, pending});
const withStorage = (items, pending, opts) => storageOf(new Map([[KEY, stored(items, pending)]]), opts);
const saved = storage => JSON.parse(storage.map.get(KEY));

// ---- storage parsing

test('storage parsing keeps a valid value exactly', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const valid = {v: 1, items: [item('137537'), item('068937', {listed: false, end: null})], pending: [{vnr: '137537', kind: 'estimate', date: DAY1, from: '2027-01-31', to: '2027-02-28'}, {vnr: '068937', kind: 'entered', date: DAY1, from: null, to: '2027-03-01'}]};
  const out = plain(page.run(`parseFollow(${JSON.stringify(JSON.stringify(valid))})`));
  assert.deepEqual(out, {status: 'ok', items: valid.items, pending: valid.pending});
  assert.deepEqual(plain(page.run('parseFollow(null)')), {status: 'ok', items: [], pending: []});
});

test('storage parsing: corrupt JSON, wrong top-level shape and other versions are "corrupt" and read as empty', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const parse = text => plain(page.run(`parseFollow(${JSON.stringify(text)})`));
  for (const bad of ['', '{', 'not json', '[]', 'null', '12', '"x"', '{"v":2,"items":[],"pending":[]}', '{"v":"1","items":[],"pending":[]}', '{"v":1,"items":{},"pending":[]}', '{"v":1,"items":[]}', '{"v":1,"pending":[]}', '{"items":[],"pending":[]}']) {
    assert.deepEqual(parse(bad), {status: 'corrupt', items: [], pending: []}, bad);
  }
});

test('storage parsing ignores invalid entries, bad VNRs, wrong types and bad dates, and drops unknown fields', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const good = item('137537');
  const bad = [
    item('12345'), item('1234567'), item('abcdef'), item('12 456'), item('١٢٣٤٥٦'), {...good, vnr: 137537}, {...good, vnr: '137537\n'},
    {...good, listed: 'true'}, {...good, listed: 1}, {...good, end: 5}, {...good, end: ''}, {...good, end: '2027-02-30'}, {...good, end: '2027-1-3'}, {...good, seen: '2026-13-01'}, {...good, seen: null}, {...good, since: undefined},
    {...good, listed: false, end: '2027-01-31'},   // not listed but an estimate: cannot be
    {vnr: '137537'}, 'text', 7, null, [], {}];
  const out = plain(page.run(`parseFollow(${JSON.stringify(JSON.stringify({v: 1, items: bad.concat([good]), pending: []}))})`));
  assert.deepEqual(out.items, [good]);
  // Unknown fields are dropped (also name and text fields, which are never kept), at every level.
  const extra = JSON.stringify({v: 1, junk: 1, items: [{...good, name: 'Burana', note: '<b>', extra: {a: 1}}], pending: [{vnr: '137537', kind: 'left', date: DAY1, from: '2027-01-31', to: null, name: 'Burana', text: 'x'}]});
  const cleaned = plain(page.run(`parseFollow(${JSON.stringify(extra)})`));
  assert.deepEqual(cleaned, {status: 'ok', items: [good], pending: [{vnr: '137537', kind: 'left', date: DAY1, from: '2027-01-31', to: null}]});
  // Pending entries: unknown kind, bad dates, an estimate that did not change, a package that is not followed and a second entry for one package are ignored.
  const pend = [{vnr: '137537', kind: 'gone', date: DAY1, from: null, to: null}, {vnr: '137537', kind: 'left', date: '2026-02-30', from: null, to: null}, {vnr: '137537', kind: 'estimate', date: DAY1, from: '2027-01-31', to: '2027-01-31'},
    {vnr: '999999', kind: 'left', date: DAY1, from: null, to: null}, {vnr: '137537', kind: 'left', date: DAY1, from: null, to: null}, {vnr: '137537', kind: 'entered', date: DAY1, from: null, to: null}];
  const kept = plain(page.run(`parseFollow(${JSON.stringify(JSON.stringify({v: 1, items: [good], pending: pend}))})`));
  assert.deepEqual(kept.pending.map(p => p.kind), ['left']);
  // One change of each part of a package: its place on the list, the other packages, the market. A date of leaving that is not one is nothing.
  const parts = [{kind: 'left'}, {kind: 'alone'}, {kind: 'other'}, {kind: 'leaves', from: '2027-01-01', to: null}, {kind: 'leaves', from: null, to: null}, {kind: 'gone'}].map(p => ({vnr: '137537', date: DAY1, from: null, to: null, ...p}));
  assert.deepEqual(plain(page.run(`parseFollow(${JSON.stringify(JSON.stringify({v: 1, items: [good], pending: parts}))})`)).pending.map(p => p.kind), ['left', 'alone', 'leaves']);
  // The later fields are kept when they are valid, and only then; the package itself stays either way.
  const later = [{alone: true, leaves: '2027-01-01', gone: false}, {alone: null, leaves: null, gone: false}, {alone: 'yes', leaves: 'soon', gone: false}, {leaves: '2027-01-01'}].map((more, i) => item('10000' + i, more));
  assert.deepEqual(plain(page.run(`parseFollow(${JSON.stringify(JSON.stringify({v: 1, items: later, pending: []}))})`)).items, [later[0], later[1], item('100002'), item('100003')]);
});

test('storage parsing keeps at most 50 items (the first 50) and drops a package listed twice', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const many = Array.from({length: 51}, (_, i) => item(String(100000 + i)));
  const out = plain(page.run(`parseFollow(${JSON.stringify(JSON.stringify({v: 1, items: many, pending: []}))})`));
  assert.equal(out.items.length, 50);
  assert.equal(out.items[0].vnr, '100000'); assert.equal(out.items[49].vnr, '100049');
  const twice = plain(page.run(`parseFollow(${JSON.stringify(JSON.stringify({v: 1, items: [item('137537'), item('137537', {end: null})], pending: []}))})`));
  assert.equal(twice.items.length, 1); assert.equal(twice.items[0].end, '2027-01-31');
  // A write never stores more than 50 either.
  const r = page.run(`updateFollow(() => ({items: ${JSON.stringify(many)}, pending: []}))`);
  assert.equal(JSON.parse(page.ctx.localStorage.map.get(KEY)).items.length, 50); assert.equal(r.ok, true);
});

test('storage reads and writes never throw: blocked, full and a throwing getter', () => {
  const blocked = makePage({page: 'x', storage: storageOf(new Map(), {blocked: true})});
  load(blocked, ['i18n.js', 'lib.js']);
  assert.equal(blocked.run('readFollow().status'), 'blocked');
  assert.equal(blocked.run('updateFollow(() => ({items: [], pending: []})).ok'), false);
  const full = makePage({page: 'x', storage: storageOf(new Map(), {full: true})});
  load(full, ['i18n.js', 'lib.js']);
  const r = plain(full.run(`updateFollow(() => ({items: [${JSON.stringify(item('137537'))}], pending: []}))`));
  assert.equal(r.ok, false); assert.equal(r.status, 'full');
  assert.equal(full.run('readFollow().status'), 'ok');
  // The `localStorage` property itself can throw (cookies blocked in some browsers).
  const page = makePage({page: 'x', storage: null});
  Object.defineProperty(page.ctx, 'localStorage', {get() { throw new Error('SecurityError'); }});
  load(page, ['i18n.js', 'lib.js']);
  assert.equal(page.run('readFollow().status'), 'blocked');
  assert.equal(page.run('writeFollow([], [])'), false);
});

// ---- the one rule and the comparison

test('the package state comes from lookup (the medicine page rule): on the list now, left, missing, and the estimate', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const shard = shardOf([ev('111111'), ev('222222', {removed_on: '2026-11-10', last_seen: '2026-11-09'}), ev('333333', {EndingDate: null}), ev('444444', {UnavailableFrom: '2099-01-01'})]);
  const view = v => plain(page.run(`(() => { const x = followView('${v}', ${JSON.stringify(shard)}); return x && {...x, event: x.event && x.event.NordicArticleNumber}; })()`));
  assert.deepEqual(view('111111'), {found: true, listed: true, end: '2027-01-31', date: DAY1, event: '111111', pack: null, form: TABLET, twin: false, alone: null});
  assert.deepEqual(view('222222'), {found: true, listed: false, end: null, date: DAY1, event: '222222', pack: null, form: TABLET, twin: false, alone: null});
  assert.equal(view('333333').end, null);
  assert.equal(view('444444').listed, true);   // starting soon is on Fimea's list
  assert.deepEqual(view('555555'), {found: false, listed: false, end: null, date: DAY1, event: null, pack: null, form: ['', ''], twin: true, alone: null});
  assert.equal(page.run('lookup').toString().includes('removed_on'), true);
  // medicine.js no longer has its own copy: the page and My medicines call the same function.
  assert.equal(/function lookup\(/.test(read('medicine.js')), false);
  assert.equal(/function lookup\(/.test(read('my.js')) || /function lookup\(/.test(read('patient.js')), false);
});

test('a package that was never on the list is known from the register row, with its date of leaving the market', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const row = (over = {}) => Object.values({name: 'Panadol', strength: '500 mg', en: '30 tablets', fi: '30 tablettia', atc: 'N02BE01', leaves: '', left: 0, ends: '', ...over});
  const events = [ev('111111', {impact: 'no_alternative'}), ev('222222', {impact: 'substitute'}), ev('333333', {impact: 'nogroup'}), ev('444444', {impact: 'no_alternative', removed_on: '2026-11-10', last_seen: '2026-11-09'})];
  const shard = {...shardOf(events), forms: {'555555': [...TABLET, 1]}, packs: {'111111': row({leaves: '2027-01-01'}), '555555': row(), '666666': row({leaves: '2026-11-01', left: 1}), '777777': row({atc: ''}), '888888': row({left: 1}), '999999': 'x', '101010': row({ends: '2027-02-30'}), '202020': row({leaves: '2026-11-01', left: 3})}};
  const view = v => plain(page.run(`followView('${v}', ${JSON.stringify(shard)})`)), keep = ({found, listed, alone, leaves, gone}) => [found, listed, alone, leaves, gone];
  assert.deepEqual(keep(view('111111')), [true, true, true, '2027-01-01', false]);
  // Without a register row nothing is said about the market; the group of a package that left the list says nothing about it either.
  assert.deepEqual(['222222', '333333', '444444'].map(v => keep(view(v))), [[true, true, false, undefined, undefined], [true, true, null, undefined, undefined], [true, false, null, undefined, undefined]]);
  assert.deepEqual(view('555555'), {found: true, listed: false, end: null, date: DAY1, event: null, pack: {name: 'Panadol', strength: '500 mg', label: {en: '30 tablets', fi: '30 tablettia'}, atc: 'N02BE01', leaves: null, gone: false, ends: null, ended: false}, form: TABLET, twin: true, alone: null, leaves: null, gone: false});
  assert.deepEqual(keep(view('666666')), [true, false, null, '2026-11-01', true]);
  for (const v of ['777777', '888888', '999999', '123456', '101010', '202020']) assert.equal(view(v).found, false, v);
});

test('the other packages and the market are changes of their own, and what one side does not know is no change', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const kinds = (it, over) => plain(page.run(`followChanges(${JSON.stringify(item('111111', it))}, ${JSON.stringify({found: true, listed: true, end: '2027-01-31', date: DAY1, event: null, alone: null, ...over})})`)).map(p => [p.kind, p.from, p.to].filter(Boolean).join(' '));
  assert.deepEqual(kinds({alone: false}, {alone: true}), ['alone']); assert.deepEqual(kinds({alone: true}, {alone: false}), ['other']);
  // Of a package that was not on the list nobody has seen another one that is gone now: its group may never have had one.
  assert.deepEqual(kinds({alone: null}, {alone: true}), []); assert.deepEqual(kinds({listed: false, end: null, alone: null}, {alone: true}), ['entered 2027-01-31']);
  assert.deepEqual([kinds({}, {alone: true}), kinds({alone: true}, {alone: null}), kinds({alone: null}, {alone: false}), kinds({alone: true}, {alone: true})], [[], [], [], []]);
  const market = (leaves, gone = false) => ({leaves, gone});
  assert.deepEqual(kinds(market(null), market('2027-01-01')), ['leaves 2027-01-01']); assert.deepEqual(kinds(market('2027-01-01'), market('2027-02-01')), ['leaves 2027-01-01 2027-02-01']); assert.deepEqual(kinds(market('2027-01-01'), market(null)), ['leaves 2027-01-01']);
  assert.deepEqual(kinds(market('2026-12-01'), market('2026-12-01', true)), ['gone 2026-12-01']); assert.deepEqual(kinds(market('2026-12-01', true), market('2026-12-01', true)), []);
  assert.deepEqual([kinds({}, market('2027-01-01')), kinds(market('2027-01-01'), {})], [[], []]);
  assert.deepEqual(kinds({alone: false, end: '2027-01-15', ...market(null)}, {alone: true, ...market('2027-01-01')}), ['estimate 2027-01-15 2027-01-31', 'alone', 'leaves 2027-01-01']);
});

test('what the register does not settle is not a change of the market', () => {
  const page = makePage({page: 'x', storage: storageOf()}); load(page, ['i18n.js', 'lib.js']);
  const view = left => plain(page.run(`followView('111111', ${JSON.stringify({...shardOf([ev('111111')]), packs: {'111111': ['Panadol', '500 mg', 'x', 'x', 'N02BE01', '', left, '']}})})`));
  // A leaving that the notice does not give as a date and a true or false makes the file unusable: no band can then say that the package has left.
  const leaving = over => page.run(`followView('111111', ${JSON.stringify(shardOf([ev('111111', over)]))})`);
  for (const ok of [{}, {market_exit: '2027-01-15', market_left: false}]) assert.ok(leaving(ok)); for (const bad of [{market_exit: '2027-01-15', market_left: 'false'}, {market_exit: '2027-01-15'}, {market_exit: 'soon', market_left: false}]) assert.equal(leaving(bad), null);
  const kinds = v => plain(page.run(`followChanges(${JSON.stringify(item('111111', {leaves: '2026-12-31', gone: false}))}, ${JSON.stringify(v)})`)).map(p => p.kind);
  assert.deepEqual([view(null).pack.gone, view(null).leaves, view(null).gone], [null, undefined, undefined]); assert.deepEqual(kinds(view(null)), []); assert.deepEqual(kinds(view(0)), ['leaves']);
  assert.deepEqual(plain(page.run(`followFill(${JSON.stringify(item('111111', {alone: null, leaves: '2026-12-31', gone: false}))}, ${JSON.stringify(view(null))})`)).leaves, '2026-12-31', 'the date that was seen stays');
});

test('a package that leaves the list and comes back before the visitor looks tells only what differs from what was seen', () => {
  for (const [seen, back, told] of [[true, 'no_alternative', []], [true, 'substitute', ['other']], [false, 'no_alternative', ['alone']], [false, 'substitute', []]]) {
    const storage = withStorage([item('111111', {alone: seen})], []), page = makePage({page: 'x', storage}); load(page, ['i18n.js', 'lib.js']);
    const store = shard => page.run('storeChanges').call(null, page.run(`new Map([['111111', followView('111111', ${JSON.stringify(shard)})]])`));
    store(shardOf([ev('111111', {removed_on: '2026-11-30', last_seen: '2026-11-29'})])); assert.deepEqual(saved(storage).pending.map(p => p.kind), ['left']);
    store(shardOf([ev('111111', {impact: back})])); assert.deepEqual(saved(storage).pending.map(p => p.kind), told, `${seen} ${back}`);
  }
  // Once the visitor has seen that it left, nothing is known of the others.
  const storage = withStorage([item('111111', {alone: true})], [{vnr: '111111', kind: 'left', date: DAY1, from: '2027-01-31', to: null}]), page = makePage({page: 'x', storage}); load(page, ['i18n.js', 'lib.js']);
  page.run('markSeen()'); assert.equal(saved(storage).items[0].alone, null);
});

test('data of an earlier day does not take back a change that another tab found in later data', () => {
  const later = {vnr: '111111', kind: 'estimate', date: '2026-12-05', from: '2027-01-31', to: '2027-03-01'}, storage = withStorage([item('111111')], [later]), page = makePage({page: 'x', storage}); load(page, ['i18n.js', 'lib.js']);
  page.run('storeChanges').call(null, page.run(`new Map([['111111', followView('111111', ${JSON.stringify(shardOf([ev('111111')]))})]])`)); assert.deepEqual(saved(storage).pending, [later]);
});

// Two builds of one day have the same data date: only the build time tells which answer is newer.
test('a page that is open since an earlier build of the day does not turn a newer change back', () => {
  const at = time => `2026-12-01T${time}:00.123456+00:00`, row = left => ['Panadol', '500 mg', 'x', 'x', 'N02BE01', '2026-12-01', left, ''];
  const listed = {...shardOf([ev('111111')]), generated_at: at('06:00'), packs: {'111111': row(0)}}, left = {...shardOf([ev('111111', {removed_on: DAY1, last_seen: '2026-11-30'})]), generated_at: at('14:00'), packs: {'111111': row(1)}};
  const storage = withStorage([], []), page = makePage({page: 'x', storage}); load(page, ['i18n.js', 'lib.js']);
  const view = shard => page.run(`followView('111111', ${JSON.stringify(shard)}, '${shard.generated_at}')`), store = shard => page.run('storeChanges').call(null, new Map([['111111', view(shard)]])), kinds = () => saved(storage).pending.map(p => p.kind);
  assert.equal(page.run('followAdd').call(null, ['111111'], view(listed)), ''); assert.equal(saved(storage).items[0].at, at('06:00'));
  store(left); assert.deepEqual(kinds(), ['left', 'gone']); assert.equal(saved(storage).items[0].at, at('14:00'));
  const text = storage.map.get(KEY);
  store(listed); assert.equal(storage.map.get(KEY), text, 'the older answer writes nothing');
  page.run('markSeen()'); store(listed); assert.deepEqual(kinds(), [], 'nor does it say that the package came back');
  assert.equal(page.run('fwFresh').call(null, saved(storage).items[0], view(listed), []), null, 'it is shown as "could not check"');
  // A newer build of the day is compared, and one of the same time too.
  store({...listed, generated_at: at('15:30')}); assert.deepEqual(kinds(), ['entered']);
  // A build time that cannot be read is dropped, and the item stays.
  assert.deepEqual(plain(page.run(`fwItem(${JSON.stringify(item('111111', {at: 'soon'}))})`)), item('111111'));
});

test('a change that waits to be read stays when the next file does not know about it', () => {
  const row = (leaves, left) => ['Panadol', '500 mg', 'x', 'x', 'N02BE01', leaves, left, ''], saw = {alone: false, leaves: null, gone: false};
  const waiting = [{vnr: '111111', kind: 'alone', date: DAY1, from: null, to: null}, {vnr: '111111', kind: 'leaves', date: DAY1, from: null, to: '2027-01-01'}];
  const after = (over, pack) => {
    const storage = withStorage([item('111111', saw)], waiting), page = makePage({page: 'x', storage}); load(page, ['i18n.js', 'lib.js']);
    page.run('storeChanges').call(null, page.run(`new Map([['111111', followView('111111', ${JSON.stringify({...shardOf([ev('111111', over)], '2026-12-02'), packs: {'111111': pack}})})]])`));
    return saved(storage).pending.map(p => p.kind);
  };
  // The register does not settle the market, and the notice does not say whether there are others.
  assert.deepEqual(after({}, row('', null)), ['alone', 'leaves']);
  // What the file does know replaces them: the others are back and the date is gone, or the package is off the list, where the others are not told.
  assert.deepEqual(after({impact: 'substitute'}, row('', 0)), []);
  assert.deepEqual(after({impact: 'no_alternative'}, row('2027-02-01', 0)), ['alone', 'leaves']);
  assert.deepEqual(after({removed_on: '2026-12-02'}, row('', null)), ['leaves', 'left']);
});

test('two tabs with data of different builds do not answer each other without end', async () => {
  const storage = withStorage([item('111111')], []), files = end => filesOf({'p/11.json': shardOf([ev('111111', {EndingDate: end})])});
  const a = await myPage({storage, files: files('2027-01-31')}), b = await myPage({storage, files: files('2027-03-01')});
  let writes = 0; const set = storage.setItem; storage.setItem = (k, v) => { writes++; set.call(storage, k, v); };
  for (let i = 0; i < 5; i++) { a.fire('storage', {key: 'sr-follow-v1'}); await settle(); b.fire('storage', {key: 'sr-follow-v1'}); await settle(); }
  assert.ok(writes < 2, `${writes} writes`); assert.equal(saved(storage).pending.length, 1);
});

test('after a failed check the next one asks for the files again', async () => {
  let online = false; const page = makePage({page: 'x', storage: storageOf(), files: url => online ? filesOf()[url] : 'network'}); load(page, ['i18n.js', 'lib.js']);
  const look = () => page.run("cache = globalThis.cache || new Map(); globalThis.cache = cache; loadFollowViews(['111111'], cache).then(m => m.get('111111'))");
  assert.equal(await look(), null); online = true; assert.equal((await look()).found, true);
});

test('the later fields are filled in without a change, all changes of a package are kept, and seen makes them the saved state', () => {
  const row = (leaves, gone = 0) => ['Panadol', '500 mg', 'x', 'x', 'N02BE01', leaves, gone, ''];
  const storage = withStorage([item('111111'), item('222222', {alone: false, leaves: null, gone: false}), item('333333', {listed: false, end: null, alone: null, leaves: '2026-12-01', gone: false})], []);
  const page = makePage({page: 'x', storage});
  load(page, ['i18n.js', 'lib.js']);
  const shard = {...shardOf([ev('111111', {impact: 'no_alternative'}), ev('222222', {impact: 'no_alternative', EndingDate: '2027-03-01'})]), packs: {'111111': row('2027-01-01'), '222222': row('2027-01-01'), '333333': row('2026-12-01', 1)}};
  const views = page.run(`new Map(['111111','222222','333333'].map(v => [v, followView(v, ${JSON.stringify(shard)})]))`), store = () => page.run('storeChanges').call(null, views);
  store();
  assert.deepEqual(saved(storage).items[0], item('111111', {alone: true, leaves: '2027-01-01', gone: false}));
  assert.deepEqual(saved(storage).items[1], item('222222', {alone: false, leaves: null, gone: false}), 'a change is not the saved state before it is seen');
  assert.deepEqual(saved(storage).pending.map(p => p.vnr[0] + p.kind), ['2estimate', '2alone', '2leaves', '3gone']);
  const text = storage.map.get(KEY); store(); assert.equal(storage.map.get(KEY), text);
  page.run('markSeen()');
  assert.deepEqual(saved(storage).items.slice(1), [item('222222', {end: '2027-03-01', seen: DAY1, alone: true, leaves: '2027-01-01', gone: false}), item('333333', {listed: false, end: null, seen: DAY1, alone: null, leaves: '2026-12-01', gone: true})]);
  store(); assert.deepEqual(saved(storage).pending, []);
});

test('every change of the place on the list: entered, left, estimate changed, nothing', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const change = (it, view) => plain(page.run(`followChanges(${JSON.stringify(it)}, ${JSON.stringify(view)})`))[0] || null;
  const view = (listed, end, found = true) => ({found, listed, end, date: DAY1, event: null});
  // listed false -> true
  assert.deepEqual(change(item('1'.repeat(6), {listed: false, end: null}), view(true, '2027-02-01')), {vnr: '111111', kind: 'entered', date: DAY1, from: null, to: '2027-02-01'});
  assert.equal(change(item('111111', {listed: false, end: null}), view(true, null)).kind, 'entered');
  // listed true -> false
  assert.deepEqual(change(item('111111', {end: '2027-01-31'}), view(false, null)), {vnr: '111111', kind: 'left', date: DAY1, from: '2027-01-31', to: null});
  assert.equal(change(item('111111', {end: null}), view(false, null)).kind, 'left');
  // same state, other estimate (also from or to "no estimate")
  assert.deepEqual(change(item('111111', {end: '2027-01-31'}), view(true, '2027-03-01')), {vnr: '111111', kind: 'estimate', date: DAY1, from: '2027-01-31', to: '2027-03-01'});
  assert.equal(change(item('111111', {end: null}), view(true, '2027-03-01')).kind, 'estimate');
  assert.equal(change(item('111111', {end: '2027-01-31'}), view(true, null)).kind, 'estimate');
  // nothing: same state and estimate, not listed before and now, an unknown package, a package that could not be checked
  assert.equal(change(item('111111'), view(true, '2027-01-31')), null);
  assert.equal(change(item('111111', {listed: false, end: null}), view(false, null)), null);
  assert.equal(change(item('111111'), view(false, null, false)), null);
  assert.equal(change(item('111111'), null), null);
  // Entering the list is one change, whatever the estimate was: the two reasons do not both apply.
  assert.equal(change(item('111111', {listed: false, end: null}), view(true, '2027-03-01')).kind, 'entered');
});

test('storeChanges stores the comparison and leaves the saved state; markSeen updates the state and clears the changes', () => {
  const storage = withStorage([item('111111', {listed: false, end: null}), item('222222'), item('333333', {end: '2027-01-31'}), item('444444'), item('555555')], []);
  const page = makePage({page: 'x', storage});
  load(page, ['i18n.js', 'lib.js']);
  const shard = shardOf([ev('111111'), ev('222222', {removed_on: '2026-11-30', last_seen: '2026-11-29'}), ev('333333', {EndingDate: '2027-03-01'}), ev('444444')]);
  const views = page.run(`new Map(['111111','222222','333333','444444','555555'].map(v => [v, v === '555555' ? null : followView(v, ${JSON.stringify(shard)})]))`);
  const before = JSON.parse(JSON.stringify(saved(storage).items));
  const r = page.run('storeChanges').call(null, views);
  assert.equal(r.ok, true);
  assert.deepEqual(saved(storage).items.map(({alone, ...x}) => x), before, 'storeChanges must not change the saved state');
  assert.deepEqual(saved(storage).pending.map(p => [p.vnr, p.kind]), [['111111', 'entered'], ['222222', 'left'], ['333333', 'estimate']]);
  // Running it again with the same answer writes nothing new.
  const text = storage.map.get(KEY);
  page.run('storeChanges').call(null, views);
  assert.equal(storage.map.get(KEY), text);
  // The next visit still shows the changes (they stay until marked as seen), even if the check fails this time.
  const failed = page.run(`new Map(['111111','222222','333333','444444','555555'].map(v => [v, null]))`);
  page.run('storeChanges').call(null, failed);
  assert.equal(saved(storage).pending.length, 3);
  // Mark as seen.
  assert.equal(page.run('markSeen()').ok, true);
  const after = saved(storage);
  assert.deepEqual(after.pending, []);
  const by = Object.fromEntries(after.items.map(x => [x.vnr, x]));
  assert.deepEqual([by['111111'].listed, by['111111'].end, by['111111'].seen], [true, '2027-01-31', DAY1]);
  assert.deepEqual([by['222222'].listed, by['222222'].end], [false, null]);
  assert.deepEqual([by['333333'].listed, by['333333'].end], [true, '2027-03-01']);
  assert.deepEqual(by['444444'], item('444444', {alone: null})); assert.deepEqual(by['555555'], item('555555'));
  // Checking again against the same data finds nothing.
  page.run('storeChanges').call(null, views);
  assert.deepEqual(saved(storage).pending, []);
});

// ---- the My medicines page

const SHARD_FILES = shardOf([ev('111111', {name: 'Alpha'}), ev('222222', {name: 'Beta', removed_on: '2026-11-30', last_seen: '2026-11-29'}), ev('333333', {name: 'Gamma', EndingDate: '2027-03-01'}), ev('444444', {name: 'Delta'})]);
const filesOf = (extra = {}) => ({'p/11.json': SHARD_FILES, 'p/22.json': SHARD_FILES, 'p/33.json': SHARD_FILES, 'p/44.json': SHARD_FILES, 'source.json': {snapshot_date: DAY1, generated_at: 'B1', source_metadata: {}}, ...extra});
const SEED = [item('111111', {listed: false, end: null}), item('222222'), item('333333', {end: '2027-01-31'}), item('444444'), item('555555')];

test('the page shows what changed and the status of each package, with the exact words', async () => {
  const storage = withStorage(SEED, []);
  const page = await myPage({storage, files: filesOf({'p/55.json': 'network'})});
  const text = textOf(page);
  assert.match(text, /^News on 3 of your 5 medicines\nNot on the list does not mean that a pharmacy has it\.\n/);
  assert.match(text, /Alpha 10.mg.*Now on Fimea’s list \(capture of 1 Dec 2026\)/);
  assert.match(text, /Beta 10.mg.*No longer on Fimea’s list in the capture of 1 Dec 2026\./);
  assert.equal(text.split('Not on the list does not mean that a pharmacy has it').length - 1, 1, 'the limit is said once for all packages and changes');
  assert.doesNotMatch(text, /This does not show if the pharmacy has it\./);
  assert.match(text, /Gamma 10.mg.*Estimate changed from 31 Jan 2027 to 1 Mar 2027/);
  assert.match(text, /On Fimea’s shortage list/);
  assert.match(text, /No longer on Fimea’s list in the capture of 1 Dec 2026\. This does not show that supply has returned\./);
  assert.match(text, /Could not check now/);
  assert.match(text, /Saved on this device\. Clearing the browser data removes it\. Safari on iPhone can remove it after 7 days without a visit\./);
  assert.equal(buttonsWith(page, 'Mark as seen').length, 1);
  assert.equal(stops(page), 5);
  assert.equal(buttonsWith(page, 'Remove all').length, 1);
  // The unchecked package keeps its saved state and creates no change.
  const s = saved(storage);
  assert.equal(s.pending.length, 3);
  assert.deepEqual(s.items.find(x => x.vnr === '555555'), item('555555'));
  // The link of a card goes to the medicine page of the exact package.
  assert.equal(linksOf(page).filter(href => href === 'medicine.html?vnr=111111').length, 1);
});

test('the same page in Finnish uses the Finnish texts', async () => {
  const page = await myPage({storage: withStorage(SEED, []), files: filesOf(), language: 'fi'});
  const text = textOf(page);
  assert.match(text, /^Uutta tietoa 3 lääkkeestä\n/); assert.match(text, /Merkitse nähdyksi/); assert.match(text, /Lopeta seuranta/); assert.match(text, /Poista kaikki/);
  assert.doesNotMatch(text, /changed|Stop following/);
});

test('a box shows the name, the pack size and one date on a band, and the changed packages come first', async () => {
  const row = (name, leaves = '', left = 0, ends = '') => [name, '5 mg', '10 tablets', '10 tablettia', 'N02BE01', leaves, left, ends];
  const events = [ev('111111', {name: 'On'}), ev('222211', {name: 'Moved', EndingDate: '2027-07-01'}), ev('333311', {name: 'Passed', EndingDate: '2026-11-30'}), ev('444411', {name: 'Unknown end', EndingDate: ''}), ev('555511', {name: 'Soon', Valid: 'E', UnavailableFrom: '2026-12-10'}),
    ev('666611', {name: 'Both', impact: 'no_alternative'}), ev('777711', {name: 'Was', removed_on: '2026-11-30', last_seen: '2026-11-29'})];
  const packs = {'666611': row('Both', '2027-01-01'), '888811': row('Leaves', '2027-01-01', 0, '2027-02-01'), '999911': row('Left', '2026-05-01', 2), '101011': row('Never')};
  const off = {listed: false, end: null, alone: null}, known = {leaves: '2027-01-01', gone: false};
  const seed = [item('111111'), item('222211'), item('333311', {end: '2026-11-30'}), item('444411', {end: null}), item('555511'), item('666611', {alone: true, ...known}), item('777711', off), item('888811', {...off, leaves: '2026-12-31', gone: false}),
    item('999911', {...off, leaves: '2026-05-01', gone: true}), item('101011', {...off, leaves: null, gone: false}), item('121211')];
  const page = await myPage({storage: withStorage(seed, []), files: filesOf({'p/11.json': {...shardOf(events), packs}})});
  const part = (b, cls) => b.all(e => e.className === cls)[0].children.map(c => c.textContent.replace(/\u00a0/g, ' ')), look = vnr => { const b = boxOf(page, vnr); return [b.className.replace('my-box my-', ''), ...part(b, 'my-band')]; };
  assert.deepEqual(boxesOf(page).map(b => b.attrs.id.slice(-6)), ['222211', '888811', '111111', '333311', '444411', '555511', '666611', '777711', '999911', '101011', '121211']);
  assert.deepEqual(part(boxOf(page, '222211'), 'my-what'), ['New', 'Moved', '10 mg', 'Tablet', '30 tablets']); assert.deepEqual(part(boxOf(page, '111111'), 'my-what'), ['On', '10 mg', 'Tablet', '30 tablets']);
  assert.deepEqual(['111111', '222211', '333311', '444411', '555511', '666611', '777711', '888811', '999911', '101011', '121211'].map(look), [
    ['on', 'estimated end', '31 Jan'], ['on', 'estimated end', 'earlier date 31 Jan', '1 Jul 2027'], ['on', 'estimate has passed', '30 Nov'], ['on', 'estimated end', 'Not known'], ['soon', 'reported start', '10 Dec'], ['on', 'estimated end', '31 Jan'],
    ['off', 'not on the list'], ['go', 'leaves the market', 'earlier date 31 Dec', '1 Jan'], ['go', 'left the market', '1 May 2026'], ['off', 'not on the list'], ['unknown', 'Not found in the archive']]);
  // A package on the list that also leaves the market has both dates.
  assert.deepEqual(part(boxOf(page, '666611'), 'my-what').slice(-1), ['leaves the market 1 Jan']);
  const sheet = vnr => { boxOf(page, vnr).click(); return sheetOf(page).textContent; };
  assert.match(sheet('666611'), /On Fimea’s shortage list\.No interchangeable package outside the list\./); assert.match(sheet('555511'), /On Fimea’s shortage list\.Company’s estimated end: 31 Jan 2027/);
  assert.match(sheet('888811'), /From 1 Feb 2027, Fimea’s register has no package with this active ingredient on the market\. Ask your doctor or pharmacist in good time\./);
  assert.match(sheet('999911'), /By Fimea’s register, no package with this active ingredient is on the market now\. If you use this medicine, ask your doctor or pharmacist\./);
  assert.doesNotMatch(sheet('101011'), /register|active ingredient/);
  // One box is open at a time, and a second tap closes it.
  assert.deepEqual(boxesOf(page).filter(b => b.attrs['aria-expanded'] === 'true').map(b => b.attrs.id), ['my-box-101011']); assert.equal(page.doc.activeElement.attrs.id, 'my-box-101011');
  boxOf(page, '101011').click(); assert.equal(sheetOf(page), undefined);
});

test('what has the focus keeps it when the data files arrive', async () => {
  const page = await myPage({storage: withStorage([item('111111')], []), files: filesOf()});
  for (const id of ['my-box-111111', 'my-stop-111111', 'my-page-111111']) {
    if (id !== 'my-box-111111' && !page.run('opened')) boxOf(page, '111111').click();
    page.doc.getElementById(id).focus(); const old = page.doc.activeElement; page.run('sync()');
    assert.equal(page.doc.activeElement.attrs.id, id); assert.notEqual(page.doc.activeElement, old, 'the new element, not the one that was taken away');
  }
});

test('a listed package whose date of leaving the market moved has the earlier date crossed out too', async () => {
  const packs = {'111111': ['Alpha', '10 mg', '30 tablets', '30 tablettia', 'N02BE01', '2027-02-01', 0, '']}, storage = withStorage([item('111111', {alone: null, leaves: '2027-01-01', gone: false})], []);
  const page = await myPage({storage, files: filesOf({'p/11.json': {...shardOf([ev('111111')]), packs}})}), goes = page.doc.roots.my.all(e => e.className === 'my-goes')[0];
  assert.equal(goes.textContent.replace(/\u00a0/g, ' '), 'leaves the market earlier date 1 Jan 1 Feb'); assert.equal(goes.all(e => e.tagName === 'S').length, 1);
});

test('a listed package that leaves the market before its estimated end has the date of leaving on its band, and the estimate in the sheet', async () => {
  const packs = {'111111': ['Alpha', '10 mg', '30 tablets', '30 tablettia', 'N02BE01', '2027-01-15', 0, '']}, event = {...ev('111111'), EndingDate: '2027-01-31', market_exit: '2027-01-15', market_left: false};
  const page = await myPage({storage: withStorage([item('111111', {alone: null, leaves: '2027-01-15', gone: false})], []), files: filesOf({'p/11.json': {...shardOf([event]), packs}})}), plain = e => e.textContent.replace(/[\u00a0\u202f]/g, ' ');
  assert.match(plain(boxOf(page, '111111')), /leaves the market15 Jan/); assert.equal(page.doc.roots.my.all(e => e.className === 'my-goes').length, 0, 'the date of leaving is there once');
  assert.doesNotMatch(plain(boxOf(page, '111111')), /estimated end|31 Jan/);
  boxOf(page, '111111').click();
  assert.match(plain(page.doc.roots.my), /Company’s estimated end: 31 Jan 2027\. The estimate can change\./);
});

test('a crossed-out date is only the one that the saved change moved from', async () => {
  // The data went back to the first date and that could not be saved: the box does not cross out the date that it shows.
  const old = {vnr: '111111', kind: 'estimate', date: '2026-11-25', from: '2027-01-31', to: '2027-02-15'};
  const page = await myPage({storage: withStorage([item('111111')], [old], {full: true}), files: filesOf()});
  assert.equal(page.doc.roots.my.all(e => e.tagName === 'S').length, 0); assert.match(faceOf(page), /31.Jan/);
});

test('a name breaks after a slash, and a long word is smaller', async () => {
  const page = await myPage({storage: withStorage([item('111111'), item('222211')], []), files: filesOf({'p/11.json': shardOf([ev('111111', {name: 'Efavirenz/Emtricitabine Mylan'}), ev('222211', {name: 'Burana'})])})});
  const names = page.doc.roots.my.all(e => e.tagName === 'B');
  assert.deepEqual(names.map(n => [n.className, n.textContent, n.all(e => e.tagName === 'WBR').length]), [['my-long', 'Efavirenz/Emtricitabine Mylan', 1], ['', 'Burana', 0]]);
});

test('a date is without its year only while it cannot be of another year', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']); page.run('todayUTC = () => Date.UTC(2026, 11, 23)');
  const say = (lang, day) => page.run(`language = '${lang}'; nearDate('${day}')`).replace(/\u00a0/g, ' ');
  assert.deepEqual(['2027-03-15', '2026-10-31', '2027-06-23', '2027-06-24', '2025-12-23', 'x'].map(d => say('en', d)), ['15 Mar', '31 Oct', '23 Jun', '24 Jun 2027', '23 Dec 2025', '—']);
  assert.deepEqual(['2027-03-15', '2028-03-15'].map(d => say('fi', d)), ['15.3.', '15.3.2028']);
});

test('Mark as seen updates the saved state, clears the changes and gives the heading its name back', async () => {
  const storage = withStorage(SEED, []);
  const page = await myPage({storage, files: filesOf()});
  assert.equal(saved(storage).pending.length, 3);
  button(page, 'my-seen').click();
  assert.deepEqual(saved(storage).pending, []);
  assert.match(textOf(page), /^My medicines\n/); assert.doesNotMatch(faceOf(page), /New|changed/); assert.equal(page.doc.activeElement.attrs.id, 'my-title');
  assert.equal(buttonsWith(page, 'Mark as seen').length, 0);
  assert.equal(saved(storage).items.find(x => x.vnr === '111111').listed, true);
  assert.equal(saved(storage).items.find(x => x.vnr === '111111').seen, DAY1);
});

test('Unfollow removes the package and its change; the last one gives the empty state', async () => {
  const storage = withStorage(SEED.slice(0, 3), []);
  const page = await myPage({storage, files: filesOf()});
  boxOf(page, '111111').click();
  const un = page.doc.roots.my.all(e => e.tagName === 'BUTTON' && /^Stop following Alpha 10.mg, Tablet, 30\u00a0tablets$/.test(e.attrs['aria-label']))[0];
  assert.ok(un, 'the label names the package');
  un.click(); assert.equal(page.doc.activeElement.attrs.id, 'my-title');
  assert.deepEqual(saved(storage).items.map(x => x.vnr), ['222222', '333333']);
  assert.deepEqual(saved(storage).pending.map(x => x.vnr), ['222222', '333333']);
  assert.doesNotMatch(textOf(page), /Now on Fimea’s list/);
  stopFollowing(page, '222222'); stopFollowing(page, '333333');
  assert.deepEqual(saved(storage), {v: 1, items: [], pending: []});
  assert.match(textOf(page), /You have not added any medicines yet/);
  assert.equal(page.doc.activeElement.attrs.id, 'my-empty-title');
});

test('the empty state has one button, to add a medicine on the home page, and is not an error', async () => {
  const page = await myPage({storage: storageOf(), files: filesOf()});
  const text = textOf(page);
  assert.match(text, /You have not added any medicines yet/);
  assert.match(text, /the browser asks the site host for their public package data files/);
  assert.deepEqual(page.doc.roots.my.all(e => e.tagName === 'A').map(e => [e.attrs.href, e.textContent]), [['index.html', 'Add a medicine']]);
  assert.equal(page.doc.roots.my.all(e => e.attrs.role === 'alert').length, 0);
  assert.doesNotMatch(text, /Could not|error|Error/);
  assert.equal(page.doc.roots.my.all(e => e.className === 'state').length, 0);
  assert.equal(buttonsWith(page, 'Remove all').length, 0, 'nothing to remove');
  assert.equal(page.requests.filter(u => u.startsWith('p/')).length, 0, 'no data file is needed when nothing is followed');
});

test('Remove all asks on the page (no confirm() dialog), can be cancelled, and removes the stored value', async () => {
  const storage = withStorage(SEED.slice(0, 2), []);
  const page = await myPage({storage, files: filesOf()});
  button(page, 'my-remove-all').click();
  assert.match(textOf(page), /Remove every medicine from this device\?/);
  assert.equal(page.doc.activeElement.attrs.id, 'my-remove-yes');
  button(page, 'my-remove-no').click();
  assert.equal(saved(storage).items.length, 2);
  assert.equal(page.doc.activeElement.attrs.id, 'my-remove-all');
  button(page, 'my-remove-all').click();
  button(page, 'my-remove-yes').click();
  assert.equal(storage.map.has(KEY), false);
  assert.match(textOf(page), /You have not added any medicines yet/);
});

// ---- the names that were added on the home page (site/boxes.js; tests/test_boxes_page.cjs has the boxes themselves)

const NAMES = 'sr-names-v1';
const nameFiles = () => ({'current.json': {snapshot_date: DAY1, generated_at: 'B1', source_metadata: {}, events: [ev('999991', {name: 'Estradot', atc: 'G03CA03'})]},
  'boxes.json': {v: 1, snapshot_date: DAY1, generated_at: 'B1', forms: [['laastari', 'patch']], unresolved: [], pages: {G03CA03: ['estradioli', 'estradiol', '', 0, [], [['Estradot', 0, '50 mikrog/24 h', '10', ['999991']]], []]}}});
const withNames = (storage, ...list) => { storage.map.set(NAMES, JSON.stringify({v: 1, items: list.map(name => ({atc: 'G03CA03', name, strength: ''}))})); return storage; };

test('the names of the home page have their boxes here too, also when no package is followed', async () => {
  const alone = await myPage({storage: withNames(storageOf(), 'Estradot'), files: nameFiles()});
  assert.match(alone.doc.nameBoxes.at(-1), /Estradot[\s\S]*1 of 2 on the list/);
  assert.doesNotMatch(faceOf(alone), /You have not added any medicines yet/);
  assert.match(faceOf(alone), /^My medicines\nNot on the list does not mean that a pharmacy has it\./);
  const both = await myPage({storage: withNames(withStorage(SEED.slice(0, 2), []), 'Estradot'), files: {...filesOf(), ...nameFiles()}});
  assert.equal(boxesOf(both).length, 2);
  assert.match(both.doc.nameBoxes.at(-1), /Estradot/);
  // The number of all medicines is not said: a change of a name is not looked for.
  assert.match(faceOf(both), /^News on 2 medicines\n/);
  assert.deepEqual(both.doc.htmlWrites, []);
});

test('a name saved with two spellings of one form is one box when the file has loaded', async () => {
  const forms = [['injektio-/infuusioneste, liuos', 'Solution for injection/infusion'], ['tabletti', 'Tablet']], other = ['injektio/infuusioneste, liuos', forms[0][1]], storage = storageOf();
  storage.map.set(NAMES, JSON.stringify({v: 1, items: [forms[0], other, forms[1]].map(form => ({atc: 'G03CA03', name: 'Estradot', strength: '', form}))}));
  const files = nameFiles(); files['boxes.json'].forms = forms; files['boxes.json'].pages.G03CA03[5] = [['Estradot', 0, '50 mg', '1', ['999991']], ['Estradot', 1, '50 mg', '0']];
  const html = (await myPage({storage, files})).doc.nameBoxes.at(-1);
  assert.equal(html.match(/data-bx-open=/g).length, 2, html);
});

test('without names the page asks for no file of the boxes', async () => {
  const page = await myPage({storage: withStorage(SEED.slice(0, 2), []), files: filesOf()});
  assert.equal(page.requests.includes('boxes.json'), false);
  assert.deepEqual(page.doc.nameBoxes, []);
});

test('names that cannot be read are said and stay as they are, and a list with boxes has the way to add another', async () => {
  const map = new Map([['sr-names-v1', '{"v":2}']]), broken = await myPage({storage: storageOf(map), files: filesOf()});
  assert.match(textOf(broken), /The medicines you added could not be read/);
  assert.equal(map.get('sr-names-v1'), '{"v":2}');
  assert.equal(buttonsWith(broken, 'Remove all').length, 1);
  const page = await myPage({storage: storageOf(new Map([['sr-names-v1', JSON.stringify({v: 1, items: [{atc: 'G03CA03', name: 'Estradot', strength: ''}]})]])), files: filesOf()});
  assert.deepEqual(page.doc.roots.my.all(e => e.tagName === 'A' && e.attrs.href === 'index.html').map(e => e.textContent), ['Add a medicine']);
});

test('Remove all also removes the names, and a name can be removed on its own', async () => {
  const storage = withNames(withStorage(SEED.slice(0, 1), []), 'Estradot', 'Marevan'), page = await myPage({storage, files: {...filesOf(), ...nameFiles()}});
  const list = page.doc.roots.my.all(e => e.className === 'my-boxes')[0], tap = {dataset: {bxRemove: 'G03CA03|marevan|'}};
  for (const fn of list.listeners.click) fn({target: {closest: () => tap}});
  assert.deepEqual(JSON.parse(storage.map.get(NAMES)).items.map(x => x.name), ['Estradot']);
  button(page, 'my-remove-all').click(); button(page, 'my-remove-yes').click();
  assert.equal(storage.map.has(NAMES), false); assert.equal(storage.map.has(KEY), false);
  assert.match(faceOf(page), /You have not added any medicines yet/);
});

// ---- load failures

test('a data file that is missing (404), has the wrong shape, or fails (network) gives "Could not check now" and no change', async () => {
  const wrong = [
    ['404', {}], ['network', {'p/11.json': 'network'}], ['not an object', {'p/11.json': [1, 2]}], ['events missing', {'p/11.json': {snapshot_date: DAY1}}], ['events not a list', {'p/11.json': {snapshot_date: DAY1, events: {}}}],
    ['bad date', {'p/11.json': shardOf([ev('111111')], '2026-02-30')}], ['no date', {'p/11.json': {events: [ev('111111')]}}], ['event not an object', {'p/11.json': shardOf([ev('111111'), 'x'])}],
    ['event without number', {'p/11.json': shardOf([ev('111111'), {name: 'x'}])}], ['bad estimate', {'p/11.json': shardOf([ev('111111', {EndingDate: 'soon'})])}], ['bad removed_on', {'p/11.json': shardOf([ev('111111', {removed_on: 5})])}]];
  for (const [label, files] of wrong) {
    const storage = withStorage([item('111111', {listed: false, end: null})], [{vnr: '111111', kind: 'estimate', date: '2026-11-25', from: '2026-12-01', to: '2026-12-15'}].map(p => ({...p, vnr: '111111'})));
    const before = storage.map.get(KEY);
    const page = await myPage({storage, files: {'source.json': {snapshot_date: DAY1, generated_at: 'B1', source_metadata: {}}, ...files}});
    assert.match(textOf(page), /Could not check now/, label);
    assert.doesNotMatch(textOf(page), /On Fimea’s shortage list|Not on Fimea’s shortage list/, label);
    assert.equal(storage.map.get(KEY), before, `${label}: nothing written, the saved state and the earlier change are kept`);
    assert.match(textOf(page), /Package 111111/, label);
    assert.equal(stops(page), 1, label);
  }
});

test('a package that is not in the archive says so and can still be unfollowed', async () => {
  const storage = withStorage([item('777711')], []);
  const page = await myPage({storage, files: filesOf({'p/11.json': SHARD_FILES})});
  assert.match(textOf(page), /Not found in the archive/);
  assert.doesNotMatch(textOf(page), /Could not check now/);
  assert.deepEqual(linksOf(page), []);
  assert.equal(saved(storage).pending.length, 0);
  button(page, 'my-remove-all').click(); button(page, 'my-remove-yes').click();
  assert.equal(storage.map.has(KEY), false);
  const again = withStorage([item('777711')], []);
  const page2 = await myPage({storage: again, files: filesOf()});
  stopFollowing(page2, '777711');
  assert.deepEqual(saved(again).items, []);
});

test('one request for each distinct data file, and nothing but the own data files', async () => {
  const storage = withStorage([item('111111'), item('222211'), item('333311'), item('444422'), item('555522')], []);
  const page = await myPage({storage, files: filesOf()});
  assert.deepEqual(page.requests.filter(u => u.startsWith('p/')).sort(), ['p/11.json', 'p/22.json']);
  assert.ok(page.requests.every(u => /^(p\/\d\d|source|current)\.json$/.test(u)), page.requests.join());
  const home = makePage({page: 'x', storage, files: filesOf()});
  home.add('pt-my-badge', {hidden: true});
  load(home, ['i18n.js', 'lib.js', 'words.js', 'boxes.js', 'patient.js']);
  home.run('checkFollowed()'); await settle();
  assert.deepEqual(home.requests.filter(u => u.startsWith('p/')).sort(), ['p/11.json', 'p/22.json']);
});

test('My medicines says that an added medicine could not be read, and shows no box of all forms for it', async () => {
  const bad = {atc: 'G03CA03', name: 'Estradot', strength: '', form: ['bad']}, good = {atc: 'G03CA03', name: 'Estradot', strength: ''};
  for (const language of ['en', 'fi']) {
    const open = async items => { const map = new Map([[NAMES, JSON.stringify({v: 1, items})]]), page = await myPage({storage: storageOf(map), files: nameFiles(), language}); return [page, map, page.run(`copy.${language}`)]; };
    const [alone, map, t] = await open([bad]);
    assert.ok(faceOf(alone).includes(t.myNamesCorrupt) && !alone.doc.nameBoxes.join('').includes('Estradot'), faceOf(alone));
    assert.equal(map.get(NAMES), JSON.stringify({v: 1, items: [bad]}), 'the saved text stays');
    const [some] = await open([bad, good]);
    assert.ok(faceOf(some).includes(t.myNamesPart) && !faceOf(some).includes(t.myNamesCorrupt) && some.doc.nameBoxes.join('').includes('Estradot'), faceOf(some));
    // The same medicine twice, and no medicine at all, are no damage.
    for (const items of [[good, good], []]) { const [page] = await open(items); assert.ok(!faceOf(page).includes(t.myNamesPart) && !faceOf(page).includes(t.myNamesCorrupt), faceOf(page)); }
  }
});

// ---- corrupt, blocked and full storage

test('a corrupt value reads as empty and is not overwritten until the visitor acts', async () => {
  for (const bad of ['not json', '{"v":2,"items":[],"pending":[]}']) {
    const storage = storageOf(new Map([[KEY, bad]]));
    const page = await myPage({storage, files: filesOf()});
    assert.equal(storage.map.get(KEY), bad);
    assert.match(textOf(page), /The saved list could not be read/);
    assert.match(textOf(page), /You have not added any medicines yet/);
    // Storing the comparison writes nothing (there is nothing to compare).
    page.run('storeChanges(new Map())'); page.run('markSeen()');
    assert.equal(storage.map.get(KEY), bad);
    // The visitor acts (follows a package): now it is replaced by a valid value.
    page.run(`updateFollow(({items, pending}) => ({items: items.concat(${JSON.stringify(item('111111'))}), pending}))`);
    assert.deepEqual(saved(storage), {v: 1, items: [item('111111')], pending: []});
  }
  // "Remove all" on a corrupt value clears it.
  const storage = storageOf(new Map([[KEY, 'not json']]));
  const page = await myPage({storage, files: filesOf()});
  button(page, 'my-remove-all').click(); button(page, 'my-remove-yes').click();
  assert.equal(storage.map.has(KEY), false);
});

test('with storage blocked the page explains it, offers the home page and breaks nothing', async () => {
  const page = await myPage({storage: storageOf(new Map(), {blocked: true}), files: filesOf()});
  const text = textOf(page);
  assert.match(text, /This browser does not let the site save a list on this device/);
  assert.equal(page.doc.roots.my.all(e => e.tagName === 'A' && e.attrs.href === 'index.html').length, 1);
  assert.equal(buttonsWith(page, 'Remove all').length, 0);
  assert.doesNotMatch(text, /Could not check now|You do not follow/);
  assert.equal(page.requests.filter(u => u.startsWith('p/')).length, 0);
});

test('a full storage shows a short message on the page and keeps the list', async () => {
  const storage = withStorage(SEED.slice(0, 3), [], {full: true});
  const page = await myPage({storage, files: filesOf()});
  assert.equal(saved(storage).pending.length, 0, 'nothing could be written');
  stopFollowing(page, '111111');
  assert.match(textOf(page), /Could not save on this device/);
  assert.equal(saved(storage).items.length, 3);
  assert.equal(page.doc.roots.my.all(e => e.attrs.role === 'alert').length, 1);
});

// ---- text is only ever text

test('names and companies from a data file are inserted as text: no element is created from them', async () => {
  const hostile = '<img src=x onerror=alert(1)>';
  const shard = shardOf([ev('111111', {name: hostile, strength: '<b>5 mg</b>', Company: '<script>alert(2)</script>', pack_label: {en: '<svg onload=alert(3)>', fi: 'x'}}), ev('333333', {name: hostile, EndingDate: '2027-03-01'})]);
  const storage = withStorage([item('111111', {listed: false, end: null}), item('333333', {end: '2027-01-31'})], []);
  const page = await myPage({storage, files: {'p/11.json': shard, 'p/33.json': shard, 'source.json': {snapshot_date: DAY1, generated_at: 'B1', source_metadata: {}}}});
  const root = page.doc.roots.my;
  assert.ok(faceOf(page).includes(hostile), 'the text is shown as text');
  boxOf(page, '111111').click();
  assert.ok(faceOf(page).includes('<script>alert(2)</script>'));
  assert.equal(root.all(e => ['IMG', 'SCRIPT'].includes(e.tagName)).length, 0, 'no element came from the data'); assert.equal(root.all(e => e.tagName === 'B').length, 2, 'one name for each box');
  assert.equal(root.all(e => e.tagName === 'SVG').length, 0);
  // The page writes no markup at all.
  assert.deepEqual(page.doc.htmlWrites, []);
  // Attributes that carry data (link, label) are set as attributes, not as markup.
  const label = root.all(e => e.tagName === 'BUTTON' && e.attrs['aria-label'])[0].attrs['aria-label'];
  assert.ok(label.includes(hostile));
  // The code of the page never assigns data to innerHTML.
  assert.doesNotMatch(read('my.js'), /innerHTML|insertAdjacentHTML|outerHTML/);
});

// ---- two tabs

test('another tab changing the list: the open page re-reads on the storage event and on focus', async () => {
  const map = new Map([[KEY, stored([item('111111')], [])]]);
  const files = filesOf();
  const a = await myPage({storage: storageOf(map), files});
  assert.equal(stops(a), 1);
  // Tab B follows a second package and unfollows nothing.
  const b = makePage({page: 'x', storage: storageOf(map)});
  load(b, ['i18n.js', 'lib.js']);
  b.run(`updateFollow(({items, pending}) => ({items: items.concat(${JSON.stringify(item('333333', {end: '2027-01-31'}))}), pending}))`);
  a.fire('storage', {key: 'other'});
  await settle();
  assert.equal(stops(a), 1, 'a change of another key is ignored');
  a.fire('storage', {key: KEY}); await settle();
  assert.equal(stops(a), 2);
  assert.match(textOf(a), /Gamma/);
  assert.match(textOf(a), /Estimate changed from 31 Jan 2027 to 1 Mar 2027/);
  // Tab B removes everything; the window of tab A gets focus.
  map.delete(KEY);
  a.fire('focus'); await settle();
  assert.match(textOf(a), /You have not added any medicines yet/);
  // Storage cleared with storage.clear() fires an event with key null.
  map.set(KEY, stored([item('444444')], [])); a.fire('storage', {key: null}); await settle();
  assert.equal(stops(a), 1);
});

test('a write made while another tab changed the list does not lose that change (read, change, write)', () => {
  const map = new Map([[KEY, stored([item('111111', {listed: false, end: null})], [])]]);
  const a = makePage({page: 'x', storage: storageOf(map)});
  load(a, ['i18n.js', 'lib.js']);
  const views = a.run(`new Map([['111111', followView('111111', ${JSON.stringify(SHARD_FILES)})]])`);
  // Tab B follows another package after tab A read its list and before tab A stores what it found.
  map.set(KEY, stored([item('111111', {listed: false, end: null}), item('333333')], []));
  a.run('storeChanges').call(null, views);
  const s = JSON.parse(map.get(KEY));
  assert.deepEqual(s.items.map(x => x.vnr), ['111111', '333333']);
  assert.deepEqual(s.pending.map(x => [x.vnr, x.kind]), [['111111', 'entered']]);
  // And an unfollow in tab B is not undone by a late result for that package.
  map.set(KEY, stored([item('333333')], []));
  a.run('storeChanges').call(null, views);
  assert.deepEqual(JSON.parse(map.get(KEY)).items.map(x => x.vnr), ['333333']);
  assert.deepEqual(JSON.parse(map.get(KEY)).pending, []);
});

// ---- the Follow button on the medicine page

function medicinePage(storage, snapshot = shardOf([ev('111111', {name: 'Alpha'})]), build = 'B1') {
  const page = makePage({page: 'x', storage});
  for (const id of ['follow-btn', 'follow-word', 'follow-form', 'follow-note', 'follow-link']) page.add(id);
  page.doc.roots['follow-btn'].appendChild(page.doc.roots['follow-word']);
  page.doc.roots['follow-link'].hidden = true;
  load(page, ['i18n.js', 'lib.js', 'medicine.js']);
  page.run(`vnr = '111111'; shard = ${JSON.stringify(snapshot)}; followBuildId = ${JSON.stringify(build)}`);
  return page;
}

test('Follow button: follow, following, unfollow; saves only the number and the state', () => {
  const storage = storageOf();
  const page = medicinePage(storage);
  const btn = page.doc.roots['follow-btn'], note = page.doc.roots['follow-note'], link = page.doc.roots['follow-link'];
  page.run('syncFollow()');
  assert.equal(btn.textContent, 'Follow this package'); assert.equal(btn.attrs['aria-pressed'], 'false'); assert.equal(btn.disabled, false);
  assert.equal(note.textContent, 'Saved in this browser, no account. The browser requests public package data based on your list.'); assert.equal(link.hidden, true);
  page.run('toggleFollow()');
  assert.equal(btn.textContent, 'Following'); assert.equal(btn.attrs['aria-pressed'], 'true'); assert.equal(link.hidden, false);
  const s = saved(storage);
  assert.equal(s.items.length, 1);
  // The parts that the file does not tell (here the market) are left out, and filled in later without a change.
  assert.deepEqual(Object.keys(s.items[0]).sort(), ['alone', 'end', 'listed', 'seen', 'since', 'vnr']);
  assert.deepEqual([s.items[0].vnr, s.items[0].listed, s.items[0].end, s.items[0].seen], ['111111', true, '2027-01-31', DAY1]);
  assert.ok(!storage.map.get(KEY).includes('Alpha') && !storage.map.get(KEY).includes('Company'), 'no name or text is stored');
  page.run('toggleFollow()');
  assert.equal(btn.textContent, 'Follow this package'); assert.equal(link.hidden, true);
  assert.deepEqual(saved(storage), {v: 1, items: [], pending: []});
  const full = storageOf(), told = medicinePage(full, {...shardOf([ev('111111', {name: 'Alpha', impact: 'no_alternative'})]), packs: {'111111': ['Alpha', '', '', '', 'N05AH04', '2027-01-01', 0, '']}});
  told.run('toggleFollow()');
  const {since, ...first} = saved(full).items[0]; assert.deepEqual(first, {vnr: '111111', listed: true, end: '2027-01-31', seen: DAY1, alone: true, leaves: '2027-01-01', gone: false});
  // A package that left the list is followed as "not listed"; Finnish text.
  const gone = medicinePage(storageOf(), shardOf([ev('111111', {removed_on: '2026-11-30', last_seen: '2026-11-29'})]));
  gone.run('toggleFollow()');
  assert.deepEqual([saved(gone.ctx.localStorage).items[0].listed, saved(gone.ctx.localStorage).items[0].end], [false, null]);
  gone.run("language = 'fi'; syncFollow()");
  assert.equal(gone.doc.roots['follow-btn'].textContent, 'Seuraat');
});

test('Follow button: a package followed under another of its numbers is followed, and stops under all of them', () => {
  const storage = withStorage([item('999999')], []), page = medicinePage(storage, shardOf([ev('111111', {package_vnr: '222222', package_aliases: ['111111', '999999']})]));
  page.run('syncFollow()'); assert.equal(page.doc.roots['follow-btn'].textContent, 'Following');
  page.run('toggleFollow()'); assert.deepEqual(saved(storage).items, []); page.run('toggleFollow()'); assert.deepEqual(saved(storage).items.map(x => x.vnr), ['111111']);
});

test('Follow button: disabled with a message when storage is blocked or full, and at 50 packages', () => {
  const blocked = medicinePage(storageOf(new Map(), {blocked: true}));
  blocked.run('syncFollow()');
  assert.equal(blocked.doc.roots['follow-btn'].disabled, true);
  assert.match(blocked.doc.roots['follow-note'].textContent, /does not let the site save a list on this device/);
  blocked.run('toggleFollow()');   // never throws
  const full = medicinePage(storageOf(new Map(), {full: true}));
  full.run('syncFollow()'); assert.equal(full.doc.roots['follow-btn'].disabled, false);
  full.run('toggleFollow()');
  assert.equal(full.doc.roots['follow-btn'].disabled, true);
  assert.equal(full.doc.roots['follow-btn'].textContent, 'Follow this package');
  assert.match(full.doc.roots['follow-note'].textContent, /Could not save on this device/);
  const fifty = Array.from({length: 50}, (_, i) => item(String(200000 + i)));
  const limit = medicinePage(withStorage(fifty, []));
  limit.run('syncFollow()'); limit.run('toggleFollow()');
  assert.match(limit.doc.roots['follow-note'].textContent, /up to 50 packages/);
  assert.equal(saved(limit.ctx.localStorage).items.length, 50);
});

test('Follow button follows the list when another tab changes it', () => {
  const map = new Map();
  const page = medicinePage(storageOf(map));
  page.run('syncFollow()');
  assert.equal(page.doc.roots['follow-btn'].textContent, 'Follow this package');
  map.set(KEY, stored([item('111111')], []));
  page.run('syncFollow()');
  assert.equal(page.doc.roots['follow-btn'].textContent, 'Following');
  map.set(KEY, 'broken');
  page.run('syncFollow()');
  assert.equal(page.doc.roots['follow-btn'].textContent, 'Follow this package');
  assert.equal(map.get(KEY), 'broken', 'reading never overwrites');
});

test('the markup of the button has the one short line and the link', () => {
  const page = medicinePage(storageOf());
  const html = page.run('followMarkup()');
  assert.match(html, /<button type="button" class="link-btn follow-btn" id="follow-btn" aria-pressed="false" data-name="Alpha 10.mg, 30\u00a0tablets"><span id="follow-word">Follow this package<\/span><small id="follow-form" class="sr-only">Tablet<\/small><\/button>/);
  assert.match(html, /Saved in this browser, no account\. The browser requests/);
  assert.match(html, /<a class="follow-link" id="follow-link" href="my\.html" hidden>My medicines<\/a>/);
});

// ---- the badge on the home page

function homePage(storage, files = filesOf()) {
  const page = makePage({page: 'x', storage, files});
  page.add('pt-my-badge', {hidden: true});
  load(page, ['i18n.js', 'lib.js', 'words.js', 'boxes.js', 'patient.js']);
  return page;
}
test('home badge: "N changes" only when something is followed and has changes', async () => {
  const badge = page => page.doc.roots['pt-my-badge'];
  const none = homePage(storageOf());
  none.run('followBadge()'); assert.equal(badge(none).hidden, true); assert.equal(badge(none).textContent, '');
  const quiet = homePage(withStorage([item('111111')], []));
  quiet.run('followBadge()'); assert.equal(badge(quiet).hidden, true);
  const one = homePage(withStorage([item('111111')], [{vnr: '111111', kind: 'left', date: DAY1, from: null, to: null}]));
  one.run('followBadge()'); assert.equal(badge(one).hidden, false); assert.equal(badge(one).textContent, '1 change');
  const two = homePage(withStorage([item('111111'), item('222222')], [{vnr: '111111', kind: 'left', date: DAY1, from: null, to: null}, {vnr: '222222', kind: 'left', date: DAY1, from: null, to: null}]));
  two.run('followBadge()'); assert.equal(badge(two).textContent, '2 changes');
  two.run("language = 'fi'; followBadge()"); assert.equal(badge(two).textContent, '2 muutosta');
  // Corrupt or blocked storage: no badge.
  const corrupt = homePage(storageOf(new Map([[KEY, 'x']]))); corrupt.run('followBadge()'); assert.equal(badge(corrupt).hidden, true);
  const blocked = homePage(storageOf(new Map(), {blocked: true})); blocked.run('followBadge()'); assert.equal(badge(blocked).hidden, true);
  // The check on the home page finds the changes and shows the badge.
  const storage = withStorage([item('111111', {listed: false, end: null}), item('222222')], []);
  const page = homePage(storage);
  page.run('checkFollowed()'); await settle();
  assert.equal(saved(storage).pending.length, 2);
  assert.equal(badge(page).hidden, false); assert.equal(badge(page).textContent, '2 changes');
  // A failing data file keeps the badge as it was.
  const bad = homePage(withStorage([item('111111')], [{vnr: '111111', kind: 'left', date: DAY1, from: null, to: null}]), {});
  bad.run('followBadge(); checkFollowed()'); await settle();
  assert.equal(badge(bad).textContent, '1 change');
});

// ---- words

const BANNED_EN = [String.raw`\bavailab\w*`, String.raw`\bin stock\b`, String.raw`\bsuppl(y|ied|ies|ier)\w*`, String.raw`\bshortage ended\b`, String.raw`\bresolved\b`, String.raw`\bback on the market\b`, String.raw`\bsafe\w*`, String.raw`\bsubstitut\w*`, String.raw`\bended\b`, String.raw`\bfragile\b`].map(p => new RegExp(p, 'i'));
const BANNED_FI = [String.raw`\bsaatavilla\b`, String.raw`\bsaatavuus\b`, String.raw`\bvarastossa\b`, String.raw`\bvarasto\w*`, String.raw`\btoimitu\w*`, String.raw`\bturvall\w*`, String.raw`\bkorva\w*`, String.raw`\bratkenn\w*`, String.raw`\bloppu\w*`, String.raw`\btakaisin markkinoilla\b`].map(p => new RegExp(p, 'i'));
// The one sentence of a package that left the list (copy.myOff, copy.myChLeft) may name supply, because it says that leaving the list does not show it.
const LEFT_LINE = /This does not show that supply has returned\.|Tämä ei osoita, että saatavuus on palautunut\./g;
const violates = (text, list) => list.some(r => r.test(text.replace(LEFT_LINE, '')));
const NEW_KEY = /^(follow[A-Z]|my[A-Z]|ptGoMy|title_my$|desc_my$)/;
const SAMPLES = [['1 Dec 2026'], ['31 Oct 2026', '31 Dec 2026'], ['no estimate', '1 Mar 2027'], [1], [2], [7], ['Alpha 10 mg'], ['111111']];
function newTexts(page, lang) {
  const t = page.run(`copy.${lang}`), out = [];
  for (const key of Object.keys(t).filter(k => NEW_KEY.test(k))) {
    if (typeof t[key] === 'string') { out.push([key, t[key]]); continue; }
    const args = t[key].length === 2 ? [SAMPLES[1], SAMPLES[2]] : t[key].length === 1 ? SAMPLES.filter(a => a.length === 1) : null;
    assert.ok(args, `${lang} ${key}: arguments`);
    for (const a of args) out.push([key, t[key](...a)]);
  }
  return out;
}

test('every new string has English and Finnish text under the same key', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const keys = lang => Object.keys(page.run(`copy.${lang}`)).filter(k => NEW_KEY.test(k)).sort();
  assert.deepEqual(keys('en'), keys('fi'));
  assert.ok(keys('en').length >= 40);
  for (const lang of ['en', 'fi']) for (const [key, text] of newTexts(page, lang)) assert.ok(text && text.length > 1, `${lang} ${key}`);
});

test('no new English or Finnish text uses a banned word (real word boundaries)', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  for (const [lang, list] of [['en', BANNED_EN], ['fi', BANNED_FI]]) {
    const texts = newTexts(page, lang);
    assert.ok(texts.length > 45);
    for (const [key, text] of texts) assert.equal(violates(text, list), false, `${lang} ${key}: ${text}`);
  }
});

test('the banned word scan fails on "available" and the other banned words, and only on whole words', () => {
  for (const w of ['The medicine is available.', 'Availability', 'unavailable data is available', 'supply', 'supplied', 'Back in stock', 'shortage ended', 'resolved', 'back on the market', 'safe', 'safely', 'substitute', 'Substitution']) assert.ok(violates(w, BANNED_EN), w);
  for (const w of ['saatavilla', 'saatavuus', 'varastossa', 'toimitus', 'turvallinen', 'korvaava', 'ratkennut', 'loppunut']) assert.ok(violates(w, BANNED_FI), w);
  for (const w of ['Not on Fimea’s shortage list', 'Could not check now', 'found in the data', 'unsafe', 'saatavuushäiriölistalla']) assert.equal(violates(w, [...BANNED_EN, ...BANNED_FI]), false, w);
  // The patterns are raw strings with \b, so a banned word that only appears inside another word is not matched by accident.
  assert.ok(BANNED_EN.every(r => /^\\b/.test(r.source)) && BANNED_FI.every(r => /^\\b/.test(r.source)));
  assert.equal(violates('unavailable', BANNED_EN), false);
});

test('the new kinds of change and a package that was never on the list have their own words, in both languages', async () => {
  const row = (name, leaves, gone = 0) => [name, '500 mg', '30 tablets', '30 tablettia', 'N02BE01', leaves, gone, ''];
  const file = {...shardOf([ev('111111', {name: 'Alpha', impact: 'no_alternative'}), ev('222211', {name: 'Beta', impact: 'substitute'})]), packs: {'111111': row('Alpha', '2027-02-01'), '222211': row('Beta', ''), '333311': row('Gamma', '2026-11-30', 1), '444411': row('Delta', '')}};
  const market = {leaves: null, gone: false};
  const seed = [item('111111', {alone: false, leaves: '2027-01-01', gone: false}), item('222211', {alone: true, leaves: '2027-01-01', gone: false}), item('333311', {listed: false, end: null, alone: null, ...market}), item('444411', {listed: false, end: null, alone: null, ...market})];
  const show = async language => { const page = await myPage({storage: withStorage(seed, []), files: filesOf({'p/11.json': file}), language}); return [page, textOf(page).replace(/[\u00a0\u202f]/g, ' ')]; };
  const [page, en] = await show('en'), [, fi] = await show('fi');
  for (const text of ['In the capture of 1 Dec 2026, no interchangeable package is outside Fimea’s list any more.', 'Leaves the market on 1 Feb 2027 (earlier date: 1 Jan 2027)', 'In the capture of 1 Dec 2026, there is an interchangeable package outside Fimea’s list. This does not mean that a pharmacy has it.',
    'Fimea’s register no longer has a date of leaving the market (it was 1 Jan 2027)', 'Left the market on 30 Nov 2026', 'Not on Fimea’s shortage list in the capture of 1 Dec 2026. This does not mean that a pharmacy has it.']) assert.ok(en.includes(text), text);
  for (const text of ['Tilannekuvassa 1.12.2026 Fimean listan ulkopuolella ei ole enää vaihtokelpoista pakkausta.', 'Poistuu kaupasta 1.2.2027 (aiempi päivä: 1.1.2027)', 'Fimean rekisterissä ei ole enää päivää, jona pakkaus poistuu kaupasta (se oli 1.1.2027)', 'Poistui kaupasta 30.11.2026']) assert.ok(fi.includes(text), text);
  for (const [text, list] of [[en, BANNED_EN], [fi, BANNED_FI]]) assert.equal(violates(text, list), false, text);
  // Its name and pack size come from the register, and its link opens the page of the medicine.
  assert.match(en, /Delta 500 mg.*30 tablets/); assert.deepEqual(linksOf(page).sort(), ['medicine.html?vnr=111111', 'medicine.html?vnr=222211', 'substance.html?atc=N02BE01&vnr=333311', 'substance.html?atc=N02BE01&vnr=444411']);
  assert.doesNotMatch(en, /Not found in the archive/);
});

test('every text that says a followed package is off the list also says that this does not show that supply returned', () => {
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const line = {en: 'This does not show that supply has returned.', fi: 'Tämä ei osoita, että saatavuus on palautunut.'};
  for (const lang of ['en', 'fi']) for (const key of ['myOff', 'myChLeft']) assert.ok(page.run(`copy.${lang}.${key}('1 Dec 2026')`).endsWith(line[lang]), `${lang} ${key}`);
  // A package that was never on the list, and another package that is off it: neither is a stock statement.
  for (const key of ['myNever', 'myChOther']) { assert.match(page.run(`copy.en.${key}('1 Dec 2026')`), /This does not mean that a pharmacy has it\.$/); assert.match(page.run(`copy.fi.${key}('1.12.2026')`), /ei tarkoita, että (pakkausta|sitä) on apteekissa\.$/); }
});

test('everything the page prints, in both languages and every state, passes the scan', async () => {
  for (const lang of ['en', 'fi']) {
    const list = lang === 'en' ? BANNED_EN : BANNED_FI;
    const states = [
      [withStorage(SEED, []), filesOf({'p/55.json': 'network'})], [storageOf(), filesOf()], [storageOf(new Map(), {blocked: true}), filesOf()], [storageOf(new Map([[KEY, 'x']])), filesOf()], [withStorage([item('777711')], []), filesOf()]];
    for (const [storage, files] of states) {
      const page = await myPage({storage, files, language: lang});
      page.doc.roots.my.all(e => e.tagName === 'BUTTON' && e.attrs.id === 'my-remove-all').forEach(b => b.click());
      const text = textOf(page).replace(/Alpha|Beta|Gamma|Delta/g, '');
      assert.equal(violates(text, list), false, `${lang}: ${text}`);
      assert.ok(!/\bavailab|\bstock\b|\bsupply\b/i.test(text.replace(LEFT_LINE, '')), text);
    }
  }
});

// ---- the page is registered, without touching the data

test('the page has the one h1, is not in the main menu, and the built text equals the English text of i18n', () => {
  const {execFileSync} = require('node:child_process');
  const pages = JSON.parse(execFileSync('python', ['-c', "import json,sys;sys.path.insert(0,'scripts');from pages import render_pages;print(json.dumps(render_pages(749)))"], {encoding: 'utf8'}));
  const html = pages['my.html'];
  assert.equal((html.match(/<h1/g) || []).length, 1);
  assert.match(html, /<script src="assets\/my\.[0-9a-f]{10}\.js" defer><\/script>/);
  const nav = html.slice(html.indexOf('<nav class="nav"'), html.indexOf('</nav>'));
  assert.equal((nav.match(/<a /g) || []).length, 6); assert.equal(/my\.html/.test(nav), false);
  assert.equal(/my\.html/.test(html.slice(html.indexOf('<footer'))), false);
  const page = makePage({page: 'x', storage: storageOf()});
  load(page, ['i18n.js', 'lib.js']);
  const en = page.run('copy.en');
  assert.match(html, new RegExp(`<title>${en.title_my.replace(/\|/g, '\\|')}</title>`));
  for (const key of ['myTitle', 'myLead', 'myLoading']) assert.ok(html.includes(`data-i18n="${key}">${en[key]}<`), key);
  assert.ok(pages['index.html'].includes(`data-i18n="ptGoMyText">${en.ptGoMyText}<`));
});

// ======== Review of PR 50 (four blockers): every reproduction is a test ========

const oneShard = (events, over = {}) => ({...shardOf(events), ...over});
const base = (extra = {}) => ({'source.json': {snapshot_date: DAY1, generated_at: 'B1', source_metadata: {}}, ...extra});

// ---- 1. stale or mixed responses must not make false changes

test('1a. a 27 Nov file against a 30 Nov baseline is "could not check": no comparison, nothing written', async () => {
  const old = oneShard([ev('111111', {name: 'Alpha'})], {snapshot_date: '2026-11-27'});
  const storage = withStorage([item('111111', {listed: false, end: null, seen: '2026-11-30', since: '2026-11-25'})], []);
  const before = storage.map.get(KEY);
  const page = await myPage({storage, files: base({'p/11.json': old})});
  assert.match(textOf(page), /Could not check now/);
  assert.doesNotMatch(textOf(page), /Now on Fimea’s list|changed|On Fimea’s shortage list/);
  assert.equal(storage.map.get(KEY), before);
  // The same file with a date that is not older than the baseline is compared (control).
  const same = oneShard([ev('111111', {name: 'Alpha'})], {snapshot_date: '2026-11-30'});
  const ok = await myPage({storage: withStorage([item('111111', {listed: false, end: null, seen: '2026-11-30'})], []), files: base({'p/11.json': same})});
  assert.match(textOf(ok), /Now on Fimea’s list \(capture of 30 Nov 2026\)/);
});

test('1b. two tabs: a delayed older response arriving after a newer one was marked seen writes nothing', async () => {
  const storage = withStorage([item('111111', {listed: true, end: '2027-01-31', seen: '2026-11-20'})], []);
  let release;
  const later = new Promise(r => { release = r; });
  const home = homePage(storage, base({'p/11.json': {later}}));
  home.run('checkFollowed()'); await settle();
  // Meanwhile another tab saw the 1 Dec file and marked it as seen.
  storage.map.set(KEY, stored([item('111111', {listed: true, end: '2027-01-31', seen: '2026-12-01'})], []));
  // The old (27 Nov) answer, in which the package was not listed, arrives now.
  release(oneShard([ev('111111', {removed_on: '2026-11-26', last_seen: '2026-11-25'})], {snapshot_date: '2026-11-27'}));
  await settle();
  assert.deepEqual(saved(storage), {v: 1, items: [item('111111', {seen: '2026-12-01'})], pending: []});
  assert.equal(home.doc.roots['pt-my-badge'].hidden, true);
  // The same through storeChanges directly: an older view never writes, and a stale pending entry is dropped.
  const page = makePage({page: 'x', storage: withStorage([item('111111', {seen: '2026-12-01'})], [{vnr: '111111', kind: 'left', date: '2026-11-27', from: '2027-01-31', to: null}])});
  load(page, ['i18n.js', 'lib.js']);
  const views = page.run(`new Map([['111111', followView('111111', ${JSON.stringify(oneShard([ev('111111', {removed_on: '2026-11-26', last_seen: '2026-11-25'})], {snapshot_date: '2026-11-27'}))})]])`);
  page.run('storeChanges').call(null, views);
  assert.deepEqual(saved(page.ctx.localStorage).pending, []);
  assert.deepEqual(saved(page.ctx.localStorage).items.map(x => x.seen), ['2026-12-01']);
  // Mark as seen never moves a baseline back in time.
  const m = makePage({page: 'x', storage: withStorage([item('111111', {listed: true, seen: '2026-12-01'})], [{vnr: '111111', kind: 'left', date: '2026-11-27', from: '2027-01-31', to: null}])});
  load(m, ['i18n.js', 'lib.js']);
  m.run('markSeen()');
  assert.deepEqual(saved(m.ctx.localStorage), {v: 1, items: [item('111111', {listed: true, seen: '2026-12-01'})], pending: []});
});

test('1c. a file of another build (generated_at differs) or no build at all gives "could not check", with no write', async () => {
  const noStamp = shardOf([ev('111111')]); delete noStamp.generated_at;
  const cases = [
    ['another build', base({'p/11.json': oneShard([ev('111111')], {generated_at: 'B0'})})],
    ['file without generated_at', base({'p/11.json': noStamp})],
    ['source.json missing (404)', {'p/11.json': shardOf([ev('111111')])}],
    ['source.json network error', {'source.json': 'network', 'p/11.json': shardOf([ev('111111')])}],
    ['source.json not an object', {'source.json': [1, 2], 'p/11.json': shardOf([ev('111111')])}],
    ['source.json without generated_at', {'source.json': {snapshot_date: DAY1}, 'p/11.json': shardOf([ev('111111')])}],
    ['source.json empty generated_at', {'source.json': {generated_at: ''}, 'p/11.json': oneShard([ev('111111')], {generated_at: ''})}],
    ['source.json generated_at not text', {'source.json': {generated_at: 5}, 'p/11.json': oneShard([ev('111111')], {generated_at: 5})}]];
  for (const [label, files] of cases) {
    const storage = withStorage([item('111111', {listed: false, end: null})], []);
    const before = storage.map.get(KEY);
    const page = await myPage({storage, files});
    assert.match(textOf(page), /Could not check now/, label);
    assert.doesNotMatch(textOf(page), /changed|Now on Fimea/, label);
    assert.equal(storage.map.get(KEY), before, label);
  }
  // The home badge uses the same rule.
  const storage = withStorage([item('111111', {listed: false, end: null})], []);
  const before = storage.map.get(KEY);
  const home = homePage(storage, base({'p/11.json': oneShard([ev('111111')], {generated_at: 'B0'})}));
  home.run('checkFollowed()'); await settle();
  assert.equal(storage.map.get(KEY), before); assert.equal(home.doc.roots['pt-my-badge'].hidden, true);
  // Control: the matching build is compared.
  const ok = await myPage({storage: withStorage([item('111111', {listed: false, end: null})], []), files: base({'p/11.json': shardOf([ev('111111')])})});
  assert.match(textOf(ok), /Now on Fimea’s list/);
});

// ---- 2. malformed notice rows

test('2. a notice row is read only when every field used is present and valid', async () => {
  const without = key => { const e = ev('111111'); delete e[key]; return e; };
  const bad = [
    ['only the number', {NordicArticleNumber: '111111'}],
    ['removed_on invalid', ev('111111', {removed_on: 'invalid'})],
    ['removed_on missing', without('removed_on')],
    ['removed_on a number', ev('111111', {removed_on: 20261201})],
    ['state missing', without('Valid')],
    ['state unknown', ev('111111', {Valid: 'X'})],
    ['state a number', ev('111111', {Valid: 1})],
    ['last_seen invalid', ev('111111', {last_seen: '2026-02-30'})],
    ['last_seen missing', without('last_seen')],
    ['start invalid', ev('111111', {UnavailableFrom: 'soon'})],
    ['start a number', ev('111111', {UnavailableFrom: 5})],
    ['estimate invalid', ev('111111', {EndingDate: '31.1.2027'})],
    ['estimate a number', ev('111111', {EndingDate: 7})],
    ['number is not a string', {...ev('111111'), NordicArticleNumber: 111111}]];
  for (const [label, row] of bad) {
    const storage = withStorage([item('111111', {listed: false, end: null})], []);
    const before = storage.map.get(KEY);
    const page = await myPage({storage, files: base({'p/11.json': shardOf([row])})});
    assert.match(textOf(page), /Could not check now/, label);
    assert.doesNotMatch(textOf(page), /Now on Fimea’s list|No longer on Fimea’s|On Fimea’s shortage list|Not on Fimea’s shortage list|What changed/, label);
    assert.equal(storage.map.get(KEY), before, label);
  }
  // A complete row that left, with removed_on "invalid", must not read as "No longer on the list".
  const page = await myPage({storage: withStorage([item('111111')], []), files: base({'p/11.json': shardOf([ev('111111', {removed_on: 'invalid'})])})});
  assert.doesNotMatch(textOf(page), /No longer on Fimea’s/);
  // One bad row of the package makes the whole answer unknown, even next to a good one.
  const page2 = await myPage({storage: withStorage([item('111111', {listed: false, end: null})], []), files: base({'p/11.json': shardOf([ev('111111'), ev('111111', {Valid: 'X'})])})});
  assert.match(textOf(page2), /Could not check now/);
  // Allowed: unknown extra fields, a missing or empty start or estimate, the two states K and E.
  for (const row of [ev('111111', {extra: {a: 1}, Whatever: 'x'}), ev('111111', {EndingDate: null}), ev('111111', {EndingDate: ''}), ev('111111', {UnavailableFrom: ''}), ev('111111', {Valid: 'E'})]) {
    const ok = await myPage({storage: withStorage([item('111111', {listed: false, end: null})], []), files: base({'p/11.json': shardOf([row])})});
    assert.match(textOf(ok), /Now on Fimea’s list/, JSON.stringify(row));
  }
  // A bad row of another package does not stop this one.
  const other = await myPage({storage: withStorage([item('111111', {listed: false, end: null})], []), files: base({'p/11.json': shardOf([ev('111111'), ev('222222', {Valid: 'X'})])})});
  assert.match(textOf(other), /Now on Fimea’s list/);
});

// ---- 3. a follow that cannot work says so

test('3. the Follow button is disabled with a reason when the package state cannot be verified, and a click never fails silently', () => {
  const storage = storageOf();
  const bad = shardOf([ev('111111', {EndingDate: 'soon'})]);
  const page = medicinePage(storage, bad);
  page.run('syncFollow()');
  const btn = page.doc.roots['follow-btn'], note = page.doc.roots['follow-note'];
  assert.equal(btn.disabled, true);
  assert.equal(note.textContent, 'We cannot follow this package right now: its data could not be checked.');
  btn.click();
  assert.equal(storage.map.has(KEY), false);
  // Called anyway (a click that cannot save): the existing save-failed message shows and the button stays disabled.
  const forced = medicinePage(storageOf(), shardOf([ev('111111', {removed_on: 'invalid'})]));
  forced.run('toggleFollow()');
  assert.match(forced.doc.roots['follow-note'].textContent, /Could not save on this device/);
  assert.equal(forced.doc.roots['follow-btn'].disabled, true);
  assert.equal(forced.ctx.localStorage.map.has(KEY), false);
  const fi = medicinePage(storageOf(), bad);
  fi.run("language = 'fi'; syncFollow()");
  assert.equal(fi.doc.roots['follow-note'].textContent, 'Tämän pakkauksen seuraamista ei voi nyt aloittaa: sen tietoja ei voitu tarkistaa.');
  // Several kinds of bad row.
  for (const row of [{NordicArticleNumber: '111111'}, ev('111111', {Valid: 'X'}), ev('111111', {last_seen: 'x'})]) {
    const p = medicinePage(storageOf(), shardOf([row]));
    p.run('syncFollow()'); assert.equal(p.doc.roots['follow-btn'].disabled, true);
  }
  // A package that is already followed can still be unfollowed, even if its data cannot be verified now.
  const following = medicinePage(withStorage([item('111111')], []), bad);
  following.run('syncFollow()');
  assert.equal(following.doc.roots['follow-btn'].disabled, false);
  following.run('toggleFollow()');
  assert.deepEqual(saved(following.ctx.localStorage).items, []);
  // A good package is unchanged.
  const good = medicinePage(storageOf());
  good.run('syncFollow()'); assert.equal(good.doc.roots['follow-btn'].disabled, false);
  assert.equal(good.doc.roots['follow-note'].textContent, 'Saved in this browser, no account. The browser requests public package data based on your list.');
});

// ---- 4. a full storage must not hide a real change

test('4a. my.html shows the change for this visit, and says it could not be saved, when the write fails', async () => {
  const storage = withStorage([item('111111', {listed: false, end: null})], [], {full: true});
  const before = storage.map.get(KEY);
  const page = await myPage({storage, files: base({'p/11.json': shardOf([ev('111111', {name: 'Alpha'})])})});
  const text = textOf(page);
  assert.match(text, /^News on your medicine\n/);
  assert.match(text, /Alpha 10.mg.*Now on Fimea’s list \(capture of 1 Dec 2026\)/);
  assert.match(text, /We could not save this on your device\. Open this page again to see it\./);
  assert.equal(buttonsWith(page, 'Mark as seen').length, 1);
  assert.equal(storage.map.get(KEY), before, 'nothing on disk changed');
  page.run("language = 'fi'; render()");
  assert.match(textOf(page), /Tätä ei voitu tallentaa laitteellesi\. Avaa tämä sivu uudelleen nähdäksesi sen\./);
  page.run("language = 'en'; render()");
  // Control: a working storage shows no such line.
  const ok = await myPage({storage: withStorage([item('111111', {listed: false, end: null})], []), files: base({'p/11.json': shardOf([ev('111111')])})});
  assert.doesNotMatch(textOf(ok), /could not save this/);
  // Marking as seen from memory cannot save either: the change stays and the save-failed message shows.
  button(page, 'my-seen').click();
  assert.match(textOf(page), /Now on Fimea’s list/);
  assert.match(textOf(page), /Could not save on this device/);
  assert.equal(storage.map.get(KEY), before);
});

test('4b. the home badge counts a change that could not be saved', async () => {
  const storage = withStorage([item('111111', {listed: false, end: null})], [], {full: true});
  const home = homePage(storage, base({'p/11.json': shardOf([ev('111111')])}));
  home.run('checkFollowed()'); await settle();
  assert.equal(home.doc.roots['pt-my-badge'].hidden, false);
  assert.equal(home.doc.roots['pt-my-badge'].textContent, '1 change');
});

test('4c. an earlier pending entry is not dropped when its replacement cannot be saved (on disk and in memory)', async () => {
  const old = {vnr: '111111', kind: 'estimate', date: '2026-11-25', from: '2027-01-31', to: '2027-02-15'};
  // (i) the new comparison replaces it: disk keeps the old entry, the page shows the new one.
  const storage = withStorage([item('111111', {end: '2027-01-31', seen: '2026-11-20'})], [old], {full: true});
  const before = storage.map.get(KEY);
  const page = await myPage({storage, files: base({'p/11.json': shardOf([ev('111111', {name: 'Alpha', EndingDate: '2027-03-01'})])})});
  assert.equal(storage.map.get(KEY), before);
  assert.match(textOf(page), /Estimate changed from 31 Jan 2027 to 1 Mar 2027/);
  assert.match(textOf(page), /could not save this/);
  // (ii) the data went back to the baseline, so the old entry should go, but that cannot be saved: the old entry stays visible and on disk.
  const storage2 = withStorage([item('111111', {end: '2027-01-31', seen: '2026-11-20'})], [old], {full: true});
  const before2 = storage2.map.get(KEY);
  const page2 = await myPage({storage: storage2, files: base({'p/11.json': shardOf([ev('111111', {name: 'Alpha', EndingDate: '2027-01-31'})])})});
  assert.equal(storage2.map.get(KEY), before2);
  assert.match(textOf(page2), /Estimate changed from 31 Jan 2027 to 15 Feb 2027/);
  assert.doesNotMatch(textOf(page2), /could not save this/, 'nothing new was lost');
  // storeChanges says it directly.
  const direct = makePage({page: 'x', storage: withStorage([item('111111', {end: '2027-01-31'})], [old], {full: true})});
  load(direct, ['i18n.js', 'lib.js']);
  const r = plain(direct.run(`(() => { const x = storeChanges(new Map([['111111', followView('111111', ${JSON.stringify(shardOf([ev('111111', {EndingDate: '2027-01-31'})]))})]])); return {ok: x.ok, unsaved: x.unsaved, shown: x.shown}; })()`));
  assert.equal(r.ok, false); assert.equal(r.unsaved, false); assert.deepEqual(r.shown, [old]);
});

// ---- the build time comes from source.json (small), never from a second download of current.json

test('which requests each page makes for the build binding: source.json only (my page, medicine page), and the home page shares its own current.json load', async () => {
  const storage = withStorage([item('111111')], []);
  const my = await myPage({storage, files: base({'p/11.json': shardOf([ev('111111')])})});
  assert.deepEqual(my.requests.slice().sort(), ['p/11.json', 'source.json'], 'one source.json request, shared with the page chrome');
  // Home page (data-page index): the badge check shares the page's current.json load and makes no source.json request.
  const home = makePage({page: 'index', storage, files: {'current.json': {snapshot_date: DAY1, generated_at: 'B1', events: [], source_metadata: {}}, 'removed.json': {events: []}, 'p/11.json': shardOf([ev('111111', {EndingDate: '2027-03-01'})]), 'source.json': {generated_at: 'B1'}}});
  for (const id of ['q', 'pt-form', 'pt-results', 'pt-more', 'pt-more-row', 'pt-page', 'loading', 'load-error', 'pt-count', 'pt-status', 'pt-week']) home.add(id);
  home.add('pt-my-badge', {hidden: true});
  load(home, ['i18n.js', 'lib.js', 'words.js', 'boxes.js', 'patient.js']); await settle();
  assert.equal(home.requests.filter(u => u === 'current.json').length, 1);
  assert.equal(home.requests.filter(u => u === 'source.json').length, 0);
  assert.equal(home.requests.filter(u => u === 'p/11.json').length, 1);
  assert.equal(saved(storage).pending.length, 1, 'the check ran with the build time of current.json');
});

test('the Follow button on the medicine page uses the same build binding', () => {
  const mismatch = medicinePage(storageOf(), shardOf([ev('111111')]), 'B0');
  mismatch.run('syncFollow()');
  assert.equal(mismatch.doc.roots['follow-btn'].disabled, true);
  assert.match(mismatch.doc.roots['follow-note'].textContent, /We cannot follow this package right now/);
  const none = medicinePage(storageOf(), shardOf([ev('111111')]), null);
  none.run('syncFollow()'); assert.equal(none.doc.roots['follow-btn'].disabled, true);
  none.run('toggleFollow()'); assert.equal(none.ctx.localStorage.map.has(KEY), false);
  // While the build time is still loading the button waits (disabled, no reason shown).
  const loading = medicinePage(storageOf(), shardOf([ev('111111')]), undefined);
  loading.run('followBuildId = undefined; syncFollow()');
  assert.equal(loading.doc.roots['follow-btn'].disabled, true);
  assert.equal(loading.doc.roots['follow-note'].textContent, 'Saved in this browser, no account. The browser requests public package data based on your list.');
  // Once it has loaded and matches, following works.
  loading.run("followBuildId = 'B1'; syncFollow()");
  assert.equal(loading.doc.roots['follow-btn'].disabled, false);
});

test('beside a change of a later day the older answer of this visit is not shown as the status', async () => {
  // Saved by a version of the site that did not keep the build time of an item (`at`): only the day of the change tells that the answer is old.
  const change = {vnr: '011326', kind: 'entered', date: '2026-12-26', from: null, to: '2027-02-01'}, files = day => ({'p/26.json': {...shardOf([], day), packs: {'011326': ['Panadol', '500 mg', 'x', 'x', 'N02BE01', '', 0, '']}}, 'source.json': {generated_at: 'B1'}});
  const saved = () => withStorage([item('011326', {listed: false, end: null, seen: '2026-12-24', since: '2026-12-24'})], [change]);
  const old = await myPage({storage: saved(), files: files('2026-12-24')});
  assert.match(textOf(old), /Could not check now/); assert.match(textOf(old), /26 Dec 2026/); assert.doesNotMatch(textOf(old), /not on the list(?! does)|not on Fimea/i);
  // The same on the home page, from its own data, also when the change could not be saved.
  const view = "followViews = new Map([['011326', {found: true, listed: false, date: '2026-12-24', event: null, form: ['tabletti', 'Tablet'], pack: {name: 'Panadol', strength: '500 mg', label: {en: 'x', fi: 'x'}}}]])";
  const draw = (storage, unsaved = null) => { const home = homePage(storage); home.add('pt-boxes'); home.run(`${view}; unsavedChanges = ${JSON.stringify(unsaved)}; renderBoxes()`); return home.doc.htmlWrites.at(-1); };
  const none = () => withStorage([item('011326', {listed: false, end: null, seen: '2026-12-24', since: '2026-12-24'})], []);
  assert.match(draw(saved()), /Could not check now/); assert.match(draw(none(), [change]), /Could not check now/); assert.match(draw(none()), /<span>not on the list/i);
  const full = await myPage({storage: none(), files: files('2026-12-24')}), band = () => textOf(full);
  assert.doesNotMatch(band(), /Could not check now/);
  full.run(`memory = ${JSON.stringify([change])}; render()`); assert.match(band(), /Could not check now/);
  assert.equal(old.run('fwFresh').call(null, {vnr: '1', seen: '2026-12-24'}, {date: '2026-12-24'}, [{vnr: '2', date: '2026-12-26'}]).date, '2026-12-24', 'the change of another package says nothing');
});

test('a change that another tab saved from newer data gets no sentence from the older departure of this visit', async () => {
  const gone = (date, value) => ev('011326', {removed_on: date, last_seen: '2026-11-10', removed_vs_end: value});
  const storage = withStorage([item('011326', {seen: '2026-11-01', since: '2026-11-01'})], []);
  const page = await myPage({storage, files: {'p/26.json': shardOf([gone('2026-11-17', 'unknown')], '2026-11-17'), 'source.json': {generated_at: 'B1'}}});
  assert.match(textOf(page), /17 Nov 2026/);
  assert.match(textOf(page), /Cannot tell whether/);
  // The notice came back and left again; a newer tab saved that change.
  storage.map.set(KEY, stored([item('011326', {seen: '2026-11-01', since: '2026-11-01'})], [{vnr: '011326', kind: 'left', date: '2026-12-13', from: '2027-01-31', to: null}]));
  page.run('saved = readFollow(); render()');
  // The first line of the sheet after the pack size is the change.
  const [changes] = inSheets(page, sheet => sheet.all(e => e.tagName === 'P' && !e.className)[0].textContent);
  assert.match(changes, /13 Dec 2026/);
  assert.doesNotMatch(changes, /estimated end date/);
});

// ---- two packages with the same name, strength and pack size: the form tells them apart, and the number on the box when the form is the same too

const PACK100 = {en: '100 tablets', fi: '100 tablettia'}, DEPOT = ['depottabletti', 'Prolonged-release tablet'], FILM = ['tabletti, kalvopäällysteinen', 'Film-coated tablet'];
const ALIKE = {
  'p/74.json': {...shardOf([ev('386574', {name: 'Ketipinor', strength: '200 mg', form: DEPOT[0], pack_label: PACK100})]), forms: {'386574': DEPOT}},
  'p/96.json': {...shardOf([]), packs: {'180996': ['Ketipinor', '200 mg', '100 tablets', '100 tablettia', 'N05AH04', '', 0, '']}, forms: {'180996': FILM}},
  'p/68.json': {...shardOf([ev('010168', {name: 'Atarax', strength: '25 mg', form: FILM[0], pack_label: PACK100})]), forms: {'010168': [...FILM, 1]}},
  'p/87.json': {...shardOf([]), packs: {'067587': ['Atarax', '25 mg', '100 tablets', '100 tablettia', 'N05BB01', '', 0, '']}, forms: {'067587': [...FILM, 1]}},
  'source.json': {snapshot_date: DAY1, generated_at: 'B1', source_metadata: {}}};
const ALIKE_SAVED = [item('386574'), item('180996', {listed: false, end: null}), item('010168'), item('067587', {listed: false, end: null})];
const clean = s => s.replace(/\u00a0/g, ' ').replace(/\u00ad/g, '');   // the no-break space of a strength and the soft hyphens of a long Finnish word
const TOLD = {
  en: {'386574': ['Ketipinor', '200 mg', 'Prolonged-release tablet', '100 tablets'], '180996': ['Ketipinor', '200 mg', 'Film-coated tablet', '100 tablets'],
    '010168': ['Atarax', '25 mg', 'Film-coated tablet', '100 tablets', 'VNR 010168'], '067587': ['Atarax', '25 mg', 'Film-coated tablet', '100 tablets', 'VNR 067587']},
  fi: {'386574': ['Ketipinor', '200 mg', 'Depottabletti', '100 tablettia'], '180996': ['Ketipinor', '200 mg', 'Tabletti, kalvopäällysteinen', '100 tablettia'],
    '010168': ['Atarax', '25 mg', 'Tabletti, kalvopäällysteinen', '100 tablettia', 'VNR 010168'], '067587': ['Atarax', '25 mg', 'Tabletti, kalvopäällysteinen', '100 tablettia', 'VNR 067587']}};
const spoken = ([name, strength, ...rest]) => [`${name} ${strength}`, ...rest].join(', ');

for (const lang of ['en', 'fi']) {
  test(`My medicines: the cards of two packages that look alike say the form, or the number when the form is the same too (${lang})`, async () => {
    const page = await myPage({storage: withStorage(ALIKE_SAVED, []), files: ALIKE, language: lang});
    const what = vnr => boxOf(page, vnr).all(e => e.className === 'my-what')[0].children.map(c => clean(c.textContent));
    for (const vnr of Object.keys(TOLD[lang])) {
      assert.deepEqual(what(vnr), TOLD[lang][vnr], vnr);
      boxOf(page, vnr).click();
      const stopLabel = sheetOf(page).all(e => e.attrs.id === `my-stop-${vnr}`)[0].attrs['aria-label'];
      // The button that stops following says the same to a screen reader, and the open sheet has the form too.
      assert.equal(clean(stopLabel), `${lang === 'fi' ? 'Lopeta seuranta: ' : 'Stop following '}${spoken(TOLD[lang][vnr])}`);
      assert.ok(clean(sheetOf(page).all(e => e.className === 'my-spec')[0].textContent).startsWith(TOLD[lang][vnr][2] + ', '), vnr);
    }
    assert.equal(new Set(Object.keys(TOLD[lang]).map(vnr => what(vnr).join('|'))).size, 4, 'no two cards have the same text');
  });

  test(`home page: the cards of the followed packages say it too (${lang})`, async () => {
    const page = homePage(withStorage(ALIKE_SAVED, []), ALIKE);
    page.run(`language = '${lang}'; checkFollowed()`); await settle();
    for (const vnr of Object.keys(TOLD[lang])) {
      const html = page.run(`packageBox(readFollow().items.find(x => x.vnr === '${vnr}'), false, [])`), what = html.slice(html.indexOf('my-what'), html.indexOf('my-band'));
      assert.deepEqual([...what.matchAll(/<(b|span)>([^<]*)<\/\1>/g)].map(m => clean(m[2])), TOLD[lang][vnr], vnr);
    }
  });

  test(`Follow button of the medicine page: the form is on the button, with the number when another package has the same form, and its label has that text in one piece (${lang})`, () => {
    const [follow, following] = lang === 'fi' ? ['Seuraa tätä pakkausta', 'Seuraat'] : ['Follow this package', 'Following'];
    for (const vnr of ['386574', '010168']) {
      const page = medicinePage(storageOf(), ALIKE[`p/${vnr.slice(-2)}.json`]); page.run(`language = '${lang}'; vnr = '${vnr}'`);
      const html = page.run('followMarkup()'), button = html.match(/<button[^>]*id="follow-btn"[\s\S]*?<\/button>/)[0], told = TOLD[lang][vnr];
      const rest = clean(button.match(/data-name="([^"]*)"/)[1]), shown = [...button.matchAll(/<(span|small)[^>]*>([^<]*)<\/\1>/g)].map(m => m[2]), line = [told[2], told[4]].filter(Boolean).join(', ');
      assert.equal(rest, `${told[0]} ${told[1]}, ${told[3]}`);
      assert.deepEqual(shown.map(clean), [follow, line]);
      // What the button shows is the beginning of its label (WCAG 2.5.3, Label in Name), and nothing is said twice.
      const live = page.doc.roots['follow-btn']; live.dataset.name = rest; page.doc.roots['follow-form'].textContent = shown[1];
      page.run('syncFollow()'); assert.equal(clean(live.attrs['aria-label']), `${follow} ${line}: ${rest}`); assert.equal(page.doc.roots['follow-word'].textContent, follow); assert.doesNotMatch(live.attrs['aria-label'], /\u00ad/);
      page.run('toggleFollow()'); assert.equal(clean(live.attrs['aria-label']), `${following} ${line}: ${rest}`); assert.equal(page.doc.roots['follow-word'].textContent, following);
    }
  });

  test(`a form that is not known is said to be not known, and the number is shown (${lang})`, async () => {
    const unknown = lang === 'fi' ? 'Lääkemuoto ei tiedossa' : 'Form not known', files = {...ALIKE, 'p/68.json': {...ALIKE['p/68.json'], forms: {'010168': ['', '', 1]}}, 'p/87.json': {...ALIKE['p/87.json'], forms: undefined}};
    const page = await myPage({storage: withStorage(ALIKE_SAVED, []), files, language: lang});
    for (const vnr of ['010168', '067587']) {
      const text = clean(boxOf(page, vnr).textContent);
      assert.ok(text.includes(unknown) && text.includes(`VNR ${vnr}`), text);
    }
  });
}

test('the packages that were saved before are all still there, with the same saved text', async () => {
  // The text as it is on a device from before the forms were shown.
  const before = '{"v":1,"items":[{"vnr":"386574","listed":true,"end":"2027-01-31","seen":"2026-12-01","since":"2026-11-20","alone":null},{"vnr":"180996","listed":false,"end":null,"seen":"2026-12-01","since":"2026-11-20","alone":null,"leaves":null,"gone":false}],"pending":[]}';
  const storage = storageOf(new Map([[KEY, before]])), page = await myPage({storage, files: ALIKE});
  assert.deepEqual(boxesOf(page).map(b => b.attrs.id), ['my-box-386574', 'my-box-180996']);
  assert.deepEqual(saved(storage), JSON.parse(before));
});
