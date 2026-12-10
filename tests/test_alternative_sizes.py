"""The same-size labels from register and Kanta fixtures to their text: the counts of scripts/pack_size.py as site/lib.js sizeClass reads them."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_pack_size as fixture
from test_pack_size import GROUP, LARGE, CODES, assess, data  # noqa: F401 (`data` is a fixture)

from triage import level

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
    assert label(data, codes=codes) == {'key': 'one', 'atLeast': True, 'company': ''}


def test_records_that_disagree_on_the_group_say_nothing(tmp_path):
    import build
    xml = fixture.register_xml().replace('<Pakkaus Laakevalmiste-ref="a"><VNR-numero>100001</VNR-numero>',
                                         '<Pakkaus Laakevalmiste-ref="d"><VNR-numero>100001</VNR-numero></Pakkaus>'
                                         '<Pakkaus Laakevalmiste-ref="a"><VNR-numero>100001</VNR-numero>', 1)
    path = tmp_path / 'register.xml'
    path.write_text(xml, encoding='utf-8')
    members = {}
    products = build.register(path, set(fixture.REGISTER), fixture.LISTED, members=members, day=fixture.DAY)
    assert products['100001']['substitution_group'] is None
    assert label((tmp_path, products, members)) is None
