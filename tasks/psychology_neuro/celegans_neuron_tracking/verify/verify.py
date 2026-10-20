"""Apply the original HDF5 contract check and trajectory scoring script."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

from ale_verify import CheckResult, Verification

ROOT = Path('/home/user/celegans_neuron_tracking/137')
OUTPUT = ROOT / 'output/137.h5'
INPUT = ROOT / 'input/137.h5'
RUNTIME_PROJECT = ROOT / 'input/runtime_env/pyproject.toml'
RUNTIME_LOCK = ROOT / 'input/runtime_env/uv.lock'
GT = Path('assets/137_gt.h5')
SCORER = Path('assets/evaluate.py')
CONTRACT = Path(__file__).with_name('contract_check.py')


def _run_in_runtime(args, scratch):
    env = os.environ.copy()
    env.update(UV_CACHE_DIR=str(scratch / '.uv-cache'), UV_PROJECT_ENVIRONMENT=str(scratch / '.venv'))
    try:
        return subprocess.run(
            ['uv', 'run', '--frozen', '--project', str(RUNTIME_PROJECT.parent), '--', 'python', *map(str, args)],
            capture_output=True, text=True, check=False, env=env, timeout=1800,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess([], 1, stdout='', stderr=str(exc))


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
        with tempfile.TemporaryDirectory(prefix='celegans-eval-') as directory:
            scratch = Path(directory)
            contract = _run_in_runtime([CONTRACT, OUTPUT, INPUT], scratch)
            try:
                contract_ok = bool(_extract_json_payload(contract.stdout).get('ok', False))
            except Exception:
                contract_ok = False
            if contract.returncode or not contract_ok:
                details = {'error': 'contract check failed', 'stdout': contract.stdout, 'stderr': contract.stderr}
            else:
                evaluated = _run_in_runtime([SCORER, '--pred', OUTPUT, '--gt', GT], scratch)
                if evaluated.returncode:
                    details = {'error': 'scoring failed', 'stdout': evaluated.stdout, 'stderr': evaluated.stderr}
                else:
                    try:
                        details = _extract_json_payload(evaluated.stdout)
                        score = float(details['final'])
                    except Exception:
                        details = {'error': 'invalid scoring output', 'stdout': evaluated.stdout}
    # No overlapping predictions produce an infinite mean distance in the
    # original scorer, while ALE only accepts finite diagnostic JSON. Long
    # runtime errors can also exceed the diagnostic byte limit.
    try:
        check = CheckResult(score, raw_value=details)
    except ValueError:
        check = CheckResult(score, diagnostic='Original diagnostic was not valid bounded JSON')
    verification = Verification()
    verification.check('v1_1_score', check)
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
