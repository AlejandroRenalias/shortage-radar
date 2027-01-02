// Medicine: every package with one active substance, by form and strength, from the ATC code in the address (substance.html?atc=...&vnr=...).
// The data comes from one small file for the first three characters of the code (a/N05.json, scripts/substances.py). One square is one package. The page says which
// packages are on Fimea's list and when they were; it never says that a package is available, or that one can replace another.
const sbParam = (search, name, size) => { try { return (new URLSearchParams(search).get(name) || '').trim().slice(0, size); } catch (_) { return ''; } };
const sbCode = search => sbParam(search, 'atc', 10).toUpperCase();
const sbValidCode = code => /^[A-Z][0-9]{2}([A-Z]([A-Z]([0-9]{2})?)?)?$/.test(code);
// #name=Concerta&strength=18 mg&form=prolonged-release tablet: the box that the visitor came from. What follows # is not sent to the host.
let sbBox = {name: '', strength: '', form: ''};
let sbAtc = '', sbVnr = '', sbDoc = null, sbReady = false, sbMixed = false;   // sbReady: the requests have settled; nothing is shown before. sbMixed: the file is of another build than source.json

// ---- The file. Anything that does not fit withholds the page, so that no status is ever guessed from a missing field.
const sbObject = x => !!x && typeof x === 'object' && !Array.isArray(x);
const sbText = x => typeof x === 'string';
const sbDay = x => sbText(x) && /^\d{4}-\d{2}-\d{2}$/.test(x) && !!parsedDate(x);
function sbValidPack(p, days) {
  if (!sbObject(p) || !/^\d{6}$/.test(p.vnr) || !sbText(p.name) || !Array.isArray(p.label) || p.label.length !== 2 || !p.label.every(sbText) || !Array.isArray(p.runs) || p.runs.length % 3) return false;
  let at = 0;
  for (let k = 0; k < p.runs.length; k += 3) {
    const [from, to, status] = p.runs.slice(k, k + 3);
    if (![from, to].every(Number.isInteger) || from < at || to <= from || to > days || (status !== 1 && status !== 2)) return false;
    at = to;
  }
  const last = p.runs.length && p.runs[p.runs.length - 2] === days ? p.runs[p.runs.length - 1] : undefined;
  return p.on === last && (last === undefined || [p.start, p.end].every(x => x === '' || sbDay(x))) && (p.leaves === undefined || sbDay(p.leaves)) && (p.left === undefined || (p.left === 1 && p.leaves !== undefined)) && (p.old === undefined || (Array.isArray(p.old) && p.old.every(x => /^\d{6}$/.test(x)))) && (p.split === undefined || tabletSplit(p.split) !== '') && (p.alone === undefined || p.alone === '' || sbDay(p.alone))
    && (p.was === undefined || (p.on === 1 && p.end !== '' && Array.isArray(p.was) && p.was.length > 0 && p.was.every(sbDay)));
}
function sbValid(d, code) {
  if (!sbObject(d) || d.v !== 1 || !sbDay(d.snapshot_date) || !Array.isArray(d.days) || !d.days.length || !d.days.every(sbDay) || d.days[d.days.length - 1] !== d.snapshot_date || !sbObject(d.pages)) return false;
  const page = d.pages[code], size = d.days.length;
  if (page === undefined) return true;
  return sbObject(page) && [page.fi, page.en, page.brand].every(sbText) && page.fi !== '' && page.en !== '' && Array.isArray(page.forms) && (page.ends === undefined || sbDay(page.ends))
    && [page.unclear, page.unnumbered].every(n => n === undefined || (Number.isInteger(n) && n > 0))
    && (page.unclear_of === undefined || (Array.isArray(page.unclear_of) && page.unclear_of.every(r => Array.isArray(r) && r.length === 5 && r.slice(0, 4).every(sbText) && Number.isInteger(r[4]) && r[4] > 0)))
    && page.forms.every(f => sbObject(f) && sbText(f.fi) && sbText(f.en) && (f.of === undefined || (sbText(f.of) && f.of !== '')) && Array.isArray(f.strengths) && f.strengths.length > 0
      && f.strengths.every(s => sbObject(s) && sbText(s.strength) && Array.isArray(s.packs) && s.packs.length > 0 && s.packs.every(p => sbValidPack(p, size))))
    && (page.gone === undefined || (Array.isArray(page.gone) && page.gone.length > 0 && page.gone.every(p => sbValidPack(p, size) && p.leaves)))
    && (page.also === undefined || (Array.isArray(page.also) && page.also.every(x => sbObject(x) && sbText(x.atc) && sbText(x.brand) && sbObject(x.form) && sbText(x.form.fi) && sbText(x.form.en) && Array.isArray(x.strengths) && x.strengths.every(sbText))))
    && (page.forms.length > 0 || page.gone !== undefined);
}

