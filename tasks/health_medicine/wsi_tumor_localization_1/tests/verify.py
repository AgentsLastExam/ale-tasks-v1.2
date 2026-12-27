"""Score output/prediction.json, one level-0 point, against the annotated tumor (score_point.py).

A separate verifier reads only the collected deliverable, with its own copy of the annotation
(assets/tumor_001.xml) and of v1.1's ground_truth.json (assets/), whose centroid cross-checks the
parse; its tolerance_pixels (10000) is v1.1's ramp and is not used.

Anything that is not a regular file holding a JSON object with finite numeric x and y scores 0
with the reason, and point_valid 0: no file, a link, a FIFO or a directory (opened without
following links or blocking), a file over 64 MB, bytes that are not UTF-8 JSON (a UTF-8
byte-order mark is accepted), JSON Python cannot hold (an integer literal over 4300 digits,
nesting past the recursion limit), a top-level value that is not an object, a missing x or y, or
one that is not an int or float (a string, null, true or false: v1.1 took true as 1) or is not
finite (NaN, Infinity, an integer beyond the float range). Other keys are ignored. For a parsed
point, in_bounds checks the level-0 dimensions asserted by environment/smoke_test.py. Off-slide
points score 0. An unusable reference is a verifier error: it raises and no reward is written.
"""

import json
import math
import os
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # test.sh runs Python isolated (-I), which leaves this directory out

from orbit_verify import write  # noqa: E402
from score_point import distance_to_tumor, parse_annotation, reward_for_distance, union_centroid  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/output/prediction.json")
MAX_BYTES = 64 * 1024 * 1024
SLIDE_WIDTH, SLIDE_HEIGHT = 97792, 221184


def read_delivery(path: Path):
    """(parsed JSON, None) for a readable delivery, else (None, why it scores 0)."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None, f"missing output: {path}"
    if not stat.S_ISREG(info.st_mode):
        return None, f"output is not a regular file (mode {stat.filemode(info.st_mode)})"
    if info.st_size > MAX_BYTES:
        return None, f"output is {info.st_size} bytes, more than {MAX_BYTES}"
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None, "output is not a regular file"
        data = handle.read(MAX_BYTES + 1)
    try:
        return json.loads(data.decode("utf-8-sig")), None
    except (ValueError, RecursionError) as exc:  # bad UTF-8 or JSON, an over-long integer, deep nesting
        return None, f"invalid JSON: {type(exc).__name__}: {str(exc)[:200]}"


def coordinate(delivery: dict, key: str):
    """(finite float, None), or (None, why the value is not one)."""
    if key not in delivery:
        return None, f"no {key!r} key"
    value = delivery[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, f"{key!r} is {type(value).__name__}, not a number"
    try:
        number = float(value)
    except OverflowError:
        return None, f"{key!r} is an integer beyond the float range"
    if not math.isfinite(number):
        return None, f"{key!r} is not finite"
    return number, None


rings = parse_annotation((HERE / "assets" / "tumor_001.xml").read_bytes())
truth = json.loads((HERE / "assets" / "ground_truth.json").read_text(encoding="utf-8"))
cx, cy = union_centroid(rings)
if len(rings) != 2 or math.hypot(cx - truth["centroid_x"], cy - truth["centroid_y"]) > 1.0:
    raise RuntimeError(f"annotation parse disagrees with ground_truth.json: {len(rings)} rings, centroid {cx}, {cy}")

delivery, problem = read_delivery(OUTPUT)
point = None
if problem is None and not isinstance(delivery, dict):
    problem = f"top-level JSON is {type(delivery).__name__}, not an object"
if problem is None:
    x, problem = coordinate(delivery, "x")
    if problem is None:
        y, problem = coordinate(delivery, "y")
        point = (x, y) if problem is None else None
if point is None:
    write({"reward": 0.0, "point_valid": 0, "error": problem})
elif not (0 <= point[0] < SLIDE_WIDTH and 0 <= point[1] < SLIDE_HEIGHT):
    write({"reward": 0.0, "point_valid": 1, "in_bounds": 0, "x": point[0], "y": point[1],
           "error": "point outside level-0 slide bounds"})
else:
    distance = distance_to_tumor(*point, rings)
    write({
        "reward": reward_for_distance(distance),
        "point_valid": 1,
        "in_bounds": 1,
        "x": point[0],
        "y": point[1],
        "distance_px": round(distance, 1),
    })
