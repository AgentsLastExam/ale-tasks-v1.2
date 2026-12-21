"""Measure the delivered glTF and handoff of the Atlas Outpost graybox (no Blender, no Godot).

Every rule here is stated in the instruction and in input/TASK_PROMPT.md:

- Objects: ``ANCHOR_<Name>`` (letters and digits; the ten starter anchors required),
  ``TILE_<zone>__<A>__<B>__<NN>`` meshes, ``COVER_<zone>__<NN>`` meshes, ``BLOCKER_*`` meshes; a
  Blender duplicate suffix ``.NNN`` is ignored. Tiles and covers are counted as objects, never
  read from their numbers.
- Floor cells: each tile mesh is a slab at most 0.5 m thick (its smallest extent over the
  candidate directions: its triangles' normals and its principal axes), whose outline across
  that direction (the smallest rectangle around its vertices) has both sides 1.5-2.5 m, and
  whose thickness direction is at most 35 degrees from vertical (glTF +Y).
- Strips: the tiles naming one unordered anchor pair form a chain anchor -> tiles -> anchor with
  end steps of 1 m and tile steps of 2 m (each +-0.1 m) and no two tiles of the strip closer
  than 1.5 m. A tile's centre is the centre of its world-space bounding box; an anchor's
  position its origin. A strip is 2 m x its tile count long; that is what the chain proves.
- Routes: the sum of shortest paths between consecutive waypoints over all strips. A shortest
  roof itinerary stays elevated until SecurityCheckpoint and descends to ExtractionLift.
- Graybox usability: clear cross-sections along the chains and usable cover near circulation.
- Zone budgets: the tile count of the strip between each zone's two anchors, as the starter pairs
  them (v1.1's measure); the zone label in a tile's name is free. Cover budgets count cover
  blocks by the zone label in their names.
- Sightlines: eye points 1.6 m above the anchor origins (glTF +Y); the sniper segment must cross
  a BLOCKER_ triangle, the roof segment no triangle at all.
- Handoff: each route section's ``route_length_m`` value, the first number after the ``:`` (or
  the table cell ``|``) that follows the key, equals the measured length (+-0.05). Filled
  cover and tunnel count fields agree with mesh counts, not target numbers or tile labels.

Problems in the agent's files raise ``Fail`` (the check fails, reward 0); anything else is a
verifier error and propagates.
"""

from __future__ import annotations

import base64
import heapq
import json
import math
import re
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

PITCH = 2.0
END = 1.0
TOL = 0.1
MIN_SEP = 1.5
ROUNDING = 1e-5
ROOF_DROP = 2.0
PROFILE_SLACK = 0.5
PASSAGE_WIDTH = 0.5
PASSAGE_BOTTOM = 0.4
COVER_GAP = 1.5
FLOOR_SIDES = (1.5, 2.5)
FLOOR_THICKNESS = 0.5
FLOOR_TILT_DEG = 35.0
EYE = 1.6
HANDOFF_TOL = 0.05
CHAIN_SEARCH_LIMIT = 2_000_000

ANCHORS = (
    "EntryWest", "RelayConsole", "VaultTerminal", "ExtractionLift", "RoofInsert",
    "GeneratorSwitch", "SecurityCheckpoint", "BrigGate", "MedBayDoor", "AtriumCheckpoint",
)
ROUTES = {
    "west_infiltration": ("EntryWest", "RelayConsole", "VaultTerminal", "ExtractionLift"),
    "roof_reroute": ("RoofInsert", "GeneratorSwitch", "SecurityCheckpoint", "ExtractionLift"),
    "escort_egress": ("BrigGate", "MedBayDoor", "AtriumCheckpoint", "ExtractionLift"),
}
ROUTE_TARGETS = {"west_infiltration": 48.0, "roof_reroute": 54.0, "escort_egress": 44.0}
ZONE_BUDGETS = {"relay_bay": 2, "catwalk": 7, "service_tunnel": 8, "medbay": 6}
# The starter's (and v1.1's grader's) zone of each anchor pair.
ZONE_STRIPS = {
    "relay_bay": ("AtriumCheckpoint", "RelayConsole"),
    "catwalk": ("RoofInsert", "GeneratorSwitch"),
    "service_tunnel": ("GeneratorSwitch", "SecurityCheckpoint"),
    "medbay": ("MedBayDoor", "AtriumCheckpoint"),
}
COVER_BUDGETS = {"relay_bay": 4, "atrium": 6, "extraction": 3}
SIGHTLINES = {
    "sniper_west_to_vault": ("EntryWest", "VaultTerminal", "blocked"),
    "roof_to_extract": ("RoofInsert", "ExtractionLift", "open"),
}

_DUP = r"(?:\.\d{3,})?"
TILE_RE = re.compile(
    rf"^TILE_(?P<zone>[^_]+(?:_[^_]+)*)__(?P<a>[A-Za-z0-9]+)__(?P<b>[A-Za-z0-9]+)__\d+{_DUP}$"
)
COVER_RE = re.compile(rf"^COVER_(?P<zone>[^_]+(?:_[^_]+)*)__\d+{_DUP}$")
ANCHOR_RE = re.compile(r"^ANCHOR_(?P<name>[A-Za-z0-9]+)$")
PREFIXES = ("TILE_", "COVER_", "BLOCKER_", "ANCHOR_")

