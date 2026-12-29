import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from presentation import heading, kpis, cad, grid, chart


def policy_view(section, health, call):
    valuation = section == "In-force valuation"
    heading(
        section,
        "Synthetic policy &nbsp; / &nbsp; 20-year term · CAD",
        (
            "Measure the present value of the remaining contract, conditional on the policy still being active."
            if valuation
            else "Price a level annual premium and trace how it funds benefits, expenses and the target profit over the contract."
        ),
    )
    with st.container(border=True):
        st.subheader("Contract details")
        a, b, c, d = st.columns(4)
        profile = dict(
            age=a.number_input("Issue age (nearest birthday)", 20, 65, 40),
            sex=b.selectbox(
                "Sex", ["M", "F"], format_func={"M": "Male", "F": "Female"}.get
            ),
            smoke=c.selectbox(
                "Smoking class",
                ["ns", "sm"],
                format_func={"ns": "Non-smoker", "sm": "Smoker"}.get,
            ),
            face=d.number_input(
                "Death benefit (CAD)", 50000, 2000000, 250000, step=25000
            ),
        )
        r = call("POST", "/v1/quote", profile)
        if valuation:
            a, b, c = st.columns(3)
            duration = a.slider("Completed policy years", 0, 20, 5)
            issued = b.number_input(
                "Issued annual premium (CAD)",
                0.0,
                2000000.0,
                value=r["premium"],
                format="%.4f",
                key="issued" + str(tuple(profile.values())),
            )
            scenarios = [
                s["scenario"] for s in call("GET", "/v1/model-metrics")["stresses"]
            ]
            scenario = c.selectbox(
                "Valuation scenario",
                scenarios,
                index=scenarios.index("Combined adverse"),
            )
            contract = dict(**profile, duration=duration, issued=issued)
            base = call("POST", "/v1/valuation", contract)
            r = call("POST", "/v1/valuation", dict(**contract, scenario=scenario))
    if valuation:
        kpis(
            [
                ("Base liability", cad(base["liability"]), "Before the next premium"),
                ("Scenario liability", cad(r["liability"]), scenario),
                (
                    "Change",
                    cad(r["liability"] - base["liability"]),
                    "Scenario less base",
                ),
            ]
        )
    else:
        kpis(
            [
                (
                    "Annual gross premium",
                    cad(r["premium"]),
                    "Payable while the policy is active",
                ),
                (
                    "PV benefits",
                    cad(r["pv_benefits"]),
                    "Discounted expected death claims",
                ),
                (
                    "PV expected profit",
                    cad(r["pv_profit"]),
                    f"{r['assumptions']['target_at_issue']:.0%} of premium present value",
                ),
            ]
        )
    flows = pd.DataFrame(r["schedule"])
    if flows.empty:
        st.info("The contract has expired. All remaining cash flows are zero.")
        return
    a, b = st.columns([1.85, 1], gap="medium")
    with a.container(border=True):
        st.subheader("Expected annual cash flows")
        fig = go.Figure()
        for key, label, style in [
            ("benefits", "Death benefits", "solid"),
            ("premiums", "Premiums", "dash"),
            ("maintenance", "Maintenance", "dot"),
        ]:
            fig.add_scatter(
                x=flows.year,
                y=flows[key],
                name=label,
                line=dict(width=3, dash=style),
                hovertemplate="Year %{x} · CAD %{y:,.2f}<extra>%{fullData.name}</extra>",
            )
        fig.update_yaxes(title="Expected CAD", rangemode="tozero")
        fig.update_xaxes(title="Policy year", dtick=2)
        chart(fig, 340)
        st.caption(
            "Cash flows reflect the probability of remaining in force. Each active policy pays the same contractual premium."
        )
    with b.container(border=True):
        st.subheader(
            "How the liability is built" if valuation else "Where the premium goes"
        )
        if valuation:
            st.write(
                f"At duration {duration}, {20-duration} years remain. From projected outflows, subtract {cad(r['pv_premiums'])} of remaining premium income. Acquisition was paid at issue."
            )
        else:
            st.write(
                f"Over the term, premium income has a present value of **{cad(r['pv_premiums'])}**. The amounts below use the same valuation date."
            )
        parts = {
            "Death benefits": r["pv_benefits"],
            "Fixed expenses": r["pv_fixed"],
            "Premium-related expenses": r["pv_variable"],
        }
        if not valuation:
            parts["Profit provision"] = r["pv_profit"]
        for label, value in parts.items():
            l, h = st.columns([1.8, 1])
            l.write(label)
            h.markdown(f"**{cad(value)}**")
    with st.expander("Mortality, discount and expense assumptions"):
        v = r["assumptions"]
        st.write(
            f"**{health['basis']}** · Mortality multiplier {v['mortality_multiplier']:.2f}×. Discount at {v['annual_discount']:.2%} a year. Apply {v['lapse_survivors']:.1%} lapse to survivors after deaths."
        )
        st.write(
            f"Maintenance starts at {cad(v['maintenance'])} per active year. A death adds {cad(v['claim'])} of claim expense. Annual fixed expense growth is {v['annual_expense_growth']:.1%}. Premium-related expenses are {v['variable']:.1%} of collections."
        )
    with st.expander("Inspect and export the annual schedule"):
        grid(
            flows,
            "contract_cashflows",
            flows[
                [
                    "year",
                    "attained_age",
                    "in_force",
                    "deaths",
                    "premiums",
                    "benefits",
                    "maintenance",
                    "pv_loss",
                ]
            ],
        )
