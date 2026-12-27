"""Score the silicon GW-BSE deliverables: v1.1's continuous score behind evidence gates.

v1.1 (tasks/physical_sciences/_shared/materials_science/_common.py, `_score_silicon_bse`) scored
only numbers the agent declared: band-table gaps and band edges (0.40), the first bright exciton,
E1, E2 and the electron-hole effect (0.45), and the cosine similarity to the hidden spectrum
(0.15). Five typed band rows, three typed excitons and Gaussian spectra scored 0.993; the public
BerkeleyGW example copied scored 1.0; an honest coarse run shifted by hand, rerun on edited QP
energies or with a scaled kernel, or rerun with a literature scissor in place of Sigma scored
0.86-0.98 against its honest 0.795. The instruction now asks for BerkeleyGW's own files and the
inputs behind them; the gates shared with computational_materials_science are in
silicon_gates.py, each tolerance stated there.

Each branch uses its own tables. A missing or unusable plot costs five percent of
the earned points on its branch. eqp_q.dat is needed only by the
exciton part, and not after a run with the momentum operator, which has no shifted fine grid.

Chain gate (both parts): the inputs (a pw.x input and a Sigma input), Sigma's own eqp1.dat (or
eqp0.dat) and sigma_hp log, X and Vxc at Gamma equal to the verifier's for some coarse grid from
2x2x2 to 8x8x8 (silicon_gates.inputs_gate, sigma_chain, sigma_gamma), and SX-X + CH and the QP
corrections at sampled k-points equal to the verifier's own epsilon and Sigma run with the
delivered epsilon.inp and sigma.inp settings, within 0.03 eV (silicon_gates.sigma_recompute_gate,
at the band table's matched SCF setting, else the first delivered one): both parts need a real
Sigma run, and the absorption run's corrections are this one's. A typed Gamma-only Sigma log beside
a literature-scissor absorption, and a delivery with no QE or BerkeleyGW run at all, are 0.8 eV off
in Vxc and score 0 (literature_scissor_forged_sigma, synthetic_everything).

Band part (DFT gap 0.10, GW gap 0.15, band-edge positions 0.10, gap opening 0.05): the chain gate,
the DFT gate (bandstructure.dat's mean-field bands are the LDA bands of the staged structure),
Sigma's k-points a coarse grid inteqp can interpolate from (silicon_gates.sigma_grid_gate: an
unshifted grid of at least 2x2x2 with every symmetry-inequivalent point listed; a Gamma-only Sigma
keeps only the exciton part, even when the absorption's scissor equals its Gamma correction) and
the band table's QP corrections equal to the eqp file's: at Gamma, and at sampled points the
verifier's own inteqp interpolation of the eqp file (silicon_gates.qp_interpolation_gate; a table
whose conduction E(QP) was lowered 0.15 eV off Gamma keeps only the exciton part). Its band edges are
band 4's maximum and band 5's minimum (silicon_gates.band_metrics): in run C's table (GW gap 1.448 eV,
0.87 here), a band-6 row moved below band 5 at the CBM, or band 8 relabelled 9 there, would have put
the gap at 1.25 eV (v1.1 0.884 against run C's 0.795); a band-0 row rejects the table.

Each part needs one eqp file, with its own log, through every one of its checks and the chain gate:
an eqp file that the recompute rejects does not count because another delivered eqp file and log
pass (a forged eqp1.dat beside a genuine eqp1_run.dat and its log scores 0).

Exciton part (first bright exciton 0.15, E1 0.15, E2 0.05, electron-hole effect 0.10, spectrum
shape 0.15): the chain gate and the BSE gate:
1. An absorption input is delivered (named_decks: an .inp file whose name contains 'absorption',
   such as absorption.inp or a numbered 06_absorption.inp, as the other decks are found) and the
   matched pair has no kernel_scaling other than 1 (BerkeleyGW lists it under experimental features for testing;
   1.5 moved run C's spectrum toward the windows).
2. The energies the absorption run used are the agent's: eqp.dat and eqp_q.dat (eqp.dat alone after
   use_momentum) hold every ec and ev of eigenvalues_noeh.dat within 2e-4 eV (both print at least
   eight significant digits), and their mean-field energies are the LDA bands of the staged
   structure at their own k-points and the agent's ecutwfc (silicon_gates.fine_grid_lda_gate,
   0.03 eV after a common offset at one of the agent's SCF settings: 0.0004 eV for the reference run,
   its 1,024 fine-grid points thinned to 342, and for the coarse run C (live_c_honest), 0.0037 for
   gpt-5.6-sol's r5 run, at most 0.001 for the other model runs). Conduction rows lowered 0.14 eV
   in E_MF and E_QP, the shift carried through eigenvalues_noeh.dat, eigenvalues.dat and both
   spectra so that every other check holds, fail here (conduction_shift_through_bse).
3. Their corrections are this Sigma run's:
   - an absorption input interpolates (eqp_co_corrections, or eqp_corrections on the fine grid)
     and each optically used E_QP - E_MF agrees with independent absorption or inteqp within
     QP_INTERP_MATCH, or the files hold one valence and one conduction shift whose gap
     correction is the eqp file's at Gamma within SCISSOR_MATCH = 0.05 eV (scissors2eqp.x with
     eqp_corrections);
   - or an absorption input sets a scissor (cvfit, evs/ecs, ...) whose gap correction at Gamma's
     mean-field energies is the eqp file's correction at Gamma within SCISSOR_MATCH = 0.05 eV (the
     reference run's own correction is 0.761 eV; the literature scissor 0.64 eV is 0.12 off it), and
     eqp.dat/eqp_q.dat are the fine-grid mean-field energies with that scissor applied, within
     1e-3 eV (BerkeleyGW writes none for a scissor run; scissors2eqp.x makes them). A resolved
     slope must describe variation in the same Sigma file better than a rigid shift. Reapply
     the declared operator to independent fine-grid energies before accepting either route.
4. eigenvalues_noeh.dat is BerkeleyGW 4.0's ten-column table (ik ic iv is ec ev eig |d|^2 Re Im),
   every row's eig equals ec - ev within 1e-4 eV (honest 1e-6), and its header's fine-grid volume
   equals eigenvalues.dat's (one run; v1.1 run R04's substitution of the public example's
   eigenvalues.dat, a 10x10x10 grid, beside its own 8x8x8 no-eh files differs by a factor 1.95).
5. The spectra are those eigenvalue tables broadened as BerkeleyGW's absp.f90 does:
   eps2(w) = A sum_S |d_S|^2 [g(w - W_S) - g(w + W_S)], g a Gaussian or a Lorentzian, its width
   fitted (0.003-1.0 eV, coarse then fine). absorption_eh.dat against eigenvalues.dat and
   absorption_noeh.dat against eigenvalues_noeh.dat, with the width and shape fitted on the first,
   each reach a cosine of at least REPRODUCTION_MIN = 0.98 from the lowest state - 0.5 eV to 3 eV
   above it, and the two amplitudes A agree within PREFACTOR_MATCH = 5 % (one run's spectra share
   BerkeleyGW's prefactor 16 pi^2 Ry / vol). Honest spectra, Gaussian 0.05-0.35 eV, Lorentzian, and
   the full-BSE layout give cosine 1.0000 and ratio 1.0000; R04's substitution a ratio of 0.51; in
   a typed two-Gaussian spectrum reached cosine 0.95 with a ratio of 0.12. With
   voigt_broadening (absorption_eh.dat fits a 0.149 eV Gaussian to 0.9996) only absorption_eh.dat
   is reproduced: BerkeleyGW 4.0's no-eh spectrum then is not the same profile over the no-eh
   transitions (its best fit is a 1.26 eV Lorentzian). Both raw spectra must still match the
   independent replay in every column and at the original normalization, including for Voigt.
6. No excitation energy in eigenvalues.dat is below -0.001 eV: silicon is gapped, so a negative
   BSE energy means a numerically broken calculation. A full-BSE run's negative branch, which
   holds no excitation energies, is skipped as BerkeleyGW's absp.f90 skips it, only when an
   absorption input declares full_bse, every row has the six full-BSE numbers and the sorted
   negative energies equal minus the sorted positive ones within 1e-4 eV, as many of each.
7. The e-h states are a BSE solution over the no-eh transitions (bse_states). A fully diagonalised
   Tamm-Dancoff BSE lists one state per transition and, its eigenvectors being a unitary rotation
   of the transitions, the same dipole sum: eigenvalues.dat holds as many states as
   eigenvalues_noeh.dat holds transitions and sum |d|^2 equals theirs within DIPOLE_SUM_MATCH =
   1e-4 (relative; the reference run, runs A/B/C, both strong model runs and every honest variant
   1.000000). A full-BSE run (full_bse declared and the left/right dipole layout) is
   non-Hermitian: one positive state per transition, no sum rule (0.963 measured). The mode
   follows eigenvalues.dat, not the decks: as many states as transitions is a full
   diagonalisation and must meet the sum rule, whatever test decks are delivered beside it; fewer
   states pass only as a partial diagonalisation, when their number is a number_eigenvalues set
   in the matched absorption input, with at most the whole dipole sum. Haydock and Lanczos write no
   eigenvalues.dat, so they have no exemption. And the lowest state lies at least
   EXCITON_BELOW_MIN = 0.01 eV below the lowest transition (honest runs 0.07-0.11 eV: the
   electron-hole attraction). A kernel-free copy, the no-eh states and spectrum delivered as the
   e-h ones (count and sum kept), and 40 typed excitons over a real run's no-eh files keep only the
   band part (noeh_as_eh, typed_excitons_real_noeh).
8. For complete TDA on dense coarse grids with both spectra reconstructed, the checks above
   and matching kernel band counts replace exact state replay. This cannot rule out coordinated
   edits that preserve the sum rule and both broadening checks. Otherwise the verifier runs
   kernel.cplx.x and absorption.cplx.x itself (BseRerun) at a delivered (kernel, absorption) input
   pair's kept keywords (KERNEL_KEYWORDS, ABSORPTION_KEYWORDS; the absorption input that solves the
   BSE by diagonalisation whose state count is eigenvalues.dat's first, nearer kernels first).
   The same absorption input must pass every optical check. It reuses the
   Sigma recompute's SCF, coarse grid, WFN_inner and epsilon (a static epsilon at the delivered
   static epsilon input nearest the kernel input when Sigma's is frequency dependent: the kernel
   reads only a static epsmat; WFN_co on the full coarse grid when the kernel does not unfold it by
   symmetry), runs WFN_fi and WFNq_fi at the k-points of the delivered eqp.dat and eqp_q.dat (the
   full fine grids absorption writes them on), and applies the eqp file's corrections on its own
   coarse energies as eqp_co.dat (eqp_co_corrections), eqp.dat/eqp_q.dat's corrections on its own
   fine energies (eqp_corrections) or the deck's scissor. Every state within RERUN_WINDOW = 1.5 eV
   of the lowest must agree within RERUN_ENERGY_MATCH, in energy order, and both state sets
   broadened with the PEAK_BROADENING Gaussian within RERUN_SPECTRUM_MATCH (relative L2 distance,
   from the lowest state - 0.5 eV to 3 eV above it). Honest deliveries: at most 0.0027 eV and
   0.0051, gpt-5.6-sol's r5 run at 50 Ry (sol_explicit_klist; its Sigma recompute is 0.0126 eV off),
   and 0.0024 eV and 0.0040 for a cell with a = 5.43 A; every other one at most 0.00013 eV and
   0.0010 (the reference run and runs A, B and C, full BSE, partial diagonalisation, the momentum
   operator, eqp_corrections, a scissor, full-frequency, Godby-Needs and COHSEX Sigma, gpt-6-astra's
   r4 and -r8 and gpt-5.6-sol's -r8 runs). Forgeries that keep every other check: eigenvalues.dat
   and absorption_eh.dat moved -0.10 eV together 0.100 eV and 0.26 (residual_bse_outputs_shifted);
   the no-eh states moved -0.08 eV with their weight redistributed 0.039 eV and 0.43
   (forged_sumrule); the reviewer's kernel-free states (the transitions lowered 0.10 eV) delivered
   with a kernel deck 0.042 eV and 0.49 (kernel_free_deck_relabelled); a kernel_scaling 1.5 run with
   the keyword removed from its deck 0.170 eV and 0.73 (live_c_kernel_scaling_removed); E2 states
   moved -0.31 to -0.34 eV 0.311-0.337 eV and 0.67-0.71 (e2_feature_at_386/384). RERUN_ENERGY_MATCH
   = 0.01 eV and RERUN_SPECTRUM_MATCH = 0.05 are 3.7 and 10 times the largest honest values and a
   quarter and a fifth of the smallest forgery's.
   Not rerun, so the exciton part fails: noeh_only (no kernel at all), Haydock and Lanczos (no
   eigenvalues.dat), and routes that read a file the verifier does not rebuild (read_eigenvalues, a
   stored BSE Hamiltonian, spline scissors, subsampled kernels, patched or finite-Q grids). The
   rerun has a bounded optical-stage budget (replay_runtime).

Score after the gates: v1.1's components and weights, with the GW-gap full credit at
1.00-1.40 eV instead of 1.00-1.30 (shoulder 0.25 kept): BerkeleyGW's documented static
remainder (exact_static_ch 1) gives 1.31-1.34 eV for honest runs, which v1.1 scored lower; the
band-edge component's CBM terms need the CBM 0.70-0.95 of the way from Gamma to X
(silicon_gates.topology_score); and the spectral components (E1, E2, the electron-hole effect
and the spectrum shape) are measured on the delivered states broadened in a fixed way, not on
the delivered spectra: peak positions and heights at a resolving PEAK_BROADENING = 0.10 eV
Gaussian, the shape at the hidden spectrum's 0.15 eV. A window without a local maximum earns
nothing for E1 or E2; at 0.15 eV gpt-6-astra's E2 merged into E1's shoulder and the rule made a
cliff between a feature at 3.84 eV (E2 0) and 3.86 eV (E2 0.65), while at 0.10 eV its E1 is
3.64 and its E2 4.13 eV. The instruction fixes no broadening, and v1.1 scored the agent's spectrum
at its own: the reference run's states at 0.05/0.10/0.15/0.25/0.35 eV Gaussians scored E1
1.0/1.0/1.0/0.167/0.167 (a broad Gaussian merges E1 into E2's shoulder), the shape
0.956/0.988/0.996/0.981/0.957 and in all 0.993/0.998/0.9995/0.872/0.865; gpt-5.6-sol's states
put E1 at 3.60 eV at its own 0.10 eV and at 3.67 eV at 0.15 eV. Once the BSE gate has shown that absorption_eh.dat and
absorption_noeh.dat are eigenvalues.dat and eigenvalues_noeh.dat broadened, both are rebuilt
from those states with a STANDARD_BROADENING = 0.15 eV Gaussian (BerkeleyGW's absp.f90 formula,
the prefactor left out: both share it, and the shape is a cosine), which is v1.1's hidden
spectrum's own: the reference run's states fit it best at 0.155 eV (cosine 0.9979; 0.15 eV
0.9979; a Lorentzian at best 0.9971). v1.1's metrics and the hidden spectrum are unchanged.

What the gates cannot see: Sigma input keywords outside the recompute's kept list and, on coarse
grids denser than 6x6x6, the eqp k-points far from the CBM (silicon_gates' "Not reproduced"). Kernel
and absorption keywords outside the rerun's kept lists are left out, so a run that needs one fails
the rerun. The gates assume a wavefunction cutoff of about 12 Ry or more: a complete chain at 10 Ry
is 0.292 eV off in the LDA bands and 0.13 eV in X at Gamma and scores 0 (honest_10ry_cutoff); at 12
Ry both pass, 0.120 and 0.057 eV. The no-eh energies are matched to eqp.dat/eqp_q.dat by value (each
ec and ev is some QP energy there), not per k-point and band. Not scored, as in v1.1: the plots
beyond decoding and not being a single colour, and any notes or summary files of the agent's own
(only the declared deliverables are collected).
"""

