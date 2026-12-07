"""Layout rules for the rendered pages (scripts/check_pages.py runs them in a browser). scripts/check_design.py reads the style sheet only;
this reads what the browser draws.

At each width a page must not scroll sideways, no text or box may stick out of its container or of the window, `body` text is at least
BODY_PX, no text is under SMALL_PX, text in the rows of a list or table is at least ROW_PX, and at 1440 px text that can be seen in the main
content starts in the upper half of the first screen. Closed folds are opened before the widths are measured. The sizes are those of
docs/DESIGN.md. A box may reach outside its container by as much as its own negative margin says, and inside a box that scrolls sideways.

The base branch's pages are measured in the same way, from the same data. A fault is accepted only when the base has it on the same page,
at the same width, in the same language, on the same element of the same row, at least as often and at least as bad. A list row is told by its
package number, else its link, else its id or data key, else its place (its list and its number in it); the words of a heading or a label are
never part of that. There is no list of exceptions.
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
SIZE_RULES = ('small-text', 'list-row-text', 'body-text')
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
// Which row of a list or table the element is in, as a key that stays the same when the row, its link or the headings around it are written
// in another way, or the row moves. The key is the first of these that the row has:
//   1. its package number (VNR), from a data attribute or the `vnr` of a link;
//   2. the resolved address of its first link: no ./ and no fragment, all query parameters sorted (a link that selects another result is
//      another row);
//   3. its own id or data key;
//   4. its place: the list it is in, told by its id or data key, else by the id or data key of its section, else by the number of the section
//      and the number of the list in it; and the row's tag and class names. Rows of one list with the same tag and classes and none of 1 to 3
//      cannot be told apart: they count together, so the faults of the list stay as many and as bad when such rows are reordered;
//   5. only for a row that is in no list and no section: its words, without case, punctuation and extra spaces.
// Heading and label words are never part of a key from 1 to 4. A VNR or link can stand in several rows: the id or data key of the row then
// tells them apart (a key can have both), else the list and the number of the row among those with the same key.
const ROW_DATA = /^data-(.*-)?(id|key|vnr|notice|row)$/;
const LISTS = 'table, ul, ol, section';
const ROWS = 'tr, article, li';
const squash = s => s.toLowerCase().replace(/[\p{P}\p{S}]+/gu, ' ').replace(/\s+/g, ' ').trim();
const listOf = r => (r.parentElement || document.body).closest(LISTS) || document.body;
const dataOf = e => [...e.attributes].filter(a => ROW_DATA.test(a.name) && a.value.trim()).map(a => a.name + '=' + a.value.trim()).sort().join('&');
// The words of the row, each text on its own so that a neighbour does not run into it.
const words = row => { const out = [], w = document.createTreeWalker(row, NodeFilter.SHOW_TEXT); while (w.nextNode()) out.push(w.currentNode.textContent); return out.join(' '); };
// The identity of a list, from what does not depend on its words: its id, its data key, the id or data key of its section, or the number of
// its section among the sections that have neither, and always its kind. Lists with the same identity are told apart by their order.
let anonymous = null;
const identityOf = list => {
  if (list === document.body) return 'page';
  const tag = list.tagName.toLowerCase(), section = list.closest('section');
  if (list.id) return 'id=' + list.id;
  if (dataOf(list)) return dataOf(list);
  if (!section) return tag;
  if (section.id) return 'section=' + section.id + '/' + tag;
  if (dataOf(section)) return 'section:' + dataOf(section) + '/' + tag;
  if (!anonymous) anonymous = [...document.querySelectorAll('section')].filter(s => !s.id && !dataOf(s));
  return 'section' + anonymous.indexOf(section) + '/' + tag;
};
let listKeys = null;
const listKeyOf = list => {
  if (!listKeys) {
    listKeys = new Map();
    const counts = new Map();
    for (const l of [document.body, ...document.querySelectorAll(LISTS)]) {
      const id = identityOf(l), n = counts.get(id) || 0;
      counts.set(id, n + 1);
      listKeys.set(l, id + '#' + n);
    }
  }
  return listKeys.get(list) ?? '';
};
// The key of a row from itself alone (1 to 3), or '' when it has none.
const ownKey = row => {
  const own = [...row.attributes].filter(a => ROW_DATA.test(a.name) && a.value.trim());
  let vnr = (own.find(a => a.name === 'data-vnr') || {value: ''}).value.trim(), page = '';
  for (const a of row.querySelectorAll('a[href]')) {
    const href = a.getAttribute('href').trim();
    let u; try { u = new URL(href, /^(https?|file):/.test(document.baseURI) ? document.baseURI : 'http://page.invalid/'); } catch (_) { continue; }
    if (href.startsWith('#') || !['http:', 'https:', 'file:'].includes(u.protocol)) continue;
    if (!vnr && u.searchParams.get('vnr')) vnr = u.searchParams.get('vnr').trim();
    if (!page) page = u.pathname + [...u.searchParams].sort(([a, x], [b, y]) => a < b ? -1 : a > b ? 1 : x < y ? -1 : x > y ? 1 : 0).map(([k, v], i) => (i ? '&' : '?') + k + '=' + v).join('');
  }
  const data = own.filter(a => a.name !== 'data-vnr').sort((a, b) => a.name < b.name ? -1 : 1).map(a => a.name.slice(5) + '=' + a.value.trim()).join('&') || (row.id ? 'id=' + row.id : '');
  const main = vnr ? 'vnr:' + vnr : page ? 'link:' + page : '';
  return main + (data ? '|' + data : '');
};
let rowKeys = null;
const rowOf = e => {
  const row = e.closest(ROWS);
  if (!row) return '';
  if (!rowKeys) {
    rowKeys = new Map();
    const rows = [...document.body.querySelectorAll(ROWS)].map(r => ({r, list: listOf(r), own: ownKey(r)}));
    const total = new Map(), order = new Map();
    for (const x of rows) if (x.own) total.set(x.own, (total.get(x.own) || 0) + 1);
    const next = name => { const n = order.get(name) || 0; order.set(name, n + 1); return n; };
    for (const {r, list, own} of rows) {
      const where = listKeyOf(list);
      if (own) rowKeys.set(r, total.get(own) > 1 ? own + '#' + next('k ' + where + ' ' + own) + ' in ' + where : own);
      else if (list === document.body) rowKeys.set(r, 'text:' + squash(words(r)) + '#' + next('t ' + squash(words(r))));
      else rowKeys.set(r, r.tagName.toLowerCase() + [...r.classList].sort().map(c => '.' + c).join('') + ' in ' + where);
    }
  }
  return rowKeys.get(row) || '';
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
return {found: [...found.values()].flatMap(rules => [...rules.values()]), firstContent: first.y};
}'''


def probe_script():
    sizes = f'() => {{ const BODY_PX = {BODY_PX}, SMALL_PX = {SMALL_PX}, ROW_PX = {ROW_PX};\n'
    return sizes + SEEN + PROBE


def judge(measured, address, lang, width):
    """The faults of one page at one width, as dicts. `measured` is what the probe returned."""
    faults = [dict(f, address=address, lang=lang, width=width) for f in measured['found']]
    if width == max(WIDTHS):
        top = measured['firstContent']
        if top is None or top > FIRST_SCREEN:
            faults.append({'rule': 'empty-first-screen', 'element': 'main', 'value': NOTHING_SEEN if top is None else round(top), 'address': address, 'lang': lang, 'width': width,
                           'text': 'nothing can be seen in main' if top is None else f'main content starts at {round(top)} px of a {HEIGHT} px screen'})
    return faults


def badness(fault):
    return -fault['value'] if fault['rule'] in SIZE_RULES else fault['value']


def compare(head, base):
    """The faults of `head` that `base` does not account for: another place, one more of them, or a worse one."""
    def by_place(faults):
        out = {}
        for f in faults:
            out.setdefault((f['rule'], f['address'], f['lang'], f['width'], f['element'], f.get('row', '')), []).append(f)
        return out

    before, new = by_place(base), []
    for place, faults in by_place(head).items():
        allowed = sorted((badness(f) for f in before.get(place, [])), reverse=True)
        slack = 0.05 if place[0] in SIZE_RULES else 1
        # Worst against worst: each fault of the head needs a fault of the base of its own that is about as bad.
        for i, f in enumerate(sorted(faults, key=badness, reverse=True)):
            if i >= len(allowed) or badness(f) > allowed[i] + slack:
                new.append(f)
    return new


def report(faults, limit=60):
    """One line for each (rule, element): where it happens and an example."""
    groups = {}
    for f in faults:
        groups.setdefault((f['rule'], f['element']), []).append(f)
    lines = []
    for (rule, element), found in sorted(groups.items()):
        example = found[0]
        pages = sorted({f['address'] for f in found})
        lines.append(f'{rule}: {element}: {example["text"]!r} value {example["value"]}; widths {sorted({f["width"] for f in found})}; '
                     f'{sorted({f["lang"] for f in found})}; {len(pages)} page(s), e.g. {pages[0]}')
    return lines[:limit] + ([f'... and {len(lines) - limit} more'] if len(lines) > limit else [])
