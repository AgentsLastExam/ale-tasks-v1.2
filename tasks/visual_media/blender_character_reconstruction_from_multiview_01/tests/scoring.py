"""The measures of the reconstruction, on geometry Blender exported (blender_probe.py).

Everything is in Blender's +Z-up world, after the default importers: OBJ (forward -Z, up +Y)
and glTF (+Y up). Distances are in world units; the reference character is 10.0 units tall.

- Geometry, the F-score at TAU (1% of the height). Both surfaces are sampled uniformly by area
  (SAMPLES points each, fixed seeds); precision is the share of the candidate's points within
  TAU of the reference's, recall the share of the reference's within TAU of the candidate's.
  Sampling the surface, not the vertices, makes it independent of the mesh density. The
  candidate is first brought to the reference's size: it is scored at SCALE_STEPS sizes across
  the guide's scale tolerance (0.95 to 1.05 of the reference, 0.5% apart), each undone about its
  feet point (the bottom centre of its bounding box), and the best F-score counts, so a scale
  error the guide allows is not charged to geometry as well (the silhouettes and the bounding
  box still show it).
- Orientation: the candidate is also scored, the same way, turned 180 degrees about the
  vertical axis through its feet point. If that copy fits better than the candidate as
  delivered and its F-score reaches ORIENTATION_MIN_FSCORE, the character faces +Y instead of
  the guide's -Y and the geometry score is 0. Below that level a rough model's front and back
  are not told apart reliably, so the check is not applied: models that face -Y but fit better
  turned reach 0.548 that way (gpt-5.6-luna's GLB) and 0.620 (v1.1's kimi-k3 run), while the
  v1.1 atlas-alpha models, nearly the same front and back, fit 0.66 or better as delivered and
  so are caught when turned (atlas-alpha high's turned-back copy fits only 1.2% better).
- Silhouette: per view, rasterize both unscaled surfaces at the staged camera and resolution.
  Compare opaque triangle coverage, including enclosed negative space, independently of shading.
- Bounding box: v1.1's measure with the centre compared in X and Y only (the guide's feet are
  on Z = 0, so a scale within the guide's tolerance moves the centre in Z): 0.4 x centre score
  (falls to 0 at 4 x the guide's 0.05 offset) + 0.6 x the mean per-axis extent score (falls to 0
  at 35% off).
- Consistency of the GLB and final.blend with the OBJ: the share of COVERAGE_SAMPLES points of
  the OBJ's surface within COVERAGE_DISTANCE of the other file's surface (exact distances,
  computed in Blender), a local check for missing parts, and for the GLB its box against the OBJ's.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

TAU = 0.1
SAMPLES = 200_000
ORIENTATION_MIN_FSCORE = 0.65
SCALE_STEPS = 21
COVERAGE_SAMPLES = 20_000
COVERAGE_DISTANCE = 0.1
COVERAGE_MIN = 0.90
GLB_BBOX_TOLERANCE = 0.25
LOCAL_DISTANCE = 0.25
LOCAL_SAMPLES = 100
LOCAL_MIN = 0.50


def clean(vertices: np.ndarray, triangles: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Triangles with three finite vertices and a positive area."""
    if len(triangles) == 0:
        return vertices, triangles
    corners = vertices[triangles]
    finite = np.isfinite(corners).all(axis=(1, 2))
    triangles = triangles[finite]
    corners = corners[finite]
    area = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    return vertices, triangles[area > 0]


def sample_surface(vertices: np.ndarray, triangles: np.ndarray, count: int, seed: int) -> np.ndarray:
    """count points uniformly distributed over the surface's area (none for no surface)."""
    vertices, triangles = clean(vertices, triangles)
    if len(triangles) == 0:
        return np.zeros((0, 3))
    a, b, c = (vertices[triangles[:, i]] for i in range(3))
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    rng = np.random.default_rng(seed)
    cumulative = np.cumsum(area)
    chosen = np.searchsorted(cumulative, rng.random(count) * cumulative[-1], side="right")
    chosen = np.minimum(chosen, len(area) - 1)
    u, v = rng.random(count), rng.random(count)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    return a[chosen] + u[:, None] * (b - a)[chosen] + v[:, None] * (c - a)[chosen]


