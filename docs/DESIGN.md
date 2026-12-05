# Design guide

Shortage Radar is a medical information service. It must look like a sober public service, not like a product demo. It is independent: never copy the logo, brand colours or names of Fimea, Kela, THL, Suomi.fi or others, and never look official. Borrow only their restraint.

**These rules apply to every page. Most pages do not meet them yet.** Compliant now: the shared header and footer, and the medicine page. Home, home search results, shortage list, group, trends, EU list, About, My medicines and the professional page are fixed one at a time. Do not copy their old styles.

## No decoration

No illustrations, background shapes, gradients, hero sections, stat tiles, or icons next to headings, menu items or list rows. If removing an element loses no information and no control, remove it.

## Banned

- `border-radius` above 4 px, and `999px` pills.
- `linear-gradient` backgrounds (only the timeline draws its line this way).
- `box-shadow` on boxes.
- Coloured left side bars.
- Tinted panels.

`python scripts/check_design.py` lists what `site/style.css` still breaks. `--strict` exits 1; a later change turns it into a test.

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

Font: Atkinson Hyperlegible Next, digits from Public Sans. Body 17 px; small text 15 px; H1 30 to 36 px; H2 21 px; H3 17 px. Headings 700. Numbers and codes use `tabular-nums`.

## Patterns

- **Page:** flat white, left aligned. Sections are parted by a heading and a thin rule, not by cards. One H1, H2 for sections.
- **Order:** the answer, what to do and the main action, then the evidence, then the method.
- **Box:** only where there is a real boundary, for example the status summary. One per page.
- **Status:** a short word in the status colour. "No longer on the list" is neutral, not green.
- **Buttons:** rectangle, 3 px corners, at least 44 px high, no arrows, no icons. One primary action; the others are plain text actions.
- **Links:** underlined text. An outside service is a text link with the external-link mark. Say once that it opens a new tab.
- **Lists:** more than 5 similar items go in a table or in rows with thin rules, never in a card grid. Real `<table>`, left aligned, bold column heads; below 720 px each row stacks.
- **Forms:** a visible label above each field, rectangular fields, native select, checkbox and radio. No chips.
- **Lines that mean something** (the timeline) are named in words.
- **Width:** from 960 px, content plus a side column of key facts, on the same edges as the header.
- **Bottom bar (phones):** flat, same surface and rule as the header.
- **Check:** every page change has screenshots at 360 and 1280 px, compared with the medicine page.

## Words

- **Write a shared text once per page.** An explanation or safety sentence that many cards or rows would share goes in one note above the list (`.list-note`), with a link to the About page. A card holds only what differs: name, strength, pack size, status label, dates, alternatives line.
- Plain words and full sentences. No line that states the obvious.
- Keep every safety statement. "No reported shortage" never means "available". The same active ingredient never means "interchangeable". "Other pack size" never means "not substitutable". A pack-size class is not the same number of units. Date every fact. Point to the pharmacist.
