#!/usr/bin/env bash
# Calibration case: put this case's final state in place (assets/files mirrors absolute paths),
# then run prepare.sh, further actions an agent could take, when there is one.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if [ -d "$here/assets/files" ]; then
  cd "$here/assets/files"
  find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
    dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
  done
fi
if [ -f "$here/prepare.sh" ]; then bash "$here/prepare.sh"; fi
output=/media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/output
python3 - "$output/full_predictions.csv" >> "$output/revised_analysis_report.md" <<'PY'
import json
import sys
import pandas as pd

minimum = pd.read_csv(sys.argv[1]).revised_score.min()
print('\nCorrection to the table note: this is a rule, not a fitted model.\n\n```scoring-recipe')
print(json.dumps(dict(model='column', features=['risk_score_t'], percentile=True, weight=100,
                      decimals='floor' if minimum == 0 else 'ceil')))
print('```')
PY
