# Design guide

Shortage Radar is a medical information service. It reads like a well-set health booklet: warm paper, a serif for headings and names, large calm text, thin rules. It is independent: never copy the logo, brand colours or names of Fimea, Kela, THL, Suomi.fi or others, and never look official.

**Layouts that follow this guide:** the shared header and footer, the home page, the shortage list, the medicine page, the EU critical medicines page, Trends, For professionals and About. The research page and My medicines follow it too. The group and EU code and method pages take the same tokens and fonts and keep their older layouts until each is restyled. Do not copy their old layouts.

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

CI also opens every built page of a pull request in a browser (`scripts/check_pages.py`, in Finnish and English):

- **Layout** at 360, 390, 768, 1024 and 1440 px: no sideways scroll; no text or box outside its container or the window (a negative margin declares its own bleed); body text 18 px, no text under 14 px, text in list and table rows at least 16 px; at 1440 px text that can be seen in the main content starts in the upper half of the first screen. At 360 and 390 px the H1 on every `laake/<slug>.html` page must wrap only at spaces, slashes or soft hyphens, even if the same word breaks on the base branch. For the other layout rules, a fault is new only when the head has more faults of its kind than the base, counted per page, language, width and rule. A list row with a package number or a link is counted for its key instead. The text, order and element of a fault are not compared. There is no list of exceptions.
- **Nothing lost:** every button, menu link, form field and warning of the base branch is still on the same page, and can be seen (folds opened). Safety and data-age notes are listed by their `site/i18n.js` key in `SAFETY_KEYS` (`scripts/check_elements.py`): add the key of a new one. The research notes (`.rs-warn`) are found by their element, so a new one needs no key. To remove or reword an element on purpose, add an entry to `design-checks/removed-allowed.json`: `{"page": "about.html*", "kind": "button" | "menu link" | "field" | "warning" | "page", "text": "...", "reason": "..."}`. `page` and `text` may use `*`; numbers are not compared. Only entries that the pull request adds count.

Both sites are built from the pull request's `data/` folder, as of the date of its newest capture or check; only the four lists written by hand (`data/published_pages.txt`, `data/word-groups.json`, `data/word-groups-known.json`, `data/english-names.json`) are each version's own.

To run both locally (Playwright with Chromium, version in `.github/workflows/test.yml`): `git worktree add ../base origin/main`, then `python scripts/check_pages.py --build --base ../base`.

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

A box that warns on the professional page (no interchangeable package) uses `--soon-tint` with a `#d9c68f` border. The rows of the EU critical medicines page use `#3d372c` (`--text-2`, about 11:1 on the panel) for company, form, route and the substance heading.

- **Spacing:** `--gap-1` to `--gap-6`: 6, 12, 18, 24, 36, 60 px between blocks and sections. Inside components `--s1` to `--s8`: 4, 8, 12, 16, 24, 32, 48, 64 px.
- **Corners:** panels `--r` 10 px, controls `--r-ctl` 6 px, status labels `--r-sign` 4 px.
- **Rules:** 1 px `--line` between rows; 2 px `--ink` under a group heading of the list.

## Type

Headings and medicine names: **Literata** (`--head`), weight 600, names 700. Everything else: **Figtree** (`--font`). Both are self-hosted (`site/fonts`, SIL Open Font License), latin and latin-ext, `font-display:swap`, each address versioned with `?v=`.

| Text | Size | Line height |
|---|---|---|
| Body | 18 px | 1.55 |
| Secondary: hints, meta lines, notes, table notes | 15 to 16 px (never under 14) | 1.5 |
| H1 | home 37 px (8.8vw on a narrower phone, so that "saatavuushäiriössä?" fits one line), 58 px from 980 px; list 33 px, 44 px from 760 px; medicine name 2.35rem, 2.6rem from 600 px; under 641 px a medicine name scales with the width (7vw, never under 1.4rem) so its longest word fits one line, on the medicine page and on the static medicine pages (`laake/`); Trends and About 32 px, 44 px from 760 px; EU critical medicines 25 px, 36 px from 760 px; For professionals 30 px | 1.1 to 1.2 |
| H2 | home 27 px; medicine 1.35rem, 1.6rem over the packages table; Trends and About 24 px, 27 px from 760 px; side headings of For professionals 20 px | 1.2 |
| H3 | medicine 1.25rem | 1.3 |
| Names in lists | 19 to 20 px Literata bold; EU critical medicines 21 px | 1.35 |
| EU critical medicines rows | pack size 17 px, dates 18 px, company line 16 px (no row text under 16 px) | 1.5 |
| Today's counts | 23 px Literata; the three link boxes of For professionals 30 px | 1.5 |
| Status word of the medicine page; its date | 1.15rem Figtree bold; 2.6rem Literata, scaling with the width on a phone so that the longest Finnish date fits one line | 1.15 to 1.3 |
| Tables | 16.5 px (never under 15) | 1.4 |
| Menu | 16.5 px | |
| Footer | 14 to 16 px | |

