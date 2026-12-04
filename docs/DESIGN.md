# Design guide

Shortage Radar is a medical information service. It must look like a sober public service, not like a product demo. It is independent: never copy the logo, brand colours or names of Fimea, Kela, THL, Suomi.fi or others, and never look official. Borrow only their restraint.

Applied so far: shared header and footer, the medicine page, and the one-text-once rule. Other pages follow, one change each.

## Tokens (`site/style.css`, `:root`)

| Use | Token | Value |
|---|---|---|
| Page, header, footer, bottom bar | `--white` | `#fff` |
| Headings / body text / secondary text | `--ink` / `--text` / `--muted` | `#0f2a24` / `#1a2a25` / `#435650` |
| Rules / control borders | `--line` / `--line-strong` | `#d3ded9` / `#6b857c` |
| The one accent: links and the primary action | `--green-ink` | `#00704b` |
| Status only: shortage / upcoming | `--red` / `--soon` | `#a32a1f` / `#264a78` |
| Corner radius of controls and the box | `--r-ctl` | `3px` |
| Spacing | `--s1`…`--s8` | 4, 8, 12, 16, 24, 32, 48, 64 px |

Font: Atkinson Hyperlegible Next (kept: it is a reading font), digits from Public Sans. Body 17 px; small text 15 px; H1 30 to 36 px; H2 21 px; H3 17 px. Headings 700. Numbers and codes use `tabular-nums`.

## Patterns

- **Page:** flat white. Sections are parted by a heading and a thin rule, not by cards.
- **Box:** only where there is a real boundary, for example the status summary. One per page. No tinted fill, no coloured side bar, no shadow.
- **Hierarchy:** one H1, H2 for sections. Type does the work, not colour or containers.
- **Status:** a short word in the status colour. Never a large coloured block. "No longer on the list" is neutral, not green.
- **Buttons:** rectangle, 3 px corners, at least 44 px high, no arrows, no pills, no icons. One primary action per page.
- **Links:** underlined text. An outside service is a text link with the small external-link mark. Say once that it opens a new tab.
- **Tables:** real `<table>`, thin row rules, left aligned, bold column heads. Below 720 px each row stacks.
- **Width:** from 960 px, content plus a side column (key facts), on the same edges as the header. No narrow centred strip.
- **Icons:** few, small, one colour, only where they carry meaning (external link, open and close, warning).
- **Bottom bar (phones):** flat, same surface and rule as the header.

## Words

- **Write a shared text once per page.** An explanation or safety sentence that many cards or rows would share goes in one note above the list (`.list-note`), with a link to the About page. A card holds only what differs: name, strength, pack size, status label, dates, alternatives line.
- Plain labels. No line that states the obvious.
- Keep every safety statement. "No reported shortage" never means "available". The same active ingredient never means "interchangeable". "Other pack size" never means "not substitutable". Date every fact. Point to the pharmacist.
