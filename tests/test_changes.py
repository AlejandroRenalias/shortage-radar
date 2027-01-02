import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build import HEADER, events, register
from changes import date_text, day_events, feeds, week_summary

ATOM = '{http://www.w3.org/2005/Atom}'


def row(vnr, start='2026-11-01', notified='2026-10-01', company='Company'):
    return dict(zip(HEADER, [vnr, 'K', start, '2026-12-01', notified, '2026-11-01', company]))


def sample():
    snapshots = [
        ('2026-10-01', [row('111111'), row('222222'), row('333333')]),
        ('2026-11-10', [row('111111'), row('222222'), row('333333')]),
        # 222222 left, 444444 is new, 333333 is replaced by a changed record, 555555 appears and leaves.
        ('2026-11-14', [row('111111'), row('333333', notified='2026-11-12'), row('444444', notified='2026-11-13'), row('555555')]),
        ('2026-11-18', [row('111111'), row('333333', notified='2026-11-12'), row('444444', notified='2026-11-13')]),
    ]
    es, history = events(snapshots)
    for e in es:
        e['name'] = f"Medicine {e['NordicArticleNumber']}"
        e['pack_label'] = {'en': '30 tablets', 'fi': '30 tablettia'}
    return es, snapshots, history


def test_week_summary_counts_arrivals_and_exits_against_a_stated_capture():
    es, snapshots, history = sample()
    summary = week_summary(es, snapshots, history)
    assert summary == {'from': '2026-11-10', 'to': '2026-11-18', 'days': 8, 'new': 2, 'left': 2, 'left_on_end': 0, 'count_from': 3, 'count_to': 3}
    assert summary['count_from'] + summary['new'] - summary['left'] == summary['count_to']


def test_week_summary_counts_the_packages_that_were_listed_on_their_end_date():
    day = lambda n, *vnrs: (f'2026-12-{n:02}', [row(v) if v != '222222' else dict(row(v), EndingDate='2026-12-20') for v in vnrs])
    everyone = ('111111', '222222', '333333')
    # All three end on 1 Dec but 222222, which leaves on the same day long before its date.
    snapshots = [('2026-11-25', day(1, *everyone)[1]), day(1, *everyone), day(2, '444444')]
    es, history = events(snapshots)
    summary = week_summary(es, snapshots, history)
    assert (summary['left'], summary['left_on_end']) == (3, 2)
    # No capture of the end date itself: nothing is claimed.
    snapshots = [('2026-11-25', day(1, *everyone)[1]), day(2, '444444')]
    es, history = events(snapshots)
    assert week_summary(es, snapshots, history)['left_on_end'] == 0


def test_a_package_that_got_a_new_number_is_not_new_and_has_not_left():
    # 111111 is now 999991. 222222 and 222223 were both numbers of 999992, so one of them has left. 333333 only looks alike: nothing says that it is 999993.
    snapshots = [('2026-11-25', [row('111111'), row('222222'), row('222223'), row('333333')]), ('2026-12-01', [row('111111'), row('222222'), row('222223'), row('333333')]),
                 ('2026-12-02', [row(v, notified='2026-12-01') for v in ('999991', '999992', '999993')])]
    es, history = events(snapshots)
    for e in es:
        for number, old in (('999991', ['111111']), ('999992', ['222222', '222223'])):
            if e['NordicArticleNumber'] in (number, *old):
                e.update(package_vnr=number, package_aliases=old)
    new, left = day_events(es, snapshots, '2026-12-01', '2026-12-02')
    assert [e['NordicArticleNumber'] for e in new] == ['999993'] and sorted(e['NordicArticleNumber'] for e in left) == ['222223', '333333']
    summary = week_summary(es, snapshots, history)
    assert (summary['new'], summary['left']) == (1, 2) and summary['count_from'] + summary['new'] - summary['left'] == summary['count_to']
    # A number that went when another one of the package was there already has left.
    snapshots = [('2026-12-01', [row('111111'), row('999991')]), ('2026-12-02', [row('999991')])]
    es, _ = events(snapshots)
    es = [dict(e, package_vnr='999991', package_aliases=['111111']) for e in es]
    assert [e['NordicArticleNumber'] for e in day_events(es, snapshots, '2026-12-01', '2026-12-02')[1]] == ['111111']


