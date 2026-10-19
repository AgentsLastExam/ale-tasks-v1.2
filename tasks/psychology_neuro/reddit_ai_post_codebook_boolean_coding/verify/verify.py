"""Apply the v1.1 workbook scorer to the agent's submitted file."""
from pathlib import Path
from ale_verify import CheckResult, Verification
from score_annotation_workbook import score_workbooks

OUTPUT = Path(r'C:\Users\User\reddit_ai_post_codebook_boolean_coding\base\output') / 'ai_addiction_annotations_output.xlsx'
REFERENCE = Path('assets/ai_addiction_human_annotations_n95.xlsx')


def main():
    try:
        result = score_workbooks(OUTPUT.read_bytes(), REFERENCE.read_bytes())
    except Exception as exc:
        result = {'score': 0.0, 'error': str(exc)}
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result.get('score', 0.0)), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
