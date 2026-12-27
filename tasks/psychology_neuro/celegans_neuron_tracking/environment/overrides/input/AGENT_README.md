# Agent Guide — POINTS Neuron Tracking Task

You will complete a *C. elegans* whole-brain neuron tracking task using the staged task file for one variant. Read this before you start.

## 0. What You Are Given

For the current variant, the solve-time payload contains:

- `input/<variant>.h5` — the task file you must complete
- `input/variant_manifest.json` — metadata such as `T` and the 3 seeded frames
- `software/open_points_on_output.sh` — stable launcher that copies `input/<variant>.h5` to `output/<variant>.h5` and opens the POINTS GUI on the writable output file
- `software/python_with_task_deps.sh` — helper for programmatic edits with the staged Python environment

Recommended GUI entry point:

```bash
./software/open_points_on_output.sh
```

This opens the GUI on the desktop, on the writable output file. The launcher keeps running until you close the GUI, so start it in the background (`&`) if you want your shell back. While the GUI is open it holds `output/<variant>.h5` open for writing: save and close it before you edit that file with a script.

Programmatic path:

```bash
./software/python_with_task_deps.sh your_script.py
```

Inside the task file:

- `{t}/frame` — 4-D image at timepoint `t`, shape `(C, W, H, D)` with `uint8` voxels
- `points` — annotation array, shape `(T, 31, 3)` with float coordinates
  - index `0` is a sentinel and must stay `NaN`
  - indices `1..30` are the 30 target neurons
  - entries are `(x, y, z)` in voxel units
  - `NaN` means unannotated
- root attrs include `pixel_scale=[1, 1, 4]`, `N_points=30`, and the 3 `seed_frames`

The 3 seed frames already have all 30 neurons annotated. Your job is to fill the remaining frames while preserving neuron identity.

## 1. Coordinate Convention

POINTS uses pixel-center floating-point coordinates:

- `x` lives on the `W` axis
- `y` lives on the `H` axis
- `z` lives on the `D` axis
- voxel center `i` is at integer coordinate `i`
- valid bounds are strictly open: `-0.5 < coord < dim - 0.5`
- `pixel_scale = [1, 1, 4]`, so the z axis is anisotropic

## 2. GUI Workflow

1. Launch `./software/open_points_on_output.sh`.
2. In the points panel, select a neuron index `1..30`.
3. Move to an unannotated frame with `m` / `n` or the frame slider.
4. Scroll to the correct `z` slice with the mouse wheel.
5. Place the highlighted point with `f`.
6. Save regularly so `output/<variant>.h5` stays current.

## 3. Keybindings

| Action | Key |
|---|---|
| Step time forward | `m` |
| Step time backward | `n` |
| Next highlighted neuron | `b` |
| Previous highlighted neuron | `v` |
| Place point at cursor | `f` |
| Delete nearby point | `d` |
| Next anchor frame | `h` |
| Previous anchor frame | `g` |
| Scroll z-axis | mouse wheel |

## 4. Suggested Strategy

1. Inspect the 3 seeded frames first.
2. Track one neuron across time rather than all neurons frame by frame.
3. Use interpolation only over short smooth windows, then verify it.
4. Leave a slot `NaN` where the neuron is not visible (dark frames, outside the imaged volume) or you cannot place it. A placement in a slot the published annotation leaves blank counts as an extra.

## 5. Output Contract

- Deliverable path: `output/<variant>.h5`
- Preserve the original image data and attrs
- Update only the `points` dataset
- Keep `points[t, 0]` as `NaN`
- Do not rename datasets or change array shapes
- Do not modify root attrs such as `pixel_scale`, `N_points`, `T`, `W`, `H`, or `D`
- `points` may be stored in any floating-point dtype

## 6. Scoring

The score measures agreement with the published human annotation. A blank reference slot
counts as unannotated, not as proof of invisibility. Image peaks do not override the reference.
The 3 seed frames and index 0 are excluded. A point is present only if all three coordinates
are finite. Distance is `|Δx| + |Δy| + 4|Δz|`: a difference of one z slice alone exceeds
the hit tolerance. An image intensity peak need not coincide with the annotated position.

The score is the geometric mean of three terms:

- **Proximity:** `exp(-mean distance / 6)` over slots with both a placement and an annotation
  (same frame and neuron index). No shared slots gives zero.
- **Presence and localization:** `2 × hits / (2 × hits + wrong locations + extras + misses)`.
  A shared slot is a hit at distance ≤ 3, otherwise one wrong location, not an extra plus a miss.
  A placement alone is an extra; an annotation alone is a miss. Both absent contributes nothing.
- **Identity:** For each placement find the nearest annotation in the same frame, across all
  neuron indices. Count a match if the indices agree. Divide total matches by total placements.
  Repeat in reverse, from each annotation to the nearest placement, dividing reverse matches by
  total annotations. Average these two fractions. Ties go to the lowest neuron index. The search
  has no distance cutoff. A point with no counterpart anywhere in its frame still counts in
  its direction's denominator but cannot match. A frame empty on both sides contributes nothing.

Each fraction with a zero denominator is zero. If any term is zero, the score is zero.
