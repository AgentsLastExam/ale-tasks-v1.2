"""Compare each source pose to its plate; frame zero can only reduce credit."""

from contextlib import contextmanager
import io
import math
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
OUTPUT_FILE = Path(
    r"E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\output\output.mp4"
)
INPUT_FILE = HERE / "assets" / "input.mp4"
REFERENCE_FILE = HERE / "assets" / "reference.mp4"

WIDTH, HEIGHT, FPS, FRAMES = 1280, 544, 24.0, 241
FRAME_MS = 1000 / FPS
PTS_TOL_MS = FRAME_MS / 10
GREEN_G_MIN, GREEN_RB_MAX = 200, 60
PLATE_G_MIN, PLATE_RB_MAX = 225, 32
PLATE_TOL = 10
BAND_PX, CONTOUR_TOL_PX, BG_MARGIN_PX, INTERIOR_ERODE_PX = 1, 2, 3, 2
BG_CLEAN_MIN, SUBJECT_MAE_MAX = 0.98, 12.0


def boxes(stream, start, end):
    while start + 8 <= end:
        stream.seek(start)
        header = stream.read(8)
        size = int.from_bytes(header[:4], 'big')
        if size == 1:
            size = int.from_bytes(stream.read(8), 'big')
        elif size == 0:
            size = end - start
        body = stream.tell()
        if not body <= start + size <= end:
            raise ValueError('invalid MP4 box length')
        yield header[4:8], start + 4, body, start + size
        start += size


def video_tracks(stream):
    """Return track type offsets and track_enabled flags in movie order."""
    tracks = []
    for kind, _, start, end in boxes(stream, 0, stream.seek(0, io.SEEK_END)):
        if kind != b'moov':
            continue
        for kind, offset, body, limit in boxes(stream, start, end):
            if kind != b'trak':
                continue
            enabled = video = False
            for field, _, data, stop in boxes(stream, body, limit):
                if field == b'tkhd' and stop - data >= 4:
                    enabled = bool(stream.read(4)[3] & 1)
                elif field == b'mdia':
                    for name, _, payload, bound in boxes(stream, data, stop):
                        if name == b'hdlr' and bound - payload >= 12:
                            video = stream.read(12)[8:] == b'vide'
            if video:
                tracks.append((offset, enabled))
        break
    if not tracks:
        raise ValueError('no MP4 video track')
    return tracks


class PlaybackView(io.BufferedReader):
    """Expose only the default video to OpenCV without editing or remuxing media."""

    def __init__(self, raw):
        super().__init__(raw)
        self.hidden = []
        tracks = video_tracks(self)
        self.selected = next((index for index, (_, enabled) in enumerate(tracks) if enabled), 0)
        self.hidden = [offset for index, (offset, _) in enumerate(tracks) if index != self.selected]
        self.seek(0)

    def read(self, size=-1):
        begin = self.tell()
        data = super().read(size)
        for offset in self.hidden:
            left, right = max(begin, offset), min(begin + len(data), offset + 4)
            if left < right:
                data = data[:left - begin] + b'free'[left - offset:right - offset] + data[right - begin:]
        return data


@contextmanager
def capture(path):
    if isinstance(path, PlaybackView):
        video = cv2.VideoCapture(path, cv2.CAP_FFMPEG, [])
    else:
        video = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    try:
        yield video
    finally:
        video.release()


def reference_index(index: int) -> int:
    return index * 5 // 4


def timing_error(index: int, timestamp_ms: float) -> float:
    """OpenCV can report the first DTS (negative encoder delay) for PTS zero."""
    if index == 0 and math.isfinite(timestamp_ms) and timestamp_ms < 0:
        timestamp_ms = 0.0
    return abs(timestamp_ms - index * FRAME_MS)


def duration_ok(fps: float) -> bool:
    return math.isfinite(fps) and fps > 0 and abs(FRAMES / fps - FRAMES / FPS) <= 1 / FPS + 1e-9


def asset_frame(video, index: int) -> np.ndarray:
    ok, frame = video.read()
    if not ok or frame.shape != (HEIGHT, WIDTH, 3):
        raise RuntimeError(f"Task asset does not decode at frame {index}")
    return frame


