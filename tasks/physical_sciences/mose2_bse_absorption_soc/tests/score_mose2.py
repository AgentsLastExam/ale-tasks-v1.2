"""Score the MoSe2 SOC GW-BSE deliverables: evidence gates, then v1.1's continuous score.

v1.1 (tasks/physical_sciences/_shared/materials_science/_common.py, `_score_mose2`) scored four
files: the band table (DFT direct gap 0.25, band edges at one k-point 0.15, SOC splittings 0.15),
the A-exciton peak (0.20), the B-A splitting (0.10) and the cosine similarity to the hidden
reference spectrum (0.15). Every target is a textbook number, so a typed-in band table and a
spectrum of two Gaussians scored 0.85-0.89, and runs that skipped Sigma scored like the rest.
The instruction now asks for BerkeleyGW's own files behind the results. The three band
components count only if the chain gates and the band gates pass, the three exciton components
only if the chain gates and the BSE gates pass; a broken BSE no longer costs the band credit of
a real DFT and Sigma run, and a broken band table not the exciton credit.

Chain gates (both parts):

1. SOC SCF, wavefunction and converter decks, and slab-truncated epsilon and Sigma decks.
2. Sigma (output/eqp*.dat and output/sigma_hp*.log): identify K geometrically in the QE cell.
   Merge consistent k/spin/band rows, including partitions over bands at the same point.
   - Every row of the eqp file is a row of a delivered sigma_hp log at the same k-point (Emf and
     Eqp0 or Eqp1 within SIGMA_LOG_MATCH = 1e-4 eV; both files print 9 decimals, the
     full-frequency log 6), and every row of those log blocks satisfies the identities Sigma
     writes them with (Sigma/shiftenergy.f90): Sig = X + SX-X + CH, Eqp0 = Emf - Vxc + Sig (KIH +
     Sig with a KIH file) and, with a Znk column, Eqp1 = Eo + Znk (Eqp0 - Eo). Three real Sigma
     runs meet them to 2e-9 eV. An eqp1.dat edited by hand (a GW correction chosen for the score)
     fails unless the self-energy table is forged with it. A block is the first diagonal table
     after a k line; a log that also holds Sigma's stdout (sigma.x > sigma_hp.log) carries its
     3-decimal tables, which match nothing, after the real ones.
   - The quasiparticle gap at K lies in [1.9, 4.6] eV. Converged G0W0 for free-standing MoSe2 is
     2.1-2.4 eV (Ramasubramaniam PRB 86, 115409 (2012): 2.33 eV; Rasmussen and Thygesen JPCC 119,
     13169 (2015): 2.1-2.2 eV); the 6x6 k-grids every finishing v1.1 run used overestimate it:
     they reported 2.95-4.19 eV at K (runs 03 and 08: 2.95; 22: 3.66; 15: 3.70; 14: 3.80;
     26: 4.19), and the reference run gives 3.91. 1.9 rejects a mean-field gap passed off as a
     quasiparticle gap (1.34 eV); 4.6 rejects the 8.3-8.5 eV of v1.1's broken 3x3 runs.
   Several eqp files may be delivered (eqp0/eqp1); one passing is enough.

Band gates (the band components):

3. All bands span the same sampled QE path. The figure shows the band-edge dispersion.
4. At the path's K valley, the energies relative to band 46 of bands 1-2 (Mo 4s),
   23-28 (Mo 4p) and 33-48 (the valence manifold and the gap) equal the verifier's own PBE+SOC
   bands for the staged structure and pseudopotentials (assets/reference/pbe_soc_bands_k.dat:
   pw.x 6.7, ecutwfc 80 Ry, 12x12 SCF grid) within 0.75 eV each. Honest tables differ from it by
   at most 0.009 eV at 60 Ry (a 60 Ry / 9x9 run, v1.1's reference table), 0.055 eV at 45 Ry (the
   reference run), 0.22 eV at 35 Ry and 0.55 eV at 30 Ry (Mo 4s; the valence manifold 0.40 eV);
   an 80 Ry / 12x12 run's table matches to 1e-4 eV. Typed-in tables miss by 1.2-1.5 eV in the
   valence manifold and by about 49 eV on Mo 4s, which no band-structure figure shows. Bands
   3-22 (Se 3d) and 29-32 (Se 4s) are left out: they move by 0.9 eV (Se 3d) and 0.2 eV (Se 4s)
   between 45 and 80 Ry. A table needs a real PBE+SOC run with the staged pseudopotentials.
5. The eqp file's mean-field gap at K equals the band table's direct gap within 0.05 eV: both are
   PBE+SOC at K (the reference run differs by 4e-5 eV; a band table shifted by the GW correction
   is off by > 2 eV, and a Sigma run without K is compared with the gap at another k-point,
   2.84 eV at Gamma).

BSE gates (the exciton components):

6. The figure shows the spectral features of absorption_eh.dat.
7. Matching kernel and absorption decks are delivered; kernel_scaling must be 1: BerkeleyGW lists it
   under experimental features for testing, and scaling the kernel moves A at will (v1.1 run 31
   used 0.25 to put A near 1.6 eV; 0.5 moves the reference's A from 1.68 to 2.80 eV).
8. Spectrum against eigenvalues (output/eigenvalues*.dat, BerkeleyGW's file):
   - absorption_eh.dat's eps2 is the broadened exciton spectrum of the file: the cosine
     similarity between eps2 and sum_S |d_S|^2 [g(w - W_S) - g(w + W_S)] (BerkeleyGW's absp.f90,
     g Gaussian or Lorentzian, width fitted) is at least 0.95 from W_min - 0.3 eV to
     W_min + 1.5 eV. BerkeleyGW's own file, an x/y or b1/b2 average, a Lorentzian or Voigt
     profile and a resampled copy give > 0.99; v1.1 run 04's energy map 1.032 E - 0.150 gives
     0.72, Gaussians at the experimental A/B energies 0.83.
   - No excitation energy in the file behind the spectrum (one with cosine >= 0.95) is below
     -0.001 eV (a numerical tolerance); other delivered eigenvalues files, such as a discarded
     test run, are not checked. MoSe2 is gapped, so a negative BSE excitation energy means the
     calculation broke down numerically: one run whose coarse-to-fine interpolation had norm
     errors above 0.9 listed six states down to -0.275 eV, which the emission term turns into
     eps2 = -4.9 at 0.27 eV. A cap on the binding energy would not catch this: honest 6x6-grid
     runs overbind to about 2.2 eV (the reference 2.23 eV), and that run's 2.22 eV did too. A full
     BSE with the generic solvers (full_bse_solver_gvx, ELPA) also lists the branch -Omega_S,
     which holds no excitation energies. It is skipped, as BerkeleyGW's absp.f90 skips it, only
     when an absorption deck declares full_bse (BerkeleyGW's switch off Tamm-Dancoff), every row
     has the six full-BSE numbers (complex left and right dipoles, four in a TDA file) and the
     sorted negative energies equal minus the sorted positive ones within 1e-4 eV, as many of
     each.
   - The fitted broadening is at most 0.07 eV: the instruction asks for about 0.05 eV or less so
     that A and B are resolved (a 0.10 eV Gaussian fits as 0.10, a 0.06 eV Lorentzian as 0.06).
   - The spectrum's first peak (first local maximum above 2 % of the window's largest value)
     is the lowest bright exciton's peak (bright: |d|^2 at least 10 % of the largest within 1 eV
     of the lowest state; spin-dark states have ~1e-12 of it): it lies within 0.06 eV of a bright
     state, and the lowest bright state lies at most 0.06 eV above it or 0.06 eV plus two fitted
     widths below it, where a weaker state merges into the peak's rising edge. A fine grid
     without K splits A: on a 10x10 grid states at 1.567 eV (|d|^2 10) and 1.580 eV (3) rise
     into the peak at 1.66 eV of states at 1.651 and 1.661 eV (32 and 42), 0.093 eV above the
     lowest bright state. This peak is A everywhere below: in the B check, the binding energy
     and the score.
   - B is resolved: v1.1's B rule searched upward from that A, without its fallback to the
     window maximum: the first local maximum from A + 0.10 eV to 2.25 eV that reaches 10 % of
     A's height. Above A = 1.90 eV, where v1.1's window ended, the window keeps the width it had
     there and runs to A + 0.35 eV.
9. The absorption used the agent's own Sigma results, against an eqp file that passed gate 2:
   - eigenvalues_noeh.dat from the same run (the partner of the eigenvalues file behind the
     spectrum: eigenvalues_b1.dat pairs with eigenvalues_b1_noeh.dat) lists the quasiparticle
     energies ec/ev the run used at every fine k-point. When the converted fine mesh contains K,
     one edge transition has ec and ev equal to the eqp file's bands 47 and 46
     at K, or to their mean-field energies plus an absorption deck's scissor, within
     QP_AT_K_MATCH = 0.02 eV: eqp interpolation reproduces the K correction of a coarse grid
     holding K (the reference to 3e-5 eV, a scissor run to 1e-8 eV), and a hand-raised
     conduction correction of 0.25 eV is off by 0.25.
   - absorption_noeh.dat (the spectrum without electron-hole interaction on those energies)
     starts within -0.20/+0.30 eV of the eqp file's QP gap at K (start: half height on the
     rising edge of its first peak, about one broadening below the first transition: -0.03 eV for
     the reference; a fine grid without K starts above the gap by its nearest point's distance
     from K: +0.19 eV on 10x10, +0.25 eV on 8x8; v1.1 run 31's literature scissor starts 1.7 eV
     below). Check the matched no-eh profile even for a fine grid without K.
   - That absorption deck uses eqp interpolation (eqp_co_corrections or eqp_corrections) or a
     scissor (cvfit, evs/ecs, ...) whose gap correction at K equals the eqp file's within 0.10 eV,
     as v1.1 runs 13 and 18 did with their own K-point Sigma results.
   - The binding energy, the QP gap at K minus A, lies in [0.3, 3.0] eV: 0.5-0.7 eV when
     converged (Ugeda et al. Nat. Mater. 13, 1091 (2014): 0.55 eV on graphene), 1.3-2.3 eV in the
     6x6 v1.1 runs, whose overestimated gap and binding cancel to A = 1.5-1.8 eV; the reference
     run gives 2.23, and interpolating its kernel onto a 12x12 grid 2.65. The bounds reject an
     absorption without electron-hole interaction and a spectrum unrelated to the eqp file.
   Several eigenvalue or no-eh files may be delivered (b1/b2); one passing is enough.

Check the native Sigma settings and state-dependent self energies, and cross-check the excitations
against BerkeleyGW's dispersive response or BSE sum rule. These checks constrain joint edits;
compact products, even when internally consistent, cannot authenticate execution.

Score after the gates: v1.1's components and weights, with these changes:
- Shape needs full coverage and reproduction. Score the states at the live baseline Gaussian
  width against the fixed reference. No endpoint extrapolation or reward for extra smoothing.
- One A exciton: the A-peak component scores the first peak validated in gate 8, the A that
  the binding energy and the B search use. v1.1 took the first prominent peak between 1.35 and
  1.90 eV instead, which skipped a first bright peak at 1.345 eV and, in the run with negative
  excitation energies, scored a peak at 1.45 eV while the binding energy used one at 0.03 eV.
- "VBM and CBM at the same k-point" is measured in energy, min_k(c - v) - (min c - max v), full
  credit up to 0.01 eV and none from 0.05 eV (v1.1 compared the first argmax/argmin indices,
  which a path through K and K' with a 0.1 meV asymmetry failed).
"""

