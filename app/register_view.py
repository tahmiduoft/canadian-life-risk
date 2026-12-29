from datetime import date
import json

import pandas as pd
import plotly.express as px
import streamlit as st

from presentation import chart, grid, heading, kpis


def edit_record(call, risks, actions, scenarios):
    with st.expander("Update a risk or action"):
        kind = st.selectbox(
            "Register",
            ["risks", "actions"],
            format_func={"risks": "Risk register", "actions": "Action tracker"}.get,
        )
        rows = risks if kind == "risks" else actions
        key = st.selectbox(
            "Record", ["Create"] + [r["id"] for r in rows], key="record_" + kind
        )
        item = next((r for r in rows if r["id"] == key), {})
        with st.form(f"edit_{kind}_{key}"):
            payload = {}
            if key == "Create":
                payload["id"] = st.text_input("New record ID", max_chars=40)

            def choice(label, field, values):
                value = item.get(field)
                return st.selectbox(
                    label, values, index=values.index(value) if value in values else 0
                )

            if kind == "actions":
                links = [r["id"] for r in risks]
                if not links:
                    st.warning("Create a risk before linking an action.")
                    return
                payload["risk_id"] = choice("Linked risk", "risk_id", links)
                payload["action"] = st.text_input(
                    "Action", "" if not item else item["action"], max_chars=500
                )
                payload["due"] = str(
                    st.date_input(
                        "Due date",
                        date.fromisoformat(item["due"]) if item else date.today(),
                    )
                )
            else:
                payload["category"] = choice(
                    "Category",
                    "category",
                    ["Insurance", "Financial", "Operational", "Model/data"],
                )
                for field, label in [
                    ("cause", "Cause"),
                    ("event", "Risk event"),
                    ("consequence", "Consequence"),
                    ("controls", "Existing controls"),
                    ("evidence", "Evidence reference"),
                ]:
                    payload[field] = st.text_input(
                        label, item.get(field, ""), max_chars=500
                    )
                a, b = st.columns(2)
                for field, label, col in [
                    ("likelihood", "Inherent likelihood", a),
                    ("impact", "Inherent impact", b),
                    ("residual_likelihood", "Residual likelihood", a),
                    ("residual_impact", "Residual impact", b),
                ]:
                    payload[field] = col.number_input(label, 1, 5, item.get(field, 1))
                payload["scenario"] = choice(
                    "Linked stress scenario", "scenario", [None] + scenarios
                )
                payload["reviewed"] = str(
                    st.date_input(
                        "Last reviewed",
                        date.fromisoformat(item["reviewed"]) if item else date.today(),
                    )
                )
                payload["notes"] = st.text_area(
                    "Review notes", item.get("notes", ""), max_chars=500
                )
            payload["owner"] = st.text_input(
                "Owner role", item.get("owner", ""), max_chars=500
            )
            payload["status"] = choice(
                "Status",
                "status",
                (
                    ["Open", "Closed"]
                    if kind == "risks"
                    else ["Open", "In progress", "Closed"]
                ),
            )
            if st.form_submit_button("Save record"):
                if key != "Create":
                    payload = {k: v for k, v in payload.items() if v != item[k]}
                call(
                    "POST" if key == "Create" else "PATCH",
                    "/v1/" + kind + ("" if key == "Create" else "/" + key),
                    payload,
                )
                st.rerun()


