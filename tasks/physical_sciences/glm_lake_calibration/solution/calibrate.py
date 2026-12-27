"""Reference solution: calibrate the staged Lake Mendota namelist with real GLM runs.

1. Coordinate search over lw_factor (the seeded 2.0 doubles incoming longwave), Kw,
   wind_factor, coef_mix_hyp and ch on coarse grids of physically plausible values, starting
   from the staged values: each candidate is a full 2009-2015 GLM run with daily output in a
   private directory, four at a time, scored by the instruction's RMSE; a parameter keeps its
   best grid value. The response to small parameter changes is rough (layer merging), so a
   local simplex search stalls; coarse steps do not. Stop once the best is below TARGET (a
   margin under the 1.5 C line) or after MAX_CYCLES passes.
2. Write the best values into input/glm3.nml (everything else as staged); solve.sh then runs
   the staged wrapper once, so output/output.nc is that namelist's own output.
"""

import math
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from pathlib import Path

import numpy as np
import pandas as pd
from netCDF4 import Dataset

BASE = Path("/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base")
SEED = (BASE / "input" / "glm3.nml").read_text()
NAMES = ["Kw", "coef_mix_hyp", "wind_factor", "lw_factor", "ch"]
TARGET = 1.45

OBS = pd.read_csv(BASE / "input" / "field_temp_oxy.csv")
OBS["datetime"] = pd.to_datetime(OBS["datetime"])
OBS["depth"] = OBS["depth"].round().astype(int)
OBS = OBS.dropna(subset=["temp"])
REQUIRED_PAIRS = math.ceil(0.95 * len(OBS))


def namelist(values):
    text = SEED
    for name, value in zip(NAMES, values):
        text, n = re.subn(rf"(?m)^(\s*{name}\s*=\s*)[^\r\n]*", lambda m: m.group(1) + f"{value:.6g}", text)
        assert n == 1, name
    return text


def rmse_of(nc_path):
    """The instruction's RMSE: depth = round(25 - layer top height), layer means, exact time."""
    with Dataset(nc_path) as nc:
        start = pd.Timestamp(nc["time"].units.split("since", 1)[1].strip())
        hours = np.asarray(nc["time"][:], dtype=float)
        counts = np.ma.filled(nc["NS"][:], 0)
        z = np.ma.filled(np.ma.asarray(nc["z"][:, :, 0, 0], dtype=float), np.nan)
        t = np.ma.filled(np.ma.asarray(nc["temp"][:, :, 0, 0], dtype=float), np.nan)
    if np.any(counts < 1) or np.any(counts > z.shape[1]):
        return math.inf
    ti, li = np.nonzero(np.arange(z.shape[1]) < counts[:, None])
    if not np.isfinite(z[ti, li]).all() or not np.isfinite(t[ti, li]).all():
        return math.inf
    depth = 25.0 - z[ti, li]
    ok = (depth >= 0) & (depth <= 25)
    sim = pd.DataFrame({
        "datetime": start + pd.to_timedelta(hours[ti[ok]], unit="h"),
        "depth": np.round(depth[ok]).astype(int),
        "temp_sim": t[ti[ok], li[ok]],
    }).groupby(["datetime", "depth"], as_index=False)["temp_sim"].mean()
    merged = OBS.merge(sim, on=["datetime", "depth"])
    if len(merged) < REQUIRED_PAIRS:
        return math.inf
    return float(np.sqrt(np.mean((merged["temp_sim"] - merged["temp"]) ** 2)))


def simulate(values, work):
    """One GLM run of the candidate in its own directory (bcs -> input/bcs, daily output)."""
    run = Path(tempfile.mkdtemp(dir=work))
    (run / "bcs").symlink_to(BASE / "input" / "bcs")
    (run / "glm3.nml").write_text(namelist(values))
    result = subprocess.run([str(BASE / "software" / "glm")], cwd=run, capture_output=True)
    nc = run / "output" / "output.nc"
    score = rmse_of(nc) if result.returncode == 0 and nc.exists() else math.inf
    shutil.rmtree(run)
    return score


GRIDS = {
    "lw_factor": [0.85, 0.9, 0.95, 1.0],
    "Kw": [0.2, 0.25, 0.3, 0.4, 0.5, 0.65, 0.8],
    "wind_factor": [0.7, 0.75, 0.8, 0.85, 0.9, 1.0],
    "coef_mix_hyp": [0.3, 0.4, 0.5, 0.6],
    "ch": [0.0013, 0.0016, 0.002],
}
MAX_CYCLES = 3


def main():
    work = Path(tempfile.mkdtemp(prefix="glm-calibrate-"))
    current = {name: float(re.search(rf"(?m)^\s*{name}\s*=\s*([^\s,]+)", SEED).group(1)) for name in NAMES}
    cache = {}
    best = None
    with ProcessPoolExecutor(max_workers=4) as pool:
        for cycle in range(MAX_CYCLES):
            for name, grid in GRIDS.items():
                candidates = [dict(current, **{name: value}) for value in grid]
                keys = [tuple(c[n] for n in NAMES) for c in candidates]
                todo = [k for k in dict.fromkeys(keys) if k not in cache]
                for key, score in zip(todo, pool.map(simulate, todo, repeat(work))):
                    cache[key] = score
                    print(f"{len(cache):3d} " + " ".join(f"{n}={v:g}" for n, v in zip(NAMES, key)) + f" RMSE={score:.4f}", flush=True)
                key = min(keys, key=cache.get)
                current = dict(zip(NAMES, key))
                best = cache[key]
                if best < TARGET:
                    break
            if best < TARGET:
                break
    shutil.rmtree(work)
    print(f"best RMSE {best:.4f} after {len(cache)} GLM runs: " + " ".join(f"{n}={current[n]:g}" for n in NAMES), flush=True)
    if not best < 1.5:
        sys.exit("calibration did not reach the threshold")
    (BASE / "input" / "glm3.nml").write_text(namelist([current[n] for n in NAMES]))


if __name__ == "__main__":
    main()
