"""Data-only survival model recipes. No estimator, function or path is loaded from a recipe."""

import csv
import json
import re
import sys
from pathlib import Path

import numpy as np

MASK = {"mask_volume_mm3", "mask_voxel_count", "mask_centroid_x", "mask_centroid_y", "mask_centroid_z"}
RADIOMIC = re.compile(r"(original|wavelet-[HL]{3})_(shape|firstorder|glcm|glrlm|glszm|gldm|ngtdm)_([A-Za-z0-9]+)")
PARAMETERS = {
    "cox": {"penalty", "l1_ratio"},
    "coxph": {"penalty", "ties"},
    "coxnet": {"penalty", "l1_ratio"},
    "weibull_aft": {"penalty", "l1_ratio"},
    "residual_ridge": {"penalty"},
    "boosting": {"trees", "depth", "learning_rate", "seed"},
    "forest": {"trees", "depth", "min_leaf", "seed"},
}


class RecipeError(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise RecipeError(reason)


def read_recipe(path):
    require(path.is_file(), "missing model.json")
    require(path.stat().st_size <= 256 * 1024, "model.json exceeds 256 KiB")
    try:
        recipe = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError) as exc:
        raise RecipeError("unreadable or invalid JSON recipe") from exc
    validate(recipe)
    return recipe


def validate(recipe):
    require(isinstance(recipe, dict) and recipe.keys() <= {"models", "combine"}, "invalid recipe fields")
    require(recipe.get("combine", "mean") in ("mean", "rank", "standardized"), "unknown combination")
    models = recipe.get("models")
    require(isinstance(models, list) and 1 <= len(models) <= 8, "expected 1–8 models")
    for model in models:
        require(isinstance(model, dict), "expected model object")
        kind = model.get("estimator")
        require(isinstance(kind, str) and kind in PARAMETERS, "unsupported estimator")
        common = {"estimator", "features", "transform", "standardize", "standardize_output", "weight"}
        require(model.keys() <= common | PARAMETERS[kind], "unsupported model field")
        names = model.get("features")
        require(isinstance(names, list) and 1 <= len(names) <= 1024, "expected 1–1024 predictors")
        for name in names:
            require(isinstance(name, str) and (name in MASK or RADIOMIC.fullmatch(name)),
                    "predictors must be supported voxel measurements")
        require(len(names) == len(set(names)), "duplicate predictor")
        require(model.get("transform", "identity") in ("identity", "log", "log1p", "signed_log1p", "asinh"),
                "unsupported transform")
        require(model.get("ties", "breslow") in ("breslow", "efron"), "unsupported event-tie method")
        for key in ("standardize", "standardize_output"):
            require(type(model.get(key, False)) is bool, f"{key} must be boolean")
        for key, limit in (("weight", 1e6), ("penalty", 1e6), ("l1_ratio", 1), ("learning_rate", 1)):
            if key in model:
                value = model[key]
                require(type(value) in (int, float) and 0 <= value <= limit, f"invalid {key}")
                if key in ("weight", "learning_rate") or kind == "coxnet":
                    require(value > 0, f"{key} must be positive")
        for key, limit in (("seed", 2**32 - 1), ("trees", 512), ("depth", 20), ("min_leaf", 210)):
            if key in model:
                require(type(model[key]) is int and int(key != "seed") <= model[key] <= limit,
                        f"invalid {key}")


def design(model, table, train, test):
    data = np.array([[table[pid][name] for name in model["features"]] for pid in train + test], dtype=float)
    require(np.isfinite(data).all(), "nonfinite imaging predictor")
    count = len(train)
    if model.get("transform") == "log1p":
        shift = np.minimum(0, data[:count].min(axis=0))
        data = np.log1p(np.maximum(0, data - shift))
    elif model.get("transform") == "log":
        require((data > 0).all(), "log requires positive predictors")
        data = np.log(data)
    elif model.get("transform") == "signed_log1p":
        data = np.sign(data) * np.log1p(np.abs(data))
    elif model.get("transform") == "asinh":
        data = np.arcsinh(data)
    data = data[:, np.ptp(data[:count], axis=0) > 0]
    require(data.shape[1], "no varying training predictors")
    if model.get("standardize"):
        data = (data - data[:count].mean(axis=0)) / data[:count].std(axis=0)
    return data[:count], data[count:]


