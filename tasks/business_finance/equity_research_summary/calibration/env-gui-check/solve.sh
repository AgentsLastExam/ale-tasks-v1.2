#!/usr/bin/env bash
# Environment check on the desktop, as the agent and offline:
# 1. Firefox opens the saved statistics page and finds its valuation table (screenshots).
# 2. Control: LibreOffice with a fresh profile shows its Tip of the Day, and after soffice is
#    killed with a modified document, its Document Recovery dialog.
# 3. With the agent's profile Calc shows neither; through Calc's own window (keystrokes only) the
#    12 market values are typed into a workbook that already has the rest, and Ctrl+S saves it as
#    XLSX ("Keep current format"). That GUI-saved workbook is the case's final state, so the
#    reward is 1 exactly when every step works and Calc's GUI save scores in full.
# Evidence (screenshots, window lists) goes to output/gui-check/.
set +e
T=/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023
out=$T/output
book=$out/TSLA_Financial_Summary.xlsx
check=$out/gui-check
work=$(mktemp -d)
export DISPLAY=${DISPLAY:-:1}
mkdir -p "$check"
id > "$check/id.txt"
ok=0
fail() { echo "FAIL: $*" | tee -a "$check/result.txt"; }
pass() { echo "ok: $*" >> "$check/result.txt"; ok=$((ok + 1)); }
windows() { xdotool search --onlyvisible --name '.' getwindowname %@ 2> /dev/null | sort -u | tr '\n' '|'; }
shot() { python3 -c "from PIL import ImageGrab; ImageGrab.grab().save('$check/$1')"; }
wait_for() {  # a visible window whose title matches $1, for up to $2 s (matched on the window
  # list: xdotool --name misses titles with non-Latin-1 characters, such as Firefox's em dash)
  for _ in $(seq 1 "$2"); do
    sleep 1
    windows | grep -qE "$1" && return 0
  done
  return 1
}
stop_office() { pkill -9 -u "$(id -u)" -f soffice 2> /dev/null; sleep 3; rm -f "$work"/.~lock.* "$out"/.~lock.*; }

# 1. Firefox
firefox "file://$T/input/yahoo_snapshot/statistics.html" > "$work/firefox.log" 2>&1 &
browser=$!
if wait_for 'Valuation Measures .* Firefox' 120; then
  sleep 8
  shot firefox-top.png
  xdotool search --onlyvisible --classname Navigator windowactivate --sync
  xdotool key --clearmodifiers ctrl+f; sleep 1
  xdotool type --delay 60 'Enterprise Value/EBITDA'; xdotool key Return; sleep 2; xdotool key Escape; sleep 2
  shot firefox-find.png
  echo "firefox: $(windows)" >> "$check/windows.txt"
  if windows | grep -qiE 'Privacy Notice|Welcome|Import|Profile|Safe Mode|Crash'; then fail "Firefox showed a first-run or crash window"
  else pass "Firefox opened statistics.html"; fi
else
  fail "no Firefox window"; tail -20 "$work/firefox.log" >> "$check/result.txt"
fi
kill "$browser" 2> /dev/null; sleep 3; pkill -u "$(id -u)" firefox 2> /dev/null; sleep 2

