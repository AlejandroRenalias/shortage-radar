// Trends: the count over time, this week, groups, the longest shortages and the end dates that changed.
let data, historyData, weekData, historyFailed = false, chartWidth = 0;
function bars(id, counts, limit) {
  const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, limit), max = entries[0]?.[1] || 1;
  $(id).innerHTML = entries.map(([name, n]) => `<tr><th scope="row">${esc(name)}<svg class="tr-bar" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true" focusable="false"><rect width="${(n / max * 100).toFixed(1)}" height="10"/></svg></th><td class="pg-n">${numberText(n)}</td></tr>`).join('');
}
// The line of the captures. Segments are runs of captures at most `maxGap` days apart; a longer gap is a hatched band with no line across
// it, its length written inside when it fits, and a break mark on the time axis at each side. The first day of each segment and the last
// capture are named under the plot; the latest count is named above the last points. Every capture keeps its point and title; where
// captures are dense (daily captures on a phone) the points shrink so that they do not pile up.
function drawChart(history, maxGap, width = 400) {
  const t=copy[language];
  if (history.length < 2) { $('chart').textContent=t.chartEmpty; return; }
  const day=h=>Date.parse(h.date)/86400000, segments=[];
  history.forEach(h=>{const g=segments[segments.length-1]; if(g && day(h)-day(g[g.length-1])<=maxGap) g.push(h); else segments.push([h]);});
  const last=history[history.length-1], latest=numberText(last.count), left=46, right=width-6, top=40, bottom=236;
  const counts=history.map(h=>h.count), lo=Math.max(0,Math.floor((Math.min(...counts)-20)/50)*50), hi=Math.ceil((Math.max(...counts)+20)/50)*50, y=n=>bottom-(bottom-top)*(n-lo)/(hi-lo);
  const band=Math.min(66,170/Math.max(1,segments.length-1)), room=right-left-band*(segments.length-1), spans=segments.map(g=>Math.max(day(g[g.length-1])-day(g[0]),1)), sum=spans.reduce((a,b)=>a+b,0), minimum=Math.min(18,room/segments.length/2);
  const widths=spans.map(s=>minimum+(room-minimum*segments.length)*s/sum); let x0=left, svg='', gaps=[], starts=[], breaks='';
  const points=[];
  segments.forEach((g,i)=>{
    const w=widths[i], x=h=>g.length===1 ? x0+w/2 : x0+w*(day(h)-day(g[0]))/(day(g[g.length-1])-day(g[0]));
    if(g.length>1) svg+=`<polyline points="${g.map(h=>`${x(h).toFixed(1)},${y(h.count).toFixed(1)}`).join(' ')}" fill="none" stroke="#0c5159" stroke-width="2" vector-effect="non-scaling-stroke"/>`;
    const xs=g.map(x), radius={};
    // One radius for the points of one source in the segment, from their median spacing: 3.2 where there is room, never under 1.6,
    // so that a size never differs between two points of the same kind.
    for (const imported of [true,false]) {
      const own=xs.filter((_,j)=>!!g[j].imported===imported), steps=own.slice(1).map((v,j)=>v-own[j]).sort((p,q)=>p-q);
      radius[imported]=steps.length ? Math.max(1.6,Math.min(3.2,steps[Math.floor(steps.length/2)]/2-1)) : 3.2;
    }
    svg+=g.map((h,j)=>{
      const r=radius[!!h.imported];
      points.push({x:xs[j], y:y(h.count)});
      return `<circle cx="${xs[j].toFixed(1)}" cy="${y(h.count).toFixed(1)}" r="${r.toFixed(1)}" fill="${h.imported ? '#fbf7ee' : '#0c5159'}" stroke="#0c5159" stroke-width="${r<3 ? 1 : 1.5}"><title>${esc(t.capturePoint(dateText(h.date),numberText(h.count),h.imported ? t.importedSource : t.savedSource))}</title></circle>`;
    }).join('');
    starts.push({x:x0, date:g[0].date});
    x0+=w;
    if(i<segments.length-1) {
      const days=Math.round(day(segments[i+1][0])-day(g[g.length-1])), text=t.gapDays(numberText(days)), textWidth=text.length*9+8;
      gaps.push(numberText(days));
      svg+=`<rect x="${x0}" y="${top}" width="${band}" height="${bottom-top}" fill="url(#tr-hatch)"/>`;
      if(textWidth<=band) svg+=`<rect x="${(x0+(band-textWidth)/2).toFixed(1)}" y="${(top+bottom)/2-14}" width="${textWidth}" height="24" fill="#fbf7ee"/><text x="${(x0+band/2).toFixed(1)}" y="${(top+bottom)/2+4}" font-size="16" fill="#262119" text-anchor="middle">${esc(text)}</text>`;
      breaks+=[x0,x0+band].map(b=>`M${(b-3).toFixed(1)} ${bottom+6}L${(b+3).toFixed(1)} ${bottom-6}`).join('');
      x0+=band;
    }
  });
  const mid=(lo+hi)/2, tick=n=>`<text x="0" y="${y(n)+5}" font-size="16" fill="#575042">${numberText(n)}</text>`;
  const grid=`<path d="M${left} ${y(hi)}H${width}M${left} ${y(mid)}H${width}M${left} ${bottom}H${width}" stroke="#d3c8b0" fill="none"/>${tick(hi)}${tick(mid)}${tick(lo)}`;
  // Reserve the right end of the first line for the last date. Stack dates only where they would collide.
  const dateWidth=108, ends=[0];
  let below='';
  starts.forEach(s=>{
    const x=Math.min(s === starts[0] ? s.x-12 : s.x,width-dateWidth);
    let line=ends.findIndex((end,i)=>x>=end && (i>0 || x+dateWidth<=width-dateWidth));
    if(line<0) line=ends.length;
    ends[line]=x+dateWidth;
    below+=`<text x="${x.toFixed(1)}" y="${bottom+30+line*24}" font-size="16" fill="#575042">${esc(dateText(s.date))}</text>`;
  });
  below+=`<text x="${width}" y="${bottom+30}" font-size="16" fill="#575042" text-anchor="end">${esc(dateText(last.date))}</text>`;
  // The latest count, named, right-aligned above the highest of the points under it (about 150 px of text at most).
  const near=points.filter(p=>p.x>=width-150), labelY=Math.max(16,Math.min(...near.map(p=>p.y))-12);
  const label=`<text x="${width}" y="${labelY.toFixed(1)}" font-size="16" fill="#262119" text-anchor="end">${esc(t.latestLabel)} <tspan font-weight="600">${latest}</tspan></text>`;
  const hatch='<defs><pattern id="tr-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="#fbf7ee"/><path d="M0 0v6" stroke="#7d735f" stroke-width="1.5"/></pattern></defs>';
  const axisBreaks=breaks ? `<path d="${breaks}" stroke="#575042" stroke-width="1.5" fill="none"/>` : '';
  const notes=[...(lo>0 ? [t.axisNote(numberText(lo))] : []), ...gaps.map(g=>t.gapArea(t.noCaptures(g))), ...(t.fallNote ? [t.fallNote] : [])];
  $('chart').innerHTML=`<svg viewBox="0 0 ${width} ${bottom+36+(ends.length-1)*24}" role="img" aria-label="${esc(t.chartSummary(dateText(history[0].date),dateText(last.date),latest,gaps.join(', ')))}">${hatch}${grid}${svg}${axisBreaks}${below}${label}</svg><p class="tr-legend"><span>${esc(t.savedLegend)}</span><span>${esc(t.importedLegend)}</span></p><p class="tr-notes">${notes.map(x=>`<span>${esc(x)}</span>`).join('')}</p>`;
}
function drawTable(history) {
  const t = copy[language];
  $('chart-table').innerHTML = `<table class="tr-table"><thead><tr><th scope="col">${esc(t.thDate)}</th><th scope="col">${esc(t.thCount)}</th><th scope="col">${esc(t.thSource)}</th></tr></thead><tbody>${history.slice().reverse().map(h => `<tr><td>${esc(dateText(h.date))}</td><td>${numberText(h.count)}</td><td>${esc(h.imported ? t.importedSource : t.savedSource)}</td></tr>`).join('')}</tbody></table>`;
}
// `mixed`: the week file is from another build than the page's counts, so none of its numbers are shown.
function drawWeek(w, mixed) {
  const t = copy[language], n = numberText; $('feed-link').href = language === 'fi' ? 'feed-fi.xml' : 'feed.xml';
  if (!w) { $('week').hidden = true; return; }
  if (mixed) { $('week').hidden = false; $('week-window').textContent = t.mixedBuild; $('week-facts').innerHTML = ''; return; }
  const from = dateText(w.from); $('week').hidden = false;
  $('week-window').textContent = t.weekWindow(from, n(w.days));
  $('week-facts').innerHTML = [[t.weekNew, n(w.new), t.weekNewNote(from)], [t.weekLeft, n(w.left), typeof leftNote === 'function' ? leftNote(w, t.weekLeftNote(from)) : t.weekLeftNote(from)], [t.weekTotal, n(w.count_to), t.weekTotalNote(n(w.count_to), n(w.count_from), from)]].map(([label, value, note]) => `<div class="fact"><dt>${esc(label)}</dt><dd class="fact-num">${esc(value)}</dd><dd class="fact-note">${esc(note)}</dd></div>`).join('');
}
// One dated fact: how many current notices changed their end date in our captures (build.py end_date_changes).
function drawEndChanges(c) {
  const t = copy[language], n = numberText;
  if (!c) { $('end-changes-text').textContent = ''; $('end-changes-note').textContent = ''; return; }
  $('end-changes-text').textContent = t.endChangesText(n(c.changed), n(c.current), dateText(c.from), dateText(c.to));
  $('end-changes-note').textContent = t.endChangesNote(n(c.max_gap_days));
}
// Groups that newly have no interchangeable product, and the counts recorded each day with that day's register.
function drawCritical(h) {
  const t = copy[language], list = h.newly_critical || [], gaps = h.history.filter(x => x.gap_days > h.max_gap_days);
  const from = (gaps.length ? gaps[gaps.length - 1] : h.history[0]).date;
  $('new-crit-list').innerHTML = list.slice(0, 12).map(c => {
    const names = [...new Set((c.packages || []).map(p => p.name).filter(Boolean))].join(', ');
    return `<tr><td><a href="medicine.html?vnr=${esc(c.vnrs[0])}">${esc([c.medicine || names, strengthText(c)].filter(Boolean).join(' '))}</a></td><td>${esc(names)}</td><td>${esc(t.newCritItem(dateText(c.date), dateText(c.after)))}</td></tr>`;
  }).join('') || `<tr><td colspan="3">${esc(t.newCritNone)}</td></tr>`;
  $('new-crit-method').textContent = t.newCritMethod(numberText(list.length), dateText(from));
  const rec = h.triage_counts || [];
  const levels = rec.some(r => r.unknown) ? [...IMPACT_LEVELS, 'unknown'] : IMPACT_LEVELS;
  $('triage-record').innerHTML = rec.length ? `<p class="note">${esc(t.triageRecNote(dateText(rec[0].date)))}</p><h3>${esc(t.triageRecTitle)}</h3><div class="tr-scroll" tabindex="0"><table class="tr-table tr-record"><thead><tr><th scope="col">${esc(t.thDate)}</th>${levels.map(k => `<th scope="col">${esc(t['impact_' + k])}</th>`).join('')}</tr></thead><tbody>${rec.slice().reverse().map(r => `<tr><td>${esc(dateText(r.date))}</td>${levels.map(k => `<td>${numberText(impactCount(r, k))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : '';
}
function drawDates(d) {
  $('data-date').textContent = copy[language].dataDate(dateText(d.snapshot_date));
  renderCitation(d);
  if (!historyData) { if (historyFailed) { $('history-note').textContent = copy[language].historyError; $('end-changes-note').textContent = copy[language].historyError; } return; }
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
  drawWeek(weekData, !!weekData && !sameBuild(d, weekData)); bars('atc', atc, 30);
}
if (typeof document !== 'undefined' && document.documentElement.dataset && document.documentElement.dataset.page === 'trends') {
  start(renderData); wireCitation();
  loadSummary().then(d => { data = d; renderChrome(d); renderData(); requestAnimationFrame(() => {
    fetchJson('history.json').then(h => { historyData = h; renderData(); }).catch(() => { historyFailed = true; renderData(); });
    fetchJson('week.json').then(w => { weekData = w; renderData(); }).catch(() => {});
  }); }).catch(showLoadError);
  let resizeTimer; addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { if (historyData && $('chart').clientWidth !== chartWidth) renderData(); }, 200); });
  markReady();
}
