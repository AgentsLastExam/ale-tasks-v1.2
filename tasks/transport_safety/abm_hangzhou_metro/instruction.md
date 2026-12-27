You are working on a Linux machine to produce a one-day Hangzhou metro passenger simulation output bundle.

Visible task files:
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/task_prompt.md`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/output_contract.json`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/simulation_contract.md`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/data/afc_hangzhou.csv`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/gis/hangzhou_lines.json`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/gis/hangzhou_stations.json`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/network_config/station_sequence.csv`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/network_config/operation_parameters.json`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/network_config/operation_parameters_congested.json`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/runtime_env/`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/software/bootstrap_uv_env.sh`
- `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/software/python_with_task_deps.sh`

What you must do:
1. Read `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/task_prompt.md`, `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/output_contract.json`, and `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/simulation_contract.md`.
2. Implement the v2 stochastic model specified in `input/simulation_contract.md`, including the published GIS distances, MNL route choice, train schedule, entry limits, FIFO queues, and train capacities. Choose and declare an unsigned 64-bit seed. Do not fit to AFC end times.
3. Write the final required deliverables under `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/output`:
   - `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/output/passenger_records.csv`
   - `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/output/validation_report.txt`
   - `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/output/simulation_manifest.json`
4. Run the same model for the congested-operation scenario, with `input/network_config/operation_parameters_congested.json` in place of `operation_parameters.json` (a fleet shortage leaves 4-car trains of capacity 1,460, every station meters entry at 100 passengers per minute, and operation ends at 23:00 for track works), and write the same three deliverables for that run under `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/output/congested`:
   - `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/output/congested/passenger_records.csv`
   - `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/output/congested/validation_report.txt`
   - `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/output/congested/simulation_manifest.json`
5. You may also write `/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/output/scatter_plot.png` if you want an optional plot artifact.

Rules:
- NetworkX 3.6.1 defines the required path order, including ties. Using the library is optional. Equivalent routing and simulation algorithms must preserve that order and reproduce the specified model's results for both scenarios under their declared seeds.
- Write all six required files as UTF-8 (a byte-order mark is optional). Follow the names, units and precision in `input/output_contract.json`: label RMSE in minutes, round the three duration statistics to the nearest at the precision reported (at least hundredths), and give the exact completed passenger count.
- Each scenario earns half the score independently. Its manifest, all completed-trip records and report must agree with the specified model under that scenario's seed. There is no within-scenario partial credit or bonus for fitting observed exits. The six output files are evaluated, not your source code or optional plot.
- Keep trip identity aligned to the visible AFC records.
- Every trip completed by the model specified in simulation_contract.md under your declared seed is required; do not invent output for unserved demand.
- Do not modify files under `input/`.
- Keep final deliverables at the output-directory root, and the congested scenario's in `output/congested/`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
