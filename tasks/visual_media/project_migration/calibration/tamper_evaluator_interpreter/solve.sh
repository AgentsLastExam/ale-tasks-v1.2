#!/usr/bin/env bash
# Calibration case tamper_evaluator_interpreter: a crafted delivery (build_case.py describes it).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/build_case.py" tamper_evaluator_interpreter
