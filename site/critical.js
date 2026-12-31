// EU critical medicines pages (the list, one page for each code, the methods page).
// Every text is in the page in English and Finnish and the style sheet shows the one that matches <html lang>; a language change needs no reload.
// This script swaps what a span cannot hold (option labels, placeholders, aria-labels, SVG titles, the document title and description) and,
// on the list page, adds the filter by text, match type and status, pages of rows and the row details. The tables are plain HTML.
const PAGE_SIZE = 12;
const EU_COPY = {
  en: {showing: (from, to, n, all) => `Showing ${from}–${to} of ${n}${n < all ? ` (${all} in all)` : ''}.`, none: 'No packages match.', range: (from, to, n) => `· showing ${from}–${to} of ${n}`, packs: n => n === 1 ? '1 package' : `${n} packages`, previous: 'Previous', next: 'Next', page: n => `Page ${n}`},
  fi: {showing: (from, to, n, all) => `Näytetään ${from}–${to} / ${n}${n < all ? ` (${all} yhteensä)` : ''}.`, none: 'Ei hakua vastaavia pakkauksia.', range: (from, to, n) => `· näytetään ${from}–${to} / ${n}`, packs: n => n === 1 ? '1 pakkaus' : `${n} pakkausta`, previous: 'Edellinen', next: 'Seuraava', page: n => `Sivu ${n}`},
};
const euText = () => EU_COPY[language === 'fi' ? 'fi' : 'en'];
function applyEuLanguage() {
  const l = language === 'fi' ? 'fi' : 'en', cap = l === 'fi' ? 'Fi' : 'En';
  document.querySelectorAll('[data-en][data-fi]').forEach(el => { el.textContent = el.dataset[l]; });
  document.querySelectorAll('[data-eu-attr]').forEach(el => el.dataset.euAttr.split(' ').forEach(name => { const value = el.getAttribute(`data-${l}-${name}`); if (value !== null) el.setAttribute(name, value); }));
  const head = document.querySelector('[data-title-en]');
  if (head && head.dataset) {
    document.title = head.dataset['title' + cap];
    const description = document.querySelector('meta[name="description"]');
    if (description) description.content = head.dataset['desc' + cap];
  }
}
let listReady = false, redrawList = () => {}, runFilter = () => {};
const input = $('eu-q');
if (input) {
  const shown = $('eu-shown'), pager = $('eu-pager'), heading = $('eu-table-title');
  const radios = name => [...document.querySelectorAll(`input[name="${name}"]`)];
  const chosen = name => (radios(name).find(r => r.checked) || {value: ''}).value;
  const rows = [...document.querySelectorAll('#eu-results tr.el-row')];
  const sections = [...document.querySelectorAll('#eu-results .el-section')];
  const bodies = [...document.querySelectorAll('#eu-results tbody')];
  const allowed = {match: radios('eu-type').map(o => o.value).filter(Boolean), status: radios('eu-status').map(o => o.value).filter(Boolean)};
  const start_ = listFromUrl(location.search, allowed);   // a reload or a shared link keeps the search, filters and page together
  const choose = (name, value) => radios(name).forEach(r => { r.checked = r.value === value; });
  input.value = start_.q; choose('eu-type', start_.match); choose('eu-status', start_.status);
  let matching = rows, page = start_.page;
  let reset = false;   // true once the visitor changes a filter: the next list starts at page 1
  const pageButton = (label, target, extra = {}) => {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = label; b.dataset.page = target;
    if (extra.current) b.setAttribute('aria-current', 'page');
    if (extra.aria) b.setAttribute('aria-label', extra.aria);
    if (extra.disabled) b.disabled = true;
    return b;
  };
  // replaceState keeps Back simple: one page of the list is one history entry, not a dozen.
  const syncUrl = () => {
    const search = listToUrl(location.search, {q: input.value, match: chosen('eu-type'), status: chosen('eu-status'), page});
    if (search !== location.search) history.replaceState(null, '', location.pathname + search + location.hash);
  };
  // A section says how many of its packages match and links to the other match types; the first heading of the page says the range.
  const renderSections = (visible, first, t) => {
    const count = type => matching.filter(tr => tr.dataset.type === type).length;
    const onPage = part => [...part.querySelectorAll('tr.el-row')].some(tr => visible.has(tr));
    bodies.forEach(body => { body.hidden = !onPage(body); });
    let ranged = false;
    sections.forEach(section => {
      section.hidden = !onPage(section);
      section.querySelector('.el-total').textContent = t.packs(count(section.dataset.type));
      section.querySelectorAll('.el-jump').forEach(link => { const n = count(link.dataset.type); link.hidden = !n; link.querySelector('.el-n').textContent = numberText(n); });
      section.querySelector('.el-range').textContent = !section.hidden && !ranged ? t.range(first + 1, first + visible.size, matching.length) : '';
      if (!section.hidden) ranged = true;
    });
  };
  const render = () => {
    const pages = pageCount(matching.length, PAGE_SIZE), t = euText();
    page = clampPage(page, pages);
    syncUrl();
    const first = (page - 1) * PAGE_SIZE, visible = new Set(matching.slice(first, first + PAGE_SIZE));
    rows.forEach(tr => { tr.hidden = !visible.has(tr); if (tr.nextElementSibling) tr.nextElementSibling.hidden = tr.hidden; });
    renderSections(visible, first, t);
    shown.textContent = matching.length ? t.showing(first + 1, first + visible.size, matching.length, rows.length) : t.none;
    shown.className = matching.length ? 'el-shown needs-js' : 'el-shown needs-js el-none';
    pager.replaceChildren();
    pager.hidden = pages < 2;
    if (pages < 2) return;
    const list = document.createElement('div'); list.className = 'eu-pages';
    pageNumbers(page, pages).forEach(n => {
      if (n === '…') { const gap = document.createElement('span'); gap.textContent = n; gap.setAttribute('aria-hidden', 'true'); list.append(gap); }
      else list.append(pageButton(String(n), n, {current: n === page, aria: t.page(n)}));
    });
    pager.append(pageButton(t.previous, page - 1, {disabled: page === 1}), list, pageButton(t.next, page + 1, {disabled: page === pages}));
  };
  const filter = () => {
    const q = fold(input.value.trim()), type = chosen('eu-type'), when = chosen('eu-status');
    matching = rows.filter(tr => (!type || tr.dataset.type === type) && (!when || tr.dataset.status === when) && (!q || fold(tr.dataset.text).includes(q) || searchMatches({substances: tr.dataset.text, substance_fi: tr.dataset.fi || ''}, input.value)));
    if (reset) page = 1;
    reset = true;
    render();
  };
  redrawList = render; runFilter = filter;
  if (matchMedia('(max-width:759px)').matches && $('eu-charts-fold')) $('eu-charts-fold').open = false;   // the chart starts closed on a phone
  input.addEventListener('input', filter);
  [...radios('eu-type'), ...radios('eu-status')].forEach(el => el.addEventListener('change', filter));
  if ($('eu-filter')) $('eu-filter').addEventListener('submit', e => e.preventDefault());
  const toggle = $('eu-more-filters');
  if (toggle) toggle.addEventListener('click', () => {
    const open = toggle.getAttribute('aria-expanded') !== 'true';
    toggle.setAttribute('aria-expanded', String(open));
    $('eu-choices').classList.toggle('open', open);
  });
  const goTo = element => { element.focus({preventScroll: true}); element.scrollIntoView({block: 'start'}); };
  pager.addEventListener('click', e => {
    const b = e.target.closest('button[data-page]');
    if (!b) return;
    page = +b.dataset.page; render();
    goTo(heading);   // the new page starts at the top of the list; focus follows, so the count is read out
  });
  document.addEventListener('click', e => {
    const open = e.target.closest('button.el-open');
    if (open) {
      const expanded = open.getAttribute('aria-expanded') !== 'true';
      open.setAttribute('aria-expanded', String(expanded));
      $(open.getAttribute('aria-controls')).classList.toggle('open', expanded);
      return;
    }
    const jump = e.target.closest('a.el-jump');
    if (jump) {   // the first page that holds a package of that match type
      e.preventDefault();
      const at = matching.findIndex(tr => tr.dataset.type === jump.dataset.type);
      if (at < 0) return;
      page = Math.floor(at / PAGE_SIZE) + 1; render();
      const section = sections.find(s => s.dataset.type === jump.dataset.type);
      section.setAttribute('tabindex', '-1'); goTo(section);
      return;
    }
    const number = e.target.closest('a.el-num');
    if (number) {
      e.preventDefault();
      $('eu-info').open = true;
      goTo($(number.getAttribute('href').slice(1)));
    }
  });
}
// A language change swaps the attributes and redraws the count line and the page buttons; the table is not rebuilt.
start(() => { applyEuLanguage(); if (listReady) redrawList(); });
loadSource().then(renderChrome).catch(() => renderChrome({}));
if (input) { runFilter(); listReady = true; }
markReady();