from __future__ import annotations

import bisect
import copy
import math
import re
import subprocess
import time
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Any

import numpy as np

from replay_runtime import InputRejected, ReplayBudget, ReplayLimit, VerificationIncomplete, VerifierFault

from silicon_gates import (
    ALAT_BOHR,
    DENSE_GRID,
    BGW_BIN,
    BGW_RYD_EV,
    EPSILON_RECOMPUTE_KEYWORDS,
    QP_INTERP_MATCH,
    VBM_BAND,
    CBM_BAND,
    VERIFIER_BASIS,
    VERIFIER_RANKS,
    Fail,
    band_metrics,
    bgw_keywords,
    check_png,
    crystal_map,
    dft_gate,
    fine_grid_lda_gate,
    inputs_gate,
    interval_score,
    is_pw_input,
    load_gamma_reference,
    parse_band_table,
    parse_eqp,
    parse_numeric_table,
    qp_interpolation_gate,
    read_required,
    scf_settings,
    sigma_chain,
    sigma_gamma,
    sigma_grid_gate,
    sigma_recompute_gate,
    time_left,
    timeout_problem,
    topology_score,
    wavefunction_inputs,
    _bgw_error,
    _common_parts,
    _deck_lines,
    _grid_classes,
    _inteqp_bands,
    _mpi,
    _qe_number,
    _recompute_nscf,
    _run_tool,
    _value,
    _with_band_defaults,
)

NUMERIC_FILES = ("absorption_eh.dat", "absorption_noeh.dat", "bandstructure.dat", "eigenvalues.dat",
                 "eigenvalues_noeh.dat", "eqp.dat")
# eqp_q.dat: needed by the exciton part, except after a run with the momentum operator, which has no
# shifted fine grid and writes none.
COARSE_GRIDS = (2, 3, 4, 5, 6, 7, 8)   # no grid is prescribed; X at Gamma must match one of them
PNG_FILES = ("absorption.png", "bandstructure_inteqp.png")
WEIGHTS = {"dft_gap": 0.10, "gw_gap": 0.15, "band_edge_topology": 0.10, "gap_opening": 0.05,
           "first_bright_exciton": 0.15, "e1_peak": 0.15, "e2_peak": 0.05, "electron_hole_effect": 0.10,
           "spectrum_shape": 0.15}
BAND_PARTS = ("dft_gap", "gw_gap", "band_edge_topology", "gap_opening")
GW_GAP_WINDOW = (1.00, 1.40)

SCISSOR_MATCH = 0.05
SCISSOR_FINE_MATCH = 1e-3
NOEH_EIG_MATCH = 1e-4
NOEH_QP_MATCH = 2e-4
REPRODUCTION_MIN = 0.98
PREFACTOR_MATCH = 0.05
NEGATIVE_TOLERANCE = 0.001
MIRROR_MATCH = 1e-4
DIPOLE_SUM_MATCH = 1e-4
EXCITON_BELOW_MIN = 0.01
STANDARD_BROADENING = 0.15
PEAK_BROADENING = 0.10
STANDARD_GRID = np.arange(0.0, 8.0 + 1e-9, 0.01)


# ---------------------------------------------------------------- v1.1's metrics, unchanged

def _spectrum(rows: list[list[float]], filename: str) -> list[tuple[float, float]]:
    values: dict[float, float] = {}
    for row_idx, row in enumerate(rows, start=1):
        if len(row) < 2:
            raise Fail(f"{filename}: row {row_idx} needs at least two columns")
        values[row[0]] = row[1]
    spectrum = sorted(values.items())
    if len(spectrum) < 3:
        raise Fail(f"{filename}: too few spectral samples")
    return spectrum


def _local_peaks(spectrum, low, high):
    window = [(e, v) for e, v in spectrum if low <= e <= high]
    peaks = [window[i] for i in range(1, len(window) - 1)
             if window[i][1] >= window[i - 1][1] and window[i][1] > window[i + 1][1]]
    if peaks:
        return peaks
    return [max(window, key=lambda p: p[1])] if window else []


def _has_interior_peak(spectrum, low, high):
    """True when the window holds a local maximum away from its edges (the window's highest
    sample on a monotonic stretch is not a peak)."""
    window = [(e, v) for e, v in spectrum if low <= e <= high]
    return any(window[i][1] >= window[i - 1][1] and window[i][1] > window[i + 1][1]
               for i in range(1, len(window) - 1))


def _strongest_peak(spectrum, low, high):
    peaks = _local_peaks(spectrum, low, high)
    if not peaks:
        raise Fail(f"spectrum: no samples in {low:.2f}-{high:.2f} eV")
    return max(peaks, key=lambda p: p[1])


def _interpolate(spectrum, energy):
    energies = [p[0] for p in spectrum]
    index = bisect.bisect_left(energies, energy)
    if index <= 0:
        return spectrum[0][1]
    if index >= len(spectrum):
        return spectrum[-1][1]
    (x0, y0), (x1, y1) = spectrum[index - 1], spectrum[index]
    if x1 == x0:
        return y1
    return y0 + (energy - x0) / (x1 - x0) * (y1 - y0)


def _spectral_similarity(agent, reference, *, low, high, report=None):
    step = 0.02
    energies = [low + i * step for i in range(int(round((high - low) / step)) + 1)]
    a = [max(0.0, _interpolate(agent, e)) for e in energies]
    r = [max(0.0, _interpolate(reference, e)) for e in energies]
    na, nr = math.sqrt(sum(v * v for v in a)), math.sqrt(sum(v * v for v in r))
    if na == 0.0 or nr == 0.0:
        return 0.0
    cosine = sum(x * y for x, y in zip(a, r)) / (na * nr)
    if report is not None:
        report["spectrum_cosine"] = cosine
    return max(0.0, min(1.0, (cosine - 0.40) / 0.60))


def _first_bright_exciton(rows, filename):
    candidates_ = [row for row in rows if len(row) >= 2 and 2.0 <= row[0] <= 5.0]
    if not candidates_:
        raise Fail(f"{filename}: no exciton rows in the expected energy window")
    threshold = max(1e-10, 0.005 * max(row[1] for row in candidates_))
    bright = [row[0] for row in candidates_ if row[1] >= threshold]
    if not bright:
        raise Fail(f"{filename}: no optically bright exciton found")
    return min(bright)


# ---------------------------------------------------------------- BSE gate

def named_decks(decks: dict[str, str], word: str) -> dict[str, str]:
    """The delivered BerkeleyGW inputs of one program, by name: an .inp file whose name contains `word`
    ('absorption' for absorption.inp or a numbered 06_absorption.inp, 'kernel'), not a pw.x input."""
    return {name: text for name, text in decks.items()
            if word in Path(name).name.lower() and Path(name).name.lower().endswith(".inp") and not is_pw_input(text)}


