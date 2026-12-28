// The scripts of the pages, read by the TypeScript compiler. The files are plain JavaScript and stay so: nothing is compiled or written.
//   node types.cjs < {"folder": "site", "programs": [["i18n.js", "lib.js", "home.js"], ...]}   prints one JSON list of findings
// The scripts of one page share one global scope, so each page is one program: a name that another page's script defines does not count.
//
// It finds: a name that no script of the page defines, a text that site/i18n.js does not have, a text used as a function (or a function as a text),
// too many arguments, a field that an object cannot have, code that is never reached, and mixed-up kinds of values.
// It does not find a missing argument: the scripts leave out arguments on purpose, and nothing marks which ones may be left out.
const path = require('node:path');
const ts = require('typescript');

const LOOSE = {
  noEmit: true, allowJs: true, checkJs: true, strict: false, noFallthroughCasesInSwitch: true, allowUnreachableCode: false, skipLibCheck: true,
  target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.None, ignoreDeprecations: '6.0', moduleDetection: ts.ModuleDetectionKind.Legacy,
  lib: ['lib.es2023.d.ts', 'lib.dom.d.ts', 'lib.dom.iterable.d.ts'], types: [],
};
// With noImplicitAny an object literal has only the fields that it is written with. That is what finds a missing text, but it also reports every
// untyped parameter and every field that is added to an object later, which these scripts do on purpose. So this run counts for texts only.
const EXACT = {...LOOSE, noImplicitAny: true};
const HELP = path.join(__dirname, 'site.d.ts');

// `copy[language]` has a type only when `language` is one of the two languages and not any text. The compiler sees this line of lib.js; the file is not changed.
const LANGUAGE = {file: 'lib.js', from: "let language = 'en';", to: "let language = /** @type {'en' | 'fi'} */ ('en');"};

const cache = new Map();
function host(options) {
  const own = ts.createCompilerHost(options), read = own.readFile.bind(own);
  own.readFile = name => {
    const text = read(name);
    if (path.basename(name) !== LANGUAGE.file || text === undefined) return text;
    if (!text.includes(LANGUAGE.from)) throw new Error(`${name} has no line "${LANGUAGE.from}": the type of the texts depends on it (checks/types.cjs)`);
    return text.replace(LANGUAGE.from, LANGUAGE.to);
  };
  own.getSourceFile = (name, target) => {
    if (!cache.has(name)) { const text = own.readFile(name); cache.set(name, text === undefined ? undefined : ts.createSourceFile(name, text, target, true)); }
    return cache.get(name);
  };
  return own;
}

// A message without the parts that change when an object gets one more field: any object is {...}.
const plain = message => {
  let text = message.split('\n')[0], before;
  do { before = text; text = text.replace(/\{ [^{}]* \}/g, '{...}'); } while (text !== before);
  return text;
};

function run(names, options) {
  const program = ts.createProgram([HELP, ...names], options, host(options));
  return {program, found: ts.getPreEmitDiagnostics(program).map(d => ({
    file: d.file ? path.basename(d.file.fileName) : '', line: d.file ? d.file.getLineAndCharacterOfPosition(d.start).line + 1 : 0,
    start: d.start, rule: `TS${d.code}`, message: plain(ts.flattenDiagnosticMessageText(d.messageText, '\n')), source: d.file,
  }))};
}

/** The innermost `a.b` or `a['b']` whose name is at `start`. */
function access(source, start) {
  let found;
  const visit = node => {
    if (start < node.getStart(source) || start >= node.end) return;
    if (ts.isPropertyAccessExpression(node) && node.name.getStart(source) === start) found = {object: node.expression, name: node.name.text};
    if (ts.isElementAccessExpression(node) && ts.isStringLiteralLike(node.argumentExpression)) found = {object: node.expression, name: node.argumentExpression.text};
    ts.forEachChild(node, visit);
  };
  visit(source);
  return found;
}

/** The texts that a program uses and site/i18n.js does not have. */
function missingTexts(names) {
  if (!names.some(name => path.basename(name) === 'i18n.js')) return [];
  const {program, found} = run(names, EXACT), checker = program.getTypeChecker();
  const i18n = program.getSourceFiles().find(f => path.basename(f.fileName) === 'i18n.js');
  const copy = checker.getSymbolsInScope(i18n, ts.SymbolFlags.Variable).find(s => s.name === 'copy');
  const all = copy && checker.getTypeOfSymbolAtLocation(copy, i18n);
  const texts = new Set(['en', 'fi'].map(language => all?.getProperty(language)).map(p => p && checker.getTypeOfSymbolAtLocation(p, i18n)));
  if (texts.has(undefined)) throw new Error('site/i18n.js has no `copy` with `en` and `fi`: the check of the texts depends on it (checks/types.cjs)');
  const isTexts = type => texts.has(type) || (type.isUnion() && type.types.every(isTexts));
  return found.filter(f => ['TS2339', 'TS2551', 'TS7053'].includes(f.rule)).flatMap(f => {
    const at = access(f.source, f.start);
    return at && isTexts(checker.getTypeAtLocation(at.object)) ? [{...f, rule: 'missing-text', message: `site/i18n.js has no text "${at.name}"`}] : [];
  });
}

function check(folder, programs) {
  const all = new Map();
  for (const scripts of programs) {
    const names = scripts.map(name => path.resolve(folder, name));
    const found = [
      ...run(names, LOOSE).found.filter(f => !/ on type '\{\}'\.$/.test(f.message)),  // ({a, b} = {}) => ... is a common way to write options
      ...missingTexts(names),
    ];
    for (const f of found) all.set([f.file, f.start, f.rule].join(), f);
  }
  return [...all.values()].map(({start, source, ...f}) => f).sort((a, b) => a.file.localeCompare(b.file) || a.line - b.line);
}

module.exports = {check};
if (require.main === module) {
  const {folder, programs} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
  console.log(JSON.stringify(check(folder, programs)));
}
