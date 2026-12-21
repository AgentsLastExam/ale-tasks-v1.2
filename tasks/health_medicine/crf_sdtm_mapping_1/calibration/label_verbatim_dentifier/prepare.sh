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

identifiers = [row for row in rows if row["sdtm_variable"] == "CMSPID"]
assert len(identifiers) == 4
for row in identifiers:
    damaged = any(code in row["crf_form"].upper() for code in ("BSL", "PROHIB"))
    spelling = "dentifier" if damaged else "identifier"
    row["crf_field_label"] = f"What is the medication {spelling}?"

rules = {
    "CMENRTPT": "If still taking it: CMENRTPT := 'ONGOING'.",
    "CMENTPT": "CMENRTPT = 'ONGOING' => CMENTPT := 'LAST SUBJECT ENCOUNTER'.",
    "CMENDTC": "If stopped: CMENDTC := ISO8601(End Date).",
    "CMDOSE": "Dose -> CMDOSE.",
}
for row in rows:
    if row["sdtm_variable"] in rules:
        row["mapping_rule"] = rules[row["sdtm_variable"]]

with path.open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=reader.fieldnames)
    writer.writeheader()
    writer.writerows(rows)
PY
