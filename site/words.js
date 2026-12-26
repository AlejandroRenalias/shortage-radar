// Everyday words ("blood pressure", "verenpaine") in the search of the home page and of the shortage list: the medicines of the group behind the word (words.json, scripts/word_groups.py). The whole typed text must be the
// word, so "flu" does not stand for fluconazole and a longer medicine name is never taken for a word.
const wordKey = text => fold(text).replace(/[\u2019'`\u00b4]/g, '').replace(/[\s-]+/g, ' ').trim();
// The case endings of a Finnish word that keeps its stem ("verenpaineeseen", "sarkyyn"), without accents. Forms with another stem are in the file.
const WORD_ENDINGS = ['t', 'n', 'a', 'ta', 'ja', 'ia', 'in', 'an', 'en', 'on', 'un', 'yn', 'iin', 'een', 'seen', 'eseen', 'tta', 'essa', 'esta', 'ella', 'elle', 'ssa', 'sta', 'lla', 'lta', 'lle', 'ksi', 'jen', 'ien', 'iden', 'ihin', 'ita'];
// "lääke" at the end of a word in all its case endings, with one typing mistake that is common ("lääket", "lääkeitä"). "Lääkitys" and "lääkehoito" are the same.
// A longer word is another word: "unilääkemyrkytys" is a poisoning.
const WORD_LAAKE = /laak(?:ity(?:s|sta|kse(?:n|en|t|ssa|sta|lla|lta|lle|na|ksi)?|ksi(?:a|en|in|ssa|sta|lla|lta|lle))|ehoi(?:to(?:a|on|ja|jen|ihin|na|ina)?|do(?:n|t|i?(?:ssa|sta|lla|lta|lle|ksi)))|k?e|k?een|etta|keeseen|keessa|keesta|keella|keelta|keelle|keena|keeksi|et|k?eet?|k?eiden|keitten|k?eita|keisiin|keissa|keista|keilla|keilta|keille|keina|keiksi)(?:ni|si|nsa|mme|nne|en|an)?$/;
const WORD_TAIL = / ?(?:laake|tabletti|tabletit|pilleri|pillerit|medicines?|medications?|meds|drugs?|tablets?|pills?)$/;
const WORD_HEAD = /^(?:laak(?:e|keet|keita|etta)|(?:medicines?|medications?|meds|drugs?|tablets?|pills?|something) for) /;
const wordCache = new WeakMap();
const wordValid = d => Boolean(d && d.v === 2 && Array.isArray(d.medicines) && Array.isArray(d.groups)
  && d.medicines.every(m => Array.isArray(m) && /^[A-Z]\d\d/.test(m[0]) && m[1] && m[2] && Number.isInteger(m[5]) && Number.isInteger(m[6]) && m[5] >= 0 && m[5] <= m[6] && m[6] > 0 && (m[7] === undefined || Array.isArray(m[7])))
  && Array.isArray(d.not_names) && d.groups.every(g => g && g.fi && g.en && Array.isArray(g.fi_words) && Array.isArray(g.en_words) && Array.isArray(g.rows) && g.rows.length && g.rows.every(i => d.medicines[i])));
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
  const {fi, en} = wordIndex(doc), typed = wordKey(text), one = typed.replace(WORD_LAAKE, 'laake'), words = [...new Set([typed, one, one.replace(WORD_TAIL, ''), typed.replace(WORD_HEAD, '')])].filter(k => k.length > 1);
  // A word can mean one thing in Finnish and another in English: the language of the page decides.
  const [own, other] = language === 'fi' ? [fi, en] : [en, fi];
  for (const k of words) if (own.has(k) || other.has(k)) return own.get(k) || other.get(k);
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
// Whether the typed text is an everyday word without a group for which no similar names are offered: medicines for cancer and a poisoning ("syöpä" is near the names Soparyx and Canderion).
const wordAlone = (text, doc) => Boolean(doc) && (index => [wordKey(text), wordKey(text).replace(WORD_LAAKE, 'laake')].some(k => index.has(k) || WORD_ENDINGS.some(ending => k.endsWith(ending) && index.has(k.slice(0, -ending.length)))))(new Set(doc.not_names.map(wordKey)));
const groupTitle = g => language === 'fi' ? g.fi : g.en;
// What must be read before the list. The package leaflet of Toilax says not to use it with sudden, strong or undefined belly pain (not every laxative has this in its leaflet), and "kova vatsa" (a hard belly) can be more than constipation.
const careNote = groups => groups.some(g => g.id === 'constipation') ? `<p class="care-note">${esc(copy[language].bellyPain)}</p>` : '';
// Words of an emergency, as wordKey writes them, anywhere in the typed text ("medicine for chest pain"). They stand here and not in words.json, so that the message needs no file that is still on its way
// or failed. 'call': 112 is the whole answer. 'pain': a line above the usual answer. "Rasitusrintakipu" (angina pectoris) is a group of its own.
const URGENT = [
  ['call', /\b(?:chest ?pains?|pains? in (?:my |the )?chest|chest (?:hurts|is hurting)|heart ?attacks?|strokes?)\b|(?<!rasitus )\brinta ?ki[pv]u|\bki[pv]u[a-z]* rinnassa\b|\brintaan (?:sattuu|koskee)\b|\bsydan ?(?:kohtau|infarkt)|\binfarkt|\baivo ?(?:infarkt|halvau|verenvuo|verenkiertohairio)/,
    ['chest pain', 'heart attack', 'stroke', 'rintakipu', 'sydankohtaus', 'sydaninfarkti', 'aivoinfarkti', 'aivohalvaus']],
  ['pain', /\b(?:stomach|belly|tummy|abdominal) ?(?:aches?|pains?|cramps?|hurts)\b|\bpains? in (?:my |the )?(?:stomach|belly|tummy|abdomen)\b|\b(?:ala|yla)?(?:vatsa|maha) ?(?:ki[pv]u|sar[ky]|kramp|kouristu|(?:on )?kipea)|\b(?:vatsaan|mahaan) (?:sattuu|koskee)\b/,
    ['stomach ache', 'stomach pain', 'belly pain', 'vatsakipu', 'mahakipu']]];
const urgentOf = text => (URGENT.find(([, words]) => words.test(wordKey(text))) || [''])[0];
// The same with one typing mistake after the first letter ("strok"), for a text that has no answer of its own.
const nearUrgent = text => { const q = wordKey(text); return urgentOf(text) || (q.length < 5 ? '' : (URGENT.find(([, , words]) => words.some(k => k[0] === q[0] && editDistance(q, k, 1) === 1)) || [''])[0]); };
const urgentMarkup = () => (t => `<p class="care-note"><b>${esc(t.urgentCall)}</b> ${esc(t.urgentLimit)}</p><p class="urgent-name">${esc(t.urgentName)}</p>`)(copy[language]);
const painMarkup = () => `<p class="care-note">${esc(copy[language].urgentPain)}</p>`;
// Whether a listed package is one of the medicines of a group. `names` limits a code with several uses to some of its products, written as a name, a name and strength (and form), or a
// strength alone; a product ends at a space, so "Xeljanz 1 mg" is not "Xeljanz 1 mg/ml". The same rule as of_product in scripts/word_groups.py.
// `waiting` has the numbers of the packages that are left out because nobody has checked what they are approved for.
const productOf = e => `${e.name || ''} ${e.strength || ''}`.replace(/\s+/g, ' ').trim();
function wordHas(g, doc, e) {
  const label = `${productOf(e)} `, among = products => products.some(x => `${label}${e.form || ''} `.startsWith(`${x} `) || (/^\d/.test(x) && label.endsWith(` ${x} `) && !/[+/] $/.test(label.slice(0, -x.length - 1))));
  return g.rows.some(i => { const [only, without, waiting = []] = (doc.names || {})[i] || [[], []]; return doc.medicines[i][0] === e.atc && !waiting.includes(e.NordicArticleNumber) && !waiting.includes(e.current_vnr) && (!only.length || among(only)) && !among(without); });
}