Numbers, dates and codes use `tabular-nums`. A line of text holds about 70 characters.

## Status signs

The words say the status. Colour and a small dot make it visible in a row; neither stands alone.

| Status | Label (`.st`) | Look |
|---|---|---|
| Reported shortage | `.st.short` | `#82200f` on `#f7e3dd` (7.9:1), a red dot before the words |
| Reported as upcoming | `.st.soon` | `#5c3d00` on `#faeecb` (8.6:1), an amber dot before the words |
| No reported shortage, start unknown | `.st.ok` | plain calm text, no tint, no dot, never green praise |

- A label is one line of body text high (28 px), 4 px corners, no border. A long label wraps inside its tint.
- Use the same sign in list rows, search results, home rows and the alternatives tables. A layout gives the sign room instead of squeezing it: below 1200 px the list rows are blocks, not table columns. In the packages of the medicine page a square carries the colour instead below 1100 px (see below).
- **Medicine page:** the status word has a dot before it and stands above the date. A package that left the list has no dot. In its rows of packages below 1100 px a square carries the colour (red on the list, amber outline starts later, pale neither), so the label beside it is plain words. In the table from 1100 px the label has a dot and coloured words, without a tint.

## Patterns

- **Page:** `--paper`, content on the header's edges (up to 1116 px). One H1, H2 for sections.
- **Home:** the question and the field "Add a medicine", with its button beside it at every width, next to a panel with today's counts as one sentence (under it on a phone); then the boxes of the medicines that were added on this device; then the other pages as links, and one closed "More information". Nothing else is on the page before a medicine is added.
- **Medicine boxes (home page and My medicines):** one box for each added medicine, in the grid of My medicines. A box has the name, the strength when one was typed, its form or how many forms it has ("2 forms", and a form that only unclear packages have counts too; "Gel and others" beside a box of another page with the same name), one square for each package, and a band: red "3 of 5 on the list", amber when the only notices start later, black when every package leaves the market, and no colour for "Not on the list". When a package of the name has unclear register data, a box without a listed package says so ("Not on the list, 1 package unclear") and is never black; without any other package it says only that ("1 package, its data unclear"). A square that is not on the list is paper-coloured, never green. With more than 24 packages the squares are small. A tap opens a line for each strength, under the row of the box: the strength as a link, its form when the box has several, its squares and its count, and the dates of the packages on the list. The note that a package off the list may still be missing from a pharmacy is once under all boxes.
- **Search answer (home page):** a typed name is answered with the same boxes, six at a time with "Show more" right under them, and the only box of an answer is open. "Add" adds the medicine when it is just what was typed; otherwise it asks to choose. Medicines for people come before those for animals. A name without a box (an animal medicine, a name that is not on the market) stands above the boxes when it is what was typed; all others are in the closed "Other names" under them. An opened box is scrolled into view with its first lines, and lists eight strengths before "Show all". A package number, or a name when the boxes did not load, is answered with a card or a row for each package: under its name the pack size, then the form, with the number by the rule of the shortage list.
- **Medicines behind an everyday word (home search):** the title of the group, one sentence with the count, then the rows of the other lists: the name as a link and "7 of 45" at the right, six rows and "Show all". The medicines with nothing on the list are under one closed line. The constipation medicines have a warning about belly pain in an outlined box above the rows, here and on the shortage list. At the end one line for a medicine that is missing and one safety note; no sign or colour on the rows, because a medicine with one package on the list is not short as a whole.
- **Shortage list:** filters in a narrow left column (from 980 px), native radio buttons and selects; on a phone they open from one button. One panel above the list holds the count of packages without an interchangeable one and the shared note. One table; in the default order it is grouped under the status names with their counts. A row has the name, then the strength and the pack size, then the form on a line of its own ("Film-coated tablet, VNR 010168"; the number only when another package has the same name, strength, pack size and form, or when the form is not known), then the group of medicines in the muted colour. Below 1200 px each row stacks. During a search on a phone the group, its link and the dates are left out; the form stays.
- **Splitting a tablet:** a sentence under the label "Splitting", never a sign or a colour. On the medicine page it stands open under the card, after the other packages, with its source under it; on the substance page one line for the strength, or one in each row when the packages differ, and the source once under the list.
- **Medicine page:** the card with the dates is a sheet, and from 1100 px the table of packages is a second one; everything else is on the paper, told apart by space, headings and thin rules. Over the card the name, then strength, pack and package number on one line with thin rules between them, then the form, and "Veterinary medicines" for an animal medicine; Follow is a link at the right. The card has the status, the day the notice was updated, and one large date: the company's estimated end, the reported start of an upcoming shortage, the date of leaving the market where that stands in place of the estimate, or the last listing. The words under it say what the date is; when it is not the estimate, the estimate is named there with its own date. Beside the card (under it below 1100 px) "At the pharmacy" with the main action and one sentence on the other packages with a link to their list; then splitting in a row under both. When the card has no bars it is short, so the other packages stand in that row too: neither column leaves a large empty space. Then the list of packages at full width, and closed rows for prices, details, history, and the calendar and links.
- **The line of dates (medicine page, from 720 px):** the reported start, today and the estimated end, in the order of time. Solid is reported time that has passed; dashed is what the data does not confirm, so the line of an upcoming shortage is all dashed. A start or an end that is today is one point with both names. The middle point stands where it falls in time, but never so near an end that the words touch.
- **How the estimate has moved (medicine page):** in the card, under a heading that counts the moves ("at least" when the package was on the list before we could see it, or after a stretch without captures; the first estimate is then "First recorded"). From 720 px one bar for each estimate, from the reported start to the date the company gave, on one scale; the present one is red (amber for an upcoming shortage). A thin, light line goes down through all the bars where the first estimate ended, and the key names it. Only the latest estimate is bold: the earlier ones are small, plain and `--muted`, never faded below the contrast rule. On a phone the same dates as a list, the latest first and the reported start last. Each estimate says when it was first seen. No bars for one estimate.
- **Medicine index (A to Ö):** the Finnish page `laakkeet.html`: the title, one line of what the pages are, the letters as links, then one group for each letter with plain links to the names (two columns from 600 px, one on a phone). No status words, counts, dates or boxes; the page is the same every day.
- **Research:** a menu of questions beside one open answer (from 900 px; below that the answer is under the menu). Each menu entry is a button with the question, one number and a few words. An answer is one sentence, a note of what is counted, a list of rows (five, the rest behind "Show all") and a closed "How is this counted?". No list row is under 16 px.
- **Medicine map:** one canvas picture with the words around it. Red and filled is on the list, amber and outlined starts later, and the two paper tones only tell neighbouring groups apart: a square that is not on the list never has a colour of its own meaning. Group names are 16 px on free cells and never cover a square; a name that does not fit is left out and stands in the table. Everything the picture shows is also text on the page: the count, the table of groups and the packs of a chosen substance. Play stops at the last day and does not start by itself.
- **Stress test:** the picture of the medicine map with one square for each medicine. The three paper tones tell on how many companies it rests, and the palest is one. Red and filled has lost its last pack with the companies taken away; red and outlined has no pack left even today, so a loss is never mixed with what is already so. A thin outline with a dot is not known: it is never red and never one of the three tones. What a square tells to a pointer is also in words, in the list of medicines that the search gives. Every number on the picture is also in the text and the tables. The open page is the title, two short notes, the picture with its controls and legend, the companies and the medicines lost, five rows of each; everything else is in closed folds under them: the way to count, the chart, the medicine groups and how it is counted. A new explanation goes into a fold, and the safety note stays open above the picture. The words stay with "no pack left": never "unavailable", never a guess of how likely a company is to stop. The list of companies keeps its order while companies are ticked, so that no row moves under a finger. Play goes through the worst cases, stops at the last one and does not start by itself.
- **Substance page:** the name is the heading, and one sentence under it says how many of the packages are on the list. Then one block for each form, with one line for each strength: the strength, one small square for each package, the count and an arrow. Red is on the list, an outline starts later, and the paper tone is not on the list; it is never green. When the packages are of several medicines, each one has its name above its forms. A line opens to its packages, those on the list first: name, pack size, estimated end, and a thin line with the days on the list. Under the count stands the note that nothing here is pharmacy stock. The key to the squares and the note that packages are not always interchangeable, even with the same strength and form, stand open under the blocks. A panel comes before the blocks only when all packages have a date of leaving the market.
  In an open line the packages stand under "Package and its estimated end". The estimate before the present one is crossed out in front of it; "moved 3 times" opens the older ones. Each row has a Follow button at its right end, with the form under the word in the same button. Rows with the same name and pack size also have the package number.
