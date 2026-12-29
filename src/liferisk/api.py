"""Local FastAPI entry point. All financial calculations delegate to domain functions."""

import json, os, sqlite3
from datetime import date
from functools import lru_cache
from threading import BoundedSemaphore
from typing import Annotated, Literal
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field, create_model
from importlib.resources import files

from .actuarial import SHOCKS, basis_name, policy
from .paths import DB, OUTPUT, ROOT
from .portfolio import SEED, book, simulate, stress, tail
from .register import (
    Action,
    Risk,
    Strict,
    Text,
    compare,
    connection,
    items,
    save,
    snapshot,
    summary,
)

MODE = os.environ.get("LIFE_MODE", "full")
if MODE not in ("full", "smoke"):
    raise ValueError("LIFE_MODE must be full or smoke")
BASIS = "cia" if MODE == "full" else "demo"
OUT = OUTPUT if MODE == "full" else ROOT / "outputs/smoke"
DATABASE = DB
api = FastAPI(
    title="Canadian Life Risk Workbench",
    version="1.0",
    description="Explore Canadian mortality experience, quote a term policy and test a synthetic portfolio. Premiums and liabilities are in Canadian dollars. Open an operation and choose Try it out to send a request to the local service.",
    docs_url=None,
    redoc_url=None,
)
api.mount(
    "/assets/swagger",
    StaticFiles(directory=str(files("fastapi_offline") / "static")),
    name="swagger",
)
workers = BoundedSemaphore(1)
Scenario = Literal[tuple(SHOCKS)]
Row = dict[str, float | int | str | bool | None]


class Profile(Strict):
    age: int = Field(default=40, ge=20, le=65)
    sex: Literal["F", "M"] = "M"
    smoke: Literal["sm", "ns"] = "ns"
    face: float = Field(default=250000, ge=50000, le=2000000)


class Valuation(Profile):
    issued: float = Field(ge=0, le=2000000)
    duration: int = Field(default=5, ge=0, le=20)
    scenario: Scenario = "Base"


class Case(Strict):
    premium: float
    liability: float
    annuity: float
    pv_benefits: float
    pv_fixed: float
    pv_premiums: float
    pv_variable: float
    pv_profit: float
    basis: str
    currency: str
    time_unit: str
    version: str
    assumptions: dict[str, float]
    schedule: list[dict[str, float]]


class Portfolio(Strict):
    policies: int = Field(default=10000, ge=1, le=10000)
    seed: int = Field(default=SEED, ge=0, le=2**32 - 1)


class StressInput(Portfolio):
    scenario: Scenario = "Combined adverse"


class Simulation(Portfolio):
    paths: int = Field(default=500, ge=20, le=5000)
    share: float = Field(default=0.3, ge=0, le=1)
    commission: float = Field(default=0.12, ge=0, le=1)


class StressResult(Strict):
    currency: str = "CAD"
    basis: str
    horizon_years: int = 20
    portfolio: str = "Synthetic"
    version: str = "1.0"
    scenario: Row
    annual: list[Row]


class SimulationResult(Strict):
    currency: str = "CAD"
    basis: str
    horizon_years: int = 20
    portfolio: str = "Synthetic"
    version: str = "1.0"
    gross: dict[str, float]
    retained: dict[str, float]
    samples: list[dict[str, float]]


class StudyResult(Strict):
    metadata: Row
    selected: str
    comparison: list[Row]
    groups: list[Row]
    experience: list[Row]
    qa: list[Row]
    splits: list[Row]
    stresses: list[Row]
    tails: list[Row]
    convergence: list[Row]


class SnapshotName(Strict):
    name: Text


def partial(cls):
    return create_model(
        cls.__name__ + "Patch",
        __base__=Strict,
        **{
            name: (field.rebuild_annotation() | None, None)
            for name, field in cls.model_fields.items()
            if name != "id"
        },
    )


RiskPatch = partial(Risk)
ActionPatch = partial(Action)


@api.get("/docs", include_in_schema=False)
def docs():
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title="API reference",
        swagger_js_url="/assets/swagger/swagger-ui-bundle.js",
        swagger_css_url="/assets/swagger/swagger-ui.css",
        swagger_favicon_url="/assets/swagger/favicon.png",
        swagger_ui_parameters={
            "validatorUrl": None,
            "defaultModelsExpandDepth": -1,
            "filter": True,
        },
    )


@api.exception_handler(ValueError)
async def invalid(request, error):
    return JSONResponse(
        status_code=422,
        content={"detail": str(error).split("For further information")[0][:600]},
    )


@api.exception_handler(sqlite3.IntegrityError)
async def conflict(request, error):
    return JSONResponse(
        status_code=409, content={"detail": "Duplicate ID or unknown linked risk"}
    )


@api.exception_handler(KeyError)
async def missing(request, error):
    return JSONResponse(
        status_code=404, content={"detail": "Unknown record or snapshot"}
    )


@api.get("/health", tags=["Service"])
def health() -> dict[str, str]:
    return dict(status="ok", mode=MODE, basis=basis_name(BASIS), version="1.0")


def case(params):
    result, df = policy(**params, basis=BASIS)
    return result | {"schedule": df.to_dict("records")}


@api.post("/v1/quote", response_model=Case, tags=["Policy calculations"])
def quote(request: Profile):
    return case(request.model_dump())


