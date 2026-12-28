"""checks/parity.py notices when one of the two sides of a rule changes, and when a second side is written without a comparison."""
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'checks'))
import parity

if not shutil.which('node'):
    pytest.skip('Node is not installed', allow_module_level=True)


@pytest.fixture(scope='module')
def rules():
    return parity.rules()


@pytest.mark.parametrize('rule, file, old, new', [
    ('SOON_DAYS', 'lib.js', r'(\bSOON_DAYS = )\d+', r'\g<1>99'),
    ('one_per_vnr', 'lib.js', r"'K' \? '1' : '0'", "'E' ? '1' : '0'"),
    ('valid_code', 'group.js', r'\{4\}', '{3,4}'),
    ('detectLanguage', 'language.js', "'en';", "'fi';"),
    ('summary', 'lib.js', r'<= now \+ Number\(f\.within\)', '< now + Number(f.within)'),
    ('summary', 'lib.js', r"\(f\.status === 'now' && statusOf\(e, now\) === 'unknown'\)", 'false'),
])
def test_a_change_of_one_side_is_found(rules, tmp_path, rule, file, old, new):
    site = tmp_path / 'site'
    site.mkdir()
    for path in (ROOT / 'site').glob('*.js'):
        shutil.copy(path, site)
    text = (site / file).read_text(encoding='utf-8')
    assert re.search(old, text), f'site/{file} has changed: write another way to break {rule} here'
    (site / file).write_text(re.sub(old, new, text), encoding='utf-8')
    asked = [r for r in rules if r.python == rule]
    assert not parity.differences(asked) and parity.differences(asked, site)


@pytest.mark.parametrize('side, text', [
    ('site/a.js', '// The same rule as other_rule in scripts/triage.py.\nconst otherLimit = 3;\n'),
    ('site/a.js', '// Counted in days (scripts/triage.py other_rule is the same).\nconst otherLimit = 3;\n'),
    ('scripts/a.py', 'LIMIT = 3  # as otherLimit in site/lib.js\n'),
    ('scripts/a.py', 'def limit():\n    """How long. The same limit as in site/lib.js."""\n'),
    # A word that is also the name of a checked rule, and a checked rule beside it, say nothing about this one.
    ('scripts/a.py', '# The same rule as otherLimit in site/lib.js.\nROWS = sorted([], key=len)\n'),
    ('scripts/a.py', 'SOON_DAYS = 30\n\n# The same rule as otherLimit in site/lib.js.\nLIMIT = 3\n'),
])
def test_a_promise_without_a_comparison_is_found(rules, tmp_path, side, text):
    for folder in ('site', 'scripts'):
        (tmp_path / folder).mkdir()
    (tmp_path / side).write_text(text, encoding='utf-8')
    assert [file for file, _ in parity.unchecked(rules, tmp_path)] == [side]


def test_another_difference_of_a_rule_with_a_known_one_is_new(rules, tmp_path):
    """The list of known faults has one kind of input for a rule. Every other input must still be compared."""
    site = tmp_path / 'site'
    site.mkdir()
    for path in (ROOT / 'site').glob('*.js'):
        shutil.copy(path, site)
    text = (site / 'lib.js').read_text(encoding='utf-8')
    (site / 'lib.js').write_text(text + '\nnameWithStrength = () => "BROKEN";\nlookup = () => ({events: [{id: -1}]});\n', encoding='utf-8')
    asked = [r for r in rules if r.known]
    assert {r.python for r in asked} == {'name_with_strength', 'standing_notice'}
    assert all(r.known[1](x, a, b) for r, x, a, b in parity.differences(asked))
    more = {r.python for r, x, a, b in parity.differences([r for r in asked if r.python == 'name_with_strength'], site) if not r.known[1](x, a, b)}
    assert more == {'name_with_strength'}


@pytest.mark.parametrize('link, same', [('7', True), ('14', False)])
def test_what_is_soon_may_change_when_the_link_of_the_home_page_changes_too(tmp_path, monkeypatch, link, same):
    site = tmp_path / 'site'
    site.mkdir()
    for path in (ROOT / 'site').glob('*.js'):
        shutil.copy(path, site)
    text = (site / 'lib.js').read_text(encoding='utf-8')
    assert 'const SOON_DAYS = 14;' in text
    (site / 'lib.js').write_text(text.replace('const SOON_DAYS = 14;', 'const SOON_DAYS = 7;'), encoding='utf-8')
    assert parity.soon_link() == '14'
    monkeypatch.setattr(parity.slices, 'SOON_DAYS', 7)
    monkeypatch.setattr(parity, 'soon_link', lambda: link)
    assert bool(parity.differences([r for r in parity.rules() if r.python in ('summary', 'SOON_DAYS')], site)) is not same


def test_two_functions_of_one_name_without_a_comparison_are_found(rules, tmp_path):
    for name, text in (('site/a.js', 'const dayLimit = 3;\nfunction groupKey(a) {}\nconst day = 1;\n'), ('scripts/a.py', 'DAY_LIMIT = 3\nDAY = 1\n\n\ndef group_key(a):\n    return a\n')):
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).write_text(text, encoding='utf-8')
    assert parity.unchecked(rules, tmp_path) == [('scripts/ and site/, DAY_LIMIT and dayLimit', '')]


def test_every_line_of_not_the_same_is_about_a_pair_that_exists():
    assert set(parity.NOT_THE_SAME) <= {a.casefold() for a, _ in parity.twins(ROOT)}
