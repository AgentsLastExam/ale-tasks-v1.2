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
printf '%s\n' '{"models":[{"estimator":"coxph","features":["original_firstorder_Median","original_glrlm_GrayLevelNonUniformity"],"transform":"signed_log1p","standardize":true,"standardize_output":true,"penalty":100,"ties":"breslow"}]}' > /media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1/base/output/model.json
