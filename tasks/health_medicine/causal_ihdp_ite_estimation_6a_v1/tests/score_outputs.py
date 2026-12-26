"""Scorer for causal_ihdp_ite_estimation_6a_v1: v1.1's scripts/score_outputs.py, rebuilt.

score_output_bundle() takes the prediction and analysis files (None for missing files),
the original training and evaluation inputs and the hidden gold table. Every output is
agent data: whatever it holds, the result is a score or a failure reason, never an exception.

Kept from v1.1:
- output.csv must parse as CSV with exactly the columns replication,unit_id,mu0_hat,mu1_hat,
  ite_hat; integer-valued finite keys; numeric, finite values; no duplicate keys; the keys of
  the hidden table exactly; ite_hat = mu1_hat - mu0_hat (numpy.allclose, atol 1e-6, rtol 1e-5).
  Any failure is a 0 with the reason.
- The metric: for each replication the root mean squared error of ite_hat against mu1 - mu0,
  averaged over the 100 replications (mean sqrt(epsilon_PEHE)); reward 1 - metric / 2.80,
  clamped to [0, 1].

Changed from v1.1:
- Each required analysis and the notes affect only their own share of prediction credit. Optional pooled
  overlap summaries receive separate field-level accuracy diagnostics, never a gate.
- v1.1's two constant-effect-collapse checks are reported, not gated: the instruction does not
  state them, and a collapsed prediction already has a metric of at least 2.93, so reward 0.
- The metric is rounded to 1e-9 before the reward is computed, so that predictions equal to
  the gold (metric 3.9e-16 after the CSV round trip) score exactly 1.
- Files are decoded as UTF-8, with or without a byte-order mark; anything else is unreadable.
- Reconcile candidate objectives, overlap bins and subgroup moments with keyed observations.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

REQUIRED_OUTPUT_COLUMNS = ["replication", "unit_id", "mu0_hat", "mu1_hat", "ite_hat"]
REQUIRED_GOLD_COLUMNS = ["replication", "unit_id", "mu0", "mu1"]
KEYS = ["replication", "unit_id"]
GROUP = ["subgroup_name", "subgroup_value"]
REQUIRED_MODEL_SELECTION_COLUMNS = [
    'candidate_id', 'method_name', 'measured_method', 'evaluation', 'objective',
    'selection_objective', 'selected', 'valid_rows',
]
REQUIRED_OVERLAP_COLUMNS = ["replication", "bin_id", "propensity_mean", "n_treated", "n_control"]
REQUIRED_SUBGROUP_COLUMNS = ["subgroup_name", "subgroup_value", "n", "mean_ite_hat", "std_ite_hat"]
REPLICATIONS = range(1, 101)

PASS_THRESHOLD = 2.80
CONSISTENCY_TOL = 1e-6
RELATIVE_TOL = 1e-5
CONSTANT_STD_TOL = 1e-3
ROUND_DECIMALS = 6
METRIC_DECIMALS = 9
MIN_NOTES_CHARS = 100
MIN_BINS = 5
NOTES_TOPICS = {
    "method": ("method", "model", "estim", "learner", "approach"),
    "validation": ("valid", "held", "hold", "fold", "compar", "selection"),
    "overlap": ("overlap", "propens", "positivity", "support", "balance"),
    "subgroup": ("group", "heterogen", "strat", "subpop"),
}
BOOLEANS = {
    "true": True, "t": True, "yes": True, "y": True, "1": True, "1.0": True,
    "false": False, "f": False, "no": False, "n": False, "0": False, "0.0": False,
}


@dataclass
class ScoreResult:
    reward: float
    reason: str
    metric: float | None = None
    invalidators: list[str] = field(default_factory=list)
    constant_effect_flags: list[str] = field(default_factory=list)
    replication_scores: list[float] = field(default_factory=list)
    prediction_reward: float | None = None
    diagnostics: dict = field(default_factory=dict)
    artifact_warnings: list[str] = field(default_factory=list)


def _decode(data: bytes) -> str | None:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def _csv(data: bytes | None, **options) -> pd.DataFrame | None:
    """The file as a table, or None when it is missing, not UTF-8 or not CSV."""
    if data is None:
        return None
    text = _decode(data)
    if text is None:
        return None
    try:
        return pd.read_csv(io.StringIO(text), **options)
    except Exception:  # agent data: any parse failure is an unreadable file
        return None


def _numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").astype(float)


def load_gold(data: bytes) -> pd.DataFrame:
    """The hidden table; a problem here is the verifier's, so it raises."""
    gold = pd.read_csv(io.StringIO(data.decode("utf-8")))
    if list(gold.columns) != REQUIRED_GOLD_COLUMNS:
        raise ValueError(f"gold columns {list(gold.columns)}")
    values = gold.apply(pd.to_numeric, errors="raise").astype(float)
    if not np.isfinite(values.to_numpy()).all():
        raise ValueError("gold has non-finite values")
    keys = values[["replication", "unit_id"]]
    if not (keys == keys.round()).all().all() or keys.duplicated().any():
        raise ValueError("gold keys are not unique integers")
    gold = values.copy()
    gold[["replication", "unit_id"]] = keys.astype(np.int64)
    if sorted(gold.replication.unique()) != list(REPLICATIONS):
        raise ValueError("gold does not hold replications 1-100")
    return gold


