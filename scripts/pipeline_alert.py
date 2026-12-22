"""Maintain one issue containing the outstanding scheduled pipeline failures."""
import json
import os
import subprocess


MEANING = {
    'check-date': 'the date of the successful check could not be stored in data/source/last-check.json, so Cloudflare Pages keeps the old date (see the run log)',
    'kanta': 'a release of the Kanta Pharmaceutical Database was not saved, or its original was saved but failed a content check and has no extract (scripts/kanta.py; the run log says why). The shortage archive and the site are not affected. Kanta lists only its five newest releases',
    'kanta-pack-size': 'the Kanta release for today cannot be used (missing, out of date or a failed check: scripts/pack_size.py; the run log says why), so alternative_pack_size is unknown. The shortage archive and the site go on',
    'register-source': 'the approved basic register could not be downloaded or failed its checks: the committed copy (data/register) is in use, or it cannot be used either (see the run log)',
    'register-new-ready': 'Fimea has a register file of a later year that passed the checks; the old file stays in use until a person approves the new one in data/source/register-file.json (docs/internals.md, "Basic register")',
    'register-new-invalid': 'Fimea has a register file of a later year that failed the checks; do not approve it, the run log names the problems',
    'register-history': 'the register of the day was not recorded in data/register-history or not pushed, it has the run date of a recorded day with other records, or a recorded day of the last month cannot be used and must be restored from git (scripts/register_history.py; the run log says why). Fimea replaces the file, so a day that is not recorded is lost unless one of the later runs of the same day records it. The shortage archive and the site are not affected',
    'data-validation': 'a daily check of the ledger failed (scripts/validate_daily.py); the run log names the check and the rows; no data was changed or deleted',
    'vnr-check': 'a number on the shortage list is in a register case that the package matching can get wrong, or the check failed (scripts/vnr_check.py; the run log names the VNR and the case); publication is not affected',
    'source-stale': 'a Fimea source file is more than 2 days old: the shortage file (Last-Modified) or the basic register (Ajopvm); the site shows a banner',
}


def gh(*args, data=None):
    result = subprocess.run(['gh', *args], input=json.dumps(data) if data is not None else None,
                            text=True, capture_output=True, check=True)
    return json.loads(result.stdout) if result.stdout.strip() else None


def main():
    repo = os.environ['GITHUB_REPOSITORY']
    pipeline = os.environ['PIPELINE']
    result = os.environ['RESULT']
    run = f"{os.environ['GITHUB_SERVER_URL']}/{repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    issues = gh('api', f'repos/{repo}/issues?state=open&labels=data-pipeline&per_page=100')
    issue = next((i for i in issues if i['title'] == 'Scheduled data pipeline failure' and 'pull_request' not in i), None)
    failures = {}
    if issue:
        marker = next((line for line in issue['body'].splitlines() if line.startswith('<!-- pipeline-state:')), None)
        if marker:
            failures = json.loads(marker.removeprefix('<!-- pipeline-state:').removesuffix(' -->'))
    if result == 'success':
        failures.pop(pipeline, None)
    else:
        failures[pipeline] = run
    if not issue and not failures:
        return
    if not issue:
        subprocess.run(['gh', 'label', 'create', 'data-pipeline', '--repo', repo, '--force'], check=True)
    body = 'Scheduled pipeline failures needing attention:\n\n' + ''.join(f'- {name}: {url}' + (f' ({MEANING[name]})' if name in MEANING else '') + '\n' for name, url in sorted(failures.items()))
    body += '\n<!-- pipeline-state:' + json.dumps(failures, separators=(',', ':')) + ' -->'
    if issue:
        gh('api', '--method', 'PATCH', f"repos/{repo}/issues/{issue['number']}", '--input', '-', data={'body': body, 'state': 'open' if failures else 'closed'})
    else:
        gh('api', '--method', 'POST', f'repos/{repo}/issues', '--input', '-', data={'title': 'Scheduled data pipeline failure', 'body': body, 'labels': ['data-pipeline']})


if __name__ == '__main__':
    main()
