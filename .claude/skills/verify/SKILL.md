---
name: verify
description: Check a change to Shortage Radar by building the site, using it like a visitor and trying to break it. Use before shipping any change to site/, scripts/ or data/, but not for docs alone.
---

1. Build from the data in the repository. It takes about a minute and downloads nothing: `python -c "import sys; sys.path.insert(0, 'scripts'); from pathlib import Path; import check_pages; check_pages.build(Path('.').resolve())"`
2. Serve it with `python -m http.server 8141 --bind 127.0.0.1 --directory site` and open the changed pages in Chromium with Playwright, in Finnish and English, at 320, 360 and 1280 px.
3. Use the change like a visitor, then try to break it: a misspelled, very long or empty text, HTML in a field, the same thing twice, Back and reload, a data file that does not load. Judge what the page shows, not what the function or the data file returns.
4. Run `python -m pytest -q` with the Python version of `.github/workflows/test.yml` (two tests of `tests/test_history_cards.py` fail on 3.13), and `node --test $(ls tests/*.cjs | grep -v exhaustive)`. Leave `tests/test_names_exhaustive.cjs` to CI: on a built site it takes about six minutes.
5. If the change links a medicine, a strength or a search word to a use or an illness, run the `verify-medicine` skill too.
6. Have the change reviewed independently. `independent-review.md`, beside this file, says by whom: Codex when the owner's computer can be reached, else one fresh Claude subagent, read only. Give a subagent only the diff and the rules in `AGENTS.md`, without your reasoning, your results or a list of suspected faults. It numbers its findings; "no findings" is a valid answer.
7. Check each finding yourself and list every one in your answer to the owner, not in the pull request text: its number, the finding in the reviewer's own words, "agree", "disagree" or "unverified", the proof (an official text, a failing test or what the page showed), and "fixed" or "open". Never leave one out or merge two, also when it is minor or older than the change. End with the count, for example "Codex found 11, listed 11".
8. Say what you ran and what it showed, failures first. What you did not run is unverified. If the site did not build or start, give the error.

Fix what fails and check it again before the pull request is marked ready or merged. Leave a finding open when you disagree with it, cannot check it or it is older than the change, and wait for the owner's decision before the pull request is marked ready or merged.
