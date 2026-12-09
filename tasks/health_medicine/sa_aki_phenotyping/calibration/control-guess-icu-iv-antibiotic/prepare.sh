#!/bin/sh
# Naive guess: every ICU patient with an IV antibiotic prescription started during an ICU stay.
set -eu
B=${B:-/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base}
python3 - "$B" <<'PY'
import csv, gzip, re, sys
from datetime import datetime
b = sys.argv[1] + '/input/mimic_synthetic/'
def rows(p):
    with gzip.open(b + p, 'rt', newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))
dt = datetime.fromisoformat
abx = re.compile(r'piperacillin|meropenem|cefepime|gentamicin|metronidazole|cefazolin|vancomycin|ceftriaxone|levofloxacin', re.I)
rx = [r for r in rows('hosp/prescriptions.csv.gz') if r['route'] == 'IV' and abx.search(r['drug'])]
out = {int(s['subject_id']) for s in rows('icu/icustays.csv.gz')
       if any(r['subject_id'] == s['subject_id'] and dt(s['intime']) <= dt(r['starttime']) <= dt(s['outtime']) for r in rx)}
with open(sys.argv[1] + '/output/sa_aki_patients.csv', 'w', newline='') as f:
    f.write('subject_id\n' + ''.join(f'{i}\n' for i in sorted(out)))
PY
