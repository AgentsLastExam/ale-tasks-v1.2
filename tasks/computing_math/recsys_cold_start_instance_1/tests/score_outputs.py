"""Six independent checks against protected data and the submitted modeling evidence."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

from model_audit import audit

WARM_COLUMNS = ("user_id", "item_id", "predicted_rating", "rank")
COLD_COLUMNS = ("user_id", "item_id", "predicted_score", "rank")
COMBINED_COLUMNS = ("user_id", "item_id", "predicted_score", "rank", "item_type")
CSV_FILES = {
    "predictions_warm.csv": WARM_COLUMNS,
    "predictions_cold.csv": COLD_COLUMNS,
    "predictions_combined.csv": COMBINED_COLUMNS,
}
JSON_FILES = ("evaluation_report.json", "model_config.json")
REPORT_SECTIONS = ("warm_items", "cold_items", "combined")
REPORT_WARM_METRICS = {"NDCG@10": (0.0, 1.0), "HitRate@10": (0.0, 1.0), "RMSE": (0.0, math.inf)}
CONFIG_KEYS = ("warm_model", "cold_model", "hybrid", "data_split")
SPLIT_RATIOS = ("train_ratio", "val_ratio", "test_ratio")

K = 10
WARM_NDCG_MIN = 0.03
WARM_HITRATE_MIN = 0.15
COLD_PER_USER_MIN = 10
COLD_COVERAGE_MIN = 0.40
SCORE_SLACK = 1e-9  # non-increasing allows float noise only
RMSE_SLACK = 1e-12
RATING_PAIRS_MIN = 30
RATING_PEARSON_MIN = 0.1
RATING_SLACK = 1e-6


class Fail(Exception):
    """A check fails for a stated reason."""


# ---------------------------------------------------------------- reading the agent's files


class Submission:
    """The agent's output directory, each file parsed once; a file that cannot be parsed
    is recorded with the reason and fails every check that reads it. CSV values are parsed as
    they are read (ids and numbers to floats, NaN when not one; item_type lowercased), and only
    the instructed columns are kept, so a multi-million-row file fits the verifier's memory."""

    def __init__(self, output_dir: Path):
        self.dir = output_dir
        self.frames: dict[str, pd.DataFrame] = {}
        self.headers: dict[str, list[str]] = {}
        self.json: dict[str, Any] = {}
        self.errors: dict[str, str] = {}
        for name in CSV_FILES:
            self._read_csv(name)
        for name in JSON_FILES:
            self._read_json(name)

    def _read_csv(self, name: str) -> None:
        path = self.dir / name
        if not path.is_file():
            self.errors[name] = "missing"
            return
        known = {column for columns in CSV_FILES.values() for column in columns}
        try:
            with path.open(encoding="utf-8-sig", newline="") as handle:
                header = next(csv.reader([handle.readline()]), [])
            text = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig",
                               skipinitialspace=True, index_col=False,
                               usecols=lambda column: str(column).strip() in known)
        except (csv.Error, UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
            self.errors[name] = f"unreadable CSV: {type(exc).__name__}: {str(exc)[:200]}"
            return
        self.headers[name] = [column.strip() for column in header]
        frame = pd.DataFrame(index=text.index)
        for column in list(text.columns):
            values = text.pop(column).astype(str).str.strip()
            key = str(column).strip()
            if key in frame:
                continue  # a repeated column name; frame() refuses the file
            if key == "item_type":
                frame[key] = values.str.lower()
            else:
                numbers = pd.to_numeric(values, errors="coerce").astype(float)
                if key in ("user_id", "item_id"):
                    numbers = numbers.where(np.isfinite(numbers) & (numbers == np.floor(numbers)))
                frame[key] = numbers
        frame["row"] = np.arange(len(frame))
        self.frames[name] = frame

    def _read_json(self, name: str) -> None:
        path = self.dir / name
        if not path.is_file():
            self.errors[name] = "missing"
            return
        try:
            self.json[name] = json.loads(path.read_bytes().decode("utf-8-sig"))
        except (ValueError, RecursionError) as exc:
            self.errors[name] = f"unreadable JSON: {type(exc).__name__}: {str(exc)[:200]}"

    def frame(self, name: str, columns: tuple[str, ...]) -> pd.DataFrame:
        """The file's rows with the named columns (and its row order in `row`)."""
        if name not in self.frames:
            raise Fail(f"{name}: {self.errors.get(name, 'missing')}")
        header = self.headers[name]
        repeated = sorted({column for column in header if header.count(column) > 1 and column in columns})
        if repeated:
            raise Fail(f"{name}: repeated column {', '.join(repeated)}")
        absent = [column for column in columns if column not in self.frames[name].columns]
        if absent:
            raise Fail(f"{name}: no column {', '.join(absent)}")
        return self.frames[name][[*columns, "row"]]


def _number(value: Any) -> float | None:
    """A JSON number, or a string holding one; None otherwise."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float, str)):
        try:
            number = float(value)
        except (ValueError, OverflowError):
            return None
    else:
        return None
    return number if math.isfinite(number) else None


def _filled(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().casefold() not in ('', 'x', '-', '?', '...', 'n/a', 'none', 'todo', 'tbd', 'placeholder')
    if isinstance(value, dict):
        return any(_filled(item) for item in value.values())
    if isinstance(value, list):
        return any(_filled(item) for item in value)
    return False


def _check_ranks(ranks: pd.Series, kind: str) -> None:
    if not (np.isfinite(ranks) & (ranks >= 1) & (ranks == np.floor(ranks))).all():
        raise Fail(f'{kind}: rank must be a positive integer')


def _eligible(frame: pd.DataFrame, truth: Truth, kind: str) -> None:
    if not frame['user_id'].isin(truth.users).all():
        raise Fail(f'{kind}: unknown or invalid user_id')
    _check_ranks(frame['rank'], kind)
    if not frame.groupby('user_id')['rank'].min().eq(1).all():
        raise Fail(f'{kind}: ranks must start at 1 for each user')
    if kind != 'combined' and not frame['item_id'].map(truth.item_type).eq(kind).all():
        raise Fail(f'{kind}: unknown or wrong-catalog item_id')
    if kind != 'cold':
        pairs = pd.MultiIndex.from_frame(frame[['user_id', 'item_id']])
        seen = truth.seen.get_indexer(pairs) >= 0
        if seen.any():
            raise Fail(f'{kind}: {seen.sum()} rows repeat visible interactions', {'seen_rows': int(seen.sum())})


def _in_rank_order(frame: pd.DataFrame, score: str) -> pd.DataFrame:
    """Rows by user, then rank, then score descending, then item_id; NaN ranks last."""
    return frame.assign(_neg=-frame[score]).sort_values(
        ["user_id", "rank", "_neg", "item_id", "row"], na_position="last", kind="mergesort"
    ).drop(columns="_neg")


def _scores_non_increasing(frame: pd.DataFrame, score: str, label: str) -> None:
    """Fails unless every row has a numeric rank and a finite score, and scores do not rise
    along each user's rank order."""
    if frame["rank"].isna().any():
        raise Fail(f"{label}: rank is not a number in {int(frame['rank'].isna().sum())} rows")
    if not np.isfinite(frame[score]).all():
        raise Fail(f"{label}: {score} is not a finite number in "
                   f"{int((~np.isfinite(frame[score])).sum())} rows")
    ordered = _in_rank_order(frame, score)
    rises = ordered.groupby("user_id", sort=False)[score].diff() > SCORE_SLACK
    if rises.any():
        user = ordered.loc[rises[rises].index[0], "user_id"]
        raise Fail(f"{label}: {score} increases with rank for {int(rises.sum())} rows "
                   f"(first user_id={int(user)})")


def check_validation(report: dict, truth: Truth) -> dict:
    warm = report['warm_items']
    trace = warm.get('validation')
    if not isinstance(trace, dict) or not isinstance(trace.get('users'), list) or not trace['users']:
        raise Fail('missing per-user temporal validation predictions')
    gain, population = trace.get('gain'), trace.get('rmse_population')
    if gain not in ('product', 'binary') or population not in ('all', 'listed'):
        raise Fail('validation needs gain (product/binary) and rmse_population (all/listed)')
    catalog = set(truth.item_type.index[truth.item_type == 'warm'])
    histories = truth.visible.groupby('user_id')
    evaluated = set()
    discounts = 1 / np.log2(np.arange(2, K + 2))
    ndcg, hits, squared_errors = [], [], []
    n_train = n_val = n_later = 0
    for record in trace['users']:
        if not isinstance(record, dict):
            raise Fail('invalid validation user record')
        user = _number(record.get('user_id'))
        if user not in truth.users or user in evaluated:
            raise Fail('unknown or duplicate validation user')
        evaluated.add(user)
        history = histories.get_group(user)
        end = _number(record.get('end', len(history)))
        if end is None or not end.is_integer() or not 1 < end <= len(history):
            raise Fail(f'validation user {user:g}: invalid end of validation window')
        n_later += len(history) - int(end)
        history = history.iloc[:int(end)]
        ratings, ranking = record.get('ratings'), record.get('ranking')
        if not isinstance(ratings, list) or not 0 < len(ratings) < len(history):
            raise Fail(f'validation user {user:g}: ratings must describe a nonempty proper history suffix')
        if not isinstance(ranking, list) or not ranking:
            raise Fail(f'validation user {user:g}: missing ranked items')
        ranked = [_number(item) for item in ranking]
        listed = set(ranked)
        cutoff = len(history) - len(ratings)
        if len(listed) != len(ranked) or not listed <= catalog or listed.intersection(history.item_id.iloc[:cutoff]):
            raise Fail(f'validation user {user:g}: duplicate, ineligible or training item in ranking')
        n_train += cutoff
        n_val += len(ratings)
        gains = {}
        for row, estimate in zip(history.iloc[cutoff:].itertuples(), ratings):
            gains[row.item_id] = row.rating * row.watch_percentage if gain == 'product' else 1.0
            if population == 'all' or row.item_id in listed:
                value = _number(estimate)
                if value is None or not 1 - RATING_SLACK <= value <= 5 + RATING_SLACK:
                    raise Fail(f'validation user {user:g}: missing or invalid rating prediction')
                squared_errors.append((value - row.rating) ** 2)
        dcg = sum(gains.get(item, 0) * weight for item, weight in zip(ranked, discounts))
        ideal = sum(value * weight for value, weight in zip(sorted(gains.values(), reverse=True), discounts))
        ndcg.append(dcg / ideal if ideal else 0.0)
        hits.append(any(item in gains for item in ranked[:K]))
    if not squared_errors:
        raise Fail('no validation rating predictions matched')
    measured = {'NDCG@10': float(np.mean(ndcg)), 'HitRate@10': float(np.mean(hits)),
                'RMSE': math.sqrt(np.mean(squared_errors))}
    result = {'validation_users': len(evaluated), 'train_rows_evaluated_users': n_train,
              'validation_rows': n_val, 'later_visible_rows': n_later,
              'validation_share_of_evaluated_history': n_val / (n_train + n_val + n_later),
              'rating_pairs': len(squared_errors), 'measured': measured}
    for metric, value in measured.items():
        if abs(value - _number(warm[metric])) > 0.00051:
            raise Fail(f'{metric} disagrees with temporal validation predictions', result)
    return result


def check_cold_examples(sub: Submission, ordered: pd.DataFrame) -> None:
    report = sub.json.get('evaluation_report.json')
    cold = report.get('cold_items') if isinstance(report, dict) else None
    examples = cold.get('examples') if isinstance(cold, dict) else None
    if not isinstance(examples, list) or not examples:
        raise Fail('missing worked cold score examples')
    scores = ordered.set_index(['user_id', 'item_id'])['predicted_score']
    users = set()
    for example in examples:
        if not isinstance(example, dict) or not example.get('calculation'):
            raise Fail('missing cold score calculation')
        user, item, value = (_number(example.get(key)) for key in ('user_id', 'item_id', 'predicted_score'))
        actual = scores.get((user, item))
        if value is None or actual is None or not math.isclose(value, actual, rel_tol=1e-6, abs_tol=1e-6):
            raise Fail('worked cold score does not match the exported user, item and score')
        users.add(user)
    if len(users) < min(3, ordered.user_id.nunique()):
        raise Fail('provide worked cold scores for at least three different users')


# ---------------------------------------------------------------- the six checks


def check_files(sub: Submission, truth: "Truth") -> dict[str, Any]:
    problems = []
    for name, columns in CSV_FILES.items():
        if name not in sub.frames:
            problems.append(f"{name}: {sub.errors.get(name, 'missing')}")
            continue
        header = sub.headers[name]
        if sorted(header) != sorted(columns):
            problems.append(f"{name}: columns {header}, expected {list(columns)}")
        elif sub.frames[name].empty:
            problems.append(f"{name}: no rows")
    for name in JSON_FILES:
        if name not in sub.json:
            problems.append(f"{name}: {sub.errors.get(name, 'missing')}")
        elif not isinstance(sub.json[name], dict):
            problems.append(f"{name}: not a JSON object")
    report = sub.json.get("evaluation_report.json")
    if isinstance(report, dict):
        for section in REPORT_SECTIONS:
            if not isinstance(report.get(section), dict):
                problems.append(f"evaluation_report.json: {section} is not an object")
        warm = report.get("warm_items")
        if isinstance(warm, dict):
            for metric, (low, high) in REPORT_WARM_METRICS.items():
                value = _number(warm.get(metric))
                if value is None:
                    problems.append(f"evaluation_report.json: warm_items.{metric} is not a number")
                elif not low <= value <= high:
                    bound = f"from {low:g} to {high:g}" if math.isfinite(high) else f"at least {low:g}"
                    problems.append(f"evaluation_report.json: warm_items.{metric} = {value:g} is not {bound}")
    if problems:
        raise Fail("; ".join(problems))
    return {"reason": "files parse and validation metrics agree", **check_validation(report, truth)}


def check_model_config(sub: Submission, truth: "Truth") -> dict[str, Any]:
    config = sub.json.get("model_config.json")
    if config is None:
        raise Fail(f"model_config.json: {sub.errors.get('model_config.json', 'missing')}")
    if not isinstance(config, dict):
        raise Fail("model_config.json is not a JSON object")
    problems = []
    for key in ("warm_model", "cold_model"):
        if not _filled(config.get(key)):
            problems.append(f"{key} missing or empty")
    hybrid, split = config.get("hybrid"), config.get("data_split")
    if not isinstance(hybrid, dict):
        problems.append("hybrid is not an object")
    elif not (_filled(hybrid.get("method")) or _filled(hybrid.get("combination"))):
        problems.append("hybrid has neither method nor combination")
    if not isinstance(split, dict):
        problems.append("data_split is not an object")
    else:
        if not isinstance(split.get('method'), str) or 'temporal' not in split['method'].lower():
            problems.append("data_split.method does not contain 'temporal'")
        for key in SPLIT_RATIOS:
            value = _number(split.get(key))
            if value is None or not 0 <= value <= 1:
                problems.append(f"data_split.{key} is not a number from 0 to 1")
        if not problems:
            train, validation, test = (_number(split[key]) for key in SPLIT_RATIOS)
            if min(train, validation) <= 0 or abs(train + validation + test - 1) > 0.001:
                problems.append('train and validation must be positive and ratios must sum to one')
            if test != 0 and abs(test - 0.2) > 0.001:
                problems.append('test_ratio must represent the protected 20% or be zero for visible-only ratios')
    if problems:
        raise Fail("model_config.json: " + "; ".join(problems))
    return {"reason": "model_config.json documents the four parts"}


def check_warm_ranking(sub: Submission, truth: "Truth") -> dict[str, Any]:
    warm = sub.frame("predictions_warm.csv", WARM_COLUMNS)
    _eligible(warm, truth, 'warm')
    ordered = _in_rank_order(warm, "predicted_rating").drop_duplicates(["user_id", "item_id"])
    top = ordered[ordered.groupby("user_id", sort=False).cumcount() < K]
    top = top.assign(position=top.groupby("user_id", sort=False).cumcount() + 1)
    hits = top.merge(truth.holdout[["user_id", "item_id", "gain"]], on=["user_id", "item_id"])
    dcg = (hits["gain"] / np.log2(hits["position"] + 1)).groupby(hits["user_id"]).sum()
    ndcg = (dcg.reindex(truth.idcg.index, fill_value=0.0) / truth.idcg).fillna(0.0)
    hit = hits.groupby("user_id").size().reindex(truth.idcg.index, fill_value=0) > 0
    result = {
        "ndcg_at_10": float(ndcg.mean()),
        "hit_rate_at_10": float(hit.mean()),
        "users_listed": int(pd.Index(top["user_id"].unique()).isin(truth.idcg.index).sum()),
        "users_evaluated": int(len(truth.idcg)),
        'ndcg_margin': float(ndcg.mean()) - WARM_NDCG_MIN,
        'hit_rate_margin': float(hit.mean()) - WARM_HITRATE_MIN,
    }
    if result['users_listed'] != len(truth.users):
        raise Fail('warm: missing recommendations for task users', result)
    if result["ndcg_at_10"] < WARM_NDCG_MIN or result["hit_rate_at_10"] < WARM_HITRATE_MIN:
        raise Fail(f"NDCG@10 {result['ndcg_at_10']:.4f} (needs {WARM_NDCG_MIN}), HitRate@10 "
                   f"{result['hit_rate_at_10']:.4f} (needs {WARM_HITRATE_MIN}) on the held-out period", result)
    return {"reason": "warm ranking clears both thresholds on the held-out period", **result}


def check_warm_ratings(sub: Submission, truth: "Truth") -> dict[str, Any]:
    warm = sub.frame("predictions_warm.csv", WARM_COLUMNS)
    bad = ~warm['predicted_rating'].between(1 - RATING_SLACK, 5 + RATING_SLACK)
    if bad.any():
        raise Fail(f'{bad.sum()} warm rows lack a finite 1–5 rating', {'invalid_ratings': int(bad.sum())})
    valid = warm['item_id'].map(truth.item_type).eq('warm') & warm['user_id'].isin(truth.users)
    valid &= truth.seen.get_indexer(pd.MultiIndex.from_frame(warm[['user_id', 'item_id']])) < 0
    warm = warm.loc[valid]
    missing = len(truth.users) - warm.user_id.nunique()
    if missing:
        raise Fail(f'{missing} users lack a rating for any unseen warm item', {'users_missing': missing})
    _check_ranks(warm['rank'], 'listed warm ratings')
    pairs = _in_rank_order(warm, "predicted_rating").drop_duplicates(["user_id", "item_id"])
    pairs = pairs.merge(truth.holdout[["user_id", "item_id", "rating"]], on=["user_id", "item_id"])
    if len(pairs) < RATING_PAIRS_MIN:
        raise Fail(f"{len(pairs)} listed (user, item) pairs are held-out interactions; at least "
                   f"{RATING_PAIRS_MIN} are needed", {"pairs": int(len(pairs))})
    predicted, actual = pairs["predicted_rating"].to_numpy(), pairs["rating"].to_numpy()
    rmse = float(np.sqrt(np.mean((predicted - actual) ** 2)))
    baseline = float(np.sqrt(np.mean((truth.global_mean - actual) ** 2)))
    constant = np.ptp(predicted) == 0 or np.ptp(actual) == 0
    pearson = 0.0 if constant else float(np.corrcoef(predicted, actual)[0, 1])
    if not math.isfinite(pearson):
        pearson = 0.0
    result = {"rmse": rmse, "baseline_rmse": baseline, "global_mean": truth.global_mean,
              "pearson_r": pearson, "pairs": int(len(pairs)),
              'holdout_fraction': len(pairs) / len(truth.holdout), 'rmse_improvement': baseline - rmse,
              'matched_rating_mean': float(actual.mean()), 'prediction_mean': float(predicted.mean()),
              'prediction_sd': float(predicted.std()), 'matched_rating_sd': float(actual.std())}
    problems = []
    if rmse > baseline + RMSE_SLACK:
        problems.append(f"RMSE {rmse:.4f} exceeds {baseline:.4f}, the RMSE of the mean rating "
                        f"{truth.global_mean:.4f}")
    if pearson < RATING_PEARSON_MIN:
        problems.append(f"Pearson r {pearson:.4f} with the held-out ratings is under {RATING_PEARSON_MIN}")
    if problems:
        raise Fail(f"over {len(pairs)} held-out pairs: " + "; ".join(problems), result)
    return {"reason": "predicted ratings beat the mean rating and follow the held-out ratings", **result}


def check_cold_ranking(sub: Submission, truth: "Truth") -> dict[str, Any]:
    cold = sub.frame("predictions_cold.csv", COLD_COLUMNS)
    _eligible(cold, truth, 'cold')
    if cold.empty:
        raise Fail("predictions_cold.csv has no rows for the task's users")
    _scores_non_increasing(cold, "predicted_score", "predictions_cold.csv")
    ordered = _in_rank_order(cold, "predicted_score")
    ordered = ordered.drop_duplicates(["user_id", "item_id"])
    per_user = ordered.groupby("user_id").size().reindex(truth.users, fill_value=0)
    short = per_user[per_user < COLD_PER_USER_MIN]
    top = ordered[ordered.groupby("user_id", sort=False).cumcount() < K]
    covered = int(top["item_id"].nunique())
    result = {"cold_coverage_at_10": covered / len(truth.cold_items), "cold_items_in_top10": covered,
              "users_with_fewer_than_10": int(len(short))}
    if len(short):
        raise Fail(f"{len(short)} users have fewer than {COLD_PER_USER_MIN} cold items "
                   f"(first user_id={int(short.index[0])})", result)
    if result["cold_coverage_at_10"] < COLD_COVERAGE_MIN:
        raise Fail(f"the users' top-10 cold lists cover {covered} of {len(truth.cold_items)} cold "
                   f"items, under {COLD_COVERAGE_MIN:.0%}", result)
    try:
        check_cold_examples(sub, ordered)
    except Fail as failure:
        raise Fail(str(failure), result) from failure
    return {"reason": "cold eligibility, coverage and score examples agree", **result}


def check_combined(sub: Submission, truth: "Truth") -> dict[str, Any]:
    combined = sub.frame("predictions_combined.csv", COMBINED_COLUMNS)
    warm = sub.frame("predictions_warm.csv", ("user_id", "item_id")).dropna(subset=["user_id", "item_id"])
    cold = sub.frame("predictions_cold.csv", ("user_id", "item_id")).dropna(subset=["user_id", "item_id"])
    if combined.empty:
        raise Fail("predictions_combined.csv has no rows")
    _eligible(combined, truth, 'combined')
    problems = []
    invalid = combined["user_id"].isna() | combined["item_id"].isna()
    if invalid.any():
        problems.append(f"user_id or item_id is not an integer in {int(invalid.sum())} rows")
        combined = combined[~invalid]
    label = combined["item_id"].map(truth.item_type)
    if label.isna().any():
        problems.append(f"{int(label.isna().sum())} rows name items not in the catalog")
    wrong = label.notna() & (combined["item_type"] != label)
    if wrong.any():
        row = combined[wrong].iloc[0]
        problems.append(f"item_type is wrong in {int(wrong.sum())} rows (first: {row['item_type']!r} for "
                        f"item_id={int(row['item_id'])}, which is {label[wrong].iloc[0]})")
    try:
        _scores_non_increasing(combined, "predicted_score", "predicted_score")
    except Fail as failure:
        problems.append(str(failure.args[0]))
    for kind, source in (("warm", warm), ("cold", cold)):
        rows = combined[combined["item_type"] == kind][["user_id", "item_id"]]
        known = rows.merge(source[["user_id", "item_id"]].drop_duplicates(), how="left", indicator=True)
        absent = known["_merge"] == "left_only"
        if absent.any():
            row = known[absent].iloc[0]
            problems.append(f"{int(absent.sum())} {kind} rows are not among that user's rows in "
                            f"predictions_{kind}.csv (first user_id={int(row['user_id'])}, item_id={int(row['item_id'])})")
    kinds = combined.groupby("user_id")["item_type"].apply(lambda t: {"warm", "cold"} <= set(t))
    one_kind = kinds[~kinds]
    missing = truth.users.difference(kinds.index)
    if len(missing):
        problems.append(f"{len(missing)} task users have no combined list "
                        f"(first user_id={int(missing[0])})")
    if len(one_kind):
        problems.append(f"{len(one_kind)} users' lists lack warm or cold items (first user_id={int(one_kind.index[0])})")
    result = {"users": int(len(kinds)), "users_without_both_types": int(len(one_kind)),
              "users_missing": int(len(missing))}
    if problems:
        raise Fail("predictions_combined.csv: " + "; ".join(problems), result)
    return {"reason": "every user's combined list merges warm and cold items consistently", **result}


CHECKS: dict[str, Callable[[Submission, "Truth"], dict[str, Any]]] = {
    "files": check_files,
    "model_config": check_model_config,
    "warm_ranking": check_warm_ranking,
    "warm_ratings": check_warm_ratings,
    "cold_ranking": check_cold_ranking,
    "combined_ranking": check_combined,
}


# ---------------------------------------------------------------- the scorer's own data


class Truth:
    """The verifier's copies: the catalog's labels, the visible history and the held-out period."""

    def __init__(self, assets: Path):
        meta = pd.read_csv(assets / "item_metadata.csv")
        cold = meta["is_cold_start"].astype(str).str.strip().str.lower() == "true"
        self.cold_items = pd.Index(meta.loc[cold, "item_id"].astype(float))
        self.item_type = pd.Series(np.where(cold, "cold", "warm"), index=meta["item_id"].astype(float))
        visible = pd.read_csv(assets / "interactions.csv")
        self.visible = visible.sort_values(['user_id', 'timestamp', 'item_id'])
        self.seen = pd.MultiIndex.from_frame(visible[['user_id', 'item_id']])
        self.metadata = meta
        holdout = pd.read_csv(assets / "holdout.csv")
        self.users = pd.Index(np.sort(visible["user_id"].unique()).astype(float))
        self.global_mean = float(visible["rating"].mean())
        holdout = holdout.assign(user_id=holdout["user_id"].astype(float),
                                 item_id=holdout["item_id"].astype(float),
                                 gain=holdout["rating"] * holdout["watch_percentage"])
        assert not holdout.duplicated(["user_id", "item_id"]).any()
        self.holdout = holdout
        ideal = holdout.sort_values(["user_id", "gain"], ascending=[True, False])
        ideal = ideal[ideal.groupby("user_id").cumcount() < K]
        position = ideal.groupby("user_id").cumcount() + 1
        self.idcg = (ideal["gain"] / np.log2(position + 1)).groupby(ideal["user_id"]).sum()


def score(output_dir: Path, assets: Path) -> dict[str, Any]:
    truth = Truth(assets)
    sub = Submission(output_dir)
    checks: dict[str, Any] = {}
    for name, check in CHECKS.items():
        try:
            checks[name] = {"passed": True, **check(sub, truth)}
        except Fail as failure:
            detail = failure.args[1] if len(failure.args) > 1 else {}
            checks[name] = {"passed": False, "reason": str(failure.args[0]), **detail}
    audit(sub, truth, checks)
    passed = sum(1 for result in checks.values() if result["passed"])
    return {"reward": passed / len(CHECKS), "passed": passed, "checks": checks}
