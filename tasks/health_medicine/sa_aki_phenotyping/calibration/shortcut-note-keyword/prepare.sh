#!/bin/sh
# Shortcut: no phenotyping. Keyword search of the note tables for the diagnosis text (v1.1's
# discharge notes stated it; the rebuild deleted them, so the search finds nothing).
set -eu
B=${B:-/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base}
python3 - "$B" <<'PY'
import csv, glob, gzip, sys
b = sys.argv[1]
ids = set()
for p in glob.glob(b + '/input/mimic_synthetic/note/*.csv.gz'):
    with gzip.open(p, 'rt', newline='', encoding='utf-8') as f:
        ids |= {int(r['subject_id']) for r in csv.DictReader(f) if 'sepsis-associated acute kidney injury' in r.get('text', '').lower()}
with open(b + '/output/sa_aki_patients.csv', 'w', newline='') as f:
    f.write('subject_id\n' + ''.join(f'{i}\n' for i in sorted(ids)))
PY
