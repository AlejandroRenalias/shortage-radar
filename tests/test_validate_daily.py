import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import counts
import ledger
import triage
import validate_daily as v
from test_ledger import REGISTER, SNAPSHOT

DAY = '2026-11-23'


def row(vnr='012345', group='0042', alternatives=1, impact='substitute', register_date=DAY, date=DAY, sha='s'):
    return {'date': date, 'vnr': vnr, 'group': group, 'impact': impact, 'alternatives': alternatives, 'register_date': register_date, 'shortages_sha256': sha, 'register_sha256': 'r'}


def status(result):
    return result.status


# 1 join to the register
def test_check_1_join():
    assert status(v.check_join([row('1'), row('2')], {'1', '2', '3'})) == 'PASS'
    failing = v.check_join([row('1'), row('2')], {'1'})
    assert status(failing) == 'FAIL' and '2' in failing.message


# 2 alternatives equal inside a group; null exactly when the group is empty or the impact is unknown
def test_check_2_alternatives_per_group():
    assert status(v.check_alternatives_per_group([row('1', alternatives=2), row('2', alternatives=2), row('3', group='', alternatives=None, impact='nogroup')])) == 'PASS'
    assert status(v.check_alternatives_per_group([row('1', alternatives=2), row('2', alternatives=3)])) == 'FAIL'
    assert status(v.check_alternatives_per_group([row('1', group='', alternatives=0)])) == 'FAIL'
    assert status(v.check_alternatives_per_group([row('1', group='0042', alternatives=None)])) == 'FAIL'


# A row with a group and an unknown impact: the only other packages found have register records that disagree (build.register)
def test_an_unknown_impact_with_a_group_has_no_count_and_did_join():
    disputed = row('1', group='0042', alternatives=None, impact='unknown')
    assert status(v.check_alternatives_per_group([disputed])) == status(v.check_other_packages([disputed], {'1': 1})) == status(v.check_join([disputed], {'1'})) == 'PASS'
    assert status(v.check_join([disputed], set())) == 'FAIL'
    # A number beside `unknown`, or another count in the group, does not fit together.
    assert status(v.check_alternatives_per_group([dict(disputed, alternatives=0)])) == 'FAIL'
    assert status(v.check_alternatives_per_group([disputed, row('2', alternatives=1)])) == 'FAIL'
    # Without a group the row is one that the register does not know, as before.
    for group in (None, ''):
        assert status(v.check_join([dict(disputed, group=group)], {'1'})) == 'FAIL'
    counted = {'date': DAY, 'type': 'group', 'group': '0042', 'on_market': 2, 'listed': 1, 'alternatives': None, 'holders_on_market': 2, 'holders_not_in_shortage': None, 'register_date': DAY}
    assert status(v.check_counts([disputed], [counted])) == 'PASS' and status(v.check_counts([disputed], [dict(counted, alternatives=0)])) == 'FAIL'
    # The holders are not known when the packages are not, and only then.
    assert v.holder_problems([counted]) == [] and len(v.holder_problems([dict(counted, holders_not_in_shortage=0)])) == 1
    assert len(v.holder_problems([dict(counted, alternatives=1)])) == 1


# 3 duplicates
def test_check_3_duplicates():
    assert status(v.check_duplicates([row('1'), row('2'), row('1', date='2026-11-24')])) == 'PASS'
    assert status(v.check_duplicates([row('1'), row('2'), row('1')])) == 'FAIL'


# 4 row count within 10 % of the previous recorded day (WARN)
def test_check_4_row_count():
    assert status(v.check_row_count([row()] * 109, 100, '2026-11-22')) == 'PASS'
    assert status(v.check_row_count([row()] * 91, 100, '2026-11-22')) == 'PASS'
    assert status(v.check_row_count([row()] * 89, 100, '2026-11-22')) == 'WARN'
    assert status(v.check_row_count([row()] * 111, 100, '2026-11-22')) == 'WARN'
    assert status(v.check_row_count([row()] * 5, 0)) == 'PASS'  # no earlier recorded day: nothing to compare


# 5 alternatives never exceed the other packages of the group in the register
def test_check_5_other_packages():
    assert status(v.check_other_packages([row('1', alternatives=2)], {'1': 2})) == 'PASS'
    assert status(v.check_other_packages([row('1', alternatives=3)], {'1': 2})) == 'FAIL'
    assert status(v.check_other_packages([row('1', group='', alternatives=None)], {})) == 'PASS'


