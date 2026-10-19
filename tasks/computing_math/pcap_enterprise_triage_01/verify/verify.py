"""Apply the original v1.1 schema and weighted PCAP report scoring."""

import json
from pathlib import Path

from ale_verify import CheckResult, Verification
from score import _has_required_top_level_keys, _score_report, _validate_schema


ROOT = Path(r'C:\Users\User\pcap_enterprise_triage_01\base')
REFERENCE = Path('assets/reference_report.json')


def main() -> None:
    if not REFERENCE.is_file():
        raise RuntimeError('The evaluator reference is missing')
    reference = json.loads(REFERENCE.read_text(encoding='utf-8'))
    output = ROOT / 'output' / 'report.json'
    try:
        actual = json.loads(output.read_text(encoding='utf-8'))
        schema = json.loads((ROOT / 'input' / 'output_schema.json').read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError):
        result = {'score': 0.0, 'reason': 'unreadable output or schema'}
    else:
        required, missing = _has_required_top_level_keys(actual)
        if not required:
            result = {'score': 0.0, 'missing_required_top_level_keys': missing}
        elif errors := _validate_schema(actual, schema):
            result = {'score': 0.0, 'schema_errors': errors[:50]}
        else:
            result = _score_report(actual, reference)
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
