"""Report what docs/DESIGN.md bans. `python scripts/check_design.py` lists it; `--strict` also exits 1 when there is something.

It checks the style sheet (pill corners, gradients, glass, box shadows, left side bars) and the texts of the pages (emoji). The other rules of
docs/DESIGN.md (no icon-card rows, no stat tiles, no text repeated in every row) need a person to look at the screenshots.
The timeline (selectors with `.tl-`) may draw its dots and lines, and a round status dot is a circle.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / 'site' / 'style.css'
# The files whose text reaches a page.
TEXTS = ('site/*.js', 'scripts/pages.py', 'scripts/pilot_pages.py', 'scripts/critical_pages.py', 'scripts/critical_copy.py')
MAX_RADIUS = 10
MAX_SIDE_BORDER = 2
EMOJI = re.compile('[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]')
DOT = re.compile(r'::?(?:before|after)\b|-dot\b')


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
    return number * 18 if unit in ('rem', 'em') else number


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
            tokens = value.replace('!important', '').replace('/', ' ').split()
            sizes = [pixels(x, variables) for x in tokens]
            if any(x is not None and x > MAX_RADIUS for x in sizes) and not (tokens == ['50%'] and DOT.search(selector)):
                rule = 'radius above 10 px'
        elif prop.startswith('background') and 'gradient(' in value:
            rule = 'gradient background'
        elif prop in ('backdrop-filter', '-webkit-backdrop-filter') or (prop == 'filter' and 'blur(' in value):
            rule = 'glass effect'
        elif prop == 'box-shadow':
            rule = 'box shadow'
        elif prop in ('border-left', 'border-left-width', 'border-inline-start', 'border-inline-start-width'):
            widths = [pixels(x, variables) for x in value.split()[:1]]
            if any(x is not None and x > MAX_SIDE_BORDER for x in widths):
                rule = 'left side bar'
        if rule:
            out.append((line, selector, rule, f'{prop}:{value}'))
    return out


def emoji(text):
    """[(line, character)] for each emoji or picture symbol in a text."""
    return [(n, m.group(0)) for n, line in enumerate(text.splitlines(), 1) for m in EMOJI.finditer(line)]


def main(argv):
    found = violations(CSS.read_text(encoding='utf-8'))
    for line, selector, rule, declaration in found:
        print(f'site/style.css:{line}: {rule}: {selector} {{ {declaration} }}')
    for pattern in TEXTS:
        for path in sorted(ROOT.glob(pattern)):
            for line, char in emoji(path.read_text(encoding='utf-8')):
                name = path.relative_to(ROOT).as_posix()
                found.append((line, name, 'emoji', f'U+{ord(char):04X}'))
                print(f'{name}:{line}: emoji: U+{ord(char):04X}')
    totals = {}
    for _, _, rule, _ in found:
        totals[rule] = totals.get(rule, 0) + 1
    print(f'{len(found)} banned styles' + (': ' + ', '.join(f'{rule} {n}' for rule, n in sorted(totals.items())) if totals else ''))
    return 1 if found and '--strict' in argv else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
