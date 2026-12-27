"""Score the hangzhou-discrete-event-v2 output bundles: v1.1's scripts/score_outputs.py, rebuilt.

There are two scenarios, each a bundle of the same three files scored the same way (SCENARIOS):
the base one at the output/ root with input/'s operation parameters, as in v1.1, and the
congested one in output/congested/ with operation_parameters_congested.json (train capacity
1,460, entry limit 100 per minute, operation ending at 23:00), where capacity, the entry and
platform queues, the admission close and unserved demand change the result (6,020 trips are
unserved with seed 42); on the base parameters none of them acts. For each, as in v1.1, the scorer
reruns its own copy of the model (public_model.py, v1.1's file unchanged) on that scenario's
inputs with the seed its manifest declares and requires every completed trip, exactly once,
with exact simulated end time, simulated duration and transfer count, truthful observed columns,
and a report whose four metrics agree with the ones it recomputes from those rows. It never
executes agent code. Changes from v1.1:

- The model's inputs and the contract are this verifier's own copies (``input_dir``,
  tests/assets/input/), checked by SHA-256 before use: v1.1's data release, the contract with its
  admission-close sentence reworded to the model's rule (the operation-end minute is the last
  admission bucket), and the congested scenario's parameters; a mismatch is a verifier error.
  v1.1 reran the model on the agent's input/ files, which the agent can write: five hand-made
  same-station trips in a rewritten AFC file scored 1.0.
- Total passengers is exact. R2, RMSE and std(sim-real) must agree to half a unit in the last
  printed decimal place (at least hundredths), allowing for floating-point summation error.
- Reading the agent's files never raises: an undecodable file, a malformed CSV (csv.Error, such
  as a field over the csv module's 131,072-character limit), JSON nested too deeply to parse
  (RecursionError) or any other unparseable value scores 0 with the reason. v1.1 crashed on
  csv.Error and RecursionError.
- Formats: the CSV header must hold the nine column names, each once, in any order (v1.1: in the
  listed order); the report and manifest are read as UTF-8 with or without a byte-order mark, as
  the CSV already was (v1.1 rejected the mark there). In the report, a line ``<name> = <value>``
  gives a metric, and its value is the first number after ``=``. RMSE requires a minute label;
  std(sim-real) is also in minutes but need not carry a unit. A metric may
  be repeated, and every line for it must agree with the recomputed value within the tolerance
  of its own printed precision, so a contradicting repeat is a mismatch (v1.1 scored any
  repeated line 0).
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import tempfile
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from public_model import CONTRACT_VERSION, simulate

TRIP_KEY = ("card_id", "o_station", "d_station", "start_time")
OUTPUT_COLUMNS = [
    "card_id",
    "o_station",
    "d_station",
    "start_time",
    "end_time_simulate",
    "transfer_times",
    "end_time_real",
    "duration_simulation",
    "duration_real",
]
REPORT_KEYS = ["R2", "RMSE", "Total passengers", "std(sim-real)"]
REPORT_METRIC_SLACK = 1e-9
REPORT_MIN_DECIMALS = 2
# Both scenarios use the original verifier assets, including the pre-clarification contract.
SHARED_INPUTS = {
    "data/afc_hangzhou.csv": "0bd6f5a3caaca5d79add8413466d6bd0d543bdb37b85d6b5c480b008910c4c1a",
    "gis/hangzhou_lines.json": "a01e815c425b4c0f226a6783251a48e3ee0eb0b88307f1ae07fe2280638b5700",
    "gis/hangzhou_stations.json": "d0458d22b7dd8c0804291b65dd48bc93df88cd7cca6409210d2e4444466c5d35",
    "network_config/station_sequence.csv": "c3e4e6333d02edd4a98459efe49c16a454660ba707e98f8aa8002c699334b256",
    "simulation_contract.md": "d0920de10352c6ce22f4a7942cb2cdd0c238b9373eb437b74d296ee6a72edd39",
}
# Each scenario: its bundle's directory under output/, its operation parameters under input/ and
# their SHA-256 (the base ones are v1.1's). Each scores half of the reward.
SCENARIOS = {
    "base": ("", "network_config/operation_parameters.json",
             "65247d4a86a8fdfec184260286c33e61986a9b411fec3d0b4c6771e9c63a21cc"),
    "congested": ("congested", "network_config/operation_parameters_congested.json",
                  "c05a1a956c07b7f9a3b48bbd5022f9557aa01d80ecec8a93d7db710081877477"),
}
NUMBER = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")
UNIT_PREFIX = r"\s*[\[(]?\s*(?:in\s+)?"
MINUTES = re.compile(UNIT_PREFIX + r"min(?:ute)?s?\b", re.IGNORECASE)
OTHER_TIME_UNIT = re.compile(
    UNIT_PREFIX + r"(?:ms|milliseconds?|s|secs?|seconds?|h|hrs?|hours?|days?)\b", re.IGNORECASE
)
# What reading and parsing the agent's files can raise; each means the file does not meet the
# output contract (score 0), never a verifier error. UnicodeDecodeError is a ValueError.
PARSE_ERRORS = (ValueError, TypeError, OSError, OverflowError, csv.Error, RecursionError)


@dataclass(frozen=True)
class ScoreResult:
    score: float
    passed: bool
    reason: str
    hard_gate: str | None
    details: dict[str, object]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _short(value: object) -> object:
    """A JSON-safe, bounded echo of something taken from the agent's files."""
    if isinstance(value, (list, tuple)):
        return [_short(item) for item in value[:12]]
    if isinstance(value, float) and math.isfinite(value):
        return value
    text = str(value)
    return text if len(text) <= 200 else text[:200] + "..."


