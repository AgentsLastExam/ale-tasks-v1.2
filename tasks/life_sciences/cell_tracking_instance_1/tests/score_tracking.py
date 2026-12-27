"""Score Cell Tracking Challenge results (30 label masks and res_track.txt per sequence) against hidden ground truth.

Per sequence: SEG is v1.1's (eval.py at 2e91edd, compute_seg_score): for every object of every
annotated segmentation frame (man_seg*.tif), the best IoU with any predicted label of that frame;
the mean over the objects. SEG_worst is the same score per annotated frame, the lowest frame's.
TRA is the Cell Tracking Challenge's TRA measure (Matula et al. 2015, "Cell Tracking Accuracy
Measurement Based on Comparison of Acyclic Oriented Graphs"), 1 - min(AOGM, AOGM_0) / AOGM_0 with
the CTC weights NS 5, FN 10, FP 1, ED 1, EA 1.5, EC 1, computed by py-ctcmetrics 1.3.3
(github.com/CellTrackingChallenge/py-ctcmetrics, ctc_metrics.metrics.technical.tra) on the masks
and the lineage derived below (a frame with no background pixel lends one pixel of its largest
label to background for TRA, since py-ctcmetrics assumes background). LNK is the Cell Tracking
Challenge's linking measure from the same graph comparison (ctc_metrics.metrics.technical.lnk),
1 - min(AOGM_A, AOGM_A0) / AOGM_A0 with AOGM_A = ED + 1.5 EA + EC and AOGM_A0 = 1.5 * the reference's
edges: it scores only the links, which TRA weighs lightly against detections (a result with every
cell found and no link kept has TRA 0.79-0.80 but LNK 0). A sequence's credit is v1.1's formula
with that sequence's gates (GATES), LNK and table consistency Q: 1 when SEG >= g_SEG,
TRA >= g_TRA, LNK >= g_LNK and Q = 1, otherwise
min(0.99, 0.5 min(SEG / g_SEG, 1) + 0.5 Q min(TRA / g_TRA, 1) min(LNK / g_LNK, 1)).

Combination (combine): the reward is w * (credit_01 + credit_02) / 2, at most 0.99 unless both
sequences pass, with w = clip((SEG_worst_02 - WORST_ZERO) / (WORST_FULL - WORST_ZERO), 0, 1).
In sequence 01 the cells barely move, so one segmentation copied to every frame keeps both of its
gates; in sequence 02 such a copy is accurate only near the frame it came from: copies of one
frame's watershed or Cellpose masks, of the mean image's or a static Voronoi partition put their
worst annotated frame at 0.37-0.47, while the honest per-frame pipelines measured (watershed or
Cellpose cyto3 with Hungarian linking) keep theirs at 0.63-0.67.

Divisions (DIVISIONS, sequence 02 only): BC(i) is the Cell Tracking Challenge's branching
correctness (Ulman et al. 2017, ctc_metrics.metrics.biological.bc), the F1 score of the result's
divisions against the reference's, a division matching when its mother ends within i frames of the
reference mother's end and both daughters match. d = min(BC(i) / b, 1), and the sequence's credit
becomes (1 - weight) * credit + weight * d; full credit also needs d = 1. Sequence 01 has a single
division and no such term.

Early exit: every result detection beyond the reference's count is at least one false positive of
weight 1, so when (result detections - reference detections) >= AOGM_0, TRA is exactly 0 and
py-ctcmetrics is skipped (its graph construction takes tens of minutes on tens of thousands of
labels). LNK and BC are then not evaluated: they are reported as 0, so the sequence fails its LNK
gate (moot with TRA 0, which already zeroes the tracking half) and, for sequence 02, the division
term counts as 0, although the real BC of such a result could be above 0.

Masks: mask000.tif ... mask029.tif, each a regular file (not a link, directory or pipe) of at most
256 MB. tifffile with imagecodecs decodes the first page, Pillow when tifffile cannot; singleton
axes are dropped; the shape must equal the ground truth's; integers of any width, booleans and
floats holding only finite whole numbers are accepted, negative values are not. All 30 masks empty,
or a mask with more than MAX_LABELS_PER_FRAME labels, scores 0.

Table: res_track.txt, a regular file of at most 10 MB, UTF-8 with an optional byte-order mark,
any line endings. A first line with no integer on it (a header such as "L B E P") is skipped;
every other non-blank line holds four integers L B E P with L > 0, P >= 0 and no label twice. A
missing, empty or undecodable table contributes no rows. Malformed or duplicate labels
are unusable, but other labels and SEG are still scored. Q is the number of mask labels
with consistent rows divided by the number of distinct mask or table labels plus malformed
lines without a positive label. Check exact gapless lifetimes and references to a different,
likewise correctly timed track ending before the child starts.

Files are opened with O_NOFOLLOW | O_NONBLOCK and checked with fstat, never followed or read
through a link.

Graph accuracy: B and E are measured from the masks. A label whose frames are
not consecutive is split at each gap; each later run gets a new label whose parent is the run
before it, the CTC convention for a cell that is lost and found again. A first run's parent is the
table's P when P is another label of the masks and a run of it ends before this run begins (the
latest such run), otherwise 0. Rows for labels absent from the masks are ignored; mask labels
without a row get P = 0. The counts of these corrections are reported.

Problems with the ground truth raise: that is a verifier error, never a 0.
"""

