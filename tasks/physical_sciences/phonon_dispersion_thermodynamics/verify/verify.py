"""Apply the original v1.1 numerical comparison to the submitted files."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from verify_outputs import evaluate_output_tree

OUTPUT = Path('/home/user/phonon_dispersion_thermodynamics/base/output')
REFERENCE = Path('assets/reference')


def main():
    try:
        result = evaluate_output_tree(OUTPUT, REFERENCE)
    except Exception as exc:
        result = {'score': 0.0, 'passed': False, 'failures': [str(exc)]}
    verification = Verification()
    verification.check('v1_1_score', CheckResult(result['score'], raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
