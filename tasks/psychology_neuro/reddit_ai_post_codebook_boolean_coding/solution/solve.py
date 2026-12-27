"""Reference solution: code the 95 posts by the codebook and save the workbook.

assets/codes.json gives, per post ID, the corrected human reference's codes (v1.1's reference with
tests/assets/reference_corrections.tsv applied; v1.1's value where a cell is not scored; row 76 as
row 67, whose post it repeats) for the focus labels, the subcodes and the purposes, with a purpose
chosen for the five posts the coder gave none. This script applies the codebook's structure:
"Poster wanting help for loved one" (G) or "Posting broadly" (H) skips every other section; each
parent flag (I, U, AA, AI) and the purpose title AM are set from their subcodes; a post gets one
purpose, the first of Seeking Advice, Sharing Advice and Venting Frustration its codes mark, with
the two Seeking Advice subcodes only under it. Every cell of F-AR in rows 2-96 is written as 1 or
0 into a copy of the staged input with openpyxl, which keeps A-E and the headers. Apply
the local advice decisions before choosing purposes; take the conservative reading of
three newly disputed cells for which reference agreement is not assessed.
"""

import json
import sys

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

BASE = "/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base"
COLUMNS = [get_column_letter(c) for c in range(6, 45)]        # F..AR
PARENTS = {"I": "J K L M N O P Q R S T", "U": "V W X Y Z", "AA": "AB AC AD AE AF AG AH",
           "AI": "AJ AK AL"}
PURPOSES = ("AN", "AQ", "AR")

codes = json.load(open(sys.argv[1], encoding="utf-8"))
codes["AIA028"].update(AO=1, AP=0)
codes["AIA068"]["AP"] = 1
codes["AIA048"].update(O=0, AE=0)
codes["AIA093"]["J"] = 0
book = load_workbook(f"{BASE}/input/ai_addiction_dataset_n95.xlsx")
sheet = book.worksheets[0]
for row in range(2, 97):
    given = codes[sheet[f"A{row}"].value]
    focus = [label for label in ("F", "G", "H") if given[label]]
    assert len(focus) == 1, (row, focus)
    out = {column: 0 for column in COLUMNS}
    out[focus[0]] = 1
    if focus[0] == "F":
        for parent, children in PARENTS.items():
            for child in children.split():
                out[child] = given[child]
            out[parent] = int(any(out[child] for child in children.split()))
        purpose = next(p for p in PURPOSES if given[p])
        out[purpose] = out["AM"] = 1
        if purpose == "AN":
            out["AO"], out["AP"] = given["AO"], given["AP"]
    for column, value in out.items():
        sheet[f"{column}{row}"] = value
book.save(f"{BASE}/output/ai_addiction_annotations_output.xlsx")
print("coded 95 posts into output/ai_addiction_annotations_output.xlsx")
