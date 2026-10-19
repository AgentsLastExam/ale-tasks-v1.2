"""Rerun the submitted predictor and apply the original v1.1 IHDP scorer."""

import os
import shutil
import subprocess
from pathlib import Path

from score_outputs import HARD_FAIL_SCORE, PASS_THRESHOLD, score_output_bundle

from ale_verify import CheckResult, Verification

ROOT = Path("/home/user/causal_ihdp_ite_estimation_6a_v1/base")
OUTPUT = ROOT / "output"
ASSETS = Path("assets").resolve()


def evaluate() -> float:
    if not (OUTPUT / "predict.sh").is_file():
        return 0.0

    # The separate verifier starts with the submitted output snapshot. Restore the
    # visible runtime and hidden test, but not the gold outcomes, to the original
    # task layout so the agent's script has the same two relative arguments.
    for name in ("input", "software"):
        shutil.copytree(ASSETS / name, ROOT / name, dirs_exist_ok=True)
    hidden = ROOT / "reference" / "hidden_test"
    shutil.copytree(ASSETS / "reference" / "hidden_test", hidden, dirs_exist_ok=True)
    for directory, subdirs, files in os.walk(hidden):
        Path(directory).chmod(0o755)
        for name in subdirs:
            (Path(directory) / name).chmod(0o755)
        for name in files:
            (Path(directory) / name).chmod(0o644)
    try:
        (OUTPUT / "artifacts").mkdir(parents=True, exist_ok=True)
        for name in (
            "output.csv",
            "artifacts/model_selection.csv",
            "artifacts/overlap_diagnostics.csv",
            "artifacts/subgroup_ite.csv",
            "artifacts/run_notes.txt",
        ):
            (OUTPUT / name).unlink(missing_ok=True)
    except OSError:
        # The original shell preparation gives zero when mkdir or rm fails.
        return 0.0

    uid = int(subprocess.check_output(["id", "-u", "user"], text=True).strip())
    gid = int(subprocess.check_output(["id", "-g", "user"], text=True).strip())
    for directory, subdirs, files in os.walk(OUTPUT):
        os.chown(directory, uid, gid)
        for name in subdirs + files:
            os.chown(Path(directory) / name, uid, gid, follow_symlinks=False)

    try:
        # A separate verifier runs framework code as root, but a submitted
        # predictor must run as the unprivileged agent and cannot read gold.
        if os.geteuid() != 0:
            raise RuntimeError("verification must run as root to drop predictor privileges")
        subprocess.run(
            ["/bin/bash", "output/predict.sh", "reference/hidden_test", "output/output.csv"],
            cwd=ROOT,
            user=uid,
            group=gid,
            extra_groups=[],
            env={"HOME": "/home/user", "PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=3400,
        )

        def read(path: Path) -> str | None:
            if path.is_file() or path.is_dir():
                return path.read_bytes().decode("utf-8")
            return None

        candidate = read(OUTPUT / "output.csv")
        if candidate is None:
            return 0.0
        result = score_output_bundle(
            candidate_output_csv=candidate,
            reference_gold_csv=(ASSETS / "reference/gold_output.csv").read_bytes().decode("utf-8"),
            model_selection_csv=read(OUTPUT / "artifacts/model_selection.csv"),
            overlap_csv=read(OUTPUT / "artifacts/overlap_diagnostics.csv"),
            subgroup_csv=read(OUTPUT / "artifacts/subgroup_ite.csv"),
            run_notes_txt=read(OUTPUT / "artifacts/run_notes.txt"),
        )
        raw = float(result.score)
        return 0.0 if raw >= HARD_FAIL_SCORE else max(0.0, min(1.0, 1.0 - raw / PASS_THRESHOLD))
    except Exception:
        return 0.0


def main() -> None:
    verification = Verification()
    verification.check("v1_1_score", CheckResult(evaluate()))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
