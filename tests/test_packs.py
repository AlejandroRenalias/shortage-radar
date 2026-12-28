import re
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from packs import STRENGTH_WORDS, name_with_strength, pack_label, strength_label


@pytest.mark.parametrize('text,unit,form,en,fi', [
    ('98', 'kpl', 'tabletti, kalvopäällysteinen', '98 tablets', '98 tablettia'),
    ('1', 'kpl', 'tabletti', '1 tablet', '1 tabletti'),
    ('100', 'kpl', 'depottabletti', '100 tablets', '100 tablettia'),
    ('2', 'kpl', 'kapseli, kova', '2 capsules', '2 kapselia'),
    ('30', 'kpl', 'resoribletti', '30 tablets', '30 tablettia'),
    ('10', 'kpl', 'depotlaastari', '10 patches', '10 laastaria'),
    ('11 + 42', 'kpl', 'tabletti, kalvopäällysteinen', '11 + 42 tablets', '11 + 42 tablettia'),
    ('100 g', 'g', 'voide', '100 g', '100 g'),
    ('5 ml', 'ml', 'injektioneste, liuos', '5 ml', '5 ml'),
    ('5', 'ml', 'silmätipat, liuos', '5 ml', '5 ml'),
    ('5 x 0.5 ml', 'ml', 'injektioneste', '5 x 0.5 ml', '5 x 0,5 ml'),
    ('56 suihketta', 'suihketta', 'transdermaalisumute', '56 sprays', '56 suihketta'),
    ('30', 'annosta', 'jauhe oraaliliuosta varten', '30 doses', '30 annosta'),
    ('10', 'kpl', 'injektioneste, liuos', '10 pcs', '10 kpl'),
    ('3 x 28', 'kpl', 'tabletti, kalvopäällysteinen', '3 x 28 tablets', '3 x 28 tablettia'),
    ('28 x 1', 'kpl', 'kapseli, kova', '28 x 1 capsules', '28 x 1 kapselia'),
    ('98 x 1', 'kpl', 'tabletti', '98 x 1 tablets', '98 x 1 tablettia'),
    ('4 x 7', 'kpl', 'depotlaastari', '4 x 7 patches', '4 x 7 laastaria'),
    ('3 x 28', 'kpl', 'injektioneste', '3 x 28', '3 x 28'),
    ('', 'kpl', 'tabletti', '', ''),
    ('75 mikrog', '', 'injektioneste', '75 microg', '75 mikrog'),
    ('10 mikrog + 0.5 ml', '', 'injektiokuiva-aine', '10 microg + 0.5 ml', '10 mikrog + 0,5 ml'),
    ('90 mikrol', '', 'injektioneste', '90 microl', '90 mikrol'),
    ('12 x 25 milj. IU', '', 'injektioneste', '12 x 25 million IU', '12 x 25 milj. IU'),
    ('10 x (3milj.IU+1ml)', '', 'injektioneste', '10 x (3 million IU+1ml)', '10 x (3milj.IU+1ml)'),
    ('6 x(50 mikrog.+2 ml)', '', 'injektioneste', '6 x(50 microg+2 ml)', '6 x(50 mikrog.+2 ml)'),
    ('10 x 1 annosta', '', 'injektioneste', '10 x 1 dose', '10 x 1 annosta'),
    ('2 x 11 annosta', '', 'injektioneste', '2 x 11 doses', '2 x 11 annosta'),
    ('4 x 120 yksikköä', '', 'injektioneste', '4 x 120 units', '4 x 120 yksikköä'),
    ('120 painallusta', '', 'nenäsumute', '120 actuations', '120 painallusta'),
    ('5 x 1 annos (5 pulloa ja 5 neulaa)', '', 'injektioneste', '5 x 1 dose (5 pulloa ja 5 neulaa)', '5 x 1 annos (5 pulloa ja 5 neulaa)'),
])
def test_pack_label_common_cases(text, unit, form, en, fi):
    assert pack_label(text, unit, form) == {'en': en, 'fi': fi}


def test_register_text_with_a_unit_is_kept():
    assert pack_label('10 x 500 mg', 'kpl', 'injektiokuiva-aine')['fi'] == '10 x 500 mg'


def test_strength_label_uses_a_decimal_comma_in_finnish():
    assert strength_label('2.5 mg', 'fi') == '2,5 mg' and strength_label('2.5 mg', 'en') == '2.5 mg'
    assert strength_label('0.02 mg / 3 mg', 'fi') == '0,02 mg / 3 mg'
    assert strength_label('1.5 mg/ml + 5 mg/ml', 'fi') == '1,5 mg/ml + 5 mg/ml'
    assert strength_label(None, 'fi') == ''


def test_name_with_strength():
    assert name_with_strength('Apixaban Sandoz', '5 mg', 'en') == 'Apixaban Sandoz 5 mg'
    assert name_with_strength('Apixaban Sandoz', '2.5 mg', 'fi') == 'Apixaban Sandoz 2,5 mg'
    assert name_with_strength('Burana 400 mg', '400 mg', 'en') == 'Burana 400 mg'
    assert name_with_strength('Burana', '', 'en') == 'Burana'


