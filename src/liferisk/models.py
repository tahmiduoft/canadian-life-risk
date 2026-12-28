"""Pre-specified historical comparison. Count offsets apply in every split."""

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.special import xlogy


def split(year):
    return np.select(
        [year <= 2018, year <= 2021], ["train", "validation"], default="test"
    )


def features(frame):
    return pd.DataFrame(
        {
            "constant": 1.0,
            "age_decades": (frame.age_band - 45) / 10,
            "male": (frame.sex == 1).astype(float),
            "smoker": (frame.smoke == 1).astype(float),
            "duration_block": (frame.duration_band - 1) / 5,
        },
        index=frame.index,
    )


def metrics(data, prediction):
    y, e, p = (
        data.deaths.to_numpy(),
        data.exposure.to_numpy(),
        np.asarray(prediction, dtype=float),
    )
    if len(p) != len(y) or not np.isfinite(p).all() or np.any(p <= 0):
        raise ValueError("Expected positive finite predicted counts on same cells")
    return dict(
        cells=len(y),
        deaths=y.sum(),
        exposure=e.sum(),
        predicted=p.sum(),
        ae=y.sum() / p.sum(),
        count_deviance=2 * np.sum(xlogy(y, y / p) - y + p),
        bias_deaths=(p - y).sum(),
        weighted_rate_mae_per_1000=1000 * np.abs(p - y).sum() / e.sum(),
    )


def compare(frame):
    frame = frame.reset_index(drop=True)
    periods = split(frame.year)
    X = features(frame)
    train = periods == "train"
    offset = np.log(frame.expected)
    glm = sm.GLM(
        frame.deaths[train],
        X[train],
        family=sm.families.Poisson(),
        offset=offset[train],
    ).fit()
    predictions = {
        "CIA2014": frame.expected.to_numpy(),
        "Flat": (
            frame.exposure * (frame.deaths[train].sum() / frame.exposure[train].sum())
        ).to_numpy(),
        "GLM": np.asarray(glm.predict(X, offset=offset)),
    }
    importance = {}
    try:
        import xgboost as xgb
    except Exception as err:
        if (
            not isinstance(err, (ImportError, OSError))
            and type(err).__name__ != "XGBoostError"
        ):
            raise
        xgb = None
        importance = {"unavailable": type(err).__name__}
    if xgb is not None:

        def matrix(mask, margin):
            return xgb.DMatrix(
                X.loc[mask].drop(columns="constant"),
                label=frame.deaths[mask],
                base_margin=margin,
                nthread=1,
            )

        tree = xgb.train(
            dict(
                objective="count:poisson",
                eta=0.08,
                max_depth=2,
                min_child_weight=10,
                nthread=1,
                seed=41,
            ),
            matrix(train, offset[train]),
            num_boost_round=60,
        )
        all_rows = np.ones(len(frame), bool)
        predictions["XGBoost"] = tree.predict(matrix(all_rows, offset))
        if not np.allclose(
            tree.predict(matrix(all_rows, offset + np.log(2))),
            2 * predictions["XGBoost"],
            rtol=1e-5,
        ):
            raise ValueError("Prediction fails the doubled-offset check")
        importance = tree.get_score(importance_type="gain")
    rows, groups = [], []
    # Lock selection before generating test scores. Simpler model wins within 1% of best deviance.
    for period in ("validation", "test", "train"):
        mask = periods == period
        for name, p in predictions.items():
            rows.append(dict(model=name, split=period, **metrics(frame[mask], p[mask])))
            if period == "test":
                for (sex, smoke), g in frame[mask].groupby(["sex", "smoke"]):
                    groups.append(
                        dict(model=name, sex=sex, smoke=smoke, **metrics(g, p[g.index]))
                    )
        if period == "validation":
            candidates = sorted(
                rows,
                key=lambda r: ["Flat", "CIA2014", "GLM", "XGBoost"].index(r["model"]),
            )
            minimum = min(r["count_deviance"] for r in rows)
            winner = next(
                r["model"] for r in candidates if r["count_deviance"] <= minimum * 1.01
            )
    return (
        pd.DataFrame(rows),
        pd.DataFrame(groups),
        dict(
            selected=winner,
            glm_log_relativities=glm.params.to_dict(),
            tree_gain=importance,
        ),
    )
