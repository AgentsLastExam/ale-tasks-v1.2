"""Object-level scoring of the red-colony table against the hidden 3-class annotation.

The annotation (assets/annotation.csv) was made by eye on 6-1.jpg, from crops of every candidate
colony, independently of v1.1's reference. Each row is one colony with its centre and a class:

- red: pink-to-red pigment plainly visible, salmon-pink included; the agent must report it;
- optional: very pale pink, or pale peach or beige with only a faint warm tint, or a red colony
  whose centroid lies on the mask edge (1.4 px inside, so a segmentation decides whether it is
  in): either way is right;
- not_red: cream, yellow or white colony; a row on it is an error.

At load time, the disputed faint-pigment mark is treated as optional. Its centre and
identity are retained for one-to-one matching and duplicate detection.

White dots and white colonies elsewhere are not listed: a row on one matches no annotated colony
and is an error like any other unmatched row.

Rows are matched to annotated colonies one to one within MATCH_RADIUS_PX of the annotated centre,
with the most matches and then the least total distance (scipy's linear_sum_assignment). 8 px is
about one colony radius: red colonies have equivalent radii of 6 to 16 px (median 9); the rows
v1.1's careful runs put on a colony lie within 4.4 px of its annotated centre (1.8 px at the
90th percentile), and measuring only the inside part of a colony cut by the mask edge moves its
centroid by under 3 px.

Errors are rows that match no annotated colony (off-colony rows and second rows on one colony)
and rows matched to a not_red colony. Misses are red colonies no row matches. The table passes
when answer.json's integer colony_count equals the number of rows, there is at least one row,
misses <= MAX_MISSED_RED and errors <= MAX_ERRORS. Two of each leaves room for honest
differences of judgement and segmentation (a touching pair read as one colony, an oval colony
split in two, a colour at the class boundary called the other way); the strict and the inclusive
readings and v1.1's four careful runs (R09, R27, R30, R31) have none, while the public example
pipeline's output, v1.1 run R17 and tables shifted by one colony
radius fail. Required-object recall and mean distance on matched required objects are
diagnostics only. Optional objects do not improve either measurement.
"""

from __future__ import annotations

import csv
import io
import json
import math

import numpy as np
from scipy.optimize import linear_sum_assignment

MATCH_RADIUS_PX = 8.0
MAX_MISSED_RED = 2
MAX_ERRORS = 2
MAX_ROWS = 20000
X_COLUMN, Y_COLUMN = "Location_Center_X", "Location_Center_Y"
CLASSES = ("red", "optional", "not_red")
DISPUTED_MARK_ID = 73
DISPUTED_MARK_CENTRE = (513.3, 784.2)
LISTED = 25  # objects listed per kind in the report


class Invalid(ValueError):
    """A deliverable that does not follow the instruction's format."""


def load_annotation(text: str) -> list[dict]:
    rows = list(csv.DictReader(io.StringIO(text)))
    objects = [{"id": int(r["id"]), "x": float(r["x"]), "y": float(r["y"]), "class": r["class"]} for r in rows]
    if not objects or any(o["class"] not in CLASSES for o in objects):
        raise RuntimeError("annotation has no objects or an unknown class")
    for obj in objects:
        if obj["id"] == DISPUTED_MARK_ID:
            if (obj["x"], obj["y"]) != DISPUTED_MARK_CENTRE or obj["class"] == "not_red":
                raise RuntimeError("disputed mark does not agree with the plate annotation")
            obj["class"] = "optional"
    return objects


def _text(data: bytes, name: str) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Invalid(f"{name} is not UTF-8 text: {exc}") from None


def parse_count(data: bytes) -> int:
    text = _text(data, "answer.json")
    try:
        payload = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise Invalid(f"cannot parse answer.json: {exc}") from None
    if not isinstance(payload, dict):
        raise Invalid("answer.json is not a JSON object")
    value = payload.get("colony_count")
    if isinstance(value, bool) or not isinstance(value, int):
        raise Invalid(f"colony_count must be an integer, got {value!r:.40}")
    return value


