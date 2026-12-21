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
printf '%s\n' '{"models":[{"features":["original_firstorder_Energy","original_shape_Compactness1","original_glrlm_GrayLevelNonUniformity","wavelet-HLH_glrlm_GrayLevelNonUniformity"],"transform":"log1p","estimator":"cox","penalty":0.05}]}' > /media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1/base/output/model.json
