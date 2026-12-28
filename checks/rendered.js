// What checks/rendered.py asks a page in the browser. Each function returns [{rule, message, where}]. Nothing is judged by a class name, so
// a new page or a new design is checked as it comes. Only CLAIMS knows some wording of the site: the sentences of the safety rules in AGENTS.md.
window.rendered = (() => {
const out = (rule, message, where) => ({rule, message, where: String(where ?? '').replace(/\s+/g, ' ').trim().slice(0, 160)});
const name = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/)[0] : '');
const describe = e => `${name(e.parentElement ?? e)} > ${name(e)} "${(e.textContent || e.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 60)}"`;
// A wrapper with `display: contents` has no box of its own, and the browser calls it invisible: the box around it counts.
const shown = e => boxOf(e).checkVisibility({visibilityProperty: true, opacityProperty: true});
const texts = function* (root = document.body) {
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) if (walk.currentNode.data.trim() && !walk.currentNode.parentElement.closest('script, style, noscript, template')) yield walk.currentNode;
};
const rectsOf = (node, from = 0, to = node.length) => {
  const range = document.createRange();
  range.setStart(node, from); range.setEnd(node, to);
  return [...range.getClientRects()].filter(r => r.width >= 1 && r.height >= 1);
};
const lines = rects => rects.reduce((tops, r) => tops.some(t => Math.abs(t - r.top) < r.height / 2) ? tops : [...tops, r.top], []).length;
const CLEAR = /^rgba\(.*, 0\)$|^transparent$/;  // a colour that shows nothing; "rgb(0, 0, 0)" is black
// The lines of a text that a reader can see, or can scroll to: not text for screen readers only.
const seen = node => { const e = node.parentElement; return shown(e) ? rectsOf(node).filter(r => { const v = seenPart(r, e, false); return v && v.right - v.left > r.width / 2 && v.bottom - v.top > r.height / 2; }) : []; };
const pinned = e => { for (let p = e; p && p !== document.body; p = p.parentElement) if (['fixed', 'sticky'].includes(getComputedStyle(p).position)) return p; return null; };

// A row or a list that explains the fields of a data file: "null when it could not be told". It says nothing about a package.
const explains = e => Boolean(e.closest('tr, dl')?.querySelector('code'));

