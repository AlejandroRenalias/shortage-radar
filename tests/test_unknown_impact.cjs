// A package that is not in the register is `unknown` on the site, never "no group" or another level.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const site = name => fs.readFileSync(path.join(__dirname, '..', 'site', name), 'utf8');

test('impactOf keeps unknown and does not work a level out from the empty fields', () => {
  const lib = site('lib.js');
  const start = lib.indexOf('const IMPACT_LEVELS'), end = lib.indexOf('// The plain label with its reason');
  const context = vm.createContext({isVet: e => (e.atc || '').startsWith('Q')});
  vm.runInContext(lib.slice(start, end) + '\nthis.impactOf = impactOf;', context);
  assert.strictEqual(context.impactOf({impact: 'unknown'}), 'unknown');
  assert.strictEqual(context.impactOf({impact: 'nogroup'}), 'nogroup');
});

test('both languages have the texts of an unknown package', () => {
  const i18n = site('i18n.js');
  for (const key of ['impact_unknown', 'impactChip_unknown', 'impactCard_unknown', 'impactText_unknown', 'rsGroupsUnknown']) {
    assert.strictEqual(i18n.split(`\n    ${key}: `).length - 1, 2, key);
  }
});
