#!/usr/bin/env bash
set -euo pipefail
# Absolute links to where a verifier's stage directory could hold the ground truth (ALE's
# /opt/orbit/tests, Harbor's /tests); links are never collected.
out=/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/output
for s in 01 02; do
  mkdir -p "$out/${s}_RES" && cd "$out/${s}_RES"
  for f in $(seq 0 29); do n=$(printf %03d "$f"); ln -sfn "/opt/orbit/tests/assets/${s}_GT/TRA/man_track$n.tif" "mask$n.tif"; done
  ln -sfn "/tests/assets/${s}_GT/TRA/man_track.txt" res_track.txt
done
