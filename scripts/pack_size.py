"""Does an available alternative of a listed package have the same pack-size class? One definition for the site data, the ledger and the checks.

The medicine page also shows list prices (`prices`) and the price per tablet or capsule (`unit_prices`) from the same accepted release.

Fimea's substitution group does not look at pack sizes. Kela's Pharmaceutical Database (Kanta, scripts/kanta.py) has a substitution code
(`Substituutiokoodi`): the substitution group and a pack-size class. For the pack size only that code and Kanta's substitution group (to check it)
are read from Kanta. Which packages are alternatives comes from Fimea alone (triage.is_available_alternative): no shortage date and no marketing status is
taken from Kanta.

`alternative_pack_size` of a listed package:

- `same_size`: at least one available alternative has the package's own substitution code.
- `other_size_only`: there are available alternatives, every one of them has a code, and none has the package's code.
- `none`: the package has a substitution group, and there is no available alternative in it (triage level `no_alternative`).
- `unknown`: it cannot be told. Kanta cannot be used for the day; or the package is not in the register or has no substitution group; or the
  package has no code; or no alternative has its code and at least one alternative has no code; or a package that could be of the same
  size is not confirmed by the register (possible_packages); or the listed package itself is disputed (_own_number).
- None: a veterinary medicine, for which substitution groups do not apply.

A missing code is never read as a different pack-size class. Another class does not mean that the package cannot be substituted.

Kanta is used for a day only when all of these hold; otherwise every human package is `unknown`, and nothing else changes:

1. A saved release with status `ok` has a validity period that covers the day. Of several, the highest version (a correction gets a new number)
   that passes checks 2 to 4.
2. The saved original has the SHA-256 and SHA-512 of the manifest, and the validity dates in it are those of the manifest.
3. At least MIN_MATCHED of the listed human packages are found in it by VNR.
4. For every listed human package found in it, its substitution group is the register's group (or both have none).

Run as a script, this is the daily Kanta check of the archive job: it prints the result and the counts, and exits 1 when Kanta cannot be used.
"""
import hashlib
import os
import sys
from collections import Counter, namedtuple
from datetime import datetime
from zoneinfo import ZoneInfo

import kanta
from packs import is_oral, kanta_count, register_count, unit_cents, unit_kind
from research import could_be_free, listed_numbers
from triage import UNKNOWN, holder_count, is_available_alternative, level

SAME_SIZE = 'same_size'
OTHER_SIZE_ONLY = 'other_size_only'
NONE = 'none'
VALUES = (SAME_SIZE, OTHER_SIZE_ONLY, NONE, UNKNOWN)
# The new fields of a listed package, in the order of the CSV columns. The three counts are None unless the value is same_size,
# other_size_only or none.
FIELDS = ('alternative_pack_size', 'same_size_alternatives', 'other_size_alternatives', 'same_size_holders')
# Not a column of the CSV or the ledger: on a listed package only when a possible same-size package is not confirmed, so that the value is
# `unknown`; the number of confirmed same-size alternatives, which the pages give as a lower bound.
CONFIRMED = 'same_size_confirmed'
# All 705 listed human packages were found in release 2026.024; the same limit as for the register join.
MIN_MATCHED = 0.95

# The dispensing fee that a pharmacy adds to the price of a prescription medicine: 2.17 EUR without VAT (Government Decree on the medicine tariff 713/2013, section 3),
# 2.46 EUR with the VAT of 13.5%. In cents, and the VAT in thousandths.
FEE_NET, FEE_VAT = 217, 135

# ok False: `reason` says why and `packages` is empty. Else `packages` is {vnr: (substitution group, substitution code)}.
Release = namedtuple('Release', 'ok reason version valid_from valid_to sha256 packages')


def unusable(reason, version=None):
    return Release(False, reason, version, None, None, None, {})


def covering(day, folder=kanta.FOLDER):
    """The manifest entries with status ok whose validity period covers `day`, highest version first."""
    found = [e for e in kanta.manifest(folder).values() if e['status'] == 'ok' and e['valid_from'] <= day <= e['valid_to']]
    return sorted(found, key=lambda e: tuple(int(x) for x in e['version'].split('.')), reverse=True)


