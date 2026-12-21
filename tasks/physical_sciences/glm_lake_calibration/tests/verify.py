"""Score a GLM Lake Mendota calibration by rerunning the delivered namelist.

The verifier runs in a separate sandbox and sees only the two deliverables,
input/glm3.nml and output/output.nc. Reward is 1 only when every check passes, as in v1.1:

1. glm3.nml is a regular file of at most 1 MiB. The fit rerun gets its bytes unchanged except
   nsave = 24, out_dir/out_fn (the verifier's own place), meteo_fl, inflow_fl, outflow_fl,
   num_inflows and names_of_strms, which are set to the staged values (glm_scoring.FORCED,
   glm_scoring.rerun_namelist: only lines GLM reads as those assignments are rewritten, so a
   second 'key =' on a line, which GLM ignores, or a Latin-1 byte in a comment reach GLM as
   they did in the agent's run). Output cadence and location cannot change the simulation,
   and the staged forcing is what the model must run on.
2. The verifier's own GLM 3.1.9 (assets/glm, the staged binary and libraries) runs it on its
   own copies of the forcing, as an unprivileged account in a fresh directory, within
   a shared GLM_TIMEOUT budget, and exits 0 with output/output.nc written. The account's processes are
   killed before root reads its output and log, through descriptors that follow no link.
3. The simulation starts at 2009-01-01 12:00:00 (the staged start; observations are at 12:00,
   as is the fit output with the staged timestep) and stops on or after 2015-12-29 00:00:00: the day of
   GLM's last "Running day" log line is 2015-12-29 or later (stop '2015-12-29 00:00:00' leaves
   2015-12-28 12:00 as the last daily output, so the output alone cannot show it).
4. v1.1's RMSE (glm_scoring.profile_rmse) of that output against the observations is below
   1.5 C, and it covers at least MIN_COVERAGE (95 %, 2,681) of the 2,822 observations with a
   temperature. v1.1 required only one matched pair: lw_factor = 1 with a 60 m basin and
   30-100 m layers matched 5 observations at 0.80 C.
5. output/output.nc is a classic-format NetCDF file (GLM writes CDF-1; a netCDF-4/HDF5 file,
   which could hold external or virtual datasets, is refused) holding GLM's time, NS, z and
   temp. For delivery verification leave nsave untouched, reusing the fit rerun only when
   its normalized input bytes are identical. Require the same complete time axis and variable
   layout, equal layer counts and agreement to TEMP_TOLERANCE C and HEIGHT_TOLERANCE m in
   every active layer. No overlap with the fit output or assumption about dt is needed.

A delivery problem scores 0 with its reason. A fault of the verifier itself (an asset missing
or not matching its pinned hash, an account it cannot create) raises, so the run is a verifier
error rather than a 0.
"""

from __future__ import annotations

import hashlib
import math
import os
import shutil
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from orbit_verify import write

import glm_scoring as gs

BASE = Path("/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base")
NAMELIST = BASE / "input" / "glm3.nml"
DELIVERED_NC = BASE / "output" / "output.nc"
ASSETS = Path("assets")
ACCOUNT = "glm-verify"
GLM_TIMEOUT = 1200  # seconds; the staged model runs in about 3 s
RMSE_THRESHOLD = 1.5
START = pd.Timestamp("2009-01-01 12:00:00")
STOP_REQUIRED = pd.Timestamp("2015-12-29")  # stop at or after 2015-12-29 00:00:00
MAX_NAMELIST_BYTES = 1 << 20
MIN_COVERAGE = 0.95  # share of the observations with a temperature that the RMSE must cover
TEMP_TOLERANCE = 0.01
HEIGHT_TOLERANCE = 0.01

