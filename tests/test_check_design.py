"""The report of banned styles (scripts/check_design.py). It does not fail on the current style sheet: older pages are not compliant yet."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import check_design

BANNED = """
:root{--r:12px;--mint:#eef5f1}
.pill{border-radius:999px}
.card{border-radius:var(--r)}
@media (min-width:720px){
  .hero{background:linear-gradient(180deg,#fff,#000)}
  .box{box-shadow:0 1px 2px #000}
}
/* .not-a-rule{border-radius:20px} */
.callout{border-left:4px solid #b7791f;background:var(--mint)}
"""


def rules_of(css):
    return [(selector, rule) for _, selector, rule, _ in check_design.violations(css)]


def test_every_banned_style_is_reported_with_its_line():
    assert rules_of(BANNED) == [('.pill', 'radius above 4 px'), ('.card', 'radius above 4 px'), ('.hero', 'gradient background'),
                               ('.box', 'box shadow'), ('.callout', 'left side bar'), ('.callout', 'tinted panel')]
    assert check_design.violations(BANNED)[0][0] == 3


def test_allowed_styles_are_not_reported():
    allowed = """
    .btn{border-radius:3px;background:#00704b;border:1px solid #000;box-shadow:none}
    .box{border-radius:4px;border-left:1px solid #ccc;border-radius:0}
    .btn:hover{background:var(--mint)}
    .tl-dot{border-radius:50%;box-shadow:0 0 0 3px #fff}
    .tl-item::before{background:repeating-linear-gradient(90deg,#000 0 6px,transparent 6px 10px)}
    """
    assert rules_of(allowed) == []


def test_the_report_runs_on_the_style_sheet_and_fails_only_when_asked(capsys):
    assert check_design.main([]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1].split(' ', 1)[1].startswith('banned styles')
    found = check_design.violations((ROOT / 'site/style.css').read_text(encoding='utf-8'))
    assert check_design.main(['--strict']) == (1 if found else 0)


def test_the_medicine_page_block_adds_no_banned_style():
    css = (ROOT / 'site/style.css').read_text(encoding='utf-8')
    block = css[css.index('/* ---- Medicine page (docs/DESIGN.md)'):]
    assert check_design.violations(block) == []
