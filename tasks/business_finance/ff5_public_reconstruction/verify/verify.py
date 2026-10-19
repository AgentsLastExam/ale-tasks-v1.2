"""Score output and observable access evidence with the original v1.1 scorer."""

import contextlib
import os
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score_factor_csv

ROOT = Path("/home/user/ff5_public_reconstruction/base")
REFERENCE = Path("assets")


def main() -> None:
    output = ROOT / "output/ff5_factors_monthly_2015_onward.csv"
    reference = REFERENCE / "normalized_gold_2015_onward.csv"
    contract = REFERENCE / "evaluation_contract.json"
    try:
        output_csv = output.read_bytes()
        reference_csv = reference.read_bytes()
        contract_text = contract.read_bytes()
    except OSError:
        score = 0.0
    else:
        traces = [
            p
            for p in os.environ.get("FF5_OBSERVABLE_TRACE_PATHS", "").split(os.pathsep)
            if p
        ]
        payloads = []
        for trace in traces:
            with contextlib.suppress(OSError, UnicodeError):
                payloads.append(Path(trace).read_bytes().decode("utf-8-sig"))
        score = score_factor_csv(
            output_csv,
            reference_csv,
            contract_text=contract_text,
            trace_texts=payloads,
            trace_paths=traces,
        ).score
    verification = Verification()
    verification.check("v1_1_score", CheckResult(float(score)))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
