// The style sheet, read by a real CSS parser. A stray or missing brace switches off rules far from it, and a misspelled value or variable
// switches off its own line; a browser says nothing about any of them.
//   node css.cjs FILE...   prints one JSON list of findings: {file, line, rule, message}
// css-tree does not know nesting with the parent last (`.a &`), which the site does not use.
const fs = require('node:fs');
const path = require('node:path');
const csstree = require('css-tree');

const PAIRS = {'{': '}', '(': ')', '[': ']'};
// The at-rules that hold ordinary declarations. In the others (@font-face, @page, @property) a name has another meaning.
const ORDINARY = new Set(['media', 'supports', 'layer', 'container', 'keyframes', 'starting-style', 'scope']);
const lineAt = (text, offset) => text.slice(0, offset).split('\n').length;

/** An opening brace or bracket without its end: the parser closes them at the end of the file and does not tell. */
function unclosed(text) {
  const open = [], found = [];
  const report = ({last, start}) => found.push({line: lineAt(text, start), rule: 'unclosed', message: `"${last}" has no end`});
  csstree.tokenize(text, (type, start, end) => {
    if ([csstree.tokenTypes.String, csstree.tokenTypes.Comment, csstree.tokenTypes.Url].includes(type)) return;
    const last = text[end - 1];
    if (PAIRS[last]) open.push({last, start});
    else if (Object.values(PAIRS).includes(text.slice(start, end)) && open.some(o => PAIRS[o.last] === last)) {
      while (PAIRS[open.at(-1).last] !== last) report(open.pop());
      open.pop();
    }
  });
  open.forEach(report);
  return found;
}

/** Each var() of `value`: where it stands, its name and its fallback (which can hold another var()). */
function uses(value) {
  const found = [];
  for (const match of value.matchAll(/\bvar\(/g)) {
    if (found.length && match.index < found.at(-1).end) continue;  // inside the fallback of the one before
    let depth = 1, end = match.index + 4;
    while (depth && end < value.length) depth += {'(': 1, ')': -1}[value[end++]] ?? 0;
    const inside = value.slice(match.index + 4, depth ? end : end - 1), comma = inside.indexOf(',');
    found.push({start: match.index, end, name: (comma < 0 ? inside : inside.slice(0, comma)).trim(), other: comma < 0 ? null : inside.slice(comma + 1)});
  }
  return found;
}

/** `scripts` is the text of the site's scripts: a variable that one of them sets has a value that is not known here. */
function check(text, scripts = '') {
  const found = unclosed(text);
  const say = (line, rule, message) => { if (!found.some(f => f.line === line && f.rule === rule && f.message === message)) found.push({line, rule, message}); };
  const ast = csstree.parse(text, {positions: true, parseCustomProperty: true, onParseError: e => say(e.line, 'syntax', e.message)});
  const written = node => text.slice(node.value.loc.start.offset, node.value.loc.end.offset).replace(/!important\s*$/, '');

  // The values of each variable, to put them in place of var(): the parser cannot judge a value with a variable in it.
  const variables = new Map(), anywhere = new Set([...scripts.matchAll(/setProperty\(\s*['"`](--[\w-]+)/g)].map(m => m[1]));
  csstree.walk(ast, {visit: 'Declaration', enter(node) {
    if (node.property.startsWith('--')) variables.set(node.property, [...new Set([...variables.get(node.property) ?? [], written(node)])]);
  }});
  csstree.walk(ast, {visit: 'Atrule', enter(node) { if (node.name === 'property' && node.prelude) anywhere.add(csstree.generate(node.prelude)); }});

  /** `value` with each variable replaced, where `chosen` has the variable that gets another than its first value. null: a value that is not known here. */
  const filled = (value, line, chosen, used, depth = 0) => {
    let out = '', from = 0;
    for (const {start, end, name, other} of uses(value)) {
      const values = variables.get(name);
      used.add(name);
      let part = values ? values[chosen.name === name ? chosen.index : 0] : other;
      if (part === null || part === undefined) { if (!anywhere.has(name)) say(line, 'unknown-variable', `${name} is not set anywhere`); return null; }
      if (depth > 9 || (part = filled(part, line, chosen, used, depth + 1)) === null) return null;
      out += `${value.slice(from, start)} ${part} `; from = end;
    }
    return out + value.slice(from);
  };

  csstree.walk(ast, {visit: 'Declaration', enter(node) {
    if (node.property.startsWith('--') || (this.atrule && !ORDINARY.has(this.atrule.name))) return;
    const line = node.loc.start.line, used = new Set();
    const judge = chosen => {
      const value = filled(written(node), line, chosen, used)?.replace(/env\([^()]*\)/g, '0px').replace(/\s+/g, ' ').trim();
      if (value === undefined || /\(\s*from\s/.test(value)) return;  // css-tree does not know relative colours
      let error;
      try { error = csstree.lexer.matchProperty(node.property, csstree.parse(value, {context: 'value'})).error; } catch (e) { error = e; }
      if (error) say(line, 'invalid-value', `${node.property}: ${value} (${error.message.split('\n')[0]})`);
    };
    judge({});
    for (const name of [...used]) for (let index = 1; index < (variables.get(name) ?? []).length; index++) judge({name, index});
  }});
  return found;
}

module.exports = {check};
if (require.main === module) {
  console.log(JSON.stringify(process.argv.slice(2).flatMap(file => {
    const folder = path.dirname(file), scripts = fs.readdirSync(folder).filter(name => name.endsWith('.js')).map(name => fs.readFileSync(path.join(folder, name), 'utf8'));
    return check(fs.readFileSync(file, 'utf8'), scripts.join('\n')).map(f => ({file: path.basename(file), ...f}));
  })));
}
