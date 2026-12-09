"""One option for the test runs: --shard NUMBER/COUNT runs one part of the collected tests (CI runs the parts side by side)."""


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


def pytest_collection_modifyitems(config, items):
    """Keep every COUNT-th test, from the NUMBER-th on, in collection order. The parts share no test and together hold all of them.

    Tests that cost alike sit side by side in the file, so a split by position gives each part a similar cost."""
    shard = config.getoption('--shard')
    if shard is None:
        return
    number, count = shard
    keep = [item for index, item in enumerate(items) if index % count == number - 1]
    config.hook.pytest_deselected(items=[item for index, item in enumerate(items) if index % count != number - 1])
    items[:] = keep
