# Model and assumption guide

## Historical model contract

The statistical target is the count of policies terminating in death in an annual grouped cell. Fit a flat training-only rate, the publisher's expected-count benchmark, a log-link Poisson GLM and a shallow Poisson tree ensemble. The last two use log(expected deaths) as offset, so their functions estimate a multiplier. A given feature profile with twice the exposure and expected count must produce twice the predicted deaths. The controlled-offset test and the full prediction check exercise this identity. Count deviance is summed over cells, including those with zero events. A/E, aggregate bias and exposure-weighted absolute rate error are reported alongside it.

Training covers eight policy years starting 2011–2018, validation three starting 2019–2021, and test two starting 2022–2023. The design fixes age per decade (five-year lower bound centred on 45), five-year duration block, male indicator and smoker indicator. The tree uses these four features, depth two, 60 rounds, learning rate 0.08, minimum child weight 10 and one CPU thread. These controls were set before the test comparison. Calendar time defines splits only. Order of preference within 1% of best validation deviance is flat, published basis, GLM, then tree. Look at calibration and segment support before interpreting small differences. CIA2014 won validation deviance outright. No prospective relativities were fitted from the test period.

The most frequently useful tree directions by average split gain were duration (1.60), smoking (1.44), age (1.29) and sex (1.14). This describes predictive splits. It does not identify a causal effect. Within-cell mix changes, pooled preferred classes, under-reporting, multiple policies per person and sparse smoker cells can affect both fit and uncertainty. The benchmark was constructed on overlapping training-era intercompany experience. Held-out years postdate its construction. Exposure measures for retrospective rate comparisons describe the realized in-force population.

## Prospective basis v1.0

| Item | Adopted convention |
|---|---|
| Contract | CAD fixed benefit, 20 annual periods, no surrender value or renewals. At maturity remove all surviving policies. |
| Mortality | Historical CIA2014 age-nearest-birthday select q by issue age 20–65, sex M/F and known smoking class. Advance one column per anniversary. All contract years are select. |
| Table units | The traditional workbook description mentions rates per thousand, but numeric terminal q is 1 and all 3,680 supported cells match the companion study workbook with multiplier 1. Read stored decimals directly. |
| Future trend | 0% improvement or deterioration in base. Historical table retained as an educational reference. |
| Lapse | 4% annually among survivors after death; independent of face and premium within the modeled class. |
| Discount | Flat 3.5% annual effective rate. Discount year-end payments one additional year. No asset returns or term structure. |
| Expenses | CAD 200 acquisition at issue, CAD 45 per active policy-year at start, CAD 300 per death at end, 6% of collected premium at start. Base expenses are constant nominal CAD. |
| Profit provision | 5% of expected PV premiums in pricing only. Expenses and the margin enter the algebra once. |
| Synthetic issue mix | Ages 25/35/45/55 with probabilities .20/.35/.30/.15. Sex equiprobable. Smoking .15. Faces 100k/250k/500k with probabilities .25/.50/.25. Independent draws, fixed seed 417. Realized cell counts are in synthetic_cohorts.csv. |
| Smoke curve | q = .00055 × exp(.078 × (attained age − 35)) × sex factor × smoking factor × (.75 + .25 × t/19). Male factor 1.4, smoker factor 2, otherwise 1. Entirely illustrative. |
| Unmodelled | Premium taxes beyond the generic variable allowance, investment strategy, capital, renewal options, behavior feedback, policyholder anti-selection and reinsurance default. |

## Reproduce the premium and reserve

Use the local full worked schedule or construct columns from the official table. For each year, independently compute opening active probability, expected death and surviving lapse. Discount opening cash flows by (1.035)^−t and end flows by (1.035)^−(t+1).

For the age-40 worked case, the first-year expected face claim is CAD 57.25. Expected first-year lapses are 0.03999084 and next-year active probability is 0.95978016. Across 20 years, PV benefits are CAD 2,213.293750 and PV fixed expenses are CAD 683.550544. The premium is (2,213.293750 + 683.550544) / (10.68654648 × 0.89) = CAD 304.577464. Retain its unrounded value as the contractual premium in this educational implementation. The PV profit of CAD 162.744061 equals 5% of CAD 3,254.881230 in expected PV premiums.

