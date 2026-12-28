// Rules that find bugs, none about style. Names that no script defines are found by types.cjs, which knows the scripts of each page.
const BUGS = Object.fromEntries([
  'array-callback-return', 'constructor-super', 'for-direction', 'getter-return', 'no-async-promise-executor', 'no-case-declarations',
  'no-class-assign', 'no-compare-neg-zero', 'no-cond-assign', 'no-const-assign', 'no-constant-binary-expression', 'no-constant-condition',
  'no-debugger', 'no-delete-var', 'no-dupe-args', 'no-dupe-class-members', 'no-dupe-else-if', 'no-dupe-keys', 'no-duplicate-case',
  'no-empty-character-class', 'no-empty-pattern', 'no-eval', 'no-ex-assign', 'no-fallthrough', 'no-func-assign', 'no-global-assign',
  'no-implied-eval', 'no-import-assign', 'no-invalid-regexp', 'no-loss-of-precision', 'no-misleading-character-class',
  'no-new-native-nonconstructor', 'no-obj-calls', 'no-octal', 'no-self-assign', 'no-self-compare', 'no-setter-return',
  'no-shadow-restricted-names', 'no-sparse-arrays', 'no-template-curly-in-string', 'no-this-before-super', 'no-unexpected-multiline',
  'no-unreachable', 'no-unreachable-loop', 'no-unsafe-finally', 'no-unsafe-negation', 'no-unsafe-optional-chaining',
  'no-unused-labels', 'no-unused-private-class-members', 'no-useless-backreference', 'require-atomic-updates', 'require-yield', 'use-isnan', 'valid-typeof',
].map(rule => [rule, 'error']));

const say = (selector, message) => ({selector, message});

// A data file is read by one function of site/lib.js: it checks the answer of the host, refuses a page in place of data and does not use an old copy.
const FETCH = [say("CallExpression[callee.name='fetch'], CallExpression[callee.property.name='fetch']", 'Read data with fetchJson of site/lib.js, not with fetch.')];

// A test that compares how long something took with a limit fails on a slow machine. (That a test passes on every day is checked by running it on other days.)
const CLOCK = [
  say("BinaryExpression[operator=/^[<>]=?$/] BinaryExpression[operator='-'] > CallExpression[callee.object.name=/^(Date|performance)$/][callee.property.name='now']",
    'A test must not measure time: a slow machine makes it fail.'),
  say("MemberExpression[object.name='process'][property.name=/^(hrtime|uptime)$/]", 'A test must not measure time: a slow machine makes it fail.'),
];

module.exports = [
  {linterOptions: {reportUnusedDisableDirectives: 'error', noInlineConfig: true}},
  {files: ['**/site/*.js'], languageOptions: {sourceType: 'script', ecmaVersion: 2024}, rules: BUGS},
  {files: ['**/site/*.js'], ignores: ['**/site/lib.js'], rules: {'no-restricted-syntax': ['error', ...FETCH]}},
  {files: ['**/tests/*.cjs'], languageOptions: {sourceType: 'commonjs', ecmaVersion: 2024}, rules: {...BUGS, 'no-restricted-syntax': ['error', ...CLOCK]}},
  {files: ['**/checks/*.cjs'], languageOptions: {sourceType: 'commonjs', ecmaVersion: 2024}, rules: BUGS},
];
