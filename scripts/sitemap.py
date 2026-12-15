"""site/sitemap.xml, from the list of medicine pages (scripts/pilot_list.py). The build writes it; the committed file is the same text for a
build in which no page is withheld (a test compares them).

No `lastmod`: no date in the build follows a real change of content. A page that is withheld (record conflicts, missing strength) has
`noindex` (scripts/pilot_pages.py) and no entry here; it is in the list and in the A to Ö index page, so its address stays. A page that
is listed or absent has an entry. The index page is in the sitemap.
"""
from pilot_list import INDEX_FILE, path
from site_url import page_url

# The pages of the site that are not medicine pages, in the order of the file.
SITE_PAGES = ('index.html', 'shortages.html', 'trends.html', 'critical.html', 'critical-methods.html', 'professionals.html', 'data.html', 'about.html')


def sitemap_urls(entries, withheld=()):
    return [page_url(f) for f in (*SITE_PAGES, INDEX_FILE)] + [page_url(path(m)) for m in entries if m['slug'] not in withheld]


def sitemap_xml(entries, withheld=()):
    lines = ''.join(f'  <url><loc>{url}</loc></url>\n' for url in sitemap_urls(entries, withheld))
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{lines}</urlset>\n'
