// Trends: the count over time, this week, groups, the longest shortages and the end dates that changed.
let data, historyData, weekData, historyFailed = false, weekFailed = false, chartWidth = 0;
function bars(id, counts, limit) {
  const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, limit), max = entries[0]?.[1] || 1;
  $(id).innerHTML = entries.map(([name, n]) => `<tr><th scope="row">${esc(name)}<svg class="tr-bar" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true" focusable="false"><rect width="${(n / max * 100).toFixed(1)}" height="10"/></svg></th><td class="pg-n">${numberText(n)}</td></tr>`).join('');
}
// The line of the captures. Segments are runs of captures at most `maxGap` days apart; a longer gap is a hatched band with no line across
// it, its length written inside when it fits, and a break mark on the time axis at each side. A day is never narrower than DAY_WIDTH, so
// the plot is wider than the panel when the history is long: it scrolls sideways in its own box, starts at the latest capture, and the
// value axis stays beside it. The first day of each segment and the last capture are named under the plot, and every Monday has a tick,
// named where there is room. The latest count is named above the last points. Every capture keeps its point and title.
// The first view of a phone shows only about the last month, so a sentence above the plot compares the latest count with the one of the last
// capture at least CHANGE_DAYS earlier. The rule is fixed, so the day is never picked for its number; without a capture near that day there is no sentence.
const DAY_WIDTH = 9, AXIS_WIDTH = 46, CHANGE_DAYS = 90;
function drawChart(history, maxGap, width = 400) {
  const t=copy[language];
  if (history.length < 2) { $('chart').textContent=t.chartEmpty; return; }
  const day=h=>Date.parse(h.date)/86400000, segments=[];
  history.forEach(h=>{const g=segments[segments.length-1]; if(g && day(h)-day(g[g.length-1])<=maxGap) g.push(h); else segments.push([h]);});
  const last=history[history.length-1], latest=numberText(last.count), left=6, top=40, bottom=236;
  const counts=history.map(h=>h.count), lo=Math.max(0,Math.floor((Math.min(...counts)-20)/50)*50), hi=Math.ceil((Math.max(...counts)+20)/50)*50, y=n=>bottom-(bottom-top)*(n-lo)/(hi-lo);
  const band=66, minimum=42, spans=segments.map(g=>Math.max(day(g[g.length-1])-day(g[0]),1)), sum=spans.reduce((a,b)=>a+b,0), fixed=band*(segments.length-1)+minimum*segments.length;
  const view=width-AXIS_WIDTH, plot=Math.max(view,Math.ceil(left*2+fixed+sum*DAY_WIDTH)), perDay=(plot-left*2-fixed)/sum;
  let x0=left, svg='', gaps=[], starts=[], breaks='';
  const points=[], weeks=[];
  segments.forEach((g,i)=>{
    const w=minimum+perDay*spans[i], first=day(g[0]), final=day(g[g.length-1]), at=d=>g.length===1 ? x0+w/2 : x0+w*(d-first)/(final-first), x=h=>at(day(h));
    if(g.length>1) svg+=`<polyline points="${g.map(h=>`${x(h).toFixed(1)},${y(h.count).toFixed(1)}`).join(' ')}" fill="none" stroke="#0c5159" stroke-width="2" vector-effect="non-scaling-stroke"/>`;
    svg+=g.map(h=>{
      points.push({x:x(h), y:y(h.count)});
      return `<circle cx="${x(h).toFixed(1)}" cy="${y(h.count).toFixed(1)}" r="3.2" fill="${h.imported ? '#fbf7ee' : '#0c5159'}" stroke="#0c5159" stroke-width="1.5"><title>${esc(t.capturePoint(dateText(h.date),numberText(h.count),h.imported ? t.importedSource : t.savedSource))}</title></circle>`;
    }).join('');
    // Day 4 of the epoch was a Monday.
    if(g.length>1) for(let d=first+(11-first%7)%7; d<=final; d+=7) weeks.push({x:at(d), date:new Date(d*86400000).toISOString().slice(0,10)});
    starts.push({x:x0, date:g[0].date});
    x0+=w;
    if(i<segments.length-1) {
      const days=Math.round(day(segments[i+1][0])-final), text=t.gapDays(numberText(days)), textWidth=text.length*9+8;
      gaps.push(numberText(days));
      svg+=`<rect x="${x0.toFixed(1)}" y="${top}" width="${band}" height="${bottom-top}" fill="url(#tr-hatch)"/>`;
      if(textWidth<=band) svg+=`<rect x="${(x0+(band-textWidth)/2).toFixed(1)}" y="${(top+bottom)/2-14}" width="${textWidth}" height="24" fill="#fbf7ee"/><text x="${(x0+band/2).toFixed(1)}" y="${(top+bottom)/2+4}" font-size="16" fill="#262119" text-anchor="middle">${esc(text)}</text>`;
      breaks+=[x0,x0+band].map(b=>`M${(b-3).toFixed(1)} ${bottom+6}L${(b+3).toFixed(1)} ${bottom-6}`).join('');
      x0+=band;
    }
  });
  const mid=(lo+hi)/2, tick=n=>`<text x="0" y="${y(n)+5}" font-size="16" fill="#575042">${numberText(n)}</text>`;
  const grid=`<path d="M0 ${y(hi)}H${plot}M0 ${y(mid)}H${plot}M0 ${bottom}H${plot}" stroke="#d3c8b0" fill="none"/>`;
  // Reserve the right end of the first line for the last date. Stack dates only where they would collide.
  const dateWidth=108, ends=[0], taken=[[plot-dateWidth,plot]];
  let below='';
  starts.forEach(s=>{
    const x=Math.min(s === starts[0] ? 0 : s.x,plot-dateWidth);
    let line=ends.findIndex((end,i)=>x>=end && (i>0 || x+dateWidth<=plot-dateWidth));
    if(line<0) line=ends.length;
    ends[line]=x+dateWidth;
    if(line===0) taken.push([x,x+dateWidth]);
    below+=`<text x="${x.toFixed(1)}" y="${bottom+30+line*24}" font-size="16" fill="#575042">${esc(dateText(s.date))}</text>`;
  });
  below+=`<text x="${plot}" y="${bottom+30}" font-size="16" fill="#575042" text-anchor="end">${esc(dateText(last.date))}</text>`;
  // The Mondays between them, from the latest back, on the first line and only where the name is clear of the other dates.
  weeks.slice().reverse().forEach(w=>{
    const text=nearDate(w.date), half=text.length*4+4, from=w.x-half, to=w.x+half;
    if(from<0 || to>plot || taken.some(([a,b])=>from<b && to>a)) return;
    taken.push([from,to]);
    below+=`<text x="${w.x.toFixed(1)}" y="${bottom+30}" font-size="16" fill="#575042" text-anchor="middle">${esc(text)}</text>`;
  });
  const ticks=weeks.length ? `<path d="${weeks.map(w=>`M${w.x.toFixed(1)} ${bottom}v7`).join('')}" stroke="#7d735f" fill="none"/>` : '';
  // The latest count, named, right-aligned above the highest of the points under it (about 150 px of text at most).
  const near=points.filter(p=>p.x>=plot-150), labelY=Math.max(16,Math.min(...near.map(p=>p.y))-12);
  const label=`<text x="${plot}" y="${labelY.toFixed(1)}" font-size="16" fill="#262119" text-anchor="end">${esc(t.latestLabel)} <tspan font-weight="600">${latest}</tspan></text>`;
  const hatch='<defs><pattern id="tr-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="#fbf7ee"/><path d="M0 0v6" stroke="#7d735f" stroke-width="1.5"/></pattern></defs>';
  const axisBreaks=breaks ? `<path d="${breaks}" stroke="#575042" stroke-width="1.5" fill="none"/>` : '';
  const scrolls=plot>view, height=bottom+36+(ends.length-1)*24;
  const notes=[...(scrolls ? [t.chartScroll] : []), ...(lo>0 ? [t.axisNote(numberText(lo))] : []), ...gaps.map(g=>t.gapArea(t.noCaptures(g))), ...(t.fallNote ? [t.fallNote] : [])];
  const before=history.filter(h=>day(last)-day(h)>=CHANGE_DAYS).pop(), change=before && day(last)-day(before)<=CHANGE_DAYS+maxGap ? t.chartChange(latest,dateText(last.date),last.count-before.count,numberText(Math.abs(last.count-before.count)),dateText(before.date)) : '';
  // A second drawing (another language, a file that came later, a turned phone) keeps the place that the reader scrolled to, counted from the latest day.
  const old=$('chart-scroll'), back=old ? old.scrollWidth-old.clientWidth-old.scrollLeft : 0;
  $('chart').innerHTML=`${change ? `<p class="tr-change">${esc(change)}</p>` : ''}<div class="tr-plot"><svg width="${AXIS_WIDTH}" height="${height}" aria-hidden="true" focusable="false">${tick(hi)}${tick(mid)}${tick(lo)}</svg><div class="tr-swipe" id="chart-scroll"${scrolls ? ' role="group" aria-labelledby="chart-title" tabindex="0"' : ''}><svg width="${plot}" height="${height}" role="img" aria-label="${esc(t.chartSummary(dateText(history[0].date),dateText(last.date),latest,gaps.join(', ')))}">${hatch}${grid}${svg}${axisBreaks}${ticks}${below}${label}</svg></div></div><p class="tr-legend"><span>${esc(t.savedLegend)}</span><span>${esc(t.importedLegend)}</span></p><p class="tr-notes">${notes.map(x=>`<span>${esc(x)}</span>`).join('')}</p>`;
  const box=$('chart-scroll'); box.scrollLeft=box.scrollWidth-box.clientWidth-back;
}
function drawTable(history) {
  const t = copy[language];
  $('chart-table').innerHTML = `<table class="tr-table"><thead><tr><th scope="col">${esc(t.thDate)}</th><th scope="col">${esc(t.thCount)}</th><th scope="col">${esc(t.thSource)}</th></tr></thead><tbody>${history.slice().reverse().map(h => `<tr><td>${esc(dateText(h.date))}</td><td>${numberText(h.count)}</td><td>${esc(h.imported ? t.importedSource : t.savedSource)}</td></tr>`).join('')}</tbody></table>`;
}
// `mixed`: the week file is from another build than the page's counts, so none of its numbers are shown.
function drawWeek(w, mixed, failed) {
  const t = copy[language], n = numberText; $('feed-link').href = language === 'fi' ? 'feed-fi.xml' : 'feed.xml';
  if (failed) { $('week').hidden = false; $('week-window').textContent = t.weekError || t.historyError; $('week-facts').innerHTML = ''; return; }
  if (!w) { $('week').hidden = true; return; }
  if (mixed) { $('week').hidden = false; $('week-window').textContent = t.mixedBuild; $('week-facts').innerHTML = ''; return; }
  const from = dateText(w.from); $('week').hidden = false;
  $('week-window').textContent = t.weekWindow(from, n(w.days));
  $('week-facts').innerHTML = [[t.weekNew, n(w.new), t.weekNewNote(from)], [t.weekLeft, n(w.left), typeof leftNote === 'function' ? leftNote(w, t.weekLeftNote(from)) : t.weekLeftNote(from)], [t.weekTotal, n(w.count_to), t.weekTotalNote(n(w.count_to), n(w.count_from), from)]].map(([label, value, note]) => `<div class="fact"><dt>${esc(label)}</dt><dd class="fact-num">${esc(value)}</dd><dd class="fact-note">${esc(note)}</dd></div>`).join('');
}
// One dated fact: how many current notices changed their end date in our captures (build.py end_date_changes).
// `null`: there was no capture to compare with. A block without one of its numbers or dates did not load.
const endChangesValid = c => Boolean(c) && ['current', 'changed', 'max_gap_days'].every(k => Number.isInteger(c[k]) && c[k] >= 0) && c.changed <= c.current && Boolean(parsedDate(c.from) && parsedDate(c.to));
function drawEndChanges(c) {
  const t = copy[language], n = numberText;
  if (c !== null && !endChangesValid(c)) { $('end-changes-text').textContent = ''; $('end-changes-note').textContent = t.historyError; return; }
  if (!c) { $('end-changes-text').textContent = ''; $('end-changes-note').textContent = ''; return; }
  $('end-changes-text').textContent = t.endChangesText(n(c.changed), n(c.current), dateText(c.from), dateText(c.to));
  $('end-changes-note').textContent = t.endChangesNote(n(c.max_gap_days));
}
// Groups that newly have no interchangeable product, and the counts recorded each day with that day's register.
function drawCritical(h) {
  const t = copy[language], known = Array.isArray(h.newly_critical), list = known ? h.newly_critical : [], gaps = h.history.filter(x => x.gap_days > h.max_gap_days);
  const from = (gaps.length ? gaps[gaps.length - 1] : h.history[0]).date;
  $('new-crit-list').innerHTML = list.slice(0, 12).map(c => {
    const names = [...new Set((c.packages || []).map(p => p.name).filter(Boolean))].join(', ');
    return `<tr><td><a href="medicine.html?vnr=${esc(c.vnrs[0])}">${esc([c.medicine || names, strengthText(c)].filter(Boolean).join(' '))}</a></td><td>${esc(names)}</td><td>${esc(t.newCritItem(dateText(c.date), dateText(c.after)))}</td></tr>`;
  }).join('') || (known ? `<tr><td colspan="3">${esc(t.newCritNone)}</td></tr>` : '');
  // Without the list nothing is known about such changes: no "none" and no 0.
  $('new-crit-method').textContent = known ? t.newCritMethod(numberText(list.length), dateText(from)) : t.historyError;
  const rec = h.triage_counts || [];
  const levels = rec.some(r => r.unknown) ? [...IMPACT_LEVELS, 'unknown'] : IMPACT_LEVELS;
  // A label that a day does not have is not known, and not 0. "Unknown" itself is written only for a day that has some.
  const cell = (r, k) => k === 'unknown' || [k, ...Object.keys(IMPACT_ALIASES).filter(old => IMPACT_ALIASES[old] === k)].some(key => Number.isFinite(r[key])) ? numberText(impactCount(r, k)) : '—';
  $('triage-record').innerHTML = !Array.isArray(h.triage_counts) ? `<p class="note">${esc(t.historyError)}</p>` : rec.length ? `<p class="note">${esc(t.triageRecNote(dateText(rec[0].date)))}</p><h3>${esc(t.triageRecTitle)}</h3><div class="tr-scroll" tabindex="0"><table class="tr-table tr-record"><thead><tr><th scope="col">${esc(t.thDate)}</th>${levels.map(k => `<th scope="col">${esc(t['impact_' + k])}</th>`).join('')}</tr></thead><tbody>${rec.slice().reverse().map(r => `<tr><td>${esc(dateText(r.date))}</td>${levels.map(k => `<td>${cell(r, k)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : '';
}
// Whether history.json has what the chart, its table and the note are made from. Without it the page says that the history could not be loaded.
const historyValid = h => Boolean(h) && Array.isArray(h.history) && h.history.length > 0 && h.history.every(x => x && parsedDate(x.date) && Number.isInteger(x.count) && x.count >= 0) && [h.max_gap_days, h.first_capture_count].every(n => Number.isInteger(n) && n >= 0);
function drawDates(d) {
  $('data-date').textContent = copy[language].dataDate(dateText(d.snapshot_date));
  renderCitation(d);
  if (!historyData) { if (historyFailed) for (const id of ['history-note', 'end-changes-note', 'new-crit-method']) $(id).textContent = copy[language].historyError; return; }
  // History from another build than the page's counts: the chart and the lists made from it stay empty.
  if (!sameBuild(d, historyData)) { for (const id of ['history-note', 'end-changes-note', 'new-crit-method']) $(id).textContent = copy[language].mixedBuild; return; }
  const h = historyData, t = copy[language], own = h.history.filter(x => !x.imported).length, imported = h.history.length - own;
  const gaps = h.history.filter(x => x.gap_days > h.max_gap_days).map(x => t.gapBefore(numberText(x.gap_days), dateText(x.date)));
  $('history-note').textContent = t.historySummary(numberText(h.history.length), dateText(d.archive_start), numberText(imported), numberText(own), gaps.join('; '), numberText(h.first_capture_count));
  const rss = (h.rss_counts || []).filter(c => c.items);
  $('rss-note').textContent = rss.length ? t.rssSummary(rss.map(c => t.rssItem(dateText(c.date), numberText(c.items))).join('; ')) : '';
  chartWidth = Math.round($('chart').clientWidth) || 400;
  drawChart(h.history, h.max_gap_days, Math.max(200, Math.min(chartWidth - 1, 1200))); drawTable(h.history); drawEndChanges(h.end_changes); drawCritical(h);
}
function renderData() {
  if (!data) return;
  const d = data, t = copy[language], atc = {};
  for (const [prefix, n] of Object.entries(d.atc)) { const group = prefix && groupName(prefix); if (group) atc[group] = (atc[group] || 0) + n; }
  drawDates(d);
  const now = todayUTC(), longest = d.longest.filter(e => parsedDate(e.UnavailableFrom) && parsedDate(e.UnavailableFrom).valueOf() <= now).slice(0, 5);
  $('longest-list').innerHTML = longest.map(e => `<tr><td><a class="tr-name" href="medicine.html?vnr=${esc(e.NordicArticleNumber)}">${esc(nameWithStrength(e) || t.unavailable)}</a><small>${esc([packText(e), e.Company].filter(Boolean).join(', '))}</small><small>${esc(t.since)} ${esc(dateText(e.UnavailableFrom))}</small></td><td class="pg-n">${esc(t.days(daysBetween(parsedDate(e.UnavailableFrom).valueOf(), now)).replace(/ /g, '\u00a0'))}</td></tr>`).join('');
  drawWeek(weekData, !!weekData && !sameBuild(d, weekData), weekFailed); bars('atc', atc, 30);
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'trends') {
  start(renderData); wireCitation();
  loadSummary().then(d => { data = d; renderChrome(d); renderData(); requestAnimationFrame(() => {
    fetchJson('history.json').then(h => { if (!historyValid(h)) throw Error('history.json'); historyData = h; renderData(); }).catch(() => { historyFailed = true; renderData(); });
    fetchJson('week.json').then(w => { if (!weekValid(w)) throw Error('week.json'); weekData = w; renderData(); }).catch(() => { weekData = null; weekFailed = true; renderData(); });
  }); }).catch(showLoadError);
  let resizeTimer; addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { if (historyData && $('chart').clientWidth !== chartWidth) renderData(); }, 200); });
  markReady();
}
