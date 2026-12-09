#!/usr/bin/env bash
# Reference solution: the normal route, with the reading of the drawings already done. It renders
# page 8 of the staged paper with poppler and PyMuPDF and checks that Table 2 is there, then joins
# the scaffold drawn above the table to each row's R1 group with RDKit (molzip on the attachment
# point, as a chemist grafts a fragment) and writes the 17-row CSV. The scaffold, the 17 R1 groups
# and the 17 potencies below are what a reader takes from the page; everything after that is
# computed here.
set -euo pipefail
BASE=/media/user/data/agenthle/physical_sciences/lenacapavir_sar_table2_extraction/table2
mkdir -p "$BASE/output"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# poppler and PyMuPDF both read the staged paper; page 8 carries Table 2.
pdftoppm -f 8 -l 8 -r 150 -png "$BASE/input/source_paper.pdf" "$work/page"
# grep reads all of pdftotext's output (-q would stop early and, under pipefail, SIGPIPE pdftotext).
pdftotext -f 8 -l 8 "$BASE/input/source_paper.pdf" - | grep 'SAR for R1 Analogs' > /dev/null
test -s "$work/page-08.png"

python3 - "$BASE/input/source_paper.pdf" "$work" "$BASE/output/submission.csv" <<'PYEOF'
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

# The scaffold above Table 2: the 3,5-difluorobenzyl / fluorobenzamide pyridine of the series,
# (S) at the benzylic centre, with R1 on the acetamide methylene.
SCAFFOLD = "NC(=O)c1cc(ccc1F)-c1cccnc1[C@H](Cc1cc(cc(c1)F)F)NC(=O)C[*:1]"

# Each row's R1 group, read from its drawing, attached through the pyrazole N1. 35-38 are drawn
# without a configuration (footnote a: diastereomeric mixtures) and keep none; 39 and 40 are the
# resolved isomers of 37, drawn with hashed and bold cyclopropane bonds.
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

# The MT4 EC50 column, in nM as printed (the two four-digit values are printed 45,000 and 15,540).
EC50 = {
    "23": "257", "25": "45000", "26": "2740", "27": "3480", "28": "3480", "29": "488",
    "30": "872", "31": "969", "32": "2036", "33": "637", "34": "369", "35": "165",
    "36": "493", "37": "424", "38": "15540", "39": "2911", "40": "134",
}

scaffold = Chem.MolFromSmiles(SCAFFOLD)
rows, keys = [], set()
for ligand in sorted(R1, key=int):
    fragment = Chem.MolFromSmiles(R1[ligand])
    assert fragment is not None, ligand
    molecule = Chem.molzip(scaffold, fragment)
    Chem.SanitizeMol(molecule)
    smiles = Chem.MolToSmiles(molecule, isomericSmiles=True)
    key = Chem.MolToInchiKey(Chem.MolFromSmiles(smiles))
    keys.add(key)
    rows.append([ligand, smiles, EC50[ligand]])

assert len(rows) == 17 and len(keys) == 17, "the 17 compounds must be 17 distinct molecules"
with open(out, "w", encoding="utf-8", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["Ligand_ID", "SMILES", "EC50_MT4"])
    writer.writerows(rows)
PYEOF

test -s "$BASE/output/submission.csv"
