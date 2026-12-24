"""Coordinate-level comparisons against independently extracted physical monitors."""

GROUPS = (('stations', 'DBC', 'max_settlement_mm'), ('profiles', 'CX', 'max_disp_mm'))
DETAIL_LIMIT = 100


def targets_at(rows, elevation):
    import numpy as np

    ordered = sorted(rows, key=lambda row: (*row['xyz_m'], *row['u_m'], *row.get('element_ids', [])))
    owners = {}
    for row in ordered:
        for owner in row.get('element_ids', []):
            owners.setdefault(owner, []).append(row)
    if owners and not all(row.get('element_ids') for row in ordered):
        raise ValueError('Incomplete evaluator profile owner identities')
    targets = []
    for samples in ([owners[owner] for owner in sorted(owners)] if owners else [ordered]):
        exact = [row for row in samples if abs(row['xyz_m'][2] - elevation) < 1e-8]
        if exact:
            targets.extend((row['u_m'], [row]) for row in exact)
            continue
        below = [row for row in samples if row['xyz_m'][2] < elevation]
        above = [row for row in samples if row['xyz_m'][2] > elevation]
        if not below or not above:
            continue
        lower = [row for row in below if row['xyz_m'][2] == below[-1]['xyz_m'][2]]
        upper = [row for row in above if row['xyz_m'][2] == above[0]['xyz_m'][2]]
        if any(len({tuple(row['u_m']) for row in group}) > 1 for group in (lower, upper)):
            raise ValueError('Ambiguous evaluator profile interpolation within one trace')
        start, end = lower[0], upper[0]
        fraction = (elevation - start['xyz_m'][2]) / (end['xyz_m'][2] - start['xyz_m'][2])
        value = (1 - fraction) * np.asarray(start['u_m']) + fraction * np.asarray(end['u_m'])
        targets.append((value, [start, end]))
    if not targets and ordered[0]['xyz_m'][2] < elevation < ordered[-1]['xyz_m'][2]:
        raise ValueError('Evaluator profile has no common owner across the interpolation interval')
    return targets


