#!/usr/bin/env bash
# Calibration case: a live route with the Task's own tools on the desktop. The gold placement with its
# tracks removed (assets/placed.kicad_pcb; its four GND stitching vias kept) goes to Specctra DSN through
# pcbnew, Freerouting 1.9.0 routes it under Java 21, pcbnew imports the session, a stitching via goes into
# each GND island no via reaches, the zones are refilled and the board is saved as the deliverable.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
BASE=/media/user/data/agenthle/engineering/pcb_layout_kicad_1/base
mkdir -p "$BASE/output"
work=$(mktemp -d)
cp "$here/assets/placed.kicad_pcb" "$work/mini_encabulator.kicad_pcb"
cp "$BASE/input/mini_encabulator.kicad_sch" "$work/"
cd "$work"
/usr/bin/python3 -c "import pcbnew; b = pcbnew.LoadBoard('mini_encabulator.kicad_pcb'); assert pcbnew.ExportSpecctraDSN(b, 'board.dsn')"
timeout 900 java -jar /opt/freerouting/freerouting-1.9.0.jar -de board.dsn -do board.ses -mp 20 > freerouting.log 2>&1
test -s board.ses
/usr/bin/python3 "$here/import_ses.py" mini_encabulator.kicad_pcb board.ses
/usr/bin/python3 "$here/stitch_islands.py" mini_encabulator.kicad_pcb
cp mini_encabulator.kicad_pcb "$BASE/output/mini_encabulator.kicad_pcb"
