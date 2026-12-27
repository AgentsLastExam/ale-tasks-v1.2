"""Score the clustered-cyclic memory simulation: v1.1's evaluate(), all or nothing.

Reward 1 needs every one of:
- output/logical_error_rates_3codes.csv passes score_logical_error_rates.score_table: the
  grid's rows and parameters, consistent rates, and failure counts that pass the per-row and
  combined Fisher tests against this verifier's 100,000-shot reference (assets/reference_counts.csv);
- output/simulation_manifest.json is a JSON object whose sampling_seeds is a list of 60
  distinct integers from 0 to 2**64 - 1, with replayable sampler calls;
- output/circuits/row_000.stim .. row_059.stim are each at most 2,000,000 bytes of UTF-8 and
  match their grid row's experiment (circuit_contract.compare: equal dimensions first, then
  the merged detector error distribution, target sets exact, probabilities within 1e-9 relative);
- all shots have syndrome-consistent corrections that account for the counts;
- output/source/simulate.py reproduces selected observations and predictions.

Only a regular file below real directories counts as a deliverable: a link, directory, FIFO
or anything else at a deliverable's path, or a link among its directories under output/, is
missing. v1.1 read the CSV through a link into the reference it decrypted next to output/
after the agent phase. Every problem with the delivery (unreadable bytes, another encoding,
malformed CSV or JSON, JSON nested past Python's recursion limit, Stim's errors on a circuit)
is a reason for 0; an unusable reference in assets/ raises, as a verifier error.
"""

from __future__ import annotations

import json
import os
import random
import stat
import sys
from pathlib import Path

import stim

from circuit_contract import compare, load_reference
from score_logical_error_rates import load_trusted, score_table
from shot_audit import InvalidEvidence, check_record, fault_model, spot_check
from source_replay import run_replay

OUTPUT = Path("/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base/output")
ASSETS = Path("assets")
MAX_CIRCUIT_BYTES = 2_000_000
MAX_FILE_BYTES = 64 * 1024 * 1024
ROWS = 60


def read_regular(relative: str, limit: int = MAX_FILE_BYTES) -> tuple[bytes | None, str | None]:
    """The bytes of OUTPUT/relative when it is a regular file below real directories."""
    path = OUTPUT
    parts = Path(relative).parts
    for index, part in enumerate(parts):
        path = path / part
        try:
            info = os.lstat(path)
        except OSError:
            return None, f"missing {relative}"
        last = index == len(parts) - 1
        if stat.S_ISLNK(info.st_mode):
            where = "" if last else f" ({path.relative_to(OUTPUT)})"
            return None, f"{relative} is a link{where}"
        if not last and not stat.S_ISDIR(info.st_mode):
            return None, f"missing {relative}"
        if last and not stat.S_ISREG(info.st_mode):
            return None, f"{relative} is not a regular file"
        if last and info.st_size > limit:
            return None, f"{relative} is larger than {limit} bytes"
    with open(path, "rb") as handle:
        return handle.read(), None


