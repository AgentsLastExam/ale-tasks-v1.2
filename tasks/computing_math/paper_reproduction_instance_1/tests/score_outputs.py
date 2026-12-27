"""Scoring for computing_math/paper_reproduction_instance_1 (rebuilt from v1.1's score_outputs.py).

Reads the agent's output/results.json and the verifier's own gold, computed at full precision from
the shipped cache ICML_dict_result_metric_dict when the Task was built:
assets/gold_table2.json (table2_values: Table 2's 40 cells over all 75 models) and
assets/gold_table11.json (table11_values: the 80 cells of Table 11's VLM and VM groups, the same
40 correlations over the 39 vision-language and over the 36 vision-only models).

  reward = fraction of the 120 cells (40 in table2_values, 80 in table11_values) with
           absolute error <= 1e-4 and a verified signed cross-product for that pair.

Every cell weighs the same, so Table 2 is a third of the reward and Table 11 two thirds. A cell
counts only under its own object: a Table 11 key inside table2_values, or the reverse, is not
read. The cross_products object is shared; other top-level fields are ignored.

The tolerance 1e-4 passes every value computed from the cache and kept to 4 or more decimals
(rounding error <= 5e-5; the computation is deterministic to ~1e-15 across numpy, scipy,
statsmodels and torch). The paper's printed 3-decimal values, or the computation rounded to 3
decimals, are off by up to 5e-4 (more where the print's last digit is off) and match only the
cells whose exact value lies within 1e-4 of the 3-decimal number. Numeric agreement
alone earns no credit. pair_moments.json stores the raw centered cross-product and
product of centered Euclidean norms for each pair, checked against both gold cells.

A cell is a JSON number or a numeric string. A cell that is missing, not a number (booleans,
objects, text), NaN or infinite, or an integer too large for a float, fails alone. A file that is
not UTF-8 (a byte-order mark is accepted), not JSON, too large, too deeply nested or not an object
scores 0 with the reason. Extra keys, extra fields and key order are free.
"""

import json
import math
from pathlib import Path
from typing import Any

TOLERANCE = 1e-4
CROSS_PRODUCT_RTOL = 1e-5
MAX_BYTES = 16 * 1024 * 1024
MOMENTS = Path(__file__).with_name("pair_moments.json")


def reference_products(gold: dict[str, dict[str, float]]) -> dict[str, float]:
    moments = json.loads(MOMENTS.read_text(encoding="utf-8"))
    expected = {"table2_values": {}, "table11_values": {}}
    products = {}
    for pair, (product, scale) in moments.items():
        if not math.isfinite(product) or not math.isfinite(scale) or scale <= 0:
            raise RuntimeError(f"Invalid reference moments for {pair}")
        products[pair] = product
        section = "table11_values" if pair.startswith(("VLM_", "VM_")) else "table2_values"
        expected[section][pair + "_PEA"] = abs(product / scale)
        expected[section][pair + "_R2"] = (product / scale) ** 2
    if gold.keys() != expected.keys() or len(products) != 60:
        raise RuntimeError("Incomplete reference tables or moments")
    for section, cells in expected.items():
        if cells.keys() != gold[section].keys():
            raise RuntimeError(f"Reference moments do not cover {section}")
        for key, value in cells.items():
            if not math.isclose(value, gold[section][key], rel_tol=0, abs_tol=1e-12):
                raise RuntimeError(f"Reference moments disagree with gold for {key}")
    return products


def _fail(reason: str, gold: dict[str, dict[str, float]]) -> dict:
    return {"score": 0.0, "cells_matched": 0, "cells_total": sum(len(g) for g in gold.values()),
            "cells_within_tolerance": 0, "pairs_verified": 0,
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
    products = reference_products(gold)
    agent, reason = parse_results(data or b"")
    if agent is None:
        return _fail(reason, gold)
    evidence = agent.get("cross_products")
    if not isinstance(evidence, dict):
        evidence = {}
    product_errors = {}
    for pair, reference in products.items():
        given = cell_value(evidence.get(pair))
        if given is None:
            product_errors[pair] = "missing or not a finite number"
        elif abs(given - reference) > CROSS_PRODUCT_RTOL * abs(reference):
            product_errors[pair] = "incorrect signed centered cross-product"
    total = sum(len(cells) for cells in gold.values())
    matched, per_section, misses = 0, {}, {}
    numeric_hits = 0
    for section, gold_cells in gold.items():
        cells = agent.get(section)
        if not isinstance(cells, dict):
            cells = {}
        hits = 0
        for key, gold_value in gold_cells.items():
            value = cell_value(cells.get(key))
            accurate = value is not None and abs(value - gold_value) <= TOLERANCE
            numeric_hits += int(accurate)
            pair = key.rsplit("_", 1)[0]
            if accurate and pair not in product_errors:
                hits += 1
            else:
                misses[f"{section}.{key}"] = {"given": _echo(cells.get(key)), "gold": gold_value,
                                             "within_tolerance": accurate, "product_ok": pair not in product_errors}
        per_section[section] = hits
        matched += hits
    final = matched / total
    counts = ", ".join(f"{section} {per_section[section]}/{len(gold[section])}" for section in gold)
    return {
        "score": final,
        "cells_matched": matched,
        "cells_total": total,
        "cells_within_tolerance": numeric_hits,
        "pairs_verified": len(products) - len(product_errors),
        "cross_product_errors": product_errors,
        **{f"{section}_matched": hits for section, hits in per_section.items()},
        "misses": misses,
        "reason": (f"{numeric_hits}/{total} cells within {TOLERANCE:g}; "
                   f"{matched}/{total} also have verified cross-products ({counts}); reward={final:.4f}"),
    }