def _parse_predictions(data: bytes | None) -> tuple[pd.DataFrame | None, str]:
    if data is None:
        return None, "output.csv is missing or not a regular file"
    predictions = _csv(data)
    if predictions is None:
        return None, "output.csv is not a readable UTF-8 CSV file"
    if list(predictions.columns) != REQUIRED_OUTPUT_COLUMNS:
        return None, f"output.csv columns are {[str(c) for c in predictions.columns][:10]}, not {REQUIRED_OUTPUT_COLUMNS}"
    if predictions.empty:
        return None, "output.csv has no rows"
    keys = predictions[["replication", "unit_id"]].apply(_numeric)
    if keys.isna().any().any():
        return None, "output.csv has non-numeric keys"
    if not np.isfinite(keys.to_numpy()).all():
        return None, "output.csv has non-finite keys"
    if not np.array_equal(keys.to_numpy(), np.round(keys.to_numpy())) or (keys.abs() > 2**53).any().any():
        return None, "output.csv has non-integer keys"
    if predictions.isna().any().any():
        return None, "output.csv has missing values"
    values = predictions[["mu0_hat", "mu1_hat", "ite_hat"]].apply(_numeric)
    if values.isna().any().any():
        return None, "output.csv has non-numeric values"
    if not np.isfinite(values.to_numpy()).all():
        return None, "output.csv has non-finite values"
    table = pd.concat([keys.astype(np.int64), values], axis=1)
    if table.duplicated(subset=["replication", "unit_id"]).any():
        return None, "output.csv has duplicate (replication, unit_id) keys"
    if not _close(table.ite_hat, table.mu1_hat - table.mu0_hat).all():
        return None, "ite_hat differs from mu1_hat - mu0_hat"
    return table, ""


def _close(actual, expected):
    return np.isclose(actual, expected, atol=CONSISTENCY_TOL, rtol=RELATIVE_TOL)


class InvalidArtifact(ValueError):
    pass


def _require(condition, message):
    if not condition:
        raise InvalidArtifact(message)


def _table(data, filename, columns, optional=()):
    table = _csv(data, dtype=str, keep_default_na=False)
    return _checked_table(table, filename, columns, optional)


def _checked_table(table, filename, columns, optional=()):
    _require(table is not None and not table.empty, f"{filename}: missing or unreadable table")
    missing = set(columns) - set(table.columns)
    _require(not missing, f"{filename}: missing columns {sorted(missing)}")
    table = table[list(columns) + [name for name in optional if name in table]].reset_index(drop=True)
    for column in table:
        table[column] = table[column].str.strip()
        if column in columns:
            _require(table[column].ne('').all(), f"{filename}: empty {column}")
    return table


def _numbers(table, *columns):
    for column in columns:
        table[column] = _numeric(table[column])
        _require(np.isfinite(table[column]).all(), f"non-finite or non-numeric {column}")


