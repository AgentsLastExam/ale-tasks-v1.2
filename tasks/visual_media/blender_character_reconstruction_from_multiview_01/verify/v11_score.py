"""Unmodified numerical scoring functions from the v1.1 character task."""
from __future__ import annotations
import math
from io import BytesIO
from typing import Any
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
from skimage.metrics import structural_similarity
BACKGROUND_GRAY = 0.52
MASK_THRESHOLD = 0.06
APPROVED_BLENDER_50_PREFIX = "Blender 5.0"
DEV_FALLBACK_BLENDER_51_PREFIX = "Blender 5.1"

def _clamp01(value: float) -> float:
    return float(max(0.0, min(1.0, value)))


def _load_gray_image(raw: bytes) -> np.ndarray:
    image = Image.open(BytesIO(raw)).convert("L")
    return np.asarray(image, dtype=np.float32) / 255.0


def _foreground_mask(gray: np.ndarray) -> np.ndarray:
    return np.abs(gray - BACKGROUND_GRAY) > MASK_THRESHOLD


def _mask_iou(mask_a: np.ndarray, mask_b: np.ndarray) -> float:
    intersection = float(np.logical_and(mask_a, mask_b).sum())
    union = float(np.logical_or(mask_a, mask_b).sum())
    if union <= 0.0:
        return 1.0
    return intersection / union


def _render_similarity(reference_png: bytes, candidate_png: bytes) -> dict[str, float]:
    ref = _load_gray_image(reference_png)
    cand = _load_gray_image(candidate_png)
    if ref.shape != cand.shape:
        raise RuntimeError(f"render shape mismatch: reference={ref.shape} candidate={cand.shape}")
    ssim = float(structural_similarity(ref, cand, data_range=1.0))
    iou = _mask_iou(_foreground_mask(ref), _foreground_mask(cand))
    combined = (0.7 * ssim) + (0.3 * iou)
    return {
        "ssim": ssim,
        "mask_iou": iou,
        "combined": float(combined),
    }


def _sample_vertices(vertices: np.ndarray, limit: int) -> np.ndarray:
    if len(vertices) <= limit:
        return vertices
    step = max(1, len(vertices) // limit)
    sampled = vertices[::step]
    return sampled[:limit]


def _parse_obj_vertices(raw: bytes) -> np.ndarray:
    vertices: list[tuple[float, float, float]] = []
    for line in raw.decode("utf-8", errors="ignore").splitlines():
        if not line.startswith("v "):
            continue
        parts = line.split()
        if len(parts) < 4:
            continue
        try:
            vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
        except ValueError:
            continue
    if not vertices:
        raise RuntimeError("OBJ has no readable vertices")
    return np.asarray(vertices, dtype=np.float64)


def _bbox_diagonal(vertices: np.ndarray) -> float:
    mins = np.min(vertices, axis=0)
    maxs = np.max(vertices, axis=0)
    return float(np.linalg.norm(maxs - mins))


def _geometry_similarity(
    reference_obj: bytes,
    candidate_obj: bytes,
    sample_limit: int,
) -> dict[str, float]:
    ref_vertices = _sample_vertices(_parse_obj_vertices(reference_obj), sample_limit)
    cand_vertices = _sample_vertices(_parse_obj_vertices(candidate_obj), sample_limit)
    reference_scale = max(_bbox_diagonal(ref_vertices), 1e-6)
    ref_tree = cKDTree(ref_vertices)
    cand_tree = cKDTree(cand_vertices)
    ref_to_cand = cand_tree.query(ref_vertices, k=1)[0]
    cand_to_ref = ref_tree.query(cand_vertices, k=1)[0]
    chamfer = float((ref_to_cand.mean() + cand_to_ref.mean()) * 0.5)
    normalized = chamfer / reference_scale
    score = float(math.exp(-14.0 * normalized))
    return {
        "sample_limit": float(sample_limit),
        "reference_scale": reference_scale,
        "mean_chamfer": chamfer,
        "normalized_chamfer": normalized,
        "score": score,
    }


def _bbox_similarity(scale_guide: dict[str, Any], metrics: dict[str, Any]) -> dict[str, float]:
    ref_box = scale_guide["computed_bounding_box"]
    ref_center = np.asarray(ref_box["center"], dtype=np.float64)
    ref_extent = np.asarray(ref_box["extent"], dtype=np.float64)
    cand_center = np.asarray(metrics["bbox_center"], dtype=np.float64)
    cand_extent = np.asarray(metrics["bbox_extent"], dtype=np.float64)
    center_offset = float(np.linalg.norm(cand_center - ref_center))
    center_limit = float(
        scale_guide["allowed_bounding_box_ranges"]["max_center_offset_world_units"]
    )
    center_score = _clamp01(1.0 - (center_offset / max(center_limit * 4.0, 1e-6)))

    extent_ratios = cand_extent / np.maximum(ref_extent, 1e-6)
    extent_scores = [_clamp01(1.0 - (abs(float(ratio) - 1.0) / 0.35)) for ratio in extent_ratios]
    score = (0.4 * center_score) + (0.6 * (sum(extent_scores) / len(extent_scores)))
    return {
        "center_offset": center_offset,
        "center_score": center_score,
        "extent_ratio_x": float(extent_ratios[0]),
        "extent_ratio_y": float(extent_ratios[1]),
        "extent_ratio_z": float(extent_ratios[2]),
        "score": float(score),
    }


def _dedupe_paths(candidates: list[str]) -> list[str]:
    deduped: list[str] = []
    for candidate in candidates:
        if candidate and candidate not in deduped:
            deduped.append(candidate)
    return deduped


def _blender_version_rank(version_line: str) -> int | None:
    line = version_line.strip()
    if line.startswith(APPROVED_BLENDER_50_PREFIX):
        return 0
    if line.startswith(DEV_FALLBACK_BLENDER_51_PREFIX):
        return 1
    return None
