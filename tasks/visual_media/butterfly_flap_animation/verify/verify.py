"""Apply the unmodified v1.1 butterfly video-motion scorer."""

from pathlib import Path
from ale_verify import write
from score_outputs import score_video

ROOT = Path("C:\\Users\\User\\butterfly_flap_animation\\base")


def main():
    source = ROOT / "input" / "butterfly.jpeg"
    output = ROOT / "output" / "output.mp4"
    if not source.is_file() or not output.is_file():
        result = {"score": 0.0, "reason": "missing input or output"}
    else:
        try:
            scored = score_video(output, source)
            result = scored.to_dict()
            result["score"] = scored.score
        except Exception as error:
            result = {"score": 0.0, "reason": f"original scorer failed: {error}"}
    verification = {}
    verification["v1_1_score"] = {"score": float(result["score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
