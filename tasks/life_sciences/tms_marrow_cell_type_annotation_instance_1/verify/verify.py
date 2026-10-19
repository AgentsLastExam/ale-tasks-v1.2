"""Use the unchanged v1.1 macro-F1 and accuracy evaluator."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from eval import CANONICAL_ALLOWED_LABELS, evaluate_prediction_submission

OUTPUT = Path('/home/user/tms_marrow_cell_type_annotation_instance_1/base/output/predictions.csv')
REFERENCE = Path('assets/ground_truth.csv')


def main():
    if not OUTPUT.exists():
        result = {'valid': False, 'error': 'missing output'}
    else:
        if not REFERENCE.exists():
            raise RuntimeError('evaluator-controlled reference missing')
        result = evaluate_prediction_submission(
            OUTPUT.read_bytes(), REFERENCE.read_bytes(), allowed_labels=CANONICAL_ALLOWED_LABELS,
            pass_macro_f1=0.75, pass_accuracy=0.85,
        )
    score = float(bool(result.get('valid') and result.get('passes')))
    verification = Verification()
    verification.check('v1_1_score', CheckResult(score, raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
