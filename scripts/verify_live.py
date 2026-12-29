"""Exercise a running demo through HTTP and Streamlit's widget test harness."""

import requests
import numpy as np
from streamlit.testing.v1 import AppTest
from liferisk.actuarial import policy
from liferisk.paths import ROOT

api = "http://127.0.0.1:8765"


def get(path):
    r = requests.get(api + path, timeout=20)
    r.raise_for_status()
    return r


def post(path, payload):
    r = requests.post(api + path, json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


mode = get("/health").json()["mode"]
basis = "cia" if mode == "full" else "demo"
for p in [(40, "M", "ns", 250000), (55, "F", "sm", 100000)]:
    profile = dict(zip(["age", "sex", "smoke", "face"], p))
    q = post("/v1/quote", profile)
    expected = policy(*p, basis)[0]["premium"]
    assert np.isclose(q["premium"], expected)
    v = post("/v1/valuation", dict(**profile, issued=expected, duration=5))
    assert np.isclose(v["liability"], policy(*p, basis, 5, expected)[0]["liability"])
    print(
        "Live quote / duration-5 valuation",
        p,
        round(expected, 4),
        round(v["liability"], 4),
    )
s = get("/v1/model-metrics").json()
stress = post(
    "/v1/stress-test",
    {
        "policies": s["metadata"]["policies"],
        "scenario": "Combined adverse",
        "seed": s["metadata"]["seed"],
    },
)
assert np.isclose(
    stress["scenario"]["delta_liability"], s["stresses"][-1]["delta_liability"]
)
sim = post(
    "/v1/simulate",
    {
        "policies": s["metadata"]["policies"],
        "paths": s["metadata"]["paths"],
        "seed": s["metadata"]["seed"],
    },
)
assert np.isclose(sim["gross"]["es95"], s["tails"][0]["es95"])
print(
    "Live combined stress and gross ES",
    stress["scenario"]["delta_liability"],
    sim["gross"]["es95"],
)
for path in [
    "/docs",
    "/openapi.json",
    "/assets/swagger/swagger-ui.css",
    "/v1/risks",
    "/v1/actions",
    "/v1/register-summary",
    "/v1/snapshots",
    "/v1/snapshots/compare?old=1&new=2",
    "/v1/reports/actuarial-report",
    "/v1/reports/risk-briefing",
]:
    r = get(path)
    print("GET", path, r.status_code, len(r.content), "bytes")
assert requests.get("http://127.0.0.1:8501/_stcore/health", timeout=5).text == "ok"
app = AppTest.from_file(str(ROOT / "app/workbench.py"), default_timeout=30)
app.run()
for view in [
    "Experience study",
    "Term pricing",
    "In-force valuation",
    "Portfolio risk",
    "Risk register",
]:
    next(button for button in app.sidebar.button if button.label == view).click().run()
    assert not app.exception and not app.error, (
        view,
        list(app.exception),
        list(app.error),
    )
    assert app.title[0].value == view
    print("Streamlit view", view, [(m.label, m.value) for m in app.metric])
    if view == "Term pricing":
        app.number_input[0].set_value(50).run()
        p = post("/v1/quote", {"age": 50})["premium"]
        assert app.metric[0].value == f"${p:,.2f}"
    if view == "In-force valuation":
        app.slider[0].set_value(20).run()
        assert app.metric[0].value == "$0.00" and len(app.info) == 1
print(
    "PASS · live requests, two report downloads, five rendered views and two widget changes"
)
