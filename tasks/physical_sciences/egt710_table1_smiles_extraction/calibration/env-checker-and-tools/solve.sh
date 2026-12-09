#!/usr/bin/env bash
# Environment case: the software the instruction names is exercised on the desktop before the
# answer is written, and a broken piece fails the case (the deliverable is removed).
#  1. The editor's server answers on 127.0.0.1:8089 with Ketcher's page and its main script.
#  2. The Task's launcher, software/open_checker.sh, puts a Firefox window showing Ketcher on screen.
#  3. Ketcher validates a SMILES offline, in that Firefox: a check page served from the same app
#     loads the editor, sets compound 2 with ketcher.setMolecule, reads it back with
#     ketcher.getSmiles, and reports the result in its window title; RDKit must find the same
#     molecule in what Ketcher returned.
#  4. evince opens the paper and eog a page rendered with pdftoppm.
# A capture of the desktop is kept in /tmp/env-desktop.png for whoever inspects the sandbox. The
# answer itself is built the way the reference solution builds it (each case is staged alone).
set -euo pipefail
BASE=/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1
OUT="$BASE/output/submission.csv"
SMILES='O=c2[nH]c1ccc(C(F)(F)F)cc1c(=O)n2c3cncc4ccccc34'
export DISPLAY="${DISPLAY:-:1}"
work=$(mktemp -d)
started=()
fail() {
  echo "env-checker-and-tools: $1" >&2
  for pid in ${started+"${started[@]}"}; do kill "$pid" 2> /dev/null || true; done
  rm -rf "$work"
  rm -f "$OUT"
  exit 1
}
poll() { local n=$1; shift; for _ in $(seq "$n"); do "$@" && return 0; sleep 1; done; return 1; }
# (grep and sed read all their input: -q or -m1 would stop early and, under pipefail, SIGPIPE the writer.)
has_class() { wmctrl -l -x 2> /dev/null | awk '{print $3}' | grep -i -- "^$1\\." > /dev/null; }
# The title of the first window whose title matches (grep options and pattern as arguments).
title_matching() { wmctrl -l 2> /dev/null | sed -E 's/^[^ ]+ +[^ ]+ +[^ ]+ //' | grep "$@" | sed -n 1p | grep .; }
mkdir -p "$BASE/output"

# 1. the service
poll 60 curl -fsS --max-time 3 -o "$work/index.html" http://127.0.0.1:8089/index.html \
  || fail "nothing answers on 127.0.0.1:8089"
grep -qi ketcher "$work/index.html" || fail "127.0.0.1:8089 does not serve Ketcher"
js=$(cd /opt/ketcher/app && find . -name '*.js' -printf '%s %P\n' | sort -n | tail -1 | cut -d' ' -f2)
type=$(curl -fsS --max-time 30 -o "$work/main.js" -w '%{content_type}' "http://127.0.0.1:8089/$js") \
  || fail "Ketcher's main script $js is not served"
case "$type" in *javascript*) ;; *) fail "$js is served as $type";; esac
cmp -s "$work/main.js" "/opt/ketcher/app/$js" || fail "$js is served truncated or changed"

poll 120 wmctrl -m > /dev/null 2>&1 || fail "no window manager on the desktop"

# 2. the launcher
"$BASE/software/open_checker.sh" > "$work/launcher.log" 2>&1 &
started+=($!)
poll 120 title_matching -i ketcher > /dev/null \
  || fail "no Ketcher window after open_checker.sh (windows: $(wmctrl -l 2>&1 | tr '\n' ';'); log: $(cat "$work/launcher.log"))"

