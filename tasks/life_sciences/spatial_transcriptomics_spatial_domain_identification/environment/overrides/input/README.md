# Spatial Domain Identification

This package contains 12 human DLPFC 10x Visium slices for an unsupervised spatial-domain benchmark.

Visible directory structure:
- `data/<slice_id>/` — per-slice counts, features (`features.tsv`: Ensembl ID, gene symbol, feature type), barcodes, and spatial coordinates
- `data/slice_config.csv` — per-slice target number of clusters
- `task_prompt.md` — operator-facing requirements

Use only the supplied matrices and metadata. Predict a domain for every supplied barcode, including spots filtered during analysis. See `task_prompt.md` for the layer/white-matter benchmark, scoring and UMAP requirements.
