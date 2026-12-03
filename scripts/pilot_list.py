"""The SEO pilot: five medicines, each with one static Finnish page (scripts/pilot_pages.py). A fixed list: the build never adds to it.

To remove the pilot, delete this file, pilot_pages.py, tests/test_pilot_pages.py, the pilot lines in pages.py and build.py, the five
sitemap.xml lines and `site/laake/` in .gitignore. A published address should stay, so remove an entry only with a decision about its URL.

`slug` is written here, not made from data, so an address never changes when the data changes. The rule it follows (a test checks it):
the trade name, NFKD with the accents dropped, lower case, every other run of characters than a-z and 0-9 as one "-", no "-" at the ends.
Two entries cannot share an address, because the same test checks that the slugs of this list are all different.
`name` and `atc` must both match the register for a notice to belong to the medicine. `substance` is the register's wording, used when
no notice is listed. `vnrs` are the packages listed when the pilot was made: if one of them is listed but does not match `name` and `atc`,
the page is withheld instead of saying that the medicine is not on the list.
"""

FOLDER = 'laake'

PILOT = (
    {'slug': 'estradot', 'name': 'Estradot', 'atc': 'G03CA03', 'substance': 'Estradiol hemihydrate', 'vnrs': ('072094', '374310', '507029', '522103')},
    {'slug': 'rybelsus', 'name': 'Rybelsus', 'atc': 'A10BJ06', 'substance': 'Semaglutide', 'vnrs': ('383205',)},
    {'slug': 'elvanse', 'name': 'Elvanse', 'atc': 'N06BA12', 'substance': 'Lisdexamfetamine dimesylate', 'vnrs': ('370333',)},
    {'slug': 'yasmin', 'name': 'Yasmin', 'atc': 'G03AA12', 'substance': 'Drospirenone, Ethinylestradiol', 'vnrs': ('022508', '022519')},
    {'slug': 'nasonex', 'name': 'Nasonex', 'atc': 'R01AD09', 'substance': 'Mometasone furoate monohydrate', 'vnrs': ('474643',)},
)


def path(entry):
    return f"{FOLDER}/{entry['slug']}.html"
