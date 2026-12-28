The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, no GPU and no network access.

Identify spatial domains on all 12 human DLPFC 10x Visium slices using only the supplied data. The target is each slice's held-out manual partition into cortical layers and white matter, not a specific clustering method.

Task directory:
- `/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base`

Visible inputs:
- Slice data directories: `/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/input/data/<slice_id>/` (`matrix.mtx`, `features.tsv` with Ensembl gene ID, gene symbol and feature type, `barcodes.tsv`, `spatial/`)
- Per-slice target cluster counts: `/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/input/data/slice_config.csv`
- Detailed task prompt: `/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/input/task_prompt.md`

Software:
- `python` (Python 3.12) has the spatial transcriptomics stack installed: Scanpy 1.11.5, Squidpy 1.6.6, AnnData 0.12.11, scikit-learn 1.8.0, SciPy 1.16.3, NumPy 2.4.4, pandas 2.3.3, umap-learn 0.5.12, igraph and leidenalg, scikit-misc 0.5.3, PyTorch 2.11.0 (CPU) and Matplotlib 3.10.8.

Required outputs under `/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/output`:
- `summary.csv` with exact header `slice_id,n_clusters_pred` (one row per slice)
- `manifest.json` — must contain `"has_graph": true`, `"has_embedding": true`, `"has_clustering": true`, an integer `"seed"`, and a nonempty string `"method"`
- `per_slice/<slice_id>_labels.csv` for all 12 slices with exact header `barcode,predicted_label`, with one row for every barcode in that slice's `barcodes.tsv`
- `analysis.py` to reproduce the 151673 analysis (see below)
- `umap_overlay_151673.png`
- `per_slice/151673_umap.csv` with exact header `barcode,UMAP1,UMAP2`

Assessment:
- Each slice must have exactly its target number of distinct labels, also reported in `summary.csv`. Label names are arbitrary and slice-local.
- In `manifest.json`, describe how you obtained the labels and what the graph was used for in `method`. A neighborhood graph used only for an embedding (including the one built internally by UMAP) satisfies `has_graph` if you state that role. It does not imply spatial clustering. If a graph informed the labels, describe how. Your analysis must reproduce the partition and input to UMAP. Its neighbor graph satisfies the graph requirement. Do not claim extra steps you did not perform. No particular clustering method is required.
- Accuracy is the adjusted Rand index (ARI) against the manual partition on each slice, invariant to renaming labels. Spots with no manual annotation (NA) are excluded from accuracy, not from delivery. Normalized mutual information (NMI) is diagnostic only.
- Let M be the median of the 12 ARIs (average of the middle two). The science score is 0 for M < 0.25. From 0.25 to 0.3335 it rises linearly from 0.5 to 1, reaching 1 when M + 0.0001 >= 0.3335. If any slice has ARI < 0.10, the science score is capped at 0.5.
- Label every supplied barcode exactly once, including spots filtered during analysis. Missing more than 1% of annotated spots on any slice gives 0. For smaller losses, each missing annotated spot counts as a different singleton in accuracy. Any omission caps the score at the lesser of 0.99 and the lowest fraction of **all** supplied barcodes labeled on any slice. Unknown or duplicate barcodes are invalid.
- A valid bundle, reproducible analysis, a computed UMAP and a matching plot are mandatory for any credit. Otherwise the reward is 0; if these checks pass, it is the capped science score rounded to three decimals. Label identities in the plot must match the CSV, not just match up to permutation.

Replay of slice 151673:
- Submit a standalone Python script `analysis.py` (up to 64 KiB). The grader runs
  `python -I analysis.py <slice_directory> <seed>` on a fresh copy of the original
  slice. Read the raw data there, recompute the labels and representation, and write
  CSV to stdout without a header, one row per submitted barcode. Each row contains
  the barcode, predicted label and 2 to 128 numeric features for UMAP, in that order.
  Do not read your submitted results or embed precomputed answers in the script.
- Replay has 180 seconds, 3 GiB of virtual memory and one numerical thread. It has
  Python 3.12, NumPy, SciPy, pandas and scikit-learn at the versions in the task.
  You may use other tools in the rest of your analysis. The reproduced partition must
  match the labels for this slice up to renaming. The other eleven slices are scored
  directly from the CSVs.
- Include an `umap` object in the manifest with `n_neighbors` (integer 2 to 100),
  `min_dist` (0 to 1) and `metric` (euclidean, cosine or manhattan). Use a seed in
  [0, 2^32 - 1]. From the script's rows in their emitted order, the grader computes
  `umap.UMAP(**manifest["umap"], random_state=manifest["seed"], n_jobs=1).fit_transform(X)`
  on the float32 feature matrix X using umap-learn 0.5.12 with other defaults.
- Submitted coordinates are compared by barcode. Translation, reflection, rotation,
  uniform scaling and rounding are allowed. After centering and normalizing both
  point clouds to unit Frobenius norm, we align them orthogonally. Error up to 1%
  passes. To accommodate hardware variation, error up to 15% also passes if the
  two layouts share at least 80% of each point's 15 nearest neighbors on average.
  A near-affine copy of tissue positions (fit R² >= 0.999 on both axes) fails.
  No tool logs or screenshots of code execution are needed.

Visual contract (spatial-umap-v2):
- Submit `per_slice/151673_umap.csv` with exact header `barcode,UMAP1,UMAP2`.
  Include exactly one row for every barcode in `per_slice/151673_labels.csv`,
  no other barcodes, and finite numeric coordinates from your computed 2D UMAP.
  Both axes must vary. Row order is unrestricted; barcodes associate coordinates
  with the submitted predicted labels. Do not substitute tissue coordinates.
- `umap_overlay_151673.png` must show that same UMAP point cloud for slice 151673,
  colored categorically by the submitted predicted labels, with all seven domains
  represented and a readable legend (or direct labels) identifying those labels.
  Descriptive prefixes are allowed: for example, "Domain 0" identifies label "0".
  Identify slice 151673 and the UMAP axes. Extra panels are allowed if the required
  UMAP panel is clearly identifiable. Plot all submitted spots without cropping
  away domains; ordinary point overlap is allowed.
- The UMAP presentation may use any palette, font, marker, point size, opacity,
  legend order/location, aspect ratio, or layout.
  Axis reversal, rotation, and reflection are allowed if applied consistently.
  A readable single-frame PNG is required (at most 16 million pixels, 4096 per side);
  there is no minimum file size.

Rules:
- Use the exact per-slice target cluster counts from `/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/input/data/slice_config.csv`.
- Treat `/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/input` as read-only.
- Keep all solver-created files under `/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