def within(points: np.ndarray, tree: cKDTree, distance: float) -> float:
    if len(points) == 0:
        return 0.0
    found, _ = tree.query(points, distance_upper_bound=distance)
    return float(np.isfinite(found).mean())


def fscore(candidate: np.ndarray, reference: np.ndarray, reference_tree: cKDTree) -> dict:
    if len(candidate) == 0:
        return {"precision": 0.0, "recall": 0.0, "fscore": 0.0}
    precision = within(candidate, reference_tree, TAU)
    recall = within(reference, cKDTree(candidate), TAU)
    f = 2 * precision * recall / (precision + recall) if precision + recall > 0 else 0.0
    return {"precision": precision, "recall": recall, "fscore": float(f)}


def best_fscore(candidate: np.ndarray, reference: np.ndarray, tree: cKDTree, feet: np.ndarray,
                sizes: list[float]) -> dict:
    """The best F-score over the sizes (candidate relative to reference), undone about feet."""
    best: dict | None = None
    for size in sizes:
        result = fscore(feet + (candidate - feet) / size, reference, tree)
        if best is None or result["fscore"] > best["fscore"]:
            best = dict(result, size=float(size))
    return best


def geometry_score(candidate: np.ndarray, candidate_vertices: np.ndarray, reference: np.ndarray,
                   scale_range: tuple[float, float]) -> dict:
    """F-score at the best size within scale_range, 0 when the turned-round copy fits better at a
    level where front and back can be told apart (ORIENTATION_MIN_FSCORE)."""
    if len(candidate) == 0:
        return {"precision": 0.0, "recall": 0.0, "fscore": 0.0, "fscore_unscaled": 0.0, "size": 1.0,
                "fscore_rotated": 0.0, "faces_back": False, "score": 0.0}
    tree = cKDTree(reference)
    # 1.0 first, then outwards, so that a tie keeps the size closest to the candidate's own.
    sizes = sorted({round(float(s), 6) for s in np.linspace(*scale_range, SCALE_STEPS)} | {1.0},
                   key=lambda s: abs(s - 1.0))
    finite = candidate_vertices[np.isfinite(candidate_vertices).all(axis=1)]
    lo, hi = finite.min(axis=0), finite.max(axis=0)
    feet = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    result = best_fscore(candidate, reference, tree, feet, sizes)
    result["fscore_unscaled"] = fscore(candidate, reference, tree)["fscore"]
    turned = candidate.copy()
    turned[:, 0] = 2 * feet[0] - turned[:, 0]
    turned[:, 1] = 2 * feet[1] - turned[:, 1]
    rotated = best_fscore(turned, reference, tree, feet, sizes)["fscore"]
    faces_back = rotated >= ORIENTATION_MIN_FSCORE and rotated > result["fscore"]
    result.update(fscore_rotated=rotated, faces_back=bool(faces_back),
                  score=0.0 if faces_back else result["fscore"])
    return result


def companion_coverage(points: np.ndarray, distances: np.ndarray) -> tuple[float, float]:
    """Global agreement and worst local agreement, both measured from the OBJ."""
    if distances.shape != (len(points),) or len(points) < LOCAL_SAMPLES:
        raise ValueError("Incomplete companion distance query")
    global_share = float(np.mean(distances <= COVERAGE_DISTANCE))
    nearby = distances <= LOCAL_DISTANCE
    if nearby.all():
        return global_share, 1.0
    neighbors = cKDTree(points).query(points, k=LOCAL_SAMPLES)[1]
    return global_share, float(nearby[neighbors].mean(axis=1).min())


