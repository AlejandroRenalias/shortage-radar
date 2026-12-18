"""The Cloudflare Pages redirect file: /eu leads to the EU critical medicines page, /critical stays as it is."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rules():
    text = (ROOT / 'site/_redirects').read_text(encoding='utf-8')
    return [line.split() for line in text.splitlines() if line.strip() and not line.startswith('#')]


def test_eu_redirects_permanently_to_critical():
    assert ['/eu', '/critical', '301'] in rules()


def test_no_rule_moves_the_critical_page_or_loops():
    for source, target, *_ in rules():
        assert source not in ('/critical', '/critical.html')
        assert source != target
