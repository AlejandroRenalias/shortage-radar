// The same-size labels of the shortage list and the medicine page, and the list's filter for them (site/lib.js sizeClass).
// The counts themselves come from the build (scripts/pack_size.py); tests/test_alternative_sizes.py covers them on register fixtures.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');

const day = n => new Date(Date.parse(new Intl.DateTimeFormat('en-CA', {timeZone: 'Europe/Helsinki'}).format(new Date())) + n * 86400000).toISOString().slice(0, 10);
const size = (value, same = null, other = null, holders = null, total = (same || 0) + (other || 0)) =>
  ({alternative_pack_size: value, same_size_alternatives: same, other_size_alternatives: other, same_size_holders: holders, other_packages_count: total,
    impact: total ? 'substitute' : 'no_alternative'});
const notice = (vnr, extra = {}) => ({NordicArticleNumber: vnr, name: 'Testol ' + vnr, strength: '5 mg', form: 'tabletti', atc: 'N02BE01', Company: 'Firma Oy',
  Valid: 'K', UnavailableFrom: day(-10), EndingDate: day(30), removed_on: null, substitution_group: '0042', ...extra});
const EVENTS = [
  notice('100001', size('none', 0, 0, 0)),
  notice('100002', size('other_size_only', 0, 3, 0)),
  notice('100003', size('same_size', 1, 0, 1)),
  notice('100004', size('same_size', 4, 0, 1)),
  notice('100005', size('same_size', 4, 0, 3)),
  notice('100006', {...size(null), impact: 'nogroup', substitution_group: ''}),
  notice('100007', size('unknown', null, null, null, 2)),
  notice('100008', size('same_size', 1, 0, 1, 2)),    // one alternative has no size code
  notice('100012', size('same_size', 1, 0, null)),  // confirmed single one, its holder not named
  notice('100009', {...size(null), impact: 'unknown', substitution_group: null}),   // records disagree on the group
  notice('100010', {...size(null), impact: 'vet', atc: 'QN02', substitution_group: ''}),
  notice('100011', {...size('none', 0, 0, 0), Valid: 'E', UnavailableFrom: day(5)}),
];
const KANTA = {kanta: {used: true, version: '1', valid_from: day(-5), valid_to: day(5)}};

