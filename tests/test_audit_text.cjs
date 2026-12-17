// The note on the medicine page that substance names are the register's English names, in Finnish only.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const read = f => fs.readFileSync('site/' + f, 'utf8');
function page(lang) {
  const ctx = vm.createContext({Intl, Date, URL, URLSearchParams, setTimeout, clearTimeout, navigator: {language: lang}, localStorage: {getItem: () => lang, setItem() {}},
    document: {documentElement: {dataset: {}}, getElementById: () => null}, location: {search: '', href: 'http://x/'}});
  vm.runInContext(['i18n.js', 'lib.js', 'medicine.js'].map(read).join('\n') + `\nglobalThis.details = detailsMarkup; language = "${lang}";`, ctx);
  return ctx;
}
const E = {NordicArticleNumber: '123456', name: 'Zopiclone Test', substances: 'Zopiclone', strength: '7.5 mg', form: 'tabletti', atc: 'N05CF01', Company: 'Firma'};
const text = html => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

test('the Finnish medicine page says that the substance name is the register’s English name; the English page does not need it', () => {
  assert.match(text(page('fi').details(E)), /Vaikuttavan aineen nimi on rekisterin englanninkielinen nimi\./);
  assert.doesNotMatch(text(page('en').details(E)), /English name/);
  assert.doesNotMatch(text(page('fi').details({...E, substances: ''})), /englanninkielinen/);
});
