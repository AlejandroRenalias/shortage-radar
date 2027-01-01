#!/usr/bin/env bash
# Run by .github/workflows/archive.yml in the folder of the checkout. LEDGER_DAY is the day of the run.
# A month file that is not complete, or that is not the committed one with at most the rows of this day added, is never committed: the committed
# version is restored, a new file is removed. A committed file that is gone is restored too. Temporary files are never staged.
rm -f data/ledger/.tmp-*
git ls-files 'data/ledger/????-??.jsonl' | while read -r f; do [ -e "$f" ] || git checkout -- "$f"; done
for f in data/ledger/????-??.jsonl; do
  [ -e "$f" ] || continue
  if ! python scripts/ledger.py --check "$f"; then
    echo "::error::$f is not a complete ledger month that only grew and is not committed"
    if git ls-files --error-unmatch "$f" >/dev/null 2>&1; then git checkout -- "$f"; else rm -f "$f"; fi
  fi
done
