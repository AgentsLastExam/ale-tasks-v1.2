"""Offline scorer checks using saved numerical fixtures, without running their scripts."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from score_outputs import (
    Bad, PARTIAL_SCORE, load_npz, load_reference, match_chain, measure_basis, momentum_orbit,
    read_deliverable, score, source_vectors,
)


def check(asset_root, output):
    reference = load_reference(asset_root / "tests/assets/reference_outputs")

    def fixture(name):
        return (asset_root / "calibration" / name / "assets/files/media/user/data/agenthle"
                / "physical_sciences/exact_diag_heisenberg_j1j2/base/output")

    def expect(label, reward, reason="", directory=output, response=0):
        result = score(directory, reference)
        assert result["reward"] == reward, (label, result)
        assert result["response_check"] == response, (label, result)
        assert result["tier3_passed"] == (reward == 1), (label, result)
        if reward:
            assert result["tier1_passed"] and result["tier2_passed"], (label, result)
        assert reason in result["tier3_reason"], (label, result)
        print(f"{label}: {reward:.2f}, response_check={response}")
        return result["details"].get("tier3", {})

    def numerical_positive(label, directory=output):
        return expect(label, PARTIAL_SCORE, "has no basis_", directory, response=1)

    source = fixture("reference-output")
    summary = output / "results.json"
    dynamic = output / "dynamical_sf.npz"
    expect("untouched", 0)
    for name in ("ground_state.npz", "correlations.npz", summary.name):
        (output / name).write_bytes(read_deliverable(source / name))
    expect("absent archive", PARTIAL_SCORE, "missing: dynamical_sf.npz")
    dynamic.mkdir()
    expect("nonregular archive", PARTIAL_SCORE, "not a regular file")
    dynamic.rmdir()
    dynamic.touch()
    expect("empty archive", PARTIAL_SCORE, "not an NPZ")
    dynamic.write_bytes(read_deliverable(source / dynamic.name))
    numerical_positive("legacy complete, no basis")

    original = json.loads(summary.read_bytes())
    for tier in ("tier1", "tier2", "tier3"):
        summary.write_text(json.dumps({key: data for key, data in original.items() if key != tier}))
        expect(f"absent {tier}", PARTIAL_SCORE if tier == "tier3" else 0,
               "missing section tier3" if tier == "tier3" else "not evaluated")
    summary.write_text("{")
    expect("unreadable summary", 0)
    summary.write_text(json.dumps(original))
    expect("absent eta", PARTIAL_SCORE, "missing keys in tier3", fixture("summary-missing-t3"))

    archive = load_npz(dynamic)
    saved = {key: archive.get(key) for key in archive.members}
    grid = saved["omega_grid"].astype(np.float32)
    for precision in (np.float64, np.float32):
        endpoint = saved["omega_max"].astype(precision)
        np.savez(dynamic, **(saved | {"omega_grid": grid, "omega_max": endpoint}))
        details = numerical_positive(f"float32 grid, {precision.__name__} endpoint")
        assert details["uniform_grid_error"] > 1e-8
    grid[250] += 1e-4
    np.savez(dynamic, **(saved | {"omega_grid": grid}))
    expect("nonuniform float32 grid", PARTIAL_SCORE, "not uniformly spaced")
    np.savez(dynamic, **(saved | {"omega_max": saved["omega_max"].astype(np.float32)}))
    numerical_positive("float64 grid, float32 endpoint")
    perturbed = saved["omega_grid"].copy()
    perturbed[250] += 1e-7
    np.savez(dynamic, **(saved | {"omega_grid": perturbed}))
    expect("nonuniform float64 grid", PARTIAL_SCORE, "not uniformly spaced")
    expect("exclusive endpoint", PARTIAL_SCORE, "not uniformly spaced", fixture("grid-exclusive"))

    padded = saved | {"a_0": np.zeros(200), "b_0": np.zeros(199)}
    np.savez(dynamic, **padded)
    numerical_positive("padded forbidden channel")
    for key in ("a_0", "b_0"):
        np.savez(dynamic, **(padded | {key: np.ones_like(padded[key])}))
        expect(f"nonzero {key}", PARTIAL_SCORE, "symmetry-forbidden coefficients")

    structured = load_npz(fixture("structured-padded-coefficients") / dynamic.name)
    fields = {key: structured.get(key) for key in structured.members}
    for key in ("q_points", "S_q_omega", "lanczos_coefficients"):
        fields[key] = fields[key][::-1].copy()
    np.savez(dynamic, **fields)
    numerical_positive("reordered structured channels")
    forbidden = fields["lanczos_coefficients"][-1]
    forbidden["b_len"] = 199
    forbidden["b"][5] = 1
    np.savez(dynamic, **fields)
    expect("nonzero reordered forbidden channel", PARTIAL_SCORE, "symmetry-forbidden coefficients")

    details = numerical_positive("accurate padded chains", fixture("exact-breakdown-zero-padded"))
    assert sorted(details["small_coupling_submitted_q_indices"]) == [2, 8, 10]
    expect("premature truncation", PARTIAL_SCORE, "stricter reference", fixture("trunc-30"))
    numerical_positive("no reorthogonalization", fixture("no-reorth"))
    ground = load_npz(source / "ground_state.npz").get("ground_state_vector")
    first = source_vectors(saved["q_points"][1], ground)[:1]
    np.savez(dynamic, **(saved | {"basis_1": first}))
    expect("false breakdown under lattice Hamiltonian", PARTIAL_SCORE, "premature breakdown", response=1)
    check_closed_response(output, reference, saved, original, ground, expect)


def check_closed_response(output, reference, saved, summary, ground, expect):
    """Analytic model: the ground vector is isolated, all source modes lie at one excitation energy."""
    excitation = 3.0
    energy = reference["E0"] + excitation

    class Model:
        shape = (len(ground), len(ground))

        def __matmul__(self, vectors):
            projector = np.multiply.outer(ground, ground.conj() @ vectors)
            return energy * vectors - excitation * projector

    response = np.zeros_like(saved["S_q_omega"])
    grid = saved["omega_grid"].astype(np.float32)
    eta = float(saved["eta"])
    static = reference["structure_factor"]
    representatives = {}
    for index, point in enumerate(saved["q_points"]):
        if index == 0:
            continue
        response[index] = static[index] * eta / (np.pi * ((grid.astype(float) - excitation)**2 + eta**2))
        diagonal = np.zeros(200)
        diagonal[0] = energy
        reference["a"][index] = diagonal.copy()
        reference["c"][index] = np.zeros(199)
        if index % 2:
            diagonal[0] = excitation
        saved[f"a_{index}"] = diagonal
        saved[f"b_{index}"] = np.zeros(199)
        representative = representatives.setdefault(tuple(momentum_orbit(point)), index)
        modes = source_vectors(point, ground)
        wave = modes[0] if len(modes) == 1 else (modes[0] + 1j * modes[1]) / np.sqrt(2)
        saved[f"basis_{index}"] = wave[None, :].astype(np.complex64) if representative == index else representative
    reference["S_q_omega"] = response
    summary["tier3"]["sum_rule_max_error"] = float(np.max(np.abs(np.trapezoid(response[1:], grid) / static[1:] - 1)))
    (output / "results.json").write_text(json.dumps(summary))
    saved.update(S_q_omega=response, omega_grid=grid)
    dynamic = output / "dynamical_sf.npz"
    with patch("score_outputs.hamiltonian", return_value=Model()):
        np.savez(dynamic, **saved)
        details = expect("analytic closure, float32 axis, mixed origins and symmetry sharing", 1, response=1)
        assert len(details["basis_checks"]) == 15
        packed = np.zeros(16, dtype=[("a", float, (200,)), ("b", float, (199,))])
        reordered = {key: saved[key] for key in ("eta", "omega_max", "omega_grid")}
        for key in ("q_points", "S_q_omega"):
            reordered[key] = saved[key][::-1]
        for index in range(1, 16):
            packed[15-index] = (saved[f"a_{index}"], saved[f"b_{index}"])
            witness = saved[f"basis_{index}"]
            reordered[f"basis_{15-index}"] = 15-witness if np.isscalar(witness) else witness
        np.savez(dynamic, lanczos_coefficients=packed, **reordered)
        expect("reordered structured evidence with forward symmetry references", 1, response=1)
        for label, changes, reason in (
            ("wrong orbit", {"basis_3": 2}, "symmetry-equivalent"),
            ("wrong source", {"basis_1": saved["basis_2"]}, "spin-density source"),
            ("lost orthogonality", {"basis_1": np.repeat(saved["basis_1"], 2, axis=0)}, "not orthonormal"),
            ("unlinked chain", {"a_3": saved["a_3"] + 2e-5 * np.eye(1, 200)[0]}, "match the coefficients"),
        ):
            np.savez(dynamic, **(saved | changes))
            expect(label, PARTIAL_SCORE, reason, response=1)


def check_full_chain():
    """An explicit Jacobi matrix has an exact coordinate-vector chain; no solver is needed."""
    steps = 200
    operator = np.diag(np.arange(steps + 1) / steps) + np.eye(steps + 1, k=1) + np.eye(steps + 1, k=-1)
    basis = np.eye(steps, steps + 1) * np.exp(1j * np.arange(steps))[:, None]
    source = basis[:1].copy()
    measured = measure_basis(basis.astype(np.complex64), source, operator, steps)
    matched = match_chain(measured, [(operator.diagonal()[:steps], np.ones(steps - 1), 0, 0)])
    assert matched["steps"] == steps
    print("analytic 200-step phased chain: passed")
    for label, indices, reason in (
        ("nonorthogonal tail", [0, 199], "orthonormal"),
        ("permuted orthogonal tail", [199, 198], "recurrence"),
    ):
        altered = basis.copy()
        altered[-2:] = basis[indices]
        try:
            measure_basis(altered, source, operator, steps)
        except Bad as exc:
            assert reason in str(exc), exc
        else:
            raise AssertionError(label)
        print(f"{label}: rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("asset_root", type=Path, nargs="?", default=Path(__file__).resolve().parents[1])
    with TemporaryDirectory(dir=Path.cwd()) as scratch:
        check(parser.parse_args().asset_root, Path(scratch))
        check_full_chain()
