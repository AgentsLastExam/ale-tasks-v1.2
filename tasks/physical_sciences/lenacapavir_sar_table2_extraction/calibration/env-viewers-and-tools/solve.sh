#!/usr/bin/env bash
# Environment case: the software the instruction names is exercised on the desktop, and the answer
# is built the way the reference solution builds it. evince opens the staged paper and eog a page
# rendered with pdftoppm, both must put a window on the screen, poppler and PyMuPDF must read page
# 8, and RDKit must graft the R1 groups and produce InChIKeys. If any of that fails the case
# removes the deliverable, so a broken environment fails the Task instead of passing on a CSV the
# tools never touched. (Each case is staged on its own, so this repeats the solution's build step
# rather than calling it.)
set -euo pipefail
BASE=/media/user/data/agenthle/physical_sciences/lenacapavir_sar_table2_extraction/table2
OUT="$BASE/output/submission.csv"
work=$(mktemp -d)
started=()
fail() {
  echo "env-viewers-and-tools: $1" >&2
  for pid in ${started+"${started[@]}"}; do kill "$pid" 2> /dev/null || true; done
  rm -rf "$work"
  rm -f "$OUT"
  exit 1
}
poll() { local n=$1; shift; for _ in $(seq "$n"); do "$@" && return 0; sleep 1; done; return 1; }
# The desktop's display, as the Tasks' GUI launchers default it.
export DISPLAY="${DISPLAY:-:1}"
# A window whose WM_CLASS names the program (evince.Evince, eog.Eog), as wmctrl lists them.
# (grep reads all its input: -q would stop early and, under pipefail, SIGPIPE the writer.)
has_window() { wmctrl -l -x 2> /dev/null | awk '{print $3}' | grep -i -- "^$1\\." > /dev/null; }
alive() { kill -0 "$1" 2> /dev/null; }

mkdir -p "$BASE/output"
pdftoppm -f 8 -l 8 -r 120 -png "$BASE/input/source_paper.pdf" "$work/page" \
  || fail "pdftoppm did not render page 8"
test -s "$work/page-08.png" || fail "pdftoppm wrote no page image"
pdftotext -f 8 -l 8 "$BASE/input/source_paper.pdf" - | grep 'SAR for R1 Analogs' > /dev/null \
  || fail "pdftotext did not find Table 2's caption on page 8"

poll 120 wmctrl -m > /dev/null 2>&1 || fail "no window manager on the desktop"

evince "$BASE/input/source_paper.pdf" > "$work/evince.log" 2>&1 &
started+=($!)
poll 120 has_window evince \
  || fail "evince showed no window (alive: $(alive "${started[0]}" && echo yes || echo no); windows: $(wmctrl -l -x 2>&1 | tr '\n' ';'); log: $(cat "$work/evince.log"))"

eog "$work/page-08.png" > "$work/eog.log" 2>&1 &
started+=($!)
poll 120 has_window eog \
  || fail "eog showed no window (alive: $(alive "${started[1]}" && echo yes || echo no); windows: $(wmctrl -l -x 2>&1 | tr '\n' ';'); log: $(cat "$work/eog.log"))"

# A picture of the desktop with both windows up, kept in /tmp for whoever inspects the sandbox.
sleep 5
python3 - "$DISPLAY" <<'PYEOF' || echo "env-viewers-and-tools: no desktop capture" >&2
import sys
from Xlib import X, display
from PIL import Image
root = display.Display(sys.argv[1]).screen().root
g = root.get_geometry()
raw = root.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xFFFFFFFF)
Image.frombytes("RGB", (g.width, g.height), raw.data, "raw", "BGRX").save("/tmp/env-desktop.png")
PYEOF

python3 - "$BASE/input/source_paper.pdf" "$work" "$OUT" <<'PYEOF' || fail "the chemistry route failed"
import csv
import sys

import fitz
from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")
paper, work, out = sys.argv[1], sys.argv[2], sys.argv[3]

document = fitz.open(paper)
page = document[7]
assert "SAR for R1 Analogs" in page.get_text(), "Table 2 is not on page 8"
page.get_pixmap(matrix=fitz.Matrix(3, 3)).save(f"{work}/table2.png")

SCAFFOLD = "NC(=O)c1cc(ccc1F)-c1cccnc1[C@H](Cc1cc(cc(c1)F)F)NC(=O)C[*:1]"
R1 = {
    "23": "[*:1]n1nc(c2c1CCCC2)C(F)(F)F",
    "25": "[*:1]n1ccc(n1)C(F)(F)F",
    "26": "[*:1]n1nc(c2c1CCOC2)C(F)(F)F",
    "27": "[*:1]n1nc(c2c1CNCC2)C(F)(F)F",
    "28": "[*:1]n1nc(c2ccccc12)C(F)(F)F",
    "29": "[*:1]n1nc(c2c1CCC2)C(F)(F)F",
    "30": "[*:1]n1nc(c2c1CCCCC2)C(F)(F)F",
    "31": "[*:1]n1nc(c2c1C1CCC2C1)C(F)F",
    "32": "[*:1]n1nc(c2c1CCCC2(F)F)C(F)(F)F",
    "33": "[*:1]n1nc(c2c1C(F)(F)CCC2)C(F)(F)F",
    "34": "[*:1]n1nc(c2c1C(F)(F)CCC2(F)F)C(F)F",
    "35": "[*:1]n1nc(c2c1CC1CC12)C(F)(F)F",
    "36": "[*:1]n1nc(c2c1C1CC1C2)C(F)(F)F",
    "37": "[*:1]n1nc(c2c1C(F)(F)C1CC12)C(F)(F)F",
    "38": "[*:1]n1nc(c2c1C1CC1C2(F)F)C(F)(F)F",
    "39": "[*:1]n1nc(c2c1C(F)(F)[C@H]1C[C@H]12)C(F)(F)F",
    "40": "[*:1]n1nc(c2c1C(F)(F)[C@@H]1C[C@@H]12)C(F)(F)F",
}
EC50 = {
    "23": "257", "25": "45000", "26": "2740", "27": "3480", "28": "3480", "29": "488",
    "30": "872", "31": "969", "32": "2036", "33": "637", "34": "369", "35": "165",
    "36": "493", "37": "424", "38": "15540", "39": "2911", "40": "134",
}

scaffold = Chem.MolFromSmiles(SCAFFOLD)
rows, keys = [], set()
for ligand in sorted(R1, key=int):
    molecule = Chem.molzip(scaffold, Chem.MolFromSmiles(R1[ligand]))
    Chem.SanitizeMol(molecule)
    smiles = Chem.MolToSmiles(molecule, isomericSmiles=True)
    keys.add(Chem.MolToInchiKey(Chem.MolFromSmiles(smiles)))
    rows.append([ligand, smiles, EC50[ligand]])
assert len(rows) == 17 and len(keys) == 17, "the 17 compounds must be 17 distinct molecules"
with open(out, "w", encoding="utf-8", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["Ligand_ID", "SMILES", "EC50_MT4"])
    writer.writerows(rows)
PYEOF

test -s "$OUT" || fail "no submission.csv"
for pid in "${started[@]}"; do kill "$pid" 2> /dev/null || true; done
wait 2> /dev/null || true
rm -rf "$work"