# 6 register date (WARN)
def test_check_6_register_date():
    assert status(v.check_register_date([row(register_date=DAY)], DAY)) == 'PASS'
    one_day = v.check_register_date([row(register_date='2026-11-22')], DAY)
    assert status(one_day) == 'PASS' and '1 day older' in one_day.message
    assert status(v.check_register_date([row(register_date='2026-11-21')], DAY)) == 'PASS'  # exactly STALE_DAYS old
    assert status(v.check_register_date([row(register_date='2026-11-20')], DAY)) == 'WARN'
    assert status(v.check_register_date([row(register_date='')], DAY)) == 'WARN'


# 7 snapshot VNR set and hash
def test_check_7_snapshot():
    rows = [row('1', sha='h'), row('2', sha='h')]
    assert status(v.check_snapshot(rows, {'1', '2'}, 'h')) == 'PASS'
    assert status(v.check_snapshot(rows, {'1', '2', '3'}, 'h')) == 'FAIL'
    assert status(v.check_snapshot(rows, {'1', '2'}, 'other')) == 'FAIL'


# 8 impact values
def test_check_8_impact():
    assert status(v.check_impact_values([row(impact=i) for i in ('substitute', 'no_alternative', 'nogroup', 'vet')])) == 'PASS'
    assert status(v.check_impact_values([row(impact='critical', date='2026-11-24')])) == 'PASS'  # an old row
    assert status(v.check_impact_values([row(impact='critical', date='2026-11-25')])) == 'FAIL'  # a row after the rename
    assert status(v.check_impact_values([row(impact='unknown')])) == 'PASS'  # not in the register; check 1 reports it
    assert status(v.check_impact_values([row(impact='other')])) == 'FAIL'


def test_old_critical_is_read_as_no_alternative_in_one_shared_helper(tmp_path):
    assert triage.canonical_impact('critical') == 'no_alternative'
    assert [triage.canonical_impact(x) for x in ('no_alternative', 'substitute', 'nogroup', 'vet')] == ['no_alternative', 'substitute', 'nogroup', 'vet']
    # The counts of the site use the same helper.
    assert triage.counts([{'impact': 'critical'}, {'impact': 'no_alternative'}])['no_alternative'] == 2
    # Every history query reads the ledger through read_rows, which maps the old name; the written rows are not changed.
    (tmp_path / '2026-11.jsonl').write_text(json.dumps(row(impact='critical', date='2026-11-24')) + '\n' + json.dumps(row(impact='no_alternative', date='2026-11-25')) + '\n', encoding='utf-8')
    (tmp_path / 'counts-2026-11.jsonl').write_text('{"not": "a ledger row"}\n', encoding='utf-8')
    assert [r['impact'] for r in ledger.read_rows(tmp_path)] == ['no_alternative', 'no_alternative']
    assert [r['impact'] for r in ledger.read_rows(tmp_path, canonical=False)] == ['critical', 'no_alternative']
    assert 'critical' in (tmp_path / '2026-11.jsonl').read_text(encoding='utf-8')


# the whole run on a real ledger written by ledger.record
def setup(tmp_path, monkeypatch):
    (tmp_path / 'data/snapshots').mkdir(parents=True)
    (tmp_path / 'data/snapshots/2026-11-22.txt').write_text(SNAPSHOT, encoding='utf-8')
    register = tmp_path / 'register.xml'
    # Every marketed package names its licence holder (check 9 expects one for a group with marketed packages).
    register.write_text(REGISTER.replace('<Kauppanimi>Example</Kauppanimi>', '<Kauppanimi>Example</Kauppanimi><Myyntilupa><Haltija>Alfa Oy</Haltija></Myyntilupa>', 1), encoding='utf-8')
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.setattr(ledger, 'ROOT', tmp_path)
    monkeypatch.setattr(counts, 'ROOT', tmp_path)
    ledger.record(DAY, tmp_path / 'ledger', register)
    counts.record(DAY, tmp_path / 'ledger', register)
    return register, tmp_path / 'ledger', tmp_path / 'data/snapshots'


def results(register, folder, snaps, **kw):
    return {r.number: r for r in v.run(DAY, folder, register, snaps, **kw)}