@pytest.mark.parametrize('raw,en', [
    ('20 mikrog / 24 tuntia', '20 microg / 24 hours'),
    ('5 mikrog/tunti', '5 microg/hour'),
    ('24 h', '24 hours'),
    ('20 mikrog/annos', '20 microg/dose'),
    ('200 Speywood-yksikköä/ml', '200 Speywood-units/ml'),
    ('3 mg / vuorokausi', '3 mg / day'),
    ('27.5 mikrog/suihke', '27.5 microg/spray'),
    ('160 mikrog / 4.5 mikrog / inhalaatio', '160 microg / 4.5 microg / inhalation'),
    ('125 mikrog + 50 mikrog /painallus', '125 microg + 50 microg /actuation'),
    ('5 mg / pumpun painallus', '5 mg / pump actuation'),
    ('2.2 mg/pumpun käyttökerta', '2.2 mg/pump actuation'),
    ('2.5 mg/tippa', '2.5 mg/drop'),
    ('25 mikrogrammaa / annos', '25 microg / dose'),
    ('10 mikrog/ vapautunut annos', '10 microg/ delivered dose'),
    ('20 mikrog / 80 mikrol', '20 microg / 80 microl'),
    ('500 mikromol/ml', '500 micromol/ml'),
    ('10 000 solua / mikrolitra', '10 000 cells / microlitre'),
    ('0.23 x 10E6 elinkykyisiä CD34+ -soluja/ml', '0.23 x 10E6 viable CD34+ -cells/ml'),
    ('2 x 10exp13 vektorigenomia/ml', '2 x 10exp13 vector genomes/ml'),
    ('1 x 10exp13 genomikopiota/ml', '1 x 10exp13 genome copies/ml'),
    ('3x10exp11 viruspartikkelia/ml', '3x10exp11 viral particles/ml'),
    ('10-70 solupalloa/cm2', '10-70 spheroids/cm2'),
    ('200 milj. mikropalloa', '200 million microspheres'),
    ('3 milj.IU/0.5 ml', '3 million IU/0.5 ml'),
    ('2 miljoonaa KY', '2 million IU'),
    ('1 miljoona KY', '1 million IU'),
    ('1400 anti-hepariini KY/ml', '1400 anti-heparin IU/ml'),
    ('1.5 % glukoosi, 1.25 mmol/l kalsium', '1.5 % glucose, 1.25 mmol/l calcium'),
    ('4 mmol/l kalium', '4 mmol/l potassium'),
    ('1.2 mmol/l fosfaatti', '1.2 mmol/l phosphate'),
    ('25 mg ja 100 mg', '25 mg and 100 mg'),
    ('10 mg', '10 mg'),
])
def test_english_strength_translates_common_finnish_unit_words(raw, en):
    assert strength_label(raw, 'en') == en
    assert strength_label(raw, 'fi') == re.sub(r'(?<=\d)\.(?=\d)', ',', raw)


def test_strength_is_not_repeated_when_the_pack_label_starts_with_it():
    assert name_with_strength('Octreotide ratiopharm', '10 mg', 'en', '10 mg + 2 ml') == 'Octreotide ratiopharm'
    assert name_with_strength('Octreotide ratiopharm', '10 mg', 'en', '100 mg') == 'Octreotide ratiopharm 10 mg'
    assert name_with_strength('Octreotide ratiopharm', '22.5 mg', 'fi', '22,5 mg + 2 ml') == 'Octreotide ratiopharm'
    assert name_with_strength('Apixaban Sandoz', '5 mg', 'en', '60 tablets') == 'Apixaban Sandoz 5 mg'
    # In English the pack label has the unit translated, and that of an earlier build has not.
    assert [name_with_strength('Act-Hib', '10 mikrog', 'en', pack) for pack in ('10 microg + 0.5 ml', '10 mikrog + 0.5 ml')] == ['Act-Hib'] * 2
    assert name_with_strength('Mircera', '75 mikrog / 0.3 ml', 'en', pack_label('75 mikrog')['en']) == 'Mircera 75 microg / 0.3 ml'


def test_a_strength_that_is_in_the_name_is_not_added_in_english_words():
    name = 'Bicavera 1.5 % Glukoosi, 1.25 Mmol/L Kalsium'
    for lang in ('en', 'fi'):
        assert name_with_strength(name, '1.5 % glukoosi, 1.25 mmol/l kalsium', lang) == name


def test_the_site_and_the_build_use_the_same_english_words():
    line = re.search(r'const strengthWords = \{(.*?)\};', (Path(__file__).resolve().parents[1] / 'site/lib.js').read_text(encoding='utf-8'), re.S).group(1)
    assert {key.strip("'"): word for key, word in re.findall(r"('[^']+'|\w+):\s*'([^']+)'", line)} == STRENGTH_WORDS


def test_a_strength_that_the_pack_text_starts_with_is_not_repeated_in_english_words():
    for lang in ('en', 'fi'):
        assert name_with_strength('Kolistimetatnatrium Noridem', '2 milj. IU', lang, '2 milj. IU') == 'Kolistimetatnatrium Noridem'
