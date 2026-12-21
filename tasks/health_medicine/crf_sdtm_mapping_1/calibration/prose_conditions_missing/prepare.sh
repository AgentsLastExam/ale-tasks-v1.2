#!/usr/bin/env bash
set -euo pipefail
python3 - /media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1/base/output/cm_mapping.csv <<'PY'
import csv
import sys
from pathlib import Path

path = Path(sys.argv[1])
with path.open(encoding="utf-8-sig", newline="") as handle:
    reader = csv.DictReader(handle)
    rows = list(reader)

for row in rows:
    variable = row["sdtm_variable"]
    form = row["crf_form"].upper()
    if variable in ("CMENRTPT", "CMENTPT"):
        row["mapping_rule"] = f"{variable} := '{row['controlled_terms_or_expected_values']}'."
    elif variable == "CMENDTC":
        row["mapping_rule"] = "CMENDTC := ISO8601(End Date)."
    elif "BSL" in form and variable == "CMDOSE":
        row["mapping_rule"] = "Copy Route, not Dose, into CMDOSE."
    elif "VAX" in form and variable == "CMTRT":
        row["mapping_rule"] = "CMTRT is a variable in the CM dataset."

with path.open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=reader.fieldnames)
    writer.writeheader()
    writer.writerows(rows)
PY
