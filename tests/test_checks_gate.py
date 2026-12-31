"""The one check that the protection of `main` asks for (checks/gate.py)."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'checks'))
from gate import SKIPPED_FOR_DOCS, not_passed

WORKFLOW = (ROOT / '.github/workflows/test.yml').read_text(encoding='utf-8')
JOBS = {m[1]: m[2] for m in re.finditer(r'^  ([\w-]+):\n((?:(?:    .*)?\n)+)', WORKFLOW.split('\njobs:\n')[1] + '\n', re.M)}
OTHERS = sorted(JOBS.keys() - {'all-checks'})


def needs(docs_only='false', **results):
    """The `needs` context with every job passed, but for `results`."""
    out = {name: {'result': 'success', 'outputs': {}} for name in OTHERS}
    out['changes']['outputs'] = {'docs_only': docs_only}
    for name, result in results.items():
        out[name.replace('_', '-')]['result'] = result
    return out


def test_the_gate_waits_for_every_other_job_and_always_runs():
    gate = JOBS['all-checks']
    assert len(OTHERS) > 5 and sorted(re.search(r'needs: \[(.*)\]', gate)[1].split(', ')) == OTHERS
    assert "if: ${{ always() && github.event_name == 'pull_request' }}" in gate


def test_the_jobs_that_may_be_skipped_are_those_that_the_workflow_skips_for_documentation():
    assert SKIPPED_FOR_DOCS == {name for name in OTHERS if 'docs_only !=' in JOBS[name]}


@pytest.mark.parametrize('job', OTHERS)
@pytest.mark.parametrize('result', ['failure', 'cancelled', 'skipped'])
def test_each_job_that_did_not_pass_is_named(job, result):
    assert not_passed(needs(**{job: result})) == [f'{job}: {result}']


def test_a_change_of_documentation_alone_skips_the_heavy_jobs_only():
    heavy = {name: 'skipped' for name in SKIPPED_FOR_DOCS}
    assert not_passed(needs()) == [] == not_passed(needs('true', **heavy))
    assert not_passed(needs('true', design='failure')) == ['design: failure']
    assert not_passed(needs('true', test='skipped')) == ['test: skipped']
    assert len(not_passed(needs('true', changes='failure', **heavy))) == 1 + len(heavy)


@pytest.mark.parametrize('context, code', [(needs(), 0), (needs(lint='failure'), 1), ({}, 1)])
def test_the_exit_code(context, code):
    run = subprocess.run([sys.executable, str(ROOT / 'checks/gate.py')], env=dict(os.environ, NEEDS=json.dumps(context)), capture_output=True, text=True)
    assert run.returncode == code, run.stdout + run.stderr
