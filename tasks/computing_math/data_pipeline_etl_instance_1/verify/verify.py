"""Run the original v1.1 ETL evaluator against the submitted artifacts."""

import contextlib
from pathlib import Path
from ale_verify import write
from score_outputs import score_output_bundle

OUTPUT = Path("/home/user/data_pipeline_etl_instance_1/base/output")


def main() -> None:
    score = 0.0
    criteria = {}
    with contextlib.suppress(Exception):
        result = score_output_bundle(
            output_dir=OUTPUT, reference_db_path=Path("assets/warehouse.db")
        )
        score = float(result.get("score", 0.0))
        criteria = result.get("criteria", {})
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": criteria}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
