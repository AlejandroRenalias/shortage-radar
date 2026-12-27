"""The quick checks: types, bugs that can be read in the source and rules that are written twice, without a build or a browser. About 20 seconds.

    npm ci --prefix checks && python -m pip install -r checks/requirements.txt     (once)
    python checks/lint.py                        all of them
    python checks/lint.py --only types,css       some of them
    python checks/lint.py --forget-fixed         take fixed faults off checks/known-faults.json

What each one finds, and how to add one: docs/guardrails.md.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import source_rules
from known import Finding, add_options, report

HERE = Path(__file__).resolve().parent


def run(args, root, ok=(0,), stdin=None, env=None):
    """The output of a tool. A tool that stops for another reason than findings must not look like a check without findings."""
    done = subprocess.run([str(a) for a in args], cwd=root, input=stdin, capture_output=True, text=True, encoding='utf-8', check=False, env=os.environ | (env or {}))
    if done.returncode not in ok or (done.returncode and not done.stdout.strip()):
        raise SystemExit(f'{" ".join(str(a) for a in args[:4])} failed ({done.returncode}):\n{done.stdout[-3000:]}\n{done.stderr[-3000:]}')
    return done.stdout


def node(name):
    return HERE / 'node_modules' / name


def types(root):
    """The scripts of the pages (types.cjs)."""
    programs = json.loads(run([sys.executable, HERE / 'page_programs.py', root], root))
    loaded = {name for scripts in programs for name in scripts}
    # repair.js is written into the pages themselves, before the other scripts.
    found = [Finding('types', f'site/{p.name}', 'in-no-page', 'no page loads this script, so nothing checks it')
             for p in sorted((root / 'site').glob('*.js')) if p.name not in loaded | {'repair.js'}]
    missing = sorted(name for name in loaded if not (root / 'site' / name).exists())
    found += [Finding('types', f'site/{name}', 'missing-script', 'a page loads this script, and it does not exist (or checks/page_programs.py is out of date)') for name in missing]
    programs = [[name for name in scripts if name not in missing] for scripts in programs]
    out = json.loads(run(['node', HERE / 'types.cjs'], root, stdin=json.dumps({'folder': str(root / 'site'), 'programs': [*programs, ['repair.js', 'i18n.js', 'lib.js']]})))
    return found + [Finding('types', f'site/{f["file"]}', f['rule'], f['message'], str(f['line'])) for f in out]


def scripts(root):
    """Bug patterns in JavaScript (eslint.config.cjs)."""
    files = [p for pattern in ('site/*.js', 'tests/*.cjs', 'checks/*.cjs') for p in sorted(root.glob(pattern))]
    out = run(['node', node('eslint/bin/eslint.js'), '--no-config-lookup', '-c', HERE / 'eslint.config.cjs', '-f', 'json', *files], root, ok=(0, 1))
    return [Finding('scripts', Path(f['filePath']).relative_to(root).as_posix(), m['ruleId'] or 'syntax', m['message'], str(m.get('line', '')))
            for f in json.loads(out) for m in f['messages']]


def css(root):
    """The style sheet (css.cjs)."""
    return [Finding('css', f'site/{f["file"]}', f['rule'], f['message'], str(f['line']))
            for f in json.loads(run(['node', HERE / 'css.cjs', *sorted((root / 'site').glob('*.css'))], root))]


def ruff(root):
    """Bug patterns in Python (ruff.toml)."""
    folders = [root / name for name in ('scripts', 'tests', 'checks') if (root / name).exists()]
    out = run([sys.executable, '-m', 'ruff', 'check', '--config', HERE / 'ruff.toml', '--no-cache', '--output-format', 'json', *folders], root, ok=(0, 1))
    return [Finding('ruff', Path(f['filename']).relative_to(root).as_posix(), f['code'] or 'syntax', re.sub(r' from line \d+', '', f['message']), str(f['location']['row']))
            for f in json.loads(out)]


def mypy(root):
    """Types of the build scripts (mypy.ini)."""
    out = run([sys.executable, '-m', 'mypy', '--config-file', HERE / 'mypy.ini', '--no-incremental', '--cache-dir', '/dev/null', '--no-error-summary',
               '--hide-error-context', *sorted((root / 'scripts').glob('*.py'))], root / 'scripts', ok=(0, 1))
    lines = [re.match(r'(?:.*/)?([\w-]+\.py):(\d+): error: (.*?)(?:  \[([\w-]+)\])?$', line) for line in out.splitlines()]
    return [Finding('mypy', f'scripts/{m[1]}', m[4] or 'syntax', re.sub(r'<\d+ more items>', '<more items>', m[3]), m[2]) for m in lines if m]


def workflows(root):
    """The workflow files: their expressions, contexts and job names, and with shellcheck the scripts in them."""
    program = lambda name: shutil.which(name, path=os.pathsep.join([str(Path(sys.executable).parent), os.environ.get('PATH', '')])) or name
    out = run([program('actionlint'), '-no-color', '-shellcheck', program('shellcheck'), '-pyflakes=',
               '-ignore', 'unexpected key "queue" for "concurrency" section',  # GitHub has this key; actionlint 1.7.12 does not know it yet
               '-format', '{{json .}}', *sorted((root / '.github/workflows').glob('*.yml'))], root, ok=(0, 1))
    return [Finding('workflows', Path(f['filepath']).name, f['kind'], f['message'], str(f['line'])) for f in json.loads(out or '[]') or []]


def source(root):
    """Rules of this repository about its Python files (source_rules.py)."""
    return source_rules.check(root)


def parity(root):
    """Rules that are written in Python and in JavaScript give the same answer (parity.py)."""
    out = run([sys.executable, HERE / 'parity.py'], root, env={'CHECKED_ROOT': str(root)})
    return [Finding('parity', **f) for f in json.loads(out)]


CHECKS = {f.__name__: f for f in (types, scripts, css, ruff, mypy, workflows, source, parity)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--root', type=Path, default=HERE.parent, help='check another checkout with the checks and the list of this one')
    parser.add_argument('--only', type=lambda s: s.split(','), default=list(CHECKS), help='comma-separated: ' + ', '.join(CHECKS))
    add_options(parser)
    args = parser.parse_args()
    if unknown := set(args.only) - set(CHECKS):
        parser.error(f'no check is called {", ".join(sorted(unknown))}')
    findings = [f for name in args.only for f in CHECKS[name](args.root.resolve())]
    return report(findings, args.only, args.forget_fixed, args.add_known)


if __name__ == '__main__':
    sys.exit(main())
