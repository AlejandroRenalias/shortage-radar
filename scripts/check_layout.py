"""Layout rules for the rendered pages (scripts/check_pages.py runs them in a browser). scripts/check_design.py reads the style sheet only;
this reads what the browser draws.

At each width a page must not scroll sideways, no text or box may stick out of its container or of the window, `body` text is at least
BODY_PX, no text is under SMALL_PX, text in the rows of a list or table is at least ROW_PX, and at 1440 px the main content starts in the
upper half of the first screen. Closed folds are opened before the widths are measured. The sizes are those of docs/DESIGN.md.

Faults that the site already has are listed in design-checks/layout-known.json. An entry hides one rule for one element on the pages it
names, only at the widths it lists (all when it lists none), and for a text size only down to the size it states.
"""
from fnmatch import fnmatchcase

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

PROBE = r'''() => {
const W = document.documentElement.clientWidth, found = [], first = {y: null};
const sig = e => {
  const one = x => x.tagName.toLowerCase() + (typeof x.className === 'string' && x.className.trim() ? '.' + x.className.trim().split(/\s+/).join('.') : x.id ? '#' + x.id : '');
  return (e.parentElement && e !== document.body ? one(e.parentElement) + ' > ' : '') + one(e);
};
const add = (rule, e, value, text) => found.push({rule, element: sig(e), value: Math.round(value * 10) / 10, text: (text ?? e.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, 60)});
// Hidden from the eye on purpose: not drawn, text for screen readers only, or parked far outside the window.
const hidden = e => {
  // A `display:contents` wrapper (the two languages of the EU pages) has no box of its own and counts as invisible to checkVisibility.
  while (e.parentElement && getComputedStyle(e).display === 'contents') e = e.parentElement;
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
const boxed = e => !!frame(e);
const scrolls = e => { const f = frame(e); return !!f && ['auto', 'scroll'].includes(getComputedStyle(f).overflowX); };
const block = e => { while (e && ['inline', 'contents'].includes(getComputedStyle(e).display)) e = e.parentElement; return e; };
const scroll = document.documentElement.scrollWidth;
if (scroll > W + 1) add('sideways-scroll', document.body, scroll, `${scroll} px wide in a ${W} px window`);
const bodySize = parseFloat(getComputedStyle(document.body).fontSize);
const out = new Set(), spilled = new Set();
const sticksOut = (e, rect, text) => {
  if ((rect.right > W + 1 || rect.left < -1) && !boxed(e)) {
    for (let p = e.parentElement; p; p = p.parentElement) if (out.has(p)) return;
    out.add(e); add('outside-window', e, rect.right > W + 1 ? rect.right : rect.left, text);
  }
};
const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
while (walker.nextNode()) {
  const node = walker.currentNode, e = node.parentElement;
  if (!node.textContent.trim() || e.closest('script, style, noscript, option')) continue;
  const range = document.createRange(); range.selectNodeContents(node);
  const rect = range.getBoundingClientRect();
  if (rect.width < 2 || rect.height < 2 || hidden(e)) continue;
  const text = node.textContent.trim();
  let size = parseFloat(getComputedStyle(e).fontSize);
  const svg = e.closest('svg');
  if (svg && e.getScreenCTM) size *= Math.abs(e.getScreenCTM().a);   // text in a drawing is scaled with it
  if (size < SMALL_PX - 0.05) add('small-text', e, size, text);
  else if (size < ROW_PX - 0.05 && e.closest('main tbody tr, main ul > li, main ol > li') && !e.closest('nav')) add('list-row-text', e, size, text);
  if (e.closest('main') && (first.y === null || rect.top + scrollY < first.y)) first.y = rect.top + scrollY;
  if (svg) continue;
  // A box that scrolls is allowed to be wider inside (docs/DESIGN.md: a wide table scrolls in its own box); a box that only clips cuts the text off.
  const clip = frame(node.parentElement);
  if (clip && ['hidden', 'clip'].includes(getComputedStyle(clip).overflowX) && getComputedStyle(block(e)).textOverflow !== 'ellipsis') {
    const c = clip.getBoundingClientRect(), cut = Math.max(rect.right - c.right, c.left - rect.left);
    if (cut > 1 && !spilled.has(e)) { spilled.add(e); add('clipped-text', e, cut, text); }
  }
  const box = block(e);
  if (box && box !== document.body && !scrolls(e) && getComputedStyle(box).overflowX === 'visible') {
    const b = box.getBoundingClientRect(), over = Math.max(...[...range.getClientRects()].map(r => Math.max(r.right - b.right, b.left - r.left)));
    if (over > 1 && !spilled.has(box)) { spilled.add(box); add('overflows-container', box, over, text); }
  }
  sticksOut(e, rect, text);
}
for (const e of document.body.querySelectorAll('*')) {
  if (e.closest('svg') && e.tagName.toLowerCase() !== 'svg') continue;
  const rect = e.getBoundingClientRect();
  if (rect.width <= 1 || rect.height <= 1 || hidden(e)) continue;
  sticksOut(e, rect);
  const s = getComputedStyle(e), parent = e.parentElement;
  // A box in the normal flow that is wider than its parent: a table, a field, a picture or a block that cannot shrink.
  if (parent === document.body || !['static', 'relative'].includes(s.position) || s.display === 'inline' || s.transform !== 'none'
      || parseFloat(s.marginLeft) < 0 || parseFloat(s.marginRight) < 0 || scrolls(e)) continue;
  const p = parent.getBoundingClientRect(), ps = getComputedStyle(parent);
  if (ps.display === 'contents' || ps.overflowX !== 'visible' || p.width <= 1) continue;
  const over = Math.max(rect.right - p.right, p.left - rect.left);
  if (over > 1 && !spilled.has(parent)) { spilled.add(e); add('overflows-container', e, over); }
}
if (bodySize < BODY_PX - 0.05) add('body-text', document.body, bodySize, 'body');
return {found, firstContent: first.y};
}'''