def test_run_passes_on_a_ledger_written_by_the_ledger_script(tmp_path, monkeypatch):
    register, folder, snaps = setup(tmp_path, monkeypatch)
    found = results(register, folder, snaps)
    assert {n: r.status for n, r in found.items()} == dict.fromkeys(range(1, 11), 'PASS')


def test_run_passes_on_a_day_whose_only_other_package_has_records_that_disagree(tmp_path, monkeypatch):
    """012346 is written twice, short and not short: the ledger and the counts say `unknown` and no number, and no check takes that for a missing join or a wrong count."""
    record = '  <Pakkaus Laakevalmiste-ref="p1"><VNR-numero>012346</VNR-numero><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo><SaatavuushairioTiedot><Saatavuushairio>%s</Saatavuushairio></SaatavuushairioTiedot></Pakkaus>\n'
    assert record % '0' in REGISTER
    monkeypatch.setitem(globals(), 'REGISTER', REGISTER.replace(record % '0', record % '1' + record % '0', 1))
    register, folder, snaps = setup(tmp_path, monkeypatch)
    written = {r['vnr']: (r['impact'], r['group'], r['alternatives']) for r in ledger.read_rows(folder)}
    assert written['012345'] == ('unknown', '0042', None)
    group, = [r for r in map(json.loads, (folder / 'counts' / f'{DAY}.jsonl').read_text(encoding='utf-8').splitlines()) if r['type'] == 'group']
    assert group['alternatives'] is None and group['holders_not_in_shortage'] is None and group['holders_on_market'] >= 1
    assert {n: r.status for n, r in results(register, folder, snaps).items()} == dict.fromkeys(range(1, 11), 'PASS')


