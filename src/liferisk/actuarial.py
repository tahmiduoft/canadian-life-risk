"""Annual discrete, CAD. All projections are conditional on initial in-force status."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
import openpyxl

from .paths import RAW

TERM = 20
ACQUISITION = 200.0
MAINTENANCE = 45.0
CLAIM_COST = 300.0
VARIABLE = 0.06
MARGIN = 0.05
RATE = 0.035
LAPSE = 0.04


@dataclass(frozen=True)
class Shock:
    mortality: float = 1.0
    lapse: float = 1.0
    expense: float = 1.0
    rate_shift: float = 0.0
    expense_growth: float = 0.0


SHOCKS = {
    "Base": Shock(),
    "Mortality +20%": Shock(mortality=1.2),
    "Mortality -20%": Shock(mortality=0.8),
    "Lapse +50%": Shock(lapse=1.5),
    "Lapse -50%": Shock(lapse=0.5),
    "Expense level +15%": Shock(expense=1.15),
    "Expense inflation +2%/yr": Shock(expense_growth=0.02),
    "Interest +100bp": Shock(rate_shift=0.01),
    "Interest -100bp": Shock(rate_shift=-0.01),
    "Combined adverse": Shock(1.2, 0.5, 1.15, -0.01, 0.02),
}


@lru_cache(maxsize=2)
def tables(path):
    w = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rates = {}
    try:
        for sex in ("M", "F"):
            for smoke in ("ns", "sm"):
                rows = list(w[sex + smoke + "N"].values)
                if tuple(rows[3][1:21]) != tuple(range(1, 21)) or rows[-1][21] != 1:
                    raise ValueError("Unexpected CIA2014 layout or terminal q")
                rates[sex, smoke] = {
                    int(r[0]): np.asarray(r[1:21], float)
                    for r in rows[4:]
                    if isinstance(r[0], int)
                }
    finally:
        w.close()
    return rates


def basis_name(basis):
    return {
        "cia": "CIA2014 historical select, age nearest birthday",
        "demo": "Illustrative synthetic mortality v1",
    }[basis]


def mortality(age, sex, smoke, basis):
    if (
        not isinstance(age, (int, np.integer))
        or not 20 <= age <= 65
        or sex not in ("M", "F")
        or smoke not in ("sm", "ns")
    ):
        raise ValueError("Supported issue ages are 20–65 ANB, sex M/F, smoking sm/ns")
    if basis == "cia":
        return tables(RAW / "cia2014.xlsx")[sex, smoke][age].copy()
    if basis != "demo":
        raise ValueError("Unknown mortality basis")
    t = np.arange(TERM)
    return (
        0.00055
        * np.exp(0.078 * (age + t - 35))
        * (1.4 if sex == "M" else 1)
        * (2 if smoke == "sm" else 1)
        * (0.75 + 0.25 * t / 19)
    )


def validate_probabilities(values, name):
    values = np.asarray(values, dtype=float)
    if not np.all(np.isfinite(values) & (values >= 0) & (values <= 1)):
        raise ValueError(f"{name} must be finite and in [0,1]")


def cashflows(
    q,
    lapse,
    rate,
    face,
    *,
    premium=None,
    maintenance=MAINTENANCE,
    claim=CLAIM_COST,
    acquisition=ACQUISITION,
    variable=VARIABLE,
    margin=MARGIN,
):
    """Solve at issue or project a fixed premium. Callers set sunk acquisition to zero."""
    q = np.asarray(q, dtype=float)
    if q.ndim != 1:
        raise ValueError("Expected one annual mortality schedule")
    l = np.broadcast_to(lapse, q.shape)
    c = np.broadcast_to(variable, q.shape)
    for values, name in [
        (q, "mortality"),
        (l, "lapse"),
        (c, "variable expense"),
        (margin, "margin"),
    ]:
        validate_probabilities(values, name)
    for cost in (maintenance, claim):
        if not np.all(np.isfinite(cost) & (np.asarray(cost) >= 0)):
            raise ValueError("Invalid annual expenses")
    scalar = [face, acquisition, rate]
    if not np.isfinite(scalar).all() or min(scalar[:2]) < 0 or face <= 0 or rate <= -1:
        raise ValueError("Invalid benefit, expense or effective discount rate")
    if premium is not None and (not np.isfinite(premium) or premium < 0):
        raise ValueError("Invalid issued premium")
    years = np.arange(len(q))
    start = np.r_[1, np.cumprod((1 - q) * (1 - l))][: len(q)]
    deaths = start * q
    lapses = (start - deaths) * l
    survive = start * (1 - q) * (1 - l)
    v = (1.0 + rate) ** (-years)
    w = v / (1.0 + rate)
    acq = np.where(years == 0, acquisition, 0.0)
    benefits, claims, maint = deaths * face, deaths * claim, start * maintenance
    fixed = (acq + maint) @ v + claims @ w
    denominator = (start * (1 - c - margin)) @ v
    if premium is None:
        if denominator <= 0:
            raise ValueError("Nonpositive pricing annuity")
        premium = (benefits @ w + fixed) / denominator
    premiums = start * premium
    pv = (acq + maint + (c - 1) * premiums) * v + (benefits + claims) * w
    schedule = pd.DataFrame(
        dict(
            year=years + 1,
            q=q,
            lapse_rate=l,
            in_force=start,
            deaths=deaths,
            lapses=lapses,
            expiry=np.where(years == len(q) - 1, survive, 0.0),
            next_active=np.where(years == len(q) - 1, 0.0, survive),
            discount_start=v,
            discount_end=w,
            premiums=premiums,
            maintenance=maint,
            acquisition=acq,
            variable_expense=c * premiums,
            benefits=benefits,
            claim_expense=claims,
            pv_loss=pv,
        )
    )
    return (
        dict(
            premium=float(premium),
            liability=float(pv.sum()),
            annuity=float(start @ v),
            pv_benefits=float(benefits @ w),
            pv_fixed=float(fixed),
            pv_premiums=float(premiums @ v),
            pv_variable=float((c * premiums) @ v),
            pv_profit=float(-pv.sum()),
        ),
        schedule,
    )


def policy(
    age, sex, smoke, face, basis="cia", duration=0, issued=None, scenario="Base"
):
    if (
        not 50_000 <= face <= 2_000_000
        or not isinstance(duration, int)
        or not 0 <= duration <= TERM
    ):
        raise ValueError(
            "Face must be CAD 50,000–2,000,000 and duration 0–20 whole years"
        )
    if issued is None and (duration or scenario != "Base"):
        raise ValueError("Valuation requires an issued premium")
    s = SHOCKS[scenario]
    q = mortality(age, sex, smoke, basis)[duration:] * s.mortality
    growth = (1 + s.expense_growth) ** np.arange(len(q))
    result, schedule = cashflows(
        q,
        LAPSE * s.lapse,
        RATE + s.rate_shift,
        face,
        premium=issued,
        maintenance=MAINTENANCE * s.expense * growth,
        claim=CLAIM_COST * s.expense * growth * (1 + s.expense_growth),
        acquisition=ACQUISITION if issued is None else 0,
    )
    schedule["year"] += duration
    schedule["attained_age"] = age + schedule.year - 1
    result.update(
        basis=basis_name(basis),
        currency="CAD",
        time_unit="year",
        version="1.0",
        assumptions=dict(
            annual_discount=RATE + s.rate_shift,
            lapse_survivors=LAPSE * s.lapse,
            maintenance=MAINTENANCE * s.expense,
            claim=CLAIM_COST * s.expense,
            variable=VARIABLE,
            target_at_issue=MARGIN,
            acquisition=ACQUISITION if issued is None else 0,
            annual_expense_growth=s.expense_growth,
            mortality_multiplier=s.mortality,
            future_improvement=0.0,
        ),
    )
    return result, schedule