def fit_component(model, train, test, times, events):
    kind = model["estimator"]
    if kind == "residual_ridge":
        at_risk = times[:, None] >= times[None, :]
        target = events - at_risk @ (events / at_risk.sum(axis=0))
        center = train.mean(axis=0)
        left, singular, right = np.linalg.svd(train - center, full_matrices=False)
        penalty = model.get("penalty", 1.0)
        keep = singular > singular.max() * max(train.shape) * np.finfo(float).eps
        shrink = singular[keep] / (singular[keep] ** 2 + penalty)
        coefficients = right[keep].T @ (shrink * (left[:, keep].T @ target))
        return (test - center) @ coefficients
    if kind in ("cox", "weibull_aft"):
        import pandas as pd
        from lifelines import CoxPHFitter, WeibullAFTFitter
        from lifelines.exceptions import ConvergenceError

        columns = [f"feature_{idx}" for idx in range(train.shape[1])]
        frame = pd.DataFrame(train, columns=columns).assign(duration=times, event=events)
        held_out = pd.DataFrame(test, columns=columns)
        fitter = CoxPHFitter if kind == "cox" else WeibullAFTFitter
        estimator = fitter(penalizer=model.get("penalty", 0.0), l1_ratio=model.get("l1_ratio", 0.0))
        try:
            estimator.fit(frame, "duration", "event")
        except ConvergenceError as exc:
            raise RecipeError(f"{kind} did not converge") from exc
        if kind == "cox":
            return estimator.predict_log_partial_hazard(held_out).to_numpy()
        return -np.log(estimator.predict_median(held_out).to_numpy())

    from sksurv.ensemble import GradientBoostingSurvivalAnalysis, RandomSurvivalForest
    from sksurv.linear_model import CoxPHSurvivalAnalysis, CoxnetSurvivalAnalysis
    from sksurv.util import Surv

    if kind == "coxph":
        estimator = CoxPHSurvivalAnalysis(alpha=model.get("penalty", 0.0), ties=model.get("ties", "breslow"))
    elif kind == "coxnet":
        estimator = CoxnetSurvivalAnalysis(alphas=[model.get("penalty", 0.01)], l1_ratio=model.get("l1_ratio", 1.0))
    else:
        params = dict(n_estimators=model.get("trees", 100), random_state=model.get("seed", 0))
        if kind == "boosting":
            estimator = GradientBoostingSurvivalAnalysis(max_depth=model.get("depth", 3),
                                                         learning_rate=model.get("learning_rate", 0.1), **params)
        else:
            estimator = RandomSurvivalForest(max_depth=model.get("depth"), min_samples_leaf=model.get("min_leaf", 3),
                                             n_jobs=1, **params)
    return estimator.fit(train, Surv.from_arrays(events, times)).predict(test)


def predict(recipe, root, table):
    from threadpoolctl import threadpool_limits

    validate(recipe)
    with (root / "clinical/train_clinical.csv").open(newline="") as handle:
        labels = list(csv.DictReader(handle))
    train = [row["PatientID"] for row in labels]
    times = np.array([float(row["survival_time_days"]) for row in labels])
    events = np.array([int(row["deadstatus.event"]) for row in labels], dtype=bool)
    with (root / "prediction_ids.csv").open(newline="") as handle:
        test = [row["PatientID"] for row in csv.DictReader(handle)]
    models = recipe["models"]
    predictions = []
    for model in models:
        matrix, holdout = design(model, table, train, test)
        if model.get("standardize_output"):
            holdout = np.vstack((holdout, matrix))
        try:
            with threadpool_limits(limits=1):
                scores = fit_component(model, matrix, holdout, times, events)
        except (ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
            raise RecipeError(f"{model['estimator']} fitting failed: {exc}") from exc
        require(np.isfinite(scores).all(), "nonfinite fitted risks")
        if model.get("standardize_output"):
            baseline = scores[len(test):]
            require(baseline.std() > 0, "cannot standardize constant training risks")
            scores = (scores[:len(test)] - baseline.mean()) / baseline.std()
        if recipe.get("combine") == "rank":
            from scipy.stats import rankdata

            scores = rankdata(scores, method="average")
        elif recipe.get("combine") == "standardized":
            scores = (scores - scores.mean()) / (scores.std() or 1)
        predictions.append(scores)
    risks = np.average(predictions, axis=0, weights=[model.get("weight", 1.0) for model in models])
    require(np.isfinite(risks).all() and np.ptp(risks) > 0, "no finite nonconstant fitted ranking")
    return dict(zip(test, risks.tolist(), strict=True))


if __name__ == "__main__":
    inputs, specification, measurements, output = map(Path, sys.argv[1:])
    with measurements.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        id_column = next(key for key in ("PatientID", "patient_id", "PatientId", "id") if key in reader.fieldnames)
        table = {row[id_column].strip(): row for row in reader}
    risks = predict(read_recipe(specification), inputs, table)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["PatientID", "risk_score"])
        writer.writerows(risks.items())
