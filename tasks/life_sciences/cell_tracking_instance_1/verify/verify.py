"""Apply the original v1.1 tracking evaluator to captured masks."""

from pathlib import Path
from ale_verify import write
from eval import evaluate_tracking_submission, load_tiff_array

OUTPUT = Path("/home/user/cell_tracking_instance_1/base/output")
INPUT0 = Path("/home/user/cell_tracking_instance_1/base/input/01/t000.tif")
REFERENCE = Path("assets/01_GT")


def main():
    try:
        shape = load_tiff_array(INPUT0.read_bytes()).shape
        predictions = {
            i: load_tiff_array((OUTPUT / f"mask{i:03d}.tif").read_bytes(), expected_shape=shape)
            for i in range(30)
        }
        tracks = {
            i: load_tiff_array(
                (REFERENCE / "TRA" / f"man_track{i:03d}.tif").read_bytes(), expected_shape=shape
            )
            for i in range(30)
        }
        segments = {
            int(p.stem[-3:]): load_tiff_array(p.read_bytes(), expected_shape=shape)
            for p in sorted((REFERENCE / "SEG").glob("man_seg*.tif"))
        }
        result = evaluate_tracking_submission(
            predictions,
            (OUTPUT / "res_track.txt").read_text(),
            tracks,
            (REFERENCE / "TRA" / "man_track.txt").read_text(),
            segments,
        )
    except Exception:
        result = {"score": 0.0, "reason": "evaluation failed"}
    verification = {}
    verification["v1_1_score"] = {"score": float(result["score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
