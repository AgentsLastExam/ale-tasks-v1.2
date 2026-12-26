#!/usr/bin/env bash
set -euo pipefail
cd /media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base/output
python3 - <<'PY'
import json
from pathlib import Path

path = Path('segment_definition.json')
definition = json.loads(path.read_text())
definition['activation_channels']['push']['eligibility_field'] = 'push_eligible'
path.write_text(json.dumps(definition))
PY
