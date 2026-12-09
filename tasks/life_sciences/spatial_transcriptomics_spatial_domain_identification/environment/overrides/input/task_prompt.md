You are given 12 human DLPFC 10x Visium slices and must identify spatial domains (cortical layers) on every slice.

Visible inputs:
- `input/data/<slice_id>/matrix.mtx`
- `input/data/<slice_id>/features.tsv` (Ensembl gene ID, gene symbol, feature type)
- `input/data/<slice_id>/barcodes.tsv`
- `input/data/<slice_id>/spatial/tissue_positions_list.csv`
- `input/data/<slice_id>/spatial/scalefactors_json.json`
- `input/data/slice_config.csv`

Recommended setup:
1. Work on Linux. The system `python` (Python 3.12) has the spatial transcriptomics stack installed.
2. Pin any random seeds you use.

Required output bundle under `output/`:
- `summary.csv` with exact header `slice_id,n_clusters_pred` (one row per slice)
- `manifest.json` — must contain `"has_graph": true`, `"has_embedding": true`, `"has_clustering": true`, an integer `"seed"`, and a nonempty string `"method"`
- `per_slice/<slice_id>_labels.csv` for all 12 slices with exact header `barcode,predicted_label`
- `umap_overlay_151673.png`

Hard requirements:
- `n_clusters_pred` for each slice must exactly equal `input/data/slice_config.csv`
- every barcode in a slice's `barcodes.tsv` gets one label in that slice's `per_slice/<slice_id>_labels.csv`
- keep `data/` read-only and write only under `output/`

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
