# SUMO urban traffic calibration

Build a calibrated SUMO 1.26 microsimulation of the supplied urban grid for
the weekday AM peak 07:00–08:00. The agent time budget is 5 hours on a
Linux machine with 4 CPUs and 15 GB of memory, without a GPU or network
access. The data is synthetic.

## Inputs

The authoritative topology is `starter_project/inputs/network/starter.net.xml`.
The `inputs/detectors/` directory contains public detector locations, observed
15-minute counts and their data dictionary. `inputs/atspm/signals_reference.json`
contains observed signal cycle lengths, phase states and phase splits.
`inputs/od/` contains zones, a coarse home-work seed OD and AM-peak control
totals. `inputs/travel_times/bluetooth_corridors.csv` contains the two observed
corridors. The `inputs/starter/` directory contains the configuration, routes,
signal programs and vehicle types to repair and calibrate.

The OSM file and GTFS archive are placeholders. No OSM reconstruction or GTFS
schedule recovery is required. The synthesized grid has no additional turn
restrictions to recover.

## Deliverables

Use the task prompt's output directory as the submission root:

```text
network.net.xml
additionals/bus_stops.add.xml
additionals/tlsLogic.add.xml
additionals/vtypes.add.xml
demand/routes.rou.xml
simulation/sumocfg.sumocfg
calibration_report.json
DECISIONS.md
```

The submitted sumocfg may load the public-detector additional file, at any
output interval, to measure the fit (`additionals/detectors_public.add.xml` is
the canonical filename); the evaluator computes the reported detector numbers
from its own copy of the twelve loops. `additionals/turn_restrictions.add.xml` is
optional. The calibrated demand is represented by the route file.
The submitted signal programs must represent the observed ATSPM timing and
phase-state sequence. Submit configured bus stops and calibrated passenger/HGV
vehicle types. `DECISIONS.md` records the modeling decisions.

Do not submit simulation-result directories. All inputs remain read-only.
The configuration and report must reproduce their results from a fresh run.

## Report interface

`calibration_report.json` follows `calibration_report.schema.json` (schema_version
`"1.0"`). Preserve these keys and structures:

- `calibration_method`: `"routeSampler.py"`, `"cadytsIterate.py"`,
  `"duaIterate.py"` or `"other"`; with `"other"`, describe the method in
  `calibration_method_detail`;
- `agent_seeds`: at least three integer seeds;
- `runtime_seconds`: total calibration wall-clock seconds;
- `summary`: `geh_lt5_fraction_public_detectors`, `flow_rmse_vph`,
  `flow_rmse_pct_of_mean`, `am_peak_trip_total_simulated`,
  `am_peak_trip_total_control`, `am_peak_trip_rel_error_pct`;
- `detectors_public`: twelve rows, one per public loop, with `detector_id, edge,
  lane, observed_flow_vph, simulated_flow_vph_mean, simulated_flow_vph_std,
  geh_statistic, rel_error_pct`;
- `corridors`: two rows with `corridor_id, edges, bluetooth_tt_mean_s,
  simulated_tt_mean_s, simulated_tt_std_s, tt_rmse_s, tt_rmse_pct`;
- `tls`: four rows with `intersection_id, atspm_cycle_s, simulated_cycle_s,
  cycle_delta_s, per_phase_split_delta_s, phase_state_sequence_match, phase_states`;
- `sensitivity`: at least three distinct parameters, each with `parameter,
  values_tested, metric, metric_values`. Each has at least three tested values
  and matching metric values. `metric` is `"geh_lt5_fraction_public_detectors"`.

The formal schema specifies types and field nesting. Flows are vehicles/hour,
travel times and phase durations are seconds, error percentages are percentages,
and GEH fractions are between zero and one. The structural example at
`examples/report_template.example.json` contains placeholders.

The reported numbers are defined as follows; statistics "over the declared
seeds" use one simulation per seed in `agent_seeds`, and a standard deviation may
be the population or the sample one.

- `detectors_public`: `observed_flow_vph` is the loop's observed hourly flow, the
  sum of its four 15-minute `vehicles_mean` counts. A loop's simulated hourly
  flow in one run is the number of vehicles it counts in 0-3600 s;
  `simulated_flow_vph_mean` and `simulated_flow_vph_std` are its mean and standard
  deviation over the declared seeds. `geh_statistic` is
  sqrt(2 (M - C)^2 / (M + C)) for the simulated mean M and the observed flow C,
  and `rel_error_pct` is 100 (M - C) / C.