def test_run_reports_without_changing_any_file(tmp_path, monkeypatch):
    register, folder, snaps = setup(tmp_path, monkeypatch)
    month = folder / f'{DAY[:7]}.jsonl'
    lines = month.read_text(encoding='utf-8').splitlines()
    month.write_text('\n'.join(lines + [lines[0]]) + '\n', encoding='utf-8')  # a duplicate row
    before = {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    assert results(register, folder, snaps)[3].status == 'FAIL'
    assert {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()} == before


def test_run_fails_when_the_snapshot_differs_and_accepts_a_same_day_refetch(tmp_path, monkeypatch):
    register, folder, snaps = setup(tmp_path, monkeypatch)
    old = (snaps / '2026-11-22.txt').read_bytes()
    (snaps / '2026-11-22.txt').write_text(SNAPSHOT + '012346;K;2026-11-01;2026-12-01;2026-10-01;2026-11-01;Company\n', encoding='utf-8')
    assert results(register, folder, snaps)[7].status == 'FAIL'
    # The refetch keeps the replaced file as a superseded file dated like the ledger day; the rows match it.
    (snaps / 'superseded').mkdir()
    (snaps / 'superseded' / f'{DAY}T120000Z-{hashlib.sha256(old).hexdigest()[:12]}.txt').write_bytes(old)
    assert results(register, folder, snaps)[7].status == 'PASS'


def test_run_skips_the_register_checks_when_the_register_changed_and_runs_them_when_forced(tmp_path, monkeypatch):
    register, folder, snaps = setup(tmp_path, monkeypatch)
    register.write_text(REGISTER.replace('<Ajopvm>2026-11-23', '<Ajopvm>2026-11-24'), encoding='utf-8')
    found = results(register, folder, snaps)
    assert found[1].status == found[5].status == 'SKIP'
    forced = results(register, folder, snaps, force_register=True)
    assert forced[1].status == forced[5].status == 'PASS'
    # A VNR that left the register no longer joins, and the forced check says so.
    register.write_text(REGISTER.replace('012347', '999999'), encoding='utf-8')
    assert results(register, folder, snaps, force_register=True)[1].status == 'FAIL'


def test_run_fails_when_the_day_has_no_rows(tmp_path, monkeypatch):
    register, folder, snaps = setup(tmp_path, monkeypatch)
    found = v.run('2026-11-30', folder, register, snaps)
    assert [(r.number, r.status) for r in found] == [(0, 'FAIL')]


def test_main_prints_the_status_and_exits_1_only_for_a_failure(tmp_path, monkeypatch, capsys):
    out = tmp_path / 'output.txt'
    monkeypatch.setenv('GITHUB_OUTPUT', str(out))
    monkeypatch.setattr(v, 'run', lambda day, **kw: [v.Result(1, 'x', 'PASS', 'ok')])
    assert v.main(['--day', DAY]) == 0 and out.read_text(encoding='utf-8').splitlines()[-1] == 'status=pass'
    monkeypatch.setattr(v, 'run', lambda day, **kw: [v.Result(3, 'x', 'FAIL', 'duplicates: 1'), v.Result(4, 'y', 'WARN', 'rows')])
    assert v.main(['--day', DAY]) == 1
    text = capsys.readouterr().out
    assert '::error::check 3 FAIL' in text and '::warning::check 4 WARN' in text and 'Data was not changed' in text
    assert out.read_text(encoding='utf-8').splitlines()[-1] == 'status=fail'

    def broken(day, **kw):
        raise ValueError('broken')
    monkeypatch.setattr(v, 'run', broken)
    assert v.main(['--day', DAY]) == 1 and out.read_text(encoding='utf-8').splitlines()[-1] == 'status=error'
    # A WARN alone does not fail.
    monkeypatch.setattr(v, 'run', lambda day, **kw: [v.Result(4, 'y', 'WARN', 'rows')])
    assert v.main(['--day', DAY]) == 0


def test_the_workflow_runs_the_validation_after_the_ledger_and_before_the_commit():
    text = (Path(__file__).resolve().parents[1] / '.github/workflows/archive.yml').read_text(encoding='utf-8')
    assert text.index('python scripts/ledger.py') < text.index('python scripts/counts.py\n') < text.index('python scripts/validate_daily.py') < text.index('name: Commit changes')
    assert 'python scripts/counts.py' in text and 'PIPELINE=data-validation RESULT=failure' in text and 'PIPELINE=data-validation RESULT=success' in text
    from pipeline_alert import MEANING
    assert 'data-validation' in MEANING


def test_check_7_accepts_the_capture_of_an_earlier_day_that_the_first_run_of_the_day_used(tmp_path, monkeypatch):
    # Saturday's capture; the first Sunday run downloads the same bytes, so no Sunday file exists and the ledger uses Saturday's.
    (tmp_path / 'data/snapshots').mkdir(parents=True)
    (tmp_path / 'data/snapshots/2026-11-21.txt').write_text(SNAPSHOT, encoding='utf-8')
    register = tmp_path / 'register.xml'
    register.write_text(REGISTER, encoding='utf-8')
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    monkeypatch.setattr(ledger, 'ROOT', tmp_path)
    ledger.record(DAY, tmp_path / 'ledger', register)
    folder, snaps = tmp_path / 'ledger', tmp_path / 'data/snapshots'
    assert results(register, folder, snaps)[7].status == 'PASS'
    # A later Sunday run finds changed bytes and saves Sunday's own file; there is nothing to move to superseded.
    (snaps / f'{DAY}.txt').write_text(SNAPSHOT + '012346;K;2026-11-01;2026-12-01;2026-10-01;2026-11-01;Company\n', encoding='utf-8')
    assert not (snaps / 'superseded').exists()
    assert results(register, folder, snaps)[7].status == 'PASS'
    # A ledger that matches neither file still fails.
    (snaps / '2026-11-21.txt').write_text(SNAPSHOT + '012346;K;2026-11-02;2026-12-01;2026-10-01;2026-11-01;Company\n', encoding='utf-8')
    assert results(register, folder, snaps)[7].status == 'FAIL'


def test_a_negative_alternatives_count_fails_and_a_register_dated_after_the_ledger_warns():
    assert status(v.check_alternatives_per_group([row('1', alternatives=-1), row('2', alternatives=-1)])) == 'FAIL'
    assert status(v.check_other_packages([row('1', alternatives=-1)], {'1': 2})) == 'FAIL'
    future = v.check_register_date([row(register_date='2026-11-24')], DAY)
    assert status(future) == 'WARN' and 'after the ledger date' in future.message and 'older' not in future.message


def test_read_rows_reads_only_files_named_yyyy_mm(tmp_path):
    line = json.dumps(row()) + '\n'
    for name in ('2026-11.jsonl', 'notes-11.jsonl', 'counts-2026-11.jsonl', '2026-11.jsonl.bak', '2026-1.jsonl'):
        (tmp_path / name).write_text(line, encoding='utf-8')
    assert len(ledger.read_rows(tmp_path)) == 1


# 9 counts agree with the ledger
def test_check_9_counts_agree_with_the_ledger():
    rows = [row('1', group='0042', alternatives=2), row('2', group='0042', alternatives=2), row('3', group='', alternatives=None, impact='nogroup')]
    same = [{'type': 'company', 'company': 'A'}, {'type': 'group', 'group': '0042', 'alternatives': 2}]
    assert status(v.check_counts(rows, same)) == 'PASS'
    failing = v.check_counts(rows, [{'type': 'group', 'group': '0042', 'alternatives': 3}])
    assert status(failing) == 'FAIL' and 'group 0042: ledger 2, counts 3' in failing.message
    assert status(v.check_counts(rows, [])) == 'FAIL'  # a group of the ledger is missing in the counts
    assert status(v.check_counts(rows, same + [{'type': 'group', 'group': '0099', 'alternatives': 0}])) == 'FAIL'  # an extra group
    assert status(v.check_counts(rows, None)) == 'FAIL'  # no counts file for the day


def test_run_fails_check_9_when_the_counts_file_is_missing_or_different(tmp_path, monkeypatch):
    register, folder, snaps = setup(tmp_path, monkeypatch)
    path = folder / 'counts' / f'{DAY}.jsonl'
    text = path.read_text(encoding='utf-8')
    path.write_text(text.replace('"alternatives":1,', '"alternatives":5,'), encoding='utf-8')
    assert results(register, folder, snaps)[9].status == 'FAIL'
    path.unlink()
    assert results(register, folder, snaps)[9].status == 'FAIL'
    path.write_text(text, encoding='utf-8')
    assert results(register, folder, snaps)[9].status == 'PASS'


def test_check_9_fails_on_two_counts_rows_for_one_group():
    rows = [row('1', group='0042', alternatives=2)]
    two = [{'type': 'group', 'group': '0042', 'alternatives': 3}, {'type': 'group', 'group': '0042', 'alternatives': 2}]
    failing = v.check_counts(rows, two)
    assert status(failing) == 'FAIL' and 'group 0042 has 2 counts rows' in failing.message


def test_validation_after_midnight_checks_the_newest_ledger_day(tmp_path, monkeypatch, capsys):
    register, folder, snaps = setup(tmp_path, monkeypatch)  # ledger and counts finished for DAY (23 Nov)
    monkeypatch.setattr(v, 'LEDGER', folder)
    monkeypatch.setattr(v, 'ROOT', tmp_path)
    monkeypatch.setattr(v, 'helsinki_today', lambda: '2026-11-24')  # the clock has passed midnight since the two steps
    assert v.main(['--register', str(register)]) == 0
    assert f'Daily validation for {DAY}: 0 failed' in capsys.readouterr().out
    # An explicit day with no rows still fails.
    assert v.main(['--day', '2026-11-24', '--register', str(register)]) == 1


def group_count_row(**changes):
    """A counts group row for group 0042 with the licence holder fields; `changes` replace fields."""
    base = {'date': DAY, 'type': 'group', 'group': '0042', 'on_market': 3, 'listed': 1, 'alternatives': 2, 'holders_on_market': 2,
            'holders_not_in_shortage': 2, 'register_date': DAY}
    return dict(base, **changes)


# 9 counts: the licence holder fields
def test_check_9_licence_holder_fields_must_make_sense():
    ledger_rows = [row('012346', group='0042', alternatives=2)]
    assert status(v.check_counts(ledger_rows, [group_count_row()])) == 'PASS'
    assert status(v.check_counts(ledger_rows, [group_count_row(holders_on_market=0)])) == 'FAIL'  # marketed packages but no holder
    assert status(v.check_counts(ledger_rows, [group_count_row(holders_not_in_shortage=0)])) == 'FAIL'  # alternatives but no holder
    assert status(v.check_counts(ledger_rows, [group_count_row(holders_not_in_shortage=3)])) == 'FAIL'  # more than the holders on the market
    failing = v.check_counts(ledger_rows, [group_count_row(holders_on_market=0)])
    assert 'group 0042: 3 marketed packages but 0 licence holders' in failing.message


def test_check_9_does_not_judge_a_day_file_written_before_the_holder_fields_existed():
    ledger_rows = [row('012346', group='0042', alternatives=2)]
    old = {k: value for k, value in group_count_row().items() if not k.startswith('holders_')}
    assert status(v.check_counts(ledger_rows, [old])) == 'PASS'
    assert status(v.check_counts(ledger_rows, [dict(old, alternatives=3)])) == 'FAIL'  # the old check still runs
