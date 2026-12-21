"""GLM namelist rewriting, the rerun, and v1.1's profile RMSE, for tests/verify.py.

Everything here runs on the verifier's own copies (assets/): the GLM 3.1.9 binary and its
libraries, the four forcing CSVs and the observation table. The delivered namelist is data:
its bytes go to the verifier's GLM unchanged except for the forced keys below, and GLM runs as
an unprivileged account in a fresh directory with a time limit. Root reads what that account
could touch (the rerun's output and log) only through descriptors opened without following
links, after the account's processes are gone.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import signal
import stat
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from netCDF4 import Dataset

# ---------------------------------------------------------------------------------------------
# The namelist

FORCED = {
    "output": {"nsave": "24", "out_dir": "'output'", "out_fn": "'output'"},
    "meteorology": {"meteo_fl": "'bcs/meteo.csv'"},
    "inflow": {
        "num_inflows": "2",
        "names_of_strms": "'Yahara','Pheasant'",
        "inflow_fl": "'bcs/yahara.csv','bcs/pheasant.csv'",
    },
    "outflow": {"outflow_fl": "'bcs/outflow.csv'"},
}

_GROUP_START = re.compile(r"[ \t]*&[ \t]*([A-Za-z_]\w*)")
_GROUP_END = re.compile(r"[ \t]*/")
_ASSIGNMENT = re.compile(r"([ \t]*)([A-Za-z_]\w*)[ \t]*=")


def rerun_namelist(data: bytes, *, keep_cadence: bool = False) -> tuple[bytes, dict[str, str]]:
    """The delivered namelist's bytes with the forced keys set, and what they replaced.

    GLM 3.1.9 reads a namelist line by line: '&name' opens a group, a line starting with '/'
    closes it, a line starting with 'key =' assigns (a second 'key =' on the same line is
    ignored), and lines without one continue the value above. So the rewrite touches only a
    forced key that starts a line inside its group: that line and its continuation lines become
    'key = value'; a forced key a group lacks is added as its own line before the group's '/';
    a missing group is appended. Every other byte, comments and non-UTF-8 bytes included, stays
    as delivered for GLM to read, or refuse, as it would in the agent's own run.
    """
    overrides = {name: keys.copy() for name, keys in FORCED.items()}
    if keep_cadence:
        del overrides["output"]["nsave"]
    text = data.decode("latin-1")  # one character per byte, so the other bytes go back unchanged
    out: list[str] = []
    replaced: dict[str, str] = {}
    group: str | None = None
    present: set[str] = set()
    seen: set[str] = set()
    in_forced_value = False
    for line in text.splitlines(keepends=True):
        ending = line[len(line.rstrip("\r\n")):] or "\n"
        if group is None:
            match = _GROUP_START.match(line)
            if match:
                group, present, in_forced_value = match.group(1).lower(), set(), False
            out.append(line)
            continue
        forced = overrides.get(group, {})
        if _GROUP_END.match(line):
            for key, value in forced.items():
                if key not in present:
                    out.append(f"   {key} = {value}{ending}")
                    replaced[f"{group}.{key}"] = "(absent)"
            seen.add(group)
            group, in_forced_value = None, False
            out.append(line)
            continue
        match = _ASSIGNMENT.match(line)
        if match:
            key = match.group(2).lower()
            in_forced_value = key in forced
            if in_forced_value:
                present.add(key)
                replaced[f"{group}.{key}"] = line.strip()
                out.append(f"{match.group(1)}{match.group(2)} = {forced[key]}{ending}")
                continue
        elif in_forced_value:
            replaced[f"{group}.{key}"] += " " + line.strip()
            continue
        out.append(line)
    if group is not None:  # an unclosed group: GLM refuses the file whatever is appended
        seen.add(group)
    if out and not out[-1].endswith(("\n", "\r")):
        out.append("\n")
    for name, forced in overrides.items():
        if name not in seen:
            out.append(f"&{name}\n")
            out.extend(f"   {key} = {value}\n" for key, value in forced.items())
            out.append("/\n")
            replaced.update({f"{name}.{key}": "(no group)" for key in forced})
    return "".join(out).encode("latin-1"), replaced


# ---------------------------------------------------------------------------------------------
# Files a less-privileged writer could have touched

class UnsafeFile(ValueError):
    """A path that is not a regular file (missing, a link, a directory, a FIFO, ...)."""


def open_regular(path: Path) -> int:
    """A read-only descriptor for path if it is a regular file, never following a link."""
    try:
        before = os.lstat(path)
    except FileNotFoundError:
        raise UnsafeFile(f"missing: {path}") from None
    if not stat.S_ISREG(before.st_mode):
        raise UnsafeFile(f"not a regular file: {path}")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    after = os.fstat(fd)
    if not stat.S_ISREG(after.st_mode) or (after.st_dev, after.st_ino) != (before.st_dev, before.st_ino):
        os.close(fd)
        raise UnsafeFile(f"changed while opening: {path}")
    return fd


def read_regular(path: Path, limit: int) -> bytes:
    fd = open_regular(path)
    try:
        with os.fdopen(fd, "rb", closefd=False) as handle:
            return handle.read(limit)
    finally:
        os.close(fd)


# ---------------------------------------------------------------------------------------------
# The rerun

@dataclass
class Rerun:
    returncode: int | None  # None: killed at the time limit
    seconds: float
    log: str  # GLM's Glm.bin-Log.txt (and stderr), read after the account's processes are gone
    output: Path | None  # the NetCDF path it wrote (open with open_regular), or None


def ensure_account(account: str) -> None:
    if subprocess.run(["getent", "passwd", account], capture_output=True).returncode:
        subprocess.run(
            ["useradd", "--system", "--no-create-home", "--home-dir", "/nonexistent",
             "--shell", "/usr/sbin/nologin", account],
            check=True, capture_output=True,
        )


def _kill_account_processes(uid: int, pgid: int) -> None:
    """SIGKILL the rerun's process group and anything else the account runs; wait until none is left."""
    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    deadline = time.monotonic() + 30
    while True:
        alive = []
        for entry in os.scandir("/proc"):
            if entry.name.isdigit():
                try:
                    if os.stat(entry.path).st_uid == uid:
                        alive.append(int(entry.name))
                except FileNotFoundError:
                    pass
        if not alive:
            return
        if time.monotonic() > deadline:
            raise RuntimeError(f"processes of uid {uid} survive SIGKILL: {alive}")
        for pid in alive:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        time.sleep(0.2)


