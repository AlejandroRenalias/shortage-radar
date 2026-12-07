"""Whether a pull request changes documentation only.

A pull request is documentation only when every path it touches is one of: a file under docs/, a Markdown file that no build reads or
copies, a LICENSE file at the top of the repository, or a file under .github/ISSUE_TEMPLATE/. The build reads site/ (every file there is
a page source, is published as it is, or sits in site/assets/, which the build empties and fills) and data/ (the files it names), so a
Markdown file under site/ is not documentation: the full checks run on it and a build failure shows on the pull request, not after the merge.

A rename or a copy counts by its old path and its new path. A file that is deleted, a changed file type, an empty change set and a path
that is not plain ASCII all keep the full checks (the safe direction).

The workflow (.github/workflows/test.yml) runs this on the pull request's base commit and its merge commit (the tree that is built), and
skips the heavy page jobs when it prints docs_only=true. Any other file, including site/, scripts/, data/, tests/ and the workflows, keeps them on.
"""
import os
import subprocess
import sys

# Markdown that the build reads or copies into the site is not documentation.
BUILT_FOLDERS = ('site/',)


def is_docs_path(path):
    path = path.replace('\\', '/')
    if not path.isascii() or not path.isprintable():
        return False
    if path.startswith('docs/'):
        return True
    if path.endswith('.md'):
        return not path.startswith(BUILT_FOLDERS)
    if '/' not in path and path.startswith('LICENSE'):
        return True
    return path.startswith('.github/ISSUE_TEMPLATE/')


def docs_only(changes):
    """`changes` are (status, path, ...) of `git diff --name-status` (R and C carry the old and the new path), or plain paths."""
    changes = [(c,) if isinstance(c, str) else tuple(c) for c in changes]
    changes = [c for c in changes if any(part.strip() for part in c)]
    if not changes:
        return False
    for change in changes:
        status, paths = ('M', change) if len(change) == 1 else (change[0][:1], change[1:])
        if status not in ('M', 'A', 'R', 'C') or not all(p.strip() and is_docs_path(p) for p in paths):
            return False
    return True


def changed_files(base, head, folder=None):
    """The changes from `base` to `head` as (status, path[, new path]): renames and copies (also of unchanged files) are found, so both paths show."""
    out = subprocess.run(['git', '-c', 'core.quotepath=off', 'diff', '--name-status', '-z', '-M', '-C', '--find-copies-harder', '-l0', base, head],
                         check=True, capture_output=True, cwd=folder).stdout.decode('utf-8', 'surrogateescape').split('\0')
    fields, changes, i = out, [], 0
    while i < len(fields) and fields[i]:
        status = fields[i]
        count = 2 if status[0] in 'RC' else 1
        changes.append((status, *fields[i + 1:i + 1 + count]))
        i += 1 + count
    return changes


if __name__ == '__main__':
    base, head = sys.argv[1], sys.argv[2]
    result = 'true' if docs_only(changed_files(base, head)) else 'false'
    print(f'docs_only={result}')
    output = os.environ.get('GITHUB_OUTPUT')
    if output:
        with open(output, 'a', encoding='utf-8') as f:
            f.write(f'docs_only={result}\n')