from __future__ import annotations

import contextlib
import io
import math
import os
import stat
import tempfile
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image

FRAMES = 30
GATES = {"01": (0.50, 0.90, 0.60), "02": (0.60, 0.80, 0.60)}  # (SEG, TRA, LNK) for full credit
DIVISIONS = {"02": (1, 0.40, 0.15)}  # sequence: (BC tolerance i in frames, full-credit level b, weight)
WORST_ZERO, WORST_FULL = 0.45, 0.58  # SEG_worst of sequence 02 at which w is 0 and 1
MAX_MASK_BYTES = 256 * 2**20
MAX_TABLE_BYTES = 10 * 2**20
MAX_PIXELS = 4 * 1024 * 1024  # decoded size cap, checked before decoding
MAX_LABELS_PER_FRAME = 2000  # the busiest annotated frame holds 58 cells


class Rejected(Exception):
    """An unusable mask or table; retain independent measurements."""


# ---------------------------------------------------------------- ground truth (errors raise)
def _read_gt_mask(path: Path) -> np.ndarray:
    arr = tifffile.imread(path)
    if arr.ndim != 2 or not np.issubdtype(arr.dtype, np.integer):
        raise RuntimeError(f"ground truth {path} is not a 2D integer image")
    return arr.astype(np.int64)


def load_ground_truth(gt: Path) -> dict:
    tra = {f: _read_gt_mask(gt / "TRA" / f"man_track{f:03d}.tif") for f in range(FRAMES)}
    shapes = {m.shape for m in tra.values()}
    if len(shapes) != 1:
        raise RuntimeError(f"ground truth TRA masks have several shapes: {shapes}")
    seg_paths = sorted((gt / "SEG").glob("man_seg*.tif"))
    if not seg_paths:
        raise RuntimeError(f"no ground truth SEG masks in {gt / 'SEG'}")
    seg = {}
    for p in seg_paths:
        f = int(p.stem[len("man_seg"):])
        if not 0 <= f < FRAMES:
            raise RuntimeError(f"ground truth SEG frame out of range: {p}")
        seg[f] = _read_gt_mask(p)
        if seg[f].shape not in shapes:
            raise RuntimeError(f"ground truth {p} has shape {seg[f].shape}")
    rows = parse_table((gt / "TRA" / "man_track.txt").read_bytes())  # Rejected here is a GT error
    present = _presence(tra)
    if assess_table(present, rows)["table_quality"] != 1:
        raise RuntimeError(f"ground truth {gt}/TRA/man_track.txt has inconsistent rows")
    vertices = sum(e - b + 1 for b, e, _p in rows.values())
    edges = sum(e - b for b, e, _p in rows.values()) + sum(1 for _b, _e, p in rows.values() if p)
    return {"tra": tra, "seg": seg, "shape": shapes.pop(), "dir": gt, "vertices": vertices,
            "aogm0": 10 * vertices + 1.5 * edges}


