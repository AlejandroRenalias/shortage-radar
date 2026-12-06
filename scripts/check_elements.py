"""No button, menu link, form field or warning may disappear from a page without saying so (scripts/check_pages.py runs this in a browser).

The pages of a pull request are compared with the pages of its base branch, page by page, in each language, in a phone and a desktop
window. Something that the base shows and the pull request does not is a failure, unless design-checks/removed-allowed.json names it.
Only an entry that the base branch does not have counts, so an entry cannot hide a later removal.

A button, menu link or field must still be there as the same kind with the same text. A warning must still be on the page as text, as often
as before, whatever its element or class is now. Numbers are compared as "#", so a date or a count that differs is not a removal.
"""
import re
from collections import Counter
from fnmatch import fnmatchcase

# Words that make a sentence a safety or data statement, so it is kept whatever its class is.
SAFETY_WORDS = (r'no reported|not a stock|not medical|pharmac|doctor|veterinar|does not (show|mean|confirm|tell)|not necessarily|out of date|'
                r'ei ilmoitettu|apteek|lääkär|farmaseut|varasto|ei tarkoita|ei kerro|vanhentu')
NOTICES = ('.note, .hint, .state, .stale, .list-note p, .source-note, .stock-note, .path-note, .alt-note, .follow-note, .pt-note, .top-note, '
           '.pro-safety, .el-safety, .el-hint, .fact-note, .eu-advice-short, .crit-callout, .crit-intro, .pt-week-note, .pt-once, .pharm-note, '
           '.md-shared, .md-ours, .md-notice-source, .hist-n, .pt-fresh, .hero-fresh, .data-date, .foot-times, .st, .late, .ab-three li, '
           '.eu-notes p, [role=alert], [role=note], [role=status]')

COLLECT = r'''([notices, words]) => {
const safety = new RegExp(words, 'i');
const clean = s => (s || '').replace(/\s+/g, ' ').trim();
// Drawn at this width. The contents of a closed fold count: the reader can open it.
const shown = e => { for (let p = e; p && p.nodeType === 1; p = p.parentElement) { const s = getComputedStyle(p); if (s.display === 'none' || s.visibility === 'hidden') return false; } return true; };
const textOf = e => {
  let out = '';
  const walker = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) { const p = walker.currentNode.parentElement; if (!p.closest('script, style, noscript') && shown(p)) out += walker.currentNode.textContent; }
  return clean(out);
};
const items = [];
for (const e of document.body.querySelectorAll('button, input:not([type=hidden]), select, textarea, summary, [role=button], a.btn')) {
  if (!shown(e)) continue;
  const field = ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.tagName);
  const label = e.getAttribute('aria-label') || (field ? [...(e.labels || [])].map(textOf).join(' ') || e.getAttribute('placeholder') || e.name || e.id : textOf(e));
  items.push([field || e.tagName === 'SELECT' ? 'field' : 'button', clean(label) + (['radio', 'checkbox'].includes(e.type) ? ` [${e.value}]` : '')]);
}
for (const a of document.body.querySelectorAll('header a[href], nav a[href], footer a[href]'))
  if (shown(a)) items.push(['menu link', clean(a.getAttribute('aria-label') || textOf(a))]);
const noticed = new Set(document.body.querySelectorAll(notices));
for (const e of document.body.querySelectorAll('p, li, dd, dt, small, strong, h2, h3'))
  if (safety.test(e.textContent) && !e.querySelector('p, li, div, ul, ol, table, section')) noticed.add(e);
const said = new Map([...noticed].filter(shown).map(e => [e, textOf(e)]));
// One warning once: a box and the only paragraph inside it have the same words.
for (const [e, text] of said) {
  let twice = false;
  for (let p = e.parentElement; p; p = p.parentElement) twice ||= said.get(p) === text;
  if (text && !twice) items.push(['warning', text]);
}
for (const e of document.querySelectorAll('noscript')) items.push(['warning', clean(e.textContent.replace(/<[^>]*>/g, ' '))]);
return {items, text: textOf(document.body) + ' ' + [...document.querySelectorAll('noscript')].map(e => clean(e.textContent.replace(/<[^>]*>/g, ' '))).join(' ')};
}'''


def normal(text):
    return re.sub(r'\d+', '#', ' '.join(text.split()))


def missing(base, head):
    """[(kind, text, count missing)] of what `base` has and `head` lacks. Each is what the page collector returned: items and page text."""
    have = Counter((kind, normal(text)) for kind, text in head['items'] if kind != 'warning')
    page_text = normal(head['text'])
    wanted, example = Counter(), {}
    for kind, text in base['items']:
        key = (kind, normal(text))
        wanted[key] += 1
        example.setdefault(key, ' '.join(text.split()))
    out = []
    for (kind, key), count in sorted(wanted.items()):
        there = page_text.count(key) if kind == 'warning' else have[(kind, key)]
        if there < count:
            out.append((kind, example[(kind, key)], count - there))
    return out


def new_entries(head, base):
    """The entries of the allow-list that this change adds."""
    return [entry for entry in head if entry not in base]


def allowed(lost, entry):
    return entry['kind'] == lost['kind'] and fnmatchcase(lost['address'], entry['page']) and fnmatchcase(normal(lost['text']), normal(entry['text']))


def judge(losses, entries):
    """(losses that no entry names, entries that name no loss). A loss is {address, lang, width, kind, text}."""
    for entry in entries:
        if not (entry.get('reason') or '').strip():
            raise ValueError(f'an allow-list entry needs a reason: {entry}')
    bad = [lost for lost in losses if not any(allowed(lost, entry) for entry in entries)]
    return bad, [entry for entry in entries if not any(allowed(lost, entry) for lost in losses)]


def report(losses, limit=60):
    """The difference: page, element, text."""
    groups = {}
    for lost in losses:
        groups.setdefault((lost['kind'], lost['text']), []).append(lost)
    lines = []
    for (kind, text), found in sorted(groups.items()):
        pages = sorted({f['address'] for f in found})
        shown = ', '.join(pages[:3]) + (f' and {len(pages) - 3} more' if len(pages) > 3 else '')
        lines.append(f'missing {kind}: {text!r}\n    page: {shown} ({", ".join(sorted({f["lang"] for f in found}))}; window {", ".join(map(str, sorted({f["width"] for f in found})))} px)')
    return lines[:limit] + ([f'... and {len(lines) - limit} more'] if len(lines) > limit else [])
