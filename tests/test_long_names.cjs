const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const lib = fs.readFileSync('site/lib.js', 'utf8');
const medicine = fs.readFileSync('site/medicine.js', 'utf8');
const escLine = lib.split('\n').find(l => l.startsWith('const esc = '));
const nameLine = lib.split('\n').find(l => l.startsWith('const nameHtml = '));
const {esc, nameHtml} = new Function(`${escLine}\n${nameLine}\nreturn {esc, nameHtml};`)();

test('a name may break after a slash and keeps its text', () => {
  const html = nameHtml('Efavirenz/Emtricitabine/Tenofovir disoproxil Mylan');
  assert.equal(html, 'Efavirenz/<span class="sb"><wbr></span>Emtricitabine/<span class="sb"><wbr></span>Tenofovir disoproxil Mylan');
  assert.equal(html.replace(/<span class="sb"><wbr><\/span>/g, ''), esc('Efavirenz/Emtricitabine/Tenofovir disoproxil Mylan'));
});

test('a name is still escaped', () => {
  assert.equal(nameHtml('A<b>/"C"'), 'A&lt;b&gt;/<span class="sb"><wbr></span>&quot;C&quot;');
  assert.equal(nameHtml(''), '');
});

test('the medicine heading, the card name and the list row use nameHtml', () => {
  assert.match(medicine, /<h1 class="pkg-name">\$\{nameHtml\(e\.name \|\| t\.unavailable\)\}<\/h1>/);
  assert.match(lib, /<h\$\{level\} class="pkg-name"><a href="\$\{esc\(resultHref\(e, medicine\)\)\}">\$\{nameHtml\(/);
  assert.match(lib, /<a class="row-name" href="\$\{esc\(resultHref\(e, groupLink\)\)\}">\$\{nameHtml\(/);
});

test('the heading breaks inside a word only as a last resort', () => {
  const css = fs.readFileSync('site/style.css', 'utf8');
  assert.match(css, /\.med-head h1\{[^}]*overflow-wrap:anywhere/);
  assert.doesNotMatch(css, /\.med-head h1\{[^}]*word-break:\s*break-all/);
});

test('on a phone the heading scales with the width and stays above body size', () => {
  const css = fs.readFileSync('site/style.css', 'utf8');
  assert.match(css, /@media \(max-width:640px\)\{\.med-head h1\{font-size:clamp\(1\.4rem,7vw,2\.35rem\)\}\}/);
});

test('the slash break points apply on a phone only', () => {
  const css = fs.readFileSync('site/style.css', 'utf8');
  assert.match(css, /\r?\n\.sb\{display:none\}\r?\n@media \(max-width:640px\)\{\.sb\{display:inline\}\}/);
});
