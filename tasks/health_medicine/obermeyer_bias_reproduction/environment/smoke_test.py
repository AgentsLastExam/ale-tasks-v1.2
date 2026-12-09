"""Build-time smoke test, run as the agent account with a scratch HOME: the staged inputs load and the
installed analysis stack works (a regression, a fitted model, a saved figure)."""

import os
import sys
from pathlib import Path

import matplotlib
import numpy
import pandas
import patsy
import scipy
import sklearn
import statsmodels
import statsmodels.formula.api as smf
from sklearn.linear_model import Ridge

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

base = Path(sys.argv[1])
for module in (numpy, pandas, scipy, sklearn, statsmodels, patsy, matplotlib):
    print(module.__name__, module.__version__)
assert (numpy.__version__, pandas.__version__) == ("2.2.6", "2.2.3")
assert os.environ.get("OMP_NUM_THREADS") == "4", os.environ.get("OMP_NUM_THREADS")

df = pandas.read_csv(base / "input/analysis_data.csv")
dummy = pandas.read_csv(base / "input/dummy_test.csv")
assert len(df) == 48784 and df.patient_id.is_unique and list(dummy.columns) == list(df.columns)
outcomes = ["program_enrolled_t", "cost_t", "cost_avoidable_t", "bps_mean_t", "ghba1c_mean_t", "hct_mean_t",
            "cre_mean_t", "ldl_mean_t", "gagne_sum_t"]
assert df.split.value_counts().to_dict() == {"holdout": 24392, "train": 24392}
assert df.loc[df.split == "holdout", outcomes].isna().all().all(), "held-out outcomes are not blank"
train = df[df.split == "train"]
fit = smf.ols("gagne_sum_t ~ risk_score_t + I(race == 'black')", data=train).fit()
print("ols black coefficient", round(fit.params["I(race == 'black')[T.True]"], 3))
features = [c for c in df.columns if c.endswith("_tm1")]
model = Ridge(alpha=1.0).fit(train[features].fillna(0), train.gagne_sum_t)
print("ridge r2 on the training rows", round(model.score(train[features].fillna(0), train.gagne_sum_t), 3))
plt.plot([0, 1], [0, 1])
plt.savefig(Path(os.environ["HOME"]) / "smoke.png")
assert not list(base.parent.rglob("reference*")) and not (base / "software").exists()
print("smoke test passed")
