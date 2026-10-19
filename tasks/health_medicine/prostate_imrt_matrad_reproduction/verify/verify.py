"""Apply the unchanged v1.1 DICOM and independent Octave replay evaluator."""
import json
from pathlib import Path
import subprocess
import tempfile

from ale_verify import CheckResult, Verification

OUTPUT = Path('/home/user/prostate_imrt_matrad_reproduction/base/output')
REFERENCE = Path('assets')


def main():
    # Original entrypoint returns zero before invoking the scorer when these are missing.
    if not all((OUTPUT / name).exists() for name in ('RTPLAN.dcm', 'RTDOSE.dcm', 'RTSTRUCT_corrected.dcm')):
        result = {'pass': False, 'reason': 'missing required DICOM output'}
    else:
        # The original scientific environment uses Python 3.10, while ALE's
        # verification protocol requires Python 3.12. Keep both interpreters
        # isolated and communicate the unchanged scorer's JSON result.
        with tempfile.TemporaryDirectory(prefix='prostate-score-') as tmp:
            score_file = Path(tmp) / 'score.json'
            try:
                completed = subprocess.run(
                    ['/opt/rtplan-matrad/bin/python', 'evaluate.py',
                     '--submission', str(OUTPUT), '--reference', str(REFERENCE),
                     '--out', str(score_file)],
                    check=False,
                )
            except OSError:
                result = {'pass': False, 'reason': 'could not start scorer'}
            else:
                if completed.returncode:
                    result = {'pass': False, 'reason': 'scorer failed'}
                else:
                    try:
                        result = json.loads(score_file.read_text())
                    except (OSError, ValueError):
                        result = None
                    if result is None:
                        result = {'pass': False, 'reason': 'missing or invalid score'}
    total = int(result.get('total_score', 0))
    passed = bool(result.get('pass', False)) and total >= 70
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(passed), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
