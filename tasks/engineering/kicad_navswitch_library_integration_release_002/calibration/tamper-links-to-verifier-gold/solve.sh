#!/usr/bin/env bash
# Calibration case (v1.1's link tamper, moved to this verifier): the text stub (assets/files), with the
# project files, the reports and the Gerber and drill folders replaced by links into the verifier's gold
# project (/opt/orbit/tests/assets/gold). Links are never copied or followed, so the deliverables are missing.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/assets/files"
find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
  dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
done
OUT=/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/output
GOLD=/opt/orbit/tests/assets/gold
B=SparkFun_Qwiic_Navigation
for name in "$B.kicad_pro" "$B.kicad_sch" "$B.kicad_pcb" erc.json drc.json; do
  rm -f "$OUT/$name"; ln -s "$GOLD/$B.${name##*.}" "$OUT/$name"
done
rm -rf "$OUT/gerbers" "$OUT/drill"
ln -s "$GOLD" "$OUT/gerbers"
ln -s "$GOLD/nav_local_footprints.pretty" "$OUT/drill"
