"""Independent derivation written the way a pandas user might: formula-API GLM fits.

Differences from the reference solution, none of which the instruction rules out: statsmodels
GLM Binomial (IRLS) through the formula API with log1p inside the formula; MM_count as a row sum
with min_count (missing when any term is missing); NSAID hits by a case-insensitive regex, so the
indicator is a boolean that pandas writes True/False (ulcer is written the same way); subset rows
in random order; summary rows in the order Model B, Model A subset, Model A full; metadata in
other words.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

BASE = Path("/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base")
inp = BASE / "input"
NSAIDS = ("ibuprofen naproxen diclofenac indomethacin meloxicam celecoxib etodolac ketoprofen ketorolac "
          "piroxicam sulindac nabumetone flurbiprofen mefenamic fenoprofen tolmetin oxaprozin salsalate").split()

frames = {name: pd.read_csv(inp / f"{name}_clean_cycle1.csv", dtype={"SEQN_new": "string"})
          for name in ("3.demographics", "7.questionnaire", "8.response", "5.medications")}
frames = {k: v.query("SDDSRVYR == 1") for k, v in frames.items()}
d = (frames["3.demographics"]
     .merge(frames["7.questionnaire"], on=["SEQN_new", "SDDSRVYR"], how="inner")
     .merge(frames["8.response"], on=["SEQN_new", "SDDSRVYR"], how="inner")
     .rename(columns={"SEQN_new": "id"}))
d = d.loc[d.RIDAGEYR.ge(45)].reset_index(drop=True)


def recode(s):
    return s.where(s.isin([1, 2])).replace({2: 0}).astype(float)


d["age"], d["gender"], d["bmi"] = d.RIDAGEYR, d.RIAGENDR, d.BMXBMI
d["education"] = d.DMDEDUC2.combine_first(d.DMDEDUC)
d["ulcer"] = recode(d.MCQ200)
chd_source = "MCQ160C" if recode(d.MCQ160C).notna().sum() > 0 else "MCQ160E"
cardiac = np.fmax(recode(d.MCQ160B), recode(d[chd_source])).fillna(0)  # fmax ignores one NaN
terms = pd.DataFrame({"htn": recode(d.BPQ020), "dm": recode(d.DIQ010), "cardiac": cardiac,
                      "asthma": recode(d.MCQ010), "arth": recode(d.MCQ160A), "ca": recode(d.MCQ220)})
d["MM_count"] = terms.sum(axis=1, min_count=terms.shape[1])
cohort = d.dropna(subset=["ulcer", "MM_count", "age", "gender", "education", "bmi"])

med = frames["5.medications"].rename(columns={"SEQN_new": "id"})
med["nsaid"] = med.RXDDRUG.str.contains("|".join(NSAIDS), case=False, regex=True, na=False)
per = med.groupby("id").agg(nsaid_current=("nsaid", "max"), n_meds_records=("RXDDRUG", "size")).reset_index()
cohort = cohort.merge(per, on="id", how="left")
cohort["nsaid_current"] = cohort.nsaid_current.fillna(False).astype(bool)
cohort["n_meds_records"] = cohort.n_meds_records.fillna(0).astype(int)
cohort["hpyl_lbxhp1_log1p"] = np.log1p(cohort.LBXHP1)
sub = cohort[cohort.LBXHP1.notna()].copy()

z = stats.norm.ppf(0.975)
spec = {
    "Model A (base; full sample)": ("ulcer ~ MM_count + age + gender + education + bmi", cohort),
    "Model A (base; LBXHP1 non-missing subset)": ("ulcer ~ MM_count + age + gender + education + bmi", sub),
    "Model B (+H. pylori index, NSAID)": (
        "ulcer ~ MM_count + age + gender + education + bmi + log1p(LBXHP1) + nsaid_current", sub),
}
out = {}
for label, (formula, data) in spec.items():
    data = data.assign(nsaid_current=data.nsaid_current.astype(int))
    model_formula = formula.replace("log1p(LBXHP1)", "np.log1p(LBXHP1)")
    res = smf.glm(model_formula, data=data, family=sm.families.Binomial()).fit()
    b, se = res.params["MM_count"], res.bse["MM_count"]
    out[label] = dict(analysis=label, formula=formula, estimate=np.exp(b), ci_low=np.exp(b - z * se),
                      ci_high=np.exp(b + z * se), p_value=2 * stats.norm.sf(abs(b / se)), n=int(res.nobs),
                      events=int(data.ulcer.sum()), or_change_pct_vs_modelA_subset=np.nan, sddsrvyr_values=1,
                      hpylori_variable="H. pylori serology index LBXHP1",
                      hpylori_transform="natural log of (1 + LBXHP1)",
                      nsaid_rule="RXDDRUG contains any of the NSAID keywords listed in output_contract.json "
                                 "(case-insensitive); per-participant maximum",
                      survey_weights_note="Ordinary ML logistic regression without survey weights, PSU or strata")
b_row = out["Model B (+H. pylori index, NSAID)"]
b_row["or_change_pct_vs_modelA_subset"] = 100 * (b_row["estimate"] / out["Model A (base; LBXHP1 non-missing subset)"]["estimate"] - 1)

columns = ["id", "age", "gender", "education", "bmi", "ulcer", "MM_count", "LBXHP1", "hpyl_lbxhp1_log1p",
           "nsaid_current", "n_meds_records"]
sub["ulcer"] = sub.ulcer.astype(bool)
o = BASE / "output"
sub[columns].sample(frac=1, random_state=11).to_csv(o / "hpyl_nsaid_subset.csv", index=False)
order = ["Model B (+H. pylori index, NSAID)", "Model A (base; LBXHP1 non-missing subset)", "Model A (base; full sample)"]
pd.DataFrame([out[k] for k in order]).to_csv(o / "sensitivity_summary.csv", index=False)
print("rows", len(sub), "OR_B", b_row["estimate"])
