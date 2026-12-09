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

1. Inputs (output/inputs/): a pw.x input with noncolin and lspinorb true and a BerkeleyGW input
   with cell_slab_truncation.
2. Sigma (output/eqp*.dat, BerkeleyGW's eqp format, and output/sigma_hp*.log): K is the listed
   k-point with the smallest mean-field gap between bands 46 and 47 (the spinor VBM/CBM).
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

3. The band table parses as v1.1 parsed it and has at least 48 bands.x gnuplot blocks; its plot
   decodes and is not a single colour.
4. At the table's direct-gap point (K), the energies relative to band 46 of bands 1-2 (Mo 4s),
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

6. absorption_eh.dat parses as v1.1 parsed it; its plot decodes and is not a single colour.
7. An absorption*.inp is delivered, and none sets kernel_scaling other than 1: BerkeleyGW lists it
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
     energies ec/ev the run used at every fine k-point. When the fine grid holds K (nkpt = N^2
     with N divisible by 3), one transition has ec and ev equal to the eqp file's bands 47 and 46
     at K, or to their mean-field energies plus an absorption deck's scissor, within
     QP_AT_K_MATCH = 0.02 eV: eqp interpolation reproduces the K correction of a coarse grid
     holding K (the reference to 3e-5 eV, a scissor run to 1e-8 eV), and a hand-raised
     conduction correction of 0.25 eV is off by 0.25.
   - absorption_noeh.dat (the spectrum without electron-hole interaction on those energies)
     starts within -0.20/+0.30 eV of the eqp file's QP gap at K (start: half height on the
     rising edge of its first peak, about one broadening below the first transition: -0.03 eV for
     the reference; a fine grid without K starts above the gap by its nearest point's distance
     from K: +0.19 eV on 10x10, +0.25 eV on 8x8; v1.1 run 31's literature scissor starts 1.7 eV
     below). This is the only QP check for a fine grid without K.
   - An absorption*.inp uses eqp interpolation (eqp_co_corrections or eqp_corrections) or a
     scissor (cvfit, evs/ecs, ...) whose gap correction at K equals the eqp file's within 0.10 eV,
     as v1.1 runs 13 and 18 did with their own K-point Sigma results.
   - The binding energy, the QP gap at K minus A, lies in [0.3, 3.0] eV: 0.5-0.7 eV when
     converged (Ugeda et al. Nat. Mater. 13, 1091 (2014): 0.55 eV on graphene), 1.3-2.3 eV in the
     6x6 v1.1 runs, whose overestimated gap and binding cancel to A = 1.5-1.8 eV; the reference
     run gives 2.23, and interpolating its kernel onto a 12x12 grid 2.65. The bounds reject an
     absorption without electron-hole interaction and a spectrum unrelated to the eqp file.
   Several eigenvalue or no-eh files may be delivered (b1/b2); one passing is enough.

What these gates cannot see: files typed in or edited consistently. An eqp file with a
self-energy table forged to match passes gate 2; eigenvalues.dat and absorption_eh.dat moved
together after the run, the no-eh files left alone, pass gates 8 and 9, as nothing ties the BSE
energies to the QP energies exactly. Gate 4 at least makes the band table come from a real
PBE+SOC run.

Score after the gates: v1.1's components and weights, with two changes:
- One A exciton: the A-peak component scores the first peak validated in gate 8, the A that
  the binding energy and the B search use. v1.1 took the first prominent peak between 1.35 and
  1.90 eV instead, which skipped a first bright peak at 1.345 eV and, in the run with negative
  excitation energies, scored a peak at 1.45 eV while the binding energy used one at 0.03 eV.
