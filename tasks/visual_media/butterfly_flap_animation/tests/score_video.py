"""Scorer for visual_media/butterfly_flap_animation, rebuilt from v1.1's scripts/score_outputs.py (2e91edd).

v1.1's five components, weights and cap are kept: timing 0.20, detection 0.15, wing flap 0.30,
path 0.25, source artwork 0.10; a wing-flap or path component below 0.65 caps the reward at 0.55.
What each component measures changed. Every threshold is relative to the frame or
to the butterfly, so any resolution works; frames are analysed on a copy whose shorter side is at
most WORK_SIDE px.

Gates (reward 0, with the reason):
- the file is missing, empty, not an MP4/MOV container (ffprobe format_name holds neither "mp4"
  nor "mov"), its first video stream is not H.264, or it cannot be decoded;
- timing credit (below) of 0: a frame rate of 24 fps or less or 36 or more, or a duration of
  3.5 s or less or 6.0 s or more, as v1.1's timing gate;
- background: the median colour of a border ring (1% of the shorter side, at least 2 px) over all
  frames must be dark (Rec. 601 luma <= 60) and plain (in at least 90% of frames, at least 90% of
  the ring lies within 24 of the frame's median in every channel, and that median within 24 of
  the overall one);
- detection: a frame "sees" the butterfly when foreground exists and its bounding box touches no
  frame edge (the instruction keeps the whole butterfly in frame); below 85% of frames is a 0, as
  v1.1's detection gate (the reason says whether no foreground was visible or it touched the edge);
- artwork: on the most open frames the butterfly must be cut out of its background (silhouette
  solidity, area / convex-hull area, <= SOLIDITY_MAX: an uncut rectangle or trapezoid is ~1.0, this
  butterfly ~0.45) and must carry the source's internal pattern (margin below).

Foreground: pixels whose colour differs from the background colour by more than 40 in some
channel, closed with an ellipse of 2% of the shorter side, components below 0.05% of the frame
dropped (v1.1: gray > 25, a 21-px ellipse and 1,000 px, the same sizes at 1080p).

Components:
- timing: v1.1's credit, (1 - |fps - 30| / 6) * min((dur - 3.5) / 0.5, (6.0 - dur) / 0.5, 1), both
  clipped to [0, 1], with a frame rate within FPS_TOL of 30 (30000/1001) read as 30 and the
  duration taken from the decoded frames (v1.1 took the container's frame count): 25 fps gives
  0.17, 118 frames 0.87.
- detection: (seen fraction - 0.85) / 0.15, clipped to [0, 1], as in v1.1.
- wing flap: 0.65 * cycle + 0.35 * amplitude, cycle = 1 - deviation / 2 clipped (v1.1's shape),
  deviation = |closures - 4| + 0.5 for a first frame that is not open + 0.5 for a last frame that
  is not open (a clip that starts or ends mid-fold is half a cycle off at that end): 3 or 5
  closures, or both ends mid-fold, give 0.5 and the reward 0.9025; 6 or 8 closures, no flap or a
  size pulse give 0 and the 0.55 cap.
  The signal is the wing openness: log(variance of the silhouette along the butterfly's wingspan
  / variance across it), from its second moments, so it is free of size (a 2.5D approach or
  recede does not move it) and of rotation: the wingspan is picked again in every open stretch,
  as the long axis of the largest frame between neighbouring minima of the silhouette's spread,
  and each frame is measured from the nearest such frame, the axis followed from there as the
  butterfly turns; it moves to the nearest principal axis only when the silhouette is clearly
  elongated (log eigenvalue ratio > AXIS_ROUND) and by at most AXIS_STEP degrees per frame since
  it last moved, up to AXIS_STEP_MAX, so the axes of a nearly round, folding silhouette are
  ignored and a butterfly that turns during a fold (auto-oriented along a wavy path, turning up
  to ~10 degrees a frame) starts the next stretch with its new wingspan. A closure is a minimum
  of the openness at least FOLD_MIN below the openness before it and rising as much after it (the
  smaller side of a closing fold measures 1.56-3.7 in every valid case, while wings that only fold
  60 degrees measure 1.02 and 45 degrees seen flat 0.71: the instruction asks for open -> closed ->
  open, so a fold that never closes is no closure; a whole-sprite zoom pulse measures 0, a zoom
  pulse plus a 12% squeeze 0.26), whose spread (sqrt of the
  determinant of the second-moment matrix) also drops to <= SIZE_DROP_MAX of the largest spread
  between its neighbouring minima, as folding wings shrink the silhouette: a squash across the
  wingspan raises the openness, and its unsquashed frames, read as minima, keep their size, so
  it has no closure. A squeeze of the whole cut-out along the wingspan, or a whole-body yaw seen
  edge-on, cannot be told from a fold. The first and last frames are open when their openness
  is within OPEN_TOL of the largest up to the second closure (from the second-to-last): flat open
  ends differ by <= 0.09, a start and end half folded (39 degrees) by 0.31-0.42. Amplitude:
  (1 - median closure spread ratio - 0.05) / 0.12, clipped. v1.1 took the dominant frequency of
  the screen-x bounding-box width: 8 closures scored as 4 and a butterfly turned toward its
  flight direction failed.
- path: 0.45 * min(turns / 2, 1) + 0.35 * min(y range / Y_RANGE_FULL, 1) + 0.20 * smoothness,
  and 0 when the vertical swing (max - min of the centroid y smoothed over 0.3 s, the swing the
  instruction states as at least 12% of the height; Y_RANGE_FULL is 0.115, the 0.005 absorbing
  the smoothing and the difference between the centroid and a renderer's path centre; v1.1 took
  p95 - p5 of the raw centroid, smaller than the swing) is below 3% of the height, when the
  horizontal travel (max - min of the centroid x smoothed over 0.3 s) is below X_TRAVEL_MIN of the
  width (the instruction asks for a quarter; the 0.01 absorbs the difference between the measured
  centroid and a renderer's path centre), or when the smoothness is 0. Turns: reversals of the
  centroid y, smoothed over 0.3 s, moving back by at least TURN_HYSTERESIS of the height, near the
  ends too once complete (v1.1's +/-10-frame prominence test never counted a smooth 2-turn path).
  Smoothness: 1 - max(0, step - 0.03) / 0.08, step = the largest raw frame-to-frame centroid move
  relative to the longer side (v1.1 smoothed the track first, so a teleport kept most credit).
- source artwork: the TOP_K largest-area frames and the first and last frames (which the contract
  requires open; under strong perspective the largest frames are half-folded and magnified) are
  each aligned to the source (moments, then an ECC affine and homography on the filled
  silhouettes), and the butterfly's ink (its foreground,
  or either of its two colour clusters when it has two) is compared with the source's orange ink S
  and with S's filled outline F: margin = IoU(ink, S) - IoU(ink, F), the best over frames, three
  silhouette thresholds (the fixed one, an Otsu split of the colour distance and a higher one,
  which drop a glow) and the ink choices. A butterfly carrying the source's internal pattern
  matches S better than F; a filled silhouette matches F. The gate is PATTERN_GATE and full credit
  PATTERN_FULL, both scaled down for a butterfly whose longer side is below PATTERN_SPAN px, where
  the pattern cannot show. Hue is not compared (the author's own reference recolours the artwork
  white), and squeezing the whole cut-out as one piece cannot be told from a hinged flap.

Only per-frame numbers and up to TOP_K + 2 cropped frames are kept in memory.
"""

