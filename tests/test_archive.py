import csv
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import archive
from build import HEADER, read_snapshot


def test_the_download_of_the_day_loads_nothing_of_the_site():
    """A fault in a module that makes pages must not stop the archive: a day that is not saved cannot be had later."""
    scripts = Path(archive.__file__).parent
    code = "import sys; sys.path.insert(0, sys.argv[1]); __import__(sys.argv[2]); print(*(m for m, x in sys.modules.items() if (getattr(x, '__file__', None) or '').startswith(sys.argv[1])))"
    loaded = lambda name: set(subprocess.run([sys.executable, '-c', code, str(scripts), name], capture_output=True, text=True, check=True).stdout.split())
    assert loaded('archive') == {'archive', 'snapshots', 'periods', 'gaps'}
    assert loaded('fetch_register') == {'archive', 'snapshots', 'periods', 'gaps', 'fetch_register', 'register_check', 'source_age', 'triage'}


def content(count, first=0):
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer, delimiter=';')
    writer.writerow(HEADER)
    for n in range(first, first + count):
        writer.writerow([f'{n:06}', 'K', '2026-11-01', '2026-12-01', '2026-10-01', '2026-11-01', 'Company'])
    return buffer.getvalue().encode()


def later(count):
    """The list of 751 packages without its first ones: packages left it, and its end is still there."""
    return content(count, 751 - count)


@pytest.fixture
def repository(tmp_path, monkeypatch):
    (tmp_path / 'data/snapshots').mkdir(parents=True)
    (tmp_path / 'data/source').mkdir(parents=True)
    (tmp_path / 'data/snapshots/2026-11-01.txt').write_bytes(content(751))
    metadata = tmp_path / 'data/source/metadata.json'
    metadata.write_text('{"original": true}\n', encoding='utf-8')
    monkeypatch.setattr(archive, 'ROOT', tmp_path)
    return tmp_path, metadata


def test_identical_download_with_the_same_header_leaves_all_tracked_files_untouched(repository, monkeypatch):
    root, metadata = repository
    metadata.write_text('{"shortages_last_modified": "same header", "snapshot_date": "2026-11-01"}' + chr(10), encoding='utf-8')
    original = metadata.read_bytes()
    monkeypatch.setattr(archive, 'download', lambda _: (content(751), 'same header'))
    archive.main('2026-11-02')
    assert metadata.read_bytes() == original
    assert [p.name for p in (root / 'data/snapshots').iterdir()] == ['2026-11-01.txt']


def test_identical_content_with_a_new_last_modified_updates_only_the_file_time(repository, monkeypatch):
    """Fimea can change the file's modification time without changing its content; the site shows that time, so it is recorded."""
    root, metadata = repository
    metadata.write_text('{"shortages_last_modified": "old header", "snapshot_date": "2026-11-01"}' + chr(10), encoding='utf-8')
    monkeypatch.setattr(archive, 'download', lambda _: (content(751), 'new header'))
    archive.main('2026-11-02')
    assert json.loads(metadata.read_text()) == {'shortages_last_modified': 'new header', 'snapshot_date': '2026-11-01'}
    assert [p.name for p in (root / 'data/snapshots').iterdir()] == ['2026-11-01.txt']


def test_missing_header_keeps_the_stored_time_only_for_the_same_bytes(repository, monkeypatch):
    root, metadata = repository
    metadata.write_text('{"shortages_last_modified": "stored", "snapshot_date": "2026-11-01"}' + chr(10), encoding='utf-8')
    monkeypatch.setattr(archive, 'download', lambda _: (content(751), None))
    archive.main('2026-11-02')
    assert json.loads(metadata.read_text()) == {'shortages_last_modified': 'stored', 'snapshot_date': '2026-11-01'}


def test_new_bytes_without_a_header_do_not_get_the_old_files_time(repository, monkeypatch):
    """Content A with Last-Modified 19 Nov, then content B on 23 Nov with no header: B's time is unknown, not A's."""
    root, metadata = repository
    metadata.write_text('{"shortages_last_modified": "Thu, 19 Nov 2026 10:00:00 GMT", "snapshot_date": "2026-11-01"}' + chr(10), encoding='utf-8')
    monkeypatch.setattr(archive, 'download', lambda _: (later(720), None))
    archive.main('2026-11-23')
    assert json.loads(metadata.read_text()) == {'shortages_last_modified': None, 'snapshot_date': '2026-11-23'}
    # The same bytes again, still without a header, stay unknown instead of becoming a time.
    archive.main('2026-11-24')
    assert json.loads(metadata.read_text())['shortages_last_modified'] is None


