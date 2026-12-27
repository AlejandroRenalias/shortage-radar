// The part of checks/searching.py that runs in the page: it types into the search field as a visitor does and reads what the page answers.
// It is evaluated in the page and leaves `searching`.
window.searching = (() => {
  const text = e => (e.innerText || '').replace(/\u00ad/g, '').replace(/[ \u00a0\u202f]+/g, ' ').trim();
  const frame = () => new Promise(done => setTimeout(done, 0));
  // Until nothing is on its way (`window.waiting`, kept by the script that runs before the page) and the answer has stayed the same twice.
  async function settled(box) {
    let last = null, same = 0;
    for (const from = Date.now(); same < 2 && Date.now() - from < 20000;) {
      await frame();
      const now = box.innerHTML;
      same = !window.waiting.size && now === last ? same + 1 : 0;
      last = now;
    }
    if (same < 2) throw Error('the answer does not come to rest');
  }
  async function type(field, box, what) {
    field.value = what;
    field.dispatchEvent(new Event('input', {bubbles: true}));
    field.dispatchEvent(new Event('change', {bubbles: true}));
    await settled(box);
  }
  const field = () => document.querySelector('main input[type=search], main input[type=text], main input:not([type])');
  const offers = box => [...box.querySelectorAll('button')].filter(b => b.checkVisibility() && b.closest('li, p, article') && !b.closest('.my-boxes') && b.dataset.ptQuery);
  const links = box => [...box.querySelectorAll('a[href]')].map(a => a.getAttribute('href'));
  // checks/agreeing.py, which asks fewer texts, gives the Finnish words: then these questions are asked too.
  const found = () => [...rendered.claims(), ...(window.finnishWords ? [...rendered.words(), ...rendered.labels()] : [])];
  const answer = box => ({text: text(box), links: links(box), offers: offers(box).map(b => b.dataset.ptQuery), claims: found()});

  // The home page: the answer to each text.
  async function home(texts, box = '#pt-results') {
    box = document.querySelector(box);
    const out = {};
    for (const what of texts) { await type(field(), box, what); out[what] = answer(box); }
    return out;
  }
  // The answer after a tap on each name that the page offers for the text.
  async function follow(what, box = '#pt-results') {
    box = document.querySelector(box);
    const out = {};
    await type(field(), box, what);
    for (let i = 0, n = offers(box).length; i < n; i++) {
      await type(field(), box, what);
      const button = offers(box)[i];
      if (!button) break;
      const name = button.dataset.ptQuery;
      button.click();
      await settled(box);
      out[name] = answer(box);
    }
    return out;
  }

  // The rows of the list, each with what a visitor reads in it. A medicine with several packages is one row.
  const words = e => { const out = [], walk = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); while (walk.nextNode()) out.push(walk.currentNode.data); return out.join(' ').replace(/\u00ad/g, '').replace(/\s+/g, ' ').trim(); };
  // A cell that says something else than its column ("Leaves the market" under "Estimated end") is left out: null.
  const cellsOf = row => [...row.cells].map((c, i) => {
    const label = c.querySelector('.cell-k'), head = row.closest('table').rows[0].cells[i];
    return label && head && words(label) !== words(head) ? null : words(c.querySelector('.cell-v') || c);
  });
  const rows = box => [...box.querySelectorAll('details, tr')].filter(r => !r.parentElement.closest('details') && r.querySelector('a[href]')).map(r => ({
    name: words(r.querySelector('h2, h3, a[href]')),
    text: words(r),
    cells: [...(r.matches('tr') ? [r] : r.querySelectorAll('tr'))].filter(x => x.querySelector('td')).map(cellsOf),
    spec: [...r.querySelectorAll('.row-spec span')].map(words),
    form: [...r.querySelectorAll('.row-form')].map(words)[0] || '',
    links: links(r),
  }));
  async function list(texts, all = false, box = '#list') {
    box = document.querySelector(box);
    const out = {}, more = document.querySelector('#more');
    for (const what of texts) {
      await type(field(), box, what);
      while (all && more && more.checkVisibility()) { more.click(); await settled(box); }
      out[what] = {rows: rows(box), text: text(box), claims: found()};
    }
    return out;
  }
  // The first rows in each order that the page offers, with the dates in their cells.
  async function orders(box = '#list') {
    box = document.querySelector(box);
    const select = document.querySelector('#sort'), more = document.querySelector('#more'), out = {};
    for (const {value} of [...select.options]) {
      select.value = value;
      select.dispatchEvent(new Event('change', {bubbles: true}));
      await settled(box);
      for (let i = 0; i < 4 && more && more.checkVisibility(); i++) { more.click(); await settled(box); }
      out[value] = rows(box);
    }
    return out;
  }
  // The first name that comes after one that belongs behind it, or -1. The strengths behind a name do not count.
  const inOrder = (names, lang) => {
    const bare = names.map(n => n.split(/ (?=\d)/)[0]);
    return bare.findIndex((n, i) => i && bare[i - 1].localeCompare(n, lang) > 0);
  };
  // What a page says of its package, for the comparison with the other pages.
  const page = () => ({text: text(document.querySelector('main')), found: [...found(), ...rendered.counts(), ...rendered.twins()]});
  return {home, follow, list, orders, inOrder, page};
})();
