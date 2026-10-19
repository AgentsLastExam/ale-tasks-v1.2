You are completing a C. elegans neuron-tracking task on Linux.

## Task Directory
`/home/user/celegans_neuron_tracking/137`

## Visible Inputs
- Task file: `/home/user/celegans_neuron_tracking/137/input/137.h5`
- Solve guide: `/home/user/celegans_neuron_tracking/137/input/AGENT_README.md`
- Variant metadata: `/home/user/celegans_neuron_tracking/137/input/variant_manifest.json`
- Staged runtime manifest: `/home/user/celegans_neuron_tracking/137/input/runtime_env/pyproject.toml`
- Staged lockfile: `/home/user/celegans_neuron_tracking/137/input/runtime_env/uv.lock`
- GUI launcher: `/home/user/celegans_neuron_tracking/137/software/open_points_on_output.sh`
- Programmatic Python wrapper: `/home/user/celegans_neuron_tracking/137/software/python_with_task_deps.sh`

## Your Task
1. Read `/home/user/celegans_neuron_tracking/137/input/AGENT_README.md`.
2. Work from `/home/user/celegans_neuron_tracking/137/input/137.h5` for variant `137`.
3. Either launch the GUI with `/home/user/celegans_neuron_tracking/137/software/open_points_on_output.sh` or edit the file programmatically with `/home/user/celegans_neuron_tracking/137/software/python_with_task_deps.sh`.
4. Fill the `points[t, 1..30, :]` trajectories across frames while preserving neuron identity.
5. Save the completed result only to `/home/user/celegans_neuron_tracking/137/output/137.h5`.

## Output Requirements
- Preserve the existing image data and root attrs.
- Keep `points[:, 0, :]` as `NaN`.
- Do not rename datasets or change array shapes.
- Do not modify files under `/home/user/celegans_neuron_tracking/137/input`.
