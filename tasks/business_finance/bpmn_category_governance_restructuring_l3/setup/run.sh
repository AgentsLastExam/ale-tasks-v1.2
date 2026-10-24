#!/usr/bin/env bash
set -euo pipefail
source_root=/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base
root=/home/user/bpmn_category_governance_restructuring_l3/base
install -d -o user -g user "$root"
cp -a "$source_root/input" "$source_root/software" "$root/"
cp -a "${ALE_STAGE_DIR:?}/assets/original_input/." "$root/input/"
install -d -o user -g user "$root/output"
chown -R user:user "$root"
