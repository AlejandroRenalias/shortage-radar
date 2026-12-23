// Two notices for one VNR: the shortage list counts and shows the package once, with its representative notice (full-site review, blocker 3).
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const read = name => fs.readFileSync('site/' + name, 'utf8');

test('the list counts a VNR once, by its latest notice', async () => {
  const elements = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', hidden: true, href: '', value: '', checked: false, open: false, dataset: {}, parentElement: {}, addEventListener() {}, setAttribute() {}, blur() {}};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {add() {}, remove() {}, toggle() {}}}, querySelector: () => ({}), querySelectorAll: () => []};
  const notice = (vnr, notified, end) => ({NordicArticleNumber: vnr, name: 'Medicine ' + vnr, Valid: 'K', UnavailableFrom: '2026-11-01', DateOfTheNotification: notified, EndingDate: end, Company: 'Firma', atc: 'N05'});
  const events = [notice('104836', '2026-10-01', '2027-01-15'), notice('104836', '2026-11-25', '2026-12-04'), notice('222222', '2026-10-01', '2027-02-01')];
  const env = vm.createContext({Intl, Date, URLSearchParams, URL, setTimeout, clearTimeout, matchMedia: () => ({matches: false}), document, navigator: {language: 'en'}, localStorage: {getItem: () => null, setItem() {}},
    fetch: () => Promise.resolve({ok: true, json: () => Promise.resolve({events, snapshot_date: '2026-12-01'})}), location: {search: '', href: 'https://example.test/shortages.html'}, history: {replaceState() {}}, window: {addEventListener() {}}});
  vm.runInContext(['i18n.js', 'lib.js', 'words.js', 'shortages.js'].map(read).join('\n'), env);
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(get('result-count').textContent, '2 packages');
  assert.equal(get('list').innerHTML.match(/<tr class="row /g).length, 2);
  assert.match(get('list').innerHTML, /4 Dec 2026/);
  assert.doesNotMatch(get('list').innerHTML, /15 Jan 2027/);
});
