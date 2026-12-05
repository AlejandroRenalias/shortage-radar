"""The text values of docs/DESIGN.md, read from site/style.css: sizes, and contrast on white (WCAG AA asks 4.5:1 for normal text)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'site/style.css').read_text(encoding='utf-8')
DESIGN = (ROOT / 'docs/DESIGN.md').read_text(encoding='utf-8')
MEDICINE = CSS[CSS.index('/* ---- Medicine page (docs/DESIGN.md)'):]
ROOT_PX = 17


def luminance(colour):
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def on_white(colour):
    return 1.05 / (luminance(colour) + 0.05)


def token(name):
    return re.search(r'(?<![\w-])' + name + r':(#[0-9a-f]{6})', CSS).group(1)


def test_every_text_colour_passes_aa_on_white_and_the_guide_states_its_ratio():
    darker = re.search(r'\.site-header,\.site-footer,html\[data-page="medicine"\] main\{--muted:(#[0-9a-f]{6})\}', CSS).group(1)
    colours = {'--ink': token('--ink'), '--text': token('--text'), '--muted (header, footer, medicine page)': darker,
               '--green-ink': token('--green-ink'), '--red': token('--red'), '--soon': token('--soon')}
    for name, colour in colours.items():
        ratio = on_white(colour)
        assert ratio >= 4.5, (name, colour, ratio)
        assert f'`{colour}` | {ratio:.1f}:1' in DESIGN, f'{name}: docs/DESIGN.md should say {colour} | {ratio:.1f}:1'
    assert on_white(darker) > on_white(token('--muted')), 'darker than the grey of the other pages'


def test_no_text_of_the_medicine_page_is_under_14_px_and_tables_are_at_least_15_px():
    assert re.search(r'html\[data-page="medicine"\]\{[^}]*font-size:17px;line-height:1\.5\}', CSS)
    sizes = [float(n) * (ROOT_PX if unit == 'rem' else 1) for n, unit in re.findall(r'font-size:(\d*\.?\d+)(rem|px)', MEDICINE)]
    assert sizes and min(sizes) >= 14, min(sizes)
    table = re.search(r'\[data-page="medicine"\] \.alt-table\{font-size:(\d*\.?\d+)rem', MEDICINE).group(1)
    assert float(table) * ROOT_PX >= 15
    assert '[data-page="medicine"] main{font-variant-numeric:tabular-nums}' in MEDICINE
    assert '[data-page="medicine"] main :is(p,li,dd){max-width:44rem}' in MEDICINE


def test_the_header_and_footer_have_no_text_under_14_px():
    for selector in (r'\.nav a\{', r'\.lang button\{', r'\.site-footer\{', r'\.foot-times\{', r'\.foot-title\{', r'\.brand\{'):
        rule = re.search(r'\n' + selector + r'[^}]*', CSS).group(0)
        size = re.search(r'font-size:(\d+(?:\.\d+)?)px', rule)
        assert size and float(size.group(1)) >= 14, rule
    # No narrower-screen rule shrinks the bottom bar again.
    assert not re.search(r'\.nav a\{[^}]*font-size:(?:\d|1[0-3])(?:\.\d+)?px', CSS)
