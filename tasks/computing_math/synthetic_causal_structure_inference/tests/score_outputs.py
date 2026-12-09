"""Deterministic scorer for synthetic_causal_structure_inference.

v1.1's scripts/score_outputs.py with the same gates and weights (scenario 0.30, strategy 0.20,
identifiability 0.10, directed-edge F1 0.20, latent-pair F1 0.10, role accuracy 0.10, averaged
over the datasets). Changes:

- Hidden confounding with a T-only parent. In a dataset whose key family is
  unobserved_confounder or instrumental_variable, whose key has the latent pair [T, Y] and whose
  key graph has at least one observed parent of T that is neither a parent of Y nor in a latent
  pair, the data cannot tell the two families apart: such a parent is a valid instrument. The
  family fields are then scored against whichever of {unobserved_confounder, none, false} and
  {instrumental_variable, iv, true} matches better as a whole (a mixed triple gets the better
  partial credit, not both), and each such parent's role may be covariate or instrument.
  Front-door datasets keep their own key.
- latent_confounders: the "both empty" credit needs the field in the prediction; a prediction
  without it scores 0 on that part (v1.1 paid it to placeholders).
- A directed_edges or latent_confounders value that is not a list counts as empty, and
  variable_roles that is not an object as no roles (v1.1 crashed on a non-iterable value).
"""

from __future__ import annotations

from typing import Any

WEIGHTS = {"scenario": 0.30, "strategy": 0.20, "identifiable": 0.10, "edges": 0.20, "latent": 0.10, "roles": 0.10}
HIDDEN_FAMILIES = {
    "unobserved_confounder": ("unobserved_confounder", "none", False),
    "instrumental_variable": ("instrumental_variable", "iv", True),
}
INSTRUMENT_ROLES = {"covariate", "instrument"}


def zero_report(
    truth_map: dict[str, dict[str, Any]], *, schema_errors: list[str] | None = None
) -> dict[str, Any]:
    dataset_results = [
        {
            "dataset_id": dataset_id,
            "scenario_correct": 0.0,
            "strategy_correct": 0.0,
            "identifiable_correct": 0.0,
            "edge_f1": 0.0,
            "latent_confounder_f1": 0.0,
            "role_accuracy": 0.0,
            "combined_score": 0.0,
        }
        for dataset_id in sorted(truth_map)
    ]
    aggregate = {
        "num_datasets": len(dataset_results),
        "scenario_accuracy": 0.0,
        "strategy_accuracy": 0.0,
        "identifiable_accuracy": 0.0,
        "edge_f1_macro": 0.0,
        "latent_confounder_f1_macro": 0.0,
        "role_accuracy_macro": 0.0,
        "overall_score": 0.0,
    }
    if schema_errors:
        aggregate["schema_errors"] = schema_errors
    return {"aggregate": aggregate, "per_dataset": dataset_results}


def normalize_edge_list(edges: Any) -> set[tuple[str, str]]:
    if not isinstance(edges, list):
        return set()
    normalized: set[tuple[str, str]] = set()
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 2:
            continue
        normalized.add((str(edge[0]), str(edge[1])))
    return normalized


def normalize_pair_list(pairs: Any) -> set[tuple[str, str]]:
    if not isinstance(pairs, list):
        return set()
    normalized: set[tuple[str, str]] = set()
    for pair in pairs:
        if not isinstance(pair, list) or len(pair) != 2:
            continue
        normalized.add(tuple(sorted((str(pair[0]), str(pair[1])))))
    return normalized


def safe_div(numerator: float, denominator: float) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


def f1_from_sets(predicted: set[tuple[str, str]], truth: set[tuple[str, str]]) -> float:
    if not predicted and not truth:
        return 1.0
    true_positive = len(predicted & truth)
    precision = safe_div(true_positive, len(predicted))
    recall = safe_div(true_positive, len(truth))
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def role_accuracy(predicted_roles: dict[str, Any], truth_roles: dict[str, str], either: set[str]) -> float:
    """Share of the key's variables whose predicted role matches; a variable in `either` may be
    covariate or instrument."""
    if not truth_roles:
        return 1.0
    correct = 0
    for variable, truth_role in truth_roles.items():
        accepted = INSTRUMENT_ROLES if variable in either else {truth_role}
        role = predicted_roles.get(variable)
        if isinstance(role, str) and role in accepted:
            correct += 1
    return correct / len(truth_roles)


def unidentified_instruments(truth: dict[str, Any]) -> set[str]:
    """The key's T-only observed parents when the dataset is one whose unobserved-confounder and
    instrumental-variable readings are both accepted (see the module docstring), else empty."""
    if truth["scenario"] not in HIDDEN_FAMILIES:
        return set()
    latent = normalize_pair_list(truth.get("latent_confounders"))
    if ("T", "Y") not in latent:
        return set()
    edges = normalize_edge_list(truth.get("directed_edges"))
    in_latent = {v for pair in latent for v in pair}
    parents_t = {a for a, b in edges if b == "T"}
    parents_y = {a for a, b in edges if b == "Y"}
    return {v for v in parents_t - parents_y if v not in ("T", "Y") and v not in in_latent}


