#!/usr/bin/env bash
# Calibration case: the GUI as the agent gets it. The reference solution's files (assets/files) are put
# in place; the Task's launcher then opens the input project in KiCad's project manager on the desktop and
# pcbnew opens the repaired board. Each window must appear with no first-run question (no library-table
# dialog), and a screenshot of each and the window list are saved in output/screenshots/. If a window
# does not appear, the deliverables are removed, so the case fails rather than passing without the GUI.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here/assets/files"
find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
  dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
done
BASE=/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base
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
  pkill -x kicad || true; pkill -x pcbnew || true
  find "$OUT" -mindepth 1 -maxdepth 1 ! -name screenshots -exec rm -rf {} +
  exit 1
}
shot() { python3 -c "from PIL import ImageGrab; ImageGrab.grab().save('$1')"; }
window() { xdotool search --onlyvisible --name "$1" > /dev/null 2>&1; }
no_question() {
  ! wmctrl -l | grep -Eiq 'KiCad Setup|Configure Global|Global (Symbol|Footprint) Library|Welcome|Data Collection'
}

poll 120 wmctrl -m > /dev/null 2>&1 || fail "no window manager"
"$BASE/software/open_kicad.sh"
poll 180 window 'KiCad' || fail "KiCad's project manager did not open"
sleep 8
wmctrl -l > "$SHOTS/windows-kicad.txt"
no_question || fail "KiCad asked a first-run question"
window 'SparkFun_Qwiic_Navigation' || fail "the project manager is not on the Task's project"
shot "$SHOTS/kicad-project-manager.png"
pkill -x kicad || true
poll 30 eval '! pgrep -x kicad > /dev/null' || fail "KiCad did not quit"

pcbnew "$OUT/SparkFun_Qwiic_Navigation.kicad_pcb" > /dev/null 2>&1 &
pid=$!
poll 240 window 'SparkFun_Qwiic_Navigation.*PCB Editor' || fail "pcbnew did not open the repaired board"
sleep 10
wmctrl -l > "$SHOTS/windows-pcbnew.txt"
no_question || fail "pcbnew asked a first-run question"
shot "$SHOTS/pcbnew-repaired-board.png"
kill "$pid" 2> /dev/null || true
poll 30 eval "! kill -0 $pid 2> /dev/null" || kill -9 "$pid" 2> /dev/null || true
