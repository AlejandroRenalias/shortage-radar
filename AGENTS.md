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
- Checks for kinds of faults (`checks/`): `python checks/lint.py` takes seconds. The others, and what to do when one fails: `docs/guardrails.md`.
- Never add an entry to `checks/known-faults.json` for a fault of your own change: fix the fault.

## Sessions and skills

- Start of a session: list the latest pull requests before planning, and read the text of those that touch the task: `gh api 'repos/{owner}/{repo}/pulls?state=all&sort=updated&direction=desc&per_page=10' --jq '.[] | [.number, .state, .title] | @tsv'`.
- Commit and push each finished step to the branch, so that a new session can continue from it.
- Before a pull request that changes `site/`, `scripts/` or `data/` is marked ready or merged: `/verify`. If it links a medicine or a search word to a use or an illness, also `/verify-medicine`.
- The independent review in `/verify` is by Codex when the owner's computer can be reached, else by a Claude subagent: `.claude/skills/verify/independent-review.md`. The report says which.
- Review blockers on a pull request: `/fix-blockers`.

## Design and data rules

- Page design and wording: `docs/DESIGN.md`. Data, build and matching: `docs/internals.md`. General checks: `docs/guardrails.md`.

## Pull requests and commits

- Titles, bodies, commits and code comments describe only the change and its reasons.
- No personal names, opinions or process notes.
- No attribution lines (no Co-Authored-By, no "Generated with").
