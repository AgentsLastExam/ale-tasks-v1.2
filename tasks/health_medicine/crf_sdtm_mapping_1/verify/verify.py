"""Apply the original v1.1 base-variant CRF mapping evaluator."""

from pathlib import Path
from ale_verify import write
from score_outputs import score_mapping_csv

OUTPUT = Path("/home/user/crf_sdtm_mapping_1/base/output/cm_mapping.csv")


def main() -> None:
    try:
        agent_csv = OUTPUT.read_bytes().decode("utf-8-sig")
        reference_csv = Path("assets/cm_mapping.csv").read_bytes().decode("utf-8-sig")
    except Exception:
        score = 0.0
    else:
        result = score_mapping_csv(agent_csv, reference_csv, variant="base")
        score = float(result.score)
    verification = {}
    verification["v1_1_score"] = {"score": score}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
