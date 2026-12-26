"""Separate verifier for engineering/gcode, variant 125162_319.

It runs in a fresh VM of the Task image that holds only the declared artifact,
output/machining.FCStd. Everything else it uses is its own: the root-owned CAM runtime of the
image (FreeCAD 1.1.3, LinuxCNC rs274, the CAMotics stock backend, the Python 3.14.3 geometry
interpreter; native-stock and rs274 checked against pinned hashes), the replay and scoring code
in cam/, and blank.FCStd, the original tool library, machining-region.json and the hidden expert
stock in assets/. As in v1.1 (native_task.py, score_native.py):

1. The saved project is replayed by v1.1's preview pipeline (cam/preview_stock.py) in two
   steps, each run as an unprivileged account in its own transient systemd unit with a private
   /tmp, which ends every process it started. First FreeCAD opens the saved project and its
   LinuxCNC postprocessor exports the saved operations; root keeps copies of the program and
   operation rows. Then a fresh FreeCAD that opens only the original blank.FCStd replays that
   copy: rs274 interprets it, every physical motion is checked against the original target,
   stock, cutters, shanks and holders (0.001 mm), and CAMotics cuts the original stock (0.1 mm).
   Code that runs while FreeCAD restores the saved document can therefore change only the
   program. Each step has half as much time again as the public preview or more (LIMITS)
   to allow for runtime variation. The expert stock is not readable
   to the account, and root reads its results only from fixed paths as regular files the
   account owns, never through a link.
2. A delivery the replay rejects scores 0 with its reason: no project or one FreeCAD cannot open
   as a project, no active calculated operation, a tool outside the original library or with
   parameters or components that differ from the original, a collision, gouge or rapid move
   through material, a program the interpreter rejects with CANON_ERROR, and a complete replay
   in which some check could not be proved safe. A replay that does not finish (time budget,
   worker failure, missing runtime) is an evaluation error, never a score.
3. The replayed stock is compared with CAD-corrected expert stock in both directions (coverage and
   conformity, 10,000 samples per region, seed 1901): 0.3 mm agreement weighted 70% and 2.0 mm
   30%, separately in the public machining region and over the rest of the stock, and the lower
   of the two is the raw reward (cam/native_geometry.py).
"""

import hashlib
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
import time
import uuid
import zipfile
from pathlib import Path

from orbit_verify import write

STAGE = Path(__file__).resolve().parent
CAM = STAGE / "cam"
ASSETS = STAGE / "assets"
sys.path.insert(0, str(CAM))

OUTPUT = Path("/media/user/data/agenthle/engineering/gcode/125162_319/output")
PROJECT = OUTPUT / "machining.FCStd"
ACCOUNT = "camreplay"
RUNTIME = {
    "freecad": "/opt/ale-freecad/AppRun",
    "interpreter_runtime": "/opt/ale-cam/linuxcnc",
    "collision_python": "/opt/ale-cam/python/bin/python3",
    "stock_binary": "/opt/ale-cam/native-stock",
}
PINNED = {
    "/opt/ale-cam/native-stock": "6e232c92c34b7b2b6515ec77cfd010d853f376661449841fa92050b7c234af0c",
    "/opt/ale-cam/linuxcnc/usr/bin/rs274": "aa6c9b2b8ceefb0603435793baaac5238d384780ef67068983ef0a568bba2846",
    str(ASSETS / "reference_sim.stl"): "53e279ceb93a8adc2828bba3116c13e0ffede1f311300da4e29af3367c5f6def",
    str(ASSETS / "blank.FCStd"): "c0a37f54d4b7103f8bcd524dace6366feb374e3d967799c1f510cd21f0f42666",
    str(ASSETS / "machining-region.json"): "231a22a7e9dcbcb9616586dc5e67655570a2ce6e3cfda4090eab345db8c85ea8",
    str(ASSETS / "tool-library" / "original-tools.json"): "6953c7520f4ba0cfcfc497bb44d22d504345f29db90b1283ee870c426a008da1",
}
# The evaluation's time limits in seconds, at least half again the public preview's
# (native_pipeline.LIMITS: export 900, replay process 6300, rs274 120, safety 5400, stock
# simulation 300).
LIMITS = {
    "export_seconds": 1800,
    "replay_seconds": 9600,
    "interpreter_seconds": 240,
    "safety_seconds": 8100,
    "stock_seconds": 600,
}
UNIT_MARGIN_SECONDS = 300
THREADS = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
PUBLIC_SCRIPTS = (
    "preview_stock.py",
    "preview_stock.FCMacro",
    "native_pipeline.py",
    "native_project.py",
    "native_safety.py",
    "native_stock.py",
    "native_profiles.py",
    "nc_motion.py",
    "nc_replay.py",
    "machine_setup.py",
    "tool_library.py",
)


