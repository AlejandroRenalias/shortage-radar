"""checks/replay: the list of past faults and the edits that put them back belong together."""
import sys
from pathlib import Path

import pytest

pytest.importorskip('yaml')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'checks/replay'))
sys.path.insert(0, str(ROOT / 'checks'))
import replay


def test_each_fault_that_a_machine_can_decide_has_its_edits_or_a_reason():
    """Whether an edit still fits the code of today is not a test: that would stop a change that has nothing to do with it (`replay.py --list`)."""
    faults, undo = {f['id']: f for f in replay.read('faults.json')}, replay.read('undo.json')
    assert [u['id'] for u in undo] == [f['id'] for f in faults.values() if not f['needs_a_person']]
    for u in undo:
        assert [bool(u.get(k)) for k in ('edits', 'missed', 'still_there')].count(True) == 1, u['id']
        assert set(u.get('still_there') or ('check', 'file', 'rule', 'message')) == {'check', 'file', 'rule', 'message'}, u['id']
        assert not u.get('edits') or ('check' in u) != ('command' in u), u['id']
        assert u.get('check', 'altered') in replay.BUILT, u['id']


def test_an_edit_that_does_not_fit_any_more_is_named(tmp_path):
    (tmp_path / 'a.py').write_text('x = 1\ny = 22\n', encoding='utf-8')
    undo = lambda *edits: {'edits': [list(e) for e in edits]}
    assert replay.misfits(undo(('a.py', 'x = 1', 'x = 2'), ('a.py', 'x = 2', 'x = 3')), tmp_path) == []
    assert replay.misfits(undo(('a.py', 'x = 9', 'x = 2'), ('gone.py', 'a', 'b')), tmp_path) == ['a.py', 'gone.py']
    assert replay.edited('y = 22', r're:y = (\d+)', r'y = \g<1>0') == 'y = 220' and replay.edited('y = 22', 'z', 'q') is None


def test_a_fault_that_was_never_fixed_is_looked_up_in_the_known_ones(tmp_path, monkeypatch):
    (tmp_path / 'known-faults.json').write_text('[{"check": "rendered", "file": "a.html", "rule": "one", "message": "m", "count": 1}]', encoding='utf-8')
    monkeypatch.setattr(replay, 'HERE', tmp_path / 'replay')
    fault = {'check': 'rendered', 'file': 'a.html', 'rule': 'one', 'message': 'm'}
    assert replay.reported(fault) and not replay.reported({**fault, 'rule': 'two'}) and not replay.reported({**fault, 'message': 'another'})


def test_only_what_the_check_finds_more_often_with_the_fault_counts(tmp_path, monkeypatch):
    finding = replay.agreeing.known.Finding('agreeing', 'a.html', 'rule', 'message', 'an example')
    monkeypatch.setattr(replay, 'copy_with', lambda undo, folder: folder)
    monkeypatch.setitem(replay.BUILT, 'agreeing', lambda root, only, site: [finding] * (2 if root == replay.ROOT else times))
    times = 2
    assert not replay.Replay().run({'check': 'agreeing', 'edits': []})
    times = 3
    assert replay.Replay().run({'check': 'agreeing', 'edits': []}) == ['agreeing: a.html rule: message (3 times, 2 without the fault) an example']


def test_a_check_that_stops_has_not_caught_the_fault(tmp_path, monkeypatch):
    def stops(root, only, site):
        raise SystemExit('only 3 of 768 rows can be read')
    monkeypatch.setattr(replay, 'copy_with', lambda undo, folder: folder)
    monkeypatch.setitem(replay.BUILT, 'agreeing', stops)
    with pytest.raises(replay.Stopped, match='agreeing: SystemExit: only 3 of 768 rows'):
        replay.Replay().run({'check': 'agreeing', 'edits': []})


@pytest.mark.parametrize('now, before, says', [
    ("print('NEW  a fault'); sys.exit(1)", '', ['NEW  a fault']),
    ('', '', []),
    ('sys.exit(3)', '', 'no output'),
    ('1 / 0', '', 'ZeroDivisionError'),
    ("print('ERROR tests/a.py'); print('E   ImportError'); sys.exit(2)", '', 'E   ImportError'),
    ("print('PAGE a.html'); print('  it is cut'); sys.exit(1)", '', ['it is cut']),
    ("print('  File one'); print('FAILED tests/a.py::test_one'); sys.exit(1)", '', ['FAILED tests/a.py::test_one']),
    ("print('NEW  a fault'); sys.exit(1)", "print('NEW  an old fault'); sys.exit(1)", 'fails without the fault too'),
])
def test_a_command_counts_only_when_it_names_a_fault_that_is_not_there_without_the_edit(tmp_path, monkeypatch, now, before, says):
    def copy(undo, folder):
        folder.mkdir()
        (folder / 'a.py').write_text(f"import sys\n{now if undo['edits'] else before}\n", encoding='utf-8')
        return folder
    monkeypatch.setattr(replay, 'copy_with', copy)
    undo = {'command': ['python', 'a.py'], 'edits': [['a.py', '', '']]}
    if isinstance(says, str):
        with pytest.raises(replay.Stopped, match=says):
            replay.Replay().run(undo)
    else:
        assert replay.Replay().run(undo) == [f'python a.py: {line}' for line in says]


def test_the_data_as_it_is_is_built_once(monkeypatch):
    asked = []
    monkeypatch.setattr(replay.altered, 'findings', lambda root, alterations: asked.extend(a.__name__ for a in alterations) or [])
    replay.BUILT['altered'](replay.ROOT, ['plain', 'hard'], None)
    assert asked == ['plain', 'hard']


def test_a_fault_that_no_check_can_find_is_counted(monkeypatch, capsys):
    name = next(u['id'] for u in replay.read('undo.json') if u.get('missed'))
    monkeypatch.setattr(sys, 'argv', ['replay.py', name])
    assert replay.main() == 0
    out = capsys.readouterr().out
    assert f'MISSED {name}: ' in out and '0 of 1 caught. 1 are known to be missed' in out
