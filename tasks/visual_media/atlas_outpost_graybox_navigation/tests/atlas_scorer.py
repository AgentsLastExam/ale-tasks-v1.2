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
- Routes: the sum of shortest paths between consecutive waypoints over all strips.
- Zone budgets: the tile count of the strip between each zone's two anchors, as the starter pairs
  them (v1.1's measure); the zone label in a tile's name is free. Cover budgets count cover
  blocks by the zone label in their names.
- Sightlines: eye points 1.6 m above the anchor origins (glTF +Y); the sniper segment must cross
  a BLOCKER_ triangle, the roof segment no triangle at all.
- Handoff: each route section's ``route_length_m`` value, the first number after the ``:`` (or
  the table cell ``|``) that follows the key, equals the measured length (+-0.05).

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
        return abs(float(np.linalg.norm(a - b)) - length) <= TOL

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


def _shortest(graph: dict, start: str, goal: str) -> float:
    best = {start: 0.0}
    queue = [(0.0, start)]
    while queue:
        cost, node = heapq.heappop(queue)
        if node == goal:
            return cost
        if cost > best.get(node, math.inf):
            continue
        for nxt, weight in graph.get(node, ()):
            if cost + weight < best.get(nxt, math.inf):
                best[nxt] = cost + weight
                heapq.heappush(queue, (cost + weight, nxt))
    return math.inf


def measure_gltf(gltf_path: Path, output_root: Path) -> dict:
    """Checks and measurements of the glTF; raises Fail when it cannot be read at all."""
    g = Gltf(gltf_path, output_root)
    checks: dict[str, bool] = {}
    object_problems: list[str] = []
    strip_problems: list[str] = []

    anchors: dict[str, np.ndarray] = {}
    tiles: list[dict] = []
    covers: Counter = Counter()
    blockers: list[str] = []
    for node in g.nodes:
        name = node["name"] if isinstance(node["name"], str) else ""
        if not name.startswith(PREFIXES):
            continue
        tris = g.world_triangles(node)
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
    for (a, b), members in sorted(strips.items()):
        centres = [t["centre"] for t in members]
        too_close = [
            [members[i]["name"], members[j]["name"]]
            for i in range(len(centres)) for j in range(i + 1, len(centres))
            if np.linalg.norm(centres[i] - centres[j]) < MIN_SEP
        ]
        ok = not too_close and _chain(anchors[a], anchors[b], centres) is not None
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
    checks["strips_are_chains"] = bool(strips) and not strip_problems

    routes = {}
    for route, chain in ROUTES.items():
        total = 0.0
        for left, right in zip(chain, chain[1:]):
            total += _shortest(graph, left, right) if left in anchors and right in anchors else math.inf
        routes[route] = total
        checks[f"route_{route}"] = abs(total - ROUTE_TARGETS[route]) < 1e-6

    zones = {zone: len(strips.get(tuple(sorted(pair)), [])) for zone, pair in ZONE_STRIPS.items()}
    for zone, want in ZONE_BUDGETS.items():
        checks[f"zone_{zone}"] = zones[zone] == want
    for zone, want in COVER_BUDGETS.items():
        checks[f"cover_{zone}"] = covers.get(zone, 0) == want

    # sightlines against every mesh triangle of the scene
    all_tris, owner = [], []
    for node in g.nodes:
        tris = g.world_triangles(node)
        if len(tris):
            all_tris.append(tris)
            owner.extend([node["name"] if isinstance(node["name"], str) else ""] * len(tris))
    tris = np.concatenate(all_tris) if all_tris else np.zeros((0, 3, 3))
    owner = np.array(owner, dtype=object)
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
    """Prefixed objects with their world origin (glTF axes), for the .blend comparison."""
    rows = []
    for node in g.nodes:
        name = node["name"]
        if isinstance(name, str) and name.startswith(PREFIXES):
            rows.append({"name": name, "origin": [float(v) for v in node["world"][:3, 3]],
                         "mesh": node["mesh"] is not None})
    return rows


# ---------------------------------------------------------------- handoff

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*(.*?)\s*#*\s*$")
_LENGTH = re.compile(r"route_length_m[^:|\n]*[:|][^0-9+\-\n]*([+-]?\d+(?:\.\d+)?)")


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
