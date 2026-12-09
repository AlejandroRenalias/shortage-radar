"""--shard (tests/conftest.py) splits the tests of a file with no gap and no repeat: the CI design job runs tests/test_check_pages.py in 4 parts."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TARGET = 'tests/test_check_pages.py'
COUNT = 4


def collect(*extra):
    out = subprocess.run([sys.executable, '-m', 'pytest', '--collect-only', '-q', '-p', 'no:cacheprovider', TARGET, *extra],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line.startswith(TARGET + '::')]


def test_every_collected_test_lands_in_exactly_one_part():
    everything = collect()
    assert len(everything) > 100
    parts = [collect('--shard', f'{n}/{COUNT}') for n in range(1, COUNT + 1)]
    assert sum(len(p) for p in parts) == len(everything)
    assert sorted(i for p in parts for i in p) == sorted(everything)
    assert len({i for p in parts for i in p}) == len(everything)
    assert all(p for p in parts)


@pytest.mark.parametrize('bad', ['0/4', '5/4', '1', 'a/b', '1/0'])
def test_a_bad_shard_is_refused(bad):
    result = subprocess.run([sys.executable, '-m', 'pytest', '--collect-only', '-q', '-p', 'no:cacheprovider', TARGET, '--shard', bad],
                            cwd=ROOT, capture_output=True, text=True)
    assert result.returncode != 0