def check_manifest() -> dict:
    data, problem = read_regular("simulation_manifest.json")
    if problem:
        raise InvalidEvidence(problem)
    try:
        manifest = json.loads(data)
    except (ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise InvalidEvidence(f"simulation_manifest.json is not JSON: {type(exc).__name__}") from None
    seeds = manifest.get("sampling_seeds") if isinstance(manifest, dict) else None
    if not isinstance(seeds, list) or len(seeds) != ROWS:
        raise InvalidEvidence("simulation_manifest.json: sampling_seeds is not a list of 60 seeds")
    if any(type(seed) is not int or not 0 <= seed < 2**64 for seed in seeds):
        raise InvalidEvidence("simulation_manifest.json: a seed is not an integer from 0 to 2**64 - 1")
    if len(set(seeds)) != ROWS:
        raise InvalidEvidence("simulation_manifest.json: the seeds are not distinct")
    if not isinstance(manifest.get("shot_records"), list) or len(manifest["shot_records"]) != ROWS:
        raise InvalidEvidence("simulation_manifest.json: expected 60 shot_records")
    return manifest


def check_circuits(reference: list[dict]) -> dict[str, str]:
    """Row number -> why that row's circuit does not match; empty when all 60 match."""
    problems = {}
    for row in range(ROWS):
        data, problem = read_regular(f"circuits/row_{row:03}.stim", MAX_CIRCUIT_BYTES)
        if problem is None:
            try:
                problem = compare(data.decode("utf-8"), reference[row])
            except UnicodeDecodeError:
                problem = "not UTF-8"
        if problem:
            problems[f"{row:03}"] = problem
    return problems


def check_source() -> str | None:
    data, problem = read_regular("source/simulate.py")
    if problem:
        return problem
    if not data.strip():
        return "source/simulate.py is blank"
    try:
        compile(data, "simulate.py", "exec")
    except (SyntaxError, ValueError, OverflowError, RecursionError):
        return "source/simulate.py does not compile"
    return None


def audit(manifest, parameters, observations, diagnostics):
    from decoder_circuit import decoder_circuit

    sys.path.insert(0, str(OUTPUT.parent / "input"))
    from fd_wrapper import FastBpOsd

    rng = random.Random(str(manifest["sampling_seeds"]))
    used = set()
    candidates = {}
    for index, (key, row) in enumerate(parameters.items()):
        record = manifest["shot_records"][index]
        data, problem = read_regular(f"corrections/row_{index:03}.bin")
        if problem:
            raise InvalidEvidence(problem)
        circuit_bytes, problem = read_regular(f"circuits/row_{index:03}.stim", MAX_CIRCUIT_BYTES)
        if problem:
            raise InvalidEvidence(problem)
        model = fault_model(decoder_circuit(row, float(key[1])))
        try:
            detectors, predicted, digest = check_record(
                circuit_bytes.decode(), manifest.get("stim_backend"), record,
                manifest["sampling_seeds"][index], used, row["num_shots"], observations[key], data, model,
            )
        except InvalidEvidence as exc:
            raise InvalidEvidence(f"row {index:03}: {exc}") from exc
        diagnostics["shots_checked"] += len(predicted)
        positions, differences = spot_check(model, detectors, predicted, FastBpOsd)
        diagnostics["decoder_shots_compared"] += len(positions)
        diagnostics["decoder_prediction_differences"] += len(differences)
        if differences:
            diagnostics["decoder_differences_by_row"][f"{index:03}"] = len(differences)
            diagnostics["decoder_first_difference_by_row"][f"{index:03}"] = differences[0]
        group = (key[0], row["num_rounds"])
        candidates.setdefault(group, []).append((index, positions, digest, predicted[positions].tobytes()))

    requests, expected = [], []
    for group_rows in candidates.values():
        rng.shuffle(group_rows)
        index, positions, digest, predictions = max(
            group_rows, key=lambda item: diagnostics["decoder_differences_by_row"].get(f"{item[0]:03}", 0)
        )
        streams = [{name: stream[name] for name in ("seed", "batches")}
                   for stream in manifest["shot_records"][index]["streams"]]
        requests.append({"row": index, "streams": streams, "shots": positions,
                         "stim_backend": manifest["stim_backend"]})
        expected.append((index, digest, predictions))
    diagnostics["source_replay_rows"] = [request["row"] for request in requests]
    run_replay(OUTPUT, requests, expected)
    diagnostics["source_rows_replayed"] = len(requests)


def evaluate() -> dict:
    if stim.__version__ != "1.15.0" or stim.Circuit.__module__ != "stim._stim_sse2":
        raise RuntimeError("verifier needs the same Stim 1.15 SSE2 runtime as the solver")
    parameters, reference_counts = load_trusted(
        (ASSETS / "simulation_grid.csv").read_bytes(), (ASSETS / "reference_counts.csv").read_bytes()
    )
    circuit_reference = load_reference(ASSETS / "reference_terms.json.gz")

    reasons = []
    table_bytes, problem = read_regular("logical_error_rates_3codes.csv")
    table = None
    if problem:
        reasons.append(problem)
    else:
        table = score_table(table_bytes, parameters, reference_counts)
        reasons += table.reasons
    try:
        manifest = check_manifest()
    except InvalidEvidence as exc:
        reasons.append(str(exc))
    circuit_problems = check_circuits(circuit_reference)
    if circuit_problems:
        first = next(iter(circuit_problems))
        reasons.append(f"{len(circuit_problems)} circuits do not match, first row {first}: {circuit_problems[first]}")
    source_problem = check_source()
    if source_problem:
        reasons.append(source_problem)

    diagnostics = {"shots_checked": 0, "decoder_shots_compared": 0, "decoder_prediction_differences": 0,
                   "decoder_differences_by_row": {}, "decoder_first_difference_by_row": {},
                   "source_replay_rows": [], "source_rows_replayed": 0}
    if not reasons:
        try:
            audit(manifest, parameters, table.failures, diagnostics)
        except InvalidEvidence as exc:
            reasons.append(str(exc))

    result = {
        "reward": 0.0 if reasons else 1.0,
        "table_passed": int(table is not None and table.passed),
        **diagnostics,
        "reasons": reasons[:60],
        "circuits_matching": ROWS - len(circuit_problems),
        "circuit_problems": circuit_problems,
    }
    if table is not None and table.row_p_values:
        result["min_row_p"] = min(table.row_p_values.values())
        result["row_p_values"] = table.row_p_values
    if table is not None and table.combined_p is not None:
        result["combined_p"] = table.combined_p
    return result


if __name__ == "__main__":
    from orbit_verify import write

    write(evaluate())
