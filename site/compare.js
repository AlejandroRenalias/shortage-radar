// "Old box, new box" (compare.html): two medicine boxes side by side, and which of their rows differ in Fimea's register.
// The page never says that one box can replace the other, that two boxes are the same, or that the visitor can take one of them. What the register does not say is "not known".
// boxes.json and compare.json (scripts/compare_boxes.py) are one file each for every visitor, and the two boxes stand after # in the address, so no request tells which medicines somebody has.
const CM_ROWS = 10;
const [CM_CAN, CM_SWALLOW, CM_NOT, CM_NOT_LINE] = [1, 2, 3, 4];   // the splitting of a row (scripts/compare_boxes.py); 0 is not known
const CM_SIDES = ['old', 'new'];
let cmState = 'loading', cmRows = [], cmById = new Map(), cmPages = {}, cmDate = '', cmNext = '';   // cmNext: the id of the element that gets the focus after the next change of the address
const cmTyped = {old: '', new: ''}, cmAll = {old: false, new: false};

// ---- The data: one entry for each row of boxes.json, with the facts of compare.json. A row that does not fit withholds all of it.
const cmId = x => [x.atc, x.name, x.strength, x.form[0]].join('|');
function cmLoad(boxes, more, source) {
  if (!bxValid(boxes) || !fwObject(more) || more.v !== 1 || !sameBuild(boxes, more) || !sameBuild(boxes, source)) throw Error('compare.json');
  const rows = Object.entries(boxes.pages).flatMap(([atc, page]) => {
    if (more.pages[atc].length !== page[5].length) throw Error(atc);
    return page[5].map((r, i) => {
      const [split, medicine] = r[6], [names, place] = more.pages[atc][i], substances = more.substances[names], signature = place < 0 ? null : more.strengths[place];
      if (![0, 1, 2, 3, 4].includes(split) || !Number.isInteger(medicine) || !Array.isArray(substances) || !substances.length || signature === undefined) throw Error(atc);
      return {atc, name: r[0], strength: r[2], form: boxes.forms[r[1]], split, medicine, substances, place, signature};
    });
  });
  const pages = {};
  for (const [atc, page] of Object.entries(boxes.pages)) pages[atc] = {fi: page[0], en: page[1], foreign: page[3], one: new Set(rows.filter(x => x.atc === atc).map(x => x.medicine)).size === 1};
  return {rows, pages, date: sourceDays(source.source_metadata).register};
}

