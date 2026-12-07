"""Edit the built pages in ways that change no fault and lose nothing, and in ways that do, and check that the page checks tell them apart.

    python scripts/sweep_row_identity.py --build             build this checkout, then run every edit on every page
    python scripts/sweep_row_identity.py --site site/        run on a built site
    python scripts/sweep_row_identity.py --build --shard 1/4 one part of the pages
    python scripts/sweep_row_identity.py --pages 'critical*' only the pages whose address matches

Each page is opened in Finnish and English at 360, 390 and 1440 px (the phone window is loaded at 390 px and resized to 360 px, the desktop
window is loaded at 1440 px, as scripts/check_pages.py does). With the folds open the page is measured, then one edit is made to the page in
the browser, the page is measured again and the edit is undone. The measure before is the base, the measure after is the head, and they are
compared as scripts/check_pages.py compares a pull request with its base: layout fault counts that went up (check_layout.compare) and lost
buttons, menu links, fields and warnings (check_elements.missing).

An edit that only rewrites words, writes a link in another way, reorders rows or adds a clean section or row must give 0 new faults and 0
losses. An edit that is a real regression must be found on every page that it can be made on. A fault that moves from one row without a key to
another with the count unchanged is not reported, and no edit here claims it. Exit code 1 when either is not so. The result is a table, in Markdown with --table.
"""
import argparse
import asyncio
import fnmatch
import json
import re
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

import check_elements
import check_layout
import check_pages

# Every edit script runs in the page. It returns how many things it changed (0: the edit cannot be made on this page) and leaves the way back
# in window.__undo.
PRELUDE = r'''
window.__undo = window.__undo || [];
const later = f => window.__undo.push(f);
const ROWS = 'main tr, main article, main li';
const LISTED = 'main tbody tr, main ul > li, main ol > li';   // the rows that the 16 px rule measures
// What the elements check keeps by its text (a button, a menu link, a warning) is not reworded: that is a change of a control or of a safety
// text, which the elements check reports on purpose (edit f5 shows it does). window.__keep holds the warnings of the page.
const clean = t => (t || '').replace(/\s+/g, ' ').trim();
const guarded = e => !!e.closest('button, summary, [role=button], a.btn, header a, nav a, footer a, ' + NOTICES) || (window.__keep || []).some(w => clean(e.textContent).includes(w) || (clean(e.textContent).length > 3 && w.includes(clean(e.textContent))));
const reverseWords = text => text.replace(/\p{L}{2,}/gu, m => [...m].reverse().join(''));
const textNodes = root => { const out = [], w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); while (w.nextNode()) out.push(w.currentNode); return out; };
const change = (node, text) => { const old = node.data; if (text === old) return 0; node.data = text; later(() => { node.data = old; }); return 1; };
const reorder = (rows) => {
  const marks = rows.map(r => { const m = document.createComment(''); r.before(m); return m; }), reversed = [...rows].reverse();
  marks.forEach((m, i) => m.replaceWith(reversed[i]));
};
// The lists whose rows are direct children of one parent: [{parent, rows, linked}] where linked is all, none or some of the rows having a link.
const lists = () => {
  const out = [];
  for (const parent of document.querySelectorAll('main tbody, main ul, main ol')) {
    const rows = [...parent.children].filter(c => c.matches('tr, li, article'));
    if (rows.length < 2) continue;
    const n = rows.filter(r => r.querySelector('a[href]')).length;
    out.push({parent, rows, linked: n === rows.length ? 'all' : n ? 'some' : 'none'});
  }
  return out;
};
const reverseLists = kind => {
  let n = 0;
  for (const l of lists()) if (l.linked === kind) { reorder(l.rows); later(() => reorder([...l.parent.children].filter(c => l.rows.includes(c)))); n++; }
  return n;
};
const relative = href => !/^([a-z][a-z0-9+.-]*:|[/#.?])/i.test(href);
const addDetail = row => { const x = document.createElement('span'); x.className = 'sweep-detail'; x.style.fontSize = '15px'; x.textContent = 'Detail'; (row.querySelector('th, td') || row).append(x); later(() => x.remove()); };
const linkedRows = () => [...document.querySelectorAll(LISTED)].filter(r => r.querySelector('a[href]') && !r.closest('nav') && r.checkVisibility() && r.getBoundingClientRect().height > 1);
const hrefOf = r => r.querySelector('a[href]').getAttribute('href');
// Two rows of one list with links that name different rows: [first, second] or null. Atarax (010168) is the first when the page has it.
const pair = () => {
  const rows = linkedRows(), first = rows.find(r => /vnr=010168\b/.test(hrefOf(r))) || rows[0];
  if (!first) return null;
  const second = rows.find(r => r !== first && r.parentElement === first.parentElement && hrefOf(r) !== hrefOf(first));
  return second ? [first, second] : null;
};
'''

