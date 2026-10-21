"""Apply the release workbook scorer to the submitted financial summary."""
import json
from dataclasses import asdict
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_workbook import score_workbook_bytes

OUTPUT = Path(r'C:\Users\User\equity_research_summary\tsla_fy2023\output\TSLA_Financial_Summary.xlsx')
REFERENCE = Path('assets/reference_manifest.json')


def evaluate():
    if not REFERENCE.exists():
        result = {'score': 0.0, 'passed': False, 'reasons': ['missing reference']}
    elif not OUTPUT.exists():
        result = {'score': 0.0, 'passed': False, 'reasons': ['missing workbook']}
    else:
        try:
            workbook = OUTPUT.read_bytes()
            manifest = json.loads(REFERENCE.read_text(encoding='utf-8'))
            result = asdict(score_workbook_bytes(workbook, manifest))
        except Exception as error:
            result = {'score': 0.0, 'passed': False, 'reasons': [str(error)]}
    return result


def main():
    result = evaluate()
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
