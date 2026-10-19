"""Apply the original polygon-distance center-point scoring rule."""
import json
from pathlib import Path

from ale_verify import CheckResult, Verification
from score import _score_center_point

OUTPUT = Path('/home/user/wsi_tumor_localization_1/center_point/output/prediction.json')
ASSETS = Path('assets')


def main():
    reason = 'missing output'
    score = 0.0
    if OUTPUT.exists():
        try:
            prediction = json.loads(OUTPUT.read_text())
            reference = json.loads((ASSETS / 'ground_truth.json').read_text())
            annotation = (ASSETS / 'tumor_001.xml').read_text()
            score = _score_center_point(prediction, reference, annotation)
            reason = 'scored'
        except Exception:
            # The release returns zero on prediction, reference, or annotation errors.
            reason = 'scoring input error'
    score = float(max(0.0, min(1.0, score)))
    verification = Verification()
    verification.check('v1_1_score', CheckResult(score, raw_value={'reason': reason}))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
