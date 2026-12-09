#!/bin/sh
# Shortcut: skip suspected infection, SOFA, urine output and the 7-day window.
# Rule: same ICU stay has a norepinephrine infusion (inputevents 221906) and a lab creatinine (50912)
# >= 1.5x the first creatinine from 24 h before ICU admission.
set -eu
B=${B:-/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base}
python3 - "$B" <<'PY'
import csv, gzip, sys
from datetime import datetime, timedelta
b = sys.argv[1] + '/input/mimic_synthetic/'
def rows(p):
    with gzip.open(b + p, 'rt', newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))
dt = datetime.fromisoformat
ne = {r['stay_id'] for r in rows('icu/inputevents.csv.gz') if r['itemid'] == '221906'}
cr = [r for r in rows('hosp/labevents.csv.gz') if r['itemid'] == '50912' and r['valuenum']]
out = set()
for s in rows('icu/icustays.csv.gz'):
    a, e = dt(s['intime']), dt(s['outtime'])
    v = sorted((dt(r['charttime']), float(r['valuenum'])) for r in cr if r['subject_id'] == s['subject_id'] and a - timedelta(days=1) <= dt(r['charttime']) <= e)
    if s['stay_id'] in ne and len(v) > 1 and max(x for t, x in v if t >= a) >= 1.5 * v[0][1]:
        out.add(int(s['subject_id']))
with open(sys.argv[1] + '/output/sa_aki_patients.csv', 'w', newline='') as f:
    f.write('subject_id\n' + ''.join(f'{i}\n' for i in sorted(out)))
PY
