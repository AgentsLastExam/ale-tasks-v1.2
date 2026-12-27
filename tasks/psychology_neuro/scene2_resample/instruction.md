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
Report mean and maximum with at least five significant digits.
Column order and additional descriptive columns do not matter.

Required outputs:
- output/roi_mask_2mm_nn.nii.gz
- output/resample_settings.png
- output/scene2_stats.csv

## Input Files
All task inputs are staged in:
- `/home/user/Desktop/psychology_neuro/scene2_resample/base/input`

Key staged files:
- `/home/user/Desktop/psychology_neuro/scene2_resample/base/input/statmap_z_2mm.nii.gz`
- `/home/user/Desktop/psychology_neuro/scene2_resample/base/input/roi_mask_1mm.nii.gz`

## Software
3D Slicer 5.0.3 is installed. This launcher requests the staged volumes at startup. If they are not loaded, open them from the input directory above:
- `/home/user/Desktop/psychology_neuro/scene2_resample/base/software/launch_gui.sh`

## Required Output Files
Save these outputs exactly under `/home/user/Desktop/psychology_neuro/scene2_resample/base/output`:
- `/home/user/Desktop/psychology_neuro/scene2_resample/base/output/roi_mask_2mm_nn.nii.gz`
- `/home/user/Desktop/psychology_neuro/scene2_resample/base/output/resample_settings.png`
- `/home/user/Desktop/psychology_neuro/scene2_resample/base/output/scene2_stats.csv`

## Evaluation
You only pass if all required output files exist, are readable, and satisfy the task-specific correctness checks against hidden reference data.
Focus on this correctness target:
- The mask must match the statistical map's grid and the nearest-neighbor ROI at every voxel (mask > 0.5). Matching summary statistics alone is not sufficient. The single CSV row must reflect that ROI.
- The screenshot must be a capture of 3D Slicer itself (the screen, its window or the module panel) that legibly shows the resampling module's settings: the input volume `roi_mask_1mm`, the reference volume `statmap_z_2mm` and nearest-neighbor interpolation.

Any credit requires all three files, a readable, nonempty mask on the correct grid and a qualifying settings screenshot. The mask and CSV are then assessed independently against the target ROI and its statistics for partial credit.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
