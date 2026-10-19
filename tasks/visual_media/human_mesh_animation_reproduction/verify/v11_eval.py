"""Unchanged geometry helpers extracted from the v1.1 evaluator."""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Any
import numpy as np
try:
    from scipy.spatial import cKDTree
except Exception:
    cKDTree = None

FRAME_START = 1

FRAME_END = 60

FRAME_COUNT = 60

SURFACE_SAMPLE_COUNT_TARGET = 100_000

VERTEX_SAMPLE_FALLBACK_TARGET = 4_096

CHAMFER_PAIRWISE_FALLBACK_TARGET = 20_000

def _as_text(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="ignore")
    return str(value)

def _frame_name(frame_number: int) -> str:
    return f"frame_{frame_number:04d}.obj"

def _sample_vertices(
    vertices: np.ndarray,
    target: int = VERTEX_SAMPLE_FALLBACK_TARGET,
) -> np.ndarray:
    if len(vertices) <= target:
        return vertices
    step = max(1, len(vertices) // target)
    sampled = vertices[::step]
    return sampled[:target]

def _pairwise_min_distances(src: np.ndarray, dst: np.ndarray, chunk_size: int = 256) -> np.ndarray:
    mins = np.empty(len(src), dtype=np.float64)
    for start in range(0, len(src), chunk_size):
        chunk = src[start : start + chunk_size]
        diffs = chunk[:, None, :] - dst[None, :, :]
        dists = np.sqrt(np.sum(diffs * diffs, axis=2))
        mins[start : start + len(chunk)] = dists.min(axis=1)
    return mins

@dataclass(frozen=True)
class ObjMesh:
    vertices: np.ndarray
    triangles: np.ndarray

async def _read_obj_mesh(session: cb.DesktopSession, path: str) -> ObjMesh:
    raw = await session.read_file(path)
    vertices: list[tuple[float, float, float]] = []
    triangles: list[tuple[int, int, int]] = []
    for line in _as_text(raw).splitlines():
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

        face_indices: list[int] = []
        for token in tokens:
            first = token.split("/")[0]
            if not first:
                face_indices = []
                break
            try:
                idx = int(first)
            except ValueError:
                face_indices = []
                break

            if idx > 0:
                zero_based = idx - 1
            elif idx < 0:
                zero_based = len(vertices) + idx
            else:
                face_indices = []
                break

            if zero_based < 0 or zero_based >= len(vertices):
                face_indices = []
                break
            face_indices.append(zero_based)

        if len(face_indices) < 3:
            continue

        # Fan triangulation keeps evaluation faithful for OBJ polygons.
        anchor = face_indices[0]
        for i in range(1, len(face_indices) - 1):
            triangles.append((anchor, face_indices[i], face_indices[i + 1]))

    if not vertices:
        raise RuntimeError(f"OBJ has no readable vertices: {path}")

    triangle_array = (
        np.asarray(triangles, dtype=np.int32) if triangles else np.empty((0, 3), dtype=np.int32)
    )
    return ObjMesh(vertices=np.asarray(vertices, dtype=np.float64), triangles=triangle_array)

def _surface_triangle_data(mesh: ObjMesh) -> tuple[np.ndarray, np.ndarray]:
    if len(mesh.triangles) == 0:
        return (
            np.empty((0, 3, 3), dtype=np.float64),
            np.empty(0, dtype=np.float64),
        )

    triangle_vertices = mesh.vertices[mesh.triangles]
    edge1 = triangle_vertices[:, 1] - triangle_vertices[:, 0]
    edge2 = triangle_vertices[:, 2] - triangle_vertices[:, 0]
    areas = 0.5 * np.linalg.norm(np.cross(edge1, edge2), axis=1)
    valid = areas > 1e-12
    return triangle_vertices[valid], areas[valid]

def _sample_surface_points(
    mesh: ObjMesh,
    rng: np.random.Generator,
    target_count: int,
) -> tuple[np.ndarray | None, str]:
    triangle_vertices, areas = _surface_triangle_data(mesh)
    if len(triangle_vertices) == 0:
        return None, "vertex_fallback_no_faces"

    total_area = float(areas.sum())
    if total_area <= 1e-12:
        return None, "vertex_fallback_degenerate_faces"

    triangle_indices = rng.choice(
        len(triangle_vertices),
        size=target_count,
        replace=True,
        p=areas / total_area,
    )
    chosen = triangle_vertices[triangle_indices]

    u = rng.random(target_count)
    v = rng.random(target_count)
    sqrt_u = np.sqrt(u)
    bary_a = 1.0 - sqrt_u
    bary_b = sqrt_u * (1.0 - v)
    bary_c = sqrt_u * v
    samples = (
        chosen[:, 0] * bary_a[:, None]
        + chosen[:, 1] * bary_b[:, None]
        + chosen[:, 2] * bary_c[:, None]
    )
    return samples, "surface"

def _chamfer_distance(ref_points: np.ndarray, candidate_points: np.ndarray) -> float | None:
    if len(ref_points) == 0 or len(candidate_points) == 0:
        return None
    if cKDTree is not None:
        ref_tree = cKDTree(ref_points)
        cand_tree = cKDTree(candidate_points)
        ref_to_cand = cand_tree.query(ref_points, k=1)[0]
        cand_to_ref = ref_tree.query(candidate_points, k=1)[0]
    else:
        ref_to_cand = _pairwise_min_distances(ref_points, candidate_points)
        cand_to_ref = _pairwise_min_distances(candidate_points, ref_points)
    return float((ref_to_cand.mean() + cand_to_ref.mean()) * 0.5)

def _normalized_chamfer_score(mean_ncd: float) -> float:
    return float(max(0.0, min(1.0, math.exp(-40.0 * mean_ncd))))

def _bbox_diagonal(vertices: np.ndarray) -> float:
    mins = np.min(vertices, axis=0)
    maxs = np.max(vertices, axis=0)
    return float(np.linalg.norm(maxs - mins))

def _frame_rng(frame_number: int) -> np.random.Generator:
    return np.random.default_rng(20260407 + frame_number)

def _frame_eval_points(
    mesh: ObjMesh,
    *,
    frame_number: int,
) -> tuple[np.ndarray, str, int]:
    rng = _frame_rng(frame_number)
    sample_count = SURFACE_SAMPLE_COUNT_TARGET
    if cKDTree is None:
        # The pure NumPy fallback is O(n*m), so cap points to keep Stage 2 runnable.
        sample_count = CHAMFER_PAIRWISE_FALLBACK_TARGET

    surface_points, mode = _sample_surface_points(mesh, rng, sample_count)
    if surface_points is not None:
        return surface_points, mode, sample_count

    fallback_target = (
        VERTEX_SAMPLE_FALLBACK_TARGET if cKDTree is not None else CHAMFER_PAIRWISE_FALLBACK_TARGET
    )
    return _sample_vertices(mesh.vertices, fallback_target), mode, fallback_target
