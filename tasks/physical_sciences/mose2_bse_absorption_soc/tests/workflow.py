"""Read compact QE and BerkeleyGW input evidence without running any submitted files."""

import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np


def number(token):
    value = float(token.lower().replace('d', 'e'))
    if not math.isfinite(value):
        raise ValueError('nonfinite deck value')
    return value


def qe_value(text, key, default=''):
    match = re.search(rf'\b{key}\s*=\s*[\'\"]?([^\'\"\s,]+)', text, re.I)
    return match[1] if match else default


def reciprocal_basis(text):
    if qe_value(text, 'ibrav') == '4':
        cell = np.array([[1., 0.], [-0.5, math.sqrt(3) / 2]])
    else:
        match = re.search(r'cell_parameters[^\n]*\n([^\n]+)\n([^\n]+)', text, re.I)
        if not match:
            raise ValueError('no hexagonal cell')
        cell = np.array([[number(token) for token in row.split()[:2]] for row in match.groups()])
        if cell.shape != (2, 2) or not np.linalg.norm(cell[0]):
            raise ValueError('invalid in-plane cell')
        cell /= np.linalg.norm(cell[0])
    if abs(np.linalg.norm(cell[1]) - 1) > .001 or abs(abs(cell[0] @ cell[1]) - .5) > .001:
        raise ValueError('not the hexagonal primitive cell')
    return np.linalg.inv(cell).T


def valley(basis):
    return np.array([1., np.sign(basis[0] @ basis[1]), 0.]) / 3


def equivalent(first, second, tol=1e-5):
    delta = np.asarray(first) - second
    return np.all(abs(delta - np.rint(delta)) <= tol, axis=-1)


def at_valley(points, corner):
    return equivalent(points, corner) | equivalent(points, -corner)


def qe_points(text, basis, expected=None):
    match = re.search(r'\bk_points\b([^\n]*)\n([\s\S]+)', text, re.I)
    if not match:
        raise ValueError('no K_POINTS')
    mode = match[1].lower().strip(' (){}\t') or 'tpiba'
    lines = match[2].splitlines()
    if mode == 'automatic' and expected is None:
        row = [int(token) for token in lines[0].split()]
        if len(row) != 6 or min(row[:3]) <= 0:
            raise ValueError('invalid automatic mesh')
        return tuple(row[:3]), np.array(row[3:]) / 2
    if mode not in ('crystal', 'tpiba', 'crystal_b', 'tpiba_b'):
        raise ValueError('no explicit path or mesh')
    count = int(lines[0])
    if count < 1 or count >= len(lines):
        raise ValueError('incomplete K_POINTS')
    rows = np.array([[number(token) for token in line.split()[:4]] for line in lines[1:count + 1]])
    if rows.shape != (count, 4):
        raise ValueError('incomplete K_POINTS rows')
    points = rows[:, :3].copy()
    if mode.startswith('tpiba'):
        points[:, :2] = points[:, :2] @ np.linalg.inv(basis)
    if mode.endswith('_b'):
        steps = [int(step) for step in rows[:-1, 3]]
        if not steps or min(steps) < 1 or sum(steps) + 1 != expected:
            raise ValueError('path sample count differs')
        points = np.vstack([np.linspace(start, end, step, endpoint=False)
                            for start, end, step in zip(points, points[1:], steps)] + [points[-1:]])
    return points


def band_path(blocks, qe):
    axis = np.array(blocks[0])[:, 0]
    if len(axis) < 4 or axis[-1] <= axis[0] or (np.diff(axis) < 0).any():
        raise ValueError('band export needs a sampled, increasing dispersion path')
    for block in blocks:
        if len(block) != len(axis) or not np.allclose(np.array(block)[:, 0], axis, rtol=0, atol=1e-5):
            raise ValueError('band blocks do not share the path coordinates')
    if any(np.ptp(np.array(block)[:, 1]) < .001 for block in blocks[45:47]):
        raise ValueError('no band-edge dispersion')
    for name, text in qe.items():
        try:
            if int(qe_value(text, 'nbnd', str(len(blocks)))) != len(blocks):
                continue
            basis = reciprocal_basis(text)
            points = qe_points(text, basis, len(axis))
        except ValueError:
            continue
        if len(points) != len(axis) or not np.allclose(points[:, 2], 0, atol=1e-5):
            continue
        indices = np.flatnonzero(at_valley(points, valley(basis)))
        if not len(indices) or not equivalent(2 * points, np.zeros(3)).any():
            continue
        steps = np.linalg.norm(np.diff(points[:, :2] @ basis, axis=0), axis=1)
        distance = np.r_[0, steps.cumsum()]
        if steps.max() > 1/6 + 1e-5 or np.count_nonzero(steps > 1e-5) < 3:
            continue
        if np.allclose((axis - axis[0]) / np.ptp(axis), distance / distance[-1], atol=.0005):
            return {'deck': name, 'samples': len(axis), 'valley_indices': indices.tolist()}
    raise ValueError('no SOC QE deck matches the full sampled path through K/K′ and Γ or M')


