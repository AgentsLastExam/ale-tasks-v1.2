"""Publish a reward only after the private RDKit evaluator returns a valid decision."""

import json
import re
import subprocess
from pathlib import Path

from orbit_verify import write

HERE = Path(__file__).resolve().parent
OUTPUT_FILE = Path(r"E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy\output\submission.smi")
REFERENCE_FILE = HERE / "assets" / "reference.smi"
EVALUATOR = HERE / "assets" / "evaluator_venv"
EVALUATOR_PYTHON = EVALUATOR / "Scripts" / "python.exe"
BASE_PYTHON = Path(r"C:\Python312")


def point_evaluator_at_base_python() -> None:
    if not (BASE_PYTHON / "python.exe").is_file():
        raise RuntimeError(f"no base Python for the evaluator environment at {BASE_PYTHON}")
    config = EVALUATOR / "pyvenv.cfg"
    text = config.read_text(encoding="utf-8")
    home = f"home = {BASE_PYTHON}"
    config.write_text(re.sub(r"(?m)^home\s*=.*$", lambda _: home, text), encoding="utf-8")


def verify() -> dict:
    if not EVALUATOR_PYTHON.is_file():
        raise RuntimeError(f"evaluator-controlled python missing at {EVALUATOR_PYTHON}")
    if not REFERENCE_FILE.is_file():
        raise RuntimeError(f"reference file missing at {REFERENCE_FILE}")
    point_evaluator_at_base_python()

    result = subprocess.run(
        [
            str(EVALUATOR_PYTHON),
            str(HERE / "verify_smiles.py"),
            "--agent",
            str(OUTPUT_FILE),
            "--ref",
            str(REFERENCE_FILE),
        ],
        capture_output=True,
        timeout=300,
    )
    if result.returncode != 0:
        detail = result.stderr[-2000:].decode("utf-8", errors="replace")
        raise RuntimeError(f"SMILES evaluator exited with {result.returncode}: {detail}")
    payload = json.loads(result.stdout)
    if not (
        isinstance(payload, dict)
        and type(payload.get("score")) in (int, float)
        and isinstance(payload.get("passed"), bool)
        and payload["score"] == int(payload["passed"])
        and type(payload.get("similarity")) in (int, float)
        and 0 <= payload["similarity"] <= 1
        and isinstance(payload.get("reason"), str)
        and payload["reason"].strip()
        and (payload["reason"] == "ok") == payload["passed"]
        and payload.get("editor") in ("not_checked", "missing_ket", "invalid_ket", "different_molecule", "matched")
        and (payload["editor"] != "not_checked") == payload["passed"]
    ):
        raise ValueError("Invalid decision from SMILES evaluator")
    reward = 0.5 * payload["score"] + 0.5 * (payload["editor"] == "matched")
    return {"reward": reward, "verifier": payload}


if __name__ == "__main__":
    write(verify())
