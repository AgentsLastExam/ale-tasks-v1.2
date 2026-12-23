"""Reproduce the final scores from permitted inputs, independently of submitted code."""

import json
import re
from fnmatch import fnmatchcase

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression, PoissonRegressor, Ridge
from sklearn.model_selection import KFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from scoring import OUTCOMES, k_of


MODELS = {
    "linear": (LinearRegression, {"fit_intercept"}),
    "ridge": (Ridge, {"alpha", "fit_intercept"}),
    "poisson": (PoissonRegressor, {"alpha", "fit_intercept", "max_iter", "tol", "solver"}),
    "hist": (HistGradientBoostingRegressor, {"loss", "learning_rate", "max_iter", "max_leaf_nodes",
                                            "max_depth", "min_samples_leaf", "l2_regularization",
                                            "early_stopping", "random_state"}),
    "extra": (ExtraTreesRegressor, {"n_estimators", "max_depth", "min_samples_leaf", "max_features",
                                   "random_state"}),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(spec, allowed):
    require(isinstance(spec, dict) and not spec.keys() - allowed, "unexpected recipe fields")


def unique_keys(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate recipe field")
    return result


def bounded(value, lower, upper):
    require(type(value) is int and lower <= value <= upper, f"expected integer {lower}..{upper}")
    return value


def predict(spec, features, targets, train, budget):
    model = spec["model"]
    common = {"model", "features", "weight", "percentile"}
    fields(spec, common if model == "column" else common | {
        "target", "params", "standardize", "folds", "seed", "train", "holdout"})
    columns = []
    require(isinstance(spec["features"], list) and spec["features"], "expected a list of features")
    for pattern in spec["features"]:
        matches = [col for col in features.columns if fnmatchcase(col, pattern)]
        require(matches and not set(matches).intersection(columns), "unknown, forbidden or repeated feature")
        columns.extend(matches)
    if model == "column":
        require(len(columns) == 1, "column rule needs one feature")
        return features[columns[0]].to_numpy(float)

    require(model in MODELS, "unknown model")
    require(spec["target"] in targets, "target must be a training outcome")
    estimator, allowed = MODELS[model]
    params = spec.get("params", {})
    fields(params, allowed)
    params = params.copy()
    require(all(type(value) in (str, int, float, bool) for value in params.values()), "expected scalar parameters")
    if model in ("hist", "extra"):
        bounded(params.setdefault("random_state", 0), 0, 2**32 - 1)
    if model == "hist":
        bounded(params.get("max_leaf_nodes", 31), 2, 63)
    if model == "extra":
        bounded(params.get("min_samples_leaf", 1), 1, len(train))
    folds = bounded(spec.get("folds", 1), 1, 10)
    seed = bounded(spec.get("seed", 0), 0, 2**32 - 1)
    train_mode = spec.get("train", "oof" if folds > 1 else "full")
    hold_mode = spec.get("holdout", "full")
    require(train_mode in ("full", "mean", "oof") and hold_mode in ("full", "mean"), "invalid scoring mode")
    modes = {train_mode, hold_mode}
    require((folds == 1) == (modes == {"full"}), "folds and scoring modes disagree")
    fits = int("full" in modes) + (folds if folds > 1 else 0)
    if model in ("hist", "extra", "poisson"):
        size = bounded(params.get("n_estimators" if model == "extra" else "max_iter", 100), 1, 1000)
        budget[model] -= size * fits
        require(budget[model] >= 0, "replay fit budget exceeded")
        if model == "extra":
            require(size <= 250 * params.get("min_samples_leaf", 1), "forest too large for replay")
            # Forest predictions add trees in completion order across workers.
            # Even a one-ulp difference can split exact ties before percentile ranking.
            params["n_jobs"] = 1
    scaling = spec.get("standardize", False)
    require(type(scaling) is bool or scaling == "training", "invalid scaling mode")
    matrix = features[columns].to_numpy(float)
    labels = targets[spec["target"]].to_numpy(float)
    if scaling == "training":
        matrix = StandardScaler().fit(matrix[train]).transform(matrix)

    def fit_rows(indices):
        fitted = estimator(**params)
        if scaling is True:
            fitted = make_pipeline(StandardScaler(), fitted)
        return fitted.fit(matrix[train[indices]], labels[indices]).predict(matrix)

    results = {}
    if "full" in modes:
        results["full"] = fit_rows(np.arange(len(train)))
    if folds > 1:
        results["mean"] = np.zeros(len(matrix))
        results["oof"] = np.zeros(len(matrix))
        for fitting, validation in KFold(folds, shuffle=True, random_state=seed).split(train):
            values = fit_rows(fitting)
            results["mean"] += values / folds
            results["oof"][train[validation]] = values[train[validation]]
    result = results[hold_mode].copy()
    result[train] = results[train_mode][train]
    return result


def replay(recipe, features, targets, train):
    require(isinstance(recipe, dict), "expected recipe object")
    recipe = recipe.copy()
    decimals = recipe.pop("decimals", None)
    if "terms" in recipe:
        fields(recipe, {"terms"})
        terms = recipe["terms"]
    else:
        terms = [recipe]
    require(isinstance(terms, list) and 1 <= len(terms) <= 8, "expected 1..8 terms")
    budget = {"extra": 1000, "hist": 4000, "poisson": 4000}
    score = np.zeros(len(features))
    for term in terms:
        values = predict(term, features, targets, train, budget)
        require(type(term.get("percentile", False)) is bool, "percentile must be boolean")
        if term.get("percentile"):
            values = pd.Series(values).rank(method="average", pct=True).to_numpy()
        weight = term.get("weight", 1)
        require(type(weight) in (int, float), "expected scalar weight")
        score += weight * values
    if decimals is not None:
        if decimals in ("floor", "ceil"):
            score = np.floor(score) if decimals == "floor" else np.ceil(score)
        else:
            score = np.round(score, bounded(decimals, 0, 15))
    require(np.isfinite(score).all(), "nonfinite replay")
    return score


def compare(cohort, actual, expected):
    results = {}
    for split, mask in (("train", ~cohort.holdout), ("holdout", cohort.holdout)):
        members = np.flatnonzero(mask)
        size = k_of(len(members))
        mismatch = ~np.isclose(actual[mask], expected[mask], atol=1e-6, rtol=1e-6)
        changed = set(cohort.top(actual, members, size)) - set(cohort.top(expected, members, size))
        results[split + "_score_mismatches"] = int(mismatch.sum())
        results[split + "_group_changes"] = len(changed)
    return {"mode": "replay", "matched": int(not any(results.values())), **results}


def check_recipe(report, cohort, actual):
    report = report.replace("\r\n", "\n")
    blocks = re.findall(r"^[ \t]*```scoring-recipe[ \t]*\n(.*?)^[ \t]*```[ \t]*$", report, re.M | re.S)
    train = np.flatnonzero(~cohort.holdout)
    columns = [col for col in cohort.frame if col.endswith("_tm1")] + ["dem_female", "risk_score_t"]
    features = cohort.frame[columns]
    targets = cohort.frame[list(OUTCOMES)].iloc[train]
    try:
        require(len(blocks) == 1, "expected one scoring-recipe block for independent numerical replay")
        spec = json.loads(blocks[0], object_pairs_hook=unique_keys)
        expected = replay(spec, features, targets, train)
    except (KeyError, ValueError, TypeError, OverflowError, RecursionError, np.linalg.LinAlgError) as exc:
        return {"mode": "replay", "matched": 0, "reason": str(exc)[:250]}
    return compare(cohort, actual, expected)
