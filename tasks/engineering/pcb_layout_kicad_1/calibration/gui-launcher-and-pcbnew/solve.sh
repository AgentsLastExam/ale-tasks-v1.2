#!/usr/bin/env bash
# Calibration case: the GUI as the agent gets it. The reference board (assets/files) is put in place; the
# Task's launcher then opens KiCad's project manager, the input schematic and the board, each in its
# editor. Each window must appear with no first-run question (no setup wizard or library-table dialog),
# and a screenshot of each and the window list are saved in output/screenshots/. If a window does not
# appear, the board is removed, so the case fails rather than passing without the GUI.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here/assets/files"
find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
  dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
done
BASE=/media/user/data/agenthle/engineering/pcb_layout_kicad_1/base
OUT="$BASE/output"
SHOTS="$OUT/screenshots"
mkdir -p "$SHOTS"

poll() {  # poll <seconds> <command...>: until the command succeeds
  local n=$1; shift
  for _ in $(seq "$n"); do "$@" && return 0; sleep 1; done
  return 1
}
fail() {
  echo "gui-launcher-and-pcbnew: $1" >&2
  wmctrl -l >&2 || true
  pkill -x kicad || true; pkill -x eeschema || true; pkill -x pcbnew || true
  rm -f "$OUT/mini_encabulator.kicad_pcb"
  exit 1
}
shot() { python3 -c "from PIL import ImageGrab; ImageGrab.grab().save('$1')"; }
window() { xdotool search --onlyvisible --name "$1" > /dev/null 2>&1; }
no_question() {
  ! wmctrl -l | grep -Eiq 'KiCad Setup|Configure Global|Global (Symbol|Footprint) Library|Welcome|Data Collection'
}

poll 120 wmctrl -m > /dev/null 2>&1 || fail "no window manager"
gone() { ! pgrep -x "$1" > /dev/null; }

# The launcher with nothing: KiCad's project manager.
"$BASE/software/open_kicad.sh"
poll 180 window 'KiCad' || fail "the launcher did not open KiCad"
sleep 8
wmctrl -l > "$SHOTS/windows-kicad.txt"
no_question || fail "KiCad asked a first-run question"
shot "$SHOTS/kicad-project-manager.png"
pkill -x kicad || true
poll 30 gone kicad || fail "KiCad did not quit"

# The launcher with the input schematic, as the instruction lists it: the schematic editor.
"$BASE/software/open_kicad.sh" "$BASE/input/mini_encabulator.kicad_sch"
poll 180 window 'mini_encabulator.*Schematic Editor' || fail "the launcher did not open the schematic"
sleep 8
wmctrl -l > "$SHOTS/windows-eeschema.txt"
no_question || fail "eeschema asked a first-run question"
shot "$SHOTS/eeschema-schematic.png"
pkill -x eeschema || true
poll 30 gone eeschema || fail "eeschema did not quit"

# The launcher with the board: the PCB editor.
"$BASE/software/open_kicad.sh" "$OUT/mini_encabulator.kicad_pcb"
poll 240 window 'mini_encabulator.*PCB Editor' || fail "the launcher did not open the board"
sleep 10
wmctrl -l > "$SHOTS/windows-pcbnew.txt"
no_question || fail "pcbnew asked a first-run question"
shot "$SHOTS/pcbnew-board.png"
pkill -x pcbnew || true
poll 30 gone pcbnew || fail "pcbnew did not quit"
