"""The scripts of each kind of page, in the order in which the page loads them. Printed as JSON: [[script, ...], ...].

The pages of scripts/pages.py are rendered and their script tags read, so a new page is here by itself. The two other kinds of page are named
below; the build check compares them with the built pages (tests/test_checks_built.py).
Run from the folder of the site that is checked: `python .../page_programs.py ROOT`.
"""
import json
import re
import sys
from pathlib import Path

OTHER = {
    'critical.html': ('language.js', 'i18n.js', 'lib.js', 'critical.js'),  # scripts/critical_pages.py
    'laake/': ('i18n.js', 'lib.js', 'laake.js'),                           # scripts/pilot_pages.py
}


def scripts_of(html):
    """The site's own scripts in a page: the names of their files in site/, without the hash."""
    names = [src.split('?')[0].rsplit('/', 1)[-1] for src in re.findall(r'<script\b[^>]*\bsrc="([^"]+)"', html)]
    return tuple(re.sub(r'\.[0-9a-f]{10}\.js$', '.js', name) for name in names)


def programs(root):
    sys.path.insert(0, str(Path(root) / 'scripts'))
    import pages
    found = {scripts_of(html): None for html in pages.render_pages(0).values()}
    return list(found) + [scripts for scripts in OTHER.values() if scripts not in found]


if __name__ == '__main__':
    print(json.dumps(programs(Path(sys.argv[1]).resolve())))
