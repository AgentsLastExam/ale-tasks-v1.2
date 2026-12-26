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
cat >> /media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/output/revised_analysis_report.md <<'RECIPE'

```scoring-recipe
{"features":["*_tm1","dem_female","risk_score_t"],"target":"gagne_sum_t","model":"hist","params":{"max_iter":600,"learning_rate":0.02,"max_leaf_nodes":15,"min_samples_leaf":50,"l2_regularization":1.0,"random_state":0},"folds":5,"holdout":"mean"}
```
RECIPE
