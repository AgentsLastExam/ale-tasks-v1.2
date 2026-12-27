"""Build check: the runtime imports at the pinned versions with 4 threads, the inputs read, and a
small Scanpy workflow runs on 2,000 of the cells.

usage: python smoke_test.py <task base directory>
"""

import csv
import os
import sys
import time
from pathlib import Path

base = Path(sys.argv[1])
start = time.time()

import anndata  # noqa: E402
import harmonypy  # noqa: E402,F401
import igraph  # noqa: E402
import leidenalg  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numba  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import scanpy as sc  # noqa: E402
import scipy  # noqa: E402
import seaborn  # noqa: E402,F401
import skmisc  # noqa: E402
import sklearn  # noqa: E402
import statsmodels  # noqa: E402,F401
import umap  # noqa: E402,F401
from importlib.metadata import version  # noqa: E402
from threadpoolctl import threadpool_info  # noqa: E402

assert sys.version_info[:2] == (3, 12), sys.version
want = {"scanpy": "1.10.4", "anndata": "0.10.9", "harmonypy": "0.0.10", "igraph": "0.11.9",
        "leidenalg": "0.10.2", "scikit-misc": "0.5.3", "scikit-learn": "1.5.2", "scipy": "1.14.1",
        "numpy": "1.26.4", "pandas": "2.2.3", "statsmodels": "0.14.6", "umap-learn": "0.5.7",
        "matplotlib": "3.9.4", "seaborn": "0.13.2", "numba": "0.65.0", "h5py": "3.16.0"}
for name, v in want.items():
    assert version(name) == v, (name, version(name))
assert numba.config.NUMBA_NUM_THREADS == 4, numba.config.NUMBA_NUM_THREADS
blas = [p["num_threads"] for p in threadpool_info() if p.get("user_api") == "blas"]
assert blas and max(blas) <= 4, threadpool_info()

labels = [l.strip() for l in (base / "input/allowed_labels.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
assert len(labels) == 21
with open(base / "input/label_definitions.tsv", encoding="utf-8", newline="") as f:
    defs = list(csv.DictReader(f, delimiter="\t"))
assert [d["label"] for d in defs] == labels
for row in defs:
    definition = row["definition"]
    if row["label"] == "BM CD8 + CD4 T cell":
        assert definition.startswith("Reference name: ") and "High:" not in definition
    else:
        assert "High:" in definition or definition == "The label has its standard meaning."

adata = sc.read_h5ad(base / "input/tms_marrow_unlabeled.h5ad")
assert adata.shape == (14517, 22966) and adata.raw is not None
assert {"age", "mouse.id", "sex", "n_genes", "n_counts"} <= set(adata.obs.columns)
genes = {g for d in defs for part in d["definition"].split("High:")[1:] for g in part.replace("Low or absent:", ",").split(",")}
genes = {g.strip().rstrip(".") for g in genes if g.strip()}
missing = sorted(g for g in genes if g not in adata.raw.var_names)
assert not missing, missing

sub = adata[np.random.RandomState(0).choice(adata.n_obs, 2000, replace=False)].copy()
sub.X = sub.raw.X.copy()
sub.raw = None
sub.layers["counts"] = sub.X.copy()
sc.pp.highly_variable_genes(sub, n_top_genes=1000, flavor="seurat_v3", layer="counts", batch_key="mouse.id")
sc.pp.normalize_total(sub, target_sum=1e4)
sc.pp.log1p(sub)
sc.pp.highly_variable_genes(sub, n_top_genes=1000, batch_key="mouse.id")
hvg = sub[:, sub.var.highly_variable].copy()
sc.pp.scale(hvg, max_value=10)
sc.tl.pca(hvg, n_comps=20, random_state=0)
sc.external.pp.harmony_integrate(hvg, "mouse.id", max_iter_harmony=5)
sc.pp.neighbors(hvg, use_rep="X_pca_harmony", random_state=0)
sc.tl.leiden(hvg, resolution=1.0, random_state=0)
sc.tl.umap(hvg, random_state=0)
assert hvg.obs["leiden"].nunique() > 3
sub.obs["leiden"] = hvg.obs["leiden"]
sc.tl.rank_genes_groups(sub, "leiden", method="wilcoxon")
sc.pl.umap(hvg, color="leiden", show=False)
plt.savefig(Path(os.environ["HOME"]) / "umap.png")
plt.close("all")
print(f"smoke test passed: scanpy {sc.__version__}, anndata {anndata.__version__}, igraph {igraph.__version__}, "
      f"leidenalg {version('leidenalg')}, numba threads {numba.config.NUMBA_NUM_THREADS}, BLAS threads {max(blas)}, "
      f"{hvg.obs['leiden'].nunique()} Leiden clusters on 2,000 cells, {time.time() - start:.0f} s")