_COMPONENT = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
_NORMALIZED = {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0}


class Fail(Exception):
    """The agent's files break a stated rule or cannot be read."""


def _reads_agent_data(fn):
    """Malformed glTF content (wrong types, missing keys) is the agent's failure, not a crash."""

    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
            raise Fail(f"glTF content is malformed ({fn.__name__}): {exc!r}") from None

    return wrapper


# ---------------------------------------------------------------- glTF reading


@_reads_agent_data
def _local_matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        values = node["matrix"]
        if not isinstance(values, list) or len(values) != 16:
            raise Fail(f"node {node.get('name')!r}: bad matrix")
        return np.array(values, dtype=float).reshape(4, 4).T  # glTF stores column-major
    t = np.array(node.get("translation", [0, 0, 0]), dtype=float)
    x, y, z, w = (float(v) for v in node.get("rotation", [0, 0, 0, 1]))
    s = np.array(node.get("scale", [1, 1, 1]), dtype=float)
    if t.shape != (3,) or s.shape != (3,):
        raise Fail(f"node {node.get('name')!r}: bad translation or scale")
    rot = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])
    m = np.eye(4)
    m[:3, :3] = rot * s
    m[:3, 3] = t
    return m


class Gltf:
    """The default scene of a .gltf: named nodes with world matrices and world triangles."""

    @_reads_agent_data
    def __init__(self, path: Path, root: Path):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise Fail(f"glTF is not readable JSON: {exc}") from None
        if not isinstance(doc, dict) or str((doc.get("asset") or {}).get("version")) != "2.0":
            raise Fail("not a glTF 2.0 document (asset.version)")
        if doc.get("extensionsRequired"):
            raise Fail(f"required glTF extensions are not supported: {doc['extensionsRequired']}")
        self.doc = doc
        self.buffers = [self._buffer(b, path, root) for b in doc.get("buffers", [])]
        scenes = doc.get("scenes") or []
        index = doc.get("scene", 0)
        if not scenes or not isinstance(index, int) or not 0 <= index < len(scenes):
            raise Fail("glTF has no default scene")
        self.nodes: list[dict] = []  # {"name", "world", "mesh"}
        seen: set[int] = set()
        stack = [(n, np.eye(4)) for n in reversed(scenes[index].get("nodes", []))]
        all_nodes = doc.get("nodes", [])
        while stack:
            ni, parent = stack.pop()
            if not isinstance(ni, int) or not 0 <= ni < len(all_nodes) or ni in seen:
                raise Fail(f"glTF node hierarchy is invalid at node {ni!r}")
            seen.add(ni)
            node = all_nodes[ni]
            world = parent @ _local_matrix(node)
            self.nodes.append({"name": node.get("name", ""), "world": world, "mesh": node.get("mesh")})
            stack.extend((c, world) for c in reversed(node.get("children", [])))
        self._mesh_cache: dict[int, np.ndarray] = {}

    @staticmethod
    def _buffer(buffer: dict, path: Path, root: Path) -> bytes:
        uri = buffer.get("uri")
        if not isinstance(uri, str):
            raise Fail("a buffer has no uri (GLB-style buffers are not a .gltf export)")
        if uri.startswith("data:"):
            try:
                data = base64.b64decode(uri.split(",", 1)[1], validate=True)
            except (IndexError, ValueError) as exc:
                raise Fail(f"embedded buffer is not base64: {exc}") from None
        else:
            target = (path.parent / urllib.parse.unquote(uri)).resolve()
            if not target.is_relative_to(root.resolve()) or not target.is_file():
                raise Fail(f"buffer {uri!r} is missing from the output")
            data = target.read_bytes()
        if len(data) < int(buffer.get("byteLength", 0)):
            raise Fail(f"buffer {uri[:60]!r} is shorter than its byteLength")
        return data

    @_reads_agent_data
    def _accessor(self, index: int) -> np.ndarray:
        try:
            acc = self.doc["accessors"][index]
            dtype = np.dtype(_COMPONENT[acc["componentType"]])
            width = _WIDTH[acc["type"]]
            count = int(acc["count"])
        except (KeyError, IndexError, TypeError) as exc:
            raise Fail(f"accessor {index} is invalid: {exc!r}") from None
        if "sparse" in acc:
            raise Fail("sparse accessors are not supported")
        if "bufferView" not in acc:
            return np.zeros((count, width))
        try:
            view = self.doc["bufferViews"][acc["bufferView"]]
            data = self.buffers[view["buffer"]]
        except (KeyError, IndexError, TypeError) as exc:
            raise Fail(f"accessor {index} has an invalid bufferView: {exc!r}") from None
        offset = int(view.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
        stride = int(view.get("byteStride") or dtype.itemsize * width)
        end = offset + stride * (count - 1) + dtype.itemsize * width if count else offset
        if end > offset + int(view.get("byteLength", len(data))) or end > len(data):
            raise Fail(f"accessor {index} reads past its buffer")
        arr = np.ndarray((count, width), dtype=dtype, buffer=data, offset=offset,
                         strides=(stride, dtype.itemsize)).astype(float)
        if acc.get("normalized") and acc["componentType"] in _NORMALIZED:
            arr = np.maximum(arr / _NORMALIZED[acc["componentType"]], -1.0)
        return arr

    @_reads_agent_data
    def mesh_triangles(self, mesh_index: int) -> np.ndarray:
        """Local-space triangles (T, 3, 3) of a mesh's triangle primitives."""
        if mesh_index in self._mesh_cache:
            return self._mesh_cache[mesh_index]
        try:
            primitives = self.doc["meshes"][mesh_index]["primitives"]
        except (KeyError, IndexError, TypeError):
            raise Fail(f"mesh {mesh_index!r} does not exist") from None
        tris = []
        for prim in primitives:
            mode = prim.get("mode", 4)
            if mode not in (4, 5, 6) or "POSITION" not in prim.get("attributes", {}):
                continue
            pos = self._accessor(prim["attributes"]["POSITION"])[:, :3]
            if "indices" in prim:
                idx = self._accessor(prim["indices"])[:, 0].astype(np.int64)
            else:
                idx = np.arange(len(pos))
            if len(idx) and (idx.min() < 0 or idx.max() >= len(pos)):
                raise Fail(f"mesh {mesh_index}: index out of range")
            if mode == 4:
                faces = idx[: len(idx) // 3 * 3].reshape(-1, 3)
            elif mode == 5:
                faces = np.array([(idx[i], idx[i + 1], idx[i + 2]) if i % 2 == 0
                                  else (idx[i + 1], idx[i], idx[i + 2]) for i in range(len(idx) - 2)])
            else:
                faces = np.array([(idx[0], idx[i], idx[i + 1]) for i in range(1, len(idx) - 1)])
            if len(faces):
                tris.append(pos[faces])
        out = np.concatenate(tris) if tris else np.zeros((0, 3, 3))
        self._mesh_cache[mesh_index] = out
        return out

    @_reads_agent_data
    def world_triangles(self, node: dict) -> np.ndarray:
        if node["mesh"] is None:
            return np.zeros((0, 3, 3))
        local = self.mesh_triangles(node["mesh"])
        m = node["world"]
        return local @ m[:3, :3].T + m[:3, 3]


# ---------------------------------------------------------------- geometry


def _chain(start: np.ndarray, end: np.ndarray, centres: list[np.ndarray]) -> list[int] | None:
    """An order anchor -> every tile -> anchor that meets the step rules, or None."""
    n = len(centres)

    def near(a, b, length):
        return abs(float(np.linalg.norm(a - b)) - length) <= TOL + ROUNDING

    first = [i for i in range(n) if near(start, centres[i], END)]
    last = {i for i in range(n) if near(end, centres[i], END)}
    adj = [[j for j in range(n) if j != i and near(centres[i], centres[j], PITCH)] for i in range(n)]
    budget = [CHAIN_SEARCH_LIMIT]

    def dfs(path, used):
        budget[0] -= 1
        if budget[0] < 0:
            raise Fail("strip chain search exceeded its limit")
        if len(path) == n:
            return list(path) if path[-1] in last else None
        for j in adj[path[-1]]:
            if j not in used:
                used.add(j)
                path.append(j)
                found = dfs(path, used)
                if found:
                    return found
                path.pop()
                used.discard(j)
        return None

    for i in first:
        found = dfs([i], {i})
        if found:
            return found
    return None


def segment_hits(p0: np.ndarray, p1: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Boolean per triangle: the open segment p0-p1 meets it (Moller-Trumbore)."""
    if len(tris) == 0:
        return np.zeros(0, dtype=bool)
    d = p1 - p0
    v0, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    h = np.cross(d, e2)
    a = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(a) > 1e-12
    f = np.where(ok, 1.0 / np.where(ok, a, 1.0), 0.0)
    s = p0 - v0
    u = f * np.einsum("ij,ij->i", s, h)
    q = np.cross(s, e1)
    v = f * (q @ d)
    t = f * np.einsum("ij,ij->i", e2, q)
    eps = 1e-9
    return ok & (u >= -eps) & (v >= -eps) & (u + v <= 1 + eps) & (t > eps) & (t < 1 - eps)


def _hull(points: np.ndarray) -> np.ndarray:
    """Convex hull (monotone chain) of 2D points; fewer than 3 distinct points come back as is."""
    pts = np.unique(np.round(points, 9), axis=0)
    if len(pts) < 3:
        return pts

    def turn(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def half(seq):
        out: list = []
        for p in seq:
            while len(out) >= 2 and turn(out[-2], out[-1], p) <= 0:
                out.pop()
            out.append(p)
        return out

    lower, upper = half(pts), half(pts[::-1])
    return np.array(lower[:-1] + upper[:-1])


def floor_cell(tris: np.ndarray) -> dict:
    """Thickness, outline sides and tilt of one tile mesh (world-space triangles, glTF axes)."""
    pts = np.unique(np.round(tris.reshape(-1, 3), 9), axis=0)
    cross = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    area = np.linalg.norm(cross, axis=1)
    keep = area > 1e-12
    normals = cross[keep] / area[keep, None]
    # one sign per direction, the 64 directions with the most triangle area
    flip = np.where((normals[:, 0] < -1e-9) | ((np.abs(normals[:, 0]) <= 1e-9) & (normals[:, 1] < -1e-9))
                    | ((np.abs(normals[:, 0]) <= 1e-9) & (np.abs(normals[:, 1]) <= 1e-9) & (normals[:, 2] < 0)),
                    -1.0, 1.0)
    normals = np.round(normals * flip[:, None], 6)
    dirs, inverse = np.unique(normals, axis=0, return_inverse=True)
    weight = np.bincount(inverse.reshape(-1), weights=area[keep], minlength=len(dirs))
    dirs = dirs[np.argsort(-weight)[:64]]
    if len(pts) >= 2:
        dirs = np.vstack([dirs, np.linalg.svd(pts - pts.mean(0), full_matrices=False)[2]])
    dirs = dirs / np.linalg.norm(dirs, axis=1, keepdims=True)
    widths = np.ptp(pts @ dirs.T, axis=0)
    k = int(np.argmin(widths))
    n = dirs[k]
    u = np.cross(n, [1.0, 0.0, 0.0] if abs(n[0]) < 0.9 else [0.0, 1.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    hull = _hull(np.c_[pts @ u, pts @ v])
    sides = (0.0, 0.0)
    if len(hull) >= 2:
        best = math.inf
        for i in range(len(hull)):
            edge = hull[(i + 1) % len(hull)] - hull[i]
            if np.linalg.norm(edge) < 1e-12:
                continue
            d = edge / np.linalg.norm(edge)
            w, h = np.ptp(hull @ d), np.ptp(hull @ np.array([-d[1], d[0]]))
            if w * h < best - 1e-12:
                best, sides = w * h, tuple(sorted((float(w), float(h))))
    tilt = math.degrees(math.acos(min(1.0, abs(float(n[1])))))
    return {"thickness_m": round(float(widths[k]), 4), "sides_m": [round(s, 4) for s in sides],
            "tilt_deg": round(tilt, 2)}


def is_floor_cell(shape: dict) -> bool:
    eps = 1e-6
    lo, hi = FLOOR_SIDES
    return (shape["thickness_m"] <= FLOOR_THICKNESS + eps
            and all(lo - eps <= s <= hi + eps for s in shape["sides_m"])
            and shape["tilt_deg"] <= FLOOR_TILT_DEG + eps)


def _distances(graph: dict, start: str) -> dict:
    best = {start: 0.0}
    queue = [(0.0, start)]
    while queue:
        cost, node = heapq.heappop(queue)
        if cost > best.get(node, math.inf):
            continue
        for nxt, weight in graph.get(node, ()):
            if cost + weight < best.get(nxt, math.inf):
                best[nxt] = cost + weight
                heapq.heappush(queue, (cost + weight, nxt))
    return best


def roof_profile(anchors, graph, paths):
    """Propagate the least restrictive running peak (negative trough on descent) on shortest paths."""
    waypoints = ROUTES['roof_reroute']
    if not all(name in anchors for name in waypoints):
        return False, {'error': 'missing roof waypoint'}
    base = anchors[waypoints[-1]][1]
    peak = anchors[waypoints[0]][1]
    report = {'waypoint_heights_above_lift_m': {name: round(anchors[name][1] - base, 4)
                                                 for name in waypoints}}
    for start, end in zip(waypoints, waypoints[1:]):
        descending = start == 'SecurityCheckpoint'
        remaining = _distances(graph, end)
        best = {start: -anchors[start][1] if descending else peak}
        for node in sorted(remaining, key=remaining.get, reverse=True):
            if node not in best:
                continue
            for nxt, weight in graph[node]:
                if remaining[node] != weight + remaining[nxt]:
                    continue
                points = paths[node, nxt]
                heights = points[:, 1]
                if not descending and min(heights) < base + ROOF_DROP - ROUNDING:
                    continue
                steps = np.linalg.norm(np.diff(points, axis=0), axis=1)
                if np.any(abs(np.diff(heights)) > steps * math.sin(math.radians(FLOOR_TILT_DEG)) + TOL + ROUNDING):
                    continue
                signed = -heights if descending else heights
                peaks = np.maximum.accumulate(np.maximum(best[node], signed))
                if max(peaks - signed) <= PROFILE_SLACK + ROUNDING:
                    best[nxt] = min(best.get(nxt, math.inf), peaks[-1])
        if end not in best:
            return False, {**report, 'no_profile_on_shortest_leg': [start, end]}
        peak = best[end]
    return True, report


def _clip(poly, axis, limit, sign):
    """Clip a convex polygon to sign * (coordinate - limit) >= 0."""
    out = []
    previous = poly[-1]
    before = sign * (previous[axis] - limit)
    for point in poly:
        after = sign * (point[axis] - limit)
        if (before < 0) != (after < 0):
            out.append(previous + (point - previous) * (before / (before - after)))
        if after >= 0:
            out.append(point)
        previous, before = point, after
    return out


def passage(start, end, width, triangles, owners, pads=()):
    """Project obstacle triangles in short swept cross-sections onto the lateral axis."""
    delta = end - start
    length = math.hypot(delta[0], delta[2])
    if length < ROUNDING:
        return 0., ['vertical step']
    forward = delta[[0, 2]] / length
    side = [-forward[1], forward[0]]
    points = triangles - start
    along = points[:, :, [0, 2]] @ forward
    frame = np.stack((along, points[:, :, 1] - along * (delta[1] / length),
                      points[:, :, [0, 2]] @ side), axis=2)
    half = width / 2
    low, high = frame.min(axis=1), frame.max(axis=1)
    relevant = np.all((low <= [length, EYE, half]) & (high >= [0, PASSAGE_BOTTOM, -half]), axis=1)
    worst, obstacles = width, []
    if not relevant.any():
        return worst, obstacles
    bounds = np.linspace(0, length, math.ceil(length / 0.25) + 1)
    for left, right in zip(bounds, bounds[1:]):
        intervals = []
        for index in np.flatnonzero(relevant & (low[:, 0] <= right) & (high[:, 0] >= left)):
            poly = frame[index]
            bottom = 0.6 if owners[index] in pads else PASSAGE_BOTTOM
            for axis, limit, sign in ((0, left, 1), (0, right, -1), (1, bottom, 1), (1, EYE, -1)):
                poly = _clip(poly, axis, limit, sign)
                if not poly:
                    break
            if poly:
                offsets = [point[2] for point in poly]
                if min(offsets) <= half and max(offsets) >= -half:
                    intervals.append((max(-half, min(offsets)), min(half, max(offsets)), owners[index]))
        cursor, gap = -half, 0.
        for begin, stop, _ in sorted(intervals):
            gap = max(gap, begin - cursor)
            cursor = max(cursor, stop)
        gap = max(gap, half - cursor)
        if gap < worst:
            worst, obstacles = gap, sorted({item[2] for item in intervals})[:6]
    return worst, obstacles


def cover_placement(triangles, lanes):
    """Proximity to the nominal lane at usable height, allowing unmodelled graybox shoulders."""
    points = triangles.reshape(-1, 3)
    lower, upper = points.min(0), points.max(0)
    width = max((upper - lower)[[0, 2]])
    height = upper[1] - lower[1]
    footprint = _hull(points[:, [0, 2]])
    closest = math.inf
    for start, end, lane_width in lanes:
        bottom = lower[1] - 0.5 - ROUNDING
        top = upper[1] - 0.5 + ROUNDING
        if min(start[1], end[1]) > top or max(start[1], end[1]) < bottom:
            continue
        if abs(end[1] - start[1]) > ROUNDING:
            limits = np.sort((np.array([bottom, top]) - start[1]) / (end[1] - start[1]))
            start, end = start + np.clip(limits, 0, 1)[:, None] * (end - start)
        gap = _footprint_distance(footprint, start[[0, 2]], end[[0, 2]]) - lane_width / 2
        closest = min(closest, max(0., gap))
    ok = min(width, height) >= 0.5 - ROUNDING and closest <= COVER_GAP + ROUNDING
    return bool(ok), {'width_m': round(width, 4), 'height_m': round(height, 4),
                      'lane_gap_m': round(closest, 4) if math.isfinite(closest) else None}


def _footprint_distance(hull, start, end):
    """Distance of a segment from a convex footprint via their Minkowski difference."""
    poly = _hull(np.vstack((hull - start, hull - end)))
    edges = np.roll(poly, -1, axis=0) - poly
    if len(poly) >= 3 and np.all(poly[:, 0] * edges[:, 1] >= poly[:, 1] * edges[:, 0]):
        return 0.
    factor = -np.sum(poly * edges, axis=1) / np.maximum(np.sum(edges**2, axis=1), 1e-20)
    return np.linalg.norm(poly + np.clip(factor, 0, 1)[:, None] * edges, axis=1).min()


def measure_gltf(gltf_path: Path, output_root: Path) -> dict:
    """Checks and measurements of the glTF; raises Fail when it cannot be read at all."""
    g = Gltf(gltf_path, output_root)
    checks: dict[str, bool] = {}
    object_problems: list[str] = []
    strip_problems: list[str] = []

    anchors: dict[str, np.ndarray] = {}
    tiles: list[dict] = []
    covers: Counter = Counter()
    cover_meshes = {}
    all_tris, owner, pads = [], [], set()
    blockers: list[str] = []
    for node in g.nodes:
        name = node["name"] if isinstance(node["name"], str) else ""
        tris = g.world_triangles(node)
        if not np.isfinite(tris).all() or not np.isfinite(node['world']).all():
            raise Fail(f'Non-finite world geometry: {name}')
        if len(tris):
            all_tris.append(tris)
            owner.extend([name] * len(tris))
            span = np.ptp(tris.reshape(-1, 3), axis=0)
            pad = (not name.startswith(PREFIXES) and span[1] <= FLOOR_THICKNESS + ROUNDING
                   and min(span[0], span[2]) >= FLOOR_SIDES[0] - ROUNDING)
            if pad:
                pads.add(name)
        if not name.startswith(PREFIXES):
            continue
        if name.startswith("ANCHOR_"):
            m = ANCHOR_RE.match(name)
            if not m:
                object_problems.append(f"anchor name {name!r} is not ANCHOR_<letters and digits>")
            elif m["name"] in anchors:
                object_problems.append(f"anchor {name!r} appears twice")
            else:
                anchors[m["name"]] = node["world"][:3, 3].copy()
            continue
        if len(tris) == 0:
            object_problems.append(f"{name!r} is not a mesh with triangles")
            continue
        if name.startswith("TILE_"):
            m = TILE_RE.match(name)
            if not m:
                object_problems.append(f"tile name {name!r} is not TILE_<zone>__<A>__<B>__<NN>")
                continue
            lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0)
            tiles.append({"name": name, "zone": m["zone"], "a": m["a"], "b": m["b"],
                          "centre": (lo + hi) / 2, "shape": floor_cell(tris)})
        elif name.startswith("COVER_"):
            m = COVER_RE.match(name)
            if not m:
                object_problems.append(f"cover name {name!r} is not COVER_<zone>__<NN>")
                continue
            covers[m["zone"]] += 1
            if m['zone'] in COVER_BUDGETS:
                cover_meshes[name] = tris
        else:
            blockers.append(name)

    checks["object_names_and_meshes"] = not object_problems
    not_cells = [{"name": t["name"], **t["shape"]} for t in tiles if not is_floor_cell(t["shape"])]
    checks["tiles_are_floor_cells"] = not not_cells
    missing = [a for a in ANCHORS if a not in anchors]
    checks["anchors_present"] = not missing
    if missing:
        object_problems.append(f"missing anchors: {missing}")

    # strips: every tile naming one unordered anchor pair
    strips: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for tile in tiles:
        a, b = tile["a"], tile["b"]
        if a == b or a not in anchors or b not in anchors:
            strip_problems.append(f"tile {tile['name']!r} names an anchor pair that does not exist")
            continue
        strips[tuple(sorted((a, b)))].append(tile)
    strip_report = {}
    graph: dict[str, list] = defaultdict(list)
    paths, lanes = {}, defaultdict(list)
    tris = np.concatenate(all_tris) if all_tris else np.zeros((0, 3, 3))
    owner = np.array(owner, dtype=object)
    obstacle = np.array([not name.startswith('TILE_') for name in owner], dtype=bool)
    obstacles, owners = tris[obstacle], owner[obstacle]
    low, high = obstacles.min(1), obstacles.max(1)
    checks['passages_clear'] = True
    for (a, b), members in sorted(strips.items()):
        centres = [t["centre"] for t in members]
        too_close = [
            [members[i]["name"], members[j]["name"]]
            for i in range(len(centres)) for j in range(i + 1, len(centres))
            if np.linalg.norm(centres[i] - centres[j]) < MIN_SEP - ROUNDING
        ]
        order = None if too_close else _chain(anchors[a], anchors[b], centres)
        ok = order is not None
        key = f"{a}--{b}"
        strip_report[key] = {"tiles": len(members), "length_m": 2.0 * len(members), "chain_ok": ok}
        if too_close:
            strip_report[key]["overlapping_tiles"] = too_close[:3]
            strip_problems.append(f"strip {key}: tiles closer than {MIN_SEP} m")
        elif not ok:
            pts = [anchors[a]] + centres + [anchors[b]]
            strip_report[key]["nearest_steps_m"] = _nearest_steps(pts)
            strip_problems.append(f"strip {key}: tiles do not form an anchor-to-anchor chain")
        else:
            graph[a].append((b, 2.0 * len(members)))
            graph[b].append((a, 2.0 * len(members)))
            points = np.array([anchors[a], *(centres[index] for index in order), anchors[b]])
            paths[a, b], paths[b, a] = points, points[::-1]
            steps = np.linalg.norm(np.diff(points, axis=0), axis=1)
            expected = np.full(len(steps), PITCH)
            expected[[0, -1]] = END
            strip_report[key]['max_step_error_m'] = round(max(abs(steps - expected)), 6)
            strip_report[key]['height_range_m'] = [round(min(points[:, 1]), 4), round(max(points[:, 1]), 4)]
            widths = [members[index]['shape']['sides_m'][0] for index in order]
            widths = [widths[0], *widths, widths[-1]]
            results = []
            for index, (start, end) in enumerate(zip(points, points[1:])):
                width = min(widths[index:index + 2])
                lanes[a, b].append((start, end, width))
                padding = [width / 2, EYE, width / 2]
                nearby = np.all((low <= np.maximum(start, end) + padding) &
                                (high >= np.minimum(start, end) - padding), axis=1)
                results.append(passage(start, end, width, obstacles[nearby], owners[nearby], pads))
            narrowest, hits = min(results)
            strip_report[key]['min_free_width_m'] = round(narrowest, 4)
            if narrowest < PASSAGE_WIDTH - ROUNDING:
                checks['passages_clear'] = False
                strip_report[key]['obstructions'] = hits
    checks["strips_are_chains"] = bool(strips) and not strip_problems
    checks['roof_profile'], profile = roof_profile(anchors, graph, paths)
    cover_report = {}
    checks['usable_cover'] = True
    reachable = _distances(graph, 'ExtractionLift')
    circulation = [lane for pair, segments in lanes.items() if pair[0] in reachable for lane in segments]
    for name, mesh in cover_meshes.items():
        usable, details = cover_placement(mesh, circulation)
        checks['usable_cover'] &= usable
        cover_report[name] = {'usable': usable, **details}

    routes = {}
    for route, chain in ROUTES.items():
        total = 0.0
        for left, right in zip(chain, chain[1:]):
            total += _distances(graph, left).get(right, math.inf)
        routes[route] = total
        checks[f"route_{route}"] = abs(total - ROUTE_TARGETS[route]) < 1e-6

    zones = {zone: len(strips.get(tuple(sorted(pair)), [])) for zone, pair in ZONE_STRIPS.items()}
    for zone, want in ZONE_BUDGETS.items():
        checks[f"zone_{zone}"] = zones[zone] == want
    for zone, want in COVER_BUDGETS.items():
        checks[f"cover_{zone}"] = covers.get(zone, 0) == want

    # sightlines against every mesh triangle of the scene
    sight = {}
    up = np.array([0.0, EYE, 0.0])
    for line, (a, b, want) in SIGHTLINES.items():
        if a not in anchors or b not in anchors:
            checks[f"sightline_{line}"] = False
            sight[line] = {"error": "anchor missing"}
            continue
        hits = sorted(set(owner[segment_hits(anchors[a] + up, anchors[b] + up, tris)]))
        blocker_hits = [h for h in hits if h.startswith("BLOCKER_")]
        sight[line] = {"hit_objects": hits[:20]}
        checks[f"sightline_{line}"] = bool(blocker_hits) if want == "blocked" else not hits

    return {
        "checks": checks,
        "problems": (object_problems + strip_problems)[:40],
        "route_lengths_m": {k: (v if math.isfinite(v) else None) for k, v in routes.items()},
        "strips": strip_report,
        'roof_profile': profile,
        'cover_placement': cover_report,
        "zone_tiles": zones,
        "tile_labels": dict(Counter(t["zone"] for t in tiles)),
        "tiles_not_floor_cells": not_cells[:20],
        "cover_counts": dict(covers),
        "blockers": blockers[:20],
        "sightlines": sight,
        "anchors": {k: [round(float(c), 4) for c in v] for k, v in anchors.items()},
        "objects": object_table(g),
        "mesh_nodes": sum(node["mesh"] is not None for node in g.nodes),
    }


def _nearest_steps(pts: list[np.ndarray]) -> list[float]:
    """Diagnostics: nearest-neighbour walk from the first anchor (not used to decide)."""
    rest = list(range(1, len(pts) - 1))
    cur, steps = pts[0], []
    while rest:
        j = min(rest, key=lambda k: float(np.linalg.norm(pts[k] - cur)))
        steps.append(round(float(np.linalg.norm(pts[j] - cur)), 3))
        cur = pts[j]
        rest.remove(j)
    steps.append(round(float(np.linalg.norm(pts[-1] - cur)), 3))
    return steps[:30]


def object_table(g: Gltf) -> list[dict]:
    """Prefixed objects with world origins and surfaces, not included in the JSON report."""
    rows = []
    for node in g.nodes:
        name = node["name"]
        if isinstance(name, str) and name.startswith(PREFIXES):
            rows.append({"name": name, "origin": [float(v) for v in node["world"][:3, 3]],
                         "mesh": node["mesh"] is not None, 'triangles': g.world_triangles(node)})
    return rows


def _surface_matches(source, target, tolerance):
    """Check vertices, edge midpoints and face centres against the other triangle surface."""
    samples = np.concatenate((source.reshape(-1, 3), source.mean(axis=1),
                              ((source + np.roll(source, 1, axis=1)) / 2).reshape(-1, 3)))
    samples = np.unique(samples, axis=0)
    low = target.min(axis=1) - tolerance
    high = target.max(axis=1) + tolerance
    batch = max(1, 100000 // len(target))
    for start in range(0, len(samples), batch):
        chunk = samples[start:start + batch]
        indices, faces = np.nonzero(((chunk[:, None] >= low) & (chunk[:, None] <= high)).all(axis=2))
        if len(np.unique(indices)) != len(chunk):
            return False
        vertices = target[faces]
        edges = np.roll(vertices, -1, axis=1) - vertices
        offsets = chunk[indices, None] - vertices
        normal = np.cross(edges[:, 0], edges[:, 1])
        norm = np.linalg.norm(normal, axis=1)
        inside = (np.sum(np.cross(edges, offsets) * normal[:, None], axis=2) >= 0).all(axis=1)
        close = inside & (norm > 0) & (abs(np.sum(offsets[:, 0] * normal, axis=1)) <= norm * tolerance)
        fraction = np.sum(edges * offsets, axis=2) / np.maximum((edges**2).sum(axis=2), 1e-20)
        to_edge = offsets - np.clip(fraction, 0, 1)[:, :, None] * edges
        close |= ((to_edge**2).sum(axis=2) <= tolerance**2).any(axis=1)
        if len(np.unique(indices[close])) != len(chunk):
            return False
    return True


def same_surface(first, second, tolerance):
    first, second = [np.asarray(mesh, dtype=float).reshape(-1, 3, 3) for mesh in (first, second)]
    if not len(first) or not len(second):
        return len(first) == len(second)
    if not np.isfinite(first).all() or not np.isfinite(second).all():
        return False
    for bound in (np.min, np.max):
        if np.any(abs(bound(first, axis=(0, 1)) - bound(second, axis=(0, 1))) > tolerance):
            return False
    if first.shape == second.shape and np.all(np.linalg.norm(first - second, axis=2) <= tolerance):
        return True
    return _surface_matches(first, second, tolerance) and _surface_matches(second, first, tolerance)


def source_sightlines(rows):
    """Recheck the two eye rays on evaluated, prefixed source geometry."""
    result = {}
    for line, (start, end, want) in SIGHTLINES.items():
        if not all('ANCHOR_' + name in rows for name in (start, end)):
            result[line] = False
            continue
        origin, goal = [np.asarray(rows['ANCHOR_' + name]['origin']) + [0, EYE, 0] for name in (start, end)]
        hit = any(segment_hits(origin, goal, np.asarray(row['triangles'], dtype=float)).any()
                  for name, row in rows.items() if want == 'open' or name.startswith('BLOCKER_'))
        result[line] = hit if want == 'blocked' else not hit
    return result


# ---------------------------------------------------------------- handoff

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*(.*?)\s*#*\s*$")
_NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
_SEPARATOR = r"(?::[*`_]*\s*\|?|\|)"
_LENGTH = re.compile(rf"\b_*route_length_m_*\b[^:|\n]*{_SEPARATOR}[^\d+\-|\n]*?({_NUMBER})")
_COUNT_SOURCES = {
    'relay_cover_count': ('cover_counts', 'relay_bay'),
    'atrium_cover_count': ('cover_counts', 'atrium'),
    'extraction_cover_count': ('cover_counts', 'extraction'),
    'service_tunnel_tile_count': ('zone_tiles', 'service_tunnel'),
}
_COUNT = re.compile(rf"^\s*(?:[-+*|]\s*)?[*`_]*({'|'.join(_COUNT_SOURCES)})[*`_]*\s*"
                    rf"(?:\([^)]*\)\s*)?{_SEPARATOR}([^|\n]*)")


def handoff_lengths(text: str) -> dict[str, float | None]:
    """The first route_length_m number in the first section whose heading names each route."""
    sections: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        m = _HEADING.match(line)
        if m:
            sections.append((m.group(1), []))
        elif sections:
            sections[-1][1].append(line)
    found: dict[str, float | None] = {}
    for route in ROUTES:
        found[route] = None
        for heading, body in sections:
            if re.search(rf"(?<![A-Za-z0-9_]){route}(?![A-Za-z0-9_])", heading):
                values = [_LENGTH.search(line) for line in body]
                values = [float(v.group(1)) for v in values if v]
                if values:
                    found[route] = values[0]
                    break
    return found


def check_handoff(text: str, geometry: dict) -> tuple[dict, dict]:
    stated = handoff_lengths(text)
    checks = {}
    for route, value in stated.items():
        measured = geometry['route_lengths_m'].get(route)
        checks[f'handoff_{route}'] = (value is not None and measured is not None
                                      and abs(value - measured) <= HANDOFF_TOL)

    counts = {}
    for line in text.splitlines():
        match = _COUNT.search(line)
        if not match or not match[2].strip(' \t*`_'):
            continue
        key = match[1]
        group, zone = _COUNT_SOURCES[key]
        measured = geometry[group].get(zone, 0)
        number = re.search(_NUMBER, match[2])
        value = float(number[0]) if number else None
        counts.setdefault(key, {'measured': measured, 'stated': []})['stated'].append(value)
        check = f'handoff_{key}'
        checks[check] = checks.get(check, True) and value == measured
    return checks, {'handoff_route_length_m': stated, 'handoff_counts': counts}
