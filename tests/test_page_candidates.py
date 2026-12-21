"""Rank medicine pages against small local notices, register records and Kanta releases."""
import ast
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import page_candidates
from pilot_pages import register_identities
from test_pack_size import current, save_releases
from test_pilot_pages import notice, records_of

ATC = 'A10BA02'
META = {'snapshot_date': '2026-12-14'}


def event(name='Alpha', vnr='100001', spans=((14, 14),), atc=ATC, **fields):
    runs = [{'first_seen': f'2026-12-{a:02}', 'last_seen': f'2026-12-{b:02}'} for a, b in spans]
    return notice({'name': name, 'atc': atc, 'substance': 'Metformin'}, vnr, spans=runs,
                  first_seen=runs[0]['first_seen'], last_seen=runs[-1]['last_seen'], **fields)


def report(*events, records=None, prices=None, live=(), **options):
    if records is None:
        records = records_of(events)
    if prices is None:
        prices = {e['NordicArticleNumber']: (100, 'EK') for e in events}
    return page_candidates.candidates(events, META, records, prices, live=live, **options)


def live_entry(name='Other', vnr='999999'):
    return {'name': name, 'slug': name.lower().replace(' ', '-'), 'atc': ATC, 'substance': 'Metformin', 'vnrs': (vnr,)}


def test_rank_counts_calendar_days_once_across_current_and_removed_packages_and_skips_gaps():
    rows = report(event('Beta', '100003', [(9, 14)]),
                  event('Alpha', '100002', [(1, 3), (10, 14)]),
                  event('Alpha', '100001', [(2, 4)], removed_on='2026-12-05'))
    assert [(r['entry']['name'], r['days']) for r in rows] == [('Alpha', 9), ('Beta', 6)]
    assert rows[0]['entry'] == {'name': 'Alpha', 'slug': 'alpha', 'atc': ATC, 'substance': 'Metformin',
                                 'vnrs': ('100001', '100002')}


def test_equal_days_rank_distinct_vnrs_then_finnish_name():
    rows = report(event('Äiti'), event('Åbo', '100002'), event('Zebra', '100003'), event('Zebra', '100003'),
                  event('Öljy', '100004'), event('Öljy', '100005'), per_atc=4)
    assert [r['entry']['name'] for r in rows] == ['Öljy', 'Zebra', 'Åbo', 'Äiti']


def test_veterinary_atc_is_rejected():
    assert 'veterinary' in report(event(atc='QA10BA02'))[0]['reason']


def test_another_atc_even_without_a_listed_package_is_rejected(tmp_path):
    path = tmp_path / 'register.xml'
    path.write_text('<Perusrekisteri><Laakevalmiste id="b"><Kauppanimi>ALPHA</Kauppanimi>'
                    '<ATC-koodi id="A10BA01"/></Laakevalmiste></Perusrekisteri>', encoding='utf-8')
    names = set()
    register_identities(path, names=names)
    rows = report(event(), register_names=names)
    assert 'multiple ATC' in rows[0]['reason']


def test_conflicting_old_vnr_of_a_removed_notice_is_rejected_even_when_the_page_would_be_absent(tmp_path):
    path = tmp_path / 'register.xml'
    path.write_text('''<Perusrekisteri>
        <Pakkaus Laakevalmiste-ref="a"><VNR-numero>100001</VNR-numero><Pakkauskokoteksti>30</Pakkauskokoteksti></Pakkaus>
        <Pakkaus Laakevalmiste-ref="a"><VNR-numero>100002</VNR-numero><VanhaVNR>100001</VanhaVNR>
          <Pakkauskokoteksti>60</Pakkauskokoteksti></Pakkaus>
        <Laakevalmiste id="a"><Kauppanimi>Alpha</Kauppanimi><ATC-koodi id="A10BA02"/></Laakevalmiste>
        </Perusrekisteri>''', encoding='utf-8')
    records = register_identities(path)
    records['100003'] = {('Beta', ATC)}
    rows = report(event(spans=[(1, 3)], removed_on='2026-12-04'), event('Beta', '100003'), records=records)
    assert 'multiple register identities' in rows[0]['reason']


def test_a_live_vnr_under_another_name_is_rejected():
    assert 'VNR already' in report(event(), live=[live_entry(vnr='100001')])[0]['reason']


@pytest.mark.parametrize('name', ['ALP', 'alpha Forte'])
def test_overlap_with_a_live_name_in_either_direction_is_rejected(name):
    assert 'name overlap' in report(event(), live=[live_entry(name)])[0]['reason']


def test_accepted_name_lists_both_longer_and_shorter_register_names():
    rows = report(event(), register_names=[('ALP', ATC), ('Alpha XR', 'A10BA01'), ('alpha', ATC), ('Alpine', ATC)])
    assert rows[0]['reason'] == ''
    assert sorted(rows[0]['related']) == ['ALP', 'Alpha XR']


