"""Price per tablet or capsule (scripts/pack_size.py unit_prices, packs.register_count, kanta.pack_sizes) on small fixtures. No network."""
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import kanta
import pack_size as ps
from packs import kanta_count, register_count, unit_kind
from slices import package_shards
from test_pack_size import DAY, GROUP

VERSION = '2026.024'


# --- the count: one safe number or nothing --------------------------------------------------------------------------------------------

K = lambda text, mult, size, unit: (text, mult, size, unit)
COUNT_CASES = [
    # register text, register unit, Kanta (text, multiplier, size, unit), the count
    ('plain count', '100', 'kpl', K('100 fol', '1', '100', 'fol'), 100),
    ('plain count, no register unit', '30', '', K('30 kpl', '1', '30', 'kpl'), 30),
    ('multipack', '3 x 28', 'kpl', K('3 x 28 fol', '3', '28', 'fol'), 84),
    ('total with the multipack in brackets', '180 (3 x 60)', 'kpl', K('180 kpl', '1', '180', 'kpl'), 180),
    ('three factors in the brackets', '180 (3 x 60 x 1)', 'kpl', K('180 kpl', '1', '180', 'kpl'), 180),
    ('60 x 1', '60 x 1', '', K('60 fol', '1', '60', 'fol'), 60),
    ('60 x 1, both written as a multipack', '60 x 1', 'kpl', K('60 x 1 fol', '60', '1', 'fol'), 60),
    ('a multipack in front of brackets', '3 x 60 (180)', 'kpl', K('180 kpl', '1', '180', 'kpl'), None),
    ('mixed pack', '11 + 42', 'kpl', K('53 fol', '1', '53', 'fol'), None),
    ('mixed pack with strengths', '14 (25 mg) + 14 (12.5 mg)', 'kpl', K('28 fol', '1', '28', 'fol'), None),
    ('the two sources disagree', '100', 'kpl', K('98 fol', '1', '98', 'fol'), None),
    ('the two sources disagree on a multipack', '3 x 28', 'kpl', K('2 x 28 fol', '2', '28', 'fol'), None),
    ('the total in brackets is not the multipack', '180 (3 x 59)', 'kpl', K('180 kpl', '1', '180', 'kpl'), None),
    ('Kanta has no pack data', '100', 'kpl', None, None),
    ('Kanta text and its numbers disagree', '100', 'kpl', K('100 fol', '1', '90', 'fol'), None),
    ('Kanta unit is not a count', '100', 'kpl', K('100 ml', '1', '100', 'ml'), None),
    ('register unit is not a count', '100', 'ml', K('100 fol', '1', '100', 'fol'), None),
    ('no register text', '', 'kpl', K('100 fol', '1', '100', 'fol'), None),
    ('zero', '0', 'kpl', K('0 fol', '1', '0', 'fol'), None),
]


@pytest.mark.parametrize('name,text,unit,kanta,count', COUNT_CASES, ids=[c[0] for c in COUNT_CASES])
def test_the_count_is_the_same_total_in_both_sources_or_nothing(name, text, unit, kanta, count):
    own, theirs = register_count(text, unit), kanta_count(*kanta) if kanta else None
    assert (own if own is not None and own == theirs else None) == count


def test_only_tablets_and_capsules_have_a_kind():
    assert unit_kind('tabletti, kalvopäällysteinen') == 'tablet'
    assert unit_kind('depottabletti') == 'tablet'
    assert unit_kind('resoribletti') == 'tablet'
    assert unit_kind('kapseli, kova') == 'capsule'
    assert unit_kind('depotkapseli, kova') == 'capsule'
    for form in ('injektioneste, liuos', 'infuusiokonsentraatti', 'voide', 'silmätipat, liuos', 'oraaliliuos', 'laastari', 'peräpuikko', 'inhalaatiosumute', 'jauhe', ''):
        assert unit_kind(form) is None, form


# --- from the register and the accepted release -------------------------------------------------------------------------------------