QUIET = 'words and writing: no new fault, no loss'
FOUND = 'a regression: must be found'
# name -> (kind, expected widths of the finding or None, setup script or None, edit script)
EDITS = {
    'a. reword every h2 and h3': (QUIET, None, None, r'''() => { ''' + 'PRELUDE' + r'''
      let n = 0;
      for (const h of document.querySelectorAll('h2, h3')) if (!guarded(h)) for (const t of textNodes(h)) n += change(t, reverseWords(t.data));
      return n; }'''),
    'b. change one label word in every row': (QUIET, None, None, r'''() => { ''' + 'PRELUDE' + r'''
      let n = 0;
      for (const r of document.querySelectorAll(ROWS)) {
        if (guarded(r)) continue;
        for (const t of textNodes(r)) {
          if (t.parentElement.closest('script, style, svg, button, select, option') || guarded(t.parentElement)) continue;
          if (change(t, t.data.replace(/\p{L}{3,}/u, reverseWords))) { n++; break; }
        }
      }
      return n; }'''),
    'c1. reverse the rows of lists whose rows all have links': (QUIET, None, None, '() => { ' + 'PRELUDE' + " return reverseLists('all'); }"),
    'c2. reverse the rows of lists whose rows have no links': (QUIET, None, None, '() => { ' + 'PRELUDE' + " return reverseLists('none'); }"),
    'c3. reverse the rows of lists with and without links': (QUIET, None, None, '() => { ' + 'PRELUDE' + " return reverseLists('some'); }"),
    'd1. write relative links with ./': (QUIET, None, None, r'''() => { ''' + 'PRELUDE' + r'''
      let n = 0;
      for (const a of document.querySelectorAll('a[href]')) { const h = a.getAttribute('href'); if (relative(h)) { a.setAttribute('href', './' + h); later(() => a.setAttribute('href', h)); n++; } }
      return n; }'''),
    'd2. add a fragment to links': (QUIET, None, None, r'''() => { ''' + 'PRELUDE' + r'''
      let n = 0;
      for (const a of document.querySelectorAll('a[href]')) { const h = a.getAttribute('href'); if (relative(h) && !h.includes('#')) { a.setAttribute('href', h + '#top'); later(() => a.setAttribute('href', h)); n++; } }
      return n; }'''),
    'e. write the query parameters of links in another order': (QUIET, None, None, r'''() => { ''' + 'PRELUDE' + r'''
      let n = 0;
      for (const a of document.querySelectorAll('a[href]')) {
        const h = a.getAttribute('href'), at = h.indexOf('?');
        if (at < 0 || h.includes('#')) continue;
        const parts = h.slice(at + 1).split('&');
        if (parts.length < 2) continue;
        a.setAttribute('href', h.slice(0, at + 1) + [...parts].reverse().join('&')); later(() => a.setAttribute('href', h)); n++;
      }
      return n; }'''),
    'g1. a plain section added before the last section (Download)': (QUIET, None, None, '() => { ' + 'PRELUDE' + r'''
      const target = document.querySelector('main .el-download') || [...document.querySelectorAll('main section')].pop();
      if (!target) return 0;
      const s = document.createElement('section'); s.innerHTML = '<h2>Notes</h2><ul><li>A plain row</li></ul>'; target.before(s); later(() => s.remove()); return 1; }'''),
    'g2. a second clean link of a package (Atarax when listed)': (QUIET, None, None, '() => { ' + 'PRELUDE' + r'''
      const row = linkedRows().find(r => /vnr=010168\b/.test(hrefOf(r))) || linkedRows()[0];
      if (!row) return 0;
      const tag = row.tagName.toLowerCase(), copy = document.createElement(tag), a = document.createElement('a');
      a.setAttribute('href', hrefOf(row)); a.textContent = 'Clean link';
      if (tag === 'tr') { const td = document.createElement('td'); td.append(a); copy.append(td); } else copy.append(a);
      row.after(copy); later(() => copy.remove()); return 1; }'''),
    'f1. a new 15 px detail in a linked row': (FOUND, None, None, '() => { ' + 'PRELUDE' + r'''
      const row = (pair() || [linkedRows()[0]])[0];
      if (!row) return 0;
      addDetail(row); return 1; }'''),
    'f2. a keyed fault moves to another row': (FOUND, None, '() => { ' + 'PRELUDE' + ' const p = pair(); if (!p) return 0; addDetail(p[0]); return 1; }', '() => { ' + 'PRELUDE' + r'''
      const p = pair(); if (!p) return 0;
      p[0].querySelector('.sweep-detail').remove(); addDetail(p[1]); return 1; }'''),
    'f3. a second fault on a row of the same package': (FOUND, None, '() => { ' + 'PRELUDE' + ' const p = pair(); if (!p) return 0; addDetail(p[0]); return 1; }', '() => { ' + 'PRELUDE' + r'''
      const p = pair(); if (!p) return 0;
      const copy = p[0].cloneNode(true); p[0].after(copy); later(() => copy.remove()); return 1; }'''),
    'f4. a sideways scroll at 360 px': (FOUND, (360, 390), None, '() => { ' + 'PRELUDE' + r'''
      const main = document.querySelector('main'); if (!main) return 0;
      const x = document.createElement('div'); x.style.cssText = 'width:420px;height:2px'; main.append(x); later(() => x.remove()); return 1; }'''),
    'f6. a new fault on a row without a link': (FOUND, None, None, '() => { ' + 'PRELUDE' + r'''
      const row = [...document.querySelectorAll(LISTED)].find(r => !r.querySelector('a[href]') && !r.closest('nav') && r.checkVisibility() && r.getBoundingClientRect().height > 1);
      if (!row) return 0;
      addDetail(row); return 1; }'''),
    'f5. a removed safety note': (FOUND, None, None, '() => { ' + 'PRELUDE' + r'''
      const note = [...document.body.querySelectorAll(NOTICES)].find(e => e.textContent.trim().length > 20 && e.getClientRects().length && !e.querySelector('p, li, div, ul, ol, table, section'));
      if (!note) return 0;
      const next = note.nextSibling, parent = note.parentNode; note.remove(); later(() => parent.insertBefore(note, next)); return 1; }'''),
}
def removed(key):
    """A safety text of the site, by its key in site/i18n.js, taken out of the page where the reader can see it."""
    return ('() => { ' + 'PRELUDE' + r'''
      const text = clean((typeof copy === 'object' ? copy[document.documentElement.lang] || {} : {})[''' + json.dumps(key) + r''']);
      const note = text && [...document.querySelectorAll('p, li')].find(e => clean(e.textContent) === text && e.getClientRects().length && !e.closest('[hidden]'));
      if (!note) return 0;
      const next = note.nextSibling, parent = note.parentNode; note.remove(); later(() => parent.insertBefore(note, next)); return 1; }''')


