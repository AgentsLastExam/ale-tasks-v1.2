You are a neuroimaging analyst completing a GUI workflow in 3D Slicer 5.0.3.

## Your Task
Workflow 2: resample a 1mm ROI mask to the 2mm statistical-map grid

Goal:
1. Open the staged ROI mask and statistical map in 3D Slicer.
2. Resample roi_mask_1mm.nii.gz onto statmap_z_2mm.nii.gz using nearest-neighbor interpolation.
3. Save the resampled mask as roi_mask_2mm_nn.nii.gz.
4. Export a screenshot of the resample settings as resample_settings.png.
5. Compute the ROI statistics on the resampled mask and save them to scene2_stats.csv.

Save one ROI row with the required columns `mean,max,voxel_count`.
Compute mean and maximum of the statistical map inside the
resampled ROI (mask > 0.5), and count those ROI voxels.
Column order and additional descriptive columns do not matter.

Required outputs:
- output/roi_mask_2mm_nn.nii.gz
- output/resample_settings.png
- output/scene2_stats.csv

## Input Files
All task inputs are staged in:
- `/home/user/scene2_resample/base/input`

Key staged files:
- `/home/user/scene2_resample/base/input/statmap_z_2mm.nii.gz`
- `/home/user/scene2_resample/base/input/roi_mask_1mm.nii.gz`

## Software
Launch the correct GUI workflow with:
- `/home/user/scene2_resample/base/software/launch_gui.sh`

Write all outputs under the staged task directory only.

## Required Output Files
Save these outputs exactly under `/home/user/scene2_resample/base/output`:
- `/home/user/scene2_resample/base/output/roi_mask_2mm_nn.nii.gz`
- `/home/user/scene2_resample/base/output/resample_settings.png`
- `/home/user/scene2_resample/base/output/scene2_stats.csv`

## Evaluation
You only pass if all required output files exist, are readable, and satisfy the task-specific correctness checks against hidden reference data.
Focus on this correctness target:
- The output mask must truly land on the 2 mm stat-map grid, the CSV must reflect that mask, and the settings screenshot must be readable.
