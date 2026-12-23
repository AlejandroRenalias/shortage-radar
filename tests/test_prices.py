"""List prices of the medicine page (scripts/pack_size.py prices, kanta.prescription_prices) on small fixtures. No network."""
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import kanta
import pack_size as ps
from slices import package_shards
from test_pack_size import CODES, GROUP, LISTED, DAY, REGISTER, register_xml

VERSION = '2026.024'


def release_zip(packages):
    """`packages`: {vnr: (group, Reseptistatus, price in cents or '')}."""
    body = ''.join(
        f'<Laakepakkaus><Yksilointitiedot><Yksilointitunnus>{vnr}</Yksilointitunnus><TunnuksenTyyppi>1</TunnuksenTyyppi></Yksilointitiedot>'
        f'<Laakevaihto><Substituutioryhma>{group}</Substituutioryhma></Laakevaihto><Hintatiedot><VerollinenMyyntihinta>{cents}</VerollinenMyyntihinta></Hintatiedot>'
        f'<MuutTiedot><Reseptistatus>{status}</Reseptistatus></MuutTiedot></Laakepakkaus>' for vnr, (group, status, cents) in packages.items())
    xml = (f'<Laaketietokanta xmlns="http://www.kanta.fi/skeemat/laaketietokanta/2022"><Versionumero>{VERSION}</Versionumero>{body}</Laaketietokanta>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr('export.xml', xml)
    return data.getvalue()


PACKAGES = {vnr: (group, '1', str(1000 + i)) for i, (vnr, (group, _)) in enumerate(sorted(CODES.items()))}


def run(tmp_path, packages=PACKAGES, unsettled=(), sha=None):
    path = tmp_path / 'register.xml'
    path.write_text(register_xml(), encoding='utf-8')
    members = {}
    products = build.register(path, set(REGISTER), LISTED, members=members, day=DAY, packs={})
    data = release_zip(packages)
    folder = tmp_path / 'kanta'
    folder.mkdir(exist_ok=True)
    (folder / 'r.zip').write_bytes(data)
    (folder / 'manifest.json').write_text(json.dumps([{'version': VERSION, 'file': 'r.zip'}]), encoding='utf-8')
    release = ps.Release(True, '', VERSION, '2026-12-01', '2026-12-14', sha or hashlib.sha256(data).hexdigest(),
                         {v: (p[0], '') for v, p in packages.items()})
    return ps.prices(release, LISTED, products, members, build.group_key, unsettled, folder)


def test_only_prescription_packages_get_a_price_and_zero_or_none_is_no_price(tmp_path):
    packages = dict(PACKAGES, **{'100002': (GROUP, '0', '500'), '100003': (GROUP, '1', '0'), '100004': (GROUP, '1', '')})
    found = run(tmp_path, packages)
    assert found['100001'] == 1000
    assert '100002' not in found  # self-care
    assert found['100003'] is None and found['100004'] is None
    assert '400001' not in found  # veterinary, even when the file has it


def test_records_that_disagree_and_another_group_get_no_price(tmp_path):
    assert '100002' not in run(tmp_path, unsettled={'100002'})
    assert '100001' not in run(tmp_path, unsettled={'100001'})
    found = run(tmp_path, dict(PACKAGES, **{'100002': ('0999', '1', '500'), '100001': ('0999', '1', '500')}))
    assert '100002' not in found and '100001' not in found


def test_an_unusable_release_or_a_changed_file_gives_no_price(tmp_path, capsys):
    assert ps.prices(ps.unusable('x'), LISTED, {}, {}, build.group_key) == {}
    assert run(tmp_path, sha='0' * 64) == {}
    assert 'No prices' in capsys.readouterr().out


def fee_of(tmp_path, pairs, sha=None):
    data = release_zip({})
    body = ''.join(f'<Laakepakkaus><Hintatiedot><VerotonHinta>{net}</VerotonHinta><VerollinenMyyntihinta>{gross}</VerollinenMyyntihinta></Hintatiedot></Laakepakkaus>' for net, gross in pairs)
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, 'w') as new:
        new.writestr('export.xml', old.read('export.xml').decode().replace('</Laaketietokanta>', body + '</Laaketietokanta>'))
    (tmp_path / 'r.zip').write_bytes(out.getvalue())
    (tmp_path / 'manifest.json').write_text(json.dumps([{'version': VERSION, 'file': 'r.zip'}]), encoding='utf-8')
    return ps.dispensing_fee(ps.Release(True, '', VERSION, '2026-12-01', '2026-12-14', sha or hashlib.sha256(out.getvalue()).hexdigest(), {}), tmp_path)


def test_the_dispensing_fee_is_known_only_with_the_tax_that_it_was_read_with(tmp_path, capsys):
    # 7.17 EUR and 13.5% are 8.14 EUR; the fee of 2.17 EUR is then 2.46 EUR. A package without a price says nothing about the tax.
    assert fee_of(tmp_path, [(717, 814), (100, 114), (0, 0), ('', '')]) == 246
    assert capsys.readouterr().out == ''
    for pairs in ([(717, 814), (1000, 1140)], [(717, 817)], [], [(0, 0)]):
        assert fee_of(tmp_path, pairs) is None and 'another VAT' in capsys.readouterr().out
    assert fee_of(tmp_path, [(717, 814)], sha='0' * 64) is None and ps.dispensing_fee(ps.unusable('x')) is None


