// Written into every page (scripts/pages.py, repair_script), before the style sheet: a file of its own could be missing too.
// For some seconds after a release Cloudflare Pages can send a new page before its new files, which then give 404. Each missing file is asked for again a few times;
// the page is never loaded again, so it cannot loop and typed text stays. The query makes each try a new address, because a browser can keep a 404; both hosts ignore it.
// A build writes this file without its comment lines, so a comment has a line of its own.
(() => {
  const root = document.documentElement, id = name => document.getElementById(name), WAITS = [300, 700, 1000, 2000, 4000], LIMIT = 12000;
  const ours = new WeakSet(), typed = new Map(), aside = document.implementation.createHTMLDocument('');
  let open = 0, limit, note, failed = false, without = false;
  // Without language.js the page has its English text and no choice yet: the rule of language.js, for the message alone.
  const finnish = () => {
    if (root.lang === 'fi' || root.classList.contains('js')) return root.lang === 'fi';
    let saved;
    try { saved = localStorage.getItem('language'); } catch (_) {}
    return (['en', 'fi'].includes(saved) ? saved : [...(navigator.languages || [navigator.language])].map(l => String(l).toLowerCase().split('-')[0]).find(l => l === 'fi' || l === 'en')) === 'fi';
  };
  const write = () => {
    note.lang = finnish() ? 'fi' : 'en';
    // Only a failure interrupts a screen reader.
    note.setAttribute('role', failed ? 'alert' : 'status');
    if (!failed) {
      note.textContent = finnish() ? 'Sivu latautuu vielä. Osa siitä toimii vasta, kun sivu on valmis.' : 'This page is still loading. Some parts work only when it is ready.';
      return;
    }
    note.textContent = finnish() ? 'Sivu ei latautunut kokonaan. Osa siitä, esimerkiksi haku, ei ehkä toimi. Lataa sivu uudelleen hetken kuluttua.'
      : 'This page did not load completely. Some parts, such as the search, may not work. Load the page again in a moment.';
    // The link to the source, as in the load error that this message stands for.
    const source = document.querySelector('#load-error a');
    if (source) note.append(' ', source.cloneNode(true));
  };
  // This message says what "Loading" and the load error of the page say, so only one of them shows while the page is not ready.
  const cover = () => { for (const name of ['loading', 'load-error']) if (id(name)) id(name).style.display = note && !root.dataset.appReady ? 'none' : ''; };
  const tell = () => {
    if (!open) return;
    if (note) { write(); return; }
    // The page is read to its end first. Its scripts can still be on their way then.
    if (document.readyState === 'loading') { document.addEventListener('readystatechange', tell, {once: true}); return; }
    note = document.createElement('p');
    note.id = 'repair-note';
    note.className = 'state';
    write();
    const form = id('pt-form'), wrap = document.createElement('div');
    wrap.className = form ? '' : 'wrap';
    wrap.append(note);
    if (form) form.after(wrap); else id('main').prepend(wrap);
    cover();
    root.classList.remove('i18n-pending');
    // When only the script of the page is missing, lib.js is there and gives the page the language of the message.
    if (typeof applyStatic === 'function') applyStatic();
  };
  const fail = () => { failed = true; tell(); };
  // A script can also be on its way for a long time without an error. The fields can be used before it runs, so the page says why nothing is answered.
  let slow = false;
  const wait = setTimeout(() => { slow = true; open += 1; tell(); }, LIMIT);
  // The scripts of the page have run when this comes, or an error has started the repair. Then the text that was typed before they ran is answered.
  document.addEventListener('DOMContentLoaded', () => {
    clearTimeout(wait);
    if (slow) end();
    cover();
    if (root.dataset.appReady && !('repair' in root.dataset)) restore();
  });
  const begin = () => { open += 1; limit = limit || setTimeout(fail, LIMIT); };
  const end = () => {
    open -= 1;
    if (open) return;
    clearTimeout(limit);
    limit = 0;
    if (note) note.parentNode.remove();
    note = null;
    failed = false;
    cover();
  };
  // A host or a hotel network can send a web page with status 200 in place of a script, and that gives no error of the file. language.js marks the page as its first act, so without the mark it did not run.
  const isLanguage = address => /\/assets\/language\.[^/?]*js$/.test(address), languageRan = () => root.classList.contains('js');
  // Asks for one file: at its own address, or for the try with that number.
  const load = (tag, address, number, done, lost = fail) => setTimeout(() => {
    const el = document.createElement(tag);
    ours.add(el);
    if (tag === 'link') el.rel = 'stylesheet';
    el[tag === 'link' ? 'href' : 'src'] = number ? `${address}?try=${number}` : address;
    el.onload = () => { if (isLanguage(address) && !languageRan()) el.onerror(); else done(); };
    el.onerror = () => { el.remove(); if (number < WAITS.length && !without) load(tag, address, number + 1, done, lost); else lost(); };
    root.append(el);
  }, number ? WAITS[number - 1] : 0);
  // The scripts after a missing one need it, and a script cannot run twice. A script that is moved to another document before its turn does not run there, so they wait and then run in order.
  const hold = first => {
    const all = [...document.querySelectorAll('script[src]')].filter(isOwn), rest = all.slice(all.indexOf(first)), addresses = rest.map(s => s.src);
    rest.slice(1).forEach(s => aside.adoptNode(s));
    const loading = id('loading');
    if (loading) { loading.hidden = false; loading.textContent = finnish() ? 'Ladataan…' : 'Loading…'; }
    // The other scripts do without language.js. When it never comes they are asked for once and run all the same, and then the message comes.
    const step = i => {
      if (i < addresses.length) { load('script', addresses[i], i ? 0 : 1, () => step(i + 1), isLanguage(addresses[i]) ? () => { without = true; step(i + 1); } : fail); return; }
      if (!root.dataset.appReady) { fail(); return; }
      delete root.dataset.repair;
      restore();
      if (without) fail(); else end();
    };
    step(0);
  };
  // A page script fills its fields from the address, so what was typed before it ran is put back and announced as typed.
  const restore = () => typed.forEach((was, el) => {
    if (!el.isConnected) return;
    Object.assign(el, was);
    for (const type of ['input', 'change']) el.dispatchEvent(new Event(type, {bubbles: true}));
  });
  const isOwn = el => !ours.has(el) && /\/assets\/[^/?]+\.(js|css)$/.test(el.src || el.href || '');
  document.addEventListener('input', e => {
    if (root.dataset.appReady) return;
    const el = e.target;
    // The last choice goes last: a radio button that is put back takes the choice from the others.
    typed.delete(el);
    typed.set(el, el.type === 'checkbox' || el.type === 'radio' ? {checked: el.checked} : {value: el.value});
  }, true);
  // The language buttons work when only the style sheet is missing.
  document.addEventListener('click', () => setTimeout(() => note && write()));
  // Errors of files do not bubble; only the files of this site count, not a script that the content policy blocks.
  window.addEventListener('error', e => {
    const el = e.target;
    if (!el || !/^(SCRIPT|LINK)$/.test(el.nodeName) || !isOwn(el)) return;
    if (el.nodeName === 'LINK') { if (el.rel === 'stylesheet') { begin(); load('link', el.href, 1, end); } return; }
    if ('repair' in root.dataset) return;
    root.dataset.repair = '';
    begin();
    // language.js fails while the page is read: the scripts after it are there, and have not run, when the reading ends.
    if (document.readyState === 'loading') document.addEventListener('readystatechange', () => hold(el), {once: true}); else hold(el);
  }, true);
  // The same moment for a language.js that came as something else.
  document.addEventListener('readystatechange', () => {
    const el = [...document.querySelectorAll('script[src]')].find(x => isOwn(x) && isLanguage(x.src));
    if (!el || languageRan() || 'repair' in root.dataset) return;
    root.dataset.repair = '';
    begin();
    hold(el);
  }, {once: true});
})();