def monitor_report(reported, native):
    """Retain all failure counts and bounded coordinate details; never average away errors."""
    import numpy as np

    quantities = {}
    for group, prefix, quantity in GROUPS:
        result = {'passed': True, 'checked_rows': 0, 'failure_count': 0, 'findings': [], 'omitted_findings': 0}
        quantities[quantity] = result

        def fail(name, reason, **details):
            result['passed'] = False
            result['failure_count'] += 1
            if len(result['findings']) < DETAIL_LIMIT:
                result['findings'].append({'monitor': name, 'reason': reason, **details})

        expected_names = {f'{prefix}{number}' for number in range(1, 11)}
        expected_rows = native[group]
        if {row['monitor'] for row in expected_rows} != expected_names:
            raise ValueError('Evaluator extraction lacks required ' + prefix + ' monitors')
        rows = reported.get(group) if isinstance(reported, dict) else None
        if not isinstance(rows, list):
            fail(prefix, 'Missing or unreadable monitor rows')
            continue
        if any(not isinstance(row, dict) or row.get('monitor') not in expected_names for row in rows):
            fail(prefix, 'Unknown or malformed monitor row')
        for name in sorted(expected_names, key=lambda label: int(label[len(prefix):])):
            expected = [row for row in expected_rows if row['monitor'] == name]
            expected_points = np.asarray([row['xyz_m'] for row in expected], dtype=float)
            expected_values = np.asarray([row['u_m'] for row in expected], dtype=float)
            if (expected_points.shape != (len(expected), 3) or expected_values.shape != expected_points.shape
                    or not np.isfinite(expected_points).all() or not np.isfinite(expected_values).all()):
                raise ValueError('Malformed evaluator extraction at ' + name)
            actual = [row for row in rows if isinstance(row, dict) and row.get('monitor') == name]
            try:
                points = np.asarray([row['xyz_m'] for row in actual], dtype=float)
                values = np.asarray([row['u_m'] for row in actual], dtype=float)
                valid = (points.shape == (len(actual), 3) and values.shape == points.shape
                         and np.isfinite(points).all() and np.isfinite(values).all())
            except (ValueError, TypeError, KeyError, OverflowError):
                valid = False
            if not valid or not actual:
                fail(name, 'Missing or malformed physical readings')
                continue
            result['checked_rows'] += len(actual)
            if group == 'stations' and len(actual) != 1:
                fail(name, 'Duplicate station readings')
            if group == 'profiles':
                observed_range = [float(points[:, 2].min()), float(points[:, 2].max())]
                expected_range = [float(expected_points[:, 2].min()), float(expected_points[:, 2].max())]
                if not np.allclose(observed_range, expected_range, rtol=0, atol=1e-6):
                    fail(name, 'Incomplete wall top-to-toe coverage', reported_range_m=observed_range,
                         expected_range_m=expected_range)
                actual_max = float(np.linalg.norm(values[:, :2], axis=1).max()) * 1000
                expected_max = float(np.linalg.norm(expected_values[:, :2], axis=1).max()) * 1000
                limit = max(.30, .05 * expected_max)
                if abs(actual_max - expected_max) > limit:
                    fail(name, 'Profile maximum disagrees', reported_mm=actual_max, expected_mm=expected_max,
                         error_mm=abs(actual_max - expected_max), tolerance_mm=limit)
            for point, value in sorted(zip(points, values), key=lambda pair: (*pair[0], *pair[1])):
                if not np.allclose(point[:2], expected_points[0, :2], rtol=0, atol=1e-6):
                    fail(name, 'Wrong registered location', xyz_m=point.tolist(),
                         expected_xy_m=expected_points[0, :2].tolist(), tolerance_m=1e-6)
                    continue
                if group == 'stations':
                    if abs(point[2] - expected_points[0, 2]) > 1e-6:
                        fail(name, 'Wrong station height', xyz_m=point.tolist(),
                             expected_z_m=float(expected_points[0, 2]), tolerance_m=1e-6)
                        continue
                    targets = [(row['u_m'], [row]) for row in expected]
                else:
                    targets = targets_at(expected, point[2])
                if not targets:
                    fail(name, 'Elevation outside native profile', xyz_m=point.tolist())
                    continue
                alternatives = np.asarray([target[0] for target in targets])
                tolerances = np.maximum(.30 / 1000, .05 * np.abs(alternatives))
                residuals = value - alternatives
                if np.any(np.all(np.abs(residuals) <= tolerances, axis=1)):
                    continue
                closest = int(np.argmin(np.max(np.abs(residuals) / tolerances, axis=1)))
                sources = targets[closest][1]
                fail(name, 'Physical displacement disagrees', xyz_m=point.tolist(),
                     reported_mm=(value * 1000).tolist(), expected_mm=(alternatives[closest] * 1000).tolist(),
                     residual_mm=(residuals[closest] * 1000).tolist(),
                     tolerance_mm=(tolerances[closest] * 1000).tolist(),
                     failed_components=[axis for axis, error, limit in zip(('ux', 'uy', 'uz'),
                         np.abs(residuals[closest]), tolerances[closest]) if error > limit],
                     expected_alternatives_mm=(alternatives * 1000).tolist(),
                     reference_rows=[{'xyz_m': row['xyz_m'], 'element_ids': row.get('element_ids', [])}
                                     for row in sources])
        result['omitted_findings'] = result['failure_count'] - len(result['findings'])
    return {'passed': all(row['passed'] for row in quantities.values()), 'quantities': quantities}


def disagreement(report):
    for result in report['quantities'].values():
        if not result['passed']:
            first = result['findings'][0]
            return first['reason'] + ' at ' + first['monitor']
    return None


def compare_monitors(reported, native):
    reason = disagreement(monitor_report(reported, native))
    if reason:
        raise ValueError(reason)
    return True


def monitors_disagreement(reported, native):
    return disagreement(monitor_report(reported, native))
