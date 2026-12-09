#!/usr/bin/env bash
# Environment case: the route an agent takes on the desktop, with Chrome's own profile, and a broken
# piece fails the case (no deliverable is left).
#  1. The Task's launcher, software/start_http_server.sh, serves the pages on localhost:8080.
#  2. google-chrome, as the dock starts it (the user's own profile, no extra flags), opens the W-2,
#     the 1099-INT, the Tax Table PDF (in Chrome's own viewer, not downloaded) and Form 1040 in one
#     window, with no first-run, sign-in, keyring or other dialog beside it.
#  3. The page's own save shortcut (Ctrl+Shift+;, the same handler as Save Results) pressed
#     through the keyboard twice: both downloads land in /home/user/Downloads without a prompt,
#     the second as "form1040_output (1).json", each the blank Form 1040 as the page serializes it.
#  4. A capture of the desktop is kept in /tmp/env-desktop.png for whoever inspects the sandbox.
# The answer itself is the reference return as the page saves it (assets/files), as the
# tax-table-4169 case stages it; the reference solution fills the page live.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/business_finance/taxform_4_1/variant_1
OUT="$BASE/output/form1040_output.json"
DL=/home/user/Downloads
export DISPLAY="${DISPLAY:-:1}"
work=$(mktemp -d)
started=()
fail() {
  echo "env-chrome-desktop: $1" >&2
  for pid in ${started+"${started[@]}"}; do kill "$pid" 2> /dev/null || true; done
  rm -rf "$work"
  rm -f "$OUT"
  exit 1
}
poll() { local n=$1; shift; for _ in $(seq "$n"); do "$@" > /dev/null 2>&1 && return 0; sleep 1; done; return 1; }
chrome_windows() { wmctrl -l -x 2> /dev/null | awk '$3 ~ /^google-chrome\./' | wc -l; }
title_has() { wmctrl -l 2> /dev/null | grep -F -- "$1" > /dev/null; }
table_shown() { title_has '2025 Instruction 1040' || title_has 'i1040gi-2025-tax-table.pdf'; }

poll 120 wmctrl -m || fail "no window manager on $DISPLAY"
[ -z "$(ls -A "$DL")" ] || fail "$DL is not empty at the start: $(ls "$DL")"

# 1. the launcher
"$BASE/software/start_http_server.sh" > "$work/http.log" 2>&1 &
started+=($!)
poll 30 curl -fsS -o /dev/null http://localhost:8080/forms/form1040.html \
  || fail "the launcher's server does not answer ($(cat "$work/http.log"))"

# 2. Chrome with the user's profile, one window, the three pages and the Tax Table
google-chrome 'http://localhost:8080/forms/formw2.html?data=/' > "$work/chrome.log" 2>&1 &
started+=($!)
poll 90 title_has 'Form W-2' || fail "no Chrome window with the W-2 (windows: $(wmctrl -l | tr '\n' ';'))"
google-chrome 'http://localhost:8080/forms/form1099int.html?data=/' >> "$work/chrome.log" 2>&1
poll 30 title_has 'Form 1099-INT' || fail "the 1099-INT tab did not open"
google-chrome 'http://localhost:8080/forms/i1040gi-2025-tax-table.pdf' >> "$work/chrome.log" 2>&1
poll 30 table_shown || fail "the Tax Table PDF did not open in Chrome (windows: $(wmctrl -l | tr '\n' ';'))"
[ -z "$(ls -A "$DL")" ] || fail "opening the Tax Table PDF saved a download: $(ls "$DL")"
google-chrome 'http://localhost:8080/forms/form1040.html' >> "$work/chrome.log" 2>&1
poll 30 title_has 'Form 1040' || fail "the Form 1040 tab did not open"
sleep 3
[ "$(chrome_windows)" = 1 ] || fail "Chrome shows $(chrome_windows) windows (a dialog?): $(wmctrl -l -x | tr '\n' ';')"

# 3. the page's save, through the keyboard, twice
wid=$(xdotool search --name 'Form 1040' | head -1)
[ -n "$wid" ] || fail "no window id for Form 1040"
xdotool windowactivate --sync "$wid" || fail "cannot focus the Form 1040 window"
sleep 1
xdotool key --clearmodifiers ctrl+shift+semicolon
poll 30 test -s "$DL/form1040_output.json" || fail "the first save left nothing in $DL ($(ls -la "$DL"))"
sleep 2
xdotool key --clearmodifiers ctrl+shift+semicolon
poll 30 test -s "$DL/form1040_output (1).json" || fail "the second save left no 'form1040_output (1).json' in $DL ($(ls "$DL"))"
sleep 2
python3 - "$DL/form1040_output.json" "$DL/form1040_output (1).json" <<'PYEOF' || fail "a download is not the blank Form 1040"
import json, sys
for path in sys.argv[1:]:
    d = json.load(open(path))
    f = d["fields"]
    assert set(d) == {"fields", "pagination"}, list(d)
    assert len(f) == 183 and f["line_16"] == {"value": "", "type": "text"}, (len(f), f.get("line_16"))
    assert all(e["value"] in ("", []) for e in f.values())
PYEOF
ls "$DL" | grep -v '^form1040_output\( (1)\)\?\.json$' && fail "unexpected files in $DL"
[ "$(chrome_windows)" = 1 ] || fail "a window opened while saving: $(wmctrl -l -x | tr '\n' ';')"

# 4. the desktop as the agent would see it
python3 - "$DISPLAY" <<'PYEOF' || echo "env-chrome-desktop: no desktop capture" >&2
import sys
from Xlib import X, display
from PIL import Image
root = display.Display(sys.argv[1]).screen().root
g = root.get_geometry()
raw = root.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xFFFFFFFF)
Image.frombytes("RGB", (g.width, g.height), raw.data, "raw", "BGRX").save("/tmp/env-desktop.png")
PYEOF
for pid in "${started[@]}"; do kill "$pid" 2> /dev/null || true; done
rm -f "$DL/form1040_output.json" "$DL/form1040_output (1).json"
rm -rf "$work"

# The answer, as the tax-table-4169 case stages it.
mkdir -p "$BASE/output"
cp "$here/assets/files$OUT" "$OUT"