// ---- What differs. Each part is 'same', 'unknown' (on both sides), 'half' (not known on one side), or a kind of difference.
const cmKind = x => formKind(x.form[0]);
const cmTablet = x => cmKind(x) === 'tablet';
const cmNever = x => x.split === CM_NOT || x.split === CM_NOT_LINE;
const cmHalf = (a, b) => !a && !b ? 'unknown' : !a || !b ? 'half' : '';
const cmTexts = x => x.substances.map(names => [...names].sort().join(' + ')).join(' / ');
// The medicine is the one that the build found (scripts/compare_boxes.py). 'written': one medicine that the register names in two ways, often two salts.
function cmIngredient(a, b) {
  if (a.medicine < 0 || b.medicine < 0) return a.medicine < 0 && b.medicine < 0 ? 'unknown' : 'half';
  const none = cmHalf(a.substances.every(x => x.length), b.substances.every(x => x.length));
  if (none) return none;
  if (a.substances.length === 1 && cmTexts(a) === cmTexts(b)) return 'same';
  return a.medicine === b.medicine ? 'written' : 'different';
}
const cmForm = (a, b) => cmHalf(formKey(a.form), formKey(b.form)) || (formKey(a.form) === formKey(b.form) ? 'same' : 'different');
// strengths_differ of scripts/research.py: only two strengths that are written the same way are surely different, and not when both are one ratio (50 mg/5 ml, 100 mg/10 ml).
function cmSurely([shape, x], [other, y]) {
  if (shape !== other) return false;
  return !(/^#[^#/+]*\/#[^#/+]*$/.test(shape) && x[1] && y[1]) || Math.abs(x[0] * y[1] - y[0] * x[1]) > 1e-9 * Math.abs(x[0] * y[1]);
}
// The unit of a strength that is one plain amount ("5 mg"), else ''.
const cmUnit = x => (/^\d[\d\s]*(?:[.,]\d+)?\s*(mg|g|mikrog|iu)$/i.exec(x.strength.trim()) || ['', ''])[1].toLowerCase();
// 'stronger' and 'weaker' only for one ingredient with one text in the register, in the same form, as one plain amount in the same unit: 5 mg of one salt can be 4 mg of another.
function cmStrength(a, b, ingredient, form) {
  if (ingredient !== 'same' && ingredient !== 'written') return 'apart';
  const none = cmHalf(a.signature, b.signature);
  if (none) return none;
  if (a.place === b.place) return 'same';
  if (!cmSurely(a.signature, b.signature)) return 'written';
  const plain = ingredient === 'same' && form === 'same' && a.substances[0].length === 1 && cmUnit(a) && cmUnit(a) === cmUnit(b);
  return !plain ? 'different' : b.signature[1][0] > a.signature[1][0] ? 'stronger' : 'weaker';
}
// Capsules have a value in the register too. For what is not a tablet only "must not be split or crushed" is said, and a row without a tablet or such a value is left out.
function cmSplit(a, b) {
  if (![a, b].some(x => cmTablet(x) || cmNever(x))) return '';
  const answer = x => cmNever(x) ? (cmTablet(x) ? 'not' : 'crush') : !cmTablet(x) ? 'none' : ['', 'can', 'swallow'][x.split];
  return cmHalf(answer(a), answer(b)) || (answer(a) === answer(b) ? 'same' : 'different');
}
function cmCompare(a, b) {
  const ingredient = cmIngredient(a, b), form = cmForm(a, b), strength = cmStrength(a, b, ingredient, form), split = cmSplit(a, b);
  return {ingredient, strength, form, split};
}
// The differences in words, the most important first: ingredient, strength, form, splitting. The first is the heading.
function cmSays(a, b, c) {
  const t = copy[language], says = [], kind = cmKind(a) === cmKind(b) && ['tablet', 'capsule'].includes(cmKind(a)) ? cmKind(a) : 'other';
  const add = (state, words) => { if (words[state]) says.push(words[state]); };
  add(c.ingredient, {different: t.cmIngredientDiffers, half: t.cmIngredientHalf});
  add(c.strength, {stronger: t['cmStronger_' + kind], weaker: t['cmWeaker_' + kind], different: t.cmStrengthDiffers, written: t.cmStrengthWritten, half: t.cmStrengthHalf});
  add(c.form, {different: t.cmFormDiffers, half: t.cmFormHalf});
  if (c.split === 'different' || c.split === 'half') {
    if (cmNever(b)) says.push(cmTablet(b) ? t.cmDoNotSplit : t.cmDoNotCrush);
    else if (cmTablet(b) && !b.split) says.push(t.cmSplitHalfNew);
    else if (cmTablet(b) && b.split === CM_SWALLOW) says.push(t.cmSwallowNew);
    else if (cmTablet(b) && cmTablet(a)) says.push(a.split ? t.cmSplitDiffers : t.cmSplitHalfOld);
  }
  if (c.ingredient === 'written' && !says.length) says.push(t.cmWrittenTitle);
  return says;
}

// ---- The two boxes
const cmPill = split => split === CM_CAN || split === CM_NOT || split === CM_NOT_LINE ? `<svg class="cm-pill" viewBox="0 0 40 40" width="40" height="40" aria-hidden="true" focusable="false"><circle cx="20" cy="20" r="18"/>${split === CM_CAN ? '<path d="M20 2v36" stroke-dasharray="4 4"/>' : ''}</svg>` : '';
const cmText = s => esc(language === 'fi' ? hyphenated(s) : s);
// The register names substances in English only, with their salts. The Finnish page has the Finnish name of the medicine where one name tells it, else the register's words.
function cmIngredientHtml(x, full) {
  const page = cmPages[x.atc], names = x.substances.filter(list => list.length).map(list => list.join(' + ')).join(' / ');
  if (!names) return esc(copy[language].cmUnknown);
  if (language !== 'fi') return esc(names);
  return !full && page.one && page.foreign !== 2 ? cmText(bxCap(page.fi)) : `<span lang="en">${esc(names)}</span>`;
}
function cmSplitHtml(x, differs) {
  const t = copy[language];
  if (!cmTablet(x)) return esc(cmNever(x) ? t.cmNotCrush : t.cmNoTablet);
  return `${differs ? cmPill(x.split) : ''}${esc([t.cmUnknown, t.cmCan, t.cmSwallow, t.cmNot, t.cmNot][x.split])}${x.split === CM_NOT_LINE ? ` <small>${esc(t.cmDespiteLine)}</small>` : ''}`;
}
function cmRow(key, label, state, cells) {
  const t = copy[language], band = !['same', 'unknown', 'apart'].includes(state);
  return `<div role="row" class="cm-row${band ? ' cm-band' : ''}" data-row="${key}"><span class="sr-only" role="rowheader">${esc(label)}${band ? `, ${esc(state === 'half' ? t.cmHalf : t.cmDiffers)}` : ''}</span>${cells.map(cell => `<div role="cell"><small class="cm-what" aria-hidden="true">${esc(label)}</small>${cell}</div>`).join('')}</div>`;
}
function cmTable(a, b, c) {
  const t = copy[language], both = [a, b], unknown = esc(t.cmUnknown);
  // Two medicines with one Finnish name are told apart by the register's words.
  const full = c.ingredient === 'written' || c.ingredient !== 'same' && cmPages[a.atc].fi === cmPages[b.atc].fi;
  const head = `<div role="row" class="cm-row cm-names"><span class="sr-only" role="columnheader">${esc(t.cmWhat)}</span>${both.map((x, i) => `<div role="columnheader"><small>${esc(i ? t.cmNew : t.cmOld)}</small> <b>${nameHtml(x.name)}</b></div>`).join('')}</div>`;
  return `<div class="cm-boxes" role="table" aria-labelledby="cm-title">${head}`
    + cmRow('ingredient', t.cmIngredient, c.ingredient, both.map(x => cmIngredientHtml(x, full)))
    + cmRow('strength', t.cmStrength, c.strength, both.map(x => x.strength ? esc(strengthText(x)) : unknown))
    + (c.form === 'same' ? '' : cmRow('form', t.cmForm, c.form, both.map(x => formKey(x.form) ? formHtml(x.form) : unknown)))
    + (c.split ? cmRow('split', t.cmSplit, c.split, both.map(x => cmSplitHtml(x, c.split !== 'same' && c.split !== 'unknown'))) : '') + '</div>';
}
function cmResult(a, b) {
  const t = copy[language], c = cmCompare(a, b), says = cmSays(a, b, c), note = text => `<p>${esc(text)}</p>`;
  const notes = [...says.slice(1).map(x => x + '.'), ...(c.ingredient === 'written' ? [t.cmWritten] : []), ...(c.strength === 'apart' ? [t.cmApart] : []), ...(says.length ? [] : [t.cmNoDiff]),
    ...(!says.length && Object.values(c).includes('unknown') ? [t.cmSomeUnknown] : []), ...(cmId(a) === cmId(b) ? [t.cmTwice] : [])];
  return {title: says[0] || t.cmAskTitle, html: `<div class="cm-notes">${notes.map(note).join('')}</div>${cmTable(a, b, c)}`
    + `<p class="cm-ask"><b>${esc(t.cmAskFirst)}</b> <span>${esc(t.cmSafety)}</span></p><p class="cm-source">${esc(t.cmSource(cmDate ? dateText(cmDate) : t.dateUnknown))}</p>`
    + `<p class="cm-acts">${CM_SIDES.map(side => `<button type="button" class="btn-quiet" data-side="${side}" data-change="1">${esc(side === 'old' ? t.cmChangeOld : t.cmChangeNew)}</button>`).join('')}</p>`};
}

// ---- Choosing a box: a name, then one row with its strength and form. Nothing is chosen by the page itself, also when there is only one.
// null when the text has no name yet: a strength alone names no box.
function cmFind(text) {
  const parsed = parseLabel(text.slice(0, 200)), typed = parsed.words.join(' ');
  if (!typed || /^\d[\d\s.,]*\p{L}{0,6}$/u.test(typed)) return null;
  const rank = x => nameStarts(x.name, typed) ? 0 : fold(x.name).startsWith(typed) ? 1 : 2;
  return cmRows.filter(x => labelMatches({name: x.name, strength: x.strength, substances: cmPages[x.atc].en, substance_fi: cmPages[x.atc].fi}, parsed)).map(x => [rank(x), x])
    .sort(([i, x], [j, y]) => i - j || x.name.localeCompare(y.name, 'fi') || ((x.signature || [0, [0]])[1][0] || 0) - ((y.signature || [0, [0]])[1][0] || 0) || x.strength.localeCompare(y.strength) || x.form[0].localeCompare(y.form[0])).map(([, x]) => x);
}
const cmWhat = x => `<b>${nameHtml(x.name)}</b> <span>${esc(x.strength ? strengthText(x) : copy[language].cmNoStrength)}</span> <small>${formHtml(x.form)}</small>`;
function cmFound(side) {
  const t = copy[language], found = cmFind(cmTyped[side]);
  if (!found) return '';
  const first = cmAll[side] || found.length <= CM_ROWS + 1 ? found.length : CM_ROWS;
  if (!found.length) return `<p class="cm-none">${esc(t.cmNone)}</p>`;
  return `<ul class="cm-list">${found.slice(0, first).map(x => `<li><button type="button" data-side="${side}" data-pick="${esc(cmId(x))}">${cmWhat(x)}</button></li>`).join('')}</ul>${first < found.length ? `<button type="button" class="btn-quiet" data-side="${side}" data-all="1">${esc(t.rsShowAll(numberText(found.length)))}</button>` : ''}`;
}
function cmPicker(side, x, gone) {
  const t = copy[language], label = side === 'old' ? t.cmOld : t.cmNew;
  if (x) return `<section class="cm-pick" aria-labelledby="cm-${side}-h"><h2 id="cm-${side}-h">${esc(label)}</h2><p class="cm-chosen">${cmWhat(x)}</p><button type="button" class="btn-quiet" data-side="${side}" data-change="1">${esc(side === 'old' ? t.cmChangeOld : t.cmChangeNew)}</button></section>`;
  return `<section class="cm-pick"><h2><label for="cm-${side}-q">${esc(label)}</label></h2>${gone ? `<p class="cm-gone">${esc(t.cmGone)}</p>` : ''}<p class="hint" id="cm-${side}-hint">${esc(side === 'old' ? t.cmHintOld : t.cmHintNew)}</p>`
    + `<input id="cm-${side}-q" type="search" autocomplete="off" autocapitalize="none" spellcheck="false" maxlength="100" aria-describedby="cm-${side}-hint" data-side="${side}" value="${esc(cmTyped[side])}"><p class="sr-only" id="cm-${side}-said" role="status"></p><div id="cm-${side}-found">${cmFound(side)}</div></section>`;
}

// ---- The page. The address has the two boxes after #: old=ATC code|name|strength|form&new=... `find` is the text for the field of the old box, from the home page.
const cmParams = () => { try { return new URLSearchParams((location.hash || '').slice(1, 4000)); } catch (_) { return new URLSearchParams(); } };
function cmAddress(sides) {
  const chosen = CM_SIDES.filter(side => sides[side]).map(side => [side, sides[side]]);
  return '#' + new URLSearchParams(chosen).toString();
}
function cmRender() {
  const t = copy[language], params = cmParams(), sides = Object.fromEntries(CM_SIDES.map(side => [side, cmById.get(params.get(side) || '')])), show = (title, html, lead) => { $('cm-title').textContent = title; $('cm-lead').hidden = !lead; $('cm').innerHTML = html; };
  if (cmState === 'loading') return;
  if (cmState === 'failed') { show(t.cmTitle, `<p class="cm-gone">${esc(t.cmDown)}</p>`, false); return; }
  if (sides.old && sides.new) { const {title, html} = cmResult(sides.old, sides.new); show(title, html, false); return; }
  show(t.cmTitle, CM_SIDES.map(side => cmPicker(side, sides[side], !sides[side] && Boolean(params.get(side)))).join(''), true);
}
// A new address: a choice, a change, or Back.
function cmMoved() {
  cmRender();
  if (cmNext) $(cmNext).focus();
  cmNext = '';
}
function cmInput(event) {
  const side = event.target.dataset.side;
  if (!CM_SIDES.includes(side)) return;
  cmTyped[side] = event.target.value; cmAll[side] = false;
  $(`cm-${side}-found`).innerHTML = cmFound(side);
  const found = cmFind(cmTyped[side]);
  $(`cm-${side}-said`).textContent = !found ? '' : found.length ? copy[language].cmCount(found.length) : copy[language].cmNone;
}
function cmTap(event) {
  const button = event.target.closest('button');
  if (!button || !CM_SIDES.includes(button.dataset.side)) return;
  const {side, pick, change, all} = button.dataset, params = cmParams(), sides = {old: params.get('old'), new: params.get('new')};
  if (all) { cmAll[side] = true; $(`cm-${side}-found`).innerHTML = cmFound(side); $(`cm-${side}-q`).focus(); return; }
  sides[side] = change ? '' : pick;
  if (pick) cmTyped[side] = '';
  const other = CM_SIDES.find(x => !cmById.has(sides[x] || ''));
  cmNext = other ? `cm-${other}-q` : 'cm-title';
  location.hash = cmAddress(sides);
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'compare') {
  cmTyped.old = (cmParams().get('find') || '').slice(0, 100);
  start(cmRender);
  $('cm').addEventListener('input', cmInput);
  $('cm').addEventListener('click', cmTap);
  window.addEventListener('hashchange', cmMoved);
  Promise.all(['boxes.json', 'compare.json'].map(fetchJson).concat(loadSource().then(d => { try { renderChrome(d); } catch (_) {} return d; }))).then(([boxes, more, source]) => {
    ({rows: cmRows, pages: cmPages, date: cmDate} = cmLoad(boxes, more, source));
    cmById = new Map(cmRows.map(x => [cmId(x), x])); cmState = 'ready';
  }).catch(() => { cmState = 'failed'; }).then(cmRender);
  markReady();
}
