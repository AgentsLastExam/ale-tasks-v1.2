"""Apply the original v1.1 cell translocation scoring contract."""

from pathlib import Path

from score_outputs import CSV_NAMES, score_output_bundle

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/cell_translocation_analysis/base/output")
REFERENCE = Path("assets")


def main():
    required = ("answer.json", *CSV_NAMES)
    if any(not (OUTPUT / name).exists() for name in required):
        result = {"score": 0.0, "reason": "missing outputs"}
    else:
        missing_refs = [
            str(REFERENCE / name) for name in required if not (REFERENCE / name).exists()
        ]
        if missing_refs:
            raise RuntimeError(f"evaluator-controlled references missing: {missing_refs}")
        output_csvs = {name: (OUTPUT / name).read_text(encoding="utf-8") for name in CSV_NAMES}
        reference_csvs = {
            name: (REFERENCE / name).read_text(encoding="utf-8") for name in CSV_NAMES
        }
        result = score_output_bundle(
            answer_json=(OUTPUT / "answer.json").read_text(encoding="utf-8"),
            reference_answer_json=(REFERENCE / "answer.json").read_text(encoding="utf-8"),
            output_csvs=output_csvs,
            reference_csvs=reference_csvs,
        ).to_dict()
    verification = Verification()
    verification.check("v1_1_score", CheckResult(float(result["score"]), raw_value=result))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
