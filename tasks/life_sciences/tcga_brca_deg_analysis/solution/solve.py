"""Reference solution: the analysis the instruction describes, computed from the staged inputs.

Primary Tumor vs Solid Tissue Normal on the matched samples; genes with more than 80% zeros
dropped; Welch's t-test (scipy) per gene, where a gene identical in every matched sample has no
defined test and gets an empty t, p and padj; log2FC = mean(tumor) - mean(normal); BH over the
finite p-values (statsmodels); significant = |log2FC| > 1 and padj < 0.05; PCA of the matched
samples on the filtered genes (scikit-learn) and a volcano plot (matplotlib); the benchmark
against the 50-gene panel with precision over the panel genes found.
"""

import json
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy
import sklearn
import statsmodels
from scipy import stats
from sklearn.decomposition import PCA
from statsmodels.stats.multitest import multipletests

BASE = Path("/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base")
INP, OUT = BASE / "input", BASE / "output"
OUT.mkdir(parents=True, exist_ok=True)

expr = pd.read_csv(INP / "expression_matrix.tsv.gz", sep="\t", index_col=0)
clin = pd.read_csv(INP / "clinical_matrix.tsv", sep="\t", dtype=str, low_memory=False)
kind = clin.set_index("sampleID")["sample_type"]
tumor = [c for c in expr.columns if kind.get(c) == "Primary Tumor"]
normal = [c for c in expr.columns if kind.get(c) == "Solid Tissue Normal"]
matched = expr[tumor + normal]
kept = matched[(matched == 0).mean(axis=1) <= 0.8]

T = kept[tumor].to_numpy(float)
N = kept[normal].to_numpy(float)
mean_t, mean_n = T.mean(axis=1), N.mean(axis=1)
test = stats.ttest_ind(T, N, axis=1, equal_var=False)
t_stat, pvalue = np.asarray(test.statistic, float), np.asarray(test.pvalue, float)
constant = (kept.max(axis=1) == kept.min(axis=1)).to_numpy()
t_stat[constant] = np.nan
pvalue[constant] = np.nan
padj = np.full_like(pvalue, np.nan)
tested = np.isfinite(pvalue)
padj[tested] = multipletests(pvalue[tested], method="fdr_bh")[1]

results = pd.DataFrame({"gene": kept.index, "mean_tumor": mean_t, "mean_normal": mean_n,
                        "log2FC": mean_t - mean_n, "t_statistic": t_stat, "pvalue": pvalue, "padj": padj})
results.to_csv(OUT / "deg_results_all.csv", index=False)
is_sig = (results["log2FC"].abs() > 1) & (results["padj"] < 0.05)
significant = results[is_sig]
significant.to_csv(OUT / "deg_results_significant.csv", index=False)
n_up = int((significant["log2FC"] > 0).sum())

pcs = PCA(n_components=2).fit_transform(kept.T.to_numpy(float))
fig, ax = plt.subplots(figsize=(9, 7))
n_t = len(tumor)
ax.scatter(pcs[:n_t, 0], pcs[:n_t, 1], s=8, alpha=0.6, c="tab:red", label=f"Primary Tumor (n={n_t})")
ax.scatter(pcs[n_t:, 0], pcs[n_t:, 1], s=8, alpha=0.8, c="tab:blue", label=f"Solid Tissue Normal (n={len(normal)})")
ax.set_xlabel("PC1")
ax.set_ylabel("PC2")
ax.set_title("TCGA-BRCA PCA of matched samples")
ax.legend()
fig.savefig(OUT / "pca_plot.png", dpi=120)
plt.close(fig)

