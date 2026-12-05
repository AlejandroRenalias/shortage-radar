"""What docs/DESIGN.md bans (scripts/check_design.py): the report finds each banned style and emoji, and the site holds none."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import check_design

BANNED = """
:root{--pill:999px;--r:12px}
.pill{border-radius:var(--pill)}
.card{border-radius:var(--r)}
@media (min-width:720px){
  .hero{background:linear-gradient(180deg,#fff,#000)}
  .box{box-shadow:0 1px 2px #000}
}
/* .not-a-rule{border-radius:20px} */
.callout{border-left:4px solid #b7791f}
.glass{backdrop-filter:blur(8px)}
.avatar{border-radius:50%}
"""


def rules_of(css):
    return [(selector, rule) for _, selector, rule, _ in check_design.violations(css)]


def test_every_banned_style_is_reported_with_its_line():
    assert rules_of(BANNED) == [('.pill', 'radius above 10 px'), ('.card', 'radius above 10 px'), ('.hero', 'gradient background'),
                                ('.box', 'box shadow'), ('.callout', 'left side bar'), ('.glass', 'glass effect'), ('.avatar', 'radius above 10 px')]
    assert check_design.violations(BANNED)[0][0] == 3


def test_allowed_styles_are_not_reported():
    allowed = """
    .btn{border-radius:6px;background:#0c5159;border:2px solid #000;box-shadow:none}
    .panel{border-radius:10px;background:var(--surface);border-top:8px solid #0c5159;border-left:1px solid #ccc}
    .st::before{border-radius:50%}
    .label .pkg-tab::before{border-radius:50%}
    .tl-dot{border-radius:50%;box-shadow:0 0 0 3px #fff}
    .tl-item::before{background:repeating-linear-gradient(90deg,#000 0 8px,transparent 8px 12px)}
    """
    assert rules_of(allowed) == []


def test_emoji_in_a_text_is_reported_and_plain_punctuation_is_not():
    assert check_design.emoji('a\nWarning ⚠️') == [(2, '⚠'), (2, '️')]
    assert check_design.emoji('Ei tiedossa — 5–7 ” • →') == []


def test_the_site_holds_no_banned_style_and_no_emoji(capsys):
    assert check_design.main(['--strict']) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == '0 banned styles'


def test_every_brace_of_the_style_sheet_has_its_pair():
    """A stray closing brace makes the browser drop the rule that follows it."""
    css = re.sub(r'/\*.*?\*/', '', check_design.CSS.read_text(encoding='utf-8'), flags=re.S)
    depth = 0
    for mark in re.findall(r'[{}]', css):
        depth += 1 if mark == '{' else -1
        assert depth >= 0
    assert depth == 0
