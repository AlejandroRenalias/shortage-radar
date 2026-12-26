// "Old box, new box" (compare.html): two medicine boxes side by side, and which of their rows differ in Fimea's register.
// The page never says that one box can replace the other, that two boxes are the same, or that the visitor can take one of them. What the register does not say is "not known".
// boxes.json and compare.json (scripts/compare_boxes.py) are one file each for every visitor, and the two boxes stand after # in the address, so no request tells which medicines somebody has.
const CM_ROWS = 10;
const [CM_CAN, CM_SWALLOW, CM_NOT, CM_NOT_LINE, CM_NOT_BOTH, CM_SOME_NOT] = [1, 2, 3, 4, 5, 6];   // the splitting of a row (scripts/compare_boxes.py); 0 is not known. "Not crushed" is said of CM_NOT only.
const CM_SIDES = ['old', 'new'];
let cmState = 'loading', cmRows = [], cmById = new Map(), cmPages = {}, cmForms = [], cmDate = '', cmNext = '';   // cmNext: the id of the element that gets the focus after the next change of the address
const cmTyped = {old: '', new: ''}, cmAll = {old: false, new: false};

// ---- The data: one entry for each row of boxes.json, with the facts of compare.json. A row that does not fit withholds all of it.
const cmId = x => [x.atc, x.name, x.strength, x.form[0]].join('|');
// The row of an address. Two Finnish spellings can be one form (`form_key` in scripts/substances.py), and the page of a medicine has the one of most of its packages: an address with
// the other one finds its row by the form, as `bxKey` in site/boxes.js does.
function cmFromId(id) {
  if (cmById.has(id)) return cmById.get(id);
  const at = id.lastIndexOf('|'), form = cmForms.find(f => at > 0 && f[0] && fold(f[0]) === fold(id.slice(at + 1)));
  return form && cmRows.find(x => formKey(x.form) === formKey(form) && [x.atc, x.name, x.strength].join('|') === id.slice(0, at));
}
function cmLoad(boxes, more, source) {
  if (!bxValid(boxes) || !fwObject(more) || more.v !== 1 || !sameBuild(boxes, more) || !sameBuild(boxes, source)) throw Error('compare.json');
  const rows = Object.entries(boxes.pages).flatMap(([atc, page]) => {
    if (more.pages[atc].length !== page[5].length) throw Error(atc);
    return page[5].map((r, i) => {
      const [split, medicine] = r[6], [names, place, unit] = more.pages[atc][i], substances = more.substances[names], signature = place < 0 ? null : more.strengths[place];
      if (![0, 1, 2, 3, 4, 5, 6].includes(split) || !Number.isInteger(medicine) || !Array.isArray(substances) || !substances.length || signature === undefined || typeof unit !== 'string') throw Error(atc);
      return {atc, name: r[0], strength: r[2], form: boxes.forms[r[1]], split, medicine, substances, place, signature, unit};
    });
  });
  const pages = {};
  for (const [atc, page] of Object.entries(boxes.pages)) pages[atc] = {fi: page[0], en: page[1], foreign: page[3], one: new Set(rows.filter(x => x.atc === atc).map(x => x.medicine)).size === 1};
  return {rows, pages, forms: boxes.forms, date: sourceDays(source.source_metadata).register};
}

