"""Reference solution: per-replication ITE estimation for IHDP-100, refit at prediction time.

usage: ite_solver.py --train TRAIN.csv --test-dir DIR --out OUT.csv --artifacts DIR

For each replication, three candidate outcome models are fitted on that replication's 672
training rows and compared by 5-fold cross-validated factual mean squared error:

- structural: mu0 = exp(a0 + x b), mu1 = a1 + x b, one slope vector b shared by both arms,
  fitted jointly by nonlinear least squares with a light ridge on b (the control outcomes are
  positive and skewed, the treated ones linear in the same covariates);
- t_learner_ridge: a ridge regression per arm (RidgeCV);
- s_learner_ridge: one ridge regression on the covariates, the treatment and their products.

The candidate with the lowest factual MSE summed over the 100 replications is refit on each
replication's full training rows and predicts mu0 and mu1 for its test rows. The artifacts
report the selection, logistic-propensity overlap in 5 quantile bins per replication and the
predicted effects by covariate subgroups.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy.optimize import least_squares
from sklearn.linear_model import LogisticRegression, RidgeCV
from sklearn.model_selection import StratifiedKFold

X = [f"x{i}" for i in range(1, 26)]
RIDGE = 0.05
ALPHAS = np.logspace(-3, 3, 13)


class Structural:
    name = "structural_exp_control_linear_treated_shared_slopes"

    def fit(self, x, t, y):
        y0, y1 = y[t == 0], y[t == 1]
        log_y0 = np.log(max(float(y0.mean()), 1e-3))

        def residuals(p):
            lin = x @ p[2:]
            mu = np.where(t == 1, p[1] + lin, np.exp(np.clip(p[0] + lin, -30, 30)))
            return np.r_[mu - y, np.sqrt(RIDGE) * p[2:]]

        def jacobian(p):
            lin = x @ p[2:]
            e = np.exp(np.clip(p[0] + lin, -30, 30))
            rows = np.empty((len(y), 2 + x.shape[1]))
            rows[:, 0] = np.where(t == 0, e, 0.0)
            rows[:, 1] = np.where(t == 1, 1.0, 0.0)
            rows[:, 2:] = x * np.where(t == 1, 1.0, e)[:, None]
            return np.r_[rows, np.c_[np.zeros((x.shape[1], 2)), np.sqrt(RIDGE) * np.eye(x.shape[1])]]

        starts = [np.r_[log_y0, float(y1.mean()), np.zeros(x.shape[1])],
                  np.r_[log_y0, log_y0 + 4.0, np.zeros(x.shape[1])]]
        best = None
        for start in starts:
            fit = least_squares(residuals, start, jac=jacobian, method="trf", max_nfev=2000)
            if best is None or fit.cost < best.cost:
                best = fit
        self.p = best.x
        return self

    def predict(self, x):
        lin = x @ self.p[2:]
        return np.exp(np.clip(self.p[0] + lin, -30, 30)), self.p[1] + lin


class TLearnerRidge:
    name = "t_learner_ridge"

    def fit(self, x, t, y):
        self.arms = [RidgeCV(alphas=ALPHAS).fit(x[t == arm], y[t == arm]) for arm in (0, 1)]
        return self

    def predict(self, x):
        return self.arms[0].predict(x), self.arms[1].predict(x)


class SLearnerRidge:
    name = "s_learner_ridge_interactions"

    @staticmethod
    def _design(x, t):
        t = np.asarray(t, float)[:, None]
        return np.c_[x, t, x * t]

    def fit(self, x, t, y):
        self.model = RidgeCV(alphas=ALPHAS).fit(self._design(x, t), y)
        return self

    def predict(self, x):
        n = len(x)
        return self.model.predict(self._design(x, np.zeros(n))), self.model.predict(self._design(x, np.ones(n)))


CANDIDATES = (Structural, TLearnerRidge, SLearnerRidge)


def _factual(model, x, t):
    mu0, mu1 = model.predict(x)
    return np.where(t == 1, mu1, mu0)


def replication_work(replication, train, test):
    x, t, y = train[X].to_numpy(float), train.treatment.to_numpy(int), train.y_factual.to_numpy(float)
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=replication)
    sse = np.zeros(len(CANDIDATES))
    validation = []
    for fold, (fit_idx, held_idx) in enumerate(folds.split(x, t)):
        for k, candidate in enumerate(CANDIDATES):
            model = candidate().fit(x[fit_idx], t[fit_idx], y[fit_idx])
            factual_hat = _factual(model, x[held_idx], t[held_idx])
            sse[k] += float(np.sum((factual_hat - y[held_idx]) ** 2))
            validation.append(train.iloc[held_idx][['replication', 'unit_id']].assign(
                candidate_id=f'C{k + 1}', fold=f'{replication}-{fold}', factual_hat=factual_hat,
                used_for_fit=np.isin(held_idx, fit_idx)))
    fitted = [candidate().fit(x, t, y) for candidate in CANDIDATES]
    predictions = [model.predict(test[X].to_numpy(float)) for model in fitted]

    propensity = LogisticRegression(C=1.0, max_iter=5000).fit(x, t).predict_proba(x)[:, 1]
    bins = pd.qcut(pd.Series(propensity).rank(method="first"), 5, labels=False).to_numpy()
    overlap = [{"replication": replication, "bin_id": b, "propensity_mean": float(propensity[bins == b].mean()),
                "n_treated": int(t[bins == b].sum()), "n_control": int((1 - t[bins == b]).sum())}
               for b in range(5)]
    units = train[['replication', 'unit_id']].assign(bin_id=bins, propensity=propensity)
    return replication, sse, len(y), predictions, overlap, pd.concat(validation), units


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", required=True)
    parser.add_argument("--test-dir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--artifacts", required=True)
    args = parser.parse_args()

    train = pd.read_csv(args.train)
    test = pd.read_csv(Path(args.test_dir) / "test.csv")
    groups = {r: rows for r, rows in test.groupby("replication", sort=True)}
    results = Parallel(n_jobs=4, backend="loky")(
        delayed(replication_work)(r, train[train.replication == r], rows) for r, rows in groups.items())

    sse = np.sum([res[1] for res in results], axis=0)
    rows_used = int(sum(res[2] for res in results))
    chosen = int(np.argmin(sse))
    parts = []
    for replication, _, _, predictions, *_ in results:
        rows = groups[replication]
        mu0, mu1 = predictions[chosen]
        parts.append(pd.DataFrame({"replication": replication, "unit_id": rows.unit_id.to_numpy(),
                                   "mu0_hat": mu0, "mu1_hat": mu1}))
    out = pd.concat(parts, ignore_index=True)
    out["ite_hat"] = out.mu1_hat - out.mu0_hat
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(args.out, index=False)

    artifacts = Path(args.artifacts)
    artifacts.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"candidate_id": f"C{k + 1}", "method_name": candidate.name,
                   "measured_method": candidate.name, "evaluation": "held_out",
                   "objective": "mse", "selection_objective": float(sse[k] / rows_used), "selected": k == chosen,
                   "valid_rows": rows_used} for k, candidate in enumerate(CANDIDATES)]
                 ).to_csv(artifacts / "model_selection.csv", index=False)
    pd.DataFrame([row for res in results for row in res[4]]).to_csv(artifacts / "overlap_diagnostics.csv", index=False)
    pd.concat([res[5] for res in results]).to_csv(artifacts / 'validation.csv', index=False)
    pd.concat([res[6] for res in results]).to_csv(artifacts / 'overlap_units.csv', index=False)
    joined = out.merge(test[["replication", "unit_id", "x7", "x10", "x14"]], on=["replication", "unit_id"])
    subgroups = []
    for name in ("x7", "x10", "x14"):
        for value, rows in joined.groupby(name):
            subgroups.append({"subgroup_name": name, "subgroup_value": value, "n": len(rows),
                              "mean_ite_hat": float(rows.ite_hat.mean()), "std_ite_hat": float(rows.ite_hat.std(ddof=0))})
    pd.DataFrame(subgroups).to_csv(artifacts / "subgroup_ite.csv", index=False)
    (artifacts / "run_notes.txt").write_text(
        f"Method: per-replication outcome models refit from input/train.csv; selected {CANDIDATES[chosen].name}.\n"
        "Validation: 5-fold cross-validation per replication, minimizing pooled factual mean squared error "
        "over held-out observations (model_selection.csv).\n"
        "Overlap: logistic-regression propensity scores on each replication's training rows, five quantile bins "
        "with treated and control counts (overlap_diagnostics.csv).\n"
        "Subgroup: mean and population standard deviation of ite_hat by x7, x10 and x14 (subgroup_ite.csv).\n")


if __name__ == "__main__":
    main()
