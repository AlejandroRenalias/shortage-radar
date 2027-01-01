"""Check that a basic register file has the structure our code reads, before anything is built from it.

Every field named here is read by build.py, counts.py, pilot_pages.py or triage.py. A renamed or emptied field would not stop
those readers: they would read '' and show wrong results, so each field must be filled in at least the share of records below.
The shares are set well under what Fimea's files held on 4 Dec 2026 (147,031 packages, 30,490 products, 18,378 VNRs).
"""
import io
import re
import xml.etree.ElementTree as ET
from collections import Counter, namedtuple
from datetime import date, timedelta

from source_age import iso_day
from triage import register_flag

# The number of different VNRs a whole register has (18,378 on 4 Dec 2026).
MIN_VNRS, MAX_VNRS = 14_000, 30_000
# At least this share of the VNRs of the file in use must be in another file (as a VNR or an old VNR).
MIN_OVERLAP = 0.90
# The share of the latest shortage rows that must join for a download to be this register at all, the same limit as build.build().
# It is not enough to use the committed copy: see require_join.
MIN_SHORTAGE_JOIN = 0.95

# {record: {field: smallest share of the records that must have it}}. `a/b@c` is the attribute c of the child a/b.
REQUIRED = {
    'Pakkaus': {'@Laakevalmiste-ref': .99, 'Pakkauskokoteksti': .90, 'Pakkauskokoyksikko@value': .90, 'Pakkaus_Laakeaine@Laakeaine-ref': .90,
                'Kaupanolo/Kaupan': .99, 'SaatavuushairioTiedot/Saatavuushairio': .99, 'Kaupanolo/Kauppaantulopaiva': .08,
                'Kaupanolo/Kaupastapoistumispaiva': .04, 'VanhaVNR': .02},
    'Laakevalmiste': {'@id': .99, 'Kauppanimi': .99, 'Vahvuus': .80, 'ATC-koodi@id': .90, 'ATC-koodi@value': .90, 'Laakemuoto@id': .90,
                      'Laakemuoto@value': .90, 'Substituutioryhma@value': .12, 'Antoreitti@id': .25, 'Antoreitti@value': .25,
                      'Myyntilupa/Haltija': .90, 'EUKriittinenValmiste': .99},
    'Laakeaine': {'@id': .99, 'VaikuttavaAine/Aine@value': .95},
}
# Flags our code compares with '1' and '0': any other value would read as "no".
FLAGS = {'Kaupanolo/Kaupan', 'SaatavuushairioTiedot/Saatavuushairio', 'EUKriittinenValmiste'}
# Packages on the market (`Kaupan` 1) were 7% of all packages.
MIN_ON_MARKET = 0.03

# `vnrs`: the current VNRs. `known`: the current and the old VNRs.
Facts = namedtuple('Facts', 'run_date vnrs known')


class RegisterInvalid(ValueError):
    pass


class RegisterJoinError(RegisterInvalid):
    pass


def require_join(shortage_vnrs, known):
    """The rule for using the committed copy (fetch_register.py): every VNR of the run's shortage snapshot is in it, by its current or an old
    number. The copy is older than the snapshot can be, so a gap there means the copy is behind. A checked download needs only
    MIN_SHORTAGE_JOIN; its unmatched packages are recorded as `unknown`. `known`: the VNRs of the register."""
    wanted = set(shortage_vnrs)
    missing = sorted(wanted - set(known))
    if missing:
        raise RegisterJoinError(f'{len(missing)} of the {len(wanted)} VNRs of the shortage snapshot are not in the register '
                                f'({", ".join(missing[:5])}{", ..." if len(missing) > 5 else ""})')


def _value(element, field):
    path, _, attribute = field.partition('@')
    child = element.find(path) if path else element
    if child is None:
        return ''
    return (child.get(attribute, '') if attribute else child.text or '').strip()


