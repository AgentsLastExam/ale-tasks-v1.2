You are a building-controls engineer developing model predictive control (MPC)
for a single-family house cooling system.

## Input

Use the task input directory `/media/user/data/agenthle/engineering/mpc_control_building_v1/base/input`. It contains:

- `SFH.idf` and `Denver_current_TMY.epw`: the EnergyPlus building model and the
  weather file behind the canonical trace. The IDF declares `Version, 9.6`.
- `task_spec.json`: controller, tariff, comfort, reporting, and output-contract details.
- `benchmark_driver.py`: the deterministic simulation driver.
- `controller.py`: the controller interface and starter implementation.
- `canonical_baseline.csv`: the benchmark-owned EnergyPlus baseline trace for
  July 1-25 at 15-minute steps, used by the driver for model fitting and
  closed-loop simulation.

Do not substitute a different building, weather year, timestep, or tariff.

EnergyPlus 22.1.0 is installed in `/opt/energyplus-22.1.0`, with `energyplus`,
`ExpandObjects` and `ReadVarsESO` on the PATH; see
`/media/user/data/agenthle/engineering/mpc_control_building_v1/base/software/README.md` for a
sample invocation. Use the `-x` flag to run ExpandObjects automatically (the IDF
contains HVACTemplate objects). `python` is Python 3.12 with NumPy 2.5.4, SciPy
1.18.1, pandas 3.1.1, Matplotlib 3.11.2, openpyxl 3.1.5, PyYAML 6.0.3, cvxpy 1.9.3
(with Clarabel, OSQP, SCS and HiGHS) and scikit-learn 1.9.1. The machine has 4 CPUs
and 15 GB of memory, and no network.

## Task

Build and evaluate an MPC controller using the supplied deterministic benchmark
driver. The driver owns the simulation mechanics, the EnergyPlus-generated
baseline, model-training split, tariff calculations, output schema, and the
closed-loop plant update. Implement the documented functions in `controller.py`.

- Implement `fit_model`, `predict_next_temperature`, and `select_action` in
  `controller.py`. The model returned by `fit_model` must be JSON-serializable,
  predictions must be finite temperatures, and actions must be exactly one of
  0.0, 0.1, or 0.3 kg/s.
- Build two controller policies: one for energy-cost saving (mode
  `energy_saving`) and one for demand response / on-peak load reduction (mode
  `demand_response`). In both modes, use predicted consequences of control
  choices to decide the applied flow as observations arrive. A separate accurate
  temperature predictor alongside a purely reactive or scheduled rule is not MPC.
- Fit the one-step temperature model on the July 1-20 training transitions.
  Use July 21-25 to check predictions and tune model and policy choices, not
  to substitute recorded temperatures for predictions. You may calibrate a
  separate planning model on the visible data; identify any in-sample results.
- From the input directory, run `python benchmark_driver.py --controller
  controller.py --baseline canonical_baseline.csv --output-dir
  /media/user/data/agenthle/engineering/mpc_control_building_v1/base/output`. Training uses July 1-20, prediction
  validation uses July 21-25, and both policies run on the 25-day trace,
  reporting July 25 metrics as a development check.
- Report July 25 performance: cooling energy, electric energy, tariff cost,
  peak cooling load, peak-period average load, comfort degree-hours, load
  shifting behavior, and RC-model calibration quality.

The time-of-use tariff is:

- 0.06 USD/kWh during 00:00-11:59 and 20:00-23:59.
- 0.12 USD/kWh during 12:00-16:59.
- 0.25 USD/kWh during 17:00-19:59.

## Evaluation

The controller is scored on days you do not have. After you finish, the verifier
takes `/media/user/data/agenthle/engineering/mpc_control_building_v1/base/input/controller.py` and replays it with the
driver's own loop on the canonical trace for July 1-28, whose first 25 days are
your `canonical_baseline.csv`. Each scored pass starts in a fresh process with
`fit_model` on July 1-20. Each policy then gets `select_action` calls for July
1-28, with no prediction warm-up or history from the other policy. July 26-28
are scored against each day's baseline. In a third pass, `predict_next_temperature`
is called in order on the 191 baseline transitions wholly within July 26-27
(absolute steps 2400-2590). Only prior observations within a pass may carry
forward as state. The scored policies never see these prediction observations.
MPC is required in both modes. A language-model judge checks the source against
samples of actual replay decisions (observations, forecast excerpts, flows and
executed Python lines), not labels or claims in the report. Online, approximate
and explicit MPC are all acceptable; make the model basis of a precomputed
decision law inspectable in `controller.py`. Safety overrides are allowed. No
particular solver, horizon or shared prediction and planning model is required.

The controller must work under these conditions:

- It is self-contained in `input/controller.py`, a regular file of at most
  16 MiB: only that file is collected, so it cannot import other files you wrote.
