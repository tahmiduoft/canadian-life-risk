"""Read original annual CIA files. No joins or intermediate bulk CSV copies."""

import hashlib
import re
import sqlite3
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2

from .paths import DB, LOCAL, RAW, ROOT

KEY = "Year Sex Smoke PfdType PolTypGrp Base Par Size IssueAge PolYear AttdAge".split()
AMOUNTS = ["ExposCnt", "DthCnt", "ExpecCnt"]
GRAIN = ["year", "sex", "smoke", "age_band", "duration_band"]


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def audit_year(data, code, desc):
    if set(data.columns) != set(KEY + AMOUNTS):
        raise ValueError("unexpected count extract schema")
    if data[KEY].isna().any().any() or not (data.Year == int(code)).all():
        raise ValueError("missing key or wrong annual period")
    if not (data.AttdAge == data.IssueAge + data.PolYear - 1).all():
        raise ValueError("attained age identity failed")
    # The publisher inserts a decimal sentinel and its balancing row.
    if (
        not data.iloc[0][KEY].equals(data.iloc[1][KEY])
        or not (data.iloc[0][AMOUNTS] == 0.5).all()
    ):
        raise ValueError("unrecognized decimal sentinel")
    df = data.iloc[1:].copy()
    df.loc[df.index[0], AMOUNTS] += 0.5
    if df.duplicated(KEY).any():
        raise ValueError("unexpected duplicate source key")
    totals = df[AMOUNTS].sum()
    audit = dict(
        year=2000 + int(code[:2]), physical_rows=len(data), source_cells=len(df)
    )
    for field, label, value, tol in [
        ("rows", "Number of records", len(data), 0),
        ("exposure", "Total policies exposed", totals.ExposCnt, 0.51),
        ("deaths", "Total policies died", totals.DthCnt, 0.051),
        ("expected", "Total policies expected", totals.ExpecCnt, 0.02),
    ]:
        published = float(re.search(label + r": ([\d.]+)", desc).group(1))
        audit.update(
            {
                field + "_csv": float(value),
                field + "_published": published,
                field + "_difference": float(value - published),
            }
        )
        # Source exports round individual cells. Retain discrepancies in QA.
        audit[field + "_within_display_rounding"] = bool(abs(value - published) <= tol)
    eligible = (
        (df.PolTypGrp == 7)
        & (df.Base == 1)
        & df.Smoke.isin([1, 2])
        & df.Sex.isin([1, 2])
        & df.IssueAge.between(20, 65)
        & df.PolYear.between(1, 20)
    )
    chosen = df.loc[eligible].copy()
    missing = chosen[AMOUNTS].isna().any(axis=1)
    valid = (
        ~missing & (chosen.ExposCnt > 0) & (chosen.DthCnt >= 0) & (chosen.ExpecCnt > 0)
    )
    audit.update(
        outside_scope=int((~eligible).sum()),
        missing_or_suppressed=int(missing.sum()),
        nonpositive_exposure=int((chosen.ExposCnt <= 0).sum()),
        nonpositive_expected=int((chosen.ExpecCnt <= 0).sum()),
        negative_death_count=int((chosen.DthCnt < 0).sum()),
        excluded_invalid=int((~valid).sum()),
        eligible_cells=int(valid.sum()),
        all_missing=int(df[AMOUNTS].isna().any(axis=1).sum()),
    )
    for col in AMOUNTS:
        audit["excluded_" + col] = float(chosen.loc[~valid, col].sum())
    chosen = chosen.loc[valid].rename(
        columns=dict(
            Sex="sex",
            Smoke="smoke",
            ExposCnt="exposure",
            DthCnt="deaths",
            ExpecCnt="expected",
        )
    )
    chosen["age_band"] = chosen.AttdAge // 5 * 5
    chosen["duration_band"] = (chosen.PolYear - 1) // 5 * 5 + 1
    chosen["year"] = audit["year"]
    chosen["cells"] = 1
    measures = ["exposure", "deaths", "expected", "cells"]
    grouped = chosen.groupby(GRAIN, as_index=False)[measures].sum()
    if not np.allclose(grouped[measures].sum(), chosen[measures].sum(), rtol=1e-12):
        raise ValueError("analytical totals changed during aggregation")
    for col in measures:
        audit["included_" + col] = chosen[col].sum()
    return grouped, audit


def import_archive(archive=RAW / "experience.zip", database=DB):
    Path(database).parent.mkdir(parents=True, exist_ok=True)
    frames, audits = [], []
    with zipfile.ZipFile(archive) as z:
        # Product code 7 identifies T20 starting in 2011-12. Omit overlapping extracts.
        for year in range(11, 24):
            code = f"{year:02}{year+1:02}"
            name = "ILMSdb" + code
            data = pd.read_csv(
                z.open(name + ".csv"),
                usecols=KEY + AMOUNTS,
                na_values=["*", "..", "-", "S"],
            )
            desc = z.read(name + ".desc.txt").decode("cp1252")
            frame, audit = audit_year(data, code, desc)
            frames.append(frame)
            audits.append(audit)
    controls = pd.DataFrame(audits)
    if not controls.filter(like="_within_display_rounding").all().all():
        raise ValueError("Annual control totals exceed stated rounding tolerances")
    frame = pd.concat(frames, ignore_index=True)
    with sqlite3.connect(database) as con:
        con.executescript((ROOT / "sql/experience.sql").read_text())
        con.execute("DELETE FROM experience")
        con.executemany(
            "INSERT INTO experience VALUES (?,?,?,?,?,?,?,?,?)",
            frame.itertuples(index=False, name=None),
        )
        actual = con.execute(
            "SELECT sum(exposure),sum(deaths),sum(expected),sum(cells) FROM experience"
        ).fetchone()
        if not np.allclose(
            actual, frame[["exposure", "deaths", "expected", "cells"]].sum(), rtol=1e-12
        ):
            raise ValueError("database reconciliation failed")
    return controls


def interval(frame):
    frame = frame.copy()
    d, e = frame.deaths, frame.expected
    frame["ae"] = d / e
    frame["ae_low"] = np.where(d == 0, 0, chi2.ppf(0.025, 2 * d) / (2 * e))
    frame["ae_high"] = chi2.ppf(0.975, 2 * (d + 1)) / (2 * e)
    frame["raw_per_1000_exposed"] = 1000 * d / frame.exposure
    return frame


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--archive", type=Path, default=RAW / "experience.zip")
    args = p.parse_args()
    qa = import_archive(args.archive)
    qa.to_csv(LOCAL / "source_qa.csv", index=False)
    print(
        qa[
            [
                "year",
                "physical_rows",
                "eligible_cells",
                "rows_difference",
                "deaths_difference",
                "exposure_difference",
                "expected_difference",
            ]
        ].to_string(index=False)
    )