def flat_green(frame: np.ndarray) -> np.ndarray:
    return cv2.inRange(frame, (0, GREEN_G_MIN, 0), (GREEN_RB_MAX, 255, GREEN_RB_MAX)) > 0


def disk(radius: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))


def outline(mask: np.ndarray) -> np.ndarray:
    return mask & (cv2.erode(mask.astype(np.uint8), None) == 0)


def plate_field(out: np.ndarray, far: np.ndarray, green: np.ndarray):
    sample = out[::8, ::8][(far & green)[::8, ::8]]
    center = np.median(sample, axis=0).astype(int) if sample.size else np.array([0, 255, 0])
    uniform = cv2.inRange(out, tuple(map(int, center - PLATE_TOL)), tuple(map(int, center + PLATE_TOL)))
    away_from_edges = cv2.erode(green.astype(np.uint8), disk(BG_MARGIN_PX)) > 0
    uneven = far & away_from_edges & (uniform == 0)
    residue = far & (~green | uneven)
    coherent = cv2.morphologyEx(residue.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    largest = 0
    if coherent.any():
        _, _, stats, _ = cv2.connectedComponentsWithStats(coherent)
        largest = int(stats[1:, cv2.CC_STAT_AREA].max())
    return center.tolist(), uneven, coherent > 0, largest


def masked_mae(diff: np.ndarray, mask: np.ndarray) -> float:
    return float(np.mean(cv2.mean(diff, mask.astype(np.uint8))[:3])) if mask.any() else 255.0


def frame_score(out: np.ndarray, ref: np.ndarray, inp: np.ndarray) -> dict:
    green, s_ref = flat_green(out), ~flat_green(ref)
    ref8 = s_ref.astype(np.uint8)
    far = cv2.dilate(ref8, disk(BG_MARGIN_PX)) == 0
    center, uneven, coherent, largest = plate_field(out, far, green)
    s_out = ~green | coherent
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

    bg_clean = float(green[far].mean()) if far.any() else 1.0
    far_count = max(1, np.count_nonzero(far))
    bg_flat = 1 - np.count_nonzero(far & s_out) / far_count
    texture = np.count_nonzero(uneven) / far_count
    interior = cv2.erode(ref8, disk(INTERIOR_ERODE_PX)) > 0
    retained = interior & s_out
    coverage = float(np.count_nonzero(retained) / max(1, np.count_nonzero(interior)))
    diff = cv2.absdiff(out, inp)
    retained_mae = masked_mae(diff, retained) if coverage else None
    gates = []
    if bg_flat < BG_CLEAN_MIN or 1 - texture < BG_CLEAN_MIN:
        gates.append("background")
    if center[1] < PLATE_G_MIN or max(center[0], center[2]) > PLATE_RB_MAX:
        gates.append("plate_color")
    if retained_mae is None or retained_mae > SUBJECT_MAE_MAX:
        gates.append("subject")
    return {
        "region_iou": round(region_iou, 5),
        "contour_f1": round(contour_f1, 5),
        "bg_clean": round(bg_clean, 5),
        "bg_flat": round(bg_flat, 5),
        "bg_texture": round(texture, 5),
        "plate_bgr": center,
        "largest_residue_px": largest,
        "subject_mae": round(masked_mae(diff, interior), 3),
        "interior_missing": round(1 - coverage, 5),
        "retained_mae": round(retained_mae, 3) if coverage else None,
        "edge_mae": round(masked_mae(cv2.absdiff(out, ref), s_ref & ~interior), 3),
        "gates": gates,
        "score": 0.0 if gates else round(coverage * (region_iou + contour_f1) / 2, 6),
    }


def summarize(frames: list[dict], info: dict) -> dict:
    colors = [item["plate_bgr"] for item in frames if not {"background", "plate_color"}.intersection(item["gates"])]
    center = np.median(colors, axis=0) if colors else np.array([0, 255, 0])
    for item in frames:
        item["plate_drift"] = float(np.abs(item["plate_bgr"] - center).max())
        if item["plate_drift"] > PLATE_TOL:
            item["gates"].append("plate_drift")
            item["score"] = 0.0
    motion_mean = float(np.mean([item["score"] for item in frames[1:]]))
    preview_loss = max(0.0, motion_mean - frames[0]["score"]) / len(frames)
    score = motion_mean - preview_loss
    return {
        "reward": score,
        "plate_score": score,
        "preview_loss": preview_loss,
        "frames_scored": len(frames),
        "frames_zeroed": sum(item["score"] == 0.0 for item in frames),
        "region_iou_mean": float(np.mean([item["region_iou"] for item in frames])),
        "contour_f1_mean": float(np.mean([item["contour_f1"] for item in frames])),
        "bg_clean_min": min(item["bg_clean"] for item in frames),
        "bg_flat_min": min(item["bg_flat"] for item in frames),
        "largest_residue_px": max(item["largest_residue_px"] for item in frames),
        "subject_mae_max": max(item["subject_mae"] for item in frames),
        "interior_missing_mean": float(np.mean([item["interior_missing"] for item in frames])),
        "retained_mae_max": max((item["retained_mae"] for item in frames if item["retained_mae"] is not None), default=None),
        "edge_mae_mean": float(np.mean([item["edge_mae"] for item in frames])),
        "output": info,
        "frames": frames,
    }


def compare(output, source, reference) -> dict:
    if not output.isOpened():
        return {"reward": 0.0, "reason": "output.mp4 cannot be decoded"}
    rate = output.get(cv2.CAP_PROP_FPS)
    info = {
        "opened": True,
        "width": int(output.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "height": int(output.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        "fps": rate if math.isfinite(rate) else None,
        "pts_error_max_ms": 0.0,
    }

    def invalid(reason):
        return {"reward": 0.0, "reason": "delivery: " + reason, "output": info}

    if (info["width"], info["height"]) != (WIDTH, HEIGHT):
        return invalid(f"{info['width']}x{info['height']}, the source is {WIDTH}x{HEIGHT}")
    if not duration_ok(rate):
        return invalid(f"stream rate {rate:g} fps is inconsistent with {FPS:g} fps delivery")

    frames = []
    ref_index = -1
    moving = False
    for index in range(FRAMES):
        ok, picture = output.read()
        if not ok:
            info["frames"] = index
            return invalid(f"{index} decodable frames, expected {FRAMES}")
        if picture.shape != (HEIGHT, WIDTH, 3):
            return invalid(f"unexpected raster at frame {index}")
        error = timing_error(index, output.get(cv2.CAP_PROP_POS_MSEC))
        if not math.isfinite(error) or error > PTS_TOL_MS:
            return invalid(f"frame {index} is off the source cadence by {error:.3f} ms")
        info["pts_error_max_ms"] = max(error, info["pts_error_max_ms"])
        original = asset_frame(source, index)
        while ref_index < reference_index(index):
            ref_index += 1
            target = asset_frame(reference, ref_index)
        if index == 0:
            opening = picture
            opening_mask = ~flat_green(target)
        elif not moving:
            moving = masked_mae(cv2.absdiff(picture, opening), opening_mask) > 2.0
        frames.append({"frame": index, **frame_score(picture, target, original)})
    if output.read()[0]:
        return invalid(f"more than {FRAMES} decodable frames")
    info["frames"] = FRAMES
    result = summarize(frames, info)
    if not moving:
        result.update(reward=0.0, reason="No motion in the opening subject; a held preview earns no credit")
    return result


def verify() -> dict:
    for asset in (INPUT_FILE, REFERENCE_FILE):
        if not asset.is_file():
            raise RuntimeError(f"Task asset missing: {asset}")
    if not OUTPUT_FILE.is_file():
        return {"reward": 0.0, "reason": f"no output file at {OUTPUT_FILE}"}
    with OUTPUT_FILE.open('rb', buffering=0) as raw:
        try:
            view = PlaybackView(raw)
        except ValueError as error:
            return {"reward": 0.0, "reason": f"delivery: {error}"}
        with (
            view,
            capture(view if view.hidden else OUTPUT_FILE) as output,
            capture(INPUT_FILE) as source,
            capture(REFERENCE_FILE) as reference,
        ):
            result = compare(output, source, reference)
            result.setdefault('output', {}).update(video_tracks=1 + len(view.hidden), video_track=view.selected + 1)
            return result


if __name__ == "__main__":
    from orbit_verify import write

    write(verify())
