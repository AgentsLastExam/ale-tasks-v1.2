#!/usr/bin/env bash
# A shell cannot drive Slicer's GUI, so the oracle resamples with nibabel: nearest neighbor,
# each statmap voxel takes the mask value at the closest 1 mm voxel centre. The screenshot is
# a capture of Slicer 5.0.3's Resample Scalar/Vector/DWI Volume panel (input roi_mask_1mm,
# reference statmap_z_2mm, nn) taken in this environment. This proves the verifier can award
# full credit; only a live agent run shows the GUI workflow.
set -euo pipefail

base=/media/user/data/agenthle/psychology_neuro/scene2_resample/base
mkdir -p "$base/output"
python resample.py "$base/input" "$base/output"
cp assets/resample_settings.png "$base/output/resample_settings.png"
