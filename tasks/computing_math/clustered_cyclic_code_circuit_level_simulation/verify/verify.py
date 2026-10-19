"""Preserve the v1.1 QEC gates, circuit signatures and statistical score."""

import hashlib
import json
from pathlib import Path

from circuit_contract import circuit_signature
from score_logical_error_rates import score_logical_error_rates_bytes

from ale_verify import CheckResult, Verification

ROOT = Path("/home/user/clustered_cyclic_code_circuit_level_simulation/base")
REFERENCE = Path("assets")
SIGNATURES = Path("circuit_signatures.json")


def evaluate() -> float:
    output = ROOT / "output"
    candidate_path = output / "logical_error_rates_3codes.csv"
    if not candidate_path.exists():
        return 0.0
    reference_path = REFERENCE / "logical_error_rates_3codes.csv"
    if not reference_path.exists():
        raise RuntimeError(f"Missing reference CSV: {reference_path}")
    try:
        candidate = candidate_path.read_bytes()
        reference = reference_path.read_bytes()
    except Exception as exc:
        raise RuntimeError("Failed to read QEC evaluation files") from exc
    manifest_path = REFERENCE / "stage1_manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError("Missing QEC decoder reference manifest")
    try:
        manifest = json.loads(manifest_path.read_bytes())
    except (ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError("Invalid QEC decoder reference manifest") from exc
    if (
        not isinstance(manifest, dict)
        or manifest.get("decoder_representation") != "stim-flattened-error-columns-v1"
        or manifest.get("reference_csv_sha256") != hashlib.sha256(reference).hexdigest()
    ):
        raise RuntimeError("QEC reference does not match the decoder contract")

    simulation_manifest = output / "simulation_manifest.json"
    if not simulation_manifest.is_file():
        return 0.0
    try:
        seeds = json.loads(simulation_manifest.read_bytes())["sampling_seeds"]
        if (
            not isinstance(seeds, list)
            or len(seeds) != 60
            or any(type(seed) is not int or not 0 <= seed < 2**64 for seed in seeds)
            or len(set(seeds)) != 60
        ):
            return 0.0
    except (ValueError, KeyError, TypeError):
        return 0.0

    signatures = json.loads(SIGNATURES.read_bytes())
    dimensions = {"qubits", "measurements", "detectors", "observables"}
    digest_key = "detector_error_distribution_sha256"
    if not isinstance(signatures, list) or len(signatures) != 60:
        raise RuntimeError("Invalid QEC reference circuit signatures")
    for expected in signatures:
        if (
            not isinstance(expected, dict)
            or set(expected) != dimensions | {digest_key}
            or any(
                type(expected[key]) is not int or not 0 < expected[key] <= 200_000
                for key in dimensions
            )
            or not isinstance(expected[digest_key], str)
            or len(expected[digest_key]) != 64
            or any(character not in "0123456789abcdef" for character in expected[digest_key])
        ):
            raise RuntimeError("Invalid QEC reference circuit signature entry")
    for index, expected in enumerate(signatures):
        path = output / f"circuits/row_{index:03}.stim"
        if not path.is_file():
            return 0.0
        circuit = path.read_bytes()
        if len(circuit) > 2_000_000:
            return 0.0
        try:
            actual = circuit_signature(circuit.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return 0.0
        if actual != expected:
            return 0.0
    source = output / "source/simulate.py"
    if not source.is_file() or not source.read_bytes().strip():
        return 0.0
    try:
        return score_logical_error_rates_bytes(
            agent_bytes=candidate, reference_bytes=reference
        ).score
    except Exception as exc:
        raise RuntimeError("Logical error-rate scoring failed") from exc


def main() -> None:
    verification = Verification()
    verification.check("v1_1_score", CheckResult(evaluate()))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
