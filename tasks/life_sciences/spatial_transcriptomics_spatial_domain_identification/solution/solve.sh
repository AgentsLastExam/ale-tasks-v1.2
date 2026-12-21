#!/usr/bin/env bash
# Reference solution, run live from the inputs as an agent would (solve.py): per slice,
# log-normalised top-2000-variance genes, PCA(30), five rounds of 7-nearest-spot spatial
# averaging and a tied-covariance Gaussian mixture with the slice's K; UMAP of 151673's smoothed
# components. It first prints the versions of the instructed stack (Squidpy, scikit-misc, PyTorch
# included) as an offline smoke test of the agent's environment.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" /media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base
cat "$here/solve.py" >&2
sha256sum /media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/output/per_slice/151673_umap.csv >&2
