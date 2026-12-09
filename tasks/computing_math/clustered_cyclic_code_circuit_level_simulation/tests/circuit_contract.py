"""Compare a delivered circuit with the declared experiment through its detector error model.

The reference for each grid row (assets/reference_terms.json.gz) holds the circuit's four
dimensions (qubits, measurements, detectors, observables) and its merged detector error
distribution: for every distinct set of DEM targets (detectors D# and observables L#) of
`circuit.detector_error_model(decompose_errors=False).flattened()`, the probability that an
odd number of that set's error instructions fire, (1 - prod(1 - 2 p_i)) / 2. It was computed
by `python3 circuit_contract.py build` from circuits byte-identical to v1.1's reference job's,
with this verifier's Stim 1.15.0.

A delivered circuit matches its row when:
1. its four dimensions equal the reference's, checked before any DEM is built, so a circuit of
   another size (say, a REPEAT count of 10**15) is rejected at once;
2. its merged distribution has exactly the reference's target sets; and
3. each set's probability is within a relative 1e-9 of the reference's.

v1.1 hashed the probabilities printed with 12 significant digits instead. Stim folds REPEAT
blocks while building the DEM, so the unrolled circuit, one round written before
`REPEAT n-1` or a body written twice give merged probabilities that differ from the folded
form's by up to 1.5e-13 relative, which crossed the 12th digit for 2,520 terms of the
p = 0.00015 rows and failed circuits experiment.md says may differ in their repeat blocks. A
real change of the experiment moves probabilities by far more: noise 1% stronger on one row
changes them by about 1e-2 relative, and QUITS's own edge coloring changes the target sets.
"""

from __future__ import annotations

import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path

import stim

DIMENSIONS = ("qubits", "measurements", "detectors", "observables")
RELATIVE_TOLERANCE = 1e-9


def dimensions(circuit: stim.Circuit) -> dict[str, int]:
    return {
        "qubits": circuit.num_qubits,
        "measurements": circuit.num_measurements,
        "detectors": circuit.num_detectors,
        "observables": circuit.num_observables,
    }


def merged_terms(circuit: stim.Circuit) -> dict[str, float]:
    """Target set (sorted target names joined by spaces) -> merged error probability."""
    effects: dict[str, list[float]] = defaultdict(list)
    for instruction in circuit.detector_error_model(decompose_errors=False).flattened():
        if instruction.type == "error":
            targets = " ".join(sorted(str(target) for target in instruction.targets_copy()))
            effects[targets].append(instruction.args_copy()[0])
    terms = {}
    for targets, probabilities in effects.items():
        parity = 1.0
        for probability in sorted(probabilities):
            parity *= 1 - 2 * probability
        terms[targets] = (1 - parity) / 2
    return terms


def load_reference(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        data = json.load(handle)
    if data["stim"] != stim.__version__:
        raise RuntimeError(f"circuit reference built with Stim {data['stim']}, verifier has {stim.__version__}")
    rows = data["rows"]
    if len(rows) != 60:
        raise RuntimeError(f"unusable circuit reference {path}: {len(rows)} rows")
    for row in rows:
        if set(row) != {*DIMENSIONS, "terms"} or not row["terms"]:
            raise RuntimeError(f"unusable circuit reference {path}")
        row["terms"] = dict(row["terms"])
    return rows


def compare(text: str, reference: dict) -> str | None:
    """None when the circuit text matches the reference row, else why it does not.

    Everything Stim raises on the delivered text (a parse error, a non-deterministic detector,
    a dimension past its counters) is a property of the delivery and comes back as a reason.
    """
    try:
        circuit = stim.Circuit(text)
        got = dimensions(circuit)
    except Exception as exc:  # noqa: BLE001 - Stim's error on the agent's circuit
        return f"not a valid Stim circuit: {type(exc).__name__}: {str(exc)[:200]}"
    wrong = [f"{key} {got[key]} (expected {reference[key]})" for key in DIMENSIONS if got[key] != reference[key]]
    if wrong:
        return "dimensions differ: " + ", ".join(wrong)
    try:
        terms = merged_terms(circuit)
    except Exception as exc:  # noqa: BLE001 - Stim's error on the agent's circuit
        return f"no detector error model: {type(exc).__name__}: {str(exc)[:200]}"
    expected = reference["terms"]
    missing = expected.keys() - terms.keys()
    extra = terms.keys() - expected.keys()
    if missing or extra:
        return f"detector error target sets differ: {len(missing)} missing, {len(extra)} extra"
    off = [key for key, value in expected.items() if abs(terms[key] - value) > RELATIVE_TOLERANCE * value]
    if off:
        worst = max(off, key=lambda key: abs(terms[key] - expected[key]) / expected[key])
        ratio = abs(terms[worst] - expected[worst]) / expected[worst]
        return f"{len(off)} detector error probabilities differ by more than 1e-9 relative (worst {ratio:.3g})"
    return None


def build(circuits: Path, out: Path) -> None:
    """Write the reference term table from row_000.stim .. row_059.stim in `circuits`."""
    rows = []
    for index in range(60):
        circuit = stim.Circuit((circuits / f"row_{index:03}.stim").read_text())
        terms = merged_terms(circuit)
        rows.append({**dimensions(circuit), "terms": sorted(terms.items())})
    with gzip.open(out, "wt", encoding="utf-8") as handle:
        json.dump({"stim": stim.__version__, "rows": rows}, handle, separators=(",", ":"))


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "build":
        sys.exit("usage: circuit_contract.py build CIRCUITS_DIR OUT.json.gz")
    build(Path(sys.argv[2]), Path(sys.argv[3]))
