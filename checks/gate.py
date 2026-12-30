"""Whether every job of a pull request passed (the job `all-checks` of .github/workflows/test.yml).

The protection of `main` can ask for this one check. GitHub counts a skipped job as passed, also when it was skipped because another job failed. So this
job always runs and reads the results itself. A job may be skipped only when it is one of the heavy page jobs and the change is documentation only
(scripts/docs_only.py). Every other result, also a cancelled job, fails.

    NEEDS='{"test": {"result": "success", "outputs": {}}, ...}' python checks/gate.py
"""
import json
import os
import sys

SKIPPED_FOR_DOCS = frozenset({'data', 'visitor', 'daily', 'pages-build', 'design'})


def not_passed(needs):
    """['name: result'] of the jobs that did not pass; `needs` is the `needs` context of the workflow."""
    changes = needs.get('changes', {})
    docs = changes.get('result') == 'success' and changes.get('outputs', {}).get('docs_only') == 'true'
    return [f'{name}: {job["result"]}' for name, job in sorted(needs.items())
            if job['result'] != 'success' and not (job['result'] == 'skipped' and docs and name in SKIPPED_FOR_DOCS)]


def main():
    needs = json.loads(os.environ['NEEDS'])
    if not needs:
        raise SystemExit('no job to read')
    bad = not_passed(needs)
    print('\n'.join(bad) or f'{len(needs)} jobs: all passed, or skipped because only documentation changed')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