async function listPage(events, {lang = 'en', search = '', meta = KANTA} = {}) {
  const elements = {}, listeners = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', value: '', hidden: true, open: false, dataset: {}, className: '', parentElement: {hidden: false},
    addEventListener(type, fn) { listeners[`${id}:${type}`] = fn; }, setAttribute() {}};
  const links = ['', 'none', 'one', 'many', 'noswitch'].map(value => ({dataset: {size: value}, textContent: '', attrs: {},
    setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; }, closest() { return this; }}));
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {add() {}, remove() {}}}, querySelector: () => ({}),
    querySelectorAll: selector => selector === '#size-filter a' ? links : []};
  const urls = [];
  const ctx = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, clearTimeout, matchMedia: () => ({matches: false}), document, navigator: {language: lang},
    localStorage: {getItem: () => lang, setItem() {}}, fetch: () => Promise.resolve({ok: true, json: () => Promise.resolve({events, snapshot_date: day(0), source_metadata: meta})}),
    location: {search, href: 'http://x/shortages.html' + search}, history: {replaceState(_, __, url) { urls.push(url.search); }}});
  vm.runInContext(['i18n.js', 'lib.js', 'shortages.js'].map(read).join('\n'), ctx);
  await new Promise(resolve => setTimeout(resolve, 20));
  const html = () => get('list').innerHTML.replace(/ /g, ' ');
  const cell = vnr => {
    const row = html().split('<tr class="row ').find(r => r.includes('vnr=' + vnr));
    return row && row.match(/<td class="cell-impact">(.*?)<\/td>/)[1].replace(/<[^>]+>/g, '|').split('|').map(x => x.trim()).filter(Boolean);
  };
  return {get, links, urls, html, cell, listed: () => [...html().matchAll(/class="row-name" href="medicine\.html\?vnr=(\d+)/g)].map(m => m[1]).sort(),
    choose: value => { listeners['size-filter:click']({target: links.find(a => a.dataset.size === value), preventDefault() {}}); }};
}

test('each row states the same-size count, and the company only when it is certain', async () => {
  const page = await listPage(EVENTS);
  assert.deepEqual(page.cell('100001'), ['Same size: no interchangeable pack']);
  assert.deepEqual(page.cell('100002'), ['Same size: no interchangeable pack', 'Other sizes: 3']);
  assert.deepEqual(page.cell('100003'), ['Same size: 1 interchangeable pack', 'From one company']);
  assert.deepEqual(page.cell('100004'), ['Same size: 2 or more', 'From one company']);
  assert.deepEqual(page.cell('100005'), ['Same size: 2 or more', 'From several companies']);
  assert.deepEqual(page.cell('100006'), ['The pharmacy cannot switch']);
  assert.deepEqual(page.cell('100007'), ['Pack size cannot be compared']);
  assert.deepEqual(page.cell('100008'), ['Same size: at least 1 interchangeable pack']);
  assert.deepEqual(page.cell('100012'), ['Same size: 1 interchangeable pack']);   // a confirmed single one, no company count
  assert.deepEqual(page.cell('100009'), ['Substitution group unknown']);
  assert.deepEqual(page.cell('100010'), ['Veterinary']);
  assert.match(page.html(), /<span class="size-zero">Same size: no interchangeable pack/);
  assert.match(page.html(), /<th scope="col">Interchangeable packs<\/th>/);
  assert.doesNotMatch(page.html(), /pharmacy stock|pack-size class/, 'the explanations are not repeated in rows');
  const fi = await listPage(EVENTS, {lang: 'fi'});
  assert.deepEqual(fi.cell('100002'), ['Samassa koossa: ei vaihtopakkausta', 'Muussa koossa: 3']);
  assert.deepEqual(fi.cell('100003'), ['Samassa koossa: 1 vaihtopakkaus', 'Yhdeltä yritykseltä']);
  assert.equal(fi.get('list-note-text').dataset.i18n, 'listNoteSizes');
});

test('the filter counts ongoing human medicines, keeps the other filters in its links and lists what it counted', async () => {
  const page = await listPage(EVENTS, {search: '?status=now'});
  assert.equal(page.get('size-filter').hidden, false);
  assert.deepEqual(page.links.map(a => a.textContent), ['All', 'None (2)', 'One (2)', 'Two or more (2)', 'Cannot switch (1)']);
  assert.equal(page.links[0].attrs['aria-current'], 'true');
  assert.equal(page.links[1].attrs.href, 'shortages.html?status=now&size=none');
  page.choose('none');
  assert.deepEqual(page.listed(), ['100001', '100002'], 'the upcoming notice is not counted');
  assert.equal(page.links[1].attrs['aria-current'], 'true');
  assert.equal(page.links[0].attrs['aria-current'], undefined);
  await new Promise(resolve => setTimeout(resolve, 400));
  assert.equal(page.urls.at(-1), '?status=now&size=none');
  assert.deepEqual((await listPage(EVENTS, {search: '?size=one'})).listed(), ['100003', '100012'], '"at least 1" is not "exactly one"');
  assert.deepEqual((await listPage(EVENTS, {search: '?size=noswitch'})).listed(), ['100006']);
});

test('old shared addresses keep working, and a bad size is ignored', async () => {
  assert.equal((await listPage(EVENTS, {search: '?size=bogus'})).listed().length, EVENTS.length);
  assert.deepEqual((await listPage(EVENTS, {search: '?impact=nogroup'})).listed(), ['100006']);
  assert.deepEqual((await listPage(EVENTS, {search: '?impact=vet'})).listed(), ['100010']);
  const critical = await listPage(EVENTS, {search: '?impact=critical&q=100001'});
  assert.match(critical.html(), /class="crit-row"[\s\S]*Same size: no interchangeable pack/);
  assert.deepEqual((await listPage(EVENTS, {search: '?q=100005&company=Firma%20Oy&sort=name'})).listed(), ['100005']);
});

test('without Kanta data there is no label and no filter, and a shared size filter is dropped', async () => {
  for (const meta of [{kanta: {used: false}}, {}]) {
    const page = await listPage(EVENTS, {search: '?size=none', meta});
    assert.equal(page.listed().length, EVENTS.length);
    assert.equal(page.get('size-filter').hidden, true);
    assert.equal(page.get('size-note').hidden, true);
    assert.deepEqual(page.cell('100001'), ['No interchangeable package found in the data']);
    assert.match(page.html(), /<th scope="col">Impact<\/th>/);
    assert.doesNotMatch(page.html(), /Same size|cannot switch/);
    assert.equal(page.get('list-note-text').dataset.i18n, 'listNote');
  }
});

test('the card of the medicine page says the same, and nothing when the data is missing or the package left', () => {
  const ctx = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, clearTimeout, navigator: {language: 'fi'}, localStorage: {getItem: () => 'fi', setItem() {}},
    document: {documentElement: {dataset: {}}, getElementById: () => null}, location: {search: '', href: 'http://x/'}});
  vm.runInContext(['i18n.js', 'lib.js', 'medicine.js'].map(read).join('\n') + '\nglobalThis.card = labelMarkup; language = "fi";', ctx);
  const text = (e, status = 'now', known = true) => ctx.card(e, status, '', known).replace(/<[^>]+>/g, '').replace(/ /g, ' ');
  assert.match(text(EVENTS[1]), /Samassa koossa: ei vaihtopakkausta · Muussa koossa: 3/);
  assert.match(text(EVENTS[2]), /Samassa koossa: 1 vaihtopakkaus · Yhdeltä yritykseltä/);
  assert.match(text(EVENTS[5]), /Apteekki ei voi vaihtaa/);
  for (const html of [text(EVENTS[1], 'now', false), text(EVENTS[1], 'left'), text(EVENTS[9]), text(EVENTS[10])]) assert.doesNotMatch(html, /Samassa koossa|Apteekki ei voi/);
});