def test_versions_saved_in_the_same_minute_all_survive(repository, monkeypatch):
    """Three accepted versions at 10:30:01, :11 and :21 UTC: A and B are both kept; only the newest is the day's snapshot."""
    from datetime import datetime, timezone
    root, _ = repository
    versions = {1: later(720), 11: later(730), 21: later(740)}
    for second, data in versions.items():
        monkeypatch.setattr(archive, 'download', lambda _, data=data: (data, f'at {second}'))
        archive.main('2026-11-02', now=datetime(2026, 11, 2, 10, 30, second, tzinfo=timezone.utc))
    kept = sorted(p.read_bytes() for p in (root / 'data/snapshots/superseded').iterdir())
    assert kept == sorted([versions[1], versions[11]])
    assert (root / 'data/snapshots/2026-11-02.txt').read_bytes() == versions[21]
    # A replacement in the very same second keeps distinct bytes apart too.
    monkeypatch.setattr(archive, 'download', lambda _: (later(745), None))
    archive.main('2026-11-02', now=datetime(2026, 11, 2, 10, 30, 21, tzinfo=timezone.utc))
    assert versions[21] in [p.read_bytes() for p in (root / 'data/snapshots/superseded').iterdir()]
    assert len(list((root / 'data/snapshots/superseded').iterdir())) == 3


def test_same_day_refetch_with_changed_content_does_not_fail_and_keeps_both_versions(repository, monkeypatch, capsys):
    """The job runs four times a day. A second run on the same day that finds a changed file used to raise, which stopped
    every later step of the workflow. Now the day's snapshot is the newer content and the earlier one is kept with its time."""
    from datetime import datetime, timezone
    root, metadata = repository
    monkeypatch.setattr(archive, 'download', lambda _: (later(720), 'first'))
    archive.main('2026-11-02', now=datetime(2026, 11, 2, 4, 35, tzinfo=timezone.utc))
    monkeypatch.setattr(archive, 'download', lambda _: (later(740), 'second'))
    archive.main('2026-11-02', now=datetime(2026, 11, 2, 10, 5, tzinfo=timezone.utc))
    assert (root / 'data/snapshots/2026-11-02.txt').read_bytes() == later(740)
    superseded = list((root / 'data/snapshots/superseded').iterdir())
    assert len(superseded) == 1 and superseded[0].name.startswith('2026-11-02T100500Z-') and superseded[0].read_bytes() == later(720)
    assert json.loads(metadata.read_text()) == {'shortages_last_modified': 'second', 'snapshot_date': '2026-11-02'}
    assert 'Same-day refetch' in capsys.readouterr().out
    # A third run with the same content changes nothing.
    archive.main('2026-11-02', now=datetime(2026, 11, 2, 15, 35, tzinfo=timezone.utc))
    assert [p.name for p in (root / 'data/snapshots/superseded').iterdir()] == [superseded[0].name]
    # Snapshots read by the site are only the day files.
    assert [p.name for p in sorted((root / 'data/snapshots').glob('????-??-??.txt'))] == ['2026-11-01.txt', '2026-11-02.txt']


def test_later_steps_still_run_after_a_same_day_refetch(repository, monkeypatch, tmp_path):
    """The ledger step that follows the archive step writes the day's rows once, from the latest snapshot."""
    import build
    import ledger
    root, _ = repository
    monkeypatch.setattr(archive, 'download', lambda _: (later(720), 'first'))
    archive.main('2026-11-02')
    monkeypatch.setattr(archive, 'download', lambda _: (later(740), 'second'))
    archive.main('2026-11-02')
    monkeypatch.setattr(ledger, 'ROOT', root)
    monkeypatch.setattr(build, 'ROOT', root)
    (root / 'data/source/register.xml').write_text('<Perusrekisteri><Ajopvm>2026-11-02</Ajopvm></Perusrekisteri>', encoding='utf-8')
    assert ledger.record('2026-11-02', tmp_path / 'ledger', root / 'data/source/register.xml') == 740


