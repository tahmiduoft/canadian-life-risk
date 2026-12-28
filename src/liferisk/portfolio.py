"""A synthetic at-issue book grouped only on identical contractual cash flows."""

import numpy as np
import pandas as pd

from .actuarial import (
    CLAIM_COST,
    LAPSE,
    MAINTENANCE,
    RATE,
    SHOCKS,
    TERM,
    VARIABLE,
    mortality,
    policy,
    validate_probabilities,
)

SEED = 417
SHARE = 0.30
COMMISSION = 0.12


def book(n, basis, seed=SEED):
    if not 1 <= n <= 10000:
        raise ValueError("Choose 1–10,000 policies")
    rng = np.random.default_rng(seed)
    policies = pd.DataFrame(
        dict(
            age=rng.choice([25, 35, 45, 55], n, p=[0.2, 0.35, 0.3, 0.15]),
            sex=rng.choice(["F", "M"], n),
            smoke=rng.choice(["sm", "ns"], n, p=[0.15, 0.85]),
            face=rng.choice([100000, 250000, 500000], n, p=[0.25, 0.5, 0.25]),
        )
    )
    keys = list(policies)
    cohorts = (
        policies.groupby(keys, as_index=False).size().rename(columns={"size": "count"})
    )
    cohorts["premium"] = [
        policy(r.age, r.sex, r.smoke, r.face, basis)[0]["premium"]
        for r in cohorts.itertuples()
    ]
    policies = policies.merge(
        cohorts.drop(columns="count"), on=keys, validate="many_to_one"
    )
    policies.insert(0, "synthetic_id", np.arange(1, n + 1))
    policies["term"] = TERM
    return policies, cohorts


def stress(cohorts, basis):
    rows, annual, segments = [], [], []
    for name in SHOCKS:
        schedules = []
        for r in cohorts.itertuples():
            result, s = policy(r.age, r.sex, r.smoke, r.face, basis, 0, r.premium, name)
            financial = [
                "in_force",
                "deaths",
                "lapses",
                "expiry",
                "premiums",
                "maintenance",
                "variable_expense",
                "benefits",
                "claim_expense",
                "pv_loss",
            ]
            schedules.append(s.set_index("year")[financial] * r.count)
            segments.append(
                dict(
                    scenario=name,
                    age=r.age,
                    sex=r.sex,
                    smoke=r.smoke,
                    face=r.face,
                    policies=r.count,
                    liability=result["liability"] * r.count,
                )
            )
        flows = pd.concat(schedules).groupby(level=0).sum().reset_index()
        flows["scenario"] = name
        annual.append(flows)
        value = flows.pv_loss.sum()
        if name == "Base":
            base = value
        rows.append(
            dict(
                scenario=name,
                liability=value,
                pv_profit=-value,
                delta_liability=value - base,
                delta_profit=base - value,
                expected_deaths=flows.deaths.sum(),
            )
        )
    seg = pd.DataFrame(segments)
    keys = ["age", "sex", "smoke", "face"]
    seg = seg.merge(
        seg.loc[seg.scenario == "Base", keys + ["liability"]].rename(
            columns={"liability": "base"}
        ),
        on=keys,
        validate="many_to_one",
    )
    seg["delta"] = seg.liability - seg.base
    return (
        pd.DataFrame(rows),
        pd.concat(annual, ignore_index=True),
        seg.sort_values(["scenario", "delta"], ascending=[True, False]),
    )


def tail(x):
    x = np.asarray(x, dtype=float)
    if x.ndim != 1 or len(x) < 2 or not np.isfinite(x).all():
        raise ValueError("Expected at least two finite losses")
    sd = x.std(ddof=1)
    q = np.quantile(x, [0.5, 0.9, 0.95], method="inverted_cdf")
    # Average worst 5% of mass, fractionally weighting the boundary order statistic.
    ordered = np.sort(x)[::-1]
    mass = len(x) / 20
    whole = int(mass)
    es = (ordered[:whole].sum() + (mass - whole) * ordered[whole]) / mass
    return dict(
        paths=len(x),
        mean=float(x.mean()),
        sd=float(sd),
        se_mean=float(sd / np.sqrt(len(x))),
        p50=float(q[0]),
        p90=float(q[1]),
        p95=float(q[2]),
        var95=float(q[2]),
        es95=float(es),
    )


def simulate(
    cohorts,
    basis,
    paths=5000,
    seed=SEED,
    systematic=True,
    share=SHARE,
    commission=COMMISSION,
):
    if not 2 <= paths <= 5000:
        raise ValueError("Choose 2–5,000 paths")
    validate_probabilities([share, commission], "treaty terms")
    rng_shock, rng_death, rng_lapse = [
        np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(3)
    ]
    # One persistent bounded shock for each driver and path, shared by every cohort.
    z = rng_shock.uniform(-1, 1, (paths, 4)) if systematic else np.zeros((paths, 4))
    qfactor = 1 + 0.25 * z[:, 0]
    lapse = LAPSE * (1 + 0.45 * z[:, 1])
    expense = 1 + 0.15 * z[:, 2]
    rates = RATE + 0.0125 * z[:, 3]
    probs = np.stack(
        [mortality(r.age, r.sex, r.smoke, basis) for r in cohorts.itertuples()]
    )
    validate_probabilities(probs * qfactor.max(), "stressed mortality")
    premium = cohorts.premium.to_numpy()
    face = cohorts.face.to_numpy()
    records = []
    for offset in range(0, paths, 128):
        idx = slice(offset, min(offset + 128, paths))
        size = len(qfactor[idx])
        active = np.tile(cohorts["count"].to_numpy(), (size, 1))
        loss = np.zeros(size)
        ceded_premium = np.zeros(size)
        recoveries = np.zeros(size)
        ndeaths = np.zeros(size, dtype=int)
        nlapses = np.zeros(size, dtype=int)
        for t in range(TERM):
            d = rng_death.binomial(active, qfactor[idx, None] * probs[:, t])
            l = rng_lapse.binomial(active - d, lapse[idx, None])
            v = (1 + rates[idx]) ** (-t)
            w = v / (1 + rates[idx])
            written = active @ premium
            benefit = d @ face
            death_count = d.sum(axis=1)
            loss += v * (
                active.sum(axis=1) * MAINTENANCE * expense[idx]
                - (1 - VARIABLE) * written
            )
            loss += w * (benefit + death_count * CLAIM_COST * expense[idx])
            ceded_premium += v * share * written
            recoveries += w * share * benefit
            active -= d + l
            ndeaths += death_count
            nlapses += l.sum(axis=1)
        records.append(
            pd.DataFrame(
                dict(
                    gross_loss=loss,
                    retained_loss=loss + ceded_premium * (1 - commission) - recoveries,
                    ceded_premium=ceded_premium,
                    commission=commission * ceded_premium,
                    recoveries=recoveries,
                    deaths=ndeaths,
                    lapses=nlapses,
                    expiries=active.sum(axis=1),
                )
            )
        )
    return pd.concat(records, ignore_index=True)
