#!/usr/bin/env bash
# Positive: the reference solution's live route (solution/solve.sh and fill_return.mjs,
# copied unchanged but for the default below) with FORMAT=cents: Chrome on the desktop, the
# launcher's pages read, the tax looked up in the staged Tax Table, and Form 1040 filled with every
# amount written with cents (tax 4169.00, refund 1631.00), Save Results clicked and the download
# moved into output/.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/business_finance/taxform_4_1/variant_1
FORMAT=${FORMAT:-cents}
export DISPLAY=${DISPLAY:-:1}
work=$(mktemp -d)
pids=()
cleanup() {
  for p in ${pids+"${pids[@]}"}; do kill "$p" 2> /dev/null || true; done
  wait 2> /dev/null || true
  for _ in 1 2 3 4 5; do rm -rf "$work" 2> /dev/null && return 0; sleep 1; done
}
trap cleanup EXIT
poll() { local n=$1; shift; for _ in $(seq "$n"); do "$@" > /dev/null 2>&1 && return 0; sleep 1; done; return 1; }

poll 120 wmctrl -m || { echo "no desktop on $DISPLAY" >&2; exit 1; }
"$BASE/software/start_http_server.sh" > "$work/http.log" 2>&1 &
pids+=($!)
poll 30 curl -fsS -o /dev/null http://localhost:8080/forms/form1040.html \
  || { echo "the launcher's server does not answer: $(cat "$work/http.log")" >&2; exit 1; }

google-chrome --user-data-dir="$work/profile" --remote-debugging-port=9222 --new-window about:blank \
  > "$work/chrome.log" 2>&1 &
pids+=($!)
poll 60 curl -fsS -o /dev/null http://127.0.0.1:9222/json/version \
  || { echo "Chrome's DevTools port did not open: $(tail -20 "$work/chrome.log")" >&2; exit 1; }

node "$here/fill_return.mjs" 9222 "$FORMAT" "$BASE/input/forms/i1040gi-2025-tax-table.pdf" \
  "$BASE/output/form1040_output.json"
test -s "$BASE/output/form1040_output.json"
