"""Maintain one issue with the products that the build left out of the groups for an illness, because they are not in data/word-groups-known.json.

WAITING is the output of `python scripts/word_groups.py --json` after a build. The issue is opened when a product waits, updated when the list changes and closed when it is empty.
An edited issue tells nobody, so a product that is new in an open issue is also named in a comment."""
import json
import os
import subprocess

from pipeline_alert import gh

TITLE = 'Medicines waiting for a check of their approved use'
LABEL = 'word-groups'
STATE = '<!-- waiting:'


def code(text):
    """A text of the register as code, so that nothing in it is read as a table, a link or a mention."""
    return '`' + ' '.join(text.replace('`', "'").replace('|', '/').split()) + '`'


def products(rows):
    """{(product, code): [groups]} in the order of the names."""
    found = {}
    for group, atc, name in rows:
        found.setdefault((name, atc), []).append(group)
    return dict(sorted(found.items(), key=lambda x: (x[0][0].casefold(), x[0][1])))


def body_of(waiting):
    found, more = products(waiting['rows']), waiting['count'] - len(waiting['rows'])
    lines = ['The build left these products out of the groups for an illness. They are still found by their names.', '', '| Product | ATC code | Groups |', '|---|---|---|',
             *(f'| {code(name)} | {atc} | {", ".join(groups)} |' for (name, atc), groups in found.items())]
    if more:
        lines += ['', f'And {more} more: `python scripts/word_groups.py` lists all after a build.']
    lines += ['', 'For each product, read section 4.1 of its own product information at Fimea or EMA. When it names the illness, write the product into `data/word-groups-known.json`, with its form, as it stands here. When it does not, '
              'write it into `without` or `own_use` in `data/word-groups.json`. This issue closes by itself when no product waits.',
              '', STATE + json.dumps([list(x) for x in found], separators=(',', ':')).replace('-->', '') + ' -->']
    return '\n'.join(lines)


def named_in(body):
    """The products that an open issue already has."""
    line = next((x for x in (body or '').splitlines() if x.startswith(STATE)), None)
    return {tuple(x) for x in json.loads(line.removeprefix(STATE).removesuffix(' -->'))} if line else set()


def main():
    repo, waiting = os.environ['GITHUB_REPOSITORY'], json.loads(os.environ['WAITING'])
    issues = gh('api', f'repos/{repo}/issues?state=open&labels={LABEL}&per_page=100')
    issue = next((i for i in issues if i['title'] == TITLE and 'pull_request' not in i), None)
    if not issue and not waiting['count']:
        return
    if not issue:
        subprocess.run(['gh', 'label', 'create', LABEL, '--repo', repo, '--force'], check=True)
        gh('api', '--method', 'POST', f'repos/{repo}/issues', '--input', '-', data={'title': TITLE, 'body': body_of(waiting), 'labels': [LABEL]})
        return
    address = f"repos/{repo}/issues/{issue['number']}"
    if not waiting['count']:
        gh('api', '--method', 'PATCH', address, '--input', '-', data={'state': 'closed'})
        return
    body = body_of(waiting)
    if body == (issue['body'] or '').replace('\r\n', '\n'):
        return
    new = [name for name, atc in products(waiting['rows']) if (name, atc) not in named_in(issue['body'])]
    gh('api', '--method', 'PATCH', address, '--input', '-', data={'body': body})
    if new:
        gh('api', '--method', 'POST', f'{address}/comments', '--input', '-', data={'body': 'New on the list: ' + ', '.join(map(code, new))})


if __name__ == '__main__':
    main()
