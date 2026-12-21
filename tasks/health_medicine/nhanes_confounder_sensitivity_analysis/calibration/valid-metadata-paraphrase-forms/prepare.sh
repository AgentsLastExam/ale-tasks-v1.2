#!/usr/bin/env bash
set -euo pipefail
cd /media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base
python3 - <<'PY'
import csv
import json
from pathlib import Path

summary = Path('output/sensitivity_summary.csv')
keywords = json.loads(Path('input/output_contract.json').read_text())['nsaid_keywords']
with summary.open(encoding='utf-8-sig', newline='') as stream:
    reader = csv.DictReader(stream)
    columns, rows = reader.fieldnames, list(reader)
notes = (
    'Not survey-weighted; PSU and strata not used',
    'Weights, PSU and strata were not applied',
    'No sampling weights, PSU or strata',
)
for row, note in zip(rows, notes, strict=True):
    row['survey_weights_note'] = note
    row['nsaid_rule'] = 'Per ID: case-insensitive RXDDRUG substring hits for ' + ';'.join(keywords).upper()
with summary.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
PY
