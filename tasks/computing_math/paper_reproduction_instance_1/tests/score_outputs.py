"""Scoring for computing_math/paper_reproduction_instance_1 (rebuilt from v1.1's score_outputs.py).

Reads the agent's output/results.json and the verifier's own gold, computed at full precision from
the shipped cache ICML_dict_result_metric_dict when the Task was built:
assets/gold_table2.json (table2_values: Table 2's 40 cells over all 75 models) and
assets/gold_table11.json (table11_values: the 80 cells of Table 11's VLM and VM groups, the same
40 correlations over the 39 vision-language and over the 36 vision-only models).

  reward = fraction of the 120 cells (40 in table2_values, 80 in table11_values) with
           |a - g| <= 1e-4 against the unrounded gold g.

Every cell weighs the same, so Table 2 is a third of the reward and Table 11 two thirds. A cell
counts only under its own object: a Table 11 key inside table2_values, or the reverse, is not
read. Keys outside the two objects, v1.1's identified_key_table among them, are ignored.

The tolerance 1e-4 passes every value computed from the cache and kept to 4 or more decimals
(rounding error <= 5e-5; the computation is deterministic to ~1e-15 across numpy, scipy,
statsmodels and torch). The paper's printed 3-decimal values, or the computation rounded to 3
decimals, are off by up to 5e-4 (more where the print's last digit is off) and match only the
cells whose exact value lies within 1e-4 of the 3-decimal number.

A cell is a JSON number or a numeric string. A cell that is missing, not a number (booleans,
objects, text), NaN or infinite, or an integer too large for a float, fails alone. A file that is
not UTF-8 (a byte-order mark is accepted), not JSON, too large, too deeply nested or not an object
scores 0 with the reason. Extra keys, extra fields and key order are free.
"""

import json
import math
from typing import Any

TOLERANCE = 1e-4
MAX_BYTES = 16 * 1024 * 1024


def _fail(reason: str, gold: dict[str, dict[str, float]]) -> dict:
    return {"score": 0.0, "cells_matched": 0, "cells_total": sum(len(g) for g in gold.values()),
            **{f"{section}_matched": 0 for section in gold}, "reason": reason}


def _number(text: str) -> float:
    """JSON integers as floats: float() of a long digit string is inf, never an error, so a
    400- or 5000-digit integer (past Python's 4300-digit int limit) fails only its own cell."""
    return float(text)


def parse_results(data: bytes) -> tuple[dict | None, str]:
    if not data:
        return None, "results.json missing or empty"
    if len(data) > MAX_BYTES:
        return None, f"results.json is {len(data)} bytes, over {MAX_BYTES}"
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return None, f"results.json is not UTF-8: {exc}"
    try:
        parsed = json.loads(text, parse_int=_number)
    except (ValueError, RecursionError) as exc:
        return None, f"results.json is not valid JSON: {type(exc).__name__}: {str(exc)[:200]}"
    if not isinstance(parsed, dict):
        return None, f"results.json top level is {type(parsed).__name__}, not an object"
    return parsed, ""


def cell_value(value: Any) -> float | None:
    """The cell as a finite float, or None when it is not one."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    return number if math.isfinite(number) else None


def _echo(value: Any) -> Any:
    """A JSON-safe, short copy of what the agent wrote for a cell."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return repr(value)[:80]


def score(data: bytes | None, gold: dict[str, dict[str, float]]) -> dict:
    """gold maps each cell object of the schema (table2_values, table11_values) to its cells."""
    agent, reason = parse_results(data or b"")
    if agent is None:
        return _fail(reason, gold)
    total = sum(len(cells) for cells in gold.values())
    matched, per_section, misses = 0, {}, {}
    for section, gold_cells in gold.items():
        cells = agent.get(section)
        if not isinstance(cells, dict):
            cells = {}
        hits = 0
        for key, gold_value in gold_cells.items():
            value = cell_value(cells.get(key))
            if value is not None and abs(value - gold_value) <= TOLERANCE:
                hits += 1
            else:
                misses[f"{section}.{key}"] = {"given": _echo(cells.get(key)), "gold": gold_value}
        per_section[section] = hits
        matched += hits
    final = matched / total
    counts = ", ".join(f"{section} {per_section[section]}/{len(gold[section])}" for section in gold)
    return {
        "score": final,
        "cells_matched": matched,
        "cells_total": total,
        **{f"{section}_matched": hits for section, hits in per_section.items()},
        "misses": misses,
        "reason": f"{matched}/{total} cells within {TOLERANCE:g} of the gold ({counts}); reward={final:.4f}",
    }