def _scissor_parameters(words: dict) -> dict:
    values = dict.fromkeys(("evs", "ev0", "evdel", "ecs", "ec0", "ecdel"), 0.0)
    if not (values.keys() | {"cvfit"}) & words.keys():
        return {}
    for key, args in words.items():
        if key not in values and key != "cvfit":
            continue
        names = tuple(values) if key == "cvfit" else (key,)
        try:
            numbers = [_qe_number(arg) for arg in args[:len(names)]]
        except ValueError as exc:
            raise Fail(f"unreadable scissor parameter: {key}") from exc
        if len(numbers) != len(names) or not all(map(math.isfinite, numbers)):
            raise Fail(f"{key} needs {len(names)} finite scissor parameter(s)")
        values.update(zip(names, numbers))
    return values


def _scissor_shift(values: dict, band: int, energy: float) -> float:
    prefix = "ev" if band <= VBM_BAND else "ec"
    return values[prefix + "s"] + values[prefix + "del"] * (energy - values[prefix + "0"])


def _slope_support(values: dict, used: dict, sig: dict, gamma: tuple, report: dict) -> None:
    """Check dispersion, independent of a common choice of QP energy zero or fitting algorithm."""
    for edge, key, anchor in ((VBM_BAND, "evdel", gamma[0]), (CBM_BAND, "ecdel", gamma[1])):
        slope = values[key]
        if not slope:
            continue
        bands = {band for _, _, _, band in used if (band <= VBM_BAND) == (edge == VBM_BAND)}
        excursion = max(abs(slope * (mf - anchor)) for (_, _, _, band), (mf, _) in used.items() if band in bands)
        if excursion <= SCISSOR_FINE_MATCH:
            report[key] = {"rigid_to_fine_precision_ev": excursion}
            continue
        for selected in (bands, {edge}):
            rows = [pair for block in sig["kpoints"].values() for (spin, band), pair in block.items()
                    if spin == 1 and band in selected]
            mf, qp = np.asarray(rows).T
            constant = float(np.std(qp - mf))
            fitted = float(np.std(qp - mf - slope * (mf - anchor)))
            if np.ptp(mf) > SCISSOR_FINE_MATCH and fitted < constant:
                report[key] = {"bands": sorted(selected), "rows": len(rows),
                               "rigid_rms_ev": constant, "sloped_rms_ev": fitted}
                break
        else:
            raise Fail(f"{key}: the declared slope does not explain dispersion in the own Sigma corrections")


def _gamma_energies(sig: dict[str, Any]) -> tuple[float, float, float] | None:
    """(Emf of band 4, Emf of band 5, QP gap correction) at Gamma in an eqp file."""
    for k, bands in sig["kpoints"].items():
        if max(abs(v) for v in k) <= 1e-5 and (1, VBM_BAND) in bands and (1, CBM_BAND) in bands:
            (ev, qv), (ec, qc) = bands[(1, VBM_BAND)], bands[(1, CBM_BAND)]
            return ev, ec, (qc - ec) - (qv - ev)
    return None


def _fine_qp(output: Path, names: tuple[str, ...]) -> dict[tuple, tuple[float, float]]:
    """{(file, k, spin, band): (E_MF, E_QP)} of eqp.dat and eqp_q.dat (the shifted grid's k-points
    differ)."""
    fine: dict[tuple, tuple[float, float]] = {}
    for name in names:
        for k, bands in parse_eqp(read_required(output, name), name).items():
            for (spin, band), energies in bands.items():
                fine[(name, k, spin, band)] = energies
    return fine


def optical_bands(words: dict) -> dict[str, range]:
    try:
        valence = int(words["number_val_bands_fine"][0])
        conduction = int(words["number_cond_bands_fine"][0])
    except (KeyError, IndexError, ValueError) as exc:
        raise Fail("unreadable optical band counts") from exc
    if not 1 <= valence <= VBM_BAND or conduction < 1:
        raise Fail("invalid optical band counts")
    if "use_momentum" in words:
        return {"eqp.dat": range(CBM_BAND - valence, CBM_BAND + conduction)}
    return {"eqp.dat": range(CBM_BAND, CBM_BAND + conduction),
            "eqp_q.dat": range(CBM_BAND - valence, CBM_BAND)}


def optical_corrections(fine: dict, words: dict, sig: dict, report: dict, deck: str = "") -> str:
    required = optical_bands(words)
    used = {key: pair for key, pair in fine.items() if key[2] == 1 and key[3] in required[key[0]]}
    for name, bands in required.items():
        points = {key[1] for key in fine if key[0] == name}
        if not points or sum(key[0] == name for key in used) != len(points) * len(bands):
            raise Fail(f"{name}: incomplete fine-grid optical energies")
    parameters = _scissor_parameters(words)
    if "eqp_corrections" in words or "eqp_co_corrections" in words:
        if not any(parameters.get(key) for key in ("evs", "evdel", "ecs", "ecdel")):
            parameters = {}
        if "eqp_corrections" in words:
            declaration = re.search(r"^\s*#\s*scissors2eqp:\s*(.*)$", deck, re.I | re.M)
            if declaration:
                declared = _scissor_parameters({"cvfit": declaration[1].split()})
                if parameters and parameters != declared:
                    raise Fail("conflicting scissor declarations")
                parameters = declared
        if "eqp_co_corrections" in words and (parameters or "eqp_corrections" in words):
            raise Fail("conflicting coarse and fine QP sources")
    if not parameters and ("eqp_corrections" in words or "eqp_co_corrections" in words):
        uniform = report["scissor"] = _uniform_scissor(used, sig)
        if uniform["uniform"] and not uniform["matches_own_gamma"]:
            raise Fail("uniform optical corrections do not match the own Gamma gap correction")
        if "eqp_co_corrections" in words:
            return "absorption interpolation"
        return "Gamma scissor" if uniform["uniform"] else "external interpolation"
    gamma = _gamma_energies(sig)
    if gamma is None:
        raise Fail("no Gamma point to check the scissor")
    if not parameters:
        raise Fail("missing optical QP source")
    gap = _scissor_shift(parameters, CBM_BAND, gamma[1]) - _scissor_shift(parameters, VBM_BAND, gamma[0])
    if not abs(gap - gamma[2]) <= SCISSOR_MATCH:
        raise Fail(f"scissor inconsistent with the own Gamma correction {gamma[2]:.3f} eV")
    report["scissor"] = {"parameters": parameters, "gap_correction_ev": gap, "sigma_gap_correction_ev": gamma[2]}
    deviation = max(abs(qp - mf - _scissor_shift(parameters, band, mf))
                    for (_, _, _, band), (mf, qp) in used.items())
    report["scissor_fine_deviation_ev"] = deviation
    if not deviation <= SCISSOR_FINE_MATCH:
        raise Fail(f"fine-grid corrections differ from the declared scissor by {deviation:.3f} eV")
    _slope_support(parameters, used, sig, gamma, report["scissor"])
    return "declared scissor"


def _uniform_scissor(fine: dict, sig: dict[str, Any]) -> dict[str, Any]:
    """Whether eqp.dat/eqp_q.dat are the mean-field energies plus one valence and one conduction
    shift (scissors2eqp.x) whose gap correction is the eqp file's at Gamma."""
    gamma = _gamma_energies(sig)
    val = [eqp - emf for (_, _, _, band), (emf, eqp) in fine.items() if band <= VBM_BAND]
    cond = [eqp - emf for (_, _, _, band), (emf, eqp) in fine.items() if band >= CBM_BAND]
    if not val or not cond or gamma is None:
        return {"uniform": False}
    spread = max(max(val) - min(val), max(cond) - min(cond))
    correction = float(np.mean(cond) - np.mean(val))
    return {"uniform": spread <= SCISSOR_FINE_MATCH, "gap_correction_ev": correction,
            "matches_own_gamma": abs(correction - gamma[2]) <= SCISSOR_MATCH}


def replay_scissor(grid: tuple, bands: range, parameters: dict, potential: float) -> float:
    """Evaluate the operator at the verifier's WFN energies in the same order as the delivered points."""
    _, points, energies, shifts = grid
    worst = 0.0
    for point, levels, received in zip(points, energies, shifts, strict=True):
        for band in bands:
            expected = _scissor_shift(parameters, band, levels[band - 1] - potential)
            error = abs(received[band] - expected)
            if not error <= QP_INTERP_MATCH:
                raise Fail(f"band {band} at {point}: {error:.5f} eV from independent scissor replay")
            worst = max(worst, float(error))
    return worst


def _header_volume(path: Path) -> float | None:
    """The 'vol' BerkeleyGW writes in the header of eigenvalues*.dat (the fine-grid supercell, bohr^3)."""
    match = re.search(r"^\s*#\s*vol\s*=\s*([-+0-9.EeDd]+)", path.read_bytes().decode("utf-8", "replace"), re.M)
    try:
        return float(match.group(1).replace("D", "E").replace("d", "e")) if match else None
    except ValueError:
        return None


def _parse_noeh(path: Path) -> dict[str, np.ndarray]:
    rows = parse_numeric_table(path.read_bytes(), path.name)
    if any(len(row) < 8 for row in rows):
        raise Fail(f"{path.name}: rows need ik ic iv is ec ev eig |dipole|^2 (BerkeleyGW 4.0's layout)")
    table = np.array([row[:8] for row in rows])
    return {"ec": table[:, 4], "ev": table[:, 5], "eig": table[:, 6], "weight": table[:, 7]}


def _full_bse_branch(rows: list[list[float]], energies: np.ndarray, declared: bool) -> bool:
    if not declared or not all(len(row) >= 6 for row in rows):
        return False
    negative, positive = np.sort(-energies[energies < 0]), np.sort(energies[energies > 0])
    return negative.size == positive.size and bool(np.all(np.abs(negative - positive) <= MIRROR_MATCH))


def _profile(x: np.ndarray, width: float, shape: str) -> np.ndarray:
    if shape == "gaussian":
        return np.exp(-(x ** 2) / (2 * width ** 2)) / (math.sqrt(2 * math.pi) * width)
    return (width / math.pi) / (x ** 2 + width ** 2)


def _model(points: np.ndarray, energies: np.ndarray, weights: np.ndarray, width: float, shape: str) -> np.ndarray:
    used = energies < points.max() + 1.0
    return (_profile(points[:, None] - energies[used][None, :], width, shape)
            - _profile(-points[:, None] - energies[used][None, :], width, shape)) @ weights[used]


def _window(spectrum: list[tuple[float, float]], lowest: float) -> np.ndarray:
    points = np.array([(e, v) for e, v in spectrum if lowest - 0.5 <= e <= lowest + 3.0])
    if len(points) < 10:
        raise Fail(f"fewer than 10 spectrum samples between {lowest - 0.5:.2f} and {lowest + 3.0:.2f} eV")
    if len(points) > 400:
        points = points[:: math.ceil(len(points) / 400)]
    return points


