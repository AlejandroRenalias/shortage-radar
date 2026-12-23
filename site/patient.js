// Home for everyone: one question, one search box and one answer card for each matching package.
// A card has one of these states: Fimea lists a shortage, not on Fimea's list now, the name is not in the register, or (for a typing mistake) "Did you mean" with names only.
// "Not on Fimea's list now" covers a package that left the list and a name that the register has but that was never on the list (names.json, built from the register).
// The page says nothing about stock, other packages or what to do with a medicine; each card ends with one next step.
const SHOWN = 5;
let currentBuild = null, pastBuild = null;   // the two lists a search combines, for their build times
let currentRows = null, pastRows = null, summary = null, week = null, registerNames = null, snapshotDate = '', query = '', shown = SHOWN, typing;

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
  const animals = new Set(names.animals || []), leaving = names.leaving || {};
  // {date: rows} of the names with no package on the market, as {row: date}.
  const leftOf = byDate => new Map(Object.entries(byDate || {}).flatMap(([date, rows]) => rows.map(i => [i, date]))), left = leftOf(names.names_left), substancesLeft = leftOf(names.substances_left);
  registerEntryCache.set(names, entries = {
    trade: groupByStart((names.names || []).map((row, i) => { const [name, ...strengths] = row.split('|'); return {name, strengths, atc: pageOf(names, 'name_pages', i), animal: animals.has(i), leaves: leaving[i] || left.get(i) || '', left: left.has(i)}; })),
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
const typedNumber = text => /^(?:vnr[\s.:-]*)?\d(?:[\s-]?\d){5}$/i.test(text) ? text.replace(/\D/g, '') : '';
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
    const terms = termsFor(fold(word)).filter(term => term.length >= 3);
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
// A typed label is exact when each word starts a word of a name or substance and the strength, if typed, is exactly one the entry has (normalizeStrength in lib.js).
// When it is not (a typing mistake, a word from the middle of another name, a strength that does not exist), the answer is "Did you mean" with near names, and no statement about the typed text.
// A typed package number (VNR) with no card gets its own answer; `pastFailed` (removed.json did not load) makes it "could not check".
// `names` is the name index ({names, substances}); without it (it could not load) a name that is not on the lists is neither "not on the list" nor "not in the register": the card says it could not be checked.
// Of several names of one substance page ("Aclidinium", "Aclidinium bromide") the typed one, else the shortest. A name without a page stays.
function onePerPage(found, q) {
  const best = new Map(), rank = x => fold(x.e.name) === fold(q) ? 0 : x.e.name.length;
  for (const x of found) if (x.e.atc && !(rank(best.get(x.e.atc) || x) < rank(x))) best.set(x.e.atc, x);
  return found.filter(x => !x.e.atc || best.get(x.e.atc) === x);
}
function answerFor(text, now, past, names, pastFailed = false) {
  const q = String(text || '').trim();
  if (!q) return [];
  const parsed = parseLabel(q), listed = new Set(now.map(packageNumber)), ended = latestPast(past, listed), named = typedSubstance(q, names);
  // Cards come only from an exact label (see above), or from a typed package number (VNR). A word from the middle of a name ("asmin" in "Yasmin") or a typing mistake gets no card.
  // The name of a substance also finds the listed packages of its page, so that it never reads as "not on the list" beside them.
  const number = typedNumber(q), vnr = Boolean(number), exact = vnr ? e => packageMatches(e, number) : e => labelMatches(e, parsed) || Boolean(named && !e.removed_on && e.atc === named.atc);
  const a = onePerVnr(now, packageNumber).filter(exact).sort(byName), b = ended.filter(exact).sort(byName);
  // A conflicting register label can withhold an absence claim, but cannot identify a notice by name.
  if (!vnr && now.some(e => e.unresolved_search?.some(label => labelMatches(label, parsed)) && !exact(e))) {
    return [{state: 'nameuncertain'}, ...a.map(e => ({state: 'shortage', e}))];
  }
  const taken = new Set([...a, ...b].map(e => fold(e.name)));
  const entries = names ? registerEntries(names) : {trade: {all: [], groups: new Map()}, substances: {all: [], groups: new Map()}};
  const match = e => ({e, m: labelMatch(e, parsed)});
  const trade = candidates(entries.trade, parsed).filter(e => !taken.has(fold(e.name))).map(match).filter(x => x.m).sort((x, y) => x.e.name.localeCompare(y.e.name, language));
  // A substance is shown only when nothing else matched the label exactly.
  const substances = a.length || b.length || trade.length ? [] : onePerPage(candidates(entries.substances, parsed).map(match).filter(x => x.m), q);
  // A page with listed packages: the row of the substance does not say "not on the list", it sends to the page.
  const listedPages = new Set(now.map(e => e.atc)), see = new Set(substances.filter(x => x.e.atc && listedPages.has(x.e.atc)).map(x => x.e));
  const registered = [...trade, ...substances].map(({e, m}) => ({state: 'registered', e: {name: m.strength ? `${e.name} ${strengthText({strength: m.strength})}`.trim() : e.name, base: e.name, matched: m.strength, atc: e.atc, animal: e.animal, leaves: e.leaves, left: e.left, see: see.has(e)}}));
  const items = [...a.map(e => ({state: 'shortage', e})), ...b.map(e => ({state: 'notlisted', e})), ...registered];
  // A package number is looked up in the list and the earlier lists. The name index has no numbers: on a miss the page asks the file of the package (numberRow).
  if (!items.length && vnr) return [{state: pastFailed ? 'vnrunchecked' : 'vnrnotfound'}];
  if (!items.length) {
    const labels = suggestionsForText(q, [...now, ...ended], entries);
    if (labels.length) items.push({state: 'suggest', labels});
  }
  return items.length ? items : [{state: names ? 'notfound' : 'unchecked'}];
}
const stateLine = text => `<p class="pt-state">${esc(text)}</p>`;
function packageHead(e, id) {
  const t = copy[language], pack = packText(e);
  return `<h2 class="pt-name" id="${id}">${esc(nameWithStrength(e) || t.unavailable)}</h2>` + (pack ? `<p class="pt-pack">${esc(pack)}</p>` : '');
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
  return {state: 'registered', e: {name: nameWithStrength(pack), pack_label: pack.label, atc: pack.atc, vnr, leaves: pack.leaves || '', left: pack.gone}};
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
// ---- Everyday words ("blood pressure", "verenpaine"): the medicines of the group behind the word (words.json, scripts/word_groups.py). The whole typed text must be the
// word, so "flu" does not stand for fluconazole and a longer medicine name is never taken for a word.
const wordKey = text => fold(text).replace(/[\u2019'`\u00b4]/g, '').replace(/[\s-]+/g, ' ').trim();
// The case endings of a Finnish word that keeps its stem ("verenpaineeseen", "sarkyyn"), without accents. Forms with another stem are in the file.
const WORD_ENDINGS = ['t', 'n', 'a', 'ta', 'ja', 'ia', 'in', 'an', 'en', 'on', 'un', 'yn', 'iin', 'een', 'seen', 'eseen', 'tta', 'essa', 'esta', 'ella', 'elle', 'ssa', 'sta', 'lla', 'lta', 'lle', 'ksi', 'jen', 'ien', 'iden', 'ihin', 'ita'];
const WORD_TAIL = / ?(?:laake|tabletti|tabletit|pilleri|pillerit|medicines?|medications?|meds|drugs?|tablets?|pills?)$/;
const WORD_HEAD = /^(?:laak(?:e|keet|keita|etta)|(?:medicines?|medications?|meds|drugs?|tablets?|pills?|something) for) /;
const WORD_ROWS = 6, wordCache = new WeakMap();
const wordValid = d => Boolean(d && d.v === 1 && Array.isArray(d.medicines) && Array.isArray(d.groups)
  && d.medicines.every(m => Array.isArray(m) && /^[A-Z]\d\d/.test(m[0]) && m[1] && m[2] && Number.isInteger(m[5]) && Number.isInteger(m[6]) && m[5] >= 0 && m[5] <= m[6] && m[6] > 0 && (m[7] === undefined || Array.isArray(m[7])))
  && d.groups.every(g => g && g.fi && g.en && Array.isArray(g.fi_words) && Array.isArray(g.en_words) && Array.isArray(g.rows) && g.rows.length && g.rows.every(i => d.medicines[i])));
// {word: its groups} of the two languages. A title belongs to its own group only, because it is what a choice between groups searches for.
function wordIndex(doc) {
  let index = wordCache.get(doc);
  if (index) return index;
  index = {fi: new Map(), en: new Map()};
  for (const lang of ['fi', 'en']) {
    for (const g of doc.groups) for (const word of g[`${lang}_words`]) { const k = wordKey(word), list = index[lang].get(k) || []; if (!list.includes(g)) index[lang].set(k, [...list, g]); }
    for (const g of doc.groups) index[lang].set(wordKey(g[lang]), [g]);
  }
  wordCache.set(doc, index);
  return index;
}
// The groups of the typed word: as it is, with every form of "lääke" as that word, and without a general word around it ("allergy tablets", "medicine for allergy"); then without the ending.
function wordGroups(text, doc) {
  if (!doc) return [];
  const {fi, en} = wordIndex(doc), typed = wordKey(text), one = typed.replace(/laak(?:k|e|i)\p{L}*$/u, 'laake'), words = [...new Set([typed, one, one.replace(WORD_TAIL, ''), typed.replace(WORD_HEAD, '')])].filter(k => k.length > 1);
  const both = k => [...new Set([...(fi.get(k) || []), ...(en.get(k) || [])])];
  for (const k of words) if (fi.has(k) || en.has(k)) return both(k);
  for (const k of words) if (k.endsWith('s') && en.has(k.slice(0, -1))) return en.get(k.slice(0, -1));
  for (const k of words) for (const ending of WORD_ENDINGS) { const stem = k.slice(0, -ending.length); if (k.endsWith(ending) && stem.length > 3 && fi.has(stem)) return fi.get(stem); }
  return [];
}
// The groups for "Did you mean": most of a word is typed, or the whole word with one typing mistake after its first letter. A wider guess would answer another word:
// "bleeding" is near "sleeping", and "haava" (a wound) begins the Finnish name of ulcerative colitis.
function nearGroups(text, doc) {
  const q = wordKey(text);
  if (!doc || q.length < 4) return {begins: false, groups: []};
  const {fi, en} = wordIndex(doc), all = [...fi, ...en], begins = all.filter(([k]) => k.startsWith(q) && q.length >= k.length * 0.6);
  const forms = [q, q.replace(/s$/, '')].map(form => parseLabel(form));
  const mistyped = k => k.length > 4 && k[0] === q[0] && forms.some(form => { const score = fuzzyScore({name: k}, form); return score > 0 && score <= 1; });
  const found = begins.length ? begins : all.filter(([k]) => mistyped(k));
  return {begins: begins.length > 0, groups: [...new Set(found.flatMap(([, groups]) => groups))].slice(0, 4)};
}
// "Did you mean" with the names and the groups: a word that begins as typed comes before near names, and a mistyped word after them. Three near names always stay.
function suggestedLabels(names, near) {
  const titles = near.groups.map(groupTitle), kept = names.slice(0, Math.max(3, SUGGESTED - titles.length));
  return near.begins ? [...titles, ...kept] : [...kept, ...titles];
}
const groupTitle = g => language === 'fi' ? g.fi : g.en;
const choiceMarkup = (lead, labels) => `<article class="pt-card pt-suggest">${stateLine(lead)}<ul class="pt-suggest-list">${labels.map(label => `<li><button type="button" class="pt-suggest-name" data-pt-query="${esc(label)}">${esc(label)}</button></li>`).join('')}</ul></article>`;
// `apart` ([Finnish, English, 1 when there are others]) tells a medicine from another one with the same name: its form, or the name of a package.
function wordRow([code, fi, en, brand, foreign, on, all, apart]) {
  const t = copy[language], kind = apart ? apart[language === 'fi' ? 0 : 1] : '', extra = [brand, apart && apart[2] ? t.ptWordOthers(kind) : kind].filter(Boolean).join(', '), name = language === 'fi' ? fi : en, mark = language !== 'fi' && foreign === 1 ? ' lang="fi"' : language === 'fi' && foreign === 2 ? ' lang="en"' : '';
  return `<li><a class="rs-name" href="${esc(substanceHref(code))}"><span${mark}>${esc(name.charAt(0).toLocaleUpperCase(language) + name.slice(1))}</span>${extra ? ` (${esc(extra)})` : ''}</a><span class="rs-val">${esc(t.ptWordOf(numberText(on), numberText(all)))}</span></li>`;
}
// The medicines of one group: those with a package on the list first, the most packages first; the rest under a fold.
function groupMarkup(g, doc) {
  const t = copy[language], name = m => language === 'fi' ? m[1] : m[2], rows = g.rows.map(i => doc.medicines[i]).sort((a, b) => b[5] - a[5] || name(a).localeCompare(name(b), language) || a[3].localeCompare(b[3], language));
  const on = rows.filter(m => m[5]), rest = rows.filter(m => !m[5]), list = part => `<ul class="rs-rows">${part.map(wordRow).join('')}</ul>`;
  const fold = (label, part) => `<details class="rs-more"><summary>${esc(label)}</summary>${list(part)}</details>`, first = on.length ? on : rest;
  // One row more is shown instead of a fold with one row.
  const shown = first.length <= WORD_ROWS + 1 ? first.length : WORD_ROWS;
  return `<section class="pt-group" aria-labelledby="pt-group-title"><h2 id="pt-group-title">${esc(groupTitle(g))}</h2><p>${esc(t.ptWordCount(on.length, rows.length))}</p>`
    + `<p class="rs-lh"><span>${esc(t.thMedicine)}</span><span>${esc(t.ptWordHead)}</span></p>${list(first.slice(0, shown))}`
    + (first.length > shown ? `<details class="rs-more"><summary>${esc(t.rsShowAll(numberText(first.length)))}</summary>${list(first.slice(shown))}</details>` : '')
    + (on.length && rest.length ? fold(t.ptWordRest(rest.length), rest) : '')
    + `<p class="pt-note">${esc(t.ptWordMissing)}</p><p class="pt-note">${esc(t.ptWordNote)}</p></section>`;
}
// The whole answer. What every card would repeat is written once: the ask (and the passed-start sentence) before the shortage cards, the source after all.
function resultsMarkup(items, source = true) {
  if (!items.length) return '';
  const t = copy[language], cards = items.filter(item => !NOT_LISTED.includes(item.state)), others = items.filter(item => NOT_LISTED.includes(item.state));
  const listed = cards.filter(item => item.state === 'shortage');
  const ask = listed.length ? `<p class="pt-note pt-ask">${esc([listed.some(item => startPassed(item.e)) ? t.startPassed : '', t.ptShortageNext].filter(Boolean).join(' '))}</p>` : '';
  return ask + cards.map(cardMarkup).join('') + (others.length ? notListedMarkup(others, cards.length) : '') + (source ? sourceLine() : '');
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
  return `<article class="pt-card pt-shortage${soon ? ' pt-upcoming' : ''}" aria-labelledby="${id}"><div class="pt-head">${packageHead(e, id)}${sign}${stateLine(soon ? t.ptShortageSoon : t.ptShortage)}</div>`
    + `<div class="pt-when"><dl class="pt-dates"><div><dt>${esc(soon ? t.startsLabel : t.ptStartLabel)}</dt><dd>${esc(dateText(e.UnavailableFrom))}</dd></div><div><dt>${esc(last.label)}</dt><dd>${esc(last.date)}</dd></div></dl>`
    + (startPassed(e) ? `<p class="pt-earlier">${esc(t.startPassedShort)}</p>` : '') + '</div>'
    + (href ? `<a class="pt-open" href="${href}" aria-describedby="${id}">${esc(t.ptOpen)}</a>` : '')
    + '</article>';
}
// The name index loads on the first search, so a visit without a search does not pay for it. It is retried when the visitor searches again.
// Without it the cards of the shortage list still show, with a note that the name search is limited; the page never says "not in the register" without it.
let namesStarted = false, namesFailed = false, pastFailed = false;
// The everyday words load with the name index, and again at the next search when they failed. Without them, or from another build than the list, the search answers names
// only and says so.
let wordDoc = null, wordsLoading = false;
function ensureWords() {
  if (wordDoc || wordsLoading) return;
  wordsLoading = true;
  fetchJson('words.json').then(d => { wordDoc = wordValid(d) ? d : null; }).catch(() => {}).then(() => { wordsLoading = false; render(); });
}
function ensureNames() {
  ensureWords();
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
  loadFollowViews([vnr]).then(views => { const view = views.get(vnr); numberPacks.set(vnr, view && view.pack || null); }).catch(() => numberPacks.set(vnr, null)).then(render);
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
// The latest started shortages: the packages on the list now whose reported start is newest, from current.json. A notice that has not started is never one.
const LATEST = 4;
function latestShortages(rows, now = todayUTC()) {
  return onePerVnr(rows).filter(e => statusOf(e, now) === 'now').sort((a, b) => (b.UnavailableFrom || '').localeCompare(a.UnavailableFrom || '') || byName(a, b)).slice(0, LATEST);
}
function latestRow(e, now = todayUTC()) {
  const t = copy[language], end = parsedDate(e.EndingDate), spec = [strengthShown(e), packText(e)].filter(Boolean).join(', ');
  const last = endShown(e, t.ptEndLabel), from = dateText(e.UnavailableFrom);
  const dates = last.exit ? t.ptLatestExit(from, last.label.toLowerCase(), last.date) : end ? t.ptLatestDates(from, dateText(e.EndingDate)) : t.ptLatestNoEnd(from);
  return `<li><a class="pt-latest-name" href="${esc(resultHref(e))}">${esc(e.name || t.unavailable)}</a><span class="pt-latest-spec">${esc(spec)}</span>`
    + `<span class="st short">${esc(t.out)}</span><span class="pt-latest-dates">${esc(dates)}</span>`
    + (end && end.valueOf() < now && !last.exit ? `<span class="pt-latest-late">${esc(lateText(e, t))}</span>` : '') + '</li>';
}
// A browser can keep the home page of before this script, which has no such block, or the older texts: then nothing is drawn.
function renderLatest() {
  const box = $('pt-latest');
  if (!box || !copy[language].ptLatestDates) return;
  // The count above comes from summary.json: from another build than the list, the rows are not shown beside it.
  const rows = currentRows && !(summary && !sameBuild(currentBuild, summary)) ? latestShortages(currentRows) : [];
  box.hidden = !rows.length;
  $('pt-latest-rows').innerHTML = rows.map(e => latestRow(e)).join('');
}
// The part under the search: today's counts, the latest started shortages, the week and the links. Counts come only from summary.json and week.json, the same files the other pages use.
// The static HTML has no count and the status text starts hidden: it is shown only when summary.json has loaded, so no build count is ever shown as current and no empty box is drawn.
// A search hides it (see .pt-searching in style.css), so an answer is never pushed down.
function renderExtra() {
  const t = copy[language], count = $('pt-count');
  if (!count) return;
  if (summary && Number.isFinite(summary.short_now)) { count.innerHTML = countMarkup(t.heroLine(summary.short_now, summary.expected_soon || 0), summary.short_now, summary.expected_soon || 0); $('pt-status').hidden = false; }
  const box = $('pt-week');
  // The week's counts are shown only beside the summary of the same build.
  box.hidden = !week || !summary;
  if (box.hidden) return;
  const mixed = !sameBuild(week, summary), added = $('pt-week-new');
  if (added) {
    $('pt-week-since').textContent = mixed ? t.mixedBuild : t.factsSince(dateText(week.from));
    $('pt-week-list').hidden = mixed;
    added.textContent = mixed ? '' : numberText(week.new);
    $('pt-week-left').textContent = mixed ? '' : numberText(week.left);
    if ($('pt-week-note') && typeof leftNote === 'function') $('pt-week-note').textContent = mixed ? t.factLeftNote : leftNote(week, t.factLeftNote);
    return;
  }
  // A home page kept from before: its week block is a title and one line of text.
  $('pt-week-title').textContent = `${t.factsTitle}.`;
  // A browser can keep the home page of before this script (the host serves a new file at the old address). It has no note element:
  // the explanation of "Left the list" is then written after the numbers, in the old week container.
  const note = $('pt-week-note');
  if (note) note.hidden = mixed;   // the note explains "Left the list", so it goes with the numbers
  if (mixed) { $('pt-week-since').textContent = t.mixedBuild; $('pt-week-facts').textContent = ''; return; }
  $('pt-week-since').textContent = `${t.factsSince(dateText(week.from))}.`;
  $('pt-week-facts').textContent = `${t.factNew}: ${numberText(week.new)}. ${t.factLeft}: ${numberText(week.left)}.${note ? '' : ` ${t.factLeftNote}`}`;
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
function checkFollowed() {
  const saved = readFollow();
  if (saved.status !== 'ok' || !saved.items.length) return;
  loadFollowViews(saved.items.map(x => x.vnr)).then(views => { const r = storeChanges(views); unsavedChanges = r.unsaved ? r.shown : null; followBadge(); }).catch(() => {});
}
function render() {
  // At the first deployment of versioned addresses a browser can run this script with the older lib.js it kept: say that the data did not load (a reload fixes it).
  if (typeof sameBuild !== 'function') { showLoadError(); return; }
  renderExtra();
  renderLatest();
  followBadge();
  const section = $('pt-page');
  if (section && section.classList) section.classList.toggle('pt-searching', Boolean(query));
  const box = $('pt-results'), ready = Boolean(currentRows && pastRows && (registerNames || namesFailed));
  $('loading').hidden = !query || ready || !$('load-error').hidden;
  if (!query || !ready) { box.innerHTML = ''; $('pt-more-row').hidden = true; return; }
  // A card says what the current list and the earlier list say together, and the count above it comes from the summary: from different builds, no card.
  if ([pastBuild, summary].some(other => other && !sameBuild(currentBuild, other))) {
    box.innerHTML = `<article class="pt-card pt-notfound">${stateLine(copy[language].mixedBuild)}<p class="pt-next">${esc(copy[language].ptNotFoundNext)}</p></article>`;
    $('pt-more-row').hidden = true;
    return;
  }
  const words = wordDoc && sameBuild(currentBuild, wordDoc) ? wordDoc : null, groups = wordGroups(query, words);
  let items = answerFor(query, currentRows, pastRows, registerNames, pastFailed);
  if (items.length === 1 && items[0].state === 'vnrnotfound') {
    const vnr = typedNumber(query), pack = numberPacks.get(vnr);
    askNumber(vnr);
    if (pack === undefined) { $('loading').hidden = false; box.innerHTML = ''; $('pt-more-row').hidden = true; return; }
    if (pack) items = [numberRow(vnr, pack)];
  }
  // Cards never wait for the everyday words, nor does an answer without the name index. Another answer without a card does, because the text can be such a word; a number cannot.
  if (wordsLoading && registerNames && !typedNumber(query) && !items.some(item => item.e)) { $('loading').hidden = false; box.innerHTML = ''; $('pt-more-row').hidden = true; return; }
  const note = namesFailed && !registerNames ? `<p class="pt-note">${esc(copy[language].ptNamesLimited)}</p>` : '';
  // A name that was never on the list has the page behind its own row.
  // The typed name of a substance has its page above the results, by its name, unless its own row already links there.
  const named = typedSubstance(query, registerNames), own = named && !(items.length === 1 && items[0].state === 'registered' && items[0].e.atc === named.atc);
  const page = own ? substanceHref(named.atc) : items.some(item => ['shortage', 'notlisted'].includes(item.state)) ? pageFor(items, registerNames) : '';
  const all = page ? `<p class="pt-all"><a href="${esc(page)}">${esc(own ? copy[language].ptPacksOf(named.name) : copy[language].sbAll)}</a></p>` : '';
  if (groups.length) {
    // The medicines behind the word come first. Medicine names that begin with it ("cold", Coldrex) stay under a fold.
    const names = items.filter(item => item.e), t = copy[language], count = found => new Set(found.map(({e}) => fold(e.base || e.name))).size;
    box.innerHTML = (groups.length > 1 ? choiceMarkup(t.ptWordWhich, groups.map(groupTitle)) : groupMarkup(groups[0], words))
      + (names.length ? `<details class="rs-more pt-named"><summary>${esc(t.ptWordNames(count(names), count(names.filter(item => item.state === 'shortage'))))}</summary>${note}${all}${resultsMarkup(names, false)}</details>` : '') + sourceLine();
    $('pt-more-row').hidden = true;
    return;
  }
  // A typed word that is not a name and not quite a word of a group: the near groups are offered with the near names.
  const labels = items.length === 1 && ['suggest', 'notfound', 'unchecked'].includes(items[0].state) ? suggestedLabels(items[0].labels || [], nearGroups(query, words)) : [];
  if (labels.length) items = [{state: 'suggest', labels}];
  const down = !words && items.length === 1 && ['suggest', 'notfound'].includes(items[0].state) ? `<p class="pt-note">${esc(copy[language].ptWordsDown)}</p>` : '';
  box.innerHTML = note + down + all + resultsMarkup(items.slice(0, shown));
  $('pt-more-row').hidden = shown >= items.length;
}
function readQuery(text, fromSubmit) {
  const next = String(text || '').trim().slice(0, 100);
  if (next !== query) shown = SHOWN;
  query = fromSubmit || next.length >= 2 ? next : '';
  try { const url = new URL(location.href); if (query) url.searchParams.set('q', query); else url.searchParams.delete('q'); history.replaceState(null, '', url); } catch (_) {}
  if (query) ensureNames();
  render();
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'index') {
  const input = $('q');
  input.value = queryFromUrl(location.search);
  query = input.value.trim();
  $('pt-form').addEventListener('submit', e => { e.preventDefault(); clearTimeout(typing); readQuery(input.value, true); input.blur(); $('pt-results').scrollIntoView({block: 'nearest'}); });
  input.addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(() => readQuery(input.value, false), 350); });
  $('pt-more').addEventListener('click', () => { shown += SHOWN; render(); });
  // A "Did you mean" name searches for that name.
  $('pt-results').addEventListener('click', e => {
    const button = e.target.closest && e.target.closest('[data-pt-query]');
    if (button) { input.value = button.dataset.ptQuery; clearTimeout(typing); readQuery(input.value, true); }
  });
  start(render);
  window.addEventListener('storage', e => { if (e.key === null || e.key === FOLLOW_KEY) { unsavedChanges = null; followBadge(); } });
  window.addEventListener('focus', followBadge);
  if (query) ensureNames();
  loadCurrent().then(d => { currentBuild = d; currentRows = relevant(d.events); snapshotDate = d.snapshot_date; renderChrome(d); render(); }).catch(showLoadError);
  checkFollowed();   // after loadCurrent() has started: the check shares that request for the build time and makes none of its own
  loadSummary().then(d => { summary = d; if (!chromeData) renderChrome(d); render(); }).catch(() => {});
  fetchJson('week.json').then(w => { week = w; renderExtra(); }).catch(() => {});
  loadRemoved().then(d => { pastBuild = d; pastRows = d.events || []; render(); }).catch(() => { pastRows = []; pastFailed = true; render(); });
  markReady();
}