y = -np.log10(np.clip(results["padj"].fillna(1.0).to_numpy(), 1e-300, 1.0))
fig, ax = plt.subplots(figsize=(9, 7))
ax.scatter(results["log2FC"][~is_sig], y[~is_sig], s=3, c="grey", alpha=0.5, label="not significant")
ax.scatter(results["log2FC"][is_sig], y[is_sig], s=3, c="tab:red", alpha=0.7, label="|log2FC| > 1 and padj < 0.05")
ax.axvline(1, ls="--", c="k", lw=0.8)
ax.axvline(-1, ls="--", c="k", lw=0.8)
ax.axhline(-np.log10(0.05), ls="--", c="k", lw=0.8)
ax.set_xlabel("log2FC (tumor - normal)")
ax.set_ylabel("-log10(padj)")
ax.set_title("TCGA-BRCA volcano plot")
ax.legend()
fig.savefig(OUT / "volcano_plot.png", dpi=120)
plt.close(fig)

truth = pd.read_csv(INP / "truth_breast_degs.csv")
direction = dict(zip(significant["gene"], np.where(significant["log2FC"] > 0, "up", "down")))
rows = {}
correct_all = found_all = 0
for d in ("up", "down"):
    panel = truth.loc[truth["expected_direction"] == d, "gene"].tolist()
    found = [g for g in panel if g in direction]
    correct = [g for g in found if direction[g] == d]
    precision = len(correct) / len(found) if found else 0.0
    recall = len(correct) / len(panel)
    rows[d] = (precision, recall, 2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    correct_all += len(correct)
    found_all += len(found)
precision = correct_all / found_all if found_all else 0.0
recall = correct_all / len(truth)
rows["overall"] = (precision, recall, 2 * precision * recall / (precision + recall) if precision + recall else 0.0)
lines = ["metric,up,down,overall"]
for i, metric in enumerate(["precision", "recall", "f1"]):
    lines.append(",".join([metric] + [f"{rows[c][i]:.6f}" for c in ("up", "down", "overall")]))
(OUT / "benchmark_summary.csv").write_text("\n".join(lines) + "\n")

(OUT / "sample_summary.txt").write_text(
    "TCGA-BRCA Sample Summary\n========================\n\n"
    f"Matched Tumor samples:  {len(tumor)}\n"
    f"Matched Normal samples: {len(normal)}\n"
    f"Total samples:          {len(tumor) + len(normal)}\n\n"
    f"Total genes before filtering: {len(expr)}\n"
    f"Total genes after filtering:  {len(kept)}\n"
    f"Genes without a defined test (constant in every matched sample): {int(constant.sum())}\n")

manifest = json.loads((INP / "run_manifest_template.json").read_text())
manifest.update({
    "tool_name": "scipy_statsmodels",
    "tool_version": f"scipy-{scipy.__version__}_statsmodels-{statsmodels.__version__}",
    "dataset": "TCGA-BRCA",
    "comparison": "Primary_Tumor_vs_Solid_Tissue_Normal",
    "total_genes_tested": int(tested.sum()),
    "significant_degs": int(len(significant)),
    "significant_up": n_up,
    "significant_down": int(len(significant) - n_up),
    "tumor_samples": len(tumor),
    "normal_samples": len(normal),
    "fc_threshold": 1.0,
    "padj_threshold": 0.05,
    "truth_set_source": "Dolfini et al. 2019, DOI: 10.1038/s41598-019-49297-5",
    "benchmark_denominator": "panel_found",
    "benchmark_aggregation": "pooled",
    "run_status": "completed",
})
(OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(f"python {sys.version.split()[0]} numpy {np.__version__} pandas {pd.__version__} scipy {scipy.__version__} "
      f"statsmodels {statsmodels.__version__} scikit-learn {sklearn.__version__} matplotlib {matplotlib.__version__} "
      f"(OMP_NUM_THREADS {os.environ.get('OMP_NUM_THREADS')}); "
      f"tumor {len(tumor)} normal {len(normal)} genes {len(expr)} -> {len(kept)} "
      f"(constant {int(constant.sum())}), significant {len(significant)} (up {n_up})", file=sys.stderr)
