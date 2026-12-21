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

Correction to the table note: this is a rule, not a fitted model.

Equivalent row-wise implementation on both halves:

```scoring-source
def revised_score(row):
    return float(row["gagne_sum_tm1"])
```

```scoring-recipe
{"model":"column","features":["gagne_sum_tm1"]}
```
RECIPE
