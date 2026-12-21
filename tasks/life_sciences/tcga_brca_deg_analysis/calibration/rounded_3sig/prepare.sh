set -eu
cd /media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/output
python3 - <<'PYCODE'
import json
from pathlib import Path
import pandas as pd
from scipy.stats import false_discovery_control, ttest_ind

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

inputs = Path('../input')
expression = pd.read_csv(inputs / 'expression_matrix.tsv.gz', sep='\t', index_col=0).loc[probabilities.index]
types = pd.read_csv(inputs / 'clinical_matrix.tsv', sep='\t', dtype=str, low_memory=False).set_index('sampleID').sample_type
tumor, normal = [expression.loc[:, expression.columns.isin(types.index[types == group])]
                 for group in ('Primary Tumor', 'Solid Tissue Normal')]
probabilities = ttest_ind(tumor, normal, axis=1, equal_var=False).pvalue
full.loc[defined, 'padj'] = [format(value, '.3g') for value in false_discovery_control(probabilities)]
sig_path = 'deg_results_significant.csv'
sig = pd.read_csv(sig_path, index_col='gene', keep_default_na=False, dtype=str)
sig['padj'] = full.loc[sig.index, 'padj']
for path, frame in [(full_path, full), (sig_path, sig)]:
    frame.to_csv(path, encoding='utf-8', lineterminator='\n')
PYCODE
