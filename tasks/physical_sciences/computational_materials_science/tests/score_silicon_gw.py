"""Score the silicon GW deliverables: v1.1's continuous score behind evidence gates.

v1.1 (tasks/physical_sciences/_shared/materials_science/_common.py, `_score_silicon_gw`) scored
only numbers in bandstructure.dat and eqp.dat: DFT gap 0.25, GW gap 0.35, band-edge positions
0.20, gap opening 0.10, eqp plausibility 0.10. Nothing tied them to a calculation: two typed
rows with textbook gaps, a real LDA run with a literature scissor in place of epsilon and
sigma, and an honest run shifted into the window all scored 1.0. The instruction now asks for
inteqp's own tables, unchanged, and the Sigma files behind them; the gates are in
silicon_gates.py (shared with silicon_bse_absorption), each tolerance stated there.

Every part needs bandstructure.dat (inteqp's table, at least seven numeric columns, band in
column 2), eqp.dat (BerkeleyGW's eqp format) and bandstructure_inteqp.png (decodes, not a
single colour); v1.1 zeroed the whole score when any of them was missing or unreadable.

- The DFT components (DFT gap 0.25 and the mean-field band edges 0.10) count when the DFT gate
  passes: the table is a path through Gamma and X and its mean-field bands are the LDA bands of
  the staged structure (within 0.15 eV of the verifier's at 25 Ry, a converged mean field, and
  within 0.03 eV of the verifier's at one of the agent's own SCF settings, so they cannot be moved together
  with the QP energies).
- The GW components (GW gap 0.35, the quasiparticle band edges 0.10, gap opening 0.10 and eqp
  plausibility 0.10) count when the DFT gate and the Sigma gate pass: Sigma's eqp file and sigma_hp log are a real Sigma run
  (identities, bare exchange X and Vxc at Gamma, X for one of the coarse grids 4x4x4 to 6x6x6
  the instruction allows), inteqp's tables carry its correction at Gamma, Sigma's k-points are a
  coarse grid inteqp can interpolate from (silicon_gates.sigma_grid_gate: an unshifted grid of at
  least 2x2x2 with every symmetry-inequivalent point listed; a Gamma-only Sigma keeps only the DFT
  part, with that reason), and bandstructure.dat's corrections at every k-point are the
  verifier's own inteqp interpolation of the eqp file (silicon_gates.qp_interpolation_gate:
  off-Gamma edits that move the GW gap by -0.15 and -0.20 eV with genuine Sigma files keep only
  the DFT part); and the verifier's own epsilon and Sigma, run with the delivered epsilon.inp and
  sigma.inp settings, reproduce SX-X, CH and the QP corrections at every eqp k-point within
  0.03 eV (silicon_gates.sigma_recompute_gate: correlation made up or edited after a real run
  keeps only the DFT part), on a coarse grid no denser than the instruction's 6x6x6 (max_grid: a
  7x7x7 run, whose X at Gamma passes as 6x6x6, keeps only the DFT part); output/silicon/inputs/ holds a Sigma input and a pw.x input; eqp.dat is the
  eqp.dat of the inteqp run that wrote bandstructure.dat (silicon_gates.inteqp_eqp_gate: Sigma's
  eqp1.dat delivered as eqp.dat keeps only the DFT part). One eqp file, with its own log, must pass
  every one of these checks: a forged eqp file delivered beside a genuine eqp0_run.dat and its log
  keeps the DFT part. One time budget (silicon_gates.RECOMPUTE_BUDGET) covers the Sigma checks of
  every eqp file: fifteen copies of a forged eqp file end at the DFT part within the verifier's limit.
  Every recompute run stops at silicon_gates.RECOMPUTE_BOUND, the 150 minutes the instruction states
  for the verifier's epsilon and Sigma runs on 4 CPUs; a run cut off there fails the Sigma gate.

Score after the gates, v1.1's components and weights with two changes:
- GW gap full credit 1.00-1.40 eV (v1.1: 1.00-1.30, shoulder 0.25 kept). BerkeleyGW's
  documented static remainder (exact_static_ch 1) gives 1.28-1.34 eV for honest runs at these
  settings (1.327 eV at 25 Ry, 1.314 at 35 Ry; v1.1 runs 1.279-1.338) against 1.16-1.21 without
  it; v1.1 scored every such run 0.946-0.981. exact_static_ch 1 with inteqp on eqp0.dat, an
  over-corrected combination the instruction does not rule out, gives 1.539 eV and scores 0.80
  (esc1_eqp0; v1.1 about 0.66).
- Band-edge positions (v1.1's 0.20 over four terms, VBM and CBM of the E(MF) and of the E(QP)
  column): the two E(QP) terms are GW components, counted only with the Sigma gate (v1.1 gave
  0.10 for them to a table whose Sigma run failed); the CBM must lie 0.70-0.95 of the way from
  Gamma to X (topology_score).
DFT gap 0.50-0.70 eV (shoulder 0.20), gap opening 0.35-1.00 eV (0.35) and the eqp plausibility
(median |E_QP - E_MF| of eqp.dat in 0.05-2.5 eV, half; the fraction within 5 eV, half) are
v1.1's.

What the gates cannot see: Sigma input keywords outside the recompute's kept list
(silicon_gates.py, "Not reproduced"). Convergence is
not scored as such (v1.1 did not either), but the gates assume a wavefunction cutoff of about
12 Ry or more: at 10 Ry the LDA bands are 0.292 eV and X at Gamma 0.13 eV off the verifier's and
the run scores 0 (honest_10ry_cutoff); 12 Ry passes with 0.120 and 0.056 eV. Not scored, as in
v1.1: the plot beyond decoding and not being a single colour, and any notes or summary files of
the agent's own (only the declared deliverables are collected).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from silicon_gates import (
    RECOMPUTE_BUDGET,
    Fail,
    band_metrics,
    check_png,
    decks as read_decks,
    dft_gate,
    inputs_gate,
    inteqp_eqp_gate,
    interval_score,
    load_gamma_reference,
    parse_band_table,
    parse_eqp,
    qp_interpolation_gate,
    read_required,
    scf_settings,
    sigma_chain,
    sigma_gamma,
    sigma_grid_gate,
    sigma_recompute_gate,
    topology_score,
)

BAND_FILE, EQP_FILE, PNG_FILE = "bandstructure.dat", "eqp.dat", "bandstructure_inteqp.png"
WEIGHTS = {"dft_gap": 0.25, "dft_band_edges": 0.10,
           "gw_gap": 0.35, "gw_band_edges": 0.10, "gap_opening": 0.10, "eqp_plausibility": 0.10}
DFT_PARTS = ("dft_gap", "dft_band_edges")
GW_PARTS = ("gw_gap", "gw_band_edges", "gap_opening", "eqp_plausibility")
GW_GAP_WINDOW = (1.00, 1.40)
# The instruction's "approximately 5x5x5 (4x4x4 to 6x6x6)": X at Gamma must be a Sigma run's on one
# of these coarse grids (a 3x3x3 run differs from 4x4x4 by 0.15-0.33 eV in bands 2-4).
COARSE_GRIDS = (4, 5, 6)


def eqp_plausibility(eqp_kpoints: dict) -> float:
    """v1.1's _eqp_plausibility over every row of eqp.dat."""
    corrections = [eqp - emf for bands in eqp_kpoints.values() for emf, eqp in bands.values()]
    median_abs = sorted(abs(v) for v in corrections)[len(corrections) // 2]
    bounded = sum(abs(v) <= 5.0 for v in corrections) / len(corrections)
    return 0.5 * interval_score(median_abs, 0.05, 2.5, 1.0) + 0.5 * bounded


def score(output: Path, verifier_assets: Path) -> tuple[float, dict[str, Any]]:
    """Reward and report for the deliverables in `output` (output/silicon)."""
    report: dict[str, Any] = {"failures": [], "dft_gate": {}, "sigma_gate": {}}
    values = dict.fromkeys(WEIGHTS, 0.0)
    try:
        rows = parse_band_table(read_required(output, BAND_FILE), BAND_FILE)
        inteqp_eqp = parse_eqp(read_required(output, EQP_FILE), EQP_FILE)
        check_png(output, PNG_FILE)
    except Fail as exc:
        report["failures"].append(f"deliverables: {exc}")
        return _finish(values, report, dft=False, gw=False)

    metrics = report["metrics"] = band_metrics(rows)
    dft = gw = False
    try:
        setting = dft_gate(rows, metrics, verifier_assets, report["dft_gate"], scf_settings(read_decks(output / "inputs")))
        dft = True
    except Fail as exc:
        report["failures"].append(f"DFT gate: {exc}")
    if dft:
        try:
            decks = inputs_gate(output / "inputs")
            inteqp_eqp_gate(inteqp_eqp, rows, decks, report["sigma_gate"])
            valid = sigma_chain(output, report["sigma_gate"])
            reference = load_gamma_reference(verifier_assets / "gamma_x_vxc.json")
            errors = []
            clock = {"started": time.monotonic()}   # one recompute budget for every eqp file
            for sig in valid:
                if time.monotonic() - clock["started"] > RECOMPUTE_BUDGET:
                    errors.append(f"{sig['file']}: not tried (the Sigma checks' {RECOMPUTE_BUDGET} s were used up)")
                    continue
                # one eqp file, with its own log, through every GW gate
                sub = report["sigma_gate"].setdefault("per_eqp_file", {}).setdefault(sig["file"], {})
                try:
                    passing = sigma_gamma([sig], inteqp_eqp, rows, reference, COARSE_GRIDS)
                    gridded = sigma_grid_gate(passing, decks, sub)
                    qp_interpolation_gate(gridded, rows, decks, verifier_assets, sub, setting)
                    sigma_recompute_gate(gridded, decks, verifier_assets, sub, setting, clock,
                                         max_grid=max(COARSE_GRIDS))
                    report["sigma_gate"]["eqp_file"] = sig["file"]
                    gw = True
                    break
                except Fail as exc:
                    errors.append(f"{sig['file']}: {exc}" if len(valid) > 1 else str(exc))
            if not gw:
                more = f" || and {len(errors) - 3} more eqp files: {', '.join(e.split(':')[0] for e in errors[3:])}" \
                    if len(errors) > 3 else ""
                raise Fail(" || ".join(errors[:3]) + more)
        except Fail as exc:
            report["failures"].append(f"Sigma gate: {exc}")

    values["dft_gap"] = interval_score(metrics["dft_gap_ev"], 0.50, 0.70, 0.20)
    values["dft_band_edges"] = topology_score(metrics, ("dft",))
    values["gw_band_edges"] = topology_score(metrics, ("gw",))
    values["gw_gap"] = interval_score(metrics["gw_gap_ev"], *GW_GAP_WINDOW, 0.25)
    values["gap_opening"] = interval_score(metrics["gw_gap_ev"] - metrics["dft_gap_ev"], 0.35, 1.00, 0.35)
    values["eqp_plausibility"] = eqp_plausibility(inteqp_eqp)
    return _finish(values, report, dft=dft, gw=gw)


def _finish(values: dict[str, float], report: dict[str, Any], *, dft: bool, gw: bool) -> tuple[float, dict[str, Any]]:
    counted = {name: (name in DFT_PARTS and dft) or (name in GW_PARTS and dft and gw) for name in WEIGHTS}
    report["parts_passed"] = {"dft": dft, "gw": dft and gw}
    report["components"] = {
        name: {"value": round(max(0.0, min(1.0, values[name])), 6), "weight": WEIGHTS[name], "counted": counted[name]}
        for name in WEIGHTS
    }
    reward = sum(WEIGHTS[name] * max(0.0, min(1.0, values[name])) for name in WEIGHTS if counted[name])
    return round(max(0.0, min(1.0, reward)), 6), report