class EvaluatorFault(RuntimeError):
    """The evaluator could not establish a score; never the delivery's fault."""


def sha256(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(argv, *, timeout, check=True):
    result = subprocess.run(
        argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
        timeout=timeout,
    )
    if check and result.returncode:
        raise EvaluatorFault(f"{argv[0]} exited {result.returncode}: {result.stderr[-2000:]}")
    return result


def check_runtime():
    for path, expected in PINNED.items():
        if not Path(path).is_file():
            raise EvaluatorFault(f"Evaluator input or runtime is missing: {path}")
        if sha256(path) != expected:
            raise EvaluatorFault(f"Evaluator input or runtime differs from its pinned hash: {path}")
    for name in ("bwrap", "xvfb-run", "systemd-run"):
        if shutil.which(name) is None:
            raise EvaluatorFault(f"Required executable is missing: {name}")
    for path in (RUNTIME["freecad"], RUNTIME["collision_python"]):
        if not os.access(path, os.X_OK):
            raise EvaluatorFault(f"Required runtime executable is missing: {path}")


def delivery_problem():
    """The zero a delivered file earns before any replay, or None."""
    if any(part.is_symlink() for part in (PROJECT, *PROJECT.parents)) or not PROJECT.is_file():
        return "Required saved CAM project output/machining.FCStd is missing"
    try:
        with zipfile.ZipFile(PROJECT) as archive:
            if "Document.xml" not in archive.namelist():
                return "output/machining.FCStd is not a FreeCAD project (no Document.xml)"
    except Exception as error:
        # Any failure to open or read the archive means it is not a FreeCAD project, so it scores
        # 0, not a task error: CPython's zipfile raises NotImplementedError (not BadZipFile/OSError)
        # for an archive member whose "version needed to extract" exceeds MAX_EXTRACT_VERSION (63).
        return f"output/machining.FCStd is not a FreeCAD project: {error}"
    return None


def prepare(work):
    """The account, the replay code and original inputs (root-owned, read-only to the account)
    and a copy of the delivered project; the expert stock stays in the root-only stage."""
    if run(["getent", "passwd", ACCOUNT], timeout=30, check=False).returncode:
        run(
            ["useradd", "--system", "--no-create-home", "--home-dir", "/nonexistent",
             "--shell", "/usr/sbin/nologin", ACCOUNT],
            timeout=60,
        )
    work.mkdir(parents=True, mode=0o755)
    (work / "scripts").mkdir()
    for name in PUBLIC_SCRIPTS:
        shutil.copyfile(CAM / name, work / "scripts" / name)
    (work / "input").mkdir()
    shutil.copyfile(ASSETS / "blank.FCStd", work / "input" / "blank.FCStd")
    shutil.copytree(ASSETS / "tool-library", work / "input" / "tool-library")
    (work / "submission").mkdir()
    shutil.copyfile(PROJECT, work / "submission" / "machining.FCStd")
    config = {
        **RUNTIME,
        **LIMITS,
        "source_document": str(work / "input" / "blank.FCStd"),
        "library_root": str(work / "input" / "tool-library"),
    }
    (work / "preview.json").write_text(json.dumps(config, indent=2))
    for path in [work, *work.rglob("*")]:
        os.chown(path, 0, 0)
        path.chmod(0o755 if path.is_dir() else 0o644)
    return config


def account_directory(work, name):
    """A fresh working directory and HOME for one replay step, writable only by the account."""
    directory = work / name
    directory.mkdir(mode=0o700)
    (directory / "home").mkdir(mode=0o700)
    for path in (directory, directory / "home"):
        shutil.chown(path, ACCOUNT, ACCOUNT)
    return directory


def memory_limit_mib():
    """All but 3 GiB of the VM's memory for the replay unit, so the VM keeps working if it
    runs out and the unit's result says so."""
    total = int(re.search(r"MemTotal:\s+(\d+) kB", Path("/proc/meminfo").read_text()).group(1))
    return max(2048, total // 1024 - 3072)


def run_step(work, name, arguments, seconds):
    """One step of preview_stock.py as the replay account; returns (process result, unit record)."""
    directory = account_directory(work, f"run-{name}")
    unit = f"gcode-{name}-{work.name}"
    limit = int(seconds) + UNIT_MARGIN_SECONDS
    command = [
        "systemd-run", f"--unit={unit}", f"--uid={ACCOUNT}", f"--gid={ACCOUNT}",
        "--wait", "--pipe", "--collect",
        "-p", f"RuntimeMaxSec={limit}",
        "-p", f"MemoryMax={memory_limit_mib()}M",
        "-p", "MemorySwapMax=0",
        "-p", "OOMPolicy=continue",
        "-p", "LimitCORE=0",
        "-p", "PrivateTmp=yes",
        "-p", f"WorkingDirectory={directory}",
    ]
    environment = {**THREADS, "HOME": str(directory / "home"), "PYTHONDONTWRITEBYTECODE": "1",
                   "LANG": "C.UTF-8"}
    command += [f"--setenv={key}={value}" for key, value in environment.items()]
    command += [
        RUNTIME["collision_python"], "-s", str(work / "scripts" / "preview_stock.py"),
        "--phase", name, *arguments, str(directory / "out"),
        "--config", str(work / "preview.json"),
    ]
    started = time.monotonic()
    result = run(command, timeout=limit + 300, check=False)
    wall = time.monotonic() - started
    run(["systemctl", "stop", unit], timeout=120, check=False)
    run(["systemctl", "reset-failed", unit], timeout=60, check=False)

    def last(pattern):
        found = re.findall(pattern, result.stderr)
        return found[-1].strip() if found else None

    record = {
        "exit_code": result.returncode,
        "systemd_result": last(r"Finished with result: (\S+)"),
        "cpu_time": last(r"CPU time consumed: ([^\n]+)"),
        "wall_s": round(wall, 1),
        "memory_limit_mib": memory_limit_mib(),
    }
    if record["systemd_result"] not in ("success", "exit-code"):
        # Killed for the time limit, out of memory or by a signal: the step did not finish.
        raise EvaluatorFault(f"Native {name} did not finish: {record} {result.stderr[-2000:]}")
    return directory, result, record


def account_file(base, relative):
    """Open a file the account wrote at a fixed path below base, a root-made directory: every
    component a real directory or file, never a link, the file a regular one the account owns.
    Returns an open binary stream, or None when the file is missing."""
    account = pwd.getpwnam(ACCOUNT).pw_uid
    path = base
    for part in Path(relative).parts:
        path = path / part
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(info.st_mode):
            raise EvaluatorFault(f"Replay output is a link: {path}")
    if not stat.S_ISREG(info.st_mode) or info.st_uid != account or info.st_nlink != 1:
        raise EvaluatorFault(f"Replay output is not a regular file of {ACCOUNT}: {path}")
    stream = os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb")
    if os.fstat(stream.fileno()).st_ino != info.st_ino:
        stream.close()
        raise EvaluatorFault(f"Replay output changed while it was read: {path}")
    return stream


def take(base, relative, destination):
    """Copy account_file(base, relative) into root's destination; False when it is missing."""
    stream = account_file(base, relative)
    if stream is None:
        return False
    with stream, open(destination, "xb") as target:
        shutil.copyfileobj(stream, target, 1024 * 1024)
    return True


def tail(base, relative, fallback):
    """The end of a log the account wrote, for an error message."""
    try:
        stream = account_file(base, relative)
    except EvaluatorFault as error:
        return str(error)
    if stream is None:
        return fallback[-3000:]
    with stream:
        stream.seek(max(0, os.fstat(stream.fileno()).st_size - 3000))
        return stream.read().decode(errors="replace")


def export(work):
    """Step 1: FreeCAD exports the delivered project; root keeps the program and the report."""
    step, result, unit = run_step(
        work, "export", [str(work / "submission" / "machining.FCStd")], LIMITS["export_seconds"]
    )
    kept = work / "exported"
    kept.mkdir(mode=0o755)
    if not take(step, "out/export/export.json", kept / "export.json"):
        log = tail(step, "out/export.log", result.stderr)
        raise EvaluatorFault(f"Native export left no report ({unit}): {log}")
    report = json.loads((kept / "export.json").read_text())
    if report.get("status") == "exported" and result.returncode == 0:
        if not take(step, "out/export/saved-project.ngc", kept / "saved-project.ngc"):
            raise EvaluatorFault("Native export left no program")
        project = report.get("project") or {}
        if project.get("project_sha256") != sha256(work / "submission" / "machining.FCStd"):
            raise EvaluatorFault("Native export reports a different project")
    elif report.get("status") != "invalid_delivery" or result.returncode != 2:
        raise EvaluatorFault(f"Native export unavailable ({unit}): {json.dumps(report)[-3000:]}")
    for path in (kept, *kept.iterdir()):
        os.chown(path, 0, 0)
        path.chmod(0o755 if path.is_dir() else 0o644)
    return kept, report, unit


def replay(work, kept):
    """Step 2: a fresh FreeCAD replays the kept program against the original blank."""
    step, result, unit = run_step(work, "replay", [str(kept)], LIMITS["replay_seconds"])
    graded = work / "graded"
    graded.mkdir(mode=0o700)
    if not take(step, "out/replay/result.json", graded / "result.json"):
        log = tail(step, "out/replay.log", result.stderr)
        raise EvaluatorFault(f"Native replay left no result ({unit}): {log}")
    record = json.loads((graded / "result.json").read_text())
    if record.get("status") == "native_replay_complete":
        if not take(step, "out/replay/replayed-stock.stl", graded / "replayed-stock.stl"):
            raise EvaluatorFault("Native replay left no stock")
        record.setdefault("stock", {})["output"] = str(graded / "replayed-stock.stl")
    return record, result, unit


def compact(replay_record, units):
    safety = replay_record.get("safety", {})
    stock = replay_record.get("stock", {})
    return {
        "status": replay_record.get("status"),
        "error": replay_record.get("error"),
        "operations": [
            {key: row.get(key) for key in ("name", "tool", "commands", "holder_overhang_mm")}
            for row in replay_record.get("project", {}).get("operations", [])
        ],
        "safety": {
            key: safety.get(key)
            for key in ("status", "motion_count", "feed_count", "rapid_count",
                        "confirmed_collision_count", "unavailable_check_count",
                        "retract_column_proofs", "whole_path_checked", "tool_events_checked",
                        "elapsed_seconds", "failure")
        },
        "first_issue": (safety.get("first_issues") or [None])[0],
        "cutting": replay_record.get("cutting"),
        "stock": {key: stock.get(key) for key in ("motion_count", "cut_motion_count",
                                                   "output_facets", "backend_sha256")},
        "timings": replay_record.get("timings"),
        "replay_seconds": replay_record.get("seconds"),
        "units": units,
    }


def verify():
    started = time.monotonic()
    check_runtime()
    problem = delivery_problem()
    if problem:
        return {"reward": 0.0, "evaluation_status": "invalid_delivery", "reason": problem}
    work = Path("/var/lib/gcode-verify") / uuid.uuid4().hex[:12]
    prepare(work)
    kept, exported, export_unit = export(work)
    units = {"export": {**export_unit, "seconds": exported.get("seconds")}}
    if exported["status"] == "invalid_delivery":
        return {"reward": 0.0, "evaluation_status": "invalid_delivery",
                "reason": exported.get("error"), "replay": {"units": units}}
    replay_record, result, units["replay"] = replay(work, kept)
    summary = compact(replay_record, units)
    status = replay_record.get("status")
    if status == "invalid_delivery":
        if result.returncode != 2:
            raise EvaluatorFault(f"Rejected delivery with replay exit {result.returncode}: {summary}")
        reason = replay_record.get("error")
        if reason is None and summary["safety"]["status"] == "collision":
            issue = summary["first_issue"] or {}
            reason = (f"Native safety found a collision: {issue.get('check')} {issue.get('component')}"
                      f" of tool {issue.get('tool')} at motion {issue.get('motion')}")
        return {"reward": 0.0, "evaluation_status": "invalid_delivery", "reason": reason,
                "replay": summary}
    if status != "native_replay_complete" or result.returncode != 0:
        raise EvaluatorFault(f"Native replay unavailable: {json.dumps(summary)[-4000:]}")
    from native_geometry import grade_replay

    region = json.loads((ASSETS / "machining-region.json").read_text())
    comparison = time.monotonic()
    grade = grade_replay(replay_record, ASSETS / "reference_sim.stl", region)
    summary["comparison_seconds"] = round(time.monotonic() - comparison, 1)
    reward = min(1.0, max(0.0, float(grade["score"])))
    return {
        "reward": reward,
        "evaluation_status": "scored",
        "score_unrounded": grade["score"],
        "limiting_regions": [name for name, row in grade["regions"].items() if row["score"] == grade["score"]],
        "source_reference_sha256": grade["source_reference_sha256"],
        "comparison_reference_sha256": grade["reference_sha256"],
        "regions": grade["regions"],
        "tolerances_mm": grade["tolerances_mm"],
        "weights": grade["weights"],
        "candidate_sha256": grade["candidate_sha256"],
        "saved_project_sha256": grade["saved_project_sha256"],
        "executed_program_sha256": grade["executed_program_sha256"],
        "replay": summary,
        "verifier_elapsed_s": round(time.monotonic() - started, 1),
    }


# A JSON round trip turns tuples into lists, which orbit_verify requires.
write(json.loads(json.dumps(verify())))
