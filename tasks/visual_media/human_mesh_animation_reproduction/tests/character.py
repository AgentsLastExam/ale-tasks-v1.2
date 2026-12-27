"""Match the pristine character to the bind mesh, then each evaluated mesh to its OBJ."""

from collections import Counter

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree


def components(count, rings):
    edges = coo_matrix((np.ones(rings.size), (rings.ravel(), np.roll(rings, 1, axis=1).ravel())),
                       shape=(count, count))
    return connected_components(edges, directed=False)[1]


def triangles(rings):
    return np.concatenate((rings[:, :3], rings[rings[:, 2] != rings[:, 3]][:, [0, 2, 3]]))


def tiled(rings, faces):
    """Consume each triangle once, allowing either complete diagonal pair for each quad."""
    if len(faces) != len(rings) + np.count_nonzero(rings[:, 2] != rings[:, 3]):
        return False
    remaining = Counter(map(tuple, np.sort(faces, axis=1).tolist()))
    for first, second, third, fourth in rings.tolist():
        left = tuple(sorted((first, second, third)))
        if third == fourth:
            if not remaining[left]:
                return False
            remaining[left] -= 1
            continue
        right = tuple(sorted((first, third, fourth)))
        if not remaining[left] or not remaining[right]:
            left = tuple(sorted((first, second, fourth)))
            right = tuple(sorted((second, third, fourth)))
        if not remaining[left] or not remaining[right] or left == right:
            return False
        remaining[left] -= 1
        remaining[right] -= 1
    return True


def multiplicities(mapping, limits):
    counts = np.bincount(mapping, minlength=len(limits))
    return np.all((counts >= 1) & (counts <= limits))


def component_order(vertices, rings):
    labels = components(len(vertices), rings)
    sizes = np.bincount(labels)
    return np.lexsort((labels, sizes[labels]))


def bind_map(pristine, base, rings, rotations):
    """Infer material vertex IDs without relying on object names or the shot's first pose."""
    vertices, quads, limits = pristine
    faces = triangles(rings)
    if len(faces) != 2 * len(quads) or not len(vertices) <= len(base) <= limits.sum():
        return None
    if len(base) == len(vertices) and tiled(quads, faces):
        return np.arange(len(base))
    if len(base) == len(vertices):
        mapping = np.empty(len(base), dtype=int)
        mapping[component_order(base, rings)] = component_order(vertices, quads)
        if tiled(quads, mapping[faces]):
            return mapping
    tree = cKDTree(vertices)
    center = (vertices.min(axis=0) + vertices.max(axis=0)) / 2
    origin = (base.min(axis=0) + base.max(axis=0)) / 2
    for rotation in rotations:
        oriented = (base - origin) @ rotation.T + center
        _, mapping = tree.query(oriented)
        if multiplicities(mapping, limits) and tiled(quads, mapping[faces]):
            return mapping
    return None


def select_objects(geometry, evaluated, points, tolerance):
    positions, rings, owners = evaluated
    used = np.unique(rings)
    if not len(used):
        return []
    distances = cKDTree(points).query(positions[used])[0]
    possible = np.setdiff1d(np.unique(owners[used]), owners[used[distances > tolerance]])
    possible = [idx for idx in possible if geometry[idx]['type'] == 'MESH']
    eligible = used[np.isin(owners[used], possible)]
    if not len(eligible):
        return []
    _, nearest = cKDTree(positions[eligible]).query(points)
    return np.unique(owners[eligible[nearest]]).tolist()


def extract(evaluated, selected):
    positions, rings, owners = evaluated
    rings = rings[np.isin(owners[rings[:, 0]], selected)]
    used, inverse = np.unique(rings, return_inverse=True)
    return positions[used], inverse.reshape(rings.shape), owners[used]


