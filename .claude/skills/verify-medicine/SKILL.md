---
name: verify-medicine
description: Check the medical facts of a Shortage Radar change against official sources. Use when a change links a medicine, a strength or a search word to a use or an illness, for example in data/word-groups.json.
---

1. List every ATC code, trade name and strength that the change adds or moves. One code can hold products with different uses, so go down to the product and the strength.
2. Compare each with the approved use in its official product summary (section 4.1) at Fimea or EMA, and note the link. A search result extract, another country's text or general knowledge is not an opened source: that item is unverified.
3. Look for medicines that are missing from the group, not only for wrong ones.
4. Type the changed words into the search of the built page (see the `verify` skill):
   - Two opposite conditions, for example an underactive and an overactive thyroid, must not give the same medicines.
   - A word can mean something else in the other language: Finnish "angiina" is tonsillitis, English "angina" is heart pain.
5. Have the change reviewed by a fresh subagent and list every one of its findings, as in steps 6 and 7 of `.claude/skills/verify/SKILL.md`. When both skills run, one list is enough, and one subagent when Codex did not review.
6. Report the medicines in one table: item, result (pass, fail or unverified) and evidence. Failures first.

Do not mark the pull request ready or merge it while an item fails or is unverified, or a finding is open: list them and ask the owner. If the owner accepts an unverified item, the pull request says under "Limits" what was not checked.
