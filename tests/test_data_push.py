"""The jobs that push data to `main`: the deploy key that the rule for `main` lets through, and the marker that keeps the push from starting workflows."""
import re

import pytest

from test_pipeline_integrity import workflow

# The archive commits, the daily register copy and the Kanta releases.
COMMITS = 3
# https://developers.cloudflare.com/pages/configuration/git-integration/github-integration/
CLOUDFLARE = ['[ci skip]', '[ci-skip]', '[skip ci]', '[skip-ci]', '[cf-pages-skip]']


def jobs():
    parts = re.split(r'(?m)^  ([\w-]+):\n', workflow('archive.yml').split('\njobs:\n', 1)[1])
    return {name: text for name, text in zip(parts[1::2], parts[2::2]) if 'git push' in text}


def test_the_jobs_that_push_are_known():
    assert list(jobs()) == ['archive', 'kanta']


@pytest.mark.parametrize('name', ['archive', 'kanta'])
def test_a_job_that_pushes_uses_the_deploy_key_and_not_the_token(name):
    job = jobs()[name]
    assert '    environment:\n      name: data-push\n      deployment: false\n' in job
    assert job.count('actions/checkout@') == job.count('ssh-key: ${{ secrets.DATA_PUSH_KEY }}\n') == 1
    assert 'contents: read\n' in job and 'contents: write' not in job


def test_a_data_commit_starts_no_workflow_and_still_starts_the_cloudflare_build():
    commits = [line for job in jobs().values() for line in job.splitlines() if re.search(r'\bgit\b.* commit ', line) and not line.strip().startswith('#')]
    assert len(commits) == COMMITS
    for line in commits:
        assert line.endswith(" -m '[skip actions]'"), line
        assert not any(marker in line.lower() for marker in CLOUDFLARE), line