// ---- The words and values
const NOT_A_VALUE = /\bundefined\b|\bNaN\b|\bnull\b|\[object \w+\]|\bInvalid Date\b|\$\{|\{[a-z_]+\}|%[sd]\b/;
// Words that are in nearly every sentence of one language and never a word of the other, or of a medicine's name.
const COMMON = {en: /(?:^|[\s(])(the|of|and|this|that|with|from|does|was|were|have|which|when|your)(?=[\s,.;:)?]|$)/gi, fi: /(?:^|[\s(])(ja|ei|tai|että|kun|jos|ovat|ole|tämä|joka|joita|voi|myös|mutta|sekä)(?=[\s,.;:)?]|$)/gi};
const words = () => {
  const found = [], attributes = ['aria-label', 'title', 'alt', 'placeholder', 'aria-description'];
  const pieces = [...texts()].filter(n => shown(n.parentElement)).map(n => [n.parentElement, n.data, false]);
  for (const e of document.body.querySelectorAll('*')) for (const a of attributes) if (e.getAttribute(a) && shown(e)) pieces.push([e, e.getAttribute(a), true]);
  pieces.push([document.documentElement, document.title]);
  for (const [e, text, label] of pieces) {
    const lang = (e.closest('[lang]')?.lang || '').slice(0, 2);
    if (NOT_A_VALUE.test(text) && !explains(e)) found.push(out('no-value-is-code', `the page shows ${text.match(NOT_A_VALUE)[0]}`, `${describe(e)}: ${text}`));
    const other = lang === 'en' ? 'fi' : lang === 'fi' ? 'en' : null;
    if (other && new Set((text.match(COMMON[other]) || []).map(w => w.trim().toLowerCase())).size > 1)
      found.push(out('marked-language', `a sentence in ${other} has no lang="${other}"`, `${describe(e)}: ${text}`));
    // A single word: a form, a unit or the name of a substance that has no English text. A label is plain text and cannot mark a part of itself.
    const finnish = lang === 'en' && (text.toLowerCase().replaceAll('\u00ad', '').match(/(?<![\p{L}\d])\p{L}{3,}/gu) || []).filter(w => window.finnishWords?.has(w));
    if (finnish?.length) found.push(out('marked-language', label ? 'a label on an English page has a Finnish word' : 'a Finnish word on an English page has no lang="fi"', `${finnish.join(', ')} in ${describe(e)}: ${text}`));
    // A date is 1.12.2026, a time 12.30; a number of a law or a version has more points.
    const number = lang === 'fi' ? /(?<![\d.,/-])\d+\.\d+(?![\d.]|\s?(?:asti|mennessä))(?=\s?(?:mg|g|ml|mikrog|µg|%|kg|l|mm|cm|milj|€))/ : lang === 'en' ? /(?<![\d.,])(?!\d{1,3}(?:,\d{3})+(?!\d))\d+,\d+(?=\s?(?:mg|g|ml|microg|µg|%|kg|l|mm|cm|million)\b)/ : null;
    if (number?.test(text)) found.push(out('decimal-separator', `a number has the decimal separator of the other language (${lang})`, `${describe(e)}: ${text}`));
  }
  return found;
};

// ---- What the page may not leave open (the safety wording of AGENTS.md): a package that is not on the list can still be hard to get, and one that left the list too.
const CLAIMS = [
  {rule: 'not-listed-is-not-available', message: 'says that something is not on the list, and not that a pharmacy can still be without it',
    says: /\bnot on (?:Fimea[’']s |the )?(?:shortage )?list\b|(?<!\p{L})ei (?:nyt )?(?:ole )?(?:Fimean )?(?:saatavuushäiriö)?listalla/iu,
    needs: /(?:does|do) not (?:show|mean|tell|say)|not a stock check|not necessarily available|(?<!\p{L})ei(?:vät)? (?:osoita|tarkoita|kerro|näytä|välttämättä)|ei (?:\p{L}+ )?välttämättä|ei ole varasto/iu},
  {rule: 'left-the-list-is-not-supplied', message: 'says that something has left the list, and not that this does not show that supply returned',
    // Not after a number: "53% left the list" is about all packages.
    says: /(?<!\d[\s%]{1,3})(?:\bno longer on (?:Fimea[’']s |the )?(?:shortage )?list\b|(?<!\b(?:has|have) )\bleft (?:the|Fimea[’']s) list\b|\blast listed on\b|\b(?:was|were) on it earlier\b|(?<!\p{L})(?:ei enää (?:Fimean )?listalla|poistun\p{L}* listalta|listalta poistun\p{L}*|viimeksi listalla|oli\p{L}* siellä aiemmin))/iu,
    needs: /\b(?:does|do) not (?:show|mean)[^.]*\bsuppl|(?<!\p{L})ei(?:vät)? (?:osoita|tarkoita)[^.]*saatavuu/iu},
];
const claims = (root = 'main') => {
  const page = document.querySelector(root), aside = [...page.querySelectorAll('tr, dl')].filter(explains).map(e => [e, e.style.display]);
  for (const [e] of aside) e.style.display = 'none';
  const whole = page.innerText.replace(/\u00ad/g, '').replace(/\s+/g, ' ');
  for (const [e, display] of aside) e.style.display = display;
  return CLAIMS.flatMap(({rule, message, says, needs}) => {
    const claim = whole.match(says);
    return claim && !needs.test(whole) ? [out(rule, message, whole.slice(Math.max(0, claim.index - 60), claim.index + 100))] : [];
  });
};

// A sentence with a number of packages, and the rows under it: "5 interchangeable packages have no reported shortage" above five rows that say "No reported shortage".
const counts = () => {
  const found = [];
  for (const section of document.querySelectorAll('main section, main article, main')) {
    const rows = [...section.querySelectorAll('tr, li, article')].filter(r => shown(r) && !r.querySelector('tr, li, article'));
    const states = new Map();
    for (const row of rows) for (const e of row.querySelectorAll('span, p, strong')) if (!e.children.length && /^\D+ \D{4,60}$/.test(e.textContent.trim())) {
      const state = e.textContent.trim().toLowerCase();
      states.set(state, (states.get(state) || new Set()).add(row));
    }
    for (const p of section.querySelectorAll('p')) if (p.closest('section, article, main') === section && !rows.some(r => r.contains(p)) && shown(p)) for (const sentence of p.innerText.split(/(?<=\.)\s/))
      for (const [state, those] of states) {
        const n = ` ${sentence.toLowerCase().replace(/[.,:;]/g, ' ')} `.includes(` ${state} `) && sentence.match(/^(?:all )?(\d+)\s(?!%|\p{L}+ of )/iu);
        if (n && those.size > 1 && Number(n[1]) !== those.size) found.push(out('a-count-agrees-with-its-rows', `a sentence says how many rows say "${state}", and the number is another`, `${sentence} (${those.size} rows)`));
      }
  }
  return found;
};

// ---- The lines
const breaks = () => {
  const found = [];
  for (const node of texts()) {
    const e = node.parentElement, style = getComputedStyle(e);
    if (e.closest('svg, code, pre, kbd') || lines(rectsOf(node)) < 2 || lines(seen(node)) < 2) continue;
    for (const word of node.data.matchAll(/\S+/g)) {
      if (word[0].length < 2 || lines(rectsOf(node, word.index, word.index + word[0].length)) < 2) continue;
      const top = i => rectsOf(node, i, i + 1).at(-1)?.top;
      for (let i = word.index + 1, last = top(word.index); i < word.index + word[0].length; i++) {
        const now = top(i), before = node.data[i - 1], after = node.data[i];
        if (now === undefined) continue;
        if (now - last > 4) {
          const right = node.data.slice(i, word.index + word[0].length), text = `${node.data.slice(word.index, i)} | ${right}`;
          if (/^[^\p{L}\p{N}]+$/u.test(right)) found.push(out('no-lone-mark', 'a mark stands alone on a line', `${describe(e)}: ${text}`));
          // The browser writes a hyphen at a soft hyphen and with `hyphens: auto`. A long address or number may break anywhere.
          else if (/\p{L}/u.test(before) && /\p{L}/u.test(after) && style.hyphens !== 'auto' && !/[/@.]\p{L}+[/@.]/u.test(word[0])) found.push(out('no-broken-word', 'a word is broken without a hyphen', `${describe(e)}: ${text}`));
        }
        last = now;
      }
    }
  }
  // A date, a number or a number with its unit that is all of a cell or a label.
  const whole = /^(?:\d{1,2}\s(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\p{L}{0,6}\.?(?:\s\d{4})?|\d{1,2}\.\d{1,2}\.(?:\d{4})?|\d{4}-\d{2}-\d{2}|[\d\s,.]*\d\s?(?:%|(?:mg|g|kg|ml|l|km|pv|kpl|€))?)$/iu;
  for (const e of document.body.querySelectorAll('td, th, dt, dd, time, button, a, span, b, strong')) {
    let block = e;
    while (block.parentElement && ['inline', 'contents'].includes(getComputedStyle(block).display)) block = block.parentElement;
    if (block.textContent.trim() !== e.textContent.trim()) continue;  // in a sentence a date may go on in the next line
    const text = e.textContent.replace(/\s+/g, ' ').trim();
    if (text.length < 30 && whole.test(text) && !e.querySelector('*') && lines([...texts(e)].flatMap(seen)) > 1) found.push(out('no-broken-date', 'a date or a number that is all of a cell or a label is on two lines', describe(e)));
  }
  return found;
};

// ---- What lies on what
const covered = () => {
  const found = [], drawn = [];
  for (const node of texts()) {
    const e = node.parentElement;
    if (!readable(node) || pinned(e)) continue;
    // The middle of the line, where the letters are: lines with little space between them may touch.
    for (const r of rectsOf(node)) if (seenPart(r, e, true)) drawn.push({e, node, left: r.left, right: r.right, top: r.top + r.height * 0.25, bottom: r.bottom - r.height * 0.25});
  }
  drawn.sort((a, b) => a.top - b.top);
  for (let i = 0; i < drawn.length; i++) for (let j = i + 1; j < drawn.length && drawn[j].top < drawn[i].bottom; j++) {
    const a = drawn[i], b = drawn[j], wide = Math.min(a.right, b.right) - Math.max(a.left, b.left), high = Math.min(a.bottom, b.bottom) - b.top;
    if (a.node !== b.node && wide > 3 && high > 2) found.push(out('text-is-not-covered', 'a text lies on another text', `${describe(a.e)} and ${describe(b.e)}`));
  }
  for (const svg of document.querySelectorAll('svg')) {
    if (!shown(svg)) continue;
    const labels = drawn.filter(t => t.e.closest('svg') === svg), marks = [], points = [];
    for (const shape of svg.querySelectorAll('path, polyline, line, circle')) {
      const style = getComputedStyle(shape), matrix = shape.getScreenCTM();
      const line = style.stroke !== 'none' && parseFloat(style.strokeWidth) > 0 && parseFloat(style.strokeOpacity) * parseFloat(style.opacity) > 0.3, filled = style.fill !== 'none' && !CLEAR.test(style.fill);
      if (!shown(shape) || shape.closest('defs, pattern, clipPath, mask') || !matrix || !(line || filled)) continue;
      if (shape.tagName === 'circle') {
        const c = new DOMPoint(shape.cx.baseVal.value, shape.cy.baseVal.value).matrixTransform(matrix), r = shape.r.baseVal.value * Math.abs(matrix.a);
        if (r > 0) { marks.push({shape, x: c.x, y: c.y, r}); points.push({shape, x: c.x, y: c.y}); }
      } else if (line) {
        // Only what shows data: a line of the grid goes straight across the whole drawing.
        const box = shape.getBoundingClientRect(), long = shape.getTotalLength();
        if (box.width < 1 || box.height < 1 || !long) continue;
        for (let at = 0; at <= long; at += Math.max(1, long / 600)) { const p = shape.getPointAtLength(at).matrixTransform(matrix); points.push({shape, x: p.x, y: p.y}); }
      }
    }
    const frame = svg.getBoundingClientRect();
    for (const t of labels) {
      if (getComputedStyle(svg).overflow !== 'visible' && Math.max(frame.left - t.left, t.right - frame.right) > 1) found.push(out('text-is-not-cut', 'a drawing cuts off a part of its text', describe(t.e)));
      const hit = points.find(p => p.x > t.left && p.x < t.right && p.y > t.top && p.y < t.bottom);
      if (hit) found.push(out('text-is-not-covered', 'a text of a drawing lies on a line or a mark', `${describe(t.e)} on ${name(hit.shape)}`));
    }
    marks.sort((a, b) => a.x - b.x);
    let hidden = 0;
    for (let i = 0; i < marks.length; i++) for (let j = i + 1; j < marks.length && marks[j].x - marks[i].x < marks[i].r * 2; j++) {
      const a = marks[i], b = marks[j], d = Math.hypot(a.x - b.x, a.y - b.y), r = Math.min(a.r, b.r);
      // The part of the smaller mark that the other one covers, for two circles of about the same size.
      const part = d >= 2 * r ? 0 : d < 0.01 ? 1 : (2 * r * r * Math.acos(d / (2 * r)) - d / 2 * Math.sqrt(4 * r * r - d * d)) / (Math.PI * r * r);
      if (part > 0.5) { hidden++; break; }
    }
    if (hidden) found.push(out('marks-are-not-covered', 'a mark of a drawing covers more than half of another', `${hidden} of ${marks.length} marks of ${describe(svg)}`));
  }
  return found;
};

// ---- Empty space
const empty = () => {
  const spans = [];
  const main = document.querySelector('main') ?? document.body;
  for (const node of texts(main)) for (const r of seen(node)) spans.push([r.top, r.bottom]);
  for (const e of main.querySelectorAll('img, svg, input, button, select, textarea, canvas, video, hr')) if (shown(e)) { const r = e.getBoundingClientRect(); if (r.height > 0) spans.push([r.top, r.bottom]); }
  spans.sort((a, b) => a[0] - b[0]);
  // A page with little on it is filled up at the end; only a gap before something else pushes that away.
  let end = Math.max(0, main.getBoundingClientRect().top), worst = 0;
  for (const [top, bottom] of spans) { worst = Math.max(worst, top - end); end = Math.max(end, bottom); }
  return worst > innerHeight / 3 ? [out('no-empty-screen', 'more than a third of the window is empty before the next text', `${Math.round(worst)} px of ${innerHeight} px`)] : [];
};

// ---- Width
const sideways = () => {
  const root = document.documentElement, over = root.scrollWidth - root.clientWidth;
  if (over <= 1) return [];
  let worst = null;
  // What lies in a box that scrolls or clips does not make the page wider.
  const inside = e => { for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) if (getComputedStyle(p).overflowX !== 'visible') return true; return false; };
  for (const e of document.body.querySelectorAll('*')) { const r = e.getBoundingClientRect(); if (r.right > (worst?.right ?? root.clientWidth + 1) && shown(e) && !inside(e)) worst = {right: r.right, e}; }
  return [out('fits-the-window', 'is wider than the window', `${root.scrollWidth} px in ${root.clientWidth} px: ${worst ? describe(worst.e) : ''}`)];
};
// Text that its own box cuts off, and that nobody can scroll to.
const cut = () => {
  const found = [];
  for (const node of texts()) {
    const e = node.parentElement;
    if (e.closest('svg') || !shown(e)) continue;
    for (let p = e; p && p !== document.body; p = p.parentElement) {
      const s = getComputedStyle(p), b = p.getBoundingClientRect();
      if (b.width <= 1 || b.height <= 1 || ['auto', 'scroll'].includes(s.overflowX) || ['auto', 'scroll'].includes(s.overflowY)) break;
      if (['absolute', 'fixed'].includes(s.position) && (b.right < 0 || b.bottom + scrollY < 0)) break;
      if (s.textOverflow === 'ellipsis' || s.webkitLineClamp !== 'none') break;
      const lost = rectsOf(node).some(r => (s.overflowX !== 'visible' && Math.max(r.right - b.right, b.left - r.left) > 2) || (s.overflowY !== 'visible' && Math.max(r.bottom - r.height / 4 - b.bottom, b.top - r.top - r.height / 4) > 2));
      if (lost) { found.push(out('text-is-not-cut', 'a box cuts off a part of its text', `${describe(e)} in ${name(p)}`)); break; }
    }
  }
  return found;
};
// Text of twice the size, as a browser makes it that enlarges the text alone.
const enlarge = factor => {
  const sizes = [...document.querySelectorAll('body, body *')].filter(e => !e.closest('svg')).map(e => { const s = getComputedStyle(e); return [e, parseFloat(s.fontSize), /px$/.test(s.lineHeight) ? parseFloat(s.lineHeight) : 0]; });
  for (const [e, size, line] of sizes) { e.style.setProperty('font-size', `${size * factor}px`, 'important'); if (line) e.style.setProperty('line-height', `${line * factor}px`, 'important'); }
};

// ---- Controls
const LOOK = ['color', 'backgroundColor', 'backgroundImage', 'borderTopColor', 'borderBottomColor', 'borderTopWidth', 'borderBottomWidth', 'borderTopStyle', 'borderBottomStyle', 'outlineStyle', 'outlineWidth', 'outlineColor', 'boxShadow',
  'fontWeight', 'textDecorationLine', 'fill', 'stroke', 'strokeWidth', 'content', 'opacity', 'display', 'width', 'height', 'transform', 'accentColor'];
// What is behind a box that has no colour of its own.
const behind = e => { for (let p = e; p; p = p.parentElement) { const c = getComputedStyle(p).backgroundColor; if (!CLEAR.test(c)) return c; } return ''; };
const look = e => [e, ...e.querySelectorAll('*')].flatMap(x => [null, '::before', '::after'].map(pseudo => {
  const s = getComputedStyle(x, pseudo);
  if (pseudo && ['none', 'normal'].includes(s.content)) return '';
  // An outline or a border that is not drawn has a colour all the same.
  return LOOK.filter(p => !(p === 'width' || p === 'height') || pseudo).map(p => /^outline/.test(p) && s.outlineStyle === 'none' || /^borderTop/.test(p) && s.borderTopStyle === 'none' || /^borderBottom/.test(p) && s.borderBottomStyle === 'none' ? '' : p === 'backgroundColor' && !pseudo ? behind(x) : s[p]).join();
}));
const CHOSEN = ['aria-pressed', 'aria-selected', 'aria-checked', 'aria-current'];
const chosen = () => {
  const found = [], isOn = (e, a) => { const v = e.getAttribute(a); return v !== null && v !== 'false' && v !== ''; };
  for (const a of CHOSEN) for (const on of document.querySelectorAll(`[${a}]`)) {
    if (!isOn(on, a) || !shown(on)) continue;
    // The nearest box that has a control of the same kind that is not chosen.
    let off = null;
    for (let box = on.parentElement; box && box !== document.body && !off; box = box.parentElement) off = [...box.querySelectorAll(on.tagName)].find(e => !isOn(e, a) && shown(e) && !e.disabled && (a === 'aria-current' || e.hasAttribute(a)));
    if (!off) continue;
    const [x, y] = [look(on), look(off)];
    if (x[0] === y[0] && x[1] === y[1] && x[2] === y[2] && x.join('|').length && new Set(x).size === new Set(y).size && [...new Set(x)].every(v => y.includes(v))) found.push(out('chosen-can-be-seen', `the chosen one looks like the others (${a})`, `${describe(on)} and ${describe(off)}`));
  }
  return found;
};
const CONTROLS = 'a[href], button, input, select, textarea, summary, [tabindex]';
const controls = () => [...document.querySelectorAll(CONTROLS)].filter(e => shown(e) && !e.disabled && e.tabIndex >= 0 && e.type !== 'hidden' && e.getBoundingClientRect().width > 1);
// Each control as the keyboard comes to it: it must look different, and not lie under a bar that stays.
const focus = limit => {
  const found = [], all = controls(), step = Math.max(1, all.length / limit), kinds = new Set();
  for (let i = 0; i < all.length; i += step) {
    const e = all[Math.floor(i)], around = [e, e.parentElement, e.parentElement.parentElement];
    document.activeElement?.blur();
    const before = around.map(x => look(x)[0]).join() + look(e).join();
    e.focus({focusVisible: true});
    if (document.activeElement !== e) continue;
    if (before === around.map(x => look(x)[0]).join() + look(e).join() && !kinds.has(name(e))) { kinds.add(name(e)); found.push(out('focus-can-be-seen', 'a control looks the same with and without the keyboard on it', describe(e))); }
    // All of it must be hidden: a tall box may start under the bar.
    const r = e.getBoundingClientRect(), x = Math.max(1, Math.min((r.left + r.right) / 2, innerWidth - 2)), bars = [r.top + 2, (r.top + r.bottom) / 2, r.bottom - 2].map(y => {
      const at = document.elementsFromPoint(x, Math.max(1, Math.min(y, innerHeight - 2)))[0];
      return at && !e.contains(at) && !at.contains(e) ? pinned(at) : null;
    }), bar = bars.every(Boolean) && bars[0];
    if (bar && !bar.contains(e) && !kinds.has('bar')) { kinds.add('bar'); found.push(out('nothing-under-the-bar', 'the keyboard comes to a control under a bar that stays', `${describe(e)} under ${name(bar)}`)); }
  }
  return found;
};
// Each link to a place on the page itself.
const places = async () => {
  const found = [], seen = new Set();
  for (const link of document.querySelectorAll('a[href*="#"]')) {
    const to = new URL(link.href), id = decodeURIComponent(to.hash.slice(1));
    if (to.origin + to.pathname + to.search !== location.origin + location.pathname + location.search || !id || seen.has(id) || !shown(link)) continue;
    seen.add(id);
    const before = document.body.innerHTML.length;
    scrollTo(0, id.length % 2 ? 0 : document.documentElement.scrollHeight);
    link.click();
    await new Promise(done => setTimeout(done, 60));
    const target = document.getElementById(id);
    if (!target) { if (document.body.innerHTML.length === before) found.push(out('a-link-leads-somewhere', 'a link to a place on the page leads nowhere', `${describe(link)} #${id}`)); continue; }
    const text = [...texts(target)].find(n => shown(n.parentElement)), r = text ? rectsOf(text)[0] : target.getBoundingClientRect();
    if (!r || !shown(target)) continue;
    const at = document.elementsFromPoint(Math.min(r.left + 3, innerWidth - 2), Math.max(r.top + r.height / 2, 1)).find(x => shown(x)), bar = at && !target.contains(at) && pinned(at);
    if (bar && !bar.contains(target) || r.bottom < 0) found.push(out('nothing-under-the-bar', 'a link goes to a place that is under a bar that stays', `#${id} under ${bar ? name(bar) : 'the edge of the window'}`));
  }
  return found;
};
// A control keeps its size while it moves: a finger that aims at it must not miss. Its size is its smallest side.
const moving = () => {
  const found = [], size = e => { const r = e.getBoundingClientRect(); return Math.min(r.width, r.height); };
  const all = controls(), animations = document.getAnimations().filter(a => a.effect?.target && a.effect.getComputedTiming().endTime < 1e5);
  const still = () => { for (const a of animations) { a.pause(); a.currentTime = a.effect.getComputedTiming().endTime; } return all.map(size); };
  const end = still();
  for (const part of [0, 0.1, 0.3]) {
    for (const a of animations) a.currentTime = a.effect.getComputedTiming().endTime * part;
    all.forEach((e, i) => { if (size(e) < end[i] - 0.5) found.push(out('a-control-keeps-its-size', 'a control is smaller while it moves', `${describe(e)}: ${size(e).toFixed(1)} px, then ${end[i].toFixed(1)} px`)); });
  }
  still();
  return found;
};
// ---- Two items of a list that say the same: nobody can choose between them, whether they lead to two things or to one.
const twins = () => {
  const found = [], said = e => (e.innerText || '').replace(/\s+/g, ' ').trim();
  for (const list of document.body.querySelectorAll('ul, ol, tbody, div, section, dl')) {
    const before = new Set();
    for (const e of list.children) {
      const text = shown(e) && (e.matches('a[href], button') || e.querySelector('a[href], button')) ? said(e) : '';
      if (text.length < 8) continue;
      if (before.has(text)) { found.push(out('two-items-can-be-told-apart', 'two items of a list say the same', describe(e))); break; }
      before.add(text);
    }
  }
  return found;
};
// ---- A control is called by what it shows: who says "click Follow" to the browser needs a label with that word in it. (The rule of axe for this is switched off by default, and it
// reads two words of two boxes as one.)
const labels = () => {
  const found = [], plain = text => text.toLowerCase().normalize('NFC').replace(/[^\p{L}\p{N}]+/gu, '');
  for (const e of document.querySelectorAll('a[href][aria-label], button[aria-label], summary[aria-label], [role=button][aria-label], [role=link][aria-label], [role=tab][aria-label]')) {
    if (!shown(e)) continue;
    const said = [...texts(e)].filter(n => shown(n.parentElement) && !n.parentElement.closest('[aria-hidden=true]') && seen(n).length).map(n => n.data).join(' ');
    if (plain(said) && !plain(e.getAttribute('aria-label')).includes(plain(said))) found.push(out('a-label-has-the-visible-text', 'the label of a control does not have the text that the control shows', `${name(e)} shows "${said}", its label is "${e.getAttribute('aria-label')}"`));
  }
  return found;
};
return {labels, twins, words, claims, counts, breaks, covered, empty, sideways, cut, enlarge, chosen, focus, places, moving};
})();
