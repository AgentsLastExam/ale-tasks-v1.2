"""Score the collected movie against a private copy of the supplied artwork.

Keep the imported timing, detection, fold depth, travel, component weights and
proficiency caps. An identifiable cut-out is required. Background defects cost at most 10% of earned credit.
The full-resolution image supplies body and artwork detail; a smaller copy
supplies containment and orientation-independent silhouette moments.

A deep narrowing suggests a closure. Track identified antenna-tip patches from
open poses and compare both wings to that independent baseline. A visible abdomen
provides alternate evidence. Neither whole-object scaling nor yaw establishes a flap.
Use the inferred body registration
point for flight, with short gaps interpolated. Do not shrink path extrema
by time averaging. Sustained velocity corners lose smoothness credit;
teleports still invalidate the path. Use the paired antenna tips when the
abdomen is too small or obscured, not silhouette motion alone. This assesses the visible result,
not the construction of the rig.

Score internal pattern relative to the filled source separately at each
opening, allowing multiple alignments and colour choices. A strong opening
can identify the source but cannot compensate for lost pattern elsewhere.
Keep bounded-resolution grayscale frames for feature tracking; decode artwork
crops on demand rather than storing full-resolution colour frames in memory.
"""

from __future__ import annotations

import json
import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

FPS_TOL = 0.035
BG_LUMA_MAX = 84.0
BG_PLAIN_TOL = 24
BG_PLAIN_FRAC = 0.90
FG_DIFF = 40
CLOSE_FRAC = 0.02
MIN_AREA_FRAC = 0.0005
DETECT_MIN = 0.85
FOLD_MIN = 1.3
SIZE_DROP_MAX = 0.85
OPEN_TOL = 0.2
AXIS_ROUND = 0.5
AXIS_STEP = 20.0
AXIS_STEP_MAX = 45.0
ANCHOR_RATIO = 0.8
TURN_HYSTERESIS = 0.04
X_TRAVEL_MIN = 0.24
Y_RANGE_MIN, Y_RANGE_FULL = 0.03, 0.115
JUMP_OK, JUMP_SPAN = 0.03, 0.08
SOLIDITY_MAX = 0.85
PATTERN_GATE = 0.02
PATTERN_FULL = 0.05
PATTERN_SPAN = 200.0
CANVAS = 400
WORK_SIDE = 540


class Gate(Exception):
    """The deliverable fails a gate: reward 0 with this reason."""


@dataclass
class Result:
    reward: float
    reason: str
    gate: str | None
    components: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)


# ---------------------------------------------------------------- probe

def _ratio(text: str) -> float:
    try:
        num, _, den = str(text).partition("/")
        num, den = float(num), float(den or 1)
        return num / den if den else 0.0
    except ValueError:
        return 0.0


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "format=format_name:stream=codec_name,width,height,avg_frame_rate,r_frame_rate",
         "-of", "json", str(path)],
        capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise Gate(f"ffprobe cannot read the file: {out.stderr.strip()[:200]}")
    info = json.loads(out.stdout or "{}")
    streams = info.get("streams") or []
    if not streams:
        raise Gate("no video stream")
    s = streams[0]
    fps = _ratio(s.get("avg_frame_rate", "0/0")) or _ratio(s.get("r_frame_rate", "0/0"))
    return {"format_name": (info.get("format") or {}).get("format_name", ""),
            "codec_name": s.get("codec_name", ""), "width": int(s.get("width") or 0),
            "height": int(s.get("height") or 0), "fps": fps}


# ---------------------------------------------------------------- source masks

def source_masks(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """S: the orange ink of the artwork (no white, no grey watermark); F: S's filled outline."""
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError(f"cannot read the source image {path}")
    b, g, r = (img[..., i].astype(np.int16) for i in range(3))
    ink = ((r - b) > 80).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] >= 30
    S = keep[lab].astype(np.uint8)
    return S, fill_outline(S)


