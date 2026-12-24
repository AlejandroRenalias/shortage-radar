---
name: fix-blockers
description: Fix review blockers on an existing pull request. Use when a reviewer or coordinator sends a list of blockers for a pull request.
---

# Fix review blockers

Input: the pull request number and the blocker list. If one is missing, ask for it.

## Start

1. Check out the branch of the pull request. If `main` moved, merge it into the branch.
2. Compare the blocker list with the commits already on the branch. An earlier session may have fixed some of them: continue with the first one that is open.

## For each blocker

1. Write a test that fails because of the blocker. If a test is not possible, say why.
2. Fix the code. Do not make the rule wider than the blocker asks.
3. Commit this fix alone and push it before the next one. The pushed commits are the record from which a new session continues; a note that is not committed is lost with the session.

## Before the report

1. Run the `verify` skill on the branch.
2. Check the test fixtures: they must not depend on line endings or on a local git identity.
3. For a changed text on the site, update Finnish and English.
4. Read the full diff as a strict reviewer: empty values, unknown values, dates at midnight and at the turn of the year.
5. Wait for CI to finish on the last commit.

## Report

- The pull request number, the commit, the test counts, the state of CI and one line for each blocker.
- Every review finding from the `verify` skill, with its count.
- What failed, was skipped or is unverified.

## Limits

- Do not merge unless the task says so.
- Do not weaken a check, a threshold or an allow-list to close a blocker.
