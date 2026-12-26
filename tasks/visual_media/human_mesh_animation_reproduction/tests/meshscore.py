"""Mesh reading and surface distances shared by the frame score and the scene check.

OBJ reading is v1.1's: `v` lines with three numbers, `f` lines with positive or negative indices
(`v`, `v/vt`, `v//vn`, `v/vt/vn`), invalid faces skipped, polygons fan-triangulated, every object
in the file joined. Surface samples are v1.1's: area-weighted triangle choice and uniform
barycentric points from a seeded generator. Distances are exact point-to-surface distances
(libigl's AABB tree), so the score no longer depends on how two meshes happen to be sampled.
"""

from __future__ import annotations

import math

import numpy as np

FRAMES = range(1, 61)
SAMPLES = 100_000  # surface samples per mesh and frame, as in v1.1
SEED_BASE = 20260407  # v1.1's per-frame seed: default_rng(SEED_BASE + frame)
# Bounding-box diagonal of the pristine input/character.obj (v1.1 read it from the live input
# file, which the agent can change). It only scales reported distances: the reward is a ratio.
DIAG = 2.13343965


class MeshError(ValueError):
    """The delivered mesh cannot be scored (no readable vertices or no surface)."""


def read_obj(path, *, rings=None, seams=None) -> tuple[np.ndarray, np.ndarray]:
    vertices: list[tuple[float, float, float]] = []
    triangles: list[tuple[int, int, int]] = []
    with open(path, "rb") as handle:
        text = handle.read().decode("utf-8", errors="ignore")
    for line in text.splitlines():
        if line.startswith("v "):
            parts = line.split()
            if len(parts) < 4:
                continue
            try:
                vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
            except ValueError:
                continue
            continue
        if not line.startswith("f "):
            continue
        tokens = line.split()[1:]
        if len(tokens) < 3:
            continue
        face: list[int] = []
        for token in tokens:
            first = token.split("/")[0]
            try:
                index = int(first)
            except ValueError:
                face = []
                break
            if index > 0:
                index -= 1
            elif index < 0:
                index += len(vertices)
            else:
                face = []
                break
            if not 0 <= index < len(vertices):
                face = []
                break
            face.append(index)
        if face and rings is not None:
            rings.append(face)
        if face and seams is not None:
            for index, token in zip(face, tokens):
                seams.setdefault(index, set()).add(token.partition('/')[2])
        for k in range(1, len(face) - 1):
            triangles.append((face[0], face[k], face[k + 1]))
    if not vertices:
        raise MeshError("no readable vertices")
    V = np.asarray(vertices, dtype=np.float64)
    if not np.isfinite(V).all():
        raise MeshError("non-finite vertex coordinates")
    F = np.asarray(triangles, dtype=np.int64).reshape(-1, 3)
    return V, F


def triangle_areas(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    T = V[F]
    return 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)


def sample_surface(V: np.ndarray, F: np.ndarray, count: int,
                   rng: np.random.Generator) -> np.ndarray:
    """v1.1's sampler: triangles by area (those above 1e-12), uniform barycentric points."""
    T = V[F]
    areas = triangle_areas(V, F)
    keep = areas > 1e-12
    T, areas = T[keep], areas[keep]
    total = float(areas.sum())
    if len(T) == 0 or total <= 1e-12:
        raise MeshError("no surface (no faces with area)")
    chosen = T[rng.choice(len(T), size=count, replace=True, p=areas / total)]
    u = rng.random(count)
    v = rng.random(count)
    su = np.sqrt(u)
    return (chosen[:, 0] * (1.0 - su)[:, None] + chosen[:, 1] * (su * (1.0 - v))[:, None]
            + chosen[:, 2] * (su * v)[:, None])


def closest_face(points: np.ndarray, V: np.ndarray,
                 F: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Exact distance from each point to the triangle mesh (V, F), and the nearest triangle."""
    import igl

    if len(F) == 0:
        raise MeshError("no faces")
    squared, face, _ = igl.point_mesh_squared_distance(
        np.ascontiguousarray(points, dtype=np.float64),
        np.ascontiguousarray(V, dtype=np.float64),
        np.ascontiguousarray(F, dtype=np.int64),
    )
    return np.sqrt(np.maximum(squared, 0.0)), np.asarray(face, dtype=np.int64)


def surface_distance(points: np.ndarray, V: np.ndarray, F: np.ndarray) -> np.ndarray:
    """Exact distance from each point to the nearest point of the triangle mesh (V, F)."""
    return closest_face(points, V, F)[0]


def surface_area(V: np.ndarray, F: np.ndarray) -> float:
    """Total area of the triangles as read (fan-triangulated polygons)."""
    return float(triangle_areas(V, F).sum()) if len(F) else 0.0


def frame_distance(ref: tuple[np.ndarray, np.ndarray], cand: tuple[np.ndarray, np.ndarray],
                   frame: int) -> float:
    """Symmetric point-to-surface Chamfer of one frame, divided by DIAG.

    Unlike cloud-to-cloud scoring, each side is measured against the other side's surface.
    """
    rng = np.random.default_rng(SEED_BASE + frame)
    ref_samples = sample_surface(*ref, SAMPLES, rng)
    cand_samples = sample_surface(*cand, SAMPLES, rng)
    a = float(surface_distance(ref_samples, *cand).mean())
    b = float(surface_distance(cand_samples, *ref).mean())
    value = 0.5 * (a + b) / DIAG
    if not math.isfinite(value):
        raise MeshError("distance is not finite")
    return value