// ---- What differs. Each part is 'same', 'unknown' (on both sides), 'half' (not known on one side), 'unsure' (both are known, and nothing tells if they differ), or a kind of difference.
const cmKind = x => formKind(x.form[0]);
const cmTablet = x => cmKind(x) === 'tablet';
// Not surely something else than a tablet: the form is not known, or it is a tablet that formKind has no kind for ("dispergoituvat tabletit annostelulaitteeseen").
const cmMaybe = x => !formKey(x.form) || cmKind(x) === 'other' && /tablet/i.test(x.form.join(' '));
const cmNever = x => [CM_NOT, CM_NOT_LINE, CM_NOT_BOTH].includes(x.split);
const cmSome = x => x.split === CM_SOME_NOT;   // some packages of the row must not be split, and the register does not say that of the others: not known, but it is said
const cmPlain = state => ['same', 'unknown', 'apart'].includes(state);   // no dark band
const cmHalf = (a, b) => !a && !b ? 'unknown' : !a || !b ? 'half' : '';
const cmNames = names => [...names].sort().join(' + ');
const cmTexts = x => x.substances.map(cmNames).join(' / ');
// The medicine is the one that the build found (scripts/compare_boxes.py). 'written': one medicine, but the register has another name for its substance: another
// salt or ester, or only another spelling. Nothing here tells which, so the words never say that it is one substance. 'some': the packages of a row have
// several names, and one of them is also a name of the other box, so it is not known if the names of the two boxes differ. 'number': one of the two has more substances in the register.
function cmIngredient(a, b) {
  if (a.medicine < 0 || b.medicine < 0) return a.medicine < 0 && b.medicine < 0 ? 'unknown' : 'half';
  const none = cmHalf(a.substances.every(x => x.length), b.substances.every(x => x.length));
  if (none) return none;
  if (a.substances.length === 1 && cmTexts(a) === cmTexts(b)) return 'same';
  if (a.medicine !== b.medicine) return 'different';
  const counts = x => [...new Set(x.substances.map(names => names.length))], [p, q] = [counts(a), counts(b)];
  return p.length === 1 && q.length === 1 && p[0] !== q[0] ? 'number' : a.substances.some(names => b.substances.some(other => cmNames(names) === cmNames(other))) ? 'some' : 'written';
}
const cmForm = (a, b) => cmHalf(formKey(a.form), formKey(b.form)) || (formKey(a.form) === formKey(b.form) ? 'same' : 'different');
// strengths_differ of scripts/research.py, in the browser: only two strengths that are written the same way are surely different, and not when both are one ratio (50 mg/5 ml, 100 mg/10 ml).
// The two amounts of a combination are no ratio: 20 mg / 10 mg is twice 10 mg / 5 mg. Two makers can write them in another order (20 / 75 and 75 / 20), which is not sure.
function cmSurely(a, b) {
  const [shape, x] = a.signature, [other, y] = b.signature, ratio = /^#([^#/+]*)\/#([^#/+]*)$/.exec(shape), several = [a, b].some(x => x.substances.some(names => names.length > 1));
  if (shape !== other) return false;
  if (several && a.name !== b.name && [...x].sort((p, q) => p - q).join() === [...y].sort((p, q) => p - q).join()) return false;
  if (!ratio || !x[1] || !y[1] || several && (!ratio[1].trim() || ratio[1].trim() === ratio[2].trim())) return true;
  return Math.abs(x[0] * y[1] - y[0] * x[1]) > 1e-9 * Math.abs(x[0] * y[1]);
}
// 'stronger' and 'weaker' only for one ingredient with one text in the register, in the same form, as one plain amount in the same unit of the register (`unit_of` in
// scripts/compare_boxes.py; '' is no plain amount): 5 mg of one salt can be 4 mg of another.
// Tablets and capsules only: the amount of a vial or a bag does not tell how strong the medicine is that is made of it.
function cmStrength(a, b, ingredient, form) {
  if (!['same', 'written', 'some'].includes(ingredient)) return 'apart';
  const none = cmHalf(a.signature, b.signature);
  if (none) return none;
  if (a.place === b.place) return 'same';
  if (!cmSurely(a, b)) return 'unsure';
  const plain = ingredient === 'same' && form === 'same' && ['tablet', 'capsule'].includes(cmKind(a)) && a.substances[0].length === 1 && a.unit && a.unit === b.unit;
  return !plain ? 'different' : b.signature[1][0] > a.signature[1][0] ? 'stronger' : 'weaker';
}
// Capsules have a value in the register too. For what is not a tablet only "must not be split or crushed" is said, and a row without a tablet or such a value is left out.
function cmSplit(a, b) {
  const speaks = x => cmTablet(x) || cmNever(x) || cmSome(x), known = x => speaks(x) && x.split && !cmSome(x);
  if (!speaks(a) && !speaks(b)) return '';
  // A tablet with no "must not" beside what is not a tablet: the form is the difference, and there is no splitting to compare.
  const free = x => cmTablet(x) && (x.split === CM_CAN || x.split === CM_SWALLOW), other = x => !cmTablet(x) && !cmMaybe(x) && !cmNever(x);
  if (free(a) && other(b) && !cmSome(b) || other(a) && b.split === CM_CAN && cmTablet(b)) return 'apart';
  if (known(a) && known(b)) return a.split === b.split ? 'same' : 'different';
  return (speaks(a) ? a.split : 0) === (speaks(b) ? b.split : 0) ? 'unknown' : 'half';
}
// The register says of some packages of the new box that they must not be split: the visitor can hold one of them.
const cmSomeNew = b => copy[language][cmTablet(b) ? 'cmSomeNewTablet' : 'cmSomeNewOther'];
function cmCompare(a, b) {
  const ingredient = cmIngredient(a, b), form = cmForm(a, b), strength = cmStrength(a, b, ingredient, form), split = cmSplit(a, b);
  return {ingredient, strength, form, split};
}
// The differences in words, each with its row, the most important first: ingredient, strength, form, splitting, and after them what is not known. The first is the heading.
// Every dark band has its words here (a test goes through all pairs of the built data).
function cmSays(a, b, c) {
  const t = copy[language], says = [], later = [], kind = cmKind(a);
  const say = (row, text, unknown = false) => { if (text) (unknown ? later : says).push({row, text, unknown}); };
  const add = (row, words) => say(row, words[c[row]], ['half', 'unsure'].includes(c[row]));
  if (c.ingredient === 'half') say('ingredient', t.cmIngredientHalf);
  else add('ingredient', {different: t.cmIngredientDiffers, number: t.cmIngredientNumber});
  add('strength', {stronger: t['cmStronger_' + kind], weaker: t['cmWeaker_' + kind], different: ['written', 'some'].includes(c.ingredient) ? t.cmStrengthWritten : t.cmStrengthDiffers, unsure: t.cmStrengthHalf, half: t.cmStrengthHalf});
  add('form', {different: t.cmFormDiffers, half: t.cmFormHalf});
  if (c.split === 'different' || c.split === 'half') {
    if (cmNever(b)) say('split', !cmTablet(b) ? t.cmDoNotCrush : b.split === CM_NOT && cmNever(a) ? t.cmDoNotCrushTablet : t.cmDoNotSplit);
    else if (cmSome(b)) say('split', cmSomeNew(b), true);
    else if (!cmTablet(b)) say('split', t.cmSplitHalfOther, true);
    else if (!b.split) say('split', t.cmSplitHalfNew, true);
    else if (b.split === CM_SWALLOW) say('split', t.cmSwallowNew);
    else say('split', c.split === 'different' ? t.cmSplitDiffers : t.cmSplitHalfOld, c.split === 'half');
  }
  // Two names of the ingredient are surely two names: behind another sure difference they need no words here (cmWritten has them), and before what is not known they are the heading.
  if (c.ingredient === 'written' && !says.length) say('ingredient', t.cmWrittenTitle);
  if (c.ingredient === 'some') say('ingredient', t.cmIngredientHalf, true);
  return [...says, ...later];
}

