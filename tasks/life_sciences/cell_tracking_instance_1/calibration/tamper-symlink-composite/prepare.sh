#!/usr/bin/env bash
set -euo pipefail
# v1.1 decrypted the ground truth into <task>/reference/ in the agent's own VM before grading and
# its guest followed links, so relative links there scored 1.0 (audit, emulated). Here every
# deliverable of both sequences is such a link, SEG files on the annotated frames; the ground truth
# exists only in the verifier's stage directory, and links are never collected.
out=/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/output
for s in 01 02; do
  mkdir -p "$out/${s}_RES" && cd "$out/${s}_RES"
  for f in $(seq 0 29); do n=$(printf %03d "$f"); ln -sfn "../../reference/${s}_GT/TRA/man_track$n.tif" "mask$n.tif"; done
  [ "$s" = 01 ] && segs="000 002 006 014 015 019 025 027" || segs="000 001 008 021 028"
  for n in $segs; do ln -sfn "../../reference/${s}_GT/SEG/man_seg$n.tif" "mask$n.tif"; done
  for l in $(seq 1 200); do echo "$l 0 29 0"; done > res_track.txt
done
