"""Apply the original Yi manuscript bounding-box and report scorer."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import evaluate_submission

ROOT = Path(r'C:\Users\User\yi_manuscript_translation_1\base')
REFERENCE = Path('assets')


def main() -> None:
    try:
        bbox = (ROOT / 'output' / 'bounding_box.json').read_bytes()
        report = (ROOT / 'output' / 'report.txt').read_bytes()
        reference = {
            'reference_bbox_bytes': (REFERENCE / 'reference_bbox.json').read_bytes(),
            'ground_truth_bytes': (REFERENCE / 'ground_truth.json').read_bytes(),
            'reference_materials_snapshot_bytes': (REFERENCE / 'reference_materials_snapshot.json').read_bytes(),
        }
    except OSError:
        result = {'score': 0.0, 'reason': 'missing required output or reference'}
    else:
        result = evaluate_submission(bbox_bytes=bbox, report_bytes=report, **reference)
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
