#!/usr/bin/env bash
# Reference solution, done live with the Task's KiCad 10.0.8: copy the input project to output/,
# restore U4's Footprint field to nav_local_footprints:PCA9554_PW_local, place U4 where the
# surviving copper puts it with pcbnew (place_u4.py works the pose out from the track ends), and
# export the release package with kicad-cli's defaults.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
BASE=/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base
OUT="$BASE/output"
B=SparkFun_Qwiic_Navigation
mkdir -p "$OUT"
cp -r "$BASE/input/project/." "$OUT/"
cd "$OUT"
test -s nav_local_footprints.pretty/PCA9554_PW_local.kicad_mod
grep -Fq '(symbol "PCA9554PW_local"' nav_local_symbols.kicad_sym
test "$(grep -Fc '"nav_local_footprints:PCA9554_PW_local_BROKEN"' "$B.kicad_sch")" = 1
sed -i 's/"nav_local_footprints:PCA9554_PW_local_BROKEN"/"nav_local_footprints:PCA9554_PW_local"/' "$B.kicad_sch"
/usr/bin/python3 "$here/place_u4.py" "$OUT"
kicad-cli sch erc --format json -o erc.json "$B.kicad_sch"
kicad-cli pcb drc --format json --refill-zones --schematic-parity -o drc.json "$B.kicad_pcb"
kicad-cli sch export netlist -o project.net "$B.kicad_sch"
mkdir -p gerbers drill
kicad-cli pcb export gerbers -o gerbers/ "$B.kicad_pcb"
kicad-cli pcb export drill -o drill/ "$B.kicad_pcb"
kicad-cli pcb export pos --format csv -o placements.csv "$B.kicad_pcb"
kicad-cli pcb export ipc2581 -o board.xml "$B.kicad_pcb"
kicad-cli pcb export ipcd356 -o board.d356 "$B.kicad_pcb"
