You are calibrating GLM (General Lake Model) 3 for Lake Mendota, Wisconsin.

## Your Task
Tune the staged GLM namelist so the simulated vertical water-temperature
profiles match the staged observations with RMSE below 1.5 C.

## Visible Inputs
- GLM namelist to edit: `/home/user/glm_lake_calibration/base/input/glm3.nml`
- Observation file: `/home/user/glm_lake_calibration/base/input/field_temp_oxy.csv`
- Forcing directory: `/home/user/glm_lake_calibration/base/input/bcs`
- Runtime wrapper: `/home/user/glm_lake_calibration/base/software/run_glm_from_input.sh`

## Software
- Use the staged GLM runtime wrapper at `/home/user/glm_lake_calibration/base/software/run_glm_from_input.sh`
- The wrapper uses the benchmark-provided GLM 3 binary and shared libraries in
  `/home/user/glm_lake_calibration/base/software`
- Do not assume `/usr/local/bin/glm` exists on this VM

## What You Must Do
1. Modify only `/home/user/glm_lake_calibration/base/input/glm3.nml`.
2. Leave the observation CSV, forcing CSVs, and staged GLM runtime unchanged.
3. Run `/home/user/glm_lake_calibration/base/software/run_glm_from_input.sh` to generate the simulation output.
4. Save the final simulation NetCDF exactly to `/home/user/glm_lake_calibration/base/output/output.nc`.

## Important Constraints
- Only edit `/home/user/glm_lake_calibration/base/input/glm3.nml` and write under `/home/user/glm_lake_calibration/base/output`
- Do not replace the staged GLM binary
- The output must cover the required 2009-01-01 through late-2015 simulation window
