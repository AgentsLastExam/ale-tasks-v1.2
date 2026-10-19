"""Run the original v1.1 GLM integrity, rerun and temperature checks."""

from pathlib import Path

from ale_verify import CheckResult, Verification

ROOT = Path("/home/user/glm_lake_calibration/base")


def main() -> None:
    # The original verifier uses the task's staged Python 3.10 packages.  The
    # separate ALE verifier stages that untouched package tree as private assets.
    import json
    import subprocess

    command = [
        "/usr/bin/python3.10", "verify_outputs.py", "--mode", "output",
        "--input-dir", str(ROOT / "input"),
        "--software-dir", str(ROOT / "software"),
        "--reference-dir", "assets", "--output-dir", str(ROOT / "output"),
    ]
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp",
           "PYTHONPATH": str(Path("assets/python_pkgs").resolve()),
           "LD_LIBRARY_PATH": str(Path("assets/lib").resolve())}
    process = subprocess.run(command, capture_output=True, text=True, timeout=1750, env=env)
    if process.returncode:
        raise RuntimeError("original GLM evaluator failed: " + process.stderr[-1000:])
    result = json.loads(process.stdout)
    verification = Verification()
    verification.check("v1_1_score", CheckResult(float(result["score"]), raw_value=result))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
