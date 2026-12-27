# Hangzhou Metro Passenger Simulation

Implement the seeded, one-day, capacity-constrained passenger model specified
in `input/simulation_contract.md` (contract `hangzhou-discrete-event-v2`).
Read that entire specification and `input/output_contract.json` before coding.

Use the authentic `input/data/afc_hangzhou.csv`, the two GeoJSON files in
`input/gis/`, and `input/network_config/` operation parameters and directional
station sequences. Preserve all demand and the original row indices used by
the RNG contract. Implement the published route choice, geometry, scheduling,
entry admission, FIFO queues, transfers, capacity and completion rules.
Do not calibrate to observed AFC end times. The model specified in
`input/simulation_contract.md` and your declared seed determine completion.

Write at the `output/` root:

1. `passenger_records.csv`, all and only completed trips with the nine required columns.
2. `validation_report.txt`, the four truthful finite duration-validation metrics.
3. `simulation_manifest.json`, exactly the contract version and unsigned 64-bit seed.

Then run the congested-operation scenario: the same model with
`input/network_config/operation_parameters_congested.json` in place of
`operation_parameters.json`, writing the same three files under `output/congested/`.

Use UTF-8 for both bundles. Follow `input/output_contract.json` for the report:
label RMSE in minutes, round the three duration statistics to the nearest at
the precision reported (at least hundredths), and give the exact completed count.
Each scenario is scored independently, all or nothing, for half the total.
The six required files are evaluated, not the implementation or optional plot.

`scatter_plot.png` remains optional. Different seeds are valid.
NetworkX 3.6.1 defines the required routing tie order. Using the library is
optional: equivalent algorithms must preserve that order and reproduce the
specified model's results under each declared seed. The staged runtime lock
provides that version on Python 3.11 or later. The provided helpers are
`software/bootstrap_uv_env.sh` and `software/python_with_task_deps.sh`.
Do not modify `input/`. Keep final deliverables at the output root, and the
congested scenario's in `output/congested/`.
