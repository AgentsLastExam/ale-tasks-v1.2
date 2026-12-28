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
import shutil
from analysis import analyse

# Offline smoke test of the instructed stack before the work.
import anndata, igraph, leidenalg, matplotlib, pandas, scanpy, skmisc, sklearn, squidpy, torch, umap  # noqa: E401,E402
from importlib.metadata import version  # noqa: E402

print("stack:", {name: version(name) for name in (
    "anndata", "igraph", "leidenalg", "matplotlib", "numpy", "pandas", "scanpy", "scipy", "scikit-misc",
    "scikit-learn", "squidpy", "torch", "umap-learn")}, "torch threads", torch.get_num_threads(), flush=True)

SEED = 0
base = Path(sys.argv[1])
data, out = base / "input" / "data", base / "output"
(out / "per_slice").mkdir(parents=True, exist_ok=True)
config = [(row["slice_id"], int(row["n_clusters"])) for row in csv.DictReader(open(data / "slice_config.csv"))]


shutil.copyfile(Path(__file__).with_name("analysis.py"), out / "analysis.py")
summary = []
for slice_id, k in config:
    barcodes, labels, components = analyse(data / slice_id, k)
    with open(out / "per_slice" / f"{slice_id}_labels.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["barcode", "predicted_label"])
        writer.writerows(zip(barcodes, map(str, labels)))
    summary.append((slice_id, len(set(labels))))
    print(slice_id, k, np.bincount(labels).tolist(), flush=True)
    if slice_id == "151673":
        coords = umap.UMAP(n_neighbors=15, min_dist=0.3, random_state=SEED, n_jobs=1).fit_transform(components.astype(np.float32))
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
    "umap": {"n_neighbors": 15, "min_dist": 0.3, "metric": "euclidean"},
    "has_graph": True, "has_embedding": True, "has_clustering": True, "seed": SEED,
    "method": "CP10k log1p, top-2000 variance genes, PCA(30), 5 rounds of 7-NN spatial averaging, "
              "tied-covariance Gaussian mixture with K from slice_config.csv; UMAP of the smoothed PCs",
}, indent=2))
print("done")
