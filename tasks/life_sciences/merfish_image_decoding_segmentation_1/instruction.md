The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, no GPU and no network. `OMP_NUM_THREADS` is 4; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 4.

You are working on an Ubuntu machine to run the full MERFISH image-analysis pipeline
for one field of view of a human U2OS cell population stained against a
130-gene panel.

Task directory:
- `/media/user/data/agenthle/life_sciences/merfish_image_decoding_segmentation_1/base`

Inputs (all under `/media/user/data/agenthle/life_sciences/merfish_image_decoding_segmentation_1/base/input`; treat as read-only):
- `experiment.json` plus `primary_images.json`, `nuclei.json` and the per-FOV
  manifests `primary_images-fov_000.json` / `nuclei-fov_000.json`. These
  describe a starfish Experiment with one FOV, 8 hybridization rounds, and
  2 color channels.
- 16 primary fluorescence TIFFs
  `primary_images-fov_000-Z0-H<h>-C<c>.tiff` (h in 0..7, c in 0..1); each is
  2048x2048.
- 1 DAPI nuclear stain TIFF `nuclei-fov_000-Z0-H0-C0.tiff`.
- `codebook.json` mapping 130 target genes and 10 Blank controls to 16-bit
  MHD4 (Hamming-distance-4 with 1-bit error correction) binary codewords.
- `experiment.json` `extras.scale_factors` gives per-(round, channel)
  normalization scalars.
- `output_contract.json` lists the exact output files, columns, and dtypes
  your pipeline must produce.

Software:
- `python` (and `python3`) is Python 3.12 with starfish 0.3.4, Cellpose 3.1.1 and CPU-only
  PyTorch 2.3.1, together with the rest of starfish's and Cellpose's pinned dependencies
  (NumPy 1.26.4, SciPy 1.12.0, scikit-image 0.23.2, pandas 2.2.3, xarray, tifffile and
  others; `pip list` shows them). The `cellpose` and `starfish` command-line tools are on PATH.
- Cellpose's `nuclei` and `cyto3` model weights, with their size models, are already in
  Cellpose's default model directory `/home/user/.cellpose/models/`, so Cellpose loads them
  without a download.
- starfish 0.3.4's documentation sources, notebooks and example pipelines are in
  `/usr/share/doc/starfish-0.3.4/`.

Analysis requirements:
- Use the full 16-component MHD4 codewords with 1-bit error correction.
- The provided scale factors are intensity divisors for their round/channel tiles.
- Use starfish for image analysis and Cellpose for DAPI nuclear segmentation.
- Assign each decoded transcript to the nucleus whose mask contains its nearest
  integer pixel. Round x and y independently, with exact half-pixel ties going
  to the even integer (for example, 2.5 becomes 2 and 3.5 becomes 4). Use zero-based
  mask indexing [rounded y, rounded x]. A rounded pixel outside the FOV or outside
  every nucleus is extracellular and excluded from the nucleus-by-gene matrix.
  Keep the original decoded coordinates in the CSV.
- The DAPI image defines nuclear boundaries: `segmentation.tiff` labels the nuclei of
  the DAPI image, one positive label per nucleus. Build the nucleus-by-gene matrix
  for the 130 real genes, excluding blanks, and report the required quality metrics.

Outputs must go into `/media/user/data/agenthle/life_sciences/merfish_image_decoding_segmentation_1/base/output`:
- `decoded_transcripts.csv` with columns `gene, x, y, is_exact, total_magnitude`, one row
  per decoded transcript. `is_exact` is true when the spot matched its codeword with no bit
  error and false when it needed the 1-bit correction (written True/False or 1/0);
  `total_magnitude` is the spot's intensity magnitude.
- `segmentation.tiff` - 2048x2048 `uint16` labeled mask (background=0).
- `cell_by_gene.csv` - leading `cell_id` column (the legacy field name for a
  nucleus label) followed by the 130 real genes in codebook order; integer counts.
- `quality_metrics.json` - scalar keys whose numbers agree with the delivered files:
  `total_decoded_transcripts` (the rows of `decoded_transcripts.csv`, blanks included),
  `blank_rate` (the fraction of those rows that are Blank controls),
  `exact_match_fraction` (the fraction of rows with `is_exact` true),
  `n_cells` (the nuclei: positive labels in `segmentation.tiff`),
  `assigned_fraction` (the fraction of decoded real-gene transcripts assigned to a nucleus)
  and `mean_transcripts_per_cell` (the total count in `cell_by_gene.csv` divided by
  `n_cells`). Values rounded to four decimal places are accepted.

The historical `cell` names in these files and metrics refer to nuclei and
nuclear transcript counts, not inferred whole-cell boundaries.

All coordinates (`x`, `y`) in `decoded_transcripts.csv` must be zero-based pixel
coordinates within the 2048x2048 FOV so they line up with the segmentation
mask.
Reference-based decoding comparisons (per-gene correlation, real-transcript
count and spatial concordance) use only the inclusive interior region
`39 <= x <= 2007` and `39 <= y <= 2007`, in the original zero-based pixel coordinates.
The supplied benchmark has no labels outside this region; border calls are
not classified as correct or incorrect by these comparisons. Keep full-frame
outputs, nuclear assignments, the count matrix, blank rate and reported
quality metrics; do not crop the mask or translate coordinates.
Total-count plausibility compares decoded real-gene transcripts with the
reference real-gene total in that same region, excluding Blank controls from both counts.
Per-gene correlation, blank rate and spatial concordance earn credit only when your decoded
real-gene transcripts in that region number at least a tenth of the reference's.
`total_decoded_transcripts` still reports all decoded rows, including blanks.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
