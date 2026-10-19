You are working on a Linux VM to produce a one-day Hangzhou metro passenger simulation output bundle.

Visible task files:
- `/home/user/abm_hangzhou_metro/base/input/task_prompt.md`
- `/home/user/abm_hangzhou_metro/base/input/output_contract.json`
- `/home/user/abm_hangzhou_metro/base/input/simulation_contract.md`
- `/home/user/abm_hangzhou_metro/base/input/data/afc_hangzhou.csv`
- `/home/user/abm_hangzhou_metro/base/input/gis/hangzhou_lines.json`
- `/home/user/abm_hangzhou_metro/base/input/gis/hangzhou_stations.json`
- `/home/user/abm_hangzhou_metro/base/input/network_config/station_sequence.csv`
- `/home/user/abm_hangzhou_metro/base/input/network_config/operation_parameters.json`
- `/home/user/abm_hangzhou_metro/base/input/runtime_env/`
- `/home/user/abm_hangzhou_metro/base/software/bootstrap_uv_env.sh`
- `/home/user/abm_hangzhou_metro/base/software/python_with_task_deps.sh`

What you must do:
1. Read `/home/user/abm_hangzhou_metro/base/input/task_prompt.md`, `/home/user/abm_hangzhou_metro/base/input/output_contract.json`, and `/home/user/abm_hangzhou_metro/base/input/simulation_contract.md`.
2. Implement the public v2 stochastic model, including the published GIS distances, MNL route choice, train schedule, entry limits, FIFO queues, and train capacities. Choose and declare an unsigned 64-bit seed. Do not fit to AFC end times.
3. Write the final required deliverables under `/home/user/abm_hangzhou_metro/base/output`:
   - `/home/user/abm_hangzhou_metro/base/output/passenger_records.csv`
   - `/home/user/abm_hangzhou_metro/base/output/validation_report.txt`
   - `/home/user/abm_hangzhou_metro/base/output/simulation_manifest.json`
4. You may also write `/home/user/abm_hangzhou_metro/base/output/scatter_plot.png` if you want an optional plot artifact.

Rules:
- Keep trip identity aligned to the visible AFC records.
- Every trip completed by the public model under your declared seed is required; do not invent output for unserved demand.
- Do not modify files under `input/`.
- Keep final deliverables at the output-directory root.
- If you use the staged Python runtime, the helper wrappers may create task-local state under `/home/user/abm_hangzhou_metro/base/output/.runtime_state`.
