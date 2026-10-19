"""Original v1.1 center-point scoring functions."""
import math
from typing import Any
from xml.etree import ElementTree

def _number(payload: dict[str, Any], key: str) -> float:
    value = payload[key]
    if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{key} must be a finite number")
    return float(value)

def _score_center_point(
    prediction: dict[str, Any], reference: dict[str, Any], annotation_text: str
) -> float:
    point = (_number(prediction, "x"), _number(prediction, "y"))
    polygon = _parse_annotation_polygon(annotation_text)
    if _point_in_polygon(point, polygon):
        return 1.0
    tolerance = float(reference.get("tolerance_pixels", 10000.0))
    if tolerance <= 0:
        return 0.0
    distance = _distance_to_polygon(point, polygon)
    return max(0.0, 1.0 - distance / tolerance)

def _parse_annotation_polygon(annotation_text: str) -> list[tuple[float, float]]:
    root = ElementTree.fromstring(annotation_text)
    points: list[tuple[float, float]] = []
    for elem in root.iter():
        if elem.tag.endswith("Coordinate") and "X" in elem.attrib and "Y" in elem.attrib:
            points.append((float(elem.attrib["X"]), float(elem.attrib["Y"])))
    if len(points) < 3:
        raise ValueError("annotation polygon has fewer than three points")
    return points

def _point_in_polygon(point: tuple[float, float], polygon: list[tuple[float, float]]) -> bool:
    x, y = point
    inside = False
    j = len(polygon) - 1
    for i, (xi, yi) in enumerate(polygon):
        xj, yj = polygon[j]
        intersects = (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi
        if intersects:
            inside = not inside
        j = i
    return inside

def _distance_to_polygon(point: tuple[float, float], polygon: list[tuple[float, float]]) -> float:
    distances = [
        _distance_to_segment(point, polygon[i], polygon[(i + 1) % len(polygon)])
        for i in range(len(polygon))
    ]
    return min(distances)

def _distance_to_segment(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> float:
    px, py = point
    ax, ay = start
    bx, by = end
    dx = bx - ax
    dy = by - ay
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
    nearest_x = ax + t * dx
    nearest_y = ay + t * dy
    return math.hypot(px - nearest_x, py - nearest_y)