def test_a_data_file_has_the_fee_only_with_prices():
    period = {'from': '2026-12-01', 'to': '2026-12-14'}
    assert package_shards([], {}, prices={'100001': 100}, price_period=period, fee=246)['01']['dispensing_fee'] == 246
    assert package_shards([], {}, prices={}, price_period=period, fee=246)['01'].get('dispensing_fee') is None and package_shards([], {})['01'].get('dispensing_fee') is None


def test_a_file_without_the_prescription_status_raises(tmp_path):
    try:
        kanta.prescription_prices(release_zip({'100001': (GROUP, '', '100')}))
    except ValueError:
        return
    raise AssertionError('accepted')


def test_a_data_file_has_the_prices_of_its_packages_and_their_groups():
    events = [{'NordicArticleNumber': '100001', 'substitution_group': GROUP}]
    groups = {GROUP: {'available': [{'vnr': '100002'}], 'short': [{'vnr': '100006'}]}}
    shards = package_shards(events, {}, groups, prices={'100001': 1, '100002': None, '100006': 3, '999999': 4}, price_period={'from': 'a', 'to': 'b'})
    assert shards['01']['prices'] == {'100001': 1, '100002': None, '100006': 3}
    assert shards['01']['price_period'] == {'from': 'a', 'to': 'b'}
    assert shards['00']['prices'] == {}
    assert package_shards(events, {}, groups)['01']['price_period'] is None


def run_register(tmp_path, xml, listed):
    """Prices as build() computes them, from register text: build.register, then the unnamed numbers, then pack_size.prices."""
    path = tmp_path / 'register.xml'
    path.write_text(xml, encoding='utf-8')
    members, packs = {}, {}
    products = build.register(path, set(listed), listed, members=members, day=DAY, packs=packs)
    numbers = {p['vnr'] for group in members.values() for p in group} | set(listed)
    data = release_zip({v: (GROUP, '1', str(1000 + int(v) % 1000)) for v in numbers})
    (tmp_path / 'r.zip').write_bytes(data)
    (tmp_path / 'manifest.json').write_text(json.dumps([{'version': VERSION, 'file': 'r.zip'}]), encoding='utf-8')
    release = ps.Release(True, '', VERSION, '2026-12-01', '2026-12-14', hashlib.sha256(data).hexdigest(),
                         {v: (GROUP, '') for v in numbers})
    return ps.prices(release, listed, products, members, build.group_key, ps.unsettled_numbers(packs), tmp_path)


def pack_xml(vnr, size='100', unit='kpl', product='a', old=()):
    return (f'<Pakkaus Laakevalmiste-ref="{product}"><VNR-numero>{vnr}</VNR-numero>{"".join(f"<VanhaVNR>{x}</VanhaVNR>" for x in old)}'
            f'<Pakkauskokoteksti>{size}</Pakkauskokoteksti><Pakkauskokoyksikko value="{unit}"/><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo>'
            '<SaatavuushairioTiedot><Saatavuushairio>0</Saatavuushairio></SaatavuushairioTiedot></Pakkaus>')


def product_xml(key, name='Testol', strength='5 mg'):
    return (f'<Laakevalmiste id="{key}"><Kauppanimi>{name}</Kauppanimi><Vahvuus>{strength}</Vahvuus><Laakemuoto value="tabletti"/>'
            f'<ATC-koodi id="N02BE01" value="x"/><Substituutioryhma id="{GROUP}" value="{GROUP}"/></Laakevalmiste>')


def register_of(*packs, products=(product_xml('a'),)):
    return f'<Perusrekisteri><Ajopvm>{DAY}</Ajopvm>{"".join(packs)}{"".join(products)}</Perusrekisteri>'


def test_records_of_one_number_that_disagree_on_size_or_label_get_no_price(tmp_path):
    # The listed package (100001) and an alternative (100002): an applicable 30-unit record beside the 100-unit one.
    for broken in ({'size': '30'}, {'unit': 'ml'}, {'product': 'b'}):
        xml = register_of(pack_xml('100001'), pack_xml('100001', **broken), pack_xml('100002'), pack_xml('100002', **broken), pack_xml('100003'),
                          products=(product_xml('a'), product_xml('b', strength='10 mg')))
        assert run_register(tmp_path, xml, {'100001'}) == {'100003': 1003}, broken
    # The same record twice agrees.
    xml = register_of(pack_xml('100001'), pack_xml('100001'), pack_xml('100002'))
    assert run_register(tmp_path, xml, {'100001'}) == {'100001': 1001, '100002': 1002}


def test_an_old_number_is_priced_only_when_one_package_claims_it(tmp_path):
    one = register_of(pack_xml('100001', size='100', old=['100009']), pack_xml('100002', size='28'))
    assert run_register(tmp_path, one, {'100009'})['100009'] == 1001
    two = register_of(pack_xml('100001', size='100', old=['100009']), pack_xml('100002', size='28', old=['100009']))
    assert '100009' not in run_register(tmp_path, two, {'100009'})
    # A current number on two records is not an identity of the old number either.
    repeated = register_of(pack_xml('100001', old=['100009']), pack_xml('100001'), pack_xml('100002'))
    assert '100009' not in run_register(tmp_path, repeated, {'100009'})
