"""Index of packages that were on the list earlier and are not now, for the search on the shortage list.

`removed.json` is loaded only when a search finds nothing on the current list, so the first page stays light.
One row for each package that is not listed now: the notice its pages show (triage.one_per_vnr of the most recently seen ones,
site/lib.js lookup), with the captures that show it
(`last_seen`) and the stretches between captures that were not observed (`gaps`, scripts/gaps.py).
A row says only what the captures show; leaving the list does not show that supply returned.
"""
from medicine_pages import package_number, representative

FIELDS = ('NordicArticleNumber', 'name', 'strength', 'form', 'pack_label', 'substances', 'atc', 'Company', 'first_seen', 'last_seen', 'removed_on', 'removed_after_gap', 'removed_vs_end', 'gaps', 'medicine_page')
FIELDS += ('package_vnr', 'package_aliases')


def removed_index(events):
    """Rows for packages with no current notice, most recently seen first. A package is all the numbers the register join ties together."""
    packages = {}
    for e in events:
        packages.setdefault(package_number(e), []).append(e)
    latest = [representative(found) for found in packages.values() if all(e['removed_on'] for e in found)]
    rows = [{k: e[k] for k in FIELDS if e.get(k) not in (None, '', [])} for e in latest]
    return sorted(rows, key=lambda r: (r['last_seen'], r['NordicArticleNumber']), reverse=True)