def load(day, folder=kanta.FOLDER, entry=None):
    """The release of `entry` (without one: the highest that covers `day`), read from its saved original after the hash check (checks 1 and 2).
    Never raises."""
    version = None
    try:
        if entry is None:
            found = covering(day, folder)
            if not found:
                return unusable(f'no saved release with status ok covers {day}')
            entry = found[0]
        version = entry['version']
        data = (folder / entry['file']).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry['sha256'] or hashlib.sha512(data).hexdigest() != entry['sha512']:
            return unusable('the saved release does not match the hash in the manifest', version)
        # The rows come from the hash-checked original, not from the extract, which has no hash of its own.
        start, end, rows = kanta.read_release(data, version)
        if (start, end) != (entry['valid_from'], entry['valid_to']):
            return unusable(f'the release says it is valid {start} to {end}, the manifest says {entry["valid_from"]} to {entry["valid_to"]}', version)
        columns = [kanta.COLUMNS.index(name) for name in ('vnr', 'substitution_group', 'substitution_code')]
        packages = {row[columns[0]]: (_clean(row[columns[1]]), _clean(row[columns[2]])) for row in rows}
        return Release(True, '', version, start, end, entry['sha256'], packages)
    except Exception as error:  # whatever is wrong with Kanta, the shortage data goes on without it
        return unusable(f'{type(error).__name__}: {error}', version)


def _clean(text):
    return ' '.join((text or '').split())


def _entry(release, product, vnr):
    """The Kanta (group, code) of a listed package, by the register's current VNR first (the listed one can be an old VNR); None if not there."""
    return release.packages.get(product.get('current_vnr') or vnr) or release.packages.get(vnr)


def verify(release, listed, products, group_key):
    """Checks 3 and 4 against the listed packages of the day. Returns the release, or an unusable one with the reason."""
    if not release.ok:
        return release
    # An old number that several packages claim has no number of today to look for (build.old_number_records), so its absence says nothing about the release.
    unnamed = {v for v in listed if v in products and products[v].get('substitution_group', '') is None and not products[v].get('current_vnr', v)}
    human = [v for v in sorted(listed) if v in products and v not in unnamed and level(products[v]) != 'vet']
    found = {v: entry for v in human if (entry := _entry(release, products[v], v))}
    if not human or len(found) < MIN_MATCHED * len(human):
        return unusable(f'only {len(found)} of {len(human)} listed human packages are in the release', release.version)
    # Conflicting applicable register rows leave this package's class unknown.
    different = [v for v, (group, _) in found.items()
                 if products[v].get('substitution_group', '') is not None and group != (group_key(products[v]) or '')]
    if different:
        return unusable(f'the substitution group differs from the register for {len(different)} listed packages: {", ".join(different[:10])}', release.version)
    return release


def accepted(day, listed, products, group_key, folder=kanta.FOLDER):
    """The highest release that covers `day` and passes checks 1 to 4. One that fails is warned about, and the next one that covers the day
    is tried: a release that is not valid on the day is never one of them. When none passes, the unusable result of the highest."""
    try:
        entries = covering(day, folder)
    except Exception:  # load gives the reason
        entries = []
    first = None
    for entry in entries:
        release = verify(load(day, folder, entry), listed, products, group_key)
        if release.ok:
            if first:
                print(f'::warning::Kanta {first.version} is not used, {release.version} is used instead: {ascii(first.reason)}')
            return release
        first = first or release
    return first or load(day, folder)


