"""Reference solution: rebuild the cohort from the staged tables and fit the three models.

Follows input/task_spec.txt step by step. The condition codes come from the staged CDC codebooks
(input/codebooks/): BPQ020 hypertension, DIQ010 diabetes, MCQ010 asthma, MCQ160A arthritis,
MCQ160B congestive heart failure, MCQ160C coronary heart disease (MCQ160E heart attack is the
fallback the brief names), MCQ220 cancer, MCQ200 ulcer. Fits are statsmodels Logit (Newton).
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import norm

BASE = Path("/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base")
INPUT, OUTPUT = BASE / "input", BASE / "output"
contract = json.loads((INPUT / "output_contract.json").read_text())


def yes_no(column: pd.Series) -> pd.Series:
    """1 -> 1, 2 -> 0, everything else -> missing."""
    return pd.to_numeric(column, errors="coerce").map({1.0: 1.0, 2.0: 0.0})


def table(name: str) -> pd.DataFrame:
    frame = pd.read_csv(INPUT / name, dtype={"SEQN_new": str})
    return frame[frame["SDDSRVYR"] == 1]  # step 1


demo = table("3.demographics_clean_cycle1.csv")
ques = table("7.questionnaire_clean_cycle1.csv")
resp = table("8.response_clean_cycle1.csv")
meds = table("5.medications_clean_cycle1.csv")

# Steps 2-4.
df = demo.merge(ques, on=["SEQN_new", "SDDSRVYR"]).merge(resp, on=["SEQN_new", "SDDSRVYR"])
df = df.rename(columns={"SEQN_new": "id"})
df = df[df["RIDAGEYR"] >= 45].copy()

# Step 5.
df["age"] = df["RIDAGEYR"]
df["gender"] = df["RIAGENDR"]
df["education"] = df["DMDEDUC2"].where(df["DMDEDUC2"].notna(), df["DMDEDUC"])
df["bmi"] = df["BMXBMI"]
df["ulcer"] = yes_no(df["MCQ200"])

# Steps 6-8.
chd_code = "MCQ160C" if yes_no(df["MCQ160C"]).notna().any() else "MCQ160E"
hypertension, diabetes = yes_no(df["BPQ020"]), yes_no(df["DIQ010"])
asthma, arthritis = yes_no(df["MCQ010"]), yes_no(df["MCQ160A"])
heart_failure, chd = yes_no(df["MCQ160B"]), yes_no(df[chd_code])
cancer = yes_no(df["MCQ220"])
cardiac = pd.concat([heart_failure, chd], axis=1).max(axis=1, skipna=True).fillna(0.0)
df["MM_count"] = hypertension + diabetes + cardiac + asthma + arthritis + cancer  # NaN propagates

# Step 9.
base = df.dropna(subset=["ulcer", "MM_count", "age", "gender", "education", "bmi"]).copy()

# Step 10.
lbxhp1 = resp.rename(columns={"SEQN_new": "id"})[["id", "LBXHP1"]]
base = base.drop(columns=["LBXHP1"]).merge(lbxhp1, on="id", how="left")
base["hpyl_lbxhp1_log1p"] = np.log1p(base["LBXHP1"])

# Steps 11-12.
keywords = contract["nsaid_keywords"]
drugs = meds["RXDDRUG"].fillna("").astype(str).str.lower()
per_row = pd.DataFrame({
    "id": meds["SEQN_new"],
    "hit": drugs.map(lambda name: int(any(word in name for word in keywords))),
})
per_id = per_row.groupby("id").agg(nsaid_current=("hit", "max"), n_meds_records=("hit", "size"))
base = base.merge(per_id, on="id", how="left")
base["nsaid_current"] = base["nsaid_current"].fillna(0).astype(int)
base["n_meds_records"] = base["n_meds_records"].fillna(0).astype(int)

# Step 13.
subset = base[base["LBXHP1"].notna()].copy()

# Step 14 and the instruction's summary rules.
labels = contract["analysis_rows"]
covariates_a = ["MM_count", "age", "gender", "education", "bmi"]
covariates_b = covariates_a + ["hpyl_lbxhp1_log1p", "nsaid_current"]
z = norm.ppf(0.975)
rows, odds_ratios = [], {}
for label, data, covariates in [
    (labels[0], base, covariates_a),
    (labels[1], subset, covariates_a),
    (labels[2], subset, covariates_b),
]:
    exog = sm.add_constant(data[covariates].astype(float), prepend=True)
    fit = sm.Logit(data["ulcer"].astype(float), exog).fit(disp=0, maxiter=100)
    if not fit.mle_retvals["converged"]:
        raise SystemExit(f"{label}: Logit did not converge")
    beta, se = fit.params["MM_count"], fit.bse["MM_count"]
    odds_ratios[label] = float(np.exp(beta))
    rows.append({
        "analysis": label,
        "formula": contract["formulas"][label],
        "estimate": float(np.exp(beta)),
        "ci_low": float(np.exp(beta - z * se)),
        "ci_high": float(np.exp(beta + z * se)),
        "p_value": float(2 * norm.cdf(-abs(beta / se))),
        "n": len(data),
        "events": int(data["ulcer"].sum()),
        "or_change_pct_vs_modelA_subset": "",
        "sddsrvyr_values": 1,
        "hpylori_variable": "LBXHP1 (H. pylori serology index)",
        "hpylori_transform": "log1p(LBXHP1)",
        "nsaid_rule": "case-insensitive RXDDRUG substring match, participant-level max: " + ";".join(keywords),
        "survey_weights_note": "Unweighted logistic regression; no survey weights, PSU or strata.",
    })
rows[2]["or_change_pct_vs_modelA_subset"] = 100 * (odds_ratios[labels[2]] / odds_ratios[labels[1]] - 1)

OUTPUT.mkdir(parents=True, exist_ok=True)
subset[contract["hpyl_nsaid_subset_columns"]].to_csv(OUTPUT / "hpyl_nsaid_subset.csv", index=False)
pd.DataFrame(rows, columns=contract["sensitivity_summary_columns"]).to_csv(
    OUTPUT / "sensitivity_summary.csv", index=False
)
print(f"base cohort {len(base)}, subset {len(subset)}; ORs " + ", ".join(f"{v:.6f}" for v in odds_ratios.values()))
