import json
from datetime import date
import pandas as pd
import plotly.express as px
import requests
import streamlit as st

API = "http://127.0.0.1:8765"
st.set_page_config(page_title="Canadian Life Risk", page_icon="◈", layout="wide")
st.markdown(
    """<style>.stApp{background:#f6f7f3}h1,h2,h3{letter-spacing:-.03em;color:#153b38}h1{font-family:Georgia,serif!important}section[data-testid=stSidebar]{background:#e5eeea}[data-testid=stMetric]{background:white;padding:12px 18px;border-top:3px solid #268277}</style>""",
    unsafe_allow_html=True,
)


def call(method, path, body=None):
    try:
        response = requests.request(method, API + path, json=body, timeout=90)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as err:
        detail = getattr(err, "response", None)
        st.error(
            detail.text[:500]
            if detail is not None
            else "The local API is unavailable. Start scripts/run_demo.sh."
        )
        st.stop()


def grid(rows, filename):
    frame = pd.DataFrame(rows)
    st.dataframe(frame, hide_index=True, width="stretch")
    st.download_button(
        "Export CSV",
        frame.to_csv(index=False),
        filename + ".csv",
        "text/csv",
        key="csv" + filename,
    )


def chart(fig):
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#f6f7f3",
        margin=dict(t=25, b=40, l=30, r=20),
        colorway=["#12665f", "#b55d31", "#536d8a", "#97759a"],
        legend_title_text="",
    )
    st.plotly_chart(fig, width="stretch")


def kpis(items):
    for col, (name, value) in zip(st.columns(len(items)), items):
        col.metric(name, value)


def cad(x):
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


health = call("GET", "/health")
st.sidebar.title("Canadian Life Risk")
section = st.sidebar.radio(
    "Workbench",
    [
        "Experience study",
        "Term pricing",
        "In-force valuation",
        "Portfolio risk",
        "Risk register",
    ],
)
st.sidebar.caption(f"CAD · Annual cash flows · v{health['version']}")
st.sidebar.caption(health["basis"])
st.sidebar.link_button("Local API reference", API + "/docs")
st.title(section)
if section == "Experience study":
    s = call("GET", "/v1/model-metrics")
    st.caption(s["metadata"]["observations"] + " · figures by policy count")
    d = pd.DataFrame(s["experience"])
    kpis(
        [
            ("Exposed policies", f"{d.exposure.sum():,.0f}"),
            ("Death terminations", f"{d.deaths.sum():,.1f}"),
            ("Aggregate A/E", f"{d.deaths.sum()/d.expected.sum():.3f}"),
        ]
    )
    sex = st.selectbox("Sex class", ["All", "Male", "Female"])
    if sex != "All":
        d = d[d.sex == (1 if sex == "Male" else 2)]
    d["class"] = (
        d.sex.map({1: "Male", 2: "Female"})
        + " · "
        + d.smoke.map({1: "smoker", 2: "non-smoker"})
    )
    chart(
        px.line(
            d,
            x="year",
            y="ae",
            color="class",
            markers=True,
            labels={"year": "Policy year starting", "ae": "Actual / expected deaths"},
            hover_data=["deaths", "exposure", "expected", "ae_low", "ae_high"],
        )
    )
    st.caption(
        "Count exposure and expected deaths use compatible CIA definitions in full mode. Intervals treat expected counts as fixed. Contributor company counts are unavailable."
    )
    views = st.tabs(
        ["Model comparison", "Source reconciliation", "Historical experience"]
    )
    with views[0]:
        st.subheader("Validation selection · " + s["selected"])
        grid(s["comparison"], "model_comparison")
        with st.expander("Splits and test calibration"):
            st.dataframe(s["splits"])
            st.dataframe(s["groups"])
    with views[1]:
        grid(s["qa"], "data_quality")
    with views[2]:
        grid(d, "observed_cells")
    st.link_button("Download technical report", API + "/v1/reports/actuarial-report")
