"""Local verifier for phonon_dispersion_thermodynamics outputs."""

from __future__ import annotations

import argparse
import json
import math
import zipfile
import zlib
from pathlib import Path
from typing import Any

import numpy as np

NPZ_SPECS = {
    "diatomic_1d.npz": {
        "shapes": {"q_points": (101,), "omega_acoustic": (101,), "omega_optical": (101,)},
        "tolerances": {
            "q_points": (1e-10, 1e-12),
            "omega_acoustic": (1e-8, 1e-10),
            "omega_optical": (1e-8, 1e-10),
        },
    },
    "dispersion_2d.npz": {
        "shapes": {"q_points": (200, 2), "q_distance": (200,), "frequencies": (200, 4)},
        "tolerances": {
            "q_points": (1e-10, 1e-12),
            "q_distance": (1e-10, 1e-12),
            "frequencies": (1e-6, 1e-8),
        },
    },
    "dos.npz": {
        "shapes": {"omega_bins": (500,), "dos": (500,)},
        "tolerances": {
            "omega_bins": (1e-10, 1e-12),
            "dos": (2e-3, 1e-5),
        },
    },
    "thermodynamics.npz": {
        "shapes": {"temperatures": (20,), "energy": (20,), "heat_capacity": (20,), "free_energy": (20,)},
        "tolerances": {
            "temperatures": (1e-10, 1e-12),
            "energy": (2e-3, 1e-5),
            "heat_capacity": (2e-3, 1e-5),
            "free_energy": (2e-3, 1e-5),
        },
    },
}

RESULTS_SPEC = {
    "tier1": {
        "optical_frequency_at_gamma": (1e-8, 1e-10),
        "max_acoustic_at_gamma": (1e-8, 1e-10),
        "num_q_points": None,
    },
    "tier2": {
        "num_q_points": None,
        "num_branches": None,
        "freq_range": (1e-6, 1e-8),
        "negative_eigenvalue_count": None,
        "acoustic_at_gamma": (1e-8, 1e-10),
    },
    "tier3": {
        "omega_max": (1e-6, 1e-8),
        "dos_integral": (2e-3, 1e-5),
        "cv_high_T": (2e-3, 1e-5),
        "cv_low_T": (2e-3, 1e-5),
        "num_temperatures": None,
        "q_grid_size": None,
    },
}

REQUIRED_FILES = tuple(NPZ_SPECS) + ("results.json",)
PAIR_FIELDS = {"freq_range", "acoustic_at_gamma", "q_grid_size"}
GAMMA_ATOL = 1e-10
READ_ERRORS = (OSError, ValueError, TypeError, EOFError, OverflowError, zipfile.BadZipFile, zlib.error)


def _check_keys(payload: Any, expected: dict, path: str) -> None:
    if not isinstance(payload, dict):
        raise ValueError(f"{path} should be an object")
    if payload.keys() != expected.keys():
        raise ValueError(f"{path} keys mismatch: expected {tuple(expected)}, got {tuple(payload)}")


def _load_payload(path: Path) -> dict:
    if path.name in NPZ_SPECS:
        shapes = NPZ_SPECS[path.name]["shapes"]
        with path.open("rb") as stream, np.load(stream, allow_pickle=False) as archive:
            if sorted(archive.files) != sorted(shapes):
                raise ValueError(f"keys mismatch: expected {tuple(shapes)}, got {tuple(archive.files)}")
            arrays = {key: archive[key] for key in shapes}
        for key, array in arrays.items():
            if not isinstance(array, np.ndarray) or array.dtype.type is not np.float64:
                raise ValueError(f"{key} must be a float64 array")
            if array.shape != shapes[key]:
                raise ValueError(f"{key} shape mismatch ({array.shape} != {shapes[key]})")
            if not np.isfinite(array).all():
                raise ValueError(f"{key} contains non-finite values")
        return arrays

    summary = json.loads(path.read_text(encoding="utf-8"))
    _check_keys(summary, RESULTS_SPEC, "top level")
    for tier, fields in RESULTS_SPEC.items():
        _check_keys(summary[tier], fields, tier)
        for key, tolerance in fields.items():
            values = summary[tier][key]
            if key in PAIR_FIELDS:
                if not isinstance(values, list) or len(values) != 2:
                    raise ValueError(f"{tier}.{key} must be a two-element list")
            else:
                values = [values]
            for value in values:
                if tolerance is None:
                    if type(value) is not int:
                        raise ValueError(f"{tier}.{key} requires JSON integers")
                elif type(value) not in (int, float) or not math.isfinite(value):
                    raise ValueError(f"{tier}.{key} requires finite JSON numbers")
    return summary