def _join_units(records, population):
    _numbers(records, *KEYS)
    for column in KEYS:
        _require(records[column].isin(population[column]).all(), f"unknown {column}")
        records[column] = records[column].astype('int64')
    joined = records.merge(population, on=KEYS, how='inner', validate='many_to_one')
    _require(len(joined) == len(records), 'unknown (replication, unit_id)')
    return joined


def _comparison_scope(table, records):
    used = records.used_for_fit.str.lower().map(BOOLEANS)
    _require(used.notna().all(), 'used_for_fit must be boolean for every measurement')
    counts = used.groupby(records.candidate_id).sum()
    declared = {}
    for candidate in table.itertuples():
        count = int(counts[candidate.candidate_id])
        evaluation = 'held_out' if count == 0 else 'fitted' if count == candidate.valid_rows else 'mixed'
        _require(candidate.evaluation.lower() == evaluation, 'evaluation disagrees with used_for_fit')
        proxy = candidate.measured_method != candidate.method_name
        limit = getattr(candidate, 'comparison_limit', '')
        _require(not (count or proxy) or limit, 'explain fitted or proxy comparisons in comparison_limit')
        declared[candidate.candidate_id] = {
            'evaluation': evaluation, 'used_for_fit': count, 'method_name': candidate.method_name,
            'measured_method': candidate.measured_method, 'proxy': proxy, 'comparison_limit': limit,
        }
    return declared


def _selection(summary, evidence, train):
    table = _table(summary, 'model_selection.csv', REQUIRED_MODEL_SELECTION_COLUMNS,
                   ['selection_reason', 'comparison_limit'])
    _numbers(table, 'selection_objective', 'valid_rows')
    selected = table.selected.str.lower().map(BOOLEANS)
    _require(selected.notna().all() and selected.sum() == 1, 'require exactly one selection and boolean flags')
    _require(table.candidate_id.is_unique and len(table) >= 2, 'require distinct candidate IDs')
    objective = table.objective.iloc[0].lower()
    metric = objective.removeprefix('mean_fold_')
    _require(metric in ('mse', 'rmse', 'mae', 'r_loss')
             and table.objective.str.lower().eq(objective).all(), 'require one common comparison metric')
    units = ['fold', *KEYS]
    values = ['effect_hat', 'outcome_mean', 'propensity'] if metric == 'r_loss' else ['factual_hat']
    records = _table(evidence, 'validation.csv', ['candidate_id', *units, 'used_for_fit', *values], ['weight'])
    records = _join_units(records, train[KEYS + ['y_factual', 'treatment']])
    _require(set(records.candidate_id) == set(table.candidate_id), 'validation candidates differ from summary')
    _require(not records.duplicated(['candidate_id', *units]).any(), 'duplicate validation unit in a fold')
    if 'weight' not in records:
        records['weight'] = 1.0
    _numbers(records, *values, 'weight')
    _require(records.weight.gt(0).all(), 'weights must be positive')
    matched = records.groupby(units).weight.agg(['size', 'min', 'max'])
    _require(matched['size'].eq(len(table)).all() and matched['min'].eq(matched['max']).all(),
             'candidates must be compared on the same evaluation units and weights')
    _require(table.valid_rows.eq(len(matched)).all(), 'valid_rows differs from validation.csv')
    declared_scope = _comparison_scope(table, records)
    if metric == 'r_loss':
        shared = records.groupby(units)[['outcome_mean', 'propensity']].nunique()
        _require(records.propensity.between(0, 1).all() and shared.eq(1).all().all(),
                 'R-loss requires common nuisance estimates and propensity in [0, 1]')
        fitted = records.outcome_mean + (records.treatment - records.propensity) * records.effect_hat
    else:
        fitted = records.factual_hat
    error = fitted - records.y_factual
    records['loss'] = records.weight * (error.abs() if objective.endswith('mae') else error ** 2)
    grouping = ['candidate_id', 'fold'] if objective.startswith('mean_fold_') else ['candidate_id']
    totals = records.groupby(grouping)[['loss', 'weight']].sum()
    _require(np.isfinite(totals.to_numpy()).all(), 'non-finite validation totals')
    measured = totals.loss / totals.weight
    if objective.endswith('rmse'):
        measured = np.sqrt(measured)
    if len(grouping) == 2:
        measured = measured.groupby(level='candidate_id').mean()
    _require(_close(table.selection_objective, measured.reindex(table.candidate_id)).all(),
             'selection_objective differs from factual errors on train.csv')
    chosen = table.loc[selected].iloc[0]
    minimizes = bool(_close(measured[chosen.candidate_id], measured.min()))
    _require(minimizes or chosen.get('selection_reason', ''),
             'explain selection of a non-minimizer in selection_reason')
    return {'objective': objective, 'selected': chosen.candidate_id, 'valid_rows': len(matched),
            'minimizes_comparison': minimizes,
            'identical_candidate_predictions': bool(records.groupby(units)[values[0]].nunique().eq(1).all()),
            'measured': measured.to_dict(), 'declared_scope': declared_scope}


