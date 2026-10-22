"""Run the released FreeCAD, LinuxCNC and stock replay scorer."""

import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path
from ale_verify import write

ROOT = Path("/home/user/gcode/125162_319")
SCRIPTS = Path(__file__).resolve().parent / "scripts"
REFERENCE = Path("assets/reference_sim.stl").resolve()


def main():
    if not REFERENCE.is_file():
        raise RuntimeError("The native stock reference is missing")
    work_root = ROOT / ".evaluation"
    work_root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["chown", "user:user", str(work_root)], check=True)
    with tempfile.TemporaryDirectory(prefix="native-cam-", dir=work_root) as tmp:
        work = Path(tmp)
        shutil.copytree(SCRIPTS, work / "scripts")
        preview = json.loads((ROOT / "software/preview.json").read_text())
        runtime = {
            name: preview[name]
            for name in ("freecad", "interpreter_runtime", "collision_python", "stock_binary")
        }
        runtime["source_document"] = str(ROOT / "input/blank.FCStd")
        runtime["library_root"] = str(ROOT / "input/tool-library")
        request = {
            "project": str(ROOT / "output/machining.FCStd"),
            "reference": str(REFERENCE),
            "region": str(ROOT / "input/geometry/machining-region.json"),
            "runtime": runtime,
        }
        reference = work / "reference_sim.stl"
        shutil.copyfile(REFERENCE, reference)
        request["reference"] = str(reference)
        (work / "request.json").write_text(json.dumps(request))
        subprocess.run(["chown", "-R", "user:user", str(work)], check=True)
        result = subprocess.run(
            [
                "runuser",
                "-u",
                "user",
                "--",
                "env",
                "OPENBLAS_NUM_THREADS=1",
                "OMP_NUM_THREADS=1",
                request["runtime"]["collision_python"],
                str(work / "scripts/score_native.py"),
                str(work / "request.json"),
            ],
            capture_output=True,
            text=True,
            timeout=6900,
        )
        receipt = work / "terminal.json"
        if not receipt.is_file():
            raise RuntimeError(f"Native CAM evaluator produced no receipt: {result.stderr[-2000:]}")
        outcome = json.loads(receipt.read_text())
        if outcome.get("status") != "completed":
            raise RuntimeError(
                f"Native CAM evaluator unavailable: {outcome.get('error', 'unknown error')}"
            )
        score = float(outcome["score"])
        if not math.isfinite(score) or not 0 <= score <= 1:
            raise RuntimeError("Native CAM evaluator returned an invalid score")
    verification = {}
    try:
        json.dumps(outcome, allow_nan=False)
        result = {"score": score, "raw_value": outcome}
    except ValueError:
        result = {
            "score": score,
            "diagnostic": "Scorer diagnostics omitted from the verification record",
        }
    verification["v1_1_score"] = result
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
