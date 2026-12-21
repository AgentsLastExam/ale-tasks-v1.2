"""Apply the instruction's rule to CellProfiler's Nuclei.csv and write the four deliverables.

usage: python answer.py <CellProfiler output dir> <Translocation_doses_and_controls.csv> <task output dir>
Copies Nuclei.csv, Cytoplasm.csv and Cells.csv unchanged (ImageNumber 1..26 follows the sorted
file names, which is the metadata order) and writes answer.json: for each dose-series well
(PosNegCtrls 0.5, Dose > 0) the fraction of its nuclei with Math_IntensityRatio > 4.0; the
smallest dose reaching 0.80, or null for both keys when none does.
"""

import csv
import json
import math
import shutil
import sys
from pathlib import Path

import pandas as pd

cp_out, metadata, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
for name in ("Nuclei.csv", "Cytoplasm.csv", "Cells.csv"):
    shutil.copyfile(cp_out / name, out / name)

wells = list(csv.DictReader(open(metadata, newline="")))
nuclei = pd.read_csv(out / "Nuclei.csv", float_precision="round_trip")
if set(nuclei["ImageNumber"]) != set(range(1, len(wells) + 1)):
    raise ValueError("Nuclear measurements must cover the full well panel")
answer = {"minimum_dose": None, "positive_percentage": None}
for number, well in enumerate(wells, 1):
    dose, control = float(well["Dose"]), float(well["PosNegCtrls"])
    if control != 0.5 or dose <= 0:
        continue
    ratios = nuclei.loc[nuclei["ImageNumber"] == number, "Math_IntensityRatio"]
    positive = sum(math.isfinite(ratio) and ratio > 4.0 for ratio in ratios)
    fraction = positive / len(ratios)
    print(f"{well['Well']} dose {dose:g}: {positive}/{len(ratios)} = {fraction:.4f}")
    if fraction >= 0.80:
        answer = {"minimum_dose": dose, "positive_percentage": round(fraction, 4)}
        break
(out / "answer.json").write_text(json.dumps(answer) + "\n")
print("answer", answer)
