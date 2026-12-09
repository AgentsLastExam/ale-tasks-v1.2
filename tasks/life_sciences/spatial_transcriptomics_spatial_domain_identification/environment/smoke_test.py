"""Build-time smoke test, run as the agent account: the instructed stack imports and works offline.

Loads slice 151673 as a 10x Visium AnnData (gene symbols from features.tsv), selects genes with
Scanpy's seurat_v3 flavor (scikit-misc), builds Squidpy's spatial graph, runs PCA, neighbors,
Leiden and UMAP (numba), a small PyTorch step and a Matplotlib PNG.
"""

import os
import sys
import tempfile
from pathlib import Path

os.makedirs(os.environ["HOME"], exist_ok=True)

import anndata
import igraph
import leidenalg
import matplotlib
import numpy as np
import pandas as pd
import scanpy as sc
import scipy
import scipy.io
import skmisc
import sklearn
import squidpy as sq
import torch
import umap

base = Path(sys.argv[1])
data = base / "input" / "data" / "151673"
features = pd.read_csv(data / "features.tsv", sep="\t", header=None, names=["gene_id", "symbol", "type"])
assert len(features) == 33538 and features["type"].eq("Gene Expression").all()
barcodes = pd.read_csv(data / "barcodes.tsv", header=None)[0].tolist()
positions = pd.read_csv(data / "spatial" / "tissue_positions_list.csv").set_index("barcode").loc[barcodes]
adata = anndata.AnnData(scipy.io.mmread(data / "matrix.mtx").T.tocsr().astype(np.float32))
adata.obs_names = barcodes
adata.var_names = features["symbol"].values
adata.var_names_make_unique()
adata.obsm["spatial"] = positions[["pxl_col_in_fullres", "pxl_row_in_fullres"]].to_numpy(float)
assert adata[:, "MBP"].X.sum() > 0

sc.pp.highly_variable_genes(adata, flavor="seurat_v3", n_top_genes=2000)
sc.pp.normalize_total(adata)
sc.pp.log1p(adata)
sub = adata[:, adata.var["highly_variable"]].copy()
sc.pp.pca(sub, n_comps=20)
sq.gr.spatial_neighbors(sub, coord_type="generic", n_neighs=6)
sc.pp.neighbors(sub, n_neighbors=15)
sc.tl.leiden(sub, resolution=0.5, flavor="igraph", n_iterations=2, directed=False)
sc.tl.umap(sub)
assert sub.obsm["X_umap"].shape == (adata.n_obs, 2)

x = torch.tensor(sub.obsm["X_pca"][:, :5])
loss = (torch.nn.Linear(5, 2)(x) ** 2).mean()
loss.backward()

matplotlib.use("Agg")
import matplotlib.pyplot as plt

fig, ax = plt.subplots()
ax.scatter(*sub.obsm["X_umap"].T, s=2, c=sub.obs["leiden"].astype(int))
with tempfile.TemporaryDirectory() as tmp:
    fig.savefig(Path(tmp) / "umap.png")

from importlib.metadata import version

print("python", sys.version.split()[0], {name: version(name) for name in (
    "scanpy", "squidpy", "anndata", "scikit-learn", "umap-learn", "torch", "scikit-misc", "igraph",
    "leidenalg", "numpy", "scipy", "pandas", "matplotlib", "setuptools")},
    "torch threads", torch.get_num_threads(), "leiden clusters", sub.obs["leiden"].nunique())
