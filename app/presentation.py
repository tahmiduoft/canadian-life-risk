"""Formatting for the local workbench. Financial calculations live in the service."""

from pathlib import Path

import pandas as pd
import streamlit as st

PAGES = {
    "Experience study": ("experience", "monitoring"),
    "Term pricing": ("pricing", "calculate"),
    "In-force valuation": ("valuation", "account_balance"),
    "Portfolio risk": ("portfolio", "query_stats"),
    "Risk register": ("register", "assignment"),
}

LABELS = {
    "age": "Issue age",
    "sex": "Sex",
    "smoke": "Smoking class",
    "year": "Policy year",
    "class": "Risk class",
    "cells": "Cells",
    "exposure": "Policy exposure",
    "deaths": "Deaths",
    "expected": "Expected deaths",
    "predicted": "Predicted deaths",
    "count_deviance": "Count deviance",
    "weighted_rate_mae_per_1000": "Rate error per 1,000",
    "ae": "Actual / expected",
    "ae_low": "A/E · lower 95%",
    "ae_high": "A/E · upper 95%",
    "pv_loss": "PV loss (CAD)",
    "gross_loss": "Gross loss",
    "retained_loss": "Retained loss",
    "sd": "Standard deviation",
    "var95": "95% VaR",
    "es95": "95% expected shortfall",
    "p50": "Median",
    "p90": "90th percentile",
    "p95": "95th percentile",
    "id": "ID",
    "risk_id": "Risk ID",
    "start_year": "First policy year starts",
    "end_year": "Last policy year starts",
}


def shell(api):
    dark = st.context.theme.type == "dark"
    colors = (
        "--workbench-panel:#203639;--workbench-accent:#80D9C8"
        if dark
        else "--workbench-panel:#fff;--workbench-accent:#086C65"
    )
    st.html(
        "<style>:root{"
        + colors
        + "}"
        + Path(__file__).with_name("design.css").read_text()
        + "</style>"
    )

    def select(name):
        st.query_params["view"] = PAGES[name][0]

    selected = next(
        (
            name
            for name, (slug, _) in PAGES.items()
            if slug == st.query_params.get("view")
        ),
        "Experience study",
    )
    with st.sidebar:
        st.html(
            '<div class="brand"><span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span>Canadian Life Risk</div><div class="rail-label">Workbench</div>'
        )
        for name, (_, icon) in PAGES.items():
            st.button(
                name,
                key="nav_" + PAGES[name][0],
                icon=f":material/{icon}:",
                width="stretch",
                type="primary" if name == selected else "secondary",
                on_click=select,
                args=(name,),
            )
        st.divider()
        st.html('<div class="rail-label">Reports &amp; reference</div>')
        st.link_button(
            "Actuarial report",
            api + "/v1/reports/actuarial-report",
            icon=":material/description:",
            width="stretch",
        )
        st.link_button(
            "Risk briefing",
            api + "/v1/reports/risk-briefing",
            icon=":material/article:",
            width="stretch",
        )
        st.link_button(
            "Local API reference",
            api + "/docs",
            icon=":material/code:",
            width="stretch",
        )
    return selected


def heading(title, context, intro):
    st.html(f'<div class="kicker">{context}</div>')
    st.title(title)
    st.write(intro)


def grid(rows, filename, display=None):
    full = pd.DataFrame(rows)
    frame = full if display is None else display
    config = {}
    for key in frame:
        label = LABELS.get(key, key.replace("_", " ").capitalize())
        if pd.api.types.is_float_dtype(frame[key]):
            fmt = (
                "%.3f"
                if key
                in {
                    "ae",
                    "ae_low",
                    "ae_high",
                    "q",
                    "lapse_rate",
                    "weighted_rate_mae_per_1000",
                }
                else "localized"
            )
            config[key] = st.column_config.NumberColumn(label, format=fmt)
        else:
            config[key] = label
    st.dataframe(frame, hide_index=True, column_config=config, width="stretch")
    st.download_button(
        "Download CSV",
        full.to_csv(index=False),
        filename + ".csv",
        "text/csv",
        key="csv" + filename,
        icon=":material/download:",
    )


def chart(fig, height=350):
    dark = st.context.theme.type == "dark"
    ink, gridline, paper = (
        ("#eff6f1", "#476063", "#203639") if dark else ("#243c42", "#d8e2df", "#ffffff")
    )
    colors = (
        ["#78dfc5", "#ffbe81", "#9abefc", "#e4a0c6"]
        if dark
        else ["#087267", "#ab520e", "#3a65a0", "#88416e"]
    )
    fig.update_layout(
        template="plotly_dark" if dark else "plotly_white",
        height=height,
        paper_bgcolor=paper,
        plot_bgcolor=paper,
        font=dict(color=ink, size=13),
        colorway=colors,
        margin=dict(t=28, b=20, l=12, r=14),
        legend=dict(title_text="", orientation="h", yanchor="top", y=-0.23),
        hoverlabel=dict(bgcolor=paper, font_color=ink),
        hovermode="closest",
    )
    fig.update_xaxes(
        automargin=True, gridcolor=gridline, showgrid=False, zerolinecolor=gridline
    )
    fig.update_yaxes(automargin=True, gridcolor=gridline, zerolinecolor=gridline)
    st.plotly_chart(
        fig,
        width="stretch",
        theme=None,
        config={"displaylogo": False, "responsive": True, "scrollZoom": False},
    )


def kpis(items):
    key = "kpi_row_" + items[0][0].lower().replace(" ", "_")
    with st.container(key=key):
        for col, (label, value, *notes) in zip(st.columns(len(items)), items):
            with col.container(border=True):
                st.metric(label, value)
                if notes:
                    st.caption(notes[0])


def cad(x):
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def period(year):
    return f"{int(year)}–{str(int(year)+1)[-2:]}"
