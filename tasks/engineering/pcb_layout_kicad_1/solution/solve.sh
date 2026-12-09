#!/usr/bin/env bash
# Reference solution: v1.1's gold board corrected in KiCad 10.0.8 (assets/mini_encabulator.kicad_pcb):
# R3 renamed R4 as in the schematic (its symbol link already pointed at R4), four GND stitching vias added
# (v1.1's gold had only two +5V vias), zones refilled. kicad-cli then checks it here against the schematic
# with KiCad's default rules, as the verifier will.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
BASE=/media/user/data/agenthle/engineering/pcb_layout_kicad_1/base
mkdir -p "$BASE/output"
cp "$here/assets/mini_encabulator.kicad_pcb" "$BASE/output/mini_encabulator.kicad_pcb"
work=$(mktemp -d)
cp "$BASE/output/mini_encabulator.kicad_pcb" "$BASE/input/mini_encabulator.kicad_sch" "$work/"
(cd "$work" && kicad-cli pcb drc --format json --severity-error --refill-zones --schematic-parity -o drc.json \
  mini_encabulator.kicad_pcb > /dev/null)
python3 -c "import json, sys; d = json.load(open(sys.argv[1])); assert not d['violations'] and not d['unconnected_items'], d" "$work/drc.json"
rm -rf "$work"