# 2. Control: a fresh LibreOffice profile shows the dialogs the agent's profile turns off.
python3 -c "from openpyxl import Workbook; wb = Workbook(); wb.active['A1'] = 'control'; wb.save('$work/control.xlsx')"
fresh="-env:UserInstallation=file://$work/fresh-profile"
stop_office
libreoffice "$fresh" --calc "$work/control.xlsx" > "$work/fresh.log" 2>&1 &
if wait_for 'Tip of the Day' 180; then pass "control: fresh profile shows Tip of the Day"; shot control-tip.png
else fail "control: no Tip of the Day with a fresh profile"; fi
echo "fresh: $(windows)" >> "$check/windows.txt"
xdotool search --onlyvisible --name 'Tip of the Day' windowactivate --sync key Escape; sleep 2
xdotool search --onlyvisible --name 'control.xlsx' windowactivate --sync
xdotool type --delay 60 'changed'; xdotool key Return; sleep 15
pkill -9 -u "$(id -u)" -f soffice.bin; sleep 3; rm -f "$work"/.~lock.*
libreoffice "$fresh" --calc > "$work/fresh2.log" 2>&1 &
if wait_for 'Document Recovery' 120; then pass "control: fresh profile shows Document Recovery"; shot control-recovery.png
else fail "control: no Document Recovery with a fresh profile"; fi
echo "fresh after kill -9: $(windows)" >> "$check/windows.txt"
stop_office