def test_week_summary_is_empty_without_a_close_enough_capture():
    es, snapshots, history = sample()
    assert week_summary(es, snapshots[2:], history[2:]) is None
    far = [h for h in history if h['date'] != '2026-11-10']
    assert week_summary(es, snapshots, far) is None


def test_feeds_are_valid_atom_in_both_languages():
    es, snapshots, history = sample()
    files = feeds(es, snapshots, history)
    assert set(files) == {'feed.xml', 'feed-fi.xml'}
    for name, lang in (('feed.xml', 'en'), ('feed-fi.xml', 'fi')):
        root = ET.fromstring(files[name].encode('utf-8'))
        assert root.tag == ATOM + 'feed' and root.get('{http://www.w3.org/XML/1998/namespace}lang') == lang
        for child in ('id', 'title', 'updated', 'author'):
            assert root.find(ATOM + child) is not None
        assert any(l.get('rel') == 'self' and l.get('href').endswith(name) for l in root.findall(ATOM + 'link'))
        datetime.strptime(root.findtext(ATOM + 'updated'), '%Y-%m-%dT%H:%M:%SZ')
        entries = root.findall(ATOM + 'entry')
        ids = [e.findtext(ATOM + 'id') for e in entries]
        assert len(ids) == len(set(ids))
        for e in entries:
            datetime.strptime(e.findtext(ATOM + 'updated'), '%Y-%m-%dT%H:%M:%SZ')
            assert e.findtext(ATOM + 'title') and e.findtext(ATOM + 'summary')
            assert e.find(ATOM + 'link').get('href').startswith('https://shortage-radar.pages.dev/')
    english = [e.findtext(ATOM + 'title') for e in ET.fromstring(files['feed.xml'].encode('utf-8')).findall(ATOM + 'entry')]
    assert 'New on the list: Medicine 444444, 30 tablets' in english and 'Left the list: Medicine 222222, 30 tablets' in english
    assert not any('333333' in t for t in english)
    finnish = [e.findtext(ATOM + 'title') for e in ET.fromstring(files['feed-fi.xml'].encode('utf-8')).findall(ATOM + 'entry')]
    assert 'Uusi listalla: Medicine 444444, 30 tablettia' in finnish


def test_feed_keeps_only_the_last_14_days_and_escapes_text():
    snapshots = [('2026-08-01', [row('111111')]), ('2026-08-02', [row('111111'), row('222222')]), ('2026-11-18', [row('111111'), row('222222')]), ('2026-11-19', [row('111111')])]
    es, history = events(snapshots)
    es[0]['name'] = 'A & B <tablets>'
    es[1]['name'] = 'A & B <tablets>'
    root = ET.fromstring(feeds(es, snapshots, history)['feed.xml'].encode('utf-8'))
    titles = [e.findtext(ATOM + 'title') for e in root.findall(ATOM + 'entry')]
    assert titles == ['Left the list: A & B <tablets>']


def test_register_gives_pack_label_and_no_contact_details(tmp_path):
    path = tmp_path / 'register.xml'
    path.write_text('''<Perusrekisteri>
      <Pakkaus Laakevalmiste-ref="p1"><VNR-numero>012345</VNR-numero><Pakkauskokoteksti>98</Pakkauskokoteksti>
        <Pakkauskokoyksikko id="kpl" value="kpl"/>
        <SaatavuushairioTiedot><Saatavuushairio>1</Saatavuushairio>
        <SaatavuushairioLisatietojenAntaja>CONTACT-PLACEHOLDER</SaatavuushairioLisatietojenAntaja></SaatavuushairioTiedot></Pakkaus>
      <Laakevalmiste id="p1"><Kauppanimi>Example</Kauppanimi><Laakemuoto id="1" value="tabletti, kalvopäällysteinen"/></Laakevalmiste>
    </Perusrekisteri>''', encoding='utf-8')
    product = register(path, {'012345'})['012345']
    assert product['pack_label'] == {'en': '98 tablets', 'fi': '98 tablettia'}
    assert 'CONTACT-PLACEHOLDER' not in str(product) and not any('contact' in key for key in product)


