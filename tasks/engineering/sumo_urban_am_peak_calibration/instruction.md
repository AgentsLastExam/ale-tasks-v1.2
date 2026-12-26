You are working on a Linux machine (4 CPUs, no GPU, no network access) to build a calibrated SUMO AM-peak submission for an urban grid sub-network.

Visible task files:
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/input/task_prompt.md`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/input/calibration_report.schema.json`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/input/output_contract.json`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/input/examples/report_template.example.json`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/input/starter_project/`

Software: SUMO 1.26.0 is installed in the system Python 3.12 (`python`). Its programs (`sumo`, `duarouter`, `netconvert`, `od2trips` and the others) and the scripts in `$SUMO_HOME/tools` (for example `randomTrips.py`, `routeSampler.py`, `duaIterate.py`) run from PATH, and `python` imports `sumolib`, `traci`, NumPy, SciPy, lxml and jsonschema.

What you must do:
1. Read `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/input/task_prompt.md` and `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/input/output_contract.json` first.
2. Use the visible starter project under `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/input/starter_project` to repair the broken SUMO configuration, demand, signal timing, and vehicle-type setup.
3. Write the final submission tree under `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/output` with the required files at the documented locations.

Required output files:
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/output/network.net.xml`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/output/additionals/bus_stops.add.xml`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/output/additionals/tlsLogic.add.xml`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/output/additionals/vtypes.add.xml`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/output/demand/routes.rou.xml`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/output/simulation/sumocfg.sumocfg`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/output/calibration_report.json`
- `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/output/DECISIONS.md`

Simulation and reporting contract:
- Simulate seconds 0-3600. Report at least 3 distinct integer agent_seeds, without duplicates. The submitted configuration must also run with other seeds.
- The evaluator reruns `simulation/sumocfg.sumocfg` as submitted, on your agent_seeds and on hidden seeds. It overrides only the seed, the begin and end times (0 and 3600), the tripinfo output and the output prefix, and adds its own detector and edgeData files, among them its own copy of the twelve public loops with 900-s intervals, from which it computes the detector rows and the summary.
- The rerun sees only `input/` and `output/`, at their paths here: every file the configuration loads must be inside one of them. It runs at most four simulations at a time, and all of them (including sensitivity checks) together must finish within 1200 s; runs still going then fail.
- The configuration must load `network.net.xml` (or a byte-identical copy of it), `demand/routes.rou.xml` and `additionals/vtypes.add.xml` (each as a route or an additional file), and `additionals/tlsLogic.add.xml` and `additionals/bus_stops.add.xml` (as additional files). Preserve the starter network’s junctions, directed roads, lanes and lane-to-lane turns; edits to embedded signal timing are allowed. `vtypes.add.xml` defines passenger and HGV types (passenger, including the SUMO default, and truck or trailer) and `bus_stops.add.xml` at least one bus stop on a lane of the network.
- Report the mean number of completed tripinfo records as the AM-peak simulated trip total. A completed record has arrival >= 0; the records `tripinfo-output.write-unfinished` adds for vehicles still under way (arrival -1) do not count, here or in the acceptance check.
- Detector flows use matched detector/15-minute bins, expressed in vehicles/hour; reported means and standard deviations use the declared seeds.
- Corridor travel time is the sum of edgeData traveltime values over the ordered edges given in task_prompt.md for the full 0-3600-second horizon. Report corridor statistics over the declared seeds.
- Signal cycle is the sum of all phase durations. Use the ATSPM phase vectors as given, including transition durations; do not add or substitute yellow_s. Loaded phases are matched to ATSPM phases under the cyclic rotation that aligns the two phase-state sequences (index by index when none does).
- Calibrate demand, detector flows, corridor travel times and signal timing against the supplied observations. All reported results must be reproducible from the submitted configuration: the evaluator checks the report schema, locations and main statistics against the data and reruns on your agent_seeds. Provide three reproducible sensitivity sweeps as described in task_prompt.md; flat GEH fractions are valid. No sweep logs are required. Runtime is self-reported. Briefly explain your modeling choices and sensitivity results in DECISIONS.md; prose quality is not scored.
- Acceptance: the calibration is validated against observed 15-minute counts at independent induction loops whose locations are not published. There, the RMSE of the 15-minute flows (simulated mean over all rerun seeds against observed, in veh/h) must be at most 12% of the mean observed flow, and the hourly GEH must be below 5 at 85% of the loops. The mean trip total over the rerun seeds must be within 5% of the control total; each loaded signal program must match the ATSPM cycle within 2 s, the phase-state sequence up to a cyclic rotation and, phase by phase under that rotation, every phase split within 3 s; and each corridor's travel time must be within 15% (RMSE over the rerun seeds) of its private reference mean. The public Bluetooth CSV contains synthetic jitter and governs the report, not the 15% acceptance boundary. All acceptance and deliverable checks must pass; public flow RMSE is checked for reproducibility, not separately thresholded.

Rules:
- Do not modify files under `/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base/input`.
- You do not need to submit simulation result folders; the evaluator re-runs your SUMO configuration itself.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