from __future__ import annotations

import heapq
import json
import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

FPS_TOL = 0.035
BG_LUMA_MAX = 60.0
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
SMOOTH_S = 0.3
X_TRAVEL_MIN = 0.24
Y_RANGE_MIN, Y_RANGE_FULL = 0.03, 0.115
JUMP_OK, JUMP_SPAN = 0.03, 0.08
SOLIDITY_MAX = 0.85
PATTERN_GATE = 0.02
PATTERN_FULL = 0.05
PATTERN_SPAN = 200.0
TOP_K = 6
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


def foreground(frame: np.ndarray, bg: np.ndarray, k: int, min_area: int) -> tuple[np.ndarray, np.ndarray]:
    """(raw, kept): raw = pixels far from the background; kept = closed raw minus small components."""
    diff = np.abs(frame.astype(np.int16) - bg.astype(np.int16)).max(axis=2)
    raw = (diff > FG_DIFF).astype(np.uint8)
    closed = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(closed, 8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] >= min_area
    return raw, keep[lab].astype(np.uint8)


def track(path: Path, bg: np.ndarray) -> dict:
    """Per-frame area, centroid and edge contact, measured on a copy whose shorter side is at most
    WORK_SIDE px (the thresholds are relative, so the scale does not matter); the TOP_K
    largest-area frames are kept as full-resolution crops for the artwork check."""
    area, spread, cx, cy, seen, inside, cov = [], [], [], [], [], [], []
    heap: list = []
    first = last = None
    for i, frame in enumerate(_frames(path)):
        h, w = frame.shape[:2]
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
        item = (a, -i, i, frame[by0:by1, bx0:bx1].copy(), max(x1 - x0, y1 - y0) / f)
        if first is None:
            first = item
        last = item
        if len(heap) < TOP_K:
            heapq.heappush(heap, item)
        elif a > heap[0][0]:
            heapq.heapreplace(heap, item)
    # the artwork candidates: the largest-area frames plus the first and last frames, which the
    # contract requires open (under strong perspective the largest frames are half-folded ones)
    cands = {it[2]: it for it in heap}
    for it in (first, last):
        if it is not None:
            cands.setdefault(it[2], it)
    return {"area": np.array(area, float), "spread": np.array(spread, float),
            "cov": np.array(cov, float), "cx": np.array(cx, float), "cy": np.array(cy, float),
            "seen": np.array(seen), "inside": np.array(inside),
            "candidates": [cands[k] for k in sorted(cands)]}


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