def fill_outline(mask: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    k = max(3, int(round(0.015 * math.hypot(*_bbox_size(mask)))) | 1)
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    pad = cv2.copyMakeBorder(closed, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    flood = pad.copy()
    cv2.floodFill(flood, np.zeros((h + 4, w + 4), np.uint8), (0, 0), 1)
    holes = (flood == 0)[1:-1, 1:-1]
    return ((closed > 0) | holes).astype(np.uint8)


def _bbox_size(mask: np.ndarray) -> tuple[int, int]:
    ys, xs = np.nonzero(mask)
    if ys.size == 0:
        return 1, 1
    return int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)


# ---------------------------------------------------------------- frame analysis

def _ring(frame: np.ndarray, t: int) -> np.ndarray:
    return np.concatenate([frame[:t].reshape(-1, 3), frame[-t:].reshape(-1, 3),
                           frame[t:-t, :t].reshape(-1, 3), frame[t:-t, -t:].reshape(-1, 3)])


def _frames(path: Path):
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise Gate("the video cannot be decoded")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            yield frame
    finally:
        cap.release()


def background(path: Path) -> tuple[np.ndarray, dict]:
    """Median border colour over all frames, and how plain the border is (no frame is kept)."""
    medians, fracs, n, shape = [], [], 0, None
    for frame in _frames(path):
        h, w = frame.shape[:2]
        shape = (h, w)
        t = max(2, int(round(0.01 * min(h, w))))
        ring = _ring(frame, t).astype(np.int16)
        med = np.median(ring, axis=0)
        medians.append(med)
        fracs.append(float(np.mean(np.all(np.abs(ring - med) <= BG_PLAIN_TOL, axis=1))))
        n += 1
    if n == 0:
        raise Gate("the video has no decodable frames")
    medians = np.array(medians)
    bg = np.median(medians, axis=0)
    steady = np.all(np.abs(medians - bg) <= BG_PLAIN_TOL, axis=1)
    plain = (np.array(fracs) >= BG_PLAIN_FRAC) & steady
    luma = 0.114 * bg[0] + 0.587 * bg[1] + 0.299 * bg[2]  # BGR
    info = {"bg_bgr": [round(float(v), 1) for v in bg], "bg_luma": round(float(luma), 1),
            "bg_plain_frames": round(float(np.mean(plain)), 4), "frames": n, "shape": shape}
    return bg, info


def background_penalty(info: dict) -> float:
    """A framing defect cannot invalidate independently visible motion or source evidence."""
    brightness = _clip((info["bg_luma"] - BG_LUMA_MAX) / (255.0 - BG_LUMA_MAX))
    uniformity = min(info["bg_plain_frames"], info["plain_outside"])
    uneven = _clip(1.0 - uniformity / BG_PLAIN_FRAC)
    return 0.10 * max(brightness, uneven)


def level_background(frame: np.ndarray, bg: np.ndarray) -> np.ndarray:
    """Remove only an edge-supported linear light gradient for tracking, never for framing credit."""
    h, w = frame.shape[:2]
    # Medians make the estimate insensitive to small parts of the subject near the rim.
    vertical = np.median(frame[-1], axis=0) - np.median(frame[0], axis=0)
    horizontal = np.median(frame[:, -1], axis=0) - np.median(frame[:, 0], axis=0)
    if max(abs(vertical).max(), abs(horizontal).max()) <= BG_PLAIN_TOL:
        return frame
    dy = np.linspace(-.5, .5, h)[:, None] * vertical
    dx = np.linspace(-.5, .5, w)[:, None] * horizontal
    # Reject an edge fit that does not explain most of the border.
    residual = np.concatenate([frame[row] - dx - dy[row] for row in (0, -1)] +
                              [frame[:, col] - dy - dx[col] for col in (0, -1)])
    if np.mean(np.max(abs(residual - bg), axis=1) <= BG_PLAIN_TOL) < BG_PLAIN_FRAC:
        return frame
    return np.clip(frame.astype(np.int16) - np.rint(dy).astype(np.int16)[:, None, :]
                   - np.rint(dx).astype(np.int16), 0, 255).astype(np.uint8)


def foreground(frame: np.ndarray, bg: np.ndarray, k: int, min_area: int) -> tuple[np.ndarray, np.ndarray]:
    """(raw, kept): raw = pixels far from the background; kept = closed raw minus small components."""
    diff = np.abs(frame.astype(np.int16) - bg.astype(np.int16)).max(axis=2)
    raw = (diff > FG_DIFF).astype(np.uint8)
    closed = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(closed, 8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] >= min_area
    return raw, keep[lab].astype(np.uint8)


@dataclass
class Pose:
    center: np.ndarray
    length: float
    thickness: float
    reach: np.ndarray
    root_gap: float
    landmarks: np.ndarray | None = None


def body_pose(crop: np.ndarray, bg: np.ndarray, offset: tuple) -> Pose | None:
    """Find the source's narrow tapered abdomen, with or without the head joined by blur.

    Fit its longitudinal ink profile in both orientations; infer the source's central
    registration point from the axis and length. Measure wing reach on *each* side
    and distance of the nearest wing ink to the joints, in abdomen lengths.
    """
    scale = min(1.0, 960 / max(crop.shape[:2]))
    if scale < 1:
        crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    elif 100 <= max(crop.shape[:2]) < 360:
        scale = 2.
        crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    contrast = cv2.absdiff(crop, np.broadcast_to(bg.astype(np.uint8), crop.shape))
    dist = cv2.cvtColor(contrast, cv2.COLOR_BGR2GRAY)
    peak = float(dist.max())
    span = max(crop.shape[:2])
    profiles = np.array([[1.14, 1.14, .68, 1.20, 1.38, 1.35, 1.18, .92, .64, .31],
                         [.85, 1.28, .94, .87, 1.35, 1.40, 1.25, 1.01, .69, .33]])
    best_error, best = .23, None
    for threshold in (.50, .72, .33):
        mask = (dist > peak * threshold).astype(np.uint8)
        _, labels, stats, centers = cv2.connectedComponentsWithStats(mask)
        for label in np.flatnonzero((stats[:, 4] >= 25) & (stats[:, 4] < .016 * span**2)):
            left, top, width, height, area = stats[label]
            if not label or not .07 * span < math.hypot(width, height) < .45 * span:
                continue
            rows, cols = np.nonzero(labels[top:top+height, left:left+width] == label)
            points = np.column_stack((cols + left, rows + top)) - centers[label]
            variance, axes = np.linalg.eigh(points.T @ points / area)
            if variance[1] <= 0 or variance[0] > .045 * variance[1]:
                continue
            axis = axes[:, 1]
            along = points @ axis
            length = np.ptp(along) + 1
            if area / length < 1.8 or area / length**2 > .155:
                continue
            profile = np.histogram(along, 10, (along.min() - .5, along.max() + .5))[0] * 10 / area
            for sign in (1, -1):
                errors = np.sqrt(np.mean((profiles - profile[::sign])**2, axis=1))
                joined = int(np.argmin(errors))
                unit = length * (197 / 216 if joined else 1)
                direction = axis * sign
                center = centers[label] - direction * unit * (.57 if joined else .61)
                if np.linalg.norm(center - np.array(crop.shape[1::-1]) / 2) > .34 * span:
                    continue
                error = errors[joined] + .12 * abs(.5 - threshold)
                if error < best_error:
                    best_error = error
                    best = center, direction, unit, area / (length * unit)
        if best_error < .12:
            break
    if best is None:
        return None
    center, direction, unit, thickness = best
    rows, cols = np.nonzero(dist > peak * .18)
    if not rows.size:
        return None
    points = (np.column_stack((cols, rows)) - center) / unit
    lateral = points @ np.array([direction[1], -direction[0]])
    axial = points @ direction
    if abs(axial.mean()) > 1.6 or axial.std() > 1.6:
        return None
    reach = np.percentile(lateral, [1, 99]) * [-1, 1]
    if reach.max() > 4. and reach.min() < .45 * reach.max():
        return None
    gap = max(np.min(np.hypot(lateral[side], axial[side] - .25), initial=5.)
              for side in (lateral < -.10, lateral > .10))
    return Pose(center / scale + offset, unit / scale, thickness, reach, float(gap))


def antenna_pose(crop: np.ndarray, bg: np.ndarray, offset: tuple) -> Pose | None:
    """Locate the paired thick tips even when the narrow abdomen merges into the wings.

    In the source their baseline spans about 29% of the wing width and lies
    about 24% of that width ahead of the registration point. Use longitudinal
    extent for scale, so the baseline is free to contract under yaw or squeeze.
    When the wings fold relative to the tips, estimate the registration offset
    from the tips, not the changing length of the projected wings.
    """
    scale = min(1., 84 / max(crop.shape[:2]))
    if scale < 1:
        crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    contrast = cv2.absdiff(crop, np.broadcast_to(bg.astype(np.uint8), crop.shape))
    ink = cv2.cvtColor(contrast, cv2.COLOR_BGR2GRAY)
    peak = float(ink.max())
    points = np.column_stack(np.where(ink > .3 * peak))[:, ::-1].astype(float)
    if len(points) < 60:
        return None
    centroid = points.mean(axis=0)
    span = max(ink.shape)
    best_error, best = .095, None
    for threshold in (.44, .31, .56):
        _, _, stats, centers = cv2.connectedComponentsWithStats((ink > threshold * peak).astype(np.uint8))
        tips = centers[(stats[:, 4] >= 2) & (stats[:, 4] < .006 * span**2)
                       & (stats[:, 2:4].max(axis=1) < .14 * span)]
        tips = tips[np.linalg.norm(tips - centroid, axis=1) < .34 * span]
        if len(tips) > 10:
            continue
        for idx, first in enumerate(tips):
            for second in tips[idx+1:]:
                baseline = second - first
                width = np.linalg.norm(baseline)
                if width < .08 * span:
                    continue
                lateral = baseline / width
                axial = np.array([-lateral[1], lateral[0]])
                midpoint = (first + second) / 2
                if (centroid - midpoint) @ axial < 0:
                    axial, lateral = -axial, -lateral
                along = (points - midpoint) @ axial
                across = (points - midpoint) @ lateral
                size = np.std(along) / .15
                if size <= 0 or not .09 < width / size < .36:
                    continue
                front = along < along.mean()
                if np.mean(across[front]**2) < 1.3 * np.mean(across[~front]**2):
                    continue
                error = abs(along.mean()/size - .19) + abs(across.mean()/size) * .45
                if error >= best_error:
                    continue
                reach = np.percentile(across, [1, 99]) * [-1, 1]
                if reach.min() < .66 * width or not .23 < width / reach.sum() < .55:
                    continue
                unit = .197 * size
                fold = _clip((width / reach.sum() - .30) / .08)
                depth = (1 - fold) * .24 * size + fold * np.clip(.84 * width, .19 * size, .24 * size)
                center = midpoint + depth * axial
                radius = np.hypot(across, along - .29 * size)
                gap = max(np.min(radius[side], initial=size) / unit
                          for side in (across < -.1*unit, across > .1*unit))
                best_error = error
                best = Pose(center / scale + offset, unit / scale, width / unit, reach / unit, gap,
                            np.array([first, second, center]) / scale + offset)
    return best


def track(path: Path, bg: np.ndarray, *, level=False) -> dict:
    """Keep measurements, crop coordinates and a bounded-resolution tracking image."""
    area, spread, cx, cy, seen, inside, cov = [], [], [], [], [], [], []
    boxes, poses, antennas, plain, images = {}, {}, {}, [], []
    flow_scale = 1.
    for i, frame in enumerate(_frames(path)):
        if level:
            frame = level_background(frame, bg)
        h, w = frame.shape[:2]
        flow_scale = min(4., 960 / max(h, w))
        gray = cv2.cvtColor(cv2.absdiff(frame, np.broadcast_to(bg.astype(np.uint8), frame.shape)), cv2.COLOR_BGR2GRAY)
        images.append(cv2.resize(gray, None, fx=flow_scale, fy=flow_scale, interpolation=cv2.INTER_AREA))
        f = min(1.0, WORK_SIDE / min(h, w))
        small = cv2.resize(frame, (max(1, round(w * f)), max(1, round(h * f))), interpolation=cv2.INTER_AREA) if f < 1 else frame
        sh, sw = small.shape[:2]
        k = max(3, int(round(CLOSE_FRAC * min(sh, sw))) | 1)
        min_area = max(4, int(MIN_AREA_FRAC * sh * sw))
        _, kept = foreground(small, bg, k, min_area)
        mom = cv2.moments(kept, binaryImage=True)
        if mom["m00"] <= 0:
            for v in (area, spread, cx, cy):
                v.append(np.nan)
            seen.append(False); inside.append(False); cov.append((np.nan, np.nan, np.nan))
            continue
        ys, xs = np.nonzero(kept)
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        m00 = mom["m00"]
        # spread: sqrt(det) of the silhouette's second-moment matrix, in full-resolution px^2
        det = (mom["mu20"] / m00) * (mom["mu02"] / m00) - (mom["mu11"] / m00) ** 2
        a = m00 / (f * f)
        area.append(a); spread.append(math.sqrt(max(det, 1e-9)) / (f * f))
        cx.append(mom["m10"] / m00 / f); cy.append(mom["m01"] / m00 / f)
        cov.append((mom["mu20"] / m00, mom["mu02"] / m00, mom["mu11"] / m00))
        seen.append(True); inside.append(not (x0 == 0 or y0 == 0 or x1 == sw - 1 or y1 == sh - 1))
        m = 0.08 * max(x1 - x0, y1 - y0) + 2
        bx0, by0 = max(0, int((x0 - m) / f)), max(0, int((y0 - m) / f))
        bx1, by1 = min(w, int((x1 + m + 1) / f) + 1), min(h, int((y1 + m + 1) / f) + 1)
        boxes[i] = (by0, by1, bx0, bx1, max(x1 - x0, y1 - y0) / f)
        outside = (np.abs(small[::4, ::4].astype(np.int16) - bg).max(axis=2) > BG_PLAIN_TOL)
        outside[int(by0*f/4):math.ceil(by1*f/4), int(bx0*f/4):math.ceil(bx1*f/4)] = False
        plain.append(outside.mean() <= 1 - BG_PLAIN_FRAC)
        pose = body_pose(frame[by0:by1, bx0:bx1], bg, (bx0, by0))
        if pose is not None:
            poses[i] = pose
        tips = antenna_pose(frame[by0:by1, bx0:bx1], bg, (bx0, by0))
        if tips is not None:
            antennas[i] = tips
    positions = np.column_stack((cx, cy))
    tip_tracks = follow_tips(images, antennas, boxes, np.array(spread), np.array(cov), positions, flow_scale)
    return {"area": np.array(area, float), "spread": np.array(spread, float),
            "cov": np.array(cov, float), "cx": np.array(cx, float), "cy": np.array(cy, float),
            "seen": np.array(seen), "inside": np.array(inside), "boxes": boxes,
            "poses": reliable_poses(poses, positions), "antennas": reliable_poses(antennas, positions),
            "tip_tracks": tip_tracks,
            "plain_outside": float(np.mean(plain)) if plain else 1.}


def follow_tips(images, candidates, boxes, spread, cov, positions, scale):
    """Follow the same tip pair from open poses in both directions.

    Reject lost or inconsistent correspondences rather than selecting new fragments
    in a folded silhouette. Normalize wing reach by this independent baseline,
    not by longitudinal silhouette variance, which also changes during a fold.
    These coordinates assess relative folding only, not the flight trajectory.
    """
    openness = _smooth(_fill(wing_openness(spread, cov)), 3)
    extrema_list, _ = extrema(openness, FOLD_MIN)
    dips = [idx for idx, kind in extrema_list if kind == -1]
    bounds = [0, *dips, len(images)-1]
    seeds = set()
    for start, stop in zip(bounds, bounds[1:]):
        choices = [idx for idx in candidates if start <= idx <= stop and
                   openness[idx] >= openness[start:stop+1].max() - .15]
        if choices:
            seeds.update((min(choices), max(choices), max(choices, key=lambda idx: spread[idx])))
    result, distances = {}, {}
    for seed in sorted(seeds):
        landmarks = candidates[seed].landmarks
        if landmarks is None:
            continue
        baseline = np.linalg.norm(landmarks[0]-landmarks[1]) * scale
        radius = max(3, round(.16 * baseline))
        locations = []
        for location in landmarks[:2] * scale:
            mask = np.zeros(images[seed].shape, np.uint8)
            cv2.circle(mask, tuple(np.rint(location).astype(int)), radius, 255, -1)
            features = cv2.goodFeaturesToTrack(images[seed], 20, .05, 2, mask=mask)
            if features is None:
                break
            features = features.reshape(-1, 2)
            choice = np.argmin(np.linalg.norm(features-location, axis=1))
            locations.append(features[choice])
        if len(locations) != 2 or np.linalg.norm(locations[0]-locations[1]) < 2:
            continue
        initial = np.float32(locations).reshape(-1, 1, 2)
        radius = max(2, round(.065*baseline))
        templates = [cv2.getRectSubPix(images[seed], (2*radius+1, 2*radius+1), location)
                     for location in initial[:, 0]]
        for direction in (-1, 1):
            points = initial.copy()
            previous = seed
            velocity = None
            missing = 0
            for idx in range(seed, len(images) if direction == 1 else -1, direction):
                if idx not in boxes:
                    break
                if idx != seed:
                    delta = (positions[idx]-positions[previous])*scale if velocity is None else velocity
                    basis = pair_transform(initial[:, 0], points[:, 0])
                    singular = np.linalg.svd(basis, compute_uv=False)
                    if singular.min() < .12 or singular.max() > 3:
                        break
                    extent = max(2, math.ceil(radius * singular.max()))
                    affine = np.column_stack((basis, np.full(2, extent)-basis @ [radius, radius]))
                    search_radius = max(4, round(baseline*.22))
                    matches = []
                    for template, prediction in zip(templates, (points+delta)[:, 0]):
                        template = cv2.warpAffine(template, affine, (2*extent+1, 2*extent+1))
                        if template.std() < 1.:
                            break
                        search = cv2.getRectSubPix(images[idx], (2*(extent+search_radius)+1,)*2, prediction)
                        response = cv2.matchTemplate(search, template, cv2.TM_CCOEFF_NORMED)
                        _, confidence, _, location = cv2.minMaxLoc(response)
                        if confidence < .70:
                            break
                        matches.append(prediction + location - search_radius)
                    if len(matches) != 2:
                        missing += 1
                        if missing > max(3, len(images)//12):
                            break
                        delta = (positions[idx]-positions[previous])*scale
                        points += np.float32(delta)
                        previous = idx
                        continue
                    missing = 0
                    new = np.float32(matches).reshape(-1, 1, 2)
                    velocity, points = new-points, new
                first, second = points[:, 0] / scale
                lateral = second-first
                width = np.linalg.norm(lateral)
                if width < 2/scale:
                    break
                lateral /= width
                axial = np.array([-lateral[1], lateral[0]])
                midpoint = (first+second)/2
                basis = pair_transform(initial[:, 0], points[:, 0])
                center = midpoint + basis @ (landmarks[2] - initial[:, 0].mean(axis=0)/scale)
                length = .6 * width
                if (center-midpoint) @ axial < 0:
                    axial, lateral = -axial, -lateral
                top, bottom, left, right, _ = boxes[idx]
                crop = images[idx][round(top*scale):round(bottom*scale), round(left*scale):round(right*scale)]
                rows, cols = np.where(crop > max(1, float(crop.max())*.25))
                if not rows.size:
                    previous = idx
                    continue
                pixels = (np.column_stack((cols, rows)) + [round(left*scale), round(top*scale)])/scale-center
                across = pixels @ lateral / length
                along = pixels @ axial / length
                reach = np.percentile(across, [1, 99]) * [-1, 1]
                gap = max(np.min(np.hypot(across[side], along[side]-.25), initial=5.)
                          for side in (across < -.10, across > .10))
                if abs(idx-seed) < distances.get(idx, float('inf')):
                    distances[idx] = abs(idx-seed)
                    result[idx] = Pose(center, length, width/length, reach, gap, points[:, 0]/scale)
                previous = idx
    return result


def pair_transform(source, target):
    """Similarity transform determined by two identified landmarks."""
    before = source[1]-source[0]
    after = target[1]-target[0]
    basis = np.array([[before[0], -before[1]], [before[1], before[0]]])
    mapped = np.array([[after[0], -after[1]], [after[1], after[0]]])
    return mapped @ np.linalg.inv(basis)


def reliable_poses(poses: dict, positions: np.ndarray) -> dict:
    reliable = {}
    for idx, pose in poses.items():
        lengths = [poses[other].length for other in range(idx-12, idx+13) if other in poses]
        if not .65 < pose.length / np.median(lengths) < 1.55:
            continue
        offset = pose.center - positions[idx]
        nearby = [poses[other].center - positions[other]
                  for other in range(idx-5, idx+6) if other in poses]
        if np.linalg.norm(offset - np.median(nearby, axis=0)) > .6 * pose.length:
            continue
        for neighbor in (idx-2, idx-1, idx+1, idx+2):
            other = poses.get(neighbor)
            if other is None or not .8 < other.length / pose.length < 1.25:
                continue
            if np.linalg.norm(other.center - positions[neighbor] - offset) < .40 * pose.length:
                reliable[idx] = pose
                break
    return reliable


# ---------------------------------------------------------------- flaps and path

def _fill(v: np.ndarray) -> np.ndarray:
    v = v.astype(float).copy()
    ok = np.isfinite(v)
    if not ok.any():
        return np.zeros_like(v)
    idx = np.arange(v.size)
    v[~ok] = np.interp(idx[~ok], idx[ok], v[ok])
    return v


def _smooth(v: np.ndarray, win: int) -> np.ndarray:
    win = max(1, int(win))
    if win <= 1 or v.size < win:
        return v.copy()
    pad = np.pad(v, (win // 2, win - 1 - win // 2), mode="edge")
    return np.convolve(pad, np.ones(win) / win, mode="valid")


def extrema(v: np.ndarray, h: float) -> tuple[list[tuple[int, int]], tuple[int, int] | None]:
    """Hysteresis extrema of v: (confirmed, pending). An extreme is confirmed once v has moved
    back from it by at least h; kind +1 is a maximum, -1 a minimum. pending is the extreme the
    signal is still moving toward when it ends (None before any move of h)."""
    out: list[tuple[int, int]] = []
    direction, ext = 0, 0
    for i in range(1, v.size):
        if direction == 0:
            hi, lo = int(np.argmax(v[: i + 1])), int(np.argmin(v[: i + 1]))
            if v[i] - v[lo] >= h and lo < i:
                direction, ext = 1, i
                if v[0] - v[lo] >= h:  # the clip moved into this low by h too: a full reversal
                    out.append((lo, -1))
            elif v[hi] - v[i] >= h and hi < i:
                direction, ext = -1, i
                if v[hi] - v[0] >= h:
                    out.append((hi, 1))
            continue
        if direction == 1:
            if v[i] > v[ext]:
                ext = i
            elif v[ext] - v[i] >= h:
                out.append((ext, 1)); direction, ext = -1, i
        else:
            if v[i] < v[ext]:
                ext = i
            elif v[i] - v[ext] >= h:
                out.append((ext, -1)); direction, ext = 1, i
    pending = (ext, direction) if direction else None
    return out, pending


def wing_openness(spread: np.ndarray, cov: np.ndarray) -> np.ndarray:
    """Per frame, log(variance along the wingspan / variance across it): the silhouette's extent
    along its own wingspan, free of size and of rotation. The wingspan is picked again in every
    open stretch: between neighbouring minima of the silhouette's spread (hysteresis
    ln(1/ANCHOR_RATIO)) it is the long axis of the largest frame, and each frame is measured from
    the nearest such frame, the axis followed frame by frame from there: it moves to the nearest principal axis only when
    the silhouette is clearly elongated (log eigenvalue ratio > AXIS_ROUND) and by at most
    AXIS_STEP degrees per frame since it last moved, up to AXIS_STEP_MAX, so the axes of a nearly
    round, folding silhouette are ignored and a butterfly that turns during a fold starts the
    next open stretch with its new wingspan."""
    n = len(cov)
    out = np.full(n, np.nan)
    ok = [i for i in range(n) if np.all(np.isfinite(cov[i]))]
    if not ok:
        return out
    mats = {i: np.array([[cov[i][0], cov[i][2]], [cov[i][2], cov[i][1]]], float) for i in ok}
    s0 = _fill(spread)
    la = np.log(np.maximum(_smooth(s0, 3), 1.0))
    ext, pending = extrema(la, math.log(1.0 / ANCHOR_RATIO))
    lows = [i for i, kind in ext if kind == -1] + ([pending[0]] if pending and pending[1] == -1 else [])
    bounds = [0] + lows + [n - 1]
    anchors = set()
    for lo, hi in zip(bounds, bounds[1:]):
        inside = [i for i in ok if lo <= i <= hi]
        if inside:
            anchors.add(max(inside, key=lambda i: s0[i]))
    anchors = sorted(anchors)

    def follow(anchor, frames):
        u = np.linalg.eigh(mats[anchor])[1][:, 1]
        idle = 1
        for i in frames:
            if i not in mats:
                idle += 1
                continue
            m = mats[i]
            w, v = np.linalg.eigh(m)
            moved = False
            if w[0] > 0 and math.log(w[1] / w[0]) > AXIS_ROUND:
                cand = v[:, 0] if abs(float(v[:, 0] @ u)) > abs(float(v[:, 1] @ u)) else v[:, 1]
                if abs(float(cand @ u)) >= math.cos(math.radians(min(AXIS_STEP * idle, AXIS_STEP_MAX))):
                    u = cand if float(cand @ u) >= 0 else -cand
                    moved = True
            idle = 1 if moved else idle + 1
            along = float(u @ m @ u)
            across = float(np.trace(m)) - along
            if along > 0 and across > 0:
                out[i] = math.log(along / across)

    follow(anchors[0], range(anchors[0], -1, -1))
    for a, b in zip(anchors, anchors[1:]):
        mid = (a + b) // 2
        follow(a, range(a, mid + 1))
        follow(b, range(b, mid, -1))
    follow(anchors[-1], range(anchors[-1], n))
    return out


def local_open(poses: dict, op: np.ndarray, lo: int, hi: int) -> list[Pose]:
    level = float(op[lo:hi+1].max())
    return [poses[idx] for idx in range(lo, hi+1) if idx in poses and op[idx] >= level - .12]


def articulation(poses: dict, op: np.ndarray, lo: int, dip: int, hi: int) -> dict:
    """Check each wing against the same body landmark throughout a dip.

    Intermediate poses matter: at full closure wing ink can obscure the abdomen.
    Normalize the half-spans and abdomen width or antenna spacing to cancel zoom.
    """
    left = lo + int(np.argmax(op[lo:dip+1]))
    right = dip + int(np.argmax(op[dip:hi+1]))
    opened = local_open(poses, op, lo, hi)
    result = {"frame": dip, "status": "unresolved", "samples": 0}
    if not opened:
        return result
    width = np.median([pose.thickness for pose in opened])
    reach = np.median([pose.reach for pose in opened], axis=0)
    samples = []
    for idx in range(left, right+1):
        pose = poses.get(idx)
        if pose is None or op[idx] > op[lo:hi+1].max() - .45:
            continue
        wings = pose.reach / np.maximum(reach, .1)
        if wings.mean() < .84:
            samples.append([pose.thickness / width, *wings, pose.root_gap])
    if len(samples) < 2:
        return result
    body, first, second, gap = np.median(samples, axis=0)
    if body < .82 and body < (first + second) / 2 + .15:
        status = "whole_object"
    elif gap > .50 or np.median([pose.root_gap for pose in opened]) > .50:
        status = "detached"
    elif max(first, second) > .92:
        status = "one_sided"
    else:
        status = "relative_fold"
    return dict(result, status=status, samples=len(samples), body_ratio=round(float(body), 3),
                wing_ratios=[round(float(first), 3), round(float(second), 3)], root_gap=round(float(gap), 3))


def open_in_projection(endpoint: Pose | None, opened: list[Pose]) -> bool:
    """An open butterfly viewed obliquely foreshortens the body and wings together."""
    if endpoint is None or not opened:
        return False
    width = endpoint.thickness / np.median([pose.thickness for pose in opened])
    wings = endpoint.reach.sum() / max(.1, np.median([pose.reach.sum() for pose in opened]))
    return bool(width < .94 and abs(wings - width) < .075)


def flaps(spread: np.ndarray, fps: float, cov: np.ndarray, poses: dict | None = None,
          antennas: dict | None = None, tip_tracks: dict | None = None) -> dict:
    """Wing closures from the wing openness (wing_openness, size-free and rotation-free): a
    closure is a minimum at least FOLD_MIN below the openness before it and rising as much after
    it (hysteresis). A uniform size pulse leaves the openness unchanged and a squash across the
    wingspan raises it, so neither is a closure. Check relative motion where the body resolves.
    The first and last frames are open when their openness is within
    OPEN_TOL of the most open frame up to the second closure (from the second-to-last), which
    needs no size, so a butterfly flying in from the distance or away still starts and ends open.
    closure_ratio is each closure's spread against the open spread around it (for amplitude)."""
    op = _smooth(_fill(wing_openness(spread, cov)), 3)
    la = np.log(np.maximum(_smooth(_fill(spread), 3), 1.0))
    ext, pending = extrema(op, FOLD_MIN)
    lows = [i for i, kind in ext if kind == -1]
    ended_closed = pending is not None and pending[1] == -1
    if ended_closed:
        lows.append(pending[0])
    # a fold also shrinks the silhouette: a dip whose spread stays within SIZE_DROP_MAX of the
    # largest spread between its neighbouring dips (a squash across the wingspan, read backwards)
    # is no closure
    bounds = [0] + lows + [op.size - 1]
    lows = [i for j, i in enumerate(lows)
            if math.exp(la[i] - la[bounds[j]: bounds[j + 2] + 1].max()) <= SIZE_DROP_MAX]
    endpoint_landmarks = (('abdomen', poses or {}), ('antennae', antennas or {}))
    landmarks = endpoint_landmarks
    if tip_tracks is not None:
        landmarks = (('tracked_tips', tip_tracks), ('abdomen', poses or {}))
    edges = [0] + lows + [op.size - 1]
    checks = []
    for idx, dip in enumerate(lows):
        for landmark, anchors in landmarks:
            check = articulation(anchors, op, edges[idx], dip, edges[idx+2])
            if landmark == 'tracked_tips':
                check['normalization'] = 'tip_baseline'
                check.pop('body_ratio', None)
            if check['status'] != 'unresolved':
                check['landmark'] = landmark
                break
        checks.append(check)
    lows = [check['frame'] for check in checks if check['status'] == 'relative_fold']
    edges = [0] + lows + [op.size - 1]
    start_limit = edges[2] if len(edges) > 3 else op.size - 1
    end_limit = edges[-3] if len(edges) > 3 else 0
    start_level = float(op[:start_limit+1].max())
    end_level = float(op[end_limit:].max())
    def projected(idx, lo, hi):
        for _, anchors in endpoint_landmarks:
            opened = local_open(anchors, op, lo, hi)
            if idx in anchors and opened:
                return open_in_projection(anchors[idx], opened)
        return False

    starts_open = bool(op[0] >= start_level - OPEN_TOL or projected(0, 0, start_limit))
    ends_open = bool((not ended_closed and op[-1] >= end_level - OPEN_TOL) or
                     projected(op.size-1, end_limit, op.size-1))
    ratios, folds = [], []
    for j, i in enumerate(lows):
        lo, hi = edges[j], edges[j + 2]
        folds.append(round(max(float(op[lo: i + 1].max()), float(op[i: hi + 1].max())) - float(op[i]), 3))
        ratios.append(float(math.exp(la[i] - la[lo: hi + 1].max())))
    return {"closures": lows, "closure_ratio": [round(v, 3) for v in ratios], "fold": folds,
            "articulation": checks,
            "start_openness_gap": round(start_level - float(op[0]), 3),
            "end_openness_gap": round(end_level - float(op[-1]), 3),
            "starts_open": starts_open, "ends_open": ends_open}


def turns(y: np.ndarray, h: float) -> list[int]:
    """Reversals of y that move back by at least h, wherever they are in the clip."""
    return [i for i, _ in extrema(y, h)[0]]


def corners(points: np.ndarray, measured: np.ndarray, fps: float) -> list[int]:
    """Compare a sustained broken velocity vector with continuous cubic motion.

    A corner must fit two linear segments substantially better than a smooth
    curve over the same window. Do not treat interpolation as observed velocity.
    """
    def sustained(idx, radius):
        window = slice(idx-radius, idx+radius+1)
        valid = measured[window]
        if valid.mean() < .75:
            return False
        times = np.arange(-radius, radius+1)[valid] / radius
        linear = np.column_stack((np.ones_like(times), times, np.abs(times)))
        cubic = np.vander(times, 4)
        observed = points[window][valid]
        fit = np.linalg.lstsq(linear, observed, rcond=None)[0]
        change = np.linalg.norm(2 * fit[-1]) * fps / radius
        if change < .09:
            return False
        curve = np.linalg.lstsq(cubic, observed, rcond=None)[0]
        return np.linalg.norm(linear @ fit - observed) < .8 * np.linalg.norm(cubic @ curve - observed)

    near, far = round(.23 * fps), round(.37 * fps)
    found = []
    for idx in range(far, len(points)-far):
        if (not found or idx - found[-1] >= near) and sustained(idx, near) and sustained(idx, far):
            found.append(idx)
    return found


def path(cx: np.ndarray, cy: np.ndarray, w: int, h: int, fps: float, poses: dict | None = None,
         antennas: dict | None = None) -> dict:
    points = np.column_stack((_fill(cx), _fill(cy)))
    measured = np.isfinite(cx)
    raw_steps = np.linalg.norm(np.diff(points, axis=0), axis=1) / max(w, h)
    track_name = 'coordinates' if poses is None else 'unresolved'
    anchors = []
    for name, landmarks in (('body', poses), ('antennae', antennas)):
        if not landmarks or len(landmarks) < .32 * len(points):
            continue
        if np.diff([-1, *sorted(landmarks), len(points)]).max() >= fps:
            continue
        track_name, anchors = name, sorted(landmarks)
        points[anchors] = [landmarks[idx].center for idx in anchors]
        measured = np.zeros(len(points), bool)
        measured[anchors] = True
        points[~measured] = np.nan
        points = np.column_stack([_fill(column) for column in points.T])
        break
    if track_name == 'unresolved':
        points[:] = 0
        measured[:] = False
    steps = np.linalg.norm(np.diff(points, axis=0), axis=1) / max(w, h)
    missing = ~measured[1:] | ~measured[:-1]
    steps[missing] = np.maximum(steps[missing], raw_steps[missing])
    normalized = points / [w, h]
    xs, ys = normalized.T
    corner_frames = corners(normalized, measured, fps)
    return {"turns": turns(ys, TURN_HYSTERESIS - .001),
            "y_range": float(np.ptp(ys)), "x_travel": float(np.ptp(xs)),
            "track": track_name, "body_frames": len(poses or {}), "antenna_frames": len(antennas or {}),
            "corners": corner_frames, "max_step": float(steps.max(initial=0))}


def path_credit(motion: dict) -> float:
    smooth = _clip(1 - max(0.0, motion['max_step'] - JUMP_OK) / JUMP_SPAN)
    if motion['y_range'] < Y_RANGE_MIN or motion['x_travel'] < X_TRAVEL_MIN or smooth <= 0:
        return 0.
    return (.45 * _clip(len(motion['turns']) / 2) + .35 * _clip(motion['y_range'] / Y_RANGE_FULL)
            + (0. if motion['corners'] else .20 * smooth))


# ---------------------------------------------------------------- artwork

def _moments(mask: np.ndarray):
    m = cv2.moments(mask, binaryImage=True)
    if m["m00"] <= 0:
        return None
    cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
    theta = 0.5 * math.atan2(2 * m["mu11"], m["mu20"] - m["mu02"])
    return cx, cy, theta, m["m00"]


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    u = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / u) if u else 0.0


def _ink_candidates(crop: np.ndarray, fg: np.ndarray) -> list[tuple[str, np.ndarray]]:
    cands = [("foreground", fg)]
    pix = crop[fg > 0]
    if pix.shape[0] >= 50:
        lab = cv2.cvtColor(pix.reshape(-1, 1, 3), cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5)
        sample = lab if lab.shape[0] <= 20000 else lab[np.random.default_rng(0).choice(lab.shape[0], 20000, replace=False)]
        _, _, centers = cv2.kmeans(sample, 2, None, crit, 3, cv2.KMEANS_PP_CENTERS)
        if np.linalg.norm(centers[0] - centers[1]) >= 40:
            full = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).astype(np.float32)
            d0 = np.linalg.norm(full - centers[0], axis=2)
            d1 = np.linalg.norm(full - centers[1], axis=2)
            c0 = ((d0 <= d1) & (fg > 0)).astype(np.uint8)
            c1 = ((d1 < d0) & (fg > 0)).astype(np.uint8)
            for name, c in (("cluster0", c0), ("cluster1", c1)):
                if c.sum() >= 0.05 * fg.sum():
                    cands.append((name, c))
    return cands


def _align(fv: np.ndarray, fs: np.ndarray) -> tuple[np.ndarray, float]:
    """Homography (source -> canvas) that best overlays the source outline fs on the canvas outline fv."""
    mv, ms = _moments(fv), _moments(fs)
    if mv is None or ms is None:
        return np.eye(3), 0.0
    scale = math.sqrt(mv[3] / ms[3])
    best = (np.eye(3), -1.0)
    blur_v = cv2.GaussianBlur(fv.astype(np.float32), (0, 0), 3)
    for extra in (0.0, math.pi, math.pi / 2, -math.pi / 2):
        ang = mv[2] - ms[2] + extra
        c, s = math.cos(ang) * scale, math.sin(ang) * scale
        init = np.array([[c, -s, mv[0] - (c * ms[0] - s * ms[1])],
                         [s, c, mv[1] - (s * ms[0] + c * ms[1])], [0, 0, 1]], np.float64)
        H = init
        warped = cv2.warpPerspective(fs.astype(np.float32), init, fv.shape[::-1], flags=cv2.INTER_LINEAR)
        try:
            for motion in (cv2.MOTION_AFFINE, cv2.MOTION_HOMOGRAPHY):
                warp = np.eye(3, dtype=np.float32) if motion == cv2.MOTION_HOMOGRAPHY else np.eye(2, 3, dtype=np.float32)
                _, warp = cv2.findTransformECC(blur_v, cv2.GaussianBlur(warped, (0, 0), 3), warp, motion,
                                               (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-4), None, 5)
                W3 = np.vstack([warp, [0, 0, 1]]) if warp.shape[0] == 2 else warp.astype(np.float64)
                # ECC maps canvas -> warped-source coordinates; invert to move the source onto the canvas.
                H = np.linalg.inv(W3.astype(np.float64)) @ H
                warped = cv2.warpPerspective(fs.astype(np.float32), H, fv.shape[::-1], flags=cv2.INTER_LINEAR)
        except cv2.error:
            pass
        iou = _iou(fv > 0, warped > 0.5)
        if iou > best[1]:
            best = (H, iou)
    return best


def _one_candidate(crop: np.ndarray, bg: np.ndarray, S: np.ndarray, F: np.ndarray) -> dict | None:
    """Artwork evidence on one frame crop. Up to three silhouettes are tried: the fixed colour
    distance, an Otsu split of the distance inside it, and the midpoint between that split and the
    99th percentile; the higher two drop a glow or bloom around and inside the butterfly."""
    h, w = crop.shape[:2]
    f = CANVAS / max(h, w)
    size = (max(8, int(round(w * f))), max(8, int(round(h * f))))
    crop_c = cv2.resize(crop, size, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_LINEAR)
    dist = np.abs(crop_c.astype(np.int16) - bg.astype(np.int16)).max(axis=2).astype(np.uint8)
    k = max(3, int(round(0.03 * CANVAS)) | 1)
    ell = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    thresholds = [FG_DIFF]
    inside = dist[dist > FG_DIFF]
    if inside.size >= 50:
        otsu, _ = cv2.threshold(inside.reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        if otsu > FG_DIFF + 10:
            thresholds.append(int(otsu))
            high = int((otsu + np.percentile(inside, 99)) / 2)
            if high > otsu + 10:
                thresholds.append(high)
    best = None
    for thr in thresholds:
        raw_c = (dist > thr).astype(np.uint8)
        closed = cv2.morphologyEx(raw_c, cv2.MORPH_CLOSE, ell)
        n, lab, st, _ = cv2.connectedComponentsWithStats(closed, 8)
        keep = np.zeros(n, bool)
        keep[1:] = st[1:, cv2.CC_STAT_AREA] >= int(0.002 * size[0] * size[1])
        kept_c = keep[lab].astype(np.uint8)
        if kept_c.sum() < 50:
            continue
        raw_c = raw_c * kept_c
        hull = cv2.convexHull(cv2.findNonZero(kept_c))
        solidity = float(kept_c.sum() / max(1.0, cv2.contourArea(hull)))
        fv = fill_outline(kept_c)
        H, outline_iou = _align(fv, F)
        Sw = cv2.warpPerspective(S.astype(np.float32), H, size, flags=cv2.INTER_LINEAR) > 0.5
        Fw = cv2.warpPerspective(F.astype(np.float32), H, size, flags=cv2.INTER_LINEAR) > 0.5
        for name, ink in _ink_candidates(crop_c, raw_c):
            iS, iF = _iou(ink > 0, Sw), _iou(ink > 0, Fw)
            if best is None or iS - iF > best["margin"]:
                best = {"margin": iS - iF, "solidity": solidity, "outline_iou": outline_iou,
                        "ink": f"{name}@{thr}", "iou_ink_S": iS, "iou_ink_F": iF}
    return best


def opening_frames(tr: dict, closures: list[int]) -> dict[int, int]:
    """Sample distinct openings, even on approach where the largest frames cluster."""
    visible = np.flatnonzero(tr['seen'])
    openness = _fill(wing_openness(tr['spread'], tr['cov']))
    splits = closures or [len(openness)//3, 2*len(openness)//3]
    groups = np.split(visible, np.searchsorted(visible, splits))
    selected = {}
    for group, indices in enumerate(groups):
        if not indices.size:
            continue
        largest = indices[np.argmax(tr['area'][indices])]
        peak = indices[np.argmax(openness[indices])]
        middle = indices[len(indices)//2]
        if group == 0:
            middle = indices[0]
        elif group == len(groups)-1:
            middle = indices[-1]
        if closures and indices.size > 2 and len(groups) <= 10:
            selected[int(middle)] = group
        # Subpixel resampling can erase a fine mark in one frame of a small opening.
        # Look within two frames of that same peak, never in a different opening.
        if tr["boxes"][int(peak)][-1] < PATTERN_SPAN:
            for near in indices[np.abs(indices - peak) <= 2]:
                if openness[near] >= .90 * openness[peak]:
                    selected[int(near)] = group
        selected[int(peak)] = group
        selected[int(largest)] = group
    selected[int(visible[0])] = 0
    selected[int(visible[-1])] = len(groups)-1
    return selected


def artwork(video: Path, tr: dict, closures: list[int], bg: np.ndarray, S: np.ndarray, F: np.ndarray) -> dict:
    """Require identifiable source somewhere; award pattern credit across openings."""
    best = {"margin": -1.0, "solidity": 1.0, "outline_iou": 0.0, "frame": None, "ink": None,
            "iou_ink_S": 0.0, "iou_ink_F": 0.0, "span_px": 0.0, "size_factor": 1., "errors": []}
    selected = opening_frames(tr, closures)
    openings = {group: {'frame': None, 'normalized_margin': -1., 'credit': 0.} for group in selected.values()}
    for idx, frame in enumerate(_frames(video)):
        if idx not in selected:
            continue
        opening = openings[selected[idx]]
        if opening['credit'] == 1.:
            continue
        top, bottom, left, right, span = tr['boxes'][idx]
        if tr.get("level"):
            frame = level_background(frame, bg)
        crop = frame[top:bottom, left:right]
        try:
            res = _one_candidate(crop, bg, S, F)
        except (cv2.error, ValueError, np.linalg.LinAlgError) as exc:
            best["errors"].append(f"frame {idx}: {type(exc).__name__}: {str(exc)[:120]}")
            continue
        if res is None:
            continue
        factor = min(1., max(1., span) / PATTERN_SPAN)
        margin = res['margin'] / factor
        cutout = res['solidity'] <= SOLIDITY_MAX
        if (cutout, margin) > (best['solidity'] <= SOLIDITY_MAX, best['margin'] / best['size_factor']):
            best.update(res, frame=idx, span_px=float(span), size_factor=factor)
        if cutout and margin > opening['normalized_margin']:
            credit = _clip((margin - PATTERN_GATE) / (PATTERN_FULL - PATTERN_GATE))
            opening.update(frame=idx, normalized_margin=round(float(margin), 4), credit=credit)
    best['openings'] = [openings[group] for group in sorted(openings)]
    best['credit'] = float(np.mean([opening['credit'] for opening in best['openings']]))
    return best


# ---------------------------------------------------------------- scoring

def _clip(v: float) -> float:
    return float(max(0.0, min(1.0, v)))


def score(video: Path, source: Path) -> Result:
    metrics: dict = {}
    try:
        if not video.is_file():
            raise Gate("output.mp4 is missing")
        if video.stat().st_size == 0:
            raise Gate("output.mp4 is empty")
        info = probe(video)
        metrics["probe"] = info
        fmt = set(info["format_name"].split(","))
        if not ({"mp4", "mov"} & fmt):
            raise Gate(f"container is {info['format_name']!r}, not MP4")
        if info["codec_name"] != "h264":
            raise Gate(f"video codec is {info['codec_name']!r}, not H.264")
        fps = info["fps"]
        if fps <= 0:
            raise Gate("the video has no frame rate")
        bg, bginfo = background(video)
        metrics["background"] = bginfo
        n = bginfo["frames"]
        dur = n / fps
        metrics["duration_s"] = round(dur, 4)
        # v1.1's timing credit on the decoded frame count, with 30000/1001 read as 30
        fps_err = 0.0 if abs(fps - 30.0) <= FPS_TOL else abs(fps - 30.0)
        timing = _clip(1 - fps_err / 6.0) * _clip(min((dur - 3.5) / 0.5, (6.0 - dur) / 0.5, 1.0))
        metrics["timing"] = round(timing, 4)
        if timing <= 0.0:
            raise Gate(f"frame rate {fps:.3f} fps or duration {dur:.3f} s ({n} frames) outside the accepted range")
        tr = track(video, bg, level=bginfo["bg_plain_frames"] < BG_PLAIN_FRAC)
        tr["level"] = bginfo["bg_plain_frames"] < BG_PLAIN_FRAC
        h, w = bginfo["shape"]
        seen = float(np.mean(tr["inside"])) if tr["inside"].size else 0.0
        metrics["seen_fraction"] = round(seen, 4)
        metrics["any_foreground_fraction"] = round(float(np.mean(tr["seen"])), 4)
        visible = float(np.mean(tr["seen"])) if tr["seen"].size else 0.0
        if visible < DETECT_MIN:
            raise Gate(f"no butterfly is visible against the background in {1 - visible:.0%} of frames")
        if seen < DETECT_MIN:
            raise Gate(f"the butterfly touches or leaves the frame edge in {1 - seen:.0%} of frames")
        bginfo['plain_outside'] = tr['plain_outside']
        fl = flaps(tr["spread"], fps, tr["cov"], tr['poses'], tr['antennas'], tr['tip_tracks'])
        pa = path(tr["cx"], tr["cy"], w, h, fps, tr['poses'], tr['antennas'])
        S, F = source_masks(source)
        art = artwork(video, tr, fl['closures'], bg, S, F)
        metrics.update(flaps=fl, path={k: (round(v, 4) if isinstance(v, float) else v) for k, v in pa.items()},
                       artwork={k: (round(v, 4) if isinstance(v, float) else v) for k, v in art.items()})
        if art["solidity"] > SOLIDITY_MAX:
            raise Gate(f"the butterfly is not cut out of its background (solidity {art['solidity']:.2f})")
        gate_m = PATTERN_GATE * art["size_factor"]
        if art["margin"] < gate_m:
            raise Gate(f"the source artwork's pattern is not recognisable (margin {art['margin']:.3f} < {gate_m:.3f})")
    except Gate as g:
        return Result(0.0, str(g), "gate", {}, metrics)

    # v1.1's cycle credit on the corrected count: a clip that starts or ends mid-fold carries half
    # a cycle of deviation at that end
    deviation = abs(len(fl["closures"]) - 4) + 0.5 * (not fl["starts_open"]) + 0.5 * (not fl["ends_open"])
    cycle = _clip(1 - deviation / 2)
    amp = _clip((1 - float(np.median(fl["closure_ratio"])) - 0.05) / 0.12) if fl["closure_ratio"] else 0.0
    wing = 0.65 * cycle + 0.35 * amp
    metrics["cycle_deviation"] = deviation
    path_c = path_credit(pa)
    comps = {"timing": timing, "detection": _clip((seen - DETECT_MIN) / (1 - DETECT_MIN)), "wing_flap": wing,
             "path": path_c, "source_artwork": art['credit']}
    reward = (0.20 * comps["timing"] + 0.15 * comps["detection"] + 0.30 * comps["wing_flap"]
              + 0.25 * comps["path"] + 0.10 * comps["source_artwork"])
    reasons = []
    metrics['uncapped_reward'] = round(reward, 6)
    if any(check['status'] == 'unresolved' for check in fl['articulation']):
        reasons.append('narrowings without visible relative wing motion were not counted')
    if pa['track'] == 'unresolved':
        reasons.append('insufficient body detail to measure flight')
    if pa['corners']:
        reasons.append(f"abrupt velocity change near frames {pa['corners']}")
    if art['credit'] < 1:
        reasons.append('source pattern not consistently resolved across openings')
    if wing < 0.65:
        reward = min(reward, 0.55)
        reasons.append(f"wing flap {wing:.2f} < 0.65 ({len(fl['closures'])} closures, starts open {fl['starts_open']}, ends open {fl['ends_open']})")
    if path_c < 0.65:
        reward = min(reward, 0.55)
        reasons.append(f"path {path_c:.2f} < 0.65 (turns {len(pa['turns'])}, y range {pa['y_range']:.3f}, x travel {pa['x_travel']:.3f}, max step {pa['max_step']:.3f})")
    penalty = background_penalty(bginfo)
    metrics["background"]["penalty_fraction"] = round(penalty, 6)
    if penalty:
        reasons.append(f"background brightness or uniformity reduced earned credit by {penalty:.2%}")
    reward = _clip(reward) * (1.0 - penalty)
    return Result(round(reward, 6), "; ".join(reasons) or "all components scored", None,
                  {k: round(v, 4) for k, v in comps.items()}, metrics)


if __name__ == "__main__":
    import sys
    res = score(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps({"reward": res.reward, "reason": res.reason, "gate": res.gate,
                      "components": res.components, "metrics": res.metrics}, default=str))
