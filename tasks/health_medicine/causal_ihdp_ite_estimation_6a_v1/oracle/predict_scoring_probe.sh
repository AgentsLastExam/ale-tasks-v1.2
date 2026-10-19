#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 2 ]]; then
    printf 'Usage: bash output/predict.sh <test_dir> <output.csv>\n' >&2
    exit 2
fi
exec python3 "$(dirname "$0")/scoring_probe.py" "$1" "$2"
