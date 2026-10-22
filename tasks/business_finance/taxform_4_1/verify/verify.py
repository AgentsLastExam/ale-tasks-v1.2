"""Apply the original Form 1040 scorer and alternate accepted reference."""

import json
from pathlib import Path
from ale_verify import write
from score_taxform_outputs import score_variant_outputs

OUTPUT = Path("C:\\Users\\User\\taxform_4_1\\variant_1\\output\\form1040_output.json")
REFERENCE = Path("assets")


def main():
    try:
        reference = json.loads((REFERENCE / "form1040_gt.json").read_text(encoding="utf-8"))
        output = json.loads(OUTPUT.read_text(encoding="utf-8"))
        alternate_path = REFERENCE / "form1040_gt_alt.json"
        alternate = (
            json.loads(alternate_path.read_text(encoding="utf-8"))
            if alternate_path.exists()
            else None
        )
    except Exception as error:
        result = {"score": 0.0, "reason": f"missing or invalid form: {error}"}
    else:
        result = score_variant_outputs(
            {"form1040": reference},
            {"form1040": output},
            {"form1040": alternate} if alternate is not None else None,
        )
    verification = {}
    verification["v1_1_score"] = {"score": float(result["score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
