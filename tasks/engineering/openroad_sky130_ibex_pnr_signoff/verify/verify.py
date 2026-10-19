"""Run the original OpenROAD clean-rebuild and reseed evaluator."""
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from ale_verify import CheckResult, Verification

OUTPUT = Path('/home/user/openroad_sky130_ibex_pnr_signoff/base/output')
REFERENCE = Path('assets/reference')
SCORER = Path('verify_submission.py').resolve()


def evaluate():
    required = ('frozen_hashes.json', 'reference_metrics.json', 'starter_project.zip')
    reference_paths = (REFERENCE, *(REFERENCE / name for name in required))
    if any(not (path.is_file() or path.is_dir()) for path in reference_paths):
        raise RuntimeError('The OpenROAD evaluator reference is incomplete')
    # The v1.1 entrypoint checks its references first, then awards zero for a
    # missing submission without attempting to unpack or read those references.
    if not (OUTPUT.is_file() or OUTPUT.is_dir()):
        return {'normalized_score': 0.0}
    with tempfile.TemporaryDirectory(prefix='ale-openroad-', dir='/dev/shm') as directory:
        work = Path(directory)
        shutil.copytree(REFERENCE, work / 'reference')
        scorer = work / 'verify_submission.py'
        shutil.copyfile(SCORER, scorer)
        for path in work.rglob('*'):
            if path.is_file():
                path.chmod(path.stat().st_mode | 0o400)
        subprocess.run(['chown', '-R', 'user:user', str(work)], check=True)
        process = subprocess.run(
            ['runuser', '-u', 'user', '--', 'python3', str(scorer), '--submission-dir', str(OUTPUT),
             '--reference-dir', str(work / 'reference'), '--work-dir', str(work)],
            capture_output=True, text=True, timeout=7200, check=False,
        )
        if process.returncode not in (0, 1):
            raise RuntimeError(f'OpenROAD verifier failed: {process.stderr[-2000:]}')
        try:
            payload = json.loads(process.stdout.strip().splitlines()[-1])
            score = float(payload['normalized_score'])
        except (ValueError, IndexError, KeyError, TypeError) as error:
            raise RuntimeError('OpenROAD verifier returned no valid score') from error
        if not math.isfinite(score) or not 0 <= score <= 1:
            raise RuntimeError('OpenROAD verifier returned an invalid score')
    return payload


def main():
    payload = evaluate()
    score = float(payload['normalized_score'])
    verification = Verification()
    verification.check('v1_1_score', CheckResult(score, raw_value=payload))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
