"""Score output.mp4 against the hidden reference with a matte-based measure.

The deliverable is the crane on flat green. The reference (tests/assets/reference.mp4) is the
same crane on the green the preview shows, at 30 fps on the input's timeline, so input frame k
(24 fps) and reference frame 5k/4 show the same instant for k = 0, 4, ..., 240. Frame 0 is the
preview input\\input.png itself and is not scored, which leaves 60 frames. Output frame k is
compared with reference frame 5k/4 and with input frame k (tests/assets/input.mp4, a copy the
agent cannot change).

Delivery: the file must decode and keep the source's 1280x544 size, 24 fps and 241 frames, as
any delivered plate does; otherwise the reward is 0.

Per scored frame, "flat green" being G >= 200, R <= 60 and B <= 60 as decoded (#00FF00, and
the reference's own green, which decodes to RGB 1/241/16):
- the subject is every pixel that is not flat green, in the output and in the reference;
- region_iou: their intersection over union, ignoring a 1-px band on each side of the
  reference's outline, where anti-aliased edge pixels may fall either way;
- contour_f1: F1 of the two outlines, a point matching within 2 px;
- bg_clean: the share of pixels at least 3 px outside the reference subject that are flat green;
- subject_mae: the mean absolute difference from the input frame on the reference subject
  eroded by 2 px, in 8-bit levels; the subject's pixels must be the input's.
A frame scores 0 when bg_clean < 0.98 (scene background left) or subject_mae > 12 (subject
repainted, recoloured or from another instant), else (region_iou + contour_f1) / 2. The reward
is the mean over the 60 frames.

Verification is separate: the verifier receives only output.mp4 (links are not copied), and
reads the input and the reference from tests/assets. A missing or undecodable output scores 0;
a missing asset is a Task error.
"""

from pathlib import Path

import cv2
import numpy as np

from orbit_verify import write

HERE = Path(__file__).resolve().parent
OUTPUT_FILE = Path(
    r"E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\output\output.mp4"
)
INPUT_FILE = HERE / "assets" / "input.mp4"
REFERENCE_FILE = HERE / "assets" / "reference.mp4"

WIDTH, HEIGHT, FPS, FRAMES = 1280, 544, 24.0, 241
SCORED = list(range(4, FRAMES, 4))  # input frames 4..240; frame 0 is the preview
REF_INDEX = {k: k * 5 // 4 for k in SCORED}  # 24 fps -> 30 fps, same instant
GREEN_G_MIN, GREEN_RB_MAX = 200, 60
BAND_PX, CONTOUR_TOL_PX, BG_MARGIN_PX, INTERIOR_ERODE_PX = 1, 2, 3, 2
BG_CLEAN_MIN, SUBJECT_MAE_MAX = 0.98, 12.0


def read_frames(path: Path, wanted: set[int], limit: int) -> tuple[dict[int, np.ndarray], dict]:
    """Decode at most `limit` frames in order, keeping `wanted`; report the stream's shape."""
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        return {}, {"opened": False}
    info = {
        "opened": True,
        "width": int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0),
        "height": int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0),
        "fps": float(capture.get(cv2.CAP_PROP_FPS) or 0.0),
    }
    frames: dict[int, np.ndarray] = {}
    count = 0
    if (info["width"], info["height"]) == (WIDTH, HEIGHT):
        while count < limit:
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            if count in wanted:
                frames[count] = frame
            count += 1
    capture.release()
    info["frames"] = count
    return frames, info


def flat_green(frame: np.ndarray) -> np.ndarray:
    b, g, r = frame[..., 0], frame[..., 1], frame[..., 2]
    return (g >= GREEN_G_MIN) & (r <= GREEN_RB_MAX) & (b <= GREEN_RB_MAX)


def disk(radius: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))


def outline(mask: np.ndarray) -> np.ndarray:
    m = mask.astype(np.uint8)
    return (m - cv2.erode(m, np.ones((3, 3), np.uint8))) > 0