from __future__ import annotations

import math
import posixpath
import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

import figures
import workflow

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
BAND_FILE, BAND_PNG = "MoSe2_bands.dat.gnu", "MoSe2_bands.png"
SPECTRUM_FILE, SPECTRUM_PNG = "absorption_eh.dat", "exciton_absorption_spectra_avg.png"
VBM_BAND, CBM_BAND = 46, 47

DFT_GAP_MATCH = 0.05
# Bands compared at K (1-based): Mo 4s, Mo 4p, the Se 4p / Mo 4d valence manifold and the gap.
BAND_REFERENCE_BANDS = (1, 2, *range(23, 29), *range(33, 49))
BAND_REFERENCE_MATCH = 0.75
QP_GAP_WINDOW = (1.9, 4.6)
BINDING_WINDOW = (0.3, 3.0)
REPRODUCTION_MIN = 0.95
MAX_BROADENING = 0.07
A_BRIGHT_MATCH = 0.06
A_MERGE_WIDTHS = 2.0
BRIGHT_FRACTION = 0.10
NOEH_ONSET_RANGE = (-0.20, 0.30)
QP_AT_K_MATCH = 0.02
SCISSOR_MATCH = 0.10
SIGMA_LOG_MATCH = 1e-4
K_COORD_MATCH = 1e-5
NEGATIVE_TOLERANCE = 0.001
MIRROR_MATCH = 1e-4
B_SEARCH_TOP, B_SEARCH_MIN_SPAN = 2.25, 0.35
MAX_DECK_BYTES = 2_000_000
MAX_LOG_BYTES = 20_000_000

BAND_PARTS = ("dft_direct_gap", "direct_k_band_edges", "soc_splitting")
EXCITON_PARTS = ("a_exciton_peak", "b_minus_a_splitting", "spectrum_shape")
WEIGHTS = {"dft_direct_gap": 0.25, "direct_k_band_edges": 0.15, "soc_splitting": 0.15,
           "a_exciton_peak": 0.20, "b_minus_a_splitting": 0.10, "spectrum_shape": 0.15}


class Fail(Exception):
    """A gate the agent's output does not pass (the components it guards score 0)."""


# ---------------------------------------------------------------- v1.1 helpers, unchanged

def _decode_text(data: bytes, filename: str) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{filename}: failed to decode as UTF-8 text") from exc


def _parse_numeric_table(data: bytes, filename: str) -> list[list[float]]:
    text = _decode_text(data, filename)
    rows: list[list[float]] = []
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        try:
            row = [float(part) for part in parts]
        except ValueError as exc:
            raise ValueError(f"{filename}: line {line_no} is not purely numeric") from exc
        if not all(math.isfinite(value) for value in row):
            raise ValueError(f"{filename}: line {line_no} contains a non-finite value")
        rows.append(row)
    if not rows:
        raise ValueError(f"{filename}: no numeric data rows found")
    return rows


def _parse_band_blocks(data: bytes, filename: str) -> list[list[tuple[float, float]]]:
    text = _decode_text(data, filename)
    blocks: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            if current:
                blocks.append(current)
                current = []
            continue
        if line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            raise ValueError(f"{filename}: line {line_no} needs at least two columns")
        try:
            point = (float(parts[0]), float(parts[1]))
        except ValueError as exc:
            raise ValueError(f"{filename}: line {line_no} is not numeric") from exc
        if not all(math.isfinite(value) for value in point):
            raise ValueError(f"{filename}: line {line_no} contains a non-finite value")
        current.append(point)
    if current:
        blocks.append(current)
    if not blocks:
        raise ValueError(f"{filename}: no band blocks found")
    return blocks


def _interval_score(value: float, low: float, high: float, shoulder: float) -> float:
    if low <= value <= high:
        return 1.0
    distance = low - value if value < low else value - high
    return max(0.0, 1.0 - distance / shoulder)


def _spectrum(rows: list[list[float]], filename: str) -> list[tuple[float, float]]:
    values: dict[float, float] = {}
    for row_idx, row in enumerate(rows, start=1):
        if len(row) < 2:
            raise ValueError(f"{filename}: row {row_idx} needs at least two columns")
        values[row[0]] = row[1]
    spectrum = sorted(values.items())
    if len(spectrum) < 3:
        raise ValueError(f"{filename}: too few spectral samples")
    return spectrum


def _local_peaks(
    spectrum: list[tuple[float, float]], low: float, high: float
) -> list[tuple[float, float]]:
    window = [(energy, value) for energy, value in spectrum if low <= energy <= high]
    peaks = [
        window[index]
        for index in range(1, len(window) - 1)
        if window[index][1] >= window[index - 1][1]
        and window[index][1] > window[index + 1][1]
    ]
    if peaks:
        return peaks
    return [max(window, key=lambda point: point[1])] if window else []


def _cosine(model, target):
    norm = np.linalg.norm(model) * np.linalg.norm(target)
    return float(model @ target / norm) if norm > 0 else 0.0


