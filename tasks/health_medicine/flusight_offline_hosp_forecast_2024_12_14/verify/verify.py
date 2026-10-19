"""Apply the v1.1 weighted interval score to the submitted forecast."""
from pathlib import Path
from ale_verify import CheckResult, Verification
from score_outputs import score_submission_bundle

OUTPUT = Path('/home/user/flusight_offline_hosp_forecast_2024_12_14/base/output/submission.csv')
REFERENCE = Path('assets')


def main():
    try:
        result = score_submission_bundle(
            submission_path=OUTPUT,
            evaluator_script_path=REFERENCE / 'evaluator_only/evaluate_submission.py',
            truth_path=REFERENCE / 'evaluator_only/ground_truth_future_weeks.csv',
            scoring_baseline_path=REFERENCE / 'scoring_baseline.json',
        )
    except Exception as exc:
        result = {'score': 0.0, 'error': str(exc)}
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
