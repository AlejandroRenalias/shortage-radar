"""Wording of the audit fixes: the label for a package with no substitution group, the line on every text that says a package left the list,
the end-date question, the Finnish word for a capture and the feed and pack texts. Both languages, read from site/i18n.js and the page scripts."""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import changes
import pilot_pages
from packs import name_with_strength
from pages import render_pages

I18N = (ROOT / 'site' / 'i18n.js').read_text(encoding='utf-8')
EN_PART, FI_PART = I18N.split('\n  fi: {', 1)[0], I18N.split('\n  fi: {', 1)[1]


def text_of(lang, key):
    """The source line of a key in one language, without its key and trailing comma."""
    part = EN_PART if lang == 'en' else FI_PART
    found = re.findall(r'^    ' + key + r': (.+?),?\s*$', part, re.M)
    assert len(found) == 1, (lang, key)
    return found[0]


def test_a_package_with_no_substitution_group_is_not_said_to_be_unswitchable():
    # The data has no group for the package: the label says that, never that the pharmacy cannot switch.
    assert text_of('en', 'sizeNoSwitch') == '"No substitution group in the data"'
    assert text_of('fi', 'sizeNoSwitch') == '"Ei vaihtokelpoisuusryhmää aineistossa"'
    assert text_of('en', 'sizeFilter_noswitch') == '"No group"' and text_of('fi', 'sizeFilter_noswitch') == '"Ei ryhmää"'
    assert 'Ask your pharmacist or prescriber' in text_of('en', 'sizeNoGroupNote') and 'Kysy apteekista tai lääkkeen määrääjältä' in text_of('fi', 'sizeNoGroupNote')


def test_no_cannot_switch_wording_remains():
    wording = re.compile(r'cannot switch|can ?not switch|ei voi vaihtaa', re.I)
    files = [*(ROOT / 'site').glob('*.js'), *(ROOT / 'scripts').glob('*.py'), *(ROOT / 'docs').glob('*.md'), ROOT / 'README.md', ROOT / 'AGENTS.md']
    found = [f.name for f in files if wording.search(f.read_text(encoding='utf-8'))]
    assert not found, found
    for name, page in render_pages(749).items():
        assert not wording.search(page), name


def test_every_text_for_a_package_that_left_the_list_says_that_this_is_no_proof_of_supply():
    line = {'en': 'This does not show that supply has returned.', 'fi': 'Tämä ei osoita, että saatavuus on palautunut.'}
    for lang in ('en', 'fi'):
        for key in ('myOff', 'myChLeft'):
            assert text_of(lang, key).rstrip('`').endswith(line[lang]), (lang, key)
    # The earlier results of the shortage list and of the home search show the line of the medicine page (copy.mdLeftNote).
    for script in ('shortages.js', 'patient.js'):
        assert 'mdLeftNote' in (ROOT / 'site' / script).read_text(encoding='utf-8'), script
    # The Finnish page of a medicine that is not on the list says it already.
    assert pilot_pages.LEFT == 'Listalta poistuminen ei osoita, että saatavuus on palautunut.'


def test_the_end_date_question_counts_removals_and_says_the_rule_before_the_figure():
    assert text_of('en', 'rsBTitle') == '"How long after the estimated end date do notices leave the list?"'
    assert text_of('fi', 'rsBTitle').startswith('"Kuinka pian arvioidun päättymispäivän jälkeen ilmoitukset poistuvat listalta?')
    for lang in ('en', 'fi'):
        for key in ('rsBTitle', 'rsBMenu', 'rsBAnswer', 'rsBWithin'):
            assert not re.search(r'hold\?|pitävät|near the date|arvion tienoilla', text_of(lang, key), re.I), (lang, key)
    script = (ROOT / 'site' / 'research.js').read_text(encoding='utf-8')
    assert script.index("el('p', 'rs-warn', t.rsBNotProof)") < script.index("el('p', 'rs-answer', t.rsBAnswer(")