// ---- The words
const sbCap = s => s.charAt(0).toLocaleUpperCase(language) + s.slice(1);
const sbName = page => sbCap(language === 'fi' ? page.fi : page.en);
// The register writes the form in Finnish. A form without an English name keeps the Finnish text, marked as Finnish (formName in lib.js).
const sbForm = f => { const form = [f.fi, f.en]; return language === 'fi' || !f.en ? `<span${formLang(form) ? ' lang="fi"' : ''}>${esc(formName(form))}</span>` : esc(formName(form)); };
const sbPacks = page => page.forms.flatMap(f => f.strengths.flatMap(s => s.packs));
const sbShort = iso => dateText(iso);

// The days on the list as a line, from the first capture to the last; the same in words for a screen reader. The words name the last day on the list, and a package that
// was on it in the first capture was there "at least" from that day.
function sbLine(p, days) {
  const t = copy[language], at = i => i >= days.length ? 1000 : (Date.parse(days[i]) - Date.parse(days[0])) / (Date.parse(days[days.length - 1]) + DAY - Date.parse(days[0])) * 1000;
  const spans = [], words = [];
  for (let k = 0; k < p.runs.length; k += 3) {
    const [from, to, status] = p.runs.slice(k, k + 3);
    spans.push(`<rect class="${status === 1 ? 'sp-now' : 'sp-soon'}" x="${at(from).toFixed(1)}" y="0" width="${(at(to) - at(from)).toFixed(1)}" height="8"/>`);
    words.push(t.sbRun(sbShort(days[from]), to === days.length ? '' : sbShort(days[to - 1]), from === 0));
  }
  return `<svg class="sp-line" viewBox="0 0 1000 8" preserveAspectRatio="none" role="img" aria-label="${esc(words.length ? words.join(', ') : t.sbNever)}">${spans.join('')}</svg>`;
}
// A listed package without a day on the market after its estimated end does not come back then: the row has the date of leaving and not the estimate, which the medicine page explains (endShown in lib.js, which reads notices).
const sbLast = p => endShown({market_exit: p.leaves, market_left: p.left, EndingDate: p.end}, ''), sbExit = p => p.on === 1 && Boolean(p.leaves) && sbLast(p).exit;
// The date of a package: its estimate with the one before it crossed out, or that it is not on the list. The older ones open with a tap.
function sbDate(p) {
  const t = copy[language];
  if (!p.on) return `<span class="sp-off">${esc(t.sbNot)}</span>`;
  if (p.on === 2) return `${esc(t.sbStarts)} <b>${esc(p.start ? sbShort(p.start) : t.notKnown)}</b>`;
  if (sbExit(p)) return `<b class="sp-exit">${esc(p.left ? t.sbLeft('').trim() : sbLast(p).label.charAt(0).toLowerCase() + sbLast(p).label.slice(1))} ${esc(sbShort(p.leaves)).replace(/ /g, '\u00a0')}</b>`;   // all of it is bold: a bold date alone reads as the day the package comes back
  const ahead = p.end ? parsedDate(p.end).valueOf() - todayUTC() : 1, mark = ahead > 0 ? '' : ahead ? t.sbPassed : t.sbToday, was = (p.was || []).map(day => `<s><span class="sr-only">${esc(t.sbEarlier)} </span>${esc(nearDate(day))}</s> `), last = was.pop() || '';
  return (was.length ? `<button type="button" class="sp-moved" aria-expanded="false" data-n="${was.length + 1}">${esc(t.sbMoved(was.length + 1))}</button>` : '')
    + `<span>${was.length ? `<span class="sp-older" hidden>${was.join('')}</span>` : ''}${last}<span class="sr-only">${esc(t.sbEnd)} </span><b>${esc(p.end ? sbShort(p.end) : t.notKnown)}</b>${mark ? ` ${esc(mark)}` : ''}</span>`;
}
// `twin`: another package of the strength has the same name and pack size, or the form or the pack size is not known, so the row and its button also say the number that is on the box. `form` and `strength` are those of the section: the
// button says the form, and its label adds the rest.
function sbPack(p, days, gone = false, twin = false, form = ['', ''], strength = '', split = '') {
  const t = copy[language], pack_label = {en: p.label[0], fi: p.label[1]}, what = followRest({name: p.name, strength, pack_label}, twin ? p.vnr : ''), label = packText({pack_label}), name = esc(p.name), number = twin ? t.mdVnr(p.vnr) : '';
  return `<li class="sp-pack"><div class="sp-what">${p.page ? `<a href="medicine.html?vnr=${p.vnr}">${name}</a>` : `<b>${name}</b>`}${label ? ` <small>${esc(label)}</small>` : ''}${number ? `<small class="sp-vnr">${esc(number)}</small>` : ''}${!gone && p.leaves && !sbExit(p) ? `<small class="sp-leaves">${esc((p.left ? t.sbLeft : t.sbLeaves)(sbShort(p.leaves)))}</small>` : ''}</div>`
    + (gone ? `<div class="sp-when">${esc(sbShort(p.leaves))}</div></li>` : `<button type="button" class="sp-follow" aria-pressed="false" data-vnrs="${[p.vnr, ...(p.old || [])].join(' ')}" data-name="${esc(what)}"><span>${esc(t.sbFollow)}</span><small${formLang(form) ? ' lang="fi"' : ''}>${esc(formBroken(form))}</small></button>${split ? `<p class="sp-split">${esc(split)}</p>` : ''}<p class="sp-date">${sbDate(p)}</p>${sbLine(p, days)}<p class="sp-say" role="status"></p></li>`);
}
// A group of these packages that has no other interchangeable package in the data, and since when ('' when that is not known). The names are written only when it is not true for all rows.
function sbAlone(packs) {
  const t = copy[language], dates = new Map();
  for (const p of packs) if (p.alone !== undefined) { if (!dates.has(p.alone)) dates.set(p.alone, new Set()); dates.get(p.alone).add(p.name); }
  return [...dates].map(([day, names]) => `<p class="sp-alone">${esc(`${packs.every(p => p.alone === day) ? '' : `${[...names].join(', ')}: `}${day ? t.sbAlone(sbShort(day)) : t.sbAloneNow}`)}</p>`).join('');
}
// Whether the tablets can be split: one line for a strength when all its packages have the same answer, else a line in each row. A capsule has an answer only when it must not be split or
// crushed; beside such a row, a row without a line would read as "no limit", so it sends the reader to the pharmacist.
const sbSplit = n => `${copy[language].splitLabel}: ${tabletSplit(n) || copy[language].splitAsk}`;
function sbStrength(s0, days, open, form) {
  const s = sbBox.name ? {...s0, packs: [...s0.packs.filter(sbOwn), ...s0.packs.filter(p => !sbOwn(p))]} : s0;
  const t = copy[language], on = s.packs.filter(p => p.on).length, all = s.packs.length, same = p => JSON.stringify([p.name, p.label]), twin = p => s.packs.filter(x => same(x) === same(p)).length > 1;
  const splits = new Set(s.packs.map(p => p.split)), split = splits.size === 1 ? s.packs[0].split : undefined;
  const squares = s.packs.map(p => `<i class="${p.on === 1 ? 'mm-on' : p.on === 2 ? 'mm-soon' : 'mm-off'}"></i>`).join('');
  return `<details class="sp-strength"${open ? ' open' : ''}><summary><strong>${esc(s.strength ? strengthText(s) : t.sbNoStrength)}</strong><span class="sp-squares" aria-hidden="true">${squares}</span><span class="sp-n">${esc(t.mmOf(numberText(on), numberText(all)))}<span class="sr-only"> ${esc(t.sbOnList)}</span></span></summary>`
    + `${tabletSplit(split) ? `<p class="sp-split">${esc(sbSplit(split))}</p>` : ''}${sbAlone(s.packs)}${s.packs.some(p => p.on === 1 && !sbExit(p)) ? `<p class="sp-head">${esc(t.sbRowHead)}</p>` : ''}<ul>${s.packs.map(p => sbPack(p, days, false, twin(p) || !form[0] || !p.label.some(Boolean), form, s.strength, splits.size > 1 ? sbSplit(p.split) : '')).join('')}</ul><p class="sp-say" role="status"></p></details>`;
}
// The end of the medicine: it is still to come while the page has packages on the market. A package that has left stays on the page while it is on the list; without any, the line
// under the name has already said that none is left.
function sbEnds(page) {
  if (!page.ends) return '';
  const t = copy[language], packs = sbPacks(page), coming = packs.some(p => !p.left), day = dateText(page.ends), text = coming ? t.sbEndsText : packs.length ? t.sbEndedText : '';
  return `<section class="pg-panel sp-ends"><h2>${esc(coming ? t.sbEnds(day) : t.sbEnded(day))}</h2>${text ? `<p>${esc(text)}</p>` : ''}<p>${esc(coming ? t.sbEndsAsk : t.sbEndedAsk)}</p></section>`;
}
// Whether the visitor came from a package of this strength (`s`) of the form `f`, also by its earlier number, or from a box with its name, strength and form, which also counts the
// packages whose form is not known (boxes.js). A form that the page does not have for that name (`sbBoxForm`) says nothing.
const sbBoxForm = page => page.forms.some(f => formKey([f.fi, f.en]) === sbBox.form && (!sbBox.name || f.strengths.some(s => s.packs.some(sbOwn)))) ? sbBox.form : '';
const sbOwn = p => Boolean(sbBox.name) && nameStarts(p.name, sbBox.name);
const sbCame = (s, f, form) => s.packs.some(p => p.vnr === sbVnr || (p.old || []).includes(sbVnr))
  || Boolean(sbBox.name || sbBox.strength || form) && (!form || ['', form].includes(formKey([f.fi, f.en]))) && (!sbBox.name || s.packs.some(sbOwn)) && (!sbBox.strength || normalizeStrength(s.strength) === normalizeStrength(sbBox.strength));
