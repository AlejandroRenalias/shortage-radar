// Runs functions of the site's scripts, for checks/parity.py.
//   node parity.cjs < {"folder": "site", "cases": [{"scripts": ["i18n.js", "lib.js"], "js": "x => parsedDate(x)", "lang": "fi", "inputs": [...], "days": [...]}, ...]}
// prints [[the answer for each input], ...]. `days` (optional) has the time that the scripts see for each input.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

/** A page without a layout: an element is made when a script asks for it by its id. */
function page(folder, scripts) {
  const elements = {}, clock = {now: null};
  const element = id => ({id, hidden: false, textContent: '', innerHTML: '', dataset: {}, style: {}, classList: {add() {}, remove() {}, toggle() {}}, addEventListener() {}, setAttribute() {}, querySelectorAll: () => []});
  class FixedDate extends Date {
    constructor(...args) { super(...(args.length || !clock.now ? args : [clock.now])); }
    static now() { return clock.now ? Date.parse(clock.now) : Date.now(); }
  }
  const document = {
    getElementById: id => elements[id] ??= element(id), querySelector: () => null, querySelectorAll: () => [], createElement: element, addEventListener() {},
    documentElement: element('html'), body: element('body'),
  };
  const context = vm.createContext({
    Intl, Date: FixedDate, URL, URLSearchParams, setTimeout, clearTimeout, console, document, navigator: {languages: ['en']}, localStorage: {getItem: () => null, setItem() {}},
    matchMedia: () => ({matches: false, addEventListener() {}}), location: {search: '', hash: '', pathname: '/', href: 'https://example.org/'}, history: {replaceState() {}}, addEventListener() {},
    fetch: () => new Promise(() => {}),
  });
  context.window = context;
  for (const name of scripts) vm.runInContext(fs.readFileSync(path.join(folder, name), 'utf8'), context, {filename: name});
  return {context, clock};
}

const {folder, cases} = JSON.parse(fs.readFileSync(0, 'utf8'));
console.log(JSON.stringify(cases.map(({scripts, js, lang, inputs, days}) => {
  const {context, clock} = page(folder, scripts);
  if (lang) vm.runInContext(`language = ${JSON.stringify(lang)}`, context);
  const run = vm.runInContext(`(${js})`, context);
  return inputs.map((input, i) => { clock.now = days ? days[i] : null; return run(input) ?? null; });
})));
