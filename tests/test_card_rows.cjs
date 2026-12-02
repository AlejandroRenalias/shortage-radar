const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');

// A package card has five direct parts when it has a group link: status tab, main block, dates, impact line, group link (lib.js pkgCard).
// Cards share the rows of their list through subgrid, so each card must span at least that many rows; with four, the group link
// lands on the impact line and the two overlap (shortages.html, desktop).
const CARD_PARTS = 5;
const css = fs.readFileSync('site/style.css', 'utf8');

// The smallest row span that a rule with this selector sets in the stylesheet (each rule may repeat the selector).
function spanOf(selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const spans = [...css.matchAll(new RegExp(escaped + '\\{([^}]*)\\}', 'g'))]
    .map(m => m[1].match(/grid-row:span (\d+)/)).filter(Boolean).map(m => Number(m[1]));
  assert.ok(spans.length, selector + ' sets grid-row span in style.css');
  return Math.min(...spans);
}

test('a card with a group link has a row for each of its parts', () => {
  assert.ok(spanOf('.pkg-list>.pkg') >= CARD_PARTS);
  assert.ok(spanOf('.rail .pkg') >= CARD_PARTS);
});

test('the group link is the last part of the card markup', () => {
  const lib = fs.readFileSync('site/lib.js', 'utf8');
  const card = lib.slice(lib.indexOf('function pkgCard('), lib.indexOf('// ---- Timeline model'));
  const parts = ['pkg-tab', 'pkg-main', 'pkg-dates', 'impactBadge(e)', 'pkg-group'];
  let at = -1;
  for (const p of parts) {
    const next = card.indexOf(p, at + 1);
    assert.ok(next > at, p + ' follows the earlier parts');
    at = next;
  }
  assert.equal(parts.length, CARD_PARTS);
});