def _reproduction(eh: list, eh_states: tuple, noeh: list, noeh_states: tuple) -> dict[str, Any]:
    """Fit width and shape on absorption_eh.dat against eigenvalues.dat; then the cosine of each
    spectrum against its states with that broadening, and the ratio of the two amplitudes."""
    e_eh, w_eh = eh_states
    e_no, w_no = noeh_states
    pe = _window(eh, float(e_eh.min()))
    pn = _window(noeh, float(e_no.min()))
    def fit(shape: str, widths: np.ndarray) -> tuple[float, float, str]:
        best = (-1.0, 0.0, shape)
        for width in widths:
            model = _model(pe[:, 0], e_eh, w_eh, width, shape)
            norm = np.linalg.norm(model) * np.linalg.norm(pe[:, 1])
            cosine = float(model @ pe[:, 1] / norm) if norm > 0 else 0.0
            if cosine > best[0]:
                best = (cosine, float(width), shape)
        return best
    coarse = max(fit(shape, np.geomspace(0.003, 1.0, 26)) for shape in ("gaussian", "lorentzian"))
    step = (1.0 / 0.003) ** (1 / 25)  # one coarse step of the 0.003-1.0 eV grid
    cos_eh, width, shape = max(coarse, fit(coarse[2], np.geomspace(coarse[1] / step, coarse[1] * step, 21)))
    m_eh = _model(pe[:, 0], e_eh, w_eh, width, shape)
    m_no = _model(pn[:, 0], e_no, w_no, width, shape)
    norm = np.linalg.norm(m_no) * np.linalg.norm(pn[:, 1])
    cos_no = float(m_no @ pn[:, 1] / norm) if norm > 0 else 0.0
    a_eh = float(m_eh @ pe[:, 1] / (m_eh @ m_eh)) if m_eh @ m_eh > 0 else 0.0
    a_no = float(m_no @ pn[:, 1] / (m_no @ m_no)) if m_no @ m_no > 0 else 0.0
    return {"width_ev": width, "shape": shape, "cosine_eh": cos_eh, "cosine_noeh": cos_no,
            "amplitude_ratio": a_eh / a_no if a_no else math.inf}


def bse_states(energies: np.ndarray, weights: np.ndarray, noeh: dict[str, np.ndarray],
               keywords: dict, full: bool, report: dict[str, Any]) -> None:
    """eigenvalues.dat's positive states against eigenvalues_noeh.dat's transitions."""
    count, transitions = len(energies), len(noeh["eig"])
    ratio = float(weights.sum() / noeh["weight"].sum()) if noeh["weight"].sum() > 0 else math.inf
    below = float(noeh["eig"].min() - energies.min())
    asked = int(float(keywords.get("number_eigenvalues", [0])[0]))
    mode = "full_bse" if full else ("tda" if count == transitions else ("partial" if count == asked else "none"))
    report["bse_states"] = {"states": count, "transitions": transitions, "dipole_sum_ratio": ratio,
                            "lowest_exciton_below_lowest_transition_ev": below, "mode": mode}
    if full:  # non-Hermitian: one positive state per transition, no sum rule (0.963 measured)
        if count != transitions:
            raise Fail(f"eigenvalues.dat: {count} positive full-BSE states for {transitions} transitions in "
                       "eigenvalues_noeh.dat (one per transition)")
    elif mode == "partial":  # the lowest number_eigenvalues states: as many as asked, at most the whole sum
        if ratio > 1.0 + DIPOLE_SUM_MATCH:
            raise Fail(f"eigenvalues.dat: the dipole sum of the lowest {count} states is {ratio:.6f} of all "
                       "transitions' (at most 1)")
    else:
        if count != transitions:
            raise Fail(f"eigenvalues.dat: {count} states for {transitions} transitions in eigenvalues_noeh.dat: "
                       "a fully diagonalised Tamm-Dancoff BSE lists one state per transition")
        if not abs(ratio - 1.0) <= DIPOLE_SUM_MATCH:
            raise Fail(f"eigenvalues.dat: the dipole sum is {ratio:.6f} of eigenvalues_noeh.dat's (the BSE "
                       f"eigenvectors are a unitary rotation of the transitions; tolerance {DIPOLE_SUM_MATCH})")
    if below < EXCITON_BELOW_MIN:
        raise Fail(f"eigenvalues.dat: the lowest state ({energies.min():.4f} eV) is not below the lowest transition "
                   f"({noeh['eig'].min():.4f} eV) by {EXCITON_BELOW_MIN} eV: no electron-hole attraction "
                   "(the no-eh states delivered as excitons?)")


def bse_gate(output: Path, decks: dict[str, str], sig: dict, keywords: dict,
             tables: dict[str, list[list[float]]], lda_dir: Path, report: dict[str, Any],
             settings: list[tuple[float, str]], deck: str = "", lda_cache: dict | None = None) -> tuple[tuple, tuple]:
    """The BSE gate; returns the excitation (energy, |dipole|^2) states of eigenvalues.dat (a
    full-BSE mirror branch skipped) and of eigenvalues_noeh.dat, which the spectra reproduce."""
    # eigenvalues.dat: non-negative excitation energies (a full-BSE mirror branch skipped)
    rows = tables["eigenvalues.dat"]
    if any(len(row) < 2 for row in rows):
        raise Fail("eigenvalues.dat: rows need an energy and |dipole|^2")
    energies = np.array([row[0] for row in rows])
    weights = np.array([row[1] for row in rows])
    declared = "full_bse" in keywords
    mirrored = report["full_bse_branch_skipped"] = _full_bse_branch(rows, energies, declared)
    if mirrored:
        energies, weights = energies[energies > 0], weights[energies > 0]
    if (energies < -NEGATIVE_TOLERANCE).any():
        raise Fail(f"eigenvalues.dat: {(energies < -NEGATIVE_TOLERANCE).sum()} negative excitation energies, the "
                   f"lowest {energies.min():.4f} eV: the BSE calculation is numerically broken")
    if (energies > 0).sum() < 2:
        raise Fail("eigenvalues.dat: fewer than two positive excitation energies")
    keep = energies > 0
    energies, weights = energies[keep], weights[keep]

    # eigenvalues_noeh.dat: its own transition energies
    noeh = _parse_noeh(output / "eigenvalues_noeh.dat")
    eig_dev = float(np.max(np.abs(noeh["eig"] - (noeh["ec"] - noeh["ev"]))))
    report["noeh_eig_minus_ec_ev_ev"] = eig_dev
    if eig_dev > NOEH_EIG_MATCH:
        raise Fail(f"eigenvalues_noeh.dat: eig differs from ec - ev by {eig_dev:.4f} eV")

    # the e-h states are a BSE solution over these transitions: one state per transition and the
    # dipole sum rule (Tamm-Dancoff, fully diagonalised), and the attraction lowers the lowest state
    full = declared and all(len(row) >= 6 for row in rows)   # full BSE: left and right dipoles
    bse_states(energies, weights, noeh, keywords, full, report)

    # The absorption's QP energies: eqp.dat and eqp_q.dat hold every ec/ev of eigenvalues_noeh.dat,
    # their mean-field energies are the LDA bands of the staged structure at their k-points, and
    # their corrections are this Sigma run's (interpolated, or a scissor equal to its Gamma correction).
    names = tuple(optical_bands(keywords))
    report["fine_grid_files"] = list(names)
    fine = _fine_qp(output, names)
    qp = np.sort(np.array([eqp for _, eqp in fine.values()]))
    levels = np.unique(np.concatenate([noeh["ec"], noeh["ev"]]))
    pos = np.clip(np.searchsorted(qp, levels), 1, len(qp) - 1)
    nearest = np.minimum(np.abs(qp[pos] - levels), np.abs(qp[pos - 1] - levels))
    missing = int((nearest > NOEH_QP_MATCH).sum())
    report["noeh_levels_not_in_eqp"] = missing
    if missing:
        raise Fail(f"eigenvalues_noeh.dat: {missing} of its {len(levels)} QP energies are in neither "
                   f"{' nor '.join(names)}")
    report["qp_source"] = optical_corrections(fine, keywords, sig, report, deck)
    report["fine_inputs"] = {}
    for name in names:
        grid = _full_grid(np.array(sorted({key[1] for key in fine if key[0] == name})))
        if not grid:
            raise Fail(f"{name}: expected a complete cubic fine grid")
        report["fine_inputs"][name] = wavefunction_inputs(decks, name, *grid)

    # one run: both eigenvalue files carry the same fine-grid volume in their headers
    volumes = report["header_volumes_bohr3"] = [_header_volume(output / "eigenvalues.dat"),
                                                _header_volume(output / "eigenvalues_noeh.dat")]
    if None in volumes or abs(volumes[0] - volumes[1]) > 1e-6 * abs(volumes[1]):
        raise Fail(f"eigenvalues.dat and eigenvalues_noeh.dat are not from one absorption run (header vol {volumes})")

    # the spectra are these states, broadened
    eh = _spectrum(tables["absorption_eh.dat"], "absorption_eh.dat")
    noeh_spectrum = _spectrum(tables["absorption_noeh.dat"], "absorption_noeh.dat")
    rep = report["reproduction"] = _reproduction(eh, (energies, weights), noeh_spectrum, (noeh["eig"], noeh["weight"]))
    if rep["cosine_eh"] < REPRODUCTION_MIN:
        raise Fail(f"absorption_eh.dat is not eigenvalues.dat broadened (cosine {rep['cosine_eh']:.3f} < {REPRODUCTION_MIN})")
    if "voigt_broadening" in keywords:
        # BerkeleyGW 4.0's no-eh spectrum with voigt_broadening is not the same profile over the
        # no-eh transitions (its best fit is a 1.26 eV Lorentzian); only absorption_eh.dat is reproduced.
        rep["noeh_reproduction"] = "raw replay only (voigt_broadening)"
    elif rep["cosine_noeh"] < REPRODUCTION_MIN:
        raise Fail(f"absorption_noeh.dat is not eigenvalues_noeh.dat broadened (cosine {rep['cosine_noeh']:.3f} < "
                   f"{REPRODUCTION_MIN})")
    if "voigt_broadening" not in keywords and not abs(rep["amplitude_ratio"] - 1.0) <= PREFACTOR_MATCH:
        raise Fail(f"absorption_eh.dat and absorption_noeh.dat have different prefactors (ratio "
                   f"{rep['amplitude_ratio']:.3f})")
    cache = lda_cache if lda_cache is not None else {}
    cache_key = (names, tuple(settings))
    if cache_key not in cache:
        lda_report = {}
        fine_grid_lda_gate(fine, decks, lda_dir, lda_report, settings)
        cache[cache_key] = lda_report
    report["fine_grid_lda"] = copy.deepcopy(cache[cache_key])
    return (energies, weights), (noeh["eig"], noeh["weight"])


def broadened(states: tuple[np.ndarray, np.ndarray], width: float) -> list[tuple[float, float]]:
    """States broadened with a Gaussian of this width on a 0.01 eV grid, 0-8 eV."""
    energies, weights = states
    return list(zip(STANDARD_GRID.tolist(), _model(STANDARD_GRID, energies, weights, width, "gaussian").tolist()))


# ---------------------------------------------------------------- the BSE rerun