def _pooled_overlap(pooled, records, bin_ids):
    fields = ['n_treated', 'n_control', 'propensity_mean']
    measured = records.groupby('bin_id').agg(n_treated=('treatment', 'sum'),
                                             size=('treatment', 'size'),
                                             propensity_mean=('propensity', 'mean')).reindex(bin_ids)
    measured['n_control'] = measured['size'] - measured.n_treated
    measured[['n_treated', 'n_control']] = measured[['n_treated', 'n_control']].fillna(0)
    total = {'n_treated': int(records.treatment.sum()),
             'n_control': int(len(records) - records.treatment.sum()),
             'propensity_mean': float(records.propensity.mean())}
    scopes = pooled.bin_id.map(lambda label: ('bin', label) if label in measured.index else ('total', label.lower()))
    duplicates = scopes.duplicated(keep=False)
    details = []
    for index, row in pooled.iterrows():
        scope = 'bin' if row.bin_id in measured.index else 'total'
        known = row.bin_id in measured.index or row.bin_id.lower() == 'all' or len(pooled) == 1
        unambiguous = bool(row.bin_id and known and not duplicates.loc[index])
        expected = measured.loc[row.bin_id, fields].to_dict() if scope == 'bin' else total
        if len(pooled) == 1 and all(
            _close(pd.to_numeric(row[field], errors='coerce'), total[field]) if field == 'propensity_mean'
            else pd.to_numeric(row[field], errors='coerce') == total[field] for field in fields
        ):
            scope, expected = 'total', total
        checks = {}
        for field in fields:
            value = pd.to_numeric(row[field], errors='coerce')
            valid = unambiguous and np.isfinite(value)
            if field == 'propensity_mean':
                valid = valid and 0 <= value <= 1 and (pd.isna(expected[field]) or _close(value, expected[field]))
            else:
                valid = valid and value == expected[field]
            checks[field] = bool(valid)
        details.append({'bin_id': row.bin_id, 'scope': scope if unambiguous else 'ambiguous',
                        'expected': {field: None if pd.isna(expected[field]) else float(expected[field])
                                     for field in fields} if unambiguous else None,
                        'checks': checks, 'score': sum(checks.values()) / len(fields)})
    correct = sum(sum(row['checks'].values()) for row in details)
    possible = len(details) * len(fields)
    return {'rows': len(details), 'correct_checks': correct, 'total_checks': possible,
            'score': correct / possible if possible else None, 'details': details}