def test_feed_window_is_14_days():
    snapshots = [('2026-11-01', [row('111111')]), ('2026-11-03', [row('111111'), row('222222')]), ('2026-11-10', [row('111111'), row('222222'), row('333333')]), ('2026-11-17', [row('111111')])]
    es, history = events(snapshots)
    root = ET.fromstring(feeds(es, snapshots, history)['feed.xml'].encode('utf-8'))
    titles = sorted(e.findtext(ATOM + 'title') for e in root.findall(ATOM + 'entry'))
    # 2026-11-03 is exactly 14 days before the latest capture and is outside the window.
    assert titles == ['Left the list: VNR 222222', 'Left the list: VNR 333333', 'New on the list: VNR 333333']


def test_feed_links_open_the_site_on_the_medicine_and_ids_are_stable():
    vnrs = [f'{n:06d}' for n in range(1, 251)]
    snapshots = [('2026-11-10', [row('999999')]), ('2026-11-20', [row('999999')] + [row(v) for v in vnrs])]
    es, history = events(snapshots)
    files = feeds(es, snapshots, history)
    root = ET.fromstring(files['feed.xml'].encode('utf-8'))
    entries = root.findall(ATOM + 'entry')
    assert len(entries) == 250
    first = entries[0]
    vnr = first.findtext(ATOM + 'title').rsplit('VNR ', 1)[1]
    assert first.find(ATOM + 'link').get('href') == f'https://shortage-radar.pages.dev/medicine?vnr={vnr}'
    ids_before = [e.findtext(ATOM + 'id') for e in entries]
    assert ids_before == [e.findtext(ATOM + 'id') for e in ET.fromstring(feeds(es, snapshots, history)['feed.xml'].encode('utf-8')).findall(ATOM + 'entry')]
    assert all(i.startswith('tag:alejandrorenalias.github.io,2026:shortage-radar/') for i in ids_before)


def test_feeds_have_every_change_of_the_14_days_also_when_there_are_many():
    """A limit of 200 entries once cut the feeds to 11 of the 14 days that their links promise."""
    always, came = '999999', [f'{n:06d}' for n in range(1, 301)]
    # 20 packages come on each day from 2026-11-07 to 2026-11-21, and each batch leaves five days later.
    days = [(f'2026-11-{d:02d}', [row(always)] + [row(v) for v in came[max(0, d - 12) * 20:max(0, d - 6) * 20]]) for d in range(6, 22)]
    es, history = events(days)
    expected = {(f'2026-11-{d:02d}', kind, v) for d in range(8, 22) for kind, first in (('new', d - 7), ('left', d - 13)) if first >= 0 for v in came[first * 20:first * 20 + 20]}
    assert len(expected) == 460
    for name, text in feeds(es, days, history).items():
        entries = ET.fromstring(text.encode('utf-8')).findall(ATOM + 'entry')
        found = [(e.findtext(ATOM + 'updated')[:10], e.findtext(ATOM + 'id').rsplit('/', 1)[1], e.findtext(ATOM + 'title').rsplit('VNR ', 1)[1]) for e in entries]
        assert len(found) == len(set(found)) and set(found) == expected, name
        assert found[-1][0] == '2026-11-08' and [day for day, _, _ in found] == sorted((day for day, _, _ in found), reverse=True), name


