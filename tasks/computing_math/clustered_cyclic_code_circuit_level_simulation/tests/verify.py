"""Score the clustered-cyclic memory simulation: v1.1's evaluate(), all or nothing.

Reward 1 needs every one of:
- output/logical_error_rates_3codes.csv passes score_logical_error_rates.score_table: the
  grid's rows and parameters, consistent rates, and failure counts that pass the per-row and
  combined Fisher tests against this verifier's 100,000-shot reference (assets/reference_counts.csv);
- output/simulation_manifest.json is a JSON object whose sampling_seeds is a list of 60
  distinct integers from 0 to 2**64 - 1 (as in v1.1, the seeds are not tied to the counts);
- output/circuits/row_000.stim .. row_059.stim are each at most 2,000,000 bytes of UTF-8 and
  match their grid row's experiment (circuit_contract.compare: equal dimensions first, then
  the merged detector error distribution, target sets exact, probabilities within 1e-9 relative);
- output/source/simulate.py is a file that is not blank.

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
import stat
from pathlib import Path

from orbit_verify import write
from circuit_contract import compare, load_reference
from score_logical_error_rates import load_trusted, score_table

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


def check_manifest() -> str | None:
    data, problem = read_regular("simulation_manifest.json")
    if problem:
        return problem
    try:
        manifest = json.loads(data)
    except (ValueError, UnicodeDecodeError, RecursionError) as exc:
        return f"simulation_manifest.json is not JSON: {type(exc).__name__}"
    seeds = manifest.get("sampling_seeds") if isinstance(manifest, dict) else None
    if not isinstance(seeds, list) or len(seeds) != ROWS:
        return "simulation_manifest.json: sampling_seeds is not a list of 60 seeds"
    if any(type(seed) is not int or not 0 <= seed < 2**64 for seed in seeds):
        return "simulation_manifest.json: a seed is not an integer from 0 to 2**64 - 1"
    if len(set(seeds)) != ROWS:
        return "simulation_manifest.json: the seeds are not distinct"
    return None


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
    return None if data.strip() else "source/simulate.py is blank"


def main() -> None:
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
    manifest_problem = check_manifest()
    if manifest_problem:
        reasons.append(manifest_problem)
    circuit_problems = check_circuits(circuit_reference)
    if circuit_problems:
        first = next(iter(circuit_problems))
        reasons.append(f"{len(circuit_problems)} circuits do not match, first row {first}: {circuit_problems[first]}")
    source_problem = check_source()
    if source_problem:
        reasons.append(source_problem)

    result = {
        "reward": 0.0 if reasons else 1.0,
        "reasons": reasons[:60],
        "circuits_matching": ROWS - len(circuit_problems),
        "circuit_problems": circuit_problems,
    }
    if table is not None and table.row_p_values:
        result["min_row_p"] = min(table.row_p_values.values())
        result["row_p_values"] = table.row_p_values
    if table is not None and table.combined_p is not None:
        result["combined_p"] = table.combined_p
    write(result)


if __name__ == "__main__":
    main()
