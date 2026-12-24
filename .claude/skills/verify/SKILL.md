---
name: verify
description: Check a Shortage Radar change before its pull request is marked ready or merged. Use for every change to site/, scripts/ or data/, and always when a change links a medicine, a strength or a search word to a use or an illness.
---

# Verify a change

Input: a branch or a pull request number. Without one, check the current branch against `origin/main`.

Report what was checked, not what was meant. A check that was not run is "unverified", never "pass".

## 1. Build and tests

1. `python scripts/fetch_register.py`, then `python scripts/build.py`. If the download is blocked, say so: the tests that read `site/` output then skip, and what they cover is unverified.
2. `python -m pytest -q` and `node --test tests/*.cjs`. Record the passed, failed and skipped counts. Use the Python version of `.github/workflows/test.yml`: on 3.13 two tests of `tests/test_history_cards.py` fail that pass on 3.12.
3. For a bug fix: name the test that fails on `origin/main` and passes on the branch.

## 2. Medicine and use

Do this when the change links a medicine to a use, an illness or an everyday word, for example in `data/word-groups.json`.

1. List every ATC code, trade name and strength that the change adds or moves. An ATC code can hold products with different uses, so go down to the product and the strength.
2. Compare each with the approved use in its official product summary (section 4.1), at Fimea or EMA. Note the link.
3. A search result extract, another country's text or general knowledge is not an opened source. Mark that item unverified and say what it rests on.
4. Look for medicines that are missing from the group, not only for wrong ones.

## 3. Opposite and double meanings

1. List the words that name opposite conditions, for example an underactive and an overactive thyroid, or high and low blood sugar. Two opposite words must not give the same list of medicines.
2. Look for a word that means something else in the other language. Finnish "angiina" is tonsillitis; English "angina" is heart pain.
3. Run each changed word through the search itself (`site/words.js`), not only through the data file.

## 4. Independent review

Give a fresh subagent the diff and the rules in `AGENTS.md`. Do not give it your reasoning, your results or a list of suspected faults. "No findings" is a valid answer. Check each finding yourself before you act on it.

## 5. Pages

For a change that can be seen: screenshots at 360 and 1280 px in Finnish and English (`docs/DESIGN.md`), and at 320 px, which CI does not open. Look at each one.

## 6. Result

One table: item, result (pass, fail or unverified), and the evidence (a link, a test name or a count). Put the failures first.

- Fix a failure, then repeat the checks that the fix affects.
- Do not mark the pull request ready or merge it while an item of part 2 or 3 fails or is unverified. List those items and ask the owner.
- If the owner accepts an unverified item, the pull request says under "Limits" what was not checked.
