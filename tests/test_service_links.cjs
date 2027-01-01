// Links by VNR to Apteekki.fi and Farmasto: how the addresses are built, and where they stand on the medicine and group pages.
// Nothing here requests anything from either service. The last test reads the built data and is skipped when it is not there;
// the pages-build job of .github/workflows/test.yml builds it and runs this file.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync('site/' + name, 'utf8');

function env(script, lang) {
  const elements = {};
  const get = id => elements[id] ||= {textContent: '', innerHTML: '', hidden: true, dataset: {}, addEventListener() {}, setAttribute() {}};
  const document = {getElementById: get, documentElement: {dataset: {}, classList: {remove() {}}}, querySelector: () => null, querySelectorAll: () => []};
  const ctx = vm.createContext({Intl, Date, URLSearchParams, matchMedia: () => ({matches: false}), document, navigator: {language: 'en'}, localStorage: {getItem: () => null, setItem() {}}, fetch: () => new Promise(() => {}), location: {search: ''}});
  vm.runInContext(['i18n.js', 'lib.js', script].map(read).join('\n') + `\nlanguage='${lang}';`, ctx);
  return [ctx, get];
}
const run = (ctx, code) => vm.runInContext(code, ctx);
const text = html => html.replace(/<[^>]+>/g, ' ').replace(/ /g, ' ').replace(/\s+/g, ' ');
const anchors = (html, host) => (html.match(/<a [^>]*>/g) || []).filter(a => a.includes(`href="https://www.${host}/`));
const hrefs = (html, host) => anchors(html, host).map(a => a.match(/href="([^"]*)"/)[1]);

const TEXTS = {
  en: {opens: 'Opens another service in a new tab.', stock: 'Check pharmacy stock', info: 'Official medicine information (Farmasto)',
    infoNote: 'If the search shows nothing, include packages that are no longer on the market (Farmasto’s “Ei kaupan” filter).',
    note: 'Apteekki.fi uses information from participating pharmacies. Stock information may be delayed.', column: 'Check stock'},
  fi: {opens: 'Avaa toisen palvelun uuteen välilehteen.', stock: 'Tarkista lääkkeen saatavuus apteekeissa', info: 'Viralliset lääketiedot (Farmasto)',
    infoNote: 'Jos haku ei näytä tuloksia, ota mukaan myös pakkaukset, jotka eivät enää ole kaupan (Farmaston ”Ei kaupan” -suodatin).',
    note: 'Apteekki.fi käyttää osallistuvien apteekkien tietoja. Saatavuustiedot voivat päivittyä viiveellä.', column: 'Tarkista saatavuus'}
};
// The page's own two outside links: the stock button under the advice and the information link under the key facts.
const own = html => [html.match(/<a class="btn stock-btn"[\s\S]*?<\/a>/)[0], html.match(/<a class="ext-link"[\s\S]*?<\/a>/)[0]];

test('the addresses use six digits with leading zeros, and there is none without a VNR', () => {
  const [ctx] = env('medicine.js', 'en');
  assert.equal(run(ctx, "apteekkiUrl('384561')"), 'https://www.apteekki.fi/laakehaku.html?ehto=384561');
  assert.equal(run(ctx, "farmastoUrl('384561')"), 'https://www.farmasto.fi/search?q=384561');
  assert.equal(run(ctx, "apteekkiUrl('008641')"), 'https://www.apteekki.fi/laakehaku.html?ehto=008641');
  assert.equal(run(ctx, "apteekkiUrl('8641')"), 'https://www.apteekki.fi/laakehaku.html?ehto=008641');
  assert.equal(run(ctx, 'farmastoUrl(8641)'), 'https://www.farmasto.fi/search?q=008641');
  assert.equal(run(ctx, "farmastoUrl(' 8641 ')"), 'https://www.farmasto.fi/search?q=008641');
  for (const none of ["''", 'undefined', 'null', "'  '", "'000000'", '0', "'1234567'", "'12a456'", "'-12345'", "'12 456'", "'123456&x=1'"]) {
    for (const f of ['apteekkiUrl', 'farmastoUrl']) assert.equal(run(ctx, `${f}(${none})`), '', `${f}(${none})`);
    assert.doesNotMatch(run(ctx, `primaryAction(${none}, false)`), /<a |<button|Apteekki/, `primaryAction ${none}`);
    assert.doesNotMatch(run(ctx, `actionsMarkup(${none})`), /farmasto/, `actionsMarkup ${none}`);
    assert.equal(run(ctx, `stockLink({vnr: ${none}, name: 'X'})`), '', `stockLink ${none}`);
  }
});

// Counted from the Helsinki calendar day, as the page counts (todayUTC in site/lib.js): the UTC day differs for two or three hours each night.
const day = n => new Date(Date.parse(new Intl.DateTimeFormat('en-CA', {timeZone: 'Europe/Helsinki'}).format(new Date())) + n * 86400000).toISOString().slice(0, 10);
const EVENT = {NordicArticleNumber: '011111', name: 'Testol', strength: '5 mg', form: 'tabletti', atc: 'N02', Company: 'Firma Oy', substitution_group: '0042', impact: 'substitute',
  Valid: 'K', UnavailableFrom: day(-10), EndingDate: day(30), first_seen: '2026-01-02', last_seen: '2026-11-30', removed_on: null, spans: [], gaps: []};
