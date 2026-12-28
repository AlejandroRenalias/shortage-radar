"""The quick checks (checks/lint.py) find what they are for. Each one gets a small site with one fault, so a check that stops working is noticed.

The tools are not needed for the other tests: without them these tests are skipped, except where REQUIRE_CHECKS is set (the CI job that installs them).
"""
import importlib.metadata
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'checks'))
import known
import lint

python_tools = {d.metadata['Name'].lower().replace('_', '-') for d in importlib.metadata.distributions()}
installed = (ROOT / 'checks/node_modules/typescript').exists() and {'actionlint-py', 'mypy', 'ruff', 'shellcheck-py'} <= python_tools
tools = pytest.mark.skipif(not installed and not os.environ.get('REQUIRE_CHECKS'), reason='The tools of the checks are not installed (docs/guardrails.md)')

# A site of one page that has no fault.
CLEAN = {
    'scripts/pages.py': 'def render_pages(count):\n    return {"index.html": \'<script src="assets/i18n.0123456789.js"></script><script src="assets/lib.0123456789.js"></script>'
                        '<script src="assets/home.0123456789.js"></script>\'}\n',
    'scripts/archive.py': 'import urllib.request\n\n\ndef get(url):\n    return urllib.request.urlopen(url, timeout=9)\n',
    'site/i18n.js': "const copy = {en: {brand: 'Radar', packs: n => n + ' packages'}, fi: {brand: 'Tutka', packs: n => n + ' pakkausta'}};\n",
    'site/lib.js': "let language = 'en';\nconst t = () => copy[language];\nconst fetchJson = url => fetch(url).then(r => r.json());\n",
    'site/repair.js': 'addEventListener("error", () => {});\n',
    'site/home.js': "document.title = t().brand + t().packs(2);\nfetchJson('data.json');\n",
    'site/language.js': '',
    'site/critical.js': '',
    'site/laake.js': '',
    'site/style.css': ':root{--ink:#123;--gap:4px}\n.a{color:var(--ink);margin:var(--gap) 0}\n@media (width<600px){.a{color:red}}\n',
    'tests/test_a.py': 'def test_a():\n    assert 1\n',
    'tests/test_a.cjs': "const day = new Date('2026-12-01');\nconsole.log(day);\n",
    '.github/workflows/test.yml': 'on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ${{ github.sha }}\n',
}


def findings(tmp_path, check, **changed):
    """What `check` finds on the clean site with the files of `changed`: {path: (old, new)} replaces a part, {path: text} writes the file."""
    for name, text in {**CLEAN, **{k: v for k, v in changed['files'].items() if isinstance(v, str)}}.items():
        old, new = changed['files'][name] if isinstance(changed['files'].get(name), tuple) else ('', '')
        assert old in text
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text.replace(old, new) if old else text, encoding='utf-8')
    return [(f.file, f.rule) for f in lint.CHECKS[check](tmp_path)]


@tools
@pytest.mark.parametrize('check', [c for c in lint.CHECKS if c != 'parity'])  # parity runs the rules of the real site: tests/test_checks_parity.py
def test_a_site_without_faults_has_no_findings(tmp_path, check):
    assert findings(tmp_path, check, files={}) == []


