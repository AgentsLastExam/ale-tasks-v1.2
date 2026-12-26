#!/usr/bin/env bash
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
smoke_run() {
  local mode=$1 display=$2 work status
  local -a setdisplay
  work=$(mktemp -d /tmp/glm-smoke.XXXXXX)
  cp -r "$BASE/input" "$BASE/software" "$work/"
  python - "$work/input/glm3.nml" "$mode" <<'PY'
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
seed = path.read_bytes()
modified, count = re.subn(rb"(?im)^([ \t]*deep_mixing[ \t]*=[ \t]*)2\b",
                          lambda match: match[1] + sys.argv[2].encode(), seed)
assert count == 1, "expected one seeded deep_mixing = 2 assignment"
if modified != seed:
    path.write_bytes(modified)
PY
  echo "GLM smoke: deep_mixing=$mode DISPLAY=${display:-unset}"
  if [ -n "$display" ]; then setdisplay=(env "DISPLAY=$display"); else setdisplay=(env -u DISPLAY); fi
  (cd "$work" && "${setdisplay[@]}" ./software/run_glm_from_input.sh > glm.out 2>&1) || {
    status=$?
    tail -n 25 "$work/glm.out" >&2
    echo "GLM deep_mixing=$mode exited $status" >&2
    exit "$status"
  }
  grep -q "Version 3.1.9" "$work/glm.out"
  grep -q "Model Run Complete" "$work/glm.out"
  [ -z "$(ls -A "$work" | grep -vx -e input -e software -e output -e glm.out)" ]
  python - "$work" "$mode" <<'PY'
import sys
import numpy as np, pandas as pd
from netCDF4 import Dataset
work, mode = sys.argv[1:]
with Dataset(f"{work}/output/output.nc") as nc:
    assert nc["time"].units == "hours since 2009-01-01 12:00:00", nc["time"].units
    hours = np.ma.filled(nc["time"][:], 0)
    np.testing.assert_array_equal(hours, 24 * np.arange(1, 2555))
    counts = np.ma.filled(nc["NS"][:], 0)
    assert counts.shape == hours.shape and np.issubdtype(counts.dtype, np.integer)
    assert np.all((counts >= 1) & (counts <= 500)), "invalid active layer count"
    active = np.arange(500) < counts[:, None]
    profiles = {}
    for name in ("z", "temp"):
        assert nc[name].shape == (len(hours), 500, 1, 1), (name, nc[name].shape)
        values = np.ma.filled(nc[name][:, :, 0, 0][active], np.nan).astype(np.float64)
        assert np.isfinite(values).all(), f"missing or nonfinite active {name}"
        profiles[name] = values
depth = 25.0 - profiles["z"]
ok = (depth >= 0) & (depth <= 25)
sim = pd.DataFrame({"datetime": pd.Timestamp("2009-01-01 12:00") + pd.to_timedelta(np.repeat(hours, counts)[ok], unit="h"),
                    "depth": np.round(depth[ok]).astype(int), "temp_sim": profiles["temp"][ok]})
sim = sim.groupby(["datetime", "depth"], as_index=False)["temp_sim"].mean()
obs = pd.read_csv(f"{work}/input/field_temp_oxy.csv")
obs["datetime"] = pd.to_datetime(obs["datetime"]); obs["depth"] = obs["depth"].round().astype(int)
matched = obs.dropna(subset=["temp"]).merge(sim, on=["datetime", "depth"])
rmse = float(np.sqrt(np.mean((matched["temp_sim"] - matched["temp"]) ** 2)))
print(f"{len(hours)} daily profiles, RMSE {rmse:.6f} on {len(matched)} pairs")
assert np.isfinite(rmse)
if mode == "2":
    assert abs(rmse - 8.299831332096531) < 1e-6, rmse
PY
  rm -rf "$work"
}

smoke_run 2 ""
smoke_run 2 ":1"
smoke_run 0 ""
