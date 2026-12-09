import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import vnr_check

DAY = '2026-12-09'


def rec(vnr, old=(), product='A', retired=False):
    return {'vnr': vnr, 'old': list(old), 'product': product, 'market': '0' if retired else '1',
            'entry': '2020-01-01', 'exit': '2025-01-01' if retired else ''}


def found(listed, *records):
    return vnr_check.findings({listed}, records, DAY)


@pytest.mark.parametrize('listed, records, text', [
    ('111111', [rec('111111'), rec('111111')], '2 register records with this VNR are on the market'),
    ('111111', [rec('111111'), rec('222222', ['111111'], 'B')], 'also an old VNR of another package (222222)'),
    # One-way naming inside one product is not the mutual pair.
    ('111111', [rec('111111'), rec('222222', ['111111'])], 'also an old VNR of another package (222222)'),
    # Naming each other across two products is not it either.
    ('111111', [rec('111111', ['222222']), rec('222222', ['111111'], 'B')], 'also an old VNR of another package (222222)'),
    ('666666', [rec('222222', ['666666']), rec('333333', ['666666'], 'B')], 'an old VNR of two or more packages (222222, 333333)'),
    ('666666', [rec('222222', ['666666'], retired=True), rec('222222')], 'only on a retired record of a repeated VNR (222222)'),
])
def test_each_case_warns(listed, records, text):
    result = found(listed, *records)
    assert [v for v, _ in result] == [listed]
    assert text in result[0][1]


@pytest.mark.parametrize('listed, records', [
    ('433660', [rec('594817', ['433660'])]),  # a normal old number
    ('018486', [rec('018486', retired=True), rec('018486')]),  # one retired and one live record
    ('551292', [rec('551292', ['196862']), rec('196862', ['551292'])]),  # two numbers of one product naming each other
    ('111111', [rec('111111', ['111111'])]),  # a record naming its own number
    ('111111', [rec('111111'), rec('', ['111111'], 'B')]),  # a record without a VNR
    ('666666', [rec('222222', ['666666']), rec('222222', retired=True)]),  # the old number is on the live record
    ('666666', [rec('222222', ['666666'], retired=True)]),  # a retired record of a VNR that is not repeated
])
def test_clean_cases_are_quiet(listed, records):
    assert found(listed, *records) == []


def test_main_prints_a_warning_and_the_status(tmp_path, monkeypatch, capsys):
    output = tmp_path / 'output.txt'
    monkeypatch.setenv('GITHUB_OUTPUT', str(output))
    monkeypatch.setenv('LEDGER_DAY', DAY)
    monkeypatch.setattr(vnr_check, 'load_snapshots', lambda: ([(DAY, [{'NordicArticleNumber': '111111'}])], set()))
    pack = '<Pakkaus Laakevalmiste-ref="A"><VNR-numero>111111</VNR-numero><Kaupanolo><Kaupan>1</Kaupan></Kaupanolo></Pakkaus>'
    register = tmp_path / 'register.xml'
    for packs, status in ((pack, 'ok'), (pack * 2, 'warn')):
        register.write_text(f'<Laakeaineisto>{packs}<Laakevalmiste id="A"/></Laakeaineisto>', encoding='utf-8')
        vnr_check.main(['--register', str(register)])
        assert output.read_text(encoding='utf-8').splitlines()[-1] == f'status={status}'
    assert '::warning::VNR 111111 on the shortage list: 2 register records' in capsys.readouterr().out
    # An unusable register is an error, never a quiet pass.
    register.write_text('<Laakeaineisto/>', encoding='utf-8')
    with pytest.raises(ValueError):
        vnr_check.main(['--register', str(register)])


def test_the_workflow_runs_the_check_and_reports_it_apart_from_the_validation():
    text = (Path(__file__).resolve().parents[1] / '.github/workflows/archive.yml').read_text(encoding='utf-8')
    assert text.index('python scripts/validate_daily.py') < text.index('python scripts/vnr_check.py') < text.index('name: Commit changes')
    assert "steps.vnr_check.outcome == 'failure' && 'error'" in text
    assert 'PIPELINE=vnr-check RESULT=failure' in text and 'PIPELINE=vnr-check RESULT=success' in text
    from pipeline_alert import MEANING
    assert 'vnr-check' in MEANING
