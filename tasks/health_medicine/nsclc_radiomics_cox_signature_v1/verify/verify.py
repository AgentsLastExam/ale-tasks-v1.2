"""Apply the unchanged v1.1 held-out radiomics risk scorer."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from verify_outputs import verify

ROOT = Path('/home/user/nsclc_radiomics_cox_signature_v1/base')


def main() -> None:
    try:
        result = verify(ROOT / 'output', Path('assets/reference').resolve())
    except Exception:
        # The original framework treats a failing verifier command, which does
        # not emit the expected JSON, as a zero score.
        result = {'score': 0.0}
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