@dataclass
class Mesh:
    source: str
    size: tuple
    shift: np.ndarray
    bands: int
    corner: np.ndarray
    role: str
    points: np.ndarray | None = None
    listed: int | None = None

    def contains(self, points):
        return equivalent(np.asarray(points) * self.size, self.shift, 1e-4)


def converted_meshes(qe, converters):
    meshes = []
    qe_dirs = {Path(name).parent for name in qe}
    for name, text in qe.items():
        try:
            basis = reciprocal_basis(text)
            points = qe_points(text, basis)
            bands = int(qe_value(text, 'nbnd', '46'))
        except ValueError:
            continue
        for source, converter in converters.items():
            directory = Path(source).parent
            if directory != Path('.') and directory in qe_dirs and directory != Path(name).parent:
                continue
            if qe_value(text, 'prefix', 'pwscf') != qe_value(converter, 'prefix', 'pwscf'):
                continue
            if qe_value(converter, 'wfng_flag').lower().strip('./') not in ('true', 't'):
                continue
            if qe_value(converter, 'real_or_complex', '2') != '2':
                continue
            try:
                if qe_value(converter, 'wfng_nk1') and qe_value(converter, 'wfng_kgrid', 'true').lower().strip('.') in ('true', 't'):
                    size = tuple(int(qe_value(converter, f'wfng_nk{idx}')) for idx in (1, 2, 3))
                    shift = np.array([number(qe_value(converter, f'wfng_dk{idx}', '0')) for idx in (1, 2, 3)])
                elif isinstance(points, tuple):
                    size, shift = points
                else:
                    size = tuple(len(np.unique(axis.round(6) % 1)) for axis in points.T)
                    shift = points[0] * size % 1
            except ValueError:
                continue
            if min(size) < 1 or size[2] != 1 or math.prod(size) > 10_000_000:
                continue
            role = qe_value(converter, 'wfng_file').lower().split('/')[-1]
            mesh = Mesh(f'{name} + {source}', size, shift, bands, valley(basis), role)
            if isinstance(points, tuple):
                fits = size == points[0] and equivalent(shift, points[1])
            else:
                mesh.listed = len(points)
                fits = len(points) <= math.prod(size) <= 12 * len(points) and mesh.contains(points).all()
                if fits and len(points) > 1:
                    indices = np.rint(points * size - shift).astype(int) % size
                    fits = len(np.unique(indices, axis=0)) == len(points)
                    if fits and len(points) < math.prod(size):
                        fits = any(np.gcd.reduce(np.r_[np.diff(axis), dim]) == 1
                                   for axis, dim in zip(indices.T, size) if dim > 1)
                if fits and len(points) == math.prod(size):
                    mesh.points = points
            if fits:
                meshes.append(mesh)
    return meshes


def block_rows(text, block):
    match = re.search(rf'(?im)^\s*begin\s+{block}\s*\n([\s\S]*?)^\s*end\b', text)
    return [[number(token) for token in line.split()] for line in match[1].splitlines() if line.strip()] if match else []


def integer(settings, key, default=None):
    tokens = settings.get(key, [])
    if not tokens and default is not None:
        return default
    if len(tokens) != 1 or int(tokens[0]) <= 0:
        raise ValueError(f'invalid {key}')
    return int(tokens[0])