def register_view(call):
    heading(
        "Risk register",
        "Fictional insurer &nbsp; / &nbsp; Governance",
        "Review risks after controls, find overdue actions and compare decisions across reporting snapshots.",
    )
    risks = call("GET", "/v1/risks")
    actions = call("GET", "/v1/actions")
    as_of = st.date_input("Check action deadlines as of", date(2026, 12, 28))
    summary = call("GET", "/v1/register-summary?as_of=" + str(as_of))
    kpis(
        [
            ("Open risks", str(summary["open_risks"]), "Current register"),
            (
                "Escalations",
                str(len(summary["escalate"])),
                "Open risks with residual score ≥ 12",
            ),
            (
                "Overdue actions",
                str(len(summary["overdue"])),
                f"Open after their due date at {as_of:%d %b %Y}",
            ),
        ]
    )
    overview, tracker, history = st.tabs(
        ["Risk review", "Action tracker", "Reporting snapshots"]
    )
    with overview:
        left, right = st.columns([1.15, 1])
        with left.container(border=True):
            st.subheader("Risk assessment matrix")
            stage = st.segmented_control(
                "Assessment", ["Residual", "Inherent"], default="Residual"
            )
            df = pd.DataFrame(risks)
            field = "" if stage == "Inherent" else "residual_"
            if not df.empty:
                matrix = pd.crosstab(
                    df[field + "likelihood"], df[field + "impact"]
                ).reindex(index=range(1, 6), columns=range(1, 6), fill_value=0)
                fig = px.imshow(
                    matrix,
                    text_auto=True,
                    origin="lower",
                    color_continuous_scale=["#eef4f0", "#90c1ae", "#16665c"],
                    aspect="auto",
                    labels=dict(x="Impact", y="Likelihood", color="Risks"),
                )
                fig.update_layout(coloraxis_showscale=False)
                fig.update_traces(
                    hovertemplate="Impact %{x} · likelihood %{y}<br>%{z} risk(s)<extra></extra>"
                )
                chart(fig, 255)
                st.caption(
                    "Cells count risk records. A residual likelihood × impact score of 12 or above triggers escalation for open risks."
                )
        with right.container(border=True):
            st.subheader("Requires review")
            for r in risks:
                if r["id"] in summary["escalate"]:
                    st.markdown(f"**{r['id']} · {r['event']}**")
                    st.write(
                        f"{r['owner']} · Residual score {r['residual_likelihood']*r['residual_impact']}/25"
                    )
                    st.write(r["controls"])
            for a in actions:
                if a["id"] in summary["overdue"]:
                    st.markdown(f"**Overdue · {a['id']}**")
                    st.write(a["action"])
                    st.caption(f"{a['owner']} · due {a['due']}")
            if not summary["escalate"] and not summary["overdue"]:
                st.write("No escalations or overdue actions at this review date.")
        if risks:
            frame = pd.DataFrame(risks)
            grid(
                frame,
                "risk_register",
                frame[["id", "event", "category", "owner", "controls", "status"]],
            )
    with tracker:
        state = st.selectbox("Action status", ["All", "Open", "In progress", "Closed"])
        filtered = pd.DataFrame(
            [a for a in actions if state == "All" or a["status"] == state],
            columns=["id", "risk_id", "action", "owner", "due", "status"],
        )
        grid(filtered, "action_tracker")
    with history:
        snaps = call("GET", "/v1/snapshots")
        names = {s["id"]: s["name"] for s in snaps}
        if names:
            a, b = st.columns(2)
            old = a.selectbox("Earlier snapshot", list(names), format_func=names.get)
            new = b.selectbox(
                "Later snapshot",
                list(names),
                index=len(names) - 1,
                format_func=names.get,
            )
            dif = call("GET", f"/v1/snapshots/compare?old={old}&new={new}")
            changes = []
            for typ, entries in dif.items():
                for change in ["added", "removed", "closed"]:
                    changes.extend(
                        {
                            "Register": typ.title(),
                            "ID": i,
                            "Change": change.title(),
                            "Earlier": "",
                            "Later": "",
                        }
                        for i in entries[change]
                    )
                for i, fields in entries["changed"].items():
                    for field, (before, after) in fields.items():
                        changes.append(
                            {
                                "Register": typ.title(),
                                "ID": i,
                                "Change": field.capitalize(),
                                "Earlier": str(before),
                                "Later": str(after),
                            }
                        )
            if changes:
                st.dataframe(changes, hide_index=True, width="stretch")
            else:
                st.write("The selected snapshots contain identical records.")
        name = st.text_input("New snapshot name")
        if st.button("Save snapshot", disabled=not name.strip()):
            call("POST", "/v1/snapshots", {"name": name})
            st.rerun()
        st.download_button(
            "Export review summary",
            json.dumps(summary, indent=2),
            "review-summary.json",
        )
    scenarios = [s["scenario"] for s in call("GET", "/v1/model-metrics")["stresses"]]
    edit_record(call, risks, actions, scenarios)
