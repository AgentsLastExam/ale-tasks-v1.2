"""Run the original five deterministic DiT behavior comparisons."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score_submission_text

OUTPUT = Path('/home/user/dit_pipeline_cfg_alignment_fid_256_001/base/output/pipeline_dit.py')
REFERENCE = Path('assets/reference_pipeline_dit.py')


def main():
    reference = REFERENCE.read_text(encoding='utf-8')
    if OUTPUT.is_file():
        try:
            result = score_submission_text(OUTPUT.read_text(encoding='utf-8'), reference)
            score = float(result.score)
            details = result.to_dict()
        except (OSError, UnicodeError) as error:
            score, details = 0.0, {'error': str(error)}
    else:
        score, details = 0.0, {'error': 'missing output'}
    verification = Verification()
    verification.check('v1_1_score', CheckResult(score, raw_value=details))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
