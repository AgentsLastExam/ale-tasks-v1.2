"""Run the original v1.1 RDKit verifier with its staged evaluator packages."""

import json
import subprocess
import sys
from pathlib import Path
from ale_verify import write

OUTPUT = Path("C:\\Users\\User\\ketcher_smiles_reproduction\\7yy\\output\\submission.smi")
REFERENCE = Path("assets/reference.smi")


def evaluate():
    if not REFERENCE.exists():
        result = {'score': 0.0, 'reason': 'missing reference'}
    elif not OUTPUT.exists():
        result = {'score': 0.0, 'reason': 'missing output'}
    else:
        process = subprocess.run(
            [sys.executable, 'verify_smiles.py', '--agent', str(OUTPUT),
             '--ref', str(REFERENCE), '--threshold', '0.95'],
            capture_output=True, text=True, timeout=300, check=False,
        )
        try:
            result = json.loads(process.stdout)
        except (ValueError, TypeError):
            result = {'score': 0.0, 'reason': 'verifier did not return JSON'}
    return result


def main():
    result = evaluate()
    verification = {}
    verification["v1_1_score"] = {"score": float(result.get("score", 0.0)), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