def _failure(reason: str, hard_gate: str, *, row_counts=None, **details: object) -> ScoreResult:
    bounded = {key: _short(value) for key, value in details.items()}
    if row_counts is not None:
        bounded["row_counts"] = row_counts
    return ScoreResult(0.0, False, reason, hard_gate, bounded)


def _parse_int_like(value: str, *, field: str) -> int:
    text = value.strip()
    if not text:
        raise ValueError(f"empty integer field: {field}")
    if "." in text or "e" in text.lower():
        try:
            parsed = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError(f"invalid numeric field {field}: {value!r}") from exc
        if not parsed.is_finite() or parsed.copy_abs() > 2**53 or parsed != parsed.to_integral_value():
            raise ValueError(f"non-integral numeric field {field}: {value!r}")
        return int(parsed)
    return int(text)


def _printed_decimals(number: str) -> int:
    """Digits after the decimal point of a printed number, less its exponent: '7.19' -> 2,
    '7.1912e+00' -> 4, '719.1e-2' -> 3, '7' -> 0."""
    mantissa, _, exponent = number.lower().partition("e")
    decimals = len(mantissa.split(".", 1)[1]) if "." in mantissa else 0
    return decimals - int(exponent) if exponent else decimals


def _metric_tolerance(decimals: int) -> float:
    return 0.5 * 10.0 ** -max(decimals, REPORT_MIN_DECIMALS) + REPORT_METRIC_SLACK


def _parse_validation_report(text: str) -> dict[str, list[tuple[float, int]]]:
    """Every line of each of the four metrics: its value and the decimals it was printed with."""
    lines: dict[str, list[tuple[float, int]]] = {}
    for raw_line in text.splitlines():
        if "=" not in raw_line:
            continue
        key, value = [part.strip() for part in raw_line.split("=", 1)]
        if key not in REPORT_KEYS:
            continue
        number = NUMBER.search(value)
        if number is None:
            raise ValueError(f"no number on the report line for {key}")
        parsed = _parse_int_like(number.group(), field=key) if key == "Total passengers" else float(number.group())
        if not math.isfinite(parsed):
            raise ValueError(f"non-finite report metric: {key}")
        if key in {"RMSE", "std(sim-real)"} and parsed < 0:
            raise ValueError(f"negative report metric: {key}")
        suffix = value[number.end():]
        if key == "RMSE" and not MINUTES.match(suffix):
            raise ValueError("RMSE must be labelled in minutes")
        if key == "std(sim-real)" and OTHER_TIME_UNIT.match(suffix):
            raise ValueError("std(sim-real) must be in minutes")
        if key == "R2" and parsed > 1:
            raise ValueError("R2 cannot exceed one")
        if key == "Total passengers" and parsed < 0:
            raise ValueError("Total passengers must be a nonnegative integer")
        lines.setdefault(key, []).append((parsed, _printed_decimals(number.group())))
    if set(lines) != set(REPORT_KEYS):
        raise ValueError(f"validation report missing required metrics: {sorted(set(REPORT_KEYS) - set(lines))}")
    return lines