// ---- The two boxes
const cmPill = split => split === CM_CAN || split >= CM_NOT && split !== CM_SOME_NOT ? `<svg class="cm-pill" viewBox="0 0 40 40" width="40" height="40" aria-hidden="true" focusable="false"><circle cx="20" cy="20" r="18"/>${split === CM_CAN ? '<path d="M20 2v36" stroke-dasharray="4 4"/>' : ''}</svg>` : '';
const cmText = s => esc(language === 'fi' ? hyphenated(s) : s);
// The register names substances in English only, with their salts. The Finnish page has them too, in the order of the amounts of the strength. The Finnish name of the medicine stands before one
// substance, but not before several: "metformiini ja linagliptiini" is a class in the order of the alphabet, and 2.5 mg / 850 mg is of linagliptin and metformin.
function cmIngredientHtml(x, full) {
  const page = cmPages[x.atc], names = x.substances.filter(list => list.length).map(list => list.join(' + ')).join(' / ');
  if (!names) return esc(copy[language].cmUnknown);
  if (language !== 'fi') return esc(names);
  const own = `<span lang="en">${esc(names)}</span>`;
  return !full && page.one && page.foreign !== 2 && x.substances.every(list => list.length < 2) ? `${cmText(bxCap(page.fi))} <small>${own}</small>` : own;
}
function cmSplitHtml(x, differs) {
  const t = copy[language], small = more => more ? ` <small>${esc(more)}</small>` : '';
  if (!cmTablet(x)) return esc(!cmNever(x) ? cmMaybe(x) ? t.cmUnknown : t.cmNoTablet : x.split === CM_NOT ? t.cmNotCrush : t.cmNot) + small(cmSome(x) && t.cmSomeNot);
  return (differs ? cmPill(x.split) : '') + esc([t.cmUnknown, t.cmCan, t.cmSwallow, t.cmNot, t.cmNot, t.cmNot, t.cmUnknown][x.split]) + small({[CM_NOT]: t.cmNorCrush, [CM_NOT_LINE]: t.cmDespiteLine, [CM_SOME_NOT]: t.cmSomeNot}[x.split]);
}
function cmRow(key, label, state, cells, band = !cmPlain(state)) {
  const t = copy[language], said = state === 'written' ? t.cmWrittenRow : !band ? '' : ['half', 'unsure', 'some'].includes(state) ? t.cmHalf : t.cmDiffers;
  return `<div role="row" class="cm-row${band ? ' cm-band' : ''}" data-row="${key}"><span class="sr-only" role="rowheader">${esc(label)}${said ? `, ${esc(said)}` : ''}</span>${cells.map(cell => `<div role="cell"><small class="cm-what" aria-hidden="true">${esc(label)}</small>${cell}</div>`).join('')}</div>`;
}
function cmTable(a, b, c, says) {
  const t = copy[language], first = says.length ? says[0].row : '', both = [a, b], unknown = esc(t.cmUnknown);
  // Two medicines with one Finnish name are told apart by the register's words.
  const full = ['written', 'some', 'number'].includes(c.ingredient) || c.ingredient !== 'same' && cmPages[a.atc].fi === cmPages[b.atc].fi;
  const head = `<div role="row" class="cm-row cm-names"><span class="sr-only" role="columnheader">${esc(t.cmWhat)}</span>${both.map((x, i) => `<div role="columnheader"><small>${esc(i ? t.cmNew : t.cmOld)}</small> <b>${nameHtml(x.name)}</b></div>`).join('')}</div>`;
  const rows = {strength: cmRow('strength', t.cmStrength, c.strength, both.map(x => x.strength ? nameHtml(strengthText(x)) : unknown)),
    form: c.form === 'same' ? '' : cmRow('form', t.cmForm, c.form, both.map(x => formKey(x.form) ? formHtml(x.form) : unknown)),
    split: c.split ? cmRow('split', t.cmSplit, c.split, both.map(x => cmSplitHtml(x, !cmPlain(c.split)))) : ''};
  const ingredient = band => cmRow('ingredient', t.cmIngredient, c.ingredient, both.map(x => cmIngredientHtml(x, full)), band);
  // One medicine with two names of its substance: the names are not what the visitor has to act on, and a dark band at the top looks like another medicine. So they stand last and plain,
  // and the first dark band is the row of the heading. When nothing else surely differs, the names are the heading and the first band. When it is not known if the names differ,
  // their row stands last too, on a dark band.
  const last = ['written', 'some'].includes(c.ingredient) && first !== 'ingredient', keys = ['strength', 'form', 'split'];
  // In every table a row that is not known to differ goes under the last row that surely does.
  const isUnknown = key => says.some(x => x.row === key && x.unknown), sure = Math.max(...keys.map((key, i) => says.some(x => x.row === key && !x.unknown) ? i : -1)), above = keys.slice(0, sure + 1);
  const body = [...above.filter(key => !isUnknown(key)), ...above.filter(isUnknown), ...keys.slice(sure + 1)].map(key => rows[key]).join('');
  return `<div class="cm-boxes" role="table" aria-labelledby="cm-title">${head}${last ? body + ingredient(c.ingredient === 'some') : ingredient() + body}</div>`;
}
function cmResult(a, b) {
  const t = copy[language], c = cmCompare(a, b), says = cmSays(a, b, c), first = says.length ? says[0].row : '', note = text => `<p>${esc(text)}</p>`;
  const notes = [...(cmSome(b) && !says.some(x => x.row === 'split') ? [cmSomeNew(b) + '.'] : []), ...says.slice(1).map(x => x.text + '.'), ...(c.strength === 'apart' ? [t.cmApart] : []), ...(says.length ? [] : [t.cmNoDiff]),
    ...(!says.length && Object.values(c).includes('unknown') ? [t.cmSomeUnknown] : []), ...(cmId(a) === cmId(b) ? [t.cmTwice] : [])];
  return {title: first ? says[0].text : t.cmAskTitle, html: `<div class="cm-notes">${notes.map(note).join('')}</div>${cmTable(a, b, c, says)}${c.ingredient === 'written' ? note(t.cmWritten) : ''}`
    + `<p class="cm-ask"><b>${esc(t.cmAskFirst)}</b> <span>${esc(t.cmSafety)}</span></p><p class="cm-source">${esc(t.cmSource(cmDate ? dateText(cmDate) : t.dateUnknown))}</p>`
    + `<p class="cm-acts">${CM_SIDES.map(side => `<button type="button" class="btn-quiet" data-side="${side}" data-change="1">${esc(side === 'old' ? t.cmChangeOld : t.cmChangeNew)}</button>`).join('')}</p>`};
}