@tools
@pytest.mark.parametrize('check, files, expected', [
    ('types', {'site/home.js': 't().brend;\n'}, ('site/home.js', 'missing-text')),
    ('types', {'site/home.js': 'copy.fi.nothing;\n'}, ('site/home.js', 'missing-text')),
    ('types', {'site/home.js': "copy[language]['nothing'];\n"}, ('site/home.js', 'missing-text')),
    ('types', {'site/home.js': 't().nothing;\n', 'site/i18n.js': "const copy = {en: {other: 'a', brand: 'b'}, fi: {other: 'a', brand: 'b'}};\n"}, ('site/home.js', 'missing-text')),
    ('types', {'site/home.js': 'groupByStart([]);\n'}, ('site/home.js', 'TS2304')),                 # a function of another page's script
    ('types', {'site/home.js': 't().brand(2);\n'}, ('site/home.js', 'TS2349')),                     # a plain text used as a function
    ('types', {'site/home.js': 't().packs(1, 2);\n'}, ('site/home.js', 'TS2554')),
    ('types', {'site/other.js': 'let a;\n'}, ('site/other.js', 'in-no-page')),
    ('types', {'scripts/pages.py': ('home.', 'house.')}, ('site/house.js', 'missing-script')),
    ('scripts', {'site/home.js': "fetch('data.json');\n"}, ('site/home.js', 'no-restricted-syntax')),
    ('scripts', {'site/home.js': 'const a = {b: 1, b: 2};\n'}, ('site/home.js', 'no-dupe-keys')),
    ('scripts', {'site/home.js': 'const a = ;\n'}, ('site/home.js', 'syntax')),
    ('scripts', {'tests/test_a.cjs': 'const start = Date.now();\nif (Date.now() - start > 1500) throw Error();\n'}, ('tests/test_a.cjs', 'no-restricted-syntax')),
    ('scripts', {'tests/test_a.cjs': 'const start = process.hrtime();\n'}, ('tests/test_a.cjs', 'no-restricted-syntax')),
    ('css', {'site/style.css': '.a{color:red}\n}\n.b{color:red}\n'}, ('site/style.css', 'syntax')),
    ('css', {'site/style.css': '@media print{.a{color:red}\n.b{color:red}\n'}, ('site/style.css', 'unclosed')),
    ('css', {'site/style.css': '.a{width:calc(100% - 4px;color:red}\n'}, ('site/style.css', 'unclosed')),
    ('css', {'site/style.css': '.a{colour:red}\n'}, ('site/style.css', 'invalid-value')),
    ('css', {'site/style.css': '.a{color:var(--ink)}\n'}, ('site/style.css', 'unknown-variable')),
    ('css', {'site/style.css': ('--gap:4px', '--gap:4pz')}, ('site/style.css', 'invalid-value')),
    ('css', {'site/style.css': ('@media (width<600px){', '@media (width<600px){:root{--gap:4pz}')}, ('site/style.css', 'invalid-value')),  # the second value of a variable
    ('ruff', {'scripts/archive.py': 'def get():\n    return missing\n'}, ('scripts/archive.py', 'F821')),
    ('ruff', {'scripts/archive.py': 'from datetime import date\n\nDAY = date.today()\n'}, ('scripts/archive.py', 'DTZ011')),
    ('mypy', {'scripts/archive.py': 'def get(url):\n    return len(url)\n\n\nget()\n'}, ('scripts/archive.py', 'call-arg')),
    ('mypy', {'scripts/archive.py': 'import json\n\nTEXT = json.dump_all([])\n'}, ('scripts/archive.py', 'attr-defined')),
    ('workflows', {'.github/workflows/test.yml': ('github.sha', 'steps.build.outputs.day')}, ('test.yml', 'expression')),
    ('workflows', {'.github/workflows/test.yml': ('    runs-on', '    needs: b\n    runs-on')}, ('test.yml', 'job-needs')),
    ('workflows', {'.github/workflows/test.yml': ('echo ${{ github.sha }}', 'if [ 1 = 1 ; then echo a; fi')}, ('test.yml', 'shellcheck')),
    ('source', {'scripts/archive.py': 'import days\nfrom urllib.request import urlopen\n\nurlopen("https://example.org")\n', 'scripts/days.py': 'from pages import render_pages\n'},
     ('scripts/archive.py', 'download-loads-pages')),
    ('source', {'scripts/list.py': 'import pages\nfrom archive import get\n\nget("https://example.org")\n'}, ('scripts/list.py', 'download-loads-pages')),
    ('source', {'tests/test_a.py': 'def test_a():\n    pass\n\n\ndef test_a():\n    pass\n'}, ('tests/test_a.py', 'hidden-test')),
    ('source', {'tests/test_a.py': 'import time\n\n\ndef test_a():\n    start = time.monotonic()\n    assert time.monotonic() - start < 5\n'}, ('tests/test_a.py', 'timed-test')),
])
def test_a_fault_is_found(tmp_path, check, files, expected):
    assert expected in findings(tmp_path, check, files=files)


@tools
@pytest.mark.parametrize('check, files', [
    ('types', {'site/home.js': 'const row = {count: 1, day: 2};\nrow.days = 3;\nconst size = ({wide, small} = {}) => wide || small;\nsize({wide: 1});\nconst key = "brand";\nt()[key];\n'}),
    ('scripts', {'tests/test_a.cjs': "const {mock} = require('node:test');\nmock.timers.enable({apis: ['Date'], now: 0});\nconsole.log(new Date(), Date.now() - 86400000);\n"}),
    ('css', {'site/style.css': ':root{--b:4px}\n.a{margin:var(--a,var(--b));width:min(var(--c,2px),3px)}\n@page{size:A4}\n@view-transition{navigation:auto}\n'
                               '@property --p{syntax:"<length>";inherits:false;initial-value:0px}\n.b{margin:var(--p);color:rgb(from red r g b / 50%)}\n.c{width:var(--w)}\n',
             'site/home.js': "document.body.style.setProperty('--w', '3px');\n"}),
    ('source', {'tests/test_a.py': 'class Page:\n    @property\n    def day(self):\n        return 1\n\n    @day.setter\n    def day(self, value):\n        pass\n',
                'scripts/list.py': 'import pages\nfrom archive import urllib\n\nprint(urllib, pages)\n'}),
])
def test_correct_code_is_not_a_finding(tmp_path, check, files):
    assert findings(tmp_path, check, files=files) == []