@pytest.mark.parametrize('atc', ['N01AB01', 'V08AB01'])
def test_hospital_atc_is_rejected_even_with_reimbursement(atc):
    assert 'hospital-only' in report(event(atc=atc), prices={'100001': (100, 'PK')})[0]['reason']


@pytest.mark.parametrize('prices', [{}, {'100001': (0, 'PK')}])
def test_no_positive_price_is_distinct_from_hospital_use(prices):
    assert report(event(), prices=prices)[0]['reason'] == 'no current Kanta retail-price record'


@pytest.mark.parametrize('form', ['injektioneste, liuos', 'infuusiokonsentraatti'])
@pytest.mark.parametrize('reimbursement', ['EK', ''])
def test_unreimbursed_injection_or_infusion_is_rejected(form, reimbursement):
    assert 'hospital-only' in report(event(form=form), prices={'100001': (100, reimbursement)})[0]['reason']


@pytest.mark.parametrize('device', ['kynä', 'ruisku', 'sylinteriampulli'])
def test_ek_injection_device_is_accepted(device):
    assert report(event(form=f'injektioneste, esitäytetty {device}'))[0]['reason'] == ''


def test_reimbursed_infusion_is_accepted():
    assert report(event(form='infuusioneste'), prices={'100001': (100, 'PK;YEK')})[0]['reason'] == ''


def test_one_priced_tablet_is_enough_even_with_an_unpriced_infusion():
    assert report(event(form='infuusioneste'), event(vnr='100002'), prices={'100002': (1, 'EK')})[0]['reason'] == ''


def test_clean_archive_only_name_is_accepted():
    rows = report(event(spans=[(1, 3)], removed_on='2026-12-04'), event('Beta', '100003'))
    assert rows[0]['entry']['name'] == 'Alpha' and rows[0]['reason'] == ''


def test_missing_strength_withholds_the_trial_page():
    assert 'withheld' in report(event(strength=''))[0]['reason']


def test_cap_counts_only_new_accepted_names_per_atc_and_count_skips_rejections():
    rows = report(event('Alpha', strength=''), event('Beta', '100002'), event('Gamma', '100003'),
                  event('Sigma', '100004'), event('Theta', '100005', atc='A10BA01'),
                  event('Zebra', '100006', atc='A10BA01'), live=[live_entry()], count=3)
    assert [r['entry']['name'] for r in rows if not r['reason']] == ['Beta', 'Gamma', 'Theta']
    assert 'ATC cap' in rows[3]['reason']


def test_kanta_release_covers_snapshot_day_including_last_day(tmp_path):
    folder = save_releases(tmp_path, current({'100001': ('', '')}),
                           ('2026.025', '2026-12-15', '2026-12-31', {'100002': ('', '')}, 'ok'))
    prices = page_candidates.retail_prices(META['snapshot_date'], folder)
    assert prices['100001'] == (200, 'P')
    assert '100002' not in prices
    assert '100002' in page_candidates.retail_prices('2026-12-15', folder)


def test_cli_includes_earlier_removed_notices_even_for_a_vnr_listed_again(tmp_path, monkeypatch, capsys):
    site = tmp_path / 'site'
    site.mkdir()
    listed = event('Alpha Plus')
    old = event('Alpha Plus', spans=[(1, 3)], removed_on='2026-12-04')
    last = event('Beta', '100002', spans=[(5, 6)], removed_on='2026-12-07')
    for file, events in [('current', [listed]), ('removed', [last]), ('data', [old, last, listed])]:
        payload = dict(META, generated_at='2026-12-14T05:00:00Z', events=events)
        (site / f'{file}.json').write_text(json.dumps(payload), encoding='utf-8')

    def prices(day):
        assert day == META['snapshot_date']
        return {'100001': (100, 'EK'), '100002': (150, 'EK')}

    output = tmp_path / 'report.json'
    monkeypatch.setattr(page_candidates, 'ROOT', tmp_path)
    monkeypatch.setattr(page_candidates, 'retail_prices', prices)
    monkeypatch.setattr(page_candidates.pilot_pages, 'register_identities', lambda path, **kw: records_of([listed, last]))
    monkeypatch.setattr(page_candidates, 'no_pharmacy_vnrs', lambda path: set())
    monkeypatch.setattr(sys, 'argv', ['page_candidates.py', '--count', '2', '--json', str(output)])
    page_candidates.main()
    markdown = capsys.readouterr().out
    data = json.loads(output.read_text(encoding='utf-8'))
    assert [r['days'] for r in data['rows']] == [4, 2]
    assert 'Alpha Plus | A10BA02 | 4' in markdown and 'Beta | A10BA02 | 2' in markdown
    assert ast.literal_eval(data['entries'][0])[0] == {
        'name': 'Alpha Plus', 'slug': 'alpha-plus', 'atc': ATC, 'substance': 'Metformin', 'vnrs': ('100001',)}


