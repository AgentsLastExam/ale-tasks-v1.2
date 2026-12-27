"""Measures for verify.py: OBJ parsing, prop pose fitting and the render comparisons.

Everything here runs in the verifier's parent process on raw data (vertex arrays, PNG pixels);
nothing from the agent is imported or executed. Parsing an agent file never raises: a file that
cannot be read as asked gives a failing measure.
"""

from __future__ import annotations

import io
import itertools
import math
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

# ---- OBJ files ----

OBJ_MAX_BYTES = 400 * 1024 * 1024


def read_obj(path: Path) -> tuple[np.ndarray, np.ndarray, str | None]:
    """Vertices and triangles (fan-triangulated faces) of an OBJ file.

    Returns (vertices, triangles, error). Only `v` and `f` statements matter; vertex colours after
    x y z, texture and normal indices, negative (relative) indices, MTL references, groups and
    objects are accepted. A file that is not a regular file, is too large, or has no finite vertex
    gives empty arrays and an error text.
    """
    empty = (np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64))
    try:
        if path.is_symlink() or not path.is_file():
            return (*empty, "missing")
        if path.stat().st_size > OBJ_MAX_BYTES:
            return (*empty, "larger than 400 MB")
        text = path.read_bytes().decode("latin-1")
    except OSError as error:
        return (*empty, f"unreadable: {error}")
    vertices: list[list[float]] = []
    triangles: list[list[int]] = []
    for raw in text.splitlines():
        line = raw.partition('#')[0].strip()
        if line.startswith("v ") or line.startswith("v\t"):
            parts = line.split()
            if len(parts) < 4:
                continue
            try:
                vertices.append([float(parts[1]), float(parts[2]), float(parts[3])])
            except ValueError:
                continue
        elif line.startswith("f ") or line.startswith("f\t"):
            indices = []
            for token in line.split()[1:]:
                head = token.split("/")[0]
                try:
                    index = int(head)
                except ValueError:
                    indices = []
                    break
                if not index or abs(index) > OBJ_MAX_BYTES:
                    indices = []
                    break
                indices.append(index - 1 if index > 0 else len(vertices) + index)
            for k in range(1, len(indices) - 1):
                triangles.append([indices[0], indices[k], indices[k + 1]])
    if not vertices:
        return (*empty, "no vertex")
    v = np.asarray(vertices, dtype=np.float64)
    finite = np.isfinite(v).all(axis=1)
    t = np.asarray(triangles, dtype=np.int64).reshape(-1, 3)
    if len(t):
        t = t[((t >= 0) & (t < len(v))).all(axis=1)]
        t = t[finite[t].all(axis=1)]
    if not finite.all():
        v = np.where(finite[:, None], v, 0.0)
    if not finite.any():
        return (*empty, "no finite vertex")
    if np.abs(v).max() > np.finfo(np.float32).max:
        return (*empty, "coordinate outside Blender's range")
    return v, t, None


def sample_surface(vertices: np.ndarray, triangles: np.ndarray, count: int, seed: int) -> np.ndarray:
    """Points spread uniformly by area over the triangles."""
    if len(triangles) == 0:
        return vertices[:0]
    a, b, c = (vertices[triangles[:, i]] for i in range(3))
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    if area.sum() <= 0:
        return vertices[:0]
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(triangles), size=count, p=area / area.sum())
    u, w = rng.random(count), rng.random(count)
    flip = u + w > 1
    u[flip], w[flip] = 1 - u[flip], 1 - w[flip]
    return a[pick] + (b[pick] - a[pick]) * u[:, None] + (c[pick] - a[pick]) * w[:, None]


def fraction_within(points: np.ndarray, targets: np.ndarray, distance: float) -> float:
    """Share of points with a target point within distance (0 when either set is empty)."""
    if len(points) == 0 or len(targets) == 0:
        return 0.0
    found, _ = cKDTree(targets).query(points, k=1, distance_upper_bound=distance)
    return float(np.mean(np.isfinite(found)))