# ---------------------------------------------------------------- deliverables (problems are Rejected)
def _regular_file(path: Path, limit: int) -> bytes:
    """Read a regular file without following a link at its last component and without blocking."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        raise Rejected(f"missing {path}")
    except OSError as exc:  # ELOOP for a link, ENXIO and the like for other special files
        raise Rejected(f"{path} is not a regular file ({exc.strerror})")
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise Rejected(f"{path} is not a regular file")
        if info.st_size > limit:
            raise Rejected(f"{path} is {info.st_size} bytes, more than {limit}")
        chunks, left = [], limit + 1
        while left > 0:
            chunk = os.read(fd, min(left, 1 << 20))
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
        data = b"".join(chunks)
        if len(data) > limit:
            raise Rejected(f"{path} is larger than {limit} bytes")
        return data
    finally:
        os.close(fd)


def decode_mask(data: bytes, shape: tuple[int, int], name: str) -> np.ndarray:
    arr = None
    try:
        with tifffile.TiffFile(io.BytesIO(data)) as tif:
            page = tif.pages[0]
            if math.prod(page.shape) > MAX_PIXELS:
                raise Rejected(f"{name}: first page has shape {page.shape}, not {shape}")
            arr = page.asarray()
    except Rejected:
        raise
    except Exception as tiff_exc:
        try:
            with Image.open(io.BytesIO(data)) as image:
                if image.size[0] * image.size[1] > MAX_PIXELS:
                    raise Rejected(f"{name}: image is {image.size}, not {shape}")
                arr = np.array(image)
        except Rejected:
            raise
        except Exception as pil_exc:
            raise Rejected(f"{name}: cannot decode (tifffile: {tiff_exc}; Pillow: {pil_exc})")
    arr = np.squeeze(np.asarray(arr))
    if arr.shape != tuple(shape):
        raise Rejected(f"{name}: shape {arr.shape} after dropping singleton axes, expected {tuple(shape)}")
    if arr.dtype == bool:
        arr = arr.astype(np.uint8)
    if np.issubdtype(arr.dtype, np.floating):
        if not np.all(np.isfinite(arr)) or not np.all(arr == np.floor(arr)):
            raise Rejected(f"{name}: non-integer or non-finite labels")
        if arr.size and (arr.max() >= 2**62 or arr.min() < 0):
            raise Rejected(f"{name}: labels out of range")
    elif not np.issubdtype(arr.dtype, np.integer):
        raise Rejected(f"{name}: pixel type {arr.dtype} is not an integer label type")
    elif arr.dtype == np.uint64 and arr.size and arr.max() >= 2**62:
        raise Rejected(f"{name}: labels out of range")
    arr = arr.astype(np.int64)
    if arr.size and arr.min() < 0:
        raise Rejected(f"{name}: negative labels")
    return arr


def _is_int(token: str) -> bool:
    try:
        int(token)
        return True
    except ValueError:
        return False


def parse_table(data: bytes, *, diagnostics: dict | None = None) -> dict:
    """Parse strictly for truth; for submissions mark unusable labels with None."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Rejected(f"res_track.txt is not UTF-8 text: {exc}")
    rows = {}
    first = True
    for lineno, raw in enumerate(text.splitlines(), start=1):
        parts = raw.split()
        if not parts:
            continue
        if first:
            first = False
            if not any(_is_int(p) for p in parts):  # a header line such as "L B E P"
                continue
        label = int(parts[0]) if _is_int(parts[0]) else 0
        if label in rows:
            reason = "duplicate label"
        elif len(parts) != 4 or not all(_is_int(part) for part in parts):
            reason = "expected four integers"
        elif label <= 0 or int(parts[3]) < 0:
            reason = "label must be > 0 and parent >= 0"
        else:
            rows[label] = tuple(map(int, parts[1:]))
            continue
        message = f"res_track.txt line {lineno}: {reason}"
        if diagnostics is None:
            raise Rejected(message)
        diagnostics.setdefault("table_error", message)
        diagnostics["malformed_lines"] = diagnostics.get("malformed_lines", 0) + 1
        if label > 0:
            rows[label] = None
        else:
            diagnostics["unlabeled_lines"] = diagnostics.get("unlabeled_lines", 0) + 1
    if not rows:
        raise Rejected("res_track.txt has no rows")
    return rows