def clip_polygon(polygon, axis, boundary, direction):
    """Clip a convex polygon to one plane of the camera volume."""
    clipped = []
    previous = polygon[-1]
    for current in polygon:
        inside = direction * (current[axis] - boundary) >= 0
        if inside != (direction * (previous[axis] - boundary) >= 0):
            fraction = (boundary - previous[axis]) / (current[axis] - previous[axis])
            clipped.append(previous + fraction * (current - previous))
        if inside:
            clipped.append(current)
        previous = current
    return clipped


def silhouette(vertices: np.ndarray, triangles: np.ndarray, view: dict, resolution) -> np.ndarray:
    """Union of two-sided triangles in a Blender orthographic camera (local -Z forward)."""
    if view["camera_type"] != "ORTHO":
        raise ValueError("Expected orthographic validation cameras")
    width, height = resolution
    rotation = Rotation.from_euler("xyz", view["camera_rotation_euler"]).as_matrix()
    projected = (vertices - view["camera_position"]) @ rotation
    pixels = max(width, height) / view["orthographic_scale"]
    projected *= [pixels, -pixels, -1]
    projected += [(width - 1) / 2, (height - 1) / 2, 0]
    near, far = view["clip_range"]
    lower = np.array([-0.5, -0.5, near])
    upper = np.array([width - 0.5, height - 0.5, far])
    mask = Image.new("1", (width, height))
    draw = ImageDraw.Draw(mask)
    for start in range(0, len(triangles), 16384):
        faces = projected[triangles[start:start + 16384]]
        inside = ((faces >= lower) & (faces <= upper)).all(axis=(1, 2))
        for corners in np.rint(faces[inside, :, :2]).reshape(-1, 6).tolist():
            draw.polygon(corners, fill=1)
        crossing = faces[~inside]
        visible = ((crossing.max(axis=1) >= lower) & (crossing.min(axis=1) <= upper)).all(axis=1)
        for polygon in crossing[visible]:
            for axis in range(3):
                polygon = clip_polygon(polygon, axis, lower[axis], 1)
                if polygon:
                    polygon = clip_polygon(polygon, axis, upper[axis], -1)
                if not polygon:
                    break
            if len(polygon) >= 3:
                draw.polygon(np.rint(np.asarray(polygon)[:, :2]).flatten().tolist(), fill=1)
    return np.asarray(mask, dtype=bool)


def silhouette_scores(candidate: tuple, reference: tuple, views: dict) -> dict:
    candidate = clean(*candidate)
    reference = clean(*reference)
    scores = {}
    for view in views["per_view_cameras"]:
        target = silhouette(*reference, view, views["render_resolution"])
        if not target.any():
            raise ValueError(f"Empty reference silhouette: {view['view_name']}")
        scores[view["view_name"]] = iou(target, silhouette(*candidate, view, views["render_resolution"]))
    return scores


def iou(a: np.ndarray, b: np.ndarray) -> float:
    union = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / union) if union else 0.0


def bbox_score(vertices: np.ndarray, guide: dict) -> dict:
    box = guide["computed_bounding_box"]
    ref_center = np.asarray(box["center"], dtype=np.float64)
    ref_extent = np.asarray(box["extent"], dtype=np.float64)
    limit = float(guide["allowed_bounding_box_ranges"]["max_center_offset_world_units"])
    finite = vertices[np.isfinite(vertices).all(axis=1)]
    lo, hi = finite.min(axis=0), finite.max(axis=0)
    center, extent = (lo + hi) / 2, hi - lo
    offset = float(np.linalg.norm(center[:2] - ref_center[:2]))
    center_score = float(np.clip(1 - offset / (4 * limit), 0, 1))
    ratios = extent / np.maximum(ref_extent, 1e-6)
    extent_scores = np.clip(1 - np.abs(ratios - 1) / 0.35, 0, 1)
    return {"min": lo.tolist(), "max": hi.tolist(), "center_offset_xy": offset,
            "center_score": center_score, "extent_ratios": ratios.tolist(),
            "score": float(0.4 * center_score + 0.6 * extent_scores.mean())}