def frame_score(out: np.ndarray, ref: np.ndarray, inp: np.ndarray) -> dict:
    s_out, s_ref = ~flat_green(out), ~flat_green(ref)
    ref8 = s_ref.astype(np.uint8)
    band = (cv2.dilate(ref8, disk(BAND_PX)) > 0) & ~(cv2.erode(ref8, disk(BAND_PX)) > 0)
    care = ~band
    union = int(((s_out | s_ref) & care).sum())
    region_iou = float((s_out & s_ref & care).sum() / union) if union else 0.0

    b_out, b_ref = outline(s_out), outline(s_ref)
    contour_f1 = 0.0
    if b_out.any() and b_ref.any():
        d_ref = cv2.distanceTransform((~b_ref).astype(np.uint8), cv2.DIST_L2, 3)
        d_out = cv2.distanceTransform((~b_out).astype(np.uint8), cv2.DIST_L2, 3)
        precision = float((d_ref[b_out] <= CONTOUR_TOL_PX).mean())
        recall = float((d_out[b_ref] <= CONTOUR_TOL_PX).mean())
        if precision + recall:
            contour_f1 = 2 * precision * recall / (precision + recall)

    far = ~(cv2.dilate(ref8, disk(BG_MARGIN_PX)) > 0)
    bg_clean = float(flat_green(out)[far].mean()) if far.any() else 1.0
    interior = cv2.erode(ref8, disk(INTERIOR_ERODE_PX)) > 0
    diff = np.abs(out.astype(np.int16) - inp.astype(np.int16))[interior]
    subject_mae = float(diff.mean()) if diff.size else 255.0

    gated = bg_clean < BG_CLEAN_MIN or subject_mae > SUBJECT_MAE_MAX
    return {
        "region_iou": round(region_iou, 5),
        "contour_f1": round(contour_f1, 5),
        "bg_clean": round(bg_clean, 5),
        "subject_mae": round(subject_mae, 3),
        "score": 0.0 if gated else round((region_iou + contour_f1) / 2, 6),
    }


def verify() -> dict:
    for asset in (INPUT_FILE, REFERENCE_FILE):
        if not asset.is_file():
            raise RuntimeError(f"Task asset missing: {asset}")
    if not OUTPUT_FILE.is_file():
        return {"reward": 0.0, "reason": f"no output file at {OUTPUT_FILE}"}
    out, info = read_frames(OUTPUT_FILE, set(SCORED), FRAMES + 1)
    if not info["opened"]:
        return {"reward": 0.0, "reason": "output.mp4 cannot be decoded"}
    problems = []
    if (info["width"], info["height"]) != (WIDTH, HEIGHT):
        problems.append(f"{info['width']}x{info['height']}, the source is {WIDTH}x{HEIGHT}")
    if abs(info["fps"] - FPS) > 0.01:
        problems.append(f"{info['fps']:.3f} fps, the source is {FPS:g}")
    if (info["width"], info["height"]) == (WIDTH, HEIGHT) and info["frames"] != FRAMES:
        problems.append(f"{info['frames']} decodable frames, the source has {FRAMES}")
    if problems:
        return {"reward": 0.0, "reason": "delivery: " + "; ".join(problems), "output": info}

    inp, _ = read_frames(INPUT_FILE, set(SCORED), FRAMES)
    ref, _ = read_frames(REFERENCE_FILE, set(REF_INDEX.values()), max(REF_INDEX.values()) + 1)
    if len(inp) != len(SCORED) or len(ref) != len(SCORED):
        raise RuntimeError("Task assets do not decode to the expected frames")
    frames = []
    for k in SCORED:
        result = frame_score(out[k], ref[REF_INDEX[k]], inp[k])
        result["frame"] = k
        frames.append(result)
    scores = [f["score"] for f in frames]
    return {
        "reward": float(np.mean(scores)),
        "frames_scored": len(frames),
        "frames_zeroed": sum(1 for f in frames if f["score"] == 0.0),
        "region_iou_mean": float(np.mean([f["region_iou"] for f in frames])),
        "contour_f1_mean": float(np.mean([f["contour_f1"] for f in frames])),
        "bg_clean_min": float(min(f["bg_clean"] for f in frames)),
        "subject_mae_max": float(max(f["subject_mae"] for f in frames)),
        "output": info,
        "frames": frames,
    }


write(verify())
