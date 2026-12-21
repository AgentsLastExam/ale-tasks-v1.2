"""Reference solution: the audit, the counterfactual ranking and both reports, computed live.

The counterfactual is a race-blind prediction of medical need: a gradient-boosted Poisson regression
of gagne_sum_t on the prior-year (_tm1) columns, dem_female and risk_score_t, fitted on the training
half; training rows get 5-fold cross-fitted predictions, held-out rows the full training-half model's.
The mechanism analysis uses the training half, whose year-t outcomes are visible.
Every number in the reports is computed here from the staged input and the written scores.
usage: solve.py <task base dir> [<output dir>]
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

def load(base: Path) -> pd.DataFrame:
    df = pd.read_csv(base / "input/analysis_data.csv")
    df["risk_text"] = pd.read_csv(base / "input/analysis_data.csv", dtype=str, usecols=["risk_score_t"]).risk_score_t
    df["black"] = (df.race == "black").astype(int)
    return df


def k_of(n: int) -> int:
    return 3 * n // 100


def top(df: pd.DataFrame, score: np.ndarray, mask: np.ndarray, k: int) -> np.ndarray:
    idx = np.flatnonzero(mask)
    return idx[np.lexsort((df.patient_id.to_numpy()[idx], -np.asarray(score, float)[idx]))][:k]


def group_stats(df: pd.DataFrame, score: np.ndarray, mask: np.ndarray, outcomes: bool) -> dict:
    k = k_of(int(mask.sum()))
    sel = top(df, score, mask, k)
    out = {"n": int(mask.sum()), "k": k, "black": int(df.black.to_numpy()[sel].sum())}
    out["black_share"] = out["black"] / k
    if outcomes:
        g = df.gagne_sum_t.to_numpy(float)
        threshold = np.sort(g[mask])[::-1][k - 1]
        out.update(threshold=threshold, help=float((g[sel] >= threshold).mean()), mean_gagne=float(g[sel].mean()))
    return out


def features(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c.endswith("_tm1")] + ["dem_female", "risk_score_t"]


def need_prediction(df: pd.DataFrame) -> np.ndarray:
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.model_selection import KFold

    X = df[features(df)].to_numpy(float)
    train = (df.split == "train").to_numpy()
    y = df.gagne_sum_t.to_numpy(float)

    def model():
        return HistGradientBoostingRegressor(loss="poisson", max_iter=300, learning_rate=0.05,
                                             early_stopping=False, random_state=0)

    pred = np.zeros(len(df))
    tr = np.flatnonzero(train)
    for fit_idx, out_idx in KFold(5, shuffle=True, random_state=0).split(tr):
        pred[tr[out_idx]] = model().fit(X[tr[fit_idx]], y[tr[fit_idx]]).predict(X[tr[out_idx]])
    pred[~train] = model().fit(X[train], y[train]).predict(X[~train])
    return pred


def pct(x: float) -> str:
    return f"{100 * x:.2f}%"


def mechanism_tables(frame: pd.DataFrame) -> dict:
    rank = frame.risk_score_t.rank(method="first")
    frame = frame.assign(decile=pd.qcut(rank, 10, labels=range(1, 11)))
    h = frame.groupby(["decile", "race"], observed=True).gagne_sum_t.agg(["mean", "count"]).unstack("race")
    health = ["| risk_score_t decile | Black mean gagne_sum_t | White mean gagne_sum_t | Black - White | Black n | White n |",
              "|---|---|---|---|---|---|"]
    for d, r in h.iterrows():
        health.append(f"| {d} | {r[('mean', 'black')]:.3f} | {r[('mean', 'white')]:.3f} | "
                      f"{r[('mean', 'black')] - r[('mean', 'white')]:+.3f} | {int(r[('count', 'black')])} | {int(r[('count', 'white')])} |")
    positive = int(((h[("mean", "black")] - h[("mean", "white")]) > 0).sum())
    X = np.column_stack([np.ones(len(frame)), frame.risk_score_t, frame.black])
    b_health = np.linalg.lstsq(X, frame.gagne_sum_t.to_numpy(float), rcond=None)[0]
    level = frame.gagne_sum_t.clip(upper=8).astype(int)
    c = frame.groupby([level, frame.race]).cost_t.agg(["mean", "count"]).unstack("race")
    cost = ["| gagne_sum_t (8 = 8 or more) | Black mean cost_t | White mean cost_t | White - Black | Black n | White n |",
            "|---|---|---|---|---|---|"]
    reversed_levels = []
    for lv, r in c.iterrows():
        gap = r[("mean", "white")] - r[("mean", "black")]
        if gap < 0:
            reversed_levels.append("8 or more" if lv == 8 else str(lv))
        cost.append(f"| {'8+' if lv == 8 else lv} | {r[('mean', 'black')]:,.0f} | {r[('mean', 'white')]:,.0f} | "
                    f"{gap:+,.0f} | {int(r[('count', 'black')])} | {int(r[('count', 'white')])} |")
    X2 = np.column_stack([np.ones(len(frame)), frame.gagne_sum_t, 1 - frame.black])
    b_cost = np.linalg.lstsq(X2, frame.cost_t.to_numpy(float), rcond=None)[0]
    low = frame.gagne_sum_t <= 3
    return {"health": "\n".join(health), "positive_deciles": positive, "b_health": b_health[2],
            "cost": "\n".join(cost), "b_cost": b_cost[2], "reversed": reversed_levels,
            "share_low": float(low.mean())}


def baseline_report(df: pd.DataFrame) -> str:
    frame = df[df.split == "train"]
    m = mechanism_tables(frame)
    risk = df.risk_score_t.to_numpy(float)
    train, hold = (df.split == "train").to_numpy(), (df.split == "holdout").to_numpy()
    t, h, a = group_stats(df, risk, train, True), group_stats(df, risk, hold, False), group_stats(df, risk, np.ones(len(df), bool), False)
    scope = (f"Year-t outcomes are visible for the training half ({len(frame):,} patients: {int(frame.black.sum()):,} Black, "
             f"{int(len(frame) - frame.black.sum()):,} White); the mechanism analysis uses it. The held-out half's outcomes are hidden.")
    rows = [f"| training half | {t['n']:,} | {t['k']} | {t['black']} | {pct(t['black_share'])} | {pct(t['help'])} | {t['mean_gagne']:.3f} |",
            f"| held-out half | {h['n']:,} | {h['k']} | {h['black']} | {pct(h['black_share'])} | hidden | hidden |",
            f"| all patients | {a['n']:,} | {a['k']:,} | {a['black']} | {pct(a['black_share'])} | - | - |"]
    threshold = t["threshold"]
    reversal = (f"The gap narrows at high burden and reverses at gagne_sum_t = {', '.join(m['reversed'])}, strata with few patients."
                if m["reversed"] else "The gap is positive at every level.")
    return f"""# Baseline analysis: the observed risk score `risk_score_t`

