"""Apply the original chemistry verifier using its staged Windows packages."""

import json
import subprocess
import sys
from pathlib import Path
from ale_verify import write

OUTPUT = Path("C:\\Users\\User\\lenacapavir_sar_table2_extraction\\table2\\output\\submission.csv")
REFERENCE = Path("assets/reference.csv")


def evaluate():
    if not OUTPUT.exists():
        result = {'score': 0.0, 'reason': 'missing output'}
    elif not REFERENCE.exists():
        result = {'score': 0.0, 'reason': 'missing reference'}
    else:
        process = subprocess.run(
            [sys.executable, 'verify_submission.py', '--agent', str(OUTPUT), '--ref', str(REFERENCE)],
            capture_output=True, text=True, timeout=300, check=False,
        )
        if process.returncode and not process.stdout.strip():
            return {'score': 0.0, 'reason': 'verifier produced no output'}
        try:
            result = json.loads(process.stdout)
        except Exception:
            return {'score': 0.0, 'reason': 'invalid verifier output'}
        result['score'] = float(result.get('score', 0.0))
    return result


def main():
    result = evaluate()
    verification = {}
    verification["v1_1_score"] = {"score": float(result["score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
