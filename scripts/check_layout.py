"""Layout rules for the rendered pages (scripts/check_pages.py runs them in a browser). scripts/check_design.py reads the style sheet only;
this reads what the browser draws.

At each width a page must not scroll sideways, no text or box may stick out of its container or of the window, `body` text is at least
BODY_PX, no text is under SMALL_PX, text in the rows of a list or table is at least ROW_PX, and at 1440 px text that can be seen in the main
content starts in the upper half of the first screen. At 360 and 390 px a medicine page heading wraps only at spaces, slashes or soft hyphens.
Closed folds are opened before the widths are measured. The sizes are those of
docs/DESIGN.md. A box may reach outside its container by as much as its own negative margin says, and inside a box that scrolls sideways.

The base branch's pages are measured in the same way, from the same data. A broken medicine heading always fails. For other faults, the head fails when it has more of its kind than the base:
- A fault in a list row that has a package number (VNR) or a link is counted for that key (the VNR, else the link with no ./ and no fragment and
  its query parameters sorted), per page, language, width and rule. The same key in several rows counts together, never by order.
- Every other fault is counted per page, language, width and rule. No section, heading, label, class, order or text is part of a count.
There is no list of exceptions. A fault that moves from one row without a key to another with the count unchanged is not reported.
"""
WIDTHS = (360, 390, 768, 1024, 1440)
# The window a page is loaded in, and the widths it is then resized to. Scripts decide some things at load time (open filters, the closed
# chart), and their limit is 760 px, so each side of it has its own load.
LOADS = ((390, (390, 360)), (1440, (1440, 1024, 768)))
HEIGHT = 900
BODY_PX = 18
SMALL_PX = 14
ROW_PX = 16
FIRST_SCREEN = HEIGHT // 2
NOTHING_SEEN = 10 ** 6  # the value of a first screen with no content at all: worse than any position

# What a reader can see, shared with check_elements.py. `seenPart` is the part of `rect`, drawn for element `e`, that is left after every
# box around it has cut it, or null when it is not drawn at all. A box that scrolls cuts only with `scrollers`: the reader can scroll it.
SEEN = r'''
const boxOf = e => { while (e.parentElement && getComputedStyle(e).display === 'contents') e = e.parentElement; return e; };
const seenPart = (rect, e, scrollers) => {
  // A `display:contents` wrapper (the two languages of the EU pages) has no box of its own and counts as invisible to checkVisibility.
  if (!boxOf(e).checkVisibility({visibilityProperty: true, opacityProperty: true})) return null;
  let left = Math.max(rect.left, -scrollX), right = Math.min(rect.right, document.documentElement.scrollWidth - scrollX);
  let top = Math.max(rect.top, -scrollY), bottom = rect.bottom;
  const cuts = o => o === 'hidden' || o === 'clip' || (scrollers && (o === 'auto' || o === 'scroll'));
  for (let p = e; p && p !== document.documentElement; p = p.parentElement) {
    const s = getComputedStyle(p);
    if (parseFloat(s.opacity) < 0.1 || /^inset\((50|100)%/.test(s.clipPath) || /^rect\(0(px)?,? 0(px)?,? 0(px)?,? 0(px)?\)$/.test(s.clip)) return null;
    if (p === document.body || s.display === 'contents' || s.display === 'inline') continue;
    const b = p.getBoundingClientRect();
    if (cuts(s.overflowX)) { left = Math.max(left, b.left); right = Math.min(right, b.right); }
    if (cuts(s.overflowY)) { top = Math.max(top, b.top); bottom = Math.min(bottom, b.bottom); }
  }
  return right - left >= 1 && bottom - top >= 1 ? {left, right, top, bottom} : null;
};
const lineRects = node => { const range = document.createRange(); range.selectNodeContents(node); return [...range.getClientRects()].filter(r => r.width >= 1 && r.height >= 1); };
// Every line of this text can be read: drawn, in a visible colour and size, and at least half of it not cut away.
const readable = node => {
  const e = node.parentElement, s = getComputedStyle(e), rects = lineRects(node);
  if (!rects.length || parseFloat(s.fontSize) < 1 || (!e.closest('svg') && /rgba\(.*, 0\)$|^transparent$/.test(s.color))) return false;
  return rects.every(r => { const v = seenPart(r, e, false); return !!v && (v.right - v.left) * (v.bottom - v.top) >= 0.5 * r.width * r.height; });
};
'''

