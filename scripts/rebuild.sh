#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
source scripts/env.sh
mode="${1:-full}"
if [ "$mode" = full ]; then python scripts/acquire.py; fi
python -m liferisk.study --mode "$mode" --seed "${2:-417}"

