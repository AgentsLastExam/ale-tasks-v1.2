"""Score the cell translocation deliverables: image-grounded tables and the answer they imply.

v1.1 compared answer.json with constants (20 / 0.8161) and checked the tables for shape only, so a
guessed answer with synthetic tables scored 1.0 while honest analyses whose own measurements gave
another dose scored 0. The answer is now the instruction's rule applied to the agent's own tables,
and the tables must be measurements of these images:

Hard gates (any failure scores 0):
- Files: Cells.csv, Cytoplasm.csv, Nuclei.csv and answer.json exist and parse. Every table has
  ImageNumber, ObjectNumber, Location_Center_X and Location_Center_Y; Nuclei.csv and
  Cytoplasm.csv also have Math_IntensityRatio and exactly one Intensity_MeanIntensity_<name>
  column whose <name> contains "GFP". ImageNumber and ObjectNumber are finite whole numbers and
  (ImageNumber, ObjectNumber) is unique within each table.
- Wells: ImageNumber numbers the 26 wells in the order of Translocation_doses_and_controls.csv,
  from 1 as CellProfiler does or from 0. Every well needs matched, linked measurements covering
  at least MIN_WELL_SUPPORT of both the reference and submitted nuclei in that well.
- Linkage: a cell's rows in the three tables share (ImageNumber, ObjectNumber); each of Cells.csv
  and Cytoplasm.csv shares at least 99% of its keys with Nuclei.csv and the other way round.
- Grounding against 4,860 independent reference nuclei (the released CellProfiler reference,
  checked against the images): submitted nucleus centres are matched one to one with reference
  centres within MATCH_RADIUS_PX, closest pairs first. Recall (matched / reference) and precision
  (matched / submitted nuclei) must reach MIN_RECALL and MIN_PRECISION, and over the matched pairs
  the Pearson correlation of the submitted and reference nuclear mean GFP, and of the cytoplasm
  mean GFP (the Cytoplasm.csv row with the nucleus's key), must reach MIN_NUCLEAR_CORR and
  MIN_CYTOPLASM_CORR, with finite values for at least MIN_MEASURED_SHARE of the pairs.
  A common GFP scale is required (raw 16-bit counts or 0-1). Those two correlations
  pool all wells, so differences between wells, which the dose metadata predicts, dominate them.
  The within-well statistic removes them: at least MIN_POSITIVE_MEANS_SHARE of the matched pairs
  must have positive nuclear and cytoplasm means, and over those pairs the within-well Spearman
  correlation of the submitted and reference nuclear / cytoplasm ratios (ranks per well, ties
  averaged, centred, one Pearson correlation over all wells) must reach MIN_RANK_CORR. Ranks leave
  monotone changes of the ratio, such as a subtracted background, free; the share keeps an output
  from narrowing the ranked set to a chosen few cells.
- Ratio: in Nuclei.csv and in Cytoplasm.csv, Math_IntensityRatio equals the nuclear mean GFP
  divided by the cytoplasm mean GFP of that cell within RATIO_REL_TOL for at least
  MIN_RATIO_CONSISTENT of the rows (a row whose quotient is undefined, an empty cytoplasm, counts
  as consistent when its ratio is empty, NaN or 0).
- Controls: pooled over their wells, the share of Nuclei.csv rows with Math_IntensityRatio > 4.0
  is at least MIN_POSITIVE_CONTROL for the positive controls (PosNegCtrls 1) and at most
  MAX_NEGATIVE_CONTROL for the negative controls (PosNegCtrls 0). A measurement whose positive
  controls do not translocate at 4.0 finds no effective dose, and its null answer is not a result.
- Answer: for each drug dose (the wells with PosNegCtrls 0.5 and Dose > 0, E03-E11), the fraction
  of that well's Nuclei.csv rows with Math_IntensityRatio > 4.0 is recomputed from the table as
  written. minimum_dose must equal the smallest dose whose fraction is at least 0.80 and
  positive_percentage that fraction within FRACTION_TOL; when no dose reaches 0.80 both must be
  null. Both the controls and the dose decision must also hold using linked mean quotients.

Historical checks of the imported build (not re-runs): thresholds (5 px; recall and precision
0.70; r 0.80 nuclear, 0.60 cytoplasm; positive means 0.75 and
within-well rank r 0.75; controls 0.50 and 0.10) leave room for the valid methods tried. The three
model runs reach nuclear r >= 0.991, rank r 0.957-0.987 with every mean positive, positive
controls 0.837-0.859 and negative controls <= 0.006. Scikit-image analyses with 5-15 px cells, a
3-10 px ring with a gap, border cells discarded (recall 0.896), intensities rescaled or divided by
an all-image flat field (nuclear r 0.902-0.905), or less a background (the median or mean outside
cells, a local Gaussian, a low percentile, block minima, a rolling ball) reach rank r 0.795-0.987
and positive means 0.841-1.000, positive controls 0.556-0.907 and negative controls <= 0.031; the
lowest rank r and share come from subtracting the mean outside cells, which leaves 13-16% of the
cells with a cytoplasm mean at or below 0. Of the audit's 72 corrected-channel pipelines, 69 pass
(rank r 0.834-0.987); the other three, 5 px cells with the nucleus shrunk by 1 px, have positive
controls 0.27-0.50. CellProfiler 4.2.8 with Distance-N cells (3-15 px) passes (rank r 0.86-1.00).
Of 48 scikit-image variants with cells grown by Propagation, 4 pass, all with 5 px cells and no
nucleus shrink (rank r 0.79-0.83, positive controls 0.54-0.62, answer null, which their tables
give). In the others, and in CellProfiler with Propagation, Distance-B or watershed on the GFP
image, the cytoplasm takes up nuclear GFP and they fail (positive controls 0.00-0.48, rank r
0.32-0.82, positive means down to 0.74). The gates reject outputs that are not measurements of these images or of the ratio: the
literal v1.1 mapping (w1 as DNA, recall <= 0.41, rank r <= 0.69), invented tables (recall 0.04),
DNA intensities as GFP (nuclear r 0.20, rank r 0.48), real nuclei with each well's background as
cytoplasm (cytoplasm r 0.37, rank r 0.47), another cell's cytoplasm (0.35, rank r 0.40), invented
ratios (0.57, rank r 0.01), a cytoplasm made up from the dose curve (cytoplasm r up to 0.84, rank r
-0.03 to 0.03) and the whole cell's mean as cytoplasm (rank r 0.89, positive controls 0.01).

When the gates pass, the reward keeps v1.1's weights: 0.60 for the answer plus 0.40 times the mean
of v1.1's per-table structure scores (row count within 25% of the reference's 4,860 objects 0.35;
measured feature families 0.35, Location_ for Cells and Correlation_, Intensity_, Location_, Math_ for
Cytoplasm and Nuclei; at least 20 distinct ImageNumbers 0.15, now without v1.1's hidden
ImageNumber >= 1; an ObjectNumber of at least 10 among the first 1,000 rows 0.15).
"""