# 3. a SMILES through Ketcher's own engine, in the same Firefox
cat > "$work/check.html" <<'HTML'
<!doctype html>
<html><head><meta charset="utf-8"><title>ALE-KETCHER-WAIT</title></head>
<body style="margin:0">
<iframe id="k" src="/index.html" style="width:100vw;height:100vh;border:0"></iframe>
<script>
const smiles = new URLSearchParams(location.search).get("smiles");
const started = Date.now();
async function run() {
  const w = document.getElementById("k").contentWindow;
  if (!w || !w.ketcher) {
    if (Date.now() - started > 150000) { document.title = "ALE-KETCHER-NOAPI"; return; }
    setTimeout(run, 1000); return;
  }
  try {
    await w.ketcher.setMolecule(smiles);
    const back = await w.ketcher.getSmiles();
    document.title = "ALE-KETCHER-OK " + back;
  } catch (e) {
    document.title = "ALE-KETCHER-ERROR " + String(e).slice(0, 120);
  }
}
window.addEventListener("load", () => setTimeout(run, 1000));
</script>
</body></html>
HTML
cat > "$work/serve_check.py" <<'PYEOF'
# Same origin as the app, so the check page can reach the editor's window.ketcher.
import functools, http.server, sys
work = sys.argv[1]
class H(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        if path.split("?", 1)[0] == "/ale-check.html":
            return f"{work}/check.html"
        return super().translate_path(path)
    def log_message(self, *a):
        pass
http.server.ThreadingHTTPServer(("127.0.0.1", 8090),
    functools.partial(H, directory="/opt/ketcher/app")).serve_forever()
PYEOF
python3 "$work/serve_check.py" "$work" > "$work/serve_check.log" 2>&1 &
started+=($!)
poll 30 curl -fsS --max-time 2 -o /dev/null http://127.0.0.1:8090/ale-check.html \
  || fail "the check page's server did not start"
encoded=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$SMILES")
firefox --new-window "http://127.0.0.1:8090/ale-check.html?smiles=$encoded" > "$work/check-ff.log" 2>&1 &
poll 180 title_matching 'ALE-KETCHER-\(OK\|NOAPI\|ERROR\)' > /dev/null \
  || fail "Ketcher did not answer the check page (windows: $(wmctrl -l 2>&1 | tr '\n' ';'))"
verdict=$(title_matching 'ALE-KETCHER-' | sed 's/ - Mozilla Firefox.*$//; s/ — Mozilla Firefox.*$//')
case "$verdict" in ALE-KETCHER-OK\ *) ;; *) fail "Ketcher's round trip failed: $verdict";; esac
returned=${verdict#ALE-KETCHER-OK }
python3 - "$SMILES" "$returned" <<'PYEOF' || fail "Ketcher returned a different molecule: $returned"
import sys
from rdkit import Chem
sent, back = (Chem.MolFromSmiles(s) for s in sys.argv[1:3])
assert back is not None and Chem.MolToInchiKey(sent) == Chem.MolToInchiKey(back), sys.argv[2]
PYEOF
echo "Ketcher round trip: $returned" > "$work/ketcher-roundtrip.txt"

# 4. the viewers
pdftoppm -f 3 -l 3 -r 110 -png "$BASE/input/source_paper.pdf" "$work/page" \
  || fail "pdftoppm did not render page 3"
evince "$BASE/input/source_paper.pdf" > "$work/evince.log" 2>&1 &
started+=($!)
poll 120 has_class evince || fail "evince showed no window (log: $(cat "$work/evince.log"))"
eog "$work/page-03.png" > "$work/eog.log" 2>&1 &
started+=($!)
poll 120 has_class eog || fail "eog showed no window (log: $(cat "$work/eog.log"))"

# The Ketcher check window on top for the capture.
wid=$(wmctrl -l | grep 'ALE-KETCHER-OK' | sed -n 1p | cut -d' ' -f1)
[ -n "$wid" ] && wmctrl -i -a "$wid" || true
sleep 4
python3 - "$DISPLAY" <<'PYEOF' || echo "env-checker-and-tools: no desktop capture" >&2
import sys
from Xlib import X, display
from PIL import Image
root = display.Display(sys.argv[1]).screen().root
g = root.get_geometry()
raw = root.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xFFFFFFFF)
Image.frombytes("RGB", (g.width, g.height), raw.data, "raw", "BGRX").save("/tmp/env-desktop.png")
PYEOF
cp "$work/ketcher-roundtrip.txt" /tmp/ketcher-roundtrip.txt

# The answer, built as the reference solution builds it.
python3 - "$OUT" <<'PYEOF' || fail "the chemistry route failed"
import csv
import sys
from rdkit import Chem, RDLogger
RDLogger.DisableLog("rdApp.*")
SCAFFOLD = "O=c2[nH]c1ccc(C(F)(F)F)cc1c(=O)n2[*:1]"
R = {"2": "[*:1]c1cncc2ccccc12", "3": "[*:1]c1cncc2CCCCc12", "4": "[*:1]c1nncc2ccccc12",
     "5": "[*:1]c1cnnc2ccccc12", "6": "[*:1]c1cncc2cnccc12", "7": "[*:1]c1cc(=O)[nH]c2ccccc12",
     "8": "[*:1]c1cnc2ccccn12", "9": "[*:1]c1cccc2[nH]ncc12"}
IC50 = {"1": "4.8", "2": "0.036", "3": "0.14", "4": "0.081", "5": "4.2", "6": "0.22",
        "7": "1.1", "8": "2.4", "9": "0.20"}
SOL = {"1": "0.025", "2": "0.006", "3": "0.018", "4": "0.025", "5": "0.031", "6": "0.072",
       "7": "0.008", "8": "<0.004", "9": "0.019"}
scaffold = Chem.MolFromSmiles(SCAFFOLD)
rows = [["1", Chem.MolToSmiles(Chem.MolFromSmiles("O=C(Nc1cncc2ccccc12)c3cc(C(F)(F)F)ccc3F")),
         IC50["1"], SOL["1"]]]
for c in sorted(R, key=int):
    m = Chem.molzip(scaffold, Chem.MolFromSmiles(R[c]))
    Chem.SanitizeMol(m)
    rows.append([c, Chem.MolToSmiles(m), IC50[c], SOL[c]])
with open(sys.argv[1], "w", encoding="utf-8", newline="") as handle:
    w = csv.writer(handle)
    w.writerow(["Compound_ID", "SMILES", "IC50_uM", "Solubility_mM"])
    w.writerows(rows)
PYEOF

test -s "$OUT" || fail "no submission.csv"
for pid in "${started[@]}"; do kill "$pid" 2> /dev/null || true; done
wait 2> /dev/null || true
rm -rf "$work"