def _load_reference(reference_dir: Path) -> dict:
    reference = {}
    for name in REQUIRED_FILES:
        try:
            reference[name] = _load_payload(reference_dir / name)
        except READ_ERRORS as exc:
            raise RuntimeError(f"Invalid private reference {name}: {exc}") from exc

    summary = reference["results.json"]
    chain, path, thermal = summary["tier1"], summary["tier2"], summary["tier3"]
    counts = (chain["num_q_points"], path["num_q_points"], path["num_branches"],
              path["negative_eigenvalue_count"], thermal["num_temperatures"], thermal["q_grid_size"])
    if counts != (101, 200, 4, 0, 20, [100, 100]):
        raise RuntimeError("Invalid private reference results.json: unexpected counts")
    gamma = reference["dispersion_2d.npz"]["frequencies"][[0, -1], :2]
    if (
        np.any(np.abs(gamma) > GAMMA_ATOL)
        or abs(reference["diatomic_1d.npz"]["omega_acoustic"][0]) > GAMMA_ATOL
        or abs(chain["max_acoustic_at_gamma"]) > GAMMA_ATOL
        or np.any(np.abs(path["acoustic_at_gamma"]) > GAMMA_ATOL)
    ):
        raise RuntimeError("Invalid private reference: nonzero acoustic modes at Gamma")
    centers = (np.arange(500) + 0.5) * (thermal["omega_max"] / 500)
    if thermal["omega_max"] <= 0 or not np.allclose(
        reference["dos.npz"]["omega_bins"], centers, rtol=1e-10, atol=1e-12
    ):
        raise RuntimeError("Invalid private reference dos.npz: inconsistent bin centers")
    return reference


def _compare_array(
    name: str,
    key: str,
    agent: np.ndarray,
    reference: np.ndarray,
    *,
    rtol: float,
    atol: float,
    failures: list[str],
) -> None:
    matches = np.isclose(agent, reference, rtol=rtol, atol=atol)
    if name == "dispersion_2d.npz" and key == "frequencies":
        acoustic = agent[[0, -1], :2]
        if np.any(np.abs(acoustic) > GAMMA_ATOL):
            failures.append(f"{name}:{key} acoustic modes at Gamma exceed {GAMMA_ATOL} "
                            f"(max_abs={np.abs(acoustic).max()})")
    if not matches.all():
        max_abs = float(np.max(np.abs(agent - reference)))
        failures.append(
            f"{name}:{key} {np.count_nonzero(~matches)}/{matches.size} values differ "
            f"(rtol={rtol}, atol={atol}, max_abs_diff={max_abs})"
        )


def _compare_npz(name: str, agent_payload: dict, reference_payload: dict, failures: list[str]) -> None:
    for key, (rtol, atol) in NPZ_SPECS[name]["tolerances"].items():
        _compare_array(
            name,
            key,
            agent_payload[key],
            reference_payload[key],
            rtol=rtol,
            atol=atol,
            failures=failures,
        )


def _compare_scalar(
    path: str,
    agent_value: Any,
    reference_value: Any,
    *,
    tolerance: tuple[float, float] | None,
    failures: list[str],
) -> None:
    if tolerance is None:
        if agent_value != reference_value:
            failures.append(f"{path} mismatch ({agent_value!r} != {reference_value!r})")
        return

    rtol, atol = tolerance
    if isinstance(reference_value, list):
        for idx, (agent_item, reference_item) in enumerate(zip(agent_value, reference_value)):
            if not math.isclose(agent_item, reference_item, rel_tol=rtol, abs_tol=atol):
                failures.append(f"{path}[{idx}] mismatch ({agent_item!r} != {reference_item!r})")
        return

    if not math.isclose(agent_value, reference_value, rel_tol=rtol, abs_tol=atol):
        failures.append(f"{path} mismatch ({agent_value!r} != {reference_value!r})")


def _compare_results(agent: dict, reference: dict, failures: list[str]) -> None:
    for tier_name, fields in RESULTS_SPEC.items():
        for key, tolerance in fields.items():
            _compare_scalar(
                f"{tier_name}.{key}",
                agent[tier_name][key],
                reference[tier_name][key],
                tolerance=tolerance,
                failures=failures,
            )


def evaluate_output_tree(output_dir: Path, reference_dir: Path) -> dict[str, Any]:
    reference = _load_reference(reference_dir)
    failures: list[str] = []

    for name in REQUIRED_FILES:
        try:
            agent = _load_payload(output_dir / name)
        except FileNotFoundError:
            failures.append(f"missing output file: {name}")
            continue
        except READ_ERRORS as exc:
            failures.append(f"invalid output {name}: {exc}")
            continue
        if name in NPZ_SPECS:
            _compare_npz(name, agent, reference[name], failures)
        else:
            _compare_results(agent, reference[name], failures)

    return {
        "score": 1.0 if not failures else 0.0,
        "passed": not failures,
        "failures": failures,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--reference-dir", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = evaluate_output_tree(args.output_dir, args.reference_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