def near_faces(points, corners, tolerance):
    """Test perpendicular projections inside triangles and distances to the three edges."""
    normal = np.cross(corners[..., 1, :] - corners[..., 0, :],
                      corners[..., 2, :] - corners[..., 0, :])
    norm = np.linalg.norm(normal, axis=-1)
    plane = np.abs(np.sum(normal * (points - corners[..., 0, :]), axis=-1))
    inside = (norm > 0) & (plane <= tolerance * norm)
    boundary = np.zeros_like(inside)
    for index in range(3):
        edge = corners[..., (index + 1) % 3, :] - corners[..., index, :]
        delta = points - corners[..., index, :]
        inside &= np.sum(np.cross(edge, delta) * normal, axis=-1) >= 0
        fraction = np.sum(delta * edge, axis=-1) / np.maximum(np.sum(edge * edge, axis=-1), 1e-30)
        offset = delta - np.clip(fraction, 0, 1)[..., None] * edge
        boundary |= np.sum(offset * offset, axis=-1) <= tolerance ** 2
    return inside | ((norm > 0) & boundary)


def surface_share(points, vertices, triangles, tolerance):
    """Match area samples to actual faces, not sparse vertices or other random samples."""
    if not len(points) or not len(triangles):
        return 0.0
    faces = vertices[triangles]
    valid = np.any(np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]), axis=1)
    faces = faces[valid]
    if not len(faces):
        return 0.0
    centres = faces.mean(axis=1)
    radii = np.linalg.norm(faces - centres[:, None, :], axis=-1).max(axis=1)
    bins = np.floor(np.log2(np.maximum(radii, tolerance)))
    hit = np.zeros(len(points), dtype=bool)
    for size in np.unique(bins):
        indices = np.flatnonzero(bins == size)
        tree = cKDTree(centres[indices])
        remaining = np.flatnonzero(~hit)
        for start in range(0, len(remaining), 256):
            batch = remaining[start:start + 256]
            for offset in range(0, len(indices), 24):
                ranks = range(offset + 1, min(len(indices), offset + 24) + 1)
                distance, nearest = tree.query(points[batch], k=list(ranks))
                candidates = indices[nearest]
                rows, cols = np.nonzero(distance <= radii[candidates] + tolerance)
                close = near_faces(points[batch[rows]], faces[candidates[rows, cols]], tolerance)
                hit[batch[rows[close]]] = True
                batch = batch[~hit[batch] & (distance[:, -1] <= 2 ** (size + 1) + tolerance)]
                if not len(batch):
                    break
    return float(hit.mean())


def export_surfaces(parts, vertices, triangles, tolerance):
    """Assign whole faces by their corners, so the tabletop cannot drown out a small prop."""
    if len(parts) == 1:
        owners = np.zeros(len(triangles), dtype=int)
    else:
        costs = []
        attached = np.zeros(len(vertices), dtype=bool)
        for scene, _ in parts.values():
            distances, _ = cKDTree(scene).query(vertices)
            inside = ((vertices >= scene.min(axis=0) - tolerance) &
                      (vertices <= scene.max(axis=0) + tolerance)).all(axis=1)
            attached |= inside
            costs.append((distances + (~inside))[triangles].max(axis=1))
        owners = np.argmin(costs, axis=0)
        owners[~attached[triangles].any(axis=1)] = -1
    result = {}
    for index, (name, (scene, faces)) in enumerate(parts.items()):
        exported = triangles[owners == index]
        source = sample_surface(scene, faces, 4096, seed=23)
        target = sample_surface(vertices, exported, 4096, seed=29)
        result[name] = {"covers_scene": surface_share(source, vertices, exported, tolerance),
                        "in_scene": surface_share(target, scene, faces, tolerance)}
    return result


# ---- prop poses ----

SHAPE_P95 = 0.003
SHAPE_MAX = 0.010
SHAPE_EXTENT = 0.006

