"""Apply the original v1.1 base-variant CRF mapping evaluator."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score_mapping_csv

OUTPUT = Path("/home/user/crf_sdtm_mapping_1/base/output/cm_mapping.csv")


def main() -> None:
    try:
        agent_csv = OUTPUT.read_bytes().decode("utf-8-sig")
        reference_csv = Path("assets/cm_mapping.csv").read_bytes().decode("utf-8-sig")
    except Exception:  # noqa: BLE001 -- the original evaluator catches all read failures
        score = 0.0
    else:
        result = score_mapping_csv(agent_csv, reference_csv, variant="base")
        score = float(result.score)
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