# ---------------------------------------------------------------- lineage from the masks
def _presence(masks: dict[int, np.ndarray]) -> dict[int, list[int]]:
    present: dict[int, list[int]] = {}
    for f in range(FRAMES):
        for label in np.unique(masks[f]):
            if label > 0:
                present.setdefault(int(label), []).append(f)
    return present


def assess_table(present: dict, rows: dict, unlabeled_lines: int = 0) -> dict:
    """Assess the original handoff, not the graph after splitting and synthesizing tracks."""
    timed = {label for label, frames in present.items()
             if rows.get(label) is not None and rows[label][:2] == (frames[0], frames[-1])
             and len(frames) == frames[-1] - frames[0] + 1}
    invalid_parents = {label for label in present if rows.get(label) is not None
                       and (parent := rows[label][2]) != 0
                       and (parent not in timed or rows[parent][1] >= present[label][0])}
    consistent = len(timed - invalid_parents)
    required = len(present.keys() | rows.keys()) + unlabeled_lines
    return {"table_quality": consistent / required if required else 0.0,
            "rows_consistent": consistent, "rows_assessed": required,
            "invalid_parent_refs": len(invalid_parents)}


def derive_lineage(masks: dict[int, np.ndarray], rows: dict, present: dict | None = None):
    """Return dense-relabelled masks (1..N), the derived table [(L, B, E, P)] and correction counts."""
    if present is None:
        present = _presence(masks)
    runs: dict[int, list[list[int]]] = {}
    for label, frames in present.items():
        groups = [[frames[0]]]
        for f in frames[1:]:
            if f == groups[-1][-1] + 1:
                groups[-1].append(f)
            else:
                groups.append([f])
        runs[label] = groups
    dense: dict[tuple[int, int], int] = {}  # (orig label, run index) -> dense label
    for label in sorted(runs):
        for i in range(len(runs[label])):
            dense[(label, i)] = len(dense) + 1
    counts = {"rows_missing": 0, "rows_unused": 0, "spans_corrected": 0, "gaps_split": 0,
              "parents_dropped": 0}
    table = []
    for label in sorted(runs):
        groups = runs[label]
        counts["gaps_split"] += len(groups) - 1
        row = rows.get(label)
        if row is None:
            counts["rows_missing"] += 1
            parent = 0
        else:
            if (row[0], row[1]) != (groups[0][0], groups[-1][-1]) or len(groups) > 1:
                counts["spans_corrected"] += 1
            parent = 0
            p = row[2]
            if p:
                starts = groups[0][0]
                before = [i for i, g in enumerate(runs.get(p, [])) if g[-1] < starts] if p != label else []
                if before:
                    parent = dense[(p, before[-1])]
                else:
                    counts["parents_dropped"] += 1
        for i, g in enumerate(groups):
            table.append((dense[(label, i)], g[0], g[-1], parent if i == 0 else dense[(label, i - 1)]))
    counts["rows_unused"] = sum(1 for label in rows if label not in runs)
    relabelled = {}
    for f in range(FRAMES):
        labels, inverse = np.unique(masks[f], return_inverse=True)
        mapped = np.zeros(len(labels), np.uint32)
        for j, label in enumerate(labels):
            if label > 0:
                i = next(i for i, g in enumerate(runs[int(label)]) if g[0] <= f <= g[-1])
                mapped[j] = dense[(int(label), i)]
        relabelled[f] = mapped[inverse.reshape(masks[f].shape)]
    return relabelled, sorted(table), counts


# ---------------------------------------------------------------- measures
def _label_areas(mask: np.ndarray) -> dict[int, int]:  # v1.1 eval.py
    labels, counts = np.unique(mask, return_counts=True)
    return {int(label): int(count) for label, count in zip(labels, counts) if int(label) > 0}


