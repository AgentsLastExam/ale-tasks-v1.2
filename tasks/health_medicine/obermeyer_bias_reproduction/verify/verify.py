"""Apply the v1.1 cohort bias scoring contract."""
from pathlib import Path
from ale_verify import CheckResult, Verification
from score_outputs import score_output_bundle

ROOT = Path('/home/user/obermeyer_bias_reproduction/base')


def main():
    output = ROOT / 'output'
    predictions = output / 'full_predictions.csv'
    reference = Path('assets/reference_metrics.json')
    if not predictions.exists():
        result = {'score': 0.0, 'reason': 'missing predictions'}
    else:
        baseline = output / 'baseline_analysis_report.md'
        revised = output / 'revised_analysis_report.md'
        result = score_output_bundle(
            predictions_csv=predictions.read_text(),
            analysis_data_csv=(ROOT / 'input/analysis_data.csv').read_text(),
            reference_metrics_json=reference.read_text(),
            baseline_report_md=baseline.read_text() if baseline.exists() else '',
            revised_report_md=revised.read_text() if revised.exists() else '',
        ).to_dict()
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
