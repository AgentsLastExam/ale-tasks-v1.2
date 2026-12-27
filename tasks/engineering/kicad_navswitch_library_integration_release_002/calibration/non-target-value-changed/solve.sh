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
cd /media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/output
kicad-cli pcb export pos --format csv -o placements.csv SparkFun_Qwiic_Navigation.kicad_pcb
kicad-cli pcb export ipc2581 -o board.xml SparkFun_Qwiic_Navigation.kicad_pcb
