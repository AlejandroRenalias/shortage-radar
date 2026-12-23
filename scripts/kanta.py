"""Save each release of Kela's Pharmaceutical Database (Lääketietokanta), because Kanta lists only the five newest ones.

For every listed version that is not saved yet, under data/kanta/:
- releases/<name>.zip   the original file, byte for byte, checked against the SHA-512 that Kanta publishes for it;
- extract/<version>.csv a few columns for each package with a VNR (see `rows`), only when the file passed the content checks;
- manifest.json         one entry for each saved version: status, the validity dates read from the file, download time, hashes, source, size.

The newest release can be the one for the NEXT price period: use `valid_from` and `valid_to`, never "the latest".
A file that matches the published hash and is under the size limit is always saved, because it may not be available later. If it
then fails a content check, its status is `validation_failed`, with the reason, and it has no extract. Each run checks such saved
files again, also when Kanta no longer lists them, and exits with an error until all pass. A file with a wrong hash or over the
limit is not saved. One version that fails does not stop the others. scripts/pack_size.py reads the saved originals for the pack-size fields.
Interface description (SHA-512, `/files`, `/download/version`):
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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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


# The fields that the research page reads to tell "the same medicine" apart (scripts/research.py). A field that is filled for fewer packages
# than this share is not used at all: a renamed or emptied field must not look like a difference between packages.
MIN_FILLED = 0.9
MEDICINE_FIELDS = ('substances', 'substance_fi', 'strength', 'form', 'human', 'atc')
# A full ATC code of a substance ("N05AH04", veterinary "QN05AH04") and the shorter group codes that some packages have.
FULL_ATC = re.compile(r'Q?[A-Z][0-9]{2}[A-Z]{2}[0-9]{2}')
ANY_ATC = re.compile(r'Q?[A-Z](?:[0-9]{2}(?:[A-Z](?:[A-Z](?:[0-9]{2})?)?)?)?')


def medicines(data):
    """{vnr: {'substances', 'substance_fi', 'strength', 'form', 'human', 'atc'}} of the saved zip `data`, read from the original (the extract
    does not have these fields). `substances` are the substance numbers, sorted; `human` is None when the file does not say. An empty value
    means that the file has none, or for `atc` that it is not an ATC code. Raises when one of MEDICINE_FIELDS is filled for fewer than
    MIN_FILLED of the packages; for `atc` only a full code counts as filled."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [info for info in archive.infolist() if info.filename.lower().endswith('.xml')]
        if len(members) != 1 or members[0].file_size > MAX_XML_BYTES:
            raise ValueError('Expected one XML file of a normal size in the zip')
        root = ET.fromstring(archive.read(members[0]))
    found = {}
    for package in root.findall(NS + 'Laakepakkaus'):
        if text(package, 'Yksilointitiedot/TunnuksenTyyppi') != '1':
            continue
        vnr = text(package, 'Yksilointitiedot/Yksilointitunnus')
        substances = [x.find(NS + 'Laakeaine') for x in package.findall(f'{NS}Yksilointitiedot/{NS}VaikuttavaAine')]
        numbers = [x.get('nro', '') if x is not None else '' for x in substances]
        form = package.find(f'{NS}Yksilointitiedot/{NS}Laakemuoto')
        target = package.find(f'{NS}MuutTiedot/{NS}LaakeKohde')
        atc = package.find(f'{NS}MuutTiedot/{NS}ATC')
        hum = target.get('hum') if target is not None else None
        found[vnr] = {
            'substances': tuple(sorted(numbers)) if numbers and all(numbers) else (),
            'substance_fi': [x.get('suomeksi', '') for x in substances if x is not None and x.get('suomeksi')],
            'strength': text(package, 'Yksilointitiedot/Vahvuus'),
            'form': form.get('koodi', '') if form is not None else '',
            'human': hum == '1' if hum in ('0', '1') else None,
            'atc': atc.get('koodi', '') if atc is not None and ANY_ATC.fullmatch(atc.get('koodi', '')) else '',
        }
    for field in MEDICINE_FIELDS:
        filled = sum(bool(FULL_ATC.fullmatch(row[field])) if field == 'atc' else row[field] not in ((), [], '', None) for row in found.values())
        if not found or filled < MIN_FILLED * len(found):
            raise ValueError(f'{field} is filled for only {filled} of {len(found)} packages: the file layout may have changed')
    return found


