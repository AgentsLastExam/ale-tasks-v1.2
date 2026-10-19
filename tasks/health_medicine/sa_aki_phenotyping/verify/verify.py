"""Apply the original exact-set sepsis-associated AKI scorer."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score_csv_texts


OUTPUT = Path(r'C:\Users\User\sa_aki_phenotyping\base\output\sa_aki_patients.csv')
REFERENCE = Path('assets/gold_labels.csv')


def main() -> None:
    if not REFERENCE.is_file():
        raise RuntimeError('The evaluator reference is missing')
    reference = REFERENCE.read_text(encoding='utf-8')
    try:
        candidate = OUTPUT.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        result = {'score': 0.0, 'reason': 'missing or unreadable output'}
    else:
        result = score_csv_texts(candidate_csv_text=candidate, reference_csv_text=reference).to_dict()
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
