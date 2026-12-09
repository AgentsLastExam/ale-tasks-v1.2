"""The mechanical use of the label definitions, run live from the staged inputs only: raw counts, normalise to
10,000 and log1p, 3,000 highly variable genes (Seurat flavour, batch = mouse), scale, 50 PCs, Harmony by
mouse, 15-neighbour graph, Leiden at resolution 2; every cluster gets the label whose definition scores
highest, a label's score being the mean z-score of its "High:" markers minus that of its "Low or absent:"
markers (z over all cells, clipped at +-5); a label whose row gives no markers (a standard label) is never
chosen. No reference label is used.

usage: python annotate.py <task base directory>
"""

import csv
import re
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import scanpy as sc  # noqa: E402
import scipy.sparse as sp  # noqa: E402

base = Path(sys.argv[1])
labels = [l.strip() for l in (base / "input/allowed_labels.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
defs = {}
with open(base / "input/label_definitions.tsv", encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f, delimiter="\t"):
        pos = re.search(r"High:\s*([^.]*)\.", row["definition"])
        neg = re.search(r"Low or absent:\s*([^.]*)\.", row["definition"])
        split = lambda m: [g.strip() for g in m.group(1).split(",") if g.strip()] if m else []
        defs[row["label"]] = (split(pos), split(neg))
assert list(defs) == labels

a = sc.read_h5ad(base / "input/tms_marrow_unlabeled.h5ad")
a.X = a.raw.X.copy()
a.raw = None
sc.pp.normalize_total(a, target_sum=1e4)
sc.pp.log1p(a)
sc.pp.highly_variable_genes(a, n_top_genes=3000, batch_key="mouse.id", flavor="seurat")
b = a[:, a.var.highly_variable].copy()
sc.pp.scale(b, max_value=10)
sc.tl.pca(b, n_comps=50, svd_solver="arpack", random_state=0)
a.obsm["X_pca"] = b.obsm["X_pca"]
del b
sc.external.pp.harmony_integrate(a, "mouse.id", basis="X_pca", adjusted_basis="X_harmony", max_iter_harmony=20)
sc.pp.neighbors(a, n_neighbors=15, use_rep="X_harmony", random_state=0)
sc.tl.leiden(a, resolution=2.0, key_added="leiden", random_state=0)

# MPP Fraction B and B + C share one definition and are scored as one class: emit one of them.
emit = [l for l in labels if l != "MPP Fraction B + C"]
genes = sorted({g for l in emit for g in defs[l][0] + defs[l][1] if g in a.var_names})
X = a[:, genes].X
X = X.toarray() if sp.issparse(X) else np.asarray(X)
Z = np.clip((X - X.mean(0)) / (X.std(0) + 1e-6), -5, 5)
gi = {g: i for i, g in enumerate(genes)}
S = np.zeros((a.n_obs, len(emit)))
for j, l in enumerate(emit):
    p = [gi[g] for g in defs[l][0] if g in gi]
    n = [gi[g] for g in defs[l][1] if g in gi]
    S[:, j] = (Z[:, p].mean(1) - (Z[:, n].mean(1) if n else 0)) if p else -np.inf  # a row without markers is never chosen
groups = a.obs["leiden"].astype(str).values
means = pd.DataFrame(S).groupby(groups).mean()
pick = pd.Series(np.array(emit, dtype=object)[means.values.argmax(1)], index=means.index)
pred = pick.reindex(groups).values
out = base / "output/predictions.csv"
pd.DataFrame({"cell_id": a.obs_names, "predicted_cell_type": pred}).to_csv(out, index=False)
print(f"wrote {out}: {a.obs['leiden'].nunique()} clusters, {len(set(pred))} labels used")
