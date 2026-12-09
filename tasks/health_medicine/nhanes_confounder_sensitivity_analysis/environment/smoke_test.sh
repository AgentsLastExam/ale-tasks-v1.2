#!/usr/bin/env bash
# Build check, run as the agent account with a scratch HOME. usage: smoke_test.sh <task dir>
set -euo pipefail
base=$1
cd "$base"
wrapper=software/python_with_task_deps.sh
expect="3.12 numpy 2.1.3 pandas 2.2.3 scipy 1.15.3 statsmodels 0.14.4 patsy 1.0.2"
check='import sys, numpy, pandas, scipy, statsmodels, patsy; print("%d.%d" % sys.version_info[:2], "numpy", numpy.__version__, "pandas", pandas.__version__, "scipy", scipy.__version__, "statsmodels", statsmodels.__version__, "patsy", patsy.__version__)'
printf '%s\n' "$check" > "$HOME/check.py"
for run in "python3 -c" "python -c" "$wrapper -c" "$wrapper python -c" "$wrapper python3 -c" "$wrapper"; do
  if [ "$run" = "$wrapper" ]; then got=$($wrapper "$HOME/check.py"); else got=$($run "$check"); fi
  echo "$run: $got"
  [ "$got" = "$expect" ] || { echo "unexpected interpreter from: $run" >&2; exit 1; }
done
$wrapper -m pip --version
[ "$(command -v python3)" = /usr/local/bin/python3 ] || { echo "python3 is $(command -v python3)" >&2; exit 1; }
test "$OMP_NUM_THREADS" = 4 && test "$MKL_NUM_THREADS" = 4 && test "$OPENBLAS_NUM_THREADS" = 4
# The codebooks name the questionnaire items the brief lists.
grep -q 'MCQ160B - Ever told had congestive heart failure' input/codebooks/MCQ.htm
grep -q 'LBXHP1 - Helicobacter pylori' input/codebooks/LAB11.htm
PYTHONDONTWRITEBYTECODE=1 $wrapper python - "$base" <<'PY'
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

inp = Path(sys.argv[1]) / "input"
demo = pd.read_csv(inp / "3.demographics_clean_cycle1.csv")
ques = pd.read_csv(inp / "7.questionnaire_clean_cycle1.csv")
resp = pd.read_csv(inp / "8.response_clean_cycle1.csv")
meds = pd.read_csv(inp / "5.medications_clean_cycle1.csv")
assert (len(demo), len(ques), len(resp), len(meds)) == (9965, 9965, 9777, 15643), (len(demo), len(ques), len(resp), len(meds))
df = demo.merge(ques, on=["SEQN_new", "SDDSRVYR"]).merge(resp, on=["SEQN_new", "SDDSRVYR"])
df = df[df.RIDAGEYR >= 45].assign(ulcer=lambda d: d.MCQ200.map({1: 1, 2: 0}),
                                   education=lambda d: d.DMDEDUC2.fillna(d.DMDEDUC))
df = df.dropna(subset=["ulcer", "education", "BMXBMI"])
fit = smf.logit("ulcer ~ RIDAGEYR + RIAGENDR + education + BMXBMI", data=df).fit(disp=0)
assert fit.mle_retvals["converged"] and np.isfinite(fit.bse).all()
print(f"smoke logit on {len(df)} adults 45+: converged, age OR {np.exp(fit.params['RIDAGEYR']):.4f}")
PY