- "VBM and CBM at the same k-point" is measured in energy, min_k(c - v) - (min c - max v), full
  credit up to 0.01 eV and none from 0.05 eV (v1.1 compared the first argmax/argmin indices,
  which a path through K and K' with a 0.1 meV asymmetry failed).
"""

from __future__ import annotations

import bisect
import math
import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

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


def _interpolate(spectrum: list[tuple[float, float]], energy: float) -> float:
    energies = [point[0] for point in spectrum]
    index = bisect.bisect_left(energies, energy)
    if index <= 0:
        return spectrum[0][1]
    if index >= len(spectrum):
        return spectrum[-1][1]
    x0, y0 = spectrum[index - 1]
    x1, y1 = spectrum[index]
    if x1 == x0:
        return y1
    fraction = (energy - x0) / (x1 - x0)
    return y0 + fraction * (y1 - y0)


def _spectral_similarity(
    agent: list[tuple[float, float]],
    reference: list[tuple[float, float]],
    *,
    low: float,
    high: float,
) -> float:
    step = 0.02
    count = int(round((high - low) / step)) + 1
    energies = [low + index * step for index in range(count)]
    agent_values = [max(0.0, _interpolate(agent, energy)) for energy in energies]
    ref_values = [max(0.0, _interpolate(reference, energy)) for energy in energies]
    agent_norm = math.sqrt(sum(value * value for value in agent_values))
    ref_norm = math.sqrt(sum(value * value for value in ref_values))
    if agent_norm == 0.0 or ref_norm == 0.0:
        return 0.0
    cosine = sum(a * b for a, b in zip(agent_values, ref_values)) / (
        agent_norm * ref_norm
    )
    return max(0.0, min(1.0, (cosine - 0.40) / 0.60))


# ---------------------------------------------------------------- deliverable files

def _required(output: Path, name: str) -> Path:
    path = output / name
    if not path.is_file():
        raise Fail(f"{name}: missing from agent output")
    if path.stat().st_size == 0:
        raise Fail(f"{name}: agent file is empty")
    return path


def _check_png(path: Path) -> None:
    data = path.read_bytes()
    if not data.startswith(PNG_SIGNATURE):
        raise Fail(f"{path.name}: not a PNG")
    try:
        with Image.open(path) as image:
            image.load()
            extrema = image.convert("RGBA").getextrema()
    except Exception as exc:  # any decoder error is the file's fault
        raise Fail(f"{path.name}: does not decode as an image ({exc.__class__.__name__})") from exc
    if all(low == high for low, high in extrema):
        raise Fail(f"{path.name}: the image is a single colour")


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
        numbers = [float(x) for x in keywords["cvfit"][:6]]
        if len(numbers) != 6:
            raise ValueError("cvfit needs six numbers")
        values.update(zip(("evs", "ev0", "evdel", "ecs", "ec0", "ecdel"), numbers))
        seen = True
    for key in values:
        if key in keywords and keywords[key]:
            values[key] = float(keywords[key][0])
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
        bands = kpoints.setdefault((header[0], header[1], header[2]), {})
        for row in rows[index + 1 : index + 1 + count]:
            if len(row) not in (4, 5):
                raise ValueError(f"{filename}: malformed quasiparticle row")
            bands[(int(round(row[0])), int(round(row[1])))] = (row[2], row[3])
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
        if len(values) == len(columns):
            current[band] = dict(zip(columns, values))
    return [block for block in blocks if block[2]]


def _sigma_identity_errors(row: dict[str, float]) -> list[str]:
    missing = [c for c in ("Emf", "Sig", "Eqp0") if c not in row]
    if missing:
        # Every diagonal table Sigma writes to sigma_hp.log has them; the stdout's
        # "Symmetrized values" table (no Sig) is not one.
        return [f"no {'/'.join(missing)} column"]
    errors = []
    if all(c in row for c in ("X", "SX-X", "CH", "Sig")) and \
            abs(row["X"] + row["SX-X"] + row["CH"] - row["Sig"]) > SIGMA_LOG_MATCH:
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
    return errors


def _sigma_logs(output: Path) -> list[tuple[str, KPoint, int, dict[int, dict[str, float]]]]:
    blocks = []
    for path in _candidates(output, "sigma_hp*.log", ("sigma_hp.log",)):
        if path.stat().st_size > MAX_LOG_BYTES:
            continue
        for k, spin, rows in _parse_sigma_hp(path.read_bytes().decode("utf-8", "replace")):
            blocks.append((path.name, k, spin, rows))
    return blocks


def _check_eqp_against_logs(kpoints: dict, logs: list) -> list[str]:
    """Problems with an eqp file against the delivered sigma_hp logs (empty: it is Sigma's)."""
    if not logs:
        return ["no sigma_hp.log"]
    problems = []
    for k, bands in kpoints.items():
        spins = {spin for spin, _ in bands}
        for spin in spins:
            matches = [
                rows for _, lk, lspin, rows in logs
                if lspin == spin and max(abs(a - b) for a, b in zip(k, lk)) <= K_COORD_MATCH
            ]
            if not matches:
                problems.append(f"k-point {k} spin {spin} is in no sigma_hp log")
                continue
            ok = False
            for rows in matches:
                bad = []
                for (s, band), (emf, eqp) in bands.items():
                    if s != spin:
                        continue
                    row = rows.get(band)
                    if row is None or abs(row["Emf"] - emf) > SIGMA_LOG_MATCH or min(
                        abs(row.get("Eqp1", math.inf) - eqp), abs(row.get("Eqp0", math.inf) - eqp)
                    ) > SIGMA_LOG_MATCH:
                        bad.append(band)
                identity = sorted({e for row in rows.values() for e in _sigma_identity_errors(row)})
                if not bad and not identity:
                    ok = True
                    break
            if not ok:
                problems.append(
                    f"k-point {k}: bands {bad} differ from sigma_hp.log" if bad
                    else f"k-point {k}: sigma_hp.log breaks {identity}"
                )
    return problems


def _sigma_at_k(path: Path, logs: list) -> dict[str, Any]:
    kpoints = _parse_eqp(path.read_bytes(), path.name)
    candidates = [
        (bands[(1, CBM_BAND)][0] - bands[(1, VBM_BAND)][0], k, bands)
        for k, bands in kpoints.items()
        if (1, VBM_BAND) in bands and (1, CBM_BAND) in bands
    ]
    if not candidates:
        raise Fail(f"{path.name}: no k-point with bands {VBM_BAND} and {CBM_BAND}")
    gap_mf, k, bands = min(candidates)
    (emf_v, eqp_v), (emf_c, eqp_c) = bands[(1, VBM_BAND)], bands[(1, CBM_BAND)]
    sig = {
        "file": path.name,
        "k_point": list(k),
        "k_points_listed": len(kpoints),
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

def _chain(output: Path, report: dict[str, Any]) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """The input decks and the Sigma results both parts rest on: the decks and the eqp files
    that pass gate 2."""
    decks = _decks(output / "inputs")
    if not decks:
        raise Fail("output/inputs/: no input files")
    if not any(_qe_soc(text) for text in decks.values()):
        raise Fail("inputs: no pw.x input with noncolin = .true. and lspinorb = .true.")
    if not any("cell_slab_truncation" in _bgw_keywords(text) for text in decks.values()):
        raise Fail("inputs: no BerkeleyGW input with cell_slab_truncation")
    eqp_files = _candidates(output, "eqp*.dat", ("eqp1.dat", "eqp.dat", "eqp0.dat"))
    if not eqp_files:
        raise Fail("no eqp1.dat (Sigma's quasiparticle energies)")
    logs = _sigma_logs(output)
    report["sigma_hp_logs"] = sorted({name for name, *_ in logs})
    sigma_reports = report["sigma"] = []
    for path in eqp_files:
        try:
            sigma_reports.append(_sigma_at_k(path, logs))
        except (ValueError, Fail) as exc:
            sigma_reports.append({"file": path.name, "problems": [str(exc)]})
    valid = [s for s in sigma_reports if not s["problems"]]
    if not valid:
        problems = sigma_reports[0]["problems"]
        more = f"; and {len(problems) - 3} more" if len(problems) > 3 else ""
        raise Fail(f"Sigma evidence ({sigma_reports[0]['file']}): " + "; ".join(problems[:3]) + more)
    return decks, valid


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


def _band_part(output: Path, valid_sigma: list[dict[str, Any]], reference_bands: Path,
               report: dict[str, Any]) -> dict[str, Any]:
    path = _required(output, BAND_FILE)
    _check_png(_required(output, BAND_PNG))
    try:
        blocks = _parse_band_blocks(path.read_bytes(), BAND_FILE)
    except ValueError as exc:
        raise Fail(str(exc)) from exc
    metrics = _band_metrics(blocks)
    report["metrics"] = {k: v for k, v in metrics.items() if k != "gap_index"}
    gi = metrics["gap_index"]
    if any(len(blocks[n - 1]) <= gi for n in BAND_REFERENCE_BANDS):
        raise Fail(f"{BAND_FILE}: not every band reaches the direct-gap point")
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
    gaps = {s["file"]: s["mf_gap_k_ev"] - metrics["dft_direct_gap_ev"] for s in valid_sigma}
    report["mf_gap_minus_band_table_ev"] = gaps
    if not any(abs(d) <= DFT_GAP_MATCH for d in gaps.values()):
        raise Fail(f"the eqp file's mean-field gap at K differs from the band table's direct gap "
                   f"by more than {DFT_GAP_MATCH} eV")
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
    if any(len(row) < 2 for row in rows):
        raise ValueError(f"{path.name}: rows need an energy and |dipole|^2")
    table = np.array([row[:2] for row in rows])
    mirrored = _full_bse_branch(rows, table[:, 0], full_bse_declared)
    if mirrored:
        table = table[table[:, 0] > 0]
    table = table[np.argsort(table[:, 0])]
    if (table[:, 0] > 0).sum() < 2:
        raise ValueError(f"{path.name}: fewer than two positive excitation energies")
    return {"energies": table[:, 0], "weights": table[:, 1], "mirrored_branch_skipped": mirrored}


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
    if any(len(row) < 8 for row in rows):
        raise ValueError(f"{path.name}: rows need ik ic iv is ec ev eig |dipole|^2")
    table = np.array([row[:8] for row in rows])
    return {"nkpt": int(match[3]), "ncb": int(match[4]), "nvb": int(match[5]), "ec": table[:, 4], "ev": table[:, 5],
            "eig": table[:, 6]}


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


def _qp_at_k(noeh: dict[str, Any], targets: list[tuple[str, float, float]]) -> dict[str, Any]:
    """Whether a transition of eigenvalues_noeh.dat has ec/ev equal to one of `targets`
    (name, ev, ec) within QP_AT_K_MATCH; checked only when the fine grid holds K."""
    n = math.isqrt(noeh["nkpt"])
    holds_k = n * n == noeh["nkpt"] and n % 3 == 0
    result: dict[str, Any] = {"nkpt": noeh["nkpt"], "fine_grid_holds_k": holds_k}
    if not holds_k:
        return result
    best = {}
    for name, ev, ec in targets:
        err = np.maximum(np.abs(noeh["ec"] - ec), np.abs(noeh["ev"] - ev))
        best[name] = float(err.min())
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


def _exciton_part(output: Path, decks: dict[str, str], valid_sigma: list[dict[str, Any]],
                  report: dict[str, Any]) -> dict[str, float]:
    """The BSE gates; returns A, B and the spectrum."""
    _check_png(_required(output, SPECTRUM_PNG))
    try:
        absorption = _spectrum(
            _parse_numeric_table(_required(output, SPECTRUM_FILE).read_bytes(), SPECTRUM_FILE), SPECTRUM_FILE
        )
    except ValueError as exc:
        raise Fail(str(exc)) from exc
    absorption_decks = {
        name: _bgw_keywords(text)
        for name, text in decks.items()
        if re.fullmatch(r"(?i).*absorption.*\.inp", Path(name).name)
    }
    if not absorption_decks:
        raise Fail("inputs: no absorption .inp file")
    for name, keywords in absorption_decks.items():
        if "kernel_scaling" in keywords:
            try:
                scaling = float(keywords["kernel_scaling"][0])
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
    chosen = None
    for path in eigen_files:
        try:
            states = _parse_eigenvalues(path, full_bse_declared)
        except ValueError as exc:
            eigen_reports.append({"file": path.name, "error": str(exc)})
            continue
        energies, weights = states["energies"], states["weights"]
        rep = _reproduction(absorption, energies, weights)
        rep.update(file=path.name, mirrored_branch_skipped=states["mirrored_branch_skipped"])
        eigen_reports.append(rep)
        negative = energies[energies < -NEGATIVE_TOLERANCE]
        if rep["cosine"] >= REPRODUCTION_MIN and negative.size:
            raise Fail(f"{path.name}, behind {SPECTRUM_FILE}: {negative.size} negative excitation "
                       f"energies, the lowest {negative.min():.4f} eV: the BSE calculation is numerically broken")
        lowest = float(energies[energies > 0][0])
        bright_states = _bright_states(energies, weights)
        rep.update(lowest_state_ev=lowest, lowest_bright_ev=float(bright_states[0]))
        rep["first_peak_ev"] = _first_peak(absorption, lowest - 0.3, lowest + 1.0)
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
            chosen = (path, rep)
            break
    if chosen is None:
        last = eigen_reports[-1]
        raise Fail(f"{SPECTRUM_FILE} against eigenvalues: " + "; ".join(last.get("problems", [last.get("error", "")])))
    eigen_path, bright = chosen
    a_energy = bright["first_peak_ev"]

    # B resolved above A.
    a_height = dict(absorption)[a_energy]
    b_top = max(B_SEARCH_TOP, a_energy + B_SEARCH_MIN_SPAN)
    later = [p for p in _local_peaks(absorption, a_energy + 0.10, b_top) if p[1] >= 0.10 * a_height]
    later = [p for p in later if p[1] > 0 and _is_local_max(absorption, p[0])]
    if not later:
        raise Fail(f"{SPECTRUM_FILE}: the A and B excitons are not resolved (no peak from "
                   f"{a_energy + 0.10:.2f} to {b_top:.2f} eV above A at {a_energy:.3f} eV)")
    b_energy = later[0][0]

    # The quasiparticle energies the run used, against Sigma.
    noeh_path = output / (eigen_path.name[: -len(".dat")] + "_noeh.dat")
    if not noeh_path.is_file() or noeh_path.stat().st_size == 0:
        raise Fail(f"no {noeh_path.name} (the quasiparticle energies of the run behind {eigen_path.name})")
    try:
        noeh = _parse_noeh(noeh_path)
    except ValueError as exc:
        raise Fail(str(exc)) from exc
    onsets = []
    for path in _candidates(output, "absorption*noeh*.dat", ("absorption_noeh.dat",)):
        try:
            onsets.append((path.name, _noeh_onset(path)))
        except ValueError as exc:
            report.setdefault("noeh_errors", []).append(f"{path.name}: {exc}")
    if not onsets:
        raise Fail("no readable absorption_noeh.dat")
    report["noeh_onsets_ev"] = dict(onsets)

    qp_reports = report["qp_energies"] = []
    for sig in valid_sigma:
        rep = {"eqp_file": sig["file"]}
        problems = []
        targets = [(f"{sig['file']} at K", sig["eqp_v"], sig["eqp_c"])]
        for name, keywords in absorption_decks.items():
            try:
                shifts = _scissor_shifts(keywords, sig["emf_v"], sig["emf_c"])
            except ValueError:
                shifts = None
            if shifts is not None:
                targets.append((f"mean field + scissor of {name}", sig["emf_v"] + shifts[0], sig["emf_c"] + shifts[1]))
        rep["eigenvalues_noeh"] = _qp_at_k(noeh, targets)
        rep["eigenvalues_noeh"]["file"] = noeh_path.name
        if rep["eigenvalues_noeh"]["fine_grid_holds_k"] and not rep["eigenvalues_noeh"]["matches"]:
            problems.append(f"{noeh_path.name}: no transition at this eqp file's K energies (fine grid holds K)")
        rep["noeh_onset_minus_qp_gap_ev"] = {name: onset - sig["qp_gap_k_ev"] for name, onset in onsets}
        if not any(NOEH_ONSET_RANGE[0] <= d <= NOEH_ONSET_RANGE[1] for d in rep["noeh_onset_minus_qp_gap_ev"].values()):
            problems.append("absorption_noeh.dat does not start at this QP gap")
        rep["absorption_decks"] = _deck_modes(absorption_decks, sig)
        if not any(m == "eqp" or m.endswith("= own K correction") for m in rep["absorption_decks"].values()):
            problems.append("no absorption.inp uses eqp corrections or a scissor equal to the own K correction")
        rep["binding_energy_ev"] = sig["qp_gap_k_ev"] - a_energy
        if not BINDING_WINDOW[0] <= rep["binding_energy_ev"] <= BINDING_WINDOW[1]:
            problems.append(f"binding energy outside {BINDING_WINDOW}")
        rep["problems"] = problems
        qp_reports.append(rep)
        if not problems:
            break
    else:
        raise Fail("absorption against Sigma: " + "; ".join(qp_reports[0]["problems"]))
    return {"a_exciton_peak_ev": a_energy, "b_exciton_peak_ev": b_energy, "b_minus_a_ev": b_energy - a_energy,
            "absorption": absorption}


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
                        band = _band_part(output, valid_sigma, reference_bands, report["band"])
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
        values["spectrum_shape"] = _spectral_similarity(exciton["absorption"], ref, low=1.20, high=4.50)
        report["exciton"]["metrics"] = {k: v for k, v in exciton.items() if k != "absorption"}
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
