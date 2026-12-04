"""Save each release of Kela's Pharmaceutical Database (Lääketietokanta), because Kanta lists only the five newest ones.

For every listed version that is not saved yet, under data/kanta/:
- releases/<name>.zip   the original file, byte for byte, checked against the SHA-512 that Kanta publishes for it;
- extract/<version>.csv a few columns for each package with a VNR (see `rows`);
- manifest.json         one entry for each saved version: the validity dates read from the file, download time, hashes, source, size.

The newest release can be the one for the NEXT price period: use `valid_from` and `valid_to`, never "the latest".
A version is saved whole or not at all, a saved one is never changed, and one that fails does not stop the others; the run then
exits with an error. Nothing on the site reads these files. Interface description (SHA-512, `/files`, `/download/version`):
https://www.kanta.fi/documents/d/guest/laaketietokanta-rajapintakuvaus
Data: Kela, CC BY 4.0 (data/kanta/README.md).
"""
import csv
import hashlib
import io
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timezone

from archive import ROOT

BASE = 'https://www.kanta.fi/kantafi-rest/kantafi-laaketietokanta/'
FOLDER = ROOT / 'data/kanta'
NS = '{http://www.kanta.fi/skeemat/laaketietokanta/2022}'
# A release was 1.77 MB zipped and 32 MB unzipped in December 2026. A much larger one is not committed: a person looks first.
MAX_ZIP_BYTES = 4_000_000
MAX_XML_BYTES = 150_000_000
COLUMNS = ('vnr', 'substitution_group', 'substitution_code', 'retail_price_incl_vat_cents', 'reference_price_cents',
           'reimbursement_class', 'leaving_market')