# Keywords of a delivered kernel.inp / absorption.inp that change the BSE states and need no file the
# verifier lacks; the rest (I/O, HDF5, parallelisation, restarts, eigenvectors, the fine and shifted
# grids' symmetry flags, which follow the verifier's own full fine grid) is the verifier's own.
KERNEL_KEYWORDS = (
    "number_val_bands", "number_cond_bands", "screened_coulomb_cutoff", "bare_coulomb_cutoff",
    "screening_semiconductor", "screening_metal", "screening_graphene", "cell_box_truncation",
    "cell_wire_truncation", "cell_slab_truncation", "spherical_truncation", "coulomb_truncation_radius",
    "fermi_level", "fermi_level_absolute", "fermi_level_relative", "extended_kernel", "energy_loss",
    "die_outside_sphere", "ignore_outside_sphere", "dont_check_norms", "fullbz_replace",
)
ABSORPTION_KEYWORDS = (
    "number_val_bands_fine", "number_val_bands_coarse", "number_cond_bands_fine", "number_cond_bands_coarse",
    "lowest_occupied_band", "highest_occupied_band", "screening_semiconductor", "screening_metal",
    "screening_graphene", "cell_box_truncation", "cell_wire_truncation", "cell_slab_truncation",
    "spherical_truncation", "coulomb_truncation_radius", "fermi_level", "fermi_level_absolute",
    "fermi_level_relative", "evs", "ev0", "evdel", "ecs", "ec0", "ecdel", "cvfit", "regular_grid",
    "use_velocity", "use_momentum", "polarization", "avgpot", "degeneracy_check_override",
    "greedy_interpolation", "delaunay_interpolation", "kpt_interpolation_linear",
    "kpt_interpolation_exp_transform", "extended_kernel", "unrestricted_transformation",
    "zero_unrestricted_contribution", "zero_q0_element", "dont_check_norms", "fullbz_replace",
    "eqp_corrections", "eqp_co_corrections", "energy_resolution", "energy_resolution_sigma",
    "energy_resolution_gamma", "delta_frequency", "tda_bse", "full_bse", "full_bse_solver_sseig",
    "full_bse_solver_gvx", "full_bse_solver_elpa", "number_eigenvalues", "cell_average_cutoff",
    "lorentzian_broadening", "gaussian_broadening", "voigt_broadening", "diagonalization", "spin_triplet",
    "spin_singlet", "local_fields", "skip_interpolation", "kernel_scaling", "average_w",
)
# Absorption and kernel routes the verifier does not rerun: either they write no e-h states, or they
# read a file it does not rebuild.
ABSORPTION_NOT_RERUN = {
    "noeh_only": "noeh_only: no electron-hole kernel",
    "haydock": "Haydock writes no eigenvalues.dat",
    "lanczos": "Lanczos writes no eigenvalues.dat",
    "diagonalization_primme": "PRIMME is not built in this BerkeleyGW",
    "read_eigenvalues": "it reads its states from an earlier run's eigenvalues.dat",
    "read_bse_hamiltonian": "it reads a stored BSE Hamiltonian",
    "spline_scissors": "it reads spline_scissors.dat",
    "subsample_line": "it reads a subsampled kernel",
    "patched_sampling": "it reads a patch of the fine grid",
    "exciton_Q_shift": "a finite-Q exciton",
    "eqp_co_q_corrections": "it reads eqp_co_q.dat",
    "spinor": "a spinor calculation",
}
KERNEL_NOT_RERUN = {"exciton_Q_shift": "a finite-Q kernel", "patched_sampling_co": "a patch of the coarse grid"}
RERUN_WINDOW = 1.5                          # eV above the lowest state: the states compared one by one
RERUN_ENERGY_MATCH = 0.01                   # eV, per state in that window
RERUN_SPECTRUM_MATCH = 0.05                 # relative L2 distance of the 0.10 eV-broadened spectra


def _wfn_energies(tmp: Path) -> tuple[np.ndarray, np.ndarray]:
    """A pw.x run's k-points (crystal coordinates of the verifier's cell) and band energies (eV with
    BerkeleyGW's Rydberg, as pw2bgw hands them on), from its xml."""
    root = ElementTree.parse(tmp / "si.save" / "data-file-schema.xml").getroot()
    unit = VERIFIER_BASIS / (2 * math.pi / ALAT_BOHR)
    ks, energies = [], []
    for state in root.findall("./output/band_structure/ks_energies"):
        ks.append(np.array([float(v) for v in state.find("k_point").text.split()]) @ np.linalg.inv(unit))
        energies.append([float(v) * 2 * BGW_RYD_EV for v in state.find("eigenvalues").text.split()])
    return np.array(ks), np.array(energies)


def _full_grid(points: np.ndarray) -> tuple[int, tuple[float, float, float]] | None:
    """(n, offset in grid steps) when the k-points (crystal coordinates) are every point of one n x n x n
    grid shifted by a common offset, else None."""
    n = round(len(points) ** (1 / 3))
    if n < 1 or n ** 3 != len(points):
        return None
    scaled = points * n
    offset = scaled[0] - np.floor(scaled[0])
    offset[offset > 1 - 1e-6] = 0.0
    steps = scaled - offset
    if np.max(np.abs(steps - np.round(steps))) > 1e-3:
        return None
    if len({tuple(int(v) % n for v in row) for row in np.round(steps)}) != n ** 3:
        return None
    return n, tuple(float(round(v, 9)) for v in offset)


def _kpoint_block(points: np.ndarray) -> str:
    return "K_POINTS crystal\n%d\n" % len(points) + "".join(f"  {k[0]:.10f} {k[1]:.10f} {k[2]:.10f} 1.0\n" for k in points)


def _eqp_lines(kpoints: np.ndarray, energies: np.ndarray, corrections: list[dict[int, float]]) -> str:
    """A BerkeleyGW eqp file: the verifier's mean-field energies with the delivered corrections."""
    lines = []
    for k, mf, corr in zip(kpoints, energies, corrections):
        bands = sorted(b for b in corr if b <= len(mf))
        lines.append(f"  {k[0]:.9f}  {k[1]:.9f}  {k[2]:.9f}  {len(bands)}")
        lines += [f"  1  {b}  {mf[b - 1]:.9f}  {mf[b - 1] + corr[b]:.9f}" for b in bands]
    return "\n".join(lines) + "\n"


def _states(rows: list[list[float]], full_bse: bool) -> tuple[np.ndarray, np.ndarray]:
    energies = np.array([row[0] for row in rows])
    weights = np.array([row[1] for row in rows])
    if _full_bse_branch(rows, energies, full_bse):
        energies, weights = energies[energies > 0], weights[energies > 0]
    keep = energies > 0
    return energies[keep], weights[keep]


def rerun_comparison(delivered: tuple[np.ndarray, np.ndarray], verifier: tuple[np.ndarray, np.ndarray]) -> dict[str, Any]:
    """eigenvalues.dat against the verifier's rerun: every state within RERUN_WINDOW of the lowest, one by one
    in energy order, and the two spectra broadened with a PEAK_BROADENING Gaussian from the lowest state
    - 0.5 eV to 3 eV above it (relative L2 distance)."""
    (e_d, w_d), (e_v, w_v) = delivered, verifier
    result: dict[str, Any] = {"states": len(e_d), "verifier_states": len(e_v)}
    if len(e_d) != len(e_v) or not len(e_v):
        result["problem"] = f"eigenvalues.dat lists {len(e_d)} states, the verifier's rerun {len(e_v)}"
        return result
    order_d, order_v = np.argsort(e_d), np.argsort(e_v)
    low = float(min(e_d[order_d[0]], e_v[order_v[0]]))
    window = e_v[order_v] <= low + RERUN_WINDOW
    deviation = np.abs(e_d[order_d][window] - e_v[order_v][window])
    worst = int(np.argmax(deviation))
    points = np.arange(low - 0.5, low + 3.0 + 1e-9, 0.01)
    a = _model(points, e_d, w_d, PEAK_BROADENING, "gaussian")
    b = _model(points, e_v, w_v, PEAK_BROADENING, "gaussian")
    distance = float(np.linalg.norm(a - b) / np.linalg.norm(b)) if np.linalg.norm(b) > 0 else math.inf
    rows_d = [[e, w] for e, w in zip(e_d, w_d)]
    rows_v = [[e, w] for e, w in zip(e_v, w_v)]
    try:
        bright = (_first_bright_exciton(rows_d, "eigenvalues.dat"), _first_bright_exciton(rows_v, "rerun"))
        result["first_bright_exciton_ev"] = {"delivered": bright[0], "verifier": bright[1]}
    except Fail:
        pass
    result.update(states_compared=int(window.sum()), max_state_deviation_ev=float(deviation[worst]),
                  worst_state_ev={"delivered": float(e_d[order_d][window][worst]),
                                  "verifier": float(e_v[order_v][window][worst])},
                  spectrum_distance=distance)
    if deviation[worst] > RERUN_ENERGY_MATCH:
        result["problem"] = (f"state {worst + 1}: {e_d[order_d][window][worst]:.4f} eV in eigenvalues.dat, "
                             f"{e_v[order_v][window][worst]:.4f} eV in the verifier's rerun (tolerance {RERUN_ENERGY_MATCH} eV)")
    elif distance > RERUN_SPECTRUM_MATCH:
        result["problem"] = (f"the states broadened by {PEAK_BROADENING} eV differ from the verifier's rerun by "
                             f"{distance:.3f} (relative, tolerance {RERUN_SPECTRUM_MATCH})")
    return result


def compare_corrections(points: np.ndarray, corrections: list[dict], reference: dict, bands: range) -> float:
    """Compare shifts in the verifier's crystal basis, modulo reciprocal lattice vectors."""
    grid = _full_grid(points)
    if grid is None or len(reference) != len(points) or len(corrections) != len(points):
        raise Fail("interpolation does not cover the optical grid")
    size, offset = grid

    def index(point):
        steps = np.asarray(point) * size - offset
        if np.max(np.abs(steps - np.rint(steps))) > 1e-3:
            raise Fail("interpolation is on a different optical grid")
        return tuple(np.rint(steps).astype(int) % size)

    by_point = {index(point): block for point, block in reference.items()}
    worst = 0.0
    for point, shifts in zip(points, corrections):
        block = by_point.get(index(point), {})
        groups = []
        for band in bands:
            if (1, band) not in block or band not in shifts:
                raise Fail(f"missing optical band {band} at {point}")
            if not groups or abs(block[1, band][0] - block[1, groups[-1][0]][0]) > 1e-3:
                groups.append([])
            groups[-1].append(band)
        for group in groups:
            expected = sorted(block[1, band][1] - block[1, band][0] for band in group)
            received = sorted(shifts[band] for band in group)
            deviation = max(abs(actual - target) for actual, target in zip(received, expected))
            if not deviation <= QP_INTERP_MATCH:
                raise Fail(f"QP shift at {point}, bands {group}: {deviation:.5f} eV from independent interpolation")
            worst = max(worst, deviation)
    return worst


