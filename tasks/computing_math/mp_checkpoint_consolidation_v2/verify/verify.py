"""Score the submitted model with the original v1.1 evaluator."""
from pathlib import Path
from ale_verify import CheckResult, Verification
from score_outputs import score_submission

ROOT = Path('/home/user/mp_checkpoint_consolidation_v2/base')


def main():
    if not (ROOT / 'output/model.safetensors').exists():
        result = {'score': 0.0, 'error': 'missing model.safetensors'}
    else:
        result = score_submission(
            submission_dir=ROOT / 'output',
            reference_dir=Path('assets'),
            reference_model_dir=ROOT / 'input/reference_model',
        )
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
