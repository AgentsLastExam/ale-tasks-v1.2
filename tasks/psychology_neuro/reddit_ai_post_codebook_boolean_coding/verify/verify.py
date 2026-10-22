"""Apply the v1.1 workbook scorer to the agent's submitted file."""

from pathlib import Path
from ale_verify import write
from score_annotation_workbook import score_workbooks

OUTPUT = (
    Path("C:\\Users\\User\\reddit_ai_post_codebook_boolean_coding\\base\\output")
    / "ai_addiction_annotations_output.xlsx"
)
REFERENCE = Path("assets/ai_addiction_human_annotations_n95.xlsx")


def main():
    try:
        result = score_workbooks(OUTPUT.read_bytes(), REFERENCE.read_bytes())
    except Exception as exc:
        result = {"score": 0.0, "error": str(exc)}
    verification = {}
    verification["v1_1_score"] = {"score": float(result.get("score", 0.0)), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
