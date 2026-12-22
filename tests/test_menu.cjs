// The row of tabs under the name (site/lib.js): which part of it a narrow screen shows.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

// The tabs in English at 16.5 px: [left edge, width], with the 16 px of the screen edge before the first and after the last.
const TABS = {home: [16, 46], shortages: [84, 75], briefing: [181, 97], trends: [300, 50], eu: [371, 155], about: [548, 47]}, WHOLE = 611;
function menu(screen, current) {
  const listeners = {};
  let left = 0;
  const nav = {offsetLeft: 0, clientWidth: screen, addEventListener: (name, f) => { listeners[name] = f; }, get scrollLeft() { return left; }, set scrollLeft(v) { left = Math.min(Math.max(0, v), Math.max(0, WHOLE - screen)); }};
  const tabs = Object.fromEntries(Object.entries(TABS).map(([key, [offsetLeft, offsetWidth]]) => [key, {offsetLeft, offsetWidth, parentElement: nav, matches: () => true}]));
  const document = {getElementById: () => null, documentElement: {dataset: {}, classList: {remove() {}}}, querySelectorAll: () => [], querySelector: q => q === '.nav' ? nav : q === '.nav>[aria-current="page"]' ? tabs[current] || null : null};
  const env = vm.createContext({Intl, Date, URLSearchParams, document, navigator: {language: 'en'}, localStorage: {getItem: () => 'en', setItem() {}}, location: {search: ''}});
  vm.runInContext(['i18n.js', 'lib.js'].map(name => fs.readFileSync('site/' + name, 'utf8')).join('\n') + '\nstart();', env);
  return {nav, tabs, focus: listeners.focusin, inView: key => TABS[key][0] >= left && TABS[key][0] + TABS[key][1] <= left + screen};
}

test('the tab of the current page is in view at every phone width, and the row stays at its start when it can', () => {
  for (const screen of [320, 360, 390, 430, 768]) for (const key of Object.keys(TABS)) assert.ok(menu(screen, key).inView(key), `${key} at ${screen}`);
  for (const key of ['home', 'shortages', 'briefing']) assert.equal(menu(390, key).nav.scrollLeft, 0, key);
  assert.equal(menu(390, null).nav.scrollLeft, 0); assert.equal(menu(768, 'about').nav.scrollLeft, 0);
});

test('the keyboard brings each tab into view, forwards and backwards; a press moves nothing', () => {
  const m = menu(320, 'home'), keys = Object.keys(TABS);
  for (const key of [...keys, ...keys.reverse()]) { m.focus({target: m.tabs[key]}); assert.ok(m.inView(key), key); }
  m.focus({target: {...m.tabs.about, matches: () => false}}); assert.equal(m.nav.scrollLeft, 0);
});
