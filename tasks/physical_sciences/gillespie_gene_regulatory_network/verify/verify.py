"""Run the unchanged v1.1 scorer on the episode output."""

import contextlib
import io
import json
import math
import sys
from pathlib import Path

import score_outputs

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/gillespie_gene_regulatory_network/base/output")
REFERENCE = Path("assets")
REQUIRED = ("tier1_results.json", "tier2_results.json", "tier3_results.json", "gillespie_solver.py")
REFERENCES = ("tier1_results.json", "tier2_results.json")


def evaluate() -> tuple[float, dict]:
    if not all((REFERENCE / name).is_file() for name in REFERENCES):
        # The v1.1 entrypoint returns zero when hidden references are missing.
        return 0.0, {}
    if not all((OUTPUT / name).is_file() for name in REQUIRED):
        return 0.0, {}
    previous = sys.argv
    stdout = io.StringIO()
    try:
        sys.argv = [
            "score_outputs.py", "--output-dir", str(OUTPUT), "--reference-dir", str(REFERENCE)
        ]
        with contextlib.redirect_stdout(stdout):
            exit_code = score_outputs.main()
        if exit_code:
            return 0.0, {}
        payload = json.loads(stdout.getvalue())
        score = float(payload["score"])
        return (max(0.0, min(1.0, score)), payload) if math.isfinite(score) else (0.0, {})
    except Exception:
        return 0.0, {}
    finally:
        sys.argv = previous


def main() -> None:
    score, payload = evaluate()
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score))
    for name, value in payload.get("components", {}).items():
        verification.stat(name, float(value))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
