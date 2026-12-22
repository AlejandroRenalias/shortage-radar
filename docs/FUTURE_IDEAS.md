# Future ideas and research backlog

Last updated: 2026-12-05

This is a living record of ideas for Shortage Radar, not the active development plan or a promise to deliver features. Its purpose is to keep good ideas from being forgotten while we work on the Finnish service.

**Current decision: Finland first.** Finish and validate the Finnish data foundation, medicine pages, shortage analytics and research tools before starting international development. Do not let speculative integrations delay the existing roadmap.

## How to use this file

- Add ideas here even when they are not ready to implement.
- Record why an idea matters, what it depends on and what would make it worth pursuing.
- Statuses: **Investigate**, **Waiting for data/permission**, **Deferred**, **Not planned**.
- When an idea is approved for implementation, move it into the active plan or a GitHub issue and link it here. Mark completed ideas rather than losing their history.
- Dates and priorities are review targets, not commitments. Reassess after the Finnish milestones and when data providers reply.

## 1. Finnish data and availability

### FI-01 — Historical and daily pharmacy availability
**Status:** Waiting for data/permission. **Potential value:** Very high.

Ask the Association of Finnish Pharmacies (Suomen Apteekkariliitto) about permitted access to historical and future aggregate data from [Apteekki.fi Lääkehaku](https://www.apteekki.fi/laakehaku).

- Pilot: 30–50 shortage cases and their alternatives, with daily counts of reporting pharmacies, in stock, out of stock and unknown, if available.
- Study availability before, during and after a reported shortage, including recovery and spillover to alternatives.
- Ask for the number of pharmacies with at least one interchangeable package in stock, separately for equivalent package sizes and all eligible sizes. This cannot be calculated from package-level totals alone.
- Explore regional availability, cumulative availability loss (percentage-point-days) and changes in coverage only if the underlying data support them.
- Explore low-stock patterns for medicines without a Fimea notice; distinguish exploratory signals from confirmed shortages.
- No pharmacy names, exact inventory, patient data or unauthorized collection. Establish permission, licence, reporting coverage, update delay and missingness before implementation. Continue linking to Lääkehaku regardless of whether access is granted.

### FI-02 — Fimea uncertain availability (epävarma saatavuus)
**Status:** Waiting for data/permission.

Investigate whether Fimea can provide a machine-readable feed of suspected shortages shown in [Fimea Lääkehaku](https://fimea.fi/laakehaut_ja_luettelot/laakehaku) but not included in its open shortage file. Keep suspected and company-reported shortages separate. Do not scrape or present suspected cases as confirmed.

### FI-03 — Kela quarterly price notifications (hintailmoitusluettelot)
**Status:** Investigated: postponed (December 2026).

The investigation found that the asterisk marker corresponds to the Kanta field Laakevaihto=1, so it repeats information already imported from Kanta. Seven quarterly files are saved for later research. Revisit only if a new, non-duplicate use appears.

The December 2026 research report identified a possible package-level signal related to price corridors and manufacturer-reported general availability. Check the original Kela/Hila documentation and sample historical Excel files before adopting it.

- Verify the exact meaning of the asterisk/marker, its eligibility conditions, licence, update cadence and historical coverage.
- Join by VNR and compare against Kanta prices, reference prices and existing substitution data to establish whether it adds anything new.
- Absence of the marker is not evidence of unavailability; price and eligibility rules can also explain it. A quarterly declaration is not current pharmacy stock.
- Only integrate if it adds reliable, non-duplicative information.

### FI-04 — Medicine usage and demand context
**Status:** Deferred until the core analytics are stable.

- [Kela weekly reimbursed medicine purchases](https://github.com/kelaresearchandanalytics/korona_atc_data): explore substance-level buyers and purchases over time, including regional context where supported.
- [Fimea medicine consumption statistics](https://fimea.fi/en/databases_and_registeries/consumption): investigate annual sales/DDD data and machine-readable access.
- Test whether usage context helps distinguish widely used medicines from less frequently used ones, or helps explain demand changes and substitution spillover.
- Consider usage-weighted availability loss only after validating both datasets. Reimbursed purchases are not total consumption, and ATC-level demand cannot be assigned directly to individual packages or interpreted as patients without treatment.

### FI-05 — Historical backfill
**Status:** Investigate when a credible source is found.

Look for additional dated Fimea shortage captures or authorized historical datasets. The existing archive already uses earlier Internet Archive captures. Preserve original dates, provenance and gaps; never fabricate daily observations or use a current register as proof of past market conditions. Prefer a genuine historical source over more speculative prediction work.

## 2. Advanced Finnish analytics

These extend the active analytics roadmap rather than replace it. Some basic versions are already planned.

| Idea | Prerequisite / decision gate |
| --- | --- |
| Recurring shortages and seasonality by package, substance and group | Stable notice identity and sufficient history; review recurrence no earlier than April 2027, rankings no earlier than late 2027, and seasonality with at least two years of suitable data. |
| Market fragility and concentration | Track equivalent-size alternatives, distinct marketing-authorisation holders, market exits and groups with few remaining alternatives. Holders are not necessarily manufacturers or independent supply chains. Basic version done: the stress test (`stress.html`) counts the companies that market each medicine today and the worst losses. How the numbers change over time is not done; the register of each day is kept for it from 22 Dec 2026 (`data/register-history/`). |
| Changes to estimated shortage end dates | Reliable notice identity; measure extensions and shortening, not accuracy of actual recovery unless independently observed. |
| Advance notification lead times | Fimea must clarify the meaning of the notification date and notice revisions before publication. |
| Critical medicines and mandatory stockpiling | Extend existing EU critical-medicine tags and use Fimea register fields; stockpiling obligations do not establish stock quantities or resilience. |
| Biological medicines and biosimilar groups | Explore separately from pharmacy substitution, with professional review. |
| Early warning / forecasting | Sufficient historical data, defined outcomes, out-of-sample validation and useful baseline comparisons. No predictive claims until supported. |

## 3. Research and usability

**Status:** Deferred / extend existing Finnish roadmap.

- Improve reproducible CSV/JSON downloads, data dictionary, source provenance, dated methodology and shareable filtered views.
- Explore research views for substance groups, market changes and historical shortage episodes, based on demonstrated user needs.
- Seek feedback from pharmacists, researchers and a small set of real users; prioritize clarity and patient safety over additional dashboards.
- Keep Farmasto and Apteekki.fi as complementary linked services rather than duplicating their medicine-information features. Revisit integration only if a new authorized source adds unique value.
- **Alerts for followed medicines:** optional notification (for example email) when a followed package gets a shortage notice or a changed end date. Privacy-first, with no account if possible. Investigate delivery method and data minimisation.

## Discoverability

**Status:** Partly done.

Medicine pages have titles and descriptions, a sitemap and structured data. The A to Ö index also has structured data.

- Google Search Console remains open for the site owner to set up.
- Keep reviewing the Finnish page text for plain language.

No paid ads.

## 4. Nordic expansion — proposed Phase 5

**Status:** Deferred. No international development is currently approved.

Long-term goal: extend the Finnish model into a Nordic shortage monitoring and research service, with country-specific pages and a shared cross-border research view.

### Sweden first
- Investigate the Swedish Medicines Agency (Läkemedelsverket) shortage registry, including current and historical records, estimated/actual end dates, reasons and discontinuations where provided.
- The research report identifies daily downloadable data and historical records; verify schema, licence, history and access terms. Access from outside Sweden may require a request to the agency; do not assume immediate access.
- Design country-specific ingestion and identifiers. Validate cross-country matches by substance, strength, dosage form and other relevant attributes; do not assume Finnish VNRs or substitution rules apply in Sweden.
- Once Finland is stable and Swedish data access is confirmed, start with a small data-quality pilot before building public pages.

### Other Nordic countries
- Evaluate Norway, Denmark and Iceland individually after Sweden. Verify public data availability, reuse rights, update frequency and historical depth. The December report did not establish suitable open feeds for these countries; that is not proof none exist.
- Expand only when the data are reliable and the maintenance burden is justified.

### Cross-border research ideas
- Simultaneous shortages and overlapping affected substances.
- Country-specific versus cross-border shortage patterns.
- Whether reported shortages in one country tend to precede reports in another (not evidence of causation or a validated forecast).
- Duration, recurrence, extensions and market withdrawals across countries, where definitions are comparable.
- Nordic overview with country filters, source dates, coverage and methodology.

Never compare raw national shortage counts as if reporting rules, package markets and denominators were identical. Keep national data separate from normalized research matches. Foreign shortage reports do not establish Finnish availability or substitution eligibility.

## 5. Wider European sources

**Status:** Deferred until there is a specific cross-border research question.

| Source | Possible use | Conditions |
| --- | --- | --- |
| MobiDoctor European Medicine Shortage Tracker | Explore harmonized multi-country CSV/JSON and European context | Verify actual downloads, licence, upstream permissions, provenance, coverage, deduplication and maintenance. Treat as a secondary source; do not assume it includes Finland. |
| EMA shortages catalogue | Authoritative EU-level alerts and context | Verify machine-readable access and reuse terms; limited coverage, not a replacement for Fimea. |
| [EU Union list of critical medicines](https://www.ema.europa.eu/en/human-regulatory-overview/post-authorisation/medicine-shortages-and-availability-issues/union-list-critical-medicines) | Maintain critical-medicine context | Already implemented; update the existing reference list rather than create a duplicate integration. |
| Other national EU registries | Future comparisons if justified | Prefer official sources and validate comparability. |
| UK Serious Shortage Protocols | Background research only | UK substitution protocols do not apply to Finland; no pipeline integration planned. |

The December 2026 deep-research findings are leads, not verified integration contracts. No new Finnish primary dataset was established as an immediate must-have.

## 6. Not planned / guardrails

- No arbitrary shortage severity scores, unsupported patient-impact counts or premature prediction rankings.
- No scraping of pharmacy or restricted services without permission; no patient-level data collection.
- No duplicating Farmasto or importing data simply because it exists.
- No interpreting a missing shortage notice as availability, or removal from the Fimea file as actual recovery.
- No treating a shared active ingredient or ATC code as proof of interchangeability.
- No international rollout until the Finnish service is stable and there is a clear reason to expand.

## 7. When to revisit

FI-03 was investigated and postponed in December 2026; revisit it only if a new, non-duplicate use appears. When Fimea or Apteekkariliitto replies: reassess FI-01, FI-02 and relevant analytics. After the Finnish foundation, medicine pages, analytics and research milestones are stable: review Nordic Phase 5. Revisit long-term statistical ideas only when data quality and history meet their prerequisites.

Source context: 4 December 2026 Shortage Radar technical audit, subsequent data-source deep research and project discussions. This file records ideas and constraints, not independently verified source claims. See [README](../README.md) and [technical internals](internals.md) for the existing system.

## 8. Charting and research views

**Status:** Investigate. This fits the ongoing site redesign.

Improve the readability of the Trends chart and the research charts, especially on phones:
- Axis labels, line weight and point markers.
- Legend and gap shading.
- Clearer annotations for capture gaps.
- One consistent chart style that matches [DESIGN.md](DESIGN.md).

## 9. Individual medicines

**Status:** Investigate / extend existing medicine pages.

Make individual medicine pages more useful to patients by bringing together basic medicine information, prices, comparisons and the existing shortage data.

- **Medicine information:** active ingredient, strength, dosage form, package size and marketing-authorisation holder. Explain what the medicine is used for only when supported by official product information; link to the patient leaflet.
- **Prices:** show the package price and its source date where reliable price data are available. Explore price per tablet, capsule or other comparable unit. Published prices are not necessarily the patient's final cost.
- **Comparison:** compare different strengths and package sizes of the same medicine, and show officially interchangeable packages separately. Include package price, size, strength and reported shortage status in a simple comparison table.
- **Shortage history:** bring together existing notices, estimated end dates and previous shortage episodes on the medicine page, with clear source dates.
- **Useful links:** provide direct links to relevant official medicine information and Apteekki.fi Lääkehaku for pharmacy availability.

Start with information already present in Fimea and Kela/Kanta data; investigate additional authorized sources only if needed.