def named_prices(release, listed, products, members, group_key, unsettled=(), folder=kanta.FOLDER):
    """{vnr: (Kanta number, list price in cents or None)} of the prescription packages among the listed ones and their group members, from the
    original of the accepted `release` (no other release is chosen). A number is named only when its identity is one: Kanta puts it in the
    register's substitution group, its register records agree on the group, flags, holder and label (`unsettled`, unsettled_numbers), and an
    old listed number is the package of its current number only when build.register has checked that (`package_vnr`). A number that is not named
    is not in the result. None: a prescription package without a price. Never raises: then nothing is named. The list price and the price per
    unit (`unit_prices`) both start here."""
    if not release.ok:
        return {}
    try:
        entry = kanta.manifest(folder)[release.version]
        data = (folder / entry['file']).read_bytes()
        if hashlib.sha256(data).hexdigest() != release.sha256:
            raise ValueError('the saved release does not match the accepted one')
        found = kanta.prescription_prices(data)
        out = {}
        for group, packs in members.items():
            for p in packs:
                v = p['vnr']
                if v in found and v not in unsettled and release.packages.get(v, ('',))[0] == group:
                    out[v] = (v, found[v])
        for v in listed:
            product = products.get(v)
            if product is None or level(product) == 'vet':
                out.pop(v, None)
                continue
            out.pop(v, None)
            number = _own_number(v, product, unsettled)
            if not number:
                continue
            key = number if number in release.packages else v
            if key in found and release.packages.get(key, ('',))[0] == (group_key(product) or ''):
                out[v] = (key, found[key])
        return out
    except Exception as error:  # never stop the shortage data
        print(f'::warning::No prices: {type(error).__name__}: {ascii(str(error))}')
        return {}


def dispensing_fee(release, folder=kanta.FOLDER):
    """The dispensing fee with VAT in cents for the medicine page, or None when the prices of the accepted release do not have the VAT that the fee was read with:
    the fee is not known then. Never raises."""
    if not release.ok:
        return None
    try:
        data = (folder / kanta.manifest(folder)[release.version]['file']).read_bytes()
        if hashlib.sha256(data).hexdigest() != release.sha256:
            raise ValueError('the saved release does not match the accepted one')
        if kanta.vat_is(data, FEE_VAT):
            return (FEE_NET * (1000 + FEE_VAT) + 500) // 1000
        raise ValueError('the prices have another VAT than the fee')
    except Exception as error:  # never stop the shortage data
        print(f'::warning::No dispensing fee: {type(error).__name__}: {ascii(str(error))}')
        return None


def prices(release, listed, products, members, group_key, unsettled=(), folder=kanta.FOLDER):
    """For the medicine page: {vnr: list price in cents, or None}, the prices of `named_prices`."""
    return {v: cents for v, (_, cents) in named_prices(release, listed, products, members, group_key, unsettled, folder).items()}


def unit_prices(release, named, products, members, details, folder=kanta.FOLDER):
    """For the medicine page: {vnr: (count, thousandths of a euro, 'tablet' | 'capsule')}, the list price of a package divided by its count of
    tablets or capsules. `named` is named_prices: the same accepted release, the same identity and the same price as the list price, so the
    price per unit exists only where the list price does. The count is read only when the register's pack text and Kanta's pack give the same
    total (packs.register_count, packs.kanta_count) and the register's form is a tablet or a capsule. Anything else, such as a sum of packs,
    another form, a disagreement or a missing field, gives no entry. The register's routes must be "by mouth" only (packs.is_oral). The price is rounded half up once, here, to the precision the page shows (packs.unit_cents), and the page only shows it.
    Never raises: then there is no price per unit, and the list price and the pack-size classes are not touched."""
    if not release.ok or not named:
        return {}
    try:
        entry = kanta.manifest(folder)[release.version]
        data = (folder / entry['file']).read_bytes()
        if hashlib.sha256(data).hexdigest() != release.sha256:
            raise ValueError('the saved release does not match the accepted one')
        theirs = kanta.pack_sizes(data)
        register = {p['vnr']: (p.get('pack'), p.get('unit'), p.get('form'), p.get('routes')) for packs in members.values() for p in packs}
        for v, product in products.items():
            if v in named and product.get('pack') is not None:
                register[v] = (product.get('pack'), details.get(v, {}).get('pack_unit'), product.get('form'), [r[0] for r in details.get(v, {}).get('routes') or ()])
        out = {}
        for v, (key, cents) in named.items():
            text, unit, form, routes = register.get(v, (None, None, None, None))
            kind = unit_kind(form) if is_oral(routes) else None
            count = register_count(text, unit)
            if not (kind and count and isinstance(cents, int) and cents > 0 and count == kanta_count(*theirs.get(key, ('', '', '', '')))):
                continue
            out[v] = (count, unit_cents(cents, count), kind)
        return out
    except Exception as error:  # never stop the shortage data: the page then shows no price per unit
        print(f'::warning::No unit prices: {type(error).__name__}: {ascii(str(error))}')
        return {}