def _best_object_iou(ref_object, pred_mask, pred_areas) -> float:  # v1.1 eval.py
    ref_area = int(np.count_nonzero(ref_object))
    if ref_area == 0:
        return 0.0
    labels, counts = np.unique(pred_mask[ref_object], return_counts=True)
    best = 0.0
    for label, intersection in zip(labels, counts):
        label_int = int(label)
        if label_int <= 0:
            continue
        union = ref_area + pred_areas.get(label_int, 0) - int(intersection)
        if union > 0:
            best = max(best, int(intersection) / union)
    return best


def compute_seg_score(pred_masks, ref_seg_masks) -> float:  # v1.1 eval.py
    scores = []
    for frame, ref_mask in sorted(ref_seg_masks.items()):
        pred_mask = pred_masks[frame]
        pred_areas = _label_areas(pred_mask)
        for ref_label in np.unique(ref_mask):
            ref_label = int(ref_label)
            if ref_label <= 0:
                continue
            scores.append(_best_object_iou(ref_mask == ref_label, pred_mask, pred_areas))
    return float(np.mean(scores)) if scores else 0.0


def compute_tra(relabelled, table, gt_dir: Path, bc_tolerance: int = 0) -> dict:
    from ctc_metrics.scripts.evaluate import calculate_metrics, load_data

    with tempfile.TemporaryDirectory() as tmp:
        res = Path(tmp)
        for f, m in relabelled.items():
            if m.all():
                # py-ctcmetrics 1.3.3's match() assumes every computed mask holds background and
                # otherwise drops its lowest label; such a frame gets one background pixel, taken
                # from its largest label, for TRA only.
                labels, counts = np.unique(m, return_counts=True)
                m = m.copy()
                m.flat[int(np.flatnonzero(m == labels[np.argmax(counts)])[0])] = 0
            tifffile.imwrite(res / f"mask{f:03d}.tif", m.astype(np.uint32))
        (res / "res_track.txt").write_text("".join(f"{l} {b} {e} {p}\n" for l, b, e, p in table))
        with contextlib.redirect_stdout(io.StringIO()):
            comp, ref, traj, segm, _, valid = load_data(str(res), str(gt_dir), True, False, 1)
            if valid != 1:  # the derived table is consistent by construction
                raise RuntimeError("derived result failed py-ctcmetrics validation")
            out = calculate_metrics(comp, ref, traj, segm, ["TRA", "DET", "LNK", "BC"], valid)
    keys = ("TRA", "LNK", "DET", "AOGM", "AOGM_0", "AOGM_NS", "AOGM_FN", "AOGM_FP", "AOGM_ED", "AOGM_EA", "AOGM_EC")
    result = {k.lower(): float(out[k]) for k in keys}
    bc = out.get(f"BC({bc_tolerance})")
    result["bc"] = float(bc) if bc is not None else 0.0  # no division in the result: BC is 0
    if not all(math.isfinite(v) for v in result.values()):
        raise RuntimeError(f"non-finite TRA result: {result}")
    return result


def credit_of(seg: float, tra: float, lnk: float, gates: tuple[float, float, float],
              table_quality: float = 1.0) -> float:
    """Keep segmentation independent; pay tracking credit in proportion to usable rows."""
    g_seg, g_tra, g_lnk = gates
    if seg >= g_seg and tra >= g_tra and lnk >= g_lnk and table_quality == 1:
        return 1.0
    tracking = min(tra / g_tra, 1.0) * min(lnk / g_lnk, 1.0)
    return min(0.99, 0.5 * min(seg / g_seg, 1.0) + 0.5 * table_quality * tracking)