EDITS.update({f'h{n}. removed {key}': (FOUND, None, None, removed(key)) for n, key in enumerate(('rsStock', 'rsBNotProof', 'rsCShort'), 1)})
UNDO = '() => { while (window.__undo && window.__undo.length) window.__undo.pop()(); }'
SWEEP_LOADS = ((390, (390, 360)), (1440, (1440,)))
EDIT_LIMIT = 60  # examples of a failure that are printed


def script(source):
    return source.replace('PRELUDE', PRELUDE).replace('NOTICES', json.dumps(check_elements.NOTICES))


def kind_of(address):
    """The kind of page: the address without its query, and one name for the many pages of one kind (laake/..., critical-<ATC>)."""
    path = urlsplit(address).path
    return 'laake/*.html' if path.startswith('laake/') else re.sub(r'^critical-.+\.html$', 'critical-*.html', path)


async def sweep_page(browser, base_url, address, lang, load_width, widths, follow, snapshot, edits, probe, results):
    context, page, errors = await check_pages.open_page(browser, base_url, address, '', lang, load_width, follow, snapshot)
    try:
        await page.evaluate(check_pages.OPEN_FOLDS)
        for width in widths:
            if width != load_width:
                await page.set_viewport_size({'width': width, 'height': check_layout.HEIGHT})
                await page.wait_for_timeout(250 if address.startswith('trends') else 20)
            name = address
            measure = lambda: page.evaluate(probe)
            collect = lambda: page.evaluate(check_elements.COLLECT, check_elements.arguments())
            judged = lambda m: [f for f in check_layout.judge(m, name, lang, width) if f['rule'] != 'empty-first-screen']
            base_faults, base_items = judged(await measure()), await collect()
            await page.evaluate('keep => { window.__keep = keep; }', [text for kind, text in base_items['items'] if kind == 'warning'])
            for edit, (kind, only, setup, change) in edits.items():
                if only and width not in only:
                    continue
                before_faults, before_items = base_faults, base_items
                if setup:
                    if not await page.evaluate(script(setup)):
                        await page.evaluate(UNDO)
                        continue
                    before_faults, before_items = judged(await measure()), await collect()
                done = await page.evaluate(script(change))
                if done:
                    new = check_layout.compare(judged(await measure()), before_faults)
                    lost = check_elements.missing(before_items, await collect())
                    results.append({'edit': edit, 'kind': kind, 'address': address, 'type': kind_of(address), 'lang': lang, 'width': width,
                                    'faults': len(before_faults), 'new': new, 'lost': lost})
                await page.evaluate(UNDO)
    finally:
        await context.close()