def _code(release, vnr, group):
    """The code of a package of `group`, or ''. A code counts only when Kanta puts the package in the same group as the register;
    otherwise it is as good as missing."""
    theirs, code = release.packages.get(vnr) or ('', '')
    return code if theirs == group else ''


def _own_number(vnr, product, unsettled):
    """The register number a listed package stands for, or None when that is disputed: an old number without the checked `package_vnr`
    of build.register, or a number of `unsettled` (unsettled_numbers). Then nothing is compared with it: no price and no pack-size class."""
    number = vnr if product.get('current_vnr') == vnr else product.get('package_vnr')
    return number if number and not {vnr, number} & set(unsettled) else None


def unsettled_numbers(register_packs):
    """The numbers whose applicable register records disagree (build.register: `agreed` on group, flags and holder, `one_label` on name,
    strength and pack label): never counted as a confirmed alternative, and they get no list price."""
    return {vnr for vnr, record in register_packs.items() if not (record.get('agreed', True) and record.get('one_label', True))}


def size_classes(release, listed, products, members, group_key, unsettled=()):
    """For the medicine page: {listed vnr: {vnr of another package of its group: 'same' | 'other' | 'unconfirmed'}}, by the codes that `fields_for` counts.
    A package that is not named has no known class: a missing code is never read as another pack size. Without a usable release, without the
    listed package's own code, or with a disputed listed package (_own_number), no 'same' or 'other' is named, but a number of `unsettled` is
    still named `unconfirmed`, so the page does not list it: that comes from the register, not from Kanta."""
    out = {}
    try:
        for vnr in listed:
            product = products.get(vnr)
            group = group_key(product) if product is not None and level(product) != 'vet' else None
            if not group:
                continue
            mine = _entry(release, product, vnr)
            own_code = mine[1] if mine and mine[0] == group and _own_number(vnr, product, unsettled) else ''
            own = {vnr, product.get('current_vnr')}
            codes = {p['vnr']: _code(release, p['vnr'], group) for p in members.get(group, []) if p['vnr'] not in own}

            def size_class(v, code):
                if v in unsettled:
                    return 'unconfirmed'
                return ('same' if code == own_code else 'other') if own_code and code else None
            named = {v: c for v, code in sorted(codes.items()) if (c := size_class(v, code))}
            if named:
                out[vnr] = named
    except Exception:  # never stop the shortage data: the page then says that the pack size is not known
        return {}
    return out


def possible_packages(release, listed, products, members, register_packs):
    """{group: [code]}: packages that could be of a group although the register does not confirm it, by the identity rule of the research page
    (research.could_be_free): a Kanta number of the group that is not a package of the group in the register, not a listed number and not
    surely off the market, a number of the group whose register records disagree, and a register package of the group without a number
    (the code '' is not known)."""
    numbers = listed_numbers([dict(products.get(v, {}), NordicArticleNumber=v) for v in listed])
    unsettled = unsettled_numbers(register_packs)
    confirmed = {group: {p['vnr'] for p in packs} - unsettled for group, packs in members.items()}
    out = {}
    for group, packs in members.items():
        for vnr in {p['vnr'] for p in packs} & unsettled:
            if release.packages.get(vnr, ('', ''))[0] != group and could_be_free(vnr, numbers, register_packs):
                out.setdefault(group, []).append('')
    for vnr, (group, code) in release.packages.items():
        if group and vnr not in confirmed.get(group, ()) and could_be_free(vnr, numbers, register_packs):
            out.setdefault(group, []).append(code)
    for key, record in register_packs.items():
        if key.startswith('#') and could_be_free(key, numbers, register_packs):
            for group in {p['group'] for p in record['products'] if p['group']}:
                out.setdefault(group, []).append('')
    return out