def score_sequence(out_dir: Path, gt: dict, gates: tuple[float, float, float],
                   division: tuple[int, float, float] | None = None) -> dict:
    """Score one sequence: SEG, SEG_worst, TRA, LNK, BC and its credit; credit 0 with 'error' when unusable."""
    try:
        masks = {f: decode_mask(_regular_file(out_dir / f"mask{f:03d}.tif", MAX_MASK_BYTES), gt["shape"],
                                f"mask{f:03d}.tif") for f in range(FRAMES)}
        if all(not np.any(m) for m in masks.values()):
            raise Rejected("all 30 masks are empty")
        for f, m in masks.items():
            n = int(np.count_nonzero(np.unique(m)))
            if n > MAX_LABELS_PER_FRAME:
                raise Rejected(f"mask{f:03d}.tif has {n} labels, more than {MAX_LABELS_PER_FRAME}")
    except Rejected as exc:
        return {"credit": 0.0, "seg": 0.0, "seg_worst": 0.0, "tra": 0.0, "lnk": 0.0, "bc": 0.0,
                "division": 0.0, "passes": 0, "table_quality": 0.0, "accuracy_credit": 0.0, "error": str(exc)}
    seg = compute_seg_score(masks, gt["seg"])
    per_frame = {f: compute_seg_score(masks, {f: ref}) for f, ref in sorted(gt["seg"].items())}
    result = {}
    try:
        rows = parse_table(_regular_file(out_dir / "res_track.txt", MAX_TABLE_BYTES), diagnostics=result)
    except Rejected as exc:
        rows = {}
        result.setdefault("table_error", str(exc))
    present = _presence(masks)
    result.update(assess_table(present, rows, result.get("unlabeled_lines", 0)))
    detections = sum(map(len, present.values()))
    extra = detections - gt["vertices"]
    if extra >= gt["aogm0"]:
        # Every detection beyond the reference's is at least one false positive of weight 1, so
        # AOGM >= AOGM_0 and TRA is exactly 0: skip py-ctcmetrics, whose graph construction would
        # take tens of minutes on such a result. LNK and BC are not evaluated and are reported as 0.
        tra = {"tra": 0.0, "lnk": 0.0, "bc": 0.0, "detections": detections, "aogm_0": gt["aogm0"]}
        table, counts = [], {}
    else:
        relabelled, table, counts = derive_lineage(masks, rows, present)
        tra = compute_tra(relabelled, table, gt["dir"], division[0] if division else 0)
    worst = min(per_frame.values())
    accuracy = credit_of(seg, tra["tra"], tra["lnk"], gates)
    credit = credit_of(seg, tra["tra"], tra["lnk"], gates, result["table_quality"])
    passes = credit == 1.0
    margins = {"seg": seg - gates[0], "tra": tra["tra"] - gates[1], "lnk": tra["lnk"] - gates[2]}
    if division:
        _i, b, weight = division
        d = min(tra["bc"] / b, 1.0)
        credit = (1 - weight) * credit + weight * d
        accuracy = (1 - weight) * accuracy + weight * d
        passes = passes and d >= 1.0
        result["division"] = round(d, 6)
        margins.update(bc=tra["bc"] - b, seg_worst=worst - WORST_FULL)
    result["accuracy_credit"] = round(accuracy, 6)
    result["gate_margins"] = {key: round(value, 6) for key, value in margins.items()}
    result["identical_mask_pairs"] = sum(np.array_equal(masks[frame - 1], masks[frame])
                                         for frame in range(1, FRAMES))
    return {"credit": round(credit, 6), "seg": round(seg, 6), "seg_worst": round(worst, 6),
            "seg_per_frame": {f"{f:03d}": round(v, 6) for f, v in per_frame.items()},
            **{k: round(v, 6) for k, v in tra.items()}, **result, "tracks": len(table), "passes": int(passes),
            **counts}


def combine(r01: dict, r02: dict) -> dict:
    """The reward from both sequences' results, with the weight w (see the module docstring)."""
    w = min(1.0, max(0.0, (r02["seg_worst"] - WORST_ZERO) / (WORST_FULL - WORST_ZERO)))
    mean_credit = (r01["credit"] + r02["credit"]) / 2
    reward = w * mean_credit
    if not (r01["passes"] and r02["passes"]):
        reward = min(reward, 0.99)
    return {"reward": round(min(1.0, max(0.0, reward)), 6), "weight": round(w, 6),
            "unweighted_credit": round(mean_credit, 6)}
