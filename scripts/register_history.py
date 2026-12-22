"""Daily register record: what the basic register said on each of its run dates.

Fimea's basic register is current only: each file replaces the last one. This keeps a small copy of each day in data/register-history/, so that
a later question about the market (which companies had a pack, which group had an alternative) can be answered for a past day.

A copy is a register file with fewer fields (KEEP): the same element names, values and order as Fimea's file, one record on each line. No value is
interpreted or corrected. It holds every package record but those without a number (VNR or old VNR) that the register says are not on the market, and the
products and substances those records name. Every reader of the register reads it as Fimea's file, so there is no second rule for a past day: a field that
a script reads must be in KEEP (a test looks for it). Only what is learned from all records has gaps: the lists of all trade and substance names and the
Finnish search names (`substance_fi`).

One file for each run date (`Ajopvm`), never the date of the check:
- `YYYY-MM-DD.xml.xz`: the whole copy. Written for the first record of a calendar month, and when there is no earlier day to build on.
- `YYYY-MM-DD.jsonl`: the changes since the last recorded day. The first line names both days and the SHA-256 of the new copy. Each other line is
  [line number in the earlier copy, number of lines removed there, the lines that replace them].
`text(day)` rebuilds the copy of a day and raises ValueError when a SHA-256 does not match. The third line of a copy names Fimea's file and holds the
SHA-256 of the lines below it, so a whole copy can be checked too.

A day is written once, through a temporary file, and is not changed afterwards. Only a register later than the last recorded one is added. A run date
without a file was not recorded: it is unknown, and nothing is filled in. The contact persons in the shortage data of the register are not kept.
"""
import argparse
import hashlib
import json
import lzma
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import timedelta
from pathlib import Path

from build import ROOT
from source_age import iso_day, register_date
from triage import register_flag

HISTORY = ROOT / 'data/register-history'
DAY_FILE = re.compile(r'([0-9]{4}-[0-9]{2}-[0-9]{2})\.(xml\.xz|jsonl)')
TEMP_PREFIX = '.tmp-'
# A change of more than this share of the lines is kept as a whole copy: Fimea has then changed the file, not the medicines.
MAX_CHANGED = 0.10
# A damaged day is reported until it is this much older than the last recorded one, or restored.
REPORT_DAMAGE = timedelta(days=31)
CODE = ('id', 'value')
# {record: {field: its attributes, or its own fields}}. The text of a field is always kept. These are the fields that a script reads, and the dates of the
# shortage and of the authorisation. A day that was recorded without a field does not get it later.
KEEP = {
    'Pakkaus': {
        'Pakkaustunnus': (), 'VNR-numero': (), 'VanhaVNR': (), 'Pakkauskokoteksti': (), 'Pakkauskokokerroin': (), 'Pakkauskoko': (), 'Pakkauskokoyksikko': CODE, 'Reseptistatus': CODE,
        'Pakkauskerroin': (), 'Sailytysastia': CODE, 'Annostelulaite': CODE, 'EU-pakkauslupanumero': (),
        'SaatavuushairioTiedot': dict.fromkeys(('Saatavuushairio', 'SaatavuushairioAlkupaiva', 'SaatavuushairioLoppupaiva', 'SaatavuushairioIlmoituspaiva',
                                                'SaatavuushairioMuokkauspaiva'), ()),
        'Kaupanolo': dict.fromkeys(('Kaupan', 'Kauppaantulopaiva', 'Kaupastapoistumispaiva'), ()),
        'Pakkaus_Laakeaine': ('Laakeaine-ref',)},
    'Laakevalmiste': {
        'Kauppanimi': (), 'ATC-koodi': CODE, 'Vahvuus': (), 'Laakemuoto': CODE, 'HUM': (), 'VET': (), 'Velvoitevarastointi': (), 'EUKriittinenValmiste': (),
        'Biologinen': (), 'Plasmaperainenvalmiste': (), 'Antoreitti': CODE, 'Substituutioryhma': CODE, 'Maaraamisehto': CODE, 'Kohdeelainlaji': {'Elainlaji': CODE},
        'Myyntilupa': {'Haltija': (), 'Lupanumero': (), 'EU-lupanumero': (), 'Tila': CODE, 'RinnakkaisTuonti': (), 'RinnakkaisJakelu': (), 'RinnakkaisKauppa': (),
                       'Myontamispaiva': (), 'Paattymispaiva': ()},
        'Rekisterointi': {'Haltija': (), 'Tila': CODE, 'Paattymispaiva': ()},
        'Erityislupa': {'Haltija': (), 'Tila': CODE, 'Paattymispaiva': ()}},
    'Laakeaine': {'VaikuttavaAine': {'Aine': CODE, 'Maara': (), 'MaaraMin': (), 'MaaraMax': (), 'Maarayksikko': CODE, 'VastatenAine': CODE, 'VastatenMaara': ()}},
}
RECORD_ATTRIBUTES = ('id', 'Laakevalmiste-ref')
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<Perusrekisteri>\n'


def sha256(data):
    return hashlib.sha256(data.encode('utf-8') if isinstance(data, str) else data).hexdigest()


