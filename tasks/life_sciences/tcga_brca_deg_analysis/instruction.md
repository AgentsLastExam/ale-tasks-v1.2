You are a bioinformatics analyst performing a TCGA Breast Cancer differential gene expression analysis on Linux.

Task directory:
- `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base`

Visible input files:
- Expression matrix: `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/input/expression_matrix.tsv.gz`
- Clinical annotations: `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/input/clinical_matrix.tsv`
- Benchmark gene list: `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/input/truth_breast_degs.csv`
- Runtime dependency manifest: `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/input/runtime_env/pyproject.toml`
- Requirements file: `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/input/requirements.txt`
- Manifest template: `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/input/run_manifest_template.json`
- Detailed task brief: `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/input/task_description.txt`
- Output contract: `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/input/output_requirements.txt`

Environment:
- Work in `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base`
- The packages in `requirements.txt` are preinstalled in the system Python 3.12 (`python3`), at the versions `runtime_env/uv.lock` pins: numpy 2.4.6, pandas 3.0.3, scipy 1.17.1, statsmodels 0.14.6, matplotlib 3.11.0, scikit-learn 1.9.0 and seaborn 0.13.2. There is no network access, so nothing needs to be installed.
- The machine has 4 CPUs and 15 GB of memory. `OMP_NUM_THREADS` is 4; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 4.

Analysis requirements:
1. Match expression matrix sample columns with clinical rows.
2. Compare `Primary Tumor` against `Solid Tissue Normal` using the clinical `sample_type` field.
3. Filter genes where more than 80% of matched comparison samples have expression equal to zero.
4. Use two-sided Welch tests on the retained genes. Genes identical across all comparison samples have no defined test. Report them as undefined or neutral, or omit only those rows; still count them in the post-filter QC total.
5. Compute `log2FC = mean(tumor) - mean(normal)`.
6. Apply Benjamini-Hochberg correction across defined tests, optionally including reported neutral entries. Preserve small probabilities in both exports.
7. Mark significant DEGs using `abs(log2FC) > 1` and `padj < 0.05`.
8. Generate PCA and volcano plots.
9. Benchmark significant DEGs against `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/input/truth_breast_degs.csv`.

Required output directory:
- Write every deliverable under `/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/output`

Required output files:
- `sample_summary.txt`
- `pca_plot.png`
- `deg_results_all.csv`
- `deg_results_significant.csv`
- `volcano_plot.png`
- `benchmark_summary.csv`
- `run_manifest.json`

Follow `output_requirements.txt`. Both tables, the labeled QC counts, manifest and benchmark are checked for accuracy and consistency. Identify the benchmark denominator and overall aggregation in the manifest. Both plots are checked for the requested charts and the volcano must identify adjusted significance. The reward is binary: all deliverables must pass.

Do not modify input files or any non-output task directories.
Do not ask for confirmation. Execute directly.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
