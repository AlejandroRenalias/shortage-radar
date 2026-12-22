# Saved releases of Kela's Pharmaceutical Database (Kanta)

## Source, licence and credit

Source: the Pharmaceutical Database (Lääketietokanta) of the Social Insurance Institution of Finland, **Kela**, distributed as open data by Kanta Services, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([service description](https://www.kanta.fi/documents/d/guest/ltk-palvelukuvaus-avoin-data-eng), [interface description](https://www.kanta.fi/documents/d/guest/laaketietokanta-rajapintakuvaus)).

Credit to use: *Source: Pharmaceutical Database, Kela (Kanta Services), CC BY 4.0.*

- The files in `releases/` are Kela's originals, unchanged.
- The files in `extract/` are **changed data**: Shortage Radar selected packages and columns and converted XML to CSV. Credit them as *Source: Pharmaceutical Database, Kela (Kanta Services), CC BY 4.0; selected and converted by Shortage Radar.*

- The research page and `r/summary.json` use **changed data** too: Shortage Radar selects and compares fields to group packages into medicines.
- The pack-size fields of the site's JSON and CSV files and of the daily ledger are **changed data** too: Shortage Radar compares the substitution codes of packages that Fimea's data makes alternatives. Credit them in the same way: *Source: Pharmaceutical Database, Kela (Kanta Services), CC BY 4.0; selected, converted and joined by Shortage Radar.*

- The stress test and `stress.json` use **changed data** too: Shortage Radar joins the seller of each package with Fimea's register and shortage list, and counts the companies of each medicine.
- The list prices on the medicine page are **changed data** too: Shortage Radar selects the retail price with VAT of prescription packages (`Reseptistatus` 1: a prescription product, by Kela's description of the data content; 0 is a self-care product) and shows it with its price period. For tablets and capsules the page also divides the price by the count of the package (`Pakkaus/KokoTeksti`, `Kokokerroin`, `Koko` and `Yksikko`), only when the register's pack text gives the same total.

Kela does not endorse this project. The medicine page shows the pack-size classes, with this credit under "Read more", and the list prices, with the credit next to them.

## Use

`scripts/pack_size.py` reads the substitution group and the substitution code from the original of the release that covers the day, after a hash check, for `alternative_pack_size` and its three counts. Fields, values and checks: [`docs/internals.md`](../../docs/internals.md), "Pack-size classes of the alternatives".

`scripts/research.py` reads from the same checked original the active substances (numbers and Finnish names), strength, dosage form code, human or veterinary target and ATC code, for the research question about medicines with no other pack (`docs/internals.md`, "Research page"). The research page credits Kela. For the list prices of the medicine page, `VerollinenMyyntihinta` and `Reseptistatus` are read from the same checked original (`pack_size.prices`).

`scripts/stress.py` reads from the same checked original the company that markets each package in Finland (`Markkinoija`), whether it is a parallel import or a parallel distributed product (`RinnakkaistuontiJakeluvalmiste`) and its trade name (`Kauppanimi`), for the stress test (`kanta.sellers`; `docs/internals.md`, "Stress test"). The page credits Kela. Nothing else is taken from Kanta.

## Files

`scripts/kanta.py` writes them, in the `kanta` job of the archive workflow. When a download or a check fails (for example, Kanta is down), the job still passes, the saved releases stay in use and the `kanta` entry of the pipeline alert opens.

`manifest.json`, one entry for each saved version: `version`, `status`, `valid_from` and `valid_to` (both from the file), `downloaded_at` (UTC), `source_url`, `size_bytes`, `sha256`, `sha512` (equal to the value Kanta publishes), `file`, `extract` and `packages` (rows in the extract).

**Use only entries with `status` `ok`.** A file that matches the published hash and is under the size limit is always saved. If it then fails a content check, `status` is `validation_failed`, `reason` says why, `valid_from`, `valid_to`, `extract` and `packages` are `null`, and there is no CSV. Each run checks these saved files again, also after Kanta stops listing them. The alert stays open until they pass; after a fix in the script, the next run writes the extract.

**The newest version is not always the current one.** Kela publishes a release before its price period starts. Choose by `valid_from` and `valid_to`. A corrected release for a period gets a new version number.

`extract/<version>.csv`, one row for each package that has a VNR (`TunnuksenTyyppi` 1), sorted by VNR. Values are written as in the file. An empty field means that the file has no value.

| Column | Field in the file |
|---|---|
| `vnr` | `Yksilointitunnus`, six digits, keep the leading zeros |
| `substitution_group` | `Substituutioryhma` |
| `substitution_code` | `Substituutiokoodi` (substitution group and pack-size class). **Empty means no code**, which is not the same as a different pack-size class |
| `retail_price_incl_vat_cents` | `VerollinenMyyntihinta`, in cents. The file also has the value 0 |
| `reference_price_cents` | `Viitehinta`, in cents |
| `reimbursement_class` | `Korvausluokka` codes; several are joined with `;` |
| `leaving_market` | `Poistumassa`: 1 leaving, 0 not |