def _overlap(summary, evidence, train):
    table = _table(summary, 'overlap_diagnostics.csv', ['replication'], REQUIRED_OVERLAP_COLUMNS[1:])
    pooled = table[table.replication.str.lower().eq('pooled')]
    table = _checked_table(table.drop(pooled.index), 'overlap_diagnostics.csv', REQUIRED_OVERLAP_COLUMNS)
    _numbers(table, 'propensity_mean', 'n_control', 'n_treated')
    _require(table.propensity_mean.between(0, 1).all(), 'propensity_mean outside [0, 1]')
    _numbers(table, 'replication')
    bins = ['replication', 'bin_id']
    _require(not table.duplicated(bins).any() and set(table.replication) == set(REPLICATIONS)
             and table.groupby('replication').size().ge(MIN_BINS).all(),
             'require unique bins, at least five in each of replications 1-100')
    records = _table(evidence, 'overlap_units.csv', KEYS + ['bin_id', 'propensity'])
    records = _join_units(records, train[KEYS + ['treatment']])
    _numbers(records, 'propensity')
    _require(len(records) == len(train) and not records.duplicated(KEYS).any(),
             'bins must partition train.csv exactly once')
    _require(records.propensity.between(0, 1).all(), 'propensity outside [0, 1]')
    measured = records.groupby(bins).agg(size=('treatment', 'size'), treated=('treatment', 'sum'),
                                         propensity=('propensity', 'mean'))
    table = table.set_index(bins)
    _require(measured.index.isin(table.index).all(), 'membership references an unreported bin')
    counts = measured.reindex(table.index, fill_value=0)
    _require(table.n_treated.eq(counts.treated).all() and table.n_control.eq(counts['size'] - counts.treated).all(),
             'bin counts differ from treatment in train.csv')
    _require(_close(table.propensity_mean.reindex(measured.index), measured.propensity).all(),
             'bin means differ from overlap_units.csv')
    return {'units': len(records), 'empty_bins': len(table) - len(measured),
            'pooled': _pooled_overlap(pooled, records, table.index.get_level_values('bin_id').unique()),
            'constant_propensity_replications': int(records.groupby('replication').propensity.nunique().eq(1).sum())}


def _subgroups(summary, evidence, evaluated):
    table = _table(summary, 'subgroup_ite.csv', REQUIRED_SUBGROUP_COLUMNS)
    _numbers(table, 'n', 'mean_ite_hat', 'std_ite_hat')
    _require(not table.duplicated(GROUP).any() and table.subgroup_name.nunique() >= 2,
             'require unique groups and at least two subgroup names')
    _require(table.std_ite_hat.ge(0).all(), 'negative standard deviation')
    features = set(evaluated.columns) - set(KEYS + ['ite_hat'])
    custom = table[~table.subgroup_name.isin(features)]
    parts = []
    if len(custom):
        records = _table(evidence, 'subgroup_members.csv', GROUP + KEYS)
        members = _join_units(records, evaluated[KEYS + ['ite_hat']])
        _require(not members.duplicated(GROUP + KEYS).any(), 'duplicate member in subgroup')
        _require(pd.MultiIndex.from_frame(members[GROUP]).isin(pd.MultiIndex.from_frame(custom[GROUP])).all(),
                 'unknown custom subgroup')
        parts.append(members)
    for name, rows in table[table.subgroup_name.isin(features)].groupby('subgroup_name'):
        levels = rows[GROUP].assign(level=_numeric(rows.subgroup_value))
        _require(levels.level.is_unique and np.isfinite(levels.level).all(), 'invalid covariate levels')
        members = evaluated[KEYS + ['ite_hat', name]].merge(levels, left_on=name, right_on='level')
        parts.append(members[GROUP + KEYS + ['ite_hat']])
    members = pd.concat(parts, ignore_index=True)
    grouped = members.groupby(GROUP).ite_hat
    table = table.set_index(GROUP)
    measured = grouped.agg(['size', 'mean', 'std']).reindex(table.index)
    _require(table.n.eq(measured['size']).all(), 'subgroup counts differ from evaluated memberships')
    _require(_close(table.mean_ite_hat, measured['mean']).all(), 'subgroup means differ from output.csv')
    sample = measured['std'].fillna(0)
    population = sample * np.sqrt((table.n - 1) / table.n)
    _require((_close(table.std_ite_hat, population) | _close(table.std_ite_hat, sample)).all(),
             'subgroup spreads differ from output.csv')
    _require(members.groupby(KEYS).size().lt(len(table)).any(), 'all reported groups have identical members')
    return {'groups': len(table), 'memberships': len(members)}


def _notes(data):
    text = _decode(data) if data is not None else None
    _require(text is not None and len(text.strip()) >= MIN_NOTES_CHARS,
             'require readable run_notes.txt of at least 100 characters')
    lowered = text.lower()
    return {'topics_not_detected': [topic for topic, terms in NOTES_TOPICS.items()
                                    if not any(term in lowered for term in terms)]}


# Shares of prediction credit earned by independently verifiable evidence.
# Zero prediction quality never earns points just for supplying tables.
SUPPORT_WEIGHTS = {'selection': .15, 'overlap': .10, 'subgroups': .10, 'notes': .05}