PROBE = r'''
const W = document.documentElement.clientWidth, found = new Map(), first = {y: null};
const one = x => x.tagName.toLowerCase() + (typeof x.className === 'string' && x.className.trim() ? '.' + x.className.trim().split(/\s+/).join('.') : x.id ? '#' + x.id : '');
// Where the element is: up to four tags with their classes, from the nearest id down.
const path = e => {
  const parts = [];
  for (let x = e; x && x !== document.body && parts.length < 4; x = x.parentElement) { parts.unshift(one(x) + (x.id && typeof x.className === 'string' && x.className.trim() ? '#' + x.id : '')); if (x.id) break; }
  return parts.join(' > ') || 'body';
};
// The key of a list row, only when it names a package: its package number (VNR), from `data-vnr` or the `vnr` of a link, else its first link
// with no ./ and no fragment and all query parameters sorted. Every other row has no key, and neither has an element outside a row.
// Heading, label, class, section and order are never part of a key.
const ROWS = 'tr, article, li';
const keyOf = row => {
  let vnr = (row.getAttribute('data-vnr') || '').trim(), page = '';
  for (const a of row.querySelectorAll('a[href]')) {
    const href = a.getAttribute('href').trim();
    let u; try { u = new URL(href, /^(https?|file):/.test(document.baseURI) ? document.baseURI : 'http://page.invalid/'); } catch (_) { continue; }
    if (href.startsWith('#') || !['http:', 'https:', 'file:'].includes(u.protocol)) continue;
    if (!vnr && u.searchParams.get('vnr')) vnr = u.searchParams.get('vnr').trim();
    if (!page) page = u.pathname + [...u.searchParams].sort(([a, x], [b, y]) => a < b ? -1 : a > b ? 1 : x < y ? -1 : x > y ? 1 : 0).map(([k, v], i) => (i ? '&' : '?') + k + '=' + v).join('');
  }
  return vnr ? 'vnr:' + vnr : page ? 'link:' + page : '';
};
const rowKeys = new Map();
const rowOf = e => {
  const row = e.closest(ROWS);
  if (!row) return '';
  if (!rowKeys.has(row)) rowKeys.set(row, keyOf(row));
  return rowKeys.get(row);
};
// One fault for each rule and element, with its worst value.
const add = (rule, e, value, text) => {
  if (!found.has(e)) found.set(e, new Map());
  const old = found.get(e).get(rule), worse = !old || (['small-text', 'list-row-text', 'body-text'].includes(rule) ? value < old.value : value > old.value);
  if (worse) found.get(e).set(rule, {rule, element: path(e), row: rowOf(e), value: Math.round(value * 10) / 10, text: (text ?? e.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, 60)});
};
// Hidden from the eye on purpose: not drawn, text for screen readers only, or parked far outside the window.
const hidden = e => {
  e = boxOf(e);
  if (!e.checkVisibility({visibilityProperty: true, opacityProperty: true})) return true;
  for (let p = e; p && p !== document.documentElement; p = p.parentElement) {
    const s = getComputedStyle(p), r = p.getBoundingClientRect();
    if ((s.position === 'absolute' || s.position === 'fixed') && (r.right <= 0 || r.bottom <= -scrollY || r.width <= 1 || r.height <= 1)) return true;
    if (s.overflowX === 'hidden' && r.width <= 1) return true;
  }
  return false;
};
// The nearest box around `e` that scrolls or clips sideways by itself, or null.
const frame = e => {
  for (let p = e.parentElement; p && p !== document.body && p !== document.documentElement; p = p.parentElement)
    if (getComputedStyle(p).overflowX !== 'visible') return p;
  return null;
};
const scrolls = e => { const f = frame(e); return !!f && ['auto', 'scroll'].includes(getComputedStyle(f).overflowX); };
const block = e => { while (e && ['inline', 'contents'].includes(getComputedStyle(e).display)) e = e.parentElement; return e; };
const scroll = document.documentElement.scrollWidth;
if (scroll > W + 1) add('sideways-scroll', document.body, scroll, `${scroll} px wide in a ${W} px window`);
const bodySize = parseFloat(getComputedStyle(document.body).fontSize);
const sticksOut = (e, rect, text) => {
  if ((rect.right > W + 1 || rect.left < -1) && !frame(e)) add('outside-window', e, Math.max(rect.right - W, -rect.left), text);
};
const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
while (walker.nextNode()) {
  const node = walker.currentNode, e = node.parentElement;
  if (!node.textContent.trim() || e.closest('script, style, noscript, option')) continue;
  const range = document.createRange(); range.selectNodeContents(node);
  const rect = range.getBoundingClientRect();
  if (rect.width < 2 || rect.height < 2) continue;
  if (e.closest('main') && getComputedStyle(e).visibility !== 'hidden') {
    for (const line of lineRects(node)) {
      const v = seenPart(line, e, true);
      if (v && (first.y === null || v.top + scrollY < first.y)) first.y = v.top + scrollY;
    }
  }
  if (hidden(e)) continue;
  const text = node.textContent.trim();
  let size = parseFloat(getComputedStyle(e).fontSize);
  const svg = e.closest('svg');
  if (svg && e.getScreenCTM) size *= Math.abs(e.getScreenCTM().a);   // text in a drawing is scaled with it
  if (size < SMALL_PX - 0.05) add('small-text', e, size, text);
  else if (size < ROW_PX - 0.05 && e.closest('main tbody tr, main ul > li, main ol > li') && !e.closest('nav')) add('list-row-text', e, size, text);
  if (svg) continue;
  // A box that scrolls is allowed to be wider inside (docs/DESIGN.md: a wide table scrolls in its own box); a box that only clips cuts the text off.
  const clip = frame(e);
  if (clip && ['hidden', 'clip'].includes(getComputedStyle(clip).overflowX) && getComputedStyle(block(e)).textOverflow !== 'ellipsis') {
    const c = clip.getBoundingClientRect(), cut = Math.max(rect.right - c.right, c.left - rect.left);
    if (cut > 1) add('clipped-text', e, cut, text);
  }
  const box = block(e);
  if (box && box !== document.body && !scrolls(e) && getComputedStyle(box).overflowX === 'visible') {
    const b = box.getBoundingClientRect(), over = Math.max(...[...range.getClientRects()].map(r => Math.max(r.right - b.right, b.left - r.left)));
    if (over > 1) add('overflows-container', box, over, text);
  }
  sticksOut(e, rect, text);
}
for (const e of document.body.querySelectorAll('*')) {
  if (e.closest('svg') && e.tagName.toLowerCase() !== 'svg') continue;
  const rect = e.getBoundingClientRect();
  if (rect.width <= 1 || rect.height <= 1 || hidden(e)) continue;
  sticksOut(e, rect);
  const s = getComputedStyle(e);
  let parent = e.parentElement;
  while (parent && ['contents', 'inline'].includes(getComputedStyle(parent).display)) parent = parent.parentElement;
  // A box that is wider than its container: a table, a field, a picture, or a block that is moved or cannot shrink.
  if (!parent || parent === document.body || ['absolute', 'fixed'].includes(s.position) || s.display === 'inline' || scrolls(e)) continue;
  const p = parent.getBoundingClientRect();
  if (getComputedStyle(parent).overflowX !== 'visible' || p.width <= 1) continue;
  const bleed = margin => Math.max(0, -parseFloat(margin) || 0);
  const over = Math.max(rect.right - p.right - bleed(s.marginRight), p.left - rect.left - bleed(s.marginLeft));
  if (over > 1) add('overflows-container', e, over);
}
if (bodySize < BODY_PX - 0.05) add('body-text', document.body, bodySize, 'body');
// A slash may be followed by <span><wbr></span>. Keep the previous character across text nodes.
const headingBreaks = [];
if (W === 360 || W === 390) for (const heading of document.querySelectorAll('h1')) {
  const nodes = document.createTreeWalker(heading, NodeFilter.SHOW_TEXT), range = document.createRange();
  let text = '', last = null;
  const cuts = [];
  while (nodes.nextNode()) {
    const node = nodes.currentNode;
    for (let i = 0; i < node.length; i++) {
      range.setStart(node, i);
      range.setEnd(node, i + 1);
      // Chromium may include the preceding line's visible hyphen before the letter's own rectangle.
      const rects = range.getClientRects();
      const rect = rects[rects.length - 1];
      if (!rect) continue;
      if (last && rect.top - last.top > last.height / 2 && !/[\s/\u00ad]$/.test(text) && !/\s/.test(node.data[i])) cuts.push(text.length);
      text += node.data[i];
      last = rect;
    }
  }
  for (const cut of cuts) {
    const left = text.slice(0, cut).split(/[\s/]/).pop();
    const right = text[cut] === '/' ? '/' : text.slice(cut).split(/[\s/]/)[0];
    headingBreaks.push((left + ' | ' + right).replace(/\u00ad/g, '-'));
  }
}
return {found: [...found.values()].flatMap(rules => [...rules.values()]), firstContent: first.y, headingBreaks};
}'''


