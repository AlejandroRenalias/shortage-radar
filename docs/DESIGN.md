# Design guide

Shortage Radar is a medical information service. It reads like a well-set health booklet: warm paper, a serif for headings and names, large calm text, thin rules. It is independent: never copy the logo, brand colours or names of Fimea, Kela, THL, Suomi.fi or others, and never look official.

**Layouts that follow this guide:** the shared header, footer and bottom bar, the home page, the shortage list and the medicine page. The EU list, trends, group, My medicines, About and professional pages take the same tokens and fonts and keep their older layouts until each is restyled. Do not copy their old layouts.

## Banned

- Gradients (only the timeline draws its line with one).
- Glass: `backdrop-filter` and blur.
- `box-shadow` on boxes.
- Corners above 10 px, and pill chips (`999px`). Round status dots are the exception.
- Coloured left side bars.
- Emoji and picture symbols in page texts.
- Rows of cards that each carry an icon.
- Giant stat tiles. A count is a sentence, or a number under a word label.
- A sentence repeated in every row or card.
- Illustrations, background shapes, hero pictures, and icons next to headings, menu items or list rows.

`python scripts/check_design.py` lists what `site/style.css` and the page texts break of the first six points; `--strict` exits 1, and a test runs it. The other points are checked by looking at screenshots.

## Tokens (`site/style.css`, `:root`)

| Use | Token | Value | On paper | On panel |
|---|---|---|---|---|
| Page | `--paper` | `#f1eadc` | | |
| Panels and sheets | `--surface` | `#fbf7ee` | | |
| Input fields | `--field` | `#fffdf8` | | |
| Footer | `--foot` | `#e7decb` | | |
| Text and headings | `--ink` | `#262119` | 13.4:1 | 14.9:1 |
| Secondary text | `--muted` | `#575042` | 6.7:1 | 7.5:1 |
| The one accent: links, the primary action, focus | `--link` | `#0c5159` | 7.5:1 | 8.4:1 |
| Status only: shortage | `--red` | `#9c2a1b` | 6.4:1 | 7.1:1 |
| Status only: upcoming | `--soon` | `#7a4e00` | 6.0:1 | 6.7:1 |
| Status only: no reported shortage | `--ok` | `#4c5a45` | 6.1:1 | 6.9:1 |
| Rules | `--line` | `#d3c8b0` | | |
| Borders of fields | `--line-strong` | `#7d735f` | 3.9:1 | 4.4:1 |

All text passes WCAG AA (4.5:1). Field borders pass 3:1.

- **Spacing:** `--gap-1` to `--gap-6`: 6, 12, 18, 24, 36, 60 px between blocks and sections. Inside components `--s1` to `--s8`: 4, 8, 12, 16, 24, 32, 48, 64 px.
- **Corners:** panels `--r` 10 px, controls `--r-ctl` 6 px, status labels `--r-sign` 4 px.
- **Rules:** 1 px `--line` between rows; 2 px `--ink` under a group heading of the list.

## Type

Headings and medicine names: **Literata** (`--head`), weight 600, names 700. Everything else: **Figtree** (`--font`). Both are self-hosted (`site/fonts`, SIL Open Font License), latin and latin-ext, `font-display:swap`, each address versioned with `?v=`.

| Text | Size | Line height |
|---|---|---|
| Body | 18 px | 1.55 |
| Secondary: hints, meta lines, notes, table notes | 15 to 16 px (never under 14) | 1.5 |
| H1 | home 37 px, 58 px from 980 px; list 33 px, 44 px from 760 px; medicine name 2.35rem, 3rem from 600 px | 1.1 to 1.2 |
| H2 | home 27 px; medicine sheets 1.625rem | 1.2 |
| H3 | medicine 1.25rem | 1.3 |
| Names in lists | 19 to 20 px Literata bold | 1.35 |
| Today's counts | 23 px Literata | 1.5 |
| Status heading of the medicine page; estimate line | 1.25rem; 1.5rem Literata | 1.3 |
| Tables | 16.5 px (never under 15) | 1.4 |
| Bottom bar, footer | 14 to 16 px | |

Numbers, dates and codes use `tabular-nums`. A line of text holds about 70 characters.

## Status signs

The words say the status. Colour and a small dot make it visible in a row; neither stands alone.

| Status | Label (`.st`) | Look |
|---|---|---|
| Reported shortage | `.st.short` | `#82200f` on `#f7e3dd` (7.9:1), a red dot before the words |
| Reported as upcoming | `.st.soon` | `#5c3d00` on `#faeecb` (8.6:1), an amber dot before the words |
| No reported shortage, start unknown | `.st.ok` | plain calm text, no tint, no dot, never green praise |

- A label is one line of body text high (28 px), 4 px corners, no border. A long label wraps inside its tint.
- Use the same sign in list rows, search results, home rows and the alternatives tables. A layout gives the sign room instead of squeezing it: below 1200 px the list rows are blocks, not table columns, and below 1100 px the alternatives tables are too.
- **Medicine page status box:** the warm panel, a 4 px line in the status colour on top, the status word as a heading with a dot before it. No filled header strip. A package that left the list has a neutral line and no dot.

## Patterns

- **Page:** `--paper`, content on the header's edges (up to 1116 px). One H1, H2 for sections.
- **Home:** the question and the labelled search beside a panel with today's counts as one sentence; then the latest started shortages as rows beside the week's two numbers; then the other pages as links, and one closed "More information".
- **Shortage list:** filters in a narrow left column (from 980 px), native radio buttons and selects; on a phone they open from one button. One panel above the list holds the count of packages without an interchangeable one and the shared note. One table; in the default order it is grouped under the status names with their counts. Below 1100 px each row stacks.
- **Medicine page:** a label-like head (accent stripe on top) with name, strength, pack, form, group and the data date; the key facts in a left column from 960 px; then the status box, the timeline, what to do with the main actions, the alternatives by pack-size class, history and package details, each on its own sheet. On narrow screens the key facts follow the alternatives.
- **Alternatives tables:** a table shows at most 5 rows; the rest opens with "Show N other packages in this class". The link column is headed "Apteekki.fi".
- **Say a date once on a narrow screen:** when the timeline shows start, today and estimate, the key facts show only VNR and ATC there.
- **Buttons:** rectangles, 6 px corners, at least 48 px high, no arrows or icons. One primary action (filled accent); a second is outlined; the rest are text actions.
- **Links:** underlined text. An outside service is a text link with the external-link mark. A link or button to an outside service tells screen readers that it opens a new tab.
- **Lists:** more than 5 similar items go in a table or in rows with thin rules, never in a card grid.
- **Forms:** a visible label above each field, rectangular fields, native select, checkbox and radio. No chips.
- **Lines that mean something** (the timeline) are named in words.
- **Header:** brand, text links with the current page underlined, language. **Phones:** the five-tab bar stays at the bottom, flat, same paper and rule as the header.
- **Check:** every page change has screenshots at 360 and 1280 px, in Finnish and English.

## Words

- **Write a shared text once per page.** An explanation or safety sentence that many cards or rows would share goes in one note above the list (`.list-note`), with a link to the About page. A row holds only what differs: name, strength, pack size, status label, dates, alternatives line.
- Plain words and full sentences. No line that states the obvious.
- Keep every safety statement. "No reported shortage" never means "available". The same active ingredient never means "interchangeable". "Other pack size" never means "not substitutable". A pack-size class is not the same number of units. Date every fact. Point to the pharmacist.
