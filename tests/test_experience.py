import sqlite3
import zipfile
import numpy as np
import pandas as pd
import pytest
from liferisk.experience import KEY, AMOUNTS, audit_year, import_archive, interval
from liferisk.models import compare, features, metrics, split
from liferisk.paths import DB, ROOT, OUTPUT


def source():
    # First pair encodes one cell with count exposure 20, zero deaths and .1 expected.
    key = [2324, 1, 1, 1, 7, 1, 0, 2, 40, 1, 40]
    rows = [key + [0.5, 0.5, 0.5], key + [19.5, -0.5, -0.4]]
    for age, values in [(41, [80, 2, 0.5]), (42, [0, 0, 0]), (43, [10, np.nan, 0.1])]:
        rows.append(key[:8] + [age, 1, age] + values)
    return pd.DataFrame(rows, columns=KEY + AMOUNTS)


DESC = "Number of records: 5\nTotal policies exposed: 110\nTotal policies died: 2\nTotal policies expected: 0.7"


def test_sentinel_missing_zero_and_weighted_ae():
    g, qa = audit_year(source(), "2324", DESC)
    assert qa["physical_rows"] == 5 and qa["source_cells"] == 4
    assert qa["nonpositive_exposure"] == 1 and qa["missing_or_suppressed"] == 1
    assert qa["included_exposure"] == 100 and qa["included_deaths"] == 2
    assert qa["excluded_invalid"] == 2 and qa["rows_difference"] == 0
    assert interval(g).ae.iloc[0] == pytest.approx(2 / 0.6)


@pytest.mark.parametrize(
    "change", ["duplicate", "wrong year", "missing column", "age mismatch", "sentinel"]
)
def test_reject_invalid_source(change):
    d = source()
    if change == "duplicate":
        d = pd.concat([d, d.iloc[[2]]], ignore_index=True)
    if change == "wrong year":
        d.loc[3, "Year"] = 2223
    if change == "missing column":
        d = d.drop(columns="Sex")
    if change == "age mismatch":
        d.loc[2, "AttdAge"] = 80
    if change == "sentinel":
        d.loc[0, "ExposCnt"] = 1
    with pytest.raises(ValueError):
        audit_year(d, "2324", DESC)


def test_sql_primary_key_and_aggregation():
    frame, _ = audit_year(source(), "2324", DESC)
    with sqlite3.connect(":memory:") as c:
        c.executescript((ROOT / "sql/experience.sql").read_text())
        row = next(frame.itertuples(index=False, name=None))
        c.execute("INSERT INTO experience VALUES (?,?,?,?,?,?,?,?,?)", row)
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("INSERT INTO experience VALUES (?,?,?,?,?,?,?,?,?)", row)
        assert c.execute("SELECT ae FROM experience_by_class").fetchone()[
            0
        ] == pytest.approx(2 / 0.6)


@pytest.mark.skipif(not DB.exists(), reason="full import needed")
def test_actual_sql_and_source_controls():
    with sqlite3.connect(DB) as c:
        if not c.execute(
            "select count(*) from sqlite_master where name='experience'"
        ).fetchone()[0]:
            pytest.skip("requires full study")
        total = c.execute(
            "select sum(exposure),sum(deaths),sum(expected),sum(cells) from experience"
        ).fetchone()
    qa = pd.read_csv(OUTPUT / "source_qa.csv")
    assert len(qa) == 13 and qa.filter(like="within_display_rounding").all().all()
    assert (qa.physical_rows == qa.source_cells + 1).all()
    assert (
        qa.source_cells == qa.outside_scope + qa.excluded_invalid + qa.eligible_cells
    ).all()
    np.testing.assert_allclose(
        total,
        qa[
            [
                "included_exposure",
                "included_deaths",
                "included_expected",
                "included_cells",
            ]
        ].sum(),
        rtol=1e-12,
    )


def test_split_and_leakage():
    d = pd.read_csv(ROOT / "data/fixtures/synthetic_cells.csv")
    assert split(np.array([2018, 2019, 2021, 2022])).tolist() == [
        "train",
        "validation",
        "validation",
        "test",
    ]
    a = features(d)
    modified = d.copy()
    modified.loc[modified.year >= 2022, "deaths"] += 100
    pd.testing.assert_frame_equal(a, features(modified))
    m, _, info = compare(d)
    n, _, again = compare(modified)
    assert info == again
    pd.testing.assert_frame_equal(m.query("split!='test'"), n.query("split!='test'"))
    assert (
        m.groupby("split")[["exposure", "cells", "deaths"]].nunique().max().max() == 1
    )
    assert np.isfinite(m.predicted).all() and (m.predicted > 0).all()


def test_offset_and_metric_arithmetic():
    import statsmodels.api as sm

    d = pd.DataFrame(dict(exposure=[10, 20, 30, 40], deaths=[1, 2, 3, 5]))
    fit = sm.GLM(
        d.deaths,
        np.ones((4, 1)),
        offset=np.log(d.exposure),
        family=sm.families.Poisson(),
    ).fit()
    pred = fit.predict(np.ones((2, 1)), offset=np.log([100, 200]))
    assert pred[1] == pytest.approx(2 * pred[0])
    x = metrics(d, np.array([1, 2, 3, 4]))
    assert (
        x["ae"] == 1.1
        and x["bias_deaths"] == -1
        and x["weighted_rate_mae_per_1000"] == 10
    )
    assert x["count_deviance"] == pytest.approx(2 * (5 * np.log(5 / 4) - 1))


def test_poisson_tree_controlled_base_margin():
    import xgboost as xgb

    X = np.zeros((4, 1))
    e = np.array([50, 100, 200, 400])
    train = xgb.DMatrix(X, label=[1, 4, 7, 8], base_margin=np.log(e * 0.02), nthread=1)
    t = xgb.train(
        {"objective": "count:poisson", "max_depth": 1, "nthread": 1}, train, 5
    )
    p = t.predict(
        xgb.DMatrix(np.zeros((2, 1)), base_margin=np.log([1.0, 2.0]), nthread=1)
    )
    assert p[1] == pytest.approx(2 * p[0], rel=1e-5)


def test_failed_source_controls_preserve_previous_import(tmp_path):
    database = tmp_path / "workbench.sqlite"
    archive = tmp_path / "experience.zip"
    with sqlite3.connect(database) as con:
        con.executescript((ROOT / "sql/experience.sql").read_text())
        con.execute("INSERT INTO experience VALUES (2001,1,1,40,1,100,2,.6,1)")
    with zipfile.ZipFile(archive, "w") as z:
        for year in range(11, 24):
            code = f"{year:02}{year+1:02}"
            frame = source().assign(Year=int(code))
            z.writestr("ILMSdb" + code + ".csv", frame.to_csv(index=False))
            desc = DESC if year < 23 else DESC.replace("died: 2", "died: 8")
            z.writestr("ILMSdb" + code + ".desc.txt", desc)
    with pytest.raises(ValueError, match="control totals"):
        import_archive(archive, database)
    with sqlite3.connect(database) as con:
        assert con.execute("SELECT year,deaths FROM experience").fetchall() == [
            (2001, 2)
        ]