- `corridors`: `bluetooth_tt_mean_s` is the corridor's observed mean travel time
  from `bluetooth_corridors.csv`; `simulated_tt_mean_s` and `simulated_tt_std_s`
  are the mean and standard deviation of the corridor travel time over the
  declared seeds; `tt_rmse_s` is the root mean square over the declared seeds of
  (simulated travel time - `bluetooth_tt_mean_s`), and `tt_rmse_pct` is
  100 `tt_rmse_s` / `bluetooth_tt_mean_s`.
- `tls`: one row per signal in `signals_reference.json`, describing the program
  your configuration loads: `atspm_cycle_s` is the ATSPM cycle,
  `simulated_cycle_s` the sum of the loaded phase durations, `cycle_delta_s` the
  loaded minus the ATSPM cycle, `per_phase_split_delta_s` for each loaded phase,
  in the loaded order, its duration minus that of the ATSPM phase it is matched
  to (see the contract below), `phase_states` the loaded phase states, and
  `phase_state_sequence_match` whether they equal the ATSPM sequence up to a
  cyclic rotation.
- `summary`: `am_peak_trip_total_simulated` is the mean number of completed
  tripinfo records over the declared seeds, `am_peak_trip_total_control` the
  control total, and `am_peak_trip_rel_error_pct` 100 (simulated - control) /
  control. `geh_lt5_fraction_public_detectors` is the share of the twelve public
  loops whose `geh_statistic` is below 5. `flow_rmse_vph` is the root mean square,
  over the 48 public loop x 15-minute bins, of the difference between the
  simulated flow (that bin's count averaged over the declared seeds) and the
  observed flow, both in vehicles/hour; `flow_rmse_pct_of_mean` is
  100 `flow_rmse_vph` / the mean observed bin flow in vehicles/hour.

Simulation and reporting contract:
- Simulate seconds 0-3600. Report at least 3 integer agent_seeds. The submitted configuration must also run with other seeds.
- The evaluator reruns `simulation/sumocfg.sumocfg` as submitted, on your agent_seeds and on hidden seeds. It overrides only the seed, the begin and end times (0 and 3600), the tripinfo output and the output prefix, and adds its own detector and edgeData files, among them its own copy of the twelve public loops with 900-s intervals, from which it computes the detector rows and the summary.
- The rerun sees only `input/` and `output/`, at their paths here: every file the configuration loads must be inside one of them. It runs at most four simulations at a time, and all of them together must finish within 1200 s; runs still going then fail.
- The configuration must load `network.net.xml` (or a byte-identical copy of it), `demand/routes.rou.xml` and `additionals/vtypes.add.xml` (each as a route or an additional file), and `additionals/tlsLogic.add.xml` and `additionals/bus_stops.add.xml` (as additional files). `vtypes.add.xml` defines the vehicle types and `bus_stops.add.xml` at least one bus stop on a lane of the network.
- Report the mean number of completed tripinfo records as the AM-peak simulated trip total. A completed record has arrival >= 0; the records `tripinfo-output.write-unfinished` adds for vehicles still under way (arrival -1) do not count, here or in the acceptance check.
- Detector flows use matched detector/15-minute bins, expressed in vehicles/hour; reported means and standard deviations use the declared seeds.
- Corridor travel time is the sum of edgeData traveltime values over its edges for the full 0-3600-second horizon. Report corridor statistics over the declared seeds.
- Signal cycle is the sum of all phase durations. Each phase split includes its yellow and all-red duration. Loaded phases are matched to ATSPM phases under the cyclic rotation that aligns the two phase-state sequences (index by index when none does).
- Calibrate demand, detector flows, corridor travel times and signal timing against the supplied observations. All reported results must be reproducible from the submitted configuration: the evaluator recomputes every reported number except runtime_seconds and the sensitivity values from its rerun on your agent_seeds, and a difference beyond rounding fails (the tolerances are about 1%).
- Acceptance: the calibration is validated against observed 15-minute counts at independent induction loops whose locations are not published. There, the RMSE of the 15-minute flows (simulated mean over all rerun seeds against observed, in veh/h) must be at most 12% of the mean observed flow, and the hourly GEH must be below 5 at 85% of the loops. The mean trip total over the rerun seeds must be within 5% of the control total; each loaded signal program must match the ATSPM cycle within 2 s, the phase-state sequence up to a cyclic rotation and, phase by phase under that rotation, every phase split within 3 s; and each corridor's travel time must be within 15% (RMSE over the rerun seeds) of its observed mean.