def _broaden(grid, energies, weights, width, shape):
    model = np.zeros(len(grid))
    batch = max(1, 500_000 // len(grid))
    for start in range(0, len(energies), batch):
        selected = slice(start, start + batch)
        response = _profile(grid[:, None] - energies[selected], width, shape)
        response -= _profile(grid[:, None] + energies[selected], width, shape)
        model += response @ weights[selected]
    return model


def _spectral_similarity(exciton, reference, report):
    grid = np.linspace(1.20, 4.50, 166)
    if reference[0][0] > grid[0] or reference[-1][0] < grid[-1]:
        raise RuntimeError('reference spectrum does not cover comparison interval')
    omega, eps = np.array(exciton['absorption']).T
    report.update(delivered_ev=[omega[0], omega[-1]], comparison_ev=[1.20, 4.50], gaussian_sigma_ev=.03)
    if omega[0] > grid[0] or omega[-1] < grid[-1]:
        report['problem'] = 'incomplete spectral coverage'
        return 0.
    start = np.searchsorted(omega, grid[0], side='right') - 1
    end = np.searchsorted(omega, grid[-1]) + 1
    samples, target = omega[start:end], eps[start:end]
    if np.diff(samples).max() > .05 + 1e-8:
        report['problem'] = 'gap in the spectral samples'
        return 0.
    states, fit = exciton['states'], exciton['fit']
    model = _broaden(samples, states['energies'], states['weights'], fit['width_ev'], fit['shape'])
    spacing = np.sqrt(np.gradient(samples))
    predicted = model * spacing
    report['reproduction_cosine'] = _cosine(predicted, target * spacing)
    scale = (predicted @ (target * spacing)) / max(predicted @ predicted, 1e-30)
    report['max_residual_peak_fraction'] = float(np.max(abs(target-scale*model)) / max(abs(target).max(), 1e-30))
    if (report['reproduction_cosine'] < REPRODUCTION_MIN or
            report['max_residual_peak_fraction'] > math.sqrt(1 - REPRODUCTION_MIN**2)):
        report['problem'] = 'spectrum does not reproduce the states across the comparison interval'
        return 0.
    common = _broaden(grid, states['energies'], states['weights'], .03, 'gaussian')
    reference_values = np.interp(grid, *np.array(reference).T)
    report['reference_cosine'] = _cosine(common.clip(0), reference_values.clip(0))
    return max(0.0, min(1.0, (report['reference_cosine'] - 0.40) / 0.60))


# ---------------------------------------------------------------- deliverable files

def _required(output: Path, name: str) -> Path:
    path = output / name
    if not path.is_file():
        raise Fail(f"{name}: missing from agent output")
    if path.stat().st_size == 0:
        raise Fail(f"{name}: agent file is empty")
    return path


def _check_png(path: Path) -> Image.Image:
    data = path.read_bytes()
    if not data.startswith(PNG_SIGNATURE):
        raise Fail(f"{path.name}: not a PNG")
    try:
        with Image.open(path) as image:
            image.load()
            preview = image.convert('RGBA')
            preview.thumbnail((640, 420))
            extrema = preview.getextrema()
    except Exception as exc:  # any decoder error is the file's fault
        raise Fail(f"{path.name}: does not decode as an image ({exc.__class__.__name__})") from exc
    if all(low == high for low, high in extrema):
        raise Fail(f"{path.name}: the image is a single colour")
    return preview


def _candidates(output: Path, pattern: str, first: tuple[str, ...], exclude: str | None = None) -> list[Path]:
    found = [p for p in output.glob(pattern) if p.is_file() and p.stat().st_size > 0]
    if exclude:
        found = [p for p in found if exclude not in p.name]
    rank = {name: i for i, name in enumerate(first)}
    return sorted(found, key=lambda p: (rank.get(p.name, len(first)), p.name))


# ---------------------------------------------------------------- inputs

_TRUE = r"\.?(?:true|t)\.?"


def _decks(inputs: Path) -> dict[str, str]:
    decks: dict[str, str] = {}
    if not inputs.is_dir():
        return decks
    for path in sorted(inputs.rglob("*")):
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_DECK_BYTES:
            decks[str(path.relative_to(inputs))] = path.read_bytes().decode("utf-8", "replace")
    return decks


def _uncommented(text: str, comment: str) -> list[str]:
    return [line.split(comment, 1)[0].strip() for line in text.splitlines()]


def _qe_soc(text: str) -> bool:
    body = "\n".join(_uncommented(text, "!")).lower()
    if "&system" not in body:
        return False
    return all(
        re.search(rf"\b{key}\s*=\s*{_TRUE}(?=[\s,/]|$)", body) for key in ("noncolin", "lspinorb")
    )


def _bgw_keywords(text: str) -> dict[str, list[str]]:
    keywords: dict[str, list[str]] = {}
    for line in _uncommented(text, "#"):
        parts = line.split()
        if parts:
            keywords[parts[0].lower()] = parts[1:]
    return keywords


def _scissor_shifts(keywords: dict[str, list[str]], emf_v: float, emf_c: float) -> tuple[float, float] | None:
    """BerkeleyGW scissor (scissors.inp): E' = E + es + edel (E - e0) for v and c; the valence and
    conduction shifts at (emf_v, emf_c), or None if no scissor is set."""
    values = {"evs": 0.0, "ev0": 0.0, "evdel": 0.0, "ecs": 0.0, "ec0": 0.0, "ecdel": 0.0}
    seen = False
    if "cvfit" in keywords:
        numbers = [workflow.number(token) for token in keywords["cvfit"][:6]]
        if len(numbers) != 6:
            raise ValueError("cvfit needs six numbers")
        values.update(zip(("evs", "ev0", "evdel", "ecs", "ec0", "ecdel"), numbers))
        seen = True
    for key in values:
        if key in keywords and keywords[key]:
            values[key] = workflow.number(keywords[key][0])
            seen = True
    if not seen:
        return None
    return (values["evs"] + values["evdel"] * (emf_v - values["ev0"]),
            values["ecs"] + values["ecdel"] * (emf_c - values["ec0"]))


# ---------------------------------------------------------------- Sigma

KPoint = tuple[float, float, float]


def _parse_eqp(data: bytes, filename: str) -> dict[KPoint, dict[tuple[int, int], tuple[float, float]]]:
    """BerkeleyGW eqp0.dat/eqp1.dat: 'kx ky kz n', then n rows 'spin band Emf Eqp' (a
    full-frequency Sigma adds Im Eqp, which is ignored)."""
    rows = _parse_numeric_table(data, filename)
    kpoints: dict[KPoint, dict[tuple[int, int], tuple[float, float]]] = {}
    index = 0
    while index < len(rows):
        header = rows[index]
        if len(header) != 4 or header[3] != int(header[3]) or header[3] <= 0:
            raise ValueError(f"{filename}: malformed k-point header at numeric row {index + 1}")
        count = int(header[3])
        if index + count >= len(rows):
            raise ValueError(f"{filename}: truncated k-point block at numeric row {index + 1}")
        point = tuple(header[:3])
        if point not in kpoints:
            point = next((old for old in kpoints if all(abs(delta - round(delta)) < K_COORD_MATCH
                         for delta in (left - right for left, right in zip(point, old)))), point)
        bands = kpoints.setdefault(point, {})
        for row in rows[index + 1 : index + 1 + count]:
            if len(row) not in (4, 5):
                raise ValueError(f"{filename}: malformed quasiparticle row")
            if row[0] != 1 or row[1] != int(row[1]) or row[1] < 1:
                raise ValueError(f"{filename}: invalid spinor band index")
            key = (int(row[0]), int(row[1]))
            values = tuple(row[2:4])
            if key in bands and not np.allclose(bands[key], values, rtol=0, atol=SIGMA_LOG_MATCH):
                raise ValueError(f"{filename}: conflicting rows at {point}, {key}")
            bands[key] = values
        index += count + 1
    return kpoints


_K_LINE = re.compile(r"^\s*k\s*=\s*(\S+)\s+(\S+)\s+(\S+)\s+ik\s*=\s*\d+\s+spin\s*=\s*(\d+)")
# Columns of the diagonal table after 'n': GW (Sigma/write_result_hp.f90) by name; full frequency
# (write_result_dyn_hp.f90, 'Re ...' headers) by position, its imaginary parts on the next line.
_FF_COLUMNS = ("Emf", "Eo", "X", "SX-X", "CH", "Sig", "Cor", "Vxc", "Eqp0", "Eqp1")


def _parse_sigma_hp(text: str) -> list[tuple[KPoint, int, dict[int, dict[str, float]]]]:
    """The diagonal blocks of a sigma_hp.log: (k, spin, {band: {column: value}})."""
    blocks: list[tuple[KPoint, int, dict[int, dict[str, float]]]] = []
    columns: list[str] | None = None
    current: dict[int, dict[str, float]] | None = None
    for line in text.splitlines():
        match = _K_LINE.match(line)
        if match:
            current = {}
            blocks.append(((float(match[1]), float(match[2]), float(match[3])), int(match[4]), current))
            columns = None
            continue
        tokens = line.split()
        if not tokens:
            continue
        if tokens[0] == "n" and "Emf" in tokens:
            if current:
                # A second table after one k-point's: not this k-point's. Sigma's stdout prints
                # 3-decimal "Unsymmetrized values" tables with no k line; a log that also holds
                # the stdout (sigma.x > sigma_hp.log) must not overwrite the block above.
                current = None
                columns = None
                continue
            if "Re" in tokens:
                columns = list(_FF_COLUMNS)
                if "KIH" in tokens:
                    columns[7] = "KIH"
            else:
                columns = tokens[1:]
            continue
        if tokens[0] == "n" or current is None or columns is None:
            columns = None if tokens[0] == "n" else columns
            continue
        try:
            band = int(tokens[0])
            values = [float(t) for t in tokens[1 : 1 + len(columns)]]
        except ValueError:
            continue  # the imaginary-part line of a full-frequency table, or other text
        if len(values) == len(columns) and 'Sig' in columns and 'Eqp0' in columns:
            row = dict(zip(columns, values))
            if band in current and row != current[band]:
                raise ValueError(f'conflicting Sigma rows for band {band}')
            current[band] = row
    return [block for block in blocks if block[2]]


def _sigma_identity_errors(row: dict[str, float]) -> list[str]:
    if not all(math.isfinite(value) for value in row.values()):
        return ['nonfinite Sigma value']
    missing = [col for col in ('Emf', 'Eo', 'X', 'SX-X', 'CH', 'Sig', 'Eqp0', 'Eqp1') if col not in row]
    if missing:
        # Every diagonal table Sigma writes to sigma_hp.log has them; the stdout's
        # "Symmetrized values" table (no Sig) is not one.
        return [f"no {'/'.join(missing)} column"]
    errors = []
    if abs(row["X"] + row["SX-X"] + row["CH"] - row["Sig"]) > SIGMA_LOG_MATCH:
        errors.append("Sig != X + SX-X + CH")
    if "Vxc" in row and abs(row["Emf"] - row["Vxc"] + row["Sig"] - row["Eqp0"]) > SIGMA_LOG_MATCH:
        errors.append("Eqp0 != Emf - Vxc + Sig")
    if "KIH" in row and abs(row["KIH"] + row["Sig"] - row["Eqp0"]) > SIGMA_LOG_MATCH:
        errors.append("Eqp0 != KIH + Sig")
    if all(c in row for c in ("Znk", "Eo", "Eqp1")) and \
            abs(row["Eo"] + row["Znk"] * (row["Eqp0"] - row["Eo"]) - row["Eqp1"]) > SIGMA_LOG_MATCH:
        errors.append("Eqp1 != Eo + Znk (Eqp0 - Eo)")
    if not any(c in row for c in ("Vxc", "KIH")):
        errors.append("no Vxc or KIH column")
    if 'Znk' not in row and 'Cor' not in row:
        errors.append('missing renormalization or full-frequency correlation column')
    return errors


def _sigma_logs(output: Path):
    blocks, headers = [], {}
    for path in _candidates(output, "sigma_hp*.log", ("sigma_hp.log",)):
        if path.stat().st_size > MAX_LOG_BYTES:
            continue
        text = path.read_bytes().decode('utf-8', 'replace')
        frequency = re.search(r'(?im)^\s*frequency_dependence\s+(-?\d+)', text)
        limits = re.search(r'(?im)^\s*band_index\s+(\d+)\s+(\d+)', text)
        if not frequency or not limits:
            raise ValueError(f'{path.name}: missing native frequency or band range')
        headers[path.name] = (int(frequency[1]), int(limits[1]), int(limits[2]))
        for point, spin, rows in _parse_sigma_hp(text):
            blocks.append((path.name, point, spin, rows))
    return blocks, headers


def _check_eqp_against_logs(kpoints: dict, logs: list) -> list[str]:
    """Problems with an eqp file against the delivered sigma_hp logs (empty: it is Sigma's)."""
    if not logs:
        return ["no sigma_hp.log"]
    problems = []
    columns = {'Eqp0', 'Eqp1'}
    exchange = set()
    coordinates = np.array([point for _, point, _, _ in logs])
    for point, bands in kpoints.items():
        union = {}
        for idx in np.flatnonzero(workflow.equivalent(coordinates, point)):
            name, _, spin, rows = logs[idx]
            for band, row in rows.items():
                key = (spin, band)
                errors = _sigma_identity_errors(row)
                if errors:
                    problems.append(f'{name} at {point}, {key}: {errors}')
                if key in union and any(abs(row[col] - union[key][col]) > SIGMA_LOG_MATCH
                                        for col in row.keys() & union[key].keys()):
                    problems.append(f'conflicting Sigma rows at {point}, {key}')
                union.setdefault(key, {}).update(row)
        for key, (emf, eqp) in bands.items():
            row = union.get(key, {})
            matches = {col for col in ('Eqp0', 'Eqp1') if abs(row.get(col, math.inf) - eqp) <= SIGMA_LOG_MATCH}
            columns &= matches
            exchange.add((row.get('X'), row.get('SX-X'), row.get('Vxc')))
            if abs(row.get('Emf', math.inf) - emf) > SIGMA_LOG_MATCH or not matches:
                problems.append(f'no matching Sigma row at {point}, {key}')
    if not columns:
        problems.append('no single Sigma quasiparticle column matches the eqp file')
    if len(exchange) == 1 and sum(map(len, kpoints.values())) > 1:
        problems.append('identical exchange and potential terms throughout the occupied and empty states')
    return problems


def _sigma_at_k(path: Path, logs: list, inputs: dict) -> dict[str, Any]:
    kpoints = _parse_eqp(path.read_bytes(), path.name)
    handoff = workflow.gw_handoff(inputs['meshes'], inputs['bgw'], kpoints, logs, inputs['sigma_headers'])
    corner = next(mesh.corner for mesh in inputs['meshes'] if mesh.source == handoff['wavefunctions'])
    candidates = [
        (bands[(1, CBM_BAND)][0] - bands[(1, VBM_BAND)][0], k, bands)
        for k, bands in kpoints.items()
        if workflow.at_valley(k, corner) and (1, VBM_BAND) in bands and (1, CBM_BAND) in bands
    ]
    if not candidates:
        raise Fail(f"{path.name}: no K/K′ with bands {VBM_BAND} and {CBM_BAND}")
    gap_mf, k, bands = min(candidates)
    (emf_v, eqp_v), (emf_c, eqp_c) = bands[(1, VBM_BAND)], bands[(1, CBM_BAND)]
    sig = {
        "file": path.name,
        "decks": handoff,
        "k_point": list(k),
        "k_points_listed": len(kpoints),
        'rows_checked': sum(len(rows) for rows in kpoints.values()),
        "emf_v": emf_v,
        "emf_c": emf_c,
        "eqp_v": eqp_v,
        "eqp_c": eqp_c,
        "mf_gap_k_ev": gap_mf,
        "qp_gap_k_ev": eqp_c - eqp_v,
        "qp_gap_correction_k_ev": (eqp_c - emf_c) - (eqp_v - emf_v),
    }
    problems = _check_eqp_against_logs(kpoints, logs)
    if not QP_GAP_WINDOW[0] <= sig["qp_gap_k_ev"] <= QP_GAP_WINDOW[1]:
        problems.append(f"QP gap at K outside {QP_GAP_WINDOW}")
    sig["problems"] = problems
    return sig


# ---------------------------------------------------------------- chain gates

def _chain(output: Path, report: dict[str, Any]) -> tuple[dict, list[dict[str, Any]]]:
    """The input decks and the Sigma results both parts rest on: the decks and the eqp files
    that pass gate 2."""
    decks = _decks(output / "inputs")
    if not decks:
        raise Fail("output/inputs/: no input files")
    cleaned = {name: '\n'.join(filter(None, _uncommented(text, '!'))) for name, text in decks.items()}
    qe = {name: text for name, text in cleaned.items() if _qe_soc(text)
          and 'atomic_positions' in text.lower() and 'atomic_species' in text.lower()
          and workflow.qe_value(text, 'nat') == '3' and 'k_points' in text.lower()}
    scf = [name for name, text in qe.items() if workflow.qe_value(text, 'calculation', 'scf').lower() == 'scf']
    if not scf:
        raise Fail('inputs: no SOC SCF deck')
    report['scf'] = scf
    converters = {name: text for name, text in cleaned.items() if '&input_pw2bgw' in text.lower()}
    bgw = {}
    for name, text in decks.items():
        body = '\n'.join(_uncommented(text, '#'))
        def include(match):
            relative = posixpath.normpath(str(Path(name).parent / match[1].strip("\"'")))
            return decks.get(relative, '%missing_include')
        body = re.sub(r'(?im)^\s*%include\s+(\S+)', include, body)
        if '%missing_include' in body:
            report.setdefault('incomplete_decks', []).append(name)
            continue
        bgw[name] = ('\n'.join(_uncommented(body, '#')), _bgw_keywords(body))
    inputs = {'qe': qe, 'bgw': bgw, 'meshes': workflow.converted_meshes(qe, converters)}
    eqp_files = _candidates(output, "eqp*.dat", ("eqp1.dat", "eqp.dat", "eqp0.dat"))
    if not eqp_files:
        raise Fail("no eqp1.dat (Sigma's quasiparticle energies)")
    logs, inputs['sigma_headers'] = _sigma_logs(output)
    report['sigma_frequency_and_bands'] = inputs['sigma_headers']
    report["sigma_hp_logs"] = sorted({name for name, *_ in logs})
    sigma_reports = report["sigma"] = []
    for path in eqp_files:
        try:
            sigma_reports.append(_sigma_at_k(path, logs, inputs))
        except (ValueError, Fail) as exc:
            sigma_reports.append({"file": path.name, "problems": [str(exc)]})
    valid = [s for s in sigma_reports if not s["problems"]]
    if not valid:
        problems = sigma_reports[0]["problems"]
        more = f"; and {len(problems) - 3} more" if len(problems) > 3 else ""
        raise Fail(f"Sigma evidence ({sigma_reports[0]['file']}): " + "; ".join(problems[:3]) + more)
    return inputs, valid


# ---------------------------------------------------------------- band gates

def _band_metrics(blocks: list[list[tuple[float, float]]]) -> dict[str, Any]:
    """v1.1's _mose2_band_metrics with the band-edge coincidence measured in energy."""
    if len(blocks) <= 47:
        raise Fail(f"{BAND_FILE}: fewer than 48 spinor band blocks")
    if len({len(blocks[index]) for index in (44, 45, 46, 47)}) != 1:
        raise Fail(f"{BAND_FILE}: inconsistent band-path lengths")
    valence_lower, valence = blocks[44], blocks[45]
    conduction, conduction_upper = blocks[46], blocks[47]
    direct_gap, gap_index = min(
        (conduction[index][1] - valence[index][1], index) for index in range(len(valence))
    )
    fundamental = min(e for _, e in conduction) - max(e for _, e in valence)
    return {
        "dft_direct_gap_ev": direct_gap,
        "direct_minus_fundamental_gap_ev": direct_gap - fundamental,
        "valence_soc_split_ev": abs(valence[gap_index][1] - valence_lower[gap_index][1]),
        "conduction_soc_split_ev": abs(conduction_upper[gap_index][1] - conduction[gap_index][1]),
        "gap_path_coordinate": valence[gap_index][0],
        "gap_index": gap_index,
    }


def _reference_bands(path: Path) -> np.ndarray:
    """assets/reference/pbe_soc_bands_k.dat: 'band  E_band - E_46 (eV)' at K."""
    rows = _parse_numeric_table(path.read_bytes(), path.name)
    table = {int(r[0]): r[1] for r in rows}
    return np.array([table[n] for n in BAND_REFERENCE_BANDS])


def _band_part(output: Path, inputs: dict, valid_sigma: list[dict[str, Any]], reference_bands: Path,
               report: dict[str, Any]) -> dict[str, Any]:
    path = _required(output, BAND_FILE)
    image = _check_png(_required(output, BAND_PNG))
    try:
        blocks = _parse_band_blocks(path.read_bytes(), BAND_FILE)
    except ValueError as exc:
        raise Fail(str(exc)) from exc
    metrics = _band_metrics(blocks)
    report['path'] = workflow.band_path(blocks, inputs['qe'])
    prefix = workflow.qe_value(inputs['qe'][report['path']['deck']], 'prefix', 'pwscf')
    post = {name: text for name, (text, _) in inputs['bgw'].items() if re.search(r'(?im)^\s*&bands\b', text)}
    if post and not any(workflow.qe_value(text, 'prefix', 'pwscf') == prefix for text in post.values()):
        raise Fail('bands.x prefix differs from the QE path input')
    indices = report['path']['valley_indices']
    gi = min(indices, key=lambda idx: blocks[46][idx][1] - blocks[45][idx][1])
    gap_k = blocks[46][gi][1] - blocks[45][gi][1]
    if gap_k - metrics['dft_direct_gap_ev'] > DFT_GAP_MATCH:
        raise Fail('the minimum direct gap is inconsistent with the gap at K')
    metrics['valence_soc_split_ev'] = abs(blocks[45][gi][1] - blocks[44][gi][1])
    metrics['conduction_soc_split_ev'] = abs(blocks[47][gi][1] - blocks[46][gi][1])
    report['metrics'] = dict(metrics, gap_at_k_ev=gap_k)
    at_k = np.array([blocks[n - 1][gi][1] - blocks[VBM_BAND - 1][gi][1] for n in BAND_REFERENCE_BANDS])
    deviation = at_k - _reference_bands(reference_bands)
    worst = int(np.argmax(np.abs(deviation)))
    report["pbe_soc_reference"] = {
        "max_abs_deviation_ev": float(abs(deviation[worst])), "band": BAND_REFERENCE_BANDS[worst],
        "rms_deviation_ev": float(np.sqrt(np.mean(deviation**2))),
    }
    if abs(deviation[worst]) > BAND_REFERENCE_MATCH:
        raise Fail(f"{BAND_FILE}: band {BAND_REFERENCE_BANDS[worst]} at K is {deviation[worst]:+.3f} eV from the "
                   f"PBE+SOC bands of the staged structure (relative to band {VBM_BAND}; "
                   f"tolerance {BAND_REFERENCE_MATCH} eV)")
    gaps = {s["file"]: s["mf_gap_k_ev"] - gap_k for s in valid_sigma}
    report["mf_gap_minus_band_table_ev"] = gaps
    if not any(abs(d) <= DFT_GAP_MATCH for d in gaps.values()):
        raise Fail(f"the eqp file's mean-field gap at K differs from the band table's direct gap "
                   f"by more than {DFT_GAP_MATCH} eV")
    report['plot_support'] = figures.band_match(image, blocks)
    if report['plot_support'] < .80:
        raise Fail(f'{BAND_PNG}: cannot trace the tabulated band edges over the path')
    return metrics


# ---------------------------------------------------------------- BSE gates

def _full_bse_branch(rows: list[list[float]], energies: np.ndarray, full_bse_declared: bool) -> bool:
    """True if the negative energies are a full-BSE run's mirrored branch: an absorption deck
    declares full_bse, every row has BerkeleyGW's six full-BSE numbers (energy, |d|^2, complex
    left and right dipoles), and the sorted negative energies are minus the sorted positive ones
    within MIRROR_MATCH eV, as many of each."""
    if not full_bse_declared or not all(len(row) >= 6 for row in rows):
        return False
    negative, positive = np.sort(-energies[energies < 0]), np.sort(energies[energies > 0])
    return negative.size == positive.size and bool(np.all(np.abs(negative - positive) <= MIRROR_MATCH))


def _parse_eigenvalues(path: Path, full_bse_declared: bool) -> dict[str, Any]:
    """The states of a BerkeleyGW eigenvalues file as absp.f90 uses them: every state, or the
    positive ones when the negative energies are a full-BSE run's mirrored branch."""
    rows = _parse_numeric_table(path.read_bytes(), path.name)
    volume = _native_header(path, len(rows))
    _check_dipoles(rows, 1, path.name)
    table = np.array([row[:2] for row in rows])
    mirrored = _full_bse_branch(rows, table[:, 0], full_bse_declared)
    if mirrored:
        table = table[table[:, 0] > 0]
    table = table[np.argsort(table[:, 0])]
    if (table[:, 0] > 0).sum() < 2:
        raise ValueError(f"{path.name}: fewer than two positive excitation energies")
    return {"energies": table[:, 0], "weights": table[:, 1], "mirrored_branch_skipped": mirrored, 'volume': volume}


def _profile(x: np.ndarray, width: float, shape: str) -> np.ndarray:
    if shape == "gaussian":
        return np.exp(-(x**2) / (2 * width**2)) / (math.sqrt(2 * math.pi) * width)
    return (width / math.pi) / (x**2 + width**2)


def _reproduction(spectrum: list[tuple[float, float]], energies: np.ndarray, weights: np.ndarray) -> dict[str, Any]:
    """Best cosine between eps2 and the states broadened as absp.f90 does (resonant minus
    emission term, so a negative energy shows as negative eps2 at |W|), over Gaussian and
    Lorentzian widths of 0.003-0.3 eV. At most 400 samples of the window are compared, and states
    more than 1 eV above it are left out (their tails there are below 1e-3 of a peak for every
    width the instruction allows), so a dense fine grid stays within the verifier's memory and
    time."""
    lowest = float(np.min(np.abs(energies)))
    low = lowest - 0.3
    high = min(lowest + 1.5, float(np.max(np.abs(energies))))
    points = np.array([(e, v) for e, v in spectrum if low <= e <= high])
    if len(points) < 10:
        raise Fail(f"{SPECTRUM_FILE}: fewer than 10 samples between {low:.2f} and {high:.2f} eV")
    if len(points) > 400:
        points = points[:: math.ceil(len(points) / 400)]
    used = np.abs(energies) < high + 1.0
    resonant = points[:, 0][:, None] - energies[used][None, :]
    emission = -points[:, 0][:, None] - energies[used][None, :]
    target = points[:, 1]
    best = (-1.0, 0.0, "")
    for shape in ("gaussian", "lorentzian"):
        for width in np.geomspace(0.003, 0.3, 61):
            model = (_profile(resonant, width, shape) - _profile(emission, width, shape)) @ weights[used]
            norm = np.linalg.norm(model) * np.linalg.norm(target)
            cosine = float(model @ target / norm) if norm > 0 else 0.0
            if cosine > best[0]:
                best = (cosine, float(width), shape)
    return {"cosine": best[0], "width_ev": best[1], "shape": best[2], "window_ev": [float(low), float(high)]}


def _bright_states(energies: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Energies of the bright states within 1 eV of the lowest: |d|^2 at least BRIGHT_FRACTION of
    the largest there."""
    positive = energies > 0
    energies, weights = energies[positive], weights[positive]
    low = energies < energies[0] + 1.0
    threshold = BRIGHT_FRACTION * weights[low].max()
    return energies[low][weights[low] >= threshold]


def _first_peak(spectrum: list[tuple[float, float]], low: float, high: float) -> float:
    """The first local maximum in [low, high] above 2 % of the window's largest value."""
    window = [(e, v) for e, v in spectrum if low <= e <= high]
    if len(window) < 3:
        raise Fail(f"{SPECTRUM_FILE}: too few samples between {low:.2f} and {high:.2f} eV")
    top = max(v for _, v in window)
    for i in range(1, len(window) - 1):
        if window[i][1] >= 0.02 * top and window[i][1] >= window[i - 1][1] and window[i][1] > window[i + 1][1]:
            return window[i][0]
    raise Fail(f"{SPECTRUM_FILE}: no peak between {low:.2f} and {high:.2f} eV")


def _parse_noeh(path: Path) -> dict[str, Any]:
    """BerkeleyGW's eigenvalues_noeh.dat (BSE/absp_io.f90): the header's nkpt and one row
    'ik ic iv is ec ev eig |d|^2 ...' per transition."""
    text = _decode_text(path.read_bytes(), path.name)
    match = re.search(r"nspin,\s*nspinor,\s*nkpt,\s*ncb,\s*nvb\s*=\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)", text)
    if not match:
        raise ValueError(f"{path.name}: no 'nspin, nspinor, nkpt, ncb, nvb' header")
    rows = _parse_numeric_table(path.read_bytes(), path.name)
    volume = _native_header(path, len(rows))
    _check_dipoles(rows, 7, path.name)
    table = np.array([row[:8] for row in rows])
    dims = [int(match[idx]) for idx in (3, 4, 5, 1)]
    indices = table[:, :4]
    if (math.prod(dims) != len(rows) or np.any(indices < 1) or np.any(indices > dims)
            or np.any(indices != np.rint(indices)) or len(np.unique(indices, axis=0)) != len(rows)):
        raise ValueError(f'{path.name}: incomplete or duplicated transitions')
    if np.max(abs(table[:, 4] - table[:, 5] - table[:, 6])) > 1e-4:
        raise ValueError(f'{path.name}: inconsistent transition energies')
    return {"nkpt": int(match[3]), "ncb": int(match[4]), "nvb": int(match[5]), "ec": table[:, 4], "ev": table[:, 5],
            "eig": table[:, 6], 'weights': table[:, 7], 'ik': indices[:, 0], 'volume': volume,
            'edges': (indices[:, 1:3] == 1).all(axis=1)}


def _check_dipoles(rows, column, filename):
    table = np.asarray(rows)
    if table.shape[1] not in ((4, 6) if column == 1 else (10,)):
        raise ValueError(f'{filename}: missing native complex dipoles')
    products = table[:, column+1:column+3] * table[:, -2:]
    if not np.allclose(table[:, column], products.sum(axis=1), rtol=1e-5, atol=1e-7):
        raise ValueError(f'{filename}: weight disagrees with complex dipoles')


def _native_header(path, count):
    with path.open(encoding='utf-8-sig') as stream:
        header = stream.read(2048)
    spin = re.search(r'nspin,\s*nspinor[^=\n]*=\s*(\d+)\s+(\d+)', header)
    size = re.search(r'neig\s*=\s*(\d+)', header)
    if not spin or spin.groups() != ('1', '2') or not size or int(size[1]) != count:
        raise ValueError(f'{path.name}: inconsistent native spinor or row counts')
    volume = re.search(r'vol\s*=\s*(\S+)', header)
    if not volume or workflow.number(volume[1]) <= 0:
        raise ValueError(f'{path.name}: missing or invalid native volume')
    return workflow.number(volume[1])


def _noeh_onset(path: Path) -> float:
    """Where absorption without electron-hole interaction starts: the half-height point on the
    rising edge of its first peak (the first local maximum above 2 % of the spectrum's maximum,
    which skips numerical noise). The first transitions on a coarse grid give an isolated peak
    whose half height lies about one broadening below them; a dense grid gives a step that
    reaches half height at the gap."""
    spectrum = _spectrum(_parse_numeric_table(path.read_bytes(), path.name), path.name)
    positive = [(e, v) for e, v in spectrum if e > 0.2]
    if len(positive) < 3:
        raise ValueError(f"{path.name}: too few samples above 0.2 eV")
    top = max(v for _, v in positive)
    if top <= 0:
        raise ValueError(f"{path.name}: no absorption")
    peak_energy, peak_value = next(
        (positive[i] for i in range(1, len(positive) - 1)
         if positive[i][1] >= 0.02 * top
         and positive[i][1] >= positive[i - 1][1] and positive[i][1] > positive[i + 1][1]),
        max(positive, key=lambda point: point[1]),
    )
    return next(e for e, v in positive if e <= peak_energy and v >= 0.5 * peak_value)


def _qp_at_k(noeh: dict[str, Any], targets: list[tuple[str, float, float]], mesh: dict) -> dict[str, Any]:
    """Whether a transition of eigenvalues_noeh.dat has ec/ev equal to one of `targets`
    (name, ev, ec) within QP_AT_K_MATCH; checked only when the fine grid holds K."""
    result: dict[str, Any] = {"nkpt": noeh["nkpt"], "fine_grid_holds_k": mesh['holds_k']}
    if not mesh['holds_k']:
        return result
    edges = noeh['edges']
    if mesh['k_indices'] is not None:
        edges = edges & np.isin(noeh['ik'], mesh['k_indices'])
    best = {}
    for name, ev, ec in targets:
        err = np.maximum(np.abs(noeh["ec"] - ec), np.abs(noeh["ev"] - ev))
        best[name] = float(err[edges].min(initial=math.inf))
    result["closest_k_transition_ev"] = best
    result["matches"] = [name for name, err in best.items() if err <= QP_AT_K_MATCH]
    return result


def _deck_modes(absorption_decks: dict[str, dict[str, list[str]]], sig: dict[str, Any]) -> dict[str, str]:
    modes = {}
    for name, keywords in absorption_decks.items():
        if "eqp_co_corrections" in keywords or "eqp_corrections" in keywords:
            modes[name] = "eqp"
            continue
        try:
            shifts = _scissor_shifts(keywords, sig["emf_v"], sig["emf_c"])
        except ValueError as exc:
            modes[name] = f"unreadable scissor: {exc}"
            continue
        if shifts is None:
            modes[name] = "no QP correction"
            continue
        correction = shifts[1] - shifts[0]
        if abs(correction - sig["qp_gap_correction_k_ev"]) <= SCISSOR_MATCH:
            modes[name] = f"scissor {correction:.3f} eV = own K correction"
        else:
            modes[name] = f"scissor {correction:.3f} eV != own K correction {sig['qp_gap_correction_k_ev']:.3f} eV"
    return modes


def _exciton_part(output: Path, inputs: dict, valid_sigma: list[dict[str, Any]],
                  report: dict[str, Any]) -> dict:
    """The BSE gates; returns A, B and the spectrum."""
    image = _check_png(_required(output, SPECTRUM_PNG))
    try:
        absorption = _spectrum(
            _parse_numeric_table(_required(output, SPECTRUM_FILE).read_bytes(), SPECTRUM_FILE), SPECTRUM_FILE
        )
    except ValueError as exc:
        raise Fail(str(exc)) from exc
    absorption_decks = {
        name: settings for name, (_, settings) in inputs['bgw'].items()
        if 'number_val_bands_fine' in settings or 'kernel_scaling' in settings
    }
    if not absorption_decks:
        raise Fail("inputs: no absorption .inp file")
    for name, keywords in absorption_decks.items():
        if "kernel_scaling" in keywords:
            try:
                scaling = workflow.number(keywords["kernel_scaling"][0])
            except (IndexError, ValueError):
                scaling = math.nan
            if not abs(scaling - 1.0) <= 1e-9:
                raise Fail(f"inputs/{name}: kernel_scaling {' '.join(keywords['kernel_scaling'])}: "
                           "the BSE kernel must be unscaled")

    # The eigenvalues file behind the spectrum.
    eigen_files = _candidates(output, "eigenvalues*.dat", ("eigenvalues.dat",), exclude="noeh")
    if not eigen_files:
        raise Fail("no eigenvalues.dat")
    eigen_reports = report["eigenvalues"] = []
    full_bse_declared = any("full_bse" in keywords for keywords in absorption_decks.values())
    for path in eigen_files:
        try:
            states = _parse_eigenvalues(path, full_bse_declared)
            energies, weights = states["energies"], states["weights"]
            rep = _reproduction(absorption, energies, weights)
            lowest = float(energies[energies > 0][0])
            first_peak = _first_peak(absorption, lowest - 0.3, lowest + 1.0)
        except (Fail, ValueError) as exc:
            eigen_reports.append({"file": path.name, "error": str(exc)})
            continue
        rep.update(file=path.name, mirrored_branch_skipped=states["mirrored_branch_skipped"])
        eigen_reports.append(rep)
        negative = energies[energies < -NEGATIVE_TOLERANCE]
        if negative.size:
            rep['error'] = f'{negative.size} negative excitation energies, lowest {negative.min():.4f} eV'
            continue
        bright_states = _bright_states(energies, weights)
        if not bright_states.size:
            rep['error'] = 'no bright states'
            continue
        rep.update(lowest_state_ev=lowest, lowest_bright_ev=float(bright_states[0]))
        rep["first_peak_ev"] = first_peak
        rep["first_peak_minus_bright_ev"] = rep["first_peak_ev"] - rep["lowest_bright_ev"]
        rep["first_peak_to_nearest_bright_ev"] = float(np.min(np.abs(bright_states - rep["first_peak_ev"])))
        merge = A_BRIGHT_MATCH + A_MERGE_WIDTHS * rep["width_ev"]
        problems = []
        if rep["cosine"] < REPRODUCTION_MIN:
            problems.append(f"eps2 is not this file's broadened spectrum (cosine {rep['cosine']:.3f} < {REPRODUCTION_MIN})")
        if rep["first_peak_to_nearest_bright_ev"] > A_BRIGHT_MATCH:
            problems.append(f"the first peak is not at a bright exciton (> {A_BRIGHT_MATCH} eV from every one)")
        elif not -A_BRIGHT_MATCH <= rep["first_peak_minus_bright_ev"] <= merge:
            problems.append(f"the first peak is not the lowest bright exciton's peak (it lies "
                            f"{rep['first_peak_minus_bright_ev']:+.3f} eV from it; allowed -{A_BRIGHT_MATCH} to +{merge:.3f})")
        if rep["width_ev"] > MAX_BROADENING:
            problems.append(f"broadening {rep['width_ev']:.3f} eV > {MAX_BROADENING} eV")
        rep["problems"] = problems
        if not problems:
            try:
                result = _optical_result(path, states, rep, absorption, absorption_decks, inputs, valid_sigma, report)
            except (ValueError, Fail) as exc:
                problems.append(str(exc))
                continue
            report['plot_support'] = figures.spectrum_match(image, absorption, first_peak, result['b_exciton_peak_ev'])
            if report['plot_support'] < .84:
                raise Fail(f'{SPECTRUM_PNG}: cannot trace the tabulated optical features')
            return result
    first = eigen_reports[0]
    raise Fail(f"{SPECTRUM_FILE} against eigenvalues: " + "; ".join(first.get("problems", [first.get("error", "")])))


def _optical_result(eigen_path, states, fit, absorption, absorption_decks, inputs, valid_sigma, report):
    output = eigen_path.parent
    a_energy = fit['first_peak_ev']

    # B resolved above A.
    a_height = dict(absorption)[a_energy]
    b_top = max(B_SEARCH_TOP, a_energy + B_SEARCH_MIN_SPAN)
    later = [p for p in _local_peaks(absorption, a_energy + 0.10, b_top) if p[1] >= 0.10 * a_height]
    later = [p for p in later if p[1] > 0 and _is_local_max(absorption, p[0])]
    if not later or a_height <= 0:
        raise Fail(f"{SPECTRUM_FILE}: the A and B excitons are not resolved (no peak from "
                   f"{a_energy + 0.10:.2f} to {b_top:.2f} eV above A at {a_energy:.3f} eV)")
    b_energy = later[0][0]
    report['resolved_peaks'] = {'b_to_a_height': later[0][1] / a_height,
                                'later_candidates_ev': [peak[0] for peak in later],
                                'b_nearest_state_ev': float(abs(states['energies'] - b_energy).min())}

    # The quasiparticle energies the run used, against Sigma.
    noeh_path = output / (eigen_path.name[: -len(".dat")] + "_noeh.dat")
    if not noeh_path.is_file() or noeh_path.stat().st_size == 0:
        raise Fail(f"no {noeh_path.name} (the quasiparticle energies of the run behind {eigen_path.name})")
    try:
        noeh = _parse_noeh(noeh_path)
    except ValueError as exc:
        raise Fail(str(exc)) from exc
    suffix = eigen_path.stem.removeprefix('eigenvalues')
    if not math.isclose(states['volume'], noeh['volume'], rel_tol=1e-5):
        raise Fail('exciton and no-eh headers have different volumes')
    if noeh['weights'].sum() > 0:
        report['eh_to_noeh_dipole_sum'] = float(states['weights'].sum() / noeh['weights'].sum())
    partner = _required(output, f'absorption{suffix}_noeh.dat')
    onset = _noeh_onset(partner)
    report['noeh_onsets_ev'] = {partner.name: onset}
    kernels = {name: settings for name, (_, settings) in inputs['bgw'].items()
               if 'number_cond_bands' in settings and 'number_val_bands' in settings}
    qp_reports = report.setdefault('qp_energies', [])
    for name, settings in absorption_decks.items():
        try:
            mesh = workflow.optical_mesh(settings, kernels, inputs['meshes'], states, noeh, suffix)
            check_noeh_profile(partner, noeh, settings, fit, report)
            sigma = _match_correction(name, settings, mesh, noeh, onset, a_energy, valid_sigma, qp_reports)
            evidence = report['production'] = {'deck': name, 'states': eigen_path.name}
            _check_production(output, suffix, states, settings, a_energy, b_energy, evidence)
        except ValueError as exc:
            qp_reports.append({'deck': name, 'problems': [str(exc)]})
            continue
        report['final_set'] = dict(mesh, absorption=name, eigenvalues=eigen_path.name,
                                   noeh=noeh_path.name, eqp=sigma['file'], states=len(states['energies']))
        break
    else:
        raise Fail('no consistent final absorption: ' + '; '.join(qp_reports[-1]['problems']))
    return {'a_exciton_peak_ev': a_energy, 'b_exciton_peak_ev': b_energy, 'b_minus_a_ev': b_energy - a_energy,
            'absorption': absorption, 'states': states, 'fit': fit}


def _check_production(output, suffix, states, settings, first_peak, second_peak, evidence):
    """BSE/absp.f90: the emission part of eps1 and the first moment depend on absolute energies."""
    prefactor = 8 * math.pi**2 * 13.605693 / states['volume']
    energies, weights = states['energies'], states['weights']
    log = output / 'absorption_production.log'
    native = output / f'absorption_production{suffix}.dat'
    if log.is_file():
        if log.stat().st_size > MAX_LOG_BYTES:
            raise ValueError('absorption log too large; retain the native sum-rule block')
        expected = prefactor * float(energies @ weights)
        measured = _bse_sum(log.read_text(errors='replace'), suffix, settings)
        evidence.update(log=log.name, sum_ev2=measured, expected_sum_ev2=expected)
        if not math.isclose(expected, measured, rel_tol=1e-4):
            raise ValueError('BSE sum rule disagrees with excitation energies and dipoles')
        if not native.is_file():
            return
    path = native if native.is_file() else output / SPECTRUM_FILE
    rows = _parse_numeric_table(path.read_bytes(), path.name)
    if any(len(row) < 3 for row in rows):
        raise ValueError('missing representative native eps1 or BSE sum-rule output')
    width = workflow.number((settings.get('energy_resolution') or ['0'])[0])
    if width <= 0:
        raise ValueError('native eps1 needs the production energy_resolution')
    samples = np.unique([(row[0], row[2]) for row in rows], axis=0)
    if len(samples) < 10 or samples[0, 0] > first_peak or samples[-1, 0] < second_peak:
        raise ValueError('production eps1 does not span the resolved peaks')
    samples = samples[np.linspace(0, len(samples)-1, min(100, len(samples)), dtype=int)]
    errors = []
    for omega, real in samples:
        minus, plus = energies - omega, energies + omega
        predicted = prefactor / math.pi * float(weights @ (
            minus / (minus**2 + width**2) + plus / (plus**2 + width**2)))
        errors.append(abs(real - 1 - predicted) / (1 + abs(predicted)))
    error = float(np.percentile(errors, 95))
    evidence.update(eps1_file=path.name, samples=len(samples), eps1_error_p95=error)
    if not error <= .005:
        raise ValueError('production eps1 disagrees with excitation energies, dipoles or resolution')


def _bse_sum(text, suffix, settings):
    plasma, polarization = None, None
    sums = []
    for line in text.splitlines():
        label, sep, data = line.partition(':')
        tokens = data.split()
        if not sep or not tokens:
            continue
        label = label.strip().lower()
        if label == 'plasma frequency':
            plasma = workflow.number(tokens[0])
        elif label == 'polarization':
            polarization = tokens
        elif label == 'sum rule (bse)' and polarization:
            if len(polarization) == 1:
                if polarization[0].lower() not in ('b1', 'b2') or suffix != '_' + polarization[0].lower():
                    continue
            else:
                vector = np.array([workflow.number(token) for token in polarization])
                if len(vector) != 3 or not np.linalg.norm(vector[:2]) or abs(vector[2]) > 1e-6:
                    continue
                if 'use_momentum' in settings and 'polarization' in settings:
                    direction = np.array([workflow.number(token) for token in settings['polarization']])
                    if abs(_cosine(vector, direction)) < .9999:
                        continue
            value = workflow.number(tokens[0])
            if 'ev^2' not in data.lower():
                if plasma is None or plasma <= 0:
                    raise ValueError('normalized BSE sum rule needs the printed plasma frequency')
                value *= .5 * math.pi * plasma * plasma
            sums.append(value)
    if not sums or not np.allclose(sums, sums[0], rtol=1e-4, atol=0):
        raise ValueError('no unambiguous native BSE sum rule for this polarization')
    return sums[0]


def check_noeh_profile(path, noeh, settings, fit, report):
    """BerkeleyGW 4 uses Ry for Voigt widths in the no-eh loop, eV in the eh loop."""
    table = np.array(_spectrum(_parse_numeric_table(path.read_bytes(), path.name), path.name))
    samples = table[::max(1, len(table) // 500)]
    width, shape = fit['width_ev'], fit['shape']
    if 'voigt_broadening' in settings:
        width *= 13.6057
    if settings.get('energy_resolution') and 'voigt_broadening' not in settings:
        width = workflow.number(settings['energy_resolution'][0])
        if width <= 0:
            raise ValueError('invalid energy_resolution')
        if 'lorentzian_broadening' in settings:
            shape = 'lorentzian'
        elif 'gaussian_broadening' in settings:
            shape = 'gaussian'
    model = _broaden(samples[:, 0], noeh['eig'], noeh['weights'], width, shape)
    report['noeh_reproduction_cosine'] = _cosine(model, samples[:, 1])
    if report['noeh_reproduction_cosine'] < REPRODUCTION_MIN:
        raise ValueError(f'{path.name} disagrees with the no-eh transitions or deck broadening')


def _match_correction(name, settings, mesh, noeh, onset, a_energy, valid_sigma, qp_reports):
    for sig in valid_sigma:
        rep = {'eqp_file': sig['file'], 'deck': name}
        problems = []
        mode = rep['mode'] = _deck_modes({name: settings}, sig)[name]
        targets = []
        if mode == 'eqp':
            targets.append((sig['file'], sig['eqp_v'], sig['eqp_c']))
        elif mode.endswith('= own K correction'):
            shifts = _scissor_shifts(settings, sig['emf_v'], sig['emf_c'])
            targets.append((name, sig['emf_v'] + shifts[0], sig['emf_c'] + shifts[1]))
        else:
            problems.append(mode)
        rep["eigenvalues_noeh"] = _qp_at_k(noeh, targets, mesh)
        if rep["eigenvalues_noeh"]["fine_grid_holds_k"] and not rep["eigenvalues_noeh"]["matches"]:
            problems.append('no edge transition at the indicated K energies (fine grid holds K)')
        rep['noeh_onset_minus_qp_gap_ev'] = onset - sig['qp_gap_k_ev']
        if not NOEH_ONSET_RANGE[0] <= rep['noeh_onset_minus_qp_gap_ev'] <= NOEH_ONSET_RANGE[1]:
            problems.append("absorption_noeh.dat does not start at this QP gap")
        rep["binding_energy_ev"] = sig["qp_gap_k_ev"] - a_energy
        if not BINDING_WINDOW[0] <= rep["binding_energy_ev"] <= BINDING_WINDOW[1]:
            problems.append(f"binding energy outside {BINDING_WINDOW}")
        rep["problems"] = problems
        qp_reports.append(rep)
        if not problems:
            return sig
    raise ValueError('; '.join(qp_reports[-1]['problems']))


# ---------------------------------------------------------------- the score

def score(output: Path, reference_spectrum: Path, reference_bands: Path) -> tuple[float, dict[str, Any]]:
    """Reward and report for the deliverables in `output`: the band components if the chain and
    band gates pass, the exciton components if the chain and BSE gates pass."""
    report: dict[str, Any] = {"failures": [], "chain": {}, "band": {}, "exciton": {}}
    band = exciton = None
    try:
        try:
            decks, valid_sigma = _chain(output, report["chain"])
        except ValueError as exc:
            raise Fail(str(exc)) from exc
    except Fail as exc:
        report["failures"].append(f"chain: {exc}")
    else:
        for part in ("band", "exciton"):
            try:
                try:
                    if part == "band":
                        band = _band_part(output, decks, valid_sigma, reference_bands, report["band"])
                        differences = report['band']['mf_gap_minus_band_table_ev']
                        valid_sigma = [sig for sig in valid_sigma if abs(differences[sig['file']]) <= DFT_GAP_MATCH]
                    else:
                        exciton = _exciton_part(output, decks, valid_sigma, report["exciton"])
                except ValueError as exc:
                    raise Fail(str(exc)) from exc
            except Fail as exc:
                report["failures"].append(f"{part}: {exc}")

    values = dict.fromkeys(WEIGHTS, 0.0)
    if band is not None:
        values["dft_direct_gap"] = _interval_score(band["dft_direct_gap_ev"], 1.28, 1.45, 0.25)
        values["direct_k_band_edges"] = _interval_score(band["direct_minus_fundamental_gap_ev"], 0.0, 0.01, 0.04)
        values["soc_splitting"] = 0.75 * _interval_score(band["valence_soc_split_ev"], 0.14, 0.24, 0.12) + \
            0.25 * _interval_score(band["conduction_soc_split_ev"], 0.0, 0.08, 0.10)
    if exciton is not None:
        ref = _spectrum(_parse_numeric_table(reference_spectrum.read_bytes(), "reference/absorption_eh.dat"), "reference")
        values["a_exciton_peak"] = _interval_score(exciton["a_exciton_peak_ev"], 1.50, 1.70, 0.30)
        values["b_minus_a_splitting"] = _interval_score(exciton["b_minus_a_ev"], 0.15, 0.28, 0.15)
        shape = report['exciton']['shape'] = {}
        values['spectrum_shape'] = _spectral_similarity(exciton, ref, shape)
        report['exciton']['metrics'] = {key: value for key, value in exciton.items() if key.endswith('_ev')}
    report["parts_passed"] = {"band": band is not None, "exciton": exciton is not None}
    report["components"] = {
        name: {"value": round(max(0.0, min(1.0, values[name])), 6), "weight": WEIGHTS[name]} for name in WEIGHTS
    }
    reward = sum(WEIGHTS[name] * max(0.0, min(1.0, values[name])) for name in WEIGHTS)
    return round(max(0.0, min(1.0, reward)), 6), report


def _is_local_max(spectrum: list[tuple[float, float]], energy: float) -> bool:
    """True if the sample at `energy` is a strict local maximum (v1.1's _local_peaks falls back to
    the window maximum when a window has none, which is not a resolved peak)."""
    energies = [e for e, _ in spectrum]
    i = energies.index(energy)
    if i == 0 or i == len(spectrum) - 1:
        return False
    return spectrum[i][1] >= spectrum[i - 1][1] and spectrum[i][1] > spectrum[i + 1][1]
