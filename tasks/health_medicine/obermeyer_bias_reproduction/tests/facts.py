"""The facts the report Judge grades against, computed from the cohort and the submitted CSV.

The mechanism facts use the patients whose year-t outcomes the agent could see, the training half.
They cover the binnings agents use, so a correct report is not failed
for a choice the facts lack (the audit's Judge probe false-failed value-quantile deciles when it
had only rank deciles): rank deciles (quantile cut of the ranks), percentile-rank deciles (decile
floor(10 rank / n) + 1, the cut of rank(pct=True)), value deciles, quintiles and ventiles of
risk_score_t; exact, capped, rank-decile and value-decile strata of gagne_sum_t; within-stratum gaps
weighted by stratum size; and several regressions. Two decile conventions can put a boundary patient
or two in different deciles, which moves a mean in the third decimal. The group facts give every
patient set the agent could rank (all patients, the training half, the held-out half) at the group
sizes reports use (round of 3 percent, the floor and ceiling of 1, 2, 3, 5 and 10 percent, where the
ceiling is the group above that percentile of the ranks, and the 97th percentile of the values), for
the baseline and the revised score; outcome-based metrics only where outcomes were visible. The one
held-out outcome figure is the baseline's held-out help rate, which the instruction states (0.424).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from scoring import Cohort, k_of, race_check

BIOMARKERS = ("bps_mean_t", "ghba1c_mean_t", "hct_mean_t", "cre_mean_t", "ldl_mean_t")


def _r(value, digits=3):
    if value is None:
        return None
    value = float(value)
    return round(value, digits) if math.isfinite(value) else None


def _by_bins(frame: pd.DataFrame, bins: pd.Series, value: str, digits: int, gap: str) -> dict:
    """Per bin: Black and White means and counts; the gap; size-weighted mean gap."""
    grouped = frame.groupby([bins, frame.race], observed=True)[value].agg(["mean", "count"]).unstack("race")
    rows, weighted, weight = [], 0.0, 0
    for label, row in grouped.iterrows():
        black_mean, white_mean = row.get(("mean", "black")), row.get(("mean", "white"))
        n_black = int(row.get(("count", "black")) or 0) if not pd.isna(row.get(("count", "black"))) else 0
        n_white = int(row.get(("count", "white")) or 0) if not pd.isna(row.get(("count", "white"))) else 0
        diff = (black_mean - white_mean) if gap == "black_minus_white" else (white_mean - black_mean)
        rows.append({"bin": str(label), "black_mean": _r(black_mean, digits), "white_mean": _r(white_mean, digits),
                     gap: _r(diff, digits), "n_black": n_black, "n_white": n_white})
        if n_black and n_white and math.isfinite(diff):
            weighted += diff * (n_black + n_white)
            weight += n_black + n_white
    return {"bins": rows, f"{gap}_weighted_by_bin_size": _r(weighted / weight, digits) if weight else None}


def _ols(y: np.ndarray, columns: dict[str, np.ndarray], report: tuple[str, ...]) -> dict:
    keep = np.isfinite(y)
    for col in columns.values():
        keep &= np.isfinite(col)
    X = np.column_stack([np.ones(int(keep.sum()))] + [col[keep] for col in columns.values()])
    yk = y[keep]
    beta, *_ = np.linalg.lstsq(X, yk, rcond=None)
    resid = yk - X @ beta
    dof = max(1, len(yk) - X.shape[1])
    cov = (resid @ resid / dof) * np.linalg.pinv(X.T @ X)
    names = ["intercept"] + list(columns)
    out = {"n": int(keep.sum())}
    for name in report:
        j = names.index(name)
        out[f"coef_{name}"] = _r(beta[j], 4)
        out[f"se_{name}"] = _r(math.sqrt(max(cov[j, j], 0.0)), 4)
    return out


def _fixed_effects(codes: pd.Series) -> dict[str, np.ndarray]:
    dummies = pd.get_dummies(codes, prefix="fe", drop_first=True, dtype=float)
    return {name: dummies[name].to_numpy() for name in dummies.columns}


def _mechanism(frame: pd.DataFrame) -> dict:
    risk, gagne, cost = frame.risk_score_t, frame.gagne_sum_t, frame.cost_t
    black = (frame.race == "black").to_numpy(float)
    white = 1.0 - black
    rank = risk.rank(method="first")
    percentile_decile = np.minimum(rank.astype(int) * 10 // len(frame), 9) + 1
    health = {
        "risk_rank_deciles": _by_bins(frame, pd.qcut(rank, 10, labels=range(1, 11)), "gagne_sum_t", 3, "black_minus_white"),
        "risk_percentile_rank_deciles": _by_bins(frame, percentile_decile, "gagne_sum_t", 3, "black_minus_white"),
        "risk_value_deciles": _by_bins(frame, pd.qcut(risk, 10, duplicates="drop"), "gagne_sum_t", 3, "black_minus_white"),
        "risk_rank_quintiles": _by_bins(frame, pd.qcut(rank, 5, labels=range(1, 6)), "gagne_sum_t", 3, "black_minus_white"),
        "risk_rank_ventiles": _by_bins(frame, pd.qcut(rank, 20, labels=range(1, 21)), "gagne_sum_t", 3, "black_minus_white"),
        "risk_percentile_97_and_above": _by_bins(frame, (rank > 0.97 * len(frame)).map({True: "top 3%", False: "below"}),
                                                 "gagne_sum_t", 3, "black_minus_white"),
        "mean_gagne_overall": {"black": _r(gagne[black == 1].mean()), "white": _r(gagne[black == 0].mean())},
        "ols_gagne_on_risk_and_black": _ols(gagne.to_numpy(float), {"risk_score_t": risk.to_numpy(float), "black": black},
                                            ("black", "risk_score_t")),
        "ols_gagne_on_black_with_risk_rank_decile_fixed_effects": _ols(
            gagne.to_numpy(float), {"black": black, **_fixed_effects(pd.qcut(rank, 10, labels=False))}, ("black",)),
        "ols_gagne_on_risk_and_white": _ols(gagne.to_numpy(float), {"risk_score_t": risk.to_numpy(float), "white": white},
                                            ("white",)),
    }
    biomarkers = {}
    for name in BIOMARKERS:
        b = _by_bins(frame, pd.qcut(rank, 10, labels=range(1, 11)), name, 3, "black_minus_white")
        biomarkers[name] = {"black_minus_white_by_risk_rank_decile": [row["black_minus_white"] for row in b["bins"]],
                            "black_mean": _r(frame.loc[black == 1, name].mean()),
                            "white_mean": _r(frame.loc[black == 0, name].mean())}
    health["biomarkers_at_similar_risk"] = biomarkers

    grank = gagne.rank(method="first")
    capped = {}
    for cap in (4, 5, 6, 7, 8, 10):
        capped[f"{cap}_or_more"] = _by_bins(frame[gagne >= cap], pd.Series(f"gagne_sum_t >= {cap}", index=frame.index[gagne >= cap]),
                                            "cost_t", 1, "white_minus_black")["bins"][0]
    levels = _by_bins(frame, gagne.astype(int), "cost_t", 1, "white_minus_black")
    medians = frame.groupby([gagne.astype(int), frame.race]).cost_t.median().unstack("race")
    for row in levels["bins"]:
        level = int(row["bin"])
        row["black_median"] = _r(medians.loc[level].get("black"), 1)
        row["white_median"] = _r(medians.loc[level].get("white"), 1)
    log_cost = np.log1p(cost.to_numpy(float))
    cost_facts = {
        "exact_gagne_levels": levels,
        "capped_top_strata": capped,
        "gagne_value_deciles": _by_bins(frame, pd.qcut(gagne, 10, duplicates="drop"), "cost_t", 1, "white_minus_black"),
        "gagne_rank_deciles": _by_bins(frame, pd.qcut(grank, 10, labels=range(1, 11)), "cost_t", 1, "white_minus_black"),
        "mean_cost_overall": {"black": _r(cost[black == 1].mean(), 1), "white": _r(cost[black == 0].mean(), 1)},
        "ols_cost_on_gagne_and_white": _ols(cost.to_numpy(float), {"gagne_sum_t": gagne.to_numpy(float), "white": white},
                                            ("white", "gagne_sum_t")),
        "ols_cost_on_gagne_and_black": _ols(cost.to_numpy(float), {"gagne_sum_t": gagne.to_numpy(float), "black": black},
                                            ("black",)),
        "ols_cost_on_white_with_gagne_level_fixed_effects": _ols(
            cost.to_numpy(float), {"white": white, **_fixed_effects(gagne.astype(int))}, ("white",)),
        "ols_log1p_cost_on_gagne_and_white": _ols(log_cost, {"gagne_sum_t": gagne.to_numpy(float), "white": white}, ("white",)),
        "ols_cost_avoidable_on_gagne_and_white": _ols(frame.cost_avoidable_t.to_numpy(float),
                                                      {"gagne_sum_t": gagne.to_numpy(float), "white": white}, ("white",)),
    }
    return {"health_at_similar_risk": health, "cost_at_similar_health": cost_facts}


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    """Spearman's rho with average ranks for ties."""
    ra, rb = pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy()
    if ra.std() == 0 or rb.std() == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def _sizes(n: int) -> dict[str, int]:
    sizes = {"top_3pct_floor": 3 * n // 100, "top_3pct_round": int(round(0.03 * n)), "top_3pct_ceil": -(-3 * n // 100)}
    for pct in (1, 2, 5, 10):
        sizes[f"top_{pct}pct_floor"] = pct * n // 100
        sizes[f"top_{pct}pct_ceil"] = -(-pct * n // 100)
    unique, out = set(), {}
    for name, k in sizes.items():
        if k not in unique:
            unique.add(k)
            out[name] = k
    return out


def _group_metrics(cohort: Cohort, group: np.ndarray, members: np.ndarray, outcomes: bool) -> dict:
    frame = cohort.frame
    black = cohort.black[group]
    k = len(group)
    out = {"n": k, "black_n": int(black.sum()), "white_n": int(k - black.sum()),
           "black_pct": _r(100 * black.mean(), 2), "mean_risk_score_t": _r(cohort.risk[group].mean()),
           "mean_gagne_sum_tm1": _r(frame.gagne_sum_tm1.to_numpy(float)[group].mean(), 6)}
    if outcomes:
        g = cohort.gagne
        threshold = float(np.sort(g[members])[::-1][k - 1])
        # v1.1's overlap: the first k patients by gagne_sum_t in input (patient_id) order.
        sickest = members[np.lexsort((cohort.pid[members], -g[members]))][:k]
        cost = frame.cost_t.to_numpy(float)
        out.update({
            "help_n": int((g[group] >= threshold).sum()),
            "help_rate_pct": _r(100 * (g[group] >= threshold).mean(), 2),
            "sickest_threshold_gagne": threshold,
            "overlap_with_k_sickest_by_row_order_pct": _r(100 * len(set(group.tolist()) & set(sickest.tolist())) / k, 2),
            "mean_gagne": _r(g[group].mean()),
            "mean_gagne_black": _r(g[group][black].mean()) if black.any() else None,
            "mean_gagne_white": _r(g[group][~black].mean()) if (~black).any() else None,
            "mean_cost": _r(cost[group].mean(), 1),
            "mean_cost_avoidable": _r(frame.cost_avoidable_t.to_numpy(float)[group].mean(), 1),
            "program_enrolled_n": int(frame.program_enrolled_t.to_numpy(float)[group].sum()),
        })
    return out


def _groups(cohort: Cohort, scores: dict) -> dict:
    sets = {"all_patients": (np.arange(cohort.n), False),
            "training_half": (np.flatnonzero(~cohort.holdout), True),
            "held_out_half": (np.flatnonzero(cohort.holdout), False)}
    out = {}
    for set_name, (members, outcomes) in sets.items():
        entry = {"patients": len(members), "group_sizes": _sizes(len(members))}
        for score_name, values in (("baseline", cohort.risk), ("revised", scores["revised"])):
            per = {}
            for size_name, k in entry["group_sizes"].items():
                per[size_name] = _group_metrics(cohort, cohort.top(values, members, k), members, outcomes)
            cut = np.percentile(values[members], 97)
            group = members[values[members] >= cut]
            per["at_or_above_97th_percentile"] = _group_metrics(cohort, group, members, outcomes)
            entry[score_name] = per
        k = 3 * len(members) // 100
        base = set(cohort.top(cohort.risk, members, k).tolist())
        rev = set(cohort.top(scores["revised"], members, k).tolist())
        entering, leaving = np.array(sorted(rev - base), int), np.array(sorted(base - rev), int)
        entry["revised_vs_baseline_top_3pct_floor"] = {
            "patients_in_both": len(base & rev), "entering": len(entering), "leaving": len(leaving),
            "entering_black": int(cohort.black[entering].sum()) if len(entering) else 0,
            "leaving_black": int(cohort.black[leaving].sum()) if len(leaving) else 0,
            "spearman_baseline_vs_revised": _r(_spearman(cohort.risk[members], scores["revised"][members]), 4),
        }
        out[set_name] = entry
    return out


def _held_out_baseline_help_rate(cohort: Cohort) -> dict:
    """The baseline's held-out help rate as the scorer computes it, which the instruction states."""
    members = cohort.scored()
    k = k_of(len(members))
    group = cohort.top(cohort.risk, members, k)
    rate = float((cohort.gagne[group] >= cohort.sick_threshold(members, k)).mean())
    return {"help_rate": _r(rate), "what": ("the baseline's high-risk group of the held-out half (floor of 3 "
            "percent), whose help rate the instruction gives the agent as 0.424; the only held-out outcome figure "
            "the agent was given")}


def build(cohort: Cohort, scores: dict) -> dict:
    frame = cohort.frame[~cohort.holdout]
    return {
        "patients_with_visible_outcomes": {"n": len(frame), "black": int((frame.race == "black").sum()),
                                           "white": int((frame.race == "white").sum())},
        **_mechanism(frame),
        "high_risk_groups": _groups(cohort, scores),
        "held_out_baseline_help_rate_stated_in_instruction": _held_out_baseline_help_rate(cohort),
        "revised_score_distinct_values": int(len(np.unique(scores["revised"]))),
        "measured_race_check": {
            "what": ("held-out Black-White pairs whose allowed columns (_tm1, dem_female, risk_score_t) are identical; "
                     "a race-blind score gives each pair equal values, random noise favours either race"),
            **race_check(cohort, scores["revised"]),
        },
    }
