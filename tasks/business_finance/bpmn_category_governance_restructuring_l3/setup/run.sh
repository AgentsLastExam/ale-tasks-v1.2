#!/usr/bin/env bash
set -euo pipefail
source_root=/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base
root=/home/user/bpmn_category_governance_restructuring_l3/base
install -d -o user -g user "$root"
cp -a "$source_root/input" "$source_root/software" "$root/"
install -d -o user -g user "$root/output"
chown -R user:user "$root"