def test_finnish_feed_uses_finnish_dates_and_english_feed_the_site_format():
    snapshots = [('2026-11-10', [row('111111')]), ('2026-11-20', [row('111111'), row('222222', start='2026-11-30')])]
    es, history = events(snapshots)
    files = feeds(es, snapshots, history)
    assert 'Ilmoitettu alkamispäivä: 30.11.2026' in files['feed-fi.xml'] and 'Havaittu ensimmäisen kerran tilannekuvassa 20.11.2026' in files['feed-fi.xml']
    assert 'Reported start: 30 Nov 2026' in files['feed.xml']
    assert date_text('2026-09-05', 'fi') == '5.9.2026' and date_text('2026-09-05', 'en') == '5 Sep 2026'
    assert '2026-11-30' not in files['feed-fi.xml'].replace('2026-11-30T', '')


def test_feed_titles_name_the_strength_and_keep_the_entry_ids():
    snapshots = [('2026-11-10', [row('111111')]), ('2026-11-20', [row('111111'), row('222222'), row('333333')])]
    es, history = events(snapshots)
    ids = {}
    for e in es:
        e['name'], e['pack_label'] = 'Apixaban Sandoz', {'en': '60 tablets', 'fi': '60 tablettia'}
        e['strength'] = {'222222': '2.5 mg', '333333': '5 mg'}.get(e['NordicArticleNumber'], '')
    before = {lang: [x.findtext(ATOM + 'id') for x in ET.fromstring(feeds(es, snapshots, history)[lang].encode('utf-8')).findall(ATOM + 'entry')] for lang in ('feed.xml', 'feed-fi.xml')}
    files = feeds(es, snapshots, history)
    titles = lambda name: sorted(x.findtext(ATOM + 'title') for x in ET.fromstring(files[name].encode('utf-8')).findall(ATOM + 'entry'))
    assert titles('feed.xml') == ['New on the list: Apixaban Sandoz 2.5 mg, 60 tablets', 'New on the list: Apixaban Sandoz 5 mg, 60 tablets']
    assert titles('feed-fi.xml') == ['Uusi listalla: Apixaban Sandoz 2,5 mg, 60 tablettia', 'Uusi listalla: Apixaban Sandoz 5 mg, 60 tablettia']
    for e in es:
        e.pop('strength')
    plain = feeds(es, snapshots, history)
    assert before == {lang: [x.findtext(ATOM + 'id') for x in ET.fromstring(plain[lang].encode('utf-8')).findall(ATOM + 'entry')] for lang in ('feed.xml', 'feed-fi.xml')}
    assert 'Apixaban Sandoz, 60 tablets' in plain['feed.xml']


def test_feed_title_translates_strength_words_for_english_only_and_skips_a_strength_the_pack_has():
    snapshots = [('2026-11-10', [row('111111')]), ('2026-11-20', [row('111111'), row('222222'), row('333333')])]
    es, history = events(snapshots)
    for e in es:
        e['name'] = 'Patch'
        if e['NordicArticleNumber'] == '222222':
            e['strength'], e['pack_label'] = '20 mikrog / 24 tuntia', {'en': '24 patches', 'fi': '24 laastaria'}
        if e['NordicArticleNumber'] == '333333':
            e['strength'], e['pack_label'] = '10 mg', {'en': '10 mg + 2 ml', 'fi': '10 mg + 2 ml'}
    files = feeds(es, snapshots, history)
    for name in ('feed.xml', 'feed-fi.xml'):
        titles = sorted(x.findtext(ATOM + 'title') for x in ET.fromstring(files[name].encode('utf-8')).findall(ATOM + 'entry'))
        if name == 'feed.xml':
            assert titles == ['New on the list: Patch 20 microg / 24 hours, 24 patches', 'New on the list: Patch, 10 mg + 2 ml']
        else:
            assert titles == ['Uusi listalla: Patch 20 mikrog / 24 tuntia, 24 laastaria', 'Uusi listalla: Patch, 10 mg + 2 ml']


def test_feed_labels_describe_the_check_not_the_market():
    from changes import TEXT
    for lang, text in TEXT.items():
        joined = ' '.join(str(v) for v in text.values() if isinstance(v, str))
        assert 'interchangeable product on the market' not in joined and 'vaihtokelpoista valmistetta kaupan' not in joined, lang
        assert 'early' not in text['critical_advice'] and 'hyvissä ajoin' not in text['critical_advice'], lang
    assert TEXT['en']['critical'] == 'No interchangeable package found in the data'
    assert TEXT['fi']['critical'] == 'Aineistosta ei löydy vaihtokelpoista pakkausta'