PINNED = {  # sha256 of the verifier's own inputs; the staged files, unchanged from v1.1
    "glm/bin/glm.bin": "10c06f09840c3ddcfac7525672bdff90d3be4f0dbc3b51e25dd7521651f50e69",
    "glm/lib/libnetcdf.so.15": "729d28c61f9f3836a165e4e84e67efd5a8eeb9592fed5a1d07fe4fa22f88caab",
    "glm/lib/libnetcdf.so.19": "729d28c61f9f3836a165e4e84e67efd5a8eeb9592fed5a1d07fe4fa22f88caab",
    "glm/lib/libhdf5_serial.so.103": "12e4461acf307a6451c9be46ec068fa7a115f55833525aea4fc67bd3901748f6",
    "glm/lib/libhdf5_serial.so.103.3.0": "12e4461acf307a6451c9be46ec068fa7a115f55833525aea4fc67bd3901748f6",
    "glm/lib/libhdf5_serial_hl.so.100": "701cc4c731589d39a35519044b57c77201f9ea56f3bd7db2e38bff50806e7913",
    "glm/lib/libhdf5_serial_hl.so.100.1.4": "701cc4c731589d39a35519044b57c77201f9ea56f3bd7db2e38bff50806e7913",
    "glm/lib/libaec.so.0": "df4ff8a405f9c7c1e23c6a8c9dc94c9a1f16ccfac1b6b957adb538125fceaa42",
    "glm/lib/libaec.so.0.0.12": "df4ff8a405f9c7c1e23c6a8c9dc94c9a1f16ccfac1b6b957adb538125fceaa42",
    "glm/lib/libsz.so.2": "53f3c9c7b7ac1b704f80db9474c65f419c32c9b21e0b78b7f634967de9fa5fbe",
    "glm/lib/libsz.so.2.0.1": "53f3c9c7b7ac1b704f80db9474c65f419c32c9b21e0b78b7f634967de9fa5fbe",
    "input/bcs/meteo.csv": "8de1f35d95ed10fcbee74fba997454114aa21dbb1c8ba97082e70b9e66cad7c5",
    "input/bcs/outflow.csv": "a1f3aa983837adf1e78d5a88b3b5a1cdcc19642beeb1cac2ec4c60b29f61af1b",
    "input/bcs/pheasant.csv": "d75fee829ecef32fe77660912a743e6f128c4267eb369d8e6252e05fd0e0c672",
    "input/bcs/yahara.csv": "2f927862567f113ba0d569d5f204a63bce6ccbe06799c7d78acdd2d509531748",
    "input/field_temp_oxy.csv": "5155c769e4c1aea1f05333627bf87864094a5befa06ce8d09cc98e6f26fc4bad",
}


