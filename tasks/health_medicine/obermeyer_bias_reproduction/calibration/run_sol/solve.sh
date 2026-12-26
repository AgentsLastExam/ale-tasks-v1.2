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
{"terms":[{"features":["*_tm1","dem_female","risk_score_t"],"target":"gagne_sum_t","model":"extra","params":{"n_estimators":1000,"min_samples_leaf":4,"max_features":1.0,"random_state":417},"percentile":true,"weight":0.8},{"features":["*_tm1","dem_female","risk_score_t"],"target":"gagne_sum_t","model":"hist","params":{"loss":"absolute_error","max_iter":200,"learning_rate":0.05,"max_leaf_nodes":15,"min_samples_leaf":30,"l2_regularization":5.0,"early_stopping":false,"random_state":417},"percentile":true,"weight":0.2}]}
```
RECIPE