def validate_artifacts(result, train, evaluated, model_selection, validation, overlap, overlap_units,
                       subgroup, subgroup_members, run_notes):
    for name, check, arguments in (
        ('selection', _selection, (model_selection, validation, train)),
        ('overlap', _overlap, (overlap, overlap_units, train)),
        ('subgroups', _subgroups, (subgroup, subgroup_members, evaluated)),
        ('notes', _notes, (run_notes,)),
    ):
        try:
            result.diagnostics[name] = check(*arguments)
            if name == 'overlap':
                pooled = result.diagnostics[name]['pooled']
                if pooled['correct_checks'] < pooled['total_checks']:
                    result.artifact_warnings.append(
                        f"overlap: optional pooled summaries match {pooled['correct_checks']}/{pooled['total_checks']} fields")
        except InvalidArtifact as error:
            result.invalidators.append(f'{name}: {error}')


def constant_effect_flags(predictions: pd.DataFrame) -> list[str]:
    """v1.1's collapse checks, reported only."""
    flags = []
    spread = predictions.groupby("replication")["ite_hat"].std(ddof=0).fillna(0.0)
    if float((spread < CONSTANT_STD_TOL).mean()) > 0.90:
        flags.append("Constant-effect collapse: >90% of replications have std(ite_hat) < 1e-3")
    rounded = predictions["ite_hat"].round(ROUND_DECIMALS)
    if float(rounded.value_counts(normalize=True).iloc[0]) > 0.95:
        flags.append("Constant-effect collapse: >95% of ite_hat values are identical after rounding to 6 decimals")
    return flags


def score_output_bundle(*, output_csv: bytes | None, gold: pd.DataFrame, train: pd.DataFrame,
                        test: pd.DataFrame, model_selection: bytes | None, overlap: bytes | None,
                        subgroup: bytes | None, run_notes: bytes | None, validation: bytes | None = None,
                        overlap_units: bytes | None = None, subgroup_members: bytes | None = None) -> ScoreResult:
    predictions, reason = _parse_predictions(output_csv)
    if predictions is None:
        return ScoreResult(0.0, reason)
    merged = gold.merge(predictions, on=["replication", "unit_id"], how="outer", indicator=True)
    if not (merged["_merge"] == "both").all():
        counts = merged["_merge"].value_counts()
        return ScoreResult(0.0, f"output.csv keys differ from the hidden test: {int(counts.get('left_only', 0))} "
                                f"missing, {int(counts.get('right_only', 0))} extra")
    scores = []
    for _, rows in merged.groupby("replication", sort=True):
        scores.append(float(np.sqrt(np.mean(((rows.mu1 - rows.mu0) - rows.ite_hat) ** 2))))
    metric = round(float(np.mean(scores)), METRIC_DECIMALS)
    if not np.isfinite(metric):
        return ScoreResult(0.0, 'non-finite prediction error')
    prediction_reward = max(0.0, min(1.0, 1.0 - metric / PASS_THRESHOLD))
    result = ScoreResult(
        reward=prediction_reward,
        prediction_reward=prediction_reward,
        reason="ok",
        metric=metric,
        constant_effect_flags=constant_effect_flags(predictions),
        replication_scores=[round(s, METRIC_DECIMALS) for s in scores],
    )
    evaluated = test.merge(predictions[KEYS + ['ite_hat']], on=KEYS, validate='one_to_one')
    if len(evaluated) != len(gold) or len(test) != len(gold):
        raise ValueError('hidden covariates and gold keys differ')
    validate_artifacts(result, train, evaluated, model_selection, validation, overlap, overlap_units,
                       subgroup, subgroup_members, run_notes)
    result.diagnostics["support_credit"] = {
        name: weight if name in result.diagnostics else 0.0
        for name, weight in SUPPORT_WEIGHTS.items()
    }
    if result.invalidators:
        fraction = .60 + sum(result.diagnostics["support_credit"].values())
        result.reward = prediction_reward * fraction
        result.reason = "Incomplete support: " + "; ".join(result.invalidators)
    elif metric >= PASS_THRESHOLD:
        result.reason = f"mean sqrt(epsilon_PEHE) {metric:.6f} >= {PASS_THRESHOLD:.2f}"
    return result
