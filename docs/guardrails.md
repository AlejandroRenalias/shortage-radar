# Guardrails

Checks in CI that stop kinds of faults, not single bugs. They come from the faults that reached `main` before: `checks/replay/faults.json` has all 121 of them. A test for one bug still belongs in `tests/`.

## What runs

| Job | Command | Stops |
|---|---|---|
| `lint` | `python checks/lint.py` | A name or type that does not exist, a loose brace in the style sheet, a faulty workflow, a test that measures time, a rule that is written in Python and in JavaScript and gives two answers |
| `days` | `python checks/clock.py later python -m pytest -q --shuffle=later` | A test that passes only today, or only in one order |
| `test` | `python -m pytest -q` | A test that needs the network, a git identity, a build or a setting of the machine (`tests/conftest.py`) |
| `data` | `python checks/altered.py` | Files of the site that disagree about a package, a day or a count, with data that is in another order, hard to read or incomplete |
| `daily` | `python checks/daily.py` | A daily job or a deploy that fails, loses data or accepts bad data, on later days and with sources that do not answer |
| `visitor` | `python checks/loading.py` | A page that says something false, or nothing, when a file is missing, late, broken or from another build, and text that is lost because it was typed too early |
| `visitor` | `python checks/rendered.py` | Text that is cut off, covered or broken, a page wider than the window, a control that cannot be seen or reached, a missing safety sentence, a Finnish word on an English page that is not marked |
| `visitor` | `python checks/searching.py` | A package that is on the list and that a search does not find, an answer about an old strength that hides a listed package, a number that is read as another one |
| `visitor` | `python checks/agreeing.py` | Two pages that give another status, date or number for the same package, and two packages that nobody can tell apart |

The job `all-checks` (`checks/gate.py`) is green only when every other job of the pull request passed. It is the one check that the protection of `main` needs. A new job must be added to its `needs`.

To run them:

```
npm ci --prefix checks
python -m pip install -r checks/requirements.txt
python -m playwright install chromium
python scripts/fetch_register.py
```

- Each command takes `--help`. In `lint.py`, `altered.py`, `loading.py`, `rendered.py` and `daily.py`, `--only` runs a part of the check, for example `python checks/rendered.py --only index.html`. `searching.py` and `agreeing.py` always run whole.
- `lint` takes seconds. The others take one to five minutes each.
- The tools have fixed versions in `checks/`, not in the top folder: the host of the site could install them there and change the live build.

## Known faults

`checks/known-faults.json` has the faults that were there when a check was added. The list only gets shorter.

- **A new fault fails.** Fix it. Do not add it to the list.
- **A fixed fault fails too, until it leaves the list:** run the command with `--forget-fixed` and commit the shorter list.
- **New entries** (`--add-known`) are only for a new check or a new version of a tool, in a change that touches the checks alone. `python checks/known.py --base COMMIT` refuses any other.

The data changes every night. So the checks that read the built site also run on the code of the base branch with the same data, and only what the change adds is a failure. In CI that is `--base ../base`.

## When a check fails

1. Read the line that starts with `NEW`. It has the page or file, the rule and an example.
2. Run that check on your computer, with `--only` where it has it.
3. A `types` finding in good code mostly means that TypeScript guesses the form of a list wrong. Say the form in one line above it, for a list of an id, a pattern and some words:
   `/** @type {[string, RegExp, string[]][]} */`. One such line often clears several findings.
4. Fix the site, the script or the test. If the rule is wrong, change the rule and its test, and say why in the pull request. Never widen a limit to get a green run (`AGENTS.md`).

## Adding or changing a check

- A rule says what must be true for every page or file. It names no class, no text and no medicine of today, so it also covers a page that does not exist yet.
- Each rule has a small broken example that it must find, in `tests/test_checks_*.py`. Without one, nobody notices when the rule stops working.
- A check that cannot read the site must stop with an error, not pass. Where the build itself leaves a file out when its source has a fault (`words.json`), the check passes with a warning, so that such a day does not stop every pull request.
- New pages, data files, orders of the list and texts for a search are found by the checks themselves. A new data file fails `data` until a rule reads it or `UNCHECKED` in `checks/built_rules.py` says why none does.

## How well they work

`python checks/replay/replay.py` puts each past fault back into a copy of the code, one at a time, and shows which check finds it. The test that was written for that fault does not count.

Of the 121 faults, 103 can be decided by a machine. Each other one needs a person: a medical fact, the meaning of a sentence, a real phone.

The checks were built from 75 of the 103. The other 28 were kept aside and put back only once, when the checks were finished:

| Faults | Caught |
|---|---|
| The checks were built from them | 73 of 75 |
| Kept aside | 7 of 28 |

So the checks stop most faults of a kind that was there before, and far fewer of a new kind.

After that measurement they were extended with what the missed ones showed. Now they catch 96 of the 103. This figure is no forecast, because the checks have seen all of these faults:

| Kind of fault | Reached `main` | A machine can decide | Caught |
|---|---|---|---|
| Counts, dates and matching | 22 | 22 | 20 |
| Layout and keyboard | 22 | 21 | 21 |
| Files that do not load | 17 | 17 | 15 |
| Daily job, build and hosts | 17 | 17 | 17 |
| Wording | 12 | 2 | 2 |
| Search | 9 | 9 | 9 |
| Tests | 9 | 9 | 6 |
| Medical facts | 7 | 0 | 0 |
| Language | 6 | 6 | 6 |
| **All** | **121** | **103** | **96** |

The reason for each of the other seven is in `checks/replay/undo.json` (`missed`).

## What they do not stop

- **Facts:** whether a medicine belongs to an illness, or a Finnish word is right. That needs a person: `verify-medicine`.
- **A sentence that is grammatical and wrong.** The checks know a few claims of `AGENTS.md`, not the meaning of a text.
- **Real phones.** The checks use Chromium only.
- **A merge.** A red pull request can still be merged unless GitHub is set to refuse it.
