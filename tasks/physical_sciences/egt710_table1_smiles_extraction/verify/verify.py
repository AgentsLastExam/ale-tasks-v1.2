"""Apply the original chemistry verifier using its staged Windows packages."""
import json
import subprocess
import sys
from pathlib import Path

from ale_verify import CheckResult, Verification

OUTPUT = Path(r'C:\Users\User\egt710_table1_smiles_extraction\table1\output\submission.csv')
REFERENCE = Path('assets/reference.csv')


def main():
    if not REFERENCE.is_file():
        raise RuntimeError('The evaluator reference is missing')
    if not OUTPUT.is_file():
        result = {'score': 0.0, 'reason': 'missing output'}
    else:
        process = subprocess.run(
            [sys.executable, 'verify_submission.py', '--agent', str(OUTPUT), '--ref', str(REFERENCE)],
            capture_output=True, text=True, timeout=300, check=False,
        )
        if process.returncode:
            raise RuntimeError(f'Chemistry verifier failed: {process.stderr[-2000:]}')
        try:
            result = json.loads(process.stdout)
            score = result['score']
            if not isinstance(score, (float, int)) or not 0 <= score <= 1:
                raise ValueError('invalid score')
            reason = str(result.get('reason', ''))
            # A too-long CSV field is invalid agent output, not an evaluator
            # outage. The frozen verifier reports it as csv.Error and score 0.
            oversized_field = reason.startswith('unexpected_error:Error:field larger than field limit (')
            if reason.startswith('unexpected_error:') and not oversized_field:
                raise ValueError('unexpected scoring failure')
        except (ValueError, KeyError, TypeError) as error:
            raise RuntimeError('Chemistry verifier did not return a valid score') from error
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
