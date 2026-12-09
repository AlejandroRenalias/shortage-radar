"""site/style.css: every block that opens is closed, and no `}` closes a block that is not open.

A stray `}` between two rules makes the parser drop the rule after it, and an unclosed `@media` block
makes it nest the rules after it in that query. The two can cancel out in a plain count of braces,
so the scan below tracks the depth rule by rule."""
import re
from pathlib import Path

CSS = Path(__file__).resolve().parents[1] / 'site/style.css'
AT_QUERY = re.compile(r'@(media|supports|container|layer)\b')


def brace_faults(css):
    """Return a list of (line, text) faults: a `}` with no open block, a block left open, a query inside a query."""
    css = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', '', m.group()), css, flags=re.S)
    css = re.sub(r'"[^"\n]*"|\'[^\'\n]*\'', '""', css)
    faults, stack, start, line = [], [], 0, 1
    for i, ch in enumerate(css):
        if ch == '\n':
            line += 1
        elif ch == '{':
            prelude = css[start:i].strip()
            if AT_QUERY.match(prelude) and any(AT_QUERY.match(p) for _, p in stack):
                faults.append((line, 'at-rule nested in an at-rule (an unclosed block above it?): ' + prelude[:60]))
            stack.append((line, prelude))
            start = i + 1
        elif ch == '}':
            if not stack:
                faults.append((line, 'stray }'))
            else:
                stack.pop()
            start = i + 1
        elif ch == ';':
            start = i + 1
    faults += [(ln, 'block never closed: ' + p[:60]) for ln, p in stack]
    return faults


def test_stylesheet_braces_are_balanced():
    assert brace_faults(CSS.read_text(encoding='utf-8')) == []


def test_stray_closing_brace_is_found():
    css = '.a{color:red}\n}\n.b{color:blue}\n'
    assert brace_faults(css) == [(2, 'stray }')]


def test_unclosed_media_is_found_even_when_a_stray_brace_balances_the_count():
    css = ('@media (min-width:720px){\n.a{color:red}\n'
           '}\n}\n'                      # stray: the count is now even again after the next block
           '@media (min-width:720px){\n.b{color:blue}\n'
           '@media (max-width:99px){\n.c{color:green}\n}\n')
    found = brace_faults(css)
    assert any(text == 'stray }' for _, text in found)
    assert any(text.startswith('block never closed') for _, text in found)
    assert any(text.startswith('at-rule nested') for _, text in found)


def test_braces_in_comments_and_strings_are_ignored():
    css = '/* } stray in a comment { */\n.a::after{content:"}"}\n.b::after{content:\'{\'}\n'
    assert brace_faults(css) == []
