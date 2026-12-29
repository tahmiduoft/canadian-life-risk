# Résumé evidence

Each set is an alternative framing of the same educational project. Preserve the observed-versus-synthetic distinction and the lifetime horizon.

## Actuarial internships

- Reconciled 13 Canadian insured-life study years and analyzed 12,294 death terminations across 13.03 million exposed-policy units for base T20 experience. [Source controls](../outputs/full/source_qa.csv) · [Split totals](../outputs/full/split_support.csv)
- Built a 20-year CAD term pricing and valuation engine, independently checking 3,680 historical select probabilities and reproducing a $304.58 annual premium and $448.37 duration-five liability. [Independent checks](../tests/test_basis_local.py) · [Worked case](../outputs/full/worked.json)
- Stress-tested 10,000 synthetic term policies under nine alternatives to base, quantifying an $18.35m increase in prospective liability under combined adverse assumptions. [Run metadata](../outputs/full/run.json) · [Scenario results](../outputs/full/stresses.csv)

## Risk analyst internships

- Simulated 5,000 lifetime paths across 48 homogeneous cohorts and estimated gross 95% VaR of $6.83m and expected shortfall of $9.46m on a synthetic term portfolio. [Run metadata](../outputs/full/run.json) · [Tail metrics](../outputs/full/tail_metrics.csv)
- Evaluated a 30% quota share using paired common scenarios, measuring a $2.17m reduction in lifetime expected shortfall at $1.87m of mean present-value cost. [Treaty results](../outputs/full/treaty.json) · [Treaty terms](model-guide.md)
- Linked a four-risk example register to quantitative stresses and versioned reviews, surfacing one overdue action and one risk above the residual escalation threshold. [Register](../outputs/full/risk_register.csv) · [Review summary](../outputs/full/risk_review.json)

## Data science and software internships

- Audited 8.92 million annual source records and built a SQLite pipeline with explicit key checks, sentinel repair, exclusion accounting and SQL/Python reconciliation across 13 study years. [Annual reconciliation](../outputs/full/source_qa.csv) · [Database schema](../sql/experience.sql)
- Benchmarked four mortality count models on chronological splits, retaining the published basis after validation and scoring all candidates on 320 shared held-out cells covering 2,929 deaths. [Comparison](../outputs/full/model_metrics.csv) · [Validation selection](../outputs/full/selection.json)
- Built a typed FastAPI service and five-view Streamlit workbench with offline reports, pricing/valuation parity checks, browser interaction tests and reproducible 5,000-path portfolio runs. [Live verification](../outputs/logs/live.log) · [Browser log](../outputs/logs/browser.log) · [Run metadata](../outputs/full/run.json)