def kabsch(source: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Rotation R and translation t minimising |R @ source + t - target|."""
    cs, ct = source.mean(axis=0), target.mean(axis=0)
    h = (source - cs).T @ (target - ct)
    u, _, vt = np.linalg.svd(h)
    d = np.sign(np.linalg.det(vt.T @ u.T))
    r = vt.T @ np.diag([1.0, 1.0, d]) @ u.T
    return r, ct - r @ cs


def rotation_z(degrees: float) -> np.ndarray:
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


UPS = [np.eye(3),
       np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]]),    # +90 about X (Blender's default OBJ import)
       np.array([[1.0, 0, 0], [0, 0, 1], [0, -1, 0]]),    # -90 about X
       np.array([[0.0, 0, 1], [0, 1, 0], [-1, 0, 0]]),    # +90 about Y
       np.array([[0.0, 0, -1], [0, 1, 0], [1, 0, 0]]),    # -90 about Y
       np.array([[1.0, 0, 0], [0, -1, 0], [0, 0, -1]])]   # upside down


class SourceMesh:
    """A supplied prop mesh (OBJ coordinates are z-up metres, origin at the scan origin)."""

    def __init__(self, path: Path, samples: int = 120_000):
        vertices, triangles, error = read_obj(path)
        if error:
            raise RuntimeError(f"cannot read the supplied mesh {path}: {error}")
        self.vertices = vertices
        self.points = np.concatenate([vertices, sample_surface(vertices, triangles, samples, seed=7)])
        self.tree = cKDTree(self.points)
        self.low, self.high = vertices.min(axis=0), vertices.max(axis=0)


def icp(source: SourceMesh, points: np.ndarray, r: np.ndarray, t: np.ndarray,
        iterations: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rigid fit of the source surface to the agent's points; returns R, t and distances."""
    for _ in range(iterations):
        local = (points - t) @ r          # agent points in the source frame
        distance, index = source.tree.query(local, k=1)
        keep = distance <= np.percentile(distance, 90) + 1e-9
        r, t = kabsch(source.points[index[keep]], points[keep])
    local = (points - t) @ r
    distance, _ = source.tree.query(local, k=1)
    return r, t, distance


def unordered_pose(source, vertices):
    """The scans have distinct principal moments. Test every proper axis sign combination."""
    original = np.unique(source.vertices, axis=0)
    placed = np.unique(vertices, axis=0)
    if len(original) != len(placed):
        return None
    basis = np.linalg.eigh(np.cov(original.T))[1]
    world = np.linalg.eigh(np.cov(placed.T))[1]
    tree = cKDTree(placed)
    for signs in itertools.product((-1, 1), repeat=3):
        rotation = (world * signs) @ basis.T
        if np.linalg.det(rotation) < 0:
            continue
        transformed = (original - original.mean(axis=0)) @ rotation.T + placed.mean(axis=0)
        distance, indices = tree.query(transformed)
        if distance.max() <= 1e-5 and len(np.unique(indices)) == len(original):
            return kabsch(original, placed[indices])
    return None


def fit_pose(source: SourceMesh, vertices: np.ndarray) -> dict:
    """The rigid pose that puts the supplied mesh where the agent's vertices are.

    The agent's mesh normally keeps the supplied vertex order (Blender's OBJ importer does), and
    then the pose is the exact least-squares fit of corresponding vertices. Check unordered
    rigid correspondence as well before approximating the surface. Otherwise (a remeshed,
    decimated or edited object) the supplied surface is fitted to the agent's vertices by
    nearest-point ICP from 72 starting orientations. The shape check then requires the agent's
    geometry to be the supplied mesh: 95% of its vertices within SHAPE_P95 of the fitted surface,
    all of them within SHAPE_MAX, and its extent in the mesh's own frame within SHAPE_EXTENT of
    the supplied mesh's on every side (a fragment, a rescaled copy or extra geometry fails).
    """
    result: dict = {"method": None, "shape_ok": False}
    if len(vertices) < 10 or not np.isfinite(vertices).all():
        result["error"] = "no usable vertices"
        return result
    pose = None
    if len(vertices) == len(source.vertices):
        r, t = kabsch(source.vertices, vertices)
        residual = np.linalg.norm(source.vertices @ r.T + t - vertices, axis=1)
        if residual.max() <= 1e-5:
            pose = (r, t)
            result["method"] = "corresponding vertices"
    if pose is None:
        pose = unordered_pose(source, vertices)
        result["method"] = "unordered vertices"
    if pose is None:
        vertices = vertices[np.lexsort(vertices.T)]
        rng = np.random.default_rng(3)
        sample = vertices[rng.choice(len(vertices), min(4000, len(vertices)), replace=False)]
        candidates = []
        coarse = sample[:800]
        centre = sample.mean(axis=0)
        for up in UPS:
            for yaw in range(0, 360, 30):
                r0 = rotation_z(yaw) @ up
                t0 = centre - r0 @ source.vertices.mean(axis=0)
                r, t, distance = icp(source, coarse, r0, t0, 12)
                candidates.append((float(distance.mean()), r, t))
        starts, refined = [], []
        for _, rotation, origin in sorted(candidates, key=lambda item: item[0]):
            if any(np.linalg.norm(rotation - previous) < 0.35 for previous in starts):
                continue
            starts.append(rotation)
            rotation, origin, _ = icp(source, sample, rotation, origin, 30)
            rotation, origin, residual = icp(source, vertices, rotation, origin, 15)
            refined.append((float(residual.mean()), rotation, origin))
            if len(refined) == 4:
                break
        pose = min(refined, key=lambda item: item[0])[1:]
        result["method"] = "nearest-point fit"
    r, t = pose
    local = (vertices - t) @ r
    distance, _ = source.tree.query(local, k=1)
    extent = float(max(np.abs(local.min(axis=0) - source.low).max(),
                       np.abs(local.max(axis=0) - source.high).max()))
    result.update(
        rotation=r.tolist(), origin=t.tolist(),
        p95_distance=float(np.percentile(distance, 95)), max_distance=float(distance.max()),
        extent_error=extent, bottom=float(vertices[:, 2].min()))
    result["shape_ok"] = bool(result["p95_distance"] <= SHAPE_P95 and result["max_distance"] <= SHAPE_MAX
                              and extent <= SHAPE_EXTENT)
    up = r @ np.array([0.0, 0.0, 1.0])
    result["tilt_deg"] = float(math.degrees(math.acos(max(-1.0, min(1.0, up[2])))))
    forward = r @ np.array([1.0, 0.0, 0.0])
    result["yaw_deg"] = float(math.degrees(math.atan2(forward[1], forward[0])) % 360.0)
    return result


def angle_difference(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


# ---- images ----

def load_rgb(source: Path | bytes, max_pixels: int = 40_000_000) -> tuple[np.ndarray | None, str | None]:
    """An RGB float array (0-255) of a PNG/JPEG/... image, alpha composited over mid grey: a file
    (not a link), or an image's bytes."""
    try:
        if isinstance(source, bytes):
            if not source:
                return None, "missing"
            source = io.BytesIO(source)
        elif source.is_symlink() or not source.is_file():
            return None, "missing"
        with Image.open(source) as image:
            if image.width * image.height > max_pixels:
                return None, "too many pixels"
            image.load()
            rgba = np.asarray(image.convert("RGBA"), dtype=np.float64)
    except Exception as error:  # any undecodable image is the agent's failure
        return None, f"not a readable image: {type(error).__name__}"
    alpha = rgba[..., 3:4] / 255.0
    return rgba[..., :3] * alpha + 128.0 * (1.0 - alpha), None


def workspace_view(camera, parts):
    """Project world-space bounds into the saved, square-pixel gate frame (top left origin)."""
    matrix = np.array(camera["matrix"], dtype=float)
    matrix[:3, :3] /= np.maximum(np.linalg.norm(matrix[:3, :3], axis=0), 1e-12)
    if abs(np.linalg.det(matrix)) < 1e-10:
        return {"ok": False, "error": "singular camera transform"}
    inverse = np.linalg.inv(matrix)
    near, far = camera["clip"]
    regions, clipped, outside = {}, [], []
    for name, points in parts.items():
        local = points @ inverse[:, :3].T + inverse[:, 3]
        depth = -local[:, 2]
        projected = local @ np.asarray(camera["projection"]).T
        coords = projected[:, :2] / np.maximum(projected[:, 3:4], 1e-12)
        coords = 0.5 + coords * [0.5, -0.5]
        low, high = np.clip([coords.min(axis=0), coords.max(axis=0)], 0, 1)
        if np.any(low >= high):
            inside_table = (np.abs(points.mean(axis=0)[:2]) <= [0.4, 0.6]).all()
            if inside_table:
                outside.append(name)
            continue
        if np.any((depth < near) | (depth > far)):
            clipped.append(name)
        regions[name] = [*low, *high]
    return {"ok": not clipped and not outside and "table" in regions, "clip": camera["clip"],
            "clipped": clipped, "outside": outside, "regions": regions}


def local_agreement(agent, rendered, regions):
    """Compare the saved view locally, smoothing subpixel and sampling noise before Lab."""
    height, width = rendered.shape[:2]

    def filtered(rgb):
        image = Image.fromarray(np.clip(rgb + 0.5, 0, 255).astype(np.uint8))
        resized = image.resize((width, height), Image.Resampling.LANCZOS)
        return srgb_to_lab(ndimage.gaussian_filter(np.asarray(resized, float), (1.25, 1.25, 0)))

    difference = np.linalg.norm(filtered(agent) - filtered(rendered), axis=2)
    patch = ndimage.uniform_filter(difference, size=max(8, round(width / 60)))
    scores = {}
    for name, bounds in regions.items():
        left, top, right, bottom = np.asarray(bounds) * [width, height, width, height]
        window = np.s_[int(top):math.ceil(bottom), int(left):math.ceil(right)]
        mean = float(difference[window].mean())
        peak = float(patch[window].max())
        scores[name] = {"mean_de": mean, "patch_de": peak,
                        "ok": mean <= (2.5 if name == "table" else 5.0) and peak <= 9.0}
    return {"ok": bool(scores) and all(item["ok"] for item in scores.values()), "regions": scores}


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    c = np.clip(rgb, 0, 255) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def delta_e2000(lab1: np.ndarray, lab2: np.ndarray) -> float:
    """CIEDE2000 colour difference of two Lab colours."""
    l1, a1, b1 = (float(x) for x in lab1)
    l2, a2, b2 = (float(x) for x in lab2)
    c1, c2 = math.hypot(a1, b1), math.hypot(a2, b2)
    cm = (c1 + c2) / 2
    g = 0.5 * (1 - math.sqrt(cm ** 7 / (cm ** 7 + 25 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360
    h2p = math.degrees(math.atan2(b2, a2p)) % 360
    dlp, dcp = l2 - l1, c2p - c1p
    dhp = 0.0
    if c1p * c2p != 0:
        dhp = h2p - h1p
        if dhp > 180:
            dhp -= 360
        elif dhp < -180:
            dhp += 360
    dHp = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dhp / 2))
    lpm, cpm = (l1 + l2) / 2, (c1p + c2p) / 2
    if c1p * c2p == 0:
        hpm = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hpm = (h1p + h2p) / 2
    else:
        hpm = (h1p + h2p + 360) / 2 if h1p + h2p < 360 else (h1p + h2p - 360) / 2
    t = (1 - 0.17 * math.cos(math.radians(hpm - 30)) + 0.24 * math.cos(math.radians(2 * hpm))
         + 0.32 * math.cos(math.radians(3 * hpm + 6)) - 0.20 * math.cos(math.radians(4 * hpm - 63)))
    dtheta = 30 * math.exp(-(((hpm - 275) / 25) ** 2))
    rc = 2 * math.sqrt(cpm ** 7 / (cpm ** 7 + 25 ** 7))
    sl = 1 + 0.015 * (lpm - 50) ** 2 / math.sqrt(20 + (lpm - 50) ** 2)
    sc, sh = 1 + 0.045 * cpm, 1 + 0.015 * cpm * t
    rt = -math.sin(math.radians(2 * dtheta)) * rc
    return math.sqrt((dlp / sl) ** 2 + (dcp / sc) ** 2 + (dHp / sh) ** 2 + rt * (dcp / sc) * (dHp / sh))


MASK_COLOURS = {1: (255, 0, 0), 2: (0, 255, 0), 3: (0, 0, 255), 4: (255, 255, 255)}


def decode_mask(data: bytes) -> np.ndarray:
    """Labels 0 (nothing), 1-3 (props) and 4 (table) from the probe's mask render (its bytes)."""
    rgba = np.asarray(Image.open(io.BytesIO(data)).convert("RGBA"), dtype=np.int16)
    labels = np.zeros(rgba.shape[:2], dtype=np.uint8)
    opaque = rgba[..., 3] >= 128
    for label, colour in MASK_COLOURS.items():
        near = (np.abs(rgba[..., :3] - np.array(colour)).max(axis=2) <= 60) & opaque
        labels[near] = label
    return labels


def ssim_map(x: np.ndarray, y: np.ndarray, sigma: float = 1.5, data_range: float = 100.0) -> np.ndarray:
    c1, c2 = (0.01 * data_range) ** 2, (0.03 * data_range) ** 2
    mx, my = ndimage.gaussian_filter(x, sigma), ndimage.gaussian_filter(y, sigma)
    vx = ndimage.gaussian_filter(x * x, sigma) - mx * mx
    vy = ndimage.gaussian_filter(y * y, sigma) - my * my
    cxy = ndimage.gaussian_filter(x * y, sigma) - mx * my
    return ((2 * mx * my + c1) * (2 * cxy + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2))


def centroid(mask: np.ndarray) -> np.ndarray:
    ys, xs = np.nonzero(mask)
    return np.array([xs.mean(), ys.mean()])


def shift_image(image: np.ndarray, dx: int, dy: int, fill: float = 0.0) -> np.ndarray:
    """image moved by (dx, dy) pixels (x right, y down), edges filled."""
    out = np.full_like(image, fill)
    h, w = image.shape[:2]
    xs, xd = (0, dx) if dx >= 0 else (-dx, 0)
    ys, yd = (0, dy) if dy >= 0 else (-dy, 0)
    cw, ch = w - abs(dx), h - abs(dy)
    if cw > 0 and ch > 0:
        out[yd:yd + ch, xd:xd + cw] = image[ys:ys + ch, xs:xs + cw]
    return out


def linear(value: float, full: float, zero: float) -> float:
    """1 at `full` or better, 0 at `zero` or worse, linear between (either direction)."""
    if not math.isfinite(value):
        return 0.0
    if full == zero:
        return 1.0 if value == full else 0.0
    return float(min(1.0, max(0.0, (value - zero) / (full - zero))))


def linear_luminance(rgb: np.ndarray) -> np.ndarray:
    c = np.clip(rgb, 0, 255) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return c @ np.array([0.2126, 0.7152, 0.0722])


def shadow_lobes(main: np.ndarray, noprops_half: np.ndarray, labels: np.ndarray,
                 radius_px: float = 0.15 / (2.2 / 1920) / 2) -> dict:
    """Each prop's shadow on the table, at half resolution: {name: (offset, peak)} for visible props.

    darkening = 1 - luminance(with props) / luminance(without props) on table pixels not next to a
    prop (slightly smoothed). Within radius_px of the prop's centroid, the shadow is the lobe of
    pixels darkened by at least half the window's strongest darkening `peak`; `offset` is that
    lobe's darkening-weighted centroid relative to the prop's (x right, y up, half-res pixels).
    With several lights this is the prop's main shadow, the one the reference render shows.
    """
    h, w = labels.shape[0] // 2, labels.shape[1] // 2
    blocks = labels[:2 * h, :2 * w].reshape(h, 2, w, 2)
    main_half = main[:2 * h, :2 * w].reshape(h, 2, w, 2, 3).mean(axis=(1, 3))
    table = (blocks == 4).all(axis=(1, 3))
    props = ndimage.binary_dilation(((blocks >= 1) & (blocks <= 3)).any(axis=(1, 3)), iterations=2)
    with_props, without = linear_luminance(main_half), linear_luminance(noprops_half[:h, :w])
    valid = table & ~props & (without > 0.01)
    darkening = np.where(valid, np.clip(1.0 - with_props / np.maximum(without, 1e-6), 0.0, 1.0), 0.0)
    weight = ndimage.gaussian_filter(valid.astype(float), 1.0)
    darkening = np.where(valid, ndimage.gaussian_filter(darkening, 1.0) / np.maximum(weight, 1e-6), 0.0)
    yy, xx = np.mgrid[0:h, 0:w]
    found = {}
    for index, name in enumerate(("mustard_bottle", "mug", "potted_meat_can"), start=1):
        mask = (blocks == index).any(axis=(1, 3))
        if mask.sum() < 5:
            continue
        cx, cy = centroid(mask)
        dx, dy = xx - cx, -(yy - cy)
        window = (dx * dx + dy * dy <= radius_px * radius_px) & valid
        if not window.any():
            continue
        values = np.where(window, darkening, 0.0)
        peak = float(values.max())
        if peak <= 0:
            found[name] = (np.zeros(2), 0.0)
            continue
        lobe = np.where(values >= 0.5 * peak, values, 0.0)
        offset = np.array([float((lobe * dx).sum()), float((lobe * dy).sum())]) / float(lobe.sum())
        found[name] = (offset, peak)
    return found


def self_lit_share(main: np.ndarray, unlit_quarter: np.ndarray, labels: np.ndarray) -> dict:
    """For each label (1-3 props, 4 table): mean luminance with every light and the world off
    over mean luminance as lit, at quarter resolution (about 0 for lit surfaces, about 1 for
    emissive ones)."""
    h, w = labels.shape[0] // 4, labels.shape[1] // 4
    blocks = labels[:4 * h, :4 * w].reshape(h, 4, w, 4)
    lit = linear_luminance(main[:4 * h, :4 * w].reshape(h, 4, w, 4, 3).mean(axis=(1, 3)))
    dark = linear_luminance(unlit_quarter[:h, :w])
    shares = {}
    for label in (1, 2, 3, 4):
        region = (blocks == label).all(axis=(1, 3))
        if region.sum() >= 4:
            shares[label] = float(dark[region].mean() / max(lit[region].mean(), 1e-6))
    return shares


def _masked_blur(image: np.ndarray, mask: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur of each channel using only the pixels in mask (normalized convolution)."""
    weight = ndimage.gaussian_filter(mask.astype(np.float64), sigma)
    out = np.empty_like(image)
    for channel in range(image.shape[2]):
        blurred = ndimage.gaussian_filter(image[..., channel] * mask, sigma)
        out[..., channel] = blurred / np.maximum(weight, 1e-9)
    return out


def affine_r2(agent: np.ndarray, reference: np.ndarray) -> float:
    """How much of `agent` (n x 3) an affine colour transform of `reference` (n x 3) explains:
    1 - residual / total variance of the least-squares fit agent ~ reference @ M + b (any gain,
    offset and mixing of the channels). 0 when the agent's values have no variance."""
    total = float(((agent - agent.mean(axis=0)) ** 2).sum())
    if len(agent) < 50 or total <= 1e-9 * len(agent):
        return 0.0
    design = np.hstack([reference, np.ones((len(reference), 1))])
    coefficients, *_ = np.linalg.lstsq(design, agent, rcond=None)
    residual = float(((agent - design @ coefficients) ** 2).sum())
    return float(max(0.0, 1.0 - residual / total))


def scan_source(image, scan):
    """Compare texture layout, allowing global channel mixes and smooth nonlinear grades."""
    if not scan.size or not np.isfinite(scan).all() or np.max(scan) <= 1e-4:
        raise RuntimeError('the verifier could not decode the supplied scan texture')
    if image.shape != scan.shape or not np.isfinite(image).all():
        return {"ok": False, "error": "unreadable colour source"}
    if np.ptp(image, axis=(0, 1)).max() < 1e-6:
        return {"ok": True, "constant": True}
    original = scan.reshape(-1, 3).astype(float)
    actual = image.reshape(-1, 3).astype(float)
    active = np.max(original, axis=1) > 1e-4
    original, actual = original[active], actual[active]
    actual = (actual - actual.mean(axis=0)) / max(np.ptp(actual, axis=0).max(), 1e-12)
    features = np.column_stack((original, original ** 2, np.sqrt(np.abs(original))))
    explained = affine_r2(actual, features)
    return {"ok": explained >= 0.90, "scan_layout": explained}


def texture_match(agent_rgba: np.ndarray, agent_mask: np.ndarray, reference_rgba: np.ndarray,
                  band: tuple[float, float] = (0.75, 3.0), window: int = 24) -> dict:
    """Compare a prop's surface colour in the agent's scene with the verifier's render of its scan
    texture at the same pose (both albedo crops of scene-linear RGBA floats, 0.29 mm a pixel, the
    same pixels).

    Compared are the prop's pixels in both (eroded 3 px), in the fine band of each image: the
    difference of Gaussians of sigma band[0] and band[1] pixels (0.2 and 0.9 mm; everything there
    is finer than the reference render's 1.15 mm pixel). In each `window` x `window` square (6.9
    mm, every half window, at least 60% prop), the share of the agent's fine detail that an affine
    colour transform of the scan's explains (gain, offset and channel mixing, fitted per window,
    so smooth global grades such as curves or hue and saturation changes, and smooth shading such
    as baked ambient occlusion, fit); `fine` is the median over the windows. A texture with such
    changes keeps it near 1; a copy of the reference render projected onto the prop (its 1.15 mm
    pixels interpolated), a flat colour or a missing texture has no matching detail."""
    height = min(agent_rgba.shape[0], reference_rgba.shape[0], agent_mask.shape[0])
    width = min(agent_rgba.shape[1], reference_rgba.shape[1], agent_mask.shape[1])
    agent = np.clip(np.nan_to_num(agent_rgba[:height, :width, :3].astype(np.float64),
                                  nan=0.0, posinf=0.0, neginf=0.0), 0.0, 100.0)
    reference = reference_rgba[:height, :width, :3].astype(np.float64)
    mask = agent_mask[:height, :width] & (reference_rgba[:height, :width, 3] >= 0.98)
    mask = ndimage.binary_erosion(mask, iterations=3)
    result = {"pixels": int(mask.sum())}
    if mask.sum() < 200:
        result.update(fine=0.0, windows=0)
        return result
    agent_band = _masked_blur(agent, mask, band[0]) - _masked_blur(agent, mask, band[1])
    reference_band = _masked_blur(reference, mask, band[0]) - _masked_blur(reference, mask, band[1])
    shares = []
    step = window // 2
    for y in range(0, height - window + 1, step):
        for x in range(0, width - window + 1, step):
            inside = mask[y:y + window, x:x + window]
            if inside.sum() < 0.6 * window * window:
                continue
            shares.append(affine_r2(agent_band[y:y + window, x:x + window][inside],
                                    reference_band[y:y + window, x:x + window][inside]))
    result["windows"] = len(shares)
    result["fine"] = float(np.median(shares)) if len(shares) >= 5 else 0.0
    result["fine_global"] = affine_r2(agent_band[mask], reference_band[mask])
    return result
