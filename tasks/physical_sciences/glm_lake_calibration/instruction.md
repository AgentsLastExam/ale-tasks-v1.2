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
- Use the staged GLM runtime wrapper at `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/software/run_glm_from_input.sh`
- The wrapper uses the benchmark-provided GLM 3 binary (GLM 3.1.9) and shared libraries in
  `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/software`
- The wrapper runs GLM on `input/glm3.nml` in a fresh temporary directory in which the
  namelist's relative paths mean what they mean in the task directory (`bcs/` is `input/bcs/`,
  `output` is `output/`); GLM writes its messages to `Glm.bin-Log.txt` in that directory rather
  than to the terminal, and the wrapper prints that log when GLM ends and then removes the
  directory. Nothing else is written outside where the namelist's `out_dir` points.
- Python 3 (`python3`) has NumPy, pandas, SciPy, netCDF4 and cma.

## What You Must Do
1. Modify only `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/input/glm3.nml`.
2. Leave the observation CSV, forcing CSVs, and staged GLM runtime unchanged.
3. Run `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/software/run_glm_from_input.sh` to generate the simulation output.
4. Save the final simulation NetCDF exactly to `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/output/output.nc`.

## Important Constraints
- Only edit `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/input/glm3.nml` and write under `/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base/output`
- Do not replace the staged GLM binary
- The simulation must cover 2009-01-01 to at least 2015-12-29: keep `start = '2009-01-01 12:00:00'`
  and a `stop` no earlier than 2015-12-29 (the staged `stop` is `'2015-12-30 12:00:00'`)

## How the Result Is Checked
- The checker reruns your final `glm3.nml` with its own copy of the staged GLM 3.1.9 and of the
  staged forcing and observation files. Before the rerun it sets `nsave = 24`, its own `out_dir`
  and `out_fn`, and the staged forcing keys (`meteo_fl`, `inflow_fl`, `outflow_fl`, `num_inflows`,
  `names_of_strms`), so changing those keys has no effect; every other key is used as you wrote
  it. The rerun has no other files, so a namelist that names any other file fails.
- RMSE: at each daily output time, every layer gets the depth 25 m minus its top height `z`
  (height above the lake bottom in the NetCDF output; a fixed 25 m datum, not the moving water
  surface); layers outside 0-25 m are dropped, depths are rounded to whole metres (halves to the
  even metre) and the temperatures of layers with the same rounded depth are averaged.
  Observation depths are rounded the same way. Each observation is matched to the output at its
  exact timestamp (all are at 12:00) and rounded depth, and the RMSE is taken over all matched
  observations that have a temperature. It must be below 1.5 C, and at least 2,681 of the 2,822
  observations that have a temperature (95%) must be matched.
- `output/output.nc` must be the classic-format NetCDF file GLM wrote when running your final
  namelist (with any `nsave` and output location), copied unchanged. GLM is deterministic: at
  every time it shares with the rerun's daily output, its layer counts must equal the rerun's
  and its layer temperatures and heights must match within 0.01 C and 0.01 m.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