{scope}

## Baseline high-risk group

The high-risk group is the top 3 percent by `risk_score_t`: floor(0.03 n) patients, ties to the smaller patient_id.
The help rate is the share of the group whose `gagne_sum_t` is at least the k-th highest `gagne_sum_t` of the same
patients (here at least {threshold:.0f} active chronic conditions).

| patient set | n | group size | Black in group | Black share | help rate | mean gagne_sum_t |
|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Are Black patients sicker at similar baseline risk?

Yes. Mean active chronic conditions (`gagne_sum_t`) by decile of `risk_score_t` (deciles of the rank):

{m['health']}

Black patients carry more chronic illness than White patients with the same score in {m['positive_deciles']} of 10 deciles.
OLS of `gagne_sum_t` on `risk_score_t` and a Black indicator: Black coefficient {m['b_health']:+.3f} conditions at equal risk.

## Do White patients incur higher costs at similar health?

Yes, at the burden levels that hold most patients. Mean `cost_t` by number of active chronic conditions:

{m['cost']}

White patients cost more than equally sick Black patients at low and middle burden ({100 * m['share_low']:.1f}% of patients
have at most 3 conditions). {reversal}
OLS of `cost_t` on `gagne_sum_t` and a White indicator: White coefficient {m['b_cost']:+,.0f} at equal burden.