// The heading is the substance. A visitor who came from a trade name also sees that name, with its own count. "Not on the list" does not speak for an unclear package of the name, so it says that there is one, as the box does.
function sbNamed(page, packs) {
  const t = copy[language], own = packs.filter(sbOwn), on = own.filter(p => p.on).length, unclear = (page.unclear_of || []).filter(r => unclearNamed(r[0], sbBox.name)).reduce((n, r) => n + r[4], 0);
  return own.length && own.length < packs.length ? `<p class="sp-named"><b>${esc(sbBox.name)}</b>: ${esc(!on ? (unclear ? t.sbNotUnclear(unclear) : t.sbNot) : own.length === 1 ? t.sbOnList : t.bxOn(numberText(on), numberText(own.length)))}</p>` : '';
}
// The packages by medicine: a code can have several ("timolol, combinations"), and `of` on a form begins the next one. What the visitor came from is first.
function sbGroups(page) {
  const groups = [], form = sbBoxForm(page), has = f => f.strengths.some(s => sbCame(s, f, form));
  for (const f of page.forms) { if (!groups.length || f.of !== undefined) groups.push([]); groups[groups.length - 1].push(f); }
  const first = (list, test) => [...list.filter(test), ...list.filter(x => !test(x))];
  return first(groups.map(g => ({of: g[0].of, forms: first(g, has)})), g => g.forms.some(has));
}
// The first group needs no heading when the page has its name. A later one does: without it, its packages would read as those of the medicine above.
function sbGroup(g, page, days, open, first) {
  const named = g.of !== undefined && (language === 'fi' || !first || g.of !== page.en), h = named ? 'h3' : 'h2', form = sbBoxForm(page);
  return (named ? `<h2 class="sp-of"><span${language === 'fi' ? ' lang="en"' : ''}>${esc(g.of)}</span></h2>` : '')
    + g.forms.map(f => `<section class="sp-form"><${h}>${sbForm(f)}</${h}>${f.strengths.map(s => sbStrength(s, days, open || sbCame(s, f, form), [f.fi, f.en])).join('')}</section>`).join('');
}
function sbGone(page, d, closed) {
  const t = copy[language], rows = `<ul>${page.gone.map(p => sbPack(p, d.days, true)).join('')}</ul>`;
  return `<section class="sp-form">${closed ? `<details class="sp-strength sp-gone"><summary><strong>${esc(t.sbGone)}</strong><span class="sp-n">${esc(numberText(page.gone.length))}</span></summary>${rows}</details>` : `<h2>${esc(t.sbGone)}</h2>${rows}`}</section>`;
}
function sbMarkup(d, page) {
  const t = copy[language], packs = sbPacks(page), on = packs.filter(p => p.on).length, only = page.forms.reduce((n, f) => n + f.strengths.length, 0) === 1;
  const foreign = language !== 'fi' && page.finnish ? ' lang="fi"' : language === 'fi' && page.english ? ' lang="en"' : '', small = text => `<p class="sp-key">${esc(text)}</p>`;
  return `<div class="wrap pg-head"><h1${/[^\s/-]{17}/.test(sbName(page)) ? ' class="sp-long"' : ''}><span${foreign}>${esc(sbName(page))}</span>${page.brand ? ` (${esc(page.brand)})` : ''}</h1><p class="pg-lead sp-lead${on ? '' : ' sp-none'}">${packs.length ? `<b>${esc(t.sbCount(on, packs.length, !page.also && !page.unclear))}</b> ${esc(t.sbCountText(on, packs.length))}` : esc(page.ends ? t.sbEndedText : t.sbNoPack)}</p>${sbNamed(page, packs)}${packs.length || page.unclear ? `<p class="note">${esc([packs.length ? t.sbNote : '', page.unclear ? t.sbUnclear(page.unclear) : '', packs.some(p => p.on === 1 && p.end && !sbExit(p)) ? t.endNote : ''].filter(Boolean).join(' '))}</p>` : ''}</div>`
    + `<div class="wrap sp-body">${sbEnds(page)}`
    + sbGroups(page).map((g, i) => sbGroup(g, page, d.days, only, !i)).join('')
    + (page.gone ? sbGone(page, d, packs.length > 0) : '')
    + (packs.length ? small([t.sbKey, packs.some(p => p.on === 2) ? t.sbKeySoon : '', t.sbKeyDays(sbShort(d.days[0]))].filter(Boolean).join(' ')) + small(t.sbNotSame) + (packs.some(p => p.split !== undefined) ? small(`${t.splitLabel}: ${splitNote(packs.map(p => p.split))}`) : '') : '')
    + (page.unnumbered ? small(t.sbUnnumbered(page.unnumbered)) : '') + `${sbAlso(page)}${sbFoot(d)}</div>`;
}
// The other pages of the same substance, told apart by the trade name, or by the form and its strengths.
function sbAlso(page) {
  if (!page.also) return '';
  const range = x => x.strengths.length > 3 ? [x.strengths[0], x.strengths[x.strengths.length - 1]] : x.strengths, join = x => range(x).map(strength => strengthText({strength})).join(x.strengths.length > 3 ? ' – ' : ', ');
  const what = x => [esc(x.brand), x.form.fi ? sbForm(x.form) : '', x.strengths.length ? esc(join(x)) : ''].filter(Boolean).join(', ') || esc(x.atc);
  return `<section class="sp-also"><h2>${esc(copy[language].sbAlso)}</h2><ul>${page.also.map(x => `<li><a href="substance.html?atc=${encodeURIComponent(x.atc)}">${what(x)}</a></li>`).join('')}</ul></section>`;
}
function sbFoot(d) {
  const t = copy[language], register = sourceDays(d.source_metadata || {}).register;
  return `<p class="source-note">${esc(t.grpCoverage(dateText(d.snapshot_date), register ? dateText(register) : t.dateUnknown))}</p>`;
}
// No page for the code (`d` is null when the file could not be used): no claim about shortages or about the market.
function sbShortMarkup(d) {
  const t = copy[language];
  return `<div class="wrap pg-head"><h1>${esc(d ? t.sbNfTitle : t.sbFailed)}</h1><p class="pg-lead">${esc(d ? t.sbNf : t.sbUnavailable)}</p><p><a href="index.html">${esc(t.nfSearch)}</a></p></div>${d ? `<div class="wrap">${sbFoot(d)}</div>` : ''}`;
}
// Neither file is known to be the newer one, so nothing of the page is shown: an old file could call a listed package "not on the list".
function sbMixedMarkup() {
  const t = copy[language];
  return `<div class="wrap pg-head"><h1>${esc(t.myUnchecked)}</h1><p class="pg-lead">${esc(t.mixedBuild)}</p><p><a href="index.html">${esc(t.nfSearch)}</a></p></div>`;
}
function sbRender() {
  if (!sbReady) return;
  const t = copy[language], root = $('substance'), usable = !sbMixed && sbValidCode(sbAtc) && sbValid(sbDoc, sbAtc), page = usable ? sbDoc.pages[sbAtc] : undefined;
  const open = new Set([...root.querySelectorAll('details')].map((x, i) => x.open ? i : -1)), had = root.querySelectorAll('details').length > 0;
  document.title = page ? `${sbName(page)} | ${t.brand}` : t.title_substance;
  root.innerHTML = sbMixed ? sbMixedMarkup() : page ? sbMarkup(sbDoc, page) : sbShortMarkup(usable || !sbValidCode(sbAtc) ? sbDoc : null);
  // A change of language keeps the open rows open.
  if (had) root.querySelectorAll('details').forEach((x, i) => { x.open = open.has(i); });
  sbSync();
}