def read(source):
    """One pass over a register (a path, bytes or an open binary file): (facts, {record: count}, filled fields, bad flag values, packages on the market, broken references,
    {VNR or old VNR: its active-substance record with an ingredient that has no name, or that is not in the file})."""
    stream = io.BytesIO(source) if isinstance(source, bytes) else source if hasattr(source, 'read') else str(source)
    run_date, vnrs, old = '', set(), set()
    total, filled, bad_flags = Counter(), Counter(), Counter()
    on_market = 0
    ids = {'Laakevalmiste': set(), 'Laakeaine': set()}
    refs = {'Laakevalmiste': Counter(), 'Laakeaine': Counter()}
    composition, nameless = {}, set()  # the substance records of each VNR and old VNR, and the records with an ingredient that has no name
    try:
        parser = ET.iterparse(stream, events=('start', 'end'))
        _, root = next(parser)
        if root.tag != 'Perusrekisteri':
            raise RegisterInvalid(f'Unexpected register root {root.tag!r}')
        for event, element in parser:
            if event != 'end':
                continue
            tag = element.tag
            if tag == 'Ajopvm':
                run_date = run_date or (element.text or '').strip()
            if tag not in REQUIRED:
                continue
            total[tag] += 1
            for field in REQUIRED[tag]:
                value = register_flag(element, field) if field in FLAGS else _value(element, field)
                if value:
                    filled[tag, field] += 1
                    if field in FLAGS and value not in ('0', '1'):
                        bad_flags[field] += 1
            if tag == 'Pakkaus':
                vnr = _value(element, 'VNR-numero')
                if vnr:
                    vnrs.add(vnr)
                old.update(x.text for x in element.findall('VanhaVNR') if x.text)
                on_market += register_flag(element, 'Kaupanolo/Kaupan') == '1'
                refs['Laakevalmiste'][element.get('Laakevalmiste-ref')] += 1
                used = [x.get('Laakeaine-ref') for x in element.findall('Pakkaus_Laakeaine')]
                refs['Laakeaine'].update(used)
                # build.register finds a package by an old number too, also one that has no other number.
                for number in (vnr, *(x.text for x in element.findall('VanhaVNR'))):
                    if number:
                        composition.setdefault(number, set()).update(used)
            else:
                ids[tag].add(element.get('id'))
                # One record lists every ingredient of a combination. Each needs its name: without one, the medicine would be shown with the others only.
                if tag == 'Laakeaine' and not all(_value(x, 'Aine@value') for x in element.findall('VaikuttavaAine')):
                    nameless.add(element.get('id'))
            element.clear()
    except (ET.ParseError, StopIteration) as error:
        raise RegisterInvalid(f'The register is not readable XML: {error}') from None
    broken = {tag: (sum(n for ref, n in used.items() if ref not in ids[tag]), sum(used.values())) for tag, used in refs.items()}
    unread = {vnr: ref for vnr, used in composition.items() for ref in used if ref in nameless or ref not in ids['Laakeaine']}
    return Facts(run_date, vnrs, vnrs | old), total, filled, bad_flags, on_market, broken, unread


def check(source, today, in_use=None, shortage_vnrs=()):
    """The Facts of a register that our code can read; RegisterInvalid lists every problem otherwise.

    `in_use` is the Facts of the committed copy (the VNRs must largely be the same), `shortage_vnrs` the VNRs of the latest shortage rows.
    An old run date is not a problem here: the age is reported by source_age.py and the site's banner."""
    facts, total, filled, bad_flags, on_market, broken, unread = read(source)
    problems = []
    ran = iso_day(facts.run_date)
    if not ran:
        problems.append(f'no readable run date (Ajopvm: {facts.run_date!r})')
    elif ran > (today if isinstance(today, date) else date.fromisoformat(today)) + timedelta(days=1):
        problems.append(f'the run date {facts.run_date} is in the future')
    for tag, fields in REQUIRED.items():
        if not total[tag]:
            problems.append(f'no {tag} records')
            continue
        for field, share in fields.items():
            if filled[tag, field] < share * total[tag]:
                problems.append(f'{tag} {field}: filled in {filled[tag, field]} of {total[tag]} records, at least {share:.0%} expected')
    problems += [f'{field}: {n} values are not 0 or 1' for field, n in sorted(bad_flags.items())]
    if on_market < MIN_ON_MARKET * total['Pakkaus']:
        problems.append(f'only {on_market} packages are on the market')
    problems += [f'{n} of {used} package references to {tag} have no record' for tag, (n, used) in broken.items() if n > used * 0.01]
    if unread:
        problems.append(f'an active substance cannot be read for {len(unread)} package numbers ({", ".join(f"{v} {ref}" for v, ref in sorted(unread.items())[:5])}{", ..." if len(unread) > 5 else ""})')
    if not MIN_VNRS <= len(facts.vnrs) <= MAX_VNRS:
        problems.append(f'{len(facts.vnrs)} VNRs, expected {MIN_VNRS} to {MAX_VNRS}')
    if any(not re.fullmatch(r'[0-9]{6}', v) for v in facts.vnrs):
        problems.append('a VNR is not 6 digits')
    if in_use and in_use.vnrs:
        kept = len(in_use.vnrs & facts.known)
        if kept < MIN_OVERLAP * len(in_use.vnrs):
            problems.append(f'only {kept} of the {len(in_use.vnrs)} VNRs of the register in use are in it')
    shortage_vnrs = list(shortage_vnrs)
    joined = sum(v in facts.known for v in shortage_vnrs)
    if joined < MIN_SHORTAGE_JOIN * len(shortage_vnrs):
        problems.append(f'only {joined} of {len(shortage_vnrs)} shortage rows join to it')
    if problems:
        raise RegisterInvalid('The register failed the structure check: ' + '; '.join(problems))
    return facts
