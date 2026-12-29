import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from presentation import heading, kpis, cad, grid, chart


def money_m(value):
    return f"{'−' if value<0 else ''}${abs(value)/1e6:,.2f}m"


def portfolio_view(call):
    s = call("GET", "/v1/model-metrics")
    meta = s["metadata"]
    heading(
        "Portfolio risk",
        f"Synthetic book &nbsp; / &nbsp; {meta['policies']:,} term policies · CAD",
        "Compare sustained shocks with simulated lifetime losses, then price the tail protection from a quota-share treaty.",
    )
    stresses = pd.DataFrame(s["stresses"])
    worst = stresses.loc[stresses.delta_liability.idxmax()]
    base = stresses.loc[stresses.scenario == "Base"].iloc[0]
    t = pd.DataFrame(s["tails"]).set_index("treatment")
    kpis(
        [
            (
                "Base liability",
                money_m(base.liability),
                "After acquisition, before premium one",
            ),
            (
                "Gross 95% VaR",
                money_m(t.loc["gross_loss", "var95"]),
                f"95th percentile · {meta['paths']:,} study paths",
            ),
            (
                "Gross expected shortfall",
                money_m(t.loc["gross_loss", "es95"]),
                "Mean loss in the worst 5%",
            ),
        ]
    )
    stress_tab, treaty_tab = st.tabs(["Stress scenarios", "Simulation & reinsurance"])
    with stress_tab:
        a, b = st.columns([1.8, 1])
        with a.container(border=True):
            st.subheader("Change in portfolio liability")
            ranked = stresses[stresses.scenario != "Base"].sort_values(
                "delta_liability"
            )
            fig = go.Figure(
                go.Bar(
                    y=ranked.scenario,
                    x=ranked.delta_liability / 1e6,
                    orientation="h",
                    marker_color=[
                        "#b16a37" if x > 0 else "#29867e"
                        for x in ranked.delta_liability
                    ],
                    hovertemplate="%{y}<br>CAD %{x:+,.2f}m<extra></extra>",
                )
            )
            fig.update_xaxes(title="Change vs base · CAD millions")
            chart(fig, 385)
            st.caption(
                "Bars to the right increase the liability. The combined scenario applies several shocks at once."
            )
        with b.container(border=True):
            st.subheader("Largest adverse scenario")
            st.markdown(f"**{worst.scenario}**")
            st.html(
                f'<div class="brief-number">+{money_m(worst.delta_liability)}</div>'
            )
            st.write(
                f"The liability moves from {money_m(base.liability)} to {money_m(worst.liability)} with issued premiums held fixed."
            )
            st.divider()
            st.write(
                "The combined case raises mortality and expenses, slows lapses and lowers the discount rate."
            )
        with st.expander("Inspect scenario cash flows"):
            scenario = st.selectbox("Scenario", stresses.scenario)
            result = call(
                "POST",
                "/v1/stress-test",
                dict(policies=meta["policies"], seed=meta["seed"], scenario=scenario),
            )
            grid(result["annual"], "scenario_projection")
    with treaty_tab:
        st.subheader("How much tail risk does the treaty remove?")
        st.write(
            "Change the ceded share and commission. Each scenario uses the same deaths, lapses and discount rates for both outcomes."
        )
        a, b, c = st.columns(3)
        count = a.number_input(
            "Simulation paths", 20, 5000, int(meta["paths"]), step=20
        )
        share = b.slider("Ceded share (%)", 0, 100, 30)
        commission = c.slider("Commission on ceded premiums (%)", 0, 100, 12)
        result = call(
            "POST",
            "/v1/simulate",
            dict(
                policies=meta["policies"],
                paths=count,
                share=share / 100,
                commission=commission / 100,
                seed=meta["seed"],
            ),
        )
        g, n = result["gross"], result["retained"]
        kpis(
            [
                (
                    "Mean treaty cost",
                    money_m(n["mean"] - g["mean"]),
                    "Increase in average loss",
                ),
                (
                    "ES reduction",
                    money_m(g["es95"] - n["es95"]),
                    "Reduction in worst-5% average",
                ),
                (
                    "Retained expected shortfall",
                    money_m(n["es95"]),
                    f"At {share}% ceded share",
                ),
            ]
        )
        draws = pd.DataFrame(result["samples"])
        fig = go.Figure()
        for name, label in [
            ("gross_loss", "Gross loss"),
            ("retained_loss", "Retained loss"),
        ]:
            fig.add_histogram(x=draws[name] / 1e6, name=label, nbinsx=50, opacity=0.68)
        fig.update_layout(barmode="overlay")
        fig.update_xaxes(title="Lifetime present-value loss · CAD millions")
        fig.update_yaxes(title="Paths")
        fig.add_vline(
            x=g["var95"] / 1e6, line_dash="dash", annotation_text="Gross 95% VaR"
        )
        chart(fig, 355)
        st.caption(
            "Positive loss means discounted outflows exceeded premiums. Gross and retained results here use your selected treaty and path count."
        )
        with st.expander("Compare all simulation metrics"):
            pair = pd.DataFrame(
                [
                    dict(treatment=label, **row)
                    for label, row in [("Gross", g), ("Retained", n)]
                ]
            )
            grid(
                pair,
                "paired_tail_summary",
                pair[["treatment", "paths", "mean", "p50", "p90", "var95", "es95"]],
            )
