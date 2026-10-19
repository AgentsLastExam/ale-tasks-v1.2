"""Unchanged v1.1 robotics scene scoring helpers and VLM prompt."""
from __future__ import annotations
from typing import Any

PASS_THRESHOLD = 0.70

SPATIAL_TOL_M = 0.02

ROTATION_TOL_DEG = 8.0

MATERIAL_COLOR_TOL = 0.12

MATERIAL_PROP_TOL = 0.15

LIGHT_POS_TOL_M = 0.5

LIGHT_ENERGY_TOL_FRAC = 0.30

MIN_BLEND_BYTES = 10_000

MIN_PNG_BYTES = 5_000

MIN_OBJ_BYTES = 100

def _angle_error_deg(a: float, b: float) -> float:
    delta = abs(a - b) % 360.0
    return min(delta, 360.0 - delta)

def _pass_fraction(passes: list[bool]) -> float:
    if not passes:
        return 0.0
    return sum(1.0 for item in passes if item) / len(passes)

def _spatial_score(reference_spec: dict[str, Any], metrics: dict[str, Any]) -> float:
    observed = metrics.get("objects", {})
    checks: list[bool] = []
    for obj in reference_spec["objects"]:
        candidate = observed.get(obj["name"])
        for axis, ref_val in enumerate(obj["position"]):
            checks.append(
                candidate is not None
                and abs(candidate["location"][axis] - ref_val) < SPATIAL_TOL_M
            )
    return _pass_fraction(checks)

def _rotation_score(reference_spec: dict[str, Any], metrics: dict[str, Any]) -> float:
    observed = metrics.get("objects", {})
    checks: list[bool] = []
    for obj in reference_spec["objects"]:
        candidate = observed.get(obj["name"])
        for axis, ref_val in enumerate(obj["rotation_deg"]):
            if obj["name"] == "potted_meat_can" and axis == 2:
                continue
            checks.append(
                candidate is not None
                and _angle_error_deg(candidate["rotation_deg"][axis], ref_val) < ROTATION_TOL_DEG
            )
    return _pass_fraction(checks)

def _material_score(reference_spec: dict[str, Any], metrics: dict[str, Any]) -> float:
    observed = metrics.get("objects", {})
    checks: list[bool] = []
    for obj in reference_spec["objects"]:
        candidate = observed.get(obj["name"])
        material = None if candidate is None else candidate.get("material")
        for idx, ref_val in enumerate(obj["material"]["base_color_rgb"]):
            checks.append(
                material is not None
                and abs(material["base_color_rgb"][idx] - ref_val) < MATERIAL_COLOR_TOL
            )
        checks.append(
            material is not None
            and abs(material["roughness"] - obj["material"]["roughness"]) < MATERIAL_PROP_TOL
        )
        checks.append(
            material is not None
            and abs(material["metallic"] - obj["material"]["metallic"]) < MATERIAL_PROP_TOL
        )
    return _pass_fraction(checks)

def _export_score(
    metrics: dict[str, Any],
    file_sizes: dict[str, int] | None = None,
) -> float:
    exports = metrics.get("exports", {})
    sizes = file_sizes or {}
    checks = [
        exports.get("verification_render", False)
        and sizes.get("verification_render", 0) >= MIN_PNG_BYTES,
        exports.get("mustard_bottle", False)
        and sizes.get("mustard_bottle", 0) >= MIN_OBJ_BYTES,
        exports.get("mug", False)
        and sizes.get("mug", 0) >= MIN_OBJ_BYTES,
        exports.get("potted_meat_can", False)
        and sizes.get("potted_meat_can", 0) >= MIN_OBJ_BYTES,
        exports.get("full_scene", False)
        and sizes.get("full_scene", 0) >= MIN_OBJ_BYTES,
    ]
    return _pass_fraction(checks)

def _light_match_score(reference_light: dict[str, Any], candidate_light: dict[str, Any]) -> float:
    checks = [
        abs(candidate_light["location"][0] - reference_light["position"][0]) < LIGHT_POS_TOL_M,
        abs(candidate_light["location"][1] - reference_light["position"][1]) < LIGHT_POS_TOL_M,
        abs(candidate_light["location"][2] - reference_light["position"][2]) < LIGHT_POS_TOL_M,
        abs(candidate_light["energy"] - reference_light["energy"])
        <= (LIGHT_ENERGY_TOL_FRAC * reference_light["energy"]),
    ]
    return _pass_fraction(checks)

def _lighting_score(reference_spec: dict[str, Any], metrics: dict[str, Any]) -> float:
    candidate_lights = metrics.get("lights", [])
    ref_lights = [
        reference_spec["lighting"]["key_light"],
        reference_spec["lighting"]["fill_light"],
        reference_spec["lighting"]["rim_light"],
    ]
    best_scores = {0: 0.0}
    for candidate_light in candidate_lights:
        previous_scores = best_scores.copy()
        for ref_index, ref_light in enumerate(ref_lights):
            if candidate_light.get("type", "").upper() != ref_light["type"].upper():
                continue
            match_score = _light_match_score(ref_light, candidate_light)
            ref_bit = 1 << ref_index
            for matched_mask, score in previous_scores.items():
                if matched_mask & ref_bit:
                    continue
                next_mask = matched_mask | ref_bit
                best_scores[next_mask] = max(
                    best_scores.get(next_mask, 0.0), score + match_score
                )
    return max(best_scores.values()) / len(ref_lights)

_VLM_PROMPT = """\
Compare these two top-down renders of a tabletop scene with objects.
Image 1 is the REFERENCE (ground truth). Image 2 is the CANDIDATE (to evaluate).

Score each dimension from 0.0 to 1.0:
- object_count: Same number and types of distinct objects on the table?
- spatial_layout: Objects in similar relative positions?
- camera_perspective: Same viewing angle and framing?
- material_fidelity: Similar colors, textures, surface appearance on the objects?
- lighting_quality: Similar brightness, shadow direction, highlight distribution?
- table_surface: Table appearance similar (color, texture, proportion)?

Return ONLY a JSON object with exactly these six keys and float values, nothing else."""

def _final_score(
    reference_spec: dict[str, Any],
    metrics: dict[str, Any],
    vlm_score: float,
    file_sizes: dict[str, int] | None = None,
) -> dict[str, float]:
    spatial = _spatial_score(reference_spec, metrics)
    rotation = _rotation_score(reference_spec, metrics)
    material = _material_score(reference_spec, metrics)
    export = _export_score(metrics, file_sizes)
    lighting = _lighting_score(reference_spec, metrics)
    final = (
        0.15 * spatial
        + 0.10 * rotation
        + 0.10 * material
        + 0.05 * export
        + 0.15 * lighting
        + 0.45 * vlm_score
    )
    return {
        "spatial_score": spatial,
        "rotation_score": rotation,
        "material_score": material,
        "export_score": export,
        "lighting_score": lighting,
        "vlm_render_score": vlm_score,
        "final_score": final,
        "pass_threshold": PASS_THRESHOLD,
    }