def test_finnish_uses_one_word_for_a_capture():
    # "tilannekuva" is the word the site used most; the others (tallenne, tallennus, kaappaus) named the same thing.
    assert not re.search(r'\b[Tt]allen(?:ne\b|nett[ae]\b)|\b[Tt]allente|kaappau|\b[Tt]allennu(?:ks|st(?!ila))', FI_PART)
    assert FI_PART.count('tilannekuva') > 30


def test_the_finnish_wording_faults_are_fixed():
    assert 'Mediaani on kesto, jota lyhyempi puolet häiriöistä on.' in FI_PART
    assert 'puolet niistä on kestänyt jo ${w}, eivätkä ne ole päättyneet' in FI_PART
    assert 'Fimean ${shortages} päivätyllä saatavuushäiriölistalla: ryhmästä' in FI_PART
    assert 'Saatavuustutka on valinnut, muuntanut ja yhdistänyt tiedot.' in FI_PART and 'Shortage Radar' not in FI_PART
    assert text_of('en', 'histUnknown') == '"The days between captures are not known."'
    assert 'with a reported shortage now' in text_of('en', 'heroLine') and 'in shortage now' not in EN_PART
    assert 'also after two weeks' in text_of('en', 'heroSub') and 'myös yli kahden viikon kuluttua' in text_of('fi', 'heroSub')
    methods = (ROOT / 'scripts' / 'critical_copy_methods.py').read_text(encoding='utf-8')
    assert 'arvioituine päättymispäivineen' in methods and 'Fimea ei ole hyväksynyt tätä sivustoa.' in methods and 'Fimea ei tue' not in methods
    assert 'Päiväkirja' not in (ROOT / 'scripts' / 'data_page.py').read_text(encoding='utf-8') + (ROOT / 'scripts' / 'data_dictionary.py').read_text(encoding='utf-8')


def test_finnish_feed_names_and_rules():
    es = [{'NordicArticleNumber': '111111', 'name': 'Bicavera 4.25 % Glukoosi, 1.25 Mmol/L Kalsium', 'strength': '4,25 % glukoosi, 1,25 mmol/l kalsium',
           'pack_label': {'en': '2 x 5000 ml', 'fi': '2 x 5000 ml'}}]
    # The name holds the strength with decimal points: it is not added again with decimal commas.
    assert name_with_strength(es[0]['name'], es[0]['strength'], 'fi', '2 x 5000 ml') == es[0]['name']
    assert name_with_strength('Zyprexa', '10 mg', 'fi', '30 tablettia') == 'Zyprexa 10 mg'
    assert changes.TEXT['fi']['author'] == 'Saatavuustutka' and changes.TEXT['en']['author'] == 'Shortage Radar'
    assert 'valikoitu' in changes.TEXT['fi']['rights'] and 'valittu' not in changes.TEXT['fi']['rights']
    assert 'kaupan kaupanolopäivien' not in changes.TEXT['fi']['critical_when']('1.1.2026', '2.1.2026')


def test_a_pack_text_equal_to_the_strength_is_not_repeated_and_the_page_says_where_the_substance_name_is_from():
    assert pilot_pages.pack_name({'strength': '10 mg', 'pack': '10 mg'}) == '10 mg'
    assert pilot_pages.pack_name({'strength': '10 mg', 'pack': '10 MG'}) == '10 mg'
    assert pilot_pages.pack_name({'strength': '10 mg', 'pack': '28 tablettia'}) == '10 mg, 28 tablettia'
    assert pilot_pages.SHARED['substanceNote'] == 'Vaikuttavan aineen nimi on rekisterin englanninkielinen nimi.' == text_of('fi', 'substanceNote').strip('"')
    assert 'language === \'fi\' && e.substances' in (ROOT / 'site' / 'medicine.js').read_text(encoding='utf-8')
