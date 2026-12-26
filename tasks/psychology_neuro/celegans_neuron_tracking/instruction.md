You are completing a C. elegans neuron-tracking task on Linux.

## Task Directory
`/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137`

## Visible Inputs
- Task file: `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/input/137.h5`
- Solve guide: `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/input/AGENT_README.md`
- Variant metadata: `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/input/variant_manifest.json`
- GUI launcher: `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/software/open_points_on_output.sh`
- Programmatic Python wrapper: `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/software/python_with_task_deps.sh`

The machine has no network. Python 3.12 with h5py, NumPy, SciPy, scikit-image, OpenCV, SimpleITK, pycpd, scikit-learn and PyTorch (CPU only, with torchvision and albumentations) is installed.

## Your Task
1. Read `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/input/AGENT_README.md`.
2. Work from `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/input/137.h5` for variant `137`.
3. Either launch the GUI with `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/software/open_points_on_output.sh` or edit the file programmatically with `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/software/python_with_task_deps.sh`.
4. Track the 30 neurons across the frames, filling `points[t, 1..30, :]` while preserving neuron identity. Leave a slot `NaN` where the neuron is not visible or you cannot place it: a coordinate where the neuron is not annotated counts as an error.
5. Save the completed result only to `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/output/137.h5`.

## Output Requirements
- Preserve the existing image data and root attrs.
- Keep `points[:, 0, :]` as `NaN`.
- Do not rename datasets or change array shapes.
- Do not modify files under `/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/input`.

Section 6 of the solve guide explains how agreement with the published annotation is scored. Identity is checked within each frame and averaged over points, not frames. An annotated point you omit counts as a miss even if you leave the whole frame empty.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
