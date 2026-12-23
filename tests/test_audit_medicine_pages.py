"""Audit a single rendered page at a time, including deliberately corrupted copies."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from audit_medicine_pages import Audit, check_page
from pilot_list import PILOT, path
from pilot_pages import medicine_page
from test_pilot_pages import META, notice, records_of


def audit_example(old, wrong, absent=False, **change):
    m = PILOT[0]
    event = notice(m, m['vnrs'][0], **change)
    current = [notice(PILOT[1], PILOT[1]['vnrs'][0])]
    past = []
    if absent:
        past.append(dict(event, removed_on='2026-12-01'))
    else:
        current.append(event)
    records = records_of(current + past)
    state, data = medicine_page(m, current + past, META, records)
    assert state == ('absent' if absent else 'listed')
    html = data.decode()
    assert old in html
    for page in [html, html.replace(old, wrong, 1)]:
        audit = Audit()
        check_page(audit, m, page, current, past, records, META['snapshot_date'], [])
        if page == html:
            assert not audit.errors
        else:
            assert any(path(m) in error and wrong in error and old in error for error in audit.errors), audit.errors


@pytest.mark.parametrize('old,wrong', [
    ('2.11.2026', '3.11.2026'), ('20.1.2027', '21.1.2027'),
    ('Ilmoitettu häiriö', 'Ilmoitettu alkavaksi'), ('30 tablettia', '31 tablettia'),
    ('tabletti', 'kapseli'), ('2,5 mg', '8,5 mg'),
    (PILOT[0]['substance'], 'Wrong ingredient'),
])
def test_changed_package_or_head_fact(old, wrong):
    audit_example(old, wrong)


def test_wrong_date_or_label_of_leaving_the_market():
    leaves = {'market_exit': '2027-01-15', 'market_left': False}
    audit_example('15.1.2027', '20.1.2027', **leaves)
    audit_example('Poistuu kaupasta', 'Poistui kaupasta', **leaves)


def test_wrong_archive_package():
    audit_example(PILOT[0]['vnrs'][0], '999999', absent=True)


def test_wrong_nested_json_ld_ingredient():
    from audit_medicine_pages import check_head
    m = PILOT[0]
    events = [notice(m, m['vnrs'][0])]
    _, data = medicine_page(m, events, META, records_of(events))
    changed = data.decode().replace(f'"activeIngredient":"{m["substance"]}"', '"activeIngredient":"saatavilla"')
    audit = Audit()
    check_head(audit, path(m), changed, m)
    assert len(audit.errors) == 1
    assert 'JSON-LD.about.activeIngredient' in audit.errors[0] and 'saatavilla' in audit.errors[0]


def test_index_reports_a_link_to_the_wrong_medicine():
    from audit_medicine_pages import check_index
    from pilot_pages import index_page
    html = index_page()
    wrong = html.replace(f'href="{path(PILOT[0])}"', f'href="{path(PILOT[1])}"', 1)
    audit = Audit()
    check_index(audit, wrong)
    assert len(audit.errors) == 1
    assert path(PILOT[0]) in audit.errors[0] and path(PILOT[1]) in audit.errors[0]


def test_a_salt_is_the_same_substance_and_another_substance_is_not():
    from audit_medicine_pages import substances
    assert substances('Sumatriptan succinate') == substances('Sumatriptan')
    assert substances('Salicylic acid, Betamethasone dipropionate') == substances('Betamethasone dipropionate, Salicylic acid')
    assert substances('Rizatriptan benzoate') != substances('Sumatriptan')
    assert substances('Candesartan cilexetil') != substances('Candesartan cilexetil, Amlodipine besylate')
    assert substances(None) != substances('Sumatriptan')