def flaps(spread: np.ndarray, fps: float, cov: np.ndarray) -> dict:
    """Wing closures from the wing openness (wing_openness, size-free and rotation-free): a
    closure is a minimum at least FOLD_MIN below the openness before it and rising as much after
    it (hysteresis). A uniform size pulse leaves the openness unchanged and a squash across the
    wingspan raises it, so neither is a closure; a squeeze of the whole cut-out along the wingspan
    cannot be told from a fold. The first and last frames are open when their openness is within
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
    edges = [0] + lows + [op.size - 1]
    start_level = float(op[: (edges[2] if len(edges) > 3 else op.size - 1) + 1].max())
    end_level = float(op[(edges[-3] if len(edges) > 3 else 0):].max())
    starts_open = bool(op[0] >= start_level - OPEN_TOL)
    ends_open = bool(not ended_closed and op[-1] >= end_level - OPEN_TOL)
    ratios, folds = [], []
    for j, i in enumerate(lows):
        lo, hi = edges[j], edges[j + 2]
        folds.append(round(max(float(op[lo: i + 1].max()), float(op[i: hi + 1].max())) - float(op[i]), 3))
        ratios.append(float(math.exp(la[i] - la[lo: hi + 1].max())))
    return {"closures": lows, "closure_ratio": [round(v, 3) for v in ratios], "fold": folds,
            "start_openness_gap": round(start_level - float(op[0]), 3),
            "end_openness_gap": round(end_level - float(op[-1]), 3),
            "starts_open": starts_open, "ends_open": ends_open}


def turns(y: np.ndarray, h: float) -> list[int]:
    """Reversals of y that move back by at least h, wherever they are in the clip."""
    return [i for i, _ in extrema(y, h)[0]]


def path(cx: np.ndarray, cy: np.ndarray, w: int, h: int, fps: float) -> dict:
    x, y = _fill(cx), _fill(cy)
    win = max(1, int(round(SMOOTH_S * fps)))
    xs, ys = _smooth(x, win), _smooth(y, win)
    steps = np.hypot(np.diff(x), np.diff(y)) if x.size > 1 else np.zeros(1)
    return {"turns": turns(ys, TURN_HYSTERESIS * h),
            "y_range": float((ys.max() - ys.min()) / h),
            "x_travel": float((xs.max() - xs.min()) / w),
            "max_step": float(steps.max() / max(w, h))}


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


def artwork(candidates: list, bg: np.ndarray, S: np.ndarray, F: np.ndarray) -> dict:
    """Best artwork evidence over the most open (largest-area) frames. The pattern margin that a
    frame can show shrinks with the butterfly's size, so the gate and the full-credit margin scale
    with its longer side up to PATTERN_SPAN px."""
    best = {"margin": -1.0, "solidity": 1.0, "outline_iou": 0.0, "frame": None, "ink": None,
            "iou_ink_S": 0.0, "iou_ink_F": 0.0, "span_px": 0.0, "errors": []}
    for (_, _, idx, crop, span) in candidates:
        try:
            res = _one_candidate(crop, bg, S, F)
        except (cv2.error, ValueError, np.linalg.LinAlgError) as exc:
            best["errors"].append(f"frame {idx}: {type(exc).__name__}: {str(exc)[:120]}")
            continue
        if res is not None and res["margin"] > best["margin"]:
            best.update(res, frame=int(idx), span_px=float(span))
    best["size_factor"] = min(1.0, best["span_px"] / PATTERN_SPAN) if best["span_px"] else 1.0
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
        if bginfo["bg_luma"] > BG_LUMA_MAX:
            raise Gate(f"background luma {bginfo['bg_luma']}, not dark")
        if bginfo["bg_plain_frames"] < BG_PLAIN_FRAC:
            raise Gate("background is not plain")
        tr = track(video, bg)
        h, w = bginfo["shape"]
        seen = float(np.mean(tr["inside"])) if tr["inside"].size else 0.0
        metrics["seen_fraction"] = round(seen, 4)
        metrics["any_foreground_fraction"] = round(float(np.mean(tr["seen"])), 4)
        visible = float(np.mean(tr["seen"])) if tr["seen"].size else 0.0
        if visible < DETECT_MIN:
            raise Gate(f"no butterfly is visible against the background in {1 - visible:.0%} of frames")
        if seen < DETECT_MIN:
            raise Gate(f"the butterfly touches or leaves the frame edge in {1 - seen:.0%} of frames")
        fl = flaps(tr["spread"], fps, tr["cov"])
        pa = path(tr["cx"], tr["cy"], w, h, fps)
        S, F = source_masks(source)
        art = artwork(tr["candidates"], bg, S, F)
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
    smooth = _clip(1 - max(0.0, pa["max_step"] - JUMP_OK) / JUMP_SPAN)
    if pa["y_range"] < Y_RANGE_MIN or pa["x_travel"] < X_TRAVEL_MIN or smooth <= 0.0:
        path_c = 0.0
    else:
        path_c = 0.45 * _clip(len(pa["turns"]) / 2) + 0.35 * _clip(pa["y_range"] / Y_RANGE_FULL) + 0.20 * smooth
    comps = {"timing": timing, "detection": _clip((seen - DETECT_MIN) / (1 - DETECT_MIN)), "wing_flap": wing,
             "path": path_c, "source_artwork": _clip((art["margin"] - PATTERN_GATE * art["size_factor"])
                                    / ((PATTERN_FULL - PATTERN_GATE) * art["size_factor"]))}
    reward = (0.20 * comps["timing"] + 0.15 * comps["detection"] + 0.30 * comps["wing_flap"]
              + 0.25 * comps["path"] + 0.10 * comps["source_artwork"])
    reasons = []
    if wing < 0.65:
        reward = min(reward, 0.55)
        reasons.append(f"wing flap {wing:.2f} < 0.65 ({len(fl['closures'])} closures, starts open {fl['starts_open']}, ends open {fl['ends_open']})")
    if path_c < 0.65:
        reward = min(reward, 0.55)
        reasons.append(f"path {path_c:.2f} < 0.65 (turns {len(pa['turns'])}, y range {pa['y_range']:.3f}, x travel {pa['x_travel']:.3f}, max step {pa['max_step']:.3f})")
    reward = _clip(reward)
    return Result(round(reward, 6), "; ".join(reasons) or "all components scored", None,
                  {k: round(v, 4) for k, v in comps.items()}, metrics)


if __name__ == "__main__":
    import sys
    res = score(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps({"reward": res.reward, "reason": res.reason, "gate": res.gate,
                      "components": res.components, "metrics": res.metrics}, default=str))
