#!/usr/bin/env python3
"""Run the unchanged GLM scorer against freshly reconstructed task assets.

This runs the original native model in a temporary directory for the untouched
and reference namelists, plus an optional recovered historical namelist. It is
not an ALE, Docker or VM integration test. Select a scratch filesystem with
enough space for the generated NetCDF files and use Python 3.10 with the
reconstructed packages.
"""

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True, help="reconstructed task directory")
    parser.add_argument("--python", type=Path, required=True, help="Python 3.10 executable")
    parser.add_argument("--scratch-dir", type=Path, help="parent directory for disposable runs")
    parser.add_argument("--historical-namelist", type=Path, help="recovered historical agent configuration")
    args = parser.parse_args()

    assets = args.asset_root.resolve(strict=True)
    python = args.python.resolve(strict=True)
    repo = Path(__file__).resolve().parents[3]
    scorer = repo / "tasks/physical_sciences/glm_lake_calibration/verify/verify_outputs.py"
    image = repo / "tasks/physical_sciences/glm_lake_calibration/image"
    with tempfile.TemporaryDirectory(prefix="glm-rebuilt-score-", dir=args.scratch_dir) as temporary:
        root = Path(temporary)
        source = assets / "image/assets"
        if (source / "release.tar").exists():
            spec = importlib.util.spec_from_file_location("glm_archive_tools", image / "archive_tools.py")
            archive_tools = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(archive_tools)
            archive_tools.extract_archive(
                source / "release.tar", root / "release",
                archive_tools.expected_files(image / "release-file-sha256.json", "image"),
                archive_tools.EXECUTABLES, archive_tools.IMAGE_SHA256,
            )
            release = root / "release"
        else:
            release = source
        shutil.copytree(release / "input", root / "input")
        (root / "software").mkdir()
        for name in ("glm", "run_glm_from_input.sh", "python_glm_env.sh"):
            shutil.copy2(release / "software" / name, root / "software" / name)
        for name in ("bin", "lib"):
            shutil.copytree(release / "software" / name, root / "software" / name)
        (root / "output").mkdir()
        env = {
            "PATH": os.defpath,
            "HOME": str(root),
            "TMPDIR": str(root),
            "LANG": "C.UTF-8",
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(release / "software/python_pkgs"),
            "LD_LIBRARY_PATH": str(source),
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
        }
        version = subprocess.check_output(
            [str(python), "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"],
            env=env, text=True,
        ).strip()
        if version != "3.10":
            raise ValueError(f"Expected Python 3.10, got {version}")
        command = [
            str(python), str(scorer), "--mode", "output",
            "--input-dir", str(root / "input"),
            "--software-dir", str(root / "software"),
            "--reference-dir", str(assets / "verify/assets"),
            "--output-dir", str(root / "output"),
        ]
        cases = [("untouched", None, 0.0), ("oracle", assets / "oracle/assets/reference_glm3.nml", 1.0)]
        if args.historical_namelist:
            cases.append(("historical", args.historical_namelist.resolve(strict=True), 1.0))
        for case, namelist, expected in cases:
            if namelist is not None:
                shutil.copy2(namelist, root / "input/glm3.nml")
            start = time.monotonic()
            result = subprocess.run(command, env=env, text=True, capture_output=True, timeout=1350)
            if result.returncode:
                raise RuntimeError(f"{case} scorer failed ({result.returncode}): {result.stderr[-2000:]}")
            payload = json.loads(result.stdout)
            score = payload["score"]
            print(json.dumps({
                "case": case,
                "seconds": round(time.monotonic() - start, 2),
                "score": score,
                "rmse": payload["details"]["rmse"],
                "failed_checks": [item["check"] for item in payload["checks"] if not item["passed"]],
            }, sort_keys=True), flush=True)
            if score != expected:
                raise ValueError(f"{case} scored {score}, expected {expected}")


if __name__ == "__main__":
    main()
