// Pages with no script of their own (the 404 page) only need the shared set-up.
start();
// The 404 page can stand at any address, where source.json is not beside it, and it shows no data: nothing is missing there.
loadSource().then(renderChrome).catch(() => { if (document.documentElement.dataset.page !== '404') renderChrome({}); });
markReady();
