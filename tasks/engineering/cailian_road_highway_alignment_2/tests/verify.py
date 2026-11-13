"""Reopen the agent's FreeCAD Road document and score it as v1.1's evaluate() did.

entry.FCMacro, native_adapter.py, road_compat.py and terrain_sampling.py are v1.1's
scripts/ files and v11_score.py its scoring code, byte for byte. As in v1.1's
_evaluate_native_road(), FreeCAD runs the adapter as `user` under xvfb-run on one CPU for at
most 300 s, with a clean environment and one BLAS/OpenMP thread; it writes a receipt, and a
receipt with an error (a missing or invalid submission) scores 0 through the v1.1 rubric.
A failed run or an unusable receipt is an environment failure, which v1.1 raised rather
than scored, so it fails verification here too.

v1.1 started that run with `systemd-run` (a container has no systemd); runuser, taskset
and timeout set the same account, CPU and time limit, but not its 3 GiB memory cap. The
adapter comes from these tests rather than the agent's writable software/ copy, the Road
runtime from /opt/cailian-road rather than the agent's software/runtime link, and the
AppImage extracts itself into a fresh directory rather than reusing the agent's extraction.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from ale_verify import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v11_score import _score_native_road  # noqa: E402

TASK = Path("/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base")
WORK = TASK / ".evaluation"
ADAPTER = WORK / "adapter"
EXTRACT = WORK / "tmp"
RUNTIME = "/opt/cailian-road"
SCRIPTS = ("entry.FCMacro", "native_adapter.py", "road_compat.py", "terrain_sampling.py")
CLEAN_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


class NativeRoadEnvironmentError(RuntimeError):
    pass


def prepare() -> None:
    if WORK.is_symlink() or WORK.is_file():
        WORK.unlink()
    elif WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir()
    shutil.chown(WORK, "user", "user")
    ADAPTER.mkdir()
    for name in SCRIPTS:
        shutil.copyfile(name, ADAPTER / name)
    EXTRACT.mkdir()
    shutil.chown(EXTRACT, "user", "user")


def run_adapter(request_path: Path) -> None:
    allowed = os.sched_getaffinity(0)
    cpu = 3 if 3 in allowed else max(allowed)
    command = [
        "runuser", "-u", "user", "--",
        "env", "-i", f"PATH={CLEAN_PATH}", "HOME=/home/user", "USER=user", "LOGNAME=user",
        "SHELL=/bin/bash", "APPIMAGE_EXTRACT_AND_RUN=1", f"TMPDIR={EXTRACT}",
        "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
        "QTWEBENGINE_DISABLE_SANDBOX=1", f"CAILIAN_NATIVE_REQUEST={request_path}",
        "timeout", "300", "taskset", "-c", str(cpu),
        "xvfb-run", "-a", "-e", str(WORK / "xvfb.log"),
        f"{RUNTIME}/FreeCAD.AppImage",
        "--user-cfg", str(WORK / "FreeCAD-user.cfg"),
        "--system-cfg", str(WORK / "FreeCAD-system.cfg"),
        str(ADAPTER / "entry.FCMacro"),
    ]  # fmt: skip
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, errors="replace", timeout=320
        )
    except subprocess.TimeoutExpired as error:
        raise NativeRoadEnvironmentError("Native Road command timed out") from error
    finally:
        shutil.rmtree(EXTRACT, ignore_errors=True)
    if result.returncode != 0:
        raise NativeRoadEnvironmentError(
            f"Native Road command failed: exit {result.returncode}\n{result.stderr[-4000:]}"
        )


def verify() -> dict:
    prepare()
    request_path = WORK / "evaluation-request.json"
    receipt_path = WORK / "native-verification.json"
    request = {
        "mode": "verify",
        "adapter_dir": str(ADAPTER),
        "runtime": RUNTIME,
        "terrain": str(TASK / "input/declared-survey-terrain.obj"),
        "alignment": str(TASK / "output/alignment.FCStd"),
        "tsv": str(TASK / "output/alignment_metrics.tsv"),
        "receipt": str(receipt_path),
    }
    request_path.write_text(json.dumps(request))
    run_adapter(request_path)
    try:
        verification = json.loads(receipt_path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise NativeRoadEnvironmentError("Native Road verifier did not write valid JSON") from error
    verified = isinstance(verification, dict) and (
        verification.get("native_road_verified") is True
        or isinstance(verification.get("error"), str)
    )
    if not verified:
        raise NativeRoadEnvironmentError("Native Road verifier receipt is incomplete")
    score = _score_native_road(verification)
    return {"reward": score["final_score"] / 100.0, "score": score, "receipt": verification}


write(verify())