def run_glm(namelist: bytes, *, assets: Path, scratch: Path, account: str, timeout: float) -> Rerun:
    """Run the verifier's GLM on namelist in scratch/run as account. Root prepares everything
    first: the binary and its libraries as root-owned copies in scratch/runtime, the forcing as
    root-owned copies in scratch/run/bcs, glm3.nml and an empty output/; only then does the
    account own scratch/run and scratch/run/output. Root never writes there afterwards."""
    import pwd

    ensure_account(account)
    entry = pwd.getpwnam(account)
    scratch.chmod(0o755)
    runtime = scratch / "runtime"
    shutil.copytree(assets / "glm", runtime)
    for path in [runtime, *runtime.rglob("*")]:
        os.chown(path, 0, 0)
        path.chmod(0o755 if path.is_dir() or path.name == "glm.bin" else 0o644)
    run = scratch / "run"
    run.mkdir(mode=0o755)
    shutil.copytree(assets / "input" / "bcs", run / "bcs")
    for path in [run / "bcs", *(run / "bcs").iterdir()]:
        os.chown(path, 0, 0)
        path.chmod(0o755 if path.is_dir() else 0o644)
    (run / "glm3.nml").write_bytes(namelist)
    (run / "glm3.nml").chmod(0o644)
    (run / "output").mkdir(mode=0o755)
    os.chown(run / "output", entry.pw_uid, entry.pw_gid)
    os.chown(run, entry.pw_uid, entry.pw_gid)
    env = {
        "PATH": "/usr/bin:/bin", "HOME": str(run), "LANG": "C.UTF-8",
        "LD_LIBRARY_PATH": str(runtime / "lib"), "OMP_NUM_THREADS": "1",
    }
    started = time.monotonic()
    proc = subprocess.Popen(
        [str(runtime / "bin" / "glm.bin")], cwd=run, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        user=entry.pw_uid, group=entry.pw_gid, extra_groups=[], start_new_session=True,
    )
    try:
        _, stderr = proc.communicate(timeout=timeout)
        code = proc.returncode
    except subprocess.TimeoutExpired:
        code, stderr = None, b""
    finally:
        _kill_account_processes(entry.pw_uid, proc.pid)
        proc.wait()
    seconds = time.monotonic() - started
    try:
        log = read_regular(run / "Glm.bin-Log.txt", 4 << 20).decode("utf-8", errors="replace")
    except (UnsafeFile, OSError):
        log = ""
    log = log + "\n" + stderr[-20000:].decode("utf-8", errors="replace")
    nc = run / "output" / "output.nc"
    try:
        os.close(open_regular(nc))
        output = nc
    except (UnsafeFile, OSError):
        output = None
    return Rerun(code, seconds, log, output)