def parse_centroids(data: bytes) -> np.ndarray:
    reader = csv.reader(io.StringIO(_text(data, "RedColonies.csv"), newline=""))
    try:
        rows = [row for row in reader if any(field.strip() for field in row)]
    except csv.Error as exc:
        raise Invalid(f"cannot parse RedColonies.csv: {exc}") from None
    if not rows:
        raise Invalid("RedColonies.csv is empty")
    header = [name.strip() for name in rows[0]]
    missing = [name for name in (X_COLUMN, Y_COLUMN) if name not in header]
    if missing:
        raise Invalid(f"RedColonies.csv lacks the column(s) {', '.join(missing)}")
    ix, iy = header.index(X_COLUMN), header.index(Y_COLUMN)
    if len(rows) - 1 > MAX_ROWS:
        raise Invalid(f"RedColonies.csv has {len(rows) - 1} rows, more than {MAX_ROWS}")
    points = []
    for number, row in enumerate(rows[1:], 2):
        if len(row) <= max(ix, iy):
            raise Invalid(f"RedColonies.csv line {number} has {len(row)} fields, too few for the centroid columns")
        try:
            x, y = float(row[ix]), float(row[iy])
        except ValueError:
            raise Invalid(f"RedColonies.csv line {number} has a non-numeric centroid: {row[ix]!r:.20}, {row[iy]!r:.20}") from None
        if not (math.isfinite(x) and math.isfinite(y)):
            raise Invalid(f"RedColonies.csv line {number} has a non-finite centroid")
        points.append((x, y))
    return np.asarray(points, dtype=float).reshape(-1, 2)


def match(points: np.ndarray, objects: list[dict]) -> dict[int, int]:
    """One-to-one matching within the radius: row index -> object index."""
    if len(points) == 0:
        return {}
    centres = np.array([(o["x"], o["y"]) for o in objects])
    distance = np.hypot(points[:, None, 0] - centres[None, :, 0], points[:, None, 1] - centres[None, :, 1])
    cost = np.where(distance <= MATCH_RADIUS_PX, distance, 1e6)
    rows, cols = linear_sum_assignment(cost)
    return {int(r): int(c) for r, c in zip(rows, cols) if distance[r, c] <= MATCH_RADIUS_PX}


def _where(p) -> list[float]:
    return [round(float(p[0]), 1), round(float(p[1]), 1)]


def score(answer: bytes, table: bytes, objects: list[dict]) -> dict:
    """Score the two deliverables; raises Invalid for a malformed one."""
    count = parse_count(answer)
    points = parse_centroids(table)
    matched = match(points, objects)
    taken = set(matched.values())
    centres = np.array([(o["x"], o["y"]) for o in objects])
    found = {o["id"] for j, o in enumerate(objects) if j in taken}
    missed = [o for o in objects if o["class"] == "red" and o["id"] not in found]
    on_not_red, duplicate, off_colony = [], [], []
    for i, p in enumerate(points):
        if i in matched:
            if objects[matched[i]]["class"] == "not_red":
                on_not_red.append({"row": _where(p), "colony": objects[matched[i]]["id"]})
            continue
        d = np.hypot(centres[:, 0] - p[0], centres[:, 1] - p[1])
        j = int(d.argmin())
        if d[j] <= MATCH_RADIUS_PX:
            duplicate.append({"row": _where(p), "colony": objects[j]["id"]})
        else:
            off_colony.append(_where(p))
    errors = len(on_not_red) + len(duplicate) + len(off_colony)
    checks = {
        "count_equals_rows": count == len(points),
        "has_rows": len(points) > 0,
        "missed_red_within_limit": len(missed) <= MAX_MISSED_RED,
        "errors_within_limit": errors <= MAX_ERRORS,
    }
    passed = all(checks.values())
    red_total = sum(obj["class"] == "red" for obj in objects)
    red_distances = [
        math.dist(points[row], centres[index])
        for row, index in matched.items() if objects[index]["class"] == "red"
    ]
    return {
        "reward": 1.0 if passed else 0.0,
        "colony_count": count,
        "rows": int(len(points)),
        "red_total": red_total,
        "red_found": len(red_distances),
        "red_recall": len(red_distances) / red_total if red_total else None,
        "mean_red_distance_px": math.fsum(red_distances) / len(red_distances) if red_distances else None,
        "missed_red": len(missed),
        "optional_reported": sum(o["class"] == "optional" and o["id"] in found for o in objects),
        "errors": errors,
        "report": {
            "checks": checks,
            "limits": {"match_radius_px": MATCH_RADIUS_PX, "max_missed_red": MAX_MISSED_RED, "max_errors": MAX_ERRORS},
            "missed_red_colonies": [{"colony": o["id"], "at": [o["x"], o["y"]]} for o in missed][:LISTED],
            "rows_on_not_red_colonies": on_not_red[:LISTED],
            "second_rows_on_one_colony": duplicate[:LISTED],
            "rows_on_no_annotated_colony": off_colony[:LISTED],
        },
    }
