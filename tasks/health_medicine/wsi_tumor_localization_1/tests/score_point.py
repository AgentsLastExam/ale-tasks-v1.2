"""Score one level-0 point against the slide's annotated metastases (v1.1's _score_center_point, revised).

The reference annotation (assets/tumor_001.xml, ASAP XML) holds two polygons in the group
"Tumor": two foci of one metastasis, 0.555 mm2 and 0.116 mm2, 3,986 px apart in the same lymph
node. Each <Annotation> is its own closed ring, and the tumor is the union of the two polygons.
A point inside either ring (even-odd rule) is at distance 0; any other point's distance is the
shortest distance to an edge of either ring, which is its distance to the union. v1.1 joined the
vertices of both annotations into one ring: the two joining edges, about 4,050 px each, crossed
the gap between the foci, so a 0.02 mm2 sliver of non-tumor tissue counted as inside and
distances were measured to edges that are not tumor boundary.

Reward: 1 at distance <= MARGIN_PX, the union dilated by 75 um, the margin CAMELYON16's own
evaluation allows for annotation imprecision (75 um is 308.5 px at the slide's 0.243094 um/px;
308 px); beyond that it falls linearly to 0 over RAMP_PX = 1,000 px, so
reward = max(0, 1 - (distance - 308) / 1000) and a point 1,308 px or more from the tumor scores 0.
v1.1 scored 1 inside its joined ring and max(0, 1 - distance / 10000) outside it, which paid 0.30
for normal lymphoid tissue 1.7 mm from the tumor and 0.94 for stroma 623 px outside it.

Pure Python (xml.etree, math), so the verifier needs no packages.
"""

import math
from xml.etree import ElementTree

MARGIN_PX = 308.0
RAMP_PX = 1000.0

Ring = list[tuple[float, float]]


def parse_annotation(xml_bytes: bytes) -> list[Ring]:
    """One ring per <Annotation>, in its Coordinate order. Anything unexpected raises."""
    root = ElementTree.fromstring(xml_bytes)
    rings: list[Ring] = []
    for annotation in root.iter("Annotation"):
        if annotation.get("Type") != "Polygon" or annotation.get("PartOfGroup") != "Tumor":
            raise ValueError(f"unexpected annotation {annotation.attrib}")
        coordinates = list(annotation.iter("Coordinate"))
        if [int(c.get("Order")) for c in coordinates] != list(range(len(coordinates))):
            raise ValueError(f"{annotation.get('Name')}: Coordinate Order is not 0..n-1")
        ring = [(float(c.get("X")), float(c.get("Y"))) for c in coordinates]
        if ring and ring[0] == ring[-1]:
            ring.pop()
        if len(ring) < 3:
            raise ValueError(f"{annotation.get('Name')}: fewer than three vertices")
        rings.append(ring)
    if not rings:
        raise ValueError("no annotation polygons")
    return rings


def area_and_centroid(ring: Ring) -> tuple[float, float, float]:
    """Shoelace area (absolute) and centroid of one ring."""
    twice_area = cx = cy = 0.0
    x0, y0 = ring[-1]
    for x1, y1 in ring:
        cross = x0 * y1 - x1 * y0
        twice_area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
        x0, y0 = x1, y1
    return abs(twice_area) / 2, cx / (3 * twice_area), cy / (3 * twice_area)


def union_centroid(rings: list[Ring]) -> tuple[float, float]:
    """Area-weighted centroid of the rings (disjoint here), as ground_truth.json records it."""
    parts = [area_and_centroid(ring) for ring in rings]
    total = sum(area for area, _, _ in parts)
    return (sum(area * x for area, x, _ in parts) / total, sum(area * y for area, _, y in parts) / total)


def inside(x: float, y: float, ring: Ring) -> bool:
    """Even-odd ray casting."""
    result = False
    x0, y0 = ring[-1]
    for x1, y1 in ring:
        if (y1 > y) != (y0 > y) and x < x1 + (y - y1) * (x0 - x1) / (y0 - y1):
            result = not result
        x0, y0 = x1, y1
    return result


def distance_to_edges(x: float, y: float, ring: Ring) -> float:
    best = math.inf
    ax, ay = ring[-1]
    for bx, by in ring:
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        t = 0.0 if length_sq == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / length_sq))
        best = min(best, math.hypot(x - (ax + t * dx), y - (ay + t * dy)))
        ax, ay = bx, by
    return best


def distance_to_tumor(x: float, y: float, rings: list[Ring]) -> float:
    """0 inside the union of the rings, else the distance to its boundary."""
    if any(inside(x, y, ring) for ring in rings):
        return 0.0
    return min(distance_to_edges(x, y, ring) for ring in rings)


def reward_for_distance(distance: float) -> float:
    if distance <= MARGIN_PX:
        return 1.0
    return max(0.0, 1.0 - (distance - MARGIN_PX) / RAMP_PX)