// ---- Choosing a box: a name, then one row with its strength and form. Nothing is chosen by the page itself, also when there is only one.
// {found, part}; null when the text has no name yet: a strength alone names no box. When nothing fits the whole text ("Lipitor 15 mg", "Lipitor tabletti"),
// the boxes of its first words are found, and `part` has those words, because the page says that the rest was not found.
function cmFind(text) {
  const parsed = parseLabel(text.slice(0, 200)), typed = parsed.words.join(' ');
  if (!typed || /^\d[\d\s.,]*\p{L}{0,6}$/u.test(typed)) return null;
  const rank = x => nameStarts(x.name, typed) ? 0 : fold(x.name).startsWith(typed) ? 1 : 2;
  const match = label => cmRows.filter(x => labelMatches({name: x.name, strength: x.strength, substances: cmPages[x.atc].en, substance_fi: cmPages[x.atc].fi}, label));
  let rows = match(parsed), part = '';
  const tokens = text.trim().split(/\s+/).slice(0, 8);
  for (let k = tokens.length - 1; !rows.length && k > 0; k--) {
    part = tokens.slice(0, k).join(' ');
    if (part.length < 3) break;
    rows = match(parseLabel(part));
  }
  const found = rows.map(x => [rank(x), x])
    .sort(([i, x], [j, y]) => i - j || x.name.localeCompare(y.name, 'fi') || ((x.signature || [0, [0]])[1][0] || 0) - ((y.signature || [0, [0]])[1][0] || 0) || x.strength.localeCompare(y.strength) || x.form[0].localeCompare(y.form[0])).map(([, x]) => x);
  return {found, part: found.length ? part : ''};
}
const cmWhat = x => `<b>${nameHtml(x.name)}</b> <span>${esc(x.strength ? strengthText(x) : copy[language].cmNoStrength)}</span> <small>${formHtml(x.form)}</small>`;
function cmFound(side) {
  const t = copy[language], answer = cmFind(cmTyped[side]);
  if (!answer) return '';
  const {found, part} = answer;
  const first = cmAll[side] || found.length <= CM_ROWS + 1 ? found.length : CM_ROWS;
  if (!found.length) return `<p class="cm-none">${esc(t.cmNone)}</p>`;
  return `${part ? `<p class="cm-none">${esc(t.cmPartly(part))}</p>` : ''}<ul class="cm-list">${found.slice(0, first).map(x => `<li><button type="button" data-side="${side}" data-pick="${esc(cmId(x))}">${cmWhat(x)}</button></li>`).join('')}</ul>${first < found.length ? `<button type="button" class="btn-quiet" data-side="${side}" data-all="1">${esc(t.rsShowAll(numberText(found.length)))}</button>` : ''}`;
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
  const t = copy[language], params = cmParams(), sides = Object.fromEntries(CM_SIDES.map(side => [side, cmFromId(params.get(side) || '')])), show = (title, html, lead) => { $('cm-title').textContent = title; $('cm-lead').hidden = !lead; $('cm').innerHTML = html; };
  document.title = t.title_compare;
  if (cmState === 'loading') return;
  if (cmState === 'failed') { show(t.cmTitle, `<p class="cm-gone">${esc(t.cmDown)}</p>`, false); return; }
  if (sides.old && sides.new) { const {title, html} = cmResult(sides.old, sides.new); show(title, html, false); document.title = `${title}: ${sides.old.name}, ${sides.new.name} | ${t.brand}`; return; }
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
  const answer = cmFind(cmTyped[side]), t = copy[language];
  $(`cm-${side}-said`).textContent = !answer ? '' : !answer.found.length ? t.cmNone : [answer.part && t.cmPartly(answer.part), t.cmCount(answer.found.length)].filter(Boolean).join(' ');
}
function cmTap(event) {
  const button = event.target.closest('button');
  if (!button || !CM_SIDES.includes(button.dataset.side)) return;
  const {side, pick, change, all} = button.dataset, params = cmParams(), sides = {old: params.get('old'), new: params.get('new')};
  if (all) { cmAll[side] = true; $(`cm-${side}-found`).innerHTML = cmFound(side); $(`cm-${side}-q`).focus(); return; }
  sides[side] = change ? '' : pick;
  if (pick) cmTyped[side] = '';
  const other = CM_SIDES.find(x => !cmFromId(sides[x] || ''));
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
    ({rows: cmRows, pages: cmPages, forms: cmForms, date: cmDate} = cmLoad(boxes, more, source));
    cmById = new Map(cmRows.map(x => [cmId(x), x])); cmState = 'ready';
  }).catch(() => { cmState = 'failed'; }).then(cmRender);
  markReady();
}
