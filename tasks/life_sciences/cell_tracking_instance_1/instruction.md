You are working on a Linux machine with 4 CPUs, 15 GB of memory and 20 GB of disk, and no network access.

You are performing cell tracking on two fluorescence microscopy time-lapse sequences of the same experiment.

## Task Directory
`/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base`

## Visible Inputs
- Sequence 01, 30 grayscale TIFF frames: `/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/input/01/t000.tif` through `/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/input/01/t029.tif`
- Sequence 02, 30 grayscale TIFF frames: `/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/input/02/t000.tif` through `/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/input/02/t029.tif`

## Software
`python` (Python 3.12) has NumPy 2.2.6, SciPy 1.15.3, scikit-image 0.25.2, Pillow 11.0.0, tifffile 2024.8.30 with imagecodecs, OpenCV, Matplotlib, PyTorch 2.11.0 (CPU) and Cellpose 3.1.1.3 installed. Cellpose's `cyto3`, `cyto2` and `nuclei` models are available offline.

## Your Task
For each sequence `01` and `02`:
1. Segment individual cells in every frame.
2. Track cells across all 30 frames so the same cell keeps a consistent positive integer label.
3. Save labeled tracking masks as `/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/output/<sequence>_RES/mask000.tif` through `.../<sequence>_RES/mask029.tif`, that is `output/01_RES/` for sequence 01 and `output/02_RES/` for sequence 02.
4. Save the sequence's lineage table as `/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/output/<sequence>_RES/res_track.txt`.

## Output Format
- Masks must be 2D labeled TIFF images with the same dimensions as the input frames.
- Pixel value `0` is background; positive integer values are cell IDs. A mask may hold at most 2,000 labels.
- `res_track.txt` must use Cell Tracking Challenge format with four whitespace-separated integer columns per row: `L B E P`.
- `L` is the cell label, `B` is the first frame index, `E` is the last frame index, and `P` is the parent label or `0`. A first line holding no integer, such as an `L B E P` header, is ignored.

## Evaluation
Each sequence's masks and table are compared with hidden manual annotations of that sequence:
- SEG: for each annotated cell in the annotated frames, the best intersection over union with any of your labels in that frame, averaged over the annotated cells. SEG_worst is the same average taken frame by frame, for the sequence's worst annotated frame.
- TRA: the Cell Tracking Challenge's tracking measure (Matula et al., 2015), which counts missed, spurious and merged cells and missing, extra or wrong links between frames, divisions included. Each label's `B` and `E` are taken from your masks.
- LNK: the Cell Tracking Challenge's linking measure from the same comparison, which counts only the missing, extra and wrong links between frames (a result that finds every cell but keeps no identity from frame to frame has LNK 0).
- BC(1), sequence 02 only: the Cell Tracking Challenge's branching correctness (Ulman et al., 2017), the F1 score of your divisions against the annotated ones. A division counts when its mother track ends within 1 frame of the annotated mother's end and both daughter tracks match; divisions are read from `P`.

A sequence passes at `SEG >= 0.5`, `TRA >= 0.9` and `LNK >= 0.6` for sequence 01, and at `SEG >= 0.6`, `TRA >= 0.8` and `LNK >= 0.6` for sequence 02. Its credit is 1 when it passes, otherwise `0.5 * min(SEG / g_SEG, 1) + 0.5 * min(TRA / g_TRA, 1) * min(LNK / g_LNK, 1)` with that sequence's thresholds `g_SEG`, `g_TRA` and `g_LNK`, at most 0.99. Sequence 02's credit then becomes `0.85 * credit + 0.15 * min(BC(1) / 0.4, 1)`, and sequence 02 passes only if, in addition, `BC(1) >= 0.4`.

The score is `w * (credit_01 + credit_02) / 2`, at most 0.99 unless both sequences pass, where `w = clip((SEG_worst of sequence 02 - 0.45) / (0.58 - 0.45), 0, 1)`: credit counts in full only when every annotated frame of sequence 02 is segmented with `SEG >= 0.58`, and not at all when one of them is at 0.45 or below.

A successful result should accurately segment the cells and keep their identities consistent over time. Do not modify files under `input/`; write final result files only under `/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
