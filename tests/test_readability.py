"""The text values of docs/DESIGN.md, read from site/style.css: sizes, and contrast on the paper and on the panels (WCAG AA asks 4.5:1 for normal text)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'site/style.css').read_text(encoding='utf-8')
DESIGN = (ROOT / 'docs/DESIGN.md').read_text(encoding='utf-8')
MEDICINE = CSS[CSS.index('/* ---- Medicine page (docs/DESIGN.md)'):]
ROOT_PX = 18


def luminance(colour):
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def token(name):
    return re.search(r'(?<![\w-])' + name + r':(#[0-9a-f]{6})', CSS).group(1)


def test_every_text_colour_passes_aa_on_paper_and_panels_and_the_guide_states_its_ratios():
    paper, surface, foot = token('--paper'), token('--surface'), token('--foot')
    for name in ('--ink', '--muted', '--link', '--red', '--soon', '--ok'):
        colour = token(name)
        on_paper, on_surface = contrast(colour, paper), contrast(colour, surface)
        assert min(on_paper, on_surface, contrast(colour, foot)) >= 4.5, (name, colour)
        assert f'`{name}` | `{colour}` | {on_paper:.1f}:1 | {on_surface:.1f}:1 |' in DESIGN, name
    # A field border is not text: 3:1 against what it sits on.
    assert min(contrast(token('--line-strong'), paper), contrast(token('--line-strong'), surface)) >= 3


def test_the_status_labels_pass_aa_on_their_tint_and_say_their_dot_colours():
    for text, tint in (('--short-ink', '--short-tint'), ('--soon-ink', '--soon-tint')):
        ratio = contrast(token(text), token(tint))
        assert ratio >= 4.5
        assert f'`{token(text)}` on `{token(tint)}` ({ratio:.1f}:1)' in DESIGN
    # The dot is a second cue, still 3:1 on its tint.
    assert contrast(token('--short-mark'), token('--short-tint')) >= 3 and contrast(token('--soon-mark'), token('--soon-tint')) >= 3


def test_a_status_label_is_one_body_line_high_with_no_border_and_a_dot():
    block = CSS[CSS.index('/* ---- Status signs'):CSS.index('/* ---- Shortage list page')]
    assert 'border-radius:var(--r-sign);font-size:15px;font-weight:700;line-height:28px' in block
    assert not re.search(r'\.st[^{]*\{[^}]*border:(?!0)', block)
    assert re.search(r'\.st\.short::before,\.st\.soon::before[^{]*\{content:"";position:absolute', block)
    assert '.st.ok{color:var(--ok);font-weight:400' in block and '.st.ok::before' not in block


def test_no_text_of_the_medicine_page_is_under_14_px_and_tables_are_at_least_15_px():
    assert re.search(r'html\[data-page="medicine"\]\{[^}]*font-size:18px;line-height:1\.55\}', CSS)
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
