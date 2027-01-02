// Medicine: one package, from its VNR in the address (medicine.html?vnr=...).
// The data comes from one small file for the VNR's last two digits (p/NN.json), not from the whole archive.
function vnrFromSearch(search) { return (new URLSearchParams(search).get('vnr') || '').trim().slice(0, 12); }
function validVnr(v) { return /^\d{6}$/.test(v); }
let vnr = '', shard = null, mixed = false;   // mixed: the data file is from another build than source.json, so nothing of it is shown
// History card ("History on Fimea's list"): one small file for the VNR's last two digits (h/NN.json), checked strictly. Anything but a whole, consistent answer for this VNR
// shows no card, never a number. Nothing is shown before the request has settled, and only a checked answer is kept.
let historyShard = null, historySettled = false;
const isObject = x => !!x && typeof x === 'object' && !Array.isArray(x);
const sameKeys = (o, keys) => isObject(o) && Object.keys(o).length === keys.length && keys.every(k => k in o);
const isCount = x => Number.isInteger(x) && x >= 0;
function realDate(x) {
  if (typeof x !== 'string' || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(x)) return false;
  const t = new Date(x + 'T00:00:00Z');
  return !Number.isNaN(t.getTime()) && t.toISOString().slice(0, 10) === x;
}
const dayDiff = (a, b) => Math.round((Date.parse(b + 'T00:00:00Z') - Date.parse(a + 'T00:00:00Z')) / 86400000);
function validCard(c, h) {
  if (!sameKeys(c, ['notices', 'first_seen', 'first_capture', 'episodes', 'times', 'gaps', 'left', 'end'])) return false;
  if (!isCount(c.notices) || c.notices < 1 || !realDate(c.first_seen) || !['', 'archive', 'series'].includes(c.first_capture)) return false;
  const eps = c.episodes;
  if (!Array.isArray(eps) || !eps.length || c.times !== eps.length || !isObject(eps[0]) || c.first_seen !== eps[0].first_seen) return false;
  for (let i = 0; i < eps.length; i++) {
    const e = eps[i];
    if (!sameKeys(e, ['first_seen', 'last_seen', 'captures']) || !realDate(e.first_seen) || !realDate(e.last_seen) || !isCount(e.captures) || e.captures < 1) return false;
    if (e.captures === 1 ? e.first_seen !== e.last_seen : e.first_seen >= e.last_seen) return false;
    if (i && e.first_seen <= eps[i - 1].last_seen) return false;
  }
  if (c.first_seen < h.archive_start || eps[eps.length - 1].last_seen > h.snapshot_date) return false;
  // Counts the archive can hold: no episode has more captures than days (first to last), and all of them together no more than the archive's captures.
  const cv = h.coverage, held = cv.captures + (cv.earlier ? cv.earlier.captures : 0);
  if (eps.some(e => e.captures > dayDiff(e.first_seen, e.last_seen) + 1) || eps.reduce((n, e) => n + e.captures, 0) > held || c.times > held) return false;
  const kind = c.first_seen === h.archive_start ? 'archive' : (cv.earlier !== null && c.first_seen === cv.first) ? 'series' : '';
  if (c.first_capture !== kind) return false;
  if (!Array.isArray(c.gaps)) return false;
  for (const g of c.gaps) {
    if (!sameKeys(g, ['from', 'to', 'days']) || !realDate(g.from) || !realDate(g.to) || g.from >= g.to || g.days !== dayDiff(g.from, g.to) || g.days <= h.max_gap_days) return false;
    if (!eps.some(e => e.first_seen <= g.from && g.to <= e.last_seen)) return false;
  }
  const lastSeen = eps[eps.length - 1].last_seen;
  if (c.left === null) { if (lastSeen !== h.snapshot_date) return false; }
  else if (!sameKeys(c.left, ['last_seen']) || c.left.last_seen !== lastSeen || lastSeen >= h.snapshot_date) return false;
  const n = c.end;
  // An end date that moved over a gap: the gap is one of the card's own, and without a later change the latest notice's move ends at the estimate that the card shows.
  if (!isObject(n) || !Array.isArray(n.over_gap)) return false;
  for (const m of n.over_gap) {
    if (!sameKeys(m, ['from', 'to', 'old', 'new', 'notice']) || !c.gaps.some(g => g.from === m.from && g.to === m.to) || !realDate(m.old) || !realDate(m.new) || m.old === m.new || !['latest', 'earlier', 'other'].includes(m.notice)) return false;
  }
  // The counted changes, by notice: together they are all of them, and only one notice is the latest.
  if (!Array.isArray(n.by_notice) || n.by_notice.filter(x => isObject(x) && x.notice === 'latest').length > 1) return false;
  for (const x of n.by_notice) {
    if (!sameKeys(x, ['notice', 'changes', 'later', 'earlier']) || !['latest', 'earlier', 'other'].includes(x.notice) || !isCount(x.changes) || !x.changes || !isCount(x.later) || !isCount(x.earlier) || x.later + x.earlier !== x.changes) return false;
  }
  if (n.by_notice.length > c.notices || ['changes', 'later', 'earlier'].some(k => n.by_notice.reduce((sum, x) => sum + x[k], 0) !== n[k])) return false;
  const lastMove = n.over_gap.filter(m => m.notice === 'latest').pop();
  if (!n.by_notice.some(x => x.notice === 'latest') && lastMove && lastMove.new !== n.estimate) return false;
  return sameKeys(n, ['changes', 'later', 'earlier', 'max_later', 'by_notice', 'over_gap', 'estimate', 'current']) && ['changes', 'later', 'earlier', 'max_later'].every(k => isCount(n[k])) && n.later + n.earlier === n.changes
    && (n.later === 0) === (n.max_later === 0) && (n.estimate === null || realDate(n.estimate)) && n.current === (c.left === null);
}
function validHistoryShard(d, v) {
  if (!sameKeys(d, ['v', 'archive_start', 'snapshot_date', 'built', 'max_gap_days', 'coverage', 'packages']) || d.v !== 1 || typeof d.built !== 'string' || d.built === '' || !realDate(d.archive_start) || !realDate(d.snapshot_date) || d.archive_start > d.snapshot_date) return false;
  if (!Number.isInteger(d.max_gap_days) || d.max_gap_days < 1) return false;
  const cv = d.coverage, run = r => sameKeys(r, ['captures', 'first', 'last']) && isCount(r.captures) && r.captures >= 1 && realDate(r.first) && realDate(r.last) && r.first <= r.last;
  if (!sameKeys(cv, ['captures', 'first', 'last', 'earlier']) || !run({captures: cv.captures, first: cv.first, last: cv.last}) || (cv.earlier !== null && (!run(cv.earlier) || cv.earlier.last >= cv.first || cv.earlier.first !== d.archive_start)) || cv.last !== d.snapshot_date || (cv.earlier === null && cv.first !== d.archive_start)) return false;
  if (!isObject(d.packages) || !Object.keys(d.packages).every(k => validVnr(k) && k.slice(-2) === v.slice(-2))) return false;
  const c = d.packages[v];
  return isObject(c) && !('withheld' in c) && validCard(c, d);
}
// The card must come from the same build as the page's own data file (same build time and data date) and describe the same notices, with the same last estimate.
function agrees(c, page, h) {
  if (!isObject(page) || !Array.isArray(page.events) || typeof page.generated_at !== 'string' || page.generated_at === '' || h.built !== page.generated_at || h.snapshot_date !== page.snapshot_date) return false;
  const mine = packageEvents(page).filter(e => packageMatches(e, vnr)).sort((a, b) => a.NordicArticleNumber.localeCompare(b.NordicArticleNumber));
  if (!mine.length || mine.length !== c.notices) return false;
  const first = mine.map(e => e.first_seen).sort()[0], last = mine.map(e => e.last_seen).sort().pop();
  const [latest] = onePerVnr(mine.filter(e => e.last_seen === last), packageNumber);
  return c.first_seen === first && c.episodes[c.episodes.length - 1].last_seen === last && (c.left === null) === mine.some(e => !e.removed_on) && c.end.estimate === (latest.EndingDate || null);
}
// A date without its year, for the first end of a range inside one year: "15.9." / "15 Sep".
const dayMonth = iso => dateText(iso).replace(language === 'fi' ? /\.\d{4}$/ : / \d{4}$/, language === 'fi' ? '.' : '');
// When the package was seen on the list, in plain words, then each stretch without captures. `ranges` and `gaps` are [{from, to}].
function seenText(ranges, gaps) {
  const t = copy[language];
  const list = ranges.map(({from, to}) => from === to ? dateText(from) : `${from.slice(0, 4) === to.slice(0, 4) ? dayMonth(from) : dateText(from)}–${dateText(to)}`);
  const last = list.pop(), joined = list.length ? `${list.join(', ')} ${t.histAnd} ${last}` : last;
  return [t.histSeen(joined), ...gaps.map(g => t.histNoData(dateText(g.from), dateText(g.to)))].join(' ');
}
// The stretches of a card that have captures: each listing period, cut at the gaps inside it.
function cardRanges(c) {
  return c.episodes.flatMap(ep => {
    const out = [];
    let from = ep.first_seen;
    for (const g of c.gaps) if (g.from >= ep.first_seen && g.to <= ep.last_seen) { out.push({from, to: g.from}); from = g.to; }
    return out.concat({from, to: ep.last_seen});
  });
}
// A notice that left the list after a stretch without captures: nothing is known about that stretch either.
const removalGap = e => e && e.removed_after_gap && e.removed_on ? [{from: e.last_seen, to: e.removed_on}] : [];
// A closed row at the end of the page, with its title as the summary.
const foldSection = (name, id, title, inner, attributes = '') => `<section class="panel ${name}"${attributes} aria-labelledby="${id}"><details class="hist-fold"><summary><h2 id="${id}">${esc(title)}</h2>${uiIcon('chevron', 20)}</summary>${inner}</details></section>`;
const histSection = inner => `<section class="panel history" aria-labelledby="hist-title"><details class="hist-fold"><summary><h2 id="hist-title">${esc(copy[language].histTitle)}</h2>${uiIcon('chevron', 20)}</summary>${inner}</details>`;
// Without a usable card, the notices' own captures still say when the package was seen: for a notice that left the list or has a gap, and for a
// package with any notice already listed in the first capture. That listing may have begun earlier, and the section says so.
function noticeHistory(found) {
  const e = found.events[0];
  if (!e) return '';
  const first = e.listed_at_first_capture ? e : packageEvents(shard).find(x => packageNumber(x) === packageNumber(e) && x.listed_at_first_capture);
  if (!(first || found.state === 'left' || (e.gaps && e.gaps.length))) return '';
  const spansOf = x => x.spans && x.spans.length ? x.spans : [{first_seen: x.first_seen, last_seen: x.last_seen}];
  // When the first capture belongs to an older notice, its first run of captures and its gaps are named with the shown notice's own.
  const older = first && first !== e ? first : null;
  const spans = (older ? spansOf(older).slice(0, 1) : []).concat(spansOf(e));
  if (!spans.every(s => realDate(s.first_seen) && realDate(s.last_seen))) return '';
  const gaps = (older ? (older.gaps || []).concat(removalGap(older)) : []).concat(e.gaps || [], removalGap(e));
  const unique = [...new Map(gaps.map(g => [`${g.from}|${g.to}`, g])).values()];
  const text = seenText(spans.map(s => ({from: s.first_seen, to: s.last_seen})), unique);
  return `${histSection(`<p class="hist-seen">${esc(text)}</p>${first ? `<p class="hist-seen">${esc(copy[language].histFirstArchive)}</p>` : ''}${endDateText(e) ? `<p class="hist-seen">${esc(endDateText(e))}</p>` : ''}`)}</section>`;
}
// The card: when it was seen, three short facts (and the estimate when it has something to say), the two statements that always stay visible, and one closed disclosure with every explanation.
function historyMarkup(c, d, notice) {
  const t = copy[language], dt = dateText, cv = d.coverage, e = c.end, limit = numberText(d.max_gap_days);
  const last = c.episodes[c.episodes.length - 1].last_seen;
  const firstNote = {archive: t.histFirstArchive, series: t.histFirstSeries, '': ''}[c.first_capture];
  const fact = (k, v, notes = []) => `<div class="hist-fact"><dt class="hist-k">${esc(k)}</dt><dd class="hist-v">${esc(v)}</dd>${notes.map(note => `<dd class="hist-n">${esc(note)}</dd>`).join('')}</div>`;
  const facts = [fact(t.histLFirst, dt(c.first_seen)), fact(t.histLTimes, t.histTimes(c.times)), fact(t.histLLeft, dt(last))];
  const estimate = e.estimate ? (e.current ? t.histEndNow : t.histEndLast)(dt(e.estimate)) : '';
  // A move over a gap is not counted, so the card gives both dates. One capture cannot show a move: with a single one before the gap, every counted change came after it.
  const since = e.over_gap.length && cv.earlier && cv.earlier.captures === 1 ? dt(cv.first) : '';
  // The estimate above is that of the latest notice, so a change of another notice says whose it is. Two earlier notices share a line: two equal lines would read as a mistake.
  const changed = ['latest', 'earlier', 'other'].map(notice => e.by_notice.filter(x => x.notice === notice)).filter(list => list.length)
    .map(list => t.histEndShort(...['changes', 'later', 'earlier'].map(k => list.reduce((sum, x) => sum + x[k], 0)), since, list[0].notice, list.length));
  // Notices can have end dates of their own: with more than one, "No change seen" alone would read as one date all along.
  const moves = (e.changes ? changed : e.over_gap.length ? [] : [t.histEndNoneShort(c.notices > 1)]).concat(e.over_gap.map(m => t.histEndOverGap(dt(m.old), dt(m.from), dt(m.new), dt(m.to), m.notice)));
  const estimateRow = estimate || e.changes || e.over_gap.length ? `<dl class="hist-facts hist-est">${fact(t.histLEnd, estimate || t.tlNoEnd, moves)}</dl>` : '';
  // The range of the archive, short: the year of the first date is left out when both dates share it.
  const short = (iso) => iso.slice(0, 4) === cv.last.slice(0, 4) ? dt(iso).replace(language === 'fi' ? /\.\d{4}$/ : / \d{4}$/, language === 'fi' ? '.' : '') : dt(iso);
  const earlier = cv.earlier ? (cv.earlier.captures === 1 ? t.histEarlier1(dt(cv.earlier.first)) : t.histEarlierN(cv.earlier.captures, dt(cv.earlier.first), dt(cv.earlier.last))) : '';
  const more = [firstNote, t.histTimesNote].concat([e.changes ? t.histEndChanged(e.changes, e.later, e.earlier, e.max_later, limit, e.over_gap.length > 0, since, e.by_notice.length, e.by_notice[0].notice) : t.histEndNone(limit, e.over_gap.length > 0),
    [t.histCover(cv.captures, dt(cv.first), dt(cv.last)), earlier, t.histUnknown].filter(Boolean).join(' ')]).filter(Boolean);
  // The whole card is folded. For a package that left the list, its dated status in the latest capture and the warning stay outside the fold.
  return histSection(`<p class="hist-seen">${esc(seenText(cardRanges(c), c.gaps.concat(removalGap(notice))))}</p><dl class="hist-facts">${facts.join('')}</dl>${estimateRow}`
    + `<p class="hist-cover">${esc(t.histCoverShort(cv.captures, short(cv.first), dt(cv.last)))}</p>`
    + `<details class="hist-more"><summary>${esc(t.histMore)}</summary><div>${more.map(x => `<p>${esc(x)}</p>`).join('')}</div></details>`)
    + (c.left ? `<p class="hist-pharm">${esc(t.histLeftLatest(dt(d.snapshot_date)))}</p>${notice && endDateText(notice) ? `<p class="hist-pharm">${esc(endDateText(notice))}</p>` : ''}<p class="hist-pharm">${esc(t.histLeftNote)}</p>` : '') + '</section>';
}
// The card's one request. Any failure (404, not JSON, wrong shape, another package) leaves historyShard empty; only a checked answer is kept.
function loadHistory(v) {
  return fetchJson(`h/${v.slice(-2)}.json`).then(d => { if (validHistoryShard(d, v)) historyShard = d; }, () => {}).then(() => { historySettled = true; fillHistory(); });
}
// Fills the slot near the end of the page. It does nothing until the page's data and the card's request have both settled, and leaves it empty unless the answer is whole and agrees.
function fillHistory() {
  const slot = $('history-slot');
  if (!slot || !shard || !historySettled) return;
  const c = historyShard && validVnr(vnr) ? historyShard.packages[vnr] : null, found = lookup(vnr, shard);
  const notice = found.events[0];
  slot.innerHTML = c && notice && agrees(c, shard, historyShard) ? historyMarkup(c, historyShard, notice) : noticeHistory(found);
}
// The register's full view of the package, folded at the end of the page.
function detailsMarkup(e, market = '') {
  // The form is that of the top of the page (followForm). The words of the notice have a line of their own when they are others.
  const t = copy[language], form = followForm(shard, vnr, e).form;
  const rows = [[t.substance, e.substances], [t.strength, strengthText(e)], [t.pack, packText(e)], [t.form, formName(form), formHtml(form)], [t.formRaw, fold(e.form).trim() === fold(formName(form)).trim() ? '' : e.form, e.form && language !== 'fi' ? `<span lang="fi">${esc(e.form)}</span>` : ''], [t.group, groupName(e.atc)], ['ATC', e.atc], [t.company, e.Company], [t.vnr, e.NordicArticleNumber], [t.reported, e.DateOfTheNotification ? dateText(e.DateOfTheNotification) : '']];
  return foldSection('det', 'det-title', t.detailsTitle, `<dl class="details">${rows.filter(([, v]) => v).map(([k, v, html]) => `<div><dt>${esc(k)}</dt><dd>${html || esc(v)}</dd></div>`).join('')}</dl>${market ? `<p class="note market-line">${esc(market)}</p>` : ''}${language === 'fi' && e.substances ? `<p class="note">${esc(t.substanceNote)}</p>` : ''}`);
}
// The one wording of a package's status: the label on the page and the pharmacy view show the same sentence.
function statusText(e, status) {
  const t = copy[language];
  return {now: t.medNow, soon: startPassed(e) ? `${t.medSoon} ${t.startPassed}` : t.medSoon, unknown: t.medUnknown, left: t.medLeftText(dateText(e.last_seen))}[status];
}
// The large date of the page: the company's estimated end, or the date of leaving the market where that stands in its place (endShown); the reported
// start of an upcoming shortage; the last listing of a package that left the list. `kind` names it.
function headline(e, status) {
  const iso = x => parsedDate(x) ? x : '';
  if (status === 'left') return {kind: 'left', date: iso(e.last_seen)};
  if (status === 'soon' && iso(e.UnavailableFrom)) return {kind: 'start', date: e.UnavailableFrom};
  if (endShown(e, '').exit) return {kind: 'exit', date: e.market_exit};
  return iso(e.EndingDate) ? {kind: 'end', date: e.EndingDate} : {kind: 'none', date: ''};
}
// A date with its month in words: "15 February 2027", "15. helmikuuta 2027".
const longDate = iso => new Intl.DateTimeFormat(language === 'fi' ? 'fi-FI' : 'en-GB', {day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'}).format(parsedDate(iso));
// A text that ends a sentence, for one that is written without its full stop because it also stands alone as a label.
const sentence = text => !text || /[.!?]$/.test(text) ? text : `${text}.`;
// The estimates that the archive saw, oldest first: [{date, seen}]. The same date twice in a row is one estimate; one that was taken back and given again is two.
const estimatesOf = e => (e.end_changes || []).filter((c, i, all) => !i || c.date !== all[i - 1].date).filter(c => parsedDate(c.date) && parsedDate(c.seen));
// A company can have moved its estimate where nobody looked: before the capture that first shows the package, when that is the first of all or comes after a
// stretch without captures (longer than `max_gap_days` of the package's file, scripts/gaps.py; a file without it proves nothing), or in such a stretch later on.
const startUnseen = e => Boolean(e.listed_at_first_capture || !realDate(e.first_seen_after) || !(dayDiff(e.first_seen_after, e.first_seen) <= (shard || {}).max_gap_days));
const movesUnseen = e => startUnseen(e) || Boolean(e.gaps && e.gaps.length);
// One sentence or two under the large date: what the date is, and that an estimate can change. What is said about the estimate names it, because the large date can be another one. An estimate after the date of leaving is told by what it does not mean, because a date on its own reads as the day of the return.
function heroSays(e, status, kind) {
  const t = copy[language], model = timelineModel(e, todayUTC()), own = status === 'now' ? '' : statusText(e, status);
  const none = parsedDate(e.EndingDate) || kind === 'none' ? '' : t.tlNoEnd;
  if (kind === 'left') return [own, none].filter(Boolean).join(' ');
  const past = model.late ? `${sentence(t.tlPast(model.daysPastEstimate))} ${sentence(lateText(e, t))}` : model.estimatePast ? sentence(t.estimatePassed) : e.EndingDate === todayIso() ? t.estToday || '' : '';
  const estimate = !parsedDate(e.EndingDate) ? '' : endShown(e, '').exit && t.estAfterExit && e.EndingDate > e.market_exit ? [t.estAfterExit, `${t.tlEnd}: ${dateText(e.EndingDate)}.`, past, t.estCanChange].filter(Boolean).join(' ') : [kind === 'end' ? sentence(estimatesOf(e).length > 1 ? t.estLatest : t.tlEnd) : `${t.tlEnd}: ${dateText(e.EndingDate)}.`, past, t.endNote || t.estCanChange].filter(Boolean).join(' ');
  // A day of leaving that has passed without the register saying so is not told as if the package leaves or has left.
  const first = {start: sentence(t.tlStart), exit: e.market_left ? t.exitPastSays : e.market_exit < todayIso() && t.exitDaySays || t.exitSays}[kind] || '';
  return (kind === 'end' ? [estimate, own] : [first, own, estimate, none]).filter(Boolean).join(' ');
}
// The card: the status, the large date, the line of dates, and how the estimate has moved.
function heroMarkup(e, status, {market = '', marketState = '', leaves = ''} = {}) {
  const t = copy[language], left = status === 'left', head = headline(e, status), says = heroSays(e, status, head.kind);
  const line = text => text ? `<p class="hero-line">${esc(text)}</p>` : '';
  return `<section class="med-hero is-${status}" aria-label="${esc(t.heroLabel)}"><div class="hero-top"><p class="hero-status">${esc(left ? t.medLeft : statusLabel(status))}</p>`
    + (parsedDate(e.Updated) ? `<p class="hero-updated">${esc(t.noticeUpdated(dateText(e.Updated)))}</p>` : '') + '</div>'
    + (head.kind === 'exit' ? `<p class="hero-kind">${esc(endShown(e, '').label)}</p>` : '')
    + (head.date ? `<p class="hero-date">${esc(longDate(head.date))}</p>` : `<p class="hero-date is-text">${esc(t.tlNoEnd)}</p>`)
    + (says ? `<p class="hero-says">${esc(says)}</p>` : '')
    + line(left ? endDateText(e) : '') + line(head.kind === 'exit' ? '' : leaves)
    + (market && marketState !== 'yes' ? `<p class="hero-line market-line">${esc(market)}</p>` : '') + trackMarkup(e, left) + storyMarkup(e, left) + '</section>';
}
// The reported start, today (or the last listing) and the estimated end on one line, in the order of time. Solid is reported time that has passed, dashed is
// what the data does not confirm. The date in the middle stands where it falls between the other two, in tenths and never so near an end that the words would touch.
// A package that leaves the market before its estimated end has the date of leaving in the place of that end.
function trackMarkup(e, left) {
  const t = copy[language], now = left ? parsedDate(e.last_seen).valueOf() : todayUTC(), exit = !left && endShown(e, '').exit, model = timelineModel(exit ? {...e, EndingDate: e.market_exit} : e, now), past = left || model.status !== 'soon';
  const words = {start: [t.tlStartShort, e.UnavailableFrom], today: [left ? t.tlLastListed : t.tlToday, new Date(now).toISOString().slice(0, 10)], end: exit ? [endShown(e, '').label, e.market_exit] : [t.tlEndShort, e.EndingDate]};
  // A date that is today is one point with both names, not two points with the same date. A line needs two points, so two are never made one.
  const same = model.order.length > 2 && ['end', 'start'].find(key => model.order.includes(key) && words[key][1] === words.today[1]), keys = same ? model.order.filter(key => key !== 'today') : model.order;
  if (same) words[same][0] += ` · ${words.today[0]}`;
  const at = keys.indexOf(same || 'today'), solid = i => past && i < at;   // the piece of the line after point i
  if (keys.length < 2) return '';
  const middle = keys.length === 3 ? Math.min(8, Math.max(2, Math.round((model.marks.find(m => m.key === keys[1]) || {pos: .5}).pos * 10))) : 0;
  const piece = (side, i) => i < 0 || i >= keys.length - 1 ? '' : `<span class="trk-${side}${solid(i) ? ' is-solid' : ''}"></span>`;
  return `<ol class="trk${middle ? ` trk-${middle}` : ''}">${keys.map((key, i) => `<li class="trk-${key}${key === same ? ' is-today' : ''}">${piece('in', i - 1)}${piece('out', i)}<span class="trk-dot"></span><span class="trk-label">${esc(words[key][0])}</span> <strong>${esc(dateText(words[key][1]))}</strong></li>`).join('')}</ol>`;
}
// How the estimate has moved. On a wide screen one bar for each estimate, from the reported start to the date the company gave, all on one scale; on a phone the
// same dates as a list, the latest first, with the reported start at its end. With one estimate there are no bars; a list with dates that nothing else shows is there at every width (`is-only`). When the company has taken its estimate back,
// every line is an earlier one, and so it is when the package leaves the market before the estimate (`exit`): the date of leaving then stands first in the list, and no estimate looks like the day the package comes back. The widths are SVG attributes, because the page allows no inline styles.
function storyMarkup(e, left) {
  const t = copy[language], exit = !left && endShown(e, '').exit, list = estimatesOf(e), n = list.length, taken = n > 0 && list[n - 1].date !== e.EndingDate, start = parsedDate(e.UnavailableFrom), at = iso => parsedDate(iso).valueOf();
  const year = dateYear(left ? e.last_seen : todayIso()), short = iso => dateYear(iso) === year ? dayMonth(iso) : dateText(iso), seen = c => t.estSeen(short(c.seen));
  const last = i => i === n - 1 && !taken, tone = i => !last(i) || exit ? '' : left ? ' is-last' : ` is-last is-${statusOf(e) === 'soon' ? 'soon' : 'now'}`;
  const first = startUnseen(e) ? t.estFirstSeen : t.estFirst;
  const longest = start ? Math.max(...list.map(c => at(c.date) - start.valueOf()), DAY) : 0;
  // Each row draws its piece of the thin line at the end of the first estimate, so that every later bar shows how far it goes past it.
  const wide = c => Math.max(1, Math.round((at(c.date) - start.valueOf()) / longest * 1000) / 10);
  const bars = n > 1 && start ? `<ol class="story-bars">${list.map((c, i) => `<li class="story-row${tone(i)}"><span class="story-name">${esc(last(i) ? left ? t.storyLast : t.estLatestShort : i ? t.estRevised : first)} <small>${esc(seen(c))}</small></span>`
    + `<span class="story-line"><svg width="100%" height="100%" aria-hidden="true" focusable="false"><rect class="story-bar" width="${wide(c)}%" y="50%" height="10" rx="1" transform="translate(0 -5)"/><line class="story-first" x1="${wide(list[0])}%" x2="${wide(list[0])}%" y1="0" y2="100%"/></svg></span><strong class="story-date">${esc(dateText(c.date))}</strong></li>`).join('')}</ol>` : '';
  const name = i => last(i) ? left ? t.storyLast : n > 1 ? t.estLatestLong : t.tlEndShort : !i ? first : i === n - 2 && !taken ? t.estPrevious : t.storyOld;
  const rows = list.map((c, i) => `<li class="story-item${tone(i)}"><strong>${esc(dateText(c.date))}</strong> <span>${esc(name(i))} · ${esc(seen(c))}</span></li>`).reverse()
    .concat(start ? `<li class="story-item is-start"><strong>${esc(dateText(e.UnavailableFrom))}</strong> <span>${esc(t.tlStart)}</span></li>` : []);
  if (exit && rows.length) rows.unshift(`<li class="story-item is-last is-${statusOf(e) === 'soon' ? 'soon' : 'now'}"><strong>${esc(dateText(e.market_exit))}</strong> <span>${esc(endShown(e, '').label)}</span></li>`);
  const items = rows.length ? `<ol class="story-list${bars || n < 2 && !taken ? '' : ' is-only'}">${rows.join('')}</ol>` : '';
  const gaps = (e.gaps || []).map(g => `<p class="story-note">${esc(t.tlGap(dateText(g.from), dateText(g.to)))}</p>`).join('');
  if (n < 2) return `<div class="story is-short">${n && !taken && !left ? `<p class="story-note">${esc(t.estSame)}</p>` : ''}${items}${gaps}</div>`;
  const days = taken ? 0 : Math.round((at(list[n - 1].date) - at(list[n - 2].date)) / DAY), ahead = !left && !taken && at(exit ? e.market_exit : e.EndingDate) > todayUTC() && !(statusOf(e) === 'soon' && startPassed(e));
  return `<section class="story" aria-labelledby="story-title"><h2 id="story-title">${esc(taken ? t.tlEarlier : t.estMovedTitle(n - 1, movesUnseen(e)))}</h2>${days ? `<p class="story-note">${esc(t.estDiff(days))}</p>` : ''}`
    + bars + items + (bars ? `<p class="story-note story-key">${esc(t.storyNote)}${ahead ? ` ${esc(t.storyAhead)}` : ''}</p>` : '') + gaps + '</section>';
}
const dateYear = iso => iso.slice(0, 4);
// The register's marketing flag of the package (scripts/triage.py market_state). 'yes' is not a statement about pharmacy stock.
// The register is dated only when its date is not the data date at the top of the page.
function marketText(state, registerDate, snapshotDate) {
  const t = copy[language], date = registerDate && registerDate !== snapshotDate ? dateText(registerDate) : '';
  return (state === 'yes' ? t.mktYes : state === 'no' ? t.mktNo : t.mktUnknown)(date);
}
// The coming date on which a package on the market leaves it, by the register (scripts/triage.py leaves_on), or ''.
const leavesText = (state, leaves) => state === 'yes' && parsedDate(leaves) ? copy[language].mktLeaves(dateText(leaves)) : '';
// The name, strength, pack size and package number, then the form (followForm). A medicine for animals says so here; the group of the others is in the package details.
function headMarkup(e) {
  const t = copy[language], spec = [strengthShown(e), packText(e)].filter(Boolean).map(x => `<span>${esc(x)}</span>`), number = e.NordicArticleNumber;
  return `<div class="med-head"><div class="med-title"><h1 class="pkg-name">${nameHtml(e.name || t.unavailable)}</h1>`
    + `<p class="form pkg-spec">${spec.concat(number ? `<span class="spec-vnr">${esc(t.vnr)} ${esc(number)}</span>` : []).join(' ')}</p>`
    + `<p class="pkg-kind"><span>${formHtml(followForm(shard, vnr, e).form)}</span>${isVet(e) ? ` <span>${esc(groupName(e.atc))}</span>` : ''}</p></div>${followMarkup()}</div>`;
}
// The main action (stock at pharmacies, on Apteekki.fi) and the view to show at the counter, then the one sentence of the page that it does not show stock.
function primaryAction(vnr, pharmacyOk) {
  const t = copy[language], url = apteekkiUrl(vnr);
  const buttons = (url ? `<a class="btn stock-btn" href="${esc(url)}" ${OUTSIDE}>${esc(t.linkStockButton)}<span class="sr-only"> (Apteekki.fi). ${esc(t.newTab)}</span></a>` : '')
    + (pharmacyOk ? `<button type="button" class="btn-quiet pharm-btn" id="pharm-btn" aria-haspopup="dialog">${esc(t.pharmButton)}</button>` : '');
  return `${buttons ? `<div class="primary-action">${buttons}</div>` : ''}<p class="stock-note">${url ? `${esc(t.stockWhere)} ` : ''}<span class="no-stock">${esc(t.noStock)}</span></p>`;
}
// The last closed row: the calendar, the page's address and the official medicine information.
// Farmasto hides packages that are off the market, so for those the page says how to find them.
function actionsMarkup(vnr, marketState) {
  const t = copy[language], url = farmastoUrl(vnr);
  return foldSection('actions', 'links-title', t.linksTitle, calendarMarkup(vnr)
    + `<p class="side-link"><button type="button" class="link-btn" id="copy-page">${esc(t.copyPage)}</button> <span id="copy-status" role="status"></span></p>`
    + (url ? `<p class="side-link"><a class="ext-link" href="${esc(url)}" ${OUTSIDE}><span>${esc(t.mdFarmasto)}</span>${uiIcon('external', 16)}<span class="sr-only">. ${esc(t.newTab)}</span></a></p>`
      + (marketState === 'yes' ? '' : `<p class="path-note">${esc(t.linkInfoNote)}</p>`) : ''));
}
// The page of all packages with the active substance, when the site has one (`substance`: its ATC code).
const substanceLink = (vnr, substance) => substance ? `<p class="side-link"><a href="substance.html?atc=${encodeURIComponent(substance)}&vnr=${encodeURIComponent(vnr)}">${esc(copy[language].sbAll)}</a></p>` : '';
// "Show at the pharmacy": a white full-screen view of what the page already has, for the person behind the counter. No request, no new data.
// A data file that the page's own rules call old (the banner of renderChrome) gets no button; a mixed or unreadable one never gets this far.
function staleData(d) {
  const checked = parsedDate(d.last_checked), newer = checked && parsedDate(d.snapshot_date) && d.snapshot_date > d.last_checked;
  return staleSources(d.source_metadata || {}).length > 0 || (!newer && freshnessInfo(d).stale);
}
// The shared formatting functions read the page's language, so it is set for one call and put back.
function inLanguage(lang, fn) {
  const before = language;
  language = lang;
  try { return fn(); } finally { language = before; }
}
// Finnish first, always (the pharmacist reads it); the visitor's language under it when the text differs by more than the decimal mark. A field the data does not have is left out.
function pharmacyModel(e, status, snapshotDate) {
  const own = language;
  const point = text => String(text).replace(/(\d),(?=\d)/g, '$1.');
  const pair = fn => {
    const fi = inLanguage('fi', fn), other = own === 'fi' ? '' : inLanguage(own, fn);
    return [{lang: 'fi', text: fi}].concat(other && point(other) !== point(fi) ? [{lang: own, text: other}] : []);
  };
  const word = key => pair(() => copy[language][key]);
  const field = (id, key, has, value) => has ? {id, label: word(key), value: pair(value)} : null;
  return {
    title: word('pharmButton'),
    close: word('pharmClose'),
    fields: [
      field('name', 'pharmName', e.name, () => e.name),
      field('vnr', 'pharmVnr', packageNumber(e), () => packageNumber(e)),
      field('strength', 'strength', e.strength, () => strengthText(e)),
      // Fimea's own Finnish form wording; in English the exact name of the form, else the kind of form, and nothing more when the kind is not known either.
      field('form', 'form', e.form, () => { const kind = formText(e.form); return language === 'fi' ? e.form : followForm(shard, vnr, e).form[1] || (kind === copy[language].otherForm ? e.form : kind); }),
      field('pack', 'pack', packText(e), () => packText(e)),
      field('substance', 'substance', e.substances, () => e.substances),
      field('company', 'company', e.Company, () => e.Company)
    ].filter(Boolean),
    status: pair(() => `${statusText(e, status)} ${copy[language].pharmDate(dateText(snapshotDate))}`),
    note: word('pharmNotShown')
  };
}
// Every text goes in with textContent.
function pharmacyNode(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
function pharmacyLines(parent, className, lines) {
  const box = pharmacyNode('div', className);
  lines.forEach((line, i) => { const node = pharmacyNode('span', i ? 'pharm-other' : 'pharm-fi', line.text); node.lang = line.lang; box.append(node); });
  parent.append(box);
}
let pharmacyView = null;   // the open dialog, else null
let pharmacyLeaving = false;   // history.back() was asked for and has not arrived: a second tap must not leave the page
function openPharmacy(model) {
  if (pharmacyView || pharmacyLeaving) return;
  const dialog = pharmacyNode('dialog', 'pharm');
  dialog.setAttribute('aria-label', model.title.map(x => x.text).join(' / '));
  const bar = pharmacyNode('div', 'pharm-bar'), close = pharmacyNode('button', 'pharm-close');
  close.type = 'button';
  pharmacyLines(close, 'pharm-close-text', model.close);
  close.addEventListener('click', closePharmacy);
  bar.append(close);
  const body = pharmacyNode('div', 'pharm-body');
  for (const f of model.fields) {
    const row = pharmacyNode('div', `pharm-row pharm-${f.id}`);
    pharmacyLines(row, 'pharm-label', f.label);
    pharmacyLines(row, 'pharm-value', f.value);
    body.append(row);
  }
  pharmacyLines(body, 'pharm-status', model.status);
  pharmacyLines(body, 'pharm-note', model.note);
  dialog.append(bar, body);
  dialog.addEventListener('keydown', ev => { if (ev.key === 'Escape') { ev.preventDefault(); closePharmacy(); } });
  dialog.addEventListener('cancel', ev => { ev.preventDefault(); closePharmacy(); });
  // A browser may close a dialog on its own (a second Escape): the history entry is then taken back too.
  dialog.addEventListener('close', () => { if (pharmacyView === dialog) closePharmacy(); });
  document.body.append(dialog);
  pharmacyView = dialog;
  history.pushState({pharmacy: true}, '');
  document.documentElement.classList.add('pharm-open');
  dialog.showModal();
  close.focus();
}
// Close and Escape go back in the browser history, so the button, the key and Back all end in removePharmacy.
function closePharmacy() {
  if (!pharmacyView || pharmacyLeaving) return;
  pharmacyLeaving = true;
  history.back();
}
function removePharmacy() {
  pharmacyLeaving = false;
  const dialog = pharmacyView;
  if (!dialog) return;
  pharmacyView = null;
  if (dialog.open) dialog.close();
  dialog.remove();
  document.documentElement.classList.remove('pharm-open');
  const opener = $('pharm-btn');
  if (opener) opener.focus();
}
// Follow this package: the visitor's own list on this device (see "Follow" in lib.js). Only the VNR and the state are saved. The button says the form of the package, and its number when another one
// has the same name, strength, form and pack size; its label says all of them. The form is read out only, because it stands beside the button.
// Where the list is kept is said once the package is followed, or when it cannot be.
function followMarkup() {
  const t = copy[language], e = lookup(vnr, shard).events[0] || {}, own = followForm(shard, vnr, e);
  return `<div class="follow"><button type="button" class="link-btn follow-btn" id="follow-btn" aria-pressed="false" data-name="${esc(followRest(e))}"><span id="follow-word">${esc(t.followButton)}</span>`
    + `<small id="follow-form" class="sr-only">${formLine(own, vnr)}</small></button>`
    + `<p class="follow-note" id="follow-note" hidden>${esc(t.followNote)}</p><a class="follow-link" id="follow-link" href="my.html" hidden>${esc(t.followMyLink)}</a></div>`;
}
// The package's days for a calendar that subscribes to them (scripts/calendars.py). webcal: opens the calendar app of a phone or computer that has one;
// for the others the page gives the address.
const calendarFile = number => `c/${language}/${number}.ics`;
const calendarAddress = (number, scheme = location.protocol) => `${scheme}//${location.host}${(location.pathname || '/').replace(/[^/]*$/, '')}${calendarFile(number)}`;
function calendarMarkup(number) {
  const t = copy[language];
  return `<details class="cal" id="cal" data-number="${esc(number)}"><summary>${esc(t.calTitle)}</summary><div id="cal-body"><p>${esc(t.calText)}</p>`
    + `<a class="btn-quiet" id="cal-open" href="${esc(calendarAddress(number, 'webcal:'))}">${esc(t.calOpen)}</a>`
    + `<p class="follow-note">${esc(t.calNote)}</p><p class="follow-note">${esc(t.calPrivacy)}</p><p class="follow-note">${esc(t.calOther)}</p>`
    + `<p class="side-link"><button type="button" class="link-btn" id="cal-copy">${esc(t.calCopy)}</button> <span id="cal-status" role="status"></span></p></div>`
    + `<p class="follow-note" id="cal-missing" hidden>${esc(t.calMissing)}</p></details>`;
}
function wireCalendar() {
  const box = $('cal'), number = box.dataset.number;
  // A build without calendar files says so, and offers no address that leads nowhere.
  box.addEventListener('toggle', () => {
    if (!box.open) return;
    fetch(calendarFile(number), {method: 'HEAD', cache: 'no-cache'}).then(r => r.ok, () => false).then(ok => { if ($('cal') === box) { $('cal-body').hidden = !ok; $('cal-missing').hidden = ok; } });
  });
  $('cal-copy').addEventListener('click', () => {
    const status = $('cal-status'), say = text => { status.textContent = text; };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(calendarAddress(number)).then(() => say(copy[language].linkCopied), () => say(calendarAddress(number)));
    else say(calendarAddress(number));
  });
}
let followMessage = '';
// The number of this page first, then the other numbers of the package: it can be followed under any of them.
const followNumbers = () => { const e = lookup(vnr, shard).events[0]; return [...new Set([vnr, ...(e ? [packageNumber(e), ...(Array.isArray(e.package_aliases) ? e.package_aliases : [])] : [])])]; };
let followBuildId;   // the build time of this visit (source.json): undefined while loading, null when it could not be read

// Sets the button from what is saved on this device. Called after every draw, when another tab changes the list and when the window gets focus.
function syncFollow() {
  const button = $('follow-btn'), t = copy[language];
  if (!button || !shard) return;
  const saved = readFollow(), following = followHas(saved.items, followNumbers());
  const blocked = saved.status === 'blocked';
  // A package whose state cannot be verified (a notice row that is incomplete or not valid) cannot be followed: say so, never leave a button that does nothing.
  const view = followBuildId === undefined ? undefined : followView(vnr, shard, followBuildId || ''), unverified = !following && view !== undefined && (!view || !view.found);
  const waiting = !following && view === undefined;
  button.setAttribute('aria-pressed', String(following));
  $('follow-word').textContent = following ? t.followingButton : t.followButton;
  button.setAttribute('aria-label', followLabel($('follow-word').textContent, $('follow-form').textContent, button.dataset.name));
  button.disabled = blocked || followMessage === 'full' || unverified || waiting;
  $('follow-link').hidden = !following;
  $('follow-note').textContent = blocked ? t.followBlocked : followMessage === 'full' ? t.followFull : unverified ? t.followUnverified : followMessage === 'limit' ? t.followLimit : t.followNote;
  $('follow-note').hidden = !(following || blocked || unverified || followMessage === 'full' || followMessage === 'limit');
}
function toggleFollow() {
  const numbers = followNumbers();
  followMessage = followHas(readFollow().items, numbers) ? followStop(numbers) : followAdd(numbers, followBuildId === undefined ? null : followView(vnr, shard, followBuildId || ''));
  syncFollow();
}
// Why a package is not offered as an alternative: its notice on the list (upcoming ones named apart) or, off the list, the register's flag.
const altReason = (p, t) => !p.listed ? t.altRegister : p.upcoming_start ? t.altUpcoming(dateText(p.upcoming_start)) : t.altListed;
// The sign of a table row: a notice or a register flag, an upcoming notice, or plain text for no reported shortage.
const altSign = (p, short) => !short ? 'ok' : p.listed && p.upcoming_start ? 'soon' : 'short';
// List prices (p/NN.json `prices`, `price_period`, and `dispensing_fee`, which a pharmacy adds once for each medicine it dispenses on a prescription): only for a current prescription package of a human medicine, and only on the days of their
// period, by the clock of the visit, so a page built before a price change shows no old price. Null: nothing about prices is shown.
const todayIso = () => new Date(todayUTC()).toISOString().slice(0, 10);
const periodOpen = p => !!p && realDate(p.from) && realDate(p.to) && p.from <= todayIso() && todayIso() <= p.to;
function priceData(e, data) {
  return !isVet(e) && periodOpen(data.price_period) && data.prices && e.NordicArticleNumber in data.prices ? {prices: data.prices, period: data.price_period, units: data.units || {}, fee: isPrice(data.dispensing_fee) ? data.dispensing_fee : 0} : null;
}
const isPrice = c => Number.isInteger(c) && c > 0;
// The price per tablet or capsule of a package (p/NN.json `units`: [count, thousandths of a euro, kind], made by the build from the same price):
// only with a list price, and only a whole entry. This page divides nothing.
function unitOf(price, vnr) {
  const u = price.units && price.units[vnr];
  return isPrice(price.prices[vnr]) && Array.isArray(u) && isPrice(u[0]) && isPrice(u[1]) && (u[2] === 'tablet' || u[2] === 'capsule') ? {count: u[0], milli: u[1], kind: u[2]} : null;
}
// Thousandths of a euro written as a unit price: three decimals under 1 EUR, else two.
function unitEuro(milli) {
  const places = milli < 1000 ? 3 : 2, n = new Intl.NumberFormat(language === 'fi' ? 'fi-FI' : 'en-GB', {minimumFractionDigits: places, maximumFractionDigits: places}).format(places === 3 ? milli / 1000 : Math.round(milli / 10) / 100);
  return language === 'fi' ? `${n}\u00a0€` : `€${n}`;
}
function unitRange(units) {
  const low = Math.min(...units.map(u => u.milli)), high = Math.max(...units.map(u => u.milli)), t = copy[language], kind = units[0].kind;
  const a = unitEuro(low), b = unitEuro(high);
  const text = a === b ? a : language === 'fi' ? `${a.replace('\u00a0€', '')}–${b}` : `${a}–${b}`;
  return `${text} ${t.unitPer(kind)}`;
}
function euro(cents) {
  const n = new Intl.NumberFormat(language === 'fi' ? 'fi-FI' : 'en-GB', {minimumFractionDigits: 2, maximumFractionDigits: 2}).format(cents / 100);
  return language === 'fi' ? `${n}\u00a0€` : `€${n}`;
}
function euroRange(low, high) {
  if (low === high) return euro(low);
  return language === 'fi' ? `${euro(low).replace('\u00a0€', '')}–${euro(high)}` : `${euro(low)}–${euro(high)}`;
}
// This package's price and the range of the other packages of the same pack-size class that have no reported shortage, with the one note about
// every price on the page. A range is shown only when each package it counts has a price.
function priceMarkup(e, same, price) {
  if (!price) return '';
  const t = copy[language], own = price.prices[e.NordicArticleNumber], others = same.map(({p}) => price.prices[p.vnr]);
  const ownUnit = unitOf(price, e.NordicArticleNumber), otherUnits = same.map(({p}) => unitOf(price, p.vnr));
  const row = (label, value, known, below = '', note = '', fee = '') => `<div><dt>${esc(label)}${note ? `<span class="price-count">${esc(note)}</span>` : ''}</dt><dd${known ? '' : ' class="price-unknown"'}>${esc(value)}${fee ? `<span class="price-fee">${esc(t.priceWithFee(fee))}</span>` : ''}${below ? `<span class="price-unit">${esc(below)}</span>` : ''}</dd></div>`;
  const mine = row([t.priceThis, packText(e)].filter(Boolean).join(', '), isPrice(own) ? euro(own) : t.priceUnknown, isPrice(own), ownUnit ? unitRange([ownUnit]) : '', '', price.fee && isPrice(own) ? euro(own + price.fee) : '');
  const all = others.every(isPrice);
  // A unit range only when every package in it has a safe count and all are of one kind. The count line describes the same packages as the
  // euro range and the unit range beside it (the other packages), and shows only when their counts differ.
  const unitsOk = all && otherUnits.every(Boolean) && new Set([...otherUnits, ownUnit].filter(Boolean).map(u => u.kind)).size === 1;
  const counts = unitsOk ? otherUnits.map(u => u.count) : [], low = Math.min(...counts), high = Math.max(...counts);
  const range = others.length ? row(t.priceOthers(others.length), all ? euroRange(Math.min(...others), Math.max(...others)) : t.priceNoRange, all,
    unitsOk ? unitRange(otherUnits) : '', unitsOk && low !== high ? t.unitCounts(low, high, otherUnits[0].kind) : '',
    price.fee && all ? euroRange(Math.min(...others) + price.fee, Math.max(...others) + price.fee) : '') : '';
  const noteKind = (ownUnit || (unitsOk && otherUnits[0] || {})).kind;
  const {from, to} = price.period;
  const period = `${from.slice(0, 4) === to.slice(0, 4) ? dayMonth(from) : dateText(from)}–${dateText(to)}`;
  return foldSection('price-box', 'price-title', others.length ? t.priceTitleSame : t.priceTitle, `<dl class="price-list">${mine}${range}</dl>`
    + `<p class="price-note">${noteKind ? `${esc(price.fee ? t.unitNoteFee : t.unitNote)} ` : ''}${others.length ? `${esc(t.sizeSameNote)} ` : ''}${esc((price.fee ? t.priceNoteFee : t.priceNote)(period))} ${esc(t.priceSource)} <a href="https://creativecommons.org/licenses/by/4.0/" ${OUTSIDE}>CC BY 4.0</a>${esc(t.priceSourceRest)}</p>`, ' data-price');
}
// A page that stays open past the end of the period loses its prices. The deadline is the Helsinki midnight that ends the period's last day:
// 21:00 UTC that day in summer time, else 22:00 UTC (the clocks never change at midnight).
function priceDeadline(to) {
  const early = Date.parse(to + 'T21:00:00Z');
  return helsinkiDay(early) === to ? early + 3600000 : early;
}
let priceTimer = null;
// Checks the clock of the visit now; while the period is open, checks it again at the deadline itself. A delay over 2^31 ms would fire at once.
function dropOldPrices() {
  if (typeof clearTimeout === 'function') clearTimeout(priceTimer);
  if (!shard) return;
  if (periodOpen(shard.price_period)) {
    const wait = priceDeadline(shard.price_period.to) - Date.now();
    if (wait > 0 && typeof setTimeout === 'function') priceTimer = setTimeout(dropOldPrices, Math.min(wait, 2147483647));
    return;
  }
  document.querySelectorAll('[data-price]').forEach(x => x.remove());
  document.querySelectorAll('.has-price').forEach(x => x.classList.remove('has-price'));
}
// One row for each other package of the group: those that meet the check first (they have the Apteekki.fi link), then those on the shortage list
// or flagged in the register, each with its reason. A VNR that the register writes twice is one row.
function altRows(e, group) {
  const rows = new Map(), own = [e.NordicArticleNumber, e.current_vnr];
  for (const [list, short] of [[group.available, false], [group.short, true]]) {
    for (const p of list || []) if (!own.includes(p.vnr) && !rows.has(p.vnr || p)) rows.set(p.vnr || p, {p, short});
  }
  return [...rows.values()];
}
// The name in a row. A long one with several substances breaks after a slash, not inside a word.
const rowName = p => esc(nameWithStrength(p) || p.name).replace(/\/(?=\p{L})/gu, '/<wbr>');
function altTable(rows, caption, more, price = null, limit = 5) {
  const t = copy[language];
  const priceCell = p => !price ? '' : isPrice(price.prices[p.vnr]) ? `<td role="cell" class="alt-price" data-price>${esc(euro(price.prices[p.vnr]))}</td>` : `<td role="cell" class="alt-price price-unknown" data-price>${esc(t.priceUnknown)}</td>`;
  const tr = ({p, short}) => `<tr role="row"><td role="cell" class="alt-pack"><strong>${rowName(p)}</strong>${packText(p) ? `<span>${esc(packText(p))}</span>` : ''}</td>`
    + `<td role="cell" class="alt-holder">${esc(p.company)}</td><td role="cell" class="alt-state"><span class="st ${altSign(p, short)}">${esc(short ? altReason(p, t) : t.altNoReport)}</span></td>`
    + priceCell(p) + `<td role="cell" class="alt-link">${short ? '' : stockLink(p, t.checkStock)}</td></tr>`;
  const head = x => `<th role="columnheader" scope="col">${esc(x)}</th>`;
  const heads = [t.thPackage, t.thHolder, t.thShortage].map(head).join('') + (price ? `<th role="columnheader" scope="col" class="alt-price" data-price>${esc(t.thPrice)}</th>` : '') + head('Apteekki.fi');
  const table = list => `<table role="table" class="alt-table${price ? ' has-price' : ''}"><caption class="sr-only">${esc(caption)}</caption><thead role="rowgroup"><tr role="row">${heads}</tr></thead><tbody role="rowgroup">${list.map(tr).join('')}</tbody></table>`;
  const rest = rows.slice(limit);
  return table(rows.slice(0, limit)) + (rest.length ? `<details class="alts-more"><summary>${esc(more(rest.length))}</summary>${table(rest)}</details>` : '');
}
// The rows split by Kela's pack-size class (p/NN.json `pack_sizes`). A package without a known class is never put under "other pack sizes".
function altSections(rows, classes, price = null) {
  const t = copy[language], of = ({p}) => classes[p.vnr] === 'same' || classes[p.vnr] === 'other' ? classes[p.vnr] : 'unknown';
  return [['same', t.sizeSame, t.sizeSameNote, t.altMoreClass], ['other', t.sizeOther, t.sizeOtherAsk, t.altMoreClass], ['unknown', t.sizeUnknown, '', t.altMore]].map(([key, title, note, more]) => {
    const list = rows.filter(row => of(row) === key);
    return list.length ? `<h3>${esc(title)}</h3>${note ? `<p class="alt-note">${esc(note)}</p>` : ''}${altTable(list, title, more, key === 'unknown' ? null : price)}` : '';
  }).join('');
}
// The one short line above the tables, from `alternative_pack_size` (scripts/pack_size.py): counts by pack-size class, else a sentence. It never says that a pharmacy has a package.
// `other_packages_count` has only packages whose register records agree (build.register), as the table does.
function altSummary(e, level) {
  const t = copy[language], size = e.alternative_pack_size;
  // "Ask your veterinarian" is said once, under "What to do".
  if (level === 'vet') return t.impactText_vet;
  if (level === 'nogroup') return t.altSumNogroup;
  // With a group, `unknown` says that every other package found has register records that disagree: none is confirmed.
  if (level === 'unknown') return e.substitution_group ? t.altSumOpen(0) : t.altSumNoRegister;
  // A possible match is not confirmed: this comes before "none", and the confirmed count is a lower bound.
  const open = sizeClass(e);
  if (open?.open) return t.altSumOpen(open.confirmed);
  // The data does not tell that there is no other package on the market, only that none passes the two shortage checks.
  if (level === 'no_alternative') return t.altSumNone;
  const counts = (n, holders, m, atLeast) => `${t.altSameCount(n, holders, atLeast)} · ${t.altOtherCount(m, atLeast)}`;
  const same = e.same_size_alternatives, other = e.other_size_alternatives, total = e.other_packages_count || 0;
  // Alternatives without a code are in neither count, so the same-size count is then "at least" (docs/internals.md).
  if (size === 'same_size' && same > 0) return counts(same, e.same_size_holders, other, same + other < total);
  if (size === 'other_size_only' && other > 0) return counts(0, 0, other, false);
  return t.altSumUnknown(total);
}
// Why the line says what it says: the check, the sources and their dates. Folded under "Read more".
function altMethods(e, level, extra, otherSizes, explainSize) {
  const t = copy[language], code = e.substitution_group, kanta = extra.kanta;
  // With a possible match not confirmed, what was and was not confirmed replaces the text of the level, which counts or denies it.
  const open = level !== 'vet' && sizeClass(e)?.open || level === 'unknown' && Boolean(code);
  const texts = [explainSize ? t.sizeSameNote : '', open ? t.altOpenMethod : t['impactCard_' + level] && (level === 'substitute' ? t.impactCard_substitute(e.other_packages_count || 0) : t['impactCard_' + level]), t['impactText_' + level], otherSizes ? t.sizeOtherNote : '',
    level === 'substitute' && kanta && kanta.used ? t.kelaNote(kanta.version, dateText(kanta.valid_from), dateText(kanta.valid_to)) : ''].filter(Boolean);
  return `<details class="read-more"><summary>${esc(t.readMore)}</summary><div>${texts.map(x => `<p>${esc(x)}</p>`).join('')}`
    + `<p>${code ? `${esc(t.groupCode(code))}. ` : ''}${esc(t.altNote)} <a href="about.html#impact">${esc(t.impactLink)}</a></p></div></details>`;
}
// The other packages that the page lists for a package. One whose register records disagree (`unconfirmed`) is not listed as one without a shortage.
function groupRows(e, groups, classes = {}) {
  const code = e.substitution_group;
  return impactOf(e) === 'vet' ? [] : altRows(e, (code && groups && groups[code]) || {available: [], short: []}).filter(row => row.short || classes[row.p.vnr] !== 'unconfirmed');
}
// The prices of the packages in the same pack-size class that have no reported shortage, beside this one's: a closed row.
const pricesMarkup = (e, groups, {classes = {}, price = null} = {}) => priceMarkup(e, groupRows(e, groups, classes).filter(row => !row.short && classes[row.p.vnr] === 'same'), price);
// This package as the first row above the others, so that its price and state can be compared with theirs.
function ownRow(e, status, price) {
  const t = copy[language], own = price && price.prices[e.NordicArticleNumber], sign = {now: 'short', soon: 'soon'}[status] || 'ok';
  return `<div class="alt-own is-${sign}"><strong>${rowName(e)}</strong>${isPrice(own) ? `<span class="alt-price" data-price>${esc(euro(own))}</span>` : ''}`
    + `<span class="own-pack">${esc([packText(e), t.priceThis].filter(Boolean).join('. '))}</span><span class="st ${sign}">${esc(statusLabel(status))}</span></div>`;
}
// Can the pharmacy give a substitute? One line of counts, the packages of the group by pack size, what the check means, and the explanations folded.
// `extra`: {classes: {vnr: 'same'|'other'}, registerDate, snapshotDate, kanta, price, status} from the package's data file, and `more`, a link under the packages.
function impactMarkup(e, groups, extra = {}) {
  const t = copy[language], level = impactOf(e), code = e.substitution_group;
  const classes = extra.classes || {}, rows = groupRows(e, groups, classes);
  const checked = rows.filter(row => !row.short).length;
  const dated = extra.registerDate && extra.registerDate !== extra.snapshotDate ? t.altRegisterDate(dateText(extra.registerDate)) : '';
  const price = extra.price || null;
  const sections = rows.length ? altSections(rows, classes, price) : '';
  // "All N" only when no row of the tables is listed or flagged, folded rows included; else the sentence names the rows marked "No reported shortage".
  const flagged = rows.some(row => row.short);
  const meaning = checked ? `<p class="alt-checked">${esc((flagged ? t.altCheckedSome : t.altCheckedAll)(checked))}</p>` : '';
  const tables = sections ? ownRow(e, extra.status || statusOf(e), price) + sections : '';
  const notes = sections ? (price ? `<p class="alt-stock" data-price>${esc(t.altPrices)}</p>` : '') + (dated ? `<p class="alt-stock">${esc(dated)}</p>` : '') : '';
  const groupLink = code && level !== 'vet' ? `<p class="group-link"><a href="group.html?g=${encodeURIComponent(code)}">${esc(t.mdAllGroup)}</a></p>` : '';
  const summary = `<p class="impact impact-${level}">${esc(altSummary(e, level))}</p>`;
  const methods = level === 'vet' ? '' : altMethods(e, level, extra, rows.some(({p}) => classes[p.vnr] === 'other'), sizesKnown({kanta: extra.kanta}) && (['none', 'one', 'many'].includes(sizeClass(e)?.key) || Boolean(sizeClass(e)?.atLeast || sizeClass(e)?.open)) && !rows.some(({p}) => classes[p.vnr] === 'same'));
  return `<section class="panel impact-panel" id="packages" tabindex="-1" aria-labelledby="impact-title"><h2 id="impact-title">${esc(t.impactQuestion)}</h2>${summary}${tables}${meaning}${notes}${groupLink}${extra.more || ''}${methods}</section>`;
}
// The other packages in one sentence beside the card, with a link to the list under it. A package without a list has the whole answer here.
function othersMarkup(e, groups, extra = {}) {
  const t = copy[language], level = impactOf(e), same = e.same_size_alternatives || 0;
  if (!groupRows(e, groups, extra.classes || {}).length) return {side: impactMarkup(e, groups, extra), list: ''};
  const plain = level === 'substitute' && e.alternative_pack_size === 'same_size' && same > 0 && !sizeClass(e)?.open;
  const says = plain ? t.othSame(same, same + (e.other_size_alternatives || 0) < (e.other_packages_count || 0)) : level === 'no_alternative' && !sizeClass(e)?.open ? t.othNone : altSummary(e, level);
  return {side: `<section class="panel others" aria-labelledby="others-title"><h2 id="others-title">${esc(t.othTitle)}</h2><p>${esc(says)}</p><p class="side-link"><a href="#packages">${esc(extra.price ? t.othCompare : t.othCompareOnly)}</a></p></section>`, list: impactMarkup(e, groups, extra)};
}
// Whether the tablet can be split; without an answer in the register there is nothing.
const splitMarkup = split => tabletSplit(split) ? `<div class="what-split"><h2>${esc(copy[language].splitLabel)}</h2><p><strong>${esc(tabletSplit(split))}</strong></p><p class="note">${esc(splitNote([split]))}</p></div>` : '';
// What to do, beside the card: ask the pharmacy first, then the main action. The longer advice, the company contact and the link are folded.
function whatMarkup(e, actions = '', stock = false) {
  const t = copy[language], vet = isVet(e);
  return `<section class="panel what" aria-labelledby="what-title"><h2 id="what-title">${esc(vet ? t.whatTitle : t.atPharmacy)}</h2><p>${esc(vet ? t.whatTextVet : t.whatText)}</p>${actions}${vet ? '' : `<p>${esc(t.whatUrgent)}</p>`}`
    + `<details class="read-more"><summary>${esc(t.readMore)}</summary><div>${vet ? '' : `<p>${esc(t.whatTextRest)}</p>`}${stock ? `<p>${esc(t.linkStockNote)}</p>` : ''}<p class="more-info">${esc(t.moreInfo(e.Company))} <a href="${esc(t.moreInfoUrl)}">${esc(t.moreInfoLink)}</a></p><p><a href="about.html#what-to-do">${esc(t.whatLink)}</a></p></div></details></section>`;
}
// An ended record names the captures that bound it, not the date of today's file.
function sourceLine(e, left, snapshotDate) {
  const t = copy[language];
  return left && e.removed_on ? t.sourceNoteEnded(dateText(e.last_seen), dateText(e.removed_on)) : t.sourceNote(dateText(snapshotDate));
}
function notFound(root) {
  const t = copy[language];
  document.title = `${t.nfTitle} | ${t.brand}`;
  root.innerHTML = `<section class="not-found"><a class="back" href="shortages.html">${uiIcon('back', 18)}<span>${esc(t.medBack)}</span></a><h1>${esc(t.nfTitle)}</h1><p class="lead">${esc(vnr ? t.nfText(vnr) : t.nfNone)}</p>`
    + `<form class="bigsearch" action="shortages.html" method="get" role="search"><label for="q">${esc(t.homeSearchLabel)}</label><div class="searchrow">${uiIcon('search', 22)}<input id="q" name="q" type="search" autocomplete="off" maxlength="100" placeholder="${esc(t.placeholder)}"><button type="submit" class="btn">${esc(t.searchButton)}</button></div><p class="hint">${esc(t.hint)}</p></form>`
    + `<p><a href="shortages.html">${esc(t.nfSearch)}</a></p></section>`;
}
// Neither file is known to be the newer one, so no status, name or date is shown from the package's file.
function mixedMarkup() {
  const t = copy[language];
  return `<section class="not-found"><a class="back" href="shortages.html">${uiIcon('back', 18)}<span>${esc(t.medBack)}</span></a><h1>${esc(t.myUnchecked)}</h1><p class="lead">${esc(t.mixedBuild)}</p>`
    + `<p><a href="shortages.html">${esc(t.nfSearch)}</a></p><p><a href="https://fimea.fi/en/about_us/open-data">Fimea</a></p></section>`;
}
// Other notices of the same package. The sentence about a passed start is added once, unless the status line already says it.
// No impact line on them: the alternatives panel says the impact of the package once, for all its notices.
function otherNotices(events, now) {
  const t = copy[language], rest = events.slice(1), passed = !startPassed(events[0]) && rest.some(x => startPassed(x, now));
  return `<section class="panel"><h2>${esc(t.otherNotice)}</h2>${passed ? `<p class="note">${esc(t.startPassed)}</p>` : ''}<div class="pkg-list">${rest.map(x => pkgCard(x, now, 3, false, false, false)).join('')}</div></section>`;
}
function render() {
  const t = copy[language], root = $('medicine');
  if (mixed) { document.title = `${t.myUnchecked} | ${t.brand}`; root.innerHTML = mixedMarkup(); return; }
  if (!shard) return;
  const found = lookup(vnr, shard);
  if (found.state === 'missing') return notFound(root);
  const events = found.events, e = events[0], left = found.state === 'left', status = found.state, now = todayUTC();
  document.title = `${e.name || t.unavailable} | ${t.brand}`;
  const pharmacyOk = !staleData(shard), meta = shard.source_metadata || {}, registerDate = sourceDays(meta).register, vnrOf = e.NordicArticleNumber;
  const marketState = (shard.market || {})[vnrOf], market = marketText(marketState, registerDate, shard.snapshot_date), leaves = leavesText(marketState, (shard.leaves || {})[vnrOf]);
  const extra = {classes: (shard.pack_sizes || {})[vnrOf], registerDate, snapshotDate: shard.snapshot_date, kanta: meta.kanta, price: priceData(e, shard), status};
  // Top to bottom: the package, the card with the dates beside what to do, the other packages, then closed rows.
  const number = packageNumber(e), split = splitMarkup((shard.splitting || {})[vnrOf]), more = substanceLink(number, (shard.substance || {})[vnrOf]);
  const others = !left ? othersMarkup(e, shard.groups, {...extra, more}) : {side: more ? `<section class="panel others" aria-labelledby="others-title"><h2 id="others-title">${esc(t.othTitle)}</h2>${more}</section>` : '', list: ''};
  // Beside a card with bars there is room for the other packages; without bars, or with their long text, they stand with splitting in a row under the card.
  const hero = heroMarkup(e, status, {market, marketState, leaves}), beside = hero.includes('class="story-bars"') && !others.side.includes('impact-panel');
  const under = (beside ? '' : others.side) + split;
  root.innerHTML = `<div class="med-flow"><div class="med-top"><a class="back" href="shortages.html">${uiIcon('back', 18)}<span>${esc(t.medBack)}</span></a><p class="data-dated">${esc(t.dataFrom(dateText(shard.snapshot_date)))}</p></div>${headMarkup(e)}`
    + `<div class="med-two">${hero}<div class="med-side">${whatMarkup(e, primaryAction(number, pharmacyOk), Boolean(apteekkiUrl(number)))}${beside ? others.side : ''}</div></div>${under ? `<div class="med-more">${under}</div>` : ''}${others.list}`
    + (events.length > 1 ? otherNotices(events, now) : '')
    + `<div class="med-folds">${left ? '' : pricesMarkup(e, shard.groups, extra)}${detailsMarkup(e, marketState === 'yes' ? market : '')}<div id="history-slot" class="hist-slot"></div>${actionsMarkup(number, marketState)}</div>`
    + `<p class="source-note">${esc(sourceLine(e, left, shard.snapshot_date))} <a href="https://fimea.fi/en/about_us/open-data">${esc(t.sourceLink)}</a></p></div>`;
  dropOldPrices();
  fillHistory();
  if (pharmacyOk) $('pharm-btn').addEventListener('click', () => openPharmacy(pharmacyModel(e, status, shard.snapshot_date)));
  $('follow-btn').addEventListener('click', toggleFollow);
  wireCalendar();
  syncFollow();
  $('copy-page').addEventListener('click', () => {
    const done = () => { $('copy-status').textContent = copy[language].linkCopied; setTimeout(() => { $('copy-status').textContent = ''; }, 2500); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(`${location.origin}${location.pathname}?vnr=${encodeURIComponent(vnr)}`).then(done, () => {});
  });
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'medicine') {
  vnr = vnrFromSearch(location.search);
  start(render);
  // Another tab changed the list, or the visitor came back to this one: show what is saved now.
  window.addEventListener('storage', e => { if (e.key === null || e.key === FOLLOW_KEY) syncFollow(); });
  window.addEventListener('focus', syncFollow);
  window.addEventListener('popstate', removePharmacy);
  ['focus', 'pageshow', 'visibilitychange'].forEach(type => window.addEventListener(type, dropOldPrices));
  // A sleeping computer stops the deadline timer and waking it sends no event, so the clock is also checked every second.
  if (typeof setInterval === 'function') setInterval(dropOldPrices, 1000);
  const build = followBuild();
  build.then(b => { followBuildId = b; syncFollow(); });
  if (validVnr(vnr)) loadHistory(vnr);
  // The package's file is compared with source.json before anything of it is shown. When source.json cannot be read, there is nothing to compare with.
  Promise.all([fetchJson(validVnr(vnr) ? `p/${vnr.slice(-2)}.json` : 'summary.json'), build]).then(([d, b]) => {
    if (validVnr(vnr) && b && d.generated_at !== b) { mixed = true; loadSource().then(renderChrome).catch(() => renderChrome({})); render(); return; }
    shard = validVnr(vnr) ? d : {events: [], snapshot_date: d.snapshot_date}; renderChrome(d); render();
  }).catch(showLoadError);
  markReady();
}
