// Group: one substitution group of interchangeable packages, from its code in the address (group.html?g=0733).
// The data comes from one small file for the last two digits of the code (g/NN.json), not from the whole archive. The shortage list of its capture date: no history.
function codeFromSearch(search) { try { return (new URLSearchParams(search).get('g') || '').trim().slice(0, 8); } catch (_) { return ''; } }
function validCode(c) { return /^[0-9]{4}$/.test(c); }
let code = '', shard = null, ready = false, mixed = false;   // ready: the requests have settled; nothing is shown before. shard stays null when it could not be used. mixed: the file is of another build than source.json
// The file is {"v": 1, ..., "snapshot_date": "YYYY-MM-DD", ..., "groups": {"<code>": <page> | {"withheld": "<reason>"}}}. Every field the build writes must be there, with its type, and
// no other: anything else is unusable (neutral message), so no status is ever guessed from a missing field. Every key of `groups` is a group code of this file (same last two digits).
const isObject = x => !!x && typeof x === 'object' && !Array.isArray(x);
const sameKeys = (o, keys) => isObject(o) && Object.keys(o).length === keys.length && keys.every(k => k in o);
const isString = x => typeof x === 'string';
const isCount = x => Number.isInteger(x) && x >= 0;
function realDate(x) {
  if (!isString(x) || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(x)) return false;
  const t = new Date(x + 'T00:00:00Z');
  return !Number.isNaN(t.getTime()) && t.toISOString().slice(0, 10) === x;
}
function validPackage(p) {
  return sameKeys(p, ['vnr', 'name', 'strength', 'pack_label', 'company', 'listed', 'alt', 'link']) && ['vnr', 'name', 'strength', 'company', 'link'].every(k => isString(p[k]))
    && sameKeys(p.pack_label, ['en', 'fi']) && isString(p.pack_label.en) && isString(p.pack_label.fi) && typeof p.listed === 'boolean' && typeof p.alt === 'boolean' && p.listed !== p.alt;
}
function validEntry(e) {
  if (sameKeys(e, ['withheld'])) return isString(e.withheld) && e.withheld !== '';
  return sameKeys(e, ['heading', 'counts', 'alt_companies', 'packages']) && sameKeys(e.heading, ['substance', 'strength', 'form']) && Object.values(e.heading).every(isString)
    && sameKeys(e.counts, ['listed', 'alternatives', 'companies']) && isCount(e.counts.listed) && isCount(e.counts.companies) && (e.counts.alternatives === null || isCount(e.counts.alternatives))
    && Array.isArray(e.alt_companies) && e.alt_companies.every(isString) && Array.isArray(e.packages) && e.packages.every(validPackage);
}
function validShard(d) {
  return isObject(d) && d.v === 1 && realDate(d.snapshot_date) && isObject(d.groups)
    && Object.entries(d.groups).every(([k, e]) => validCode(k) && validCode(code) && k.slice(-2) === code.slice(-2) && validEntry(e));
}
const ROWS_SHOWN = 8;
// The title of a group in words: active substance, strength and form of the register.
function groupTitle(h) {
  const form = formText(h.form).toLocaleLowerCase(language);
  return [[h.substance, strengthText({strength: h.strength})].filter(Boolean).join(' '), form].filter(Boolean).join(', ');
}
// The label of the other interchangeable packages found in the data, and where they come from. Facts only.
function altMarkup(g) {
  const t = copy[language], n = g.counts.alternatives, label = n === null ? t.grpAltUnknown : n === 0 ? t.grpAlt0 : n === 1 ? t.grpAlt1 : t.grpAltMany(n);
  const from = n > 0 && g.alt_companies.length === 1 ? `<p class="grp-from">${esc(t.grpAllFrom(g.alt_companies[0]))}</p>` : '';
  // Null: every other package that was found has register records that disagree. Two or more: the summary above already says this count, so it is not said again.
  const body = (n < 2 ? `<p class="grp-alt-label">${esc(label)}</p>` : '') + from;
  return body ? `<div class="grp-alt">${body}</div>` : '';
}
function rowMarkup(p) {
  const t = copy[language], spec = [packText(p), p.company].filter(Boolean);
  const mark = p.listed ? `<p class="grp-mark grp-on">${uiIcon('now', 18)}<span>${esc(t.grpOnList)}</span></p>` : `<p class="grp-mark grp-off"><span>${esc(t.grpOffList)}</span></p>`;
  // A package with a page: the whole row is the link.
  const body = `<div class="grp-body">${mark}<p class="grp-name">${esc(nameWithStrength(p) || p.name)}</p>`
    + (spec.length ? `<p class="grp-spec">${spec.map(x => `<span>${esc(x)}</span>`).join('')}</p>` : '') + `<p class="grp-vnr"><span>${esc(t.vnr)}</span> ${esc(p.vnr)}</p>${p.alt ? stockLink(p) : ''}</div>`;
  return `<li class="grp-row${p.listed ? ' is-listed' : ''}">${p.link ? `<a class="grp-open" href="medicine.html?vnr=${encodeURIComponent(p.link)}">${body}${uiIcon('chevron', 22)}</a>` : body}</li>`;
}
// Packages on the shortage list come first (the data is in that order). A long group shows the listed ones and the first others; the rest opens on request.
function rowsMarkup(packages) {
  const t = copy[language], listed = packages.filter(p => p.listed), others = packages.filter(p => !p.listed);
  const shown = listed.concat(others.slice(0, ROWS_SHOWN)), rest = others.slice(ROWS_SHOWN);
  return `<ul class="grp-list">${shown.map(rowMarkup).join('')}</ul>`
    + (rest.length ? `<details class="alts-more grp-more"><summary>${esc(t.altAll(packages.length))}</summary><ul class="grp-list">${rest.map(rowMarkup).join('')}</ul></details>` : '');
}
// The end of every group page: the dates it is made from, and "not a stock check" unless the page already said it at the top (a found group).
function footMarkup(d, stock = true) {
  const t = copy[language], register = sourceDays(d.source_metadata || {}).register;
  return `<div class="grp-foot">${stock ? `<p class="grp-stock">${esc(t.grpStock)}</p>` : ''}<p class="source-note">${esc(t.grpCoverage(dateText(d.snapshot_date), register ? dateText(register) : t.dateUnknown))}</p></div>`;
}
function back() { return `<a class="back" href="shortages.html">${uiIcon('back', 18)}<span>${esc(copy[language].medBack)}</span></a>`; }
function foundMarkup(g, d) {
  const t = copy[language], c = g.counts, register = sourceDays(d.source_metadata || {}).register;
  return `${back()}<div class="grp-page"><h1 class="grp-title">${esc(groupTitle(g.heading))}</h1><p class="grp-code">${esc(t.grpCode(code))}</p>`
    + `<p class="grp-summary">${esc(t.grpSummary(c.listed, c.alternatives, c.companies, dateText(d.snapshot_date), register ? dateText(register) : ''))}</p>`
    + `<p class="grp-stock grp-stock-top">${esc(t.grpStock)}</p>${altMarkup(g)}`
    + `<section aria-labelledby="grp-packages"><h2 id="grp-packages">${esc(t.grpPackages)}</h2>${rowsMarkup(g.packages)}</section>${footMarkup(d, false)}</div>`;
}
// Three short answers, none with data of the group. Not a code at all (empty, too long, other characters): check the link. A well-formed code that is not in a usable file
// of the data: the dated absence answer. Anything else (no usable file, or the build withheld the group): neutral, with no claim about shortages.
function shortMarkup(d, message) {
  const t = copy[language], ok = validCode(code);
  return `${back()}<div class="grp-page"><h1 class="grp-title">${esc(ok ? t.grpCode(code) : t.grpPackages)}</h1><p class="grp-summary">${esc(message)}</p>`
    + `<p><a href="shortages.html">${esc(t.nfSearch)}</a></p>${d ? footMarkup(d) : ''}</div>`;
}
// Neither file is known to be the newer one, so nothing of the group is shown: an old file could call a listed package "not on the list".
function mixedMarkup() {
  const t = copy[language];
  return `${back()}<div class="grp-page"><h1 class="grp-title">${esc(t.myUnchecked)}</h1><p class="grp-summary">${esc(t.mixedBuild)}</p><p><a href="shortages.html">${esc(t.nfSearch)}</a></p></div>`;
}
function render() {
  const t = copy[language], root = $('group');
  if (!ready) return;
  if (mixed) { document.title = t.title_group; root.innerHTML = mixedMarkup(); return; }
  const ok = validCode(code), usable = ok ? validShard(shard) : !!shard;
  const g = ok && usable ? shard.groups[code] : undefined;
  document.title = g && !g.withheld ? `${groupTitle(g.heading)} | ${t.brand}` : t.title_group;
  if (g && !('withheld' in g)) root.innerHTML = foundMarkup(g, shard);
  else if (!ok) root.innerHTML = shortMarkup(usable ? shard : null, t.grpInvalid);
  else if (usable && g === undefined) root.innerHTML = shortMarkup(shard, t.grpUnknown(dateText(shard.snapshot_date)));
  else root.innerHTML = shortMarkup(usable ? shard : null, t.grpWithheld);
}
function loadGroup() {
  // The page's own small file; a code that cannot be a group code loads the small source file only, for the dates.
  // Without its date the source file is treated like one that did not load. The file of a group is compared with source.json before anything of it is shown, as on the page of a substance. When
  // source.json cannot be read, there is nothing to compare with.
  Promise.all([fetchJson(validCode(code) ? `g/${code.slice(-2)}.json` : 'source.json'), validCode(code) ? followBuild() : '']).then(([d, build]) => {
    if (build && isObject(d) && d.generated_at !== build) { mixed = true; loadSource().then(renderChrome).catch(() => renderChrome({})); }
    return d;
  }).then(d => { if (!validCode(code) && !(isObject(d) && parsedDate(d.snapshot_date))) throw Error('source.json'); return d; }).then(d => {
    shard = d; if (isObject(d) && !mixed) { try { renderChrome(d); } catch (_) {} }
    ready = true; render();
  }, () => {
    if (!validCode(code)) { showLoadError(); return; }
    ready = true; render();
  });
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'group') {
  code = codeFromSearch(location.search);
  start(render);
  loadGroup();
  markReady();
}