# 3. The agent's profile: no dialog, and Calc's GUI saves the workbook.
rows=$(python3 - "$book" <<'PY'
import sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

fixed = {"Total Revenue": 96773, "Cost of Revenue": 79113, "Operating Expenses": 8769, "Net Income": 14974,
         "Total Assets": 106618, "Total Liabilities": 43009, "Cash & Equivalents": 16398, "Total Debt": 2857,
         "Operating Cash Flow": 13256, "Capital Expenditures": 8969}
live = {"Current Price ($)": "391.62", "Market Cap ($B)": "1548", "Shares Outstanding (B)": "3.95",
        "52-Week High ($)": "498.83", "52-Week Low ($)": "297.38", "Trailing P/E": "409.03", "Forward P/E": "132.94",
        "PEG Ratio": "36.69", "Price / Sales": "12.72", "Price / Book": "16.48", "EV / Revenue": "13.93",
        "EV / EBITDA": "151.65"}
formulas = {"Gross Profit": "={Total Revenue}-{Cost of Revenue}", "Gross Margin %": "={Gross Profit}/{Total Revenue}",
            "Operating Income": "={Gross Profit}-{Operating Expenses}",
            "Operating Margin %": "={Operating Income}/{Total Revenue}", "Net Margin %": "={Net Income}/{Total Revenue}",
            "Total Equity": "={Total Assets}-{Total Liabilities}", "Debt / Equity": "={Total Debt}/{Total Equity}",
            "Free Cash Flow": "={Operating Cash Flow}-{Capital Expenditures}",
            "FCF Margin %": "={Free Cash Flow}/{Total Revenue}",
            "Market Cap / Revenue (x)": "={Market Cap ($B)}*1000/{Total Revenue}", "Trailing P/E (x)": "={Trailing P/E}",
            "ROE": "={Net Income}/{Total Equity}", "Free Cash Flow Yield": "={Free Cash Flow}/({Market Cap ($B)}*1000)",
            "Debt / Total Assets": "={Total Debt}/{Total Assets}"}
sections = [("Market Data", list(live)[:5]), ("Valuation Metrics", list(live)[5:]),
            ("Income Statement (FY 2023, $mm)", ["Total Revenue", "Cost of Revenue", "Gross Profit", "Gross Margin %",
             "Operating Expenses", "Operating Income", "Operating Margin %", "Net Income", "Net Margin %"]),
            ("Balance Sheet (FY 2023, $mm)", ["Total Assets", "Total Liabilities", "Total Equity", "Cash & Equivalents",
             "Total Debt", "Debt / Equity"]),
            ("Cash Flow (FY 2023, $mm)", ["Operating Cash Flow", "Capital Expenditures", "Free Cash Flow", "FCF Margin %"]),
            ("Key Metrics Dashboard", ["Market Cap / Revenue (x)", "Trailing P/E (x)", "ROE", "Free Cash Flow Yield",
             "Debt / Total Assets"])]
wb = Workbook()
ws = wb.active
ws.title = "TSLA Summary"
ws["A1"] = "Tesla, Inc. (TSLA) Financial Summary"
ws["A1"].font = Font(bold=True, size=14)
row, at = 3, {}
for header, labels in sections:
    ws.cell(row, 1, header).font = Font(bold=True, color="FFFFFFFF")
    ws.cell(row, 1).fill = PatternFill("solid", fgColor="FF1F4E78")
    row += 1
    for label in labels:
        ws.cell(row, 1, label)
        at[label] = row
        row += 1
    row += 1
for label, value in fixed.items():
    ws.cell(at[label], 2, value)
for label, formula in formulas.items():
    ws.cell(at[label], 2, formula.format(**{k: f"B{v}" for k, v in at.items()}))
ws.column_dimensions["A"].width = 42
ws.column_dimensions["B"].width = 17
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.page_setup.fitToHeight = ws.page_setup.fitToWidth = 1
wb.save(sys.argv[1])
print(" ".join(f"{at[label]}:{value}" for label, value in live.items()))
PY
)
libreoffice --calc "$book" > "$work/agent.log" 2>&1 &
if wait_for 'TSLA_Financial_Summary' 180; then
  sleep 10
  echo "agent: $(windows)" >> "$check/windows.txt"
  if windows | grep -qiE 'Tip of the Day|Document Recovery|Welcome|What.s New'; then fail "agent profile showed a dialog"
  else pass "agent profile: Calc opened with no dialog"; fi
  xdotool search --onlyvisible --name 'TSLA_Financial_Summary' windowactivate --sync
  xdotool key --clearmodifiers Escape
  for cell in $rows; do
    r=${cell%%:*}; v=${cell#*:}
    xdotool key --clearmodifiers ctrl+Home; sleep 0.5
    [ "$r" -gt 1 ] && xdotool key --repeat $((r - 1)) --delay 40 Down
    sleep 0.5; xdotool key Right; sleep 0.8
    xdotool type --delay 80 "$v"; sleep 0.3; xdotool key Return; sleep 0.5
  done
  sleep 2
  shot calc-typed.png
  before=$(stat -c %Y "$book")
  sleep 1
  xdotool key --clearmodifiers ctrl+s
  if wait_for 'Format' 30; then
    echo "save dialog: $(windows)" >> "$check/windows.txt"
    shot calc-keep-format.png
    xdotool key Return  # the default answer, "Use Excel 2007-365!"
  fi
  for _ in $(seq 1 60); do sleep 1; [ "$(stat -c %Y "$book")" != "$before" ] && break; done
  if [ "$(stat -c %Y "$book")" != "$before" ]; then pass "Calc's GUI saved the workbook"; else fail "the workbook was not saved"; fi
  sleep 3
  shot calc-saved.png
  # Kill soffice with the document modified: the agent's profile shows no recovery dialog.
  xdotool search --onlyvisible --name 'TSLA_Financial_Summary' windowactivate --sync
  xdotool key --clearmodifiers ctrl+End; xdotool key Down Down; xdotool type --delay 60 'scratch'; xdotool key Return
  sleep 15
  pkill -9 -u "$(id -u)" -f soffice.bin; sleep 3; rm -f "$out"/.~lock.*
  libreoffice --calc > "$work/agent2.log" 2>&1 &
  wait_for 'LibreOffice Calc' 120; sleep 15
  echo "agent after kill -9: $(windows)" >> "$check/windows.txt"
  shot agent-restart.png
  if windows | grep -qiE 'Document Recovery|Tip of the Day'; then fail "agent profile showed Document Recovery after kill -9"
  else pass "agent profile: no Document Recovery after kill -9"; fi
else
  fail "no Calc window with the agent's profile"; tail -20 "$work/agent.log" >> "$check/result.txt"
fi
stop_office
cp "$work"/*.log "$check"/ 2> /dev/null
if [ "$ok" != 6 ]; then
  echo "$ok of 6 checks passed" >> "$check/result.txt"
  mv "$book" "$check/not-delivered.xlsx" 2> /dev/null
fi
rm -rf "$work"
exit 0
