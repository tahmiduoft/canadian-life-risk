"""Build a complete, portable result set. Original CIA inputs stay local."""

import argparse, json, platform, resource, sqlite3, time
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd

from .actuarial import basis_name, policy
from .experience import import_archive, interval
from .models import compare, split
from .paths import DB, LOCAL, OUTPUT, ROOT
from .portfolio import book, simulate, stress, tail, SEED
from .register import connection, seed_register, summary


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def run(mode, seed=SEED):
    destination = OUTPUT if mode == "full" else ROOT / "outputs/smoke"
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".study-") as folder:
        staged = Path(folder)
        build(staged, mode, seed)
        reports = ROOT / "report" if mode == "full" else destination / "report"
        reports.mkdir(parents=True, exist_ok=True)
        for report in sorted((staged / "report").glob("*.html")):
            report.replace(reports / report.name)
        # Publish only a successful run; each replacement is atomic.
        for file in sorted(
            staged.iterdir(), key=lambda f: (f.name == "run.json", f.name)
        ):
            if file.is_file():
                file.replace(destination / file.name)


def build(out, mode, seed):
    start = time.perf_counter()
    full = mode == "full"
    if full:
        qa = import_archive()
        qa.to_csv(out / "source_qa.csv", index=False)
        if not qa.filter(like="_within_display_rounding").all().all():
            raise ValueError("Annual control totals exceed stated rounding tolerances")
        with sqlite3.connect(DB) as c:
            frame = pd.read_sql("SELECT * FROM experience", c)
            dist = pd.read_sql("SELECT * FROM experience_by_class", c)
        provenance = "Observed CIA base T20 count experience"
        basis = "cia"
    else:
        frame = pd.read_csv(ROOT / "data/fixtures/synthetic_cells.csv")
        dist = frame.groupby(["year", "sex", "smoke"], as_index=False)[
            ["exposure", "deaths", "expected", "cells"]
        ].sum()
        provenance = "Synthetic smoke fixture"
        basis = "demo"
        pd.DataFrame(
            [dict(physical_rows=len(frame), eligible_cells=len(frame))]
        ).to_csv(out / "source_qa.csv", index=False)
    m, g, selection = compare(frame)
    if not full:
        for table in (m, g):
            table["model"] = table.model.replace({"CIA2014": "Fixture expected"})
        if selection["selected"] == "CIA2014":
            selection["selected"] = "Fixture expected"
    for key in ("age_band", "duration_band"):
        agg = frame.groupby(["year", key], as_index=False)[
            ["cells", "deaths", "expected", "exposure"]
        ].sum()
        interval(agg).to_csv(out / ("experience_by_" + key + ".csv"), index=False)
    for name, data in [
        ("model_metrics", m),
        ("test_calibration", g),
        ("experience_by_class", interval(dist)),
    ]:
        data.to_csv(out / (name + ".csv"), index=False)
    split_stats = frame.assign(split=split(frame.year)).groupby("split")
    support = split_stats.agg(
        start_year=("year", "min"),
        end_year=("year", "max"),
        model_cells=("year", "size"),
        source_cells=("cells", "sum"),
        exposure=("exposure", "sum"),
        deaths=("deaths", "sum"),
        expected=("expected", "sum"),
        cells_under_5_expected=("expected", lambda s: int((s < 5).sum())),
    )
    support.to_csv(out / "split_support.csv")
    write_json(out / "selection.json", selection)
    n, paths = (10000, 5000) if full else (400, 200)
    policies, cohorts = book(n, basis, seed)
    policies.to_csv(out / "synthetic_policies.csv", index=False)
    cohorts.to_csv(out / "synthetic_cohorts.csv", index=False)
    stresses, annual, segments = stress(cohorts, basis)
    for name, table in [
        ("stresses", stresses),
        ("scenario_cashflows", annual),
        ("segment_sensitivity", segments),
    ]:
        table.to_csv(out / (name + ".csv"), index=False)
    paths_frame = simulate(cohorts, basis, paths, seed)
    independent = simulate(cohorts, basis, paths, seed + 1, systematic=False)
    control = tail(independent.gross_loss)
    analytical = stresses.iloc[0].liability
    control.update(
        analytical=analytical,
        z_score=(control["mean"] - analytical) / control["se_mean"],
    )
    if abs(control["z_score"]) > 4:
        raise ValueError("No-shock mean outside four Monte Carlo standard errors")
    write_json(out / "simulation_control.json", control)
    paths_frame.to_csv(out / "simulation_paths.csv", index=False)
    tails = pd.DataFrame(
        [
            dict(treatment=k, **tail(paths_frame[k]))
            for k in ["gross_loss", "retained_loss"]
        ]
    )
    tails.to_csv(out / "tail_metrics.csv", index=False)
    pd.DataFrame(
        [
            dict(treatment=k, **tail(paths_frame[k][:p]))
            for k in ["gross_loss", "retained_loss"]
            for p in sorted(set([paths // 4, paths // 2, paths]))
        ]
    ).to_csv(out / "convergence.csv", index=False)
    dif = paths_frame.retained_loss - paths_frame.gross_loss
    write_json(
        out / "treaty.json",
        dict(
            paired_mean_cost=dif.mean(),
            se_cost=dif.std() / np.sqrt(paths),
            mean_ceded_premium=paths_frame.ceded_premium.mean(),
            mean_commission=paths_frame.commission.mean(),
            mean_recoveries=paths_frame.recoveries.mean(),
            es_reduction=tails.iloc[0].es95 - tails.iloc[1].es95,
        ),
    )
    quote, qs = policy(40, "M", "ns", 250000, basis)
    val, vs = policy(40, "M", "ns", 250000, basis, 5, quote["premium"])
    write_json(out / "worked.json", dict(quote=quote, valuation=val))
    # Local schedules include the source probabilities. Do not distribute a rate extract.
    schedules = LOCAL / mode
    schedules.mkdir(parents=True, exist_ok=True)
    qs.to_csv(schedules / "worked_quote.csv", index=False)
    vs.to_csv(schedules / "worked_valuation.csv", index=False)
    qs.drop(columns="q").to_csv(out / "worked_cashflows.csv", index=False)
    seed_register()
    with connection() as c:
        row = c.execute(
            "SELECT payload FROM snapshots WHERE name=? ORDER BY id LIMIT 1",
            ("December review",),
        ).fetchone()
        if row is None:
            raise ValueError("December reference snapshot missing")
        reference = json.loads(row[0])
        risks, actions = reference["risks"], reference["actions"]
    for r in risks:
        r["inherent_score"] = r["likelihood"] * r["impact"]
        r["residual_score"] = r["residual_likelihood"] * r["residual_impact"]
    pd.DataFrame(risks).to_csv(out / "risk_register.csv", index=False)
    pd.DataFrame(actions).to_csv(out / "actions.csv", index=False)
    write_json(out / "risk_review.json", summary(risks, actions, date(2026, 12, 28)))
    meta = dict(
        mode=mode,
        seed=seed,
        observations=provenance,
        portfolio="Synthetic at-issue 20-year term",
        basis=basis_name(basis),
        policies=n,
        paths=paths,
        cohorts=len(cohorts),
        currency="CAD",
        platform=f"{platform.system()} {platform.mac_ver()[0]} {platform.machine()}",
        python=platform.python_version(),
        elapsed_analysis_seconds=time.perf_counter() - start,
        process_peak_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        / (1024**2 if platform.system() == "Darwin" else 1024),
    )
    write_json(out / "run.json", meta)
    from .reporting import render

    render(out, out / "report")
    from .drafts import evaluate

    write_json(out / "draft_evaluation.json", evaluate())
    meta["elapsed_with_reports_seconds"] = time.perf_counter() - start
    meta["process_peak_mib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        1024**2 if platform.system() == "Darwin" else 1024
    )
    write_json(out / "run.json", meta)
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["full", "smoke"], default="full")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    run(args.mode, args.seed)
