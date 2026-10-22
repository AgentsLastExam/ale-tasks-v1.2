"""Apply the v1.1 SSIM, MSE and identity gates."""

import io
from pathlib import Path
import numpy as np
from skimage.metrics import structural_similarity as ssim
from ale_verify import write

OUTPUT = Path("/home/user/ct_geometry_calibration_catphan/instance_1/output")
REFERENCE = Path("assets/reference_image.npy")


def main():
    if (
        not (OUTPUT / "reconstructed_calibrated.npy").exists()
        or not (OUTPUT / "geometry_calibrated.json").exists()
    ):
        score = 0.0
    else:
        if not REFERENCE.exists():
            raise RuntimeError("evaluator-controlled reference missing")
        ref_bytes = REFERENCE.read_bytes()
        out_bytes = (OUTPUT / "reconstructed_calibrated.npy").read_bytes()
        if not ref_bytes or not out_bytes:
            score = 0.0
        else:
            ref_arr = np.load(io.BytesIO(ref_bytes))
            out_arr = np.load(io.BytesIO(out_bytes))
            if np.array_equal(ref_arr, out_arr):
                score = 0.0
            else:
                ssim_val = ssim(ref_arr, out_arr, data_range=ref_arr.max() - ref_arr.min())
                mse_val = float(
                    np.mean((ref_arr.astype(np.float64) - out_arr.astype(np.float64)) ** 2)
                )
                score = float(ssim_val >= 0.95 and mse_val <= 4e-06)
    verification = {}
    verification["v1_1_score"] = {"score": score}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
