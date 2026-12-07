"""Whether a set of changed files is documentation only.

A pull request is documentation only when every changed file is one of: a file under docs/, a Markdown file at any level,
a LICENSE file at the top of the repository, or a file under .github/ISSUE_TEMPLATE/. An empty change set is not documentation
only, so the full checks run when git reports no files.

The workflow (.github/workflows/test.yml) runs this on the pull request's base and head commits and skips the heavy page
checks when it prints docs_only=true. Any other file, including site/, scripts/, data/, tests/ and the workflows, keeps them on.
"""
import os
import subprocess
import sys


def is_docs_path(path):
    path = path.replace('\\', '/')
    if path.startswith('docs/'):
        return True
    if path.endswith('.md'):
        return True
    if '/' not in path and path.startswith('LICENSE'):
        return True
    return path.startswith('.github/ISSUE_TEMPLATE/')


def docs_only(paths):
    paths = [p for p in paths if p.strip()]
    return bool(paths) and all(is_docs_path(p) for p in paths)


def changed_files(base, head):
    out = subprocess.run(['git', 'diff', '--name-only', f'{base}...{head}'], check=True, capture_output=True, text=True).stdout
    return out.splitlines()


if __name__ == '__main__':
    base, head = sys.argv[1], sys.argv[2]
    result = 'true' if docs_only(changed_files(base, head)) else 'false'
    print(f'docs_only={result}')
    output = os.environ.get('GITHUB_OUTPUT')
    if output:
        with open(output, 'a', encoding='utf-8') as f:
            f.write(f'docs_only={result}\n')