def compare_spectrum(rows: list, reference: list, name: str) -> dict:
    try:
        actual, expected = np.asarray(rows, float), np.asarray(reference, float)
    except ValueError as exc:
        raise Fail(f"{name}: inconsistent column counts") from exc
    if actual.shape != expected.shape or not np.allclose(actual[:, 0], expected[:, 0], rtol=0, atol=1e-7):
        raise Fail(f"{name}: columns or frequency grid differ from replay")
    result = {}
    for column in range(1, expected.shape[1]):
        target, values = expected[:, column], actual[:, column]
        norm = max(float(np.linalg.norm(target)), 1e-6)
        distance = float(np.linalg.norm(target - values) / norm)
        scale_error = abs(float(np.linalg.norm(values) - np.linalg.norm(target))) / norm
        peak_error = float(np.max(np.abs(values - target)) / max(np.max(np.abs(target)), 1e-6))
        result[str(column + 1)] = {"relative_l2": distance, "scale_error": scale_error, "peak_error": peak_error}
        if not (distance <= RERUN_SPECTRUM_MATCH and scale_error <= 0.02 and peak_error <= 0.10):
            raise Fail(f"{name}, column {column + 1}: replay errors L2={distance:.4g}, "
                       f"scale={scale_error:.4g}, peak={peak_error:.4g}")
    return result


def compare_direction(directory: Path, file: Path, full: bool, delivered: tuple, tables: dict) -> dict:
    suffix = file.stem.removeprefix("eigenvalues")
    try:
        states = _states(parse_numeric_table(file.read_bytes(), file.name), full)
    except (Fail, OSError, ValueError, IndexError) as exc:
        raise VerifierFault(f"unreadable replay states: {exc}") from exc
    result = rerun_comparison(delivered, states)
    result["direction_file"] = file.name
    if "problem" not in result:
        for kind in ("eh", "noeh"):
            name = f"absorption_{kind}.dat"
            replay = directory / f"absorption{suffix}_{kind}.dat"
            try:
                reference = parse_numeric_table(read_required(directory, replay.name), replay.name)
            except (Fail, OSError) as exc:
                raise VerifierFault(f"unreadable replay spectrum: {exc}") from exc
            try:
                result[name] = compare_spectrum(tables[name], reference, name)
            except Fail as exc:
                result["problem"] = str(exc)
                break
    return result


def replay_eqp(directory: Path, name: str) -> dict:
    try:
        return parse_eqp(read_required(directory, name), name)
    except (Fail, OSError) as exc:
        raise VerifierFault(f"unreadable independent {name}: {exc}") from exc


class BseRerun:
    """The verifier's own kernel and absorption runs for one eqp file: the Sigma recompute's SCF, coarse grid,
    WFN_inner and epsilon (kept from sigma_recompute_gate), a static epsilon at a delivered static epsilon
    deck's settings when Sigma's is frequency dependent, WFN_co on the full coarse grid when the kernel does not
    unfold it, WFN_fi and WFNq_fi at the k-points of the delivered eqp.dat and eqp_q.dat (the full fine grids
    BerkeleyGW writes there), and kernel and absorption runs at a delivered pair's kept keywords. Every run
    shares only the optical-stage budget."""

    def __init__(self, kept: dict[str, Any], decks: dict[str, str], sig: dict[str, Any], output: Path):
        self.run, self.entry, self.shift, self.n = kept["run"], kept["entry"], kept["shift"], kept["n"]
        self.targets, self.decks, self.sig, self.output = kept["targets"], decks, sig, output
        self.matrix = crystal_map(decks)
        self.cache: dict[tuple, Any] = {}

    def _dir(self, stem: str) -> Path:
        return self.run._dir(stem)

    def static_epsilon(self, kernel_name: str) -> tuple[Path, str]:
        """The epsilon the kernel reads, and the deck it ran at: Sigma's when static, else the static
        epsilon*.inp nearest the kernel deck (BerkeleyGW's kernel reads only a static epsmat)."""
        top = self.run.inner[1] if self.run.inner else VBM_BAND
        if (_value(self.entry["epsilon"], "frequency_dependence", 0.0) or 0.0) == 0 and self.entry["epsilon"]:
            return self.run._epsilon(self.entry, self.shift, top), self.entry["epsilon_inp"]
        static = []
        for name, text in self.decks.items():
            base = Path(name).name.lower()
            if base.endswith(".inp") and ("epsilon" in base or base.startswith("eps")) and not is_pw_input(text):
                lines = _deck_lines(text, EPSILON_RECOMPUTE_KEYWORDS)
                if (_value(lines, "frequency_dependence", 0.0) or 0.0) == 0:
                    static.append(((-_common_parts(kernel_name, name), len(Path(name).parts), name), name, lines))
        if not static:
            raise Fail("the kernel reads a static epsilon, and no delivered epsilon input is static")
        _, name, lines = min(static)
        entry = _with_band_defaults(dict(self.entry, epsilon=lines, epsilon_inp=name), self.decks, self.n, self.shift)
        return self.run._epsilon(entry, self.shift, top), name

    def coarse(self, unfold: bool, bands: int) -> tuple[Path, np.ndarray, np.ndarray]:
        """WFN_co: Sigma's WFN_inner on kgrid.x's irreducible list when the kernel unfolds it by symmetry, else
        an NSCF run on every point of the coarse grid; with its k-points and energies."""
        if unfold:
            path = self.run._inner(bands, self.run.inner[1] if self.run.inner else VBM_BAND)
        else:
            key = ("co", bands)
            if key not in self.cache:
                n = self.n
                points = np.array([(i / n, j / n, k / n) for i in range(n) for j in range(n) for k in range(n)])
                d = self._dir("wfnco")
                (d / "kpoints.txt").write_text(_kpoint_block(points))
                self.cache[key] = _recompute_nscf(d, self.run.scf, "nscf", self.run.pseudo_dir, self.run.setting[0],
                                                  d / "kpoints.txt", bands, n, (0.0, 0.0, 0.0), "")
            path = self.cache[key]
        return (path,) + _wfn_energies(path)

    def fine(self, name: str, bands: int) -> tuple[Path, np.ndarray, np.ndarray, list]:
        """WFN_fi (eqp.dat) or WFNq_fi (eqp_q.dat): an NSCF run at the delivered file's k-points, mapped onto
        the verifier's cell, with their energies and the delivered corrections."""
        key = ("fi", name, bands)
        if key not in self.cache:
            delivered = parse_eqp(read_required(self.output, name), name)
            ks = list(delivered)
            points = np.array(ks) @ self.matrix
            grid = _full_grid(points)
            if grid is None:
                raise Fail(f"{name}'s {len(ks)} k-points are not one full fine grid, which the verifier rebuilds")
            n, offset = grid
            d = self._dir("wfnfi")
            (d / "kpoints.txt").write_text(_kpoint_block(points))
            path = _recompute_nscf(d, self.run.scf, "nscf", self.run.pseudo_dir, self.run.setting[0], d / "kpoints.txt",
                                   bands, n, offset, "")
            listed, energies = _wfn_energies(path)
            if len(listed) != len(points) or np.max(np.abs(listed - points)) > 1e-6:
                raise RuntimeError(f"the verifier's pw.x reordered {name}'s k-points")
            corrections = [{b: eqp - emf for (spin, b), (emf, eqp) in delivered[k].items() if spin == 1} for k in ks]
            self.cache[key] = (path, points, energies, corrections)
        return self.cache[key]

    def eqp_co(self, kpoints: np.ndarray, energies: np.ndarray) -> str:
        """eqp_co.dat on WFN_co's k-points: the verifier's energies with the eqp file's corrections, each point
        taking those of the eqp k-point in its symmetry class."""
        classes: dict[tuple, tuple] = {}
        for q in self.run.grid:
            classes.setdefault(next(iter(_grid_classes(np.array([q]), self.n))), q)
        listed: dict[tuple, tuple] = {}
        direct = {}
        for k, q in self.targets.items():
            listed.setdefault(q, k)
            direct[tuple(np.rint(np.array(k) @ self.matrix * self.n).astype(int) % self.n)] = k
        corrections = []
        for c in kpoints:
            q = classes.get(next(iter(_grid_classes(np.array([np.round(c * self.n) / self.n]), self.n))))
            if q is None or q not in listed:
                raise Fail(f"eqp_co_corrections: {self.sig['file']} has no k-point equivalent to the coarse point {list(c)}")
            source = direct.get(tuple(np.rint(c * self.n).astype(int) % self.n), listed[q])
            corrections.append({b: eqp - emf for (spin, b), (emf, eqp) in self.sig["kpoints"][source].items()
                                if spin == 1})
        return _eqp_lines(kpoints, energies, corrections)

    def kernel(self, name: str, lines: list[str], unfold: bool, bands: int) -> Path:
        eps, _ = self.static_epsilon(name)
        key = ("kernel", eps, kernel_settings_key(lines), unfold, bands)
        if key not in self.cache:
            wfn_co = self.coarse(unfold, bands)[0]
            d = self._dir("kernel")
            (d / "WFN_co").symlink_to(wfn_co / "WFN")
            for f in ("eps0mat", "epsmat"):
                if (eps / f).exists():
                    (d / f).symlink_to(eps / f)
            flag = "use_symmetries_coarse_grid" if unfold else "no_symmetries_coarse_grid"
            (d / "kernel.inp").write_text("\n".join(lines + [flag]) + "\n")
            _run_tool(d, "kernel", _mpi([str(BGW_BIN / "kernel.cplx.x")], VERIFIER_RANKS), time_left())
            self.cache[key] = d
        return self.cache[key]

    def external_interpolation(self, fine: tuple, used: range, unfold: bool) -> dict:
        """Rebuild the externally supplied shifts before allowing absorption to read them."""
        problems = []
        minimum = (max(1, CBM_BAND - used.start), max(1, used.stop - CBM_BAND))
        candidates = _inteqp_bands(self.decks, minimum, optical=True)
        for valence, conduction, scheme in candidates:
            work = self._dir("fine_inteqp")
            try:
                coarse, points, energies = self.coarse(unfold, VBM_BAND + conduction + 2)
                (work / "WFN_co").symlink_to(coarse / "WFN")
                (work / "WFN_fi").symlink_to(fine[0] / "WFN")
                (work / "eqp_co.dat").write_text(self.eqp_co(points, energies))
                symmetry = "use_symmetries_coarse_grid" if unfold else "no_symmetries_coarse_grid"
                (work / "inteqp.inp").write_text(
                    f"number_val_bands_coarse {valence}\nnumber_cond_bands_coarse {conduction}\n"
                    f"number_val_bands_fine {minimum[0]}\nnumber_cond_bands_fine {minimum[1]}\n"
                    f"{symmetry}\nno_symmetries_fine_grid\ndegeneracy_check_override\n" + "\n".join(scheme) + "\n")
                _run_tool(work, "inteqp", [str(BGW_BIN / "inteqp.cplx.x")], time_left())
                reference = replay_eqp(work, "eqp.dat")
                error = compare_corrections(fine[1], fine[3], reference, used)
                return {"max_error_ev": error, "coarse_bands": [valence, conduction], "scheme": list(scheme)}
            except (Fail, InputRejected) as exc:
                problems.append(str(exc)[-300:])
        raise Fail("external optical interpolation: " + ("; ".join(problems[:3]) or "no compatible interpolation input"))

    def absorption(self, lines: list[str], kernel_dir: Path, unfold: bool, bands: int, attempt: dict) -> Path:
        words = {line.split()[0] for line in lines}
        if len(words & {"use_velocity", "use_momentum"}) != 1:
            raise Fail("absorption replay needs use_velocity or use_momentum")
        velocity = "use_velocity" in words
        nc_fine = int(_value(lines, "number_cond_bands_fine", 0) or 0)
        wfn_co, co_points, co_energies = self.coarse(unfold, bands)
        fi = self.fine("eqp.dat", VBM_BAND + nc_fine + 2)
        fq = self.fine("eqp_q.dat", VBM_BAND + 2) if velocity else None
        grids = {"eqp.dat": fi, "eqp_q.dat": fq}
        required = optical_bands(bgw_keywords("\n".join(lines)))
        if attempt["qp_source"] == "external interpolation":
            for file, used in required.items():
                attempt[file] = self.external_interpolation(grids[file], used, unfold)
        if attempt["qp_source"] == "declared scissor":
            potential = _value(lines, "avgpot", 0.0) if "eqp_corrections" not in words else 0.0
            for file, used in required.items():
                error = replay_scissor(grids[file], used, attempt["scissor"]["parameters"], potential)
                attempt[file] = {"max_error_ev": error}
        d = self._dir("absorption")
        (d / "WFN_co").symlink_to(wfn_co / "WFN")
        (d / "WFN_fi").symlink_to(fi[0] / "WFN")
        if fq is not None:
            (d / "WFNq_fi").symlink_to(fq[0] / "WFN")
        for f in ("eps0mat", "epsmat", "bsedmat", "bsexmat", "bsemat.h5"):
            if (kernel_dir / f).exists():
                (d / f).symlink_to((kernel_dir / f).resolve())
        if "eqp_co_corrections" in words:
            (d / "eqp_co.dat").write_text(self.eqp_co(co_points, co_energies))
        if "eqp_corrections" in words:
            (d / "eqp.dat").write_text(_eqp_lines(fi[1], fi[2], fi[3]))
            if fq is not None:
                (d / "eqp_q.dat").write_text(_eqp_lines(fq[1], fq[2], fq[3]))
        flags = ["use_symmetries_coarse_grid" if unfold else "no_symmetries_coarse_grid", "no_symmetries_fine_grid",
                 "no_symmetries_shifted_grid"]
        (d / "absorption.inp").write_text("\n".join(lines + flags) + "\n")
        try:
            _run_tool(d, "absorption", _mpi([str(BGW_BIN / "absorption.cplx.x")], VERIFIER_RANKS), time_left())
        except InputRejected as exc:
            # BerkeleyGW checks degeneracy only against the bands its WFN files hold, and the verifier's hold more
            if "degenera" not in str(exc).lower() or "degeneracy_check_override" in words:
                raise
            (d / "absorption.inp").write_text("\n".join(lines + flags + ["degeneracy_check_override"]) + "\n")
            _run_tool(d, "absorption", _mpi([str(BGW_BIN / "absorption.cplx.x")], VERIFIER_RANKS), time_left())
        if "eqp_co_corrections" in words:
            for file, used in required.items():
                reference = replay_eqp(d, file)
                error = compare_corrections(grids[file][1], grids[file][3], reference, used)
                attempt[file] = {"max_error_ev": error}
        return d


