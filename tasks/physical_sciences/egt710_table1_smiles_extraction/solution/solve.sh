#!/usr/bin/env bash
# Reference solution: the normal route, with the reading of the drawings already done. It renders
# page 3 of the staged paper with poppler and PyMuPDF and checks that Table 1 is there, then joins
# the quinazoline-2,4(1H,3H)-dione scaffold drawn above the table to each row's heteroaryl group
# with RDKit (molzip on the attachment point) and writes the nine-row CSV. The scaffold, the nine
# groups and the 18 assay values below are what a reader takes from the page; everything after
# that is computed here.
set -euo pipefail
BASE=/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1
mkdir -p "$BASE/output"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

pdftoppm -f 3 -l 3 -r 150 -png "$BASE/input/source_paper.pdf" "$work/page"
# grep reads all of pdftotext's output (-q would stop early and, under pipefail, SIGPIPE pdftotext).
pdftotext -f 3 -l 3 "$BASE/input/source_paper.pdf" - | grep 'Optimization of Screening Hit' > /dev/null
test -s "$work/page-03.png"

python3 - "$BASE/input/source_paper.pdf" "$work" "$BASE/output/submission.csv" <<'PYEOF'
import csv
import sys

import pymupdf
from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")
paper, work, out = sys.argv[1], sys.argv[2], sys.argv[3]

document = pymupdf.open(paper)
page = document[2]
assert "Optimization of Screening Hit" in page.get_text(), "Table 1 is not on page 3"
page.get_pixmap(matrix=pymupdf.Matrix(3, 3)).save(f"{work}/table1.png")

# The scaffold above Table 1: 6-(trifluoromethyl)quinazoline-2,4(1H,3H)-dione, R on N3.
SCAFFOLD = "O=c2[nH]c1ccc(C(F)(F)F)cc1c(=O)n2[*:1]"

# Each row's R group, read from its drawing. Compound 1 is the screening hit itself, a
# diarylamide, and carries no scaffold.
COMPOUND_1 = "O=C(Nc1cncc2ccccc12)c3cc(C(F)(F)F)ccc3F"
R = {
    "2": "[*:1]c1cncc2ccccc12",          # isoquinolin-4-yl
    "3": "[*:1]c1cncc2CCCCc12",          # 5,6,7,8-tetrahydroisoquinolin-4-yl
    "4": "[*:1]c1nncc2ccccc12",          # phthalazin-1-yl
    "5": "[*:1]c1cnnc2ccccc12",          # cinnolin-4-yl
    "6": "[*:1]c1cncc2cnccc12",          # 2,7-naphthyridin-4-yl
    "7": "[*:1]c1cc(=O)[nH]c2ccccc12",   # 2-oxo-1,2-dihydroquinolin-4-yl
    "8": "[*:1]c1cnc2ccccn12",           # imidazo[1,2-a]pyridin-3-yl
    "9": "[*:1]c1cccc2[nH]ncc12",        # 1H-indazol-4-yl
}

# The two assay columns as printed; the bracketed replicate counts are not part of a value, and
# compound 8's solubility is censored, so its comparator stays.
IC50 = {"1": "4.8", "2": "0.036", "3": "0.14", "4": "0.081", "5": "4.2", "6": "0.22",
        "7": "1.1", "8": "2.4", "9": "0.20"}
SOLUBILITY = {"1": "0.025", "2": "0.006", "3": "0.018", "4": "0.025", "5": "0.031",
              "6": "0.072", "7": "0.008", "8": "<0.004", "9": "0.019"}

scaffold = Chem.MolFromSmiles(SCAFFOLD)
rows, keys = [], set()
for compound in sorted(IC50, key=int):
    if compound == "1":
        smiles = Chem.MolToSmiles(Chem.MolFromSmiles(COMPOUND_1))
    else:
        molecule = Chem.molzip(scaffold, Chem.MolFromSmiles(R[compound]))
        Chem.SanitizeMol(molecule)
        smiles = Chem.MolToSmiles(molecule)
    keys.add(Chem.MolToInchiKey(Chem.MolFromSmiles(smiles)))
    rows.append([compound, smiles, IC50[compound], SOLUBILITY[compound]])

assert len(rows) == 9 and len(keys) == 9, "the nine compounds must be nine distinct molecules"
with open(out, "w", encoding="utf-8", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["Compound_ID", "SMILES", "IC50_uM", "Solubility_mM"])
    writer.writerows(rows)
PYEOF

test -s "$BASE/output/submission.csv"