def test_feed_event_before_the_register_run_names_the_capture_rule_not_current_flags():
    # The register has no earlier flags, so an older event is explained by the market dates and that capture's shortage list.
    es, snapshots, history = sample()
    event = {'group': '2018', 'date': '2026-11-17', 'after': '2026-11-13', 'vnrs': ['394651'], 'medicine': 'Lixiana', 'strength': '60 mg',
             'packages': [{'name': 'Lixiana', 'strength': '60 mg', 'vnr': '394651', 'pack_label': {'en': '98 tablets', 'fi': '98 tablettia'}}]}
    files = feeds(es, snapshots, history, critical=[event])
    texts = {}
    for name, lang in (('feed.xml', 'en'), ('feed-fi.xml', 'fi')):
        root = ET.fromstring(files[name].encode('utf-8'))
        found = [e for e in root.findall(ATOM + 'entry') if '/group/2018/' in e.findtext(ATOM + 'id')]
        assert len(found) == 1, lang
        texts[lang] = found[0].findtext(ATOM + 'summary')
    assert 'the check found no other qualifying package in this substitution group' in texts['en'] and 'on the market by its market dates and not on that capture’s shortage list' in texts['en']
    assert 'tarkistus ei löytänyt tämän vaihtokelpoisuusryhmän muuta tarkistuksen täyttävää pakkausta' in texts['fi'] and 'tuon tilannekuvan saatavuushäiriölistalla' in texts['fi']
    for lang, text in texts.items():
        assert 'not short in the register' not in text and 'eikä häiriötä' not in text and 'meets the check' not in text, lang


def test_feed_event_on_the_register_day_is_not_described_as_a_market_date_finding():
    # Three captures, the register dated on the middle one. The other package is on the market by its dates and absent from that day's
    # shortage list, but the register's own shortage flag disqualifies it on that day, and it is listed in the next capture.
    from triage import newly_critical
    days = ['2026-11-16', '2026-11-17', '2026-11-18']
    members = {'2018': [{'vnr': '000001', 'old': set(), 'market': '1', 'entry': '2020-01-01', 'exit': None},
                        {'vnr': '000002', 'old': set(), 'market': '1', 'entry': '2020-01-01', 'exit': None, 'shortage_flag': '1'}]}
    listed = [['000001'], ['000001'], ['000001', '000002']]
    captures = [(d, [{'NordicArticleNumber': v} for v in vs]) for d, vs in zip(days, listed)]
    assert newly_critical(captures, members) == []  # without the register day, market dates alone find an alternative
    (event,) = newly_critical(captures, members, register_date='2026-11-17')
    assert event['date'] == '2026-11-17' and event['after'] == '2026-11-16'
    event.update({'medicine': 'Test', 'strength': '', 'packages': [{'name': 'Test', 'strength': '', 'vnr': '000001', 'pack_label': {'en': '30 tablets', 'fi': '30 tablettia'}}]})
    es, snapshots, history = sample()
    files = feeds(es, snapshots, history, critical=[event])
    for name, lang, found, method in (('feed.xml', 'en', 'the check found no other qualifying package in this substitution group', 'the register’s own flags count only on the register’s own date'),
                                      ('feed-fi.xml', 'fi', 'tarkistus ei löytänyt tämän vaihtokelpoisuusryhmän muuta tarkistuksen täyttävää pakkausta', 'rekisterin omat merkinnät otetaan huomioon vain rekisterin omana päivänä')):
        root = ET.fromstring(files[name].encode('utf-8'))
        (entry,) = [e for e in root.findall(ATOM + 'entry') if '/group/2018/' in e.findtext(ATOM + 'id')]
        text = entry.findtext(ATOM + 'summary')
        assert found in text and method in text, lang

