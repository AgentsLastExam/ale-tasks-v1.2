The machine has 4 CPUs, 15 GB of memory and 32 GB of disk, and no network access.

You are calibrating GLM (General Lake Model) 3 for Lake Mendota, Wisconsin.

## Your Task
Tune the staged GLM namelist so the simulated vertical water-temperature
profiles match the staged observations with RMSE below 1.5 C.

## Visible Inputs
- GLM namelist to edit: `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/input/glm3.nml`
- Observation file: `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/input/field_temp_oxy.csv`
- Forcing directory: `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/input/bcs`
- Runtime wrapper: `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/software/run_glm_from_input.sh`

## Software
- The recommended wrapper, `software/run_glm_from_input.sh`, runs the staged GLM 3.1.9
  on `input/glm3.nml` in a fresh temporary directory. There `bcs/` points to `input/bcs/`
  and `output/` points to the task's `output/`. The wrapper prints GLM's `Glm.bin-Log.txt`,
  removes the temporary directory and returns GLM's exit status.
- Equivalent direct execution is also allowed. From a scratch directory containing a copy
  of the saved `glm3.nml`, make sure the forcing paths resolve to the staged inputs and
  `out_dir` is writable. Invoke the task's `software/glm` launcher, or `software/bin/glm.bin`
  with the task's `software/lib` first on `LD_LIBRARY_PATH`.
- Python 3 (`python3`) has NumPy, pandas, SciPy, netCDF4 and cma.

## What You Must Do
1. Modify only `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/input/glm3.nml`.
2. Leave the observation CSV, forcing CSVs, and staged GLM runtime unchanged.
3. Run the staged GLM on the saved final namelist and staged forcing to generate the simulation output.
4. Save the final simulation NetCDF exactly to `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/output/output.nc`.

Small changes in serialized parameter values can affect the fit. Check the result of the
saved namelist, not just a trial before rounding. Check that GLM exited successfully and
produced a new output file. A completion message or a file left by an earlier run is not enough.

## Important Constraints
- In the task directory, only edit the staged `input/glm3.nml` and put other work under
  `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/output`. Disposable
  working directories outside the task tree (e.g. under `/tmp`) are fine for trials and the final run.
- Do not replace the staged GLM binary
- The simulation must cover 2009-01-01 to at least 2015-12-29: keep `start = '2009-01-01 12:00:00'`
  and a `stop` no earlier than 2015-12-29 (the staged `stop` is `'2015-12-30 12:00:00'`)

## How the Result Is Checked
- Credit is binary: both the fit and the delivered profiles must pass. The checker receives
  only the two regular files `input/glm3.nml` (at most 1 MiB) and `output/output.nc`. It uses
  its own GLM 3.1.9, forcing and observations, not your other files. Reruns must exit cleanly
  within a combined 1,200 seconds. They use private `out_dir` and `out_fn` and the staged
  forcing keys (`meteo_fl`, `inflow_fl`, `outflow_fl`, `num_inflows`, `names_of_strms`).
  Do not rely on additional files being available.
- For the fit check only, the checker sets `nsave = 24` (24 model steps, daily at noon with
  the staged `dt = 3600` seconds). It does not change `dt`; exact time matching and the
  coverage requirement still apply if you change it.
- RMSE: at each fit output time, every active layer gets the depth 25 m minus its top height `z`
  (height above the lake bottom in the NetCDF output; a fixed 25 m datum, not the moving water
  surface); layers outside 0-25 m are dropped, depths are rounded to whole metres (halves to the
  even metre) and the temperatures of layers with the same rounded depth are averaged.
  Observation depths are rounded the same way. Each observation is matched to the output at its
  exact timestamp (all are at 12:00) and rounded depth, and the RMSE is taken over all matched
  observations that have a temperature. It must be below 1.5 C, and at least 2,681 of the 2,822
  observations that have a temperature (95%) must be matched.
- Deliver the entire classic-format NetCDF from your final namelist, copied unchanged if
  necessary. Any `nsave` producing at least one profile is allowed. For this check GLM uses
  your final save cadence; no overlap with the fit times is required. The variable layout,
  complete ordered time axis and layer counts (`NS`) must match. All active layers must be
  present and finite; their temperatures and heights must match within 0.01 C and 0.01 m.
  Do not export a subset of times, layers or variables.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