def fetch(url, limit=MAX_ZIP_BYTES):
    """The body of `url`, at most `limit` + 1 bytes of it."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'shortage-radar/1.0'}), timeout=60) as response:
        return response.read(limit + 1)


def listed():
    """The (year, number) of each release that Kanta lists, oldest first."""
    found = set()
    for item in json.loads(fetch(BASE + 'files')):
        year, number = item['year'], item['ver']
        if type(year) is not int or type(number) is not int or not (2007 <= year <= 2099 and 1 <= number <= 999):
            raise ValueError(f'Unexpected version in the file list: {year!r}, {number!r}')
        found.add((year, number))
    if not found:
        raise ValueError('The file list is empty')
    return sorted(found)


def text(package, path):
    """The text at `path` as written in the file; '' when the element is not there."""
    return (package.findtext('/'.join(NS + part for part in path.split('/'))) or '').strip()


def rows(root):
    """One row for each package that has a VNR (TunnuksenTyyppi 1), by VNR. Values are the file's own; '' means not in the file.

    An empty substitution_code is "no code". It is never filled in, so that later code can tell it from a different pack-size class.
    A package can have several reimbursement classes: they are joined with ';'. Prices are in cents.
    """
    found = {}
    for package in root.findall(NS + 'Laakepakkaus'):
        if text(package, 'Yksilointitiedot/TunnuksenTyyppi') != '1':
            continue
        vnr = text(package, 'Yksilointitiedot/Yksilointitunnus')
        if not re.fullmatch(r'[0-9]{6}', vnr) or vnr in found:
            raise ValueError(f'Bad or repeated VNR: {vnr!r}')
        found[vnr] = (
            vnr,
            text(package, 'Laakevaihto/Substituutioryhma'),
            text(package, 'Laakevaihto/Substituutiokoodi'),
            text(package, 'Hintatiedot/VerollinenMyyntihinta'),
            text(package, 'Laakevaihto/Viitehinta'),
            ';'.join(item.get('koodi', '') for item in package.findall(NS + 'Korvausluokka')),
            text(package, 'MuutTiedot/Poistumassa'),
        )
    if not found:
        raise ValueError('No package with a VNR')
    # A renamed field would otherwise give a column that is empty everywhere, and nobody would notice.
    for index, column in enumerate(COLUMNS):
        if not any(row[index] for row in found.values()):
            raise ValueError(f'No package has a value for {column}: the file layout may have changed')
    return [found[vnr] for vnr in sorted(found)]


def read_release(data, version):
    """Check the zip and return (valid_from, valid_to, rows)."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [info for info in archive.infolist() if info.filename.lower().endswith('.xml')]
        if len(members) != 1:
            raise ValueError(f'Expected one XML file in the zip, found {len(members)}')
        if members[0].file_size > MAX_XML_BYTES:
            raise ValueError(f'The XML file is unexpectedly large: {members[0].file_size} bytes')
        root = ET.fromstring(archive.read(members[0]))
    if root.tag != NS + 'Laaketietokanta':
        raise ValueError(f'Unexpected root element: {root.tag}')
    if text(root, 'Versionumero') != version:
        raise ValueError(f'The file says version {text(root, "Versionumero")!r}, not {version}')
    start, end = text(root, 'Voimassaoloaika/Alkupvm'), text(root, 'Voimassaoloaika/Loppupvm')
    if date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError(f'The validity period ends before it starts: {start} to {end}')
    return start, end, rows(root)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name('.tmp-' + path.name)
    try:
        temporary.write_bytes(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def manifest(folder):
    """The saved entries by version. A damaged manifest raises: it is never silently replaced."""
    path = folder / 'manifest.json'
    if not path.exists():
        return {}
    return {entry['version']: entry for entry in json.loads(path.read_text(encoding='utf-8'))}


def save(year, number, folder, entries):
    """Download, check and store one release, then add it to the manifest."""
    version = f'{year}.{number:03d}'
    query = f'?year={year}&ver={number}'
    source = BASE + 'download/version' + query
    published = fetch(BASE + 'download/version-hash' + query).decode('ascii').split()
    if not published or not re.fullmatch(r'[0-9a-fA-F]{128}', published[0]):
        raise ValueError('The published hash is not a SHA-512 value')
    data = fetch(source)
    if len(data) > MAX_ZIP_BYTES:
        raise ValueError(f'The file is larger than {MAX_ZIP_BYTES} bytes and is not saved: check it and the limit by hand')
    sha512 = hashlib.sha512(data).hexdigest()
    if sha512 != published[0].lower():
        raise ValueError('The file does not match the published SHA-512')
    start, end, found = read_release(data, version)
    table = io.StringIO()
    writer = csv.writer(table, lineterminator='\n')
    writer.writerow(COLUMNS)
    writer.writerows(found)
    name = f'releases/laaketietokanta2022-export-{version}.zip'
    extract = f'extract/{version}.csv'
    write(folder / name, data)
    write(folder / extract, table.getvalue().encode('utf-8'))
    entries[version] = {
        'version': version, 'valid_from': start, 'valid_to': end,
        'downloaded_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'source_url': source, 'size_bytes': len(data),
        'sha256': hashlib.sha256(data).hexdigest(), 'sha512': sha512,
        'file': name, 'extract': extract, 'packages': len(found),
    }
    # Written last: a version that is not in the manifest is not saved, and the next run does it again.
    write(folder / 'manifest.json', (json.dumps([entries[key] for key in sorted(entries)], indent=1) + '\n').encode('utf-8'))
    return entries[version]


def main(folder=FOLDER):
    entries = manifest(folder)
    failures = []
    for year, number in listed():
        version = f'{year}.{number:03d}'
        entry = entries.get(version)
        if entry and (folder / entry['file']).is_file() and (folder / entry['extract']).is_file():
            continue
        try:
            entry = save(year, number, folder, entries)
        except Exception as error:  # one bad release must not keep the others from being saved
            print(f'::error::Kanta release {version} was not saved: {error}')
            failures.append(version)
            continue
        print(f"Saved Kanta {version}: valid {entry['valid_from']} to {entry['valid_to']}, {entry['size_bytes']} bytes, {entry['packages']} packages")
    if failures:
        raise SystemExit(f"Kanta releases not saved: {', '.join(failures)}")


if __name__ == '__main__':
    main()
