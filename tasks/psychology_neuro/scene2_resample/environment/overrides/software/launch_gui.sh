#!/usr/bin/env bash
# Opens 3D Slicer 5.0.3 with this Task's staged volumes, as v1.1's launcher did: the statistical
# map, the ROI mask and its smoothed variant. Extra arguments go to Slicer.
set -euo pipefail
base="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec /opt/Slicer-5.0.3-linux-amd64/Slicer \
  "$base/input/statmap_z_2mm.nii.gz" "$base/input/roi_mask_1mm.nii.gz" \
  "$base/input/roi_mask_1mm_smooth.nii.gz" "$@"