def test_partial_file_is_rejected_without_writes(repository, monkeypatch):
    root, metadata = repository
    original = metadata.read_bytes()
    monkeypatch.setattr(archive, 'download', lambda _: (content(150), 'header'))
    with pytest.raises(ValueError, match='Unexpected drop'):
        archive.main('2026-11-02')
    assert metadata.read_bytes() == original
    assert [p.name for p in (root / 'data/snapshots').iterdir()] == ['2026-11-01.txt']


def test_changed_download_records_snapshot_and_source_time(repository, monkeypatch):
    root, metadata = repository
    monkeypatch.setattr(archive, 'download', lambda _: (later(720), 'source timestamp'))
    archive.main('2026-11-02')
    assert (root / 'data/snapshots/2026-11-02.txt').read_bytes() == later(720)
    assert json.loads(metadata.read_text()) == {'shortages_last_modified': 'source timestamp', 'snapshot_date': '2026-11-02'}


@pytest.mark.parametrize(('status', 'day', 'error'), [
    (b'X', '2026-12-06', 'unsupported shortage status.*039052'),
    (b'X', '2026-12-07', 'unsupported shortage status.*039052'),
    (b'', '2026-12-07', 'empty required field'),
])
def test_invalid_status_rejects_the_whole_download(repository, monkeypatch, status, day, error):
    root, metadata = repository
    captures = root / 'data/snapshots'
    source = Path(__file__).resolve().parents[1] / 'data/snapshots/2026-12-06.txt'
    original = source.read_bytes()
    rejected = root / 'rejected.txt'
    monkeypatch.setenv('REJECTED_DOWNLOAD', str(rejected))
    monkeypatch.setattr(archive, 'download', lambda _: (original, 'valid source time'))
    archive.main('2026-12-06', allow_large_drop=True)  # not the list of the fixture
    saved = captures / '2026-12-06.txt'
    assert saved.read_bytes() == original
    rows = {r['NordicArticleNumber']: r['Valid'] for r in read_snapshot(saved)}
    assert rows['039052'] == 'K' and rows['195323'] == 'E'
    previous_metadata = metadata.read_bytes()
    freshness = root / 'data/source/last-check.json'
    freshness.write_bytes(b'{"last_checked":"2026-12-06"}\n')
    bad = original.replace(b'"039052";"K";', b'"039052";"' + status + b'";', 1)
    assert bad != original
    monkeypatch.setattr(archive, 'download', lambda _: (bad, 'rejected source time'))
    with pytest.raises(ValueError, match=error):
        archive.main(day)
    assert rejected.read_bytes() == bad
    assert sorted(p.name for p in captures.iterdir()) == ['2026-11-01.txt', '2026-12-06.txt']
    assert saved.read_bytes() == original
    assert metadata.read_bytes() == previous_metadata
    assert freshness.read_bytes() == b'{"last_checked":"2026-12-06"}\n'


@pytest.mark.parametrize('count', [413, 638])
def test_large_drop_rejected(repository, monkeypatch, count):
    monkeypatch.setattr(archive, 'download', lambda _: (content(count), None))
    with pytest.raises(ValueError, match='Unexpected drop'):
        archive.main('2026-11-02')


def ending(ends, first=0):
    """A shortage file with one row for each end date of `ends`."""
    lines = content(len(ends), first).decode().splitlines(keepends=True)
    return ''.join(lines[:1] + [line.replace('2026-12-01', end) for line, end in zip(lines[1:], ends)]).encode()


@pytest.mark.parametrize('day, kept, accepted', [
    ('2027-01-01', 600, True),    # the 151 that ended on 31 Dec are gone, nothing else
    ('2027-01-01', 564, True),    # exactly 94% of the 600 others, two days later
    ('2027-01-01', 563, False),   # one fewer: the limit is as strict as on other days for the rows that should be there
    ('2026-12-31', 600, False),   # on the end date itself the notices are still listed, so their absence is unexpected
])
def test_notices_past_their_end_date_are_not_an_unexpected_drop(repository, monkeypatch, day, kept, accepted):
    root, _ = repository
    (root / 'data/snapshots/2026-12-30.txt').write_bytes(ending(['2027-03-01'] * 600 + ['2026-12-31'] * 151))
    monkeypatch.setattr(archive, 'download', lambda _: (ending(['2027-03-01'] * kept, 600 - kept), None))
    if accepted:
        archive.main(day)
    else:
        with pytest.raises(ValueError, match='Unexpected drop'):
            archive.main(day)
    assert (root / f'data/snapshots/{day}.txt').exists() == accepted


