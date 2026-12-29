import pytest
from fastapi.testclient import TestClient
from liferisk import api as service
from liferisk.actuarial import policy
from liferisk.portfolio import book, stress, simulate, tail
from liferisk.register import seed_register


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "BASIS", "demo")
    monkeypatch.setattr(service, "DATABASE", tmp_path / "register.sqlite")
    for f in [service.cohorts, service.stresses, service.simulation]:
        f.cache_clear()
    seed_register(service.DATABASE)
    with TestClient(service.api) as client:
        yield client


@pytest.mark.parametrize(
    "age,sex,smoke,duration",
    [(20, "F", "ns", 0), (40, "M", "sm", 5), (65, "M", "ns", 19), (55, "F", "sm", 20)],
)
def test_api_domain_parity(api, age, sex, smoke, duration):
    p = dict(age=age, sex=sex, smoke=smoke, face=500000)
    r = api.post("/v1/quote", json=p).json()
    expected, _ = policy(**p, basis="demo")
    assert r["premium"] == pytest.approx(expected["premium"])
    for scenario in ["Base", "Mortality +20%", "Interest -100bp"]:
        v = dict(**p, issued=r["premium"], duration=duration, scenario=scenario)
        out = api.post("/v1/valuation", json=v).json()
        ref, df = policy(**v, basis="demo")
        assert out["liability"] == pytest.approx(ref["liability"])
        assert len(out["schedule"]) == 20 - duration


@pytest.mark.parametrize(
    "url,body",
    [
        ("quote", {"age": 19}),
        ("quote", {"face": 1}),
        ("quote", {"term": 30}),
        ("valuation", {"duration": 21, "issued": 30}),
        ("simulate", {"paths": 5001}),
        ("simulate", {"commission": -1}),
        ("stress-test", {"scenario": "bad"}),
    ],
)
def test_validation(api, url, body):
    assert api.post("/v1/" + url, json=body).status_code == 422


def test_portfolio_api_parity(api):
    _, c = book(100, "demo", 73)
    table = stress(c, "demo")[0].set_index("scenario")
    for name in ["Base", "Combined adverse", "Expense inflation +2%/yr"]:
        r = api.post(
            "/v1/stress-test", json=dict(policies=100, seed=73, scenario=name)
        ).json()
        assert r["scenario"]["liability"] == pytest.approx(table.loc[name, "liability"])
    r = api.post("/v1/simulate", json=dict(policies=100, seed=73, paths=60)).json()
    assert r["gross"]["mean"] == pytest.approx(
        tail(simulate(c, "demo", 60, 73).gross_loss)["mean"]
    )


def test_register_versioning(api):
    first = api.get("/v1/risks").json()[0]
    assert api.post("/v1/risks", json=first).status_code == 409
    assert api.patch("/v1/risks/R1", json={"impact": 7}).status_code == 422
    assert api.patch("/v1/risks/R1", json={"id": "wrong"}).status_code == 422
    assert api.patch("/v1/actions/A1", json={"risk_id": "missing"}).status_code == 409
    assert (
        api.patch("/v1/actions/missing", json={"status": "Closed"}).status_code == 404
    )
    assert api.post("/v1/risks", json=first | {"id": "R5"}).status_code == 201
    assert api.patch("/v1/risks/R1", json={"status": "Closed"}).status_code == 200
    api.patch("/v1/actions/A1", json={"status": "Closed"})
    assert (
        api.post(
            "/v1/actions",
            json=api.get("/v1/actions").json()[0] | {"id": "A9", "risk_id": "R5"},
        ).status_code
        == 201
    )
    latest = api.post("/v1/snapshots", json={"name": "New"}).json()["id"]
    diff = api.get(f"/v1/snapshots/compare?old=2&new={latest}").json()
    assert diff["risks"]["added"] == ["R5"] and diff["risks"]["closed"] == ["R1"]
    assert diff["actions"]["closed"] == ["A1"] and diff["actions"]["added"] == ["A9"]
    assert api.get("/v1/risks?status=Closed").json()[0]["id"] == "R1"
    assert (
        "A1" not in api.get("/v1/register-summary?as_of=2026-12-28").json()["overdue"]
    )
    assert len(api.get("/v1/snapshots").json()) == 3


def test_offline_openapi(api):
    assert (
        api.get("/docs").status_code == 200
        and api.get("/assets/swagger/swagger-ui-bundle.js").status_code == 200
    )
    assert "/v1/valuation" in api.get("/openapi.json").json()["paths"]