def gw_handoff(meshes, bgw, kpoints, logs, headers):
    if not meshes:
        raise ValueError('no matching SOC wavefunction and pw2bgw inputs')
    screening, sigma = [], []
    for name, (text, settings) in bgw.items():
        if 'cell_slab_truncation' not in settings:
            continue
        if settings.get('epsilon_cutoff') and number(settings['epsilon_cutoff'][0]) > 0:
            rows = block_rows(text, 'qpoints')
            if rows and all(len(row) >= 5 and row[3] for row in rows):
                screening.append((name, rows, integer(settings, 'number_bands', 47)))
        rows = block_rows(text, 'kpoints')
        if rows and ('band_index_min' in settings or block_rows(text, 'diag')) and all(
                len(row) == 4 and row[3] for row in rows):
            points = np.array([np.array(row[:3]) / row[3] for row in rows])
            selected = block_rows(text, 'diag')
            bands = ({int(row[0]) for row in selected} if selected else
                     range(integer(settings, 'band_index_min'), integer(settings, 'band_index_max') + 1))
            limits = (min(bands), max(bands)) if selected else (bands.start, bands.stop - 1)
            header = (int((settings.get('frequency_dependence') or ['1'])[0]), *limits)
            sigma.append((name, points, bands, header, integer(settings, 'number_bands', limits[1])))
    if not screening or not sigma:
        raise ValueError('missing slab-truncated epsilon or Sigma deck with points and bands')
    if not logs:
        raise ValueError('no native Sigma rows')
    coordinates = np.array([point for _, point, _, _ in logs])
    for mesh in meshes:
        if not mesh.contains(list(kpoints)).all():
            continue
        used = set()
        for point, rows in kpoints.items():
            available = set()
            for idx in np.flatnonzero(equivalent(coordinates, point)):
                filename, _, spin, logged = logs[idx]
                for name, points, bands, header, count in sigma:
                    if (headers[filename] == header and count <= mesh.bands and equivalent(points, point).any()
                            and all(band in bands and band <= count for band in logged)):
                        available.update((spin, band) for band in logged)
                        used.add(name)
            if not rows.keys() <= available:
                break
        else:
            for name, rows, count in screening:
                if count > mesh.bands:
                    continue
                regular = [np.array(row[:3]) / row[3] for row in rows if row[4] == 0]
                if regular and not equivalent(np.array(regular) * mesh.size, np.zeros(3), 1e-4).all():
                    continue
                shifts = [np.array(row[:3]) / row[3] for row in rows if row[4] == 1]
                if shifts and not any(other.size == mesh.size and equivalent(
                        other.shift - mesh.shift, delta * mesh.size, 1e-4) for other in meshes for delta in shifts):
                    continue
                return {'wavefunctions': mesh.source, 'epsilon': name, 'sigma': sorted(used)}
    raise ValueError('Sigma log settings/points/bands or screening shift/bands disagree with the decks or converted mesh')


def optical_mesh(settings, kernels, meshes, states, noeh, suffix):
    if 'cell_slab_truncation' not in settings:
        raise ValueError('absorption lacks slab truncation')
    if states['mirrored_branch_skipped'] and 'full_bse' not in settings:
        raise ValueError('paired branches need full_bse in the matching deck')
    for key, count in [('val', noeh['nvb']), ('cond', noeh['ncb'])]:
        if integer(settings, f'number_{key}_bands_fine') != count:
            raise ValueError(f'fine {key} band count disagrees with transitions')
    total = len(noeh['eig'])
    expected = integer(settings, 'number_eigenvalues', total)
    if expected > total or expected != len(states['energies']):
        raise ValueError('excitation count differs from the transition space or requested eigenvalue count')
    coarse = [integer(settings, f'number_{key}_bands_coarse') for key in ('val', 'cond')]
    kernel = next((name for name, deck in kernels.items() if 'cell_slab_truncation' in deck
                   and ('full_bse' not in settings or 'extended_kernel' in deck)
                   and coarse == [integer(deck, f'number_{key}_bands') for key in ('val', 'cond')]), None)
    if not kernel or not any(mesh.bands >= 46 + coarse[1] for mesh in meshes):
        raise ValueError('no matching slab kernel and coarse band space')
    if not ('use_momentum' in settings or 'use_velocity' in settings) or 'use_dos' in settings or suffix == '_b3':
        raise ValueError('not an in-plane optical spectrum')
    if 'polarization' in settings:
        vector = [number(token) for token in settings['polarization']]
        if len(vector) != 3 or not math.hypot(*vector[:2]) or abs(vector[2]) > 1e-5 * math.hypot(*vector[:2]):
            raise ValueError('polarization is not in-plane')
    candidates = [mesh for mesh in meshes if math.prod(mesh.size) == noeh['nkpt']
                  and ('no_symmetries_fine_grid' not in settings or mesh.listed in (None, noeh['nkpt']))
                  and mesh.bands >= 46 + noeh['ncb'] and not mesh.role.startswith('wfnq')
                  and abs(mesh.shift[2]) < 1e-5]
    candidates.sort(key=lambda mesh: (mesh.role != 'wfn_fi', np.linalg.norm(mesh.shift), mesh.points is None))
    for mesh in candidates:
        shifted = None
        if 'use_momentum' not in settings:
            shifted = next((other.source for other in meshes if other.size == mesh.size
                            and ('no_symmetries_shifted_grid' not in settings or other.listed in (None, noeh['nkpt']))
                            and abs(other.shift[2] - mesh.shift[2]) < 1e-5
                            and not equivalent(other.shift, mesh.shift, 1e-8)), None)
            if not shifted:
                continue
        indices = None
        if mesh.points is not None and 'no_symmetries_fine_grid' in settings:
            indices = (np.flatnonzero(at_valley(mesh.points, mesh.corner)) + 1).tolist()
        return {'kernel': kernel, 'fine': mesh.source, 'size': mesh.size, 'shift': mesh.shift.tolist(), 'k_indices': indices,
                'shifted': shifted, 'holds_k': bool(mesh.contains(mesh.corner) or mesh.contains(-mesh.corner))}
    raise ValueError('no matching QE/converted fine mesh or in-plane velocity shift')
