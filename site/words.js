// Everyday words ("blood pressure", "verenpaine") in the search of the home page and of the shortage list: the medicines of the group behind the word (words.json, scripts/word_groups.py). The whole typed text must be the
// word, so "flu" does not stand for fluconazole and a longer medicine name is never taken for a word.
const wordKey = text => fold(text).replace(/[\u2019'`\u00b4]/g, '').replace(/[\s-]+/g, ' ').trim();
// The case endings of a Finnish word that keeps its stem ("verenpaineeseen", "sarkyyn"), without accents. Forms with another stem are in the file.
const WORD_ENDINGS = ['t', 'n', 'a', 'ta', 'ja', 'ia', 'in', 'an', 'en', 'on', 'un', 'yn', 'iin', 'een', 'seen', 'eseen', 'tta', 'essa', 'esta', 'ella', 'elle', 'ssa', 'sta', 'lla', 'lta', 'lle', 'ksi', 'jen', 'ien', 'iden', 'ihin', 'ita'];
const WORD_TAIL = / ?(?:laake|tabletti|tabletit|pilleri|pillerit|medicines?|medications?|meds|drugs?|tablets?|pills?)$/;
const WORD_HEAD = /^(?:laak(?:e|keet|keita|etta)|(?:medicines?|medications?|meds|drugs?|tablets?|pills?|something) for) /;
const wordCache = new WeakMap();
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
const groupTitle = g => language === 'fi' ? g.fi : g.en;
// Whether a listed package is one of the medicines of a group. `names` limits a code with two uses to some of its trade names.
function wordHas(g, doc, e) {
  return g.rows.some(i => { const [only, without] = (doc.names || {})[i] || ['', []], name = e.name || ''; return doc.medicines[i][0] === e.atc && name.startsWith(only) && !without.some(x => name.startsWith(x)); });
}
