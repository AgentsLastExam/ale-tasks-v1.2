"""Run the original v1.1 GLM integrity, rerun and temperature checks."""

from pathlib import Path
import tempfile

from archive_tools import VERIFY_SHA256, expected_files, extract_archive

from ale_verify import CheckResult, Verification

ROOT = Path("/home/user/glm_lake_calibration/base")


def parse_json_stdout(raw: str):
    """Match the original evaluator's tolerance for output preceding JSON."""
    import json

    text = (raw or "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        for line in reversed(text.splitlines()):
            try:
                return json.loads(line.strip())
            except json.JSONDecodeError:
                continue
    raise ValueError("verifier returned no parseable JSON")


def main() -> None:
    # The original verifier uses the task's staged Python 3.10 packages.  The
    # separate ALE verifier stages that untouched package tree as private assets.
    import subprocess

    command = [
        "/usr/bin/python3.10", "verify_outputs.py", "--mode", "output",
        "--input-dir", str(ROOT / "input"),
        "--software-dir", str(ROOT / "software"),
        "--reference-dir", "assets", "--output-dir", str(ROOT / "output"),
    ]
    with tempfile.TemporaryDirectory(prefix="glm-verify-runtime-") as directory:
        runtime = Path(directory) / "runtime"
        extract_archive(Path("assets/runtime.tar"), runtime,
                        expected_files(Path("release-file-sha256.json"), "verify"),
                        frozenset(), VERIFY_SHA256)
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp",
               "PYTHONPATH": str(runtime / "python_pkgs"),
               "LD_LIBRARY_PATH": str(runtime / "lib")}
        process = subprocess.run(command, capture_output=True, text=True, timeout=1750, env=env)
    try:
        result = parse_json_stdout(process.stdout)
    except ValueError:
        result = {"score": 0.0, "error": "verifier returned no parseable JSON"}
    score = float(result.get("score", 0.0))
    if process.returncode:
        result = {"score": 0.0, "error": "verifier exited nonzero",
                  "stderr": process.stderr[:1000]}
        score = 0.0
    # The original scorer may report a non-finite RMSE when observations or
    # simulated temperatures contain infinity. ALE's diagnostic JSON must be
    # finite; preserve the score even when the full diagnostic cannot be saved.
    try:
        check = CheckResult(score, raw_value=result)
    except ValueError:
        check = CheckResult(score, diagnostic="Original diagnostic was not valid bounded JSON")
    verification = Verification()
    verification.check("v1_1_score", check)
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