def probe_script():
    sizes = f'() => {{ const BODY_PX = {BODY_PX}, SMALL_PX = {SMALL_PX}, ROW_PX = {ROW_PX};\n'
    return sizes + SEEN + PROBE


def judge(measured, address, lang, width):
    """The faults of one page at one width, as dicts. `measured` is what the probe returned."""
    faults = [dict(f, address=address, lang=lang, width=width) for f in measured['found']]
    if address.startswith('laake/') and width in (360, 390):
        for split in measured['headingBreaks']:
            faults.append({'rule': 'heading-word-break', 'element': 'h1', 'value': 1, 'address': address, 'lang': lang, 'width': width, 'text': split})
    if width == max(WIDTHS):
        top = measured['firstContent']
        if top is None or top > FIRST_SCREEN:
            faults.append({'rule': 'empty-first-screen', 'element': 'main', 'value': NOTHING_SEEN if top is None else round(top), 'address': address, 'lang': lang, 'width': width,
                           'text': 'nothing can be seen in main' if top is None else f'main content starts at {round(top)} px of a {HEIGHT} px screen'})
    return faults


def compare(head, base):
    """Report every broken medicine heading and each other fault count that went up.

    A fault in a list row that has a package number or a link (its `row` key) is counted for that key: per page, language, width, key and
    rule. Every other fault (a row without a key, an element outside a row) is counted per page, language, width and rule. A count that is
    higher in the head than in the base is new: {rule, address, lang, width, row, base, head, faults} with the head's faults of that kind.
    The place of a fault inside its group, its element and its size are not compared, and an order never makes a row: a fault that moves from
    one keyless row to another with the count unchanged is not reported."""
    def count(faults):
        out = {}
        for f in faults:
            out.setdefault((f['rule'], f['address'], f['lang'], f['width'], f.get('row', '')), []).append(f)
        return out

    before = count(base)
    return [{'rule': rule, 'address': address, 'lang': lang, 'width': width, 'row': row, 'base': len(before.get(place, [])), 'head': len(found), 'faults': found}
            for place, found in sorted(count(head).items()) for rule, address, lang, width, row in [place]
            if rule == 'heading-word-break' or len(found) > len(before.get(place, []))]


def report(new, limit=60):
    """One line for each failing count: page, language, width, rule, the counts and the head's elements of that kind."""
    lines = []
    for n in new:
        where = f" in the row {n['row']}" if n['row'] else ''
        elements = sorted({f"{f['element']} {f['text']!r}" for f in n['faults']})
        lines.append(f"{n['address']} [{n['lang']} {n['width']} px] {n['rule']}{where}: base {n['base']}, head {n['head']}; head elements: "
                     + '; '.join(elements[:5]) + (f' and {len(elements) - 5} more' if len(elements) > 5 else ''))
    return lines[:limit] + ([f'... and {len(lines) - limit} more'] if len(lines) > limit else [])
