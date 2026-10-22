"""Run the original FreeCAD/Road verifier against the live VM output."""

import json
import shutil
import subprocess
from pathlib import Path
from ale_verify import write
from score import _score_native_road

ROOT = Path("/home/user/cailian_road_highway_alignment_2/base")
WORK = ROOT / ".evaluation"
SOURCE_ADAPTER = Path(__file__).resolve().parent
ADAPTER = WORK / "trusted-adapter"


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    subprocess.run(["chown", "user:user", str(WORK)], check=True)
    ADAPTER.mkdir(exist_ok=True)
    for name in ("entry.FCMacro", "native_adapter.py", "road_compat.py", "terrain_sampling.py"):
        shutil.copyfile(SOURCE_ADAPTER / name, ADAPTER / name)
    subprocess.run(["chown", "-R", "user:user", str(ADAPTER)], check=True)
    request_path = WORK / "evaluation-request.json"
    receipt_path = WORK / "native-verification.json"
    receipt_path.unlink(missing_ok=True)
    request = {
        "mode": "verify",
        "adapter_dir": str(ADAPTER),
        "runtime": "/opt/cailian-road",
        "terrain": str(ROOT / "input/declared-survey-terrain.obj"),
        "alignment": str(ROOT / "output/alignment.FCStd"),
        "tsv": str(ROOT / "output/alignment_metrics.tsv"),
        "receipt": str(receipt_path),
    }
    request_path.write_text(json.dumps(request))
    subprocess.run(
        [
            "systemd-run",
            "--quiet",
            "--wait",
            "--pipe",
            "--collect",
            "--uid=user",
            "-p",
            "CPUQuota=100%",
            "-p",
            "AllowedCPUs=3",
            "-p",
            "MemoryMax=3G",
            "-p",
            "MemorySwapMax=0",
            "-p",
            "RuntimeMaxSec=300",
            "env",
            "OMP_NUM_THREADS=1",
            "OPENBLAS_NUM_THREADS=1",
            "QTWEBENGINE_DISABLE_SANDBOX=1",
            f"CAILIAN_NATIVE_REQUEST={request_path}",
            "xvfb-run",
            "-a",
            "-e",
            str(WORK / "xvfb.log"),
            "/opt/cailian-road/FreeCAD.AppImage",
            "--user-cfg",
            str(WORK / "FreeCAD-user.cfg"),
            "--system-cfg",
            str(WORK / "FreeCAD-system.cfg"),
            str(ADAPTER / "entry.FCMacro"),
        ],
        check=True,
        timeout=320,
    )
    try:
        receipt = json.loads(receipt_path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError("Native Road verifier did not write valid JSON") from error
    if not isinstance(receipt, dict) or not (
        receipt.get("native_road_verified") is True or isinstance(receipt.get("error"), str)
    ):
        raise RuntimeError("Native Road verifier receipt is incomplete")
    score = _score_native_road(receipt)
    verification = {}
    verification["v1_1_score"] = {"score": score["final_score"] / 100.0, "raw_value": score}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