- It uses only its arguments, the Python standard library and the installed
  packages. The replay runs it in a new empty directory, as an account that
  cannot read the task directory or the verifier's files, without network access
  and without the task's environment variables, so it must not read files, use
  the network or read environment variables.
- The three scored passes together (including loading and fitting) must finish
  within 20 minutes of wall-clock time on 4 CPUs. Report verification has its
  own 20-minute replay budget. Each process may use
  at most 8 GiB of address space and 64 processes and threads, and may write only
  to its own directory (`$HOME` and `$TMPDIR`), at most 1 GiB in all and 256 MiB
  per file, with at most 100,000 entries.

Definitions, as in the driver's `_metrics`, for each day's 96 steps:

- Comfort band: from the setpoint minus 1.0 °C to the setpoint plus 1.0 °C.
  Discomfort is the sum over the steps of the distance outside the band, times
  0.25 h, in K·h.
- Cost: electric energy (cooling energy / COP 3) times the tariff.
- Peak-period average load: the mean electric power in kW (cooling kW / COP 3)
  over 17:00-19:59.

Scoring:

- The reward is 0 if a scored pass fails (an exception, a non-finite prediction, an
  invalid action, or a limit above exceeded), if the energy-saving policy's mean
  daily discomfort over July 26-28 is above 4.0 K·h or the demand-response
  policy's above 8.5 K·h, or if, over July 26-28, either policy does not cost less
  than the baseline or the demand-response policy's peak-period average load is
  not below the baseline's.
- Otherwise it is the sum of: 10% for successful replay and 5% for predictive
  action selection in each policy; 15% for the July 26-27 one-step
  prediction error (mean absolute error up to 0.5 K full credit, up to 1.0 K 85%,
  up to 1.5 K 65%, up to 2.5 K 25%); 25% for energy saving, of which 55% cost,
  25% cooling energy and 20% comfort; 30% for demand response, of which 55%
  peak-period average load, 25% cost and 20% comfort; 10% for an accurate report in
  `results_summary.json` (a file of at most 8 MiB).
- Targets, for each scored day against that day's baseline: energy-saving cost
  65.44% of the baseline cost, energy-saving cooling energy 85% of the baseline
  cooling, demand-response peak-period average load 55% of the baseline's,
  demand-response cost 51.82% of the baseline cost. A value at or below its
  target (the cost targets with 5% tolerance) gets full credit, falling linearly
  to none at twice the target; each part is averaged over the three days. The
  comfort parts are full whenever the comfort limits hold.

## Required Output

Write these artifacts under `/media/user/data/agenthle/engineering/mpc_control_building_v1/base/output`. They are the driver's development
outputs for July 1-25. The driver writes them; only `results_summary.json`,
including your added interpretation, counts toward the 10% report credit:

1. `baseline_data.csv`: 15-minute baseline time series for July 1-July 25.
2. `mpc_energy_saving_data.csv`: 15-minute closed-loop time series for the
   energy-saving MPC.
3. `mpc_demand_response_data.csv`: 15-minute closed-loop time series for the
   demand-response MPC.
4. `mpc_actions_energy_saving.csv`: July 25 MPC actions for energy saving.
5. `mpc_actions_demand_response.csv`: July 25 MPC actions for demand response.
6. `rc_log_energy_saving.json`: fitted RC-model diagnostics.
7. `rc_log_demand_response.json`: fitted RC-model diagnostics.
8. `metrics_comparison.csv`: rows named `baseline`, `mpc_energy_saving`, and
   `mpc_demand_response`, with columns `cooling_kwh`, `elec_kwh`, `cost_usd`,
   `peak_load_kw`, `peak_hour_avg_kw`, and `discomfort_dh`.
9. `results_summary.json`: a JSON document with a concise narrative (at least 20
   words of analysis, in one or more string fields) and a machine-readable
   summary of baseline, MPC, savings, and RC calibration.

For report credit, include the six July 25 quantities in item 8 for each policy
and baseline, and July 21-25 one-step MAE or RMSE. The driver already provides
these; savings may be inferred from paired values. Use the driver's units with
its keys (`peak_load_kw` is cooling kW; `peak_hour_avg_kw` is electric kW).
Other clearly labeled layouts and rounding to two decimals are fine. Compare
cost and comfort with baseline, explain the observed change or lack of change
in load timing or peak use, and assess prediction quality. Distinguish actual
results from policy goals. The verifier repeats the 25-day development run in
the driver's original order in a separate process, checks reported numbers and
uses a language-model judge to assess the interpretation against those results
and your controller. Missing, inaccurate or unsupported reports, or failure to
reproduce the development run, lose only the 10% report credit.

The data CSVs must include at least these columns: `hour`, `cooling_w`,
`t_zone`, and `setpoint`. They should also include outdoor temperature, solar,
occupancy, and controller/action fields where available.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