def test_unconfirmed_identity_is_rejected():
    assert 'unconfirmed register identity' in report(event(), records={})[0]['reason']


def test_different_name_with_live_address_is_rejected():
    assert 'address already' in report(event('Alpha/Plus'), live=[live_entry('Alpha Plus')])[0]['reason']


@pytest.mark.parametrize('other', ['Alpha-Plus', 'Alpha/plus'])
def test_another_register_name_with_the_same_address_is_rejected(other):
    """"Paracetamol-ratiopharm" in the register has the address of "Paracetamol ratiopharm": its holder would land on the other page."""
    rows = report(event('Alpha Plus'), register_names=[(other, 'A10BA01')])
    assert rows[0]['reason'] == f'address shared with {other}'


def test_the_conditions_of_supply_that_keep_a_product_out_of_community_pharmacies(tmp_path):
    def product(ref, condition):
        return f'<Laakevalmiste id="{ref}"><Kauppanimi>{ref}</Kauppanimi><Maaraamisehto id="E" value="{condition}"/></Laakevalmiste>'
    path = tmp_path / 'register.xml'
    path.write_text('<Perusrekisteri>'
                    + product('a', 'Vain sairaalakäyttöön.')
                    + product('b', 'Valmistetta voi käyttää vain valvotusti. Valmistetta ei saa toimittaa apteekista potilaalle.')
                    + product('c', 'Valmistetta saadaan käyttää vain sairaaloissa sekä näiden ja erikoislääkäreiden valvomassa jatkohoidossa.')
                    + product('d', 'Tokolyyttisellä indikaatiolla vain sairaalakäyttöön.')
                    + ''.join(f'<Pakkaus Laakevalmiste-ref="{r}"><VNR-numero>10000{i}</VNR-numero><VanhaVNR>20000{i}</VanhaVNR></Pakkaus>'
                              for i, r in enumerate('abcd'))
                    + '</Perusrekisteri>', encoding='utf-8')
    # Hospital use only, and no supply from a pharmacy: rejected. Hospital and the follow-up care it supervises, or one indication only:
    # a patient may collect it from a pharmacy.
    assert page_candidates.no_pharmacy_vnrs(path) == {'100000', '200000', '100001', '200001'}


def test_a_name_whose_every_package_is_kept_out_of_pharmacies_is_rejected():
    rows = report(event(), event(vnr='100002'), no_pharmacy={'100001', '100002'})
    assert rows[0]['reason'] == 'register: not supplied from a pharmacy to the patient'


def test_a_name_with_one_package_from_a_pharmacy_is_kept():
    """Vepesid: the infusion is for hospital use only, the capsules in the notice are collected from a pharmacy."""
    assert report(event(), event(vnr='100002'), no_pharmacy={'100001'})[0]['reason'] == ''


def test_the_same_name_in_other_letters_does_not_share_the_address():
    assert report(event('Alpha Plus'), register_names=[('ALPHA PLUS', ATC)])[0]['reason'] == ''


@pytest.mark.parametrize('form', [None, '', '  '])
def test_one_unknown_dosage_form_rejects_the_name_even_with_a_tablet(form):
    unknown = event(vnr='100002', form=form)
    if form is None:
        del unknown['form']
    assert report(event(), unknown)[0]['reason'] == 'dosage form unknown'


def test_a_declined_name_is_reported_with_its_reason_and_the_next_name_takes_its_place():
    rows = report(event('Alpha'), event('Beta', '100002'), declined={('alpha', ATC): 'reviewed: hospital product'}, count=1)
    assert [(r['entry']['name'], r['reason']) for r in rows] == [('Alpha', 'declined: reviewed: hospital product'), ('Beta', '')]


def test_a_declined_name_is_matched_by_name_and_atc_only():
    rows = report(event('Alpha'), declined={('alpha', 'A10BA01'): 'another ATC code'})
    assert rows[0]['reason'] == ''


@pytest.mark.parametrize('entries, problem', [
    ([{'name': 'Alpha', 'atc': ATC}], 'needs name, atc and reason'),
    ([{'name': 'Alpha', 'atc': ATC, 'reason': ' '}], 'needs name, atc and reason'),
    ([{'name': 'Alpha', 'atc': ATC, 'reason': 'x'}, {'name': 'ALPHA ', 'atc': ATC, 'reason': 'y'}], 'declined twice'),
])
def test_a_broken_declined_file_stops_the_report(tmp_path, entries, problem):
    path = tmp_path / 'declined.json'
    path.write_text(json.dumps(entries), encoding='utf-8')
    with pytest.raises(ValueError, match=problem):
        page_candidates.declined_names(path)


def test_the_committed_declined_file_is_valid_and_names_no_live_page():
    declined = page_candidates.declined_names()
    assert declined and all(reason for reason in declined.values())
    live = {(m['name'].casefold(), m['atc']) for m in page_candidates.pilot_list.PILOT}
    assert not set(declined) & live