@tools
@pytest.mark.parametrize('files', [
    {'site/lib.js': ("let language = 'en';", "let language = 'fi';")},
    {'site/i18n.js': "const texts = {en: {brand: 'a'}, fi: {brand: 'b'}};\n"},
])
def test_a_tool_that_does_not_run_is_an_error(tmp_path, files):
    """A type check that cannot find what it depends on must not pass as a check without findings."""
    with pytest.raises(SystemExit, match='depends on it'):
        findings(tmp_path, 'types', files=files)


def finding(message='m', file='site/a.js', where=''):
    return known.Finding('types', file, 'TS1', message, where)


def entries(*findings):
    return Counter(f.key for f in findings)


def test_a_known_fault_passes_a_new_one_fails_and_a_fixed_one_must_leave_the_list(tmp_path, capsys):
    file = tmp_path / 'known-faults.json'
    file.write_text(known.dump(entries(finding(), finding('n'))), encoding='utf-8')
    assert known.report([finding(where='3'), finding('n', where='7')], ['types'], file=file) == 0
    assert known.report([finding(where='3'), finding('n'), finding(where='9')], ['types'], file=file) == 1  # one more of a known kind
    assert 'site/a.js:9' in capsys.readouterr().out
    assert known.report([finding()], ['types'], file=file) == 1
    assert '--forget-fixed' in capsys.readouterr().out
    assert known.report([], ['css'], file=file) == 0  # a check that did not run says nothing about its entries
    assert known.report([finding()], ['types'], forget_fixed=True, file=file) == 0
    assert '0 new, 1 known' in capsys.readouterr().out
    assert known.load(file.read_text(encoding='utf-8')) == entries(finding())
    assert known.report([finding(), finding('n')], ['types'], forget_fixed=True, file=file) == 1  # it takes off and never adds


def test_a_line_number_in_a_message_does_not_count():
    a, b = (finding(f'Name "f" already defined on line {n}, previously defined at line:{n},col:3, SC2034:warning:{n}:1: x') for n in (3, 80))
    assert a.key == b.key and a.message != b.message


def test_moving_a_known_fault_to_another_file_is_not_a_new_entry():
    assert not known.added(entries(finding(file='site/a.js')), entries(finding(file='site/b.js')))
    assert known.added(entries(finding()), entries(finding(), finding(file='site/b.js')))


@pytest.mark.parametrize('check, also_changed, code', [
    ('types', 'site/a.js', 1), ('types', 'scripts/build.py', 1), ('types', 'tests/test_a.py', 1), ('types', 'data/a.json', 1),
    ('types', 'checks/lint.py', 0), ('types', 'tests/test_checks_a.py', 0), ('types', '.github/workflows/a.yml', 0), ('workflows', '.github/workflows/a.yml', 1),
])
def test_the_list_grows_only_in_a_change_of_the_checks_alone(tmp_path, check, also_changed, code):
    steps = [({also_changed: '1'}, [finding()]), ({also_changed: '2'}, [finding(), finding('new')._replace(check=check)])]
    assert compared(tmp_path, steps) == code


def test_a_moved_file_counts_by_its_old_path_too(tmp_path):
    assert compared(tmp_path, [({'site/a.js': 'let a;\n' * 9}, []), ({'site/a.js': None, 'docs/a.js': 'let a;\n' * 9}, [finding()])]) == 1


def compared(folder, commits):
    """The exit code of the comparison with the base, in a repository with these commits: ({path: text, or None to delete}, known faults)."""
    git = lambda *args: subprocess.run(['git', '-c', 'user.name=a', '-c', 'user.email=a@example.org', *args], cwd=folder, check=True, capture_output=True)
    git('init', '-q')
    (folder / 'checks').mkdir()
    (folder / 'checks/known.py').write_text((ROOT / 'checks/known.py').read_text(encoding='utf-8'), encoding='utf-8')
    for files, listed in commits:
        for name, text in {**files, 'checks/known-faults.json': known.dump(entries(*listed))}.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).unlink() if text is None else (folder / name).write_text(text, encoding='utf-8')
        git('add', '-A')
        git('commit', '-qm', 'a')
    done = subprocess.run([sys.executable, 'checks/known.py', '--base', 'HEAD^'], cwd=folder, capture_output=True, text=True)
    assert 'Traceback' not in done.stderr, done.stderr
    return done.returncode


def test_the_list_is_written_as_the_tool_writes_it():
    """Sorted and without line numbers, so two branches that take off different faults merge."""
    text = known.FILE.read_text(encoding='utf-8')
    assert text == known.dump(known.load(text))
    assert not re.search(r'\bline[ :]\d|:\d+:\d+:', text)
    assert all(set(e) == {'check', 'file', 'rule', 'message', 'count'} for e in json.loads(text))
