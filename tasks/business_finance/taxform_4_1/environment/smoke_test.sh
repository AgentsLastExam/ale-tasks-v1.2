#!/usr/bin/env bash
# Build-time smoke test, run as the agent with a scratch HOME (usage: smoke_test.sh <task dir>).
set -euo pipefail
BASE=$1
mkdir -p "$HOME"
fail() { echo "smoke test: $*" >&2; exit 1; }

# The staged task directory: exactly these files, one modification time, no web fonts, no 2026 label,
# no tax rates in the narrative, and the IRS's Tax Table pages.
cd "$BASE"
expected='input/README.md
input/form1099int_input.json
input/forms/form-handler.js
input/forms/form1040.html
input/forms/form1040.pdf
input/forms/form1099int.html
input/forms/form1099int.pdf
input/forms/formw2.html
input/forms/formw2.pdf
input/forms/i1040gi-2025-tax-table.pdf
input/forms/shared-form.css
input/forms/ssn-fields.js
input/formw2_input.json
input/instruction.txt
software/start_http_server.sh'
[ "$(find . -type f -printf '%P\n' | LC_ALL=C sort)" = "$expected" ] || fail "unexpected files: $(find . -type f -printf '%P ')"
[ -d output ] && [ -z "$(ls -A output)" ] || fail "output/ is not an empty directory"
[ -w output ] && [ -w . ] && [ -k . ] && [ ! -O . ] || fail "incorrect working directory permissions"
[ -z "$(find input software \( -writable -o -user user \) -print -quit)" ] || fail "staged sources are not read-only"
[ "$(find . -printf '%T@\n' | sort -u | wc -l)" = 1 ] || fail "inputs carry more than one modification time"
! grep -rqi 'googleapis' input || fail "a page still loads web fonts"
! grep -q 2026 input/forms/formw2.html || fail "the W-2 page still says 2026"
grep -q 'Form 1099-INT' input/instruction.txt || fail "the narrative does not name the 1099-INT"
! grep -qE '11,925|brackets' input/instruction.txt || fail "the narrative still gives tax rates"
pdfinfo input/forms/formw2.pdf | grep -q '^Title: *2025 Form W-2$' || fail "formw2.pdf is not the 2025 W-2"
pdfinfo input/forms/form1099int.pdf | grep -q '^Title: *Form 1099-INT' || fail "form1099int.pdf is not the 1099-INT"
table=input/forms/i1040gi-2025-tax-table.pdf
pdfinfo "$table" | grep -q '^Title: *2025 Instruction 1040$' || fail "$table is not from the 2025 i1040"
pdfinfo "$table" | grep -q '^Pages: *13$' || fail "$table does not have the 13 pages 68-80"
pdftotext -layout "$table" "$HOME/table.txt"
grep -q '2025 Tax Table' "$HOME/table.txt" || fail "$table has no 2025 Tax Table"
grep -q '2025 Tax Computation Worksheet' "$HOME/table.txt" || fail "$table has no Tax Computation Worksheet"
rm "$HOME/table.txt"

# The software the instruction names.
google-chrome --version | grep -qx 'Google Chrome 158\.0\.8127\.88 *' || fail "google-chrome --version: $(google-chrome --version)"
node --version | grep -q '^v24\.' || fail "node is not Node.js 24"
node -e 'if (typeof WebSocket !== "function") process.exit(1)' || fail "Node.js has no WebSocket"
python3 -c 'import sys, http.server; assert sys.version_info[:2] == (3, 12)' || fail "python3 is not 3.12"
command -v netstat > /dev/null && command -v ss > /dev/null || fail "netstat or ss is missing"

# The launcher serves input/ on localhost:8080 and every page, data file and PDF loads.
work=$(mktemp -d)
"$BASE/software/start_http_server.sh" > "$work/http.log" 2>&1 &
server=$!
trap 'kill $server 2> /dev/null || true; rm -rf "$work"' EXIT
for _ in $(seq 30); do curl -fsS -o /dev/null http://localhost:8080/forms/form1040.html && break || sleep 1; done
for p in forms/form1040.html forms/formw2.html forms/form1099int.html forms/form-handler.js \
         forms/shared-form.css forms/ssn-fields.js forms/form1040.pdf forms/formw2.pdf \
         forms/form1099int.pdf forms/i1040gi-2025-tax-table.pdf formw2_input.json \
         form1099int_input.json instruction.txt README.md; do
  curl -fsS -o "$work/got" "http://localhost:8080/$p" || fail "localhost:8080/$p does not load"
  cmp -s "$work/got" "input/$p" || fail "localhost:8080/$p differs from input/$p"
done

# Chrome renders each page; the source pages show the values their own scripts load from the JSON.
render() {  # url, pdf
  google-chrome --headless=new --user-data-dir="$work/profile" --virtual-time-budget=15000 \
    --print-to-pdf="$2" --no-pdf-header-footer "$1" > "$work/chrome.log" 2>&1 \
    || fail "Chrome could not render $1: $(tail -5 "$work/chrome.log")"
  pdftotext -layout "$2" "$2.txt"
}
render 'http://localhost:8080/forms/formw2.html?data=/' "$work/w2.pdf"
for v in 52000.00 5800.00 'Coastal Analytics Inc.' 'Lisa M.' 'Wage and Tax Statement' 2025; do
  grep -qF "$v" "$work/w2.pdf.txt" || fail "the rendered W-2 lacks '$v'"
done
pdfinfo "$work/w2.pdf" | grep -q '^Title: *Form W-2 – Wage and Tax Statement 2025$' || fail "the W-2 page's title is not 2025"
render 'http://localhost:8080/forms/form1099int.html?data=/' "$work/int.pdf"
for v in 450.00 120.00 'Harbor Point Savings Bank' 'Lisa M. Chen' 487-61-3295; do
  grep -qF "$v" "$work/int.pdf.txt" || fail "the rendered 1099-INT lacks '$v'"
done
render 'http://localhost:8080/forms/form1040.html' "$work/f1040.pdf"
for v in 'Single or MFS, $15,750' 'Save Results'; do
  grep -qF "$v" "$work/f1040.pdf.txt" || fail "the rendered Form 1040 lacks '$v'"
done
echo "smoke test passed"