PACKS = {
    # vnr: (register text, register unit, form, Kanta (text, mult, size, unit), price in cents or '', Reseptistatus)
    '100001': ('100', 'kpl', 'tabletti', K('100 fol', '1', '100', 'fol'), '815', '1'),
    '100002': ('98', 'kpl', 'tabletti', K('98 fol', '1', '98', 'fol'), '814', '1'),
    '100003': ('3 x 28', 'kpl', 'kapseli, kova', K('3 x 28 fol', '3', '28', 'fol'), '840', '1'),
    '100004': ('11 + 42', 'kpl', 'tabletti', K('53 fol', '1', '53', 'fol'), '900', '1'),
    '100005': ('100', 'kpl', 'tabletti', K('90 fol', '1', '90', 'fol'), '900', '1'),
    '100006': ('50', 'ml', 'injektioneste, liuos', K('50 ml', '1', '50', 'ml'), '900', '1'),
    '100007': ('100', 'kpl', 'tabletti', K('100 fol', '1', '100', 'fol'), '', '1'),
    '100008': ('100', 'kpl', 'tabletti', K('100 fol', '1', '100', 'fol'), '500', '0'),
    '100009': ('30', 'kpl', 'tabletti', None, '300', '1'),
    '100010': ('180 (3 x 60)', 'kpl', 'kapseli, kova', K('180 kpl', '1', '180', 'kpl'), '1800', '1'),
}


def pack_xml(vnr, text, unit, product, extra=''):
    return (f'<Pakkaus Laakevalmiste-ref="{product}"><VNR-numero>{vnr}</VNR-numero><Pakkauskokoteksti>{text}</Pakkauskokoteksti>'
            f'<Pakkauskokoyksikko value="{unit}"/><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo>'
            f'<SaatavuushairioTiedot><Saatavuushairio>0</Saatavuushairio></SaatavuushairioTiedot></Pakkaus>{extra}')


def product_xml(key, form):
    return (f'<Laakevalmiste id="{key}"><Kauppanimi>Testol</Kauppanimi><Vahvuus>5 mg</Vahvuus><Laakemuoto value="{form}"/>'
            f'<ATC-koodi id="N02BE01" value="x"/><Substituutioryhma id="{GROUP}" value="{GROUP}"/><Myyntilupa><Haltija>Alfa Oy</Haltija></Myyntilupa></Laakevalmiste>')


def register_xml(packs, repeat=()):
    forms = {}
    body = ''
    for vnr, (text, unit, form, *_) in packs.items():
        body += pack_xml(vnr, text, unit, forms.setdefault(form, f'f{len(forms)}'))
    for vnr, text, unit, form in repeat:
        body += pack_xml(vnr, text, unit, forms.setdefault(form, f'f{len(forms)}'))
    return f'<Perusrekisteri><Ajopvm>{DAY}</Ajopvm>{body}{"".join(product_xml(key, form) for form, key in forms.items())}</Perusrekisteri>'


