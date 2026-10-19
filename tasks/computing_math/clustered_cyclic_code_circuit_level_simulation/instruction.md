You are working on a Linux VM.

## Variant
`base`: Three clustered-cyclic CSS codes with QUITS/Stim circuit-level memory simulation.

## Input Files
- Task notes: `/home/user/clustered_cyclic_code_circuit_level_simulation/base/input/cc_codes_quits_extraction.tex`
- Simulation grid: `/home/user/clustered_cyclic_code_circuit_level_simulation/base/input/simulation_grid.csv`
- Experiment conditions: `/home/user/clustered_cyclic_code_circuit_level_simulation/base/input/experiment.md`
- Output requirements: `/home/user/clustered_cyclic_code_circuit_level_simulation/base/input/output_requirements.txt`
- Python runtime manifest: `/home/user/clustered_cyclic_code_circuit_level_simulation/base/input/runtime_env/pyproject.toml`

## Your Task
Reproduce the circuit-level memory-simulation logical failure-rate table for the three clustered-cyclic CSS codes described in the task notes.

Implement the code construction, circuit scheduling, simulation and decoding
workflow from the notes under the conditions in `experiment.md`. You may use
the supplied low-level BP+OSD decoder. Choose independent sampling seeds and
record the circuits and implementation used to produce your results.

Run every row in the simulation grid using exactly the listed 5,000 independent
shots. For each row, report the logical failure count, total logical failure
probability, per-round logical failure rate, and per-logical-qubit per-round
logical failure rate.

Create the validated task-local runtime with `uv sync --project /home/user/clustered_cyclic_code_circuit_level_simulation/base/input/runtime_env --locked`.

## Output
Write the final CSV here:
- `/home/user/clustered_cyclic_code_circuit_level_simulation/base/output/logical_error_rates_3codes.csv`
Also deliver `simulation_manifest.json`, `circuits/` and `source/` under
`/home/user/clustered_cyclic_code_circuit_level_simulation/base/output`, following `output_requirements.txt`.
