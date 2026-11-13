"""Score the exported SMILES as v1.1's evaluate() did.

verify_smiles.py is v1.1's scripts/ file, byte for byte. As in v1.1 it runs, after the agent
has finished, in the evaluator environment from the v1.1 reference archive (Python 3.12 with
RDKit 2025.9.6), here assets/evaluator_venv, and its JSON gives the score. A missing
evaluator is a Task error; a missing reference or output, a run that fails before printing
JSON, or output that is not JSON scores 0. The environment's pyvenv.cfg names the Python it
was made from on the v1.1 image; v1.1 pointed it at C:\\Python312 when that path did not
exist, and so does this, always, since that is the Python this image has.
"""

import json
import re
import subprocess
from pathlib import Path

from ale_verify import write

HERE = Path(__file__).resolve().parent
OUTPUT_FILE = Path(r"E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy\output\submission.smi")
REFERENCE_FILE = HERE / "assets" / "reference.smi"
EVALUATOR = HERE / "assets" / "evaluator_venv"
EVALUATOR_PYTHON = EVALUATOR / "Scripts" / "python.exe"
BASE_PYTHON = Path(r"C:\Python312")
SIMILARITY_THRESHOLD = 0.95


def point_evaluator_at_base_python() -> None:
    if not (BASE_PYTHON / "python.exe").is_file():
        raise RuntimeError(f"no base Python for the evaluator environment at {BASE_PYTHON}")
    config = EVALUATOR / "pyvenv.cfg"
    text = config.read_text(encoding="utf-8")
    home = f"home = {BASE_PYTHON}"
    config.write_text(re.sub(r"(?m)^home\s*=.*$", lambda _: home, text), encoding="utf-8")


def verify() -> dict:
    if not EVALUATOR_PYTHON.exists():
        raise RuntimeError(f"evaluator-controlled python missing at {EVALUATOR_PYTHON}")
    if not REFERENCE_FILE.exists():
        return {"reward": 0.0, "reason": f"reference file missing at {REFERENCE_FILE}"}
    point_evaluator_at_base_python()
    if not OUTPUT_FILE.exists():
        return {"reward": 0.0, "reason": f"agent output not found at {OUTPUT_FILE}"}

    result = subprocess.run(
        [
            str(EVALUATOR_PYTHON),
            str(HERE / "verify_smiles.py"),
            "--agent",
            str(OUTPUT_FILE),
            "--ref",
            str(REFERENCE_FILE),
            "--threshold",
            str(SIMILARITY_THRESHOLD),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    if result.returncode != 0 and not result.stdout.strip():
        return {
            "reward": 0.0,
            "reason": "verification failed before JSON output",
            "stderr": result.stderr[-2000:],
        }
    try:
        payload = json.loads(result.stdout)
    except Exception:
        return {
            "reward": 0.0,
            "reason": "could not parse verifier output",
            "stdout": result.stdout[-2000:],
            "stderr": result.stderr[-2000:],
        }
    return {"reward": float(payload.get("score", 0.0)), "verifier": payload}


write(verify())
