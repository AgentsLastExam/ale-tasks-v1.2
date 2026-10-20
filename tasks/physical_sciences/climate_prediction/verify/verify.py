"""Transfer the original scorer's verdict into ALE's verification format."""
import json
import subprocess
from pathlib import Path

from ale_verify import CheckResult, Verification


def parse_verdict(return_code, stdout):
    """Match the v1.1 entrypoint's exit-code and last-line handling."""
    if return_code != 0:
        return 0.0, None
    try:
        result = json.loads(stdout.strip().splitlines()[-1])
        return float(result["score"]), result
    except (json.JSONDecodeError, KeyError, IndexError, ValueError):
        return 0.0, None


def main():
    try:
        process = subprocess.run(
            [
                "/opt/climate-eval/bin/python",
                str(Path(__file__).with_name("verify_climate.py")),
                "--output-dir", "/home/user/climate_prediction/base/output",
                "--reference-dir", "assets/reference",
                "--input-dir", "/home/user/climate_prediction/base/input",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        score, result = 0.0, None
    else:
        score, result = parse_verdict(process.returncode, process.stdout)
    verification = Verification()
    try:
        check = CheckResult(score, raw_value=result)
    except ValueError:
        # The v1.1 scorer can return a finite score with NaN metrics. ALE's
        # structured raw values require finite JSON, but the score is valid.
        check = CheckResult(score)
    verification.check('v1_1_score', check)
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
