"""Transfer the original scorer's verdict into ALE's verification format."""
import json
from pathlib import Path

from ale_verify import CheckResult, Verification


def main():
    result = json.loads(Path('/tmp/climate-verdict.json').read_text())
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
