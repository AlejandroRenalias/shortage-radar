// Home for everyone: one question, one field to add a medicine, and a box for each medicine that was added (site/boxes.js).
// A typed name is answered with its box, before it is added. What has no box keeps a card or a row: a package number, an animal medicine, a name that is not on the market.
// A card has one of these states: Fimea lists a shortage, not on Fimea's list now, the name is not in the register, or (for a typing mistake) "Did you mean" with names only.
// "Not on Fimea's list now" covers a package that left the list and a name that the register has but that was never on the list (names.json, built from the register).
// The page says nothing about stock, other packages or what to do with a medicine; each card ends with one next step.
const SHOWN = 5, SHOWN_BOXES = 6;
let currentBuild = null, pastBuild = null;   // the two lists a search combines, for their build times
let currentRows = null, pastRows = null, summary = null, registerNames = null, snapshotDate = '', query = '', shown = SHOWN, typing;

const byName = (a, b) => (a.name || '').localeCompare(b.name || '', language) || (a.strength || '').localeCompare(b.strength || '', language, {numeric: true}) || (a.NordicArticleNumber || '').localeCompare(b.NordicArticleNumber || '');
// The newest ended notice of each package (one card for a package, whatever its history), for packages that are not on the list now.
function latestPast(rows, listed) {
  const latest = new Map();
  for (const e of rows) {
    const vnr = packageNumber(e);
    if (listed.has(vnr)) continue;
    const old = latest.get(vnr);
    if (!old || (e.removed_on || '') > (old.removed_on || '')) latest.set(vnr, e);
  }
  return [...latest.values()];
}
// The names of the register that no card of the lists already carries, as entries for the same search: trade names first, then active substances.
// A trade name is "Name|strength|strength" in the index; its entry has the name and its strengths. A substance is shown only when nothing else was found,
// because a substance that has packages on or near the list must not read as "not on the list".
const registerEntryCache = new WeakMap();
// The ATC code of the page that a name of the index opens (substance.html), '' without one.
const pageOf = (names, key, i) => ((names.codes || [])[(names[key] || [])[i]]) || '';
// The first letters of the words of a name: the entries of the index are grouped by them, so a search looks at the names that can start with the typed word and not at all of them.
function wordStarts(name) {
  const hay = fold(name), starts = new Set();
  for (let i = 0; i < hay.length; i++) if (i === 0 || !/[\p{L}\p{N}]/u.test(hay[i - 1])) starts.add(hay[i]);
  return starts;
}
function groupByStart(list) {
  const groups = new Map();
  for (const e of list) for (const c of wordStarts(e.name)) { if (!groups.has(c)) groups.set(c, []); groups.get(c).push(e); }
  return {all: list, groups};
}
function registerEntries(names) {
  let entries = registerEntryCache.get(names);
  if (entries) return entries;
  const animals = new Set(names.animals || []), leaving = names.leaving || {}, old = names.names_old || {};
  // {date: rows} of the names with no package on the market, as {row: date}.
  const leftOf = byDate => new Map(Object.entries(byDate || {}).flatMap(([date, rows]) => rows.map(i => [i, date]))), left = leftOf(names.names_left), substancesLeft = leftOf(names.substances_left);
  registerEntryCache.set(names, entries = {
    trade: groupByStart((names.names || []).map((row, i) => { const [name, ...strengths] = row.split('|'), places = old[i] || []; return {name, strengths, now: places.length ? {name, strengths: strengths.filter((_, place) => !places.includes(place))} : null, atc: pageOf(names, 'name_pages', i), animal: animals.has(i), leaves: leaving[i] || left.get(i) || '', left: left.has(i)}; })),
    substances: groupByStart((names.substances || []).map((name, i) => ({name, strengths: [], atc: pageOf(names, 'substance_pages', i), leaves: substancesLeft.get(i) || '', left: substancesLeft.has(i)})))
  });
  return entries;
}
// The entries of a group that can match the typed label: a name matches only if the first typed word (or one of its aliases) starts one of its words.
function candidates(group, parsed) {
  const found = new Set();
  for (const part of parsed.parts) {
    if (!part.words.length) continue;
    for (const term of termsFor(part.words[0])) for (const e of group.groups.get(term[0]) || []) found.add(e);
  }
  return [...found];
}
// The active substance whose name is the whole typed text, also in a Finnish case form ("varfariinia"), when it has a page: {name, atc}, else null.
function typedSubstance(text, names) {
  const q = fold(String(text || '').trim()).replace(/\s+/g, ' ');
  if (q.length < 3 || !names) return null;
  const same = name => name === q || (name.endsWith('i') && q.startsWith(name.slice(0, -1)) && FI_ENDINGS.includes(q.slice(name.length - 1)));
  return candidates(registerEntries(names).substances, {parts: [{words: q.split(' ')}]}).find(e => e.atc && same(fold(e.name))) || null;
}
// The six digits of a typed package number, also as a box or a page writes it ("37 13 05", "Vnr 371305"), else ''.
const typedNumber = numberTyped;
const SUGGESTED = 5;
// The label of a near entry: its name, with the typed strength when the entry has it.
const labelOf = (e, parsed) => parsed.strength && matchedStrength(e, parsed.strength) ? `${e.name} ${strengthText({strength: matchedStrength(e, parsed.strength)})}`.trim() : e.name;
// "Did you mean" labels for a typed label that is not an exact label, the nearest first. Only labels are offered, never a card: a typing mistake is never answered
// with a statement about a shortage or about the list. A typed strength that no near entry has is dropped from the comparison.
function suggestionsFor(parsed, rows, entries) {
  const all = [...rows, ...entries], out = new Map();
  const add = label => { if (!out.has(fold(label))) out.set(fold(label), label); };
  // The name is in the register but not with this strength ("Panadol 999 mg"): offer the strengths it has.
  if (parsed.strength) {
    const labels = [];
    for (const e of all.filter(e => labelMatches(e, {words: parsed.words, strength: ''}))) for (const strength of e.strengths && e.strengths.length ? e.strengths : [e.strength]) if (strength) labels.push([(e.substances || '').split(', ').length, `${e.name} ${strengthText({strength})}`.trim()]);
    // A package with only the typed substance comes before one that combines it with others.
    labels.sort((x, y) => x[0] - y[0] || x[1].localeCompare(y[1], language, {numeric: true})).forEach(x => add(x[1]));
  }
  // A name that is on or was on the shortage list ranks before a register name that is as near, so a mistyped name never hides a package that is short.
  const near = p => all.map(e => [fuzzyScore(e, p), e]).filter(([score]) => score !== null).map(([score, e]) => [score - (e.NordicArticleNumber ? 0.1 : 0), e]).sort((x, y) => x[0] - y[0] || x[1].name.localeCompare(y[1].name, language));
  let found = near(parsed);
  if (!found.length && parsed.strength && !out.size) found = near({words: parsed.words, strength: ''});
  for (const [, e] of found) add(labelOf(e, parsed));
  return [...out.values()].slice(0, SUGGESTED);
}
// Near names for a text with more in it than a name and a strength. A word after the strength ("burana 400 mg tabletti") is left out first, because the rest is a label the
// register has. When nothing is near the whole text, a number written on to the name gets its space ("burana600"), and then the longest run of the typed words that is the
// beginning of a name is used ("ventoline inhalaatiosumute", "lasten burana"). The name must begin with the run: "orion" is a word of many names and says nothing about one.
const MOST_WORDS = 8;
function suggestionsForText(text, rows, entries) {
  const tokens = text.split(/\s+/).slice(0, MOST_WORDS);
  const exact = (list, fits = () => true) => {
    const parsed = parseLabel(list.join(' ')), labels = new Map(), typed = parsed.words.join(' ');
    const found = [...rows, ...candidates(entries.trade, parsed), ...candidates(entries.substances, parsed)].filter(e => labelMatches(e, parsed) && fits(e));
    // The name exactly as typed comes first, then packages with one active substance, then the others.
    const rank = e => fold(e.name) === typed ? 0 : fold(e.name).startsWith(typed) ? 1 : 1 + (e.substances || '').split(', ').length;
    for (const e of found.map(e => [rank(e), e]).sort((x, y) => x[0] - y[0]).map(x => x[1])) { const label = labelOf(e, parsed); if (!labels.has(fold(label))) labels.set(fold(label), label); }
    return [...labels.values()].slice(0, SUGGESTED);
  };
  const at = tokens.findIndex((t, i) => i > 0 && /^\d/.test(t));
  for (let k = tokens.length - 1; at > 0 && k > at; k--) { const labels = exact(tokens.slice(0, k)); if (labels.length) return labels; }
  const near = suggestionsFor(parseLabel(text), rows, [...entries.trade.all, ...entries.substances.all]);
  if (near.length) return near;
  const spaced = tokens.flatMap(t => t.replace(/^(\D*\p{L}{3})(\d)/u, '$1 $2').split(' '));
  if (spaced.length > tokens.length) {
    const labels = exact(spaced);
    return labels.length ? labels : suggestionsForText(spaced.join(' '), rows, entries);
  }
  // Does the name, or one of its substances, begin with the word? Up to two letters may be missing at the end of a longer word ("ventolin").
  const begins = word => {
    // A short word stands only for itself: "for" begins "formoteroli", and "medicine for snoring" offered the medicines for asthma.
    const short = fold(word), terms = (short.length < 5 ? [short] : termsFor(short)).filter(term => term.length >= 3);
    return e => [e.name, ...(e.substances || '').split(', '), ...(e.substance_fi || '').split(' ')].map(fold).some(field => terms.some(term =>
      (field.startsWith(term) && field.slice(term.length).match(/^[\p{L}\p{N}]*/u)[0].length <= (term.length >= 5 ? 2 : 0))
      || (field.endsWith('i') && term.startsWith(field.slice(0, -1)) && FI_ENDINGS.includes(term.slice(field.length - 1)))));
  };
  for (let size = tokens.length - 1; size > 0; size--) {
    const runs = [];
    for (let from = 0; from + size <= tokens.length; from++) if (!/^\d/.test(tokens[from])) runs.push(exact(tokens.slice(from, from + size), begins(tokens[from])));
    // Two runs of the same length take turns, so neither hides the other.
    const labels = Array.from({length: SUGGESTED}, (_, i) => runs.map(run => run[i])).flat().filter(Boolean);
    if (labels.length) return [...new Set(labels)].slice(0, SUGGESTED);
  }
  return [];
}
// What to show for a typed name: the packages on the list now, then the packages that left it, then the register names that were never on the list.
// A typed label is exact when each word starts a word of a name or substance and the strength, if typed, is one the entry has (strengthMatches in lib.js).
// When it is not (a typing mistake, a word from the middle of another name, a strength that does not exist), the answer is "Did you mean" with near names, and no statement about the typed text.
// A typed package number (VNR) with no card gets its own answer; `pastFailed` (removed.json did not load) makes it "could not check".
// Without `near` no near names are looked for.
// `names` is the name index ({names, substances}); without it (it could not load) a name that is not on the lists is neither "not on the list" nor "not in the register": the card says it could not be checked.
// Of several names of one substance page ("Aclidinium", "Aclidinium bromide") the typed one, else the shortest. A name without a page stays.
function onePerPage(found, q) {
  const best = new Map(), rank = x => fold(x.e.name) === fold(q) ? 0 : x.e.name.length;
  for (const x of found) if (x.e.atc && !(rank(best.get(x.e.atc) || x) < rank(x))) best.set(x.e.atc, x);
  return found.filter(x => !x.e.atc || best.get(x.e.atc) === x);
}
function answerFor(text, now, past, names, pastFailed = false, near = true) {
  const q = String(text || '').trim();
  if (!q) return [];
  const parsed = parseLabel(q), listed = new Set(now.map(packageNumber)), ended = latestPast(past, listed), named = typedSubstance(q, names);
  // Cards come only from an exact label (see above), or from a typed package number (VNR). A word from the middle of a name ("asmin" in "Yasmin") or a typing mistake gets no card.
  // The name of a substance also finds the listed packages of its page, so that it never reads as "not on the list" beside them.
  const number = typedNumber(q), vnr = Boolean(number), exact = vnr ? e => packageMatches(e, number) : e => labelMatches(e, parsed) || Boolean(named && !e.removed_on && e.atc === named.atc);
  // Medicines for people come before those for animals.
  const order = (x, y) => isVet(x) - isVet(y) || byName(x, y), a = onePerVnr(now, packageNumber).filter(exact).sort(order), b = ended.filter(exact).sort(order);
  // A conflicting register label can withhold an absence claim, but cannot identify a notice by name.
  if (!vnr && now.some(e => e.unresolved_search?.some(label => labelMatches(label, parsed)) && !exact(e))) {
    return [{state: 'nameuncertain'}, ...a.map(e => ({state: 'shortage', e}))];
  }
  const taken = new Set([...a, ...b].map(e => fold(e.name)));
  const entries = names ? registerEntries(names) : {trade: {all: [], groups: new Map()}, substances: {all: [], groups: new Map()}};
  // A strength that no package of the name has now in these words (`names_old`) is never "not on the list": a package of today can have it in other words ("100 U", "100 Allergan-yksikköä"), and the register
  // does not tell. Such a name says only that, with the listed packages of the name behind it. A typed strength that a package of today has too is not old.
  const match = e => { const now = e.now && labelMatch(e.now, parsed), m = now || labelMatch(e, parsed); return {e, m, old: Boolean(e.now && !now && m && m.strength)}; };
  const shown = new Set(a.map(e => fold(e.name)));
  const matched = candidates(entries.trade, parsed).map(match).filter(x => x.m).sort((x, y) => x.e.animal - y.e.animal || x.e.name.localeCompare(y.e.name, language));
  // A longer name can have the strength now ("Wegovy 1 mg", Wegovy FlexTouch): that is the answer, when both names are of one medicine. Aspirin and Aspirin Cardio are not.
  const today = [...a, ...matched.filter(x => !x.old && x.e.atc && !x.e.left).map(x => x.e)], trade = matched.filter(x => x.old ? !shown.has(fold(x.e.name)) && !today.some(e => e.atc === x.e.atc && nameStarts(e.name, x.e.name)) : !taken.has(fold(x.e.name)));
  // A substance is shown only when nothing else matched the label exactly.
  const substances = a.length || b.length || trade.length ? [] : onePerPage(candidates(entries.substances, parsed).map(match).filter(x => x.m), q);
  // A page with listed packages: the row of the substance does not say "not on the list", it sends to the page.
  const listedPages = new Set(now.map(e => e.atc)), see = new Set(substances.filter(x => x.e.atc && listedPages.has(x.e.atc)).map(x => x.e));
  const registered = [...trade, ...substances].map(({e, m, old}) => ({state: old ? 'oldstrength' : 'registered', e: {name: m.strength ? `${e.name} ${strengthText({strength: m.strength})}`.trim() : e.name, base: e.name, matched: m.strength, atc: e.atc, animal: e.animal, leaves: e.leaves, left: e.left, trade: trade.length > 0, see: see.has(e)}}));
  const oldNames = new Set(registered.filter(item => item.state === 'oldstrength').map(item => fold(item.e.base)));
  // An earlier package of the list with the strength, and with a date of leaving the market by the register, says more than the sentence about the way of writing.
  const before = b.map(e => ({state: 'notlisted', e, old: oldNames.has(fold(e.name))})), dated = new Set(before.filter(item => item.old && leftMarket(item.e)).map(({e}) => fold(e.name)));
  // `other`: a listed package of the name, with another strength than the typed one.
  const siblings = oldNames.size ? onePerVnr(now, packageNumber).filter(e => oldNames.has(fold(e.name)) && !a.includes(e)).sort(order) : [];
  // It leads the answer for the name just as typed. For a name that only begins so, it stands last, after everything that has the typed strength, with the listed packages of the name after it.
  const old = registered.filter(item => item.state === 'oldstrength' && !dated.has(fold(item.e.base))), leads = ({e}) => !a.length || parsed.parts.some(part => part.words.join(' ') === fold(e.base));
  const later = new Set(old.filter(item => !leads(item)).map(item => fold(item.e.base))), late = ({e}) => later.has(fold(e.base || e.name)), others = siblings.map(e => ({state: 'shortage', e, other: true}));
  const items = [...old.filter(leads), ...a.map(e => ({state: 'shortage', e})), ...others.filter(item => !late(item)), ...before, ...registered.filter(item => item.state === 'registered'), ...[...old, ...others].filter(late).map(item => ({...item, after: true}))];
  // A package number is looked up in the list and the earlier lists. The name index has no numbers: on a miss the page asks the file of the package (numberRow).
  if (!items.length && vnr) return [{state: pastFailed ? 'vnrunchecked' : 'vnrnotfound'}];
  if (!items.length && near) {
    const labels = suggestionsForText(q, [...now, ...ended], entries);
    if (labels.length) items.push({state: 'suggest', labels});
  }
  return items.length ? items : [{state: names ? 'notfound' : 'unchecked'}];
}
const stateLine = text => `<p class="pt-state">${esc(text)}</p>`;
// `e.own`: the form of a package that is on no list, from its own file. The name and the form have ids, for the names of the card and its link.
function packageHead(e, id) {
  const t = copy[language], pack = packText(e);
  return `<h2 class="pt-name" id="${id}">${esc(nameWithStrength(e) || t.unavailable)}</h2>` + (pack ? `<p class="pt-pack">${esc(pack)}</p>` : '') + `<p class="pt-form" id="${id}-form">${formLine(e.own || noticeForm(e), e.vnr || e.NordicArticleNumber)}</p>`;
}
// The source line of every card carries the data date of the list, not the date of the visit.
const sourceLine = () => `<p class="pt-source">${esc(copy[language].ptSource(dateText(snapshotDate)))}</p>`;
// The medicine page of a package, for an entry that has a package number.
const medicineHref = e => /^\d{6}$/.test(e.NordicArticleNumber || '') ? `medicine.html?vnr=${e.NordicArticleNumber}` : '';
const substanceHref = (atc, vnr = '') => `substance.html?atc=${encodeURIComponent(atc)}${/^\d{6}$/.test(vnr) ? `&vnr=${vnr}` : ''}`;
const NOT_LISTED = ['notlisted', 'registered'];
// The page with every package of the medicine that all the cards are of; '' when they are of several, so that a link never opens another medicine than the cards show.
function pageFor(items, names) {
  const codes = new Set(items.filter(item => item.e).map(item => item.e.atc || '')), [code] = codes;
  return codes.size === 1 && names && Array.isArray(names.codes) && names.codes.includes(code) ? substanceHref(code, items.find(item => item.e).e.NordicArticleNumber) : '';
}
// The row of a package number that is on no list, from the file of the package (p/NN.json): its name, its status and the page of its medicine.
function numberRow(vnr, pack) {
  return {state: 'registered', e: {name: nameWithStrength(pack), pack_label: pack.label, atc: pack.atc, vnr, leaves: pack.leaves || '', left: pack.gone, own: {form: pack.form, twin: pack.twin}}};
}
// The date on which a name or a package that is not on the list leaves the market, by the register, or ''.
const leavingText = e => !leftMarket(e) && parsedDate(e.leaves) ? copy[language].sbEnds(dateText(e.leaves)) : '';
// Whether the register has no package on the market under the name, or not this package. "Not on Fimea's list now" would read as good news for it, so its row says this instead.
const leftMarket = e => Boolean(e.left || e.left_market) && !e.see;
function leftText(e) {
  const t = copy[language], day = e.left_market || e.leaves;
  return parsedDate(day) ? t.ptLeftMarket(dateText(day)) : t.ptNotOnMarket;
}
// One name of the "not on the list" answer: its own status, and for a package that left the list its own date. A package number makes the row a link.
function notListedRow(item, i, ask = false) {
  const t = copy[language], e = item.e, id = `pt-card-${i}`, past = item.state === 'notlisted', href = past ? medicineHref(e) : e.atc ? substanceHref(e.atc, e.vnr) : '';
  const body = `<div class="pt-row-body">${past || e.vnr ? packageHead(e, id) : `<h2 class="pt-name" id="${id}">${esc(e.name)}</h2>`}${leftMarket(e) ? `<p class="pt-tag pt-left">${esc(leftText(e))}</p>` : `<p class="pt-tag">${esc(e.see ? t.ptSeePage : t.ptNotListed)}</p>`}`
    + (leavingText(e) ? `<p class="pt-tag pt-leaves">${esc(leavingText(e))}</p>` : '')
    + (past ? `<p class="pt-earlier">${esc(t.ptEarlier(dateText(e.last_seen)))}</p>${endDateText(e) ? `<p class="pt-earlier">${esc(endDateText(e))}</p>` : ''}` : '')
    + (ask ? `<p class="pt-ask-left">${esc(t.sbEndedAsk)}</p>` : '') + '</div>';
  return `<li class="pt-row">${href ? `<a class="pt-row-link" href="${href}">${body}</a>` : body}</li>`;
}
// Names that are not on the list now: the sentences they share once, above a compact list. What to do when a medicine has left the market is under its row, or once above when several have.
function notListedMarkup(items, first = 0) {
  const t = copy[language], isAnimal = item => item.e.animal || isVet(item.e), animal = items.some(isAnimal), left = items.filter(item => leftMarket(item.e) && !isAnimal(item));
  const shared = [t.ptNotListedNote, items.some(item => item.state === 'notlisted') ? t.pastNote : '', animal ? t.ptAnimalNote : '', left.length > 1 ? t.ptLeftAsk : ''].filter(Boolean).join(' ');
  const leftList = items.some(item => item.state === 'notlisted') ? `<p class="pt-once">${esc(t.mdLeftNote)}</p>` : '';
  return `<section class="pt-card pt-notlisted"><p class="pt-once">${esc(shared)}</p>${leftList}<ul class="pt-rows">${items.map((item, i) => notListedRow(item, first + i, left.length === 1 && item === left[0])).join('')}</ul></section>`;
}
// Names with a strength that no package has now in these words. It says neither that the strength is gone nor that it is one of today: the packages of the name stand beside it.
function oldStrengthMarkup(items, first = 0) {
  const t = copy[language], row = ({e}, i) => {
    const body = `<div class="pt-row-body"><h2 class="pt-name" id="pt-card-${first + i}">${esc(e.name)}</h2><p class="pt-tag">${esc(t.ptOldStrength(e.base))}</p></div>`;
    return `<li class="pt-row">${e.atc ? `<a class="pt-row-link" href="${substanceHref(e.atc)}">${body}</a>` : body}</li>`;
  };
  return `<section class="pt-card pt-notlisted"><ul class="pt-rows">${items.map(row).join('')}</ul><p class="pt-once">${esc(t.ptOldStrengthNote)}</p></section>`;
}
// "Did you mean" with the names and the groups: a word that begins as typed comes before near names, and a mistyped word after them. Three near names always stay.
function suggestedLabels(names, near) {
  const titles = near.groups.map(groupTitle), kept = names.slice(0, Math.max(3, SUGGESTED - titles.length));
  return near.begins ? [...titles, ...kept] : [...kept, ...titles];
}
const choiceMarkup = (lead, labels) => `<article class="pt-card pt-suggest">${stateLine(lead)}<ul class="pt-suggest-list">${labels.map(label => `<li><button type="button" class="pt-suggest-name" data-pt-query="${esc(label)}">${esc(label)}</button></li>`).join('')}</ul></article>`;
const WORD_ROWS = 6;
// `apart` ([Finnish, English, 1 when there are others]) tells a medicine from another one with the same name: its form, or the name of a package. When the group has
// only some products of the medicine, it is the most common of them.
// It can also say that only the prescription or only the self-care packages count, of all or of the product that it names ("Panadol Forte: prescription packages only").
// `brand` can hold strengths ("0.5 mg, 1 mg"), which are written as everywhere else.
function wordRow([code, fi, en, brand, foreign, on, all, apart]) {
  const t = copy[language], kind = apart ? apart[language === 'fi' ? 0 : 1] : '', extra = [strengthText({strength: brand}), apart && apart[2] ? t.ptWordOthers(kind) : kind].filter(Boolean).join(kind.includes(': ') ? '; ' : ', '), name = language === 'fi' ? fi : en, mark = language !== 'fi' && foreign === 1 ? ' lang="fi"' : language === 'fi' && foreign === 2 ? ' lang="en"' : '';
  return `<li><a class="rs-name" href="${esc(substanceHref(code))}"><span${mark}>${esc(name.charAt(0).toLocaleUpperCase(language) + name.slice(1))}</span>${extra ? ` (${esc(extra)})` : ''}</a><span class="rs-val">${esc(t.ptWordOf(numberText(on), numberText(all)))}</span></li>`;
}
// The medicines of one group: those with a package on the list first, the most packages first; the rest under a fold.
function groupMarkup(g, doc) {
  const t = copy[language], name = m => language === 'fi' ? m[1] : m[2], rows = g.rows.map(i => doc.medicines[i]).sort((a, b) => b[5] - a[5] || name(a).localeCompare(name(b), language) || a[3].localeCompare(b[3], language));
  const on = rows.filter(m => m[5]), rest = rows.filter(m => !m[5]), list = part => `<ul class="rs-rows">${part.map(wordRow).join('')}</ul>`;
  const fold = (label, part) => `<details class="rs-more"><summary>${esc(label)}</summary>${list(part)}</details>`, first = on.length ? on : rest;
  // One row more is shown instead of a fold with one row.
  const shown = first.length <= WORD_ROWS + 1 ? first.length : WORD_ROWS;
  return `<section class="pt-group" aria-labelledby="pt-group-title"><h2 id="pt-group-title">${esc(groupTitle(g))}</h2><p>${esc(t.ptWordCount(on.length, rows.length))}</p>${careNote([g])}`
    + `<p class="rs-lh"><span>${esc(t.thMedicine)}</span><span>${esc(t.ptWordHead)}</span></p>${list(first.slice(0, shown))}`
    + (first.length > shown ? `<details class="rs-more"><summary>${esc(t.rsShowAll(numberText(first.length)))}</summary>${list(first.slice(shown))}</details>` : '')
    + (on.length && rest.length ? fold(t.ptWordRest(rest.length), rest) : '')
    + `<p class="pt-note">${esc(t.ptWordMissing)}</p><p class="pt-note">${esc(t.ptWordNote)}</p></section>`;
}
// The whole answer. What every card would repeat is written once: the ask (and the passed-start sentence) before the shortage cards, the source after all. `from`: the number of the first card, when
// others stand before these.
function resultsMarkup(items, source = true, from = 0) {
  if (!items.length) return '';
  const t = copy[language], old = items.filter(item => item.state === 'oldstrength' && !item.after), after = items.filter(item => item.after && item.state === 'oldstrength'), late = items.filter(item => item.after && item.state !== 'oldstrength'), cards = items.filter(item => !item.after && item.state !== 'oldstrength' && !NOT_LISTED.includes(item.state)), others = items.filter(item => NOT_LISTED.includes(item.state));
  const listed = [...cards, ...late].filter(item => item.state === 'shortage');
  const ask = listed.length ? `<p class="pt-note pt-ask">${esc([listed.some(item => startPassed(item.e)) ? t.startPassed : '', t.ptShortageNext].filter(Boolean).join(' '))}</p>` : '';
  return (old.length ? oldStrengthMarkup(old, from) : '') + ask + cards.map((item, i) => cardMarkup(item, from + old.length + i)).join('') + (others.length ? notListedMarkup(others, from + old.length + cards.length) : '') + (after.length ? oldStrengthMarkup(after, from + old.length + cards.length + others.length) : '')
    + late.map((item, i) => cardMarkup(item, from + old.length + cards.length + others.length + after.length + i)).join('')
    + (source && old.length + after.length && !others.length ? `<p class="pt-note">${esc(t.ptNotListedNote)}</p>` : '') + (source ? sourceLine() : '');
}
function cardMarkup(item, i) {
  if (NOT_LISTED.includes(item.state)) return notListedMarkup([item], i);
  const t = copy[language], id = `pt-card-${i}`;
  if (item.state === 'suggest') return choiceMarkup(t.ptDidYouMean, item.labels);
  if (item.state === 'unchecked') return `<article class="pt-card pt-notfound">${stateLine(t.ptUnchecked)}<p class="pt-next">${esc(t.ptNotFoundNext)}</p></article>`;
  if (item.state === 'nameuncertain') return `<article class="pt-card pt-notfound">${stateLine(t.ptNameUncertain)}<p class="pt-next">${esc(t.ptVnrNext)}</p></article>`;
  if (item.state === 'vnrunchecked') return `<article class="pt-card pt-notfound">${stateLine(t.ptVnrUnchecked)}<p class="pt-next">${esc(t.ptVnrNext)}</p></article>`;
  if (item.state === 'vnrnotfound') return `<article class="pt-card pt-notfound">${stateLine(t.ptVnrNotFound)}<p class="pt-earlier">${esc(t.ptNotFoundNote)}</p><p class="pt-next">${esc(t.ptVnrNext)}</p></article>`;
  if (item.state === 'notfound') return `<article class="pt-card pt-notfound">${stateLine(t.ptNotFound)}<p class="pt-earlier">${esc(t.ptNotFoundNote)}</p><p class="pt-next">${esc(t.ptNotFoundNext)}</p></article>`;
  const e = item.e, soon = statusOf(e) === 'soon', href = medicineHref(e), last = endShown(e, t.ptEndLabel);
  const sign = `<p class="pt-sign"><span class="st ${soon ? 'soon' : 'short'}">${esc(soon ? t.soon : t.out)}</span></p>`;
  return `<article class="pt-card pt-shortage${soon ? ' pt-upcoming' : ''}" aria-labelledby="${id} ${id}-form"><div class="pt-head">${packageHead(e, id)}${sign}${stateLine(soon ? t.ptShortageSoon : t.ptShortage)}</div>`
    + `<div class="pt-when"><dl class="pt-dates"><div><dt>${esc(soon ? t.startsLabel : t.ptStartLabel)}</dt><dd>${esc(dateText(e.UnavailableFrom))}</dd></div><div><dt>${esc(last.label)}</dt><dd>${esc(last.date)}</dd></div></dl>`
    + (startPassed(e) ? `<p class="pt-earlier">${esc(t.startPassedShort)}</p>` : '') + '</div>'
    + (href ? `<a class="pt-open" href="${href}" aria-describedby="${id} ${id}-form">${esc(t.ptOpen)}</a>` : '')
    + '</article>';
}
// The name index loads on the first search, so a visit without a search does not pay for it. It is retried when the visitor searches again.
// Without it the cards of the shortage list still show, with a note that the name search is limited; the page never says "not in the register" without it.
let namesStarted = false, namesFailed = false, pastFailed = false;
// The everyday words load with the name index, and again at the next search when they failed. Without them, or from another build than the list, the search answers names
// only and says so in every answer, until they are read: it does not say "loading" again while they are asked for once more.
let wordDoc = null, wordsLoading = false, wordsFailed = false;
// Only the waiting has a limit, not the request: on a slow connection the words are still used when they come. All files of a first search are about 0.5 MB as they are sent, which takes about
// 10 seconds at 400 kbit/s (slow 3G). Twice that, so that a connection that works seldom sees the note. The shortage list has the same limit (shortages.js).
const WORDS_WAIT = 20000;
let wordsSlow = false;
function ensureWords() {
  if (wordsLoading || (wordDoc && (!currentBuild || sameBuild(currentBuild, wordDoc)))) return;
  if (wordDoc) wordsFailed = true;   // words of another build are the same as none
  wordsLoading = true;
  const timer = setTimeout(() => { wordsSlow = true; render(); }, WORDS_WAIT);
  fetchJson('words.json').then(d => { wordDoc = wordValid(d) ? d : null; }).catch(() => {}).then(() => { clearTimeout(timer); wordsLoading = wordsSlow = false; wordsFailed = !wordDoc; render(); });
}
function ensureNames() {
  ensureWords();
  if (bxState !== 'failed' || adding) bxLoad(loadCurrent(), render);   // after a failure only Add asks again, so that no answer is taken away while the visitor types
  if (namesStarted) return;
  namesStarted = true;
  loadNames().then(d => {
    registerNames = d; namesFailed = false;
    // The error of an earlier try is cleared once the index has loaded, unless the shortage list itself did not load.
    if (currentRows && $('load-error')) $('load-error').hidden = true;
    render();
  }).catch(() => { namesStarted = false; namesFailed = true; render(); });
}
// The packages behind typed numbers that no list has: {number: pack, null when the file has none or could not be read}. One request for a number, and none while it is asked.
const numberPacks = new Map();
function askNumber(vnr) {
  if (numberPacks.has(vnr)) return;
  numberPacks.set(vnr, undefined);
  loadFollowViews([vnr]).then(views => { const view = views.get(vnr); numberPacks.set(vnr, view && view.pack ? {...view.pack, form: view.form, twin: view.twin} : null); }).catch(() => numberPacks.set(vnr, null)).then(render);
}
// The count sentence with its two numbers and the word after each marked: the words and the order are those of heroLine.
function countMarkup(line, now, soon) {
  let out = '', rest = line;
  for (const [n, cls] of [[now, 'short'], [soon, 'soon']]) {
    const at = n ? rest.indexOf(numberText(n)) : -1;
    if (at < 0) continue;
    const word = rest.indexOf(' ', at + numberText(n).length + 1), end = word < 0 ? rest.length : word;
    out += `${esc(rest.slice(0, at))}<b class="${cls}">${esc(rest.slice(at, end))}</b>`;
    rest = rest.slice(end);
  }
  return out + esc(rest);
}
// The part under the boxes: today's counts and the links. The counts come only from summary.json, the same file the other pages use.
// The static HTML has no count and the status text starts hidden: it is shown only when summary.json has loaded, so no build count is ever shown as current and no empty box is drawn.
// A search hides it (see .pt-searching in style.css), so an answer is never pushed down.
function renderExtra() {
  const t = copy[language], count = $('pt-count');
  if (count && summary && Number.isFinite(summary.short_now)) { count.innerHTML = countMarkup(t.heroLine(summary.short_now, summary.expected_soon || 0), summary.short_now, summary.expected_soon || 0); $('pt-status').hidden = false; }
}
// The "My medicines" card: a badge with the number of changes waiting to be seen. It comes from what this device saved (and is checked again once per visit), and shows only when there is something.
let unsavedChanges = null;   // changes found in this visit that could not be saved (storage full): the badge still counts them
function followBadge() {
  const badge = $('pt-my-badge');
  if (!badge) return;
  const saved = readFollow(), n = saved.status === 'ok' ? (unsavedChanges ? unsavedChanges.length : saved.pending.length) : 0;
  badge.hidden = !n;
  badge.textContent = n ? copy[language].myBadge(n) : '';
}
let checking = false;
// This device can have changed in another tab, or on another page before a step back: the boxes are drawn again, and a package that was not followed when this page opened is checked.
function deviceChanged() {
  if (readFollow().items.some(x => !followViews.has(x.vnr))) checkFollowed();
  render();
}
function checkFollowed() {
  const saved = readFollow();
  if (checking || saved.status !== 'ok' || !saved.items.length) return;
  checking = true;
  loadFollowViews(saved.items.map(x => x.vnr)).then(views => { followViews = views; const r = storeChanges(views); unsavedChanges = r.unsaved ? r.shown : null; render(); }).catch(() => {}).then(() => { checking = false; });
}
// Writes markup only when it differs from what is there: a file that arrives late, or a return to the window, then changes nothing under a finger and takes no focus away.
// `top`, one element above the rest, comes and goes by itself: an opened fold stays open, and a screen reader does not read the whole answer again.
const filled = new WeakMap();
function fill(box, html, top = '') {
  const [was, above] = filled.get(box) || [];
  if (was === html && above === top) return;
  filled.set(box, [html, top]);
  if (was !== html) { box.innerHTML = top + html; return; }
  if (above) box.firstElementChild.remove();
  // A screen reader is not told of a line that goes. An older i18n.js has no text for it.
  if (above && !top && !wordsLoading) say(copy[language].ptLoaded || '');
  if (top) box.insertAdjacentHTML('afterbegin', top);
}
// ---- The boxes of this device: the names that were added here, and the packages followed on their own pages, which open My medicines; those with a change first.
let followViews = new Map(), adding = false, addNote = '', answeredFor = '', focusOn = '', opening = false, answerItems = new Map();   // adding: the visitor pressed Add and the answer is not here yet; addNote: the key of the text that says why nothing was added; focusOn: the id of the element that gets the focus after drawing; opening: it is a box that was opened just now
function packageBox(item, changed, pending) {
  const t = copy[language], v = followViews.has(item.vnr) ? fwFresh(item, followViews.get(item.vnr), pending) : undefined, [color, words, date] = followBand(v);
  const e = v && v.found ? v.event || {name: v.pack.name, strength: v.pack.strength, pack_label: v.pack.label} : null, small = e ? [strengthShown(e), formBroken(v.form), packText(e), v.twin ? t.mdVnr(item.vnr) : ''] : [], foreign = e && formLang(v.form);
  return `<li><a class="my-box bx-box my-${color}" href="my.html"><span class="my-what">${changed ? `<span class="my-new">${esc(t.myNew)}</span>` : ''}<b>${esc(e ? e.name : t.myPackage(item.vnr))}</b>${small.map((x, i) => x && `<span${i === 1 && foreign ? ` lang="${foreign}"` : ''}>${esc(x)}</span>`).join('')}</span>`
    + `<span class="my-band"><span>${esc(words)}</span>${date ? `<strong>${esc(parsedDate(date) ? nearDate(date) : date)}</strong>` : ''}</span></a></li>`;
}
const whyNot = () => addNote ? `<p class="pt-note pt-why" role="status">${esc(copy[language][addNote])}</p>` : '';
function renderBoxes() {
  const box = $('pt-boxes'), t = copy[language];
  if (!box) return;
  const names = bxRead().items, saved = readFollow(), pending = unsavedChanges || saved.pending, changed = new Set(pending.map(p => p.vnr));
  box.hidden = !names.length && !saved.items.length;
  if (names.length && bxState === 'idle') bxLoad(loadCurrent(), render);
  const packages = fresh => saved.items.filter(item => changed.has(item.vnr) === fresh).map(item => packageBox(item, fresh, pending)).join('');
  fill(box, box.hidden ? '' : `<h2 class="sr-only">${esc(t.myTitle)}</h2>${query ? '' : whyNot()}<ul class="my-boxes" role="list">${packages(true)}${query ? '' : bxBoxes(names, 'pt-mine', () => true)}${packages(false)}</ul>`
    + `<p class="pt-note">${esc(t.sbNote)}</p><p class="pt-note">${esc(t.bxSaved)}</p>`);
}
// The boxes of a typed text, and what is left without one. Without boxes.json every name keeps its card. `fits`: see formAnswer.
function splitAnswer(items, text = query, fits = null) {
  if (typedNumber(text) || items.some(item => item.state === 'nameuncertain')) return {boxes: [], rest: items};
  const {parts, words, strength} = parseLabel(text), substance = typedSubstance(text, registerNames) || (strength ? typedSubstance(words.join(' '), registerNames) : null);
  const found = bxFind(text, substance, items.filter(item => item.state === 'shortage' && !item.other && !isVet(item.e)).map(item => item.e));
  // A strength that no package has now in these words: the box of the whole name, which is not what was typed and so is not added without a choice. Beside boxes that have the typed strength only for the name just as typed.
  const isOld = ({state, old}) => state === 'oldstrength' || Boolean(old), nameOf = e => fold(e.base || e.name), own = items.filter(item => isOld(item) && (!found.length || parts.some(part => part.words.join(' ') === nameOf(item.e))));
  // A shorter name can hold the box ("Vi-Siblin" that of "Vi-Siblin S").
  const wholeOf = name => { const all = bxFind(name, null, []).filter(({item}) => item.name), just = all.filter(({item}) => fold(item.name) === name); return just.length ? just : all.filter(({item}) => nameStarts(name, item.name)); };
  const whole = [...new Set(own.map(({e}) => nameOf(e)))].flatMap(wholeOf).map(x => ({...x, exact: false, part: true}));
  const all = [...new Map([...whole, ...found].map(x => [bxKey(x.item), x])).values()], boxes = fits ? bxOfForms(all, fits) : all;
  if (!boxes.length) return {boxes, rest: items};
  const has = item => isOld(item) ? false : covers(item), covers = ({state, e}) => state === 'shortage' ? boxes.some(({item}) => bxRowsOf(item).some(r => (r[4] || []).includes(packageNumber(e))))
    : !leftMarket(e) && !e.animal && !isVet(e) && boxes.some(({item}) => item.name ? nameStarts(e.base || e.name, item.name) : item.atc === e.atc);
  // When no box has the typed strength, a row that has it is not folded away.
  return {boxes, rest: items.filter(item => item.e && !has(item)).map(item => own.includes(item) || !found.length ? {...item, lead: true} : item)};
}
// The words of a form in a text: [which of the words are of the form], the most telling first. The whole name of a form counts first, as the pages write it, and else the words that a form has. A word can be
// of the name of the medicine and of a form too ("Apogo Pen", a pen), so what is left has to be a name. A short word ("kova", "in") counts only beside a longer one of the same form, or as the whole name of
// one ("Gel"). An everyday word ("kynä", "slow release") is read like a word of the form that it stands for (formSaid in lib.js).
const formWords = text => fold(text).split(/\s+/).map(x => x.replace(/[,;]+$/, '')).filter(Boolean);
const inForm = ([fi, en], word) => { const all = fold(`${fi} ${en}`); return formHas(all, word) || formSaid(fold(fi), word) > 0 || all.split(/[^\p{L}]+/u).includes(word); };
function formSplits(tokens, known) {
  const groups = new Map(), add = (is, rank) => { const old = groups.get(is.join()); if (!old || old.rank < rank) groups.set(is.join(), {is, rank}); };
  for (const form of new Map(known.map(form => [form.join(' '), form])).values()) {
    const all = fold(form.join(' ')), fi = fold(form[0]);
    for (const name of form.map(formWords).filter(x => x.length)) for (let at = 0; at + name.length <= tokens.length; at++) if (name.every((word, i) => word === tokens[at + i])) add(tokens.map((_, i) => i >= at && i < at + name.length), 100 + name.length);
    if (tokens.some(word => formHas(all, word) || formSaid(fi, word))) { const is = tokens.map(word => inForm(form, word)); add(is, is.filter(Boolean).length); }
  }
  return [...groups.values()].sort((x, y) => y.rank - x.rank).map(x => x.is);
}
const boxForms = () => bxState === 'ready' ? bxDoc.forms : [];
const formOfNotice = () => { const english = new Map(boxForms().map(([fi, en]) => [fold(fi), en])); return e => [e.form || '', english.get(fold(e.form)) || formText(e.form)]; };
const knownForms = ofNotice => [...boxForms(), ...[...currentRows, ...pastRows].filter(e => e.form).map(ofNotice)];
// The answer to a text that says the form too ("Ketipinor 200 mg depottabletti"): {text without the form, items, boxes, rest}, from the same search without those words and only of the packages with that
// form. No name or strength has such a word, so this is asked only when the whole text finds nothing. Null when the text has no word of a form, or nothing with that form is found: then the page goes
// on as for every text. A name of the register that has no box has no form to compare. `may`: which forms the rest of the typed text allows.
function formAnswer(words, whole = query, may = () => true) {
  const forms = boxForms(), ofNotice = formOfNotice(), typed = formTokens(whole).map(word => word.replace(/[,;]+$/, '')).filter(Boolean), tokens = typed.map(fold);
  // Every spelling that the register has for a form (formKey): a page has one of them.
  const spelled = form => [form, ...forms.filter(x => formKey(x) === formKey(form))];
  for (const is of formSplits(tokens, knownForms(ofNotice))) {
    const asked = tokens.filter((_, i) => is[i]), text = typed.filter((_, i) => !is[i]).join(' '), fits = form => may(form) && spelled(form).some(x => asked.every(word => word === '+' || inForm(x, word)));
    if (!text || wordGroups(text, words).length) continue;
    const items = answerFor(text, currentRows, pastRows, registerNames, pastFailed, false).filter(({state, e}) => ['nameuncertain', 'oldstrength'].includes(state) || (['shortage', 'notlisted'].includes(state) && fits(ofNotice(e))));
    const {boxes, rest} = splitAnswer(items, text, fits);
    // An old strength alone says nothing about the typed form.
    if (!boxes.length && items.every(({state}) => state === 'oldstrength')) continue;
    // The form with just the typed name comes first, then those that begin with the typed words. "Tabletti" is only a part of "depottabletti", and an everyday word can mean several forms: such a box is shown
    // last, and is not added without a choice (`part`).
    const begins = name => asked.some(word => name[0].startsWith(formStem(word))) && asked.every(word => word === '+' || name.some(x => x.startsWith(formStem(word))));
    const near = ({item}) => Math.min(...spelled(item.form || bxForms(bxRowsOf(item))[0]).flatMap(form => form.map(formWords).filter(name => name.length).map(name => name.join(' ') === asked.join(' ') ? 0 : begins(name) ? 1 : asked.some(word => formSaid(fold(form[0]), word) === 2) ? 3 : 2)));
    if (items.length || boxes.length) return {text, items, rest, boxes: boxes.map(x => ({...x, near: near(x)})).sort((x, y) => x.near - y.near).map(({near, ...x}) => ({...x, part: x.part || (near > 1 && Boolean(x.item.form))}))};
  }
  return null;
}
// The answer to a text that the whole of it does not find: with the words of a form, with a pack size, or with both. boxes.json has no pack sizes, so all of them are shown and the page says so (`pack`).
// What is sold in ml is not a tablet, and "5 g" is a pack of a cream or a gel, but else more likely a mistyped strength ("Panadol 5 g").
const soldIn = (volume, form) => !volume || (volume === 'g' ? /voide(?!sukka)|geeli|pasta|puuteri|vaahto/.test(fold(form[0])) : !/tablet|kapsel|laastari|resoribletti|puikko/.test(fold(form[0])));
// "Ketipinor 100 pills" can be 100 mg or a pack of 100: the strength is shown first, and then all, and nothing is added without a choice (`both`).
function otherAnswer(words) {
  const pack = typedPack(query), direct = pack && pack.sure ? null : formAnswer(words);
  if (!pack || (direct && pack.sure === false)) return direct;
  const packed = packAnswer(words, pack);
  if (!direct || !packed) return packed || direct || (pack.sure ? formAnswer(words) : null);
  const same = new Set(direct.boxes.map(({item}) => bxKey(item))), seen = new Set(direct.items.map(({e}) => e)), more = packed.boxes.filter(({item}) => !same.has(bxKey(item)));
  if (!more.length && packed.items.every(({e}) => seen.has(e))) return direct;
  return {...packed, items: [...direct.items, ...packed.items.filter(({e}) => !seen.has(e))], boxes: [...direct.boxes, ...more].map(x => ({...x, part: true})), pack: '', both: pack.said};
}
function packAnswer(words, pack) {
  const may = form => soldIn(pack.volume, form), ofNotice = formOfNotice();
  const items = wordGroups(pack.text, words).length ? [] : answerFor(pack.text, currentRows, pastRows, registerNames, pastFailed, false).filter(({state, e}) => state === 'nameuncertain' || (e && (e.form ? may(ofNotice(e)) : pack.volume !== 'g')));
  const {boxes, rest} = splitAnswer(items, pack.text, pack.volume ? may : null), answer = items.length || boxes.length ? {text: pack.text, items, rest, boxes} : formAnswer(words, pack.text, may);
  // A name that is not on the market has no packages to show.
  return answer && {...answer, pack: answer.boxes.length || answer.items.some(({state}) => state === 'shortage') ? pack.said : ''};
}
// Whether the text ends in, or has, an everyday word for a form that no found name has as a word: "NovoRapid pen" also begins "NovoRapid Penfill", which is a cartridge.
function sayingForm(items) {
  const said = formTokens(query).filter(isFormWord).map(word => fold(word).replace(/[.,;]+$/, '')), names = [...splitAnswer(items).boxes.map(({item}) => item.name), ...items.filter(item => item.e).map(({e}) => e.base || e.name)];
  return said.length > 0 && !names.some(name => { const own = fold(name).split(/[^\p{L}\p{N}]+/u); return said.some(word => own.includes(word)); });
}
// Near names for a mistyped name with a form or a pack size after it ("Ketipinr 200 mg depottabletti"): the name is looked for without them, and the form is kept in the label when the medicine has it. Null when the
// near names of the whole text are the answer: the rest is not a name with one typing mistake ("abortion pill" is not Amorion), or it can be a mistyped word of an emergency.
function nearWithForm(words) {
  if (query.split(/\s+/).length > MOST_WORDS + 4) return null;
  const pack = typedPack(query), typed = formTokens(pack ? pack.text : query).map(word => word.replace(/[,;]+$/, '')).filter(Boolean), splits = formSplits(typed.map(fold), knownForms(formOfNotice())), is = splits[0] || typed.map(() => false);
  const text = typed.filter((_, i) => !is[i]).join(' '), form = typed.filter((_, i) => is[i]).join(' ');
  if ((!pack && !form) || !/\p{L}{3}/u.test(text) || wordGroups(text, words).length || wordAlone(text, words) || nearUrgent(text)) return null;
  const [first] = answerFor(text, currentRows, pastRows, registerNames, pastFailed);
  // The name is right, but the medicine is not sold in that form: its names, and not "Slow-K" for "slow release".
  if (first.e) {
    const [whole] = answerFor(query, currentRows, pastRows, registerNames, pastFailed);
    return (whole.labels || []).filter(label => !typed.some((word, i) => is[i] && word.includes(' ') && startsWord(fold(label), fold(word).split(' ')[0])));
  }
  if (first.state !== 'suggest') return null;
  const parts = formWords(text).filter(word => /^\p{L}{3}/u.test(word)), off = (word, name) => name.startsWith(word) ? 0 : Math.min(editDistance(word, name, 1), editDistance(word, name.slice(0, word.length), 1));
  const near = first.labels.filter(label => {
    const names = fold(label).split(/[^\p{L}\p{N}]+/u), mistakes = parts.map((word, i) => Math.min(...(i ? names : names.slice(0, 1)).map(name => off(word, name))));
    return mistakes.length > 0 && mistakes.every(n => n <= 1) && mistakes.some(Boolean);
  });
  if (!near.length) return null;
  // A name also holds the longer names that begin with it, so those need no label of their own.
  const shown = pack && pack.word ? [...typed.filter((word, i) => is[i] && word !== pack.word), pack.said].join(' ') : form;
  const kept = form ? near.filter(x => !near.some(y => x !== y && nameStarts(x, y))).filter(label => formAnswer(words, `${label} ${form}`)).map(label => `${label} ${shown}`) : [];
  return kept.length ? kept : near;
}
// What the Add button takes without a question: only what was typed. That is the substance with this name when no other page has it, the name just as typed, or the only box when its name begins with the
// typed text and no medicine is called just that ("Epanutin" has left the market, and Pro-Epanutin is another one). Everything else is a choice. Of a package number, the name and strength of the package.
// A box whose form has the typed word only as a part of another word (`part`, see formAnswer) is a choice too.
function boxToAdd(boxes, items, text) {
  const item = boxAsTyped(boxes, items, text);
  return boxes.some(x => x.item === item && x.part) ? null : item;
}
function boxAsTyped(boxes, items, text) {
  if (typedNumber(text)) { const e = items[0] && items[0].e; return e ? bxForPackage(e.vnr ? numberPacks.get(e.vnr) : e) : null; }
  const exact = boxes.filter(x => x.exact).map(x => x.item), [first] = exact;
  if (exact.length) return exact.length === 1 || (!first.name && exact.every(item => bxCovers(first, item))) ? first : null;
  const typed = parseLabel(text).words.join(' '), only = boxes.length === 1 && registerNames ? boxes[0].item : null, called = group => group.some(e => fold(e.name) === typed);
  return only && typed.length >= 3 && fold(only.name).startsWith(typed) && !called(registerEntries(registerNames).trade.groups.get(typed[0]) || []) && !called(bxNames(bxDoc).groups.get(typed[0]) || []) ? only : null;
}
// Saves a box and goes back to the boxes of this device. Returns whether it was saved.
function addBox(item) {
  const why = bxAdd(item), t = copy[language], input = $('q');
  if (why && why !== 'limit') { addNote = 'followFull'; return false; }
  // With the list full the visitor goes back to the boxes too, because one of them has to be removed first.
  if (input) input.value = '';
  setQuery('');
  answeredFor = bxOpen = '';
  if (why) addNote = 'bxLimit';
  say(why ? t.bxLimit : t.bxAdded(bxSaid(item)));
  focusOn = why ? 'pt-question' : 'pt-mine-0';
  return !why;
}
// Read aloud by a screen reader, and not shown: the boxes show it.
function say(text) { const said = $('pt-said'); if (said) said.textContent = text; }
function boxTap(e) {
  const button = e.target.closest && e.target.closest('button'), data = button ? button.dataset : {};
  if (data.bxOpen || data.bxAdd || data.bxMore) adding = false;   // the visitor goes on without the answer to Add
  if (data.bxOpen) { opening = bxOpen !== data.bxOpen; bxOpen = opening ? data.bxOpen : ''; focusOn = button.id; render(); }
  if (data.bxAdd && answerItems.has(data.bxAdd)) { addBox(answerItems.get(data.bxAdd)); render(); }
  if (data.bxRemove) {
    const item = bxRead().items.find(x => bxKey(x) === data.bxRemove), why = bxRemove(data.bxRemove);
    addNote = why ? 'followFull' : ''; focusOn = button.id;
    if (!why && item) say(copy[language].bxRemoved(bxSaid(item)));
    if (!query) { bxOpen = ''; focusOn = bxRead().items.length ? 'pt-mine-0' : 'pt-question'; }
    render();
  }
  if (data.bxMore) { focusOn = `pt-box-${data.bxMore}`; shown += SHOWN; render(); }
}
function render() {
  // At the first deployment of versioned addresses a browser can run this script with the older lib.js it kept: say that the data did not load (a reload fixes it).
  if (typeof sameBuild !== 'function') { showLoadError(); return; }
  const active = document.activeElement, held = !focusOn && active && active.id && active.closest && active.closest('#pt-boxes, #pt-results') ? active.id : '';
  renderExtra();
  followBadge();
  // The boxes of another text are closed; the only box of an answer is open.
  if (!query && answeredFor) { answeredFor = ''; bxOpen = ''; }
  draw();
  renderBoxes();
  const target = focusOn ? $(focusOn) : held && document.activeElement !== active ? $(held) : null; focusOn = '';
  if (target && target.focus) target.focus();
  if (opening) bxShow(target);
  opening = false;
}
// The message for an emergency is drawn last and once: the answer can find that a text without an answer is a mistyped word of an emergency.
let alarmNow = ['', false];
function draw() {
  alarmNow = [urgentOf(query), false];
  drawAnswer();
  drawAlarm(...alarmNow);
}
function drawAnswer() {
  const section = $('pt-page');
  if (section && section.classList) section.classList.toggle('pt-searching', Boolean(query));
  // An emergency is answered without the data of the page.
  const urgent = urgentOf(query), alarmOnly = kind => { alarmNow = [kind, false]; adding = false; $('loading').hidden = true; $('pt-more-row').hidden = true; fill($('pt-results'), ''); };
  if (alarmAlone(urgent)) { alarmOnly(urgent); return; }
  const box = $('pt-results'), ready = Boolean(currentRows && pastRows && (registerNames || namesFailed));
  $('loading').hidden = !query || ready || !$('load-error').hidden;
  if (!query || !ready) { fill(box, ''); $('pt-more-row').hidden = true; return; }
  // A card says what the current list and the earlier list say together, and the count above it comes from the summary: from different builds, no card.
  if ([pastBuild, summary].some(other => other && !sameBuild(currentBuild, other))) {
    adding = false;
    fill(box, `<article class="pt-card pt-notfound">${stateLine(copy[language].mixedBuild)}<p class="pt-next">${esc(copy[language].ptNotFoundNext)}</p></article>`);
    $('pt-more-row').hidden = true;
    return;
  }
  const words = wordDoc && sameBuild(currentBuild, wordDoc) ? wordDoc : null;
  let groups = wordGroups(query, words);
  // The near names of the whole text are looked for last, because that takes the longest.
  let items = answerFor(query, currentRows, pastRows, registerNames, pastFailed, false);
  if (items.length === 1 && items[0].state === 'vnrnotfound') {
    const vnr = typedNumber(query), pack = numberPacks.get(vnr);
    askNumber(vnr);
    if (pack === undefined) { $('loading').hidden = false; fill(box, ''); $('pt-more-row').hidden = true; return; }
    if (pack) items = [numberRow(vnr, pack)];
  }
  // A vaccine for cats has "leukemia" in its name. For an illness that the site has no answer for, only a name with a notice stays.
  if (wordAlone(query, words)) { items = items.filter(item => item.state !== 'registered'); if (!items.length) items = [{state: 'notfound'}]; }
  // "Insuliinisokki" begins like insulin, which must not stand under advice for low blood sugar.
  if (urgent === 'sugar') items = [{state: 'notfound'}];
  // The boxes are waited for: the same names first as cards and then as boxes would move under a finger. A package number has its card at once, but adding it also needs them.
  if (bxState === 'loading' && (adding || !typedNumber(query))) { $('loading').hidden = false; fill(box, ''); $('pt-more-row').hidden = true; return; }
  // Cards never wait for the everyday words, nor does an answer without the name index. Another answer without a card does, because the text can be such a word; a number cannot.
  // After WORDS_WAIT nothing waits for them any more, but for a text that can be a mistyped word of an emergency: it has its message when the words are read or have failed.
  const waiting = wordsLoading && !wordsFailed && !typedNumber(query) && !(wordsSlow && (urgent || !nearUrgent(query)));
  if (waiting && registerNames && !items.some(item => item.e)) { $('loading').hidden = false; fill(box, ''); $('pt-more-row').hidden = true; return; }
  const found = items.some(item => item.e) || splitAnswer(items).boxes.length > 0;
  const asked = groups.length || typedNumber(query) ? null : !found ? otherAnswer(words) : sayingForm(items) ? formAnswer(words) : null, text = asked ? asked.text : query;
  if (asked) items = asked.items;
  else if (!groups.length && !found && urgent !== 'sugar' && !wordAlone(query, words) && items.length === 1 && items[0].state === (registerNames ? 'notfound' : 'unchecked')) {
    const labels = registerNames ? nearWithForm(words) : null;
    items = labels && labels.length ? [{state: 'suggest', labels}] : answerFor(query, currentRows, pastRows, registerNames, pastFailed);
  }
  const alarm = urgent || (groups.length || items.some(item => item.e || item.state === 'nameuncertain') || splitAnswer(items).boxes.length ? '' : nearUrgent(query));
  if (alarmAlone(alarm)) { alarmOnly(alarm); return; }
  if (!groups.length) groups = alarmGroups(words, alarm);
  alarmNow = [alarm, groups.length > 0];
  // What the answer does without. A package number has its card from the lists alone, and says itself that the earlier list was not checked. An older i18n.js that a browser kept does not have every text.
  const without = [[namesFailed && !registerNames, 'ptNamesLimited'], [pastFailed && !typedNumber(query), 'pastError'], [bxState === 'failed' && !typedNumber(query), 'ptBoxesDown']];
  const note = without.filter(([gone, key]) => gone && copy[language][key]).map(([, key]) => `<p class="pt-note">${esc(copy[language][key])}</p>`).join('');
  // A name that was never on the list has the page behind its own row.
  // The typed name of a substance has its page above the results, by its name, unless its own row already links there.
  const named = typedSubstance(text, registerNames), own = named && !(items.length === 1 && items[0].state === 'registered' && items[0].e.atc === named.atc);
  const page = own ? substanceHref(named.atc) : items.some(item => ['shortage', 'notlisted', 'oldstrength'].includes(item.state)) ? pageFor(items, registerNames) : '';
  const all = page ? `<p class="pt-all"><a href="${esc(page)}">${esc(own ? copy[language].ptPacksOf(named.name) : copy[language].sbAll)}</a></p>` : '';
  if (groups.length) {
    // The words can come after a note that asks to choose a medicine.
    if (adding || (addNote && addNote !== 'followFull')) { adding = false; addNote = 'bxWord'; }
    // The medicines behind the word come first. Medicine names that begin with it ("cold", Coldrex) stay under a fold, which is open when a medicine is called just what was typed ("Kihomato"). A notice
    // that may be about the typed name is told before all.
    const names = items.filter(item => item.e), unsure = items.filter(item => item.state === 'nameuncertain'), typed = fold(query.trim()), called = names.some(({state, e}) => (state !== 'registered' || e.trade) && !e.animal && !isVet(e) && fold(e.base || e.name) === typed);
    const t = copy[language], count = found => new Set(found.map(({e}) => fold(e.base || e.name))).size;
    fill(box, whyNot() + unsure.map(cardMarkup).join('') + (groups.length > 1 ? choiceMarkup(t.ptWordWhich, groups.map(groupTitle)) : groupMarkup(groups[0], words))
      + (names.length ? `<details class="rs-more pt-named"${called ? ' open' : ''}><summary>${esc(t.ptWordNames(count(names), count(names.filter(item => item.state === 'shortage'))))}</summary>${note}${all}${resultsMarkup(names, false, unsure.length)}</details>` : '') + sourceLine());
    $('pt-more-row').hidden = true;
    return;
  }
  // A typed word that is not a name and not quite a word of a group: the near groups are offered with the near names, but none beside a word that the site has no answer for.
  if (items.length === 1 && items[0].state === 'suggest' && (alarm || wordAlone(query, words))) items = [{state: 'notfound'}];
  const labels = alarm || wordAlone(query, words) ? [] : items.length === 1 && ['suggest', 'notfound', 'unchecked'].includes(items[0].state) ? suggestedLabels(items[0].labels || [], nearGroups(query, words)) : [];
  if (labels.length) items = [{state: 'suggest', labels}];
  const {boxes, rest} = asked || splitAnswer(items);
  // Until the words are read, only a name that is typed in full is added: "fungi" is the beginning of Fungizone, and a word for the medicines for fungal infections.
  const typedInFull = Boolean(typedNumber(text)) || boxes.some(x => x.exact);
  if (adding && (typedInFull || !waiting)) {
    adding = false;
    const item = words || typedInFull ? boxToAdd(boxes, items, text) : null;
    if (item && addBox(item)) { draw(); return; }
    if (!item) addNote = !boxes.length && !items.some(x => x.e) ? '' : bxState !== 'ready' ? 'bxDown' : boxes.length ? 'bxChoose' : 'bxCannot';
  }
  // Above names that are not on the list the page says that it is loading: "Other migraine preparations: Not on the list" is not the answer to "migreeni". It says so in the answer, so that a
  // screen reader tells it too. An older i18n.js that a browser kept has only the longer text of the note.
  // A box with just the typed name is the answer, so there is no such line above it, and the box does not move when the words come.
  // An "Add" that waits for the words has the line too, and an animal medicine is an answer to its own name only.
  const answered = !adding && (items.some(({state, e}) => state === 'shortage' && (!isVet(e) || fold(e.base || e.name) === fold(query.trim()))) || boxes.some(({item, exact}) => exact || bxFacts(item).on)), line = text => `<p class="pt-note">${esc(text)}</p>`;
  const top = waiting ? (answered ? '' : line(copy[language].ptLoading)) : !words && (wordsFailed || wordsSlow || !wordsLoading) ? line(copy[language].wordsDown || copy[language].ptWordsDown) : '';
  // An older i18n.js that a browser kept does not have the text.
  const why = whyNot() + (asked && asked.pack && copy[language].ptAnyPack ? line(copy[language].ptAnyPack(asked.pack)) : asked && asked.both && copy[language].ptPackOrStrength ? line(copy[language].ptPackOrStrength(asked.both)) : '');
  if (boxes.length) {
    const t = copy[language], limit = Math.ceil(shown / SHOWN) * SHOWN_BOXES, saved = new Set(bxRead().items.map(bxKey)), typed = fold(text.trim());
    if (answeredFor !== query) { answeredFor = query; bxOpen = boxes.length === 1 ? bxKey(boxes[0].item) : ''; }
    answerItems = new Map(boxes.map(({item}) => [bxKey(item), item]));
    // A name without a box that is just what was typed is not folded away ("Epanutin: not on the market"), except beside a substance: an old product was called "Insulin", and that says nothing about insulin.
    // An earlier package of a name that has a box (`before`) stands under the boxes: above them it reads as if the whole medicine had left the market.
    const own = rest.filter(({lead, e}) => lead || (!boxes.some(({item}) => !item.name || fold(item.name) === typed) && fold(e.base || e.name) === typed)), before = rest.filter(x => !own.includes(x) && fold(x.e.base || x.e.name) === typed && boxes.some(({item}) => item.name && fold(item.name) === typed)), others = rest.filter(x => !own.includes(x) && !before.includes(x)), listed = boxes.some(({item}) => bxFacts(item).on);
    fill(box, why + note + resultsMarkup(own, false) + `<ul class="my-boxes" role="list">${bxBoxes(boxes.slice(0, limit).map(x => x.item), 'pt-box', item => saved.has(bxKey(item)))}</ul>`
      + (limit < boxes.length ? `<p class="pt-more"><button type="button" class="btn-quiet" data-bx-more="${limit}">${esc(t.more)}</button></p>` : '')
      + `<p class="pt-note">${esc([t.sbNote, listed ? t.ptShortageNext : ''].filter(Boolean).join(' '))}</p>`
      + (before.length ? resultsMarkup(before, false, own.length) : '')
      + (others.length ? `<details class="rs-more pt-named"><summary>${esc(t.bxOthers(numberText(others.length)))}</summary>${resultsMarkup(others, false, own.length + before.length)}</details>` : '') + sourceLine(), top);
    $('pt-more-row').hidden = true;
    return;
  }
  fill(box, why + note + all + resultsMarkup(items.slice(0, shown)), top);
  $('pt-more-row').hidden = shown >= items.length;
}
function setQuery(next) {
  if (next !== query) { shown = SHOWN; addNote = ''; }
  query = next;
  try { const url = new URL(location.href); if (query) url.searchParams.set('q', query); else url.searchParams.delete('q'); history.replaceState(null, '', url); } catch (_) {}
}
function readQuery(text, fromSubmit, add = false) {
  const next = String(text || '').trim().slice(0, 100);
  setQuery(fromSubmit || next.length >= 2 ? next : '');
  adding = add && Boolean(query);
  if (query) ensureNames();
  render();
}
// Scrolls to the answer only when it begins outside the upper half of the screen, so the field stays in view beside a long answer.
function showAnswer() {
  const box = $('pt-results'), top = box.getBoundingClientRect().top;
  if (top < 0 || top > innerHeight / 2) box.scrollIntoView({block: 'nearest'});
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'index') {
  const input = $('q');
  input.value = queryFromUrl(location.search);
  query = input.value.trim();
  // On a touch screen the field loses the focus, so that the keyboard closes and the answer can be seen. With a real keyboard the focus stays, or its place on the page would be lost.
  $('pt-form').addEventListener('submit', e => { e.preventDefault(); clearTimeout(typing); readQuery(input.value, true, true); if (matchMedia('(pointer: coarse)').matches) input.blur(); if (query) showAnswer(); });
  input.addEventListener('input', () => { adding = false; clearTimeout(typing); typing = setTimeout(() => readQuery(input.value, false), 350); });
  $('pt-more').addEventListener('click', () => { shown += SHOWN; render(); });
  // A "Did you mean" name searches for that name.
  $('pt-results').addEventListener('click', e => {
    const button = e.target.closest && e.target.closest('[data-pt-query]');
    if (button) { input.value = button.dataset.ptQuery; clearTimeout(typing); readQuery(input.value, true); }
  });
  for (const id of ['pt-results', 'pt-boxes']) if ($(id)) $(id).addEventListener('click', boxTap);
  start(render);
  window.addEventListener('storage', e => { if (e.key === null || e.key === FOLLOW_KEY) unsavedChanges = null; if (e.key === null || [FOLLOW_KEY, BX_KEY].includes(e.key)) deviceChanged(); });
  for (const type of ['focus', 'pageshow']) window.addEventListener(type, deviceChanged);
  if (query) ensureNames();
  loadCurrent().then(d => { currentBuild = d; currentRows = relevant(d.events); snapshotDate = d.snapshot_date; renderChrome(d); render(); }).catch(showLoadError);
  checkFollowed();   // after loadCurrent() has started: the check shares that request for the build time and makes none of its own
  loadSummary().then(d => { summary = d; if (!chromeData) renderChrome(d); render(); }).catch(() => {});
  loadRemoved().then(d => { pastBuild = d; pastRows = d.events || []; render(); }).catch(() => { pastRows = []; pastFailed = true; render(); });
  markReady();
}
