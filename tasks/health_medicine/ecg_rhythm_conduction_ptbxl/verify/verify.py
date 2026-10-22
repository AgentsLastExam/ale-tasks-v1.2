"""Run the original v1.1 ECG multilabel scorer against its hidden labels."""

from pathlib import Path
from ale_verify import write
from score_predictions import score_prediction_tables

OUTPUT = Path("C:\\Users\\User\\ecg_rhythm_conduction_ptbxl\\ptbxl_2263\\output\\predictions.csv")
REFERENCE = Path("assets/gold_standard.csv")
LABELS = [
    "SR",
    "STACH",
    "SBRAD",
    "SARRH",
    "AFIB",
    "AFLT",
    "PACE",
    "CLBBB",
    "CRBBB",
    "LAFB",
    "1AVB",
    "IRBBB",
    "NORM",
]
THRESHOLD = 0.7


def main():
    try:
        output = OUTPUT.read_text(encoding="utf-8")
        reference = REFERENCE.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        result = {"score": 0.0, "reason": "missing or unreadable output or reference"}
    else:
        result = score_prediction_tables(
            agent_csv=output, reference_csv=reference, expected_labels=LABELS, threshold=THRESHOLD
        ).to_dict()
    verification = {}
    verification["v1_1_score"] = {"score": float(result["score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