At duration five, reset active probability to one and start with the sixth select mortality column. The conditional pre-premium liability is CAD 448.374910. It includes future expenses and excludes the acquisition payment. An independent recursion sets terminal V to zero and works backwards:

```text
V[t] = maintenance − (1 − variable_rate) × issued_premium
       + (q[t] × (face + claim_cost)
          + (1 − q[t]) × (1 − lapse[t]) × V[t+1]) / (1 + interest)
```

For independent pricing, incorporate the profit fraction in the premium coefficient, add acquisition at issue and solve for zero with a scalar root finder. This gives the same result as the forward annuity calculation. The price uses all issue costs. The portfolio valuation begins just after the acquisition outlay and before collecting premium one. Adding back CAD 2 million acquisition across 10,000 policies converts base post-acquisition PV profit to new-business PV profit.

## Risk assumptions

The annual stress schedules, including opening in-force, realized timing conventions and PV losses, are exported by scenario. Relative shocks use the stated multipliers on q, survivor lapse and fixed expense level. Discount shocks of ±100 basis points are additive. Expense growth of +2% annually starts at valuation, and end-year expenses receive an extra year. The combined case uses mortality ×1.20, lapse ×0.50, fixed expense ×1.15, expense growth +2% and discount −100 bp. The biggest cohort contribution is CAD 1.47m from 340 age-55 male non-smokers with CAD 250,000 face. At +20% mortality the book's prospective liability rises CAD 7.27m. Lower lapse increases late-duration claim exposure in this product.

Monte Carlo uses exact identical age/class/face cohorts, paths in chunks of 128, and separate NumPy streams for four independent persistent uniform shocks, deaths and survivor lapses. The identity dependency matrix has four eigenvalues equal to one. Bounded symmetric ranges keep the base assumption at the midpoint and all supported probabilities valid. Mortality multipliers range 0.75–1.25, lapse 0.55–1.45, fixed expenses 0.85–1.15 and rates 2.25%–4.75%. Persistence deliberately tests sustained assumption error. These ranges are judgments without fitted frequency or dependence estimates. Shared shocks create cross-policy dependence. The binomials add individual event risk.

The signed lifetime loss equals discounted claims, claim costs, maintenance and variable expenses less collected premiums. Positive values are adverse. Discount on each path at its own shocked flat rate. No terminal liability remains. For a 30% quota share with a commission of 12% of ceded premium, retained loss equals gross loss + ceded premium − commission − recovered face claims. All policy expenses stay gross. Identical path experiences give a paired mean cost with SE of about CAD 27,000. The largest 250 losses determine 95% ES in 5,000 paths. Nested convergence is a numerical sensitivity check. A fresh estimate could move, especially in the tail. The 5,000-path no-systematic control uses a separate seed and compares to exact analytical cash flows using four estimated mean standard errors.

## Governance

The register models example roles and risks. Likelihood 1–5 means rare, unlikely, possible, likely, frequent. Impact 1–5 means negligible, minor, moderate, major, severe. Apply the same scales before and after controls. Multiply the two ratings to prioritize. Residual scores 1–5 are routine, 6–11 require owner monitoring, and 12–25 escalate to the Risk Director. Every open action past its due date appears in the overdue summary. Close records through a status change to retain history. Create snapshots for each review, then compare by stable risk/action ID. Scores are ordinal priorities with no mapping to event probabilities or monetary loss.

## Review memo rules

Three clearly fictional documents contain ten sentences, six manually labeled actions. The rule recognizes an explicit Action field followed by owner, due date and description. It captures five of the six actions with zero false positives. The missed action uses prose about checking seasonal reporting delays. Two captured fields require review because they say TBD. This tiny constructed set supports a functionality check only.

Run `python scripts/review_drafts.py` after sourcing the project environment. It displays source document, line, exact passage and missing fields. To review draft 0, run `python scripts/review_drafts.py --approve 0 --reviewer "Demo reviewer" --action-id A10`. Supply `--owner` or `--due YYYY-MM-DD` for unresolved fields. Inspect the printed passage and proposed action before typing APPROVE. Approval writes the action and its provenance in one transaction. A second approval of the same passage rolls back. The regular rebuild never auto-approves a draft.

