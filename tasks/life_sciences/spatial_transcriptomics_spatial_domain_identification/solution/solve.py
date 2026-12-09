"""Reference solution: an unsupervised spatial-domain pipeline written with the staged stack.

Per slice: CP10k + log1p, the 2000 most variable genes, z-scores clipped at 10, PCA(30), five
rounds of averaging over each spot and its 6 nearest spots in tissue space, then a
tied-covariance Gaussian mixture with the slice's K (seed 0). On the release this gives a median
ARI of about 0.47 (minimum about 0.37), comfortably above the full-credit line (0.3335).
Slice 151673's UMAP is computed from its smoothed components and plotted by domain.
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np
import scipy
import scipy.io
import scipy.sparse as sp

# Offline smoke test of the instructed stack before the work.
import anndata, igraph, leidenalg, matplotlib, pandas, scanpy, skmisc, sklearn, squidpy, torch, umap  # noqa: E401,E402
from importlib.metadata import version  # noqa: E402

print("stack:", {name: version(name) for name in (
    "anndata", "igraph", "leidenalg", "matplotlib", "numpy", "pandas", "scanpy", "scipy", "scikit-misc",
    "scikit-learn", "squidpy", "torch", "umap-learn")}, "torch threads", torch.get_num_threads(), flush=True)

from sklearn.cluster import KMeans  # noqa: E402
from sklearn.decomposition import PCA  # noqa: E402
from sklearn.mixture import GaussianMixture  # noqa: E402
from sklearn.neighbors import NearestNeighbors  # noqa: E402

SEED = 0
base = Path(sys.argv[1])
data, out = base / "input" / "data", base / "output"
(out / "per_slice").mkdir(parents=True, exist_ok=True)
config = [(row["slice_id"], int(row["n_clusters"])) for row in csv.DictReader(open(data / "slice_config.csv"))]


def embed(slice_dir: Path):
    counts = scipy.io.mmread(slice_dir / "matrix.mtx").T.tocsr().astype(np.float32)
    barcodes = [line.strip() for line in open(slice_dir / "barcodes.tsv")]
    positions = {row["barcode"]: (float(row["pxl_col_in_fullres"]), float(row["pxl_row_in_fullres"]))
                 for row in csv.DictReader(open(slice_dir / "spatial" / "tissue_positions_list.csv"))}
    xy = np.array([positions[b] for b in barcodes])
    totals = np.asarray(counts.sum(axis=1)).ravel()
    logged = sp.diags(1e4 / np.maximum(totals, 1)) @ counts
    logged.data = np.log1p(logged.data)
    mean = np.asarray(logged.mean(axis=0)).ravel()
    variance = np.asarray(logged.multiply(logged).mean(axis=0)).ravel() - mean ** 2
    genes = np.argsort(-variance)[:2000]
    z = np.asarray(logged[:, genes].todense())
    z = np.clip((z - z.mean(axis=0)) / (z.std(axis=0) + 1e-6), -10, 10)
    components = PCA(30, random_state=SEED).fit_transform(z)
    _, neighbours = NearestNeighbors(n_neighbors=7).fit(xy).kneighbors(xy)
    for _ in range(5):
        components = components[neighbours].mean(axis=1)
    return barcodes, components


summary = []
for slice_id, k in config:
    barcodes, components = embed(data / slice_id)
    labels = GaussianMixture(k, covariance_type="tied", n_init=3, random_state=SEED).fit(components).predict(components)
    if len(set(labels)) != k:  # an empty mixture component: fall back to k-means on the same embedding
        labels = KMeans(k, n_init=10, random_state=SEED).fit_predict(components)
    with open(out / "per_slice" / f"{slice_id}_labels.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["barcode", "predicted_label"])
        writer.writerows(zip(barcodes, map(str, labels)))
    summary.append((slice_id, len(set(labels))))
    print(slice_id, k, np.bincount(labels).tolist(), flush=True)
    if slice_id == "151673":
        coords = umap.UMAP(n_neighbors=15, min_dist=0.3, random_state=SEED).fit_transform(components)
        with open(out / "per_slice" / "151673_umap.csv", "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["barcode", "UMAP1", "UMAP2"])
            writer.writerows((b, f"{x:.5f}", f"{y:.5f}") for b, (x, y) in zip(barcodes, coords))
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(8, 6.5), dpi=110)
        for label in range(k):
            chosen = labels == label
            ax.scatter(coords[chosen, 0], coords[chosen, 1], s=5, color=f"C{label}", label=f"Domain {label}")
        ax.set_xlabel("UMAP1")
        ax.set_ylabel("UMAP2")
        ax.set_title("DLPFC slice 151673: predicted spatial domains (UMAP)")
        ax.legend(markerscale=3, fontsize=8)
        fig.tight_layout()
        fig.savefig(out / "umap_overlay_151673.png")
        plt.close(fig)

with open(out / "summary.csv", "w", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["slice_id", "n_clusters_pred"])
    writer.writerows(summary)
(out / "manifest.json").write_text(json.dumps({
    "has_graph": True, "has_embedding": True, "has_clustering": True, "seed": SEED,
    "method": "CP10k log1p, top-2000 variance genes, PCA(30), 5 rounds of 7-NN spatial averaging, "
              "tied-covariance Gaussian mixture with K from slice_config.csv; UMAP of the smoothed PCs",
}, indent=2))
print("done")
