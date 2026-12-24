"""Locate the dominant upper-storey envelope from geometry, in millimetres.

Overlapping sections reject sloping ramps and isolated high details without requiring
mesh connectivity, names, floor slabs or a particular horizontal origin/orientation.
The small section-gap tolerance joins separately exported facade panels. Recognition
is deliberately broader than the dimensional acceptance checks: finding an envelope
does not establish correct dimensions, floors, circulation or placement.
"""

import numpy as np


SECTION_MM = (25_500.0, 27_500.0, 30_500.0)
CELL_MM = 250.0
MIN_AREA_MM2 = 20_000_000.0


def convex_hull(points):
    points = np.unique(np.round(points, 3), axis=0)
    if len(points) < 3:
        return points
    chains = []
    for ordered in (points, points[::-1]):
        chain = []
        for point in ordered:
            while len(chain) >= 2:
                first = chain[-1] - chain[-2]
                second = point - chain[-2]
                if first[0] * second[1] - first[1] * second[0] > 0:
                    break
                chain.pop()
            chain.append(point)
        chains.append(chain[:-1])
    return np.array(chains[0] + chains[1])


def section_segments(triangles, height):
    above = triangles[:, :, 2] > height
    crossing = above != np.roll(above, 1, axis=1)
    start = triangles[crossing]
    delta = np.roll(triangles, 1, axis=1)[crossing] - start
    fraction = (height - start[:, 2]) / delta[:, 2]
    return (start[:, :2] + fraction[:, None] * delta[:, :2]).reshape(-1, 2, 2)


def hull_area(hull):
    if len(hull) < 3:
        return 0.0
    local = hull - hull[0]
    return abs(np.sum(local[:, 0] * np.roll(local[:, 1], -1) -
                      local[:, 1] * np.roll(local[:, 0], -1))) / 2


def tower_outline(triangles):
    """Return the largest persistent building-scale section, or an empty hull."""
    sections = [section_segments(triangles, height) for height in SECTION_MM]
    nonempty = [section for section in sections if section.size]
    if len(nonempty) < 2:
        return np.empty((0, 2))
    origin = np.concatenate(nonempty).min(axis=(0, 1))
    support = {}
    samples = []
    for section in sections:
        points = []
        for start, end in section:
            count = max(2, int(np.ceil(np.max(abs(end - start)) / (CELL_MM / 2))) + 1)
            points.extend(np.linspace(start, end, count))
        points = np.array(points).reshape(-1, 2)
        cells = np.rint((points - origin) / CELL_MM).astype(int)
        samples.extend(zip(map(tuple, cells), points))
        expanded = {(col + dx, row + dy) for col, row in set(map(tuple, cells))
                    for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        for cell in expanded:
            support[cell] = support.get(cell, 0) + 1
    remaining = {cell for cell, count in support.items() if count >= 2}
    labels = {}
    component = 0
    while remaining:
        pending = [remaining.pop()]
        for col, row in pending:
            labels[col, row] = component
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    neighbor = col + dx, row + dy
                    if neighbor in remaining:
                        remaining.remove(neighbor)
                        pending.append(neighbor)
        component += 1
    groups = [[] for _ in range(component)]
    for cell, point in samples:
        if cell in labels:
            groups[labels[cell]].append(point)
    best = np.empty((0, 2))
    best_area = MIN_AREA_MM2
    for points in groups:
        if len(points) < 3:
            continue
        hull = convex_hull(points)
        area = hull_area(hull)
        if area > best_area:
            best, best_area = hull, area
    return best
