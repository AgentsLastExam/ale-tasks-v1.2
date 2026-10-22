"""Run the v1.1 scorer against the protected reconstruction reference."""

from pathlib import Path
import math
from ale_verify import write
from score_outputs import score_reconstruction_bytes

OUTPUT = Path("/home/user/limited_angle_ct_dps_reconstruction/base/output/reconstruction.npy")
REFERENCE = Path("assets/reference.npy")


def json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def main():
    try:
        score, details = score_reconstruction_bytes(OUTPUT.read_bytes(), REFERENCE.read_bytes())
    except Exception as exc:
        score, details = (0.0, {"error": str(exc)})
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": json_safe(details)}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
