// Shared code for every page: search, dates, form pictograms, the package card, filters, the timeline model and page set-up.
// The copy lives in i18n.js, one script per page builds on this file.
const $ = id => document.getElementById(id);
const esc = value => String(value || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// A medicine name for a heading, card or row: on a phone (under 641 px) a line may break after a slash ("Efavirenz/Emtricitabine/Tenofovir"), so a long name breaks at its parts, not inside a word. The span is hidden from 641 px, so a wide layout wraps as before. Same text, same escaping; <wbr> adds no character.
const nameHtml = value => esc(value).replace(/\//g, '/<span class="sb"><wbr></span>');
const queryFromUrl = search => { try { return (new URLSearchParams(search).get('q') || '').trim().slice(0,100); } catch (_) { return ''; } };
// A list holds every spelling the register writes for one substance: without the others, a search could say "not on the list" while a package under another spelling is on it.
const aliases = {parasetamoli:'paracetamol', ibuprofeeni:'ibuprofen', insuliini:'insulin', asetyylisalisyylihappo:'acetylsalicylic acid', amoksisilliini:'amoxicillin', atsitromysiini:'azithromycin', doksisykliini:'doxycycline', metformiini:'metformin', atorvastatiini:'atorvastatin', simvastatiini:'simvastatin', rosuvastatiini:'rosuvastatin', amlodipiini:'amlodipine', bisoprololi:'bisoprolol', metoprololi:'metoprolol', propranololi:'propranolol', losartaani:'losartan', kandesartaani:'candesartan', enalapriili:'enalapril', ramipriili:'ramipril', furosemidi:'furosemide', spironolaktoni:'spironolactone', varfariini:'warfarin', apiksabaani:'apixaban', rivaroksabaani:'rivaroxaban', klopidogreeli:'clopidogrel', omepratsoli:'omeprazole', pantopratsoli:'pantoprazole', esomepratsoli:'esomeprazole', levotyroksiini:'levothyroxine', prednisoloni:'prednisolone', hydrokortisoni:'hydrocortisone', deksametasoni:'dexamethasone', salbutamoli:'salbutamol', budesonidi:'budesonide', formoteroli:'formoterol', setiritsiini:'cetirizine', loratadiini:'loratadine', desloratadiini:'desloratadine', sertraliini:'sertraline', sitalopraami:'citalopram', essitalopraami:'escitalopram', fluoksetiini:'fluoxetine', venlafaksiini:'venlafaxine', duloksetiini:'duloxetine', mirtatsapiini:'mirtazapine', amitriptyliini:'amitriptyline', diatsepaami:'diazepam', oksatsepaami:'oxazepam', tematsepaami:'temazepam', tsolpideemi:'zolpidem', melatoniini:'melatonin', tramadoli:'tramadol', kodeiini:'codeine', morfiini:'morphine', oksikodoni:'oxycodone', gabapentiini:'gabapentin', pregabaliini:'pregabalin', levetirasetaami:'levetiracetam', lamotrigiini:'lamotrigine', karbamatsepiini:'carbamazepine', metotreksaatti:'methotrexate', allopurinoli:'allopurinol', diklofenaakki:'diclofenac', naprokseeni:'naproxen', ketoprofeeni:'ketoprofen', finasteridi:'finasteride', tamsulosiini:'tamsulosin', metronidatsoli:'metronidazole', flukonatsoli:'fluconazole', nitrofurantoiini:'nitrofurantoin', siprofloksasiini:['ciprofloxacin','ciprifloxacin'], klindamysiini:'clindamycin', fenoksimetyylipenisilliini:'phenoxymethylpenicillin', asikloviiri:'aciclovir', valasikloviiri:'valaciclovir', ondansetroni:'ondansetron', metoklopramidi:'metoclopramide', glargiini:'insulin glargine', insuliiniglargiini:'insulin glargine', glargininsuliini:'insulin glargine', tyroksiini:'levothyroxine', natriumlevotyroksiini:'levothyroxine', valproaatti:'valproate', natriumvalproaatti:'sodium valproate', litiumkarbonaatti:'lithium carbonate', 'c-vitamiini':'ascorbic acid', 'd-vitamiini':['cholecalciferol','colecalciferol'], kolekalsiferoli:['cholecalciferol','colecalciferol'], colecalciferol:['cholecalciferol','colecalciferol'], cholecalciferol:['cholecalciferol','colecalciferol'], simetikoni:['simethicone','simeticone'], simeticone:['simethicone','simeticone'], simethicone:['simethicone','simeticone'], glyseryylitrinitraatti:['glyceryl trinitrate','glycerol trinitrate'], nitroglyseriini:['glyceryl trinitrate','glycerol trinitrate'], skopolamiini:['scopolamine','hyoscine hydrobromide']};
// Folded text is kept, because the name index is searched with tens of thousands of entries on every search.
const foldCache = new Map();
const fold = s => {
  const text = String(s || '');
  let folded = foldCache.get(text);
  if (folded === undefined) { folded = text.toLocaleLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,''); if (foldCache.size < 100000) foldCache.set(text, folded); }
  return folded;
};
// Page numbers for a long list: at most seven slots, "…" for a gap; the first and last page, the current page and its neighbours always show.
const pageCount = (total, size) => Math.max(1, Math.ceil(total / size));
const clampPage = (page, pages) => Math.min(Math.max(Math.trunc(page) || 1, 1), pages);
// The page number in the address (?page=3): read it, and write it back without touching other parameters. Page 1 leaves no parameter.
const pageFromUrl = (search, pages = Infinity) => { try { const v = new URLSearchParams(search).get('page'); return clampPage(/^\d{1,9}$/.test(v || '') ? Number(v) : 1, pages); } catch (_) { return 1; } };
function pageToUrl(search, page) {
  const params = new URLSearchParams(search);
  if (page > 1) params.set('page', String(page)); else params.delete('page');
  const text = params.toString();
  return text ? '?' + text : '';
}
// The EU critical medicines page state in the address: ?q=text&match=type&status=when&page=3. Defaults are left out; a value that is not allowed falls back to its default.
function listFromUrl(search, allowed) {
  let p; try { p = new URLSearchParams(search); } catch (_) { p = new URLSearchParams(''); }
  const pick = (key, list) => list.includes(p.get(key)) ? p.get(key) : '';
  return {q: (p.get('q') || '').trim().slice(0, 100), match: pick('match', allowed.match), status: pick('status', allowed.status), page: pageFromUrl(search)};
}
function listToUrl(search, state) {
  const params = new URLSearchParams(search);
  for (const [key, value] of [['q', (state.q || '').trim().slice(0, 100)], ['match', state.match], ['status', state.status], ['page', state.page > 1 ? String(state.page) : '']]) {
    if (value) params.set(key, value); else params.delete(key);
  }
  const text = params.toString();
  return text ? '?' + text : '';
}
function pageNumbers(current, pages) {
  if (pages <= 7) return Array.from({length: pages}, (_, i) => i + 1);
  if (current <= 4) return [1, 2, 3, 4, 5, '…', pages];
  if (current >= pages - 3) return [1, '…', pages - 4, pages - 3, pages - 2, pages - 1, pages];
  return [1, '…', current - 1, current, current + 1, '…', pages];
}
// Strengths are stored with decimal points; Finnish readers write and search "2,5".
// Strengths are raw register wording. Finnish readers get a decimal comma; English readers get the Finnish words translated (the same words as STRENGTH_WORDS in scripts/packs.py; "D-potenssia", "RI" and "resepti / muut itsehoito" have no sure English word and stay). A number and its unit never break apart.
const strengthWords = {tuntia:'hours', tunti:'hour', annosta:'dose', annos:'dose', mikrog:'microg', 'yksikköä':'units', 'yksikkö':'unit', vuorokautta:'day', vuorokausi:'day',
  mikrogrammaa:'microg', mikrol:'microl', mikrolitra:'microlitre', mikromol:'micromol', milj:'million', miljoona:'million', miljoonaa:'million', ky:'IU', ja:'and',
  suihke:'spray', inhalaatio:'inhalation', painallus:'actuation', 'käyttökerta':'actuation', pumpun:'pump', tippa:'drop', vapautunut:'delivered',
  solua:'cells', soluja:'cells', 'elinkykyisiä':'viable', solupalloa:'spheroids', mikropalloa:'microspheres', viruspartikkelia:'viral particles', vektorigenomia:'vector genomes', genomikopiota:'genome copies',
  hepariini:'heparin', glukoosi:'glucose', kalsium:'calcium', kalium:'potassium', fosfaatti:'phosphate'};
const strengthWord = new RegExp(`(?<![\\p{L}])(?:milj\\.\\s*|(?:${Object.keys(strengthWords).sort((a, b) => b.length - a.length).join('|')})(?![\\p{L}]))`, 'giu');
function strengthText(e) {
  let text=String(e.strength || '').replace(/\s+/g,' ').trim();
  text = language === 'fi' ? text.replace(/(\d)\.(?=\d)/g,'$1,') : text.replace(/(?<=\d )h(?![\p{L}])/gu,'hours').replace(/(?<=\d)(?=milj)/gi,' ').replace(strengthWord, w => strengthWords[w.toLowerCase()] || (/^milj\./i.test(w) ? 'million ' : w));
  return text.replace(/(\d) (?=[\p{L}%µ])/gu,'$1\u00a0');
}
const plainText = s => String(s || '').replace(/\u00a0/g,' ').toLocaleLowerCase();
// A strength as shown and, in English, also in the register's words, because the names keep those, and so does the pack text of an earlier build.
const strengthsHeld = (e, strength) => [strength, ...(language === 'fi' ? [] : [String(e.strength).replace(/\s+/g, ' ').trim()])].map(plainText);
// The strength to show next to a name or pack: nothing when the pack label already starts with it ("10 mg + 2 ml").
function strengthShown(e) {
  const strength=strengthText(e), pack=plainText(packText(e));
  return !strength || strengthsHeld(e, strength).some(own => pack.startsWith(own) && !/^[\p{L}\d.,]/u.test(pack.slice(own.length))) ? '' : strength;
}
// The name with the strength, unless the name has it already, as shown or in the register's words.
function nameWithStrength(e) {
  const name=e.name || '', strength=strengthShown(e);
  return !strength || strengthsHeld(e, strength).some(s => plainText(name).includes(s)) ? name : `${name} ${strength}`.trim();
}
const foldNumbers = s => s.replace(/(\d),(?=\d)/g,'$1.');
const NUMBER = /^\d+(?:\.\d*)?$/;
// Endings of a Finnish word in -i after its stem: nominative, partitive, genitive, essive, translative, illative, inessive, elative, adessive, ablative, allative; plural nominative, genitive, partitive.
const FI_ENDINGS = ['i','ia','in','ina','iksi','iin','issa','ista','illa','ilta','ille','it','ien','eja','eina'];
// Aliases for names the register does not write (its Finnish name for insulin glargine is "glargininsuliini"); they take only these endings.
const STRICT_ALIASES = ['glargiini', 'insuliiniglargiini', 'glargininsuliini'];
// The folded alias keys and the terms of a word do not depend on the package, so they are made once, not for every package (the name index is searched with tens of thousands of entries).
const ALIAS_KEYS=Object.keys(aliases).map(fi=>[fold(fi),fi]), termCache=new Map();
// A Finnish word with its ending ("parasetamolia") finds the alias of its stem; when several aliases fit, the longest one wins, so "insuliiniglargiini" does not also mean "insuliini".
function termsFor(word) {
  if (word.length<3 || word.includes(' ')) return [word];
  if (termCache.has(word)) return termCache.get(word);
  const keys=ALIAS_KEYS, stemOf=([key])=>word.startsWith(key.slice(0,-1)), longest=Math.max(0,...keys.filter(stemOf).map(([key])=>key.length));
  // The aliases of STRICT_ALIASES take the Finnish endings only; a word that starts with their stem and has another tail finds nothing, not the shorter alias.
  const inflected=([key,fi])=>stemOf([key]) && key.length===longest && (!STRICT_ALIASES.includes(fi) || FI_ENDINGS.includes(word.slice(key.length-1)));
  const terms=[word, ...keys.filter(k=>k[0].startsWith(word) || inflected(k)).flatMap(([,fi])=>[].concat(aliases[fi]).map(fold))];
  termCache.set(word, terms);
  return terms;
}
// ---- The list search. Both the typed text and the fields pass through searchText, so only spacing differs from the raw text: any space is one space, a spaced
// thousands number is one number ("100 000" is "100000"), a number and its unit are one word ("5 mg" is "5mg"), and "2,5" is "2.5".
const SEARCH_UNITS = String.raw`(?:mikrogrammaa|mikromol|mikrog|mikrol|mcg|µg|milj|mmol|meq|miu|mu|mbq|mg|microg|microl|micromol|million|hours|hour|dose|units|unit|gbq|g|kbq|kg|kiu|ky|ml|l|iu|u|yksikkoa|yksikko|yks|tuntia|tunti|annosta|annos|h|%)(?![a-z])`;
const UNIT_GAP = new RegExp(String.raw`(\d) (?=${SEARCH_UNITS})`, 'g');
const searchCache = new Map();
function searchText(s) {
  let text = searchCache.get(s);
  if (text === undefined) {
    text = foldNumbers(fold(s)).replace(/\s+/g, ' ').replace(/(?<![\d.])\d{1,3}(?: \d{3})+(?![\d.])/g, n => n.replace(/ /g, '')).replace(UNIT_GAP, '$1');
    if (searchCache.size < 100000) searchCache.set(s, text);
  }
  return text;
}
// Is the term in the text? A term that starts with a number must not start inside a longer number ("5mg" is not in "25mg" or "2.5mg"). A number with a unit
// also finds a number that shares the unit ("5mg" in "5 / 160mg") or has "anti-Xa" before it, and "g" is never the start of "GBq".
const termPatterns = new Map(), UNIT_FIRST = new RegExp('^' + SEARCH_UNITS.replace('(?![a-z])', ''));
function textHas(text, term) {
  if (!/^\d/.test(term)) return text.includes(term);
  let pattern = termPatterns.get(term);
  if (!pattern) {
    const escape = x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), [, number, rest] = term.match(/^(\d+(?:\.\d+)?)(.*)$/s);
    const shared = UNIT_FIRST.test(rest) ? String.raw`(?:\s*[/+–-]\s*\d+(?:\.\d+)?)*\)?\s*(?:anti-xa\s+)?` : '';
    pattern = new RegExp(String.raw`(?<!\d)(?<!\d\.)` + escape(number) + shared + escape(rest) + (rest.endsWith('g') ? '(?!bq)' : ''));
    if (termPatterns.size > 1000) termPatterns.clear();
    termPatterns.set(term, pattern);
  }
  return pattern.test(text);
}
// Whether a typed word is a word of a form ("tabletit", "prolonged-release", "kalvopäällysteinen,"): the text of the form has the word without its ending, which is the last four letters of a long
// word. Finnish forms are compounds, so the beginning alone is not enough: "oraalisuspensio" is not "oraaliliuos". A word shorter than five letters says too little.
const formStem = word => { const letters = fold(word).replace(/[,.;]+$/, ''); return letters.slice(0, Math.max(6, letters.length - 4)); };
const formHas = (form, word) => /^\p{L}[\p{L}/-]{4,}$/u.test(fold(word).replace(/[,.;]+$/, '')) && fold(form).includes(formStem(word));
// Everyday words for a form, without accents: [the typed word, the Finnish form that it stands for, a form that is shown after it]. A cartridge often goes into a pen that is used again, so "kynä" shows both,
// and the visitor compares with the box. A pill is swallowed: capsules for inhalation and vaginal tablets are not meant.
const FORM_WORDS = [
  [/^(?:kyn(?:a|at|aa|an|alla|ia)|pens?)$/, /esitaytetty (?:kyna|injektori)/, /sylinteriampulli/],
  [/^(?:(?:slow|sustained|extended|prolonged|controlled)[ -]release|long[ -]acting|xr|sr|retard|pitkavaikuttei\p{L}+|hitaasti vapautu\p{L}+)$/u, /depot(?!laa)|saadellysti vapauttava/],
  [/^(?:pills?|piller\p{L}+)$/u, /^(?!.*(?:inhalaatio|ematin)).*(?:tablet|bletti|kapsel)/],
  [/^(?:tab|tabs|tabl|tabu|tabut|tabuja)$/, /^(?!.*ematin).*(?:tablet|bletti)/],
  [/^(?:caps?|kaps)$/, /kapsel/],
  [/^(?:patches)$/, /laastari/],
  [/^(?:tippa|tippoja)$/, /tipat/],
  [/^(?:inhalers?|puffers?|(?:astma|hengitys)?pii(?:ppu|ppua|pun|put))$/, /inhalaatio(?:jauhe|sumute)/, /inhalaationeste/],
  [/^suihk(?:e|etta|een|eet)$/, /sumute/],
  [/^(?:rasva|rasvaa|rasvat|salva|salvaa)$/, /voide(?!sukka)/],
  [/^(?:suppo|suppoja|supot)$/, /perapuikko/],
  [/^(?:gums?|purkka|purkkaa|purkat)$/, /purukumi/],
  [/^(?:mikstuura|mikstuuraa)$/, /oraaliliuos|oraalisuspensio|siirappi/]
];
const FORM_PHRASE = /(?<!\S)(?:(?:slow|sustained|extended|prolonged|controlled) +release|long +acting|hitaasti +vapautu\p{L}+)(?=[,;]?(?:\s|$))/giu;
// The words of a text, with "slow release" as one.
const formTokens = text => text.replace(FORM_PHRASE, phrase => phrase.replace(/ +/g, '\u0001')).split(/\s+/).map(word => word.replace(/\u0001/g, ' ')).filter(Boolean);
const isFormWord = word => FORM_WORDS.some(([said]) => said.test(fold(word).replace(/[.,;]+$/, '')));
// 1 when the everyday word stands for the form (its Finnish text, by `fold`), 2 when the form is shown after it, else 0.
const formSaid = (form, word) => { const row = FORM_WORDS.find(([said]) => said.test(fold(word).replace(/[.,;]+$/, ''))); return !row ? 0 : row[1].test(form) ? 1 : row[2] && row[2].test(form) ? 2 : 0; };
// The pack size in a typed text ("Ketipinor 200 mg 100 tablettia"): {text without it, said, key: as packKey writes it, word: that of the form, volume: 'ml', 'g' or '', sure}, or null. A word that also names the form stays in
// the text. A number alone is a pack size only at the end, after a strength with its unit. "50 mg / 2 ml" and "10 mg + 2 ml" are strengths. `sure`: "100 tablettia" is
// always a number of tablets, "400 tabletti" is a strength (false), and "100 tablets" can be either (null).
const PACK_COUNT = /(?<![\p{L}\d.,/+])(?<![/+]\s*)((?:\d+\s*[x×]\s*)*\d{1,4})\s*(?:(kpl|kappaletta|pcs?|pieces?|annosta|annos|doses?|suihketta|sprays?)|((?:depot|entero|puru|pore)?tabl\p{L}*|tabs?|pills?|piller\p{L}+|pens?|kyn(?:ä|ää|iä)|(?:depot|entero)?kaps\p{L}*|caps\p{L}*|(?:depot)?laastari\p{L}*|patch(?:es)?|annospuss\p{L}*|sachets?|peräpuikkoa?|suppositor\p{L}*|(?:lääke)?purukum\p{L}*|purkka\p{L}*|gums?))(?![\p{L}\d/])\.?/iu;
const PACK_VOLUME = /(?<![\p{L}\d.,/+])(?<![/+]\s*)((?:\d+\s*[x×]\s*)*\d+(?:[.,]\d+)?\s*(?:ml|l|gr?))(?![\p{L}\d])(?!\s*\/)/giu;
const PACK_ALONE = /(?<=(?:\d\s*(?:mg|g|mikrog|mcg|µg|ml|iu|ky|u|yksikköä|yksikkö|yks\.?|units?|mmol)|\/\s*(?:ml|g|h|dose|annos)|%)\s+)((?:\d+\s*[x×]\s*)*\d{1,4})$/iu;
const packKey = text => fold(text).replace(/\s+/g, '').replace(/×/g, 'x').replace(/,/g, '.').replace(/(?<=\d)\p{L}+$/u, unit => /^(?:ml|l|gr?)$/.test(unit) ? unit.replace('gr', 'g') : '');
let packTyped = [null, null];
function typedPack(query) {
  if (packTyped[0] === query) return packTyped[1];
  const text = String(query).trim(), count = text.match(PACK_COUNT), volumes = [...text.matchAll(PACK_VOLUME)], volume = count ? null : volumes.at(-1), alone = count || volume ? null : text.match(PACK_ALONE), m = count || volume || alone;
  const rest = m ? `${text.slice(0, m.index)} ${(count && count[3]) || ''} ${text.slice(m.index + m[0].length)}`.replace(/\s+/g, ' ').replace(/ ?[,;](?=\s|$)/g, '').trim() : '';
  packTyped = [query, /\p{L}/u.test(rest) ? {text: rest, said: m[0].trim(), key: packKey(count ? m[1] : m[0]), word: (count && count[3]) || '', volume: volume ? (/l$/i.test(volume[1]) ? 'ml' : 'g') : '',
    sure: !count || !count[3] || /[aä]$/i.test(count[3].replace(/^(?:kynä|purkka)$/i, '')) || (/(?:tabletti|tabletit|kapselit?|laastarit?|pillerit?)$/i.test(count[3]) ? false : null)} : null];
  return packTyped[1];
}
// The package number of a text that is only that, as it is on a box or on a page ("371305", "37 13 05", "VNR 371305"), or ''.
const numberTyped = text => /^(?:vnr[\s.:-]*)?\d(?:[\s-]?\d){5}$/i.test(text) ? text.replace(/\D/g, '') : '';
// A pack size is read only when the whole text finds nothing, and then the package must have it.
// The whole title of the medicine page finds its packages, in both languages: a title like "Macrogol, combinations" is in no other field. The page shows it with a brand too ("Prasugrel (Efient)"). A part of it is searched like any other text.
// What is typed after the title (a strength, a name) has to be in the package itself. A sign that joins another substance ("+", "/") begins another title.
function searchMatches(e, query) {
  const [fi, en, brand] = e.page_names || [], typed = searchText(query.trim());
  if (fi && [fi, en].flatMap(name => brand ? [`${name} (${brand})`, name] : [name]).map(searchText).some(title => typed === title
    || (typed.startsWith(title) && /^(?:, ?| )[\p{L}\d(]/u.test(typed.slice(title.length)) && textMatches(e, typed.slice(title.length).replace(/^[, ]+/, ''), true)))) return true;
  if (textMatches(e, query)) return true;
  const pack = typedPack(query), labels = [e.pack_label?.fi, e.pack_label?.en, e.pack].filter(Boolean);
  if (pack && labels.some(text => packKey(text) === pack.key) && textMatches(e, pack.text)) return true;
  const keys = labels.map(plainPack).filter(key => PACK_AMOUNT.test(key));
  return typedEnds(query).some(([head, end]) => keys.includes(end) && textMatches(e, head));
}
// A pack text that is not a number of tablets or millilitres ("500 IU + 2,5 ml", "100 U"), typed after the name just as the row shows it: every beginning of the text with the rest of it. The rest has to be the whole pack
// text of the package; only spaces, the decimal mark, "×" for "x" and a comma before it (the site itself writes "Nuwiq 500 IU, 500 IU + 2.5 ml") can differ. A count or a volume is left to typedPack: a "100" alone is more likely a strength ("Ketipinor 100"). What stands before "x", "/" or "+" belongs
// to the amount after it, so "5 x 100 U" is not read as "100 U".
const PACK_AMOUNT = /[+()/]|\d(?:mg|mikrog|iu|ky|u|microg|microl|mikrol)(?![a-z])/, PACK_OPEN = /(?:[/+×–-]|(?:^|[\s\d])x)$/i;
// Two numbers with a space between them stay two: "50 0 IU" is not "500 IU".
const plainPack = text => searchText(text).replace(/(?<!\d)\s+|\s+(?!\d)/g, '').replace(/×/g, 'x');
let endsTyped = [null, []];
function typedEnds(query) {
  if (endsTyped[0] !== query) {
    const words = String(query).trim().split(/\s+/).slice(0, 40);
    endsTyped = [query, words.slice(1).map((_, i) => [words.slice(0, i + 1).join(' ').replace(/\s*[,;]$/, ''), plainPack(words.slice(i + 1).join(' '))]).filter(([head, end]) => /^[(\d]/.test(end) && !PACK_OPEN.test(head))];
  }
  return endsTyped[1];
}
// `rest`: the text is what follows a title that has matched, so a number alone in it is a whole number, as beside any other word.
function textMatches(e, query, rest = false) {
  const number = numberTyped(query.trim());
  if (number && packageMatches(e, number)) return true;
  const q=searchText(query.trim());
  const fields=[e.name,e.strength,strengthText(e),e.substances,e.atc,e.Company,e.NordicArticleNumber].map(x=>searchText(x));
  // substance_fi: the Finnish names of the package's active substances (scripts/build.py). A name matches from its start (typing), or in a Finnish case form ("galantamiinia", "galantamiinin", "galantamiinilla"); no other tail, and never inside another word. It finds packages only; it says nothing about supply.
  const fiWords=fold(e.substance_fi).split(' ').filter(Boolean);
  const fiStem=word=>word.length>=3 && !word.includes(' ') && fiWords.some(w=>w.startsWith(word) || (w.endsWith('i') && word.startsWith(w.slice(0,-1)) && FI_ENDINGS.includes(word.slice(w.length-1))));
  if (!(rest && NUMBER.test(q)) && (fiStem(q) || fields.some(x=>termsFor(q).some(term=>textHas(x,term))))) return true;
  // Several words match across fields, so "apixaban 5 mg" finds the 5 mg packs of Apixaban Sandoz.
  const words=formTokens(q).map(word=>word.replace(/^(\d+),$/,'$1.'));
  const unitIn=word=>unitReadings(normalizeStrength(e.strength), normalizeStrength(word)).some(([have, typed])=>textHas(have,typed));
  if (words.length < 2 && !rest) return unitIn(q);
  // The first group of a spaced thousands number stays a number of its own too, so "Nystatin 100" still finds "100 000 IU/ml" while it is typed.
  const heads=foldNumbers(fold(e.strength)).match(/(?<![\d.]|\d\s)\d{1,3}(?=\s\d{3}(?!\d))/g) || [];
  const text=[...fields, ...heads].join('\n');
  // A number matches whole numbers only, so "5" does not match "2.5" or "50"; a trailing point allows "2," while typing.
  const own=word=>NUMBER.test(word) ? new RegExp(String.raw`(?<![\d.])` + word.replace('.', String.raw`\.`) + (word.endsWith('.') ? '' : String.raw`(?!\d|\.\d)`)).test(text) : fiStem(word) || termsFor(word).some(term=>textHas(text,term)) || unitIn(word);
  // A word for the form ("ketiapiini 25 mg tabletit", "quetiapine capsules") matches the form or the pack text the row shows by its first six letters, so the ending does not matter.
  // It counts only beside a word or a number of the medicine itself, and the package must have that form. A short word ("kova", "in") counts beside a longer one of the form, or as its whole name ("Gel").
  const names=noticeForm(e).form, form=[e.form, e.form && formText(e.form), ...names, e.pack_label?.fi, e.pack_label?.en].join(' '), long=words.some(word=>formHas(form, word));
  const bare=word=>word.replace(/[,.;]+$/, ''), isForm=word=>formHas(form, word) || formSaid(fold(names[0] || e.form), word) > 0 || (long ? fold(names.join(' ')).split(/[^\p{L}]+/u) : names.map(fold)).includes(bare(word));
  return words.every(word=>own(word) || isForm(word)) && words.some(own);
}
// The phone's language setting: the first language of the list that the site has (Finnish or English); English when it has none. A saved choice wins over it.
function detectLanguage(nav) {
  const list = nav && Array.isArray(nav.languages) && nav.languages.length ? nav.languages : [nav && nav.language];
  const found = list.map(l => String(l || '').toLowerCase().split('-')[0]).find(l => l === 'fi' || l === 'en');
  return found || 'en';
}
// Typing mistakes: the edit distance (insert, delete, change, or swap of two neighbours) between two words, or max+1 when it is above max.
function editDistance(a, b, max) {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prev2 = null, prev = Array.from({length: b.length + 1}, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const row = [i];
    for (let j = 1; j <= b.length; j++) {
      row[j] = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (prev2 && i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j], prev2[j - 2] + 1);
    }
    prev2 = prev; prev = row;
  }
  return prev[b.length];
}
// ---- Labels: a typed name with an optional strength ("Panadol 500 mg"), and tolerant matching on names.
// ONE function writes strength text in a single form: normalizeStrength. The register's strengths (the name index and the packages of the lists) and the typed text all pass through it, so
// "50 mg/g", "50mg/g" and "50 MG / G" are one strength, and so are "0.03 mg / 3 mg" and "0,03mg/3mg" and "0.3 mg/annos" and "0.3MG/ANNOS": case, spaces, decimal comma or point and the spelling of a unit (UNIT_SPELLINGS and WORD_SPELLINGS: the micro sign, and the English words the page shows) and last zeros ("2.10 mg") are the only differences it removes.
// A strength matches exactly (same numbers, same units, but see unitReadings for the typed word "yksikköä") or not at all; a number without a unit ("400") matches the first number of a strength ("400 mg") and nothing longer ("4" does not match "400 mg" or "2.5 mg").
// One spelling for the units a strength can be written with: Fimea's words, the English words strengthText shows and the micro sign. Takes folded text.
const UNIT_SPELLINGS = [[/[µμ]g/g, 'mikrog'], [/(?<![a-z])(?:mcg|microg|mikrogrammaa)(?![a-z])/g, 'mikrog'], [/(?<![a-z])(?:tuntia|tunti|hours|hour)(?![a-z])/g, 'h'], [/(?<![a-z])(?:annosta|annos|dose)(?![a-z])/g, 'annos'], [/(?<![a-z])(?:yksikkoa|yksikko|units|unit)(?![a-z])/g, 'yksikko'], [/(?<![a-z])(?:vuorokautta|vuorokausi|day)(?![a-z])/g, 'vrk']];
// The other words of strengthWords, folded: the English one, or a second Finnish one, reads as the first. One pattern for all, because the name index has thousands of strengths.
// It runs when the spaces are gone, so words that stood side by side are read as one run ("pumpunkayttokerta", "miljoonaaky"); a run that has any other letters stays as it is.
const WORD_SPELLINGS = new Map([['mikrol', 'microl'], ['mikrolitra', 'microlitre'], ['mikromol', 'micromol'], ['milj', 'milj.', 'miljoonaa', 'miljoona', 'million'], ['iu', 'ky'], ['ja', 'and'], ['annos', 'annosta', 'dose'], ['yksikko', 'yksikkoa', 'units', 'unit'], ['mikrog', 'microg'], ['mg'], ['ml'], ['l'], ['mmol'], ['ha'], ['cd'], ['per'], ['suihke', 'spray'], ['inhalaatio', 'inhalation'],
  ['painallus', 'kayttokerta', 'actuation'], ['pumpun', 'pump'], ['tippa', 'drop'], ['vapautunut', 'delivered'], ['solua', 'soluja', 'cells'], ['elinkykyisia', 'viable'], ['solupalloa', 'spheroids'], ['mikropalloa', 'microspheres'],
  ['viruspartikkelia', 'viral particles'], ['vektorigenomia', 'vector genomes'], ['genomikopiota', 'genome copies'], ['hepariini', 'heparin'], ['glukoosi', 'glucose'], ['kalsium', 'calcium'], ['kalium', 'potassium'], ['fosfaatti', 'phosphate']]
  .flatMap(words => words.map(word => [word.replace(' ', ''), words[0]])));
const WORD = [...WORD_SPELLINGS.keys()].sort((a, b) => b.length - a.length).map(w => w.replace('.', '\\.')).join('|'), ONE_WORD = new RegExp(WORD, 'g'), WORD_RUN = new RegExp(`(?<![a-z])(?:${WORD})+(?![a-z])`, 'g');
const canonWords = s => s.replace(WORD_RUN, run => run.replace(ONE_WORD, w => WORD_SPELLINGS.get(w)));
const canonUnits = s => UNIT_SPELLINGS.reduce((text, [from, to]) => text.replace(from, to), s);
// "2.10 mg" is the number 2.1 and "1.0 mg" is 1, as `strength_signature` of scripts/research.py reads it. Three decimals stay: "10,000" can be ten thousand.
// Kept like fold: the name index has the same strengths thousands of times.
const strengthCache = new Map();
const normalizeStrength = s => {
  let key = strengthCache.get(s);
  if (key === undefined) { key = foldNumbers(canonWords(canonUnits(fold(s)).replace(/\s+/g, ''))).replace(/(?<![\d.])(\d+)\.(\d{1,2})(?![\d.])/g, (_, whole, part) => { const rest = part.replace(/0+$/, ''); return rest ? `${whole}.${rest}` : whole; }); if (strengthCache.size < 100000) strengthCache.set(s, key); }
  return key;
};
// A typed text is split into the words of a name and a strength at every word: the first k words are the name and the rest is the strength (the strength of a homeopathic product
// is text, "D6, 12, 30", and "0.3 mg/annos" has a unit nobody listed, so no list of units or digits is used). An entry matches when one split matches it.
// `words` and `strength` are the split at the first word that starts with a digit, used to suggest names; the whole text is the name when there is none.
function parseLabel(query) {
  const tokens = fold(String(query || '').trim()).split(/\s+/).filter(Boolean);
  const parts = [];
  if (tokens.length && /^\d/.test(tokens[0])) parts.push({words: [], strength: normalizeStrength(tokens.join(' '))});
  for (let k = 1; k <= tokens.length; k++) parts.push({words: tokens.slice(0, k), strength: normalizeStrength(tokens.slice(k).join(' '))});
  const at = tokens.findIndex((t, i) => i > 0 && /^\d/.test(t));
  const main = at > 0 ? {words: tokens.slice(0, at), strength: normalizeStrength(tokens.slice(at).join(' '))} : {words: tokens, strength: ''};
  return {parts, words: main.words, strength: main.strength};
}
// The units of a typed strength. The register writes "100 U/ml" and a box "100 yksikköä/ml". The word "yksikköä" says no kind of unit, so it also finds "100 IU/ml" and "100 Allergan-yksikköä", and the page
// shows the strength as the register has it. "U" finds only "U" and "yksikköä", and "IU" only itself. This is not in normalizeStrength, which tells the boxes apart: the units of two botulinum toxins are
// not the same. Gives [[the strength, the typed one]] with one word for the units, or [] when the typed text has no such unit.
const UNIT_TYPED = /(?<![a-z-])(milj)?(?:anti-xa|elisa)?(?:yksikko|yks\.?)(?:anti-xa(?![a-z])|(?=fviii|vwf|fxa|[^a-z]|$))/g, UNIT_OWN = /(?<![a-z])(milj)?(?:anti-xa|elisa|[a-z]+-)?(?:yksikko|iu|u)(?:anti-xa(?![a-z])|(?=fviii|vwf|fxa|[^a-z]|$))/g, UNIT_SHORT = /(?<![a-z-])u(?![a-z])/g;
const unitReadings = (own, key) => {
  if (!/^\(?\d/.test(key)) return [];
  const read = (text, unit) => text.replace(unit, (_, million) => (million === 'milj' ? million : '') + 'yksikko');
  if (key.search(UNIT_TYPED) > 0) return [[read(own, UNIT_OWN), read(key, UNIT_TYPED)]];
  return key.search(UNIT_SHORT) > 0 ? [[own.replace(UNIT_SHORT, 'yksikko'), key.replace(UNIT_SHORT, 'yksikko')]] : [];
};
function strengthMatches(have, key) {
  if (!key) return true;
  const own = normalizeStrength(have);
  return !!own && (own === key || unitReadings(own, key).some(([a, b]) => a === b) || (/^[\d.]+$/.test(key) && new RegExp('^' + key.replace(/\./g, String.raw`\.`) + String.raw`(?![\d.])`).test(own)));
}
// The strength text of the entry that matches the typed strength ('' when none does); an entry has `strength` (a package) or `strengths` (a register name).
const matchedStrength = (e, key) => { const own = [e.strength, ...(e.strengths || [])].filter(x => x && strengthMatches(x, key)); return own.find(x => normalizeStrength(x) === key) || own[0] || ''; };
// Does the text have a word that starts with the term? ("yamin" is not the start of "hyoscyamine".)
function startsWord(hay, term) {
  for (let i = hay.indexOf(term); i >= 0; i = hay.indexOf(term, i + 1)) if (i === 0 || !/[\p{L}\p{N}]/u.test(hay[i - 1])) return true;
  return false;
}
// An exact label: every typed word starts a word of the name or of an active substance (English, or Finnish with the aliases and endings of searchMatches), and the typed strength is one the entry has.
// Returns null, or {strength} with the entry's own text of the strength that matched ('' when no strength was typed). Nothing else counts: a word from the middle of a name, or a typing mistake, is no match.
function labelMatch(e, parsed) {
  const fields = [e.name, e.substances, e.substance_fi].map(fold);
  const fiWords = fields[2].split(' ').filter(Boolean);
  const fiStem = word => word.length >= 3 && fiWords.some(w => w.startsWith(word) || (w.endsWith('i') && word.startsWith(w.slice(0, -1)) && FI_ENDINGS.includes(word.slice(w.length - 1))));
  for (const part of parsed.parts || [parsed]) {
    if (!part.words.length || !part.words.every(word => fiStem(word) || termsFor(word).some(term => fields.some(f => startsWord(f, term))))) continue;
    if (!part.strength) return {strength: ''};
    const strength = matchedStrength(e, part.strength);
    if (strength) return {strength};
  }
  return null;
}
const labelMatches = (e, parsed) => labelMatch(e, parsed) !== null;
// Whether a trade name is `head` or begins with it as whole words: "Marevan Forte" and "Burana-Caps" begin with "Marevan" and "Burana", "Buranagel" does not. Names that share it are of one
// medicine only when they also share the ATC code.
const nameStarts = (name, head) => { const n = fold(name), h = fold(head); return n === h || (n.startsWith(h) && /^[\s-]/.test(n.slice(h.length))); };
// How many mistakes a typed word may have: none for short words, one for 5-7 letters, two from 8.
const typoLimit = word => word.length >= 8 ? 2 : word.length >= 5 ? 1 : 0;
const nameWords = new WeakMap(), closeCache = new Map();
// The mistakes between the typed word and a name word, or limit+1 when there are more. The start of a longer name word (while typing) counts half a mistake more, so
// "yamin" is nearer to "yasmin" than to the start "amin" of "aminolevulinic". Names repeat across thousands of entries, so the answer is kept.
function closeness(word, n, limit) {
  const key = word + '\u0000' + n;
  let close = closeCache.get(key);
  if (close === undefined) {
    close = Math.min(editDistance(word, n, limit), ...[word.length - 1, word.length].filter(len => n.length > len).map(len => editDistance(word, n.slice(0, len), limit) + 0.5));
    // A wrong first letter is a less likely mistake than a wrong letter inside the word, so it ranks lower.
    if (word[0] !== n[0]) close += 0.25;
    if (closeCache.size > 300000) closeCache.clear();
    closeCache.set(key, close);
  }
  return close;
}
// How near an entry is to the typed label: the sum of the mistakes of its words, or null when a word is too far, the typed strength is not one the entry has, or the text has too many words.
// A word that starts a word of the entry costs nothing. Used for "Did you mean": it never says anything about shortages.
function fuzzyScore(e, query) {
  const parsed = typeof query === 'string' ? parseLabel(query) : query;
  if (!parsed.words.length || parsed.words.length > 3) return null;
  if (parsed.strength && !matchedStrength(e, parsed.strength)) return null;
  let known = nameWords.get(e);
  if (!known) nameWords.set(e, known = {fields: [e.name, e.substances, e.substance_fi].map(fold), names: [...new Set(fold([e.name, e.substances, e.substance_fi].join(' ')).split(/[^\p{L}\p{N}]+/u).filter(w => w.length >= 4))]});
  let score = 0;
  for (const word of parsed.words) {
    if (known.fields.some(f => startsWord(f, word))) continue;
    const limit = typoLimit(word);
    if (!limit || /\d/.test(word)) return null;
    let best = limit + 1;
    for (const n of known.names) best = Math.min(best, closeness(word, n, limit));
    if (Math.floor(best) > limit) return null;
    score += best;
  }
  return score;
}
const fuzzyMatches = (e, query) => fuzzyScore(e, query) > 0;
let language = 'en';
try { const saved = localStorage.getItem('language'); language = ['en','fi'].includes(saved) ? saved : detectLanguage(typeof navigator !== 'undefined' ? navigator : null); } catch (_) { language = detectLanguage(typeof navigator !== 'undefined' ? navigator : null); }
// The note under "Left the list": how many of those packages were still listed on their estimated end date, when the week file says it.
// Whether week.json has every number and date that the pages write. A file without one of them is treated like one that did not load, so no page shows "NaN" for it.
// `null` is a file too: there was no capture to compare with.
function weekValid(w) { return w === null || Boolean(w) && ['days', 'new', 'left', 'count_from', 'count_to'].every(k => Number.isInteger(w[k]) && w[k] >= 0) && Boolean(parsedDate(w.from)); }
function leftNote(week, note) { const t = copy[language], n = week.left_on_end; return Number.isInteger(n) && n > 0 && n <= week.left && t.leftOnEnd ? `${note} ${t.leftOnEnd(numberText(n), n)}` : note; }
const numberText = n => new Intl.NumberFormat(language === 'fi' ? 'fi-FI' : 'en-GB').format(n);
// Ordered so specific forms are matched before general ingredients of their names.
const forms = ["silmätipat", "korvatipat", "nenäsumute", "inhalaatio", "injektio", "infuusio", "emulsiovoide", "purutabletti", "resoribletti", "tabletti", "kapseli", "laastari", "oraaliliuos", "oraalisuspensio", "voide", "geeli", "shampoo", "peräpuikko", "peräruisk"];
// The day of a text like "2027-01-01", or null; a day that does not exist ("2027-02-30") is null too. The same rule as real_day in scripts/triage.py.
function parsedDate(s) { if (!/^\d{4}-\d{2}-\d{2}$/.test(s || '')) return null; const d = new Date(`${s}T00:00:00Z`); return Number.isNaN(d.valueOf()) || d.toISOString().slice(0, 10) !== s ? null : d; }
const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function formatDate(d) { return language === 'fi' ? `${d.getUTCDate()}.${d.getUTCMonth()+1}.${d.getUTCFullYear()}` : `${d.getUTCDate()} ${months[d.getUTCMonth()]} ${d.getUTCFullYear()}`; }
function dateText(s) { const d=parsedDate(s); return d ? formatDate(d) : '—'; }
// The day without its year, when it is less than half a year away in either direction and so cannot be of another year.
function nearDate(s) { const d = parsedDate(s); return !d || Math.abs(d - todayUTC()) > 182 * 864e5 ? dateText(s) : language === 'fi' ? `${d.getUTCDate()}.${d.getUTCMonth() + 1}.` : `${d.getUTCDate()}\u00a0${months[d.getUTCMonth()]}`; }
function timestampText(s) { const d=new Date(s); if (Number.isNaN(d.valueOf())) return ''; const parts=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Helsinki',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(d); const get=k=>parts.find(p=>p.type===k).value; const local=new Date(Date.UTC(+get('year'),+get('month')-1,+get('day'))); return language==='fi' ? `${formatDate(local)} klo ${+get('hour')}.${get('minute')} Suomen aikaa` : `${formatDate(local)}, ${get('hour')}:${get('minute')} Helsinki time`; }
function todayUTC() { const parts = new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Helsinki',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()); const get = type => parts.find(p=>p.type===type).value; return Date.UTC(+get('year'),+get('month')-1,+get('day')); }
function freshnessInfo(d, now = Date.now(), today = todayUTC()) {
  const t=copy[language], checked=parsedDate(d.last_checked);
  if (checked) return {text:t.checked(dateText(d.last_checked)), stale:today-checked.valueOf()>3*86400000, warning:t.stale};
  const built=d.generated_at && new Date(d.generated_at);
  if (built && !Number.isNaN(built.valueOf())) return {text:t.buildOnly(timestampText(d.generated_at)), stale:now-built.valueOf()>3*86400000, warning:t.staleBuild};
  return {text:'', stale:false, warning:''};
}
// A source file is stale when its date is more than STALE_DAYS days before today (Helsinki time). Fimea has changed the shortage file on
// weekends, so the limit is two days. The same limit and rule are STALE_DAYS and stale_reasons in scripts/source_age.py, which opens the maintainer's issue.
const STALE_DAYS = 2;
// The Helsinki calendar day of an HTTP date such as 'Sun, 22 Nov 2026 23:20:01 GMT', as YYYY-MM-DD; '' when it cannot be read.
function helsinkiDay(s) { const d=new Date(s || ''); return Number.isNaN(d.valueOf()) ? '' : new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Helsinki',year:'numeric',month:'2-digit',day:'2-digit'}).format(d); }
// The Fimea file date and the register date of the source metadata. An unknown date is not stale.
function sourceDays(meta) { return {shortages:helsinkiDay((meta||{}).shortages_last_modified), register:parsedDate((meta||{}).register_date) ? meta.register_date : ''}; }
function staleSources(meta, today = todayUTC()) {
  const days = sourceDays(meta);
  return ['shortages','register'].filter(file => days[file] && today - parsedDate(days[file]).valueOf() > STALE_DAYS*86400000).map(file => ({file, date:days[file]}));
}
// Modified-release and similar forms are named exactly, because a pharmacy does not swap them for ordinary tablets or capsules.
// The form filter still groups them with their pictogram (formKind).
const MODIFIED_FORMS = [
  ['depotInjection', v => v.includes('depot') && v.includes('injekt')],
  ['depotTablet', v => v.includes('depottabletti')],
  ['depotCapsule', v => v.includes('depotkapseli')],
  ['mrTablet', v => v.includes('säädellysti vapauttava') && v.includes('tabletti')],
  ['mrCapsule', v => v.includes('säädellysti vapauttava') && v.includes('kapseli')],
  ['entericTablet', v => v.includes('enterotabletti')],
  ['entericCapsule', v => v.includes('enterokapseli')],
  ['odFilm', v => v.includes('suussa hajoava kalvo')],
  ['odTablet', v => v.includes('suussa hajoava') && v.includes('tabletti')],
  ['dispersibleTablet', v => v.includes('dispergoituva tabletti')],
  ['effervescentTablet', v => v.includes('poretabletti')],
  ['lozenge', v => v.includes('imeskelytabletti')],
  ['sublingualTablet', v => v.includes('kielenalustabletti')]
];
// Whether a tablet can be split (scripts/splitting.py), '' for what is not one of the answers.
const tabletSplit = n => [0, 1, 2, 3, 4].includes(n) ? copy[language][`split_${n}`] : '';
// Where some answers come from, and what they leave open. The register mentions crushing only where it forbids it (3). Some product texts still describe crushing for a person who cannot swallow (rivaroxaban),
// and for others it is dangerous (oxycodone), so the note never says that it can be allowed: it sends the reader to the pharmacist.
const splitNote = answers => { const t = copy[language]; return [t.splitSource, answers.includes(3) ? t.splitWhole : '', answers.some(n => [1, 2, 4].includes(n)) ? t.splitCrush : ''].filter(Boolean).join(' '); };
function formText(form) {
  if (!form) return '';
  const value = form.toLocaleLowerCase();
  const modified = MODIFIED_FORMS.find(([, test]) => test(value));
  if (modified) return copy[language]['form_' + modified[0]];
  if (value.includes('injektio') && value.includes('infuusio')) return copy[language].form_combined;
  if ((value.includes('jauhe') || value.includes('kuiva-aine')) && value.includes('injektio')) return copy[language].form_injectionPowder;
  if ((value.includes('jauhe') || value.includes('kuiva-aine')) && value.includes('infuusio')) return copy[language].form_infusionPowder;
  if (value.includes('jauhe') && value.includes('oraaliliuos')) return copy[language].form_oralSolutionPowder;
  if (value.includes('jauhe') && value.includes('oraalisuspensio')) return copy[language].form_oralSuspensionPowder;
  const found=forms.findIndex(part => value.includes(part)); return found >= 0 ? copy[language]['form_'+found] : copy[language].otherForm;
}
// ---- The form as the register writes it, [Finnish, English] (scripts/form_names.py): formText above names only the kind, so a film-coated tablet is a tablet there. A form without an English name keeps
// the Finnish text (`formLang`: the language of the text when it is not that of the page), and one that the register does not give, or gives in several ways, is said to be not known.
const formName = ([fi, en]) => { const text = (language !== 'fi' && en) || fi; return text ? text.charAt(0).toLocaleUpperCase(language) + text.slice(1) : copy[language].formUnknown; };
const formLang = ([fi, en]) => language !== 'fi' && fi && !en ? 'fi' : '';
// Finnish words break between syllables: before a consonant that a vowel follows. Browsers often have no Finnish hyphenation, and a long substance name then broke anywhere.
const hyphenated = title => title.replace(/\p{L}{11,}/gu, word => word.replace(/([a-zåäö]{2})(?=[bcdfghjklmnpqrstvwxz][aeiouyåäö][a-zåäö])/gi, '$1\u00ad'));
const formBroken = form => language === 'fi' || formLang(form) ? hyphenated(formName(form)) : formName(form);
// The same for the markup of a page: a Finnish text on an English page is marked, so that a screen reader says it in Finnish.
const formHtml = (form, text = formBroken(form)) => formLang(form) ? `<span lang="fi">${esc(text)}</span>` : esc(text);
// The same form, however the register writes it.
const formKey = ([fi, en]) => fold(en || fi).replace(/\s+/g, ' ').trim();
// A number and its unit do not break apart, as in a strength.
function packText(e) { return ((e.pack_label && e.pack_label[language]) || e.pack || '').replace(/(\d) (?=(?!x\b)[\p{L}%µ])/gu,'$1\u00a0'); }
function formAndPack(e) {
  const form=formText(e.form), pack=packText(e);
  // A pack such as "98 tablets" already names the form, so the form is not repeated.
  return form.length > 3 && pack.toLocaleLowerCase().includes(form.toLocaleLowerCase().slice(0,-1)) ? [strengthShown(e),pack] : [form,strengthShown(e),pack];
}
function groupName(atc, lang = language) {
  const key = atc?.startsWith('S01') ? 'eye' : atc?.startsWith('S02') ? 'ear' : (atc || '')[0];
  return copy[lang]['group_'+key] || copy[lang].noGroup;
}

// ---- Form pictograms: one drawing for each kind of medicine form. Drawn on a 48 px grid with a 2.5 px line.
const ICON_PATHS = {
  tablet: '<circle class="fill" cx="24" cy="24" r="16"/><path d="M8 24h32"/>',
  capsule: '<g transform="rotate(-40 24 24)"><path class="fill" d="M24 15h11a9 9 0 0 1 0 18H24z"/><rect x="4" y="15" width="40" height="18" rx="9"/><path d="M24 15v18"/></g>',
  drops: '<rect x="18" y="4" width="12" height="6" rx="1.500"/><path class="fill" d="M16 10h16v13l-4.500 6h-7L16 23z"/><path d="M22 29v4h4v-4"/><path class="fill" d="M24 37c2.500 3 3.500 4.500 3.500 6a3.500 3.500 0 0 1-7 0c0-1.500 1-3 3.500-6z"/>',
  liquid: '<path class="fill" d="M14 29h20v11a3 3 0 0 1-3 3H17a3 3 0 0 1-3-3z"/><rect x="18" y="5" width="12" height="7" rx="2"/><path d="M20 12v4l-6 6v18a3 3 0 0 0 3 3h14a3 3 0 0 0 3-3V22l-6-6v-4"/><path d="M14 29h20"/>',
  injection: '<g transform="rotate(-45 24 24)"><rect class="fill" x="12" y="19" width="20" height="10" rx="2"/><path d="M18 19v4M23 19v4M28 19v4M12 16v16M12 24H5M5 19v10M32 24h12"/></g>',
  tube: '<path class="fill" d="M13 6h22v6L32 37H16L13 12z"/><path d="M13 12h22"/><rect x="18" y="37" width="12" height="7" rx="1.500"/>',
  inhaler: '<rect x="17" y="4" width="14" height="19" rx="3"/><path class="fill" d="M14 23h20v13h8a2.500 2.500 0 0 1 0 5H18a4 4 0 0 1-4-4z"/>',
  spray: '<path class="fill" d="M17 25h16a3 3 0 0 1 3 3v12a3 3 0 0 1-3 3H17a3 3 0 0 1-3-3V28a3 3 0 0 1 3-3z"/><path d="M21 25v-5h8v5M19 20v-6h12v6zM19 17h-6"/><path d="M8 12h.01M6 17h.01M8 22h.01M3 14.500h.01M3 19.500h.01" stroke-width="3.500"/>',
  patch: '<g transform="rotate(-10 24 24)"><rect x="7" y="7" width="34" height="34" rx="10"/><rect class="fill" x="16" y="16" width="16" height="16" rx="1.500"/><path d="M13 36h.01M36 12h.01" stroke-width="3.500"/></g>',
  powder: '<path class="fill" d="M12 6h24v36H12z"/><path d="M12 13h24M12 35h24"/><circle cx="19" cy="22" r="1.500"/><circle cx="28" cy="24" r="1.500"/><circle cx="22" cy="29" r="1.500"/>',
  suppository: '<g transform="rotate(-35 24 24)"><path class="fill" d="M5 24c0-6 6-10 14-10h17a3 3 0 0 1 3 3v14a3 3 0 0 1-3 3H19c-8 0-14-4-14-10z"/></g>',
  other: '<path class="fill" d="M6 16 24 7l18 9v17L24 42 6 33z"/><path d="M6 16l18 9 18-9M24 25v17"/>'
};
const KINDS = Object.keys(ICON_PATHS);
function formKind(form) {
  const v = String(form || '').toLocaleLowerCase();
  if (!v || /kohdun|kohtuun|intrauter|implant/.test(v)) return 'other';
  if (/shampoo|sampoo/.test(v)) return 'liquid';
  if (/injektio|infuusio/.test(v)) return 'injection';
  if (/inhalaa|aerosol/.test(v)) return 'inhaler';
  if (/sumute|suihke|spray/.test(v)) return 'spray';
  if (/jauhe|rakeet|granula|kuiva-aine/.test(v)) return 'powder';
  if (/voide|geeli|pasta|ihotip/.test(v)) return 'tube';
  if (/silmätip|korvatip|silmä|korva/.test(v)) return 'drops';
  if (/laastari/.test(v)) return 'patch';
  if (/puikko|peräruisk|ovuli/.test(v)) return 'suppository';
  if (/kapseli/.test(v)) return 'capsule';
  if (/tabletti|resoribletti|kielenalus/.test(v)) return 'tablet';
  if (/oraali|liuos|suspensio|mikstuura|siirappi|tipat|emulsio/.test(v)) return 'liquid';
  return 'other';
}
function kindLabel(kind) { return copy[language]['kind_' + kind] || copy[language].kind_other; }
function formIcon(kind, size = 40) { return `<svg class="ficon" viewBox="0 0 48 48" width="${size}" height="${size}" aria-hidden="true" focusable="false">${ICON_PATHS[kind] || ICON_PATHS.other}</svg>`; }
// Small interface icons on a 24 px grid.
const UI_PATHS = {
  now: '<path d="M12 3.500 2.500 20h19z"/><path d="M12 10v4.500M12 17.500h.01"/>',
  soon: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  ended: '<circle cx="12" cy="12" r="9"/><path d="m8 12.500 3 3 5-6"/>',
  unknown: '<circle cx="12" cy="12" r="9"/><path d="M9.500 9.500a2.500 2.500 0 1 1 3.500 2.300c-.7.400-1 .9-1 1.700M12 17h.01"/>',
  home: '<path d="M3.500 11 12 4l8.500 7M6 9.500V20h12V9.500"/>',
  list: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
  chart: '<path d="M4 20V4M4 20h16M8 15l3-4 3 2 5-7"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.500h.01"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m16.500 16.500 4 4"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  back: '<path d="m15 5-7 7 7 7"/>',
  next: '<path d="m9 5 7 7-7 7"/>',
  filter: '<path d="M4 6h16M7 12h10M10 18h4"/>',
  pill: '<rect x="3" y="8" width="18" height="8" rx="4" transform="rotate(-35 12 12)"/><path d="m9.500 8.500 5 7"/>',
  trend: '<path d="M3 17l6-6 4 4 8-9M15 6h6v6"/>',
  pharmacy: '<path d="M12 4v16M4 12h16"/><rect x="3" y="3" width="18" height="18" rx="5"/>',
  substitute: '<path d="M4 8h14l-3.500-3.500M20 16H6l3.500 3.500"/>',
  no_alternative: '<path d="M5 4.500h14a1.500 1.500 0 0 1 1.500 1.500v9a1.500 1.500 0 0 1-1.500 1.500h-7.500L7 20v-3.500H5A1.500 1.500 0 0 1 3.500 15V6A1.500 1.500 0 0 1 5 4.500z"/><path d="M8 9h8M8 12.500h5"/>',
  nogroup: '<rect x="4" y="4" width="16" height="16" rx="4"/><path d="M8.500 12h7"/>',
  vet: '<circle cx="6.500" cy="10.500" r="1.800"/><circle cx="10" cy="6" r="1.800"/><circle cx="14.500" cy="6" r="1.800"/><circle cx="18" cy="10.500" r="1.800"/><path d="M12 12c-2.500 0-4.500 2.800-4.500 5 0 1.500 1.200 2.500 2.500 2.500.8 0 1.300-.4 2-.4s1.200.4 2 .4c1.300 0 2.500-1 2.500-2.500 0-2.200-2-5-4.500-5z"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9M18 14v6H4V6h6"/>'
};
function uiIcon(name, size = 20) { return `<svg class="uicon" viewBox="0 0 24 24" width="${size}" height="${size}" aria-hidden="true" focusable="false">${UI_PATHS[name]}</svg>`; }

// ---- Links by VNR to two outside services
// Plain links only: the site never requests anything from these services and never shows what they say. The two address formats were
// checked by hand; the services do not document them. A VNR is six digits with its leading zeros; without one there is no link.
function padVnr(value) { const v = String(value ?? '').trim(); return /^[0-9]{1,6}$/.test(v) && Number(v) > 0 ? v.padStart(6, '0') : ''; }
function apteekkiUrl(value) { const v = padVnr(value); return v ? `https://www.apteekki.fi/laakehaku.html?ehto=${v}` : ''; }
function farmastoUrl(value) { const v = padVnr(value); return v ? `https://www.farmasto.fi/search?q=${v}` : ''; }
const OUTSIDE = 'target="_blank" rel="noopener"';
// The small link of one package in a list of interchangeable packages: the name of the service, or `action` where the column heading names it
// (the medicine page). Neither says anything about stock. The accessible name adds which package it is for.
function stockLink(p, action = '') {
  const url = apteekkiUrl(p.vnr), t = copy[language];
  if (!url) return '';
  const what = [nameWithStrength(p) || p.name, packText(p), `VNR ${padVnr(p.vnr)}`].filter(Boolean).join(', ');
  return `<a class="stock-link" href="${esc(url)}" ${OUTSIDE} aria-label="${esc((action ? t.checkStockLabel : t.linkStockSmallLabel)(what))}"><span>${esc(action || 'Apteekki.fi')}</span>${uiIcon('external', 16)}</a>`;
}
// ---- Status, sorting and filters
const DAY = 86400000;
// 'Starting within 2 weeks': not started (statusOf 'soon') and a start at most 14 days after the data date. scripts/slices.py SOON_DAYS is the same.
const SOON_DAYS = 14;
// A notice that the capture marks as not started (Valid E) stays 'soon' after its reported start passes: no later capture says that it began.
function statusOf(e, now = todayUTC()) {
  const start = parsedDate(e.UnavailableFrom);
  return !start ? 'unknown' : start.valueOf() > now || e.Valid === 'E' ? 'soon' : 'now';
}
// The reported start of a not-yet-started notice is before today: say so, never that the shortage began.
const startPassed = (e, now = todayUTC()) => statusOf(e, now) === 'soon' && Boolean(parsedDate(e.UnavailableFrom)) && parsedDate(e.UnavailableFrom).valueOf() < now;
function statusLabel(status) { return {now: copy[language].out, soon: copy[language].soon, unknown: copy[language].startUnknown}[status]; }
// A package is a VNR. Of several notices of one VNR the one that stands for the package: an ongoing notice (Valid K) always wins over one that has not
// started; among notices of the same status the latest notification date, then the latest start date, then the company name. scripts/triage.py one_per_vnr is the same.
function onePerVnr(notices, number = e => e.NordicArticleNumber) {
  const chosen = new Map(), rank = e => [e.Valid === 'K' ? '1' : '0', e.DateOfTheNotification || '', e.UnavailableFrom || '', e.Company || ''].join('\u0000');
  for (const e of notices) { const vnr = number(e), old = chosen.get(vnr); if (!old || rank(e) > rank(old)) chosen.set(vnr, e); }
  return [...chosen.values()];
}
// Current shortages first (newest reported start first), then those starting soon (soonest first).
function defaultCompare(now) {
  const rank = e => ({now: 0, unknown: 0, soon: 1}[statusOf(e, now)]);
  return (a, b) => rank(a) - rank(b) || (rank(a) === 1 ? (a.UnavailableFrom || '').localeCompare(b.UnavailableFrom || '') : (b.UnavailableFrom || '').localeCompare(a.UnavailableFrom || '')) || (a.name || '').localeCompare(b.name || '');
}
function sortPackages(rows, sort, now = todayUTC(), lang = language) {
  const byName = (a, b) => (a.name || '').localeCompare(b.name || '', lang);
  const compare = {
    name: byName,
    longest: (a, b) => (a.UnavailableFrom || '9999').localeCompare(b.UnavailableFrom || '9999') || byName(a, b),
    end: (a, b) => (a.EndingDate || '9999').localeCompare(b.EndingDate || '9999') || byName(a, b)
  }[sort] || defaultCompare(now);
  return rows.slice().sort(compare);
}
function groupKey(atc) { return atc?.startsWith('S01') ? 'eye' : atc?.startsWith('S02') ? 'ear' : (atc || '')[0] || ''; }
function isVet(e) { return (e.atc || '').startsWith('Q'); }
// ---- Impact: can a pharmacy usually give a substitute? The level is set at build time (scripts/triage.py).
const IMPACT_LEVELS = ['substitute', 'no_alternative', 'nogroup', 'vet'];
// `critical` is the old name of `no_alternative`: old links (?impact=critical) and files saved earlier still work. Remove after one release.
const IMPACT_ALIASES = {critical: 'no_alternative'};
const impactName = level => IMPACT_ALIASES[level] || level;
// The count of one level from a counts object. A file saved before the rename has only the old key; an explicit new value, even 0, wins.
function impactCount(counts, level) {
  const old = Object.keys(IMPACT_ALIASES).find(k => IMPACT_ALIASES[k] === level);
  return Number.isFinite(counts?.[level]) ? counts[level] : Number.isFinite(counts?.[old]) ? counts[old] : 0;
}
function impactOf(e) {
  const named = impactName(e.impact);
  // `unknown`: the register does not establish the group, or the only other packages found have register records that disagree. Empty fields alone do not imply this.
  if (IMPACT_LEVELS.includes(named) || named === 'unknown') return named;
  return isVet(e) ? 'vet' : !e.substitution_group ? 'nogroup' : e.other_packages_count > 0 ? 'substitute' : 'no_alternative';
}
// The alternatives line of a package card: the short label and, when packages are found, their number. What the label means is written
// once on the page that holds the cards (listNote), never in the card.
function impactLine(e) {
  const level = impactOf(e), label = copy[language]['impactChip_' + level], n = e.other_packages_count || 0;
  return level === 'substitute' && n ? `${label} (${numberText(n)})` : label;
}
function impactBadge(e) {
  return `<p class="impact impact-${impactOf(e)}">${esc(impactLine(e))}</p>`;
}
// ---- Alternatives of the same pack size: the labels of the shortage list and the medicine page. No rule of its own: which packages are
// alternatives is build.register's (triage.is_available_alternative), their pack-size classes are scripts/pack_size.py's. This only names
// the fields the build wrote. Null: nothing is said (veterinary, or the group is not known). A count that cannot be told is `unsure`,
// never `none`. Only usable when the build used Kanta (sizesKnown).
const SIZE_FILTERS = ['none', 'one', 'many', 'noswitch'];
const sizesKnown = meta => meta?.kanta?.used === true;
function sizeClass(e) {
  const level = impactOf(e);
  if (level === 'vet' || level === 'unknown') return null;
  if (level === 'nogroup') return {key: 'noswitch'};
  const size = e.alternative_pack_size, n = e.same_size_alternatives, other = e.other_size_alternatives || 0;
  // A possible match is not confirmed (pack_size.py CONFIRMED): the confirmed count is only a lower bound, and in no filter group.
  if (Number.isInteger(e.same_size_confirmed)) return {key: 'unsure', open: true, confirmed: e.same_size_confirmed, atLeast: e.same_size_confirmed > 0, company: ''};
  if (size === 'none' || size === 'other_size_only') return {key: 'none', other};
  if (size !== 'same_size' || !(n > 0)) return {key: 'unsure'};
  // An alternative without a size code is in neither count and could be of this size, and of another company.
  const atLeast = n + other < (e.other_packages_count || 0), holders = e.same_size_holders;
  // "At least 1" is not "exactly one": it is in no filter group.
  if (n === 1 && atLeast) return {key: 'unsure', atLeast: true, company: ''};
  // No holder count (null): not every alternative names its holder, so nothing is said about companies.
  return {key: n === 1 ? 'one' : 'many', atLeast: false, company: holders > 1 ? 'several' : holders === 1 && !atLeast ? 'one' : ''};
}
// The two lines of a label: the count, and under it the company or the other sizes ('' when there is nothing to add).
function sizeTexts(c) {
  const t = copy[language];
  const unsure = c.atLeast ? t.sizeAtLeast(c.confirmed || 1) : c.open ? t.sizeNoneConfirmed : t.sizeUnsure;
  const main = {noswitch: t.sizeNoSwitch, none: t.sizeNone, unsure, one: t.sizeOne, many: t.sizeMany}[c.key];
  const note = c.key === 'noswitch' ? t.sizeNoGroupNote : c.open ? t.sizePossible : c.key === 'none' ? (c.other ? t.sizeElsewhere(c.other) : '') : c.company === 'one' ? t.sizeOneCompany : c.company === 'several' ? t.sizeSeveral : '';
  return {main, note};
}
// Strengths of one medicine side by side: "10/20/30 mg" when they share a unit, else listed in order.
function mergedStrengths(list) {
  const uniq = [...new Set(list.filter(Boolean))], value = s => parseFloat(s.replace(',', '.'));
  const parts = uniq.map(s => s.match(/^(\d+(?:[.,]\d+)?)\s*(\S.*)$/u));
  // Slashes only between numbers of two digits or more, so "1 g, 2 g" is not read as a half.
  if (parts.length > 1 && parts.every(p => p && value(p[1]) >= 10) && new Set(parts.map(p => p[2])).size === 1) return parts.sort((a, b) => value(a[1]) - value(b[1])).map(p => p[1]).join('/') + '\u00a0' + parts[0][2];
  return uniq.sort((a, b) => (value(a) || 0) - (value(b) || 0) || a.localeCompare(b)).join(', ');
}
// Critical rows grouped by medicine: one row for each active substance and form, with its strengths, product names and packages.
// "Current first" (the default) puts medicines with a current shortage before those with only upcoming ones, "Name" is alphabetical, and a date sort places
// a medicine by the earliest such date among its packages. Ties stay alphabetical.
const GROUP_SORT_DATES = {longest: 'UnavailableFrom', end: 'EndingDate'};
function groupByMedicine(rows, lang = language, sort = '', now = todayUTC()) {
  const groups = new Map();
  for (const e of rows) {
    const medicine = e.medicine || e.name || '', form = formText(e.form), key = `${fold(medicine)}|${form}`;
    if (!groups.has(key)) groups.set(key, {key, medicine, form, kind: formKind(e.form), packages: []});
    groups.get(key).packages.push(e);
  }
  const sorted = [...groups.values()].map(g => ({...g, strength: mergedStrengths(g.packages.map(strengthText)), names: [...new Set(g.packages.map(e => e.name).filter(Boolean))].sort((a, b) => a.localeCompare(b, lang))}))
    .sort((a, b) => a.medicine.localeCompare(b.medicine, lang) || a.form.localeCompare(b.form, lang));
  const upcoming = g => g.packages.every(e => statusOf(e, now) === 'soon') ? 1 : 0;
  if (!sort) return sorted.sort((a, b) => upcoming(a) - upcoming(b));
  const field = GROUP_SORT_DATES[sort];
  if (!field) return sorted;
  const best = g => g.packages.map(e => e[field] || '9999').sort()[0];
  return sorted.sort((a, b) => best(a).localeCompare(best(b)));
}
const FILTER_KEYS = ['impact', 'status', 'group', 'form', 'company', 'size'];
function parseFilters(search) {
  const params = new URLSearchParams(search), pick = (key, max = 100) => (params.get(key) || '').trim().slice(0, max);
  const status = pick('status'), sort = pick('sort'), form = pick('form'), impact = impactName(pick('impact'));
  const out = {q: pick('q'), impact: IMPACT_LEVELS.includes(impact) ? impact : '', status: ['now', 'soon'].includes(status) ? status : '', group: pick('group', 10), form: KINDS.includes(form) ? form : '', company: pick('company', 120), sort: ['name', 'longest', 'end'].includes(sort) ? sort : ''};
  if (SIZE_FILTERS.includes(pick('size'))) out.size = pick('size');
  // From the home page tiles: count as of the data date (asof) and, for the 2-week tile, only starts up to `within` days after it.
  const asof = pick('asof'), within = Number(pick('within', 3));
  if (parsedDate(asof)) out.asof = asof;
  if (parsedDate(asof) && out.status === 'soon' && Number.isInteger(within) && within >= 1 && within <= 60) out.within = String(within);
  return out;
}
// The date a list is read at: the data date from a home tile link when there is one, else today (Helsinki).
function listNow(f) { return f.asof && parsedDate(f.asof) ? parsedDate(f.asof).valueOf() : todayUTC(); }
// A saved tile link names the data date it was counted at. When the loaded capture has a different date (newer or older), the list uses
// the loaded date, so a package that has started since is never shown as upcoming. Returns the saved date when it was replaced, else ''.
function reconcileAsof(f, snapshotDate) {
  if (!f.asof || !parsedDate(snapshotDate) || f.asof === snapshotDate) return '';
  const saved = f.asof; f.asof = snapshotDate; return saved;
}
function filtersToQuery(f) {
  const params = new URLSearchParams();
  for (const key of ['q', ...FILTER_KEYS, 'asof', 'within', 'sort']) if (f[key]) params.set(key, f[key]);
  return params.toString();
}
function filterPackages(rows, f, now = todayUTC()) {
  return rows.filter(e => (!f.q || searchMatches(e, f.q)) && (!f.impact || impactOf(e) === f.impact) && (!f.status || statusOf(e, now) === f.status || (f.status === 'now' && statusOf(e, now) === 'unknown')) && (!f.within || f.status !== 'soon' || !parsedDate(e.UnavailableFrom) || parsedDate(e.UnavailableFrom).valueOf() <= now + Number(f.within) * DAY) && (!f.group || groupKey(e.atc) === f.group) && (!f.form || formKind(e.form) === f.form) && (!f.company || e.Company === f.company) && (!f.size || (e.Valid === 'K' && sizeClass(e)?.key === f.size)));
}
const relevant = rows => rows.filter(e => !e.removed_on);

// ---- Earlier on the list: packages from removed.json (scripts/removed.py), searched only when the current list has no match.
// removed.json is loaded on that first miss, so the first page stays light. A past listing says nothing about supply.
let removedPromise;
// The name index of the register (scripts/build.py name_index): every trade name and active substance name, so a name that was never short is not called "not found".
let namesPromise;
const loadNames = () => namesPromise || (namesPromise = fetchJson('names.json').catch(error => { namesPromise = undefined; throw error; }));
// A file without its list is no file: an empty list would say that a package was never on it.
const loadRemoved = () => removedPromise || (removedPromise = fetchJson('removed.json').then(d => { if (!Array.isArray(d.events)) throw Error('removed.json'); return d; }).catch(error => { removedPromise = undefined; throw error; }));
function pastMatches(rows, query) { return rows.filter(e => searchMatches(e, query)); }
// Whether the notice was on the list on its last seen estimated end date: `removed_vs_end` of the build (scripts/end_date.py), with the same sentences.
function endDateText(e) {
  const t = copy[language];
  return e.removed_on ? {off_by_end: t.endOff, on_end: t.endOn, unknown: t.endUnknown}[e.removed_vs_end] || '' : '';
}
// What the captures show: the last capture that listed the package, then each stretch that was not observed (scripts/gaps.py).
function pastNotes(e) {
  const t = copy[language], d = dateText, notes = [t.pastLast(d(e.last_seen))];
  for (const g of e.gaps || []) notes.push(t.tlGap(d(g.from), d(g.to)));
  if (e.removed_on) notes.push(e.removed_after_gap ? t.tlGap(d(e.last_seen), d(e.removed_on)) : t.pastGone(d(e.removed_on)));
  if (endDateText(e)) notes.push(endDateText(e));
  // The register's date of leaving the market: a package can leave it, or have left, whether or not it is on the list.
  if (parsedDate(e.left_market)) notes.push(t.ptLeftMarket(d(e.left_market))); else if (parsedDate(e.leaves)) notes.push(t.sbEnds(d(e.leaves)));
  return notes;
}
// The page a search result opens: the medicine page when the build made one for the package (scripts/medicine_pages.py), else the package page.
// It carries the VNR of the result, so the medicine page opens at that package.
const resultHref = (e, medicine = true) => medicine && /^m[0-9a-f]{12}$/.test(e.medicine_page || '') && /^\d{6}$/.test(packageNumber(e) || '') ? `medicines.html?id=${e.medicine_page}&vnr=${packageNumber(e)}` : `medicine.html?vnr=${e.NordicArticleNumber || ''}`;
function pastRow(e, level = 3) {
  const t = copy[language], spec = [strengthShown(e), packText(e)].filter(Boolean);
  return `<article class="pkg pkg-past"><p class="pkg-tab">${uiIcon('ended', 18)}<span>${esc(t.pastStatus)}</span></p>`
    + `<div class="pkg-main"><span class="pkg-icon" title="${esc(kindLabel(formKind(e.form)))}">${formIcon(formKind(e.form), 40)}</span><div class="pkg-id"><h${level} class="pkg-name"><a href="${esc(resultHref(e))}">${nameHtml(e.name || t.unavailable)}</a></h${level}>`
    + (spec.length ? `<p class="form pkg-spec">${spec.map(x => `<span>${esc(x)}</span>`).join(' ')}</p>` : '') + `<p class="row-form">${formLine(noticeForm(e), e.NordicArticleNumber)}</p>`
    + `<ul class="past-notes">${pastNotes(e).map(x => `<li>${esc(x)}</li>`).join('')}</ul></div></div></article>`;
}

// ---- Package card: the shelf label. Status tab, pictogram, name, strength and pack, form and group, dates.
const daysBetween = (from, to) => Math.floor((to - from) / DAY);
// "Still listed after the estimate" needs a capture of the notice after the estimate date; the browser date alone only shows that the date has passed.
const listedAfterEstimate = e => Boolean(e.EndingDate && e.last_seen && e.last_seen > e.EndingDate);
const lateText = (e, t) => listedAfterEstimate(e) ? t.late : t.estimatePassed;
// The last date of a current notice: {label, date, exit}. A package that has no day on the market after the company's estimated end (it leaves by the day after it, the first day
// without it, or has left) does not come back then, so the date of leaving (`market_exit`, by the register) stands in place of the estimate. The same rule as shown_exit in scripts/triage.py. `label` is the label of the estimate.
function endShown(e, label) {
  const t = copy[language], end = parsedDate(e.EndingDate), exit = parsedDate(e.market_exit);
  return exit && !e.removed_on && (e.market_left || !end || exit - end <= DAY) ? {label: e.market_left ? t.leftLabel : t.leavesLabel, date: dateText(e.market_exit), exit: true}
    : {label, date: end ? dateText(e.EndingDate) : t.notKnown, exit: false};
}
// `medicine` is true for the lists that open a search result: the card then opens the medicine page when there is one.
// `groupLink` adds a link to the group page (group.html) for a package that has a substitution group; the shortage list uses it.
// `impact` false leaves out the impact line: the medicine page says the impact once, in its alternatives panel.
function pkgCard(e, now = todayUTC(), level = 3, medicine = false, groupLink = false, impact = true) {
  const t = copy[language], start = parsedDate(e.UnavailableFrom), end = parsedDate(e.EndingDate), status = statusOf(e, now), last = endShown(e, t.backLabel);
  const late = status === 'now' && end && end.valueOf() < now && !last.exit;
  const spec = [strengthShown(e), packText(e)].filter(Boolean), kind = formKind(e.form), formName = formText(e.form), group = groupName(e.atc);
  // The short label only: the sentence about a passed start is written once on the page that holds the cards.
  const startNote = !start ? '' : status === 'soon' ? (startPassed(e, now) ? t.startPassedShort : '') : t.daysAgo(daysBetween(start.valueOf(), now));
  return `<article class="pkg pkg-${status}"><p class="pkg-tab">${uiIcon(status === 'soon' ? 'soon' : status === 'unknown' ? 'unknown' : 'now', 18)}<span>${esc(statusLabel(status))}</span></p>`
    + `<div class="pkg-main"><span class="pkg-icon" title="${esc(kindLabel(kind))}">${formIcon(kind, 40)}</span><div class="pkg-id"><h${level} class="pkg-name"><a href="${esc(resultHref(e, medicine))}">${nameHtml(e.name || t.unavailable)}</a></h${level}>`
    + (spec.length ? `<p class="form pkg-spec">${spec.map(x => `<span>${esc(x)}</span>`).join(' ')}</p>` : '')
    + `<p class="pkg-kind">${[formName, group].filter(Boolean).map(x => `<span>${esc(x)}</span>`).join('')}${isVet(e) && e.removed_on ? `<span class="vet">${esc(t.veterinary)}</span>` : ''}</p></div></div>`
    + `<dl class="pkg-dates"><div><dt>${esc(status === 'soon' ? t.startsLabel : t.fromLabel)}</dt><dd>${esc(dateText(e.UnavailableFrom))}${startNote ? `<small>${esc(startNote)}</small>` : ''}</dd></div>`
    + `<div><dt>${esc(last.label)}</dt><dd>${esc(last.date)}${late ? `<small class="late">${esc(lateText(e, t))}</small>` : ''}</dd></div></dl>`
    + (e.removed_on || !impact ? '' : impactBadge(e))
    + (groupLink && !e.removed_on && e.substitution_group && !isVet(e) ? `<p class="pkg-group"><a href="group.html?g=${encodeURIComponent(e.substitution_group)}">${esc(t.grpPackages)}</a></p>` : '') + '</article>';
}

// The packages of the list as one table (docs/DESIGN.md); on a narrow screen each row stacks. A cell label shows only when the rows are stacked,
// except "Expected start": the column head says "Reported start", so an upcoming notice keeps its own label on every width.
// The last cell of a row: the same-size label when `sizes` is on and the package has one, else the impact line.
function altCell(e, sizes) {
  const c = sizes ? sizeClass(e) : null;
  if (!c) return esc(impactLine(e));
  const {main, note} = sizeTexts(c);
  return `<span${c.key === 'none' ? ' class="size-zero"' : ''}>${esc(main)}</span>${note ? ` <span class="size-sub">${esc(note)}</span>` : ''}`;
}
function listRow(e, now, groupLink = true, sizes = false) {
  const t = copy[language], start = parsedDate(e.UnavailableFrom), end = parsedDate(e.EndingDate), status = statusOf(e, now), last = endShown(e, t.backLabel);
  const late = status === 'now' && end && end.valueOf() < now && !last.exit;
  const spec = [strengthShown(e), packText(e)].filter(Boolean), group = groupName(e.atc);
  const startNote = !start ? '' : status === 'soon' ? (startPassed(e, now) ? t.startPassedShort : '') : t.daysAgo(daysBetween(start.valueOf(), now));
  const parts = list => list.map(x => `<span>${esc(x)}</span>`).join(' ');
  const cell = (name, label, value, note, keep) => `<td class="cell-date cell-${name}"><span class="cell-k${keep ? ' cell-keep' : ''}">${esc(label)}</span> <span class="cell-v">${esc(value)}</span>${note}</td>`;
  return `<tr class="row row-${status}"><th scope="row" class="cell-med"><a class="row-name" href="${esc(resultHref(e, groupLink))}">${nameHtml(e.name || t.unavailable)}</a>`
    + (spec.length ? `<span class="row-spec">${parts(spec)}</span>` : '') + `<span class="row-form">${formLine(noticeForm(e), e.NordicArticleNumber)}</span>` + (group ? `<span class="row-kind">${esc(group)}</span>` : '')
    + (groupLink && e.substitution_group && !isVet(e) ? `<a class="row-group" href="group.html?g=${encodeURIComponent(e.substitution_group)}">${esc(t.grpPackages)}</a>` : '') + '</th>'
    + `<td class="cell-status"><span class="st ${{now: 'short', soon: 'soon'}[status] || 'ok'}">${esc(statusLabel(status))}</span></td>`
    + cell('start', status === 'soon' ? t.startsLabel : t.fromLabel, dateText(e.UnavailableFrom), startNote ? `<small>${esc(startNote)}</small>` : '', status === 'soon')
    + cell('end', last.label, last.date, late ? `<small class="late">${esc(lateText(e, t))}</small>` : '', last.exit)
    + `<td class="cell-impact">${altCell(e, sizes)}</td></tr>`;
}
// In the default order the rows of one status follow each other, so each run gets a heading with the number of all its packages
// (`totals`, from the whole result, not only the rows shown). In any other order, and inside a medicine row, there are no headings.
function listBody(events, now, totals, groupLink = true, sizes = false) {
  let last = '';
  return events.map(e => {
    const status = statusOf(e, now), head = totals && status !== last
      ? `<tr class="group-head group-${status}"><th scope="colgroup" colspan="5">${esc(statusLabel(status))} <span>${esc(copy[language].count(totals[status]))}</span></th></tr>` : '';
    last = status;
    return head + listRow(e, now, groupLink, sizes);
  }).join('');
}
function statusTotals(events, now) {
  const totals = {};
  for (const e of events) totals[statusOf(e, now)] = (totals[statusOf(e, now)] || 0) + 1;
  return totals;
}
// `groupLink` is false for the short list of the professional page: no group link, and the name opens the package.
function listTable(events, now, totals, groupLink = true, sizes = false) {
  const t = copy[language], heads = [t.colMedicine, t.filterStatus, t.fromLabel, t.backLabel, sizes ? t.sizeColumn : t.impactFilter];
  return `<table class="short-table"><thead><tr>${heads.map(h => `<th scope="col">${esc(h)}</th>`).join('')}</tr></thead>`
    + `<tbody>${listBody(events, now, totals, groupLink, sizes)}</tbody></table>`;
}
// The one note above a page's package cards (scripts/pages.py list_note). A browser can keep an older page and still get this script,
// because the new file is served at the old address: a page without the note gets it here, above the element `listId`.
function showListNote(listId, shown, passed) {
  const t = copy[language];
  let note = $('list-note');
  if (!note) {
    note = document.createElement('div');
    note.id = 'list-note';
    note.className = 'list-note';
    note.dataset.made = 'true';
    $(listId).parentNode.insertBefore(note, $(listId));
  }
  if (note.dataset.made) note.innerHTML = `<p><span>${esc(t.listNote)}</span> <a href="about.html#impact">${esc(t.impactLink)}</a></p>${passed ? `<p>${esc(t.startPassed)}</p>` : ''}`;
  else if ($('list-note-start')) $('list-note-start').hidden = !passed;
  note.hidden = !shown;
}

// ---- Timeline model for one package: where the reported start, today and the company's estimate fall.
function timelineModel(e, now = todayUTC()) {
  const start = parsedDate(e.UnavailableFrom), end = parsedDate(e.EndingDate), status = statusOf(e, now);
  const changes = (e.end_changes || []).filter(c => c.date), earlier = [];
  for (const c of changes) if (c.date !== e.EndingDate && !earlier.some(x => x.date === c.date)) earlier.push({date: c.date, seen: c.seen});
  const current = changes.filter(c => c.date === e.EndingDate).pop();
  const late = Boolean(status === 'now' && end && end.valueOf() < now);
  const points = [start && {key: 'start', at: start.valueOf()}, {key: 'today', at: now}, end && {key: 'end', at: end.valueOf()}].filter(Boolean);
  const lo = Math.min(...points.map(p => p.at)), hi = Math.max(...points.map(p => p.at)), span = Math.max(hi - lo, DAY);
  const pos = at => (at - lo) / span;
  return {status, late, hasEnd: Boolean(end), earlier, currentSeen: current ? current.seen : '',
    daysSinceStart: start && status === 'now' ? daysBetween(start.valueOf(), now) : null, startPassed: startPassed(e, now),
    daysPastEstimate: late ? daysBetween(end.valueOf(), now) : null, daysToEstimate: end && end.valueOf() >= now ? daysBetween(now, end.valueOf()) : null,
    // The estimate date is behind us on a notice that is not marked late (an upcoming one): no countdown, and nothing about supply.
    estimatePast: Boolean(end && end.valueOf() < now && !late),
    marks: points.map(p => ({key: p.key, pos: pos(p.at)})), order: points.slice().sort((a, b) => a.at - b.at || (a.key === 'today' ? 1 : -1)).map(p => p.key)};
}

// Where the archive saw the notice: one sentence for each run of captures, then each stretch that was not observed.
// Captures more than the gap limit apart (scripts/gaps.py) are not one continuous listing.
function captureSentences(e, t) {
  const spans = e.spans && e.spans.length ? e.spans : [{first_seen: e.first_seen, last_seen: e.last_seen}], d = dateText;
  const out = spans.map((s, i) => i === 0 && e.listed_at_first_capture ? t.tlListedAtFirst(d(s.first_seen), d(s.last_seen)) : s.first_seen === s.last_seen ? t.tlListedOne(d(s.first_seen)) : t.tlListedFrom(d(s.first_seen), d(s.last_seen)));
  const gaps = e.gaps && e.gaps.length ? e.gaps : [];
  for (const g of gaps) out.push(t.tlGap(d(g.from), d(g.to)));
  if (e.removed_after_gap && e.removed_on) out.push(t.tlGap(d(e.last_seen), d(e.removed_on)));
  return out;
}
// "2 days ago" under a date that is labelled "Reported start"; the day itself is "Today".
const agoText = (days, t) => days ? t.daysAgo(days) : t.tlToday;
// One track with markers in time order and the actual dates next to each marker.
// `opts.bare` gives the track and notes without a panel and title, for a page that draws several timelines; `opts.level` is the heading level of its earlier estimates.
function timelineMarkup(e, archive, opts = {}) {
  // `opts.notice` words the record as one notice, not as the package: a package can have another notice on the list when this one left it.
  const base = copy[language], t = opts.notice ? {...base, tlLastListed: base.mdLastListed, tlGone: base.mdGone, tlListedFrom: base.mdListedFrom, tlListedAtFirst: base.mdListedAtFirst, tlListedOne: base.mdListedOne} : base;
  const now = archive ? parsedDate(e.last_seen).valueOf() : todayUTC(), model = timelineModel(e, now);
  const items = {
    start: [t.tlStart, dateText(e.UnavailableFrom), !archive && model.daysSinceStart !== null ? (opts.ago ? agoText(model.daysSinceStart, t) : t.tlDuration(model.daysSinceStart)) : !archive && model.startPassed ? t.startPassedShort : ''],
    today: [archive ? t.tlLastListed : t.tlToday, dateText(new Date(now).toISOString().slice(0, 10)), archive && e.removed_on ? t.tlGone(dateText(e.removed_on)) : ''],
    end: [t.tlEnd, dateText(e.EndingDate), model.late ? t.tlPast(model.daysPastEstimate) : model.estimatePast ? t.estimatePassed : !archive && model.daysToEstimate !== null ? t.tlRemaining(model.daysToEstimate) : '']
  };
  // Each stretch of the line is hatched when a gap in the captures overlaps it: nothing is known about those days, so the line must not claim them.
  const iso = {start: e.UnavailableFrom, end: e.EndingDate, today: new Date(now).toISOString().slice(0, 10)};
  const unknownBetween = (x, y) => { const [a, b] = [iso[x], iso[y]].sort(); return (e.gaps || []).some(g => g.from < b && g.to > a); };
  const tone = model.late ? 'late' : model.status === 'soon' ? 'soon' : 'now';
  const todayAt = model.order.indexOf('today'), used = new Set();
  const track = model.order.map((key, i) => {
    const [label, date, note] = items[key], prev = model.order[i - 1];
    // The connector before a marker is solid when that stretch has happened, dashed when it is still ahead.
    const base = !prev ? '' : model.status === 'soon' && (model.startPassed || model.estimatePast) ? 'seg-ahead' : (prev === 'end' && key === 'today') ? 'seg-over' : (i - 1 >= todayAt) ? 'seg-ahead' : `seg-done seg-${tone}`;
    const seg = base && base !== 'seg-ahead' && unknownBetween(prev, key) ? 'seg-unknown' : base;
    if (seg) used.add(seg.split(' ')[0]);
    return `<li class="tl-item tl-${key} ${seg}${key === 'end' && model.late ? ' is-late' : ''}"><span class="tl-dot" aria-hidden="true"></span><strong>${esc(label)}</strong><span class="tl-date">${esc(date)}</span>${note ? `<small>${esc(note)}</small>` : ''}${key === 'end' && model.late ? `<small class="late-flag">${esc(lateText(e, t))}</small>` : ''}</li>`;
  }).join('');
  // `opts.noRange`: the page says elsewhere (its history section) when the notice was seen.
  const range = !opts.noRange && (archive || (e.gaps && e.gaps.length)) ? `<p class="note">${esc(captureSentences(e, t).join(' '))}</p>` : '';
  // `opts.key`: each line style that the track uses, in words.
  const words = {'seg-done': archive ? t.tlKeyPast : t.tlKeyDone, 'seg-over': t.tlKeyOver, 'seg-ahead': model.status === 'soon' ? t.tlKeyUnconfirmed : t.tlKeyAhead, 'seg-unknown': t.tlKeyUnknown};
  const key = opts.key ? `<ul class="tl-key">${Object.keys(words).filter(k => used.has(k)).map(k => `<li>${esc(words[k])}</li>`).join('')}</ul>` : '';
  // `opts.foldEarlier` (the medicine page) keeps the earlier estimates closed, with their number in the summary.
  const h = opts.level || 3, list = model.earlier.length ? `${opts.bare ? '' : `<p>${esc(t.tlEarlierNote)}</p>`}<ul>${model.earlier.map(x => `<li><span class="tl-date">${esc(dateText(x.date))}</span><small>${esc(t.tlSeen(dateText(x.seen)))}</small></li>`).join('')}${model.hasEnd ? `<li class="is-now"><span class="tl-date">${esc(dateText(e.EndingDate))}</span><small>${esc(t.tlCurrent)}</small></li>` : ''}</ul>` : '';
  const earlier = !list ? '' : opts.foldEarlier ? `<details class="tl-earlier read-more"><summary>${esc(t.tlEarlier)} (${model.earlier.length})</summary><div>${list}</div></details>` : `<div class="tl-earlier"><h${h}>${esc(t.tlEarlier)}</h${h}>${list}</div>`;
  const body = `<ol class="tl-track tl-count-${model.order.length}">${track}</ol>${key}${range}${model.hasEnd ? '' : `<p class="note">${esc(t.tlNoEnd)}</p>`}${earlier}`;
  return opts.bare ? `<div class="timeline">${body}</div>` : `<section class="panel timeline" aria-labelledby="tl-title"><h2 id="tl-title">${esc(t.timelineTitle)}</h2>${body}</section>`;
}

// ---- Page set-up: language, static text, shared links, stale warning and footer.
function applyStatic() {
  const t = copy[language], page = document.documentElement.dataset.page;
  document.documentElement.lang = language;
  if (t['title_' + page]) document.title = t['title_' + page];
  const description = document.querySelector('meta[name="description"]');
  if (description && t['desc_' + page]) description.content = t['desc_' + page];
  document.querySelectorAll('[data-i18n]').forEach(el => { const v = t[el.dataset.i18n]; if (typeof v === 'string') el.textContent = v; });
  document.querySelectorAll('[data-i18n-attr]').forEach(el => el.dataset.i18nAttr.split(';').forEach(pair => { const [name, key] = pair.split('='); if (typeof t[key] === 'string') el.setAttribute(name, t[key]); }));
  document.querySelectorAll('[data-feed]').forEach(el => { el.href = language === 'fi' ? 'feed-fi.xml' : 'feed.xml'; });
  document.querySelectorAll('[data-fimea]').forEach(el => { el.href = ({group: language === 'fi' ? 'https://fimea.fi/myyntiluvat/laakevaihto' : 'https://fimea.fi/en/marketing_authorisations/interchangeable_medicinal_products', search: t.moreInfoUrl, data: language === 'fi' ? 'https://fimea.fi/tietoa_fimeasta/avoin-data' : 'https://fimea.fi/en/about_us/open-data'})[el.dataset.fimea]; });
  document.querySelectorAll('[data-lang-btn]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.langBtn === language)));
  showCurrentTab();
}
// When the row of tabs is wider than the screen, a tab is brought into view with a part of the next one beside it: the tab of the current page, and a
// tab that the keyboard moves to (a browser leaves a tab that is half in view where it is).
function showTab(tab) {
  const nav = tab.parentElement;
  if (!nav) return;
  const left = tab.offsetLeft - nav.offsetLeft, peek = 40;
  nav.scrollLeft = Math.min(left - peek, Math.max(nav.scrollLeft, left + tab.offsetWidth + peek - nav.clientWidth));
}
function showCurrentTab() {
  const tab = document.querySelector('.nav>[aria-current="page"]');
  if (tab) showTab(tab);
}
function wireMenu() {
  const nav = document.querySelector('.nav');
  // Not for a press: a tab that moves under the finger or the pointer would lose the press.
  if (nav && nav.addEventListener) nav.addEventListener('focusin', e => { if (e.target.matches(':focus-visible')) showTab(e.target); });
}
let chromeData = null;
// The register sentence of the old-data warning: the static medicine pages (laake.js) show no interchangeable packages, so they use their own.
let staleRegisterKey = 'staleRegister';
// `{}` stands for a file that did not load. Without the dates nobody can tell whether the data is old, so the notice for old data says that.
function renderChrome(d) {
  chromeData = d;
  const t = copy[language], meta = d.source_metadata || {}, times = [], days = sourceDays(meta);
  if (meta.shortages_last_modified && timestampText(meta.shortages_last_modified)) times.push(`${t.fileChanged(timestampText(meta.shortages_last_modified))}`);
  if (meta.register_last_modified && timestampText(meta.register_last_modified)) times.push(`${t.register}: ${timestampText(meta.register_last_modified)}`);
  if (days.register) times.push(t.registerDate(dateText(days.register)));
  const checked = parsedDate(d.last_checked), snapshot = parsedDate(d.snapshot_date), newer = checked && snapshot && d.snapshot_date > d.last_checked;
  const freshness = freshnessInfo(d), show = !newer && freshness.text;
  if ($('source-times') && snapshot) $('source-times').textContent = [t.latest(dateText(d.snapshot_date)), show ? freshness.text : '', ...times].filter(Boolean).map(x => x.replace(/\.$/, '')).join('. ') + '.';
  // Next to the headline on the home page: when Fimea's file last changed (HTTP Last-Modified) and when our job last checked it.
  if ($('hero-fresh')) {
    $('hero-file').textContent = t.heroFile(days.shortages ? dateText(days.shortages) : t.dateUnknown);
    // One short line; when the check date is missing, the longer text with the page build time still shows.
    $('hero-checked').textContent = !show ? '' : parsedDate(d.last_checked) ? t.heroChecked(dateText(d.last_checked)) : freshness.text;
    $('hero-fresh').hidden = false;
  }
  if ($('stale')) {
    const warnings = staleSources(meta).map(x => x.file === 'shortages' ? t.staleFile(dateText(x.date)) : t[staleRegisterKey](dateText(x.date)));
    if (!newer && freshness.stale) warnings.push(freshness.warning);
    // An older i18n.js that a browser kept does not have the text.
    if ((!snapshot || !d.source_metadata) && t.sourceDown) warnings.push(t.sourceDown);
    $('stale').hidden = !warnings.length; $('stale-text').textContent = warnings.join(' ');
  }
}
function setLanguage(next, render) {
  language = next;
  try { localStorage.setItem('language', language); } catch (_) {}
  applyStatic(); if (chromeData) renderChrome(chromeData); if (render) render();
}
function start(render) {
  document.querySelectorAll('[data-lang-btn]').forEach(b => b.addEventListener('click', () => setLanguage(b.dataset.langBtn, render)));
  wireMenu();
  applyStatic(); if (render) render();
  document.documentElement.classList.remove('i18n-pending');
}
// The last statement of every page script. Without it language.js shows the load error (a script that threw), or repair.js its message (one that did not load).
function markReady() { document.documentElement.dataset.appReady = 'true'; }
// Two data files are shown together only when they carry the same build time. A file with a build time never matches one without.
const sameBuild = (a, b) => (a && a.generated_at) === (b && b.generated_at);
// 'no-cache': the browser asks the host whether its copy is still current, so a copy kept from before a deployment is not read beside new files.
const fetchJson = url => fetch(url, {cache: 'no-cache'}).then(r => { if (!r.ok) throw Error(url); return r.json(); });
let currentPromise;
const loadCurrent = () => currentPromise || (currentPromise = fetchJson('current.json'));
// The small file with the source dates of this build, for pages that load no other data (the EU critical medicines pages).
let sourcePromise;
const loadSource = () => sourcePromise || (sourcePromise = fetchJson('source.json'));
// After a failed check the next one asks again: the visitor was offline, or the site was updated while the page was open.
const forgetSource = () => { sourcePromise = undefined; };
let summaryPromise;
const loadSummary = () => summaryPromise || (summaryPromise = fetchJson('summary.json'));
function showLoadError() {
  const error = $('load-error'), loading = $('loading');
  if (error) error.hidden = false;
  if (loading) loading.hidden = true;
}
function renderCitation(d) {
  if (!$('citation')) return;
  $('citation').textContent = copy[language].citation(dateText(d.snapshot_date), formatDate(new Date(todayUTC())));
  if ($('cite-box')) $('cite-box').hidden = false;
}
function wireCitation() {
  const button = $('copy-cite'); if (!button) return;
  button.addEventListener('click', () => {
    const select = () => { const range = document.createRange(); range.selectNodeContents($('citation')); const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range); };
    const done = () => { $('copy-status').textContent = copy[language].copied; setTimeout(() => { $('copy-status').textContent = ''; }, 2500); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText($('citation').textContent).then(done, select); else select();
  });
}

// ---- Packages in a data file (p/NN.json): the one rule for "is it on the list now" and "what is the company's estimate".
// Used by the medicine page and by My medicines (my.js, patient.js), so there is no second definition.
// package_vnr and package_aliases come from a unique register match. current_vnr is also used by the legacy product join.
const packageNumber = e => /^\d{6}$/.test(e.package_vnr || '') ? e.package_vnr : e.NordicArticleNumber;
const packageMatches = (e, vnr) => e.NordicArticleNumber === vnr || packageNumber(e) === vnr ||
  (Array.isArray(e.package_aliases) && e.package_aliases.includes(vnr));
const packageEvents = shard => shard.events.concat(shard.linked_events || []);

// Finds the package for a number in its data file: the current notices, the one that stands for the package (onePerVnr) first, else the most recent one that left the list.
function lookup(vnr, shard) {
  if (!/^\d{6}$/.test(vnr)) return {state: 'missing', events: []};
  const mine = packageEvents(shard).filter(e => packageMatches(e, vnr));
  const current = mine.filter(e => !e.removed_on).sort(defaultCompare(todayUTC()));
  if (current.length) { const [first] = onePerVnr(current, packageNumber); return {state: statusOf(first), events: [first, ...current.filter(e => e !== first)]}; }
  const last = mine.map(e => e.last_seen || '').sort().pop();
  const gone = onePerVnr(mine.filter(e => (e.last_seen || '') === last));
  if (!gone.length) return {state: 'missing', events: []};
  // The notice that stands for the package goes first; of equal notices the lowest number, as in medicine_pages.representative.
  const [first] = onePerVnr([...gone].sort((a, b) => a.NordicArticleNumber.localeCompare(b.NordicArticleNumber)), packageNumber);
  return {state: 'left', events: [first, ...gone.filter(e => e !== first)]};
}

// ---- Follow: exact packages (by VNR) followed on this device. One localStorage key; only VNR and state are stored, never a name or a text.
// Every read and write is in try/catch. A value that cannot be read is "corrupt": it counts as empty and is not overwritten until the visitor acts.
const FOLLOW_KEY = 'sr-follow-v1', FOLLOW_MAX = 50, FOLLOW_KINDS = ['entered', 'left', 'estimate', 'alone', 'other', 'leaves', 'gone'];
// A package can have one change of each part at a time: its place on the list, the other interchangeable packages, and its date of leaving the market.
const fwPart = kind => ['alone', 'other'].includes(kind) ? 'others' : ['leaves', 'gone'].includes(kind) ? 'market' : 'list';
const fwObject = x => !!x && typeof x === 'object' && !Array.isArray(x);
const fwDate = x => typeof x === 'string' && parsedDate(x) !== null;
const fwEnd = x => x === null || fwDate(x);
const fwTime = x => typeof x === 'string' && !Number.isNaN(Date.parse(x));
const fwVnr = x => typeof x === 'string' && /^\d{6}$/.test(x);
// `alone` (true: no interchangeable package is outside the list; null: the data does not say), `leaves` (the date of leaving the market or null) and `gone` (true: it has left) came
// later than the rest: an item without them, or with a value that cannot be read, has them filled in from the next data file without a change. `at` is the build time (generated_at) of
// the newest file that the item was compared with: several builds can have the same data date.
function fwItem(x) {
  if (!(fwObject(x) && fwVnr(x.vnr) && typeof x.listed === 'boolean' && fwEnd(x.end) && fwDate(x.seen) && fwDate(x.since) && (x.listed || x.end === null))) return null;
  const item = {vnr: x.vnr, listed: x.listed, end: x.end, seen: x.seen, since: x.since};
  if ([true, false, null].includes(x.alone)) item.alone = x.alone;
  if (fwEnd(x.leaves) && typeof x.gone === 'boolean') { item.leaves = x.leaves; item.gone = x.gone; }
  if (fwTime(x.at)) item.at = x.at;
  return item;
}
function fwPending(x) {
  return fwObject(x) && fwVnr(x.vnr) && FOLLOW_KINDS.includes(x.kind) && fwDate(x.date) && fwEnd(x.from) && fwEnd(x.to) && (!['estimate', 'leaves'].includes(x.kind) || x.from !== x.to) && (x.kind !== 'gone' || x.to !== null)
    ? {vnr: x.vnr, kind: x.kind, date: x.date, from: x.from, to: x.to} : null;
}
// Strict parse of the stored text: {status: 'ok' | 'corrupt', items, pending}. Unknown fields are dropped, invalid entries are ignored, nothing is thrown.
function parseFollow(text) {
  const empty = {status: 'ok', items: [], pending: []};
  if (text === null || text === undefined) return empty;
  let d;
  try { d = JSON.parse(text); } catch (_) { return {status: 'corrupt', items: [], pending: []}; }
  if (!fwObject(d) || d.v !== 1 || !Array.isArray(d.items) || !Array.isArray(d.pending)) return {status: 'corrupt', items: [], pending: []};
  const items = [], seen = new Set();
  for (const raw of d.items) {
    const item = fwItem(raw);
    if (item && !seen.has(item.vnr) && items.length < FOLLOW_MAX) { seen.add(item.vnr); items.push(item); }
  }
  const pending = [], marked = new Set();
  for (const raw of d.pending) {
    const entry = fwPending(raw);
    const key = entry && entry.vnr + fwPart(entry.kind);
    if (entry && seen.has(entry.vnr) && !marked.has(key)) { marked.add(key); pending.push(entry); }
  }
  return {status: 'ok', items, pending};
}
// {status: 'ok' | 'corrupt' | 'blocked', items, pending}. 'blocked': the browser does not let the page use its storage.
function readFollow() {
  let text;
  try { text = localStorage.getItem(FOLLOW_KEY); } catch (_) { return {status: 'blocked', items: [], pending: []}; }
  return parseFollow(text);
}
const followText = (items, pending) => JSON.stringify({v: 1, items: items.map(fwItem).filter(Boolean), pending: pending.map(fwPending).filter(Boolean)});
function writeFollow(items, pending) {
  try { localStorage.setItem(FOLLOW_KEY, followText(items, pending)); return true; } catch (_) { return false; }
}
// Read, change and write again, so a change made in another tab in the meantime is not lost. `change({items, pending})` returns the new {items, pending}, or null for no change.
// Returns {ok, changed, status, items, pending}; ok is false when storage is blocked or the write failed (status 'blocked' or 'full').
function updateFollow(change) {
  const now = readFollow();
  if (now.status === 'blocked') return {ok: false, changed: false, status: 'blocked', items: [], pending: []};
  const next = change({items: now.items.map(x => ({...x})), pending: now.pending.map(x => ({...x}))});
  if (!next) return {ok: true, changed: false, status: now.status, items: now.items, pending: now.pending};
  const items = next.items.map(fwItem).filter(Boolean).slice(0, FOLLOW_MAX), vnrs = new Set(items.map(x => x.vnr));
  const pending = next.pending.map(fwPending).filter(x => x && vnrs.has(x.vnr));
  if (!writeFollow(items, pending)) return {ok: false, changed: false, status: 'full', items: now.items, pending: now.pending};
  return {ok: true, changed: true, status: 'ok', items, pending};
}

// What a data file says about one package: {found: false} when the archive has no such package, null when the file cannot be trusted, else {found, listed, end, date, event}.
// listed: on Fimea's list in that file (a current notice, started or starting soon). end: the company's estimated end date of that notice, or null.
// A notice row of the requested package is read only when every field used is there and valid: the state (Valid: K ongoing, E not started yet), removed_on (null or a real date),
// last_seen (a real date) and, when present, UnavailableFrom and EndingDate (real dates). Anything else makes the whole answer "unknown" (null): no status, no change, no write.
const FW_STATES = ['K', 'E'];
const fwOptDate = x => x === undefined || x === null || x === '' || fwDate(x);
const fwRow = e => FW_STATES.includes(e.Valid) && (e.removed_on === null || fwDate(e.removed_on)) && fwDate(e.last_seen) && fwOptDate(e.UnavailableFrom) && fwOptDate(e.EndingDate);
// `build`, when given, is the generated_at of the current.json of this visit: a file of another build is not used (mixed caches, a deployment in between).
function usableShard(d, vnr, build) {
  if (!fwObject(d) || !Array.isArray(d.events) || !fwDate(d.snapshot_date)) return false;
  if (build !== undefined && !(typeof build === 'string' && build !== '' && d.generated_at === build)) return false;
  if (d.linked_events !== undefined && !Array.isArray(d.linked_events)) return false;
  const events = packageEvents(d);
  return events.every(e => fwObject(e) && typeof e.NordicArticleNumber === 'string') && events.filter(e => packageMatches(e, vnr)).every(fwRow);
}
function followView(vnr, shard, build) {
  if (!usableShard(shard, vnr, build)) return null;
  const found = lookup(vnr, shard);
  // A package that was never on the list has no notice: it is known from `packs`, the register's packages of the substance pages.
  const pack = followPack(shard, vnr), market = {...(pack && pack.gone !== null ? {leaves: pack.leaves, gone: pack.gone} : {}), ...(fwTime(shard.generated_at) ? {at: shard.generated_at} : {})};
  if (found.state === 'missing') return {found: !!pack, listed: false, end: null, date: shard.snapshot_date, event: null, pack, ...followForm(shard, vnr), alone: null, ...market};
  const listed = found.state !== 'left', event = found.events[0];
  const alone = listed && ['no_alternative', 'substitute'].includes(event.impact) ? event.impact === 'no_alternative' : null;
  return {found: true, listed, end: listed && event.EndingDate ? event.EndingDate : null, date: shard.snapshot_date, event, pack, ...followForm(shard, vnr, event), alone, ...market};
}
// The form of a package, [Finnish, English], and whether its number has to be shown too (`twin`): another package has the same name, strength, pack size and form, or the form is not known
// (`forms` of the data file, substances.py). Without a row the notice has the form in Finnish, and whether there is another such package is not known.
const followForm = (shard, vnr, event) => formOf(fwObject(shard) && fwObject(shard.forms) ? shard.forms[vnr] : undefined, event);
// The same for a notice of current.json, removed.json or summary.json, which has the row itself.
const noticeForm = e => formOf(e.form_names, e);
function formOf(row, event) {
  const known = Array.isArray(row) && [row[0], row[1]].every(x => typeof x === 'string');
  const form = known ? [row[0], row[1]] : [event && typeof event.form === 'string' ? event.form : '', ''];
  return {form, twin: !known || !form[0] || row[2] === 1};
}
// The line with the form in a row of the list, on a card of the search and on the follow button of the medicine page: the form, and the number when the form is not enough. The number stays on one line.
const vnrShown = vnr => copy[language].mdVnr(vnr).replace(' ', '\u00a0');
const formLine = ({form, twin}, vnr) => formHtml(form) + (twin ? `, ${esc(vnrShown(vnr))}` : '');
// The words of a follow button for a screen reader: all that the button shows, in one piece (WCAG 2.5.3, Label in Name), and then what else tells the package from the others.
const followLabel = (word, shown, rest) => `${word} ${shown.replace(/\u00ad/g, '')}${rest ? `: ${rest}` : ''}`;
const followRest = (e, vnr = '') => [nameWithStrength(e) || e.name, packText(e), vnr ? copy[language].mdVnr(vnr) : ''].filter(Boolean).join(', ');
// What tells a followed package from the others with the same name: the strength, the form, the pack size, and the number when they are not enough. `spec`: the words of a screen reader for a button.
const packageSpec = (e, {form, twin}, vnr) => [nameWithStrength(e) || e.name, formName(form), packText(e), twin ? copy[language].mdVnr(vnr) : ''].filter(Boolean).join(', ');
// The register's row of a package: {name, strength, label: {en, fi}, atc, leaves, gone, ends, ended}, or null when the file has none or it cannot be read. `leaves` is the date of leaving the market
// or null, `gone` whether the register says that it has left, or null when the register does not settle it (then nothing is known about `leaves` either). `ends` is the coming day from which no package of the medicine is on the market, or null; `ended`: none is now.
function followPack(shard, vnr) {
  const row = fwObject(shard.packs) ? shard.packs[vnr] : undefined;
  if (!Array.isArray(row) || row.length !== 8) return null;
  const [name, strength, en, fi, atc, leaves, left, ends] = row;
  return [name, strength, en, fi, atc].every(x => typeof x === 'string') && name !== '' && atc !== '' && [leaves, ends].every(x => x === '' || fwDate(x)) && (left === 0 || (left === null && leaves === '') || ([1, 2].includes(left) && leaves !== ''))
    ? {name, strength, label: {en, fi}, atc, leaves: leaves || null, gone: left === null ? null : left > 0, ends: ends || null, ended: left === 2} : null;
}
// The band of a followed package: [colour, words, date, what the date is ('estimate' or 'leaves')]. Red: on the list. Amber: on the list, starts later. Black: the date of leaving the market of a
// package that is not on the list.
function followBand(v) {
  const t = copy[language];
  if (!v || !v.found) return ['unknown', v === undefined ? t.myLoading : v === null ? t.myUnchecked : t.myNotFound];
  if (v.listed && statusOf(v.event) === 'soon') return ['soon', t.sbStarts, v.event.UnavailableFrom];
  if (v.listed) return ['on', v.end && parsedDate(v.end).valueOf() < todayUTC() ? t.sbPassed : t.sbEnd, v.end || t.notKnown, 'estimate'];
  return v.leaves ? ['go', v.gone ? t.myLeft : t.myLeaves, v.leaves, 'leaves'] : ['off', t.sbNot];
}
// The changes between the saved state of a followed package and what the file says now, at most one of each part (fwPart). What either side does not know is not a change.
// The other interchangeable packages are told only of a package that was on the list when it was last seen and is on it now: `alone` is not known of others.
function followChanges(item, view) {
  if (!view || !view.found) return [];
  const out = [], add = (kind, from = null, to = null) => out.push({vnr: item.vnr, kind, date: view.date, from, to});
  if (item.listed !== view.listed) view.listed ? add('entered', null, view.end) : add('left', item.end);
  else if (view.listed && item.end !== view.end) add('estimate', item.end, view.end);
  if (item.listed && view.listed && item.alone === false && view.alone === true) add('alone');
  if (item.listed && view.listed && item.alone === true && view.alone === false) add('other');
  if (view.leaves !== undefined && item.leaves !== undefined) {
    if (view.gone && !item.gone) add('gone', null, view.leaves);
    else if (!view.gone && item.leaves !== view.leaves) add('leaves', item.leaves, view.leaves);
  }
  return out;
}
// What of the file's answer is not a change to tell: the parts that the saved state did not have yet, and `alone` until the visitor has seen that the package is on the list. What was seen
// is kept while the file does not say.
function followFill(item, view) {
  if (!view || !view.found) return item;
  const kinds = followChanges(item, view).map(p => fwPart(p.kind)), next = {...item, at: view.at || item.at};
  if (!item.listed || item.alone === undefined || (view.alone !== null && !kinds.includes('others'))) next.alone = view.alone;
  if (!kinds.includes('market') && view.leaves !== undefined) { next.leaves = view.leaves; next.gone = view.gone; }
  return next;
}
// Loads the data files of the followed packages, one request for each distinct file (last two digits), and returns Map(vnr -> view or null).
// A file that cannot be loaded or is not usable gives null for its packages: "could not check", no change. `cache` keeps the answers of a visit.
// The files are bound to the build of this visit: a file counts only when its generated_at equals the one of source.json (981 bytes, loaded once and shared). A page that already loads
// current.json for its own use (the home page) shares that load instead of making a second request; both carry the same generated_at. No build, no check.
const followBuild = () => (currentPromise ? loadCurrent() : loadSource()).then(d => fwObject(d) && typeof d.generated_at === 'string' && d.generated_at !== '' ? d.generated_at : null, () => null);
function loadFollowViews(vnrs, cache = new Map()) {
  const shards = [...new Set(vnrs.map(v => v.slice(-2)))];
  return Promise.all([followBuild()].concat(shards.map(s => {
    if (!cache.has(s)) cache.set(s, fetchJson(`p/${s}.json`).then(d => ({d}), () => ({d: null})));
    return cache.get(s);
  }))).then(([build, ...answers]) => {
    const byShard = new Map(shards.map((s, i) => [s, answers[i].d]));
    const views = new Map(vnrs.map(v => { let view = null; try { if (build) view = followView(v, byShard.get(v.slice(-2)), build); } catch (_) {} return [v, view]; }));
    for (const [v, view] of views) if (!view) { cache.delete(v.slice(-2)); forgetSource(); }
    return views;
  });
}
// An answer older than what the visitor already saw (the saved `seen` date), or of an older build than the last one compared, is not compared and not written: it counts as "could not
// check". A page that has been open since an earlier build of the same day would otherwise turn a newer change back. A change of a later day that waits to be read (`pending`) makes an answer old
// too: "not on the list" of yesterday never stands beside "now on the list" of today.
const fwFresh = (item, view, pending) => view && view.date >= item.seen && !(item.at && view.at && Date.parse(view.at) < Date.parse(item.at)) && !pending.some(p => p.vnr === item.vnr && p.date > view.date) ? view : null;
// Whether an answer says anything about the part of a change that waits to be read. A change that it does not know about stays: `alone` of a listed package, and the date of leaving.
const fwKnows = (view, part) => part === 'market' ? view.leaves !== undefined : part === 'others' ? !view.listed || view.alone !== null : true;
// Stores what the comparison found, as the pending changes of each package that could be checked. A package that could not be checked keeps its pending change.
// The saved state is not touched here: it changes only when changes are marked as seen (markSeen) or on first follow. The list is read again first, so an answer that is older than
// what another tab saved (seen, or a change of a later day) writes nothing. When the write fails the change is still returned in `shown` (and `unsaved` is true) so the page can show it for this visit;
// an earlier pending entry that could not be replaced stays, on disk and in `shown`.
function storeChanges(views) {
  let intended = [], disk = [];
  const one = p => [p.vnr, p.kind, p.date, p.from, p.to].join('|');
  const result = updateFollow(({items, pending}) => {
    disk = pending;
    const fresh = item => fwFresh(item, views.get(item.vnr), pending);
    const next = pending.filter(p => { const item = items.find(i => i.vnr === p.vnr), v = item && fresh(item); return item && p.date >= item.seen && !(v && v.found && fwKnows(v, fwPart(p.kind))); });
    for (const item of items) next.push(...followChanges(item, fresh(item)));
    intended = next;
    const key = list => JSON.stringify(list.map(one).sort()), filled = items.map(item => followFill(item, fresh(item)));
    return key(next) === key(pending) && followText(filled, []) === followText(items, []) ? null : {items: filled, pending: next};
  });
  const failed = !result.ok && result.status === 'full';
  const shown = failed ? disk.filter(p => !intended.some(n => n.vnr === p.vnr && fwPart(n.kind) === fwPart(p.kind))).concat(intended) : result.pending;
  return {...result, shown, unsaved: failed && intended.some(n => !disk.some(p => one(p) === one(n)))};
}
// Marks every pending change as seen: the saved state of those packages becomes what the change says (never an older one than what was saved).
// `shown` (optional) is the list of changes the visitor sees when they could not be saved: they are acknowledged from memory.
function markSeen(shown) {
  return updateFollow(({items, pending}) => (shown || pending).length ? {items: items.map(item => {
    return (shown || pending).filter(p => p.vnr === item.vnr && p.date >= item.seen).reduce((now, p) => ({...now, ...followSeen(p), seen: p.date}), item);
  }), pending: []} : null);
}
// What a change makes of the saved state.
function followSeen({kind, to}) {
  return {entered: {listed: true, end: to}, left: {listed: false, end: null, alone: null}, estimate: {listed: true, end: to}, alone: {alone: true}, other: {alone: false},
    leaves: {leaves: to, gone: false}, gone: {leaves: to, gone: true}}[kind];
}
// A package as it is saved when the visitor starts to follow it: everything that the file says now, so that the next change is one.
const followNew = (vnr, view) => ({vnr, listed: view.listed, end: view.end, seen: view.date, since: followToday(), alone: view.alone, leaves: view.leaves, gone: view.gone, at: view.at});
// Whether one of `vnrs` (a package and its earlier numbers) is followed; stops following it; and follows the first of them, unless one is followed already.
// The last two return '' or why it could not: 'limit' or 'full'.
const followHas = (items, vnrs) => items.some(x => vnrs.includes(x.vnr));
function followStop(vnrs) {
  const keep = x => !vnrs.includes(x.vnr);
  return updateFollow(({items, pending}) => ({items: items.filter(keep), pending: pending.filter(keep)})).ok ? '' : 'full';
}
function followAdd(vnrs, view) {
  let why = '';
  const result = updateFollow(({items, pending}) => {
    if (followHas(items, vnrs)) return null;
    why = !view || !view.found ? 'full' : items.length >= FOLLOW_MAX ? 'limit' : '';
    return why ? null : {items: items.concat(followNew(vnrs[0], view)), pending};
  });
  return result.ok ? why : 'full';
}
const followToday = () => new Date(todayUTC()).toISOString().slice(0, 10);