def sha256(path: Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def check_assets() -> None:
    for rel, expected in PINNED.items():
        path = ASSETS / rel
        if not path.is_file() or sha256(path) != expected:
            raise RuntimeError(f"verifier asset missing or changed: {path}")
    if sorted(p.name for p in (ASSETS / "input" / "bcs").iterdir()) != [
        "meteo.csv", "outflow.csv", "pheasant.csv", "yahara.csv"
    ]:
        raise RuntimeError("verifier forcing directory holds other files")


def finite(value):
    """JSON-safe copy of a result: non-finite numbers become strings."""
    if isinstance(value, dict):
        return {key: finite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite(item) for item in value]
    if isinstance(value, (float, np.floating)):
        value = float(value)
        return value if math.isfinite(value) else str(value)
    if isinstance(value, np.integer):
        return int(value)
    return value


def delivered_file(path: Path) -> str | None:
    """Why a deliverable path is unusable, or None (it must be a non-empty regular file)."""
    try:
        fd = gs.open_regular(path)
    except gs.UnsafeFile:
        return f"missing deliverable {path} (or not a regular file)"
    try:
        if os.fstat(fd).st_size == 0:
            return f"empty deliverable {path}"
    finally:
        os.close(fd)
    return None


def run_profiles(data: bytes, directory: Path, timeout: float, result: dict, label: str):
    directory.mkdir()
    rerun = gs.run_glm(data, assets=ASSETS, scratch=directory, account=ACCOUNT, timeout=timeout)
    result[f"{label}_seconds"] = round(rerun.seconds, 2)
    result[f"{label}_exit_code"] = rerun.returncode
    result[f"{label}_output_present"] = rerun.output is not None
    try:
        if rerun.returncode is None:
            raise gs.OutputError(f"exceeded the {GLM_TIMEOUT} s GLM budget")
        if rerun.returncode != 0 or rerun.output is None:
            raise gs.OutputError(f"failed (exit {rerun.returncode}, output present: {rerun.output is not None})")
        return gs.read_profiles(rerun.output), rerun
    except gs.OutputError as exc:
        result["glm_log"] = "\n".join(rerun.log.strip().splitlines()[-25:])
        raise gs.OutputError(f"GLM {label}: {exc}") from exc


def score(scratch: Path) -> dict:
    result: dict = {"reward": 0.0}
    problem = delivered_file(NAMELIST)
    if problem:
        return {**result, "error": problem}
    try:
        delivered_namelist = gs.read_regular(NAMELIST, MAX_NAMELIST_BYTES + 1)
    except (gs.UnsafeFile, OSError) as exc:
        return {**result, "error": f"glm3.nml cannot be read: {exc}"}
    if len(delivered_namelist) > MAX_NAMELIST_BYTES:
        return {**result, "error": f"glm3.nml is larger than {MAX_NAMELIST_BYTES} bytes"}
    rerun_bytes, replaced = gs.rerun_namelist(delivered_namelist)
    result["replaced_keys"] = replaced

    scratch.chmod(0o755)
    try:
        simulated, rerun = run_profiles(rerun_bytes, scratch / "fit", GLM_TIMEOUT, result, "rerun")
    except gs.OutputError as exc:
        return {**result, "error": str(exc)}

    stop_day = gs.last_simulated_day(rerun.log)
    result["rerun_start"] = str(simulated.start)
    result["rerun_stop_day"] = str(stop_day.date()) if stop_day is not None else "none"
    result["rerun_last_output"] = str(simulated.times[-1])
    if simulated.start != START:
        return {**result, "error": f"the simulation starts {simulated.start}, not {START}"}
    if stop_day is None or stop_day < STOP_REQUIRED:
        return {**result, "error": f"the simulation stops on {result['rerun_stop_day']}, before {STOP_REQUIRED.date()}"}

    obs = gs.observations(ASSETS / "input" / "field_temp_oxy.csv")
    rmse, pairs = gs.profile_rmse(gs.simulated_table(simulated), obs)
    observed = int(obs["temp_obs"].notna().sum())
    required = math.ceil(MIN_COVERAGE * observed)
    result["rerun_rmse"] = rmse
    result["matched_pairs"] = pairs
    result["required_pairs"] = required
    result["coverage_fraction"] = pairs / observed
    result["rmse_margin_c"] = RMSE_THRESHOLD - rmse
    result["rmse_below_threshold"] = rmse < RMSE_THRESHOLD and pairs >= required
    problems = []
    if pairs < required:
        problems.append(f"the RMSE covers {pairs} of the {observed} observations with a temperature, fewer than {required}")
    if not rmse < RMSE_THRESHOLD:
        problems.append(f"RMSE {rmse:.6f} C is not below {RMSE_THRESHOLD} C")

    result["delivered_matches_rerun"] = False
    problem = delivered_file(DELIVERED_NC)
    if problem:
        return {**result, "error": "; ".join(problems + [problem])}
    try:
        delivered = gs.read_profiles(DELIVERED_NC)
        result["delivered_first_output"] = str(delivered.times[0])
        result["delivered_last_output"] = str(delivered.times[-1])
        result["delivered_profiles"] = len(delivered.times)
        delivery_bytes, _ = gs.rerun_namelist(delivered_namelist, keep_cadence=True)
        expected = simulated
        if delivery_bytes != rerun_bytes:
            expected, delivery_run = run_profiles(
                delivery_bytes, scratch / "delivery", max(0, GLM_TIMEOUT - rerun.seconds), result, "delivery_rerun"
            )
            if expected.start != START or gs.last_simulated_day(delivery_run.log) != stop_day:
                raise gs.OutputError("the delivery rerun did not cover the same simulation period")
        result["expected_profiles"] = len(expected.times)
        agreement = gs.compare(delivered, expected)
    except gs.OutputError as exc:
        return {**result, "error": "; ".join(problems + [f"output/output.nc: {exc}"])}
    result.update(agreement)
    mismatch = []
    if agreement["layer_count_mismatches"]:
        mismatch.append(f"its layer counts differ from the rerun's at {agreement['layer_count_mismatches']} times")
    else:
        if not agreement["max_temp_difference"] <= TEMP_TOLERANCE:
            mismatch.append(f"its temperatures differ from the rerun's by up to {agreement['max_temp_difference']} C")
        if not agreement["max_height_difference"] <= HEIGHT_TOLERANCE:
            mismatch.append(f"its layer heights differ from the rerun's by up to {agreement['max_height_difference']} m")
    result["delivered_matches_rerun"] = not mismatch
    if mismatch:
        problems.append("output/output.nc is not this namelist's output: " + "; ".join(mismatch))
    if problems:
        return {**result, "error": "; ".join(problems)}
    return {**result, "reward": 1.0}


def main() -> None:
    check_assets()
    scratch = Path(tempfile.mkdtemp(prefix="glm-rerun-"))
    try:
        result = score(scratch)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    for key in ("rmse_below_threshold", "delivered_matches_rerun"):
        if key in result:
            result[key] = float(bool(result[key]))
    write(finite(result))


if __name__ == "__main__":
    main()