def test_rows_past_their_end_date_do_not_fill_up_a_cut_file(repository, monkeypatch):
    """A cut file with 510 rows, 151 of them past their end date, has only 359 of the 600 rows that must be there."""
    root, _ = repository
    (root / 'data/snapshots/2026-12-31.txt').write_bytes(ending(['2026-12-31'] * 151 + ['2027-03-01'] * 600))
    monkeypatch.setattr(archive, 'download', lambda _: (ending(['2026-12-31'] * 151 + ['2027-03-01'] * 359), None))
    with pytest.raises(ValueError, match='from 751 to 510 rows .from 600 to 359 '):
        archive.main('2027-01-01')
    # A list that still has all of them (the source did not change it yet) is as complete as before.
    monkeypatch.setattr(archive, 'download', lambda _: (ending(['2026-12-31'] * 151 + ['2027-03-01'] * 599), None))
    archive.main('2027-01-01')


@pytest.mark.parametrize('day', ['2027-01-01', '2027-02-01', '2027-06-01'])
def test_a_refused_file_is_not_accepted_later(repository, monkeypatch, day):
    """While files are refused, the last snapshot gets older and more of its end dates pass. A half file must stay refused."""
    root, _ = repository
    (root / 'data/snapshots/2026-12-31.txt').write_bytes(ending(['2026-12-31'] * 100 + ['2027-01-31'] * 300 + ['2027-07-01'] * 351))
    monkeypatch.setattr(archive, 'download', lambda _: (ending(['2027-07-01'] * 351), None))
    with pytest.raises(ValueError, match='Unexpected drop'):
        archive.main(day)


