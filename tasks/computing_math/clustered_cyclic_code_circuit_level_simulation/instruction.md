You are working on a Linux machine with 4 CPUs, 15 GB of memory and 20 GB of disk, and no network access.

## Variant
`base`: Three clustered-cyclic CSS codes with QUITS/Stim circuit-level memory simulation.

## Input Files
- Task notes: `/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base/input/cc_codes_quits_extraction.tex`
- Simulation grid: `/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base/input/simulation_grid.csv`
- Experiment conditions: `/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base/input/experiment.md`
- Output requirements: `/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base/input/output_requirements.txt`
- Python runtime manifest: `/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base/input/runtime_env/pyproject.toml`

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

The validated task-local runtime, the packages locked in `input/runtime_env/uv.lock` with QUITS v1.0.0, is preinstalled in the system Python (`python3`).

## Output
Write the final CSV here:
- `/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base/output/logical_error_rates_3codes.csv`
Also deliver `simulation_manifest.json`, `circuits/` and `source/` under
`/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base/output`, following `output_requirements.txt`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