def family_scores(predicted: dict[str, Any], truth: dict[str, Any], alternative: bool) -> tuple[float, float, float]:
    keys = list(HIDDEN_FAMILIES.values()) if alternative else [
        (truth["scenario"], truth["identification_strategy"], truth["identifiable_effect"])
    ]
    best = None
    for scenario, strategy, identifiable in keys:
        marks = (
            float(predicted.get("scenario") == scenario),
            float(predicted.get("identification_strategy") == strategy),
            float(predicted.get("identifiable_effect") == identifiable),
        )
        value = WEIGHTS["scenario"] * marks[0] + WEIGHTS["strategy"] * marks[1] + WEIGHTS["identifiable"] * marks[2]
        if best is None or value > best[0]:
            best = (value, marks)
    return best[1]


def validate_submission_schema(
    submission: Any, reference: dict[str, Any]
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]] | None, list[str]]:
    truth_map = {entry["dataset_id"]: entry for entry in reference.get("predictions", [])}
    errors: list[str] = []

    if not isinstance(submission, dict):
        return truth_map, None, ["submission root must be a JSON object"]

    expected_keys = {"benchmark_name", "predictions"}
    actual_keys = set(submission)
    if actual_keys != expected_keys:
        errors.append(
            "submission top-level keys must be exactly "
            f"{sorted(expected_keys)}; got {sorted(actual_keys)}"
        )

    expected_benchmark_name = reference.get("benchmark_name")
    benchmark_name = submission.get("benchmark_name")
    if not isinstance(benchmark_name, str):
        errors.append("benchmark_name must be a string")
    elif isinstance(expected_benchmark_name, str) and benchmark_name != expected_benchmark_name:
        errors.append(
            "benchmark_name must match the benchmark manifest/reference value "
            f"{expected_benchmark_name!r}"
        )

    predictions = submission.get("predictions")
    if not isinstance(predictions, list):
        errors.append("predictions must be a list")
        return truth_map, None, errors

    dataset_ids: list[str] = []
    for index, entry in enumerate(predictions):
        if not isinstance(entry, dict):
            errors.append(f"prediction at index {index} must be an object")
            continue
        dataset_id = entry.get("dataset_id")
        if not isinstance(dataset_id, str):
            errors.append(f"prediction at index {index} must include a string dataset_id")
            continue
        dataset_ids.append(dataset_id)

    if len(dataset_ids) != len(set(dataset_ids)):
        errors.append("predictions must not contain duplicate dataset_id values")

    truth_ids = set(truth_map)
    predicted_ids = set(dataset_ids)
    if predicted_ids != truth_ids:
        missing_ids = sorted(truth_ids - predicted_ids)
        extra_ids = sorted(predicted_ids - truth_ids)
        if missing_ids:
            errors.append(f"predictions missing dataset ids: {missing_ids}")
        if extra_ids:
            errors.append(f"predictions contain unknown dataset ids: {extra_ids}")

    return truth_map, predictions, errors


def evaluate_submission_json(submission: Any, reference: dict[str, Any]) -> dict[str, Any]:
    truth_map, prediction_entries, schema_errors = validate_submission_schema(submission, reference)
    if schema_errors:
        return zero_report(truth_map, schema_errors=schema_errors)

    assert prediction_entries is not None
    predictions = {entry["dataset_id"]: entry for entry in prediction_entries}

    dataset_results: list[dict[str, Any]] = []
    for dataset_id, truth in sorted(truth_map.items()):
        predicted = predictions.get(dataset_id, {})
        either = unidentified_instruments(truth)
        scenario_correct, strategy_correct, identifiable_correct = family_scores(predicted, truth, bool(either))
        edge_f1 = f1_from_sets(
            normalize_edge_list(predicted.get("directed_edges")),
            normalize_edge_list(truth.get("directed_edges")),
        )
        if "latent_confounders" in predicted:
            latent_f1 = f1_from_sets(
                normalize_pair_list(predicted.get("latent_confounders")),
                normalize_pair_list(truth.get("latent_confounders")),
            )
        else:
            latent_f1 = 0.0
        roles = predicted.get("variable_roles", {})
        roles_score = role_accuracy(roles if isinstance(roles, dict) else {}, truth.get("variable_roles", {}), either)
        combined = (
            WEIGHTS["scenario"] * scenario_correct
            + WEIGHTS["strategy"] * strategy_correct
            + WEIGHTS["identifiable"] * identifiable_correct
            + WEIGHTS["edges"] * edge_f1
            + WEIGHTS["latent"] * latent_f1
            + WEIGHTS["roles"] * roles_score
        )
        dataset_results.append(
            {
                "dataset_id": dataset_id,
                "scenario_correct": scenario_correct,
                "strategy_correct": strategy_correct,
                "identifiable_correct": identifiable_correct,
                "edge_f1": edge_f1,
                "latent_confounder_f1": latent_f1,
                "role_accuracy": roles_score,
                "combined_score": combined,
                "either_family_accepted": bool(either),
            }
        )

    n = len(dataset_results)
    aggregate = {
        "num_datasets": n,
        "scenario_accuracy": safe_div(sum(item["scenario_correct"] for item in dataset_results), n),
        "strategy_accuracy": safe_div(sum(item["strategy_correct"] for item in dataset_results), n),
        "identifiable_accuracy": safe_div(sum(item["identifiable_correct"] for item in dataset_results), n),
        "edge_f1_macro": safe_div(sum(item["edge_f1"] for item in dataset_results), n),
        "latent_confounder_f1_macro": safe_div(sum(item["latent_confounder_f1"] for item in dataset_results), n),
        "role_accuracy_macro": safe_div(sum(item["role_accuracy"] for item in dataset_results), n),
        "overall_score": min(1.0, max(0.0, safe_div(sum(item["combined_score"] for item in dataset_results), n))),
    }
    return {"aggregate": aggregate, "per_dataset": dataset_results}