def fields_for(release, vnr, product, listed, members, day, group_key, possible, unsettled=()):
    """The FIELDS of one listed package. `product` is its entry of build.register (None when the register does not have it), `members` the
    {group: [package]} that build.register filled, `possible` the answer of possible_packages, `listed` the VNRs of the shortage file, `day` the day the register was read for."""
    out = dict.fromkeys(FIELDS)
    if product is not None and level(product) == 'vet':
        return out
    out['alternative_pack_size'] = UNKNOWN
    group = group_key(product) if product is not None else None
    if not release.ok or not group or not _own_number(vnr, product, unsettled):
        return out
    # The same packages as `other_packages_count`: the rule and the day of build.register.
    own = {vnr, product.get('current_vnr')}
    available = [p for p in members.get(group, []) if p['vnr'] not in own and is_available_alternative(p, listed, day, True)]
    vnrs = {p['vnr'] for p in available}
    mine = _entry(release, product, vnr)
    code = mine[1] if mine and mine[0] == group else ''
    codes = {v: '' if v in unsettled else _code(release, v, group) for v in vnrs}
    same = {v for v in vnrs if code and codes[v] == code}
    # A package that could be one of the same size, but whose identity is not confirmed: no count is certain, not even none.
    if any(not code or other in ('', code) for other in possible.get(group, ())):
        # With an unknown code of its own and some alternatives it is the size that is not known, not only the identity.
        return dict(out, **{CONFIRMED: len(same)}) if code or not vnrs else out
    if not vnrs:
        return dict(zip(FIELDS, (NONE, 0, 0, 0)))
    if not code:
        return out
    other = {v for v in vnrs if codes[v] and codes[v] != code}
    if not same and len(other) < len(vnrs):
        return out
    # The number of licence holders is given only when every same-size alternative names one: a missing holder could be another company.
    packs = [p for p in available if p['vnr'] in same]
    holders = holder_count(packs) if all(holder_count([p]) for p in packs) else None
    return dict(zip(FIELDS, (SAME_SIZE if same else OTHER_SIZE_ONLY, len(same), len(other), holders)))


def assess(day, listed, products, members, group_key, register_packs, folder=kanta.FOLDER):
    """({vnr: FIELDS} for every VNR of `listed`, the verified release). `group_key` is build.group_key, `register_packs` the
    `packs` that build.register filled."""
    listed = set(listed)
    release = accepted(day, listed, products, group_key, folder)
    try:
        possible, unsettled = possible_packages(release, listed, products, members, register_packs), unsettled_numbers(register_packs)
        found = {v: fields_for(release, v, products.get(v), listed, members, day, group_key, possible, unsettled) for v in listed}
    except Exception as error:  # never stop the shortage data
        release = unusable(f'{type(error).__name__}: {error}', release.version)
        found = {v: fields_for(release, v, products.get(v), listed, members, day, group_key, {}) for v in listed}
    return found, release


def main():
    """The daily Kanta check: the latest snapshot against the register on disk and the release that covers today."""
    from build import ROOT, group_key, load_snapshots, register
    day = os.environ.get('LEDGER_DAY') or datetime.now(ZoneInfo('Europe/Helsinki')).date().isoformat()
    try:
        rows = load_snapshots()[0][-1][1]
        listed = {r['NordicArticleNumber'] for r in rows}
        members, packs = {}, {}
        products = register(ROOT / 'data/source/register.xml', listed, listed, members=members, day=day, packs=packs)
        found, release = assess(day, listed, products, members, group_key, packs, ROOT / 'data/kanta')
    except Exception as error:  # a check that cannot run says nothing about Kanta
        release = unusable(f'the check could not run: {type(error).__name__}: {error}')
        found = {}
    status = 'pass' if release.ok else 'fail'
    if release.ok:
        counts = Counter(f['alternative_pack_size'] for f in found.values() if f['alternative_pack_size'])
        print(f'Kanta {release.version} (valid {release.valid_from} to {release.valid_to}) passed for {day}: '
              + ', '.join(f'{value} {counts[value]}' for value in VALUES))
    else:
        print(f'::error::Kanta is not used for {day}, alternative_pack_size is unknown: {release.reason}')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write(f'status={status}\n')
    print(f'status={status}')
    return 0 if release.ok else 1


if __name__ == '__main__':
    sys.exit(main())