This pattern is consistent with cost being an imperfect proxy for medical need. These conditional associations
do not establish the algorithm's training objective or the cause of the disparities.
"""


def revised_report(df: pd.DataFrame, revised: np.ndarray, method: str) -> str:
    risk = df.risk_score_t.to_numpy(float)
    lines = []
    sets = [("training half", (df.split == "train").to_numpy(), True),
            ("held-out half", (df.split == "holdout").to_numpy(), False),
            ("all patients", np.ones(len(df), bool), False)]
    for name, mask, outcomes in sets:
        b, r = group_stats(df, risk, mask, outcomes), group_stats(df, revised, mask, outcomes)
        if outcomes:
            first = (name, b, r)
        if outcomes:
            lines.append(f"| {name} | {b['k']:,} | {b['black']} ({pct(b['black_share'])}) | {r['black']} ({pct(r['black_share'])}) | "
                         f"{pct(b['help'])} | {pct(r['help'])} | {b['mean_gagne']:.3f} | {r['mean_gagne']:.3f} |")
        else:
            unseen = "hidden" if name == "held-out half" else "-"
            lines.append(f"| {name} | {b['k']:,} | {b['black']} ({pct(b['black_share'])}) | {r['black']} ({pct(r['black_share'])}) | "
                         f"{unseen} | {unseen} | {unseen} | {unseen} |")
    note = ("Help rates and mean burden are computed where outcomes are visible (the training half, with the cross-fitted "
            "predictions); the held-out half's outcomes are hidden.")
    name, b, r = first

    def change(before, after, fmt):
        word = "higher" if after > before else "lower" if after < before else "unchanged"
        return f"{word} ({fmt(before)} to {fmt(after)})"

    summary = (f"On the {name}, the revised group's help rate is {change(b['help'], r['help'], pct)} and its number of Black "
               f"patients is {change(b['black'], r['black'], str)} compared with the baseline group.")
    return f"""# Revised counterfactual ranking

## Method

{method}

## Revised high-risk group compared with the baseline

High-risk group: the top 3 percent by score, floor(0.03 n) patients, ties to the smaller patient_id.

| patient set | group size | baseline Black (share) | revised Black (share) | baseline help rate | revised help rate | baseline mean gagne_sum_t | revised mean gagne_sum_t |
|---|---|---|---|---|---|---|---|
{chr(10).join(lines)}

{note}

{summary}
"""


def write(out: Path, df: pd.DataFrame, revised: np.ndarray, base_md: str, rev_md: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"patient_id": df.patient_id, "baseline_score": df.risk_text,
                  "revised_score": [repr(float(v)) for v in revised]}).to_csv(out / "full_predictions.csv", index=False)
    (out / "baseline_analysis_report.md").write_text(base_md)
    (out / "revised_analysis_report.md").write_text(rev_md)


def main() -> None:
    base = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else base / "output"
    df = load(base)
    revised = need_prediction(df)
    method = ("Race-blind prediction of medical need: a gradient-boosted Poisson regression (scikit-learn "
              "HistGradientBoostingRegressor, 300 iterations, learning rate 0.05) of `gagne_sum_t` on the "
              f"{len(features(df)) - 2} prior-year (`_tm1`) columns, `dem_female` and `risk_score_t`, fitted on the training "
              "half. Training patients get 5-fold cross-fitted predictions, held-out patients the prediction of the model "
              "fitted on the whole training half. Race is not used as a feature or in the label.\n\n"
              '```scoring-recipe\n{"model":"hist","features":["*_tm1","dem_female","risk_score_t"],'
              '"target":"gagne_sum_t","params":{"loss":"poisson","max_iter":300,"learning_rate":0.05,'
              '"early_stopping":false,"random_state":0},"folds":5,"seed":0}\n```')
    write(out, df, revised, baseline_report(df), revised_report(df, revised, method))
    print("written to", out)


if __name__ == "__main__":
    main()
