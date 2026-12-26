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
- `umap_overlay_151673.png`
- `per_slice/151673_umap.csv` with exact header `barcode,UMAP1,UMAP2`

Assessment:
- Each slice must have exactly its target number of distinct labels, also reported in `summary.csv`. Label names are arbitrary and slice-local.
- In `manifest.json`, describe how you obtained the labels and what the graph was used for in `method`. A neighborhood graph used only for an embedding (including the one built internally by UMAP) satisfies `has_graph` if you state that role. It does not imply spatial clustering. If a graph informed the labels, describe how. The recorded code and its execution must support the stated graph use; flags alone do not suffice. No particular clustering method is required.
- Accuracy is the adjusted Rand index (ARI) against the manual partition on each slice, invariant to renaming labels. Spots with no manual annotation (NA) are excluded from accuracy, not from delivery. Normalized mutual information (NMI) is diagnostic only.
- Let M be the median of the 12 ARIs (average of the middle two). The science score is 0 for M < 0.25. From 0.25 to 0.3335 it rises linearly from 0.5 to 1, reaching 1 when M + 0.0001 >= 0.3335. If any slice has ARI < 0.10, the science score is capped at 0.5.
- Label every supplied barcode exactly once, including spots filtered during analysis. Missing more than 1% of annotated spots on any slice gives 0. For smaller losses, each missing annotated spot counts as a different singleton in accuracy. Any omission caps the score at the lesser of 0.99 and the lowest fraction of **all** supplied barcodes labeled on any slice. Unknown or duplicate barcodes are invalid.
- A valid bundle, supported graph disclosure, a computed UMAP and a matching plot are mandatory for any credit. Otherwise the reward is 0; if these checks pass, it is the capped science score rounded to two decimals. Label identities in the plot must match the CSV, not just match up to permutation.

UMAP computation evidence:
Make the 151673 computation and export traceable in your recorded tool actions. Show the actual code and its execution, including the input representation or neighbor graph, UMAP operation and parameters, and how its result is joined to barcodes and written to the final CSV. For example, running a script written through the tools suffices; if using an existing script, display the relevant code as well. No additional file or particular UMAP implementation is required. A manifest claim or plot alone is not evidence. Rounding and consistent display transformations are fine. Neither a different projection nor warped tissue positions are UMAP. A near-affine copy of tissue positions (fit R² >= 0.999 on both axes) fails the coordinate check.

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
