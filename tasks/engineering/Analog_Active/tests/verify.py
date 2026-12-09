"""Netlist and simulate the agent's output\\circuit.asc with the verifier's own LTspice.

Verification is separate: this VM boots fresh from the Task image, so its LTspice 26.0.2 and
stock library are the image's, untouched by the agent, and it receives only the declared
artifacts. scoring.py's docstring has the scoring. Here:

- circuit.asc must be a regular file of at most 2 MB; it alone is copied into a new, empty
  folder, so nothing the agent placed beside it (symbols, models) is seen.
- LTspice runs there twice, "-netlist circuit.asc" and then "-b sim.net" on the netlist with the
  verifier's analysis, each under a time limit, as the desktop account with its limited token
  (a scheduled task, Interactive logon, RunLevel Limited): it cannot write the verifier's files.
  This process only reads what LTspice wrote and computes the score.
- The stock LTM4648.asy and LTM4648.sub must have their pinned SHA-256; otherwise, or when
  LTspice cannot be run at all, verification fails as a Task error rather than scoring 0.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import stat
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scoring  # noqa: E402
from orbit_verify import write  # noqa: E402

TASK = Path(r"E:\agenthle\engineering\Analog_Active\Analog_Active_v1")
CIRCUIT = TASK / "output" / "circuit.asc"
HOME = Path(r"C:\Users\user")
LTSPICE = HOME / r"AppData\Local\Programs\ADI\LTspice\LTspice.exe"
LIB = HOME / r"AppData\Local\LTspice\lib"
STOCK = {
    LIB / r"sym\PowerProducts\LTM4648.asy": "982ba8d6bc42537a701e792fa9ad8013af10d2a6c320fba64c801216cfb28c2a",
    LIB / r"sub\LTM4648.sub": "fd527c44c5fba728fdb0f63534336ba61e274cf9df1394470ee4017db98c6c55",
    LTSPICE: "a94eb1789084db9f46375cce05110e03578f9cdb931867a0faaca5b200793f06",
}
WORK_ROOT = Path(r"C:\ProgramData\Orbit-ltspice-verify")
MAX_BYTES = 2_000_000
NETLIST_TIMEOUT = 180
SIM_TIMEOUT = 900

RUNNER = r"""
param([string]$Spec)
$ErrorActionPreference = 'Stop'
$job = Get-Content -Raw -LiteralPath $Spec | ConvertFrom-Json
$Name = $job.name; $Exe = $job.exe; $Arguments = $job.arguments; $Dir = $job.dir; $Timeout = [int]$job.timeout
$who = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $Exe -Argument $Arguments -WorkingDirectory $Dir
$principal = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Seconds ($Timeout + 60)) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $Name -Action $action -Principal $principal -Settings $settings -Force | Out-Null
try {
    Start-ScheduledTask -TaskName $Name
    $deadline = (Get-Date).AddSeconds($Timeout)
    $state = 'timeout'
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 500
        $info = Get-ScheduledTaskInfo -TaskName $Name
        $task = Get-ScheduledTask -TaskName $Name
        # 267011: not run yet; 267009: running
        if ($task.State -ne 'Running' -and $info.LastTaskResult -ne 267011 -and $info.LastTaskResult -ne 267009) {
            $state = 'exited'
            break
        }
    }
    if ($state -eq 'timeout') { Stop-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue }
    $code = (Get-ScheduledTaskInfo -TaskName $Name).LastTaskResult
    [pscustomobject]@{ state = $state; code = $code } | ConvertTo-Json -Compress
} finally {
    Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction SilentlyContinue
}
"""


class TaskError(RuntimeError):
    """The verifier itself cannot work; never the agent's fault."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finite(value):
    """JSON-safe echo of a measured number."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def kill_leftovers(work: Path) -> None:
    """End any LTspice still running on this folder (a timed-out run)."""
    script = (
        "Get-CimInstance Win32_Process -Filter \"Name='LTspice.exe'\" | "
        f"Where-Object {{ $_.CommandLine -like '*{work}*' }} | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   capture_output=True, timeout=120)


def run_limited(runner: Path, work: Path, exe: Path, arguments: str, timeout: int) -> dict:
    """Run exe with arguments in work as the desktop account's limited token; the job spec
    sits beside the runner, where the limited account cannot write."""
    name = f"ALE-ltspice-verify-{uuid.uuid4().hex[:12]}"
    spec = runner.parent / f"{name}.json"
    spec.write_text(json.dumps({"name": name, "exe": str(exe), "arguments": arguments,
                                "dir": str(work), "timeout": timeout}), encoding="utf-8")
    try:
        done = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", str(runner), "-Spec", str(spec)],
            capture_output=True, text=True, timeout=timeout + 300)
    except subprocess.TimeoutExpired as error:
        raise TaskError(f"the scheduled-task runner hung: {error}") from error
    finally:
        kill_leftovers(work)
        spec.unlink(missing_ok=True)
    lines = [l for l in done.stdout.splitlines() if l.strip().startswith("{")]
    if done.returncode != 0 or not lines:
        raise TaskError(f"could not run {exe.name} as the limited account: "
                        f"{done.returncode} {done.stdout[-2000:]} {done.stderr[-2000:]}")
    return json.loads(lines[-1])


def check_limited(runner: Path, work: Path) -> str:
    """The scheduled task really runs without administrator rights."""
    out = work / "whoami.txt"
    result = run_limited(runner, work, Path(r"C:\Windows\System32\cmd.exe"),
                         f"/c whoami /groups > {out}", 120)
    text = scoring.decode(out.read_bytes()) if out.is_file() else ""
    out.unlink(missing_ok=True)
    admin = [l for l in text.splitlines() if "S-1-5-32-544" in l]
    if result.get("state") != "exited" or "S-1-16-8192" not in text or \
            any("deny only" not in l.lower() for l in admin):
        raise TaskError(f"the limited account is not limited: {result} {text[-1500:]}")
    return "medium integrity, Administrators deny-only"


def files_loaded(log: str) -> list[str]:
    files, inside = [], False
    for line in log.splitlines():
        if line.strip().lower().startswith("files loaded"):
            inside = True
            continue
        if inside:
            if not line.strip():
                break
            files.append(line.strip())
    return files


def main() -> None:
    for path, digest in STOCK.items():
        if not path.is_file() or sha256(path) != digest:
            raise TaskError(f"{path} is not the stock file")

    result: dict = {"reward": 0.0}
    points = {"source_5v_on_vin": 0.0, "rfb_fb_to_ground": 0.0, "rload_out_to_ground": 0.0,
              "caps_vin_out_ss": 0.0, "tran_and_simulation": 0.0, "output_voltage": 0.0,
              "output_ripple": 0.0, "load_current": 0.0}
    result["points"] = points

    try:
        info = os.lstat(CIRCUIT)
    except OSError:
        result["error"] = "output\\circuit.asc is missing"
        write(result)
        return
    attributes = getattr(info, "st_file_attributes", 0)
    if not stat.S_ISREG(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        result["error"] = "output\\circuit.asc is not a regular file"
        write(result)
        return
    if info.st_size > MAX_BYTES:
        result["error"] = f"output\\circuit.asc is {info.st_size} bytes, more than {MAX_BYTES}"
        write(result)
        return
    data = CIRCUIT.read_bytes()

    WORK_ROOT.mkdir(exist_ok=True)
    runner = WORK_ROOT / "runner.ps1"
    runner.write_text(RUNNER, encoding="utf-8")
    work = WORK_ROOT / uuid.uuid4().hex
    work.mkdir()
    subprocess.run(["icacls.exe", str(work), "/grant", "*S-1-5-11:(OI)(CI)M", "/Q"],
                   check=True, capture_output=True)
    result["limited_account"] = check_limited(runner, work)
    (work / "circuit.asc").write_bytes(data)

    # ---- netlist ----
    started = time.monotonic()
    run = run_limited(runner, work, LTSPICE, f"-netlist {work / 'circuit.asc'}", NETLIST_TIMEOUT)
    result["netlist_run"] = {**run, "seconds": round(time.monotonic() - started, 1)}
    netfile = work / "circuit.net"
    if not netfile.is_file() or netfile.stat().st_size == 0:
        result["error"] = "LTspice wrote no netlist for circuit.asc"
        write(result)
        return
    try:
        net = scoring.parse(scoring.decode(netfile.read_bytes()))
        review = scoring.review(net, str(LIB / r"sym\PowerProducts\LTM4648.asy"))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        result["error"] = f"the netlist could not be read: {error!r}"
        write(result)
        return
    for name, ok in review.checks.items():
        points[name] = 0.10 if ok else 0.0
    result["netlist"] = {
        "module": review.module.element.name if review.module else None,
        "vin_net": review.module.vin if review.module else None,
        "load": review.load.name if review.load else None,
        "violations": review.violations,
        "tran": {k: finite(v) for k, v in review.tran.items()},
        "text": netfile.read_bytes()[:20000].decode("utf-8", errors="replace"),
    }

    # ---- simulation ----
    if not review.violations:
        nets = {n for e in net.elements for n in e.nodes}
        saves = (["V(out)"] if "out" in nets else []) + [f"I({r.name})" for r in review.out_resistors]
        simfile = work / "sim.net"
        text, meters = scoring.simulation_netlist(net, review.module, saves)
        simfile.write_bytes(text.encode("utf-8"))
        started = time.monotonic()
        run = run_limited(runner, work, LTSPICE, f"-b {simfile}", SIM_TIMEOUT)
        result["simulation_run"] = {**run, "seconds": round(time.monotonic() - started, 1)}
        log = scoring.decode((work / "sim.log").read_bytes()) if (work / "sim.log").is_file() else ""
        loaded = files_loaded(log)
        outside = [f for f in loaded if not (f.lower() == str(simfile).lower() or
                                             f.lower().startswith(str(LIB).lower() + "\\"))]
        stock_sub = str(LIB / r"sub\LTM4648.sub").lower()
        result["simulation"] = {"files_loaded": loaded, "log": log[-4000:]}
        measured = {"points": 0, "v_mean": None, "ripple_mv": None, "i_mean": None}  # until simulated
        simulated = False
        if not loaded:
            result["simulation"]["error"] = "LTspice wrote no simulation log"
        elif outside or stock_sub not in [f.lower() for f in loaded]:
            review.violations.append("the simulation loaded files other than the netlist and the "
                                     f"stock library: {loaded}")
        else:
            raw = work / "sim.raw"
            if raw.is_file() and raw.stat().st_size > 0:
                try:
                    traces = scoring.parse_raw(raw.read_bytes())
                    simulated = True
                    measured = scoring.measure(traces, review.load.name if review.load else None,
                                               meters, [r.name for r in review.out_resistors])
                except (ValueError, KeyError, IndexError) as error:
                    result["simulation"]["raw_error"] = str(error)
        delivers, why = scoring.module_delivers(measured)
        result["simulation"]["module_delivers"] = delivers
        if simulated and not delivers:
            review.violations.append(why)
        if not review.violations:
            points.update(scoring.l2_points(review.tran["ok"], simulated, measured))
        result["simulation"]["measured"] = {k: finite(v) for k, v in measured.items()}
        result["simulation"]["ran"] = simulated
    result["reward"] = min(1.0, max(0.0, round(sum(points.values()), 6)))
    write(result)
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
