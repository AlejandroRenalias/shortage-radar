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

## Colours (`site/style.css`)

| Use | Token | Value | Contrast on white |
|---|---|---|---|
| Headings, names, values | `--ink` | `#0f2a24` | 15.3:1 |
| Body text | `--text` | `#1a2a25` | 15.0:1 |
| Secondary text (header, footer, medicine page) | `--muted` | `#33423e` | 10.6:1 |
| The one accent: links and the primary action (white text on it: the same ratio) | `--green-ink` | `#00704b` | 6.1:1 |
| Status only: shortage | `--red` | `#a32a1f` | 7.2:1 |
| Status only: upcoming | `--soon` | `#264a78` | 9.0:1 |

All text passes WCAG AA (4.5:1). Page, header, footer and bottom bar are white. Rules `--line` `#d3ded9`; control borders `--line-strong` `#6b857c`. Corner radius of controls and the box `--r-ctl` 3 px. Spacing `--s1`…`--s8`: 4, 8, 12, 16, 24, 32, 48, 64 px. Older pages keep the lighter `--muted` `#435650` until their change.

## Text

Font: Atkinson Hyperlegible Next, digits from Public Sans.

| Text | Size | Line height |
|---|---|---|
| Body, status, advice | 17 px (never under 16) | 1.5 |
| Secondary: meta lines, notes under headings, table notes, side-column labels | 15 px (never under 14) | 1.5 |
| Tables, including column heads | 16 px (never under 15) | 1.45, 12 px above and below each row |
| H1 | 30 px, 36 px from 600 px | 1.2 |
| H2 | 24 px, bold; 32 px above it plus a rule, 12 px below | 1.3 |
| H3 | 19 px, bold; 32 px above, 8 px below | 1.35 |
| Timeline and key-fact dates; VNR and ATC | 19 px bold; 21 px bold | 1.4 |
| Bottom bar, footer notes / header links, footer | 14 to 15 px / 16 px | 1.15 for bar labels |

- A line of text holds about 70 characters (`max-width:48ch`).
- Numbers, dates and codes use `tabular-nums`.
- In a table the package name is in normal weight; strength follows the name, pack size is on the next line.

## Patterns

- **Page:** flat white, left aligned. Sections are parted by a heading and a thin rule, not by cards. One H1, H2 for sections.
- **Order (medicine page):** name and status; the timeline; what to do and the main action; the alternatives; then the rest.
- **Say a date once on a narrow screen:** when the timeline shows start, today and estimate, the key facts there show only VNR and ATC. The side column on wide screens shows all four.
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