const item = (vnr, extra = {}) => ({vnr, name: 'Other', strength: '5 mg', pack_label: {en: '30 tablets', fi: '30 tablettia'}, company: 'Firma Oy', ...extra});
const GROUPS = {'0042': {available: [item('022222'), item('3333'), item('')], short: [item('044444', {listed: true})]}};

function medicinePage(lang, event, groups) {
  const [ctx, get] = env('medicine.js', lang);
  ctx.event = event; ctx.groups = groups;
  run(ctx, "vnr=event.NordicArticleNumber; shard={events:[event], groups, snapshot_date:'2026-11-30', generated_at:'x', source_metadata:{}}; render()");
  return get('medicine').innerHTML;
}

test('the medicine page has the stock button and the information link, each saying that it opens another service', () => {
  for (const lang of ['en', 'fi']) {
    for (const event of [EVENT, {...EVENT, removed_on: '2026-12-01'}]) {
      const html = medicinePage(lang, event, GROUPS), t = TEXTS[lang];
      const [stock, info] = own(html);
      assert.deepEqual(hrefs(stock, 'apteekki.fi'), ['https://www.apteekki.fi/laakehaku.html?ehto=011111']);
      assert.deepEqual(hrefs(info, 'farmasto.fi'), ['https://www.farmasto.fi/search?q=011111']);
      for (const a of [stock, info]) {
        assert.match(a, /target="_blank" rel="noopener"/);
        assert.ok(text(a).includes(t.opens), `${lang}: ${a}`);
      }
      assert.ok(text(stock).includes(t.stock) && text(info).includes(t.info), lang);
      // No mark on the button; the text link has the external mark.
      assert.doesNotMatch(stock, /<svg|→/);
      assert.match(info, /<svg/);
      assert.equal(text(html).split(t.note).length - 1, 1, 'the stock note, once');
      assert.ok(html.indexOf('class="btn stock-btn"') < html.indexOf('class="stock-note"'), 'the note is under the button');
      // The Farmasto filter is explained only when the register does not mark the package as on the market.
      assert.ok(text(html).includes(t.infoNote), `${lang}: no market mark`);
      assert.ok(html.indexOf('class="hero-date"') > 0 && html.indexOf('class="hero-date"') < html.indexOf('class="btn stock-btn"'));
      if (!event.removed_on) assert.ok(html.indexOf('class="btn stock-btn"') < html.indexOf('impact-panel'));
    }
    const [ctx] = env('medicine.js', lang);
    assert.ok(!text(run(ctx, "actionsMarkup('011111', 'yes')")).includes(TEXTS[lang].infoNote));
    // The page of all packages with the substance is linked only when the package's file names its code.
    assert.equal(run(ctx, "substanceLink('011111', undefined)"), '');
    assert.match(run(ctx, "substanceLink('011111', 'N02BE01')"), lang === 'en' ? /<a href="substance\.html\?atc=N02BE01&vnr=011111">All packages of this medicine<\/a>/ : /<a href="substance\.html\?atc=N02BE01&vnr=011111">Lääkkeen kaikki pakkaukset<\/a>/);
  }
});

test('each interchangeable package has its own Apteekki.fi link; one without a VNR, and the listed or flagged ones, have none', () => {
  for (const lang of ['en', 'fi']) {
    const html = medicinePage(lang, EVENT, GROUPS);
    const panel = html.match(/<section class="panel impact-panel"[\s\S]*?<\/section>/)[0];
    assert.deepEqual(hrefs(panel, 'apteekki.fi'), ['https://www.apteekki.fi/laakehaku.html?ehto=022222', 'https://www.apteekki.fi/laakehaku.html?ehto=003333']);
    for (const a of anchors(panel, 'apteekki.fi')) {
      assert.match(a, /class="stock-link"/);
      assert.match(a, /target="_blank" rel="noopener"/);
    }
    assert.match(anchors(panel, 'apteekki.fi')[1], /aria-label="[^"]*VNR 003333[^"]*"/);
    // The column heading names the service; the visible link text is the action.
    assert.deepEqual([...panel.matchAll(/<a class="stock-link"[^>]*>([\s\S]*?)<\/a>/g)].map(m => text(m[1]).trim()), [TEXTS[lang].column, TEXTS[lang].column]);
    assert.equal(anchors(panel, 'farmasto.fi').length, 0);
  }
});

