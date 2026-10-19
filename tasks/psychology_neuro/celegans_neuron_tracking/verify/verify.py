"""Apply the original HDF5 contract check and trajectory scoring script."""
import json
import subprocess
import sys
from pathlib import Path

from ale_verify import CheckResult, Verification

ROOT = Path('/home/user/celegans_neuron_tracking/137')
OUTPUT = ROOT / 'output/137.h5'
INPUT = ROOT / 'input/137.h5'
RUNTIME_PROJECT = ROOT / 'input/runtime_env/pyproject.toml'
RUNTIME_LOCK = ROOT / 'input/runtime_env/uv.lock'
GT = Path('assets/137_gt.h5')
SCORER = Path('assets/evaluate.py')


def _extract_json_payload(stdout: str) -> dict:
    text = stdout.strip()
    start = text.find('{')
    end = text.rfind('}')
    if start == -1 or end == -1 or end < start:
        raise ValueError(f'stdout does not contain a JSON object: {stdout!r}')
    return json.loads(text[start:end + 1])


def main():
    score = 0.0
    details = {'error': 'missing output'}
    if all(path.exists() for path in (OUTPUT, INPUT, RUNTIME_PROJECT, RUNTIME_LOCK, GT, SCORER)):
        contract = subprocess.run(
            [sys.executable, 'contract_check.py', str(OUTPUT), str(INPUT)],
            capture_output=True, text=True, check=False,
        )
        try:
            contract_ok = bool(_extract_json_payload(contract.stdout).get('ok', False))
        except Exception:
            contract_ok = False
        if contract.returncode or not contract_ok:
            details = {'error': 'contract check failed', 'stdout': contract.stdout, 'stderr': contract.stderr}
        else:
            evaluated = subprocess.run(
                [sys.executable, str(SCORER), '--pred', str(OUTPUT), '--gt', str(GT)],
                capture_output=True, text=True, check=False,
            )
            if evaluated.returncode:
                details = {'error': 'scoring failed', 'stdout': evaluated.stdout, 'stderr': evaluated.stderr}
            else:
                try:
                    details = _extract_json_payload(evaluated.stdout)
                    score = float(details['final'])
                except Exception:
                    details = {'error': 'invalid scoring output', 'stdout': evaluated.stdout}
    verification = Verification()
    verification.check('v1_1_score', CheckResult(score, raw_value=details))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