async def sweep(site, shard, patterns, edits, parallel):
    from playwright.async_api import async_playwright
    todo = [a for a, scenario in check_pages.visits(site) if not scenario and (not patterns or any(fnmatch.fnmatchcase(a, p) for p in patterns))]
    todo = check_pages.shard_of(todo, shard)
    if not todo:
        raise SystemExit(f'no pages in {site}')
    _, follow = check_pages.samples(site)
    source = check_pages.read_json(site / 'source.json') or {}
    snapshot = max(source.get('snapshot_date') or '', source.get('last_checked') or '') or None
    server = check_pages.serve(site)
    base_url = f'http://127.0.0.1:{server.server_port}/'
    jobs = asyncio.Queue()
    for address in todo:
        for lang in check_pages.LANGS:
            for load_width, widths in SWEEP_LOADS:
                jobs.put_nowait((address, lang, load_width, widths))
    results, failures, probe = [], [], check_layout.probe_script()

    async def worker(browser):
        while not jobs.empty():
            address, lang, load_width, widths = jobs.get_nowait()
            if not (site / (urlsplit(address).path or 'index.html')).is_file():
                continue
            try:
                await sweep_page(browser, base_url, address, lang, load_width, widths, follow, snapshot, edits, probe, results)
            except Exception as error:  # a page that cannot be swept is a failure of the sweep, not a pass
                failures.append(f'{address} [{lang} {load_width}]: {str(error)[:200]}')

    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch()
            started = time.monotonic()
            await asyncio.gather(*(worker(browser) for _ in range(parallel)))
            await browser.close()
    finally:
        server.shutdown()
    print(f'{len(todo)} pages, {len(check_pages.LANGS)} languages, widths 360, 390, 1440: {time.monotonic() - started:.0f} s')
    return results, failures