test('on the group page each package that is not on the list has its Apteekki.fi link, and a listed row stays one link to its page', () => {
  const [ctx, get] = env('group.js', 'fi');
  const row = (vnr, listed) => ({vnr, name: 'Testol', strength: '5 mg', pack_label: {en: '30 tablets', fi: '30 tablettia'}, company: 'Firma Oy', listed, alt: !listed, link: listed ? vnr : ''});
  ctx.group = {heading: {substance: 'Testol', strength: '5 mg', form: 'tabletti'}, counts: {listed: 1, alternatives: 2, companies: 1}, alt_companies: ['Firma Oy'], packages: [row('011111', true), row('022222', false), row('', false)]};
  run(ctx, "code='0042'; ready=true; shard={v:1, groups:{'0042':group}, snapshot_date:'2026-11-30', source_metadata:{}}; render()");
  const html = get('group').innerHTML, rows = html.split('<li class="grp-row').slice(1);
  assert.equal(rows.length, 3);
  assert.equal(anchors(rows[0], 'apteekki.fi').length, 0);
  assert.equal((rows[0].match(/<a /g) || []).length, 1);
  assert.deepEqual(hrefs(rows[1], 'apteekki.fi'), ['https://www.apteekki.fi/laakehaku.html?ehto=022222']);
  assert.match(anchors(rows[1], 'apteekki.fi')[0], /target="_blank" rel="noopener"/);
  assert.equal((rows[2].match(/<a /g) || []).length, 0);
});

// The links say nothing about stock: whatever the notice, the cards read the same. Only the fixed texts name stock, and none says a package is or is not there.
test('the cards do not change with the shortage status, and no new text states a stock status', () => {
  for (const lang of ['en', 'fi']) {
    const blocks = [EVENT, {...EVENT, Valid: 'E', UnavailableFrom: day(5)}, {...EVENT, removed_on: '2026-12-01'}, {...EVENT, impact: 'no_alternative'}]
      .map(e => own(medicinePage(lang, e, GROUPS)).join(''));
    assert.equal(new Set(blocks).size, 1);
    const [ctx] = env('medicine.js', lang);
    const t = run(ctx, 'copy[language]');
    const fixed = ['linkStockButton', 'linkStockNote', 'mdFarmasto', 'newTab', 'checkStock'].map(k => t[k]).concat(t.linkStockSmallLabel('X'), t.checkStockLabel('X')).join(' ');
    assert.doesNotMatch(fixed, /\b(un)?available\b|in stock|out of stock|varastossa|saatavilla|saatavissa|loppu/i);
  }
});

const built = fs.existsSync('site/p') && fs.existsSync('site/g');
test('every package of the built data gets both links, and every listed alternative its Apteekki.fi link', {skip: !built && 'site/p and site/g are not built'}, () => {
  const [ctx, get] = env('medicine.js', 'fi');
  let pages = 0, alternatives = 0;
  for (const file of fs.readdirSync('site/p')) {
    const shard = JSON.parse(read('p/' + file));
    ctx.data = shard;
    for (const v of new Set(shard.events.map(e => e.NordicArticleNumber))) {
      run(ctx, `vnr='${v}'; shard=data; render()`);
      const html = get('medicine').innerHTML;
      assert.match(v, /^\d{6}$/);
      const [stock, info] = own(html);
      const found = run(ctx, 'lookup(vnr, shard)'), e = found.events[0];
      const actionVnr = e.package_vnr || e.NordicArticleNumber;
      assert.deepEqual(hrefs(stock, 'apteekki.fi').concat(hrefs(info, 'farmasto.fi')), [`https://www.apteekki.fi/laakehaku.html?ehto=${actionVnr}`, `https://www.farmasto.fi/search?q=${actionVnr}`], v);
      const small = (html.match(/<a class="stock-link"[^>]*>/g) || []).map(a => a.match(/ehto=(\d{6})"/)[1]);
      const group = found.state !== 'left' && run(ctx, 'impactOf')(e) === 'substitute' && (shard.groups || {})[e.substitution_group];
      // The table is split by pack size, so the rows are compared as a set; a VNR that the register writes twice is one row.
      // A package whose register records disagree (`unconfirmed`) is not listed as an alternative.
      const classes = (shard.pack_sizes || {})[v] || {};
      const want = group ? [...new Set(group.available.filter(p => p.vnr !== e.NordicArticleNumber && p.vnr !== e.current_vnr && classes[p.vnr] !== 'unconfirmed').map(p => p.vnr))] : [];
      assert.deepEqual(small.slice().sort(), want.sort(), v);
      pages++; alternatives += small.length;
    }
  }
  assert.ok(pages > 500 && alternatives > 500, `${pages} pages, ${alternatives} alternative links`);
  const [group, root] = env('group.js', 'fi');
  let rows = 0;
  for (const file of fs.readdirSync('site/g')) {
    const data = JSON.parse(read('g/' + file));
    group.data = data;
    for (const [code, entry] of Object.entries(data.groups)) {
      if (entry.withheld) continue;
      run(group, `code='${code}'; ready=true; shard=data; render()`);
      const got = hrefs(root('group').innerHTML, 'apteekki.fi');
      assert.deepEqual(got, entry.packages.filter(p => p.alt).map(p => `https://www.apteekki.fi/laakehaku.html?ehto=${p.vnr}`), code);
      rows += got.length;
    }
  }
  assert.ok(rows > 500, `${rows} group rows`);
});
