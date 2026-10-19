"""Derive Table 2 OLS point estimates from the unchanged archived Stata workflow.

Grouping observations with identical regressors preserves X'X and X'y exactly.
Outcome-specific counts implement the original regressions' listwise deletion.
No survey weights, recodes, or additional sample restrictions are introduced.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import time
import zipfile

import numpy as np
import pandas as pd
import scipy
from scipy import linalg, sparse
from scipy.sparse.linalg import lsqr

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "output"
ARCHIVE = OUT / "archive/Replication_Files"
RAW = ARCHIVE / "raw_data"
KEYS = ["bpl", "birthyr", "age", "black", "female", "year"]
OUTCOMES = [
    ("Income", "cpi_incwage"),
    ("Income if >0", "cpi_incwage_no0"),
    ("ln Income", "ln_cpi_income"),
    ("Poverty", "poverty100"),
    ("Employed", "employed"),
    ("Hours worked", "hrs_worked"),
]
START = time.monotonic()


def log(message):
    text = f"[{time.monotonic() - START:9.2f}s] {message}"
    print(text, flush=True)
    with (OUT / "derivation_log.txt").open("a") as f:
        f.write(text + "\n")


def f32(value):
    # Stata evaluates numeric expressions in double, then stores gen's default float.
    return np.asarray(value, dtype=np.float32).astype(np.float64)


def check_sources():
    manifest = {}
    for path in sorted((BASE / "input").rglob("*")):
        if path.is_file():
            with path.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256") if hasattr(hashlib, "file_digest") else None
                if digest is None:
                    digest = hashlib.sha256()
                    for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
                        digest.update(block)
            manifest[str(path.relative_to(BASE))] = digest.hexdigest()
    (OUT / "input_sha256.json").write_text(json.dumps(manifest, indent=2) + "\n")
    with zipfile.ZipFile(BASE / "input/replication_package.zip") as archive:
        for name in archive.namelist():
            if name.endswith(".do"):
                assert archive.read(name) == (OUT / "archive" / name).read_bytes()
    log("Input SHA256 inventory saved; all extracted Stata scripts equal archived bytes.")


def incidence():
    d = pd.read_stata(RAW / "case_counts_population.dta", convert_categoricals=False)
    d = d[d.year.between(1952, 1963)].copy()
    d["measles_rate"] = f32(d.measles.to_numpy(dtype=float) / d.population.to_numpy(dtype=float) * 100000)
    wide = d.pivot(index="statefip", columns="year", values="measles_rate")
    assert wide.shape == (51, 12)
    # An explicit Stata sum propagates any missing annual rate.
    avg = f32(wide.to_numpy(dtype=float).sum(axis=1) / 12)
    result = pd.Series(avg, index=wide.index, name="avg_12yr_measles_rate")
    result.to_csv(OUT / "derived_incidence_rates.csv")
    log(f"1952-1963 rates: {result.notna().sum()} nonmissing states; missing states {result[result.isna()].index.tolist()}.")
    return result


def group_microdata(rates):
    cache = OUT / "regressor_cell_sufficient_statistics.pkl"
    if cache.exists():
        log("Loading cached outcome-specific regressor-cell sufficient statistics.")
        return pd.read_pickle(cache)
    columns = ["year", "cpi99", "sex", "age", "birthyr", "race", "bpl",
               "empstat", "uhrswork", "incwage", "poverty"]
    pieces = []
    raw_count = kept_count = regressor_count = 0
    diagnostics = {"birth_years": set(), "ages": set(), "survey_years": set(),
                   "incwage_missing": 0, "incwage_999999": 0, "incwage_negative": 0}
    with pd.read_stata(RAW / "longrun_20002017_acs.dta",
                       columns=columns, convert_categoricals=False,
                       chunksize=500000) as reader:
        for chunk_id, d in enumerate(reader, start=1):
            raw_count += len(d)
            d = d[(d.age > 25) & (d.age < 60) & (d.bpl < 57) & d.race.isin([1, 2])].copy()
            kept_count += len(d)
            d["black"] = (d.race == 2).astype(np.int64)
            d["female"] = (d.sex == 2).astype(np.int64)
            d["cpi_incwage"] = f32(d.incwage.to_numpy(dtype=float) * d.cpi99.to_numpy(dtype=float) * 1.507)
            d["cpi_incwage_no0"] = d.cpi_incwage.where(d.cpi_incwage != 0)
            with np.errstate(divide="ignore", invalid="ignore"):
                log_income = f32(np.log(d.cpi_incwage.to_numpy()))
            log_income[~np.isfinite(log_income)] = np.nan
            d["ln_cpi_income"] = log_income
            d["poverty100"] = (d.poverty < 101).astype(float).where(d.poverty != 0)
            d["employed"] = (d.empstat == 1).astype(float).where(d.empstat != 3)
            d["hrs_worked"] = d.uhrswork.astype(float)
            d = d[d.bpl.map(rates).notna()].dropna(subset=KEYS)
            regressor_count += len(d)
            for field, col in [("birth_years", "birthyr"), ("ages", "age"), ("survey_years", "year")]:
                diagnostics[field].update(d[col].unique().tolist())
            diagnostics["incwage_missing"] += int(d.incwage.isna().sum())
            diagnostics["incwage_999999"] += int((d.incwage == 999999).sum())
            diagnostics["incwage_negative"] += int((d.incwage < 0).sum())
            piece = d.groupby(KEYS, sort=False)[[v for _, v in OUTCOMES]].agg(["count", "sum"])
            pieces.append(piece)
            log(f"Chunk {chunk_id}: read {raw_count:,}; cleaning sample {kept_count:,}; nonmissing regressors {regressor_count:,}.")
    grouped = pd.concat(pieces).groupby(level=list(range(len(KEYS))), sort=True).sum()
    grouped.to_pickle(cache)
    diagnostics = {k: sorted(v) if isinstance(v, set) else v for k, v in diagnostics.items()}
    diagnostics.update(raw_count=raw_count, cleaning_count=kept_count,
                       nonmissing_regressors=regressor_count, regressor_cells=len(grouped))
    (OUT / "sample_diagnostics.json").write_text(json.dumps(diagnostics, indent=2) + "\n")
    log(f"Sample diagnostics: {json.dumps(diagnostics)}")
    return grouped


def design(cells, rates):
    d = cells.index.to_frame(index=False)
    exposure = np.clip(d.birthyr.to_numpy(dtype=float) - 1948, 0, 16)
    x = f32(d.bpl.map(rates).to_numpy() * exposure / 100000)
    n = len(d)
    blocks = [sparse.csr_matrix(np.column_stack([np.ones(n), x]))]
    names = ["_cons", "M12_exp_rate"]
    # egen group(age black female) changes category labels, not the indicator space.
    d["ageblackfemale"] = d.age.astype(int) * 4 + d.black * 2 + d.female
    d["bpl_black"] = d.bpl.astype(np.int64) * d.black
    d["bpl_female"] = d.bpl.astype(np.int64) * d.female
    d["bpl_black_female"] = d.bpl.astype(np.int64) * d.black * d.female
    factors = ["bpl", "birthyr", "ageblackfemale", "bpl_black", "bpl_female", "bpl_black_female"]
    for factor in factors + ["year"]:
        codes, levels = pd.factorize(d[factor], sort=True)
        assert (codes >= 0).all()
        keep = codes > 0
        block = sparse.csr_matrix(
            (np.ones(keep.sum()), (np.flatnonzero(keep), codes[keep] - 1)),
            shape=(n, len(levels) - 1),
        )
        blocks.append(block)
        names.extend(f"{factor}={level}" for level in levels[1:])
    blocks.append(sparse.csr_matrix(d[["black", "female"]].to_numpy(dtype=float)))
    names.extend(["black", "female"])
    X = sparse.hstack(blocks, format="csr")
    assert np.isfinite(X.data).all()
    log(f"Explicit archived factor design: {X.shape}, {X.nnz:,} nonzeros.")
    return X, names


def regress(cells, X, names):
    results = []
    for label, variable in OUTCOMES:
        counts = cells[(variable, "count")].to_numpy(dtype=float)
        sums = cells[(variable, "sum")].to_numpy(dtype=float)
        keep = counts > 0
        counts, sums = counts[keep], sums[keep]
        Z = X[keep]
        root_n = np.sqrt(counts)
        A = Z.multiply(root_n[:, None]).tocsr()
        b = sums / root_n
        scale = np.sqrt(np.asarray(A.power(2).sum(axis=0)).ravel())
        scale[scale == 0] = 1
        A = A.multiply(1 / scale).tocsr()
        # LSQR handles the archived specification's redundant indicators directly.
        fit = lsqr(A, b, atol=1e-13, btol=1e-13, conlim=1e12, iter_lim=20000)
        beta = fit[0] / scale
        assert fit[1] in (1, 2), fit[1]
        # Independent full-rank normal-equation solve verifies the target estimate.
        gram = (A.T @ A).toarray()
        rhs = np.asarray(A.T @ b)
        _, R, piv = linalg.qr(gram, pivoting=True)
        diag = np.abs(np.diag(R))
        rank = int((diag > diag[0] * 1e-10).sum())
        active = np.sort(piv[:rank])
        assert 1 in active, "Target is not identified."
        reduced = gram[np.ix_(active, active)]
        gamma = linalg.solve(reduced, rhs[active], assume_a="pos")
        checked = gamma[np.flatnonzero(active == 1)[0]] / scale[1]
        difference = abs(beta[1] - checked)
        assert difference < max(1e-6, abs(beta[1]) * 1e-8), (label, difference)
        score = np.max(np.abs(A.T @ (b - A @ fit[0]))) / max(np.linalg.norm(b), 1)
        assert score < 1e-10, score
        item = {
            "outcome": label, "variable": variable, "estimate": float(beta[1]),
            "observations": int(counts.sum()), "regressor_cells": int(keep.sum()),
            "rank": rank, "columns": len(names), "lsqr_stop_code": int(fit[1]),
            "lsqr_iterations": int(fit[2]), "normal_equation_estimate": float(checked),
            "solver_absolute_difference": float(difference),
            "scaled_score_max": float(score),
            "redundant_columns": [names[i] for i in piv[rank:]],
        }
        log(json.dumps(item))
        results.append(item)
    (OUT / "derived_estimates.json").write_text(json.dumps(results, indent=2) + "\n")
    return results


def main():
    (OUT / "derivation_log.txt").write_text("")
    log(f"Invocation: {' '.join(sys.argv)}")
    log(f"Runtime: {sys.executable}; Python {platform.python_version()}; "
        f"numpy {np.__version__}; pandas {pd.__version__}; scipy {scipy.__version__}.")
    log(f"Stata executable search: { {s: shutil.which(s) for s in ['stata', 'stata-se', 'stata-mp']} }")
    log("Method: independent numerical derivation of unchanged rates.do, acs_cleaning.do and Table2.do. No Stata execution claimed.")
    log("Only point estimates computed. robust cluster(bplcohort) changes covariance, not the OLS coefficients.")
    check_sources()
    rates = incidence()
    cells = group_microdata(rates)
    X, names = design(cells, rates)
    regress(cells, X, names)
    log("Completed all six archived-code point estimates.")


if __name__ == "__main__":
    main()
