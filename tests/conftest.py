"""The conditions of every test run, and two options.

A test must not depend on the machine that it runs on. So every run has no git identity, no settings of the user, no network but this machine, and
servers that first get a port that browsers refuse: a test that cannot do with that fails here and not later on another machine.

--shard NUMBER/COUNT runs one part of the collected tests (CI runs the parts side by side).
--shuffle WORD runs them in another order, the same one for the same word: a test must not need what another test left behind.
"""
import os
import random
import socket
import sys
import tempfile
from itertools import count
from pathlib import Path

import pytest

LOOPBACK = ('127.', '::1', 'localhost')
NO_PROXY_THERE = 9  # a port that is never in use


# Some of the ports that browsers refuse (ERR_UNSAFE_PORT) and that a system can hand out.
REFUSED = (6665, 6666, 6667, 6668, 6669, 10080)


class NoNetwork(Exception):
    """Not an OSError: the code under test catches those, and the test would go on."""


def pytest_configure(config):
    # Playwright looks for its browsers under the real home folder.
    cache = {'darwin': 'Library/Caches', 'win32': 'AppData/Local'}.get(sys.platform, '.cache')
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(Path.home() / cache / 'ms-playwright'))
    home = tempfile.mkdtemp(prefix='home-')
    for name in [n for n in os.environ if n.startswith(('GIT_AUTHOR_', 'GIT_COMMITTER_'))] + ['EMAIL', 'XDG_CONFIG_HOME']:
        os.environ.pop(name, None)
    # useConfigOnly: git must not make up an identity from the name of the machine, which it does on some and not on others.
    os.environ |= {'HOME': home, 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1',
                   'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'user.useConfigOnly', 'GIT_CONFIG_VALUE_0': 'true'}
    # Programs that a test starts: a proxy that is not there.
    for name in ('http_proxy', 'https_proxy', 'all_proxy'):
        os.environ[name] = os.environ[name.upper()] = f'http://127.0.0.1:{NO_PROXY_THERE}'
    os.environ['no_proxy'] = os.environ['NO_PROXY'] = '127.0.0.1,localhost,::1'


@pytest.fixture(autouse=True)
def refused_ports(monkeypatch):
    """Every second server that asks for any free port gets one that browsers refuse. A server for a browser asks again (Server in scripts/check_pages.py)."""
    bind, turn = socket.socket.bind, count()

    def bind_refused_first(self, address):
        if isinstance(address, tuple) and address[1] == 0 and next(turn) % 2 == 0:
            for port in REFUSED:
                try:
                    return bind(self, (address[0], port, *address[2:]))
                except OSError:
                    pass  # in use
        return bind(self, address)
    monkeypatch.setattr(socket.socket, 'bind', bind_refused_first)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    connect = socket.socket.connect

    def local_only(self, address):
        # In this process a download goes to the proxy of pytest_configure. Its "connection refused" would be an OSError.
        if isinstance(address, tuple) and (not str(address[0]).startswith(LOOPBACK) or address[1] == NO_PROXY_THERE):
            raise NoNetwork(f'This test opens {address[0]}:{address[1]}. A test must not need the network.')
        return connect(self, address)
    monkeypatch.setattr(socket.socket, 'connect', local_only)


def shard_arg(text):
    try:
        number, count = (int(x) for x in text.split('/'))
    except ValueError:
        number = count = 0
    if not 1 <= number <= count:
        raise ValueError('--shard is NUMBER/COUNT, e.g. 1/4')
    return number, count


def pytest_addoption(parser):
    parser.addoption('--shard', default=None, type=shard_arg, help='run one part of the collected tests, e.g. 1/4')
    parser.addoption('--shuffle', default=None, help='run the tests in another order, the same one for the same word')


def pytest_collection_modifyitems(config, items):
    """Keep every COUNT-th test, from the NUMBER-th on, in collection order. The parts share no test and together hold all of them.

    Tests that cost alike sit side by side in the file, so a split by position gives each part a similar cost."""
    if config.getoption('--shuffle') is not None:
        random.Random(config.getoption('--shuffle')).shuffle(items)
    shard = config.getoption('--shard')
    if shard is None:
        return
    number, count = shard
    keep = [item for index, item in enumerate(items) if index % count == number - 1]
    config.hook.pytest_deselected(items=[item for index, item in enumerate(items) if index % count != number - 1])
    items[:] = keep
