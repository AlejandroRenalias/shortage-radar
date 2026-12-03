"""The public address of the site: the one place to change it.

site/i18n.js (the citation), site/sitemap.xml, site/robots.txt and README.md are not built from Python; tests/test_site_url.py
checks that they use the same address.
"""

# Cloudflare Pages serves the site at the root of this host. The GitHub Pages copy under /shortage-radar/ names this address too.
SITE_URL = 'https://shortage-radar.pages.dev/'

# The Atom feed ids were first published with the GitHub Pages address. An id is a name, not a link: it never changes, so that
# subscribers are not shown old entries again. The entry ids (tag: URIs in changes.py and critical.py) keep their names the same way.
FEED_ID_URL = 'https://alejandrorenalias.github.io/shortage-radar/'


def page_url(file):
    """The final address of a built page. Cloudflare Pages redirects `x.html` to `x`, so canonical addresses have no `.html`
    (GitHub Pages serves both forms)."""
    return SITE_URL + ('' if file == 'index.html' else file.removesuffix('.html'))
