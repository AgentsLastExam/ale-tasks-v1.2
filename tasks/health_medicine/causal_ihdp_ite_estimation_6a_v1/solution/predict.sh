#!/bin/bash
# Reference solution's entrypoint: refits the outcome models from input/train.csv at prediction
# time and predicts the given test covariates. usage: bash output/predict.sh <test_dir> <out.csv>
set -euo pipefail
TEST_DIR="$1"; OUT="$2"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK="$(cd "$HERE/.." && pwd)"
exec "$TASK/software/python_with_task_deps.sh" "$HERE/ite_solver.py" \
    --train "$TASK/input/train.csv" --test-dir "$TEST_DIR" --out "$OUT" --artifacts "$HERE/artifacts"
