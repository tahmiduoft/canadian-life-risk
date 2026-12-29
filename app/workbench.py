import requests
import streamlit as st

from experience_view import experience
from policy_view import policy_view
from portfolio_view import portfolio_view
from register_view import register_view
from presentation import shell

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
elif section in ["Term pricing", "In-force valuation"]:
    policy_view(section, health, call)
elif section == "Portfolio risk":
    portfolio_view(call)
else:
    register_view(call)
