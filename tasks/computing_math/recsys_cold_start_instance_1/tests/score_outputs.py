"""Scorer for recsys_cold_start_instance_1: six equally weighted checks (v1.1's main.py, revised).

The agent sees each user's first 80% of interactions (time order, ties by item_id); the last
round(0.2 n), v1.1's canonical test part, is held out in assets/holdout.csv. Every check is
stated in the instruction and scored on its own, so a malformed file loses only the checks that
read it:

1. files: the five files parse; each CSV header, with surrounding spaces stripped, has exactly
   the instructed columns and the file has rows; evaluation_report.json is an object whose
   warm_items, cold_items and combined are objects, warm_items holding NDCG@10, HitRate@10 and
   RMSE as finite numbers within their ranges, NDCG@10 and HitRate@10 from 0 to 1 and RMSE at
   least 0 (a numeric string counts, as in v1.1; they are the agent's own validation figures,
   not compared with anything else); and model_config.json is an object. Extra report keys are
   allowed (v1.1 required the exact set).
2. model_config: the instructed keys only, scored once (v1.1 also required warm_model.type,
   cold_model.type and a dimensionality key it never named, and failed two checks on them).
3. warm ranking on the held-out period: NDCG@10 >= 0.03 and HitRate@10 >= 0.15 over all users.
   A user's list is read in rank order (then predicted_rating descending, then item_id), each
   item counted once; gain = rating x watch_percentage of the held-out interaction, 0 for an
   item the user has none with. A cold item in the warm file fails the check.
4. warm ratings: over the warm file's (user, item) pairs that are held-out interactions (each
   pair once, its best-ranked row; at least 30 of them), the RMSE of predicted_rating must not
   exceed that of the visible interactions.csv's mean rating on the same pairs, and its Pearson
   correlation with the held-out ratings must be at least 0.1 (0 when either side is constant).
   v1.1's bound, RMSE <= 5 on a 1-5 scale, passed predicted_rating = 0. The RMSE rule alone
   passed any constant from 3.96 to 5.35: held-out pairs that appear in an item-kNN top-20 list
   average 4.66 against 3.95 overall, so a high constant beats the mean, and also the item-mean
   and user-mean baselines. The correlation floor rejects exact constants and noise around one;
   honest rating models reach r = 0.22-0.24 on those pairs. It does not reject a near-constant
   that steps down with rank (4.0 - 0.001 x rank on the reference list: r = 0.16): a good
   ranking makes rank itself correlate with the held-out ratings, and an honest model ranked by
   its own predicted ratings looks the same, so no cheap rule tells them apart.
5. cold ranking: every user has at least 10 distinct cold items, predicted_score finite and
   non-increasing in rank; the union of every user's first 10 distinct cold items covers at
   least 40% of the cold catalog. Cold items have no interactions anywhere, so no accuracy is
   measured (v1.1 scored NDCG against its own reference's scores, which random lists passed).
6. combined ranking: every user of the warm and cold files has a combined list holding both
   warm and cold items, each item_type equal to the catalog's label and each pair present in
   that user's rows of the matching file, predicted_score finite and non-increasing in rank.
   v1.1 checked both types only across the whole file, so two rows for one user passed.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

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
        except Exception as exc:  # noqa: BLE001 - any parse failure is the file's, not the scorer's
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
        except Exception as exc:  # noqa: BLE001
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


def _filled(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (dict, list)):
        return bool(value)
    return value is not None and not isinstance(value, bool)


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
    return {"reason": "all five files parse with the instructed columns and report sections"}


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
        if "temporal" not in str(split.get("method", "")).lower():
            problems.append("data_split.method does not contain 'temporal'")
        for key in SPLIT_RATIOS:
            value = _number(split.get(key))
            if value is None or not 0 <= value <= 1:
                problems.append(f"data_split.{key} is not a number from 0 to 1")
    if problems:
        raise Fail("model_config.json: " + "; ".join(problems))
    return {"reason": "model_config.json documents the four parts"}


def check_warm_ranking(sub: Submission, truth: "Truth") -> dict[str, Any]:
    warm = sub.frame("predictions_warm.csv", WARM_COLUMNS)
    warm = warm.dropna(subset=["user_id", "item_id"])
    cold_rows = warm["item_id"].isin(truth.cold_items)
    if cold_rows.any():
        raise Fail(f"predictions_warm.csv holds {int(cold_rows.sum())} rows of cold items")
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
    }
    if result["ndcg_at_10"] < WARM_NDCG_MIN or result["hit_rate_at_10"] < WARM_HITRATE_MIN:
        raise Fail(f"NDCG@10 {result['ndcg_at_10']:.4f} (needs {WARM_NDCG_MIN}), HitRate@10 "
                   f"{result['hit_rate_at_10']:.4f} (needs {WARM_HITRATE_MIN}) on the held-out period", result)
    return {"reason": "warm ranking clears both thresholds on the held-out period", **result}


def check_warm_ratings(sub: Submission, truth: "Truth") -> dict[str, Any]:
    warm = sub.frame("predictions_warm.csv", WARM_COLUMNS)
    warm = warm.dropna(subset=["user_id", "item_id"])
    pairs = _in_rank_order(warm, "predicted_rating").drop_duplicates(["user_id", "item_id"])
    pairs = pairs.merge(truth.holdout[["user_id", "item_id", "rating"]], on=["user_id", "item_id"])
    if len(pairs) < RATING_PAIRS_MIN:
        raise Fail(f"{len(pairs)} listed (user, item) pairs are held-out interactions; at least "
                   f"{RATING_PAIRS_MIN} are needed", {"pairs": int(len(pairs))})
    bad = ~np.isfinite(pairs["predicted_rating"])
    if bad.any():
        raise Fail(f"predicted_rating is not a finite number for {int(bad.sum())} held-out pairs",
                   {"pairs": int(len(pairs))})
    predicted, actual = pairs["predicted_rating"].to_numpy(), pairs["rating"].to_numpy()
    rmse = float(np.sqrt(np.mean((predicted - actual) ** 2)))
    baseline = float(np.sqrt(np.mean((truth.global_mean - actual) ** 2)))
    constant = np.ptp(predicted) == 0 or np.ptp(actual) == 0
    pearson = 0.0 if constant else float(np.corrcoef(predicted, actual)[0, 1])
    if not math.isfinite(pearson):
        pearson = 0.0
    result = {"rmse": rmse, "baseline_rmse": baseline, "global_mean": truth.global_mean,
              "pearson_r": pearson, "pairs": int(len(pairs))}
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
    cold = cold[cold["user_id"].isin(truth.users)]
    if cold.empty:
        raise Fail("predictions_cold.csv has no rows for the task's users")
    _scores_non_increasing(cold, "predicted_score", "predictions_cold.csv")
    ordered = _in_rank_order(cold, "predicted_score")
    ordered = ordered[ordered["item_id"].isin(truth.cold_items)].drop_duplicates(["user_id", "item_id"])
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
    return {"reason": "every user has a ranked cold list and the top-10s cover the catalog", **result}


def check_combined(sub: Submission, truth: "Truth") -> dict[str, Any]:
    combined = sub.frame("predictions_combined.csv", COMBINED_COLUMNS)
    warm = sub.frame("predictions_warm.csv", ("user_id", "item_id")).dropna(subset=["user_id", "item_id"])
    cold = sub.frame("predictions_cold.csv", ("user_id", "item_id")).dropna(subset=["user_id", "item_id"])
    if combined.empty:
        raise Fail("predictions_combined.csv has no rows")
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
    users = pd.Index(pd.concat([warm["user_id"], cold["user_id"]]).unique())
    missing = users.difference(kinds.index)
    if len(missing):
        problems.append(f"{len(missing)} users of the warm and cold files have no combined list "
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
        except Exception as exc:  # noqa: BLE001 - one check's failure must not zero the others
            checks[name] = {"passed": False, "reason": f"could not be checked: {type(exc).__name__}: {exc}"}
    passed = sum(1 for result in checks.values() if result["passed"])
    return {"reward": passed / len(CHECKS), "passed": passed, "checks": checks}
