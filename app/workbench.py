import json
from datetime import date
import pandas as pd
import plotly.express as px
import requests
import streamlit as st

from experience_view import experience
from policy_view import policy_view
from portfolio_view import portfolio_view
from presentation import cad, chart, grid, heading, kpis, shell

API = "http://127.0.0.1:8765"
st.set_page_config(page_title="Canadian Life Risk", page_icon="◈", layout="wide")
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


section = shell(API)
health = call("GET", "/health")
if section == "Experience study":
    experience(call("GET", "/v1/model-metrics"), health["mode"])
elif section in ["Term pricing","In-force valuation"]:
    policy_view(section,health,call)
elif section=="Portfolio risk":
    portfolio_view(call)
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
