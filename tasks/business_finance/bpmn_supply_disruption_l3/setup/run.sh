#!/usr/bin/env bash
set -euo pipefail
source_root="${ALE_STAGE_DIR:?}/assets"
root=/home/user/bpmn_supply_disruption_l3/base
install -d -o user -g user "$root"
install -d -o user -g user "$root/input" "$root/software"
cp -a "$source_root/original_input/." "$root/input/"
cp -a "$source_root/original_software/." "$root/software/"
install -d -o user -g user "$root/output"
chown -R user:user "$root"