def evaluated_ids(base, mapping, posed, levels, body):
    """Keep material IDs through deformation; subdivision creates new surface vertices."""
    _, base_rings, base_owners = base
    vertices, rings, owners = posed
    ids = np.full(len(vertices), -1, dtype=int)
    body_mask = np.zeros(len(vertices), bool)
    for owner, level in levels.items():
        source = np.flatnonzero(base_owners == owner)
        target = np.flatnonzero(owners == owner)
        before = base_rings[base_owners[base_rings[:, 0]] == owner]
        after = rings[owners[rings[:, 0]] == owner]
        if not len(before) or not len(after):
            return None
        if not level:
            if len(source) != len(target):
                return None
            ids[target] = mapping[source]
            body_mask[target] = body[ids[target]]
            if not np.array_equal(mapping[before], ids[after]) and not tiled(mapping[before], ids[triangles(after)]):
                return None
        else:
            corners = 3 * len(before) + np.count_nonzero(before[:, 2] != before[:, 3])
            if len(triangles(after)) != 2 * corners * 4 ** (level - 1):
                return None
            if body[mapping[source]].any():
                labels = components(len(target), np.searchsorted(target, after))
                body_mask[target] = labels == np.argmax(np.bincount(labels))
    return ids, body_mask


def export_matches(posed, ids, limits, points, faces, tolerance):
    """Check both directions and incidence, welding only copies allowed by input seams."""
    vertices, rings, _ = posed
    material = np.where(ids >= 0, ids, len(limits) + np.arange(len(ids)))
    unique, first, inverse = np.unique(material, return_index=True, return_inverse=True)
    if len(unique) < len(vertices) and np.max(np.linalg.norm(vertices - vertices[first[inverse]], axis=1)) > tolerance:
        return False
    allowed = np.ones(len(unique), int)
    original = unique < len(limits)
    allowed[original] = limits[unique[original]]
    used, compact = np.unique(faces, return_inverse=True)
    compact = compact.reshape(faces.shape)
    points = points[used]
    if not len(unique) <= len(points) <= allowed.sum():
        return False
    if len(points) == len(vertices) and np.max(np.linalg.norm(points - vertices, axis=1)) <= tolerance:
        if tiled(inverse[rings], inverse[compact]):
            return True
    distances, nearest = cKDTree(vertices).query(points)
    mapped = inverse[nearest]
    if distances.max() > tolerance or not multiplicities(mapped, allowed):
        return False
    if cKDTree(points).query(vertices)[0].max() > tolerance:
        return False
    return tiled(inverse[rings], mapped[compact])


def centered(values):
    return values - values.mean(axis=0)


def rms(values):
    return float(np.sqrt(np.mean(np.sum(values ** 2, axis=1))))


def align(source, target):
    """Place a surface in the centered target's coordinates without scaling or reflection."""
    source = centered(source)
    left, _, right = np.linalg.svd(source.T @ target)
    if np.linalg.det(left @ right) < 0:
        left[:, -1] *= -1
    return source @ (left @ right)


def deformation(samples):
    """Require a changing, non-rigid modifier contribution on the exported body."""
    if len(samples) < 2:
        return {'ok': False, 'reason': 'no comparable keyed Armature modifier samples'}
    start, unbound = samples[0]
    start = centered(start)
    initial = start - align(unbound, start)
    effect = travel = 0.0
    for pose, off in samples[1:]:
        aligned = align(pose, start)
        travel = max(travel, rms(aligned - start))
        effect = max(effect, rms(aligned - align(off, aligned) - initial))
    noise = 0.00002
    minimum = max(noise, 0.05 * travel)
    return {'ok': travel > noise and effect > minimum, 'modifier_change_rms_m': effect,
            'body_change_rms_m': travel, 'minimum_m': minimum}


def motion_diagnostics(body_poses, target):
    errors = np.linalg.norm(body_poses - target, axis=-1)
    steps = np.linalg.norm(np.diff(body_poses, axis=0), axis=-1)
    reference_steps = np.linalg.norm(np.diff(target, axis=0), axis=-1)
    worst = int(np.argmax(steps.max(axis=1)))
    return {'mean_corresponding_body_error_m': float(errors.mean()),
            'max_body_step_m': float(steps.max()), 'step_from_frame': worst + 1,
            'reference_max_step_at_same_transition_m': float(reference_steps[worst].max()),
            'mean_body_step_vector_error_m': float(np.linalg.norm(
                np.diff(body_poses - target, axis=0), axis=-1).mean())}
