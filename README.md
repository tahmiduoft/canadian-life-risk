# Canadian Life Insurance Pricing, Valuation & Risk Analytics

A local actuarial workbench for a single-life, 20-year level-premium term contract. The experience study uses observed Canadian insured policy counts. Pricing, reserves, scenarios and reinsurance use a separately generated fictional book. All financial results are in CAD.

| December study | Result |
|---|---:|
| Eligible observed exposure / death terminations | 13,033,158.67 / 12,294 |
| Locked test A/E on the selected CIA2014 benchmark | 0.9081 |
| CAD 250,000 contract, male non-smoker, age 40 | $304.58 annual premium |
| Same contract, active before premium six | $448.37 liability |
| 10,000-policy lifetime loss, 95% VaR / ES | $6.83m / $9.46m |
| 30% quota share, paired mean cost / ES reduction | $1.87m / $2.17m |

![Experience dashboard with observed and expected death counts, a yearly mortality trend and named navigation](report/workbench-preview.png)

## Read the results

- [Six-page actuarial report](report/actuarial-report.html) and [one-page Risk Director briefing](report/risk-briefing.html). Download and open the HTML locally or use the app’s report links. Each document embeds its charts and prints offline.
- [Assumptions and worked example](report/model-guide.md), [source audit and data dictionary](data/dictionary.md) and [source manifest](data/manifest.csv).
- [Interview preparation](report/interview-guide.md), [résumé evidence](report/resume-evidence.md) and [verification record](report/validation.md).
- [Machine-readable results](outputs/full/) and [run and test logs](outputs/logs/). The class summaries cover observed experience. The cohort and simulation files describe the synthetic portfolio.

## Run on macOS

Tested with a native Apple M3, 8 GB memory, macOS 15.6 and Python 3.11.4. Use an existing native Python 3.11 installation. Setup installs the tested versions into a project virtual environment. SQLite comes with Python. No administrator access or database server is required.

```bash
bash scripts/setup_mac.sh
bash scripts/rebuild.sh smoke
bash scripts/run_demo.sh smoke
```

Smoke mode runs offline after setup using the included synthetic experience fixture and illustrative mortality curve. Use Ctrl-C to stop the API and UI. For the observed Canadian study and historical CIA2014 projections, acquire the public sources once.

```bash
.venv/bin/python scripts/acquire.py
bash scripts/rebuild.sh full
bash scripts/run_demo.sh full
```

The app is at [localhost:8501](http://127.0.0.1:8501) and the offline interactive API reference is at [localhost:8765/docs](http://127.0.0.1:8765/docs). The launcher binds both processes to loopback. A fixed seed of 417 is the default. For a different synthetic draw, run `bash scripts/rebuild.sh full 1234`. Rebuilding a mode replaces its generated results. Run one rebuild at a time while the demo is stopped. Raw files retain their checksum and the live register retains its edits. The published briefing uses the immutable December example snapshot.

## Repeat the checks

From the repo root, in a second terminal with the demo running:

```bash
source scripts/env.sh
python -m pytest -q
python scripts/verify_live.py
```

The suite includes an independent backward prospective reserve, a root-solved premium, comparisons against two official workbooks, full-source controls, a stochastic reconciliation and API/domain parity. Tests requiring original files skip on a fresh smoke-only checkout. [Optional isolated browser check and measured results](report/validation.md).

## Demonstrate in five minutes

1. Open **Experience study**. Choose **Filter experience** to compare sex or smoking classes. The dashed 100% line marks agreement with expected deaths. **Model validation** and **Source checks** show the model scores and excluded rows. CIA2014 won on validation. In the two latest years it predicted 3,225.39 deaths against 2,929 observed.
2. Open **Term pricing** with default inputs. Trace opening premiums, year-end claims and the 5% PV margin. Open **In-force valuation**, keep the issued premium and move the duration to 20 to see all obligations expire.
3. Open **Portfolio risk**. Compare the mortality shock with the combined shock. Change the ceded share to zero to recover the gross distribution. Compare mean treaty cost and upper-tail relief.
4. Open **Risk register**. Compare November and December. The table-scale review closed while the treaty review remained open. Export the CSV and the briefing.

## Project map

| Location | Responsibility |
|---|---|
| `src/liferisk/experience.py`, `sql/experience.sql` | Annual-file import, controls, normalized observations, SQL A/E |
| `src/liferisk/models.py` | Chronological comparison, count offsets, validation selection |
| `src/liferisk/actuarial.py` | Historical and smoke mortality, premium solve, conditional valuation |
| `src/liferisk/portfolio.py` | Exact cohorts, annual stresses, binomial paths, paired quota share |
| `src/liferisk/register.py`, `sql/register.sql` | Fictional register, actions and versioned snapshots |
| `src/liferisk/drafts.py`, `scripts/review_drafts.py` | Optional human-reviewed rules-based action extraction |
| `src/liferisk/api.py`, `app/workbench.py` | Typed localhost service and Streamlit client |
| `src/liferisk/study.py`, `reporting.py` | Executable analysis and self-contained report generation |

[API contract and curl examples](report/api.md). [Optional rules workflow](report/model-guide.md#review-memo-rules).

## Troubleshooting

- **Source access or changed checksum.** Follow [manual acquisition](data/raw/README.md) and inspect [the manifest](data/manifest.csv). Keep the originals intact. A new publisher revision requires a fresh codebook and control-total review. A downloaded sign-in page fails checksum validation. Smoke mode needs neither source.
- **Apple Silicon OpenMP.** Source `scripts/env.sh` and use `python -m pytest`. The locked scikit-learn wheel supplies the native OpenMP runtime to XGBoost. On a Mac without that bundled library, an existing Homebrew `libomp` installation also works. The analysis records an unavailable tree when its native library cannot load. The tree-specific test requires the runtime. Intel wheels and Python 3.12 have not been tested.
- **Occupied ports.** Stop the process that owns 8501 or 8765, then relaunch. Server logs are in `.cache/ui.log` and `.cache/api.log`. If a second portfolio request receives HTTP 429, wait for the current calculation and retry.
- **Local import.** For a standalone experience import run `source scripts/env.sh`, then `python -m liferisk.experience --archive data/raw/experience.zip`. Full rebuild also verifies pinned hashes, generates reports and validates reconciliation. Full results are included in Git so the written analysis can be read immediately.

