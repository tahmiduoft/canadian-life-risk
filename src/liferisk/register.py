"""Fictional governance records, transactionally edited and snapshotted."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field

from .actuarial import SHOCKS
from .paths import DB, ROOT

Text = Annotated[str, Field(min_length=1, max_length=500)]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
Score = Annotated[int, Field(ge=1, le=5)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Risk(Strict):
    id: Identifier
    category: Literal["Insurance", "Financial", "Operational", "Model/data"]
    cause: Text
    event: Text
    consequence: Text
    owner: Text
    likelihood: Score
    impact: Score
    controls: Text
    residual_likelihood: Score
    residual_impact: Score
    status: Literal["Open", "Closed"] = "Open"
    reviewed: date
    evidence: Text
    scenario: Literal[tuple(SHOCKS)] | None = None
    notes: str = Field(default="Fictional example", max_length=500)


class Action(Strict):
    id: Identifier
    risk_id: Identifier
    action: Text
    owner: Text
    due: date
    status: Literal["Open", "In progress", "Closed"] = "Open"


MODELS = {"risks": Risk, "actions": Action}


@contextmanager
def connection(path=DB):
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path, timeout=10)
    try:
        c.execute("PRAGMA foreign_keys=ON")
        c.executescript((ROOT / "sql/register.sql").read_text())
        with c:
            c.execute("BEGIN IMMEDIATE")
            yield c
    finally:
        c.close()


def items(c, kind):
    if kind not in MODELS:
        raise ValueError("Unknown register")
    return [
        json.loads(r[0]) for r in c.execute(f"SELECT payload FROM {kind} ORDER BY id")
    ]


def save(c, kind, data, key=None):
    model = MODELS[kind]
    if key is not None:
        row = c.execute(f"SELECT payload FROM {kind} WHERE id=?", (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        if "id" in data and data["id"] != key:
            raise ValueError("ID is immutable")
        data = json.loads(row[0]) | data
    item = model.model_validate(data)
    payload = item.model_dump_json()
    if key is not None:
        if kind == "actions":
            c.execute(
                "UPDATE actions SET risk_id=?,payload=? WHERE id=?",
                (item.risk_id, payload, key),
            )
        else:
            c.execute("UPDATE risks SET payload=? WHERE id=?", (payload, key))
    elif kind == "actions":
        c.execute("INSERT INTO actions VALUES(?,?,?)", (item.id, item.risk_id, payload))
    else:
        c.execute("INSERT INTO risks VALUES(?,?)", (item.id, payload))
    return item.model_dump(mode="json")


def snapshot(c, name):
    state = {k: items(c, k) for k in MODELS}
    return c.execute(
        "INSERT INTO snapshots(name,payload) VALUES(?,?)", (name, json.dumps(state))
    ).lastrowid


def compare(c, old, new):
    def get(i):
        row = c.execute("SELECT payload FROM snapshots WHERE id=?", (i,)).fetchone()
        if row is None:
            raise KeyError(i)
        return json.loads(row[0])

    a, b = get(old), get(new)
    output = {}
    for k in MODELS:
        first = {r["id"]: r for r in a[k]}
        second = {r["id"]: r for r in b[k]}
        output[k] = dict(
            added=sorted(second.keys() - first.keys()),
            removed=sorted(first.keys() - second.keys()),
            closed=sorted(
                i
                for i in first.keys() & second.keys()
                if first[i]["status"] != "Closed" and second[i]["status"] == "Closed"
            ),
            changed={
                i: {
                    field: [first[i][field], value]
                    for field, value in second[i].items()
                    if first[i].get(field) != value
                }
                for i in sorted(first.keys() & second.keys())
                if first[i] != second[i]
            },
        )
    return output


def summary(risks, actions, as_of):
    return dict(
        as_of=str(as_of),
        open_risks=sum(r["status"] == "Open" for r in risks),
        escalate=[
            r["id"]
            for r in risks
            if r["status"] == "Open"
            and r["residual_likelihood"] * r["residual_impact"] >= 12
        ],
        action_status={
            s: sum(a["status"] == s for a in actions)
            for s in ["Open", "In progress", "Closed"]
        },
        overdue=[
            a["id"]
            for a in actions
            if a["status"] != "Closed" and date.fromisoformat(a["due"]) < as_of
        ],
    )


def seed_register(path=DB):
    rows = [
        (
            "R1",
            "Insurance",
            "Persistent mortality deterioration",
            "More claims than priced",
            "Higher lifetime losses",
            "Chief actuary",
            4,
            5,
            3,
            4,
            "Quarterly A/E and stress review",
            "Mortality +20%",
            "Evaluate quota-share terms",
        ),
        (
            "R2",
            "Financial",
            "Falling discount rates",
            "Long-dated claims rise in present value",
            "Higher liability",
            "Treasurer",
            3,
            4,
            3,
            3,
            "Rate sensitivity review",
            "Interest -100bp",
            "Review asset duration mismatch",
        ),
        (
            "R3",
            "Operational",
            "Expense pressure",
            "Servicing costs exceed allowance",
            "Lower operating margin",
            "Operations lead",
            3,
            3,
            2,
            3,
            "Expense variance review",
            "Expense inflation +2%/yr",
            "Reconcile administration unit costs",
        ),
        (
            "R4",
            "Model/data",
            "Source revisions or unit errors",
            "Mis-scaled death probabilities",
            "Material mispricing",
            "Model steward",
            3,
            5,
            2,
            4,
            "Source hashes and independent recursion",
            None,
            "Compare source and implementation units",
        ),
    ]
    with connection(path) as c:
        if c.execute("SELECT count(*) FROM snapshots").fetchone()[0] or items(
            c, "risks"
        ):
            return
        for i, (
            key,
            cat,
            cause,
            event,
            con,
            owner,
            l,
            h,
            rl,
            rh,
            control,
            scenario,
            action,
        ) in enumerate(rows):
            save(
                c,
                "risks",
                dict(
                    id=key,
                    category=cat,
                    cause=cause,
                    event=event,
                    consequence=con,
                    owner=owner,
                    likelihood=l,
                    impact=h,
                    residual_likelihood=rl,
                    residual_impact=rh,
                    controls=control,
                    reviewed="2026-11-30",
                    evidence="source_qa.csv" if key == "R4" else "stresses.csv",
                    scenario=scenario,
                ),
            )
            save(
                c,
                "actions",
                dict(
                    id=f"A{i+1}",
                    risk_id=key,
                    action=action,
                    owner=owner,
                    due="2026-12-20" if i == 0 else "2027-01-31",
                ),
            )
        snapshot(c, "November review")
        save(c, "actions", dict(status="Closed"), "A4")
        save(c, "actions", dict(status="In progress"), "A1")
        save(
            c,
            "risks",
            dict(
                reviewed="2026-12-28",
                notes="Historical table scale verified against study workbook.",
            ),
            "R4",
        )
        snapshot(c, "December review")
