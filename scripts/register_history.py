"""Daily register record: what the basic register said on each of its run dates.

Fimea's basic register is current only: each file replaces the last one. This keeps a small copy of each day in data/register-history/, so that
a later question about the market (which companies had a pack, which group had an alternative) can be answered for a past day.

A copy is a register file with fewer fields (KEEP): the same element names, values and order as Fimea's file, one record on each line. No value is
interpreted or corrected. It holds every package record but those without a number (VNR or old VNR) that the register says are not on the market, and the
products and substances those records name. Every reader of the register reads it as Fimea's file, so there is no second rule for a past day: a field that
a script reads must be in KEEP (a test looks for it). Only what is learned from all records has gaps: the lists of all trade and substance names and the
Finnish search names (`substance_fi`).

One file for each run date (`Ajopvm`), never the date of the check:
- `YYYY-MM-DD.xml.xz`: the whole copy. Written when no earlier day of the same calendar month can be used.
- `YYYY-MM-DD.jsonl`: the changes since an earlier recorded day. The first line names both days. Each other line is
  [line number in the earlier copy, number of lines removed there, the lines that replace them].
The second line of every copy holds the SHA-256 of all lines below it, and the third names Fimea's file and its SHA-256. So each day, whole or rebuilt, is
checked by itself, with the facts of its source: `text(day)` raises ValueError when anything of that day is not as it was written.

A day is written once, through a temporary file, and is not changed or replaced afterwards. Two files for one day are damage: no choice is made between
them. A register is added when its run date is not recorded, whatever else the folder holds. A run date without a file was not recorded: it is unknown, and
nothing is filled in. The contact persons in the shortage data of the register are not kept.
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

from snapshots import ROOT
from source_age import iso_day, register_date
from triage import register_flag

HISTORY = ROOT / 'data/register-history'
DAY_FILE = re.compile(r'([0-9]{4}-[0-9]{2}-[0-9]{2})\.(xml\.xz|jsonl)')
TEMP_PREFIX = '.tmp-'
# A change of more than this share of the lines is kept as a whole copy: Fimea has then changed the file, not the medicines.
MAX_CHANGED = 0.10
# A damaged day is reported until it is restored, or this much older than the register in use.
REPORT_DAMAGE = timedelta(days=31)
CODE = ('id', 'value')
# {record: {field: its attributes, or its own fields}}. The text of a field is always kept. These are the fields that a script reads, the dates of the
# shortage and of the authorisation, and what a question about the market can need later: the obligations to keep a reserve, biosimilars, medicines for
# children, controlled drugs, the sales channel and the kind of authorisation. A day that was recorded without a field does not get it later.
KEEP = {
    'Pakkaus': {
        'Pakkaustunnus': (), 'VNR-numero': (), 'VanhaVNR': (), 'Pakkauskokoteksti': (), 'Pakkauskokokerroin': (), 'Pakkauskoko': (), 'Pakkauskokoyksikko': CODE, 'Reseptistatus': CODE,
        'Pakkauskerroin': (), 'Sailytysastia': CODE, 'Annostelulaite': CODE, 'EU-pakkauslupanumero': (), 'JulkinenTarkenne': CODE,
        'SaatavuushairioTiedot': dict.fromkeys(('Saatavuushairio', 'SaatavuushairioAlkupaiva', 'SaatavuushairioLoppupaiva', 'SaatavuushairioIlmoituspaiva',
                                                'SaatavuushairioMuokkauspaiva'), ()),
        'Kaupanolo': dict.fromkeys(('Kaupan', 'Kauppaantulopaiva', 'Kaupastapoistumispaiva'), ()),
        'Pakkaus_Laakeaine': ('Laakeaine-ref',)},
    'Laakevalmiste': {
        'Kauppanimi': (), 'ATC-koodi': CODE, 'Vahvuus': (), 'Laakemuoto': CODE, 'Jakouurre': CODE, 'HUM': (), 'VET': (), 'Velvoitevarastointi': (),
        'VelvoitevarastointiTerveydenhuollonToimintayksikossa': (), 'VelvoitevarastointiLaakeryhma': CODE, 'EUKriittinenValmiste': (),
        'Biologinen': (), 'Biosimilaari': (), 'Plasmaperainenvalmiste': (), 'Lastenlaake': (), 'Huume': CODE, 'PKV': CODE, 'Jakelukanava': CODE,
        'Antoreitti': CODE, 'Substituutioryhma': CODE, 'Maaraamisehto': CODE, 'Kohdeelainlaji': {'Elainlaji': CODE},
        'Myyntilupa': {'Haltija': (), 'Lupanumero': (), 'EU-lupanumero': (), 'Prosessi': CODE, 'Tila': CODE, 'RinnakkaisTuonti': (), 'RinnakkaisJakelu': (), 'RinnakkaisKauppa': (),
                       'Myontamispaiva': (), 'Paattymispaiva': ()},
        'Rekisterointi': {'Haltija': (), 'Tila': CODE, 'Paattymispaiva': ()},
        'Erityislupa': {'Haltija': (), 'Tila': CODE, 'Paattymispaiva': ()}},
    'Laakeaine': {'VaikuttavaAine': {'Aine': CODE, 'Maara': (), 'MaaraMin': (), 'MaaraMax': (), 'Maarayksikko': CODE, 'VastatenAine': CODE, 'VastatenMaara': ()}},
}
RECORD_ATTRIBUTES = ('id', 'Laakevalmiste-ref')
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n'


class DifferentRegister(ValueError):
    """The register in use has the run date of a recorded day, but other records."""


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


def file_sha256(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def copy_of(path, metadata):
    """The copy of the register file `path`, as text. `metadata` is data/source/register-metadata.json, which must describe this file."""
    day = register_date(path)
    if not iso_day(day) or iso_day(day).isoformat() != day or metadata['register_date'] != day:  # the file name is the date, as YYYY-MM-DD
        raise ValueError(f'the run date of the register is {day!r}, its metadata says {metadata["register_date"]!r}')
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
    facts = json.dumps({'register_file': metadata['register_file'], 'register_last_modified': metadata['register_last_modified'], 'register_sha256': file_sha256(path)})
    if '--' in facts:
        raise ValueError(f'the facts of the register cannot be written in a comment: {facts}')
    return sealed('\n'.join([f'<!-- {facts} -->', '<Perusrekisteri>', day_line(day), *packages, *(x for ref, x in products if ref in product_refs),
                             *(x for ref, x in substances if ref in substance_refs), '</Perusrekisteri>', '']))


def day_line(day):
    return f'<Versiotiedot><Ajopvm>{day}</Ajopvm></Versiotiedot>'


def sealed(below):
    """The copy whose lines from the third on are `below`."""
    return f'{HEAD}<!-- sha256 of the lines below: {sha256(below)} -->\n{below}'


def records_of(copy):
    """The lines of a copy below the facts of its source."""
    return copy.split('\n', 3)[3]


def facts_of(copy):
    """{'register_file', 'register_last_modified', 'register_sha256'}: the file that a copy was made from. `register_sha256` is the value in the ledger
    rows that were made from the same file."""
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
    return ''.join(dump(x) + '\n' for x in [{'date': day, 'previous': previous}, *blocks]).encode('utf-8')


def read_changes(data, day):
    """(the earlier day, blocks) of the change file of `day`. Raises an error when it is not whole."""
    rows = data.decode('utf-8').split('\n')
    if rows.pop():
        raise ValueError('the last line is not complete')
    head, *blocks = [json.loads(x) for x in rows]
    if head['date'] != day or not iso_day(head['previous']) or head['previous'] >= day:
        raise ValueError('the first line does not name this day and an earlier one')
    return head['previous'], blocks


def apply(lines, blocks):
    out, at = [], 0
    for start, removed, added in blocks:
        if not at <= start <= start + removed <= len(lines):
            raise ValueError(f'the change at line {start} is out of place')
        out += lines[at:start] + added
        at = start + removed
    return out + lines[at:]


def files(folder=HISTORY):
    """{run date: [its files]} of the recorded days, oldest first. More than one file for a day is damage (`file_of`)."""
    found = {}
    for path in sorted(folder.glob('*')):
        name = DAY_FILE.fullmatch(path.name)
        if name and iso_day(name[1]):
            found.setdefault(name[1], []).append(path)
    return found


def file_of(day, recorded):
    if len(recorded.get(day, ())) != 1:
        raise ValueError(f'{day} has {" and ".join(p.name for p in recorded.get(day, ())) or "no file"}')
    return recorded[day][0]


def rebuilt(day, recorded, done):
    """The checked copy of `day`. `done` holds the lines of the days that were read before, as {day: lines}. The days between are not checked here: when one
    of them is damaged in lines that were replaced later, this day is still whole. Raises ValueError for whatever is wrong with a file."""
    try:
        chain, at = [], day
        while at not in done:
            path = file_of(at, recorded)
            if path.suffix == '.jsonl':
                previous, blocks = read_changes(path.read_bytes(), at)
                chain.append((at, blocks))
                at = previous
            else:
                done[at] = lzma.decompress(path.read_bytes()).decode('utf-8').split('\n')
        for later, blocks in reversed(chain):
            done[later] = apply(done[at], blocks)
            at = later
        copy = '\n'.join(done[day])
        if copy != sealed(copy.split('\n', 2)[2]) or not records_of(copy).startswith(f'<Perusrekisteri>\n{day_line(day)}\n'):
            raise ValueError(f'the copy is not what was recorded for {day}')
        return copy
    except Exception as error:  # whatever is wrong with an old file, the caller must be able to go on
        raise ValueError(str(error) if type(error) is ValueError else f'{type(error).__name__}: {error}') from error


def text(day, folder=HISTORY):
    """The copy of a recorded day. Raises KeyError when the day was not recorded and ValueError when its files cannot be used."""
    recorded = files(folder)
    if day not in recorded:
        raise KeyError(day)
    return rebuilt(day, recorded, {})


def damaged(folder=HISTORY, today=''):
    """{day: what is wrong} for each recorded day that cannot be used, from REPORT_DAMAGE before `today`, the run date of the register in use (default: all)."""
    recorded, done, out = files(folder), {}, {}
    since = (iso_day(today) - REPORT_DAMAGE).isoformat() if today else ''
    for day in recorded:
        if day >= since:
            try:
                rebuilt(day, recorded, done)
            except ValueError as error:
                out[day] = str(error)
    return out


def source_sha256(path, folder=HISTORY):
    """The SHA-256 of the Fimea file that the rebuilt register file `path` was made from. Raises an error unless the file is, byte for byte, the copy of a
    recorded day. With it a past day can be checked against its ledger rows, which hold the SHA-256 of Fimea's file."""
    copy = text(register_date(path), folder)
    if Path(path).read_bytes() != copy.encode('utf-8'):
        raise ValueError(f'{path} is not the recorded copy of its day')
    return facts_of(copy)['register_sha256']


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
    """Add the register in use when its run date is not recorded. Returns the new file, or None when there is nothing to add. Files that cannot be used, or
    that have a later date, do not stop it: the new day is built on the latest earlier day of its month that is whole, else it is a whole copy. Raises
    DifferentRegister when the day is recorded with other records; the recorded day stays."""
    metadata = metadata or json.loads((ROOT / 'data/source/register-metadata.json').read_text(encoding='utf-8'))
    recorded, day, done = files(folder), register_date(register_path), {}
    if day in recorded:
        try:
            before = rebuilt(day, recorded, done)
        except ValueError:
            return None  # `damaged` reports it
        if facts_of(before)['register_sha256'] != file_sha256(register_path) and records_of(before) != records_of(copy_of(register_path, metadata)):
            raise DifferentRegister(f'the register in use ({metadata["register_file"]}) has the run date {day}, which is recorded with other records; the recorded day stays')
        return None
    copy, data = copy_of(register_path, metadata), None
    for previous in reversed([d for d in recorded if d[:7] == day[:7] and d < day]):
        try:
            before = rebuilt(previous, recorded, done)
        except ValueError:
            continue
        data = changes(previous, before, day, copy)
        if data and '\n'.join(apply(before.split('\n'), read_changes(data, day)[1])) != copy:
            raise ValueError('the changes do not give the copy they were made for')
        break
    path = folder / f'{day}.{"jsonl" if data else "xml.xz"}'
    save(path, data or lzma.compress(copy.encode('utf-8'), preset=6))
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description='Record the register in use, or read a recorded day.')
    parser.add_argument('--folder', type=Path, default=HISTORY, help='the folder of the recorded days')
    parser.add_argument('--check', nargs='+', type=Path, metavar='FILE', help='exit 1 when a file is not the only one of its day or the day cannot be rebuilt')
    parser.add_argument('--rebuild', nargs=2, metavar=('DAY', 'FILE'), help='write the copy of a recorded day to a file, as a register that the other scripts read')
    args = parser.parse_args(argv)
    if args.rebuild:
        Path(args.rebuild[1]).write_bytes(text(args.rebuild[0], args.folder).encode('utf-8'))
        return 0
    if args.check:
        bad = 0
        for path in args.check:
            try:
                name = DAY_FILE.fullmatch(path.name)
                if not name:
                    raise ValueError('not the file of a run date')
                if (found := file_of(name[1], files(path.parent)).name) != path.name:
                    raise ValueError(f'the recorded file of {name[1]} is {found}')
                text(name[1], path.parent)
            except (ValueError, KeyError) as error:
                print(f'::error::{path} cannot be used: {error}')
                bad = 1
        return bad
    bad = 0
    try:
        path = record(args.folder)
        print(f'recorded {path.name} ({path.stat().st_size} bytes)' if path else 'the day of the register in use is already recorded')
    except ValueError as error:
        print(f'::error::the register in use is not recorded: {error}')
        bad = 1
    for day, error in damaged(args.folder, register_date(ROOT / 'data/source/register.xml')).items():
        print(f'::error::the recorded day {day} cannot be used; restore data/register-history from git: {error}')
        bad = 1
    return bad


if __name__ == '__main__':
    sys.exit(main())