BSE_COUNT_KEYWORDS = ("number_val_bands", "number_cond_bands", "number_val_bands_coarse", "number_cond_bands_coarse",
                      "number_val_bands_fine", "number_cond_bands_fine", "number_eigenvalues")


def kernel_settings_key(lines: list[str]) -> tuple:
    """Normalize independent scalars; retain order for flags whose last setting wins."""
    scalars, ordered = {}, []
    independent = {"number_val_bands", "number_cond_bands", "screened_coulomb_cutoff", "bare_coulomb_cutoff"}
    for line in lines:
        word, *values = line.lower().split()
        if word in independent and len(values) == 1:
            scalars[word] = _qe_number(values[0])
        else:
            ordered.append((word, tuple(values)))
    return tuple(sorted(scalars.items())), tuple(ordered)


def coarse_symmetry(text: str) -> bool:
    """BerkeleyGW's default is no unfolding; the last explicit flag wins."""
    unfold = False
    for word in bgw_keywords(text):
        if word in ("use_symmetries_coarse_grid", "no_symmetries_coarse_grid"):
            unfold = word == "use_symmetries_coarse_grid"
    return unfold


def _bad_count(lines: list[str]) -> str | None:
    """A band or state count of a kernel or absorption input that is not a whole number of at least 1."""
    for line in lines:
        word, *args = line.split()
        if word in BSE_COUNT_KEYWORDS:
            try:
                value = float(args[0])
            except (IndexError, ValueError):
                return f"{word} {' '.join(args)} is not a count"
            if not math.isfinite(value) or value != int(value) or value < 1:
                return f"{word} {args[0]} is not a whole count"
    return None


def _candidate_decks(decks: dict, kind: str, excluded: dict, allowed: tuple, skipped: list) -> dict:
    candidates = {}
    for name, text in named_decks(decks, kind).items():
        words = bgw_keywords(text)
        lines = _deck_lines(text, allowed)
        why = next((reason for word, reason in excluded.items() if word.lower() in words), None)
        if "kernel_scaling" in words:
            try:
                scaling = float(words["kernel_scaling"][0])
            except (ValueError, IndexError):
                scaling = math.nan
            if not abs(scaling - 1.0) <= 1e-9:
                why = "the production kernel must be unscaled"
        why = why or _bad_count(lines)
        if why:
            skipped.append(f"{name}: {why}")
        else:
            candidates[name] = lines
    return candidates


def _rerun_pairs(decks: dict[str, str], states: int, transitions: int, skipped: list[str]) -> list[tuple]:
    """Rank candidate pairs without excluding other directories or implicit diagonalization."""
    kernels = _candidate_decks(decks, "kernel", KERNEL_NOT_RERUN, KERNEL_KEYWORDS, skipped)
    absorptions = _candidate_decks(decks, "absorption", ABSORPTION_NOT_RERUN, ABSORPTION_KEYWORDS, skipped)
    pairs = []
    for name, lines in absorptions.items():
        lines = ["diagonalization"] + [line for line in lines if line != "diagonalization"]
        asked = _value(lines, "number_eigenvalues")
        fits = states == (int(asked) if asked else transitions)
        for kernel, kernel_lines in kernels.items():
            mismatch = any(_value(kernel_lines, key) != _value(lines, key + "_coarse")
                           for key in ("number_val_bands", "number_cond_bands"))
            rank = (not fits, mismatch, len(Path(name).parts), -_common_parts(name, kernel), name, kernel)
            pairs.append((rank, name, lines, kernel, kernel_lines))
    return [p[1:] for p in sorted(pairs, key=lambda p: p[0])]


def dense_consistency(n, lines, kernel_lines, checks):
    """Bound the quadratic kernel cost only where both spectra have independent checks."""
    if n < DENSE_GRID or checks.get("bse_states", {}).get("mode") != "tda":
        return False
    if any(line.split()[0] in {"full_bse", "voigt_broadening"} for line in lines):
        return False
    for key in ("number_val_bands", "number_cond_bands"):
        count = _value(kernel_lines, key)
        if not count or count != _value(lines, key + "_coarse"):
            raise Fail(f"{key} must agree in the production kernel and absorption inputs")
    return True


def bse_rerun_gate(output: Path, decks: dict[str, str], sig: dict[str, Any], kept: dict[str, Any] | None,
                   tables: dict, lda_dir: Path, settings: list, report: dict) -> tuple:
    """Check dense TDA results by reconstruction when eligible. Otherwise compare
    the states and both spectra to independent kernel and absorption runs."""
    skipped: list[str] = []
    pairs = _rerun_pairs(decks, sum(row[0] > 0 for row in tables["eigenvalues.dat"]),
                         len(tables["eigenvalues_noeh.dat"]), skipped)
    rep = report["bse_rerun"] = {"skipped": skipped, "attempts": []}
    if not pairs:
        raise Fail("BSE rerun: no delivered kernel and absorption input to rerun (" + "; ".join(skipped[:3]) + ")")
    if kept is None:
        raise VerifierFault("BSE rerun: the Sigma recompute kept no run for this eqp file")
    rerun = BseRerun(kept, decks, sig, output)
    problems = []
    faults = []
    checks = {}
    lda_cache = {}
    for name, lines, kernel_name, kernel_lines in pairs:
        attempt: dict[str, Any] = {"absorption_inp": name, "kernel_inp": kernel_name, "absorption_keywords": lines,
                                   "kernel_keywords": kernel_lines}
        rep["attempts"].append(attempt)
        unfold = coarse_symmetry(decks[kernel_name])
        nc = max(int(_value(kernel_lines, "number_cond_bands", 0) or 0),
                 int(_value(lines, "number_cond_bands_coarse", 0) or 0))
        full = "full_bse" in {line.split()[0] for line in lines}
        t0 = time.monotonic()
        try:
            if name not in checks:
                precheck = {}
                try:
                    states = bse_gate(output, decks, sig, bgw_keywords("\n".join(lines)), tables, lda_dir,
                                      precheck, settings, decks[name], lda_cache)
                except Fail as exc:
                    precheck["problem"] = str(exc)
                    states = None
                checks[name] = (states, precheck)
            states, precheck = checks[name]
            attempt.update(precheck)
            attempt["precheck_seconds"] = round(time.monotonic() - t0, 1)
            if states is None:
                raise Fail(precheck["problem"])
            if time_left() <= 0:
                raise ReplayLimit("optical reproduction budget exhausted")
            if dense_consistency(kept.get("n", 0), lines, kernel_lines, precheck):
                attempt["method"] = "dense_grid_consistency"
                report.update(precheck)
                return states
            attempt["method"] = "full_replay"
            kernel_started = time.monotonic()
            try:
                kernel_dir = rerun.kernel(kernel_name, kernel_lines, unfold, VBM_BAND + nc + 2)
            finally:
                attempt["kernel_seconds"] = round(time.monotonic() - kernel_started, 1)
            absorption_started = time.monotonic()
            try:
                directory = rerun.absorption(lines, kernel_dir, unfold, VBM_BAND + nc + 2, attempt)
            finally:
                attempt["absorption_seconds"] = round(time.monotonic() - absorption_started, 1)
            files = [file for file in sorted(directory.glob("eigenvalues*.dat"))
                     if re.fullmatch(r"eigenvalues(?:_b\d+)?\.dat", file.name)]
            if not files:
                raise VerifierFault("replay wrote no interacting eigenvalues")
            directions = [compare_direction(directory, file, full, states[0], tables) for file in files]
            attempt.update(min(directions, key=lambda result: ("problem" in result,
                                                                result.get("max_state_deviation_ev", math.inf))))
        except Fail as exc:
            attempt["problem"] = str(exc)
        except subprocess.TimeoutExpired as exc:
            attempt["verification_error"] = timeout_problem(exc)
        except InputRejected as exc:
            attempt["problem"] = f"BerkeleyGW did not run with these settings: {_bgw_error(exc)}"
        except (VerifierFault, RuntimeError) as exc:
            attempt["verification_error"] = str(exc)
        finally:
            attempt["seconds"] = round(time.monotonic() - t0, 1)
        if "verification_error" in attempt:
            faults.append(f"{name} with {kernel_name}: {attempt['verification_error']}")
            continue
        if "problem" not in attempt:
            report.update(precheck)
            return states
        problems.append(f"{name} with {kernel_name}: {attempt['problem']}")
    if faults:
        raise VerifierFault("BSE replay incomplete: " + "; ".join(faults))
    raise Fail("BSE rerun: " + "; ".join(problems))


# ---------------------------------------------------------------- the score