def summary(results, edits):
    """One row for each edit: [edit, views the edit was made on, new faults, lost elements, views with a finding, verdict]."""
    rows = []
    for edit, (kind, _, _, _) in edits.items():
        got = [r for r in results if r['edit'] == edit]
        found = [r for r in got if r['new'] or r['lost']]
        ok = (len(found) == len(got)) if kind == FOUND else not found
        rows.append([edit, len(got), sum(len(r['new']) for r in got), sum(len(x) for x in (r['lost'] for r in got)), len(found),
                     ('found everywhere' if ok else 'MISSED') if kind == FOUND else ('0 and 0' if ok else 'FALSE ALARM'), ok and bool(got)])
    return rows


def table(rows):
    head = '| Edit | Views | New faults | Losses | Views with a finding | Result |\n|---|---:|---:|---:|---:|---|\n'
    return head + '\n'.join(f'| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} |' for r in rows)


def examples(results, edits):
    out = []
    for edit, (kind, _, _, _) in edits.items():
        got = [r for r in results if r['edit'] == edit]
        bad = [r for r in got if (not (r['new'] or r['lost']) if kind == FOUND else (r['new'] or r['lost']))]
        by_type = Counter(r['type'] for r in bad)
        for r in bad[:5]:
            what = [f"{n['rule']} row={n['row']!r} base {n['base']} head {n['head']}" for n in r['new'][:2]] + [f"lost {k} {t!r}" for k, t, _ in r['lost'][:2]]
            out.append(f"{edit}: {r['address']} [{r['lang']} {r['width']} px] {'; '.join(what) or 'nothing found'}")
        if bad:
            out.append(f'    {len(bad)} views, by kind of page: ' + ', '.join(f'{k} {n}' for k, n in sorted(by_type.items())))
    return out[:EDIT_LIMIT]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=check_pages.ROOT, help='checkout to build with --build')
    parser.add_argument('--site', type=Path, help='a built site folder')
    parser.add_argument('--build', action='store_true', help='build --root in a temporary copy first')
    parser.add_argument('--shard', default=(1, 1), type=lambda s: tuple(int(x) for x in s.split('/')))
    parser.add_argument('--pages', action='append', help='only addresses that match this pattern (repeat for more)')
    parser.add_argument('--edit', action='append', help='only edits whose name starts with this (a, b, c1, f2 ...)')
    parser.add_argument('--parallel', type=int, default=check_pages.PARALLEL)
    parser.add_argument('--table', action='store_true', help='print the result as a Markdown table only')
    parser.add_argument('--json', type=Path, help='write every result here')
    args = parser.parse_args(argv)
    edits = {k: v for k, v in EDITS.items() if not args.edit or any(k.split('.')[0] == e for e in args.edit)}

    def run(site):
        return asyncio.run(sweep(site, args.shard, args.pages, edits, args.parallel))

    if args.build:
        with tempfile.TemporaryDirectory(prefix='sweep-', ignore_cleanup_errors=True) as folder:
            staged = check_pages.stage(args.root.resolve(), args.root.resolve(), Path(folder) / 'head')
            check_pages.build(staged)
            results, failures = run(staged / 'site')
    else:
        results, failures = run((args.site or args.root / 'site').resolve())
    rows = summary(results, edits)
    print(table(rows))
    for line in examples(results, edits):
        print('  ' + line)
    for line in failures[:20]:
        print('  failed: ' + line)
    if args.json:
        args.json.write_text(json.dumps([dict(r, new=[{k: v for k, v in f.items() if k != 'faults'} for f in r['new']]) for r in results], indent=1), encoding='utf-8')
    return 0 if all(r[6] for r in rows) and not failures else 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
