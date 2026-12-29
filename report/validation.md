# Verification record

The full study and smoke run were executed on an Apple M3 Mac with 8 GB RAM, macOS 15.6 arm64 and native Python 3.11.4. The project virtual environment is isolated. Exact installed versions appear in [requirements.lock](../requirements.lock). Run commands from the repository root after sourcing `scripts/env.sh`.

| Check actually run | Result |
|---|---|
| Offline full rebuild with both original files present | 10,000 synthetic contracts, 48 cohorts and 5,000 paths. Analytics took 11.88 s and analytics plus report generation took 12.70 s. Process peak was 673.92 MiB. |
| Fixed-seed repeat | All 29 checked tables, summaries, charts and reports matched byte-for-byte across two full rebuilds. Elapsed-time and memory metadata vary. |
| Pytest | 48 passed, zero failures or skips, in 4.98 s. One upstream FastAPI/Starlette TestClient deprecation warning about the HTTP client. |
| Independent table scale and calculations | 46 supported issue ages × four sex/smoking classes × 20 durations matched a second official workbook exactly. Backward recursion verified premiums and year-five conditional liabilities for all 184 profiles. |
| Stochastic control | With systematic shocks disabled and 5,000 independent paths, mean gross loss was −CAD 4,509,447 against analytical −CAD 4,469,142. Difference −0.975 Monte Carlo standard errors; predefined acceptance ±4. |
| Full-mode HTTP and Streamlit | Two distinct profiles checked against core pricing and valuation. Full combined stress and gross ES matched the study. Both HTML reports downloaded. All five views rendered real values. Changing age updated premium and moving duration to 20 cleared future flows. |
| Browser interaction and print checks | Headless Chrome rendered all five views in light and dark modes. The main heading measured 13.2:1 and 14.3:1 contrast respectively. A cohort filter changed the totals and chart, and an age edit updated the premium. Named navigation worked at a 390-pixel viewport. Swagger UI rendered 17 OpenAPI operations and executed a successful live health request. PDF print inspection verified six populated technical pages and one briefing page. |
| Clean-checkout smoke mode | Checked out the committed source without either CIA file, reused the locked virtual environment, rebuilt the 400-policy/200-path synthetic study and launched both services. Two case checks, the portfolio endpoints, both report downloads and all five Streamlit views passed. Its default synthetic premium was CAD 586.53. |
| Optional memo rules | Five true positives, zero false positives and one false negative on six hand-labeled fictional action sentences. Tests verify an unapproved draft makes no change and a duplicate approval rolls back. |

Timings measure the study process after interpreter startup. Initial source downloads, package installation and API/UI processes are separate. Results fix seed 417 and the specific source revisions in the manifest. No visual or runtime comparison on Intel macOS, another operating system or a different Python minor was performed. The reported mean and tail losses depend on the illustrative shock ranges and synthetic mix. Historical test performance and arithmetic verification do not establish commercial or regulatory suitability.

## Evidence

- [Full run](../outputs/logs/full.log), [smoke run](../outputs/logs/smoke.log), [repeat-build comparison](../outputs/logs/reproduction.log) and [test summary](../outputs/logs/pytest.log).
- [Live service and widget log](../outputs/logs/live.log), [browser/print log](../outputs/logs/browser.log) and [simulation control](../outputs/full/simulation_control.json).
- [Independent recursive check](../tests/test_actuarial.py), [cross-workbook check](../tests/test_basis_local.py), [portfolio checks](../tests/test_portfolio.py), [data/model checks](../tests/test_experience.py), [API and register checks](../tests/test_api.py) and [draft approval checks](../tests/test_drafts.py).

## Repeat locally

```bash
bash scripts/rebuild.sh full
source scripts/env.sh
python -m pytest -q
bash scripts/run_demo.sh full
```

In a second terminal, source the environment and run `python scripts/verify_live.py`. That script uses the running API and checks real Streamlit widgets. For the optional Chrome regression test, install Playwright 1.56.0 and pypdf 7.4.2 into a separate environment. The test uses locally installed Google Chrome and its own temporary profile.

```bash
python3.11 -m venv .cache/browser-qa
.cache/browser-qa/bin/python -m pip install playwright==1.56.0 pypdf==7.4.2
.cache/browser-qa/bin/python scripts/browser_check.py
```

The browser test expects full mode and the default worked case. Use Ctrl-C in the launcher terminal to shut down both services.