- **My medicines:** the medicine boxes of the home page, and one box for each followed package, two in a row on a phone, three from 600 px and four from 900 px. A box has the name, strength, form and pack size on the panel colour, with the package number when another package has the same four, and one date on a band under them: red is the estimated end of a shortage, amber the reported start of one to come, black the date of leaving the market. A package that is not on the list has no colour on its band. A box with a change says "New" and comes first, and a date that moved is crossed out above the new one. The heading counts the changed packages. A tap opens what changed in words, under the row of the box; the boxes themselves have no sentences. Without a box the page has one button, "Add a medicine", and one line about where the list is kept.
- **Daily briefing:** one day at a time. Two arrow buttons go a day back or on, with the date between them. The change of the day is the heading ("10 more packages on the shortage list"), with the total in one sentence under it. A panel follows only on a day when a group was left without an interchangeable package in the data. Then three open lists, always in the same order: new, moved, left. Each has its number at the right end of the heading and three rows, the rest behind "Show all"; one with nothing in it is a plain line with 0. A row has the product, its pack size and company, and one date. The newest day has two blocks more, before the lists. A panel shows what happened to the shortages that were estimated to end on the last day of the month: one small square for each package, coloured by the answer, and under them one line for each answer with its number, which opens its packages. The squares are never green. Then come the packages that leave the market in the next two weeks: open rows for the last ones of an active ingredient, the others behind "Show all", those that have just left in a closed line. The safety note stands open under the lists, and an explanation goes into the last fold. From 900 px the lists are in two columns.
- **Charts over time (Trends):** a period without data is hatched (`#7d735f` lines, at least 3:1 on the panel), never a plain tint; its length is written inside it when it fits and in the note under the chart, and the time axis has a break mark at each side of it. Every data point keeps its mark and its title, and all marks have one size. A day is at least 9 px wide, so that daily points do not pile up: a history that does not fit scrolls sideways in its own box and opens at the latest day, with about the last month in view on a phone. The value axis stays in place beside it, every Monday has a tick with its date where there is room, and a note under the chart says that it scrolls. One sentence above the plot compares the latest count with the one about three months earlier, because the first view on a phone does not show the longer change. The latest value is named ("Latest 769") and stands above the last points, not alone at the top. All chart text is 16 px.
- **Alternatives tables:** from 1100 px a real table on a sheet, with the column headings package, holder, state, list price and stock link, and one short line for each package: the pack size beside the name; this package stands above it on one line with its own price. Below 1100 px a list on the paper: a square and three short lines (the name with the price at its right end; the pack size and the holder; the state and the stock link), with this package as the first row. A holder that does not fit beside the pack size goes on a line of its own. A table shows at most 5 rows; the rest opens with "Show N other packages in this class".
- **Say a date once:** outside the card the medicine page does not repeat its dates.
- **EU critical medicines:** the counts of today are one sentence beside the title, each number leading to its explanation in one closed fold; the safety sentences stand open above it. Filters are native radio buttons in a 208 px column; on a phone one button opens them. One panel for each match type (accent line on top for the exact match), so a row never repeats its match. Inside a panel the packages are grouped by the substance of the EU list. A status label shows only on a row that is not ongoing. Every row has pack size and company; details open under the row. The ATC bar chart is full width below the list and starts closed on a phone: a filled bar is ongoing, an outlined bar starts later, and a table holds the same numbers.
- **Hyphens:** a hyphenated word in a row of the EU critical medicines page does not break at its hyphen.
- **Reading pages (Trends, For professionals, About):** `.pg`. Panels are warm sheets without borders; a section without a sheet starts with a 1 px rule. Long lists are tables with thin rules. A table that cannot fit a phone scrolls inside its own box, never the page.
- **For professionals:** the forms and the next pages are a 280 px column from 960 px and follow the numbers on a phone. Link boxes have a 1 px `--line` border and no icon except the chevron.
- **About:** one reading column of 36em with the contents beside it from 960 px; the three things to remember stand under the title; the limits are never folded.
- **Buttons:** rectangles, 6 px corners, at least 48 px high, no arrows or icons. Follow has two lines, the word and the form, also in a package row; a long form wraps inside the button. One primary action (filled accent); a second is outlined; the rest are text actions.
- **Links:** underlined text. An outside service is a text link with the external-link mark. A link or button to an outside service tells screen readers that it opens a new tab.
- **Lists:** more than 5 similar items go in a table or in rows with thin rules, never in a card grid.
- **Forms:** a visible label above each field, rectangular fields, native select, checkbox and radio. No chips.
- **Lines that mean something** (the timeline) are named in words.
- **Header:** brand and language, and the menu as a row of text tabs without icons; the current page has a line on the header's rule. The header stays at the top of the screen, and nothing is fixed to the bottom: a phone browser has its own bar there. Below 1200 px the tabs are a second row that scrolls sideways out to the screen edges when it does not fit, with the tab of the current page in view; from 1200 px they stand beside the brand.
- **Check:** every page change has screenshots at 360 and 1280 px, in Finnish and English.

## Words

- **Write a shared text once per page.** An explanation or safety sentence that many cards or rows would share goes in one note above the list (`.list-note`), with a link to the About page. A row holds only what differs: name, strength, pack size, status label, dates, alternatives line.
- Plain words and full sentences. No line that states the obvious.
- Keep every safety statement. "No reported shortage" never means "available". The same active ingredient never means "interchangeable". "Other pack size" never means "not substitutable". A pack-size class is not the same number of units. Date every fact. Point to the pharmacist.
