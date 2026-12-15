"""No search snippet of the EU critical medicines pages can quote a status, a count of notices, a date of a notice or a capture, or an old-data warning.

A page with no notices, no history and no source times is the reference: whatever a page quotes must be the same as that page, so every
word that depends on the data is inside data-nosnippet. The reference itself is then checked for status words and dates.
"""
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import critical as C
from critical_copy import COPY, day, plain
from critical_pages import FILE, IMPACT, code_file, render_critical
from test_critical import EU, SOURCES, event, fixture, matches_of
from test_search_visibility import Snippet, head_values

ATC = 'A02BC05'  # the fixture has a current notice and a notice that left the list for this code
# Words of a status, a notice, the archive or old data. The general texts of the pages that use them about no medicine are taken out first.
STATUS = re.compile(r'ongoing|starts? later|still listed|listed now|no longer listed|last (seen|notice)|first seen|no notice|notice was|in our archive|'
                    r'\bin archive|\bnone\b|out of date|old data|file modification|capture|'
                    r'käynnissä|alkaa myöhemmin|edelleen listalla|nyt listalla|viimeksi|viimeisin|ensimmäisen kerran|arkisto|tilannekuva|vanhentun|'
                    r'\d{1,2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4}|\d{1,2}\.\d{1,2}\.\d{4}|\d{4}-\d{2}-\d{2}', re.I)
HEAD_STATUS = re.compile(r'ongoing|starts? later|still listed|last seen|no notice|\d{1,2} \w{3} \d{4}|\d{4}-\d{2}-\d{2}', re.I)


def render(rows=(), history=None, snapshot='1999-01-02', sources=None):
    rows = list(rows)
    return render_critical({'eu': EU, 'rows': rows, 'counts': C.counts(rows), 'history': history or {}, 'archive_start': '1999-01-01',
                            'snapshot_date': snapshot, 'source_metadata': sources or {}})


def quoted(html):
    snippet = Snippet(html)
    assert snippet.marked <= {'div', 'span', 'section'}
    return ' '.join(' '.join(snippet.text).split())


def states():
    """{state: pages}: the code has a current notice, only an old one, none at all, or the sources of the page are old."""
    events, products, details = fixture()
    matches = matches_of(events, products, details)
    rows, history = C.current_rows(events, matches), C.history(events, matches, [])
    left = [e for e in events if e['removed_on']]
    old = {'shortages_last_modified': 'Mon, 05 Jan 2026 10:00:00 GMT', 'register_last_modified': 'Mon, 05 Jan 2026 10:00:00 GMT'}
    return {'listed': render(rows, history, '2026-11-23', SOURCES), 'not listed': render([], C.history(left, matches, []), '2026-11-23', SOURCES),
            'never listed': render(), 'stale source': render(rows, history, '2026-01-06', old)}


# state: words that the code page says, all of them inside data-nosnippet
SAID = {'listed': ('1 ongoing', 'file modification time Sun, 22 Nov 2026'), 'not listed': ('No notice matched in the latest capture', 'Last seen 12 Nov 2026'),
        'never listed': ('None in our archive', 'No shortage for this code is in our archive'), 'stale source': ('file modification time Mon, 05 Jan 2026',)}


@pytest.mark.parametrize('state', SAID)
def test_no_state_of_a_page_shows_in_its_snippet_or_head(state):
    pages, reference = states()[state], render()
    for name in (FILE['critical'], code_file(ATC)):
        assert quoted(pages[name]) == quoted(reference[name]), name
        assert head_values(pages[name]) == head_values(reference[name]), name
    hidden = ' '.join(' '.join(Snippet(pages[code_file(ATC)]).hidden).split())
    for words in SAID[state]:
        assert words in hidden, words


@pytest.mark.parametrize('name', [FILE['critical'], code_file(ATC)])
def test_the_script_texts_of_the_page_chrome_are_marked(name):
    """site/lib.js writes the old-data warning and the source times into the visitor's page, which a search engine also renders."""
    html = states()['stale source'][name]
    assert '<div class="stale" id="stale" data-nosnippet hidden>' in html
    assert '<div data-nosnippet><p id="source-times" class="foot-times"></p></div>' in html


def general_texts(code):
    """The texts that name a status word and say nothing about one medicine, and the two dates of the EU list row (not of a notice)."""
    texts = [COPY[k][i] for k in ('lead.list', 'safety.head', 'advice.short') for i in (0, 1)]
    texts += [re.sub('<[^>]+>', '', plain('source.short', i)) for i in (0, 1)]
    texts += [plain('explained', i, substitute=IMPACT['substitute'], no_alternative=IMPACT['no_alternative']) for i in (0, 1)]
    if code:
        texts += [*day(EU['rows'][code]['included']), *day(EU['meta']['published'])]
    return texts


def check_words(html, code, name):
    # The page's own content: the menu and the footer are the same words on every page, and the comparison with the reference covers them.
    main = html[html.index('<main'):html.index('</main>')]
    text = quoted(f'<body>{main}</body>')
    for general in general_texts(code):
        text = text.replace(general, '')
    found = STATUS.search(text)
    assert not found, (name, found.group(), text[max(found.start() - 80, 0):found.end() + 80])
    for value in head_values(html):
        assert not HEAD_STATUS.search(value), (name, value)


def test_the_reference_pages_quote_no_status_and_no_date():
    reference = render()
    check_words(reference[FILE['critical']], None, FILE['critical'])
    for code in EU['rows']:
        check_words(reference[code_file(code)], code, code)


def test_every_built_page_quotes_only_what_does_not_depend_on_the_data():
    if not (ROOT / 'site' / FILE['critical']).exists():
        if os.environ.get('REQUIRE_BUILD'):
            raise AssertionError('site/ must be built before this check runs')
        pytest.skip('the EU pages are not built')
    reference, seen = render(), {'listed': 0, 'not listed': 0, 'never listed': 0}
    names = {FILE['critical']: None} | {code_file(code): code for code in EU['rows']}
    assert {p.name for p in (ROOT / 'site').glob('critical*.html')} == set(names) | {FILE['methods']}
    for name, code in names.items():
        html = (ROOT / 'site' / name).read_text(encoding='utf-8')
        assert quoted(html) == quoted(reference[name]), name
        assert head_values(html) == head_values(reference[name]), name
        check_words(html, code, name)
        if code:
            seen['listed' if 'class="eu-cards"' in html else 'not listed' if 'class="eu-timeline"' in html else 'never listed'] += 1
    print(f'{len(names) - 1} code pages and the list page: {seen}')
    assert sum(seen.values()) == len(EU['rows'])
