# Source audit and data dictionary

## Source choice and rights

The CIA's December 2, 2026 revision of 226068d includes annual files, per-file descriptions and ILMSdb.xlsm. We inspected the annual headers and descriptions, the companion workbook and the traditional select/ultimate workbook. The term experience uses 2011–12 through 2023–24. Earlier annual files pool renewable terms and cannot isolate T20. Multi-year segment, joint-first-to-die, joint-last-to-die and select extracts change or overlap the population. They are excluded. The workbook's alternate expected bases do not enter the model. [Official experience archive](https://www.cia-ica.ca/publications/226068de/) · [Study commentary](https://www.cia-ica.ca/news/insights-2023-24-canadian-individual-life-experience-study/)

The historical CIA2014 basis matches the study's expected-count definition. Its 20-year select period fits the contract. The rates reflect a historical intercompany population graduated to 2014. The CIA recommends reviewing applicability to a company. [Traditional workbook](https://www.cia-ica.ca/publications/rp222040t1e/) · [Table construction and limitations](https://www.cia-ica.ca/publications/rp222040e/)

The CIA publishes direct downloads and the companion workbook describes local actuarial use. The institute reserves copyright and its publication policy describes written permission for reproduction. The repository contains project code, analytical summaries and synthetic business results. Keep original workbooks, ZIP, unaggregated extracts and the analytical database local. Obtain permission from the CIA before redistributing its publications or rate tables. See [manifest](manifest.csv) for retrieval dates and SHA-256 digests. [CIA publication copyright policy](https://www.cia-ica.ca/app/themes/wicket/custom/dl_file.php?fid=14064&p=34935)

## From source to analytical cell

Each annual row is an aggregate policy cell. The key includes period, sex, smoking, preferred class, product group, base/rider indicator, participation, size band, issue age, policy year and attained age. Attained age equals issue age plus policy year minus one. There are no policy or contributor identifiers. Unknown smoking is a source class. The term analysis filters to known smoking classes, base coverage, product code 7, issue ages 20–65 and durations 1–20. It pools preference, size and participation after filtering. It uses no join between tabulations.

| Source field | Meaning and treatment |
|---|---|
| Year | Encoded annual start/end, e.g. 2324 is 2023–24. Stored year is the starting calendar year. |
| Sex / Smoke | 1 male, 2 female. Smoking 1 smoker, 2 non-smoker. Source code 3 unknown/aggregate excluded. |
| ExposCnt | Count exposure defined by the study. May be fractional. Compatible with annual q × count exposure. |
| DthCnt | Actual policy terminations in death. Source totals may be fractional. Preserve decimals. |
| ExpecCnt | Expected policy deaths on CIA2014, calculated by the publisher before pooling. |
| ExposAmt, ExposAmt2, DthAmt, ExpecAmt | Amount-based measures. Excluded from count analysis. |
| forSDcnt, forSDamt | Source variability fields. Published study-specific SD calculations are separate from this project's approximate Poisson intervals. |

The documented sentinel splits the first actual cell into a 0.5-valued record and a balancing record. Recombine once, then enforce the full source key. A negative balancing entry in isolation is an artifact. Genuine nonpositive exposures, negative deaths, missing/suppressed values and zero expected counts are counted and excluded from model offsets. No imputation of suppressed deaths. All annual physical-row and raw-measure totals are reconciled before scope filters. The output provides pre/post totals and invalid-cell amounts. Zero expected deaths with positive exposure cannot supply a log-expected offset.

Across 13 files there are 8,924,961 physical records, 8,924,948 recombined cells and 589,218 eligible contributing cells. Nine in-scope cells are excluded, accounting for two actual deaths. Zero eligible-scope cells contain missing or suppressed values in this release. Source contributions are not counts of unique lives or insurers. The population shifts over time. Data QA is available for each year in [source_qa.csv](../outputs/full/source_qa.csv).

## Database and exports

| Field or table | Definition |
|---|---|
| experience | Unique annual start year × sex × smoking × attained-age band × policy-duration band. Bands record lower bounds. Five-year age and duration intervals preserve support. |
| exposure, deaths, expected, cells | Summed count exposure, actual deaths, CIA2014 expected deaths, contributing valid source-cell count. |
| experience_by_class | SQL view grouping year, sex and smoking. A/E equals sum(deaths) / sum(expected). |
| raw_per_1000_exposed | 1,000 × observed deaths / count exposure. A historical descriptive measure. |
| ae_low, ae_high | Approximate equal-tailed 95% Poisson count interval divided by expected deaths, treating the denominator as fixed. Lower limit is zero with zero deaths. |
| risks, actions, snapshots | Local fictional registers, foreign-key linked actions and immutable point-in-time JSON snapshots. JSON field definitions and checks are in register.py. |
| approved_passages | Created on first approved optional draft. Links exact text, document, line, reviewer and approval time to a unique action. |

The excluded-cell audit may count a row under multiple reasons. Use `excluded_invalid` for the disjoint total. Compare `source_cells = outside_scope + excluded_invalid + eligible_cells`. Compare `included_*` with SQL sums. SQLite enforces unique analytical keys. Portfolio premium assignment uses a validated many-to-one join on identical issue characteristics. [Experience schema](../sql/experience.sql) · [Register schema](../sql/register.sql)

```sql
SELECT year, SUM(cells), SUM(exposure), SUM(deaths), SUM(expected),
       SUM(deaths)/SUM(expected) AS ae
FROM experience GROUP BY year ORDER BY year;
```