@api.post("/v1/valuation", response_model=Case, tags=["Policy calculations"])
def value(request: Valuation):
    return case(request.model_dump())


@lru_cache(maxsize=8)
def cohorts(n, seed):
    return book(n, BASIS, seed)[1]


@lru_cache(maxsize=8)
def stresses(n, seed):
    return stress(cohorts(n, seed), BASIS)[:2]


def limited(function, *args):
    if not workers.acquire(blocking=False):
        raise HTTPException(429, "A portfolio calculation is already running")
    try:
        return function(*args)
    finally:
        workers.release()


@api.post("/v1/stress-test", response_model=StressResult, tags=["Portfolio risk"])
def stress_test(request: StressInput):
    s, annual = limited(stresses, request.policies, request.seed)
    return dict(
        basis=basis_name(BASIS),
        scenario=s[s.scenario == request.scenario].to_dict("records")[0],
        annual=annual[annual.scenario == request.scenario].to_dict("records"),
    )


@lru_cache(maxsize=4)
def simulation(n, seed, paths, share, commission):
    df = simulate(
        cohorts(n, seed), BASIS, paths, seed, share=share, commission=commission
    )
    return dict(
        basis=basis_name(BASIS),
        gross=tail(df.gross_loss),
        retained=tail(df.retained_loss),
        samples=df[["gross_loss", "retained_loss"]].to_dict("records"),
    )


@api.post("/v1/simulate", response_model=SimulationResult, tags=["Portfolio risk"])
def sim(request: Simulation):
    return limited(
        simulation,
        request.policies,
        request.seed,
        request.paths,
        request.share,
        request.commission,
    )


@api.get("/v1/model-metrics", response_model=StudyResult, tags=["Study and reports"])
def study():
    if not (OUT / "run.json").exists():
        raise HTTPException(503, "Rebuild the selected study first")

    def rows(name):
        return pd.read_csv(OUT / (name + ".csv")).to_dict("records")

    return dict(
        metadata=json.loads((OUT / "run.json").read_text()),
        selected=json.loads((OUT / "selection.json").read_text())["selected"],
        comparison=rows("model_metrics"),
        groups=rows("test_calibration"),
        experience=rows("experience_by_class"),
        qa=rows("source_qa"),
        splits=rows("split_support"),
        stresses=rows("stresses"),
        tails=rows("tail_metrics"),
        convergence=rows("convergence"),
    )


@api.get("/v1/reports/{document}", tags=["Study and reports"])
def report(document: Literal["actuarial-report", "risk-briefing"]):
    folder = ROOT / "report" if MODE == "full" else OUT / "report"
    return FileResponse(
        folder / (document + ".html"),
        media_type="text/html",
        filename=document + ".html",
    )


@api.get("/v1/risks", response_model=list[Risk], tags=["Risk governance"])
def risks(status: Literal["Open", "Closed"] | None = None, category: str | None = None):
    with connection(DATABASE) as c:
        rows = items(c, "risks")
    return [
        r
        for r in rows
        if (not status or r["status"] == status)
        and (not category or r["category"] == category)
    ]


@api.get("/v1/actions", response_model=list[Action], tags=["Risk governance"])
def actions(
    status: Literal["Open", "In progress", "Closed"] | None = None,
    risk_id: str | None = None,
):
    with connection(DATABASE) as c:
        rows = items(c, "actions")
    return [
        r
        for r in rows
        if (not status or r["status"] == status)
        and (not risk_id or r["risk_id"] == risk_id)
    ]


@api.post("/v1/risks", response_model=Risk, status_code=201, tags=["Risk governance"])
def new_risk(r: Risk):
    with connection(DATABASE) as c:
        return save(c, "risks", r.model_dump(mode="json"))


@api.patch("/v1/risks/{key}", response_model=Risk, tags=["Risk governance"])
def update_risk(key: str, r: RiskPatch):
    with connection(DATABASE) as c:
        return save(c, "risks", r.model_dump(mode="json", exclude_unset=True), key)


@api.post(
    "/v1/actions", response_model=Action, status_code=201, tags=["Risk governance"]
)
def new_action(a: Action):
    with connection(DATABASE) as c:
        return save(c, "actions", a.model_dump(mode="json"))


@api.patch("/v1/actions/{key}", response_model=Action, tags=["Risk governance"])
def update_action(key: str, a: ActionPatch):
    with connection(DATABASE) as c:
        return save(c, "actions", a.model_dump(mode="json", exclude_unset=True), key)


@api.post("/v1/snapshots", status_code=201, tags=["Risk governance"])
def take_snapshot(r: SnapshotName) -> dict[str, int]:
    with connection(DATABASE) as c:
        return {"id": snapshot(c, r.name)}


@api.get("/v1/snapshots", tags=["Risk governance"])
def snapshots() -> list[Row]:
    with connection(DATABASE) as c:
        return [
            dict(id=i, name=n, taken=t)
            for i, n, t in c.execute("SELECT id,name,taken FROM snapshots ORDER BY id")
        ]


@api.get("/v1/snapshots/compare", tags=["Risk governance"])
def diff(old: int, new: int) -> dict:
    with connection(DATABASE) as c:
        return compare(c, old, new)


@api.get("/v1/register-summary", tags=["Risk governance"])
def register_summary(as_of: date | None = None) -> dict:
    with connection(DATABASE) as c:
        return summary(items(c, "risks"), items(c, "actions"), as_of or date.today())
