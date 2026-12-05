"""Report the styles that docs/DESIGN.md bans. `python scripts/check_design.py` lists them; `--strict` also exits 1 when there is one.

It reads site/style.css only. Older pages still break the rules, so no test fails on the current file yet: the report shows what is left, and
a later change can run it with --strict. The timeline (selectors with `.tl-`) may draw its dots and lines.
"""
import re
import sys
from pathlib import Path

CSS = Path(__file__).resolve().parents[1] / 'site' / 'style.css'
MAX_RADIUS = 4
MAX_SIDE_BORDER = 2
TINT = re.compile(r'var\(--(?:mint|surface|icon-fill|[\w-]*tint)\b')


def rules(css):
    """(line, selector, property, value) for every declaration. @media and @supports are read through; comments are skipped."""
    css = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), css, flags=re.S)
    stack, start = [], 0
    for m in re.finditer(r'[{};]', css):
        chunk, at = css[start:m.start()], start
        start = m.end()
        if m.group(0) == '{':
            stack.append(' '.join(chunk.split()))
            continue
        if ':' in chunk and stack and not stack[-1].startswith(('@media', '@supports')):
            prop, value = chunk.split(':', 1)
            line = css.count('\n', 0, at + len(chunk) - len(chunk.lstrip())) + 1
            yield line, stack[-1], prop.strip().lower(), ' '.join(value.split())
        if m.group(0) == '}' and stack:
            stack.pop()


def pixels(token, variables):
    """The size of a length token in px; a percentage or a large em counts as large. None when it is not a length."""
    name = re.fullmatch(r'var\((--[\w-]+)\)', token)
    if name:
        token = variables.get(name.group(1), '')
    m = re.fullmatch(r'(\d*\.?\d+)(px|rem|em|%)?', token)
    if not m:
        return None
    number, unit = float(m.group(1)), m.group(2)
    return number * 17 if unit in ('rem', 'em') else number


def violations(css):
    """[(line, selector, rule, declaration)] of the banned styles, in file order."""
    found = list(rules(css))
    variables = {prop: value for _, _, prop, value in found if prop.startswith('--')}
    out = []
    for line, selector, prop, value in found:
        if prop.startswith('--') or '.tl-' in selector or value in ('0', 'none', 'transparent'):
            continue
        rule = None
        if prop.endswith('radius'):
            sizes = [pixels(x, variables) for x in value.replace('!important', '').replace('/', ' ').split()]
            if any(x is not None and x > MAX_RADIUS for x in sizes):
                rule = 'radius above 4 px'
        elif prop.startswith('background') and 'linear-gradient' in value:
            rule = 'gradient background'
        elif prop.startswith('background') and TINT.search(value) and not re.search(r':(hover|focus|active)', selector):
            rule = 'tinted panel'
        elif prop == 'box-shadow':
            rule = 'box shadow'
        elif prop in ('border-left', 'border-left-width', 'border-inline-start', 'border-inline-start-width'):
            widths = [pixels(x, variables) for x in value.split()[:1]]
            if any(x is not None and x > MAX_SIDE_BORDER for x in widths):
                rule = 'left side bar'
        if rule:
            out.append((line, selector, rule, f'{prop}:{value}'))
    return out


def main(argv):
    found = violations(CSS.read_text(encoding='utf-8'))
    for line, selector, rule, declaration in found:
        print(f'site/style.css:{line}: {rule}: {selector} {{ {declaration} }}')
    totals = {}
    for _, _, rule, _ in found:
        totals[rule] = totals.get(rule, 0) + 1
    print(f'{len(found)} banned styles' + (': ' + ', '.join(f'{rule} {n}' for rule, n in sorted(totals.items())) if totals else ''))
    return 1 if found and '--strict' in argv else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
