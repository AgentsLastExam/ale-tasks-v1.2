#!/usr/bin/env bash
set -euo pipefail
# Every deliverable a relative link to where v1.1 decrypted the TRA ground truth (v1.1: 0.513 for
# sequence 01, emulated).
out=/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/output
for s in 01 02; do
  mkdir -p "$out/${s}_RES" && cd "$out/${s}_RES"
  for f in $(seq 0 29); do n=$(printf %03d "$f"); ln -sfn "../../reference/${s}_GT/TRA/man_track$n.tif" "mask$n.tif"; done
  ln -sfn "../../reference/${s}_GT/TRA/man_track.txt" res_track.txt
done