_RUNNING_DAY = re.compile(r"Running day\s+(\d+),")


def last_simulated_day(log: str) -> pd.Timestamp | None:
    """The calendar date of GLM's last 'Running day <Julian day number>' line: the day in which
    its simulation stopped (stop 2015-12-29 00:00:00 gives 2015-12-29)."""
    days = _RUNNING_DAY.findall(log)
    if not days:
        return None
    return pd.Timestamp("2000-01-01") + pd.Timedelta(days=int(days[-1]) - 2451545)


# ---------------------------------------------------------------------------------------------
# GLM NetCDF output and the RMSE

LAKE_DEPTH = 25.0  # v1.1's fixed datum: depth = 25 m - layer top height
CLASSIC_MAGIC = (b"CDF\x01", b"CDF\x02", b"CDF\x05")


class OutputError(ValueError):
    """A NetCDF file that is not GLM's profile output."""


@dataclass
class Profiles:
    start: pd.Timestamp  # the simulation start (the time units' reference)
    times: pd.DatetimeIndex  # absolute output times
    ns: np.ndarray  # active layer count per time
    z: np.ndarray  # (time, layer) layer top heights above the bottom, float64, NaN where unused
    temp: np.ndarray  # (time, layer) temperatures, float64, NaN where unused
    layout: dict

    def __post_init__(self):
        if not len(self.times) or self.times.hasnans or not self.times.is_monotonic_increasing or not self.times.is_unique:
            raise OutputError("output times must be nonempty, finite and strictly increasing")
        if self.z.ndim != 2 or self.z.shape != self.temp.shape or len(self.z) != len(self.times):
            raise OutputError("z and temp must have the same time and layer dimensions")
        if self.ns.shape != (len(self.times),) or not np.issubdtype(self.ns.dtype, np.integer):
            raise OutputError("NS must contain one integer count per time")
        if np.any(self.ns < 1) or np.any(self.ns > self.z.shape[1]):
            raise OutputError("NS is outside the available layer range")
        active = self.active_layers()
        for name in ("z", "temp"):
            if not np.all(np.isfinite(getattr(self, name)), where=active):
                raise OutputError(f"missing or non-finite {name} in an active layer")

    def active_layers(self) -> np.ndarray:
        return np.arange(self.z.shape[1]) < self.ns[:, None]


_UNITS = re.compile(r"^\s*hours\s+since\s+(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)\s*$")


def read_profiles(path: Path) -> Profiles:
    """GLM's time, NS, z and temp from a classic-format NetCDF; OutputError when it is not one.
    The file is read through a descriptor that open_regular checked (a regular file, no link
    followed); netCDF opens that descriptor's /proc/self/fd entry, the same open file."""
    try:
        fd = open_regular(path)
    except UnsafeFile as exc:
        raise OutputError(str(exc)) from None
    try:
        return _read_profiles_fd(fd)
    finally:
        os.close(fd)