// ---- Follow a package from its row (the "Follow" code in lib.js). `sbTold`: the package of the last tap, and why it changed nothing. `sbAsked`: the packages whose data file is loading.
let sbTold = {vnr: '', why: ''};
const sbAsked = new Set();
const sbVnrs = button => button.dataset.vnrs.split(' ');
// Sets every button from what is saved on this device. One line in each strength says why a tap changed nothing, or, when one of its packages is followed, where the list is kept and the
// way to it: in the row that was tapped, else under all rows.
function sbSync() {
  const root = $('substance'), t = copy[language], saved = readFollow(), blocked = saved.status === 'blocked';
  root.querySelectorAll('.sp-follow').forEach(b => {
    const on = followHas(saved.items, sbVnrs(b));
    const word = on ? t.followingButton : t.sbFollow; b.firstElementChild.textContent = word; b.disabled = blocked;
    b.setAttribute('aria-pressed', String(on)); b.setAttribute('aria-busy', String(sbAsked.has(sbVnrs(b)[0]))); b.setAttribute('aria-label', followLabel(word, b.lastElementChild.textContent, b.dataset.name));
  });
  root.querySelectorAll('.sp-strength').forEach(row => {
    const lines = [...row.querySelectorAll('.sp-say')], mine = [...row.querySelectorAll('.sp-follow')], tapped = mine.findIndex(b => sbVnrs(b)[0] === sbTold.vnr); if (!lines.length) return;
    const why = tapped > -1 ? {limit: t.followLimit, full: t.followFull, unverified: t.followUnverified}[sbTold.why] : blocked && mine.length ? t.followBlocked : '';
    const html = why ? esc(why) : mine.some(b => followHas(saved.items, sbVnrs(b))) ? `<a href="my.html">${esc(t.followMyLink)}</a> ${esc(t.followNote)}` : '', place = tapped > -1 ? tapped : lines.length - 1;
    lines.forEach((line, i) => { const text = i === place ? html : ''; if (line.innerHTML !== text) line.innerHTML = text; });
  });
}
// What a package is followed from comes from its own data file, by the rule of the medicine page. Stopping needs no file. A second tap while the file loads does nothing.
function sbFollowTap(vnrs) {
  const [vnr] = vnrs, done = (why, tapped = vnr) => { sbAsked.delete(vnr); sbTold = {vnr: tapped, why}; sbSync(); };
  if (sbAsked.has(vnr)) return undefined;
  if (followHas(readFollow().items, vnrs)) { const why = followStop(vnrs); return done(why, why ? vnr : ''); }
  sbAsked.add(vnr); sbSync();
  return loadFollowViews([vnr]).then(views => { const view = views.get(vnr); done(view && view.found ? followAdd(vnrs, view) : 'unverified'); }, () => done('unverified'));
}
function sbTap(event) {
  const button = event.target.closest('button'), t = copy[language];
  if (!button) return;
  if (button.classList.contains('sp-follow')) sbFollowTap(sbVnrs(button));
  if (button.classList.contains('sp-moved')) { const older = button.parentNode.querySelector('.sp-older'); older.hidden = !older.hidden; button.setAttribute('aria-expanded', String(!older.hidden)); button.textContent = older.hidden ? t.sbMoved(+button.dataset.n) : t.sbMovedHide; }
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'substance') {
  sbAtc = sbCode(location.search); sbVnr = sbParam(location.search, 'vnr', 6);
  sbBox = {name: sbParam((location.hash || '').slice(1), 'name', 200), strength: sbParam((location.hash || '').slice(1), 'strength', 200), form: formKey(['', sbParam((location.hash || '').slice(1), 'form', 300)])};
  start(sbRender);
  $('substance').addEventListener('click', sbTap);
  window.addEventListener('storage', e => { if (e.key === null || e.key === FOLLOW_KEY) sbSync(); });
  window.addEventListener('focus', sbSync);
  // Without its date the source file is treated like one that did not load. The file of a code is compared with source.json before anything of it is shown, as on the medicine page. When
  // source.json cannot be read, there is nothing to compare with.
  Promise.all([fetchJson(sbValidCode(sbAtc) ? `a/${sbAtc.slice(0, 3)}.json` : 'source.json'), sbValidCode(sbAtc) ? followBuild() : '']).then(([d, build]) => {
    if (build && sbObject(d) && d.generated_at !== build) { sbMixed = true; loadSource().then(renderChrome).catch(() => renderChrome({})); }
    return d;
  }).then(d => { if (!sbValidCode(sbAtc) && !(sbObject(d) && parsedDate(d.snapshot_date))) throw Error('source.json'); return d; }).then(d => {
    sbDoc = d; if (sbObject(d) && !sbMixed) { try { renderChrome(d); } catch (_) {} }
    sbReady = true; sbRender();
  }, () => { sbReady = true; sbRender(); });
  markReady();
}
