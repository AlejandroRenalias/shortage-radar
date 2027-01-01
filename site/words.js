// Everyday words ("blood pressure", "verenpaine") in the search of the home page and of the shortage list: the medicines of the group behind the word (words.json, scripts/word_groups.py). The whole typed text must be the
// word, so "flu" does not stand for fluconazole and a longer medicine name is never taken for a word.
const wordKey = text => fold(text).replace(/[\u2019'`\u00b4]/g, '').replace(/[\s-]+/g, ' ').trim();
// The case endings of a Finnish word that keeps its stem ("verenpaineeseen", "sarkyyn"), without accents. Forms with another stem are in the file.
const WORD_ENDINGS = ['t', 'n', 'a', 'ta', 'ja', 'ia', 'in', 'an', 'en', 'on', 'un', 'yn', 'iin', 'een', 'seen', 'eseen', 'tta', 'essa', 'esta', 'ista', 'ella', 'elle', 'ssa', 'sta', 'lla', 'lta', 'lle', 'ksi', 'jen', 'ien', 'iden', 'ihin', 'ita'];
// The stems that change before an ending ("kivusta", "silmätipoista", "tulehduksesta"), each with the end of the word that is in the file. A changed stem counts only when that word is there.
const WORD_STEMS = [[/kivui?$/, 'kipu'], [/saryi?$/, 'sarky'], [/tip(?:a|p?oi)$/, 'tippa'], [/([aio])ko$/, '$1kko'], [/kihdi$/, 'kihti'], [/taudi$/, 'tauti'], [/taudei$/, 'tauti'], [/lahdo$/, 'lahto'], [/([uaei])kse$/, '$1s'], [/nni$/, 'nti'], [/do$/, 'to'], [/u(?:ks[ei]|de|t)$/, 'us'], [/y(?:ks[ei]|de|t)$/, 'ys'],
  [/s[ei]$/, 'nen'], [/e$/, 'i'], [/([^t])ti$/, '$1tti'], [/([^p])pi$/, '$1ppi'], [/([^k])ki$/, '$1kki'], [/syovi?a?$/, 'syopa']];
// The words in `has` of which the text is a case form: the ending is taken off, and the stem is read as it is or changed back.
function stemsOf(k, has) {
  for (const ending of WORD_ENDINGS) { const stem = k.slice(0, -ending.length); if (k.endsWith(ending) && stem.length > 3 && has(stem)) return stem; }
  for (const ending of WORD_ENDINGS) {
    const stem = k.slice(0, -ending.length);
    if (k.endsWith(ending) && stem.length > 3) for (const [weak, strong] of WORD_STEMS) { const word = stem.replace(weak, strong); if (word !== stem && has(word)) return word; }
  }
  return null;
}
// "lääke" at the end of a word in all its case endings, with one typing mistake that is common ("lääket", "lääkeitä"). "Lääkitys" and "lääkehoito" are the same.
// A longer word is another word: "unilääkemyrkytys" is a poisoning.
const WORD_LAAKE = /laak(?:ity(?:s|sta|kse(?:n|en|t|ssa|sta|lla|lta|lle|na|ksi)?|ksi(?:a|en|in|ssa|sta|lla|lta|lle))|ehoi(?:to(?:a|on|ja|jen|ihin|na|ina)?|do(?:n|t|i?(?:ssa|sta|lla|lta|lle|ksi)))|k?e|k?een|etta|keeseen|keessa|keesta|keella|keelta|keelle|keena|keeksi|et|k?eet?|k?eiden|keitten|k?eita|keisiin|keissa|keista|keilla|keilta|keille|keina|keiksi)(?:ni|si|nsa|mme|nne|en|an)?$/;
const WORD_TAIL = / ?(?:laake|tabletti|tabletit|pilleri|pillerit|medicines?|medications?|meds|drugs?|tablets?|pills?)$/;
const WORD_HEAD = /^(?:laak(?:e|keet|keita|etta)|(?:medicines?|medications?|meds|drugs?|tablets?|pills?|something) for) /;
// "Antibiotics for a sinus infection", with the words for an infection that has a group of antibiotics: not "antibiotics for eczema", whose group has other medicines.
const WORD_ANTIBIOTIC = /^antibiotics? for (?:an? )?/;
const wordCache = new WeakMap();
// `names` says which products of a medicine count ([only these, not these, package numbers that wait for a check]). A file without it, or with a part that cannot be read, would show medicines
// that are not approved for the illness, so it is not used.
const wordNames = (names, medicines) => Boolean(names) && typeof names === 'object' && !Array.isArray(names) && Object.entries(names).every(([i, parts]) => /^\d+$/.test(i) && medicines[i]
  && Array.isArray(parts) && [2, 3].includes(parts.length) && parts.every(part => Array.isArray(part) && part.every(x => typeof x === 'string' && x)) && parts.some(part => part.length));
// `limits` has the size of each entry of `names` ({place: [only these, not these, waiting]}): without it an entry that is missing, or that has lost a part, would look like a medicine whose products all count.
const wordLimits = (names, limits) => Boolean(limits) && typeof limits === 'object' && !Array.isArray(limits) && Object.keys(limits).length === Object.keys(names).length
  && Object.entries(limits).every(([i, sizes]) => names[i] && Array.isArray(sizes) && sizes.length === 3 && sizes.every((n, k) => n === (names[i][k] || []).length));
const wordValid = d => Boolean(d && d.v === 2 && Array.isArray(d.medicines) && Array.isArray(d.groups)
  && d.medicines.every(m => Array.isArray(m) && /^[A-Z]\d\d/.test(m[0]) && m[1] && m[2] && Number.isInteger(m[5]) && Number.isInteger(m[6]) && m[5] >= 0 && m[5] <= m[6] && m[6] > 0 && (m[7] === undefined || Array.isArray(m[7])))
  && wordNames(d.names, d.medicines) && Array.isArray(d.not_names) && wordLimits(d.names, d.limits) && d.groups.every(g => g && g.fi && g.en && Array.isArray(g.fi_words) && Array.isArray(g.en_words) && Array.isArray(g.rows) && g.rows.length && g.rows.every(i => d.medicines[i])));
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
  for (const k of words) { const stem = stemsOf(k, word => fi.has(word)); if (stem) return fi.get(stem); }
  // The infection is read like any other text ("antibiotics for ear infections"). The medicines for a urinary infection are antibiotics but for one.
  const infection = WORD_ANTIBIOTIC.test(typed) ? wordGroups(typed.replace(WORD_ANTIBIOTIC, ''), doc).filter(g => WORD_ANTIBIOTIC.test(wordKey(g.en)) || g.id === 'urinary-infection') : [];
  if (infection.length) return infection;
  return alarmGroups(doc, urgentOf(text));
}
// The groups for "Did you mean": most of a word is typed, or the whole word with one typing mistake after its first letter. A wider guess would answer another word:
// "krooninen" is not a mistyped "krooninen urtikaria", "bleeding" is near "sleeping", and "haava" (a wound) begins the Finnish name of ulcerative colitis.
function nearGroups(text, doc) {
  const q = wordKey(text);
  if (!doc || q.length < 4) return {begins: false, groups: []};
  const {fi, en} = wordIndex(doc), all = [...fi, ...en], begins = all.filter(([k]) => k.startsWith(q) && q.length >= k.length * 0.6);
  const forms = [q, q.replace(/s$/, '')].map(form => parseLabel(form));
  const mistyped = k => k.length > 4 && k[0] === q[0] && Math.abs(k.length - q.length) < 3 && forms.some(form => { const score = fuzzyScore({name: k}, form); return score > 0 && score <= 1; });
  const found = begins.length ? begins : all.filter(([k]) => mistyped(k));
  return {begins: begins.length > 0, groups: [...new Set(found.flatMap(([, groups]) => groups))].slice(0, 5)};
}
// Whether the typed text is an everyday word without a group for which no similar names are offered: medicines for cancer and a poisoning ("syöpä" is near the names Soparyx and Canderion).
const wordAlone = (text, doc) => Boolean(doc) && (index => [wordKey(text), wordKey(text).replace(WORD_LAAKE, 'laake')].some(k => index.has(k) || stemsOf(k, word => index.has(word))))(new Set(doc.not_names.map(wordKey)));
const groupTitle = g => language === 'fi' ? g.fi : g.en;
// What must be read before the list. The package leaflet of Toilax says not to use it with sudden, strong or undefined belly pain (not every laxative has this in its leaflet), and "kova vatsa" (a hard belly) can be more than constipation.
const careNote = groups => groups.some(g => g.id === 'constipation' || g.id === 'enema') ? `<p class="care-note">${esc(copy[language].bellyPain)}</p>` : '';
// Words of an emergency, as wordKey writes them, anywhere in the typed text ("medicine for chest pain"). They stand here and not in words.json, so that the message needs no file that is still on its way
// or failed. The first that fits decides. 'call': 112 is the whole answer. 'poison': 112 or the Poison Information Centre, and no medicine. 'crisis': 112 or a crisis helpline, and no medicine. 'tia': 112, also when it is over. 'battery': 112 or the Poison Information Centre. 'sepsis': emergency care or 112. 'allergy', 'breath' and 'sugar': 112, and some medicines under it. 'pain': a line above the usual answer. "Rasitusrintakipu" (angina pectoris) is a group of its own.
// Finnish says a pain in many ways and in any order ("rintaan sattuu", "sattuu rintaan", "rinnassa on kova kipu"): a place and a word for pain are enough.
const ACHES = String.raw`(?:ki[pv]u|kipe|satt|koske|sark|purista|pist|kourist|kramp)[a-z]*`;
const PAIN_IN = place => String.raw`\b(?:${place})\b.*\b${ACHES}|\b${ACHES}.*\b(?:${place})\b`;
// Medicines as something that was taken: in Finnish in the forms after "liikaa" and "monta", so not "lääke".
const DOSES = '(?:pill|tablet|capsule|medic|drug|insulin|paracetamol|ibuprofen|panadol|burana|painkiller)';
const ANNOKSET = '(?:laakett|laakke|piller|tablet|kapsel|insuliin|paracetamol|parasetamol|ibuprof|panadol|burana)';
// Oneself, in the forms after a verb.
const ONESELF = '(?:my ?self|himself|herself|themselves)';
const ITSENI = 'itse(?:ni|nsa|ani|aan)';
const OTTI = 'otin|otti|ottanut|soin|soi|syonyt|nielin|nieli|niellyt|nielaisin|nielaisi|nielaissut|join|joi|juonut';
// The start of a pattern for a text without these words. An animal needs a vet.
const NOT_WITH = words => `^(?!.*\\b(?:${words})\\b)`;
const NOT_ANIMAL = NOT_WITH('dogs?|cats?|pets?|puppy|kitten|koira[a-z]*|kissa[a-z]*|lemmik[a-z]*|elai[a-z]*');
// Medicines against seizures, asked for as such: someone with epilepsy looks for them. Only as the whole text, so "having a seizure, medicine" is still an emergency.
const SEIZURE_MEDICINE = '(?:seizure (?:medicines?|medications?|meds|drugs?|tablets?|pills?)|(?:medicines?|medications?|meds|drugs?|tablets?|pills?) for seizures|laak(?:e|keet|etta|keita|itys) (?:epilepsia|kouristus) ?kohtauksiin)$';
// A stiff muscle or joint, only when every word of the text is about it: "arms and legs are seizing" and "he is back seizing again" are a seizure.
const STIFF = '(?=.*\\b(?:muscles?|knees?|backs?|necks?|hips?|shoulders?|joints?|jaws?)\\b)(?:(?:my|the|both|left|right|lower|upper|and|is|are|keeps?|in|for|at|night|medicines?|pains?|muscles?|knees?|backs?|necks?|hips?|shoulders?|joints?|jaws?|s(?:ei|ie)zing)(?: |$))+$';
const URGENT = [
  // A stroke that can already be over. "Halvaus" is also a facial palsy, polio ("lapsihalvaus") and sleep paralysis, so only alone.
  ['tia', new RegExp([String.raw`^tia$|\btia(?::?n)? ?(?:kohtau|oire|attack|symptom)|\b(?:had|has|having|after) (?:a )?tia\b|\bmini ?strokes?\b|\btransient isch|\bohimenev[a-z]* aivo`,
    String.raw`^(?:laake )?halvau(?:s|ksen|kseen|sta)$|\bhalvaus ?(?:oire|kohtau)|\bhalvauksen oire|\bs(?:ain|ai|aanut) halvauksen|^halvaantu(?:nut|minen|u|i)$|\b(?:puoli|kasi|jalka) (?:on )?halvaantu|^(?:sudden )?paralysis$|^paraly[sz]ed$|\bone side (?:is )?paraly[sz]ed`,
    String.raw`\bsuupieli (?:roikkuu|roikkui|riippuu)|\bpuhe (?:puuroutu|sammaltaa)|\bfac(?:e|ial) (?:is )?droop|\bdrooping (?:face|mouth)|\bslurred speech|\bspeech is slurred`].join('|')), []],
  ['call', new RegExp([String.raw`\bchest ?(?:is |feels )?(?:pain|ache|aching|hurt|tight|pressure)|\b(?:sore|tight|painful) chest\b|\b(?:pains?|pressure|tightness) in (?:my |the |left |right )*chest\b`,
    String.raw`\bheart ?(?:attack|pain)s?\b|\bstrokes?\b|\bcardiac arrest\b|\bmyocardial infarction\b|\bbrain (?:ha?emorrhage|bleed)`,
    String.raw`(?<!\brasitu(?:s|ksen) )\brinta ?(?:kehan? ?|lastan? ?)?ki[pv]u|\bsydan ?(?:kohtau|infarkt|ki[pv]u|pysahdy|veritulp)|\bsydamen ?(?:kohtau|pysahdy)|\binfarkt`,
    String.raw`\baivo ?(?:infarkt|halvau|verenvuo|tuko|veritulp|verenkiertohairio)|\baivoverenkierron hairio`,
    // Not awake, not breathing, choking and a seizure. "Kouristus" alone or of a child is a seizure, but it can also be a cramp in the stomach or a leg.
    String.raw`\bunconscious|\b(?:lost|los(?:s of|es|ing)) consciousness|\bunresponsive\b|\b(?:passed|blacked) out\b|\b(?:not|stopped|isnt|doesnt|wont|cant) (?:breathing|breathes|wake|waking)\b|\b(?:doesnt|does not|isnt|will not) breathe?\b|\bdoes not wake|\bchok(?:ing|ed)\b|^(?!${SEIZURE_MEDICINE}).*(?<!\banti )\bseizures?\b|^(?!${STIFF}).*\bs(?:ei|ie)zing\b(?! up\b)|\b(?:child|baby|toddler|infant|kid|son|daughter|he|she|husband|wife|mother|mum|mom|father|dad|man|woman|person)\b.*\bs(?:ei|ie)zing up\b|\bconvuls(?:ion|ing)|\b(?:epileptic|having a) fits?\b`,
    String.raw`\btajuton|\btajuttom|\btajunnan ?(?:menet|hair)|\bmenet[a-z]* tajun|\btaju(?:nta(?:ni|nsa)?)? (?:on )?(?:pois|meni|lahti|menny|menetet)|\b(?:en|ei) (?:heraa|hengita)\b|\btukeh(?:tu|du)|^(?!${SEIZURE_MEDICINE}).*\b(?:kouristus|epilep[a-z]*) ?kohtau|\bkuumekouristu|^kouristu(?:s|sta|kset|ksia|ksen)$`,
    String.raw`^(?!.*\b(?:vats|maha|masu|jala|jalk|pohke|pohje|varpa|reis|reid|lihas|kuukaut)).*(?:\bkouristel|\bkourist.*\b(?:lapse|lapsi|vauva)|\b(?:lapse|lapsi|vauva).*\bkourist)`,
    PAIN_IN('rintaa?n?i?|rinnassa(?:ni)?|rintakeha[a-z]*|rintalasta[a-z]*|sydameen(?:i)?|sydameni|sydamessa(?:ni)?|sydanta(?:ni)?')].join('|')),
    ['chest pain', 'heart attack', 'stroke', 'rintakipu', 'sydankohtaus', 'sydaninfarkti', 'aivoinfarkti', 'aivohalvaus', 'unconscious', 'seizure', 'seizing', 'tajuton', 'kouristuskohtaus']],
  // A swallowed battery, or one in the nose or an ear. "Button battery" alone too, but not beside a device that uses it.
  ['battery', new RegExp(NOT_ANIMAL + String.raw`(?:${NOT_WITH('meters?|hearing|watch|remote|thermometer|scales?|cr ?\\d+|kuulo[a-z]*|[a-z]*mittar[a-z]*|kello[a-z]*|kauko[a-z]*|vaaka[a-z]*')}.*(?:\bbutton (?:cell )?batter(?:y|ies)\b|\b(?:nappi|kolikko) ?(?:parist|patter))|.*(?:\b(?:swallow[a-z]*|ate|eaten|ingested) .*\bbatter(?:y|ies)\b|\bbatter(?:y|ies)\b.*\b(?:swallow[a-z]*|(?:in|into|up) (?:my |the |his |her |a )?(?:childs |babys |sons |daughters )?(?:nose|ear|throat|stomach|mouth))\b|\b(?:${OTTI}|niel[a-z]*)\b.*\b[a-z]*(?:parist|patteri)|\b[a-z]*(?:parist|patteri)[a-z]* .*\b(?:${OTTI}|niel[a-z]*|nena[a-z]*|sierai[a-z]*|korvassa|korvaan|kurku[a-z]*|vatsa[a-z]*|maha[a-z]*|ruokatorv[a-z]*|suussa|suuhun)\b))`),
    ['button battery', 'nappiparisto']],
  // "Poisoning" is not a venom ("ampiaisen myrkky" is in the names of allergy vaccines), a food poisoning, a blood poisoning, pre-eclampsia ("raskausmyrkytys") or a poisoned animal: these need other help.
  // "Too much" counts right before a medicine or after a word for taking it, because it also describes an illness ("lääke kun hikoilee liikaa").
  ['poison', new RegExp([String.raw`\boverdos(?:e|es|ed|ing)\b|yliannos`,
    String.raw`^(?!.*\b(?:dogs?|cats?|pets?|puppy|kitten)\b).*(?<!\b(?:food|blood) )\bpoison(?:s|ed|ing|ous)?\b(?! ivy)`,
    String.raw`^(?!.*\b(?:koira|kissa|kisso|lemmik|elai)).*(?<!\b(?:ruoka|ruuan|ruoan|veren|raskau[a-z]*) ?)myrkyty[sk]|^myrkkya?$|^(?!.*\b(?:koira|kissa|kisso|lemmik|elai)).*\bmyrkylli`,
    String.raw`\b(?:take|took|taken|swallowed|ate|eaten|had|drank|drunk|gave|given) (?:way |far )?too (?:many|much)\b.*\b${DOSES}|\btoo (?:many|much) (?:of )?(?:my |the |his |her )?${DOSES}`,
    String.raw`\b(?:child|baby|toddler|kid|son|daughter|year old) (?:(?!not|never|hasnt|didnt)[a-z]+ ){0,3}(?:ate|eaten|swallowed|drank|drunk)\b.*\b${DOSES}|\baccidentally (?:took|taken|ate|eaten|swallowed|drank) .*\b${DOSES}|\b(?:swallowed|drank|drunk) .*\b(?:bleach|detergent)|\b(?:took|taken|swallowed|ate|eaten) (?:\d{2,} (?!m?c?g\b|ml\b)(?:[a-z]+ )?${DOSES}|.*\b${DOSES}.*\b(?:die|kill|suicid))`,
    String.raw`\b(?:liikaa|liian paljon) [a-z]*${ANNOKSET}|\bliian (?:monta|monia) (?:[a-z]+ ){0,2}[a-z]*${ANNOKSET}|${ANNOKSET}[a-z]* (?:(?:${OTTI}|otettua) )?(?:liikaa|liian (?:monta|paljon))$|${ANNOKSET}[a-z]* (?:${OTTI}|otettua) (?:liikaa|liian (?:monta|paljon))\b`,
    String.raw`\b(?:lapsi|lapseni|taapero|vauva|poika|poikani|tytto|tyttareni|vuotias) (?:(?!ei )[a-z]+ ){0,3}(?:soi|syonyt|nieli|niellyt|nielaisi|nielaissut|joi|juonut)\b.*${ANNOKSET}|\b(?:${OTTI})\b.*(?:\bmyrkk|pesuaine)|\b(?:${OTTI}) (?:\d{2,} (?!m?c?g\b|ml\b)(?:[a-z]+ )?[a-z]*${ANNOKSET}|.*${ANNOKSET}.*(?:\bkuolla\b|\btappa|\bitsemurh))`].join('|')),
    ['poisoning', 'overdose', 'myrkytys', 'yliannostus']],
  // Thoughts of suicide and of hurting oneself, also as a question about a deadly amount. Not an accident ("cut myself"), not the fear of dying ("dont want to die"), and not lice, germs or an animal.
  ['crisis', new RegExp([String.raw`\bsu(?:icid|icd|cid|isid|iside|cide)|\bself ?(?:harm|injur)|\b(?:kill|killed|killing|harm|harming|hang|hanging) ${ONESELF}|\bcutting ${ONESELF}|\bcut(?:ting)? (?:my|his|her) wrists?\b|\b(?:want to|wants to|going to|thinking of|thinking about|thoughts of) hurt(?:ing)? ${ONESELF}|\bhurt(?:ing)? ${ONESELF} on purpose`,
    String.raw`\b(?:end|ending|ended|take|taking|took|taken) (?:my|his|her|their) (?:own )?life(?:$| (?:now|today|tonight|with|and|by|because)\b)|\bend it all\b|(?<!\b(?:dont|do not|doesnt|does not|didnt|not) )\b(?:want|wants|wanted|wish) to (?:die|be dead)\b|(?<!\b(?:dont|do not|doesnt|not) )\bwanna die\b|\b(?:how|ways?) (?:can i |do i |could i |should i )?(?:to )?die\b|^to die$|\bwish i (?:was|were) dead\b|\bpainless death\b`,
    String.raw`\b(?:dont|do not|doesnt|does not) (?:want to|wanna) (?:live|be alive)\b(?! (?:in|near|at|on)\b)|\bno (?:reason|point) (?:to live|in living)\b`,
    String.raw`^(?!.*\b(?:lice|louse|worms?|fung[a-z]*|bacteria|germs?|virus(?:es)?|mites?|bugs?|dogs?|cats?|pets?|horses?)\b).*(?:\b(?:pills?|tablets?|enough|much|many)\b.*\bto die\b|\b(?:lethal|fatal|deadly)\b.*\b(?:dose|amount)|\b(?:dose|amount|much|many)\b.*\b(?:lethal|fatal|deadly)\b|\b(?:much|many|pills?|tablets?|what|which)\b.*\bkills? (?:me|you|a person|an adult|someone)\b)`,
    String.raw`\bitsemurh|\bitsari\b|\bitse ?tuho|\b(?:tapan|tappaa|tappaisin|tappoi|tapoin|tappanut|tappamaan|tappaakse[a-z]*|hirttaa|hirtan|hirtti) ${ITSENI}|\b${ITSENI} (?:tappami|tappaa|vahingoitt|satutta|viilt)|\b(?:haluan|haluaa|haluaisin|aion|mieli) (?:satuttaa|vahingoittaa) ${ITSENI}|\bsatut[a-z]* itsea(?:ni|an)\b|\bviil[lst][a-z]* (?:${ITSENI}|rante)|\bviiltel`,
    String.raw`(?<!\b(?:en|ei|emme) )\b(?:halua[a-z]*|haluun|tahdon|tahtoo|toivon|toivoisin|mieli) kuolla\b|\b(?:miten|kuinka|tapa|keino) (?:voi |voisi |voisin |voin )?kuolla\b|\b(?:monta|montako|paljonko|tarpeeksi)\b.*\bkuolla\b|^kuolla$|\bkivuton kuolema|\bolisin(?:pa)? kuollut\b`,
    String.raw`\b(?:en|ei) (?:enaa )?(?:halua|jaksa|tahdo) (?:enaa )?elaa\b|\b(?:paat|lopet)[a-z]* (?:paiva|elama)(?:ni|nsa)\b`,
    String.raw`^(?!.*(?:\btait|\bkoira|\bkissa|\bhevo|\belai|bakteer|\bsien|\bmado|\bmato|\bpunk|\blois)).*(?:\b(?:tappav|kuolettav)[a-z]* (?:annos|annokse|maar)|\b(?:monta|montako|paljon|paljonko|mika|mitka)\b.*\btappa(?:a|vat|isi)(?:$| (?:ihmi|aikui|minu)))`].join('|')),
    ['suicide', 'suicidal', 'self harm', 'itsemurha', 'itsetuhoinen', 'itsetuhoisuus']],
  ['sepsis', new RegExp(NOT_ANIMAL + String.raw`.*(?:\bsepsi|\bseptic shock|\bsepti[ck]a?emi|\bseptinen (?:infekt|s[ho]*kki)|\bblood ?(?:stream )?(?:poison|infection)|\binfection in (?:the |my |his |her )?blood|\bverenmyrkyty)`), ['sepsis', 'septic shock', 'blood poisoning', 'verenmyrkytys', 'septinen sokki']],
  // Not "hypoglycaemic medicines", which lower the blood sugar, not food with little sugar, and not a question about a side effect.
  ['sugar', new RegExp(NOT_ANIMAL + NOT_WITH('caus(?:e|es|ed|ing)|side effects?|risk|without|aiheut[a-z]*|haittavaik[a-z]*|riski[a-z]*|ilman') + String.raw`.*(?:` + [String.raw`\bhypogl[yi][ck]a?emia|\bhypogl[yi]c(?:a?e)mic (?:episode|attack|shock|coma)|\bdiabetic hypo\b|\blow (?:blood ?)?(?:sugars?|glucose)$|\blow blood ?(?:sugars?|glucose)\b|\b(?:sugars?|glucose) (?:(?:is|are|was|went|goes|too|very|so|really|dangerously) )*low$|\bblood ?(?:sugars?|glucose) (?:(?:is|are|was|went|goes|too|very|so|really|dangerously) )*low\b|\bblood ?(?:sugar|glucose) (?:has )?(?:dropped|crashed)|\binsulin shock`,
    String.raw`\bhypoglykeemi(?:nen|sen) (?:kohtau|s[ho]*kki|kooma)|\b(?:matal|alha[il])[a-z]* ?(?:verensokeri|sokeri(?:t|ni)?$)|\b(?:veren)?sokeri(?:t|ni|nsa)? (?:(?:on|oli|ovat|menee|meni|liian|tosi|hyvin|todella) )*(?:matala|alhai|alhaal)|\bverensokeri(?:ni|nsa)? (?:laski|putosi|romahti|tippui)\b|\binsuliini ?s[ho]*k(?:ki|is)`].join('|') + ')'),
    ['hypoglykemia', 'hypoglycaemia', 'hypoglycemia', 'low blood sugar', 'matala verensokeri', 'insuliinisokki']],
  ['allergy', new RegExp([String.raw`\banaphyla|\ballergic (?:reaction|shock|attack)|\ballergy (?:attack|reaction)|\bthroat (?:is )?(?:closing|swelling)`,
    String.raw`\banafyla|\ballergi(?:nen|sen|sta|seen|set|sia) ?(?:reakt|kohtau|s[ho]*kki)|\ballergia ?(?:reakt|kohtau|s[ho]*kki)|\byliherkkyys ?(?:reakt|kohtau|s[ho]*kki)|\bkurkku(?:ni|nsa|si)? (?:(?:on|alkoi|alkaa|alkanut|nyt|nopeasti|akkia|yhtakkia) )*turpo(?:aa|o|si|aminen|amaan|amassa|ilee)\b|\bkurkku(?:ni|nsa|si)? (?:(?:on|nyt|nopeasti|akkia|yhtakkia) )*(?:alkaa|alkoi|alkanut) (?:(?:nyt|nopeasti|akkia|yhtakkia) )*turvota\b|\bkurkku(?:ni|nsa|si)? tuntuu turpoavan\b|\bkurkun turpoami`].join('|')),
    ['anaphylaxis', 'allergic reaction', 'anafylaksia', 'allerginen reaktio', 'kurkku turpoaa']],
  ['breath', new RegExp([String.raw`\bshort(?:ness)? (?:of )?breath|\bbreathless|\bout of breath\b|\bdyspno?ea\b|\bgasping\b|\b(?:difficult|hard|trouble|struggl|problem)[a-z]* (?:to |in |with )?breath|\bbreathing (?:is )?(?:difficult|hard|problem|trouble)|\b(?:cant|cannot|can not|couldnt|could not|not able to|unable to) breathe?\b`,
    String.raw`\bhengen ?ahdist|\bhengitys ?(?:on )?vaike|\bhengitysongelm|\bvaike[a-z]* (?:hengitt|saada henk)|\bhengitt[a-z]* ?(?:on )?vaike|\bhenkea(?:ni|nsa)? ahdistaa|\bahdistaa henkea|\bhenki ei kulje|\b(?:en|ei) (?:voi|pysty|kykene) (?:kunnolla )?hengitta|\b(?:en|ei) saa (?:kunnolla |tarpeeksi )?(?:henke|happea|ilmaa)`].join('|')),
    ['shortness of breath', 'breathless', 'hengenahdistus', 'hengitysvaikeus']],
  ['pain', new RegExp([String.raw`\b(?:stomach|belly|tummy|abdomen|abdominal) ?(?:is |feels )?(?:ache|aching|pain|cramp|hurt|sore)|\b(?:sore|painful) (?:stomach|belly|tummy)\b|\bpains? in (?:my |the |lower |upper )*(?:stomach|belly|tummy|abdomen)\b`,
    String.raw`\b(?:ala|yla|keski)?(?:vatsa|maha|masu)n? ?(?:puru|vaant|${ACHES})`, PAIN_IN('(?:ala|yla|keski)?(?:vatsa|maha|masu)(?:a|an|ani|ni|ssa|ssani)?')].join('|')),
    ['stomach ache', 'stomach pain', 'belly pain', 'vatsakipu', 'mahakipu']]];
// Someone who is short of breath can be looking for an inhaler, someone with a severe allergy for an adrenaline pen, and someone with low blood sugar for glucagon, so these have medicines under their message.
const ALARM_GROUPS = {breath: 'asthma-copd', allergy: 'adrenaline-carry', sugar: 'low-blood-sugar'};
const alarmGroups = (doc, kind) => doc ? doc.groups.filter(g => g.id === ALARM_GROUPS[kind]) : [];
// For these the message is the whole answer.
const alarmAlone = kind => ['call', 'tia', 'battery', 'poison', 'crisis', 'sepsis'].includes(kind);
const urgentOf = text => (URGENT.find(([, words]) => words.test(wordKey(text))) || [''])[0];
// The same with one typing mistake after the first letter ("strok"), for a text that has no answer of its own. `names`: whether the
// page knows the names of the register. One that does not would take the beginning of a name ("strome", Stromease) for a mistyped "stroke", so those are left out by hand. A test compares them with the register.
const NAME_STARTS = ['strome', 'septis'];
const nearUrgent = (text, names = true) => { const q = wordKey(text); return urgentOf(text) || (q.length < 5 || (!names && NAME_STARTS.includes(q)) ? '' : (URGENT.find(([, , words]) => words.some(k => k[0] === q[0] && editDistance(q, k, 1) === 1)) || [''])[0]); };
// The message stands above everything under the search field, on both pages. Its own element is read out by a screen reader, and shows also before the data is here and when it cannot be loaded. The line
// about the medicines (`found`: some stand under it) has another element, so that the message is not read out again when they come. When the message is the whole answer the rest is hidden (style.css).
const poisonLine = t => `<b>${esc(t.urgentPoison)}</b> ${esc(t.urgentPoisonElse)} <a href="tel:0800147111">0800&nbsp;147&nbsp;111</a> ${esc(t.urgentPoisonFree)}`;
const crisisLine = t => `<a href="tel:0925250111">09&nbsp;2525&nbsp;0111</a> ${esc(t.urgentCrisisOpen)}`;
const alarmTexts = (kind, found) => (t => ({call: [`<p class="care-note"><b>${esc(t.urgentCall)}</b> ${esc(t.urgentLimit)}</p>`, esc(t.urgentName)], tia: [`<p class="care-note"><b>${esc(t.urgentTia)}</b> ${esc(t.urgentLimit)}</p>`, esc(t.urgentName)],
  sepsis: [`<p class="care-note"><b>${esc(t.urgentSepsis)}</b> ${esc(t.urgentSepsisCall)} ${esc(t.urgentLimit)}</p>`, ''], sugar: [`<p class="care-note"><b>${esc(t.urgentSugar)}</b> ${esc(t.urgentSugarGlucagon)} ${esc(t.urgentSugarAwake)}</p>`, ''], breath: [`<p class="care-note"><b>${esc(t.urgentBreath)}</b> ${esc(t.urgentLimit)}</p>`, found ? esc(t.urgentBreathNote) : ''],
  battery: [`<p class="care-note">${poisonLine(t)} ${esc(t.urgentBattery)}</p>`, ''], poison: [`<p class="care-note">${poisonLine(t)} ${esc(t.urgentLimit)}</p>`, `${esc(t.urgentCrisisAsk)} ${crisisLine(t)} ${esc(t.urgentPoisonNote)}`],
  crisis: [`<p class="care-note"><b>${esc(t.urgentCrisis)}</b> ${esc(t.urgentCrisisDanger)} ${esc(t.urgentCrisisTalk)} ${crisisLine(t)}</p>`, `${esc(t.urgentCrisisMore)} <a href="${esc(t.urgentCrisisUrl)}">mieli.fi</a>`],
  allergy: [`<p class="care-note"><b>${esc(t.urgentAllergy)}</b> ${esc(t.urgentAllergyPen)} ${esc(t.urgentLimit)}</p>`, found ? esc(t.urgentAllergyNote) : ''],
  pain: [`<p class="care-note">${esc(t.urgentPain)}</p>`, '']})[kind] || ['', ''])(copy[language]);
let alarmDrawn = ['', ''];
function drawAlarm(kind, found = false) {
  const texts = alarmTexts(kind, found), root = document.documentElement.dataset;
  if (texts[0] !== alarmDrawn[0] && $('urgent')) $('urgent').innerHTML = texts[0];
  if (texts[1] !== alarmDrawn[1] && $('urgent-note')) $('urgent-note').innerHTML = texts[1];
  alarmDrawn = texts;
  if (alarmAlone(kind)) root.urgent = 'true'; else delete root.urgent;
}
// Whether a listed package is one of the medicines of a group. `names` limits a code with several uses to some of its products, written as a name, a name and strength (and form), or a
// strength alone; a product ends at a space, so "Xeljanz 1 mg" is not "Xeljanz 1 mg/ml". The same rule as of_product in scripts/word_groups.py.
// `waiting` has the numbers of the packages that are left out: nobody has checked what they are approved for, or only the other kind of packages (prescription or self-care) of the product counts.
const productOf = e => `${e.name || ''} ${e.strength || ''}`.replace(/\s+/g, ' ').trim();
function wordHas(g, doc, e) {
  const label = `${productOf(e)} `, among = products => products.some(x => `${label}${e.form || ''} `.startsWith(`${x} `) || (/^\d/.test(x) && label.endsWith(` ${x} `) && !/[+/] $/.test(label.slice(0, -x.length - 1))));
  return g.rows.some(i => { const [only, without, waiting = []] = doc.names[i] || [[], []]; return doc.medicines[i][0] === e.atc && !waiting.includes(e.NordicArticleNumber) && !waiting.includes(e.current_vnr) && (!only.length || among(only)) && !among(without); });
}
