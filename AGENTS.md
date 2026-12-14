# Agent notes

Shortage Radar is a static site and archive of reported medicine shortages in Finland, built by Python scripts from Fimea's open data.

## Safety wording

- "No reported shortage" never means "available".
- The same active ingredient never means "interchangeable".
- "Other pack size" never means "not substitutable".
- The site never shows pharmacy stock.

## Data rules

- Unknown or disputed register data is shown as unknown, never guessed.
- Reuse the existing identity functions; do not write a second rule (for example `is_available_alternative` in `scripts/triage.py`, `scripts/pack_size.py`, `scripts/periods.py`).

## Tests and checks

- Python: `python -m pytest -q`. Node: `node --test tests/*.cjs`.
- Build first: `python scripts/fetch_register.py`, then `python scripts/build.py`. Tests that read `site/` output skip without a build.
- CSS, font size or check-threshold changes: run both locally before the first push.
- Never weaken a check, threshold or allow-list to make CI pass.

## Design and data rules

- Page design and wording: `docs/DESIGN.md`. Data, build and matching: `docs/internals.md`.

## Pull requests and commits

- Titles, bodies, commits and code comments describe only the change and its reasons.
- No personal names, opinions or process notes.
- No attribution lines (no Co-Authored-By, no "Generated with").
