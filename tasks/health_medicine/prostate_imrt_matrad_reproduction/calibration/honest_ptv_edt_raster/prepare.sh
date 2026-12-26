#!/usr/bin/env bash
set -euo pipefail
cd /media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/output
python3 -I - <<'PY'
import json
from pathlib import Path

report = Path('report.md')
text = report.read_text()
old = '| PTV_7800 | V95% | 98.08 % |'
assert text.count(old) == 1
coverage = json.loads(Path('plan_metrics.json').read_text())['dvh_metrics']['PTV_7800_V95']
report.write_text(text.replace(old, f'| PTV_7800 | V95% | {coverage:.2f} % |'))
PY
