# Saved releases of Kela's Pharmaceutical Database (Kanta)

## Source, licence and credit

Source: the Pharmaceutical Database (Lääketietokanta) of the Social Insurance Institution of Finland, **Kela**, distributed as open data by Kanta Services, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([service description](https://www.kanta.fi/documents/d/guest/ltk-palvelukuvaus-avoin-data-eng), [interface description](https://www.kanta.fi/documents/d/guest/laaketietokanta-rajapintakuvaus)).

Credit to use: *Source: Pharmaceutical Database, Kela (Kanta Services), CC BY 4.0.*

- The files in `releases/` are Kela's originals, unchanged.
- The files in `extract/` are **changed data**: Shortage Radar selected packages and columns and converted XML to CSV. Credit them as *Source: Pharmaceutical Database, Kela (Kanta Services), CC BY 4.0; selected and converted by Shortage Radar.*

Kela does not endorse this project. Nothing on the site uses these files yet.

## Files

`scripts/kanta.py` writes them, in the `kanta` job of the archive workflow.

`manifest.json`, one entry for each saved version: `version`, `valid_from` and `valid_to` (both from the file), `downloaded_at` (UTC), `source_url`, `size_bytes`, `sha256`, `sha512` (equal to the value Kanta publishes), `file`, `extract` and `packages` (rows in the extract).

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