from __future__ import annotations

import csv
import io
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy.spatial import cKDTree
from scipy.stats import rankdata

CSV_NAMES = ("Cells.csv", "Cytoplasm.csv", "Nuclei.csv")
REQUIRED_ALL = ("ImageNumber", "ObjectNumber", "Location_Center_X", "Location_Center_Y")
RATIO_COLUMN = "Math_IntensityRatio"
GFP_PREFIX = "Intensity_MeanIntensity_"

POSITIVE_RATIO = 4.0
MIN_DOSE_FRACTION = 0.80

MATCH_RADIUS_PX = 5.0
MIN_RECALL = 0.70
MIN_PRECISION = 0.70
MIN_NUCLEAR_CORR = 0.80
MIN_CYTOPLASM_CORR = 0.60
MIN_RANK_CORR = 0.75
MIN_POSITIVE_MEANS_SHARE = 0.75
MIN_MEASURED_SHARE = 0.95
MIN_WELL_SUPPORT = 0.50
MAX_CENTRE_DISTANCE = 32.0
MIN_FEATURE_SHARE = 0.95
MIN_POSITIVE_CONTROL = 0.50
MAX_NEGATIVE_CONTROL = 0.10
MIN_KEY_OVERLAP = 0.99
RATIO_REL_TOL = 0.01
MIN_RATIO_CONSISTENT = 0.99
FRACTION_TOL = 0.005