def release_zip(packs, with_sizes=True):
    def element(vnr, kanta, price, status):
        size = ''
        if kanta and with_sizes:
            text, mult, number, unit = kanta
            size = f'<Pakkaus><KokoTeksti>{text}</KokoTeksti><Kokokerroin>{mult}</Kokokerroin><Koko>{number}</Koko><Yksikko>{unit}</Yksikko></Pakkaus>'
        return (f'<Laakepakkaus><Yksilointitiedot><Yksilointitunnus>{vnr}</Yksilointitunnus><TunnuksenTyyppi>1</TunnuksenTyyppi>{size}</Yksilointitiedot>'
                f'<Laakevaihto><Substituutioryhma>{GROUP}</Substituutioryhma></Laakevaihto><Hintatiedot><VerollinenMyyntihinta>{price}</VerollinenMyyntihinta></Hintatiedot>'
                f'<MuutTiedot><Reseptistatus>{status}</Reseptistatus></MuutTiedot></Laakepakkaus>')
    xml = (f'<Laaketietokanta xmlns="http://www.kanta.fi/skeemat/laaketietokanta/2022"><Versionumero>{VERSION}</Versionumero>'
           f'{"".join(element(v, p[3], p[4], p[5]) for v, p in packs.items())}</Laaketietokanta>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr('export.xml', xml)
    return data.getvalue()


def run(tmp_path, packs=PACKS, listed=('100001',), unsettled=None, with_sizes=True, repeat=(), data=None):
    """The unit prices as build() finds them: build.register, then pack_size.named_prices and pack_size.unit_prices."""
    path = tmp_path / 'register.xml'
    path.write_text(register_xml(packs, repeat), encoding='utf-8')
    members, details, registered = {}, {}, {}
    listed = set(listed)
    products = build.register(path, listed, listed, members=members, details=details, day=DAY, packs=registered)
    data = data or release_zip(packs, with_sizes)
    (tmp_path / 'r.zip').write_bytes(data)
    (tmp_path / 'manifest.json').write_text(json.dumps([{'version': VERSION, 'file': 'r.zip'}]), encoding='utf-8')
    release = ps.Release(True, '', VERSION, '2026-12-01', '2026-12-14', hashlib.sha256(data).hexdigest(), {v: (GROUP, '') for v in packs})
    unsettled = ps.unsettled_numbers(registered) if unsettled is None else unsettled
    named = ps.named_prices(release, listed, products, members, build.group_key, unsettled, tmp_path)
    return ps.unit_prices(release, named, products, members, details, tmp_path), {v: c for v, (_, c) in named.items()}


def test_a_safe_count_gives_the_unit_price_from_the_same_price_as_the_list_price(tmp_path):
    units, prices = run(tmp_path)
    assert prices['100001'] == 815
    assert units['100001'] == (100, 82, 'tablet')            # 8.15 EUR / 100 = 0.0815 EUR, 0.082 rounded to thousandths
    assert units['100002'] == (98, 83, 'tablet')             # 8.14 / 98 = 0.0831
    assert units['100003'] == (84, 100, 'capsule')           # 8.40 / 84 = 0.100
    assert units['100010'] == (180, 100, 'capsule')          # 18.00 / 180 = 0.100
    assert set(units) <= {v for v, c in prices.items() if c}  # a unit price exists only where the list price does


def test_mixed_disagreeing_unknown_liquid_and_unpriced_packages_get_nothing(tmp_path):
    units, prices = run(tmp_path)
    assert '100004' not in units       # 11 + 42
    assert '100005' not in units       # register 100, Kanta 90
    assert '100006' not in units       # an injection
    assert '100007' not in units and prices['100007'] is None   # no price
    assert '100008' not in units and '100008' not in prices     # self-care: no list price
    assert '100009' not in units       # Kanta has no pack data


def test_disputed_records_get_no_unit_price(tmp_path):
    assert '100001' not in run(tmp_path, unsettled={'100001'})[0]
    assert '100002' not in run(tmp_path, unsettled={'100002'})[0]
    # An applicable second record of the number with another count or form is a dispute: the same rule as the price.
    units, _ = run(tmp_path, repeat=[('100002', '100', 'kpl', 'tabletti')])
    assert '100002' not in units and units['100001'][0] == 100
    units, _ = run(tmp_path, repeat=[('100002', '98', 'kpl', 'kapseli, kova')])
    assert '100002' not in units


def test_a_unit_price_is_computed_once_for_the_price_and_the_count(tmp_path):
    units, prices = run(tmp_path)
    for vnr, (count, milli, kind) in units.items():
        assert milli == (prices[vnr] * 20 + count) // (2 * count)


def test_a_release_without_pack_data_hides_the_unit_price_and_keeps_the_price(tmp_path):
    units, prices = run(tmp_path, with_sizes=False)
    assert units == {} and prices['100001'] == 815


def test_missing_kanta_data_never_raises(tmp_path, capsys):
    path = tmp_path
    units, _ = run(path)
    assert units
    # A release that does not match its hash, an unusable release and a broken file give nothing and no error.
    assert ps.unit_prices(ps.unusable('x'), {}, {}, {}, {}) == {}
    release = ps.Release(True, '', VERSION, '2026-12-01', '2026-12-14', '0' * 64, {})
    assert ps.unit_prices(release, {'100001': ('100001', 815)}, {}, {}, {}, tmp_path) == {}
    assert 'No unit prices' in capsys.readouterr().out
    # A file that is not a zip: no unit price, and the list price is not reached either (the same warning as before).
    units, prices = run(tmp_path, data=b'not a zip')
    assert units == {} and prices == {}


def test_kanta_pack_sizes_reads_the_original(tmp_path):
    found = kanta.pack_sizes(release_zip(PACKS))
    assert found['100001'] == ('100 fol', '1', '100', 'fol')
    assert found['100003'] == ('3 x 28 fol', '3', '28', 'fol')
    assert found['100009'] == ('', '', '', '')


def test_a_data_file_has_the_unit_prices_of_its_packages_and_their_groups():
    events = [{'NordicArticleNumber': '100001', 'substitution_group': GROUP}]
    groups = {GROUP: {'available': [{'vnr': '100002'}], 'short': [{'vnr': '100006'}]}}
    units = {'100001': (100, 82, 'tablet'), '100002': (98, 83, 'tablet'), '100006': (30, 5, 'capsule'), '999999': (1, 1, 'tablet')}
    shards = package_shards(events, {}, groups, prices={'100001': 815, '100002': 814, '100006': 150}, price_period={'from': 'a', 'to': 'b'}, units=units)
    assert shards['01']['units'] == {'100001': [100, 82, 'tablet'], '100002': [98, 83, 'tablet'], '100006': [30, 5, 'capsule']}
    assert shards['00']['units'] == {}
    assert package_shards(events, {}, groups)['01']['units'] == {}
