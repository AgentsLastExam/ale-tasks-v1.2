#!/usr/bin/env bash
# Environment check on the desktop, as the agent and offline:
# 1. software/open_codebook.sh shows the codebook in Evince (screenshot).
# 2. software/open_dataset.sh opens a temporary copy of the dataset in Calc, which shows no tip or
#    recovery dialog and leaves no lock file under input/ (screenshot).
# 3. Control: Calc with a fresh profile shows its Tip of the Day, which the agent's profile turns off.
# 4. Through Calc's own window (keystrokes only) row 2's 39 codes are typed into a workbook that
#    already holds the other rows, and Ctrl+S saves it as XLSX ("Keep current format"). That
#    GUI-saved workbook is the case's final state, so the reward is 1 exactly when every step works
#    and Calc's GUI save scores in full.
# Evidence (screenshots, window lists, result.txt) goes to output/gui-check/.
set +e
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base
out=$T/output
book=$out/ai_addiction_annotations_output.xlsx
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
wait_for() {  # a visible window whose title matches $1, for up to $2 s
  for _ in $(seq 1 "$2"); do
    sleep 1
    windows | grep -qE "$1" && return 0
  done
  return 1
}
stop_office() { pkill -9 -u "$(id -u)" -f soffice 2> /dev/null; sleep 3; }

# 1. The codebook in Evince, through the Task's launcher.
"$T/software/open_codebook.sh" > "$work/codebook.log" 2>&1
if wait_for 'Codebook|codebook' 60; then
  sleep 5
  shot evince-codebook.png
  echo "evince: $(windows)" >> "$check/windows.txt"
  pass "Evince shows the codebook"
else
  fail "no Evince window"; echo "evince: $(windows)" >> "$check/windows.txt"; cat "$work/codebook.log" >> "$check/result.txt"
fi
pkill -u "$(id -u)" -x evince 2> /dev/null; sleep 2

# 2. The dataset in Calc, through the Task's launcher: a temporary copy, no dialog, no lock in input/.
"$T/software/open_dataset.sh" > "$work/dataset.log" 2>&1
cat "$work/dataset.log" >> "$check/result.txt"
if wait_for 'ai_addiction_dataset_n95' 180; then
  sleep 10
  shot calc-dataset.png
  echo "dataset: $(windows)" >> "$check/windows.txt"
  if windows | grep -qiE 'Tip of the Day|Document Recovery|Welcome|What.s New'; then fail "the agent's profile showed a dialog"
  else pass "Calc opened the dataset copy with no dialog"; fi
  ls -a "$T/input" > "$work/input.ls"
  if grep -q 'lock' "$work/input.ls"; then fail "a lock file under input/: $(tr '\n' ' ' < "$work/input.ls")"
  else pass "nothing written under input/ ($(tr '\n' ' ' < "$work/input.ls"))"; fi
  copy=$(sed -n 's/^Opened a copy of the dataset in LibreOffice Calc: //p' "$work/dataset.log")
  if [ -n "$copy" ] && ls -a "$(dirname "$copy")" | grep -q 'lock'; then pass "Calc's lock file is beside the copy, $copy"
  else fail "no lock file beside the copy $copy"; fi
else
  fail "no Calc window for the dataset copy"; echo "dataset: $(windows)" >> "$check/windows.txt"
fi
stop_office

# 3. Control: a fresh LibreOffice profile shows the Tip of the Day the agent's profile turns off.
libreoffice "-env:UserInstallation=file://$work/fresh-profile" --calc > "$work/fresh.log" 2>&1 &
if wait_for 'Tip of the Day' 180; then pass "control: a fresh profile shows Tip of the Day"; shot control-tip.png
else fail "control: no Tip of the Day with a fresh profile"; fi
echo "fresh: $(windows)" >> "$check/windows.txt"
stop_office

# 4. Calc's GUI types row 2 and saves the workbook as XLSX.
cp "$here/assets/files/tmp/reddit-case/prefilled.xlsx" "$book"
codes=$(python3 -c "
import json
from openpyxl.utils import get_column_letter
row = json.load(open('$here/assets/row2.json'))['codes']
print(' '.join(str(row[get_column_letter(c)]) for c in range(6, 45)))")
libreoffice --calc --norestore "$book" > "$work/agent.log" 2>&1 &
if wait_for 'ai_addiction_annotations_output' 180; then
  sleep 10
  echo "agent: $(windows)" >> "$check/windows.txt"
  xdotool search --onlyvisible --name 'ai_addiction_annotations_output' windowactivate --sync
  xdotool key --clearmodifiers Escape
  xdotool key --clearmodifiers ctrl+Home; sleep 0.5
  xdotool key Down; sleep 0.3
  xdotool key --repeat 5 --delay 80 Right; sleep 0.8   # F2
  for v in $codes; do
    xdotool type --delay 60 "$v"; xdotool key Tab; sleep 0.15
  done
  xdotool key Return; sleep 2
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
else
  fail "no Calc window for the output workbook"; tail -20 "$work/agent.log" >> "$check/result.txt"
fi
stop_office
rm -f "$out"/.~lock.*
python3 - "$book" "$here/assets/row2.json" >> "$check/result.txt" <<'PY'
import json, sys
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
sheet = load_workbook(sys.argv[1], data_only=True).worksheets[0]
want = json.load(open(sys.argv[2]))["codes"]
got = {get_column_letter(c): sheet.cell(2, c).value for c in range(6, 45)}
print("row 2 after the GUI save:", "as typed" if all(got[k] == want[k] for k in want) else f"differs: {got}")
PY
cp "$work"/*.log "$check"/ 2> /dev/null
if [ "$ok" != 6 ]; then
  echo "$ok of 6 checks passed" >> "$check/result.txt"
  mv "$book" "$check/not-delivered.xlsx" 2> /dev/null
fi
rm -rf "$work"
exit 0