elif section in ["Term pricing", "In-force valuation"]:
    st.caption("Synthetic single-life contract · " + health["basis"])
    a, b, c, d = st.columns(4)
    profile = dict(
        age=a.number_input("Issue age (nearest birthday)", 20, 65, 40),
        sex=b.selectbox("Sex", ["M", "F"]),
        smoke=c.selectbox("Smoking class", ["ns", "sm"]),
        face=d.number_input("Death benefit (CAD)", 50000, 2000000, 250000, step=25000),
    )
    r = call("POST", "/v1/quote", profile)
    if section == "In-force valuation":
        duration = st.slider("Completed policy years", 0, 20, 5)
        issued = st.number_input(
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
        scenario = st.selectbox(
            "Valuation scenario", scenarios, index=scenarios.index("Combined adverse")
        )
        contract = dict(**profile, duration=duration, issued=issued)
        base = call("POST", "/v1/valuation", contract)
        r = call("POST", "/v1/valuation", dict(**contract, scenario=scenario))
        kpis(
            [
                ("Base liability", cad(base["liability"])),
                ("Scenario liability", cad(r["liability"])),
                ("Change", cad(r["liability"] - base["liability"])),
            ]
        )
        st.caption(
            "Conditional on being active immediately before the next premium. Acquisition has already been paid."
        )
    else:
        kpis(
            [
                ("Annual gross premium", cad(r["premium"])),
                ("PV benefits", cad(r["pv_benefits"])),
                ("PV expected profit", cad(r["pv_profit"])),
            ]
        )
        st.caption(
            "Default inputs reproduce the worked case. Premiums and maintenance are due at the start of each active year. Death benefits are paid at year-end."
        )
    with st.expander("Assumptions and premium components"):
        st.json(r["assumptions"])
        st.dataframe(
            [
                {
                    k: r[k]
                    for k in [
                        "annuity",
                        "pv_benefits",
                        "pv_fixed",
                        "pv_variable",
                        "pv_premiums",
                        "pv_profit",
                    ]
                }
            ]
        )
    flows = pd.DataFrame(r["schedule"])
    if not flows.empty:
        chart(
            px.line(
                flows,
                x="year",
                y=["benefits", "premiums", "maintenance"],
                labels={"value": "Expected CAD", "year": "Policy year"},
            )
        )
        grid(flows, "contract_cashflows")
    else:
        st.info("The contract has expired. All remaining cash flows are zero.")
elif section == "Portfolio risk":
    s = call("GET", "/v1/model-metrics")
    st.caption(
        f"Synthetic portfolio · {s['metadata']['policies']:,} policies · {s['metadata']['paths']:,} lifetime paths · "
        + health["basis"]
    )
    t = pd.DataFrame(s["tails"])
    kpis(
        [
            ("Gross 95% VaR", cad(t.iloc[0].var95)),
            ("Gross expected shortfall", cad(t.iloc[0].es95)),
            ("Retained expected shortfall", cad(t.iloc[1].es95)),
        ]
    )
    grid(t, "paired_tail_summary")
    stress = pd.DataFrame(s["stresses"])
    chart(
        px.bar(
            stress.sort_values("delta_liability"),
            x="delta_liability",
            y="scenario",
            orientation="h",
            labels={
                "delta_liability": "Change in liability (CAD)",
                "scenario": "Stress",
            },
        )
    )
    with st.expander("Scenario cash flows"):
        scenario = st.selectbox("Scenario", stress.scenario)
        result = call(
            "POST",
            "/v1/stress-test",
            dict(
                policies=s["metadata"]["policies"],
                seed=s["metadata"]["seed"],
                scenario=scenario,
            ),
        )
        grid(result["annual"], "scenario_projection")
    st.subheader("Paired lifetime loss")
    a, b, c = st.columns(3)
    count = a.number_input(
        "Simulation paths", 20, 5000, int(s["metadata"]["paths"]), step=20
    )
    share = b.slider("Ceded share", 0.0, 1.0, 0.30)
    commission = c.slider("Commission on ceded premiums", 0.0, 1.0, 0.12)
    result = call(
        "POST",
        "/v1/simulate",
        dict(
            policies=s["metadata"]["policies"],
            paths=count,
            share=share,
            commission=commission,
            seed=s["metadata"]["seed"],
        ),
    )
    draws = pd.DataFrame(result["samples"])
    fig = px.histogram(
        draws,
        x=["gross_loss", "retained_loss"],
        barmode="overlay",
        opacity=0.6,
        nbins=55,
        labels={"value": "PV loss (CAD)"},
    )
    fig.add_vline(
        x=result["gross"]["var95"], line_dash="dash", annotation_text="Gross VaR"
    )
    chart(fig)
    kpis(
        [
            (
                "Mean treaty cost",
                cad(result["retained"]["mean"] - result["gross"]["mean"]),
            ),
            ("ES reduction", cad(result["gross"]["es95"] - result["retained"]["es95"])),
        ]
    )
    st.caption(
        "The insurer cedes the selected share of face claims and premiums, receives a premium commission and retains all expenses. Each path pairs identical deaths and lapses."
    )
    st.link_button("Download risk briefing", API + "/v1/reports/risk-briefing")
else:
    st.caption(
        "Fictional risk owners and controls · residual scores of 12 or above escalate"
    )
    risks = call("GET", "/v1/risks")
    actions = call("GET", "/v1/actions")
    as_of = st.date_input("Review as of", date(2026, 12, 28))
    summ = call("GET", "/v1/register-summary?as_of=" + str(as_of))
    kpis(
        [
            ("Open risks", summ["open_risks"]),
            ("Escalations", len(summ["escalate"])),
            ("Overdue actions", len(summ["overdue"])),
        ]
    )
    a, b = st.columns(2)
    stage = a.radio("Assessment", ["Residual", "Inherent"], horizontal=True)
    df = pd.DataFrame(risks)
    field = "residual_" if stage == "Residual" else ""
    if not df.empty:
        matrix = pd.crosstab(df[field + "likelihood"], df[field + "impact"]).reindex(
            index=range(1, 6), columns=range(1, 6), fill_value=0
        )
        chart(
            px.imshow(
                matrix,
                text_auto=True,
                color_continuous_scale="Teal",
                labels=dict(x="Impact", y="Likelihood", color="Risks"),
            )
        )
    state = b.selectbox("Action status", ["All", "Open", "In progress", "Closed"])
    grid(risks, "risk_register")
    grid(
        [x for x in actions if state == "All" or x["status"] == state], "action_tracker"
    )
    with st.expander("Update a risk or action"):
        kind = st.selectbox("Register", ["risks", "actions"])
        rows = risks if kind == "risks" else actions
        key = st.selectbox("Record", ["Create"] + [r["id"] for r in rows])
        template = next(
            (r for r in rows if r["id"] == key), rows[0].copy() if rows else {}
        )
        if key == "Create":
            template = dict(template, id="")
        entry = st.text_area(
            "Record fields (JSON)",
            json.dumps(template, indent=2),
            height=240,
            key=kind + key,
        )
        if st.button("Save record"):
            try:
                payload = json.loads(entry)
            except ValueError:
                st.error("Enter valid JSON.")
            else:
                if not isinstance(payload, dict):
                    st.error("Enter a JSON object.")
                else:
                    if key != "Create":
                        payload.pop("id", None)
                    call(
                        "POST" if key == "Create" else "PATCH",
                        "/v1/" + kind + ("" if key == "Create" else "/" + key),
                        payload,
                    )
                    st.rerun()
    st.subheader("Reporting snapshots")
    snaps = call("GET", "/v1/snapshots")
    a, b = st.columns(2)
    ids = [x["id"] for x in snaps]
    names = {x["id"]: x["name"] for x in snaps}
    if ids:
        old = a.selectbox("Earlier snapshot", ids, format_func=names.get)
        new = b.selectbox(
            "Later snapshot", ids, index=len(ids) - 1, format_func=names.get
        )
        st.json(
            call("GET", f"/v1/snapshots/compare?old={old}&new={new}"), expanded=False
        )
    name = st.text_input("New snapshot name")
    if st.button("Save snapshot", disabled=not name.strip()):
        call("POST", "/v1/snapshots", {"name": name})
        st.rerun()
    st.download_button(
        "Export review summary", json.dumps(summ, indent=2), "review-summary.json"
    )
