"""Score the submitted project with the unchanged v1.1 verifier."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from remote_score import json_safe, score_submission


OUTPUT = Path(r'C:\Users\User\atlas_outpost_graybox_navigation\base\output')


def main():
    try:
        result = json_safe(score_submission(OUTPUT))
    except Exception as exc:
        # v1.1 returns zero when its scorer produces no parseable payload.
        result = {'score': 0.0, 'error': str(exc)}
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result.get('score', 0.0)), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
