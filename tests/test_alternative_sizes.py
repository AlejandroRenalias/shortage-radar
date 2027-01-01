"""The same-size labels from register and Kanta fixtures to their text: the counts of scripts/pack_size.py as site/lib.js sizeClass reads them."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_pack_size as fixture
from test_pack_size import GROUP, LARGE, SMALL, CODES, assess, data, fields  # noqa: F401 (`data` is a fixture)

import build
import pack_size as ps
from pack_size import size_classes, unsettled_numbers
from triage import level

ONE = dict(CODES, **{'100002': (GROUP, LARGE)})      # 100003 is the only alternative of the package's size
NONE_OF_SIZE = dict(ONE, **{'100003': (GROUP, LARGE)})

ROOT = Path(__file__).resolve().parents[1]
NODE = r'''
const fs = require('fs'), vm = require('vm');
const ctx = vm.createContext({URLSearchParams, Intl, Date, navigator: {language: 'en'}, localStorage: {getItem: () => 'en'}, document: {documentElement: {dataset: {}}}});
vm.runInContext(['i18n.js', 'lib.js'].map(f => fs.readFileSync('site/' + f, 'utf8')).join('\n') + '\nglobalThis.read = sizeClass;', ctx);
process.stdout.write(JSON.stringify(ctx.read(JSON.parse(process.argv[1]))));
'''


def label(data, vnr='100001', **kwargs):
    found, release = assess(data, **kwargs)
    assert release.ok, release.reason
    product = data[1][vnr]
    event = {k: product[k] for k in ('atc', 'substitution_group', 'other_packages_count')} | found[vnr] | {'impact': level(product)}
    run = subprocess.run(['node', '-e', NODE, json.dumps(event)], cwd=ROOT, capture_output=True, text=True, check=True)
    return json.loads(run.stdout)


def test_several_companies_and_one_company(data):
    # 100002 (Alfa) and 100003 (Beta) have the package's size.
    assert label(data) == {'key': 'many', 'atLeast': False, 'company': 'several'}
    both_beta = dict(CODES, **{'100002': (GROUP, LARGE), '100004': CODES['100001']})
    assert label(data, codes=both_beta) == {'key': 'many', 'atLeast': False, 'company': 'one'}


def test_one_alternative(data):
    codes = dict(CODES, **{'100002': (GROUP, LARGE)})
    assert label(data, codes=codes) == {'key': 'one', 'atLeast': False, 'company': 'one'}


def test_other_pack_size_only(data):
    codes = dict(CODES, **{'100002': (GROUP, LARGE), '100003': (GROUP, LARGE)})
    assert label(data, codes=codes) == {'key': 'none', 'other': 3}


def test_no_alternative_and_no_group(data):
    assert label(data, '200001', codes=dict(CODES)) == {'key': 'none', 'other': 0}
    assert label(data, '300001') == {'key': 'noswitch'}
    assert label(data, '400001') is None


def test_an_alternative_of_unsure_size_is_never_none(data):
    # No alternative with a code has the package's size, and one has no code: it could be of that size.
    codes = dict(CODES, **{'100002': (GROUP, ''), '100003': (GROUP, LARGE)})
    assert label(data, codes=codes) == {'key': 'unsure'}
    # One of the size and one without a code: "at least one", and no claim about the company.
    codes = dict(CODES, **{'100002': (GROUP, ''), '100004': (GROUP, LARGE)})
    assert label(data, codes=codes) == {'key': 'unsure', 'atLeast': True, 'company': ''}


def test_records_that_disagree_on_the_group_say_nothing(tmp_path):
    xml = fixture.register_xml().replace('<Pakkaus Laakevalmiste-ref="a"><VNR-numero>100001</VNR-numero>',
                                         '<Pakkaus Laakevalmiste-ref="d"><VNR-numero>100001</VNR-numero></Pakkaus>'
                                         '<Pakkaus Laakevalmiste-ref="a"><VNR-numero>100001</VNR-numero>', 1)
    path = tmp_path / 'register.xml'
    path.write_text(xml, encoding='utf-8')
    members, packs = {}, {}
    products = build.register(path, set(fixture.REGISTER), fixture.LISTED, members=members, day=fixture.DAY, packs=packs)
    assert products['100001']['substitution_group'] is None
    assert label((tmp_path, products, members, packs)) is None


def open_label(confirmed):
    return {'key': 'unsure', 'open': True, 'confirmed': confirmed, 'atLeast': confirmed > 0, 'company': ''}


# A Kanta number that the register does not have as a package of the group could be the package it looks like (research.could_be_free).
@pytest.mark.parametrize('base', [NONE_OF_SIZE, ONE, CODES], ids=['none', 'one', 'many'])
@pytest.mark.parametrize('code', [SMALL, ''], ids=['same size', 'no size code'])
def test_an_unconfirmed_package_of_the_size_makes_the_count_unsure(data, base, code):
    confirmed = {'NONE_OF_SIZE': 0, 'ONE': 1, 'CODES': 2}[next(k for k, v in (('NONE_OF_SIZE', NONE_OF_SIZE), ('ONE', ONE), ('CODES', CODES)) if v is base)]
    assert label(data, codes=dict(base, **{'100009': (GROUP, code)})) == open_label(confirmed)


@pytest.mark.parametrize('extra', [{'100009': (GROUP, LARGE)}, {'100009': ('0050', SMALL)}],
                         ids=['another size', 'another group'])
def test_a_package_that_cannot_be_of_the_size_leaves_the_count_certain(data, extra):
    assert label(data, codes=dict(ONE, **extra)) == {'key': 'one', 'atLeast': False, 'company': 'one'}
    assert label(data, codes=dict(NONE_OF_SIZE, **extra)) == {'key': 'none', 'other': 3}


def test_a_listed_number_is_not_a_possible_alternative(data):
    codes = dict(ONE, **{'100009': (GROUP, SMALL)})
    assert label(data, codes=codes) == open_label(1)
    assert label(data, codes=codes, listed=fixture.LISTED | {'100009'})['key'] == 'one'


def test_a_package_the_register_has_off_the_market_is_ruled_out(data):
    off = dict(data[3], **{'100009': {'old': set(), 'market': 'no', 'products': []}})
    assert label((*data[:3], off), codes=dict(ONE, **{'100009': (GROUP, SMALL)}))['key'] == 'one'


def test_a_register_package_without_a_number_could_be_of_the_size(data):
    unnumbered = lambda group: dict(data[3], **{'#9': {'old': set(), 'market': 'yes', 'products': [{'group': group}]}})
    assert label((*data[:3], unnumbered(GROUP)), codes=ONE) == open_label(1)
    assert label((*data[:3], unnumbered('0050')), codes=ONE)['key'] == 'one'


def holders(data, **companies):
    """The register data with the holder text of some packages of the group replaced."""
    members = {g: [dict(p, company=companies.get('v' + p['vnr'], p['company'])) for p in packs] for g, packs in data[2].items()}
    return (data[0], data[1], members, data[3])


BETA_ONLY = dict(CODES, **{'100002': (GROUP, LARGE), '100004': CODES['100001']})    # 100003 and 100004, both Beta


@pytest.mark.parametrize('companies', [{'v100003': ''}, {'v100004': ' '}], ids=['first', 'second'])
def test_a_missing_holder_means_no_claim_about_companies(data, companies):
    assert label(holders(data, **companies), codes=BETA_ONLY) == {'key': 'many', 'atLeast': False, 'company': ''}


def test_a_missing_holder_of_another_size_or_of_none_does_not_hide_a_complete_claim(data):
    assert label(holders(data, v100002=''), codes=BETA_ONLY) == {'key': 'many', 'atLeast': False, 'company': 'one'}
    assert label(holders(data), codes=ONE) == {'key': 'one', 'atLeast': False, 'company': 'one'}
    assert label(holders(data, v100003=''), codes=ONE) == {'key': 'one', 'atLeast': False, 'company': ''}


def test_the_daily_check_accepts_a_same_size_row_without_a_holder_count():
    from validate_daily import pack_size_problem
    row = {'alternative_pack_size': 'same_size', 'same_size_alternatives': 2, 'other_size_alternatives': 0, 'same_size_holders': None,
           'impact': 'substitute', 'alternatives': 2, 'kanta_sha256': 'x'}
    assert pack_size_problem(row) is None
    assert pack_size_problem(dict(row, same_size_holders=3))
    assert pack_size_problem(dict(row, same_size_alternatives=None))
    assert pack_size_problem(dict(row, alternative_pack_size='other_size_only', same_size_alternatives=0, other_size_alternatives=2))


def with_records(tmp_path, vnr, *records):
    """The fixture register with further records of one number: (market, entry date, exit date) each, of a product without a group."""
    extra = ''.join(f'<Pakkaus Laakevalmiste-ref="e"><VNR-numero>{vnr}</VNR-numero><Kaupanolo><Kaupan>{market}</Kaupan>'
                    f'<Kauppaantulopaiva>{entry}</Kauppaantulopaiva><Kaupastapoistumispaiva>{exit_}</Kaupastapoistumispaiva></Kaupanolo></Pakkaus>'
                    for market, entry, exit_ in records)
    path = tmp_path / 'register.xml'
    path.write_text(fixture.register_xml().replace('<Pakkaus ', extra + '<Pakkaus ', 1), encoding='utf-8')
    members, packs = {}, {}
    products = build.register(path, set(fixture.REGISTER), fixture.LISTED, members=members, day=fixture.DAY, packs=packs)
    return tmp_path, products, members, packs


@pytest.mark.parametrize(('vnr', 'codes', 'confirmed'), [('100003', ONE, 0), ('100002', CODES, 1), ('100003', CODES, 1)],
                         ids=['the only one', 'first of two', 'second of two'])
def test_a_number_whose_applicable_records_disagree_is_not_confirmed(tmp_path, vnr, codes, confirmed):
    assert label(with_records(tmp_path, vnr, ('0', '', '')), codes=codes) == open_label(confirmed)


def test_an_expired_old_record_leaves_the_alternative_confirmed(tmp_path):
    replaced = with_records(tmp_path, '100003', ('0', '2020-01-01', '2021-01-01'))
    assert label(replaced, codes=ONE) == {'key': 'one', 'atLeast': False, 'company': 'one'}
    assert label(replaced, codes=CODES) == {'key': 'many', 'atLeast': False, 'company': 'several'}


def test_a_disagreeing_number_is_named_unconfirmed_for_the_medicine_page(tmp_path):
    tmp_path, products, members, packs = with_records(tmp_path, '100003', ('0', '', ''))
    _, release = assess((tmp_path, products, members, packs))
    classes = size_classes(release, fixture.LISTED, products, members, build.group_key, unsettled_numbers(packs))['100001']
    assert classes['100003'] == 'unconfirmed' and classes['100002'] == 'same' and classes['100004'] == 'other'


def test_records_that_disagree_only_on_the_pack_label_are_not_confirmed_either(tmp_path):
    # A second record of 100003 with the same group, flags and holder, but another pack text.
    path = tmp_path / 'register.xml'
    extra = ('<Pakkaus Laakevalmiste-ref="b"><VNR-numero>100003</VNR-numero><Pakkauskokoteksti>1 x 30</Pakkauskokoteksti><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo>'
             '<SaatavuushairioTiedot><Saatavuushairio>0</Saatavuushairio></SaatavuushairioTiedot></Pakkaus>')
    path.write_text(fixture.register_xml().replace('<Pakkaus ', extra + '<Pakkaus ', 1), encoding='utf-8')
    members, packs = {}, {}
    products = build.register(path, set(fixture.REGISTER), fixture.LISTED, members=members, day=fixture.DAY, packs=packs)
    records = tmp_path, products, members, packs
    found, release = assess(records, codes=CODES)
    assert found['100001'][ps.CONFIRMED] == 1
    classes = size_classes(release, fixture.LISTED, products, members, build.group_key, unsettled_numbers(packs))['100001']
    assert classes['100003'] == 'unconfirmed' and classes['100002'] == 'same'


def test_a_real_none_stays_none(tmp_path):
    assert label(with_records(tmp_path, '100003', ('0', '', '')), '200001', codes=CODES) == {'key': 'none', 'other': 0}


def test_a_listed_pack_without_a_size_code_keeps_an_unconfirmed_package_out(tmp_path):
    # The listed pack 100001 has no Kanta size code: no class is known, so nothing is same or other, but 100003 is still excluded.
    records = with_records(tmp_path, '100003', ('0', '', ''))
    found, release = assess(records, codes=dict(CODES, **{'100001': (GROUP, '')}))
    assert release.ok and found['100001'] == fields('unknown')
    classes = size_classes(release, fixture.LISTED, records[1], records[2], build.group_key, unsettled_numbers(records[3]))
    assert classes['100001'] == {'100003': 'unconfirmed'}


def test_a_day_without_a_kanta_release_keeps_an_unconfirmed_package_out(tmp_path):
    # Whether register records disagree is known without Kanta: no class is named, and 100003 is still excluded.
    tmp_path, products, members, packs = with_records(tmp_path, '100003', ('0', '', ''))
    release = ps.unusable('no saved release with status ok covers the day')
    classes = size_classes(release, fixture.LISTED, products, members, build.group_key, unsettled_numbers(packs))
    assert classes['100001'] == {'100003': 'unconfirmed'} and {c for named in classes.values() for c in named.values()} == {'unconfirmed'}


def disputed(tmp_path, xml, listed):
    """(label, size fields, row classes) of the listed number of `listed` with the register `xml`."""
    path = tmp_path / 'register.xml'
    path.write_text(xml, encoding='utf-8')
    members, packs = {}, {}
    products = build.register(path, set(fixture.REGISTER) | listed, listed, members=members, day=fixture.DAY, packs=packs)
    records = tmp_path, products, members, packs
    found, release = assess(records, listed=listed)
    assert release.ok, release.reason
    vnr = min(listed)
    classes = size_classes(release, listed, products, members, build.group_key, unsettled_numbers(packs)).get(vnr, {})
    return label(records, vnr, listed=listed), found[vnr], classes


def test_a_listed_package_whose_records_disagree_is_not_compared(tmp_path):
    extra = ('<Pakkaus Laakevalmiste-ref="a"><VNR-numero>100001</VNR-numero><Pakkauskokoteksti>1 x 30</Pakkauskokoteksti><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo>'
             '<SaatavuushairioTiedot><Saatavuushairio>0</Saatavuushairio></SaatavuushairioTiedot></Pakkaus>')
    xml = fixture.register_xml().replace('<Pakkaus ', extra + '<Pakkaus ', 1)
    assert disputed(tmp_path, xml, {'100001'}) == ({'key': 'unsure'}, fields('unknown'), {})


def with_old_number(*claimants):
    """The fixture register in which each of `claimants` names 100009 as its old number."""
    xml = fixture.register_xml()
    for vnr in claimants:
        xml = xml.replace(f'<VNR-numero>{vnr}</VNR-numero>', f'<VNR-numero>{vnr}</VNR-numero><VanhaVNR>100009</VanhaVNR>')
    return xml


def test_an_old_number_claimed_by_two_packages_is_not_compared(tmp_path):
    # 200001 is an ordinary listed package, by which the release is accepted. The group of 100009 is not known, so no label is given at all.
    assert disputed(tmp_path, with_old_number('100001', '100002'), {'100009', '200001'}) == (None, fields('unknown'), {})


def test_an_old_number_of_one_package_is_compared(tmp_path):
    _, found, classes = disputed(tmp_path, with_old_number('100001'), {'100009'})
    assert found['alternative_pack_size'] == ps.SAME_SIZE and classes['100002'] == 'same'
