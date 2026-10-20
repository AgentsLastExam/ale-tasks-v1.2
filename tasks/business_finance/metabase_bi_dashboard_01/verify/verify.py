"""Score dashboard metrics with the original eleven-component evaluator."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from evaluate_metrics import score_metrics


OUTPUT = Path(r'C:\Users\User\metabase_bi_dashboard_01\base\output\dashboard_metrics.json')
REFERENCE = Path('assets/reference_metrics.json')


def main() -> None:
    try:
        agent = OUTPUT.read_text(encoding='utf-8')
        reference = REFERENCE.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        result = {'score': 0.0, 'details': {'error': 'missing or unreadable output or reference'}}
    else:
        result = score_metrics(agent, reference)
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
