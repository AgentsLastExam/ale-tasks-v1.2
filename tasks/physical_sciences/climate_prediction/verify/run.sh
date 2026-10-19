#!/usr/bin/env bash
set -euo pipefail
/opt/climate-eval/bin/python verify_climate.py \
  --output-dir /home/user/climate_prediction/base/output \
  --reference-dir assets/reference \
  --input-dir /home/user/climate_prediction/base/input > /tmp/climate-verdict.json
exec python3 verify.py