REFERENCE_ROWS = 4860
ROW_TOLERANCE = 0.25
FAMILIES = {
    "Cells.csv": ("Location_",),
    "Cytoplasm.csv": ("Correlation_", "Intensity_", "Location_", "Math_"),
    "Nuclei.csv": ("Correlation_", "Intensity_", "Location_", "Math_"),
}


class Fail(Exception):
    """A hard gate failed: the reward is 0 for the stated reason."""


def _number(text: str | None) -> float:
    if text is None:
        return math.nan
    text = text.strip()
    if not text:
        return math.nan
    try:
        return float(text)
    except ValueError:
        return math.nan


def _read_table(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if not path.is_file():
        raise Fail(f"missing {path.name}")
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration:
        raise Fail(f"{path.name} is empty") from None
    except csv.Error as exc:
        raise Fail(f"{path.name} is not CSV: {exc}") from None
    header = [name.strip() for name in header]
    rows: list[dict[str, str]] = []
    try:
        for record in reader:
            if not record or all(not cell.strip() for cell in record):
                continue
            rows.append(dict(zip(header, record)))
    except csv.Error as exc:
        raise Fail(f"{path.name} is not CSV: {exc}") from None
    if not rows:
        raise Fail(f"{path.name} has no rows")
    return header, rows


def _gfp_column(name: str, header: list[str]) -> str:
    found = [c for c in header if c.startswith(GFP_PREFIX) and "gfp" in c[len(GFP_PREFIX):].lower()]
    if len(found) != 1:
        raise Fail(f"{name} needs exactly one {GFP_PREFIX}<name> column whose <name> contains GFP; found {found}")
    return found[0]


def _whole(value: float, column: str, name: str) -> int:
    if not math.isfinite(value) or value != round(value):
        raise Fail(f"{name}: {column} must be a whole number, got {value!r}")
    return int(round(value))


class Table:
    def __init__(self, name: str, header: list[str], rows: list[dict[str, str]]):
        missing = [c for c in REQUIRED_ALL if c not in header]
        if name != "Cells.csv":
            if RATIO_COLUMN not in header:
                missing.append(RATIO_COLUMN)
        if missing:
            raise Fail(f"{name} lacks required columns {missing}")
        self.name, self.header, self.rows = name, header, rows
        self.image = np.array([_whole(_number(r.get("ImageNumber")), "ImageNumber", name) for r in rows])
        self.object = np.array([_whole(_number(r.get("ObjectNumber")), "ObjectNumber", name) for r in rows])
        keys = list(zip(self.image.tolist(), self.object.tolist()))
        if len(set(keys)) != len(keys):
            raise Fail(f"{name}: (ImageNumber, ObjectNumber) repeats; one row per object")
        self.keys = keys
        self.index = {k: i for i, k in enumerate(keys)}
        self.x = np.array([_number(r.get("Location_Center_X")) for r in rows])
        self.y = np.array([_number(r.get("Location_Center_Y")) for r in rows])
        if name != "Cells.csv":
            self.gfp_column = _gfp_column(name, header)
            self.gfp = np.array([_number(r.get(self.gfp_column)) for r in rows])
            self.ratio = np.array([_number(r.get(RATIO_COLUMN)) for r in rows])


def _read_answer(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise Fail("missing answer.json")
    try:
        answer = json.loads(path.read_bytes().decode("utf-8-sig"), parse_int=float)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise Fail(f"answer.json is not JSON: {exc}") from None
    if not isinstance(answer, dict):
        raise Fail("answer.json must be a JSON object")
    for key in ("minimum_dose", "positive_percentage"):
        if key not in answer:
            raise Fail(f"answer.json lacks {key}")
        value = answer[key]
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not math.isfinite(value)):
            raise Fail(f"answer.json {key} must be a number or null, got {value!r}")
    return answer


def _read_wells(metadata_path: Path) -> list[dict[str, Any]]:
    with open(metadata_path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return [{"well": r["Well"], "dose": float(r["Dose"]), "control": float(r["PosNegCtrls"])} for r in rows]


def _read_reference(path: Path) -> dict[str, np.ndarray]:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return {
        "well": np.array([r["Well"] for r in rows]),
        "x": np.array([float(r["Location_Center_X"]) for r in rows]),
        "y": np.array([float(r["Location_Center_Y"]) for r in rows]),
        "nuclear": np.array([float(r["Nuclei_MeanIntensity_GFP"]) for r in rows]),
        "cytoplasm": np.array([float(r["Cytoplasm_MeanIntensity_GFP"]) for r in rows]),
    }


def _pearson(a: np.ndarray, b: np.ndarray) -> float:
    if a.size < 3 or np.std(a) == 0 or np.std(b) == 0:
        return math.nan
    return float(np.corrcoef(a, b)[0, 1])


def _within_well_rank_corr(sub_n, sub_c, ref_n, ref_c, well) -> tuple[float, float]:
    """Within-well Spearman correlation of nuclear / cytoplasm ratios, and the share of pairs it uses.

    Only pairs whose submitted (and reference) nuclear and cytoplasm means are finite and positive
    count: a background-subtracted mean can be 0 or negative, and its quotient then has no place in
    the ratio order. In each well both ratios are ranked (ties get their average rank), the ranks
    are scaled to (0, 1) and centred, and one Pearson correlation is taken over all wells. Ranks
    leave any monotone transform of the ratio free, and centring per well removes differences
    between wells, which the dose metadata alone predicts.
    """
    values = np.column_stack([sub_n, sub_c, ref_n, ref_c])
    ok = np.isfinite(values).all(axis=1) & (values > 0).all(axis=1)
    share = float(ok.mean()) if ok.size else 0.0
    if ok.sum() < 3:
        return math.nan, share
    g = well[ok]
    sub = sub_n[ok] / sub_c[ok]
    ref = ref_n[ok] / ref_c[ok]
    a, b = np.empty(sub.size), np.empty(ref.size)
    for k in np.unique(g):
        sel = g == k
        a[sel] = (rankdata(sub[sel]) - 0.5) / sel.sum() - 0.5
        b[sel] = (rankdata(ref[sel]) - 0.5) / sel.sum() - 0.5
    return _pearson(a, b), share


def _match(sub_xy: np.ndarray, ref_xy: np.ndarray) -> list[tuple[int, int]]:
    """One-to-one pairs (submitted, reference) within MATCH_RADIUS_PX, closest first."""
    if len(sub_xy) == 0 or len(ref_xy) == 0:
        return []
    pairs = cKDTree(sub_xy).sparse_distance_matrix(cKDTree(ref_xy), MATCH_RADIUS_PX, output_type="ndarray")
    used_s: set[int] = set()
    used_r: set[int] = set()
    out = []
    for k in np.lexsort((pairs["j"], pairs["i"], pairs["v"])):
        i, j = int(pairs["i"][k]), int(pairs["j"][k])
        if i not in used_s and j not in used_r:
            used_s.add(i)
            used_r.add(j)
            out.append((i, j))
    return out


def _in_image(table: Table) -> np.ndarray:
    return (table.x >= 0) & (table.x <= 639) & (table.y >= 0) & (table.y <= 639)


def _locations(table: Table, nuclei: Table, present: np.ndarray) -> dict[str, Any]:
    usable = _in_image(table) & present
    coincident = 0.0
    unsupported_coincidence = False
    area_anomalies = None
    area_column = next((name for name in ("AreaShape_Area", "Location_Area") if name in table.header), None)
    if area_column:
        area = np.array([_number(row.get(area_column)) for row in table.rows])
        check = usable & (area > 0) & (area <= 640 ** 2) & (area == np.rint(area))
        sums = area[check, None] * np.column_stack((table.x[check], table.y[check]))
        compatible = np.zeros(len(table.rows), dtype=bool)
        compatible[check] = (np.abs(sums - np.rint(sums)) <= 1e-4).all(axis=1)
        area_anomalies = int((check & ~compatible).sum())
    if table is not nuclei:
        indices = np.array([nuclei.index.get(key, -1) for key in table.keys])
        distance = np.hypot(table.x - nuclei.x[indices], table.y - nuclei.y[indices])
        usable &= (indices >= 0) & _in_image(nuclei)[indices] & (distance <= MAX_CENTRE_DISTANCE)
        if usable.any():
            same = usable & (distance <= 1e-6)
            coincident = float(same.sum() / usable.sum())
            if coincident >= MIN_FEATURE_SHARE:
                unsupported_coincidence = not area_column or compatible[same].mean() < MIN_FEATURE_SHARE
    share = float(usable.sum() / max(1, present.sum()))
    return {"usable_share": share, "coincident_nucleus_share": coincident if table is not nuclei else None,
            "nonintegral_pixel_sums": area_anomalies,
            "credited": share >= MIN_FEATURE_SHARE and not unsupported_coincidence}


def _correlations(table: Table, present: np.ndarray) -> dict[str, Any]:
    best = {"column": None, "usable_share": 0.0, "credited": False}
    for column in table.header:
        if not column.startswith("Correlation_"):
            continue
        metric = column.split("_", 2)[1].lower()
        if metric in {"costes", "k", "manders", "overlap", "rwc", "slope"}:
            continue
        values = np.array([_number(row.get(column)) for row in table.rows])
        valid = present & (np.abs(values) <= 1 + 1e-9)
        count = 0
        for image in np.unique(table.image[valid]):
            measured = values[valid & (table.image == image)]
            if measured.min() < measured.max():
                count += measured.size
        share = float(count / max(1, present.sum()))
        if share > best["usable_share"]:
            best = {"column": column, "usable_share": share, "credited": share >= MIN_FEATURE_SHARE}
        if best["credited"]:
            break
    return best


def _structure(name: str, table: Table, nuclei: Table) -> tuple[float, dict[str, Any]]:
    n = len(table.rows)
    low = max(1, int(REFERENCE_ROWS * (1 - ROW_TOLERANCE)))
    high = int(REFERENCE_ROWS * (1 + ROW_TOLERANCE))
    row = 1.0 if low <= n <= high else 0.0
    present = np.ones(n, dtype=bool)
    if name == "Cytoplasm.csv":
        present = np.isfinite(table.gfp) & (table.gfp != 0)
    features = {"Location_": _locations(table, nuclei, present)}
    if name != "Cells.csv":
        features["Correlation_"] = _correlations(table, present)
    family = 1 - sum(not feature["credited"] for feature in features.values()) / len(FAMILIES[name])
    image = 1.0 if len(set(table.image.tolist())) >= 20 else 0.0
    obj = 1.0 if table.object[:1000].max() >= 10 else 0.0
    score = 0.35 * row + 0.35 * family + 0.15 * image + 0.15 * obj
    return score, {"rows": n, "row": row, "families": family, "images": image, "objects": obj,
                   "measurements": features}


def _quotients(top: np.ndarray, bottom: np.ndarray) -> np.ndarray:
    valid = np.isfinite(top) & np.isfinite(bottom) & (bottom != 0)
    with np.errstate(over="ignore"):
        return np.divide(top, bottom, where=valid, out=np.full(top.shape, np.nan))


def _scale_diagnostics(wells, image, matched, quotients, nuclear, cytoplasm):
    eligible = (matched[:, 1:] > 0).all(axis=1) & np.isfinite(matched[:, 1:]).all(axis=1)
    positive_pairs = matched[eligible]
    factors = positive_pairs[:, 1:3] / positive_pairs[:, 3:5]
    relative = factors[:, 0] / factors[:, 1]
    defined = np.isfinite(quotients)
    signed_positive = defined & (quotients > POSITIVE_RATIO) & (nuclear < 0) & (cytoplasm < 0)
    by_well = {}
    for index, well in enumerate(wells):
        selected = image == index
        ratios = relative[positive_pairs[:, 0] == index]
        by_well[well["well"]] = {
            "positive_matched_pairs": int(ratios.size),
            "median_relative_factor": float(np.median(ratios)) if ratios.size else None,
            "undefined_quotients": int((selected & ~defined).sum()),
            "positive_with_negative_means": int((selected & signed_positive).sum()),
        }
    return {
        "median_relative_nuclear_to_cytoplasm_gain": float(np.median(relative)),
        "median_nuclear_reference_factor": float(np.median(factors[:, 0])),
        "median_cytoplasm_reference_factor": float(np.median(factors[:, 1])),
        "positive_with_negative_means": int(signed_positive.sum()),
        "by_well": by_well,
    }


def _decision(wells, image, ratios, details, source):
    positive = np.isfinite(ratios) & (ratios > POSITIVE_RATIO)
    controls = {}
    for label, code in (("positive", 1.0), ("negative", 0.0)):
        selected = np.isin(image, [index for index, well in enumerate(wells) if well["control"] == code])
        count, total = int(positive[selected].sum()), int(selected.sum())
        controls[label] = {"positive": count, "cells": total, "fraction": count / total}
    details["controls"] = controls
    if controls["positive"]["fraction"] < MIN_POSITIVE_CONTROL:
        raise Fail(f"{source}: pooled positive-control fraction below {MIN_POSITIVE_CONTROL}")
    if controls["negative"]["fraction"] > MAX_NEGATIVE_CONTROL:
        raise Fail(f"{source}: pooled negative-control fraction above {MAX_NEGATIVE_CONTROL}")

    series = {}
    expected = None
    for index, well in enumerate(wells):
        if well["control"] != 0.5 or well["dose"] <= 0:
            continue
        selected = image == index
        count, total = int(positive[selected].sum()), int(selected.sum())
        series[well["well"]] = {"dose": well["dose"], "positive": count, "cells": total}
        if count / total >= MIN_DOSE_FRACTION and (expected is None or well["dose"] < expected[0]):
            expected = (well["dose"], count / total)
    details["series"] = series
    details["expected"] = {"minimum_dose": expected[0], "positive_percentage": expected[1]} if expected else None
    return expected


def _validate_assets(wells, ref):
    panel = {well["well"] for well in wells}
    if (len(wells) != 26 or len(panel) != 26 or panel != set(ref["well"])
            or len(ref["well"]) != REFERENCE_ROWS
            or not all(np.isfinite(ref[field]).all() for field in ("x", "y", "nuclear", "cytoplasm"))
            or not all(math.isfinite(well["dose"]) for well in wells)
            or {well["control"] for well in wells} != {0, 0.5, 1}
            or sum(well["control"] == 0.5 and well["dose"] > 0 for well in wells) != 9):
        raise ValueError("Incomplete or inconsistent verifier reference and well metadata")


def score(output_dir: Path, reference_path: Path, metadata_path: Path) -> dict[str, Any]:
    """Return {"reward": float, ...details}; never raises for a malformed submission."""
    details: dict[str, Any] = {}
    try:
        reward = _score(output_dir, reference_path, metadata_path, details)
    except Fail as exc:
        return {"reward": 0.0, "reason": str(exc), **details}
    return {"reward": reward, "reason": "passed", **details}


def _score(output_dir: Path, reference_path: Path, metadata_path: Path, details: dict[str, Any]) -> float:
    wells = _read_wells(metadata_path)
    ref = _read_reference(reference_path)
    _validate_assets(wells, ref)
    answer = _read_answer(output_dir / "answer.json")
    tables = {name: Table(name, *_read_table(output_dir / name)) for name in CSV_NAMES}
    nuc, cyt, cel = tables["Nuclei.csv"], tables["Cytoplasm.csv"], tables["Cells.csv"]
    details["gfp_columns"] = [nuc.gfp_column, cyt.gfp_column]

    # Wells: ImageNumber in metadata order, from 1 (CellProfiler) or 0.
    numbers = set().union(*(set(t.image.tolist()) for t in tables.values()))
    base = 0 if 0 in numbers else 1
    allowed = set(range(base, base + len(wells)))
    if not numbers <= allowed:
        raise Fail(f"ImageNumber outside {base}..{base + len(wells) - 1}: {sorted(numbers - allowed)[:5]}")
    details["image_number_base"] = base
    missing = {name: [wells[number - base]["well"] for number in sorted(allowed - set(table.image.tolist()))]
               for name, table in tables.items()}
    if any(missing.values()):
        details["missing_wells"] = missing
        raise Fail(f"missing wells: {missing}")

    # Linkage: the three tables describe the same cells.
    nkeys = set(nuc.keys)
    for other in (cyt, cel):
        shared = len(nkeys & set(other.keys))
        overlap = shared / max(len(nkeys), len(other.keys))
        details[f"key_overlap_{other.name[:-4].lower()}"] = round(overlap, 4)
        if overlap < MIN_KEY_OVERLAP:
            raise Fail(f"{other.name} and Nuclei.csv share {overlap:.3f} of their (ImageNumber, ObjectNumber) keys")

    # Grounding: nuclei match independent reference nuclei; GFP means correlate with theirs.
    cyto_of_nucleus = np.array([cyt.gfp[cyt.index[k]] if k in cyt.index else math.nan for k in nuc.keys])
    measured_ratios = _quotients(nuc.gfp, cyto_of_nucleus)
    supported = np.isfinite(measured_ratios) & np.array([key in cel.index for key in nuc.keys])
    coverage = {}
    in_image = _in_image(nuc)
    matched = 0
    pairs: list[tuple[int, float, float, float, float]] = []  # well, submitted and reference nuclear, cytoplasm
    for k, w in enumerate(wells):
        rsel = np.flatnonzero(ref["well"] == w["well"])
        submitted = nuc.image == base + k
        ssel = np.flatnonzero(submitted & in_image)
        found = _match(np.column_stack([nuc.x[ssel], nuc.y[ssel]]), np.column_stack([ref["x"][rsel], ref["y"][rsel]]))
        matched += len(found)
        coverage[w["well"]] = {"submitted": int(submitted.sum()), "reference": len(rsel), "matched": len(found),
                               "supported": sum(bool(supported[ssel[index]]) for index, _ in found)}
        for i, j in found:
            pairs.append((k, nuc.gfp[ssel[i]], cyto_of_nucleus[ssel[i]],
                          ref["nuclear"][rsel[j]], ref["cytoplasm"][rsel[j]]))
    arr = np.array(pairs, dtype=float).reshape(-1, 5)
    recall = matched / len(ref["well"])
    precision = matched / len(nuc.rows)
    grounding = {"matched": matched, "recall": round(recall, 4), "precision": round(precision, 4)}
    checks = []
    for label, s, r, minimum in (("nuclear", 1, 3, MIN_NUCLEAR_CORR), ("cytoplasm", 2, 4, MIN_CYTOPLASM_CORR)):
        ok = np.isfinite(arr[:, [s, r]]).all(axis=1)
        share = float(ok.mean()) if len(arr) else 0.0
        corr = _pearson(arr[ok, s], arr[ok, r])
        grounding[f"{label}_gfp_corr"] = round(corr, 4) if math.isfinite(corr) else None
        grounding[f"{label}_measured_share"] = round(share, 4)
        checks.append((label, corr, share, minimum))
    rank_corr, positive_share = _within_well_rank_corr(arr[:, 1], arr[:, 2], arr[:, 3], arr[:, 4], arr[:, 0])
    grounding["within_well_rank_corr"] = round(rank_corr, 4) if math.isfinite(rank_corr) else None
    grounding["positive_means_share"] = round(positive_share, 4)
    grounding["margins"] = {"recall": recall - MIN_RECALL, "precision": precision - MIN_PRECISION,
                            "within_well_rank_corr": rank_corr - MIN_RANK_CORR if math.isfinite(rank_corr) else None}
    details["well_support"] = coverage
    details["grounding"] = grounding
    if recall < MIN_RECALL:
        raise Fail(f"only {recall:.3f} of the reference nuclei have a submitted nucleus within {MATCH_RADIUS_PX:g} px")
    if precision < MIN_PRECISION:
        raise Fail(f"only {precision:.3f} of the submitted nuclei match a reference nucleus")
    for well, counts in coverage.items():
        if counts["supported"] < MIN_WELL_SUPPORT * max(counts["reference"], counts["submitted"]):
            raise Fail(f"insufficient matched measurements in {well}: {counts}")
    for label, corr, share, minimum in checks:
        if share < MIN_MEASURED_SHARE:
            raise Fail(f"{label} mean GFP is missing for {1 - share:.3f} of the matched nuclei")
        if not math.isfinite(corr) or corr < minimum:
            raise Fail(f"{label} mean GFP correlates {corr:.3f} with the reference measurement (needs {minimum})")
    if positive_share < MIN_POSITIVE_MEANS_SHARE:
        raise Fail(f"only {positive_share:.3f} of the matched cells have positive nuclear and cytoplasm mean GFP "
                   f"(needs {MIN_POSITIVE_MEANS_SHARE})")
    if not math.isfinite(rank_corr) or rank_corr < MIN_RANK_CORR:
        raise Fail(f"within each well, the ranks of nuclear / cytoplasm mean GFP correlate {rank_corr:.3f} with the "
                   f"reference cells' (needs {MIN_RANK_CORR})")

    # Ratio: Math_IntensityRatio is the nuclear mean over the cytoplasm mean of the same cell.
    nuc_of_cyto = np.array([nuc.gfp[nuc.index[k]] if k in nuc.index else math.nan for k in cyt.keys])
    for table, quotient in ((nuc, measured_ratios), (cyt, _quotients(nuc_of_cyto, cyt.gfp))):
        with np.errstate(invalid="ignore"):
            defined = np.isfinite(quotient)
            close = np.isfinite(table.ratio) & (np.abs(table.ratio - quotient) <= RATIO_REL_TOL * np.abs(quotient))
        consistent = np.where(defined, close, np.isnan(table.ratio) | (table.ratio == 0))
        share = float(consistent.mean())
        details[f"ratio_consistent_{table.name[:-4].lower()}"] = round(share, 4)
        if share < MIN_RATIO_CONSISTENT:
            raise Fail(f"{table.name}: Math_IntensityRatio equals nuclear / cytoplasm mean GFP in only {share:.3f} of the rows")

    details["scale_diagnostics"] = _scale_diagnostics(
        wells, nuc.image - base, arr, measured_ratios, nuc.gfp, cyto_of_nucleus
    )
    details["from_means"] = {}
    expected = _decision(wells, nuc.image - base, nuc.ratio, details, "Nuclei.csv ratios")
    measured = _decision(wells, nuc.image - base, measured_ratios, details["from_means"], "linked means")
    if (expected[0] if expected else None) != (measured[0] if measured else None):
        raise Fail("Nuclei.csv ratios and linked means give different minimum doses")
    if expected and abs(expected[1] - measured[1]) > FRACTION_TOL:
        raise Fail("Nuclei.csv ratios and linked means disagree on the fraction at the minimum dose")
    dose, fraction = answer["minimum_dose"], answer["positive_percentage"]
    if expected is None:
        if dose is not None or fraction is not None:
            raise Fail("no dose reaches 0.80 in the submitted tables, so both answers must be null")
    else:
        if dose is None or abs(dose - expected[0]) > 1e-6:
            raise Fail(f"minimum_dose {dose!r}; the submitted tables give {expected[0]:g}")
        if fraction is None or abs(fraction - expected[1]) > FRACTION_TOL:
            raise Fail(f"positive_percentage {fraction!r}; the submitted tables give {expected[1]:.4f}")
        if abs(fraction - measured[1]) > FRACTION_TOL:
            raise Fail(f"positive_percentage {fraction!r}; the linked means give {measured[1]:.4f}")

    structure = {name: _structure(name, table, nuc) for name, table in tables.items()}
    details["structure"] = {name: {"score": round(s, 4), **d} for name, (s, d) in structure.items()}
    table_score = sum(s for s, _ in structure.values()) / len(structure)
    return round(0.60 + 0.40 * table_score, 6)