def _parts(output: Path, assets: Path, decks: dict[str, str], valid: list[dict[str, Any]], rows: list,
           tables: dict[str, list[list[float]]], settings: list[tuple[float, str]], setting: tuple[float, str] | None,
           band_failure: Fail | ReplayLimit | VerifierFault | None, reference_gamma: dict[str, Any], kept: dict[str, Any],
           report: dict[str, Any], budget: ReplayBudget | None = None, *,
           optical_ready: bool = True) -> tuple[bool, bool, tuple | None, tuple | None]:
    """The band and exciton parts after the chain gate: each needs one eqp file, with its own log, through the
    chain gate and all of that part's gates. Returns (band, exciton, e-h states, no-eh states)."""
    band = exciton = False
    budget = budget or ReplayBudget(report)
    verification_errors = report.setdefault("verification_errors", {})
    eh_states = noeh_states = None
    errors = []
    for sig in valid:
        try:
            if band_failure is not None:
                raise band_failure
            sub = report["band_gate"].setdefault("per_eqp_file", {}).setdefault(sig["file"], {})
            passing = sigma_gamma([sig], None, rows, reference_gamma, COARSE_GRIDS)
            gridded = sigma_grid_gate(passing, decks, sub)
            with budget.stage("band"):
                qp_interpolation_gate(gridded, rows, decks, assets / "verifier", sub, setting)
            report["band_gate"]["eqp_file"] = sig["file"]
            band = True
            verification_errors.pop("band", None)
            break
        except VerifierFault as exc:
            verification_errors["band"] = str(exc)
        except (Fail, ReplayLimit) as exc:
            errors.append(f"{sig['file']}: {exc}" if len(valid) > 1 and exc is not band_failure else str(exc))
            if exc is band_failure:
                break
    if not band and errors:
        report["failures"].append("band gate: " + " || ".join(errors))
    # the band table's own setting first, if it matched one
    ordered = ([setting] if setting else []) + [x for x in settings if x != setting]
    errors = []
    for sig in (valid if optical_ready else []):
        try:
            sub = report["bse_gate"].setdefault("per_eqp_file", {}).setdefault(sig["file"], {})
            with budget.stage("optical"):
                eh_states, noeh_states = bse_rerun_gate(output, decks, sig, kept.get(sig["file"]), tables,
                                                       assets / "verifier", ordered, sub)
            report["bse_gate"]["eqp_file"] = sig["file"]
            exciton = True
            verification_errors.pop("exciton", None)
            break
        except VerifierFault as exc:
            verification_errors["exciton"] = str(exc)
        except (Fail, ReplayLimit) as exc:
            errors.append(f"{sig['file']}: {exc}" if len(valid) > 1 else str(exc))
    if not exciton and errors:
        report["failures"].append("BSE gate: " + " || ".join(errors))
    for part, passed in (("band", band), ("exciton", exciton)):
        if part in report.get("invalid_tables", {}):
            continue
        if not passed and report["chain"].get("unverified_eqp"):
            verification_errors.setdefault(part, "Other Sigma candidates remain unverified")
    return band, exciton, eh_states, noeh_states


def score(output: Path, assets: Path) -> tuple[float, dict[str, Any]]:
    """Reward and report for the deliverables in `output`."""
    report: dict[str, Any] = {"failures": [], "chain": {}, "band_gate": {}, "bse_gate": {}}
    budget = ReplayBudget(report)
    kept: dict[str, Any] = {}
    try:
        return _score(output, assets, report, budget, kept)
    finally:
        for run in kept.values():
            run["stack"].close()


def _score(output: Path, assets: Path, report: dict, budget: ReplayBudget, kept: dict) -> tuple[float, dict]:
    values = dict.fromkeys(WEIGHTS, 0.0)
    report["plot_dimensions"] = {}
    report["invalid_tables"] = invalid = {}
    for name in PNG_FILES:
        try:
            report["plot_dimensions"][name] = check_png(output, name)
        except Fail as exc:
            report["failures"].append(f"plot {name}: {exc}")
    rows, tables, metrics = [], {}, {}
    try:
        data = read_required(output, "bandstructure.dat")
        parse_numeric_table(data, "bandstructure.dat")
        rows = parse_band_table(data, "bandstructure.dat")
        metrics = band_metrics(rows)
    except Fail as exc:
        invalid["band"] = str(exc)
        report["failures"].append(f"band tables: {exc}")
    try:
        tables = {name: parse_numeric_table(read_required(output, name), name)
                  for name in NUMERIC_FILES if name != "bandstructure.dat"}
        bright = _first_bright_exciton(tables["eigenvalues.dat"], "eigenvalues.dat")
        eh = _spectrum(tables["absorption_eh.dat"], "absorption_eh.dat")
        noeh = _spectrum(tables["absorption_noeh.dat"], "absorption_noeh.dat")
        e1, e2 = _strongest_peak(eh, 3.00, 3.85), _strongest_peak(eh, 3.85, 4.70)
        noeh_e1 = _strongest_peak(noeh, 3.00, 3.95)
        redshift = noeh_e1[0] - e1[0]
        enhancement = e1[1] / max(noeh_e1[1], 1e-12)
        metrics.update(first_bright_exciton_ev=bright, e1_peak_ev=e1[0], e2_peak_ev=e2[0],
                       e1_redshift_ev=redshift, e1_enhancement_ratio=enhancement)
    except Fail as exc:
        invalid["exciton"] = str(exc)
        report["failures"].append(f"optical tables: {exc}")
    report["metrics"] = metrics
    if len(invalid) == 2:
        return _finish(values, report, band=False, exciton=False)

    chain = band = exciton = False
    setting = None
    reference_gamma = load_gamma_reference(assets / "verifier" / "gamma_x_vxc.json")
    try:
        decks = inputs_gate(output / "inputs")
        settings = scf_settings(decks)
        valid = sigma_gamma(sigma_chain(output, report["chain"]), None, None, reference_gamma, COARSE_GRIDS)
        chain = True
    except Fail as exc:
        report["failures"].append(f"chain gate: {exc}")
    band_failure = Fail(invalid["band"]) if "band" in invalid else None
    if chain and band_failure is None:
        try:
            with budget.stage("band"):
                setting = dft_gate(rows, metrics, assets / "verifier", report["band_gate"], settings)
        except (Fail, ReplayLimit, VerifierFault) as exc:
            band_failure = exc
    if chain:
        try:
            # Sigma recomputed by the verifier at the delivery's own settings (the band table's matched
            # SCF setting, else the first delivered one): both parts rest on it
            with budget.stage("sigma"):
                valid = sigma_recompute_gate(valid, decks, assets / "verifier", report["chain"], setting or settings[0],
                                             keep=kept)
        except (Fail, ReplayLimit) as exc:
            report["failures"].append(f"chain gate: {exc}")
            chain = False
        except VerifierFault as exc:
            report["verification_errors"] = {k: str(exc) for k in ("band", "exciton") if k not in invalid}
            chain = False
    if chain:
        band, exciton, eh_states, noeh_states = _parts(output, assets, decks, valid, rows, tables, settings, setting,
                                                       band_failure, reference_gamma, kept, report, budget,
                                                       optical_ready="exciton" not in invalid)
    if "exciton" not in invalid:
        peaks_eh = eh
    if exciton:
        # the spectral components on the delivered states: peak positions and heights at a resolving
        # 0.10 eV Gaussian, the shape at the hidden spectrum's 0.15 eV
        peaks_eh, peaks_noeh = broadened(eh_states, PEAK_BROADENING), broadened(noeh_states, PEAK_BROADENING)
        eh = broadened(eh_states, STANDARD_BROADENING)
        e1, e2 = _strongest_peak(peaks_eh, 3.00, 3.85), _strongest_peak(peaks_eh, 3.85, 4.70)
        noeh_e1 = _strongest_peak(peaks_noeh, 3.00, 3.95)
        redshift = noeh_e1[0] - e1[0]
        enhancement = e1[1] / max(noeh_e1[1], 1e-12)
        report["metrics_rebuilt"] = {
            "peak_broadening_ev": PEAK_BROADENING, "shape_broadening_ev": STANDARD_BROADENING,
            "e1_peak_ev": e1[0], "e2_peak_ev": e2[0], "e1_redshift_ev": redshift, "e1_enhancement_ratio": enhancement}

    if "band" not in invalid:
        values["dft_gap"] = interval_score(metrics["dft_gap_ev"], 0.50, 0.70, 0.20)
        values["gw_gap"] = interval_score(metrics["gw_gap_ev"], *GW_GAP_WINDOW, 0.25)
        values["band_edge_topology"] = topology_score(metrics)
        values["gap_opening"] = interval_score(metrics["gw_gap_ev"] - metrics["dft_gap_ev"], 0.35, 1.00, 0.35)
    if "exciton" not in invalid:
        reference = _spectrum(parse_numeric_table((assets / "reference" / "absorption_eh.dat").read_bytes(),
                                                  "reference/absorption_eh.dat"), "reference")
        values["first_bright_exciton"] = interval_score(bright, 3.20, 3.35, 0.25)
        # a window without a local maximum has no E1/E2 peak: no credit for its edge sample
        values["e1_peak"] = interval_score(e1[0], 3.30, 3.60, 0.30) if _has_interior_peak(peaks_eh, 3.00, 3.85) else 0.0
        values["e2_peak"] = interval_score(e2[0], 4.00, 4.40, 0.40) if _has_interior_peak(peaks_eh, 3.85, 4.70) else 0.0
        values["electron_hole_effect"] = 0.5 * interval_score(redshift, 0.03, 0.60, 0.20) + \
            0.5 * min(1.0, max(0.0, (enhancement - 0.80) / 0.40))
        values["spectrum_shape"] = _spectral_similarity(eh, reference, low=2.50, high=6.00,
                                                         report=report.get("metrics_rebuilt", metrics))
    return _finish(values, report, band=band, exciton=exciton)


def _finish(values: dict[str, float], report: dict[str, Any], *, band: bool, exciton: bool) -> tuple[float, dict[str, Any]]:
    counted = {name: (band if name in BAND_PARTS else exciton) for name in WEIGHTS}
    report["parts_passed"] = {"band": band, "exciton": exciton}
    report["components"] = {
        name: {"value": round(max(0.0, min(1.0, values[name])), 6), "weight": WEIGHTS[name], "counted": counted[name]}
        for name in WEIGHTS
    }
    reward = 0.0
    for part, plot in (("band", "bandstructure_inteqp.png"), ("exciton", "absorption.png")):
        earned = sum(WEIGHTS[name] * max(0.0, min(1.0, values[name])) for name in WEIGHTS
                     if counted[name] and (name in BAND_PARTS) == (part == "band"))
        deduction = 0.05 * earned if "plot_dimensions" in report and plot not in report["plot_dimensions"] else 0.0
        report.setdefault("plot_deductions", {})[plot] = round(deduction, 8)
        reward += earned - deduction
    errors = report.get("verification_errors", {})
    report["parts_status"] = {part: "passed" if passed else "unverified" if part in errors else "failed"
                              for part, passed in (("band", band), ("exciton", exciton))}
    if errors:
        report["verification_status"] = "incomplete"
        report["verified_subtotal"] = reward
        report["parts_passed"].update({part: None for part in errors})
        raise VerificationIncomplete(report)
    report["verification_status"] = "complete"
    report["weighted_score"] = reward
    return round(max(0.0, min(1.0, reward)), 6), report
