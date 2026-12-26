set -eu
cd /media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/output
python3 - <<'PYCODE'
import json
from pathlib import Path

manifest_path = Path('run_manifest.json')
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
manifest.update(dataset='The Cancer Genome Atlas Breast Invasive Carcinoma', benchmark_denominator='panel_found', benchmark_aggregation='pooled')
manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8', newline='\n')
PYCODE
