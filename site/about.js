// About: static text from the shared copy, plus the citation with the data date.
let data;
// Each label text begins with the label itself and a colon; the page sets that name apart on its own line.
function renderTerms() {
  document.querySelectorAll('.ab-terms li').forEach(li => {
    const text = li.textContent, at = text.indexOf(': ');
    if (at < 0) return;
    const name = document.createElement('strong'), rest = text.slice(at + 2);
    name.textContent = text.slice(0, at);
    li.replaceChildren(name, document.createTextNode(rest.charAt(0).toLocaleUpperCase(language) + rest.slice(1)));
  });
}
function render() { renderTerms(); if (data) renderCitation(data); }
start(render);
wireCitation();
loadSummary().then(d => { data = d; renderChrome(d); render(); }).catch(() => renderChrome({}));
markReady();
