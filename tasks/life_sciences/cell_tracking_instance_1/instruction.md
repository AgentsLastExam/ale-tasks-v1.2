You are performing cell tracking on a fluorescence microscopy time-lapse sequence.

Task directory:
- `/home/user/cell_tracking_instance_1/base`

Visible inputs:
- 30 grayscale TIFF frames: `/home/user/cell_tracking_instance_1/base/input/01/t000.tif` through `/home/user/cell_tracking_instance_1/base/input/01/t029.tif`
- Optional Python dependency manifest: `/home/user/cell_tracking_instance_1/base/input/runtime_env/pyproject.toml`
- Optional Python dependency lockfile: `/home/user/cell_tracking_instance_1/base/input/runtime_env/uv.lock`
- Optional Python wrapper: `/home/user/cell_tracking_instance_1/base/software/python_cell_tracking.sh`

Recommended setup:
- Work on Linux in `/home/user/cell_tracking_instance_1/base`.
- If you need common image-processing packages, run:
  `UV_PROJECT_ENVIRONMENT=/tmp/agenthle_cell_tracking_runtime_env uv sync --project "/home/user/cell_tracking_instance_1/base/input/runtime_env"`
- You may run scripts through `/home/user/cell_tracking_instance_1/base/software/python_cell_tracking.sh`.

Your task:
1. Segment individual cells in every frame.
2. Track cells across all 30 frames so the same cell keeps a consistent positive integer label.
3. Save labeled tracking masks as `/home/user/cell_tracking_instance_1/base/output/mask000.tif` through `/home/user/cell_tracking_instance_1/base/output/mask029.tif`.
4. Save the lineage table as `/home/user/cell_tracking_instance_1/base/output/res_track.txt`.

Output format:
- Masks must be 2D labeled TIFF images with the same dimensions as the input frames.
- Pixel value `0` is background; positive integer values are cell IDs.
- `res_track.txt` must use Cell Tracking Challenge format with four whitespace-separated integer columns per row: `L B E P`.
- `L` is the cell label, `B` is the first frame index, `E` is the last frame index, and `P` is the parent label or `0`.

A successful result should accurately segment the cells and keep their identities consistent over time. Do not modify files under `input/`; write final result files only under `/home/user/cell_tracking_instance_1/base/output`.