def test_the_list_of_new_year_is_accepted_after_a_holiday_without_snapshots(repository, monkeypatch):
    """113 of the 769 rows of 21 Dec 2026 end on 31 Dec: more than 15% are due by 1 Jan, also when no list was saved in between."""
    root, _ = repository
    saved = (Path(__file__).resolve().parents[1] / 'data/snapshots/2026-12-21.txt').read_text(encoding='utf-8').splitlines(keepends=True)
    (root / 'data/snapshots/2026-12-21.txt').write_text(''.join(saved), encoding='utf-8')
    rows = read_snapshot(root / 'data/snapshots/2026-12-21.txt')
    good = [line for line, row in zip(saved[1:], rows, strict=True) if row['EndingDate'] >= '2027-01-01']
    assert len(good) * 100 < len(rows) * 85
    monkeypatch.setattr(archive, 'download', lambda _: ((saved[0] + ''.join(good[:len(good) * 84 // 100])).encode(), None))
    with pytest.raises(ValueError, match='Unexpected drop'):
        archive.main('2027-01-01')
    monkeypatch.setattr(archive, 'download', lambda _: ((saved[0] + ''.join(good)).encode(), None))
    archive.main('2027-01-01')


def test_no_saved_list_has_a_notice_past_its_end_date():
    """What `past_end` rests on: Fimea's list never holds a notice whose estimated end date is before the day of the list."""
    root = Path(__file__).resolve().parents[1] / 'data/snapshots'
    paths = [p for folder in (root, root / 'imported') for p in folder.glob('????-??-??.txt') if p.stem <= '2026-12-21']
    assert len(paths) >= 50
    assert not [(p.stem, r['NordicArticleNumber']) for p in paths for r in read_snapshot(p) if archive.past_end(r, p.stem)]


@pytest.mark.parametrize('days, most', [(1, 37), (3, 52), (11, 112), (30, 112)])
def test_how_many_packages_may_be_missing(repository, monkeypatch, days, most):
    root, _ = repository
    from datetime import date, timedelta
    day = (date(2026, 11, 1) + timedelta(days)).isoformat()
    monkeypatch.setattr(archive, 'download', lambda _: (later(751 - most - 1), None))
    with pytest.raises(ValueError, match='packages of the previous list are missing|Unexpected drop'):
        archive.main(day)
    monkeypatch.setattr(archive, 'download', lambda _: (later(751 - most), None))
    archive.main(day)
    assert (root / f'data/snapshots/{day}.txt').exists()


def test_as_many_new_packages_do_not_hide_the_missing_ones(repository, monkeypatch):
    monkeypatch.setattr(archive, 'download', lambda _: (content(751, 100), None))
    with pytest.raises(ValueError, match='100 packages of the previous list are missing, more than 5%'):
        archive.main('2026-11-02')


@pytest.mark.parametrize('cut, accepted', [(4, True), (5, False), (37, False)])
def test_a_list_without_its_end_is_refused(repository, monkeypatch, cut, accepted):
    monkeypatch.setattr(archive, 'download', lambda _: (content(751 - cut), None))
    if accepted:
        return archive.main('2026-11-02')
    with pytest.raises(ValueError, match=f'the last {cut} packages of the previous list are all missing'):
        archive.main('2026-11-02')
    archive.main('2026-11-02', allow_large_drop=True)


def again(data, *numbers, end='2027-03-01'):
    """The list with a second notice, of another company, for some of its packages."""
    return data + b''.join(f'{n:06};K;2026-11-01;{end};2026-10-01;2026-11-01;Other\r\n'.encode() for n in numbers)


def test_a_package_with_several_notices_counts_once(repository, monkeypatch):
    root, _ = repository
    path = root / 'data/snapshots/2026-11-01.txt'
    path.write_bytes(again(content(751), 0, 1, 2))
    monkeypatch.setattr(archive, 'download', lambda _: (again(later(751 - 37), 750), None))
    archive.main('2026-11-02')  # 37 packages are missing, with 40 notices
    path.write_bytes(again(content(751), 750, 749))
    (root / 'data/snapshots/2026-11-02.txt').unlink()
    monkeypatch.setattr(archive, 'download', lambda _: (content(747), None))
    archive.main('2026-11-02')  # the last 4 packages are missing, with 6 notices


def test_a_notice_past_its_end_date_does_not_stand_for_a_missing_package(repository, monkeypatch):
    monkeypatch.setattr(archive, 'download', lambda _: (again(content(746), 750, end='2026-11-01'), None))
    with pytest.raises(ValueError, match='the last 5 packages'):
        archive.main('2026-11-02')


def test_every_list_saved_up_to_new_year_is_a_whole_list_after_the_one_before():
    """What the limits rest on. Later lists are left out: one can be taken by hand although it breaks a limit."""
    from datetime import date
    paths = sorted(p for p in (Path(__file__).resolve().parents[1] / 'data/snapshots').glob('????-??-??.txt') if p.stem <= '2027-01-01')
    assert len(paths) >= 42
    for before, after in zip(paths, paths[1:]):
        archive.require_whole(read_snapshot(before), read_snapshot(after), after.stem, (date.fromisoformat(after.stem) - date.fromisoformat(before.stem)).days)


OLD, NEW = 'Sat, 31 Oct 2026 23:20:00 GMT', 'Sun, 01 Nov 2026 23:20:00 GMT'


def stored(metadata, time):
    metadata.write_text(json.dumps({'shortages_last_modified': time, 'snapshot_date': '2026-11-01'}), encoding='utf-8')


def test_an_older_file_does_not_replace_a_newer_one(repository, monkeypatch, tmp_path):
    root, metadata = repository
    stored(metadata, NEW)
    before = metadata.read_bytes()
    monkeypatch.setenv('REJECTED_DOWNLOAD', str(tmp_path / 'rejected.txt'))
    monkeypatch.setattr(archive, 'download', lambda _: (later(740), OLD))
    with pytest.raises(ValueError, match='older than the saved one'):
        archive.main('2026-11-02')
    assert metadata.read_bytes() == before and [p.name for p in (root / 'data/snapshots').iterdir()] == ['2026-11-01.txt']
    assert (tmp_path / 'rejected.txt').read_bytes() == later(740)
    with pytest.raises(ValueError, match='older than the saved one'):
        archive.main('2026-11-02', allow_large_drop=True)
    archive.main('2026-11-02', allow_older=True)
    assert json.loads(metadata.read_text())['shortages_last_modified'] == OLD


@pytest.mark.parametrize('saved, served', [(NEW, NEW), (OLD, NEW), (NEW, None), (NEW, 'yesterday'), (None, OLD), ('unknown', OLD), ('Thu, 01 Nov 2096 23:20:00 GMT', OLD),
                                           ('Mon, 02 Nov 2026 20:00:00 GMT', NEW), ('Thu, 31 Dec 999999999999999 23:20:01 GMT', OLD), (NEW, 'Thu, 31 Dec 999999999999999 23:20:01 GMT')])
def test_a_time_that_is_not_earlier_or_not_known_refuses_nothing(repository, monkeypatch, saved, served):
    root, metadata = repository
    stored(metadata, saved)
    from datetime import datetime, timezone
    monkeypatch.setattr(archive, 'download', lambda _: (later(740), served))
    archive.main('2026-11-02', now=datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc))
    assert (root / 'data/snapshots/2026-11-02.txt').exists()


def test_the_same_bytes_with_an_earlier_time_keep_the_later_one(repository, monkeypatch):
    _, metadata = repository
    stored(metadata, NEW)
    before = metadata.read_bytes()
    monkeypatch.setattr(archive, 'download', lambda _: (content(751), OLD))
    archive.main('2026-11-02')
    assert metadata.read_bytes() == before


def test_explicit_override_allows_large_drop(repository, monkeypatch):
    root, _ = repository
    monkeypatch.setattr(archive, 'download', lambda _: (content(413), None))
    archive.main('2026-11-02', allow_large_drop=True)
    assert (root / 'data/snapshots/2026-11-02.txt').exists()


@pytest.mark.parametrize('bad', [content(751)[:-1], content(751).replace(b'Company', b'', 1), content(751) + content(1).split(b'\n', 1)[1]])
def test_invalid_snapshot_does_not_commit(repository, monkeypatch, bad):
    root, metadata = repository
    before = metadata.read_bytes()
    monkeypatch.setattr(archive, 'download', lambda _: (bad, None))
    with pytest.raises(ValueError):
        archive.main('2026-11-02')
    assert metadata.read_bytes() == before
    assert len(list((root / 'data/snapshots').iterdir())) == 1


def test_download_checks_length_and_digest(monkeypatch):
    import base64
    import hashlib
    class Response:
        def __init__(self, headers): self.headers = headers
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self): return b'abc'
    monkeypatch.setattr(archive.time, 'sleep', lambda _: None)
    for headers, error in [({'Content-Length': '4'}, 'Content-Length'), ({'Content-MD5': 'bad'}, 'Content-MD5')]:
        monkeypatch.setattr(archive.urllib.request, 'urlopen', lambda *a, **k: Response(headers))
        with pytest.raises(ValueError, match=error): archive.download('https://example.com')
    digest = base64.b64encode(hashlib.md5(b'abc').digest()).decode()
    monkeypatch.setattr(archive.urllib.request, 'urlopen', lambda *a, **k: Response({'Content-Length': '3', 'Content-MD5': digest}))
    assert archive.download('https://example.com')[0] == b'abc'


def test_rejected_snapshot_is_saved_for_diagnosis(repository, monkeypatch, tmp_path):
    target = tmp_path / 'rejected.txt'
    monkeypatch.setenv('REJECTED_DOWNLOAD', str(target))
    bad = content(413)
    monkeypatch.setattr(archive, 'download', lambda _: (bad, None))
    with pytest.raises(ValueError, match='Unexpected drop'):
        archive.main('2026-11-02')
    assert target.read_bytes() == bad


def test_rejected_truncated_response_is_saved(monkeypatch, tmp_path):
    import http.client
    target = tmp_path / 'rejected.txt'
    monkeypatch.setenv('REJECTED_DOWNLOAD', str(target))
    class Response:
        headers = {}
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self): raise http.client.IncompleteRead(b'partial', 10)
    monkeypatch.setattr(archive.urllib.request, 'urlopen', lambda *a, **k: Response())
    monkeypatch.setattr(archive.time, 'sleep', lambda _: None)
    with pytest.raises(http.client.IncompleteRead): archive.download('https://example.com')
    assert target.read_bytes() == b'partial'
