"""Apply the three original adjudication checks to the submitted TSVs."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_native import (
    REQUIRED_IMPRESSION_HEADERS, REQUIRED_LOG_HEADERS, _boxes_pass,
    _exact_text_table_match, _parse_tsv, _sort_rows,
)

OUTPUT = Path(r'C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\output')
REFERENCE = Path('assets')


def read(root, name):
    return (root / name).read_text(encoding='utf-8')


def evaluate():
    names = ('adjudicated_boxes.tsv', 'adjudication_log.tsv', 'final_impressions.tsv')
    try:
        ref_boxes, ref_log, ref_impressions = (read(REFERENCE, name) for name in names)
    except Exception:
        return {'score': 0.0, 'reason': 'missing or unreadable reference'}
    try:
        boxes_ok = _boxes_pass(read(OUTPUT, names[0]), ref_boxes)
    except Exception:
        boxes_ok = False
    try:
        candidate = _parse_tsv(read(OUTPUT, names[1]), REQUIRED_LOG_HEADERS)
        log_ok = all(row['selected_reader'] in {'reader_a', 'reader_b'} and
                     row['disagreement_type'] == 'box_disagreement' for row in candidate)
        reference_rows = _sort_rows(_parse_tsv(ref_log, REQUIRED_LOG_HEADERS))
        candidate_rows = _sort_rows(candidate)
        keys = ('case_id', 'selected_reader', 'disagreement_type')
        log_ok = log_ok and len(candidate_rows) == len(reference_rows) and all(
            all(c[key] == r[key] for key in keys) for c, r in zip(candidate_rows, reference_rows)
        )
    except Exception:
        log_ok = False
    try:
        text = read(OUTPUT, names[2])
        rows = _parse_tsv(text, REQUIRED_IMPRESSION_HEADERS)
        impressions_ok = all(row['final_finding_label'] == 'Atelectasis' and
                             row['final_impression_label'] == 'positive_for_atelectasis' for row in rows)
        impressions_ok = impressions_ok and _exact_text_table_match(text, ref_impressions, REQUIRED_IMPRESSION_HEADERS)
    except Exception:
        impressions_ok = False
    return {'score': sum(map(float, (boxes_ok, log_ok, impressions_ok))) / 3.0,
            'boxes_ok': boxes_ok, 'log_ok': log_ok, 'impressions_ok': impressions_ok}


def main():
    result = evaluate()
    verification = Verification()
    verification.check('v1_1_score', CheckResult(result['score'], raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
