// The old-data warning of the static medicine pages (laake/<slug>.html, scripts/pilot_pages.py), judged again on the visitor's day.
// The pages are Finnish only, so there is no language.js and no start(): the language is set here and nothing else on the page is translated.
// The page carries the source dates of its own build in #stale, so an old copy of a page is judged by its own data. The rule and the words
// are those of every page (renderChrome in lib.js). Without this script, or when it fails, the warning written by the build stays.
language = 'fi';
staleRegisterKey = 'staleRegisterName';
try { const own = $('stale').dataset.source; if (own) renderChrome(JSON.parse(own)); } catch (_) {}
markReady();
if (typeof wireMenu === 'function') wireMenu();