def _report_mismatch(report, metrics) -> dict[str, object] | None:
    for key, computed in metrics.items():
        for line, (reported, decimals) in enumerate(report[key], start=1):
            tolerance = 0 if key == "Total passengers" else _metric_tolerance(decimals)
            if abs(reported - computed) > tolerance:
                return dict(metric=key, metric_line=line, reported=reported,
                            recomputed=computed, tolerance=tolerance)
    return None


def check_model_inputs(input_dir: Path, scenario: str) -> None:
    """The verifier's own model inputs must be the expected bytes; anything else is its error."""
    _, parameters, parameters_digest = SCENARIOS[scenario]
    for name, digest in {**SHARED_INPUTS, parameters: parameters_digest}.items():
        path = input_dir / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"verifier model input missing or changed: {path}")


def simulate_scenario(input_dir: Path, scenario: str, seed: int):
    """Run the model on the shared inputs with the scenario's operation parameters, linked into
    the layout public_model.py reads (network_config/operation_parameters.json)."""
    _, parameters, _ = SCENARIOS[scenario]
    with tempfile.TemporaryDirectory() as scratch:
        model = Path(scratch)
        (model / "network_config").mkdir()
        for name in ("data", "gis", "network_config/station_sequence.csv"):
            (model / name).symlink_to(input_dir / name)
        (model / "network_config/operation_parameters.json").symlink_to(input_dir / parameters)
        return simulate(model, seed)


def score_scenarios(*, output_root: Path, input_dir: Path) -> dict[str, ScoreResult]:
    """Each scenario's bundle scored on its own, in SCENARIOS order."""
    return {
        scenario: score_output_bundle(output_dir=output_root / subdir, input_dir=input_dir, scenario=scenario)
        for scenario, (subdir, _, _) in SCENARIOS.items()
    }


