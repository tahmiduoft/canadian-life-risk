# Local service contract

The launcher serves API version 1.0 at `http://127.0.0.1:8765`. Explore typed schemas, defaults, errors and interactive examples at `/docs`. The OpenAPI JSON is available at `/openapi.json`. All assets for the reference page are served locally. Use a trusted local machine. The service has no authentication.

| Method and route | Input → output |
|---|---|
| GET /health | Mode, version and named mortality basis |
| POST /v1/quote | Issue age 20–65, F/M, sm/ns, CAD 50k–2m → gross annual premium, PV components, assumptions and 20 annual rows |
| POST /v1/valuation | Same profile plus issued premium, completed duration 0–20 and named scenario → conditional pre-premium liability and remaining schedule |
| POST /v1/stress-test | Book size 1–10,000, seed and named scenario → total and annual portfolio cash flows with frozen issued premiums |
| POST /v1/simulate | Same book, 20–5,000 paths, ceded proportion and commission in [0,1] → paired draws and lifetime risk metrics |
| GET /v1/model-metrics | Provenance, comparison, validation selection, test calibration, support, QA and generated full/smoke summary tables |
| GET /v1/reports/{document} | Download self-contained actuarial-report or risk-briefing HTML |
| GET /v1/risks | Filter by status and category |
| POST /v1/risks, PATCH /v1/risks/{id} | Create or edit risk fields; close through status |
| GET /v1/actions | Filter by status and risk_id |
| POST /v1/actions, PATCH /v1/actions/{id} | Create or edit a linked action |
| GET /v1/register-summary | Supply optional as_of=YYYY-MM-DD for escalation, status and overdue counts |
| GET or POST /v1/snapshots | List snapshots or create one with a name |
| GET /v1/snapshots/compare | Compare old and new integer snapshot IDs, returning before/after fields and added, removed or closed IDs |

```bash
base=http://127.0.0.1:8765
curl -s "$base/health"
curl -s -H 'Content-Type: application/json' -d '{}' "$base/v1/quote"
curl -s -H 'Content-Type: application/json' \
  -d '{"duration":5,"issued":304.57746438239155}' "$base/v1/valuation"
curl -s -H 'Content-Type: application/json' \
  -d '{"scenario":"Combined adverse","policies":10000,"seed":417}' "$base/v1/stress-test"
curl -s -H 'Content-Type: application/json' \
  -d '{"paths":5000,"policies":10000,"seed":417,"share":0.3,"commission":0.12}' "$base/v1/simulate"
curl -s "$base/v1/snapshots/compare?old=1&new=2"
curl -s "$base/v1/actions?status=Open"
```

The default full quote returns `premium=304.57746438239155`, `currency="CAD"`, `time_unit="year"` and the historical CIA2014 basis label. The valuation example returns `liability=448.37491001874844`. The full simulation returns `gross.es95=9462042.225194968` and `retained.es95=7291341.447187893`. Row-level fields distinguish raw start/end cash flows from discounted loss.

Invalid fields, product ranges or unsupported scenarios return 422. Duplicate IDs and invalid risk links return 409. Missing records return 404. A single portfolio worker and bounded LRU caches cap repeated CPU work. Each seed fixes the generated book and scenario streams. A busy worker returns 429. The API loads the same files and invokes the same functions as the reports.

