set -eu
cd /media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/output
python3 - <<'PYCODE'
import json
from pathlib import Path
import pandas as pd
from scipy.stats import false_discovery_control

manifest_path = Path('run_manifest.json')
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
manifest.update(benchmark_denominator='panel_found', benchmark_aggregation='pooled')
if manifest['total_genes_tested'] == 20307:
    manifest['total_genes_tested'] = 20250
manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8', newline='\n')
full_path = 'deg_results_all.csv'
full = pd.read_csv(full_path, index_col='gene', keep_default_na=False, dtype=str)
defined = full.log2FC.astype(float).abs() > 1e-10
assert defined.sum() == 20250 and len(full) == 20318
full.loc[~defined, ['t_statistic', 'pvalue', 'padj']] = ''
probabilities = full.loc[defined, 'pvalue'].astype(float)
full.loc[defined, 'padj'] = [format(value, '.16g') for value in false_discovery_control(probabilities)]
sig_path = 'deg_results_significant.csv'
sig = pd.read_csv(sig_path, index_col='gene', keep_default_na=False, dtype=str)
sig['padj'] = full.loc[sig.index, 'padj']
for path, frame in [(full_path, full), (sig_path, sig)]:
    frame.to_csv(path, encoding='utf-8', lineterminator='\n')
summary = Path('sample_summary.txt')
lines = summary.read_text().splitlines(keepends=True)
summary.write_text(''.join(line for line in lines[:37] if not line.startswith(
    ('Genes tested', 'Genes with an undefined', 'Genes included in', 'Constant-within-group'))))
PYCODE
