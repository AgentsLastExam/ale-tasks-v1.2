#!/usr/bin/env bash
# Build check, run as the agent account with a scratch HOME. usage: smoke_test.sh <task dir>
set -euo pipefail
base=$1
cd "$base"
expect="numpy 1.26.4 pandas 2.2.3 scipy 1.12.0 sklearn 1.4.2 joblib 1.5.3"
check='import numpy, pandas, scipy, sklearn, joblib, sys; assert sys.version_info[:2] == (3, 12), sys.version; print("numpy", numpy.__version__, "pandas", pandas.__version__, "scipy", scipy.__version__, "sklearn", sklearn.__version__, "joblib", joblib.__version__)'
for py in python3 python software/python_with_task_deps.sh; do
  got=$("$py" -c "$check")
  echo "$py: $got"
  [ "$got" = "$expect" ] || { echo "unexpected versions from $py" >&2; exit 1; }
done
PYTHONDONTWRITEBYTECODE=1 python3 - "$base" <<'PY'
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.linear_model import RidgeCV

base = Path(sys.argv[1])
assert joblib.cpu_count() == 4, joblib.cpu_count()
squares = Parallel(n_jobs=4, backend="loky")(delayed(pow)(i, 2) for i in range(8))
assert squares == [i * i for i in range(8)], squares
train = pd.read_csv(base / "input/train.csv")
test = pd.read_csv(base / "input/dummy_test/test.csv")
assert train.shape == (67200, 29) and test.shape == (7500, 27), (train.shape, test.shape)
x = [f"x{i}" for i in range(1, 26)]
d, t = train[train.replication == 1], test[test.replication == 1]
mu = [RidgeCV().fit(d.loc[d.treatment == arm, x], d.loc[d.treatment == arm, "y_factual"]).predict(t[x])
      for arm in (0, 1)]
ite = mu[1] - mu[0]
assert len(ite) == 75 and np.isfinite(ite).all()
print(f"T-learner on replication 1: mean ITE {ite.mean():.3f} over {len(ite)} dummy rows")
PY
