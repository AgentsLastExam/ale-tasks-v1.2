You are given 12 human DLPFC 10x Visium slices and must identify spatial domains on every slice.

Task directory:
- `/home/user/spatial_transcriptomics_spatial_domain_identification/base`

Visible inputs:
- Slice data directories: `/home/user/spatial_transcriptomics_spatial_domain_identification/base/input/data/<slice_id>/`
- Per-slice target cluster counts: `/home/user/spatial_transcriptomics_spatial_domain_identification/base/input/data/slice_config.csv`
- Optional Python runtime manifest: `/home/user/spatial_transcriptomics_spatial_domain_identification/base/input/runtime_env/pyproject.toml`
- Optional Python lockfile: `/home/user/spatial_transcriptomics_spatial_domain_identification/base/input/runtime_env/uv.lock`
- Baseline uv wrapper: `/home/user/spatial_transcriptomics_spatial_domain_identification/base/software/uv`
- Baseline Python 3.12 wrapper: `/home/user/spatial_transcriptomics_spatial_domain_identification/base/software/python3.12`
- Detailed task prompt: `/home/user/spatial_transcriptomics_spatial_domain_identification/base/input/task_prompt.md`

Recommended setup:
- Work on Linux in `/home/user/spatial_transcriptomics_spatial_domain_identification/base`.
- If you need the staged spatial transcriptomics stack, run:
  `/home/user/spatial_transcriptomics_spatial_domain_identification/base/software/uv sync --frozen --python 3.12 --project /home/user/spatial_transcriptomics_spatial_domain_identification/base/input/runtime_env`

Required outputs under `/home/user/spatial_transcriptomics_spatial_domain_identification/base/output`:
- `summary.csv` with exact header `slice_id,n_clusters_pred` (one row per slice)
- `manifest.json` — must contain `"has_graph": true`, `"has_embedding": true`, `"has_clustering": true`, an integer `"seed"`, and a nonempty string `"method"`
- `per_slice/<slice_id>_labels.csv` for all 12 slices with exact header `barcode,predicted_label`
- `umap_overlay_151673.png`
- `per_slice/151673_umap.csv` with exact header `barcode,UMAP1,UMAP2`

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
- Use the exact per-slice target cluster counts from `/home/user/spatial_transcriptomics_spatial_domain_identification/base/input/data/slice_config.csv`.
- Treat `/home/user/spatial_transcriptomics_spatial_domain_identification/base/input` as read-only.
- Keep all solver-created files under `/home/user/spatial_transcriptomics_spatial_domain_identification/base/output`.