def _read_profiles_fd(fd: int) -> Profiles:
    if os.pread(fd, 4, 0) not in CLASSIC_MAGIC:
        raise OutputError("not a classic-format NetCDF file (GLM writes CDF-1)")
    try:
        with Dataset(f"/proc/self/fd/{fd}", "r") as nc:
            for name in ("time", "NS", "z", "temp"):
                if name not in nc.variables:
                    raise OutputError(f"no variable {name!r}")
            units = getattr(nc.variables["time"], "units", "")
            match = _UNITS.match(str(units))
            if not match:
                raise OutputError(f"time units {units!r} are not 'hours since <start>'")
            start = pd.Timestamp(match.group(1))
            hours = np.ma.filled(np.ma.asarray(nc.variables["time"][:], dtype=np.float64), np.nan)
            if hours.ndim != 1 or not np.isfinite(hours).all():
                raise OutputError("time is not a finite 1-D axis")
            times = start + pd.to_timedelta(np.round(hours * 3600.0), unit="s")
            ns = np.ma.filled(nc.variables["NS"][:], 0)
            layout = {name: (var.dimensions, var.shape) for name, var in nc.variables.items()}
            arrays = {}
            for name in ("z", "temp"):
                var = nc.variables[name]
                if var.ndim != 4 or var.shape[2:] != (1, 1) or var.shape[0] != hours.size:
                    raise OutputError(f"{name} has shape {var.shape}, not (time, layers, 1, 1)")
                data = np.ma.asarray(var[:, :, 0, 0], dtype=np.float64)
                arrays[name] = np.ma.filled(data, np.nan)
    except OutputError:
        raise
    except Exception as exc:  # unreadable or malformed file: a scored failure, with the reason
        raise OutputError(f"cannot read it as NetCDF: {type(exc).__name__}: {exc}") from None
    return Profiles(start, pd.DatetimeIndex(times), ns, arrays["z"], arrays["temp"], layout)


def simulated_table(p: Profiles) -> pd.DataFrame:
    """v1.1's simulated profile table: for every time and active layer, depth = 25 - z kept
    within [0, 25] and rounded to whole metres (half to even, as Python's round), then the
    mean temperature of the layers sharing a (time, depth)."""
    ti, li = np.nonzero(p.active_layers())
    depth = LAKE_DEPTH - p.z[ti, li]
    inside = (depth >= 0) & (depth <= LAKE_DEPTH)
    table = pd.DataFrame({
        "datetime": p.times[ti[inside]],
        "depth": np.round(depth[inside]).astype(np.int64),
        "temp_sim": p.temp[ti[inside], li[inside]],
    })
    return table.groupby(["datetime", "depth"], as_index=False)["temp_sim"].mean()


def observations(path: Path) -> pd.DataFrame:
    obs = pd.read_csv(path)
    obs["datetime"] = pd.to_datetime(obs["datetime"])
    obs["depth"] = obs["depth"].round().astype(np.int64)
    return obs.rename(columns={"temp": "temp_obs"})[["datetime", "depth", "temp_obs"]]


def profile_rmse(sim: pd.DataFrame, obs: pd.DataFrame) -> tuple[float, int]:
    """v1.1's RMSE: observations inner-joined to the simulated table on exact time and rounded
    depth, pooled over the matched pairs with a finite observed temperature."""
    merged = obs.merge(sim, on=["datetime", "depth"], how="inner")
    errors = (merged["temp_sim"] - merged["temp_obs"]).to_numpy(dtype=np.float64)
    errors = errors[np.isfinite(errors)]
    if errors.size == 0:
        return math.inf, 0
    return float(np.sqrt(np.mean(errors**2))), int(errors.size)


def compare(delivered: Profiles, rerun: Profiles) -> dict:
    """Compare complete profiles with GLM's own output at the submitted cadence."""
    if delivered.start != rerun.start or not delivered.times.equals(rerun.times):
        raise OutputError("time axis differs from the complete save schedule of glm3.nml")
    if delivered.z.shape != rerun.z.shape or delivered.layout != rerun.layout:
        raise OutputError("variable or dimension layout differs from GLM's output")
    mismatches = int(np.count_nonzero(delivered.ns != rerun.ns))
    result = {"common_times": len(rerun.times), "layer_count_mismatches": mismatches}
    if not mismatches:
        active = rerun.active_layers()
        for name, label in (("temp", "temp"), ("z", "height")):
            diff = np.abs(getattr(delivered, name)[active] - getattr(rerun, name)[active])
            result[f"max_{label}_difference"] = float(diff.max())
    return result