def prescription_prices(data):
    """{vnr: retail price with VAT in cents, or None} of the prescription packages (Reseptistatus 1) of the saved zip `data`, read from the
    original. None: the file has no price above zero. Reseptistatus, by Kela's description of the data content: 1 = a prescription product,
    0 = a self-care product. A package with another value, or none, is left out."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [info for info in archive.infolist() if info.filename.lower().endswith('.xml')]
        if len(members) != 1 or members[0].file_size > MAX_XML_BYTES:
            raise ValueError('Expected one XML file of a normal size in the zip')
        root = ET.fromstring(archive.read(members[0]))
    packages = filled = 0
    found = {}
    for package in root.findall(NS + 'Laakepakkaus'):
        if text(package, 'Yksilointitiedot/TunnuksenTyyppi') != '1':
            continue
        status = text(package, 'MuutTiedot/Reseptistatus')
        packages += 1
        filled += status in ('0', '1')
        if status == '1':
            cents = text(package, 'Hintatiedot/VerollinenMyyntihinta')
            found[text(package, 'Yksilointitiedot/Yksilointitunnus')] = int(cents) if re.fullmatch(r'[0-9]+', cents) and int(cents) > 0 else None
    if not packages or filled < MIN_FILLED * packages or not any(found.values()):
        raise ValueError('Reseptistatus or the retail price is missing: the file layout may have changed')
    return found


def vat_is(data, permille):
    """Whether every price of the saved zip `data` has this value added tax: `VerollinenMyyntihinta` is `VerotonHinta` with it, rounded half up to a cent."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [info for info in archive.infolist() if info.filename.lower().endswith('.xml')]
        if len(members) != 1 or members[0].file_size > MAX_XML_BYTES:
            raise ValueError('Expected one XML file of a normal size in the zip')
        root = ET.fromstring(archive.read(members[0]))
    pairs = [(text(package, 'Hintatiedot/VerotonHinta'), text(package, 'Hintatiedot/VerollinenMyyntihinta')) for package in root.findall(NS + 'Laakepakkaus')]
    pairs = [(int(net), int(gross)) for net, gross in pairs if re.fullmatch(r'[0-9]+', net) and re.fullmatch(r'[0-9]+', gross) and int(net) > 0 and int(gross) > 0]
    return bool(pairs) and all((net * (1000 + permille) + 500) // 1000 == gross for net, gross in pairs)


def pack_sizes(data):
    """{vnr: (KokoTeksti, Kokokerroin, Koko, Yksikko)} of the pack of every package with a VNR in the saved zip `data`, read from the original;
    '' for what the file does not say. Raises on a file that is not one XML of a normal size."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [info for info in archive.infolist() if info.filename.lower().endswith('.xml')]
        if len(members) != 1 or members[0].file_size > MAX_XML_BYTES:
            raise ValueError('Expected one XML file of a normal size in the zip')
        root = ET.fromstring(archive.read(members[0]))
    return {text(package, 'Yksilointitiedot/Yksilointitunnus'): tuple(text(package, 'Yksilointitiedot/Pakkaus/' + name) for name in ('KokoTeksti', 'Kokokerroin', 'Koko', 'Yksikko'))
            for package in root.findall(NS + 'Laakepakkaus') if text(package, 'Yksilointitiedot/TunnuksenTyyppi') == '1'}


def sellers(data):
    """{vnr: (seller, parallel, trade name)} of every package with a VNR in the saved zip `data`, read from the original. The seller is
    `Markkinoija`, the company that markets the package in Finland; '' when the file has none. `parallel` is `RinnakkaistuontiJakeluvalmiste`: True
    for a parallel import or a parallel distributed product, False for no, None for another value. Raises when the seller or the flag is filled for
    fewer than MIN_FILLED of the packages."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [info for info in archive.infolist() if info.filename.lower().endswith('.xml')]
        if len(members) != 1 or members[0].file_size > MAX_XML_BYTES:
            raise ValueError('Expected one XML file of a normal size in the zip')
        root = ET.fromstring(archive.read(members[0]))
    found = {}
    for package in root.findall(NS + 'Laakepakkaus'):
        if text(package, 'Yksilointitiedot/TunnuksenTyyppi') == '1':
            seller, flag, name = (' '.join(text(package, 'Yksilointitiedot/' + field).split()) for field in ('Markkinoija', 'RinnakkaistuontiJakeluvalmiste', 'Kauppanimi'))
            found[text(package, 'Yksilointitiedot/Yksilointitunnus')] = (seller, {'1': True, '0': False}.get(flag), name)
    for what, filled in (('Markkinoija', sum(bool(x[0]) for x in found.values())), ('RinnakkaistuontiJakeluvalmiste', sum(x[1] is not None for x in found.values()))):
        if not found or filled < MIN_FILLED * len(found):
            raise ValueError(f'{what} is filled for only {filled} of {len(found)} packages: the file layout may have changed')
    return found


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


def write_manifest(folder, entries):
    write(folder / 'manifest.json', (json.dumps([entries[key] for key in sorted(entries)], indent=1) + '\n').encode('utf-8'))


def process(folder, entry, data):
    """Check the content of a saved original. Set the entry's status and, only when it passes, write the extract."""
    name = f"extract/{entry['version']}.csv"
    entry.update(status='validation_failed', valid_from=None, valid_to=None, extract=None, packages=None)
    entry.pop('reason', None)
    try:
        start, end, found = read_release(data, entry['version'])
    except Exception as error:  # whatever is wrong with the content, the original is kept
        entry['reason'] = f'{type(error).__name__}: {error}'
        (folder / name).unlink(missing_ok=True)
        return
    table = io.StringIO()
    writer = csv.writer(table, lineterminator='\n')
    writer.writerow(COLUMNS)
    writer.writerows(found)
    write(folder / name, table.getvalue().encode('utf-8'))
    entry.update(status='ok', valid_from=start, valid_to=end, extract=name, packages=len(found))


def save(year, number, folder, entries):
    """Download one release, check it against the published hash and the size limit, store it, then check its content."""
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
    name = f'releases/laaketietokanta2022-export-{version}.zip'
    write(folder / name, data)
    entry = {
        'version': version, 'status': None, 'valid_from': None, 'valid_to': None,
        'downloaded_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'source_url': source, 'size_bytes': len(data),
        'sha256': hashlib.sha256(data).hexdigest(), 'sha512': sha512,
        'file': name, 'extract': None, 'packages': None,
    }
    process(folder, entry, data)
    # Written last: a version that is not in the manifest is not saved, and the next run does it again.
    entries[version] = entry
    write_manifest(folder, entries)


def reprocess(folder, entries):
    """Check the saved originals that have not passed again, so that a fix in this script gives them their extract."""
    for version in sorted(entries):
        entry = entries[version]
        path = folder / entry['file']
        if entry['status'] == 'ok' or not path.is_file():
            continue
        data = path.read_bytes()
        if hashlib.sha512(data).hexdigest() != entry['sha512']:
            continue  # the saved file is damaged: the entry stays unresolved
        before = dict(entry)
        process(folder, entry, data)
        if entry != before:
            write_manifest(folder, entries)
        if entry['status'] == 'ok':
            print(f"Kanta {version} now passes: valid {entry['valid_from']} to {entry['valid_to']}, {entry['packages']} packages")


def main(folder=FOLDER):
    entries = manifest(folder)
    reprocess(folder, entries)  # before the download of the list: this needs no network
    failures = set()
    for year, number in listed():
        version = f'{year}.{number:03d}'
        entry = entries.get(version)
        if entry and (folder / entry['file']).is_file() and (entry['status'] != 'ok' or (folder / entry['extract']).is_file()):
            continue
        try:
            save(year, number, folder, entries)
        except Exception as error:  # one bad release must not keep the others from being saved
            print(f'::error::Kanta release {version} was not saved: {error}')
            failures.add(version)
            continue
        entry = entries[version]
        if entry['status'] == 'ok':
            print(f"Saved Kanta {version}: valid {entry['valid_from']} to {entry['valid_to']}, {entry['size_bytes']} bytes, {entry['packages']} packages")
    # Every saved version that has not passed keeps the run failing, so the alert stays open after Kanta stops listing it.
    for version, entry in sorted(entries.items()):
        if entry['status'] != 'ok':
            print(f"::error::Kanta release {version}: the original is saved, but it has no extract: {entry['reason']}")
            failures.add(version)
    if failures:
        raise SystemExit(f"Kanta releases need attention: {', '.join(sorted(failures))}")


if __name__ == '__main__':
    main()
