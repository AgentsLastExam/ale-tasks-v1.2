#!/usr/bin/env bash
set -euo pipefail
source_root=/media/user/data/agenthle/business_finance/bpmn_supply_disruption_l3/base
root=/home/user/bpmn_supply_disruption_l3/base
install -d -o user -g user "$root"
cp -a "$source_root/input" "$source_root/software" "$root/"
install -d -o user -g user "$root/output"
chown -R user:user "$root"