def probe_script():
    sizes = f'() => {{ const BODY_PX = {BODY_PX}, SMALL_PX = {SMALL_PX}, ROW_PX = {ROW_PX};\nreturn ('
    return sizes + PROBE + ')(); }'


def judge(measured, address, lang, width):
    """The faults of one page at one width, as dicts. `measured` is what the probe returned."""
    faults = [dict(f, address=address, lang=lang, width=width) for f in measured['found']]
    if width == max(WIDTHS):
        top = measured['firstContent']
        if top is None or top > FIRST_SCREEN:
            faults.append({'rule': 'empty-first-screen', 'element': 'main', 'value': -1 if top is None else round(top), 'address': address, 'lang': lang, 'width': width,
                           'text': 'no content in main' if top is None else f'main content starts at {round(top)} px of a {HEIGHT} px screen'})
    return faults


def known_by(fault, entry):
    if entry['rule'] != fault['rule'] or not fnmatchcase(fault['address'], entry['page']) or not fnmatchcase(fault['element'], entry['element']):
        return False
    if fault['width'] not in entry.get('widths', WIDTHS):
        return False
    return fault['rule'] not in SIZE_RULES or fault['value'] >= entry['min_px'] - 0.05


def split_known(faults, known):
    """(new faults, the entries of `known` that matched nothing)."""
    new, used = [], set()
    for fault in faults:
        hits = [i for i, entry in enumerate(known) if known_by(fault, entry)]
        used.update(hits)
        if not hits:
            new.append(fault)
    return new, [entry for i, entry in enumerate(known) if i not in used]


def report(faults, limit=60):
    """One line for each (rule, element): where it happens and an example."""
    groups = {}
    for f in faults:
        groups.setdefault((f['rule'], f['element']), []).append(f)
    lines = []
    for (rule, element), found in sorted(groups.items()):
        example = found[0]
        pages = sorted({f['address'] for f in found})
        lines.append(f'{rule}: {element}: {example["text"]!r} value {min(f["value"] for f in found)}; widths {sorted({f["width"] for f in found})}; '
                     f'{sorted({f["lang"] for f in found})}; {len(pages)} page(s), e.g. {pages[0]}')
    return lines[:limit] + ([f'... and {len(lines) - limit} more'] if len(lines) > limit else [])
