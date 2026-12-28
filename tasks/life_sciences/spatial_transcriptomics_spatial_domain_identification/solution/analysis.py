import csv
import sys
from pathlib import Path

import numpy as np
import scipy.io
import scipy.sparse as sp
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.mixture import GaussianMixture
from sklearn.neighbors import NearestNeighbors

SEED = 0


def embed(slice_dir: Path):
    counts = scipy.io.mmread(slice_dir / "matrix.mtx").T.tocsr().astype(np.float32)
    barcodes = (slice_dir / "barcodes.tsv").read_text().splitlines()
    with (slice_dir / "spatial" / "tissue_positions_list.csv").open() as stream:
        positions = {
            row["barcode"]: (
                float(row["pxl_col_in_fullres"]),
                float(row["pxl_row_in_fullres"]),
            )
            for row in csv.DictReader(stream)
        }
    xy = np.array([positions[b] for b in barcodes])
    totals = np.asarray(counts.sum(axis=1)).ravel()
    logged = sp.diags(1e4 / np.maximum(totals, 1)) @ counts
    logged.data = np.log1p(logged.data)
    mean = np.asarray(logged.mean(axis=0)).ravel()
    variance = np.asarray(logged.multiply(logged).mean(axis=0)).ravel() - mean**2
    genes = np.argsort(-variance)[:2000]
    z = np.asarray(logged[:, genes].todense())
    z = np.clip((z - z.mean(axis=0)) / (z.std(axis=0) + 1e-6), -10, 10)
    components = PCA(30, random_state=SEED).fit_transform(z)
    _, neighbours = NearestNeighbors(n_neighbors=7).fit(xy).kneighbors(xy)
    for _ in range(5):
        components = components[neighbours].mean(axis=1)
    return barcodes, components


def analyse(slice_dir, k):
    barcodes, components = embed(slice_dir)
    labels = (
        GaussianMixture(k, covariance_type="tied", n_init=3, random_state=SEED)
        .fit(components)
        .predict(components)
    )
    if (
        len(set(labels)) != k
    ):  # an empty mixture component: fall back to k-means on the same embedding
        labels = KMeans(k, n_init=10, random_state=SEED).fit_predict(components)
    return barcodes, labels, components


if __name__ == "__main__":
    ids, labels, features = analyse(Path(sys.argv[1]), 7)
    writer = csv.writer(sys.stdout)
    for barcode, label, vector in zip(ids, labels, features):
        writer.writerow([barcode, label, *vector])
