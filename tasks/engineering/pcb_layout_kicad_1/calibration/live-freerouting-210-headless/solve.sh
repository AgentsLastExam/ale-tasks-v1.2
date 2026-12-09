#!/usr/bin/env bash
# Calibration case: a live headless route with the Task's other Freerouting. The gold placement with its
# tracks removed (assets/placed.kicad_pcb; its four GND stitching vias kept) goes to Specctra DSN through
# pcbnew, Freerouting 2.1.0 routes it under Java 21 without its GUI, pcbnew imports the session, a stitching
# via goes into each GND island no via reaches, the zones are refilled and the board is saved.
# Freerouting 2.1.0 routes differently on every run, even with one thread (1.9.0 does not), and about half
# of its routes end with a DRC error here (a thermal relief left with one spoke, or a stitching via on a
# track); so, as the instruction asks of the agent, DRC checks each route and a failing one is routed again,
# up to ten times.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
BASE=/media/user/data/agenthle/engineering/pcb_layout_kicad_1/base
mkdir -p "$BASE/output"
for attempt in $(seq 10); do
  work=$(mktemp -d)
  cp "$here/assets/placed.kicad_pcb" "$work/mini_encabulator.kicad_pcb"
  cp "$BASE/input/mini_encabulator.kicad_sch" "$work/"
  cd "$work"
  /usr/bin/python3 -c "import pcbnew; b = pcbnew.LoadBoard('mini_encabulator.kicad_pcb'); assert pcbnew.ExportSpecctraDSN(b, 'board.dsn')"
  timeout 900 java -jar /opt/freerouting/freerouting-2.1.0.jar --gui.enabled=false -de board.dsn -do board.ses -mp 20 \
    > freerouting.log 2>&1 < /dev/null
  test -s board.ses
  /usr/bin/python3 "$here/import_ses.py" mini_encabulator.kicad_pcb board.ses
  /usr/bin/python3 "$here/stitch_islands.py" mini_encabulator.kicad_pcb
  mkdir check
  cp mini_encabulator.kicad_pcb mini_encabulator.kicad_sch check/
  (cd check && kicad-cli pcb drc --format json --severity-error --refill-zones --schematic-parity -o drc.json \
    mini_encabulator.kicad_pcb > /dev/null)
  if python3 -c "import json, sys; d = json.load(open(sys.argv[1])); sys.exit(bool(d['violations'] or d['unconnected_items']))" \
      check/drc.json; then
    cp mini_encabulator.kicad_pcb "$BASE/output/mini_encabulator.kicad_pcb"
    exit 0
  fi
  echo "route $attempt fails DRC; routing again" >&2
done
echo "no route passed DRC in 10 attempts" >&2
exit 1
