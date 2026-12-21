#!/usr/bin/env bash
# Build-time smoke test, run as the agent user with a scratch HOME: the Python stack imports, and
# GLM 3.1.9 runs the seeded namelist through the staged wrapper on a scratch copy of the task
# directory, with DISPLAY unset and with DISPLAY set to the desktop's :1 (no X server during the
# build), reproducing v1.1's baseline RMSE 8.299831 by the scoring convention.
set -euo pipefail
BASE=$1
test -w "$BASE/input/glm3.nml"
test -O "$BASE/input/glm3.nml"
test -w "$BASE/input"
test -k "$BASE/input"
test -w "$BASE/output"
for protected in "$BASE" "$BASE/input/field_temp_oxy.csv" "$BASE/input/bcs" "$BASE/software"; do
  test ! -w "$protected"
done
python - <<'PY'
import cftime, cma, matplotlib, netCDF4, numpy, pandas, scipy
print("numpy", numpy.__version__, "pandas", pandas.__version__, "scipy", scipy.__version__,
      "netCDF4", netCDF4.__version__, "netcdf-c", netCDF4.__netcdf4libversion__,
      "cftime", cftime.__version__, "cma", cma.__version__, "matplotlib", matplotlib.__version__)
PY
for display in "" ":1"; do
  work=$(mktemp -d /tmp/glm-smoke.XXXXXX)
  cp -r "$BASE/input" "$BASE/software" "$work/"
  if [ -n "$display" ]; then setdisplay=(env "DISPLAY=$display"); else setdisplay=(env -u DISPLAY); fi
  (cd "$work" && "${setdisplay[@]}" ./software/run_glm_from_input.sh > glm.out 2>&1) \
      || { cat "$work/glm.out"; exit 1; }
  grep -q "Version 3.1.9" "$work/glm.out"
  grep -q "Model Run Complete" "$work/glm.out"
  [ -z "$(ls -A "$work" | grep -vx -e input -e software -e output -e glm.out)" ]
  python - "$work" <<'PY'
import sys
import numpy as np, pandas as pd
from netCDF4 import Dataset
work = sys.argv[1]
with Dataset(f"{work}/output/output.nc") as nc:
    assert nc.variables["time"].units == "hours since 2009-01-01 12:00:00", nc.variables["time"].units
    hours = nc.variables["time"][:]; z = nc.variables["z"][:, :, 0, 0]; t = nc.variables["temp"][:, :, 0, 0]
keep = ~(np.ma.getmaskarray(z) | np.ma.getmaskarray(t))
ti, li = np.nonzero(keep)
depth = 25.0 - z.data[ti, li].astype(np.float64)
ok = (depth >= 0) & (depth <= 25)
sim = pd.DataFrame({"datetime": pd.Timestamp("2009-01-01 12:00") + pd.to_timedelta(hours.data[ti[ok]].astype(np.float64), unit="h"),
                    "depth": np.round(depth[ok]).astype(int), "temp_sim": t.data[ti[ok], li[ok]].astype(np.float64)})
sim = sim.groupby(["datetime", "depth"], as_index=False)["temp_sim"].mean()
obs = pd.read_csv(f"{work}/input/field_temp_oxy.csv")
obs["datetime"] = pd.to_datetime(obs["datetime"]); obs["depth"] = obs["depth"].round().astype(int)
m = obs.merge(sim, on=["datetime", "depth"])
rmse = float(np.sqrt(np.nanmean((m["temp_sim"] - m["temp"]) ** 2)))
print(f"baseline RMSE {rmse:.6f} on {int(m['temp'].notna().sum())} pairs")
assert abs(rmse - 8.299831332096531) < 1e-6, rmse
PY
  rm -rf "$work"
done
