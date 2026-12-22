# Daily register copy

What Fimea's basic register said on each of its run dates, from 22 Dec 2026, with three earlier days (4, 11 and 18 Dec). Fimea replaces the register file every night and keeps no public history of it. These files let a later question about the market be answered for a past day.

## Source, licence and credit

Source: the [basic register of medicinal products](https://fimea.fi/en/databases_and_registers/basic-register-xml) of the Finnish Medicines Agency Fimea, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The files are **changed data**: Shortage Radar selected records and fields. No value was changed. Credit: *Source: Finnish Medicines Agency Fimea, CC BY 4.0; selected by Shortage Radar.* Fimea does not endorse this project.

## Files

`scripts/register_history.py` writes one file for each run date of the register (`Ajopvm`, not the day of the check):

- `YYYY-MM-DD.xml.xz` is a whole copy: a register file with fewer fields, one record on each line.
- `YYYY-MM-DD.jsonl` holds the changes since the earlier day that its first line names. It needs the files before it, back to a whole copy.

A day has one file, and it is not changed after it is written. Each copy holds the SHA-256 of its lines and that of Fimea's file it was made from.

To get the copy of a day as a register file: `python scripts/register_history.py --rebuild 2026-12-11 register.xml`.

## Limits

- A run date without a file was not recorded. It is unknown; nothing is filled in. The days 4, 11 and 18 Dec 2026 come from the weekly whole registers of `data/register`; the days between them were not kept.
- A package without a VNR and an old VNR is not in the copy when the register says that it is not on the market. The contact persons in the shortage data of the register are not in it either.
- "On the market" in the register is not stock in a pharmacy, and the absence of a shortage flag does not mean that a package is available.

Fields, checks and recovery: [`docs/internals.md`](../../docs/internals.md), "Daily register copy".
