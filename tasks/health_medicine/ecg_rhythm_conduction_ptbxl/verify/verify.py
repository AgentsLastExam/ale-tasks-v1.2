"""Run the original v1.1 ECG multilabel scorer against its hidden labels."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_predictions import score_prediction_tables

OUTPUT = Path(r'C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\output\predictions.csv')
REFERENCE = Path('assets/gold_standard.csv')
LABELS = ['SR', 'STACH', 'SBRAD', 'SARRH', 'AFIB', 'AFLT', 'PACE', 'CLBBB', 'CRBBB', 'LAFB', '1AVB', 'IRBBB', 'NORM']
THRESHOLD = 0.7


def main():
    if not REFERENCE.is_file():
        raise RuntimeError('The evaluator reference is missing')
    if not OUTPUT.is_file():
        result = {'score': 0.0, 'reason': 'missing output'}
    else:
        result = score_prediction_tables(
            agent_csv=OUTPUT.read_text(encoding='utf-8'),
            reference_csv=REFERENCE.read_text(encoding='utf-8'),
            expected_labels=LABELS,
            threshold=THRESHOLD,
        ).to_dict()
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
