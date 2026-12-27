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

Clarification to the robustness table: the delivered scores on both halves average the ten fold models. The delivered training predictions are not out-of-fold predictions.

```scoring-recipe
{"model":"ridge","target":"gagne_sum_t","features":["*_elixhauser_tm1","*_romano_tm1","gagne_sum_tm1"],"params":{"alpha":1000},"standardize":true,"folds":10,"seed":11,"train":"mean","holdout":"mean","decimals":10}
```
RECIPE
