#!/usr/bin/env bash
# Calibration case (review R2): the GUI round trip. The published annotation (assets/points.npz)
# is written into output/137.h5, the Task's launcher opens it in POINTS on the desktop, the Save
# button is clicked, and the window is closed and "Save and Quit?" answered Yes. If POINTS does
# not report both saves and exit cleanly, the output is removed, so the case fails rather than
# passing on a file the GUI never wrote.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
BASE=/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137
OUT="$BASE/output/137.h5"
mkdir -p "$BASE/output"
cp "$BASE/input/137.h5" "$OUT"
python3 - "$OUT" "$here/assets/points.npz" <<'PYEOF'
import sys
import h5py
import numpy as np
with h5py.File(sys.argv[1], "r+") as f:
    f["points"][...] = np.load(sys.argv[2])["points"].astype(np.float32)
PYEOF

poll() {  # poll <seconds> <command...>: until the command succeeds
  local n=$1; shift
  for _ in $(seq "$n"); do "$@" && return 0; sleep 1; done
  return 1
}
poll 120 wmctrl -m > /dev/null 2>&1 || { echo "gui-launcher-save-quit: no window manager" >&2; exit 1; }

log=$(mktemp)
PYTHONUNBUFFERED=1 "$BASE/software/open_points_on_output.sh" > "$log" 2>&1 &
gui=$!
fail() {
  echo "gui-launcher-save-quit: $1" >&2
  cat "$log" >&2
  kill "$gui" 2> /dev/null || true
  rm -f "$OUT"
  exit 1
}
running() { kill -0 "$gui" 2> /dev/null; }
wid=""
window_up() {
  running || fail "POINTS exited early"
  wid=$(xdotool search --onlyvisible --name '^Tracking$' 2> /dev/null | head -1 || true)
  [ -n "$wid" ]
}
saved() { [ "$(grep -c '^Saved$' "$log" || true)" -ge "$1" ]; }
dialog_up() { local a; a=$(xdotool getactivewindow 2> /dev/null) && [ -n "$a" ] && [ "$a" != "$wid" ]; }

poll 240 window_up || fail "the POINTS window did not appear"
sleep 5
timeout 30 xdotool windowactivate --sync "$wid" || fail "the POINTS window did not take focus"
# The Save button is the first widget of the top bar, at the client area's top-left corner
# (offset 18-58 x 18-38 px).
xdotool mousemove --window "$wid" 38 28 click 1
poll 60 saved 1 || fail "clicking Save did not save"

# A window-manager close request reaches POINTS' closeEvent, which asks "Save and Quit?" in a
# modal box that takes the focus; y answers Yes.
wmctrl -i -c "$wid"
poll 30 dialog_up || fail "no Save and Quit? box"
sleep 1
xdotool key --clearmodifiers y
poll 60 eval '! running' || fail "POINTS did not quit"
wait "$gui" || fail "POINTS exited with an error"
saved 2 || fail "closing with Yes did not save"
grep -q 'GUI closed succesfully' "$log" || fail "POINTS did not close cleanly"
rm -f "$log"
