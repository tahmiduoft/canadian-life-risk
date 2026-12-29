"""Observed experience and study-wide validation results."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from presentation import chart, grid, heading, kpis, period


def experience(study, mode):
    data = pd.DataFrame(study["experience"])
    first, last = data.year.min(), data.year.max()
    full = mode == "full"
    source = "Canadian Institute of Actuaries" if full else "Synthetic smoke fixture"
    heading(
        "Experience study",
        f"{source} &nbsp; / &nbsp; {period(first)} to {period(last)}",
        (
            "See how many term policies ended in death, how that compares with expected mortality, and where the experience varies by risk class."
            if full
            else "Explore illustrative count data and compare models on a synthetic fixture."
        ),
    )
    a, b = st.columns([3, 1], vertical_alignment="center")
    with b.popover("Filter experience", icon=":material/tune:", width="stretch"):
        sex = st.selectbox("Sex class", ["All", "Female", "Male"])
        smoking = st.selectbox("Smoking class", ["All", "Non-smoker", "Smoker"])
        st.caption(
            "Filters apply to the experience totals, trend and breakdown. Model scores use the full study."
        )
    if sex != "All":
        data = data[data.sex == (2 if sex == "Female" else 1)]
    if smoking != "All":
        data = data[data.smoke == (2 if smoking == "Non-smoker" else 1)]
    data = data.copy()
    data["class"] = (
        data.sex.map({1: "Male", 2: "Female"})
        + " · "
        + data.smoke.map({1: "smoker", 2: "non-smoker"})
    )
    a.caption(
        "Showing "
        + ("all sex classes" if sex == "All" else sex.lower())
        + " · "
        + ("all smoking classes" if smoking == "All" else smoking.lower())
        + f" · {data.year.nunique()} policy years"
    )
    annual = data.groupby("year", as_index=False)[
        ["deaths", "expected", "exposure"]
    ].sum()
    annual["ae"] = annual.deaths / annual.expected
    actual, expected = data.deaths.sum(), data.expected.sum()
    ratio = actual / expected
    kpis(
        [
            (
                "Policy exposure",
                f"{data.exposure.sum():,.0f}",
                "Count exposure across the period",
            ),
            (
                "Observed deaths",
                f"{actual:,.1f}".removesuffix(".0"),
                "Policies terminated by death",
            ),
            (
                "Expected deaths",
                f"{expected:,.1f}",
                "Historical CIA2014 basis" if full else "Synthetic expected basis",
            ),
            ("Aggregate A/E", f"{ratio:.1%}", "Observed ÷ expected deaths"),
        ]
    )
    left, right = st.columns([2.15, 1], gap="medium")
    with left.container(border=True):
        st.subheader("Mortality against expectation")
        split = st.segmented_control(
            "Trend detail",
            ["Combined", "By risk class"],
            default="Combined",
            label_visibility="collapsed",
            selection_mode="single",
        )
        series = (
            [("Selected policies", annual)]
            if split != "By risk class"
            else data.groupby("class", sort=True)
        )
        fig = go.Figure()
        if split != "By risk class":
            fig.add_scatter(
                x=annual.year,
                y=[1] * len(annual),
                mode="lines",
                line=dict(width=0),
                showlegend=False,
                hoverinfo="skip",
            )
        for i, (label, frame) in enumerate(series):
            fig.add_scatter(
                x=frame.year,
                y=frame.ae,
                mode="lines+markers",
                name=label,
                fill="tonexty" if split != "By risk class" else None,
                fillcolor="rgba(38,151,130,.13)",
                line=dict(width=3, dash=["solid", "dot", "dash", "dashdot"][i]),
                marker=dict(
                    size=7, symbol=["circle", "diamond", "square", "triangle-up"][i]
                ),
                customdata=frame[["deaths", "expected", "exposure"]],
                hovertemplate="%{x} policy year · %{y:.1%} A/E<br>%{customdata[0]:,.1f} observed · %{customdata[1]:,.1f} expected<br>%{customdata[2]:,.0f} exposure<extra>%{fullData.name}</extra>",
            )
        fig.add_hline(
            y=1,
            line_dash="dash",
            line_color="#788b85",
            annotation_text="100% expected",
            annotation_position="top left",
        )
        fig.update_layout(showlegend=split == "By risk class")
        fig.update_yaxes(tickformat=".0%", title="Actual / expected")
        fig.update_xaxes(tickformat="d", dtick=2, title="Policy year starting")
        chart(fig, 315 if split != "By risk class" else 385)
        st.caption(
            "Each point is the sum of observed deaths divided by the sum expected in that year. Hover for counts and exposure."
        )
    with right.container(border=True):
        last_row = annual.iloc[-1]
        gap = actual - expected
        st.subheader("What the counts say")
        direction = "below" if gap < 0 else "above" if gap > 0 else "at"
        st.html(f'<div class="brief-number">{abs(1-ratio):.1%} {direction}</div>')
        st.write(
            f"Across the selected policies, {actual:,.1f} deaths were observed against {expected:,.1f} expected over the study period."
        )
        st.divider()
        st.markdown(f"**Latest year · {period(last_row.year)}**")
        st.write(
            f"{last_row.deaths:,.1f} observed deaths against {last_row.expected:,.1f} expected, giving an A/E of {last_row.ae:.1%}."
        )
        st.caption(
            "A/E of 100% means the counts agree. Smaller groups can fluctuate substantially from year to year."
        )
    tabs = st.tabs(["Risk classes", "Model validation", "Source checks"])
    with tabs[0]:
        st.subheader("Where the exposure sits")
        groups = (
            data.groupby("class", as_index=False)[["exposure", "deaths", "expected"]]
            .sum()
            .sort_values("exposure", ascending=False)
        )
        groups["Exposure share"] = groups.exposure / groups.exposure.sum()
        groups["Actual / expected"] = groups.deaths / groups.expected
        fmt = {
            k: st.column_config.NumberColumn(k, format="percent")
            for k in ["Exposure share", "Actual / expected"]
        }
        st.dataframe(
            groups.rename(
                columns={
                    "class": "Risk class",
                    "deaths": "Observed deaths",
                    "exposure": "Policy exposure",
                    "expected": "Expected deaths",
                }
            ),
            hide_index=True,
            column_config=fmt,
            width="stretch",
        )
        with st.expander("Annual counts and uncertainty intervals"):
            st.caption(
                "The approximate 95% intervals treat expected counts as fixed. Count exposure can include several policies on the same life."
            )
            grid(
                data,
                "observed_cells",
                data[
                    [
                        "year",
                        "class",
                        "exposure",
                        "deaths",
                        "expected",
                        "ae",
                        "ae_low",
                        "ae_high",
                    ]
                ],
            )
    with tabs[1]:
        st.subheader("Which model held up?")
        m = pd.DataFrame(study["comparison"])
        winner = study["selected"]
        test = m[(m.split == "test") & (m.model == winner)].iloc[0]
        st.write(
            f"**{winner}** was selected using validation years. On the held-out years it predicted **{test.predicted:,.1f} deaths** against **{test.deaths:,.1f} observed**. All models were scored on the same {int(test.cells)} test cells."
        )
        stage = st.selectbox(
            "Comparison period",
            ["test", "validation", "train"],
            format_func={
                "test": "Held-out test",
                "validation": "Validation",
                "train": "Training",
            }.get,
        )
        scores = m[m.split == stage].sort_values("count_deviance")
        st.caption(
            "Lower count deviance means a closer fit to the observed counts. The chosen model is fixed before test evaluation."
        )
        grid(
            m,
            "model_comparison",
            scores[
                [
                    "model",
                    "deaths",
                    "predicted",
                    "ae",
                    "count_deviance",
                    "weighted_rate_mae_per_1000",
                ]
            ],
        )
        with st.expander("Study splits and held-out calibration"):
            grid(study["splits"], "study_splits")
            grid(study["groups"], "class_calibration")
    with tabs[2]:
        st.subheader("From source records to usable observations")
        qa = pd.DataFrame(study["qa"])
        if full:
            st.write(
                f"The import checked **{qa.physical_rows.sum():,} annual source records**. After restricting the study to eligible base T20 coverage, {qa.excluded_invalid.sum():,} in-scope cells failed data checks. The analysis retained {qa.eligible_cells.sum():,} contributing cells."
            )
            st.caption(
                "Each annual file is checked against its published row, exposure, death and expected-death controls. Source differences are retained in the download."
            )
            grid(
                qa,
                "data_quality",
                qa[
                    [
                        "year",
                        "physical_rows",
                        "eligible_cells",
                        "excluded_invalid",
                        "deaths_difference",
                        "exposure_difference",
                    ]
                ],
            )
        else:
            st.write(
                "These rows are generated specifically for the offline demonstration."
            )
            grid(qa, "data_quality")
