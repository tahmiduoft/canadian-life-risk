#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
source scripts/env.sh
python -c 'import numpy, statsmodels, streamlit, fastapi; print("Core dependencies ready")'