def cut(element, fields, attributes=()):
    """A copy of `element` with only `fields` and `attributes`. The text of a field with fields of its own is only layout and is left out."""
    out = ET.Element(element.tag, {a: element.get(a) for a in attributes if element.get(a) is not None})
    for child in element:
        keep = fields.get(child.tag)
        if isinstance(keep, dict):
            out.append(cut(child, keep))
        elif keep is not None:
            out.append(cut(child, {}, keep))
            out[-1].text = child.text
    return out


def line(element):
    """One record as one line: a line break inside a value is written as its character reference."""
    return ET.tostring(cut(element, KEEP[element.tag], RECORD_ATTRIBUTES), encoding='unicode').replace('\r', '&#13;').replace('\n', '&#10;')


def kept(package):
    """Whether a package record is in the copy. One without any number is left out only when its market flag says 0: on the market it counts for its
    holder and its group (counts.py, pack_size.possible_packages), and without a clear flag it is unknown, which is not the same as not there."""
    return any(x.text for tag in ('VNR-numero', 'VanhaVNR') for x in package.findall(tag)) or register_flag(package, 'Kaupanolo/Kaupan') != '0'


def copy_of(path, metadata):
    """The copy of the register file `path`, as text. `metadata` is data/source/register-metadata.json, which must describe this file."""
    day = register_date(path)
    if not iso_day(day) or iso_day(day).isoformat() != day or metadata['register_date'] != day:  # the file name is the date, as YYYY-MM-DD
        raise ValueError(f'the run date of the register is {day!r}, its metadata says {metadata["register_date"]!r}')
    with open(path, 'rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    packages, products, substances, product_refs, substance_refs = [], [], [], set(), set()
    for _, element in ET.iterparse(path, events=('end',)):
        if element.tag == 'Pakkaus':
            if kept(element):
                packages.append(line(element))
                product_refs.add(element.get('Laakevalmiste-ref'))
                substance_refs.update(x.get('Laakeaine-ref') for x in element.findall('Pakkaus_Laakeaine'))
        elif element.tag in ('Laakevalmiste', 'Laakeaine'):
            (products if element.tag == 'Laakevalmiste' else substances).append((element.get('id'), line(element)))
        else:
            continue
        element.clear()
    if not packages:
        raise ValueError('the register has no package')
    records = '\n'.join([f'<Versiotiedot><Ajopvm>{day}</Ajopvm></Versiotiedot>', *packages, *(x for ref, x in products if ref in product_refs),
                         *(x for ref, x in substances if ref in substance_refs), '</Perusrekisteri>', ''])
    facts = json.dumps({'register_file': metadata['register_file'], 'register_last_modified': metadata['register_last_modified'], 'register_sha256': digest,
                        'records_sha256': sha256(records)})
    if '--' in facts:
        raise ValueError(f'the facts of the register cannot be written in a comment: {facts}')
    return f'{HEAD}<!-- {facts} -->\n{records}'


def facts_of(copy):
    """{'register_file', 'register_last_modified', 'register_sha256', 'records_sha256'}: the file that a copy was made from, and the SHA-256 of the lines
    below. `register_sha256` is the value in the ledger rows that were made from the same file."""
    return json.loads(copy.split('\n', 3)[2].removeprefix('<!-- ').removesuffix(' -->'))


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def blocks_between(a, b):
    """[[line in `a`, number of lines removed, new lines]] from the lines `a` to the lines `b`, or None when the lines they share are not in the same
    order. One pass: the time does not depend on what changed."""
    both, out, i, j = set(a) & set(b), [], 0, 0
    if [x for x in a if x in both] != [x for x in b if x in both]:
        return None
    while i < len(a) or j < len(b):
        i2, j2 = i, j
        while i2 < len(a) and a[i2] not in both:
            i2 += 1
        while j2 < len(b) and b[j2] not in both:
            j2 += 1
        if (i2, j2) != (i, j):
            out.append([i, i2 - i, b[j:j2]])
        i, j = i2 + 1, j2 + 1
    return out


def changes(previous, before, day, after):
    """The bytes of a change file, or None when a whole copy is better: more than MAX_CHANGED of the lines changed, or their order did."""
    a, b = before.split('\n'), after.split('\n')
    blocks = blocks_between(a, b)
    if blocks is None or sum(max(removed, len(added)) for _, removed, added in blocks) > MAX_CHANGED * len(a):
        return None
    return ''.join(dump(x) + '\n' for x in [{'date': day, 'previous': previous, 'sha256': sha256(after)}, *blocks]).encode('utf-8')


def read_changes(data, day):
    """(first line, blocks) of the change file of `day`. Raises an error when it is not whole."""
    rows = data.decode('utf-8').split('\n')
    if rows.pop():
        raise ValueError('the last line is not complete')
    head, *blocks = [json.loads(x) for x in rows]
    if head['date'] != day or not iso_day(head['previous']) or head['previous'] >= day:
        raise ValueError('the first line does not name this day and an earlier one')
    return head, blocks


def apply(before, head, blocks):
    lines, out, at = before.split('\n'), [], 0
    for start, removed, added in blocks:
        if not at <= start <= start + removed <= len(lines):
            raise ValueError(f'the change at line {start} is out of place')
        out += lines[at:start] + added
        at = start + removed
    after = '\n'.join(out + lines[at:])
    if sha256(after) != head['sha256']:
        raise ValueError(f'the changes of {head["date"]} do not give the copy they were made for')
    return after


def files(folder=HISTORY):
    """{run date: file} of every recorded day, oldest first. A whole copy goes before a change file of the same day."""
    found = {}
    for path in sorted(folder.glob('*'), reverse=True):  # .xml.xz sorts after .jsonl, so it is met first
        name = DAY_FILE.fullmatch(path.name)
        if name and iso_day(name[1]):
            found.setdefault(name[1], path)
    return dict(sorted(found.items()))


def text(day, folder=HISTORY):
    """The copy of a recorded day. Raises KeyError when the day was not recorded and ValueError when its files cannot be used."""
    recorded, chain, at = files(folder), [], day
    if day not in recorded:
        raise KeyError(day)
    try:
        while (path := recorded[at]).suffix == '.jsonl':
            chain.append(read_changes(path.read_bytes(), at))
            at = chain[-1][0]['previous']
            if at not in recorded:
                raise ValueError(f'{path.name} needs {at}, which is not recorded')
        out = lzma.decompress(path.read_bytes()).decode('utf-8')
        for head, blocks in reversed(chain):
            out = apply(out, head, blocks)
        records = out.split('\n', 3)[3]
        if not out.startswith(HEAD) or not records.startswith(f'<Versiotiedot><Ajopvm>{day}</Ajopvm>') or sha256(records) != facts_of(out)['records_sha256']:
            raise ValueError(f'the copy is not the whole register of {day}')
    except Exception as error:  # whatever is wrong with an old file, the caller must be able to go on to a new one
        raise ValueError(f'{type(error).__name__}: {error}') from error
    return out


def damaged(folder=HISTORY):
    """{file: what is wrong} for the recorded days up to REPORT_DAMAGE before the last one. Only the last day of each run of changes is rebuilt: it needs
    all the others."""
    recorded, out = list(files(folder).items()), {}
    for i, (day, path) in enumerate(recorded):
        ends = i + 1 == len(recorded) or recorded[i + 1][1].suffix != '.jsonl'
        if ends and iso_day(recorded[-1][0]) - iso_day(day) <= REPORT_DAMAGE:
            try:
                text(day, folder)
            except ValueError as error:
                out[path.name] = str(error)
    return out


def save(path, data):
    """Write a new file through a temporary file. An existing file is never replaced."""
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.parent / f'{TEMP_PREFIX}{path.name}'
    try:
        with temporary.open('wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def record(folder=HISTORY, register_path=ROOT / 'data/source/register.xml', metadata=None):
    """Add the register in use when its run date is later than the last recorded one. Returns the new file, or None when there is nothing to add. A last
    day that cannot be rebuilt does not stop the record: the new day is then a whole copy."""
    metadata = metadata or json.loads((ROOT / 'data/source/register-metadata.json').read_text(encoding='utf-8'))
    recorded = files(folder)
    last, day = max(recorded, default=''), register_date(register_path)
    if day and day <= last:
        return None
    copy, data = copy_of(register_path, metadata), None
    if last[:7] == day[:7]:
        try:
            before = text(last, folder)
        except ValueError:
            before = None  # `damaged` reports it
        data = before and changes(last, before, day, copy)
        if data and apply(before, *read_changes(data, day)) != copy:
            raise ValueError('the changes do not give the copy they were made for')
    path = folder / f'{day}.{"jsonl" if data else "xml.xz"}'
    save(path, data or lzma.compress(copy.encode('utf-8'), preset=6))
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description='Record the register in use, or read a recorded day.')
    parser.add_argument('--check', nargs='+', metavar='FILE', help='exit 1 when the day of a file cannot be rebuilt')
    parser.add_argument('--rebuild', nargs=2, metavar=('DAY', 'FILE'), help='write the copy of a recorded day to a file, as a register that the other scripts read')
    args = parser.parse_args(argv)
    if args.rebuild:
        Path(args.rebuild[1]).write_bytes(text(args.rebuild[0]).encode('utf-8'))
        return 0
    if args.check:
        bad = 0
        for path in map(Path, args.check):
            try:
                name = DAY_FILE.fullmatch(path.name)
                if not name or files(path.parent).get(name[1]) != path:
                    raise ValueError('not the file of a run date')
                text(name[1], path.parent)
            except (ValueError, KeyError) as error:
                print(f'::error::{path} cannot be used: {error}')
                bad = 1
        return bad
    path = record()
    print(f'recorded {path.name} ({path.stat().st_size} bytes)' if path else 'the register in use is not later than the last recorded one')
    damage = damaged()
    for name, error in damage.items():
        print(f'::error::the recorded day {name} cannot be rebuilt; restore data/register-history from git: {error}')
    return 1 if damage else 0


if __name__ == '__main__':
    sys.exit(main())