def score_output_bundle(*, output_dir: Path, input_dir: Path, scenario: str) -> ScoreResult:
    check_model_inputs(input_dir, scenario)
    for name in ("passenger_records.csv", "validation_report.txt", "simulation_manifest.json"):
        if not (output_dir / name).is_file():
            return _failure("missing_file", "missing_required_file", missing=name)
    try:
        manifest = json.loads((output_dir / "simulation_manifest.json").read_bytes().decode("utf-8-sig"))
        if not isinstance(manifest, dict) or set(manifest) != {"contract_version", "seed"}:
            raise ValueError("manifest must contain only contract_version and seed")
        if manifest["contract_version"] != CONTRACT_VERSION:
            raise ValueError("unsupported simulation contract")
        seed = manifest["seed"]
        if type(seed) is not int or not 0 <= seed < 2**64:
            raise ValueError("seed must be an unsigned 64-bit integer")
        report = _parse_validation_report(
            (output_dir / "validation_report.txt").read_bytes().decode("utf-8-sig")
        )
    except PARSE_ERRORS as exc:
        return _failure("metadata_parse_error", "output_contract", error=f"{type(exc).__name__}: {exc}")
    try:
        simulation = simulate_scenario(input_dir, scenario, seed)
    except Exception as exc:
        raise RuntimeError(f"verifier model run failed: {exc}") from exc
    expected = {
        trip[:4]: index
        for index, trip in enumerate(simulation.trips)
        if simulation.ends[index] is not None
    }
    if not expected or len(expected) / len(simulation.trips) < 0.8:
        raise RuntimeError("verifier model does not achieve the unchanged 80% coverage floor")
    count = duplicates = unexpected = label_errors = model_errors = 0
    first_error = None
    sum_real = sum_real_sq = sum_diff = sum_diff_sq = 0
    seen = set()
    try:
        with (output_dir / "passenger_records.csv").open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            header = reader.fieldnames
            if header is None or len(header) != len(OUTPUT_COLUMNS) or set(header) != set(OUTPUT_COLUMNS):
                return _failure("csv_parse_error", "output_schema", observed=header)
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("ragged output row")
                values = {key: _parse_int_like(row[key], field=key) for key in OUTPUT_COLUMNS[3:]}
                identity = (
                    row["card_id"],
                    row["o_station"],
                    row["d_station"],
                    values["start_time"],
                )
                if identity in seen:
                    duplicates += 1
                    first_error = first_error or ("duplicate_trip_key", "non_unique_trip_identity", identity)
                    continue
                if identity not in expected:
                    unexpected += 1
                    first_error = first_error or ("unexpected_trip", "demand_conservation", identity)
                    continue
                seen.add(identity)
                index = expected[identity]
                trip = simulation.trips[index]
                observed_duration = trip[4] - trip[3]
                if observed_duration < 0:
                    observed_duration += 1440
                wrong_label = (
                    values["end_time_real"] != trip[4]
                    or values["duration_real"] != observed_duration
                )
                end = simulation.ends[index]
                wrong_model = (
                    values["end_time_simulate"] != end
                    or values["duration_simulation"] != end - trip[3]
                    or values["transfer_times"] != simulation.transfers[index]
                )
                if wrong_label:
                    label_errors += 1
                    first_error = first_error or ("visible_label_echo_mismatch", "output_contract_real_columns", identity)
                if wrong_model:
                    model_errors += 1
                    first_error = first_error or ("model_mismatch", "simulation_dynamics", identity)
                if wrong_label or wrong_model:
                    continue
                difference = values["duration_simulation"] - observed_duration
                count += 1
                sum_real += observed_duration
                sum_real_sq += observed_duration**2
                sum_diff += difference
                sum_diff_sq += difference**2
    except PARSE_ERRORS as exc:
        return _failure("csv_parse_error", "output_parse_failure", error=f"{type(exc).__name__}: {exc}")
    row_counts = {
        "expected_trips": len(expected),
        "submitted_rows": len(seen) + duplicates + unexpected,
        "matching_trips": count,
        "missing_trips": len(expected) - len(seen),
        "unexpected_rows": unexpected,
        "duplicate_rows": duplicates,
        "label_mismatches": label_errors,
        "model_mismatches": model_errors,
    }
    if first_error:
        reason, gate, identity = first_error
        return _failure(reason, gate, trip=identity, row_counts=row_counts)
    if count != len(expected):
        return _failure(
            "missing_completed_trips",
            "demand_conservation",
            candidate_rows=count,
            completed_trips=len(expected),
            row_counts=row_counts,
        )
    denominator = sum_real_sq - sum_real * sum_real / count
    metrics = {
        "R2": 1 - sum_diff_sq / denominator if denominator > 0 else 0.0,
        "RMSE": math.sqrt(sum_diff_sq / count),
        "Total passengers": count,
        "std(sim-real)": math.sqrt(max(0.0, sum_diff_sq / count - (sum_diff / count) ** 2)),
    }
    mismatch = _report_mismatch(report, metrics)
    if mismatch:
        return _failure("report_mismatch", "validation_report_metrics", row_counts=row_counts, **mismatch)
    return ScoreResult(
        1.0,
        True,
        "ok",
        None,
        {
            "contract_version": CONTRACT_VERSION,
            "scenario": scenario,
            "seed": str(seed),
            **simulation.diagnostics,
            "row_counts": row_counts,
            "coverage": count / len(simulation.trips),
            "metrics": metrics,
            "reported": {key: [value for value, _ in report[key]] for key in REPORT_KEYS},
        },
    )
