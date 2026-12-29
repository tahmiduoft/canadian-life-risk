#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
source scripts/env.sh
export LIFE_MODE="${1:-full}"
if [ "$LIFE_MODE" = full ] && [ ! -f data/raw/cia2014.xlsx ]; then
  echo 'Full mode needs the CIA2014 workbook. Use scripts/acquire.py or run_demo.sh smoke.'; exit 1
fi
if [ ! -f "outputs/$LIFE_MODE/run.json" ]; then bash scripts/rebuild.sh "$LIFE_MODE"; fi
python -c 'from liferisk.register import seed_register; seed_register()'
mkdir -p .cache
uvicorn liferisk.api:api --host 127.0.0.1 --port 8765 > .cache/api.log 2>&1 &
api_pid=$!
ui_pid=""
cleanup() { kill "$api_pid" ${ui_pid:+"$ui_pid"} 2>/dev/null || true; }
trap cleanup EXIT
trap 'exit 0' INT TERM
ready() {
  for i in {1..90}; do
    kill -0 "$2" 2>/dev/null || return 1
    if curl -fsS "$1" >/dev/null 2>&1; then return 0; fi
    sleep 1
  done
  return 1
}
ready http://127.0.0.1:8765/health "$api_pid" || { cat .cache/api.log; exit 1; }
streamlit run app/workbench.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false > .cache/ui.log 2>&1 &
ui_pid=$!
ready http://127.0.0.1:8501/_stcore/health "$ui_pid" || { cat .cache/ui.log; exit 1; }
echo 'Workbench http://127.0.0.1:8501 · API http://127.0.0.1:8765/docs · Ctrl-C to stop both.'
wait "$ui_pid"

