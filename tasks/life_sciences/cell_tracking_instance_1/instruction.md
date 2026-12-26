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
1. Segment individual whole cells in every frame, including visible cytoplasm, not just nuclei.
2. Track cells across all 30 frames, keeping a consistent positive integer label throughout each uninterrupted track. Record divisions and re-entries in the lineage table.
3. Save labeled tracking masks as `/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/output/<sequence>_RES/mask000.tif` through `.../<sequence>_RES/mask029.tif`, that is `output/01_RES/` for sequence 01 and `output/02_RES/` for sequence 02.
4. Save the sequence's lineage table as `/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/output/<sequence>_RES/res_track.txt`.

## Output Format
- Masks must be 2D labeled TIFF images with the same dimensions as the input frames.
- Pixel value `0` is background; positive integer values are cell IDs. A mask may hold at most 2,000 labels.
- `res_track.txt` is a UTF-8 Cell Tracking Challenge table with four whitespace-separated integers per row: `L B E P`. Blank lines and an optional first header line containing no integer are ignored.
- Give exactly one row for each positive mask label `L` and no extra labels. `L` must appear in every frame from `B` through `E` inclusive (indices 0–29), and nowhere else. `P` is `0` for a track without a known predecessor; otherwise it names a different track in the same sequence that ends before `B`.
- At a division, end the mother's track and give both daughters new labels with `P` set to the mother. If a cell disappears and returns after a gap, use a new label with `P` set to its earlier label. A single returning track is not a division.

## Evaluation
Each sequence's masks and table are compared with hidden manual annotations of that sequence:
- SEG: for each annotated cell in the annotated frames, the best intersection over union with any of your labels in that frame, averaged over the annotated cells. SEG_worst is the same average taken frame by frame, for the sequence's worst annotated frame.
- TRA: the Cell Tracking Challenge's tracking measure (Matula et al., 2015), which counts missed, spurious and merged cells and missing, extra or wrong links between frames, divisions included. Each label's `B` and `E` are taken from your masks.
- LNK: the Cell Tracking Challenge's linking measure from the same comparison, which counts only the missing, extra and wrong links between frames (a result that finds every cell but keeps no identity from frame to frame has LNK 0).
- BC(1), sequence 02 only: the Cell Tracking Challenge's branching correctness (Ulman et al., 2017), the F1 score of your divisions against the annotated ones. A division counts when its mother track ends within 1 frame of the annotated mother's end and both daughter tracks match; divisions are read from `P`.

For graph accuracy, the verifier splits a gapped label into linked runs, ignores extra rows, and treats missing, malformed or duplicated rows and impossible parent links as having no parent. It uses the latest preceding run of a referenced mask label. These repairs do not make the submitted table consistent.

Table consistency `Q` is the fraction of distinct positive labels in the masks or table with a single well-formed row, an exact gapless lifetime, and either `P = 0` or a parent with its own unique, correctly timed row ending before the child starts. Each malformed data line without a positive label also adds one to the denominator. A missing, empty or unreadable table has `Q = 0`. Table errors do not erase SEG or the worst-frame measurement. Missing or unusable masks give the sequence zero credit and zero SEG_worst.

The thresholds `(g_SEG, g_TRA, g_LNK)` are `(0.5, 0.9, 0.6)` for 01 and `(0.6, 0.8, 0.6)` for 02. Base credit is 1 if all three thresholds are met and `Q = 1`; otherwise it is `0.5 * min(SEG / g_SEG, 1) + 0.5 * Q * min(TRA / g_TRA, 1) * min(LNK / g_LNK, 1)`, capped at 0.99. Sequence 01 passes at base credit 1. Sequence 02's credit becomes `0.85 * base_credit + 0.15 * min(BC(1) / 0.4, 1)`; it passes at base credit 1 and `BC(1) >= 0.4`.

The score is `w * (credit_01 + credit_02) / 2`, at most 0.99 unless both sequences pass, where `w = clip((SEG_worst of sequence 02 - 0.45) / (0.58 - 0.45), 0, 1)`: credit counts in full only when every annotated frame of sequence 02 is segmented with `SEG >= 0.58`, and not at all when one of them is at 0.45 or below.

Full credit denotes proficiency, not perfect reconstruction. The verifier also reports accuracy before the table adjustment, mean credit before weighting, margins relative to full-credit thresholds and counts of identical consecutive mask pairs. These diagnostics do not add requirements or restrict how predictions are made.

A successful result should accurately segment the cells and keep their identities consistent over time. Do not modify files under `input/`; write final result files only under `/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
