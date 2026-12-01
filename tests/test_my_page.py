"""My medicines: the page is part of the build, the home card comes after the Trends card, and nothing else in the generated pages differs."""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from pages import PAGES, render_pages

ROOT = Path(__file__).resolve().parents[1]
IMPACT = {'substitute': 5, 'no_alternative': 1, 'nogroup': 1, 'vet': 1}
ARGS = (749, IMPACT, None, 3, '2026-11-24')
CARD = re.compile(r'<li><a class="pt-go" href="my\.html">.*?</a></li>', re.S)


def test_my_page_is_registered_and_in_the_build():
    assert PAGES['my']['file'] == 'my.html' and PAGES['my']['nav'] is None
    out = render_pages(*ARGS)
    assert 'my.html' in out and 'data-page="my"' in out['my.html'] and '<script src="my.js" defer></script>' in out['my.html']
    assert (ROOT / 'site/my.js').exists()
    # build.py writes every page that render_pages returns, so nothing but the registration is needed there.
    build = (ROOT / 'scripts/build.py').read_text(encoding='utf-8')
    assert re.search(r'for name, html in render_pages\(.*\)\.items\(\):\s+\(ROOT / .site. / name\)\.write_text\(html', build)


def test_my_page_is_not_in_the_main_navigation_the_bottom_bar_the_footer_or_the_sitemap():
    out = render_pages(*ARGS)
    for name, html in out.items():
        nav = html[html.index('<nav class="nav"'):html.index('</nav>')]
        assert 'my.html' not in nav and nav.count('<a ') == 5, name
        if name not in ('index.html', 'my.html'):
            assert 'my.html' not in html, name
        assert 'my.html' not in html[html.index('<footer'):], name
    assert 'my.html' not in (ROOT / 'site/sitemap.xml').read_text(encoding='utf-8')


def test_the_home_card_is_the_fourth_shortcut_after_the_trends_card():
    html = render_pages(*ARGS)['index.html']
    paths = html[html.index('<nav class="pt-paths"'):html.index('</nav>', html.index('<nav class="pt-paths"'))]
    hrefs = re.findall(r'<a class="pt-go" href="([^"]+)"', paths)
    assert hrefs == ['shortages.html', 'critical.html', 'trends.html', 'my.html']
    card = CARD.search(paths).group(0)
    assert 'data-i18n="ptGoMy"' in card and 'data-i18n="ptGoMyText"' in card
    # The badge is empty and hidden in the page text: a number can only come from the visitor's own device, through the script.
    assert '<span class="pt-badge" id="pt-my-badge" hidden></span>' in card and card.count('id="pt-my-badge"') == 1
    assert not re.search(r'\d', re.sub(r'<[^>]+>', '', card))
    assert paths.index('href="trends.html"') < paths.index('href="my.html"')
    assert paths.rstrip().endswith(card + '</ul>')


def old_pages():
    """The page module of origin/main (when this checkout has it), loaded under another name."""
    try:
        source = subprocess.run(['git', 'show', 'origin/main:scripts/pages.py'], cwd=ROOT, capture_output=True, text=True, check=True, encoding='utf-8').stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    if 'my.html' in source:   # origin/main already has the feature: nothing to compare with
        return None
    spec = importlib.util.spec_from_loader('pages_main', loader=None)
    module = importlib.util.module_from_spec(spec)
    exec(compile(source, 'pages_main.py', 'exec'), module.__dict__)
    return module


def test_nothing_else_in_the_generated_pages_differs_from_main():
    old = old_pages()
    if old is None:
        pytest.skip('origin/main is not available in this checkout')
    new_out, old_out = render_pages(*ARGS), old.render_pages(*ARGS)
    assert sorted(new_out) == sorted(list(old_out) + ['my.html'])
    changed = [name for name in old_out if new_out[name] != old_out[name]]
    assert changed == ['index.html']
    # The only difference in the home page is the card.
    assert CARD.sub('', new_out['index.html']) == old_out['index.html']
    assert len(CARD.findall(new_out['index.html'])) == 1
